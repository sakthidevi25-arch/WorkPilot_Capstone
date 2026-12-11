from __future__ import annotations

import re
from dataclasses import dataclass


class SQLSafetyError(ValueError):
    pass


@dataclass(frozen=True)
class SQLInspection:
    sql: str
    operation: str
    is_read_only: bool
    requires_confirmation: bool
    destructive: bool


_OPERATION_RE = re.compile(r"^\s*(SELECT|INSERT|UPDATE|DELETE|CREATE|ALTER|DROP|WITH|EXPLAIN|PRAGMA)\b", re.I)
_FORBIDDEN_RE = re.compile(r"\b(ATTACH|DETACH|VACUUM\s+INTO|LOAD_EXTENSION)\b", re.I)
_DESTRUCTIVE_RE = re.compile(r"^\s*DROP\s+(TABLE|VIEW|INDEX|TRIGGER)\b", re.I)
_WRITE_RE = re.compile(r"^\s*(INSERT|UPDATE|DELETE|CREATE|ALTER|DROP)\b", re.I)


def _strip_comments(sql: str) -> str:
    without_block = re.sub(r"/\*.*?\*/", " ", sql, flags=re.S)
    return re.sub(r"--[^\n]*", " ", without_block)


def inspect_sql(sql: str) -> SQLInspection:
    if not sql or not sql.strip():
        raise SQLSafetyError("SQL cannot be empty.")
    cleaned = _strip_comments(sql).strip()
    if cleaned.endswith(";"):
        cleaned = cleaned[:-1].rstrip()
    if ";" in cleaned:
        raise SQLSafetyError("Only one SQL statement may be executed at a time.")
    if _FORBIDDEN_RE.search(cleaned):
        raise SQLSafetyError("ATTACH, DETACH, extension loading and filesystem-targeted VACUUM are disabled.")
    match = _OPERATION_RE.match(cleaned)
    if not match:
        raise SQLSafetyError("Only supported SQLite SQL operations may be executed.")
    operation = match.group(1).upper()
    if operation == "WITH":
        tail = re.sub(r"^\s*WITH\b.*?\b(SELECT|INSERT|UPDATE|DELETE)\b", r"\1", cleaned, count=1, flags=re.I | re.S)
        operation = (re.match(r"^\s*(SELECT|INSERT|UPDATE|DELETE)", tail, re.I) or ["", "WITH"])[1].upper()
    if operation == "PRAGMA" and not re.match(r"^\s*PRAGMA\s+(table_info|foreign_key_list|index_list|index_info|database_list|user_version)\b", cleaned, re.I):
        raise SQLSafetyError("Only read-only schema PRAGMA statements are allowed.")
    destructive = bool(_DESTRUCTIVE_RE.match(cleaned))
    return SQLInspection(
        sql=cleaned,
        operation=operation,
        is_read_only=operation in {"SELECT", "EXPLAIN", "PRAGMA"},
        requires_confirmation=bool(_WRITE_RE.match(cleaned)),
        destructive=destructive,
    )


def validate_write_scope(inspection: SQLInspection, *, allow_full_table: bool = False) -> None:
    if inspection.operation not in {"UPDATE", "DELETE"} or allow_full_table:
        return
    if not re.search(r"\bWHERE\b", inspection.sql, re.I):
        raise SQLSafetyError("UPDATE and DELETE require a WHERE clause unless a full-table operation is explicitly approved.")
