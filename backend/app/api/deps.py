from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.db import get_db
from app.models.knowledge import User
from app.services.identity import get_default_user, get_user_by_identifier, unauthorized
from app.workflows.graph import WorkflowRunner


def get_app_settings() -> Settings:
    return get_settings()


def get_workflow(request: Request) -> WorkflowRunner:
    workflow = getattr(request.app.state, "workflow", None)
    if workflow is None:
        workflow = WorkflowRunner(get_settings())
        request.app.state.workflow = workflow
    return workflow


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> User:
    identifier = request.headers.get(settings.auth_header_name)
    if identifier:
        user = get_user_by_identifier(db, identifier)
        if user is None:
            raise unauthorized("Unknown or inactive WorkPilot user.")
        return user
    return get_default_user(db)
