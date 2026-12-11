from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class UserInfo(BaseModel):
    id: str
    email: str
    display_name: str
    role: Literal["admin", "member"] = "member"


class ProjectInfo(BaseModel):
    id: str
    name: str
    slug: str
    description: str = ""
    role: str = "viewer"
    document_count: int = 0
    indexed_count: int = 0
    github_connected: bool = False
    created_at: str | None = None
    updated_at: str | None = None


class ProjectListResponse(BaseModel):
    items: list[ProjectInfo] = Field(default_factory=list)
    total: int = 0


class CreateProjectRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=1000)
    slug: str | None = Field(default=None, max_length=120)

    @field_validator("name")
    @classmethod
    def name_not_blank(cls, value: str) -> str:
        cleaned = " ".join(value.strip().split())
        if not cleaned:
            raise ValueError("Project name cannot be blank.")
        return cleaned


class GitHubValidationCheck(BaseModel):
    name: str
    status: Literal["passed", "failed", "skipped", "warning"]
    detail: str = ""
    command: str | None = None


class GitHubConfigRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    repo_full_name: str = Field(min_length=3, max_length=255)
    branch: str = Field(default="main", min_length=1, max_length=120)
    root_path: str = Field(default="", max_length=512)
    token: str | None = Field(default=None, max_length=500)
    enabled: bool = True
    validate_connection: bool = Field(default=False, alias="validate")

    @field_validator("repo_full_name")
    @classmethod
    def repo_format(cls, value: str) -> str:
        cleaned = value.strip().strip("/")
        parts = cleaned.split("/")
        if len(parts) != 2 or not all(parts):
            raise ValueError("Repository must use the owner/name format.")
        return cleaned

    @field_validator("branch", "root_path")
    @classmethod
    def clean_path(cls, value: str) -> str:
        return value.strip().strip("/")


class GitHubConfigInfo(BaseModel):
    connected: bool = False
    repo_full_name: str | None = None
    branch: str | None = None
    root_path: str | None = None
    account: str | None = None
    enabled: bool = False
    token_configured: bool = False
    validated: bool = False
    validation_status: Literal["unverified", "validated", "failed"] = "unverified"
    last_validated_at: str | None = None
    last_validation_error: str | None = None
    permissions: dict[str, bool] = Field(default_factory=dict)
    last_synced_at: str | None = None
    last_commit_sha: str | None = None
    last_error: str | None = None


