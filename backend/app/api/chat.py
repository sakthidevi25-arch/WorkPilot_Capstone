import asyncio
import re
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_current_user, get_workflow
from app.core.config import Settings
from app.core.errors import ValidationAppError
from app.models.db import get_db
from app.models.knowledge import User
from app.rag.chunking import SUPPORTED_EXTENSIONS
from app.schemas.attachments import (
    ChatAttachmentInfo,
    ChatAttachmentListResponse,
    ChatAttachmentOptions,
)
from app.schemas.chat import ChatMessage, ChatRequest, ChatResponse
from app.services.chat_attachments import (
    attachment_to_schema,
    create_chat_attachment,
    delete_chat_attachment,
    list_conversation_attachments,
    resolve_chat_attachments,
)
from app.services.conversation_store import (
    add_message,
    create_conversation,
    get_conversation,
    history_for_llm,
    iso,
    message_to_schema,
)
from app.services.github_sync import get_github_destination
from app.services.identity import require_project_access, resolve_project
from app.workflows.graph import WorkflowRunner

router = APIRouter(prefix="/api/chat", tags=["chat"])


def _document_filename(answer: str, intent: str) -> str | None:
    if intent not in {"documentation", "reports"} or not answer.strip():
        return None
    first_line = next((line for line in answer.splitlines() if line.strip()), "")
    title = re.sub(r"^#{1,6}\s*", "", first_line).strip() or intent
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", title.lower()).strip("-")[:60]
    return f"{slug or 'workpilot-document'}.md"


def _attachment_message(info: ChatAttachmentInfo, *, duplicate: bool) -> str:
    document = info.document
    chunks = document.chunks if document is not None else 0
    if info.destination == "temporary":
        if info.status == "failed":
            return f"{info.filename} was stored temporarily but could not be read: {info.error_message}"
        return (
            f"{info.filename} is available only in this conversation for "
            f"{info.project_name or 'the selected project'}."
        )
    if info.destination == "project":
        if info.status == "indexed":
            if duplicate:
                return "This exact file is already in the Project Knowledge Base; the existing document was reused."
            return f"Added {info.filename} to Project Documents and indexed {chunks} chunk(s)."
        return f"{info.filename} was stored but indexing failed: {info.error_message or 'unknown error'}"
    if info.status == "indexed":
        if info.github_error:
            return (
                f"{info.filename} was indexed in the Project Knowledge Base, but the GitHub "
                f"upload failed: {info.github_error}"
            )
        path = info.github_path or info.filename
        return (
            f"Saved {info.filename} to GitHub at {path} and indexed {chunks} chunk(s) in ChromaDB."
        )
    if info.github_path:
        return (
            f"{info.filename} was saved to GitHub at {info.github_path}, but indexing failed: "
            f"{info.error_message or 'unknown error'}"
        )
    return f"{info.filename} could not be uploaded: {info.error_message or 'unknown error'}"


def _resolve_attachment_project(
    db: Session,
    user: User,
    *,
    workspace: str | None,
    project_id: str | None,
    conversation_id: str | None,
    minimum: str,
):
    if conversation_id:
        conversation = get_conversation(db, conversation_id)
        target_id = conversation.project_id or project_id
        if target_id:
            project = require_project_access(db, user, target_id, minimum=minimum)
        else:
            project = resolve_project(db, user, workspace=workspace)
            conversation.project_id = project.id
            db.commit()
        return project
    return resolve_project(db, user, project_id=project_id, workspace=workspace)


