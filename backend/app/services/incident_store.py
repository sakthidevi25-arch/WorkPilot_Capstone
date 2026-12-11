from __future__ import annotations

import io
import re
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ValidationAppError
from app.models.incident import IncidentRecord
from app.rag.incident_vectorstore import index_incident
from app.schemas.incidents import (
    IncidentChartPoint,
    IncidentDashboardResponse,
    IncidentListResponse,
    IncidentMetric,
    IncidentRecordInfo,
    IncidentTrendPoint,
    IncidentUploadResponse,
)
from app.services.embeddings import EmbeddingService
from app.services.identity import utcnow_iso

OPEN_STATES = {"New", "In Progress", "On Hold"}
RESOLVED_STATES = {"Resolved", "Closed"}
SEVERITIES = ["Critical", "High", "Moderate", "Low"]
PRIORITIES = ["1 - Critical", "2 - High", "3 - Moderate", "4 - Low"]
STATES = ["New", "In Progress", "On Hold", "Resolved", "Closed"]
GROUPS = [
    "Service Desk",
    "Application Support",
    "Database Operations",
    "Network Operations",
    "Cloud Platform",
    "Security Operations",
]


def _normalize_header(value: Any) -> str:
    text = str(value or "").strip().lower()
    text = re.sub(r"[^a-z0-9]+", "_", text).strip("_")
    return text


_HEADER_ALIASES: dict[str, str] = {
    "number": "number",
    "incident_number": "number",
    "incident": "number",
    "inc": "number",
    "id": "number",
    "dummy_incident_id": "number",
    "short_description": "short_description",
    "short_desc": "short_description",
    "summary": "short_description",
    "title": "short_description",
    "subject": "short_description",
    "error_signature": "short_description",
    "description": "description",
    "long_description": "description",
    "details": "description",
    "incident_description": "description",
    "category": "category",
    "subcategory": "subcategory",
    "sub_category": "subcategory",
    "severity": "severity",
    "priority": "priority",
    "state": "state",
    "status": "state",
    "impact": "impact",
    "urgency": "urgency",
    "assignment_group": "assignment_group",
    "group": "assignment_group",
    "assigned_group": "assignment_group",
    "suggested_assignment_group": "assignment_group",
    "assigned_to": "assigned_to",
    "assignee": "assigned_to",
    "owner": "assigned_to",
    "caller": "caller",
    "caller_id": "caller",
    "reported_by": "caller",
    "cmdb_ci": "cmdb_ci",
    "ci": "cmdb_ci",
    "configuration_item": "cmdb_ci",
    "resolution_notes": "resolution_notes",
    "resolution": "resolution_notes",
    "close_notes": "resolution_notes",
    "work_notes": "work_notes",
    "comments": "comments",
    "business_impact": "comments",
    "initial_troubleshooting_resolution": "resolution_notes",
    "initial_troubleshooting": "resolution_notes",
    "suggested_priority": "priority",
    "opened_at": "opened_at",
    "created_at": "opened_at",
    "created": "opened_at",
    "updated_at": "updated_at",
    "updated": "updated_at",
    "resolved_at": "resolved_at",
    "resolved": "resolved_at",
    "closed_at": "resolved_at",
    "sla_breached": "sla_breached",
    "sla_breach": "sla_breached",
    "breached": "sla_breached",
    "sys_id": "servicenow_sys_id",
    "servicenow_sys_id": "servicenow_sys_id",
    "servicenow_number": "servicenow_number",
}


