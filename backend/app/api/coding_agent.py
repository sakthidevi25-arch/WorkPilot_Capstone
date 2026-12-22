from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_current_user, get_workflow
from app.core.config import Settings
from app.models.db import get_db
from app.models.knowledge import User
from app.schemas.coding_agent import (
    CodingAgentApproveRequest,
    CodingAgentConnectionInfo,
    CodingAgentConnectionRequest,
    CodingAgentEditRequest,
    CodingAgentExportRequest,
    CodingAgentFileListResponse,
    CodingAgentFileResponse,
    CodingAgentHistoryResponse,
    CodingAgentImportRequest,
    CodingAgentPendingListResponse,
    CodingAgentRejectRequest,
    CodingAgentResponse,
    CodingAgentWorkspaceInfo,
    CodingAgentWorkspaceListResponse,
)
from app.schemas.knowledge import (
    GitHubBranchListResponse,
    GitHubRepositoryListResponse,
)
from app.services import coding_agent as service
from app.services.identity import audit

router = APIRouter(prefix="/api/coding-agent", tags=["coding-agent"])


@router.get("/connection", response_model=CodingAgentConnectionInfo)
def connection(
    settings: Settings = Depends(get_app_settings),
    _user: User = Depends(get_current_user),
):
    return service.connection_info(settings)


@router.put("/connection", response_model=CodingAgentConnectionInfo)
def save_connection(
    payload: CodingAgentConnectionRequest,
    settings: Settings = Depends(get_app_settings),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    info = service.save_connection(settings, payload)
    if payload.token:
        audit(
            db,
            user=user,
            project_id=None,
            action="coding_agent.connection.saved",
            resource_type="coding_agent_connection",
            resource_id=None,
            detail=f"repo={info.repo_full_name or ''} branch={info.branch or ''}",
        )
        db.commit()
    return info


@router.get("/repos", response_model=GitHubRepositoryListResponse)
def repositories(
    settings: Settings = Depends(get_app_settings),
    _user: User = Depends(get_current_user),
):
    return service.list_repositories(settings)


@router.get("/repos/branches", response_model=GitHubBranchListResponse)
def branches(
    repo: str = Query(min_length=3, max_length=255),
    settings: Settings = Depends(get_app_settings),
    _user: User = Depends(get_current_user),
):
    return service.list_branches(settings, repo)


@router.post("/import", response_model=CodingAgentResponse, status_code=status.HTTP_201_CREATED)
def import_repository(
    payload: CodingAgentImportRequest,
    settings: Settings = Depends(get_app_settings),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return service.import_repository(settings=settings, payload=payload, user=user, db=db)


@router.get("/workspaces", response_model=CodingAgentWorkspaceListResponse)
def workspaces(
    settings: Settings = Depends(get_app_settings),
    _user: User = Depends(get_current_user),
):
    return service.list_workspaces(settings)


@router.get("/workspaces/{workspace_id}", response_model=CodingAgentWorkspaceInfo)
def workspace(
    workspace_id: str,
    settings: Settings = Depends(get_app_settings),
    _user: User = Depends(get_current_user),
):
    return service.get_workspace(settings, workspace_id)


@router.get("/workspaces/{workspace_id}/files", response_model=CodingAgentFileListResponse)
def files(
    workspace_id: str,
    search: str | None = Query(default=None, max_length=200),
    settings: Settings = Depends(get_app_settings),
    _user: User = Depends(get_current_user),
):
    return service.list_files(settings, workspace_id, search=search)


@router.get("/workspaces/{workspace_id}/file", response_model=CodingAgentFileResponse)
def file_content(
    workspace_id: str,
    path: str = Query(min_length=1, max_length=1024),
    settings: Settings = Depends(get_app_settings),
    _user: User = Depends(get_current_user),
):
    return service.read_file(settings, workspace_id, path)


@router.get("/workspaces/{workspace_id}/changes")
def changes(
    workspace_id: str,
    settings: Settings = Depends(get_app_settings),
    _user: User = Depends(get_current_user),
):
    items = service.get_changes(settings, workspace_id)
    return {
        "workspace_id": workspace_id,
        "items": [item.model_dump() for item in items],
        "total": len(items),
    }


@router.post("/workspaces/{workspace_id}/edits", response_model=CodingAgentResponse)
async def propose_edit(
    workspace_id: str,
    payload: CodingAgentEditRequest,
    settings: Settings = Depends(get_app_settings),
    user: User = Depends(get_current_user),
    workflow=Depends(get_workflow),
    db: Session = Depends(get_db),
):
    return await service.propose_edit(
        settings=settings,
        workspace_id=workspace_id,
        payload=payload,
        user=user,
        db=db,
        llm=workflow.llm,
    )


@router.post(
    "/workspaces/{workspace_id}/export/preview", response_model=CodingAgentResponse
)
def preview_export(
    workspace_id: str,
    payload: CodingAgentExportRequest,
    settings: Settings = Depends(get_app_settings),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return service.preview_export(
        settings=settings, workspace_id=workspace_id, payload=payload, user=user, db=db
    )


@router.post("/approve", response_model=CodingAgentResponse)
def approve(
    payload: CodingAgentApproveRequest,
    settings: Settings = Depends(get_app_settings),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return service.approve(
        settings=settings, approval_id=payload.approval_id, user=user, db=db
    )


@router.post("/reject", response_model=CodingAgentResponse)
def reject(
    payload: CodingAgentRejectRequest,
    settings: Settings = Depends(get_app_settings),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return service.reject(settings=settings, payload=payload, user=user, db=db)


@router.get("/pending", response_model=CodingAgentPendingListResponse)
def pending(
    workspace_id: str | None = Query(default=None, max_length=64),
    settings: Settings = Depends(get_app_settings),
    _user: User = Depends(get_current_user),
):
    return service.list_pending(settings, workspace_id=workspace_id)


@router.get("/history", response_model=CodingAgentHistoryResponse)
def history(
    limit: int | None = Query(default=None, ge=1, le=100),
    settings: Settings = Depends(get_app_settings),
    _user: User = Depends(get_current_user),
):
    return service.list_history(settings, limit=limit)
