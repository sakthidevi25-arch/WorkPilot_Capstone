from __future__ import annotations

import asyncio
import json
import re
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.models.knowledge import User
from app.schemas.sql_assistant import SQLAssistantResponse, SQLInspectionInfo, SQLResult
from app.services.identity import audit
from app.services.llm import LLMService
from app.sql_assistant.sql_safety import SQLSafetyError, inspect_sql, validate_write_scope
from app.sql_assistant.sqlite_adapter import SQLiteAdapter


def adapter(settings: Settings) -> SQLiteAdapter:
    return SQLiteAdapter(settings)


def result_schema(result) -> SQLResult:
    return SQLResult(columns=result.columns, rows=result.rows, affected_rows=result.affected_rows, execution_ms=result.execution_ms)


def inspection_schema(inspection, *, error: str | None = None) -> SQLInspectionInfo:
    return SQLInspectionInfo(sql=inspection.sql, operation=inspection.operation, is_read_only=inspection.is_read_only, requires_confirmation=inspection.requires_confirmation, destructive=inspection.destructive, valid=error is None, error=error)


def validate(sql: str, *, allow_full_table: bool = False) -> tuple[Any | None, SQLInspectionInfo]:
    try:
        inspection = inspect_sql(sql)
        validate_write_scope(inspection, allow_full_table=allow_full_table)
        return inspection, inspection_schema(inspection)
    except SQLSafetyError as exc:
        fallback = type("Inspection", (), {"sql": sql, "operation": "UNKNOWN", "is_read_only": False, "requires_confirmation": True, "destructive": False})()
        return None, inspection_schema(fallback, error=str(exc))


def schema_context(db: SQLiteAdapter) -> str:
    explorer = db.explorer()
    parts: list[str] = []
    for table in explorer["tables"]:
        schema = db.table_schema(table["name"])
        columns = ", ".join(f"{column['name']} {column['type']}" for column in schema["columns"])
        foreign_keys = ", ".join(f"{item['from']} -> {item['table']}.{item['to']}" for item in schema["foreign_keys"])
        parts.append(f"TABLE {table['name']}: {columns}; FKs: {foreign_keys or 'none'}")
    for view in explorer["views"]:
        parts.append(f"VIEW {view['name']}: {view['definition']}")
    return "\n".join(parts)[:25_000]


def deterministic_sql(prompt: str, db: SQLiteAdapter) -> tuple[str | None, str]:
    text = prompt.strip().lower()
    if "all tables" in text or "list tables" in text or "what tables" in text:
        return "SELECT name, type FROM sqlite_master WHERE type IN ('table', 'view') AND name NOT LIKE 'sqlite_%' ORDER BY type, name", "database_exploration"
    table_match = re.search(r"(?:explain|describe|schema for|about)\s+(?:the\s+)?([a-z_][a-z0-9_]*)", text)
    if table_match:
        name = table_match.group(1)
        known = {item["name"].lower() for item in db.explorer()["tables"] + db.explorer()["views"]}
        if name not in known:
            return None, "schema_question"
        return f"PRAGMA table_info(\"{name}\")", "schema_question"
    if "without a department" in text or "no department" in text:
        return "SELECT e.* FROM Employee e LEFT JOIN Department d ON d.DepartmentId = e.DepartmentId WHERE e.DepartmentId IS NULL ORDER BY e.EmployeeName", "natural_language_query"
    if "earning more than" in text or "salary greater than" in text:
        amount = re.search(r"(?:more than|greater than)\s+\$?([0-9]+(?:\.[0-9]+)?)", text)
        value = amount.group(1) if amount else "50000"
        return f"SELECT * FROM Employee WHERE Salary > {value} ORDER BY Salary DESC", "natural_language_query"
    if "employee" in text and ("show" in text or "list" in text or "find" in text):
        return "SELECT * FROM Employee ORDER BY EmployeeName", "natural_language_query"
    if text.startswith("select ") or text.startswith("with "):
        return prompt.strip(), "sql_query"
    return None, "natural_language_request"


async def generate_sql(prompt: str, *, settings: Settings, llm: LLMService, db: SQLiteAdapter) -> tuple[str | None, str, str]:
    deterministic, intent = deterministic_sql(prompt, db)
    if deterministic or settings.is_mock:
        return deterministic, intent, "deterministic"
    response = await llm.complete_json(
        system="You are a SQLite SQL assistant. Return JSON only. Never invent tables or columns. Generate one statement only. Use named parameters for user values.",
        prompt=f"Database schema:\n{schema_context(db)}\n\nUser request:\n{prompt}\n\nReturn keys sql, intent, explanation. If the request cannot be safely answered from the schema, return null sql.",
        temperature=0.1,
        max_tokens=1200,
        complexity="simple",
    )
    return (str(response["sql"]).strip() if response.get("sql") else None, str(response.get("intent") or intent), "ai")


