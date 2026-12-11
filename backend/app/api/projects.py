import asyncio
from pathlib import Path

from fastapi import APIRouter, Depends, File, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_current_user, get_workflow
from app.core.config import Settings
from app.core.errors import AppError, ValidationAppError
from app.models.db import get_db
from app.models.knowledge import AuditLog, Project, User
from app.rag.chunking import ALLOWED_EXTENSIONS_LABEL, is_supported
from app.schemas.documents import (
    BatchIngestResponse,
    DocumentListResponse,
    IngestResponse,
)
from app.schemas.knowledge import (
    AuditEntry,
    AuditListResponse,
    CreateProjectRequest,
    GitHubConfigInfo,
    GitHubConfigRequest,
    GitHubSyncResponse,
    GitHubValidationRequest,
    GitHubValidationResponse,
    ProjectInfo,
    ProjectListResponse,
    UserInfo,
)
from app.services.document_registry import (
    create_document_from_bytes,
    delete_document_record,
    document_media_type,
    document_to_schema,
    get_document,
    list_project_documents,
    project_document_counts,
    reindex_document,
    safe_download_path,
    status_counts,
)
from app.services.github_sync import (
    get_integration,
    integration_to_info,
    remove_integration,
    save_integration,
    sync_project,
    validate_integration,
)
from app.services.identity import (
    accessible_projects,
    audit,
    create_project,
    project_role,
    require_admin,
    require_project_access,
    resolve_project,
    utcnow_iso,
)
from app.workflows.graph import WorkflowRunner

router = APIRouter(prefix="/api/projects", tags=["projects"])
users_router = APIRouter(prefix="/api/users", tags=["users"])


def _project_info(db: Session, project: Project, user: User) -> ProjectInfo:
    total, indexed = project_document_counts(db, project.id)
    return ProjectInfo(
        id=project.id,
        name=project.name,
        slug=project.slug,
        description=project.description,
        role=project_role(db, user, project.id) or "viewer",
        document_count=total,
        indexed_count=indexed,
        github_connected=(
            user.role == "admin" and get_integration(db, project.id) is not None
        ),
        created_at=utcnow_iso(project.created_at),
        updated_at=utcnow_iso(project.updated_at),
    )


@users_router.get("/me", response_model=UserInfo)
def me(user: User = Depends(get_current_user)) -> UserInfo:
    return UserInfo(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        role="admin" if user.role == "admin" else "member",
    )


