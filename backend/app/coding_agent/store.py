from __future__ import annotations

import difflib
import hashlib
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.core.config import Settings
from app.core.errors import NotFoundError, ValidationAppError

_WORKSPACE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_APPROVAL_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def safe_relative_path(value: str) -> str:
    cleaned = (value or "").strip().replace("\\", "/")
    if not cleaned:
        raise ValidationAppError("Specify a repository file path.")
    if cleaned.startswith("/") or re.match(r"^[A-Za-z]:", cleaned):
        raise ValidationAppError("File paths must be relative to the workspace root.")
    if any(ord(char) < 32 for char in cleaned):
        raise ValidationAppError("File path contains unsupported control characters.")
    parts = [part for part in cleaned.split("/") if part not in {"", "."}]
    if not parts or any(part == ".." for part in parts):
        raise ValidationAppError("File path cannot traverse outside the workspace.")
    normalized = "/".join(parts)
    if len(normalized) > 1024:
        raise ValidationAppError("File path is too long.")
    return normalized


def decode_text(content: bytes, path: str) -> tuple[str, str, str]:
    if b"\x00" in content:
        raise ValidationAppError(f"{path} appears to be a binary file and cannot be edited.")
    if content.startswith(b"\xef\xbb\xbf"):
        text = content.decode("utf-8-sig")
        encoding = "utf-8-sig"
    else:
        try:
            text = content.decode("utf-8")
            encoding = "utf-8"
        except UnicodeDecodeError:
            try:
                text = content.decode("cp1252")
                encoding = "cp1252"
            except UnicodeDecodeError as exc:
                raise ValidationAppError(
                    f"{path} uses an unsupported text encoding.", details={"path": path}
                ) from exc
    crlf = text.count("\r\n")
    lf = text.count("\n") - crlf
    cr = text.count("\r") - crlf
    if crlf and crlf >= lf and crlf >= cr:
        newline = "CRLF"
    elif cr and cr > lf:
        newline = "CR"
    else:
        newline = "LF"
    return text, encoding, newline


