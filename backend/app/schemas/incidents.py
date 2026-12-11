from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

IncidentSeverity = Literal["Critical", "High", "Moderate", "Low"]
IncidentState = Literal["New", "In Progress", "On Hold", "Resolved", "Closed"]


class IncidentRecordInfo(BaseModel):
    id: str
    number: str
    short_description: str
    description: str = ""
    category: str = "Inquiry / Help"
    subcategory: str | None = None
    severity: str = "Moderate"
    priority: str = "3 - Moderate"
    state: str = "New"
    impact: str = "Medium"
    urgency: str = "Medium"
    assignment_group: str = "Service Desk"
    assigned_to: str | None = None
    caller: str = "System"
    cmdb_ci: str | None = None
    resolution_notes: str | None = None
    work_notes: str | None = None
    comments: str | None = None
    sla_breached: bool = False
    source: str = "excel"
    mode: str = "history"
    servicenow_sys_id: str | None = None
    servicenow_number: str | None = None
    source_file: str | None = None
    opened_at: str | None = None
    updated_at: str | None = None
    resolved_at: str | None = None
    created_at: str | None = None


class IncidentListResponse(BaseModel):
    items: list[IncidentRecordInfo] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 25
    pages: int = 0


class IncidentMetric(BaseModel):
    label: str
    value: int
    hint: str = ""


class IncidentChartPoint(BaseModel):
    label: str
    value: int


class IncidentTrendPoint(BaseModel):
    date: str
    opened: int
    resolved: int


class IncidentDashboardResponse(BaseModel):
    metrics: list[IncidentMetric] = Field(default_factory=list)
    by_severity: list[IncidentChartPoint] = Field(default_factory=list)
    by_priority: list[IncidentChartPoint] = Field(default_factory=list)
    by_state: list[IncidentChartPoint] = Field(default_factory=list)
    by_group: list[IncidentChartPoint] = Field(default_factory=list)
    trend: list[IncidentTrendPoint] = Field(default_factory=list)
    total: int = 0
    open_count: int = 0
    sla_breached: int = 0
    demo_mode: bool = False
    source_file: str | None = None


class SimilarIncident(BaseModel):
    number: str
    short_description: str
    description: str = ""
    category: str = ""
    severity: str = ""
    priority: str = ""
    state: str = ""
    assignment_group: str = ""
    resolution_notes: str | None = None
    similarity: float = 0.0


class IncidentAnalyzeRequest(BaseModel):
    short_description: str = Field(default="", max_length=255)
    description: str = Field(min_length=5, max_length=20000)
    caller: str | None = Field(default=None, max_length=120)
    category: str | None = Field(default=None, max_length=80)
    cmdb_ci: str | None = Field(default=None, max_length=160)
    assignment_group: str | None = Field(default=None, max_length=120)

    @field_validator("description")
    @classmethod
    def description_not_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Describe what happened.")
        return cleaned


class IncidentAnalysisResponse(BaseModel):
    short_description: str
    description: str
    category: str
    subcategory: str | None = None
    severity: str
    impact: str
    urgency: str
    priority: str
    assignment_group: str
    suggested_resolution: str
    suggested_work_notes: str
    reasoning: str
    similar_incidents: list[SimilarIncident] = Field(default_factory=list)
    demo_mode: bool = False
    provider: str = "deterministic"
    warnings: list[str] = Field(default_factory=list)


class SearchSimilarRequest(BaseModel):
    query: str = Field(min_length=3, max_length=5000)
    top_k: int = Field(default=3, ge=1, le=10)


class SearchSimilarResponse(BaseModel):
    items: list[SimilarIncident] = Field(default_factory=list)
    total: int = 0
    demo_mode: bool = False


class IncidentCreateRequest(BaseModel):
    short_description: str = Field(min_length=3, max_length=255)
    description: str = Field(min_length=5, max_length=20000)
    caller: str = Field(default="WorkPilot User", min_length=1, max_length=120)
    category: str = Field(default="Inquiry / Help", max_length=80)
    subcategory: str | None = Field(default=None, max_length=80)
    cmdb_ci: str | None = Field(default=None, max_length=160)
    severity: str = Field(default="Moderate", max_length=24)
    priority: str = Field(default="3 - Moderate", max_length=24)
    state: str = Field(default="New", max_length=24)
    impact: str = Field(default="Medium", max_length=24)
    urgency: str = Field(default="Medium", max_length=24)
    assignment_group: str = Field(default="Service Desk", max_length=120)
    assigned_to: str | None = Field(default=None, max_length=120)
    work_notes: str | None = Field(default=None, max_length=20000)
    comments: str | None = Field(default=None, max_length=20000)
    confirm: bool = False


class IncidentPreviewResponse(BaseModel):
    payload: dict[str, Any] = Field(default_factory=dict)
    mode: str = "mock"
    ready: bool = False
    message: str = ""
    warnings: list[str] = Field(default_factory=list)


class IncidentCreateResponse(BaseModel):
    incident: IncidentRecordInfo
    servicenow_created: bool = False
    servicenow_number: str | None = None
    message: str
    mode: str = "mock"
    demo_mode: bool = False
    warnings: list[str] = Field(default_factory=list)


class IncidentUpdateRequest(BaseModel):
    short_description: str | None = Field(default=None, min_length=3, max_length=255)
    description: str | None = Field(default=None, min_length=5, max_length=20000)
    category: str | None = Field(default=None, max_length=80)
    subcategory: str | None = Field(default=None, max_length=80)
    severity: str | None = Field(default=None, max_length=24)
    priority: str | None = Field(default=None, max_length=24)
    state: str | None = Field(default=None, max_length=24)
    impact: str | None = Field(default=None, max_length=24)
    urgency: str | None = Field(default=None, max_length=24)
    assignment_group: str | None = Field(default=None, max_length=120)
    assigned_to: str | None = Field(default=None, max_length=120)
    work_notes: str | None = Field(default=None, max_length=20000)
    comments: str | None = Field(default=None, max_length=20000)
    resolution_notes: str | None = Field(default=None, max_length=20000)


class IncidentUploadResponse(BaseModel):
    imported: int = 0
    updated: int = 0
    skipped: int = 0
    total: int = 0
    errors: list[str] = Field(default_factory=list)
    source_file: str | None = None
    demo_mode: bool = False


class IncidentConfigResponse(BaseModel):
    mode: str = "mock"
    servicenow_connected: bool = False
    instance_url: str | None = None
    auth_mode: str = "oauth"
    seed_file: str | None = None
    seed_loaded: bool = False
    record_count: int = 0
    demo_mode: bool = False
