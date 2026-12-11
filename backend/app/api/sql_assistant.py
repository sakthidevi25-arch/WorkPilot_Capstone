from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_current_user, get_workflow
from app.core.config import Settings
from app.core.errors import ValidationAppError
from app.models.db import get_db
from app.models.knowledge import User
from app.schemas.sql_assistant import (
    SQLApproveRequest,
    SQLAskRequest,
    SQLAssistantResponse,
    SQLExecuteRequest,
    SQLGenerateRequest,
    SQLInspectionInfo,
    SQLPreviewResponse,
    SQLRestoreRequest,
    SQLResult,
    SQLScriptRequest,
)
from app.services.sql_assistant import (
    _record_history,
    adapter,
    ask,
    create_approval,
    execute_approved,
    generate_sql,
    inspect_sql,
    inspection_schema,
    result_schema,
    validate,
)
from app.sql_assistant.sql_safety import SQLSafetyError, validate_write_scope

router = APIRouter(prefix="/api/sql-assistant", tags=["sql-assistant"])


def _db(settings: Settings):
    return adapter(settings)


@router.get("/database")
def database_info(settings: Settings = Depends(get_app_settings), _user: User = Depends(get_current_user)):
    return _db(settings).health()


@router.get("/explorer")
def explorer(settings: Settings = Depends(get_app_settings), _user: User = Depends(get_current_user)):
    return _db(settings).explorer()


@router.get("/tables")
def tables(settings: Settings = Depends(get_app_settings), _user: User = Depends(get_current_user)):
    return {"items": _db(settings).explorer()["tables"]}


@router.get("/tables/{table_name}/schema")
def table_schema(table_name: str, settings: Settings = Depends(get_app_settings), _user: User = Depends(get_current_user)):
    try:
        return _db(settings).table_schema(table_name)
    except ValueError as exc:
        raise ValidationAppError(str(exc)) from exc


@router.get("/views")
def views(settings: Settings = Depends(get_app_settings), _user: User = Depends(get_current_user)):
    return {"items": _db(settings).explorer()["views"]}


@router.get("/indexes")
def indexes(settings: Settings = Depends(get_app_settings), _user: User = Depends(get_current_user)):
    return {"items": _db(settings).explorer()["indexes"]}


@router.get("/relationships")
def relationships(settings: Settings = Depends(get_app_settings), _user: User = Depends(get_current_user)):
    return {"items": _db(settings).relationships()}


@router.post("/generate-sql", response_model=SQLAssistantResponse)
async def generate(payload: SQLGenerateRequest, settings: Settings = Depends(get_app_settings), user: User = Depends(get_current_user), workflow=Depends(get_workflow), db: Session = Depends(get_db)):
    sql, intent, _provider = await generate_sql(payload.prompt, settings=settings, llm=workflow.llm, db=_db(settings))
    if not sql:
        return SQLAssistantResponse(intent=intent, message="No safe SQL could be generated from the current schema.", demo_mode=settings.is_mock)
    inspection, info = validate(sql)
    return SQLAssistantResponse(intent=intent, message=info.error or "SQL generated and validated. Review it before execution.", sql=sql, inspection=info, demo_mode=settings.is_mock)


@router.post("/ask", response_model=SQLAssistantResponse)
async def ask_sql(payload: SQLAskRequest, settings: Settings = Depends(get_app_settings), user: User = Depends(get_current_user), workflow=Depends(get_workflow), db: Session = Depends(get_db)):
    return await ask(payload, settings=settings, llm=workflow.llm, user=user, app_db=db)


@router.post("/validate-sql", response_model=SQLInspectionInfo)
def validate_sql(payload: SQLExecuteRequest):
    _inspection, info = validate(payload.sql, allow_full_table=payload.allow_full_table)
    return info


