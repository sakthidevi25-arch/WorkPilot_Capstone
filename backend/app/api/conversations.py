from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.models.db import get_db
from app.models.knowledge import User
from app.schemas.conversations import (
    ConversationDetail,
    ConversationListResponse,
    RenameConversationRequest,
)
from app.services.conversation_store import (
    conversation_to_detail,
    conversation_to_summary,
    delete_conversation,
    get_conversation,
    list_conversations,
    rename_conversation,
)
from app.services.identity import accessible_projects, require_project_access

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


def _ensure_conversation_access(db: Session, user: User, conversation) -> None:
    if conversation.project_id:
        require_project_access(db, user, conversation.project_id)


@router.get("", response_model=ConversationListResponse)
def get_conversations(
    search: str | None = Query(default=None, max_length=120),
    workspace: str | None = Query(default=None, max_length=80),
    project_id: str | None = Query(default=None, max_length=36),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ConversationListResponse:
    if project_id:
        require_project_access(db, user, project_id)
    conversations = list_conversations(
        db, search=search, workspace=workspace, project_id=project_id
    )
    if user.role != "admin":
        allowed = {project.id for project in accessible_projects(db, user)}
        conversations = [
            conversation
            for conversation in conversations
            if conversation.project_id in allowed
        ]
    items = [conversation_to_summary(conversation) for conversation in conversations]
    return ConversationListResponse(items=items, total=len(items))


@router.get("/{conversation_id}", response_model=ConversationDetail)
def get_conversation_by_id(
    conversation_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ConversationDetail:
    conversation = get_conversation(db, conversation_id)
    _ensure_conversation_access(db, user, conversation)
    return conversation_to_detail(conversation)


@router.patch("/{conversation_id}", response_model=ConversationDetail)
def rename(
    conversation_id: str,
    payload: RenameConversationRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ConversationDetail:
    conversation = get_conversation(db, conversation_id)
    _ensure_conversation_access(db, user, conversation)
    conversation = rename_conversation(db, conversation_id, payload.title)
    return conversation_to_detail(conversation)


@router.delete("/{conversation_id}", status_code=204)
def delete(
    conversation_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    conversation = get_conversation(db, conversation_id)
    _ensure_conversation_access(db, user, conversation)
    delete_conversation(db, conversation_id)
    return Response(status_code=204)