@router.get("/attachments/options", response_model=ChatAttachmentOptions)
def get_attachment_options(
    project_id: str | None = Query(default=None),
    workspace: str | None = Query(default=None),
    conversation_id: str | None = Query(default=None),
    settings: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ChatAttachmentOptions:
    project = _resolve_attachment_project(
        db,
        user,
        workspace=workspace,
        project_id=project_id,
        conversation_id=conversation_id,
        minimum="viewer",
    )
    connected, repo, branch = get_github_destination(db, project.id)
    return ChatAttachmentOptions(
        project_id=project.id,
        project_name=project.name,
        project_slug=project.slug,
        github_connected=connected,
        github_repo=repo,
        github_branch=branch,
        allowed_extensions=sorted(SUPPORTED_EXTENSIONS),
        max_upload_mb=settings.max_upload_mb,
        temporary_retention_hours=settings.chat_attachment_retention_hours,
    )


@router.post("/attachments", response_model=ChatAttachmentInfo, status_code=201)
async def upload_chat_attachment(
    file: UploadFile = File(...),
    destination: str = Form(...),
    project_id: str | None = Form(default=None),
    workspace: str | None = Form(default=None),
    conversation_id: str | None = Form(default=None),
    confirm: bool = Form(default=False),
    settings: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    workflow: WorkflowRunner = Depends(get_workflow),
) -> ChatAttachmentInfo:
    filename = Path(file.filename or "").name
    if not filename:
        raise ValidationAppError("A filename is required.")
    if destination not in {"temporary", "project", "github"}:
        raise ValidationAppError("Choose a valid attachment destination.")
    if destination in {"project", "github"} and not confirm:
        raise ValidationAppError(
            "Confirm the permanent upload before sending the file to project storage or GitHub."
        )
    project = _resolve_attachment_project(
        db,
        user,
        workspace=workspace,
        project_id=project_id,
        conversation_id=conversation_id,
        minimum="editor" if destination in {"project", "github"} else "viewer",
    )
    content = await file.read()
    attachment, duplicate = create_chat_attachment(
        db,
        project=project,
        user=user,
        filename=filename,
        content=content,
        destination=destination,
        settings=settings,
        embeddings=workflow.embeddings,
        conversation_id=conversation_id,
    )
    info = attachment_to_schema(
        db, attachment, settings=settings, project_name=project.name
    )
    info.duplicate = duplicate
    info.message = _attachment_message(info, duplicate=duplicate)
    return info


@router.get("/attachments", response_model=ChatAttachmentListResponse)
def get_conversation_attachments(
    conversation_id: str = Query(...),
    settings: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ChatAttachmentListResponse:
    conversation = get_conversation(db, conversation_id)
    project = _resolve_attachment_project(
        db,
        user,
        workspace=None,
        project_id=conversation.project_id,
        conversation_id=conversation_id,
        minimum="viewer",
    )
    attachments = list_conversation_attachments(
        db,
        conversation_id=conversation_id,
        user=user,
        project_id=project.id,
        settings=settings,
    )
    items = [
        attachment_to_schema(db, attachment, settings=settings, project_name=project.name)
        for attachment in attachments
    ]
    return ChatAttachmentListResponse(items=items, total=len(items))


@router.delete("/attachments/{attachment_id}", status_code=204)
def remove_chat_attachment(
    attachment_id: str,
    settings: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> None:
    delete_chat_attachment(
        db, attachment_id=attachment_id, user=user, settings=settings
    )


@router.post("", response_model=ChatResponse)
async def chat(
    payload: ChatRequest,
    settings: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    workflow: WorkflowRunner = Depends(get_workflow),
) -> ChatResponse:
    if payload.conversation_id:
        conversation = get_conversation(db, payload.conversation_id)
        if conversation.project_id:
            project = require_project_access(db, user, conversation.project_id)
        else:
            project = resolve_project(
                db, user, project_id=payload.project_id, workspace=payload.workspace
            )
            conversation.project_id = project.id
            db.commit()
    else:
        project = resolve_project(
            db, user, project_id=payload.project_id, workspace=payload.workspace
        )
        conversation = create_conversation(
            db,
            title=payload.message,
            workspace=payload.workspace,
            task_mode=payload.task_mode,
            project_id=project.id,
        )

    attachment_contexts = resolve_chat_attachments(
        db,
        user=user,
        project_id=project.id,
        conversation_id=conversation.id,
        attachment_ids=payload.attachment_ids,
        settings=settings,
    )
    user_metadata = (
        {
            "attachments": [
                {
                    "id": item["id"],
                    "filename": item["filename"],
                    "destination": item["destination"],
                }
                for item in attachment_contexts
            ]
        }
        if attachment_contexts
        else None
    )
    add_message(
        db,
        conversation,
        role="user",
        content=payload.message,
        task_mode=payload.task_mode,
        metadata=user_metadata,
    )

    history = history_for_llm(conversation)
    if history and history[-1]["role"] == "user" and history[-1]["content"] == payload.message:
        history = history[:-1]

    result = await workflow.run(
        user_message=payload.message,
        task_mode=payload.task_mode,
        history=history,
        project_ids=[project.id],
        user_id=user.id,
        attachments=attachment_contexts,
        db=db,
        project=project,
        user=user,
        conversation_id=conversation.id,
    )

    metadata = {
        "intent": result.intent,
        "project_id": project.id,
        "tool_executions": [item.model_dump(mode="json") for item in result.tool_executions],
        "citations": [item.model_dump(mode="json") for item in result.citations],
        "followups": result.followups,
        "warnings": result.warnings,
        "demo_mode": result.demo_mode,
        "llm_mode": result.llm_mode,
    }
    if result.github_proposal is not None:
        metadata["github_proposal"] = result.github_proposal.model_dump(mode="json")
    if attachment_contexts:
        metadata["attachments"] = [
            {
                "id": item["id"],
                "filename": item["filename"],
                "file_type": item["file_type"],
                "destination": item["destination"],
            }
            for item in attachment_contexts
        ]
    filename = _document_filename(result.answer, result.intent)
    if filename:
        metadata["filename"] = filename
    assistant = add_message(
        db,
        conversation,
        role="assistant",
        content=result.answer,
        task_mode=result.task_mode,
        metadata=metadata,
    )

    assistant_schema = message_to_schema(assistant)
    return ChatResponse(
        conversation_id=conversation.id,
        conversation_title=conversation.title,
        task_mode=result.task_mode,
        message=ChatMessage(
            id=assistant_schema.id,
            role=assistant_schema.role,
            content=assistant_schema.content,
            task_mode=assistant_schema.task_mode,
            metadata=assistant_schema.metadata,
            created_at=iso(assistant.created_at),
        ),
        tool_executions=result.tool_executions,
        citations=result.citations,
        followups=result.followups,
        warnings=result.warnings,
        demo_mode=result.demo_mode,
        llm_mode=result.llm_mode,
    )
