from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_current_user, get_workflow
from app.core.config import Settings
from app.core.errors import ValidationAppError
from app.models.db import get_db
from app.models.knowledge import User
from app.schemas.incidents import (
    IncidentAnalysisResponse,
    IncidentAnalyzeRequest,
    IncidentConfigResponse,
    IncidentCreateRequest,
    IncidentCreateResponse,
    IncidentDashboardResponse,
    IncidentListResponse,
    IncidentPreviewResponse,
    IncidentRecordInfo,
    IncidentUpdateRequest,
    IncidentUploadResponse,
    SearchSimilarRequest,
    SearchSimilarResponse,
)
from app.schemas.incident_github import IncidentGitHubImportRequest
from app.services.identity import audit
from app.services.incident_ai import analyze_incident, search_incidents_similar
from app.services.incident_store import (
    all_incidents,
    build_dashboard,
    create_incident_record,
    ensure_incident_seed,
    export_incidents_workbook,
    get_incident,
    import_incident_workbook,
    incident_config_info,
    list_incidents,
    next_mock_number,
    record_to_schema,
    update_incident_record,
)
from app.services.servicenow import build_payload, create_servicenow_incident
from app.services.incident_github import download_incident_workbook, upload_incident_workbook
from app.workflows.graph import WorkflowRunner

router = APIRouter(prefix="/api/incidents", tags=["incidents"])


def _seed(
    db: Session,
    settings: Settings,
    workflow: WorkflowRunner,
) -> None:
    ensure_incident_seed(
        db,
        settings=settings,
        embeddings=workflow.embeddings,
    )


@router.get("/config", response_model=IncidentConfigResponse)
def get_incident_config(
    settings: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
    workflow: WorkflowRunner = Depends(get_workflow),
) -> IncidentConfigResponse:
    _seed(db, settings, workflow)
    return IncidentConfigResponse(**incident_config_info(db, settings=settings))


@router.get("/dashboard", response_model=IncidentDashboardResponse)
def get_incident_dashboard(
    settings: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
    workflow: WorkflowRunner = Depends(get_workflow),
) -> IncidentDashboardResponse:
    _seed(db, settings, workflow)
    return build_dashboard(all_incidents(db), settings=settings)


@router.get("/export")
def export_incidents(
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> Response:
    content = export_incidents_workbook(all_incidents(db))
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="WorkPilot_Incidents.xlsx"'},
    )


@router.post("/analyze", response_model=IncidentAnalysisResponse)
async def analyze(
    payload: IncidentAnalyzeRequest,
    settings: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
    workflow: WorkflowRunner = Depends(get_workflow),
) -> IncidentAnalysisResponse:
    _seed(db, settings, workflow)
    return await analyze_incident(
        payload,
        settings=settings,
        embeddings=workflow.embeddings,
        llm=workflow.llm,
        historical_records=all_incidents(db),
    )


@router.post("/search-similar", response_model=SearchSimilarResponse)
def search_similar(
    payload: SearchSimilarRequest,
    settings: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
    workflow: WorkflowRunner = Depends(get_workflow),
) -> SearchSimilarResponse:
    _seed(db, settings, workflow)
    items = search_incidents_similar(
        payload.query,
        top_k=payload.top_k,
        settings=settings,
        embeddings=workflow.embeddings,
        historical_records=all_incidents(db),
    )
    return SearchSimilarResponse(
        items=items,
        total=len(items),
        demo_mode=settings.is_mock,
    )


@router.post("/upload-excel", response_model=IncidentUploadResponse)
async def upload_excel(
    file: UploadFile = File(...),
    settings: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    workflow: WorkflowRunner = Depends(get_workflow),
) -> IncidentUploadResponse:
    filename = Path(file.filename or "").name
    if not filename:
        raise ValidationAppError("A filename is required.")
    content = await file.read()
    result = import_incident_workbook(
        db,
        content=content,
        filename=filename,
        settings=settings,
        embeddings=workflow.embeddings,
    )
    audit(
        db,
        user=user,
        project_id=None,
        action="incident.excel.imported",
        resource_type="incident_import",
        resource_id=None,
        detail=f"{filename}: {result.imported} imported, {result.updated} updated",
    )
    db.commit()
    return result


@router.post("/import-github", response_model=IncidentUploadResponse)
async def import_github_workbook(
    payload: IncidentGitHubImportRequest,
    settings: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    workflow: WorkflowRunner = Depends(get_workflow),
) -> IncidentUploadResponse:
    content, filename, source_url = await asyncio.to_thread(
        download_incident_workbook,
        repository_url=payload.repository_url,
        branch=payload.branch,
        path=payload.path,
        settings=settings,
    )
    result = import_incident_workbook(
        db,
        content=content,
        filename=filename,
        settings=settings,
        embeddings=workflow.embeddings,
    )
    audit(
        db,
        user=user,
        project_id=None,
        action="incident.github_imported",
        resource_type="incident_import",
        resource_id=None,
        detail=f"{source_url}: {result.imported} imported, {result.updated} updated",
    )
    db.commit()
    return result.model_copy(update={"source_file": f"GitHub: {source_url}"})


