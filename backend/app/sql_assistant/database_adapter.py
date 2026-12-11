from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol


@dataclass(frozen=True)
class QueryResult:
    columns: list[str]
    rows: list[dict[str, Any]]
    affected_rows: int
    execution_ms: int


class DatabaseAdapter(Protocol):
    provider: str

    def health(self) -> dict[str, Any]: ...
    def explorer(self) -> dict[str, Any]: ...
    def table_schema(self, table_name: str) -> dict[str, Any]: ...
    def relationships(self) -> list[dict[str, Any]]: ...
    def execute(self, sql: str, params: Any = (), *, read_only: bool = False) -> QueryResult: ...
    def backup(self, destination: Path) -> Path: ...
    def restore(self, source: Path) -> None: ...