def _clean(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _parse_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    text = _clean(value).lower()
    return text in {"1", "true", "yes", "y", "breached", "overdue"}


def _parse_datetime(value: Any, *, fallback: datetime) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, date):
        parsed = datetime.combine(value, time.min)
    else:
        text = _clean(value)
        if not text:
            return fallback
        parsed = None
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            for fmt in (
                "%Y-%m-%d %H:%M:%S",
                "%Y-%m-%d %H:%M",
                "%Y-%m-%d",
                "%m/%d/%Y %H:%M",
                "%m/%d/%Y",
                "%d/%m/%Y %H:%M",
                "%d/%m/%Y",
            ):
                try:
                    parsed = datetime.strptime(text, fmt)
                    break
                except ValueError:
                    continue
        if parsed is None:
            return fallback
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _priority_from_impact_urgency(impact: str, urgency: str) -> str:
    impact_key = impact.strip().lower()
    urgency_key = urgency.strip().lower()
    high = {"1", "1 - high", "high", "critical"}
    medium = {"2", "2 - medium", "medium", "moderate"}
    if impact_key in high and urgency_key in high:
        return "1 - Critical"
    if impact_key in high or urgency_key in high:
        return "2 - High"
    if impact_key in medium or urgency_key in medium:
        return "3 - Moderate"
    return "4 - Low"


def _priority_from_severity(severity: str) -> str:
    return {
        "critical": "1 - Critical",
        "high": "2 - High",
        "moderate": "3 - Moderate",
        "low": "4 - Low",
    }.get(severity.strip().lower(), "3 - Moderate")


def _normalize_row(row: dict[str, Any], *, row_number: int, source_file: str) -> dict[str, Any] | None:
    short_description = _clean(row.get("short_description"))[:255]
    description = _clean(row.get("description"))
    if not short_description and not description:
        return None
    if not short_description:
        short_description = " ".join(description.split())[:120]
    number = _clean(row.get("number"))[:64]
    if not number:
        number = f"INC-HIST-{row_number:06d}"

    now = datetime.now(timezone.utc)
    opened_at = _parse_datetime(row.get("opened_at"), fallback=now)
    updated_at = _parse_datetime(row.get("updated_at"), fallback=opened_at)
    resolved_raw = row.get("resolved_at")
    resolved_at = _parse_datetime(resolved_raw, fallback=opened_at) if _clean(resolved_raw) else None

    severity = _clean(row.get("severity")).title() or "Moderate"
    if severity not in SEVERITIES:
        severity = {"Sev 1": "Critical", "Sev 2": "High", "Sev 3": "Moderate", "Sev 4": "Low"}.get(
            severity, "Moderate"
        )
    impact = _clean(row.get("impact")).title() or "Medium"
    urgency = _clean(row.get("urgency")).title() or "Medium"
    priority = _clean(row.get("priority"))
    if priority not in PRIORITIES:
        priority = {
            "p1": "1 - Critical",
            "p2": "2 - High",
            "p3": "3 - Moderate",
            "p4": "4 - Low",
        }.get(priority.lower().strip(), _priority_from_impact_urgency(impact, urgency))
    state = _clean(row.get("state")).title() or "New"
    if state not in STATES:
        aliases = {
            "Open": "New",
            "Assigned": "In Progress",
            "Pending": "On Hold",
            "Closed Complete": "Closed",
            "Closed Incomplete": "Closed",
        }
        state = aliases.get(state, "New")
    if state in RESOLVED_STATES and resolved_at is None:
        resolved_at = updated_at

    return {
        "number": number,
        "short_description": short_description,
        "description": description,
        "category": _clean(row.get("category"))[:80] or "Inquiry / Help",
        "subcategory": _clean(row.get("subcategory"))[:80] or None,
        "severity": severity,
        "priority": priority,
        "state": state,
        "impact": impact,
        "urgency": urgency,
        "assignment_group": _clean(row.get("assignment_group"))[:120] or "Service Desk",
        "assigned_to": _clean(row.get("assigned_to"))[:120] or None,
        "caller": _clean(row.get("caller"))[:120] or "System",
        "cmdb_ci": _clean(row.get("cmdb_ci"))[:160] or None,
        "resolution_notes": _clean(row.get("resolution_notes")) or None,
        "work_notes": _clean(row.get("work_notes")) or None,
        "comments": _clean(row.get("comments")) or None,
        "sla_breached": _parse_bool(row.get("sla_breached")),
        "source": "excel",
        "mode": "history",
        "servicenow_sys_id": _clean(row.get("servicenow_sys_id")) or None,
        "servicenow_number": _clean(row.get("servicenow_number")) or None,
        "source_file": source_file[:255],
        "source_row": row_number,
        "opened_at": opened_at,
        "updated_at": updated_at,
        "resolved_at": resolved_at,
    }