class GitHubValidationRequest(BaseModel):
    repo_full_name: str | None = Field(default=None, min_length=3, max_length=255)
    branch: str | None = Field(default=None, min_length=1, max_length=120)
    root_path: str | None = Field(default=None, max_length=512)
    token: str | None = Field(default=None, max_length=500)

    @field_validator("repo_full_name")
    @classmethod
    def validation_repo_format(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().strip("/")
        if len(cleaned.split("/")) != 2 or not all(cleaned.split("/")):
            raise ValueError("Repository must use the owner/name format.")
        return cleaned

    @field_validator("branch", "root_path")
    @classmethod
    def validation_clean_path(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip().strip("/")


class GitHubValidationResponse(BaseModel):
    valid: bool
    status: Literal["validated", "failed"]
    message: str
    error_code: str | None = None
    repo_full_name: str | None = None
    account: str | None = None
    branch: str | None = None
    default_branch: str | None = None
    root_path: str | None = None
    permissions: dict[str, bool] = Field(default_factory=dict)
    checks: list[GitHubValidationCheck] = Field(default_factory=list)
    last_validated_at: str | None = None


class GitHubSyncResponse(BaseModel):
    status: Literal["completed", "failed"]
    added: int = 0
    updated: int = 0
    unchanged: int = 0
    deleted: int = 0
    failed: int = 0
    commit_sha: str | None = None
    message: str = ""
    errors: list[str] = Field(default_factory=list)


class GitHubCodeConnection(BaseModel):
    connected: bool = False
    enabled: bool = False
    repo_full_name: str | None = None
    branch: str | None = None
    root_path: str | None = None
    account: str | None = None
    token_configured: bool = False
    validated: bool = False
    validation_status: Literal["unverified", "validated", "failed"] = "unverified"
    last_validated_at: str | None = None
    demo_mode: bool = False


class GitHubRepositoryInfo(BaseModel):
    full_name: str
    name: str
    default_branch: str = "main"
    private: bool = False
    html_url: str | None = None
    configured: bool = False


class GitHubRepositoryListResponse(BaseModel):
    items: list[GitHubRepositoryInfo] = Field(default_factory=list)
    total: int = 0
    configured_repo: str | None = None
    configured_branch: str | None = None


class GitHubBranchInfo(BaseModel):
    name: str
    commit_sha: str | None = None
    protected: bool = False


class GitHubBranchListResponse(BaseModel):
    items: list[GitHubBranchInfo] = Field(default_factory=list)
    total: int = 0
    default_branch: str | None = None


class GitHubCodeEntry(BaseModel):
    name: str
    path: str
    type: Literal["file", "dir"] = "file"
    size_bytes: int = 0
    sha: str | None = None


class GitHubCodeDirectoryResponse(BaseModel):
    repo_full_name: str
    branch: str
    path: str = ""
    items: list[GitHubCodeEntry] = Field(default_factory=list)
    total: int = 0
    search: str | None = None
    truncated: bool = False


class GitHubCodeFileResponse(BaseModel):
    repo_full_name: str
    branch: str
    path: str
    name: str
    language: str
    content: str
    sha: str
    commit_sha: str
    size_bytes: int
    line_count: int
    encoding: str
    newline: str
    truncated: bool = False


class GitHubCodeProposalRequest(BaseModel):
    repo_full_name: str = Field(min_length=3, max_length=255)
    branch: str = Field(min_length=1, max_length=120)
    path: str = Field(min_length=1, max_length=1024)
    instruction: str = Field(min_length=3, max_length=4000)
    conversation_id: str | None = Field(default=None, max_length=36)
    parent_id: str | None = Field(default=None, max_length=36)
    create_new: bool = False

    @field_validator("repo_full_name")
    @classmethod
    def proposal_repo_format(cls, value: str) -> str:
        cleaned = value.strip().strip("/")
        if len(cleaned.split("/")) != 2:
            raise ValueError("Repository must use the owner/name format.")
        return cleaned

    @field_validator("branch", "path")
    @classmethod
    def proposal_path_clean(cls, value: str) -> str:
        return value.strip().lstrip("/")

    @field_validator("instruction")
    @classmethod
    def instruction_clean(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Describe the code change you want.")
        return cleaned


class GitHubCodeProposalInfo(BaseModel):
    id: str
    project_id: str
    conversation_id: str | None = None
    parent_id: str | None = None
    repo_full_name: str
    base_branch: str
    file_path: str
    language: str
    instruction: str
    original_content: str
    proposed_content: str
    diff: str
    explanation: str
    change_summary: list[str] = Field(default_factory=list)
    validation_results: list[GitHubValidationCheck] = Field(default_factory=list)
    status: Literal["proposed", "committed", "rejected", "conflict"] = "proposed"
    encoding: str = "utf-8"
    newline: str = "LF"
    base_blob_sha: str
    base_commit_sha: str
    is_new_file: bool = False
    feature_branch: str | None = None
    commit_sha: str | None = None
    commit_url: str | None = None
    file_url: str | None = None
    pr_url: str | None = None
    pr_number: int | None = None
    pr_error: str | None = None
    review_note: str | None = None
    conflict_detail: str | None = None
    added_lines: int = 0
    removed_lines: int = 0
    changed_lines: int = 0
    created_at: str
    updated_at: str | None = None
    committed_at: str | None = None


class GitHubCodeProposalListResponse(BaseModel):
    items: list[GitHubCodeProposalInfo] = Field(default_factory=list)
    total: int = 0


class GitHubCodeCommitRequest(BaseModel):
    commit_message: str | None = Field(default=None, max_length=240)
    create_pull_request: bool = False
    pr_title: str | None = Field(default=None, max_length=160)
    pr_body: str | None = Field(default=None, max_length=4000)


class GitHubCodeRejectRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=1000)


class AuditEntry(BaseModel):
    id: str
    action: str
    resource_type: str = ""
    resource_id: str | None = None
    detail: str = ""
    user_email: str | None = None
    created_at: str


class AuditListResponse(BaseModel):
    items: list[AuditEntry] = Field(default_factory=list)
    total: int = 0
