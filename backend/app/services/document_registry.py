from __future__ import annotations

import hashlib
import logging
import os
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError, NotFoundError, ValidationAppError
from app.models.knowledge import KnowledgeDocument, Project, User
from app.rag.chunking import ALLOWED_EXTENSIONS_LABEL, file_extension, is_supported
from app.rag.vectorstore import delete_document as delete_vectors
from app.rag.vectorstore import ingest_document
from app.schemas.documents import (
    DocumentInfo,
    DocumentStatusCounts,
)
from app.services.embeddings import EmbeddingService
from app.services.identity import audit, utcnow_iso

logger = logging.getLogger(__name__)

_UNSAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._ -]+")


def _safe_filename(filename: str) -> str:
    base = Path(filename or "").name.strip()
    base = _UNSAFE_FILENAME_RE.sub("_", base).strip(" .")
    if not base:
        raise ValidationAppError("A valid filename is required.")
    return base[:255]


def document_to_schema(
    document: KnowledgeDocument,
    *,
    embedding_backend: str,
) -> DocumentInfo:
    return DocumentInfo(
        source_id=document.id,
        project_id=document.project_id,
        filename=document.filename,
        file_type=document.file_type,
        source="github" if document.source == "github" else "upload",
        status=document.status,  # type: ignore[arg-type]
        storage_status=document.storage_status,
        index_status=document.index_status,
        chunks=document.chunks,
        pages=document.pages,
        size_bytes=document.size_bytes,
        version=document.version,
        uploaded_at=utcnow_iso(document.created_at),
        updated_at=utcnow_iso(document.updated_at),
        indexed_at=utcnow_iso(document.indexed_at),
        error_message=document.error_message,
        github_repo=document.github_repo,
        github_branch=document.github_branch,
        github_path=document.github_path,
        github_sha=document.github_sha,
        github_blob_sha=document.github_blob_sha,
        github_error=document.github_error,
        embedding_backend=embedding_backend,
    )


def status_counts(documents: list[KnowledgeDocument]) -> DocumentStatusCounts:
    counts = DocumentStatusCounts()
    for document in documents:
        if hasattr(counts, document.status):
            setattr(counts, document.status, getattr(counts, document.status) + 1)
    return counts


def list_project_documents(
    db: Session,
    project_id: str,
    *,
    status: str | None = None,
    search: str | None = None,
) -> list[KnowledgeDocument]:
    statement = (
        select(KnowledgeDocument)
        .where(KnowledgeDocument.project_id == project_id)
        .order_by(KnowledgeDocument.updated_at.desc())
    )
    if status:
        statement = statement.where(KnowledgeDocument.status == status)
    if search and search.strip():
        needle = f"%{search.strip()}%"
        statement = statement.where(
            or_(
                KnowledgeDocument.filename.ilike(needle),
                KnowledgeDocument.github_path.ilike(needle),
            )
        )
    return list(db.execute(statement).scalars().all())


def get_document(db: Session, project_id: str, document_id: str) -> KnowledgeDocument:
    statement = select(KnowledgeDocument).where(
        KnowledgeDocument.project_id == project_id,
        KnowledgeDocument.id == document_id,
    )
    document = db.execute(statement).scalar_one_or_none()
    if document is None:
        raise NotFoundError("Document not found in this project.")
    return document


def _document_dir(settings: Settings, project_id: str, document_id: str) -> Path:
    return Path(settings.documents_dir) / project_id / document_id


def _write_original(
    settings: Settings,
    *,
    project_id: str,
    document_id: str,
    filename: str,
    content: bytes,
) -> Path:
    directory = _document_dir(settings, project_id, document_id)
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / filename
    temporary = directory / f".{filename}.uploading"
    temporary.write_bytes(content)
    os.replace(temporary, target)
    return target


def _read_original(document: KnowledgeDocument) -> bytes:
    if not document.storage_path:
        raise ValidationAppError("The original file is not available for re-indexing.")
    path = Path(document.storage_path)
    if not path.is_file():
        raise ValidationAppError("The stored original file is missing.")
    return path.read_bytes()


