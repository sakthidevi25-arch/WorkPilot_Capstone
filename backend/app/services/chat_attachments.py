from __future__ import annotations

import hashlib
import logging
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError, NotFoundError, ValidationAppError
from app.models.knowledge import ChatAttachment, Project, User
from app.rag.chunking import ALLOWED_EXTENSIONS_LABEL, extract_document, is_supported, split_into_chunks
from app.schemas.attachments import ChatAttachmentInfo
from app.services.document_registry import (
    _safe_filename,
    create_document_from_bytes,
    document_to_schema,
    find_document_by_hash,
    get_document,
    index_document_record,
    prepare_document_from_bytes,
)
from app.services.embeddings import EmbeddingService
from app.services.github_sync import get_github_destination, upload_to_github
from app.services.identity import (
    audit,
    forbidden,
    require_project_access,
    utcnow_iso,
)

logger = logging.getLogger(__name__)

MAX_EXTRACTED_CHARS = 80_000


def _attachment_root(settings: Settings, *, project_id: str, attachment_id: str) -> Path:
    return Path(settings.chat_attachments_dir) / "temporary" / project_id / attachment_id


def _write_original(
    settings: Settings,
    *,
    project_id: str,
    attachment_id: str,
    filename: str,
    content: bytes,
) -> Path:
    directory = _attachment_root(
        settings, project_id=project_id, attachment_id=attachment_id
    )
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / filename
    temporary = directory / f".{filename}.uploading"
    temporary.write_bytes(content)
    os.replace(temporary, target)
    return target


def _extract_text(filename: str, content: bytes) -> str:
    extracted = extract_document(filename, content)
    chunks = split_into_chunks(extracted)
    parts: list[str] = []
    used = 0
    for chunk in chunks:
        prefix = ""
        if chunk.page is not None:
            prefix += f"[page {chunk.page}] "
        if chunk.section:
            prefix += f"[section: {chunk.section}] "
        piece = f"{prefix}{chunk.text}".strip()
        if not piece:
            continue
        parts.append(piece)
        used += len(piece)
        if used >= MAX_EXTRACTED_CHARS:
            break
    text = "\n\n".join(parts)
    return text[:MAX_EXTRACTED_CHARS]


def _error_message(exc: Exception) -> str:
    if isinstance(exc, AppError):
        return exc.message
    return "Processing failed unexpectedly."


def _validate_upload(filename: str, content: bytes, settings: Settings) -> str:
    safe_name = _safe_filename(filename)
    if not is_supported(safe_name):
        raise AppError(
            f"Unsupported file type. Allowed types: {ALLOWED_EXTENSIONS_LABEL}.",
            status_code=415,
            code="unsupported_file_type",
        )
    if not content:
        raise ValidationAppError("The uploaded file is empty.")
    if len(content) > settings.max_upload_bytes:
        raise AppError(
            f"File exceeds the {settings.max_upload_mb} MB upload limit.",
            status_code=413,
            code="file_too_large",
        )
    return safe_name


def purge_expired_attachments(db: Session, settings: Settings) -> None:
    now = datetime.now(timezone.utc)
    expired = list(
        db.execute(
            select(ChatAttachment).where(
                ChatAttachment.destination == "temporary",
                ChatAttachment.expires_at.is_not(None),
                ChatAttachment.expires_at < now,
            )
        )
        .scalars()
        .all()
    )
    if not expired:
        return
    for attachment in expired:
        directory = _attachment_root(
            settings,
            project_id=attachment.project_id,
            attachment_id=attachment.id,
        )
        shutil.rmtree(directory, ignore_errors=True)
        db.delete(attachment)
    db.commit()