def to_lf(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def encode_text(text: str, encoding: str = "utf-8", newline: str = "LF") -> bytes:
    normalized = to_lf(text)
    if newline == "CRLF":
        normalized = normalized.replace("\n", "\r\n")
    elif newline == "CR":
        normalized = normalized.replace("\n", "\r")
    try:
        return normalized.encode(encoding if encoding != "utf-8-sig" else "utf-8-sig")
    except (LookupError, UnicodeEncodeError):
        return normalized.encode("utf-8")


def content_sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def diff_payload(original: str, proposed: str, path: str) -> tuple[str, int, int, int]:
    original_lf = to_lf(original)
    proposed_lf = to_lf(proposed)
    diff = "".join(
        difflib.unified_diff(
            original_lf.splitlines(keepends=True),
            proposed_lf.splitlines(keepends=True),
            fromfile=f"a/{path}",
            tofile=f"b/{path}",
            n=3,
        )
    )
    matcher = difflib.SequenceMatcher(a=original_lf.splitlines(), b=proposed_lf.splitlines())
    added = 0
    removed = 0
    changed = 0
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "insert":
            added += j2 - j1
        elif tag == "delete":
            removed += i2 - i1
        elif tag == "replace":
            changed += max(i2 - i1, j2 - j1)
    return diff, added, removed, changed


class WorkspaceStore:
    """Stores imported repository snapshots, pending approvals and history.

    Each workspace keeps two trees: ``base`` (the last imported/exported
    revision) and ``working`` (the editable local copy). HITL edits write only
    to ``working`` after approval, and export only uploads the diff between the
    two trees to a feature branch.
    """

    def __init__(self, settings: Settings) -> None:
        self.root = Path(settings.coding_agent_dir)
        self.workspaces_dir = self.root / "workspaces"
        self.pending_dir = self.root / "pending"
        self.history_file = self.root / "history.jsonl"
        self.connection_file = self.root / "connection.json"
        self.workspaces_dir.mkdir(parents=True, exist_ok=True)
        self.pending_dir.mkdir(parents=True, exist_ok=True)

    def _check_id(self, value: str, label: str) -> str:
        cleaned = (value or "").strip()
        if not _WORKSPACE_ID_RE.match(cleaned):
            raise NotFoundError(f"{label} not found.")
        return cleaned

    def workspace_dir(self, workspace_id: str) -> Path:
        return self.workspaces_dir / self._check_id(workspace_id, "Workspace")

    def base_dir(self, workspace_id: str) -> Path:
        return self.workspace_dir(workspace_id) / "base"

    def working_dir(self, workspace_id: str) -> Path:
        return self.workspace_dir(workspace_id) / "working"

    def meta_path(self, workspace_id: str) -> Path:
        return self.workspace_dir(workspace_id) / "meta.json"

    def create_workspace(
        self,
        *,
        repo_full_name: str,
        branch: str,
        commit_sha: str,
    ) -> dict[str, Any]:
        workspace_id = uuid.uuid4().hex[:12]
        directory = self.workspaces_dir / workspace_id
        (directory / "base").mkdir(parents=True, exist_ok=True)
        (directory / "working").mkdir(parents=True, exist_ok=True)
        meta: dict[str, Any] = {
            "id": workspace_id,
            "repo_full_name": repo_full_name,
            "branch": branch,
            "commit_sha": commit_sha,
            "created_at": now_iso(),
            "updated_at": now_iso(),
            "files": {},
            "last_export": None,
        }
        self.save_meta(meta)
        return meta

    def save_meta(self, meta: dict[str, Any]) -> None:
        meta["updated_at"] = now_iso()
        path = self.meta_path(meta["id"])
        path.write_text(json.dumps(meta, indent=2), encoding="utf-8")

    def get_meta(self, workspace_id: str) -> dict[str, Any]:
        path = self.meta_path(workspace_id)
        if not path.is_file():
            raise NotFoundError("Coding Agent workspace not found.")
        try:
            meta = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise NotFoundError("Coding Agent workspace metadata is unreadable.") from exc
        if not isinstance(meta, dict):
            raise NotFoundError("Coding Agent workspace metadata is invalid.")
        return meta

    def list_workspaces(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for path in self.workspaces_dir.glob("*/meta.json"):
            try:
                meta = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if isinstance(meta, dict) and meta.get("id"):
                items.append(meta)
        items.sort(key=lambda item: str(item.get("updated_at") or ""), reverse=True)
        return items

    def resolve_path(self, workspace_id: str, path: str, *, tree: str = "working") -> Path:
        relative = safe_relative_path(path)
        root = (self.base_dir(workspace_id) if tree == "base" else self.working_dir(workspace_id)).resolve()
        target = (root / relative).resolve()
        if target != root and root not in target.parents:
            raise ValidationAppError("File path cannot traverse outside the workspace.")
        return target

    def read_bytes(self, workspace_id: str, path: str, *, tree: str = "working") -> bytes:
        target = self.resolve_path(workspace_id, path, tree=tree)
        if not target.is_file():
            raise NotFoundError("Workspace file not found.")
        return target.read_bytes()

    def exists(self, workspace_id: str, path: str, *, tree: str = "working") -> bool:
        return self.resolve_path(workspace_id, path, tree=tree).is_file()

    def write_bytes(self, workspace_id: str, path: str, content: bytes, *, tree: str = "working") -> Path:
        target = self.resolve_path(workspace_id, path, tree=tree)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        return target

    def copy_working_to_base(self, workspace_id: str, paths: list[str]) -> None:
        for path in paths:
            content = self.read_bytes(workspace_id, path, tree="working")
            self.write_bytes(workspace_id, path, content, tree="base")

    def list_working_paths(self, workspace_id: str) -> list[str]:
        root = self.working_dir(workspace_id)
        if not root.is_dir():
            return []
        return sorted(
            str(path.relative_to(root)).replace("\\", "/")
            for path in root.rglob("*")
            if path.is_file()
        )

    def changed_paths(self, workspace_id: str, meta: dict[str, Any]) -> list[str]:
        changed: list[str] = []
        knobs = set(meta.get("files", {}).keys()) | set(self.list_working_paths(workspace_id))
        for path in sorted(knobs):
            working = self.resolve_path(workspace_id, path, tree="working")
            base = self.resolve_path(workspace_id, path, tree="base")
            if working.is_file() and base.is_file():
                if working.read_bytes() != base.read_bytes():
                    changed.append(path)
            elif working.is_file() or base.is_file():
                changed.append(path)
        return changed

    def pending_path(self, approval_id: str) -> Path:
        return self.pending_dir / f"{self._check_id(approval_id, 'Approval')}.json"

    def create_pending(
        self,
        *,
        user_email: str,
        workspace_id: str,
        kind: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        approval_id = uuid.uuid4().hex
        record: dict[str, Any] = {
            "id": approval_id,
            "user_email": user_email,
            "workspace_id": workspace_id,
            "kind": kind,
            "status": "pending",
            "created_at": now_iso(),
            "payload": payload,
        }
        self.save_pending(record)
        return record

    def save_pending(self, record: dict[str, Any]) -> None:
        self.pending_path(record["id"]).write_text(
            json.dumps(record, indent=2), encoding="utf-8"
        )

    def get_pending(self, approval_id: str) -> dict[str, Any]:
        path = self.pending_path(approval_id)
        if not path.is_file():
            raise NotFoundError("Approval was not found or has already been used.")
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise NotFoundError("Approval record is unreadable.") from exc
        if not isinstance(record, dict):
            raise NotFoundError("Approval record is invalid.")
        return record

    def list_pending(self, *, workspace_id: str | None = None) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for path in self.pending_dir.glob("*.json"):
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if not isinstance(record, dict):
                continue
            if record.get("status") != "pending":
                continue
            if workspace_id and record.get("workspace_id") != workspace_id:
                continue
            items.append(record)
        items.sort(key=lambda item: str(item.get("created_at") or ""), reverse=True)
        return items

    def record_history(
        self,
        *,
        user_email: str,
        workspace_id: str,
        operation: str,
        status: str,
        path: str = "",
        detail: str = "",
    ) -> None:
        record = {
            "id": uuid.uuid4().hex,
            "user_email": user_email,
            "workspace_id": workspace_id,
            "operation": operation,
            "status": status,
            "path": path,
            "detail": detail[:1000],
            "created_at": now_iso(),
        }
        with self.history_file.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record) + "\n")

    def read_history(self, *, limit: int = 100) -> list[dict[str, Any]]:
        if not self.history_file.is_file():
            return []
        lines = self.history_file.read_text(encoding="utf-8").splitlines()
        items: list[dict[str, Any]] = []
        for line in reversed(lines):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(item, dict):
                items.append(item)
            if len(items) >= limit:
                break
        return items

    def read_connection(self) -> dict[str, Any]:
        if not self.connection_file.is_file():
            return {}
        try:
            data = json.loads(self.connection_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        return data if isinstance(data, dict) else {}

    def save_connection(self, data: dict[str, Any]) -> None:
        self.connection_file.write_text(json.dumps(data, indent=2), encoding="utf-8")
