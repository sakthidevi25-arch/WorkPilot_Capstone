import asyncio
from pathlib import Path

from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_current_user, get_workflow
from app.core.config import Settings
from app.core.errors import AppError, NotFoundError, ValidationAppError
from app.models.db import get_db
from app.models.knowledge import User
from app.rag.chunking import ALLOWED_EXTENSIONS_LABEL, is_supported
from app.rag.vectorstore import delete_document as delete_legacy_vectors
from app.schemas.documents import DocumentListResponse, IngestResponse
from app.services.document_registry import (
    create_document_from_bytes,
    delete_document_record,
    document_to_schema,
    get_document,
    list_project_documents,
    status_counts,
)
from app.services.identity import resolve_project
from app.workflows.graph import WorkflowRunner

router = APIRouter(prefix="/api/documents", tags=["documents"])


@router.get("", response_model=DocumentListResponse)
def get_documents(
    settings: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> DocumentListResponse:
    project = resolve_project(db, user)
    documents = list_project_documents(db, project.id)
    items = [
        document_to_schema(document, embedding_backend=settings.embedding_backend)
        for document in documents
    ]
    return DocumentListResponse(
        items=items,
        total=len(items),
        project_id=project.id,
        status_counts=status_counts(documents),
        embedding_backend=settings.embedding_backend,
        demo_mode=settings.is_mock,
    )


@router.post("/upload", response_model=IngestResponse)
async def upload_document(
    file: UploadFile = File(...),
    settings: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    workflow: WorkflowRunner = Depends(get_workflow),
) -> IngestResponse:
    filename = Path(file.filename or "").name
    if not filename:
        raise ValidationAppError("A filename is required.")
    if not is_supported(filename):
        raise AppError(
            f"Unsupported file type. Allowed types: {ALLOWED_EXTENSIONS_LABEL}.",
            status_code=415,
            code="unsupported_file_type",
        )

    content = await file.read()
    project = resolve_project(db, user)
    document, duplicate = create_document_from_bytes(
        db,
        project=project,
        user=user,
        filename=filename,
        content=content,
        settings=settings,
        embeddings=workflow.embeddings,
    )
    info = document_to_schema(document, embedding_backend=settings.embedding_backend)
    if document.status == "failed":
        message = f"{document.filename} was stored but could not be indexed: {document.error_message}"
    elif duplicate:
        message = "This exact file is already indexed; the existing document was reused."
    else:
        message = f"Indexed {document.chunks} chunk(s) from {document.filename}."
    return IngestResponse(
        document=info,
        duplicate=duplicate,
        message=message,
        demo_mode=settings.is_mock,
    )


@router.delete("/{source_id}", status_code=204)
def remove_document(
    source_id: str,
    settings: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> None:
    project = resolve_project(db, user)
    try:
        document = get_document(db, project.id, source_id)
    except NotFoundError:
        delete_legacy_vectors(source_id, settings, project_id=project.id)
        return
    delete_document_record(db, document=document, settings=settings, user=user)