def attachment_to_schema(
    db: Session,
    attachment: ChatAttachment,
    *,
    settings: Settings,
    project_name: str | None = None,
) -> ChatAttachmentInfo:
    if project_name is None:
        project = db.get(Project, attachment.project_id)
        project_name = project.name if project is not None else ""
    document_info = None
    if attachment.document_id:
        try:
            document = get_document(db, attachment.project_id, attachment.document_id)
            document_info = document_to_schema(
                document, embedding_backend=settings.embedding_backend
            )
        except NotFoundError:
            document_info = None
    github_repo = None
    github_branch = None
    github_path = None
    github_sha = None
    github_error = None
    if document_info is not None:
        github_repo = document_info.github_repo
        github_branch = document_info.github_branch
        github_path = document_info.github_path
        github_sha = document_info.github_sha
        github_error = document_info.github_error
    return ChatAttachmentInfo(
        id=attachment.id,
        filename=attachment.filename,
        file_type=attachment.file_type,
        size_bytes=attachment.size_bytes,
        project_id=attachment.project_id,
        project_name=project_name or "",
        destination=attachment.destination,  # type: ignore[arg-type]
        status=attachment.status,  # type: ignore[arg-type]
        document=document_info,
        message=attachment.error_message or "",
        error_message=attachment.error_message,
        expires_at=utcnow_iso(attachment.expires_at),
        github_repo=github_repo,
        github_branch=github_branch,
        github_path=github_path,
        github_commit_sha=github_sha,
        github_error=github_error,
        created_at=utcnow_iso(attachment.created_at),
    )


def list_conversation_attachments(
    db: Session,
    *,
    conversation_id: str,
    user: User,
    project_id: str,
    settings: Settings,
) -> list[ChatAttachment]:
    purge_expired_attachments(db, settings)
    statement = (
        select(ChatAttachment)
        .where(
            ChatAttachment.conversation_id == conversation_id,
            ChatAttachment.project_id == project_id,
            ChatAttachment.status.in_(["ready", "indexed"]),
        )
        .order_by(ChatAttachment.created_at)
    )
    attachments = list(db.execute(statement).scalars().all())
    return [
        attachment
        for attachment in attachments
        if attachment.destination != "temporary" or attachment.user_id == user.id
    ]


def resolve_chat_attachments(
    db: Session,
    *,
    user: User,
    project_id: str,
    conversation_id: str,
    attachment_ids: list[str],
    settings: Settings,
) -> list[dict[str, Any]]:
    purge_expired_attachments(db, settings)
    selected: list[ChatAttachment] = []
    seen: set[str] = set()

    for attachment_id in attachment_ids:
        attachment = db.get(ChatAttachment, attachment_id)
        if attachment is None or attachment.project_id != project_id:
            raise NotFoundError("The attached file is not available in this project.")
        if attachment.status not in {"ready", "indexed"}:
            raise ValidationAppError(
                f"{attachment.filename} could not be processed. Upload it again."
            )
        if attachment.destination == "temporary" and attachment.user_id != user.id:
            raise forbidden("This temporary attachment belongs to another user.")
        if (
            attachment.conversation_id
            and attachment.conversation_id != conversation_id
        ):
            raise forbidden("This temporary attachment belongs to another conversation.")
        if attachment.id not in seen:
            seen.add(attachment.id)
            selected.append(attachment)

    for attachment in list_conversation_attachments(
        db,
        conversation_id=conversation_id,
        user=user,
        project_id=project_id,
        settings=settings,
    ):
        if attachment.id not in seen:
            seen.add(attachment.id)
            selected.append(attachment)

    contexts: list[dict[str, Any]] = []
    seen_contexts: set[str] = set()
    for attachment in selected:
        context_key = attachment.document_id or attachment.id
        if context_key in seen_contexts:
            continue
        seen_contexts.add(context_key)
        if attachment.conversation_id is None:
            attachment.conversation_id = conversation_id
            db.commit()
        text = attachment.extracted_text or ""
        if not text and attachment.document_id:
            try:
                document = get_document(db, project_id, attachment.document_id)
                if document.storage_path:
                    path = Path(document.storage_path)
                    if path.is_file():
                        text = _extract_text(document.filename, path.read_bytes())
                        attachment.extracted_text = text
                        db.commit()
            except Exception:  # noqa: BLE001 - retrieval can still use the index
                logger.debug("Could not build attachment context for %s", attachment.id)
        contexts.append(
            {
                "id": attachment.id,
                "filename": attachment.filename,
                "file_type": attachment.file_type,
                "destination": attachment.destination,
                "document_id": attachment.document_id,
                "text": text,
            }
        )
    return contexts