@router.post("/preview", response_model=SQLPreviewResponse)
def preview_sql(payload: SQLExecuteRequest, settings: Settings = Depends(get_app_settings), user: User = Depends(get_current_user)):
    db = _db(settings)
    inspection, info = validate(payload.sql, allow_full_table=payload.allow_full_table)
    if not inspection:
        return SQLPreviewResponse(inspection=info, message=info.error or "SQL validation failed.")
    if inspection.is_read_only:
        try:
            result = db.execute(inspection.sql, payload.parameters, read_only=True)
            return SQLPreviewResponse(inspection=info, result=result_schema(result), message="Read-only query validated and executed for preview.")
        except Exception as exc:  # noqa: BLE001
            return SQLPreviewResponse(inspection=info.model_copy(update={"valid": False, "error": str(exc)}), message="Query preview failed.")
    approval_id = create_approval(db, user=user, sql=inspection.sql, operation=inspection.operation, destructive=inspection.destructive, parameters=payload.parameters)
    return SQLPreviewResponse(inspection=info, approval_id=approval_id, backup_available=any(Path(settings.sql_assistant_dir).glob("backups/*.db")), message="Review the operation and approve it explicitly before execution.")


@router.post("/execute", response_model=SQLAssistantResponse)
def execute_sql(payload: SQLExecuteRequest, settings: Settings = Depends(get_app_settings), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sqlite = _db(settings)
    inspection, info = validate(payload.sql, allow_full_table=payload.allow_full_table)
    if not inspection:
        return SQLAssistantResponse(intent="sql_query", message=info.error or "SQL validation failed.", sql=payload.sql, inspection=info, demo_mode=settings.is_mock)
    if not inspection.is_read_only and not payload.approval_id:
        approval_id = create_approval(_db(settings), user=user, sql=inspection.sql, operation=inspection.operation, destructive=inspection.destructive, parameters=payload.parameters)
        return SQLAssistantResponse(intent="sql_mutation", message="This operation is validated and waiting for explicit approval.", sql=inspection.sql, inspection=info, approval_id=approval_id, demo_mode=settings.is_mock)
    if payload.approval_id:
        result = execute_approved(sqlite, user=user, approval_id=payload.approval_id, settings=settings)
    else:
        executed = sqlite.execute(inspection.sql, payload.parameters, read_only=True)
        result = result_schema(executed)
        _record_history(sqlite, user, inspection.sql, inspection.operation, "success", executed.affected_rows, executed.execution_ms)
    return SQLAssistantResponse(intent="sql_query", message="SQL executed successfully.", sql=inspection.sql, inspection=info, result=result, demo_mode=settings.is_mock)


@router.post("/approve", response_model=SQLAssistantResponse)
def approve_sql(payload: SQLApproveRequest, settings: Settings = Depends(get_app_settings), user: User = Depends(get_current_user)):
    result = execute_approved(_db(settings), user=user, approval_id=payload.approval_id, settings=settings)
    return SQLAssistantResponse(intent="sql_mutation", message="Approved SQL executed successfully.", result=result, demo_mode=settings.is_mock)


@router.get("/scripts")
def scripts(settings: Settings = Depends(get_app_settings), _user: User = Depends(get_current_user)):
    db = _db(settings)
    with db._connect() as connection:
        return {"items": [dict(row) for row in connection.execute("SELECT name, description, sql_text, created_at, updated_at FROM sql_assistant_scripts ORDER BY name")]}


@router.post("/scripts")
def save_script(payload: SQLScriptRequest, settings: Settings = Depends(get_app_settings), user: User = Depends(get_current_user)):
    _inspection, info = validate(payload.sql_text)
    if not info.valid:
        raise ValidationAppError(info.error or "Script SQL is invalid.")
    db = _db(settings)
    with db._connect() as connection:
        connection.execute("INSERT INTO sql_assistant_scripts(name, description, sql_text, updated_at) VALUES (?, ?, ?, CURRENT_TIMESTAMP) ON CONFLICT(name) DO UPDATE SET description=excluded.description, sql_text=excluded.sql_text, updated_at=CURRENT_TIMESTAMP", (payload.name, payload.description, payload.sql_text))
        connection.commit()
    return {"name": payload.name, "message": "SQL script saved. SQLite scripts are procedure-like managed scripts, not native stored procedures."}


@router.post("/scripts/{name}/execute", response_model=SQLAssistantResponse)
def execute_script(name: str, payload: SQLExecuteRequest, settings: Settings = Depends(get_app_settings), user: User = Depends(get_current_user)):
    db = _db(settings)
    with db._connect() as connection:
        script = connection.execute("SELECT sql_text FROM sql_assistant_scripts WHERE name = ?", (name,)).fetchone()
    if not script:
        raise ValidationAppError("SQL script not found.")
    inspection, info = validate(script["sql_text"])
    if not inspection:
        return SQLAssistantResponse(intent="script", message=info.error or "Script validation failed.", inspection=info, demo_mode=settings.is_mock)
    if not inspection.is_read_only:
        approval_id = create_approval(db, user=user, sql=inspection.sql, operation=inspection.operation, destructive=inspection.destructive, parameters=payload.parameters)
        return SQLAssistantResponse(intent="script", message="Script validated. Approve it before execution.", sql=inspection.sql, inspection=info, approval_id=approval_id, demo_mode=settings.is_mock)
    executed = db.execute(inspection.sql, payload.parameters, read_only=True)
    _record_history(db, user, inspection.sql, inspection.operation, "success", executed.affected_rows, executed.execution_ms)
    return SQLAssistantResponse(intent="script", message="SQL script executed successfully.", sql=inspection.sql, inspection=info, result=result_schema(executed), demo_mode=settings.is_mock)


@router.post("/explain", response_model=SQLAssistantResponse)
def explain_sql(payload: SQLExecuteRequest, settings: Settings = Depends(get_app_settings), user: User = Depends(get_current_user)):
    inspection, info = validate(payload.sql)
    if not inspection or not inspection.is_read_only:
        return SQLAssistantResponse(intent="explain", message="Only validated read-only SQL can be explained.", sql=payload.sql, inspection=info, demo_mode=settings.is_mock)
    db = _db(settings)
    plan = db.execute(f"EXPLAIN QUERY PLAN {inspection.sql}", payload.parameters, read_only=True)
    details = "; ".join(str(row.get("detail", "")) for row in plan.rows)
    return SQLAssistantResponse(intent="explain", message=f"SQLite execution plan: {details or 'No plan details returned.'}", sql=inspection.sql, inspection=info, result=result_schema(plan), demo_mode=settings.is_mock)


@router.post("/backup")
def backup(settings: Settings = Depends(get_app_settings), _user: User = Depends(get_current_user)):
    filename = f"workpilot_sqlite_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.db"
    path = _db(settings).backup(Path(settings.sql_assistant_dir) / "backups" / filename)
    return {"filename": filename, "path": str(path), "message": "SQLite backup created."}


@router.post("/restore")
def restore(payload: SQLRestoreRequest, settings: Settings = Depends(get_app_settings), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    filename = Path(payload.filename).name
    if filename != payload.filename or not filename.endswith(".db"):
        raise ValidationAppError("Choose a database backup from the SQL Assistant backups directory.")
    _db(settings).restore(Path(settings.sql_assistant_dir) / "backups" / filename)
    return {"message": "SQLite database restored. The explorer has been refreshed."}


@router.get("/history")
def history(settings: Settings = Depends(get_app_settings), _user: User = Depends(get_current_user)):
    db = _db(settings)
    with db._connect() as connection:
        rows = [dict(row) for row in connection.execute("SELECT id, user_email, sql_text, operation, status, affected_rows, execution_ms, error_message, created_at FROM sql_assistant_history ORDER BY id DESC LIMIT ?", (settings.sql_assistant_history_limit,))]
    return {"items": rows, "total": len(rows)}
