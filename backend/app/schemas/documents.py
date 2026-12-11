from typing import Literal

from pydantic import BaseModel, Field

DocumentStatus = Literal[
    "uploaded",
    "processing",
    "indexed",
    "sync_pending",
    "failed",
]
DocumentSource = Literal["upload", "github"]


class DocumentInfo(BaseModel):
    source_id: str
    project_id: str | None = None
    filename: str
    file_type: str
    source: DocumentSource = "upload"
    status: DocumentStatus = "indexed"
    storage_status: str = "stored"
    index_status: str = "indexed"
    chunks: int = 0
    pages: int | None = None
    size_bytes: int = 0
    version: int = 1
    uploaded_at: str | None = None
    updated_at: str | None = None
    indexed_at: str | None = None
    error_message: str | None = None
    github_repo: str | None = None
    github_branch: str | None = None
    github_path: str | None = None
    github_sha: str | None = None
    github_blob_sha: str | None = None
    github_error: str | None = None
    embedding_backend: str = "gemini"


class DocumentStatusCounts(BaseModel):
    uploaded: int = 0
    processing: int = 0
    indexed: int = 0
    sync_pending: int = 0
    failed: int = 0


class DocumentListResponse(BaseModel):
    items: list[DocumentInfo] = Field(default_factory=list)
    total: int = 0
    project_id: str | None = None
    status_counts: DocumentStatusCounts = Field(default_factory=DocumentStatusCounts)
    embedding_backend: str = "gemini"
    demo_mode: bool = False


class IngestResponse(BaseModel):
    document: DocumentInfo
    duplicate: bool = False
    message: str = "Document indexed."
    demo_mode: bool = False


class BatchIngestResponse(BaseModel):
    items: list[IngestResponse] = Field(default_factory=list)
    total: int = 0
    failed: int = 0
    errors: list[str] = Field(default_factory=list)
    demo_mode: bool = False


class DocumentDownloadInfo(BaseModel):
    filename: str
    media_type: str