def _create_temporary(
    db: Session,
    *,
    project: Project,
    user: User,
    filename: str,
    content: bytes,
    settings: Settings,
    conversation_id: str | None,
) -> ChatAttachment:
    safe_name = _validate_upload(filename, content, settings)
    attachment = ChatAttachment(
        project_id=project.id,
        user_id=user.id,
        conversation_id=conversation_id,
        filename=safe_name,
        file_type=Path(safe_name).suffix.lstrip(".").lower(),
        size_bytes=len(content),
        content_hash=hashlib.sha256(content).hexdigest(),
        destination="temporary",
        status="processing",
    )
    db.add(attachment)
    db.flush()
    path = _write_original(
        settings,
        project_id=project.id,
        attachment_id=attachment.id,
        filename=safe_name,
        content=content,
    )
    attachment.storage_path = str(path)
    attachment.expires_at = datetime.now(timezone.utc) + settings.chat_attachment_retention_delta
    try:
        attachment.extracted_text = _extract_text(safe_name, content)
        attachment.status = "ready"
        attachment.error_message = None
    except Exception as exc:  # noqa: BLE001 - the original file is preserved
        logger.warning(
            "Temporary attachment extraction failed for %s: %s",
            attachment.id,
            type(exc).__name__,
        )
        attachment.status = "failed"
        attachment.error_message = _error_message(exc)
    audit(
        db,
        user=user,
        project_id=project.id,
        action="chat_attachment.temporary.created",
        resource_type="chat_attachment",
        resource_id=attachment.id,
        detail=safe_name,
    )
    db.commit()
    db.refresh(attachment)
    return attachment


def _create_project(
    db: Session,
    *,
    project: Project,
    user: User,
    filename: str,
    content: bytes,
    settings: Settings,
    embeddings: EmbeddingService,
) -> tuple[ChatAttachment, bool]:
    document, duplicate = create_document_from_bytes(
        db,
        project=project,
        user=user,
        filename=filename,
        content=content,
        settings=settings,
        embeddings=embeddings,
        source="upload",
    )
    return _record_for_document(
        db,
        project=project,
        user=user,
        filename=document.filename,
        content=content,
        destination="project",
        document_id=document.id,
        duplicate=duplicate,
        status="indexed" if document.status == "indexed" else "failed",
        error_message=document.error_message,
    ), duplicate


def _record_for_document(
    db: Session,
    *,
    project: Project,
    user: User,
    filename: str,
    content: bytes,
    destination: str,
    document_id: str,
    duplicate: bool,
    status: str,
    error_message: str | None,
    conversation_id: str | None = None,
) -> ChatAttachment:
    extracted_text = None
    try:
        extracted_text = _extract_text(filename, content)
    except Exception:  # noqa: BLE001 - indexing already succeeded independently
        logger.debug("Could not cache extracted text for document %s", document_id)
    attachment = ChatAttachment(
        project_id=project.id,
        user_id=user.id,
        conversation_id=conversation_id,
        document_id=document_id,
        filename=filename,
        file_type=Path(filename).suffix.lstrip(".").lower(),
        size_bytes=len(content),
        content_hash=hashlib.sha256(content).hexdigest(),
        destination=destination,
        status=status,
        extracted_text=extracted_text,
        error_message=error_message,
        expires_at=None,
    )
    db.add(attachment)
    audit(
        db,
        user=user,
        project_id=project.id,
        action=f"chat_attachment.{destination}.created",
        resource_type="chat_attachment",
        resource_id=attachment.id,
        detail=filename,
    )
    db.commit()
    db.refresh(attachment)
    return attachment


