from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_current_user, get_workflow
from app.core.config import Settings
from app.models.db import get_db
from app.models.knowledge import User
from app.schemas.knowledge import (
    GitHubBranchListResponse,
    GitHubCodeCommitRequest,
    GitHubCodeConnection,
    GitHubCodeDirectoryResponse,
    GitHubCodeFileResponse,
    GitHubCodeProposalInfo,
    GitHubCodeProposalListResponse,
    GitHubCodeProposalRequest,
    GitHubCodeRejectRequest,
    GitHubRepositoryListResponse,
)
from app.services.github_code import (
    browse_repository,
    commit_proposal,
    create_code_proposal,
    get_code_connection,
    get_proposal,
    list_authorized_repositories,
    list_proposals,
    list_repository_branches,
    proposal_to_info,
    read_code_file,
    reject_proposal,
    validate_proposal,
)
from app.services.identity import require_project_access
from app.workflows.graph import WorkflowRunner

router = APIRouter(
    prefix="/api/projects/{project_id}/github/code",
    tags=["github-code"],
)


@router.get("/connection", response_model=GitHubCodeConnection)
def github_code_connection(
    project_id: str,
    settings: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> GitHubCodeConnection:
    require_project_access(db, user, project_id, minimum="editor")
    return get_code_connection(db, project_id, settings)


@router.get("/repositories", response_model=GitHubRepositoryListResponse)
def github_code_repositories(
    project_id: str,
    settings: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> GitHubRepositoryListResponse:
    require_project_access(db, user, project_id, minimum="editor")
    return list_authorized_repositories(db, project_id, settings)


@router.get("/branches", response_model=GitHubBranchListResponse)
def github_code_branches(
    project_id: str,
    repo: str = Query(min_length=3, max_length=255),
    settings: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> GitHubBranchListResponse:
    require_project_access(db, user, project_id, minimum="editor")
    return list_repository_branches(
        db, project_id, repo_full_name=repo, settings=settings
    )


@router.get("/files", response_model=GitHubCodeDirectoryResponse)
def github_code_files(
    project_id: str,
    repo: str = Query(min_length=3, max_length=255),
    branch: str = Query(min_length=1, max_length=120),
    path: str = Query(default="", max_length=1024),
    search: str | None = Query(default=None, max_length=200),
    settings: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> GitHubCodeDirectoryResponse:
    require_project_access(db, user, project_id, minimum="editor")
    return browse_repository(
        db,
        project_id,
        repo_full_name=repo,
        branch=branch,
        path=path,
        search=search,
        settings=settings,
    )


@router.get("/file", response_model=GitHubCodeFileResponse)
def github_code_file(
    project_id: str,
    repo: str = Query(min_length=3, max_length=255),
    branch: str = Query(min_length=1, max_length=120),
    path: str = Query(min_length=1, max_length=1024),
    settings: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> GitHubCodeFileResponse:
    require_project_access(db, user, project_id, minimum="editor")
    return read_code_file(
        db,
        project_id,
        repo_full_name=repo,
        branch=branch,
        path=path,
        settings=settings,
    )


@router.post("/proposals", response_model=GitHubCodeProposalInfo, status_code=201)
async def create_github_code_proposal(
    project_id: str,
    payload: GitHubCodeProposalRequest,
    settings: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    workflow: WorkflowRunner = Depends(get_workflow),
) -> GitHubCodeProposalInfo:
    project = require_project_access(db, user, project_id, minimum="editor")
    return await create_code_proposal(
        db,
        project=project,
        user=user,
        payload=payload,
        settings=settings,
        llm=workflow.llm,
    )


@router.get("/proposals", response_model=GitHubCodeProposalListResponse)
def github_code_proposals(
    project_id: str,
    limit: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> GitHubCodeProposalListResponse:
    require_project_access(db, user, project_id, minimum="editor")
    return list_proposals(db, project_id, limit=limit)


@router.get("/proposals/{proposal_id}", response_model=GitHubCodeProposalInfo)
def github_code_proposal(
    project_id: str,
    proposal_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> GitHubCodeProposalInfo:
    require_project_access(db, user, project_id, minimum="editor")
    return proposal_to_info(get_proposal(db, project_id, proposal_id))


@router.post(
    "/proposals/{proposal_id}/validate",
    response_model=GitHubCodeProposalInfo,
)
def validate_github_code_proposal(
    project_id: str,
    proposal_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> GitHubCodeProposalInfo:
    project = require_project_access(db, user, project_id, minimum="editor")
    proposal = get_proposal(db, project_id, proposal_id)
    return validate_proposal(db, project=project, user=user, proposal=proposal)


@router.post(
    "/proposals/{proposal_id}/reject",
    response_model=GitHubCodeProposalInfo,
)
def reject_github_code_proposal(
    project_id: str,
    proposal_id: str,
    payload: GitHubCodeRejectRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> GitHubCodeProposalInfo:
    project = require_project_access(db, user, project_id, minimum="editor")
    proposal = get_proposal(db, project_id, proposal_id)
    return reject_proposal(
        db,
        project=project,
        user=user,
        proposal=proposal,
        reason=payload.reason,
    )


@router.post(
    "/proposals/{proposal_id}/commit",
    response_model=GitHubCodeProposalInfo,
)
def commit_github_code_proposal(
    project_id: str,
    proposal_id: str,
    payload: GitHubCodeCommitRequest,
    settings: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> GitHubCodeProposalInfo:
    project = require_project_access(db, user, project_id, minimum="editor")
    proposal = get_proposal(db, project_id, proposal_id)
    return commit_proposal(
        db,
        project=project,
        user=user,
        proposal=proposal,
        payload=payload,
        settings=settings,
    )