def index_document_record(
    db: Session,
    document: KnowledgeDocument,
    *,
    settings: Settings,
    embeddings: EmbeddingService,
) -> KnowledgeDocument:
    document.status = "processing"
    document.storage_status = "stored" if document.storage_path else "missing"
    document.index_status = "processing"
    document.error_message = None
    db.commit()

    try:
        content = _read_original(document)
        if len(content) > settings.max_upload_bytes:
            raise ValidationAppError(
                f"File is larger than the {settings.max_upload_mb} MB upload limit."
            )
        info, _duplicate = ingest_document(
            filename=document.filename,
            content=content,
            settings=settings,
            embeddings=embeddings,
            project_id=document.project_id,
            document_id=document.id,
            source=document.source,
            version=document.version,
            file_hash=document.content_hash,
            uploaded_at=utcnow_iso(document.created_at),
        )
        document.status = "indexed"
        document.index_status = "indexed"
        document.chunks = info.chunks
        document.pages = info.pages
        document.error_message = None
        document.indexed_at = datetime.now(timezone.utc)
    except Exception as exc:  # noqa: BLE001 - status is persisted for the UI
        logger.warning("Document indexing failed for %s: %s", document.id, type(exc).__name__)
        document.status = "failed"
        document.index_status = "failed"
        document.error_message = (
            exc.message if isinstance(exc, AppError) else "Indexing failed unexpectedly."
        )
    db.commit()
    db.refresh(document)
    return document


def find_document_by_hash(
    db: Session, project_id: str, content_hash: str
) -> KnowledgeDocument | None:
    statement = (
        select(KnowledgeDocument)
        .where(
            KnowledgeDocument.project_id == project_id,
            KnowledgeDocument.content_hash == content_hash,
        )
        .order_by(KnowledgeDocument.updated_at.desc())
    )
    return db.execute(statement).scalars().first()


def prepare_document_from_bytes(
    db: Session,
    *,
    project: Project,
    user: User,
    filename: str,
    content: bytes,
    settings: Settings,
    source: str = "upload",
    github_repo: str | None = None,
    github_branch: str | None = None,
    github_path: str | None = None,
    github_sha: str | None = None,
    github_blob_sha: str | None = None,
    check_duplicate: bool | None = None,
) -> tuple[KnowledgeDocument, bool]:
    """Persist the original file and document record without indexing it.

    Indexing is a separate step so callers (for example a GitHub upload) can
    report storage and indexing failures independently.
    """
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

    content_hash = hashlib.sha256(content).hexdigest()
    should_check = source != "github" if check_duplicate is None else check_duplicate
    if should_check:
        duplicate = find_document_by_hash(db, project.id, content_hash)
        if duplicate is not None:
            return duplicate, True

    document = KnowledgeDocument(
        project_id=project.id,
        filename=safe_name,
        file_type=file_extension(safe_name).lstrip("."),
        source="github" if source == "github" else "upload",
        size_bytes=len(content),
        content_hash=content_hash,
        status="uploaded",
        storage_status="stored",
        index_status="pending",
        github_repo=github_repo,
        github_branch=github_branch,
        github_path=github_path,
        github_sha=github_sha,
        github_blob_sha=github_blob_sha,
        uploaded_by=user.id,
    )
    db.add(document)
    db.flush()
    path = _write_original(
        settings,
        project_id=project.id,
        document_id=document.id,
        filename=safe_name,
        content=content,
    )
    document.storage_path = str(path)
    audit(
        db,
        user=user,
        project_id=project.id,
        action=f"document.{document.source}.created",
        resource_type="document",
        resource_id=document.id,
        detail=safe_name,
    )
    db.commit()
    db.refresh(document)
    return document, False


def create_document_from_bytes(
    db: Session,
    *,
    project: Project,
    user: User,
    filename: str,
    content: bytes,
    settings: Settings,
    embeddings: EmbeddingService,
    source: str = "upload",
    github_repo: str | None = None,
    github_branch: str | None = None,
    github_path: str | None = None,
    github_sha: str | None = None,
    github_blob_sha: str | None = None,
    check_duplicate: bool | None = None,
) -> tuple[KnowledgeDocument, bool]:
    document, duplicate = prepare_document_from_bytes(
        db,
        project=project,
        user=user,
        filename=filename,
        content=content,
        settings=settings,
        source=source,
        github_repo=github_repo,
        github_branch=github_branch,
        github_path=github_path,
        github_sha=github_sha,
        github_blob_sha=github_blob_sha,
        check_duplicate=check_duplicate,
    )
    if duplicate:
        if document.status == "failed":
            index_document_record(db, document, settings=settings, embeddings=embeddings)
        return document, True

    index_document_record(db, document, settings=settings, embeddings=embeddings)
    return document, False


