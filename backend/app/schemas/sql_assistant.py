from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class SQLResult(BaseModel):
    columns: list[str] = []
    rows: list[dict[str, Any]] = []
    affected_rows: int = 0
    execution_ms: int = 0


class SQLInspectionInfo(BaseModel):
    sql: str
    operation: str
    is_read_only: bool
    requires_confirmation: bool
    destructive: bool
    valid: bool = True
    error: str | None = None


class SQLPreviewResponse(BaseModel):
    inspection: SQLInspectionInfo
    result: SQLResult | None = None
    approval_id: str | None = None
    backup_available: bool = False
    message: str


class SQLExecuteRequest(BaseModel):
    sql: str = Field(min_length=1, max_length=100_000)
    parameters: dict[str, Any] = {}
    approval_id: str | None = None
    allow_full_table: bool = False


class SQLGenerateRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=10_000)


class SQLAskRequest(SQLGenerateRequest):
    execute_select: bool = True


class SQLApproveRequest(BaseModel):
    approval_id: str


class SQLScriptRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120, pattern=r"^[A-Za-z][A-Za-z0-9_ -]*$")
    description: str = Field(default="", max_length=1000)
    sql_text: str = Field(min_length=1, max_length=100_000)


class SQLRestoreRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=255)


class SQLAssistantResponse(BaseModel):
    intent: str
    message: str
    sql: str | None = None
    inspection: SQLInspectionInfo | None = None
    result: SQLResult | None = None
    approval_id: str | None = None
    demo_mode: bool = True