def _extract_rows(content: bytes) -> tuple[list[dict[str, Any]], str]:
    try:
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001
        raise ValidationAppError(
            "The workbook could not be read. Upload a valid .xlsx file."
        ) from exc
    if not workbook.worksheets:
        raise ValidationAppError("The workbook does not contain any worksheets.")

    sheet = workbook.worksheets[0]
    rows = list(sheet.iter_rows(values_only=True))
    header_index = -1
    headers: list[str] = []
    for index, row in enumerate(rows[:20]):
        normalized = [_normalize_header(value) for value in row]
        canonical = [_HEADER_ALIASES.get(value, "") for value in normalized]
        if "short_description" in canonical and (
            "number" in canonical or "description" in canonical
        ):
            header_index = index
            headers = canonical
            break
    if header_index < 0:
        raise ValidationAppError(
            "The worksheet must contain at least a short_description column and a "
            "number/description column."
        )

    extracted: list[dict[str, Any]] = []
    for offset, row in enumerate(rows[header_index + 1 :], start=header_index + 2):
        mapped: dict[str, Any] = {}
        for index, canonical in enumerate(headers):
            if canonical and index < len(row):
                mapped[canonical] = row[index]
        if any(_clean(value) for value in mapped.values()):
            mapped["_row_number"] = offset
            extracted.append(mapped)
    workbook.close()
    return extracted, sheet.title


def import_incident_workbook(
    db: Session,
    *,
    content: bytes,
    filename: str,
    settings: Settings,
    embeddings: EmbeddingService,
) -> IncidentUploadResponse:
    if not content:
        raise ValidationAppError("The uploaded workbook is empty.")
    if len(content) > settings.max_upload_bytes:
        raise ValidationAppError(
            f"The workbook exceeds the {settings.max_upload_mb} MB upload limit."
        )
    if not filename.lower().endswith((".xlsx", ".xlsm")):
        raise ValidationAppError("Upload an Excel workbook in .xlsx format.")

    rows, _sheet_title = _extract_rows(content)
    if not rows:
        raise ValidationAppError("The workbook does not contain any incident rows.")

    imported = 0
    updated = 0
    skipped = 0
    errors: list[str] = []
    touched: list[IncidentRecord] = []

    for row in rows:
        row_number = int(row.pop("_row_number", 0))
        try:
            values = _normalize_row(row, row_number=row_number, source_file=filename)
        except Exception as exc:  # noqa: BLE001
            skipped += 1
            errors.append(f"Row {row_number}: {type(exc).__name__}")
            continue
        if values is None:
            skipped += 1
            continue
        existing = db.execute(
            select(IncidentRecord).where(IncidentRecord.number == values["number"])
        ).scalar_one_or_none()
        if existing is None:
            record = IncidentRecord(**values)
            db.add(record)
            imported += 1
            touched.append(record)
        else:
            for key, value in values.items():
                setattr(existing, key, value)
            updated += 1
            touched.append(existing)

    db.commit()
    for record in touched:
        db.refresh(record)
        index_incident(record, settings=settings, embeddings=embeddings)

    return IncidentUploadResponse(
        imported=imported,
        updated=updated,
        skipped=skipped,
        total=imported + updated + skipped,
        errors=errors[:25],
        source_file=filename,
        demo_mode=settings.is_mock,
    )


def ensure_incident_seed(
    db: Session,
    *,
    settings: Settings,
    embeddings: EmbeddingService,
) -> None:
    count = db.execute(select(func.count(IncidentRecord.id))).scalar_one()
    if count:
        return
    if settings.app_env == "test":
        return
    path = Path(settings.incident_seed_path)
    if not path.is_file():
        return
    try:
        import_incident_workbook(
            db,
            content=path.read_bytes(),
            filename=path.name,
            settings=settings,
            embeddings=embeddings,
        )
    except Exception:  # noqa: BLE001 - startup seed must never block the module
        db.rollback()


