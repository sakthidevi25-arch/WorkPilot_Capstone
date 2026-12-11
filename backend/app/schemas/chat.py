from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import Citation, TaskMode, ToolExecution


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=20_000)
    conversation_id: str | None = None
    task_mode: TaskMode = "auto"
    workspace: str = Field(default="WorkPilot Capstone", min_length=1, max_length=80)
    project_id: str | None = None
    attachment_ids: list[str] = Field(default_factory=list, max_length=10)

    @field_validator("message")
    @classmethod
    def message_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Message cannot be blank.")
        return value.strip()


class ChatMessage(BaseModel):
    id: str
    role: str
    content: str
    task_mode: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: str


class ChatResponse(BaseModel):
    conversation_id: str
    conversation_title: str
    task_mode: str
    message: ChatMessage
    tool_executions: list[ToolExecution] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    followups: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    demo_mode: bool = False
    llm_mode: str = "live"