def _create_github(
    db: Session,
    *,
    project: Project,
    user: User,
    filename: str,
    content: bytes,
    settings: Settings,
    embeddings: EmbeddingService,
) -> tuple[ChatAttachment, bool]:
    safe_name = _validate_upload(filename, content, settings)
    content_hash = hashlib.sha256(content).hexdigest()
    existing = find_document_by_hash(db, project.id, content_hash)
    duplicate = existing is not None
    github_error: str | None = None
    _, configured_repo, configured_branch = get_github_destination(db, project.id)

    if existing is not None:
        document = existing
    else:
        document, _ = prepare_document_from_bytes(
            db,
            project=project,
            user=user,
            filename=safe_name,
            content=content,
            settings=settings,
            source="github",
            check_duplicate=False,
        )

    on_destination = bool(
        document.github_path
        and document.github_repo
        and (not configured_repo or document.github_repo == configured_repo)
        and (not configured_branch or document.github_branch == configured_branch)
    )
    if on_destination:
        document.github_error = None
        db.commit()
    else:
        try:
            uploaded = upload_to_github(
                db,
                project=project,
                user=user,
                filename=safe_name,
                content=content,
                settings=settings,
            )
            document.github_repo = uploaded["repo"]
            document.github_branch = uploaded["branch"]
            document.github_path = uploaded["path"]
            document.github_sha = uploaded["commit_sha"]
            document.github_blob_sha = uploaded["blob_sha"]
            document.github_error = None
            document.source = "github"
            if document.status == "uploaded":
                document.status = "sync_pending"
            db.commit()
        except Exception as exc:  # noqa: BLE001 - indexing still proceeds independently
            logger.warning(
                "GitHub upload failed for document %s: %s",
                document.id,
                type(exc).__name__,
            )
            github_error = _error_message(exc)
            document.github_error = github_error
            db.commit()

    if document.status != "indexed":
        document = index_document_record(
            db, document, settings=settings, embeddings=embeddings
        )

    status = "indexed" if document.status == "indexed" else "failed"
    attachment = _record_for_document(
        db,
        project=project,
        user=user,
        filename=document.filename,
        content=content,
        destination="github",
        document_id=document.id,
        duplicate=duplicate,
        status=status,
        error_message=document.error_message,
    )
    attachment.error_message = " · ".join(
        filter(None, [document.error_message, github_error])
    ) or None
    db.commit()
    db.refresh(attachment)
    return attachment, duplicate


def create_chat_attachment(
    db: Session,
    *,
    project: Project,
    user: User,
    filename: str,
    content: bytes,
    destination: str,
    settings: Settings,
    embeddings: EmbeddingService,
    conversation_id: str | None = None,
) -> tuple[ChatAttachment, bool]:
    purge_expired_attachments(db, settings)
    if destination == "temporary":
        return (
            _create_temporary(
                db,
                project=project,
                user=user,
                filename=filename,
                content=content,
                settings=settings,
                conversation_id=conversation_id,
            ),
            False,
        )
    if destination == "project":
        return _create_project(
            db,
            project=project,
            user=user,
            filename=filename,
            content=content,
            settings=settings,
            embeddings=embeddings,
        )
    if destination == "github":
        return _create_github(
            db,
            project=project,
            user=user,
            filename=filename,
            content=content,
            settings=settings,
            embeddings=embeddings,
        )
    raise ValidationAppError("Choose a valid attachment destination.")


def delete_chat_attachment(
    db: Session,
    *,
    attachment_id: str,
    user: User,
    settings: Settings,
) -> None:
    attachment = db.get(ChatAttachment, attachment_id)
    if attachment is None:
        raise NotFoundError("Attachment not found.")
    require_project_access(db, user, attachment.project_id)
    if attachment.user_id and attachment.user_id != user.id:
        raise forbidden("This attachment belongs to another user.")
    if attachment.destination == "temporary":
        directory = _attachment_root(
            settings,
            project_id=attachment.project_id,
            attachment_id=attachment.id,
        )
        shutil.rmtree(directory, ignore_errors=True)
    audit(
        db,
        user=user,
        project_id=attachment.project_id,
        action="chat_attachment.deleted",
        resource_type="chat_attachment",
        resource_id=attachment.id,
        detail=attachment.filename,
    )
    db.delete(attachment)
    db.commit()