def record_to_schema(record: IncidentRecord) -> IncidentRecordInfo:
    return IncidentRecordInfo(
        id=record.id,
        number=record.number,
        short_description=record.short_description,
        description=record.description,
        category=record.category,
        subcategory=record.subcategory,
        severity=record.severity,
        priority=record.priority,
        state=record.state,
        impact=record.impact,
        urgency=record.urgency,
        assignment_group=record.assignment_group,
        assigned_to=record.assigned_to,
        caller=record.caller,
        cmdb_ci=record.cmdb_ci,
        resolution_notes=record.resolution_notes,
        work_notes=record.work_notes,
        comments=record.comments,
        sla_breached=record.sla_breached,
        source=record.source,
        mode=record.mode,
        servicenow_sys_id=record.servicenow_sys_id,
        servicenow_number=record.servicenow_number,
        source_file=record.source_file,
        opened_at=utcnow_iso(record.opened_at),
        updated_at=utcnow_iso(record.updated_at),
        resolved_at=utcnow_iso(record.resolved_at),
        created_at=utcnow_iso(record.created_at),
    )


def get_incident(db: Session, identifier: str) -> IncidentRecord:
    statement = select(IncidentRecord).where(
        or_(IncidentRecord.id == identifier, IncidentRecord.number == identifier)
    )
    record = db.execute(statement).scalar_one_or_none()
    if record is None:
        from app.core.errors import NotFoundError

        raise NotFoundError("Incident not found.")
    return record