def create_approval(db: SQLiteAdapter, *, user: User, sql: str, operation: str, destructive: bool, parameters: dict[str, Any] | None = None) -> str:
    approval_id = str(uuid.uuid4())
    with db._connect() as connection:
        connection.execute("INSERT INTO sql_assistant_pending(id, user_email, sql_text, operation, parameters_json, destructive) VALUES (?, ?, ?, ?, ?, ?)", (approval_id, user.email, sql, operation, json.dumps(parameters or {}, default=str), int(destructive)))
        connection.commit()
    return approval_id


def execute_approved(db: SQLiteAdapter, *, user: User, approval_id: str, settings: Settings) -> SQLResult:
    with db._connect() as connection:
        pending = connection.execute("SELECT * FROM sql_assistant_pending WHERE id = ? AND status = 'pending' AND user_email = ?", (approval_id, user.email)).fetchone()
        if not pending:
            raise AppError("Approval was not found or has already been used.", status_code=404, code="sql_approval_not_found")
        if pending["destructive"] and not any(Path(settings.sql_assistant_dir).glob("backups/*.db")):
            raise AppError("Create a database backup before approving this destructive operation.", status_code=409, code="sql_backup_required")
        connection.execute("UPDATE sql_assistant_pending SET status = 'approved' WHERE id = ?", (approval_id,))
        connection.commit()
    inspection = inspect_sql(pending["sql_text"])
    result = db.execute(inspection.sql, json.loads(pending["parameters_json"] or "{}"), read_only=False)
    with db._connect() as connection:
        connection.execute("UPDATE sql_assistant_pending SET status = 'executed' WHERE id = ?", (approval_id,))
        connection.execute("INSERT INTO sql_assistant_history(user_email, sql_text, operation, status, affected_rows, execution_ms) VALUES (?, ?, ?, 'success', ?, ?)", (user.email, inspection.sql, inspection.operation, result.affected_rows, result.execution_ms))
        connection.commit()
    return result_schema(result)


async def ask(request, *, settings: Settings, llm: LLMService, user: User, app_db: Session) -> SQLAssistantResponse:
    db = adapter(settings)
    sql, intent, provider = await generate_sql(request.prompt, settings=settings, llm=llm, db=db)
    if not sql:
        return SQLAssistantResponse(intent=intent, message="I could not map that request to the current SQLite schema. Ask about a known table, or provide a specific database operation.", demo_mode=settings.is_mock)
    inspection, info = validate(sql)
    if not inspection:
        return SQLAssistantResponse(intent=intent, message=info.error or "SQL validation failed.", sql=sql, inspection=info, demo_mode=settings.is_mock)
    result = None
    approval_id = None
    if inspection.is_read_only and request.execute_select:
        executed = db.execute(inspection.sql, read_only=True)
        result = result_schema(executed)
        _record_history(db, user, inspection.sql, inspection.operation, "success", executed.affected_rows, executed.execution_ms)
        message = f"Executed read-only {inspection.operation} query with {len(executed.rows)} returned row(s)."
    else:
        approval_id = create_approval(db, user=user, sql=inspection.sql, operation=inspection.operation, destructive=inspection.destructive)
        message = "SQL generated and validated. Review the preview and approve before execution."
    audit(app_db, user=user, project_id=None, action="sql_assistant.asked", resource_type="sql_query", detail=f"{inspection.operation}: {inspection.sql[:500]}")
    app_db.commit()
    return SQLAssistantResponse(intent=intent, message=message, sql=inspection.sql, inspection=info, result=result, approval_id=approval_id, demo_mode=settings.is_mock)


def _record_history(db: SQLiteAdapter, user: User, sql: str, operation: str, status: str, affected: int, execution_ms: int, error: str | None = None) -> None:
    with db._connect() as connection:
        connection.execute("INSERT INTO sql_assistant_history(user_email, sql_text, operation, status, affected_rows, execution_ms, error_message) VALUES (?, ?, ?, ?, ?, ?, ?)", (user.email, sql, operation, status, affected, execution_ms, error))
        connection.commit()