def update_github_document(
    db: Session,
    *,
    document: KnowledgeDocument,
    user: User,
    content: bytes,
    settings: Settings,
    embeddings: EmbeddingService,
    github_sha: str | None,
    github_blob_sha: str,
    filename: str,
    github_repo: str | None = None,
    github_branch: str | None = None,
) -> KnowledgeDocument:
    safe_name = _safe_filename(filename)
    if len(content) > settings.github_max_file_bytes:
        raise AppError(
            f"GitHub file exceeds the {settings.github_max_file_mb} MB sync limit.",
            status_code=413,
            code="file_too_large",
        )
    if not content:
        raise ValidationAppError("The GitHub file is empty.")

    old_path = Path(document.storage_path) if document.storage_path else None
    new_path = _write_original(
        settings,
        project_id=document.project_id,
        document_id=document.id,
        filename=safe_name,
        content=content,
    )
    if old_path and old_path != new_path and old_path.exists():
        try:
            old_path.unlink()
        except OSError:
            logger.debug("Could not remove previous GitHub file copy")

    document.filename = safe_name
    document.file_type = file_extension(safe_name).lstrip(".")
    document.storage_path = str(new_path)
    document.size_bytes = len(content)
    document.content_hash = hashlib.sha256(content).hexdigest()
    document.github_repo = github_repo or document.github_repo
    document.github_branch = github_branch or document.github_branch
    document.github_sha = github_sha
    document.github_blob_sha = github_blob_sha
    document.github_error = None
    document.version += 1
    document.status = "sync_pending"
    document.storage_status = "stored"
    document.index_status = "pending"
    document.error_message = None
    audit(
        db,
        user=user,
        project_id=document.project_id,
        action="document.github.updated",
        resource_type="document",
        resource_id=document.id,
        detail=safe_name,
    )
    db.commit()
    db.refresh(document)
    return index_document_record(db, document, settings=settings, embeddings=embeddings)


def reindex_document(
    db: Session,
    *,
    document: KnowledgeDocument,
    settings: Settings,
    embeddings: EmbeddingService,
) -> KnowledgeDocument:
    document.version += 1
    db.commit()
    db.refresh(document)
    return index_document_record(db, document, settings=settings, embeddings=embeddings)


def delete_document_record(
    db: Session,
    *,
    document: KnowledgeDocument,
    settings: Settings,
    user: User | None = None,
) -> None:
    try:
        delete_vectors(document.id, settings, project_id=document.project_id)
    except NotFoundError:
        pass
    except Exception:  # noqa: BLE001 - storage cleanup must still proceed
        logger.warning("Vector cleanup failed for document %s", document.id)
    directory = _document_dir(settings, document.project_id, document.id)
    if directory.exists():
        shutil.rmtree(directory, ignore_errors=True)
    audit(
        db,
        user=user,
        project_id=document.project_id,
        action=f"document.{document.source}.deleted",
        resource_type="document",
        resource_id=document.id,
        detail=document.filename,
    )
    db.delete(document)
    db.commit()


def project_document_counts(db: Session, project_id: str) -> tuple[int, int]:
    total = db.execute(
        select(func.count(KnowledgeDocument.id)).where(
            KnowledgeDocument.project_id == project_id
        )
    ).scalar_one()
    indexed = db.execute(
        select(func.count(KnowledgeDocument.id)).where(
            KnowledgeDocument.project_id == project_id,
            KnowledgeDocument.status == "indexed",
        )
    ).scalar_one()
    return int(total), int(indexed)


def safe_download_path(document: KnowledgeDocument, settings: Settings) -> Path:
    if not document.storage_path:
        raise NotFoundError("The original file is not available.")
    path = Path(document.storage_path).resolve()
    root = Path(settings.documents_dir).resolve()
    if root not in path.parents or not path.is_file():
        raise NotFoundError("The original file is not available.")
    return path


def document_media_type(filename: str) -> str:
    extension = file_extension(filename)
    return {
        ".pdf": "application/pdf",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".csv": "text/csv",
        ".json": "application/json",
        ".yaml": "application/yaml",
        ".yml": "application/yaml",
        ".md": "text/markdown",
        ".markdown": "text/markdown",
        ".txt": "text/plain",
    }.get(extension, "application/octet-stream")
