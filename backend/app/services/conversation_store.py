import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import NotFoundError
from app.models.conversation import Conversation, Message, utcnow
from app.schemas.conversations import (
    ConversationDetail,
    ConversationMessage,
    ConversationSummary,
)


def iso(value: datetime | None) -> str:
    if value is None:
        return ""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()


def derive_title(text: str, fallback: str = "New conversation") -> str:
    cleaned = " ".join(text.strip().split())
    if not cleaned:
        return fallback
    if len(cleaned) <= 60:
        return cleaned
    return cleaned[:57].rstrip() + "..."


def create_conversation(
    db: Session,
    *,
    title: str,
    workspace: str,
    task_mode: str,
    project_id: str | None = None,
) -> Conversation:
    conversation = Conversation(
        title=derive_title(title),
        workspace=workspace,
        task_mode=task_mode,
        project_id=project_id,
    )
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return conversation


def get_conversation(db: Session, conversation_id: str) -> Conversation:
    statement = (
        select(Conversation)
        .where(Conversation.id == conversation_id)
        .options(selectinload(Conversation.messages))
    )
    conversation = db.execute(statement).scalar_one_or_none()
    if conversation is None:
        raise NotFoundError("Conversation not found.")
    return conversation


def list_conversations(
    db: Session,
    *,
    search: str | None = None,
    workspace: str | None = None,
    project_id: str | None = None,
) -> list[Conversation]:
    statement = (
        select(Conversation)
        .options(selectinload(Conversation.messages))
        .order_by(Conversation.updated_at.desc())
    )
    if project_id:
        statement = statement.where(Conversation.project_id == project_id)
    if workspace:
        statement = statement.where(Conversation.workspace == workspace)
    if search:
        statement = statement.where(Conversation.title.ilike(f"%{search.strip()}%"))
    return list(db.execute(statement).scalars().all())


def add_message(
    db: Session,
    conversation: Conversation,
    *,
    role: str,
    content: str,
    task_mode: str,
    metadata: dict[str, Any] | None = None,
) -> Message:
    message = Message(
        conversation_id=conversation.id,
        role=role,
        content=content,
        task_mode=task_mode,
        metadata_json=json.dumps(metadata or {}, ensure_ascii=True, default=str),
    )
    db.add(message)
    conversation.updated_at = utcnow()
    if role == "user":
        conversation.task_mode = task_mode
        if conversation.title in ("", "New conversation"):
            conversation.title = derive_title(content)
    db.commit()
    db.refresh(message)
    return message


def rename_conversation(db: Session, conversation_id: str, title: str) -> Conversation:
    conversation = get_conversation(db, conversation_id)
    conversation.title = title
    conversation.updated_at = utcnow()
    db.commit()
    db.refresh(conversation)
    return conversation


def delete_conversation(db: Session, conversation_id: str) -> None:
    conversation = get_conversation(db, conversation_id)
    db.delete(conversation)
    db.commit()


def message_to_schema(message: Message) -> ConversationMessage:
    try:
        metadata = json.loads(message.metadata_json or "{}")
    except json.JSONDecodeError:
        metadata = {}
    return ConversationMessage(
        id=message.id,
        role=message.role,
        content=message.content,
        task_mode=message.task_mode,
        metadata=metadata,
        created_at=iso(message.created_at),
    )


def conversation_to_summary(conversation: Conversation, *, include_messages: bool = False) -> ConversationSummary:
    messages = list(conversation.messages)
    preview = None
    if messages:
        last = messages[-1]
        preview = last.content.strip().replace("\n", " ")[:140]
    kwargs = {
        "id": conversation.id,
        "title": conversation.title,
        "project_id": conversation.project_id,
        "workspace": conversation.workspace,
        "task_mode": conversation.task_mode,
        "preview": preview,
        "message_count": len(messages),
        "created_at": iso(conversation.created_at),
        "updated_at": iso(conversation.updated_at),
    }
    if include_messages:
        return ConversationDetail(
            **kwargs,
            messages=[message_to_schema(message) for message in messages],
        )
    return ConversationSummary(**kwargs)


def conversation_to_detail(conversation: Conversation) -> ConversationDetail:
    detail = conversation_to_summary(conversation, include_messages=True)
    assert isinstance(detail, ConversationDetail)
    return detail


def history_for_llm(conversation: Conversation, *, limit: int = 12) -> list[dict[str, str]]:
    messages = list(conversation.messages)[-limit:]
    return [{"role": message.role, "content": message.content} for message in messages]
