from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.documents import DocumentInfo

AttachmentDestination = Literal["temporary", "project", "github"]
AttachmentStatus = Literal["processing", "ready", "indexed", "failed"]


class ChatAttachmentInfo(BaseModel):
    id: str
    filename: str
    file_type: str
    size_bytes: int = 0
    project_id: str
    project_name: str = ""
    destination: AttachmentDestination = "temporary"
    status: AttachmentStatus = "ready"
    document: DocumentInfo | None = None
    duplicate: bool = False
    message: str = ""
    error_message: str | None = None
    expires_at: str | None = None
    github_repo: str | None = None
    github_branch: str | None = None
    github_path: str | None = None
    github_commit_sha: str | None = None
    github_error: str | None = None
    created_at: str | None = None


class ChatAttachmentListResponse(BaseModel):
    items: list[ChatAttachmentInfo] = Field(default_factory=list)
    total: int = 0


class ChatAttachmentOptions(BaseModel):
    project_id: str
    project_name: str
    project_slug: str
    github_connected: bool = False
    github_repo: str | None = None
    github_branch: str | None = None
    allowed_extensions: list[str] = Field(default_factory=list)
    max_upload_mb: int = 20
    temporary_retention_hours: int = 24