def list_incidents(
    db: Session,
    *,
    search: str | None = None,
    state: str | None = None,
    severity: str | None = None,
    priority: str | None = None,
    assignment_group: str | None = None,
    assigned_to: str | None = None,
    open_only: bool = False,
    resolved_only: bool = False,
    page: int = 1,
    page_size: int = 25,
) -> IncidentListResponse:
    statement = select(IncidentRecord)
    count_statement = select(func.count(IncidentRecord.id))

    def apply(stmt):
        if search and search.strip():
            needle = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    IncidentRecord.number.ilike(needle),
                    IncidentRecord.short_description.ilike(needle),
                    IncidentRecord.description.ilike(needle),
                    IncidentRecord.caller.ilike(needle),
                    IncidentRecord.cmdb_ci.ilike(needle),
                )
            )
        if state:
            states = [item.strip() for item in state.split(",") if item.strip()]
            if states:
                stmt = stmt.where(IncidentRecord.state.in_(states))
        if severity:
            stmt = stmt.where(IncidentRecord.severity == severity)
        if priority:
            stmt = stmt.where(IncidentRecord.priority == priority)
        if assignment_group:
            stmt = stmt.where(IncidentRecord.assignment_group == assignment_group)
        if assigned_to:
            stmt = stmt.where(IncidentRecord.assigned_to.ilike(f"%{assigned_to}%"))
        if open_only:
            stmt = stmt.where(IncidentRecord.state.in_(OPEN_STATES))
        if resolved_only:
            stmt = stmt.where(IncidentRecord.state.in_(RESOLVED_STATES))
        return stmt

    statement = apply(statement)
    count_statement = apply(count_statement)
    total = int(db.execute(count_statement).scalar_one())
    page = max(1, page)
    page_size = min(max(1, page_size), 200)
    pages = (total + page_size - 1) // page_size if total else 0
    rows = db.execute(
        statement.order_by(IncidentRecord.opened_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).scalars()
    return IncidentListResponse(
        items=[record_to_schema(record) for record in rows],
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )


def _counts(values: list[str]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    return counts


def build_dashboard(records: list[IncidentRecord], *, settings: Settings) -> IncidentDashboardResponse:
    total = len(records)
    open_count = sum(1 for record in records if record.state in OPEN_STATES)
    new_count = sum(1 for record in records if record.state == "New")
    in_progress = sum(1 for record in records if record.state == "In Progress")
    resolved = sum(1 for record in records if record.state in RESOLVED_STATES)
    critical = sum(1 for record in records if record.severity == "Critical")
    high_priority = sum(
        1 for record in records if record.priority in {"1 - Critical", "2 - High"}
    )
    sla_breached = sum(1 for record in records if record.sla_breached)
    by_severity = _counts([record.severity for record in records])
    by_priority = _counts([record.priority for record in records])
    by_state = _counts([record.state for record in records])
    by_group = _counts([record.assignment_group for record in records])

    source_file = next(
        (record.source_file for record in records if record.source_file),
        Path(settings.incident_seed_path).name if Path(settings.incident_seed_path).is_file() else None,
    )

    today = datetime.now(timezone.utc).date()
    trend: list[IncidentTrendPoint] = []
    for offset in range(13, -1, -1):
        day = today - timedelta(days=offset)
        opened = sum(1 for record in records if _as_date(record.opened_at) == day)
        resolved_today = sum(1 for record in records if _as_date(record.resolved_at) == day)
        trend.append(
            IncidentTrendPoint(
                date=day.isoformat(),
                opened=opened,
                resolved=resolved_today,
            )
        )

    metrics = [
        IncidentMetric(label="Total incidents", value=total, hint="Indexed history and created records"),
        IncidentMetric(label="Open", value=open_count, hint="New, in progress and on hold"),
        IncidentMetric(label="New", value=new_count, hint="Awaiting triage"),
        IncidentMetric(label="In progress", value=in_progress, hint="Being worked"),
        IncidentMetric(label="Resolved", value=resolved, hint="Resolved or closed"),
        IncidentMetric(label="Critical", value=critical, hint="Critical severity"),
        IncidentMetric(label="High priority", value=high_priority, hint="Priority 1 or 2"),
        IncidentMetric(label="SLA breached", value=sla_breached, hint="Past SLA target"),
    ]
    return IncidentDashboardResponse(
        metrics=metrics,
        by_severity=[
            IncidentChartPoint(label=item, value=by_severity.get(item, 0)) for item in SEVERITIES
        ],
        by_priority=[
            IncidentChartPoint(label=item, value=by_priority.get(item, 0)) for item in PRIORITIES
        ],
        by_state=[
            IncidentChartPoint(label=item, value=by_state.get(item, 0)) for item in STATES
        ],
        by_group=[
            IncidentChartPoint(label=label, value=value)
            for label, value in sorted(by_group.items(), key=lambda item: item[1], reverse=True)[:6]
        ],
        trend=trend,
        total=total,
        open_count=open_count,
        sla_breached=sla_breached,
        demo_mode=settings.is_mock,
        source_file=source_file,
    )


def _as_date(value: datetime | None) -> date | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.date()


def all_incidents(db: Session) -> list[IncidentRecord]:
    return list(
        db.execute(select(IncidentRecord).order_by(IncidentRecord.opened_at.desc())).scalars()
    )


def update_incident_record(
    db: Session,
    record: IncidentRecord,
    values: dict[str, Any],
) -> IncidentRecord:
    for key, value in values.items():
        if value is not None and hasattr(record, key):
            setattr(record, key, value)
    if record.state in RESOLVED_STATES and record.resolved_at is None:
        record.resolved_at = datetime.now(timezone.utc)
    record.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(record)
    return record


def next_mock_number(db: Session) -> str:
    base = "INC-MOCK-"
    numbers = db.execute(
        select(IncidentRecord.number).where(IncidentRecord.number.like(f"{base}%"))
    ).scalars()
    highest = 0
    for number in numbers:
        try:
            highest = max(highest, int(str(number).rsplit("-", 1)[-1]))
        except ValueError:
            continue
    return f"{base}{highest + 1:06d}"


def create_incident_record(
    db: Session,
    *,
    payload: dict[str, Any],
    number: str,
    source: str,
    mode: str,
    servicenow_sys_id: str | None = None,
    servicenow_number: str | None = None,
    settings: Settings,
    embeddings: EmbeddingService,
) -> IncidentRecord:
    now = datetime.now(timezone.utc)
    record = IncidentRecord(
        number=number,
        short_description=str(payload.get("short_description", ""))[:255],
        description=str(payload.get("description", "")),
        category=str(payload.get("category") or "Inquiry / Help")[:80],
        subcategory=(str(payload.get("subcategory"))[:80] if payload.get("subcategory") else None),
        severity=str(payload.get("severity") or "Moderate"),
        priority=str(payload.get("priority") or _priority_from_severity(str(payload.get("severity") or "Moderate"))),
        state=str(payload.get("state") or "New"),
        impact=str(payload.get("impact") or "Medium"),
        urgency=str(payload.get("urgency") or "Medium"),
        assignment_group=str(payload.get("assignment_group") or "Service Desk")[:120],
        assigned_to=(str(payload.get("assigned_to"))[:120] if payload.get("assigned_to") else None),
        caller=str(payload.get("caller") or "WorkPilot User")[:120],
        cmdb_ci=(str(payload.get("cmdb_ci"))[:160] if payload.get("cmdb_ci") else None),
        resolution_notes=payload.get("resolution_notes"),
        work_notes=payload.get("work_notes"),
        comments=payload.get("comments"),
        source=source,
        mode=mode,
        servicenow_sys_id=servicenow_sys_id,
        servicenow_number=servicenow_number,
        opened_at=now,
        updated_at=now,
        created_at=now,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    index_incident(record, settings=settings, embeddings=embeddings)
    return record


def export_incidents_workbook(records: list[IncidentRecord]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Incidents"
    headers = [
        "Number",
        "Short description",
        "Description",
        "Category",
        "Subcategory",
        "Severity",
        "Priority",
        "State",
        "Impact",
        "Urgency",
        "Assignment group",
        "Assigned to",
        "Caller",
        "CI",
        "Opened",
        "Updated",
        "Resolved",
        "SLA breached",
        "Resolution notes",
        "Work notes",
    ]
    sheet.append(headers)
    header_fill = PatternFill("solid", fgColor="1F4E79")
    for cell in sheet[1]:
        cell.font = Font(color="FFFFFF", bold=True)
        cell.fill = header_fill
        cell.alignment = Alignment(vertical="center")
    for record in records:
        sheet.append(
            [
                record.number,
                record.short_description,
                record.description,
                record.category,
                record.subcategory or "",
                record.severity,
                record.priority,
                record.state,
                record.impact,
                record.urgency,
                record.assignment_group,
                record.assigned_to or "",
                record.caller,
                record.cmdb_ci or "",
                utcnow_iso(record.opened_at) or "",
                utcnow_iso(record.updated_at) or "",
                utcnow_iso(record.resolved_at) or "",
                "Yes" if record.sla_breached else "No",
                record.resolution_notes or "",
                record.work_notes or "",
            ]
        )
    widths = [18, 36, 48, 20, 18, 12, 16, 14, 12, 12, 24, 20, 22, 20, 22, 22, 22, 12, 40, 40]
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()


def incident_config_info(
    db: Session,
    *,
    settings: Settings,
    seed_loaded: bool = False,
) -> dict[str, Any]:
    record_count = int(db.execute(select(func.count(IncidentRecord.id))).scalar_one())
    return {
        "mode": settings.servicenow_mode,
        "servicenow_connected": settings.servicenow_configured,
        "instance_url": settings.servicenow_instance_url or None,
        "auth_mode": settings.servicenow_auth_mode,
        "seed_file": Path(settings.incident_seed_path).name
        if Path(settings.incident_seed_path).is_file()
        else None,
        "seed_loaded": seed_loaded or record_count > 0,
        "record_count": record_count,
        "demo_mode": settings.is_mock,
    }
