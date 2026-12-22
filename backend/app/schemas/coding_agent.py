from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.knowledge import GitHubValidationCheck


def _clean_repo(value: str) -> str:
    cleaned = value.strip().strip("/")
    if len(cleaned.split("/")) != 2 or not all(cleaned.split("/")):
        raise ValueError("Repository must use the owner/name format.")
    return cleaned


class CodingAgentConnectionInfo(BaseModel):
    token_configured: bool = False
    repo_full_name: str | None = None
    branch: str | None = None
    source: Literal["stored", "env", "none"] = "none"
    demo_mode: bool = False


class CodingAgentConnectionRequest(BaseModel):
    token: str | None = Field(default=None, max_length=500)
    repo_full_name: str | None = Field(default=None, max_length=255)
    branch: str | None = Field(default=None, max_length=120)

    @field_validator("repo_full_name")
    @classmethod
    def connection_repo_format(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _clean_repo(value)


class CodingAgentImportRequest(BaseModel):
    repo_full_name: str = Field(min_length=3, max_length=255)
    branch: str = Field(default="main", min_length=1, max_length=120)

    @field_validator("repo_full_name")
    @classmethod
    def import_repo_format(cls, value: str) -> str:
        return _clean_repo(value)

    @field_validator("branch")
    @classmethod
    def import_branch_clean(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Select a Git branch.")
        return cleaned


class CodingAgentLastExport(BaseModel):
    feature_branch: str
    commit_sha: str | None = None
    commit_url: str | None = None
    pr_url: str | None = None
    exported_at: str


class CodingAgentWorkspaceInfo(BaseModel):
    id: str
    repo_full_name: str
    branch: str
    commit_sha: str
    created_at: str
    updated_at: str
    file_count: int = 0
    changed_count: int = 0
    last_export: CodingAgentLastExport | None = None


class CodingAgentWorkspaceListResponse(BaseModel):
    items: list[CodingAgentWorkspaceInfo] = Field(default_factory=list)
    total: int = 0


class CodingAgentFileInfo(BaseModel):
    path: str
    name: str
    language: str
    size_bytes: int = 0
    changed: bool = False


class CodingAgentFileListResponse(BaseModel):
    workspace_id: str
    items: list[CodingAgentFileInfo] = Field(default_factory=list)
    total: int = 0
    changed: int = 0


class CodingAgentFileResponse(BaseModel):
    workspace_id: str
    path: str
    name: str
    language: str
    content: str
    original_content: str
    changed: bool = False
    encoding: str = "utf-8"
    newline: str = "LF"
    size_bytes: int = 0
    line_count: int = 0


class CodingAgentEditRequest(BaseModel):
    path: str = Field(min_length=1, max_length=1024)
    instruction: str | None = Field(default=None, max_length=4000)
    proposed_content: str | None = Field(default=None, max_length=200_000)
    explanation: str | None = Field(default=None, max_length=1000)

    @field_validator("path")
    @classmethod
    def edit_path_clean(cls, value: str) -> str:
        cleaned = value.strip().lstrip("/")
        if not cleaned:
            raise ValueError("Select a file in the workspace.")
        return cleaned

    @model_validator(mode="after")
    def edit_requires_change(self) -> "CodingAgentEditRequest":
        has_manual = self.proposed_content is not None
        has_instruction = bool((self.instruction or "").strip())
        if not has_manual and not has_instruction:
            raise ValueError("Provide an instruction for the AI or proposed file content.")
        if has_instruction and len((self.instruction or "").strip()) < 3:
            raise ValueError("Describe the code change in at least 3 characters.")
        return self


class CodingAgentEditProposalInfo(BaseModel):
    id: str
    workspace_id: str
    path: str
    language: str
    instruction: str
    source: Literal["ai", "manual"]
    explanation: str = ""
    original_content: str
    proposed_content: str
    diff: str = ""
    added_lines: int = 0
    removed_lines: int = 0
    changed_lines: int = 0
    validation_results: list[GitHubValidationCheck] = Field(default_factory=list)
    status: Literal["proposed", "applied", "rejected"] = "proposed"
    review_note: str | None = None
    created_at: str = ""
    applied_at: str | None = None


class CodingAgentExportRequest(BaseModel):
    commit_message: str | None = Field(default=None, max_length=240)
    branch: str | None = Field(default=None, max_length=120)
    create_pull_request: bool = True

    @field_validator("branch")
    @classmethod
    def export_branch_clean(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class CodingAgentChangeInfo(BaseModel):
    path: str
    status: Literal["modified", "added", "deleted"] = "modified"
    diff: str = ""
    added_lines: int = 0
    removed_lines: int = 0
    changed_lines: int = 0
    truncated: bool = False


class CodingAgentExportPreview(BaseModel):
    approval_id: str | None = None
    workspace_id: str
    repo_full_name: str
    base_branch: str
    feature_branch: str
    create_pull_request: bool = True
    commit_message: str = ""
    changes: list[CodingAgentChangeInfo] = Field(default_factory=list)
    message: str = ""


class CodingAgentExportResult(BaseModel):
    approval_id: str | None = None
    workspace_id: str
    repo_full_name: str
    base_branch: str
    feature_branch: str
    commit_sha: str | None = None
    commit_url: str | None = None
    pr_url: str | None = None
    pr_number: int | None = None
    pr_error: str | None = None
    files: list[str] = Field(default_factory=list)
    file_commit_shas: dict[str, str] = Field(default_factory=dict)
    message: str = ""


class CodingAgentApproveRequest(BaseModel):
    approval_id: str = Field(min_length=1, max_length=64)


class CodingAgentRejectRequest(BaseModel):
    approval_id: str = Field(min_length=1, max_length=64)
    reason: str | None = Field(default=None, max_length=1000)


class CodingAgentPendingInfo(BaseModel):
    id: str
    kind: Literal["edit", "export"]
    workspace_id: str
    status: str
    summary: str = ""
    created_at: str = ""


class CodingAgentPendingListResponse(BaseModel):
    items: list[CodingAgentPendingInfo] = Field(default_factory=list)
    total: int = 0


class CodingAgentHistoryItem(BaseModel):
    id: str
    user_email: str
    workspace_id: str
    operation: str
    status: str
    path: str = ""
    detail: str = ""
    created_at: str


class CodingAgentHistoryResponse(BaseModel):
    items: list[CodingAgentHistoryItem] = Field(default_factory=list)
    total: int = 0


class CodingAgentResponse(BaseModel):
    intent: str
    message: str
    approval_id: str | None = None
    workspace: CodingAgentWorkspaceInfo | None = None
    edit: CodingAgentEditProposalInfo | None = None
    file: CodingAgentFileResponse | None = None
    export_preview: CodingAgentExportPreview | None = None
    export_result: CodingAgentExportResult | None = None
    demo_mode: bool = True