@router.post("/upload-github", response_model=IncidentUploadResponse)
async def upload_github_workbook(
    file: UploadFile = File(...),
    path: str = Form(default=""),
    settings: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    workflow: WorkflowRunner = Depends(get_workflow),
) -> IncidentUploadResponse:
    filename = Path(file.filename or "").name
    content = await file.read()
    destination, source_url = await asyncio.to_thread(
        upload_incident_workbook,
        content=content,
        filename=filename,
        path=path,
        settings=settings,
    )
    result = import_incident_workbook(
        db,
        content=content,
        filename=filename,
        settings=settings,
        embeddings=workflow.embeddings,
    )
    audit(
        db,
        user=user,
        project_id=None,
        action="incident.github_uploaded",
        resource_type="incident_import",
        resource_id=None,
        detail=f"{destination}: {result.imported} imported, {result.updated} updated",
    )
    db.commit()
    return result.model_copy(update={"source_file": f"GitHub: {source_url}"})


@router.post("/preview", response_model=IncidentPreviewResponse)
def preview_incident(
    payload: IncidentCreateRequest,
    settings: Settings = Depends(get_app_settings),
    _user: User = Depends(get_current_user),
) -> IncidentPreviewResponse:
    values = payload.model_dump(exclude={"confirm"})
    mapped, warnings = build_payload(values, settings=settings)
    if settings.servicenow_mode == "mock":
        message = "Mock mode: no ServiceNow record will be created until you confirm."
    elif settings.servicenow_configured:
        message = "Live mode: review the mapped fields, then confirm to create the incident."
    else:
        message = (
            "ServiceNow live credentials are incomplete. Creation will fail until configuration is fixed."
        )
        warnings.append("SERVICENOW_INSTANCE_URL and authentication values are required.")
    return IncidentPreviewResponse(
        payload=mapped,
        mode=settings.servicenow_mode,
        ready=settings.servicenow_mode == "mock" or settings.servicenow_configured,
        message=message,
        warnings=warnings,
    )


@router.get("", response_model=IncidentListResponse)
def get_incidents(
    search: str | None = Query(default=None, max_length=200),
    state: str | None = Query(default=None, max_length=120),
    severity: str | None = Query(default=None, max_length=32),
    priority: str | None = Query(default=None, max_length=32),
    assignment_group: str | None = Query(default=None, max_length=120),
    assigned_to: str | None = Query(default=None, max_length=120),
    open_only: bool = False,
    resolved_only: bool = False,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    settings: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
    workflow: WorkflowRunner = Depends(get_workflow),
) -> IncidentListResponse:
    _seed(db, settings, workflow)
    return list_incidents(
        db,
        search=search,
        state=state,
        severity=severity,
        priority=priority,
        assignment_group=assignment_group,
        assigned_to=assigned_to,
        open_only=open_only,
        resolved_only=resolved_only,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=IncidentCreateResponse, status_code=201)
async def create_incident(
    payload: IncidentCreateRequest,
    settings: Settings = Depends(get_app_settings),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    workflow: WorkflowRunner = Depends(get_workflow),
) -> IncidentCreateResponse:
    if not payload.confirm:
        raise ValidationAppError(
            "Confirm the incident details before creation. Use preview to review the ServiceNow payload."
        )
    _seed(db, settings, workflow)
    values = payload.model_dump(exclude={"confirm"})
    mock_number = next_mock_number(db)
    result = await asyncio.to_thread(
        create_servicenow_incident,
        values,
        settings=settings,
        mock_number=mock_number,
    )
    record = create_incident_record(
        db,
        payload=values,
        number=result.number or mock_number,
        source="servicenow" if result.mode == "live" else "mock",
        mode=result.mode,
        servicenow_sys_id=result.sys_id,
        servicenow_number=result.number if result.mode == "live" else None,
        settings=settings,
        embeddings=workflow.embeddings,
    )
    audit(
        db,
        user=user,
        project_id=None,
        action="incident.created",
        resource_type="incident",
        resource_id=record.id,
        detail=f"{record.number} ({result.mode})",
    )
    db.commit()
    return IncidentCreateResponse(
        incident=record_to_schema(record),
        servicenow_created=result.mode == "live",
        servicenow_number=result.number if result.mode == "live" else None,
        message=result.message,
        mode=result.mode,
        demo_mode=result.mode == "mock" or settings.is_mock,
        warnings=result.warnings,
    )


@router.get("/{incident_id}", response_model=IncidentRecordInfo)
def get_incident_detail(
    incident_id: str,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> IncidentRecordInfo:
    return record_to_schema(get_incident(db, incident_id))


@router.put("/{incident_id}", response_model=IncidentRecordInfo)
def update_incident(
    incident_id: str,
    payload: IncidentUpdateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> IncidentRecordInfo:
    record = get_incident(db, incident_id)
    values: dict[str, Any] = payload.model_dump(exclude_none=True)
    record = update_incident_record(db, record, values)
    audit(
        db,
        user=user,
        project_id=None,
        action="incident.updated",
        resource_type="incident",
        resource_id=record.id,
        detail=record.number,
    )
    db.commit()
    return record_to_schema(record)
