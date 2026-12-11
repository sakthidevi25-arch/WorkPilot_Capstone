from typing import Any

from pydantic import BaseModel, Field, field_validator


class ConversationSummary(BaseModel):
    id: str
    title: str
    project_id: str | None = None
    workspace: str
    task_mode: str
    preview: str | None = None
    message_count: int = 0
    created_at: str
    updated_at: str


class ConversationMessage(BaseModel):
    id: str
    role: str
    content: str
    task_mode: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: str


class ConversationDetail(ConversationSummary):
    messages: list[ConversationMessage] = Field(default_factory=list)


class ConversationListResponse(BaseModel):
    items: list[ConversationSummary] = Field(default_factory=list)
    total: int = 0


class RenameConversationRequest(BaseModel):
    title: str = Field(min_length=1, max_length=120)

    @field_validator("title")
    @classmethod
    def title_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Title cannot be blank.")
        return value.strip()
