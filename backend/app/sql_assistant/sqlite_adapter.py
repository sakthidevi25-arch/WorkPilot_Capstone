from __future__ import annotations

import json
import re
import sqlite3
import time
from pathlib import Path
from typing import Any

from app.core.config import Settings
from app.sql_assistant.database_adapter import QueryResult


class SQLiteAdapter:
    provider = "sqlite"

    def __init__(self, settings: Settings):
        self.settings = settings
        self.root = Path(settings.sql_assistant_dir)
        self.path = self.root / "workpilot_sqlite.db"
        self.root.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=self.settings.sql_assistant_timeout_seconds)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute(f"PRAGMA busy_timeout = {self.settings.sql_assistant_timeout_seconds * 1000}")
        return connection

    def _initialize(self) -> None:
        with self._connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS sql_assistant_scripts (
                    name TEXT PRIMARY KEY,
                    description TEXT NOT NULL DEFAULT '',
                    sql_text TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS sql_assistant_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_email TEXT NOT NULL,
                    sql_text TEXT NOT NULL,
                    operation TEXT NOT NULL,
                    status TEXT NOT NULL,
                    affected_rows INTEGER NOT NULL DEFAULT 0,
                    execution_ms INTEGER NOT NULL DEFAULT 0,
                    error_message TEXT,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS sql_assistant_pending (
                    id TEXT PRIMARY KEY,
                    user_email TEXT NOT NULL,
                    sql_text TEXT NOT NULL,
                    operation TEXT NOT NULL,
                    parameters_json TEXT NOT NULL DEFAULT '{}',
                    destructive INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    status TEXT NOT NULL DEFAULT 'pending'
                );
                """
            )
            columns = {row[1] for row in db.execute("PRAGMA table_info(sql_assistant_pending)")}
            if "parameters_json" not in columns:
                db.execute("ALTER TABLE sql_assistant_pending ADD COLUMN parameters_json TEXT NOT NULL DEFAULT '{}'")
            if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='Department'").fetchone():
                db.executescript(
                    """
                    CREATE TABLE Department (DepartmentId INTEGER PRIMARY KEY, DepartmentName TEXT NOT NULL, Location TEXT NOT NULL);
                    CREATE TABLE Employee (EmployeeId INTEGER PRIMARY KEY, EmployeeName TEXT NOT NULL, Email TEXT NOT NULL UNIQUE, Salary REAL NOT NULL, DepartmentId INTEGER REFERENCES Department(DepartmentId), JoiningDate TEXT NOT NULL);
                    CREATE TABLE Project (ProjectId INTEGER PRIMARY KEY, ProjectName TEXT NOT NULL, DepartmentId INTEGER REFERENCES Department(DepartmentId), StartDate TEXT NOT NULL, Status TEXT NOT NULL);
                    CREATE TABLE EmployeeProject (EmployeeId INTEGER NOT NULL REFERENCES Employee(EmployeeId), ProjectId INTEGER NOT NULL REFERENCES Project(ProjectId), AssignedDate TEXT NOT NULL, PRIMARY KEY(EmployeeId, ProjectId));
                    CREATE INDEX idx_employee_department ON Employee(DepartmentId);
                    CREATE INDEX idx_project_department ON Project(DepartmentId);
                    CREATE VIEW vw_EmployeeDetails AS SELECT e.EmployeeId, e.EmployeeName, e.Email, e.Salary, d.DepartmentName, d.Location FROM Employee e LEFT JOIN Department d ON d.DepartmentId = e.DepartmentId;
                    CREATE VIEW vw_DepartmentSummary AS SELECT d.DepartmentId, d.DepartmentName, COUNT(e.EmployeeId) AS EmployeeCount, COALESCE(AVG(e.Salary), 0) AS AverageSalary FROM Department d LEFT JOIN Employee e ON e.DepartmentId = d.DepartmentId GROUP BY d.DepartmentId, d.DepartmentName;
                    """
                )
                departments = [(1, "Engineering", "Austin"), (2, "Finance", "New York"), (3, "People Operations", "London"), (4, "Sales", "Chicago")]
                employees = [(i, name, f"{name.lower().replace(' ', '.')}@demo.workpilot.local", salary, department, f"202{(i % 5) + 1}-0{(i % 9) + 1}-15") for i, name, salary, department in [
                    (1, "Ava Patel", 92000, 1), (2, "Liam Chen", 87000, 1), (3, "Maya Brooks", 78000, 1), (4, "Noah Wilson", 74000, 2), (5, "Ella Martin", 69000, 2), (6, "Oliver Davis", 64000, 2), (7, "Sophia Clark", 81000, 3), (8, "Ethan Lewis", 59000, 3), (9, "Isla Walker", 61000, 3), (10, "James Hall", 88000, 4), (11, "Mia Allen", 72000, 4), (12, "Lucas Young", 68000, 4), (13, "Grace King", 97000, 1), (14, "Henry Wright", 53000, None), (15, "Zoe Scott", 76000, 1), (16, "Jack Green", 62000, None), (17, "Nora Baker", 71000, 2), (18, "Finn Adams", 66000, 4)]]
                db.executemany("INSERT INTO Department VALUES (?, ?, ?)", departments)
                db.executemany("INSERT INTO Employee VALUES (?, ?, ?, ?, ?, ?)", employees)
                db.executemany("INSERT INTO Project VALUES (?, ?, ?, ?, ?)", [(1, "Customer Portal", 1, "2025-01-10", "Active"), (2, "Revenue Forecast", 2, "2025-02-01", "Active"), (3, "Onboarding Refresh", 3, "2024-10-12", "Complete"), (4, "CRM Upgrade", 4, "2025-03-22", "Planning")])
                db.executemany("INSERT INTO EmployeeProject VALUES (?, ?, ?)", [(1, 1, "2025-01-12"), (2, 1, "2025-01-12"), (4, 2, "2025-02-05"), (7, 3, "2024-10-20"), (10, 4, "2025-03-25")])
                db.executemany("INSERT INTO sql_assistant_scripts(name, description, sql_text) VALUES (?, ?, ?)", [("GetEmployeesByDepartment", "Procedure-like parameterized employee lookup. SQLite scripts are not native stored procedures.", "SELECT * FROM vw_EmployeeDetails WHERE DepartmentName = :department_name ORDER BY EmployeeName;")])

    def health(self) -> dict[str, Any]:
        with self._connect() as db:
            version = db.execute("SELECT sqlite_version() AS version").fetchone()["version"]
            integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
        return {"provider": self.provider, "name": self.path.name, "path": str(self.path), "sqlite_version": version, "integrity": integrity, "foreign_keys": True}

    def explorer(self) -> dict[str, Any]:
        with self._connect() as db:
            rows = db.execute("SELECT type, name, tbl_name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY type, name").fetchall()
        grouped = {key: [] for key in ("tables", "views", "indexes", "triggers", "scripts")}
        for row in rows:
            kind = {"table": "tables", "view": "views", "index": "indexes", "trigger": "triggers"}.get(row["type"])
            if kind:
                grouped[kind].append({"name": row["name"], "table_name": row["tbl_name"], "definition": row["sql"] or ""})
        with self._connect() as db:
            grouped["scripts"] = [dict(row) for row in db.execute("SELECT name, description, sql_text, updated_at FROM sql_assistant_scripts ORDER BY name")]
        return grouped

    def table_schema(self, table_name: str) -> dict[str, Any]:
        self._validate_identifier(table_name)
        with self._connect() as db:
            exists = db.execute("SELECT type FROM sqlite_master WHERE name = ?", (table_name,)).fetchone()
            if not exists:
                raise ValueError("Database object not found.")
            columns = [dict(row) for row in db.execute(f'PRAGMA table_info("{table_name}")')]
            foreign_keys = [dict(row) for row in db.execute(f'PRAGMA foreign_key_list("{table_name}")')]
            indexes = [dict(row) for row in db.execute(f'PRAGMA index_list("{table_name}")')]
            definition = db.execute("SELECT sql FROM sqlite_master WHERE name = ?", (table_name,)).fetchone()[0] or ""
        return {"name": table_name, "type": exists["type"], "columns": columns, "foreign_keys": foreign_keys, "indexes": indexes, "definition": definition}

    def relationships(self) -> list[dict[str, Any]]:
        relationships: list[dict[str, Any]] = []
        for item in self.explorer()["tables"]:
            for fk in self.table_schema(item["name"])["foreign_keys"]:
                relationships.append({"from_table": item["name"], "from_column": fk["from"], "to_table": fk["table"], "to_column": fk["to"], "on_update": fk["on_update"], "on_delete": fk["on_delete"]})
        return relationships

    def execute(self, sql: str, params: Any = (), *, read_only: bool = False) -> QueryResult:
        started = time.perf_counter()
        with self._connect() as db:
            if read_only:
                db.execute("PRAGMA query_only = ON")
            cursor = db.execute(sql, params)
            columns = [description[0] for description in cursor.description or []]
            rows = [dict(row) for row in cursor.fetchmany(self.settings.sql_assistant_max_rows)] if columns else []
            affected = cursor.rowcount if cursor.rowcount >= 0 else len(rows)
            if not read_only:
                db.commit()
        return QueryResult(columns, rows, affected, int((time.perf_counter() - started) * 1000))

    def backup(self, destination: Path) -> Path:
        destination.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as source, sqlite3.connect(destination) as target:
            source.backup(target)
        return destination

    def restore(self, source: Path) -> None:
        if not source.is_file():
            raise ValueError("Backup file not found.")
        with sqlite3.connect(source) as source_db, self._connect() as target:
            source_db.backup(target)
        self._initialize()

    @staticmethod
    def _validate_identifier(value: str) -> None:
        if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", value):
            raise ValueError("Invalid database object name.")
