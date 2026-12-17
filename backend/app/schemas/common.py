from typing import Any, Literal

from pydantic import BaseModel, Field

TaskMode = Literal[
    "auto",
    "project_docs",
    "code_assistant",
    "incident",
    "tests",
    "documentation",
    "reports",
    "converter",
]

ToolName = Literal[
    "search_project_docs",
    "analyze_code",
    "investigate_api_failure",
    "generate_unit_tests",
    "generate_documentation",
    "generate_engineering_report",
    "convert_file",
]


class Citation(BaseModel):
    source_id: str
    project_id: str | None = None
    filename: str
    page: int | None = None
    section: str | None = None
    chunk_index: int | None = None
    excerpt: str
    score: float = 0.0
    embedding_backend: str = "gemini"


class ToolExecution(BaseModel):
    tool: str
    status: Literal["success", "error", "skipped"]
    summary: str = ""
    duration_ms: int = 0
    error: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    app: str
    version: str
    environment: str
    llm_mode: str
    llm_configured: bool
    llm_provider: str = ""
    llm_providers: list[dict[str, Any]] = Field(default_factory=list)
    embedding_backend: str = "unconfigured"
    embedding_model: str = ""
    embedding_dimensions: int = 0
    demo_mode: bool
    database: str
    vector_store: str
