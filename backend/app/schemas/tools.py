from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.common import Citation
from app.schemas.knowledge import GitHubCodeProposalInfo


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SearchProjectDocsInput(StrictModel):
    query: str = Field(min_length=1, max_length=2_000)
    top_k: int = Field(default=5, ge=1, le=10)

    @field_validator("query")
    @classmethod
    def query_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Query cannot be blank.")
        return value.strip()


class SearchProjectDocsOutput(BaseModel):
    query: str
    citations: list[Citation] = Field(default_factory=list)
    total: int = 0
    demo_mode: bool = False
    note: str = ""


class AnalyzeCodeInput(StrictModel):
    code: str = Field(min_length=1, max_length=60_000)
    language: str | None = Field(default=None, max_length=40)
    filename: str | None = Field(default=None, max_length=255)
    focus: str | None = Field(default=None, max_length=300)


class CodeIssue(BaseModel):
    severity: Literal["high", "medium", "low", "info"]
    category: str
    title: str
    description: str
    line: int | None = None
    confidence: Literal["confirmed", "potential"] = "potential"
    recommendation: str = ""


class AnalyzeCodeOutput(BaseModel):
    language: str = "unknown"
    summary: str
    issues: list[CodeIssue] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    error_handling_notes: list[str] = Field(default_factory=list)
    refactoring_suggestions: list[str] = Field(default_factory=list)
    explanation: str = ""
    citations: list[Citation] = Field(default_factory=list)
    demo_mode: bool = False


class ProposeGitHubEditInput(StrictModel):
    instruction: str = Field(min_length=3, max_length=4_000)
    path: str | None = Field(default=None, max_length=1_024)
    repo_full_name: str | None = Field(default=None, max_length=255)
    branch: str | None = Field(default=None, max_length=120)
    create_new: bool = False


class ProposeGitHubEditOutput(BaseModel):
    proposal: GitHubCodeProposalInfo
    committed: bool = False


class InvestigateApiFailureInput(StrictModel):
    endpoint: str | None = Field(default=None, max_length=500)
    method: str | None = Field(default=None, max_length=12)
    status_code: int | None = Field(default=None, ge=100, le=599)
    error_message: str | None = Field(default=None, max_length=4_000)
    stack_trace: str | None = Field(default=None, max_length=20_000)
    logs: str | None = Field(default=None, max_length=20_000)
    expected_behavior: str | None = Field(default=None, max_length=1_000)

    @model_validator(mode="after")
    def require_some_evidence(self) -> "InvestigateApiFailureInput":
        evidence = [self.status_code, self.error_message, self.stack_trace, self.logs]
        if not any(value not in (None, "") for value in evidence):
            raise ValueError(
                "Provide at least one piece of evidence: status code, error message, stack trace, or logs."
            )
        return self


class ApiFailureCause(BaseModel):
    cause: str
    confidence: Literal["likely", "possible", "unverified"] = "unverified"
    rationale: str = ""
    evidence: list[str] = Field(default_factory=list)


class InvestigateApiFailureOutput(BaseModel):
    summary: str
    evidence: list[str] = Field(default_factory=list)
    possible_causes: list[ApiFailureCause] = Field(default_factory=list)
    hypotheses: list[str] = Field(default_factory=list)
    diagnostics: list[str] = Field(default_factory=list)
    suggested_fix: str = ""
    validation_steps: list[str] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    demo_mode: bool = False


class GenerateUnitTestsInput(StrictModel):
    code: str = Field(min_length=1, max_length=60_000)
    language: str | None = Field(default=None, max_length=40)
    framework: Literal["auto", "xunit", "pytest"] = "auto"
    requirements: str | None = Field(default=None, max_length=2_000)


class GeneratedFile(BaseModel):
    path: str
    content: str


class GenerateUnitTestsOutput(BaseModel):
    language: str
    framework: str
    files: list[GeneratedFile] = Field(default_factory=list)
    coverage_gaps: list[str] = Field(default_factory=list)
    mocks_and_test_data: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    run_command: str = ""
    citations: list[Citation] = Field(default_factory=list)
    demo_mode: bool = False


class GenerateDocumentationInput(StrictModel):
    topic: str = Field(min_length=1, max_length=300)
    doc_type: Literal[
        "readme", "api", "deployment", "troubleshooting", "design", "rfc", "general"
    ] = "general"
    code: str | None = Field(default=None, max_length=60_000)
    context: str | None = Field(default=None, max_length=10_000)


class GenerateDocumentationOutput(BaseModel):
    doc_type: str
    title: str
    markdown: str
    citations: list[Citation] = Field(default_factory=list)
    demo_mode: bool = False


class GenerateEngineeringReportInput(StrictModel):
    question: str = Field(min_length=1, max_length=4_000)
    investigation: str | None = Field(default=None, max_length=20_000)
    evidence: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    next_steps: list[str] = Field(default_factory=list)
    conversation_context: str | None = Field(default=None, max_length=30_000)


class GenerateEngineeringReportOutput(BaseModel):
    title: str
    markdown: str
    citations: list[Citation] = Field(default_factory=list)
    demo_mode: bool = False


class ToolInfo(BaseModel):
    name: str
    description: str
    task_modes: list[str]
    input_schema: dict[str, Any]
    requires_llm: bool
    available: bool
    demo_mode: bool


class ToolListResponse(BaseModel):
    items: list[ToolInfo] = Field(default_factory=list)