@router.get("", response_model=ProjectListResponse)
def list_projects(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ProjectListResponse:
    projects = accessible_projects(db, user)
    items = [_project_info(db, project, user) for project in projects]
    return ProjectListResponse(items=items, total=len(items))


@router.post("", response_model=ProjectInfo, status_code=201)
def create_new_project(
    payload: CreateProjectRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ProjectInfo:
    project = create_project(
        db,
        user=user,
        name=payload.name,
        description=payload.description,
        slug=payload.slug,
    )
    return _project_info(db, project, user)


@router.get("/{project_id}", response_model=ProjectInfo)
def get_project(
    project_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ProjectInfo:
    project = require_project_access(db, user, project_id)
    return _project_info(db, project, user)


@router.get("/{project_id}/documents", response_model=DocumentListResponse)
def list_documents(
    project_id: str,
    status: str | None = Query(default=None, max_length=32),
    search: str | None = Query(default=None, max_length=200),
    settings: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> DocumentListResponse:
    require_project_access(db, user, project_id)
    documents = list_project_documents(db, project_id, status=status, search=search)
    items = [
        document_to_schema(document, embedding_backend=settings.embedding_backend)
        for document in documents
    ]
    all_documents = list_project_documents(db, project_id)
    return DocumentListResponse(
        items=items,
        total=len(items),
        project_id=project_id,
        status_counts=status_counts(all_documents),
        embedding_backend=settings.embedding_backend,
        demo_mode=settings.is_mock,
    )


@router.post("/{project_id}/documents/upload", response_model=BatchIngestResponse)
async def upload_documents(
    project_id: str,
    files: list[UploadFile] = File(...),
    settings: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    workflow: WorkflowRunner = Depends(get_workflow),
) -> BatchIngestResponse:
    project = require_project_access(db, user, project_id, minimum="editor")
    if not files:
        raise ValidationAppError("Select at least one file to upload.")
    if len(files) > 20:
        raise ValidationAppError("Upload at most 20 files at a time.")

    items: list[IngestResponse] = []
    errors: list[str] = []
    for upload in files:
        filename = Path(upload.filename or "").name
        if not filename:
            errors.append("A file without a filename was skipped.")
            continue
        if not is_supported(filename):
            errors.append(
                f"{filename}: unsupported type. Allowed: {ALLOWED_EXTENSIONS_LABEL}."
            )
            continue
        content = await upload.read()
        try:
            document, duplicate = create_document_from_bytes(
                db,
                project=project,
                user=user,
                filename=filename,
                content=content,
                settings=settings,
                embeddings=workflow.embeddings,
            )
        except AppError as exc:
            db.rollback()
            errors.append(f"{filename}: {exc.message}")
            continue
        except Exception:  # noqa: BLE001
            db.rollback()
            errors.append(f"{filename}: upload failed unexpectedly.")
            continue
        if document.status == "failed":
            message = (
                f"{document.filename} was stored but could not be indexed: "
                f"{document.error_message}"
            )
        elif duplicate:
            message = "This exact file is already indexed; the existing document was reused."
        else:
            message = f"Indexed {document.chunks} chunk(s) from {document.filename}."
        items.append(
            IngestResponse(
                document=document_to_schema(
                    document, embedding_backend=settings.embedding_backend
                ),
                duplicate=duplicate,
                message=message,
                demo_mode=settings.is_mock,
            )
        )

    return BatchIngestResponse(
        items=items,
        total=len(items),
        failed=len(errors),
        errors=errors,
        demo_mode=settings.is_mock,
    )


@router.delete("/{project_id}/documents/{document_id}", status_code=204)
def delete_document(
    project_id: str,
    document_id: str,
    settings: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> None:
    require_project_access(db, user, project_id, minimum="editor")
    document = get_document(db, project_id, document_id)
    delete_document_record(db, document=document, settings=settings, user=user)


@router.post(
    "/{project_id}/documents/{document_id}/reindex",
    response_model=IngestResponse,
)
async def reindex(
    project_id: str,
    document_id: str,
    settings: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    workflow: WorkflowRunner = Depends(get_workflow),
) -> IngestResponse:
    require_project_access(db, user, project_id, minimum="editor")
    document = get_document(db, project_id, document_id)
    document = reindex_document(
        db,
        document=document,
        settings=settings,
        embeddings=workflow.embeddings,
    )
    return IngestResponse(
        document=document_to_schema(
            document, embedding_backend=settings.embedding_backend
        ),
        duplicate=False,
        message=(
            f"Re-indexed {document.chunks} chunk(s) from {document.filename}."
            if document.status == "indexed"
            else f"Re-index failed: {document.error_message}"
        ),
        demo_mode=settings.is_mock,
    )


@router.get("/{project_id}/documents/{document_id}/download")
def download_document(
    project_id: str,
    document_id: str,
    settings: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> FileResponse:
    require_project_access(db, user, project_id)
    document = get_document(db, project_id, document_id)
    path = safe_download_path(document, settings)
    return FileResponse(
        path,
        filename=document.filename,
        media_type=document_media_type(document.filename),
    )


@router.get("/{project_id}/github", response_model=GitHubConfigInfo)
def get_github_config(
    project_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> GitHubConfigInfo:
    require_admin(user)
    require_project_access(db, user, project_id)
    return integration_to_info(get_integration(db, project_id))


@router.put("/{project_id}/github", response_model=GitHubConfigInfo)
def put_github_config(
    project_id: str,
    payload: GitHubConfigRequest,
    settings: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> GitHubConfigInfo:
    require_admin(user)
    project = require_project_access(db, user, project_id)
    integration = save_integration(
        db, project=project, user=user, payload=payload, settings=settings
    )
    return integration_to_info(integration)


@router.post("/{project_id}/github/validate", response_model=GitHubValidationResponse)
def validate_github_config(
    project_id: str,
    payload: GitHubValidationRequest,
    settings: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> GitHubValidationResponse:
    require_admin(user)
    project = require_project_access(db, user, project_id)
    return validate_integration(
        db, project=project, user=user, payload=payload, settings=settings
    )


@router.delete("/{project_id}/github", status_code=204)
def delete_github_config(
    project_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> None:
    require_admin(user)
    project = require_project_access(db, user, project_id)
    remove_integration(db, project=project, user=user)


@router.post("/{project_id}/github/sync", response_model=GitHubSyncResponse)
async def sync_github(
    project_id: str,
    settings: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    workflow: WorkflowRunner = Depends(get_workflow),
) -> GitHubSyncResponse:
    require_admin(user)
    project = require_project_access(db, user, project_id)
    return sync_project(
        db,
        project=project,
        user=user,
        settings=settings,
        embeddings=workflow.embeddings,
    )


@router.get("/{project_id}/activity", response_model=AuditListResponse)
def get_activity(
    project_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> AuditListResponse:
    require_project_access(db, user, project_id, minimum="owner")
    statement = (
        select(AuditLog, User.email)
        .outerjoin(User, User.id == AuditLog.user_id)
        .where(AuditLog.project_id == project_id)
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
    )
    rows = db.execute(statement).all()
    items = [
        AuditEntry(
            id=entry.id,
            action=entry.action,
            resource_type=entry.resource_type,
            resource_id=entry.resource_id,
            detail=entry.detail,
            user_email=email,
            created_at=utcnow_iso(entry.created_at) or "",
        )
        for entry, email in rows
    ]
    return AuditListResponse(items=items, total=len(items))
