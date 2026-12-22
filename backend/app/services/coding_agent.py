from __future__ import annotations

import base64
import re
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.coding_agent.store import (
    WorkspaceStore,
    content_sha256,
    decode_text,
    diff_payload,
    encode_text,
    now_iso,
    safe_relative_path,
    to_lf,
)
from app.core.config import Settings
from app.core.errors import AppError, ValidationAppError
from app.models.knowledge import User
from app.schemas.coding_agent import (
    CodingAgentChangeInfo,
    CodingAgentConnectionInfo,
    CodingAgentConnectionRequest,
    CodingAgentEditProposalInfo,
    CodingAgentEditRequest,
    CodingAgentExportPreview,
    CodingAgentExportRequest,
    CodingAgentExportResult,
    CodingAgentFileInfo,
    CodingAgentFileListResponse,
    CodingAgentFileResponse,
    CodingAgentHistoryItem,
    CodingAgentHistoryResponse,
    CodingAgentImportRequest,
    CodingAgentLastExport,
    CodingAgentPendingInfo,
    CodingAgentPendingListResponse,
    CodingAgentRejectRequest,
    CodingAgentResponse,
    CodingAgentWorkspaceInfo,
    CodingAgentWorkspaceListResponse,
)
from app.schemas.knowledge import (
    GitHubBranchInfo,
    GitHubBranchListResponse,
    GitHubRepositoryInfo,
    GitHubRepositoryListResponse,
    GitHubValidationCheck,
)
from app.services.github_code import (
    LANGUAGE_BY_EXTENSION,
    MAX_EDITABLE_CHARACTERS,
    language_for_path,
    validate_code,
)
from app.services.github_sync import GitHubClient, sanitize_github_token
from app.services.identity import audit
from app.services.llm import LLMService
from app.services.secret_store import decrypt_secret, encrypt_secret

_SUPPORTED_EXTENSIONS = set(LANGUAGE_BY_EXTENSION)
_PREVIEW_DIFF_CHARS = 8000

SYSTEM_PROMPT = """You are WorkPilot Coding Agent, a senior software engineer editing a \
source file inside a local repository workspace imported from GitHub. Return only a JSON
object with these keys:
- proposed_code: the complete updated file content, not a patch or excerpt
- explanation: a concise explanation of what changed and why
- change_summary: an array of short bullet strings describing the changes

Rules:
1. Preserve the existing language, framework, naming, formatting, comments and conventions.
2. Make only changes required by the user's instruction. Never refactor unrelated code.
3. Keep imports coherent; add dependencies only when justified.
4. Do not invent files, APIs, packages or configuration that are not implied by the file.
5. Preserve public behaviour unless the instruction explicitly asks to change it.
6. Return valid, complete code with no Markdown fences and no placeholders.
7. If the request is unsafe, ambiguous or impossible from this file alone, explain in the
   explanation field and leave proposed_code as the unchanged original content.
"""


def _store(settings: Settings) -> WorkspaceStore:
    return WorkspaceStore(settings)


def _is_supported_path(path: str) -> bool:
    return Path(path).suffix.lower() in _SUPPORTED_EXTENSIONS


def _strip_code_fences(value: str) -> str:
    text = value.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[^\n]*\n?", "", text)
        text = re.sub(r"```\s*$", "", text)
    return text


def _resolve_token(settings: Settings) -> tuple[str, str]:
    store = _store(settings)
    data = store.read_connection()
    encrypted = data.get("token_encrypted")
    if isinstance(encrypted, str) and encrypted.strip():
        token = sanitize_github_token(decrypt_secret(encrypted, settings))
        if token:
            return token, "stored"
    env_token = sanitize_github_token(
        settings.github_token.get_secret_value() if settings.github_token else ""
    )
    if env_token:
        return env_token, "env"
    return "", "none"


def connection_info(settings: Settings) -> CodingAgentConnectionInfo:
    store = _store(settings)
    data = store.read_connection()
    token, source = _resolve_token(settings)
    repo = data.get("repo_full_name") if isinstance(data.get("repo_full_name"), str) else None
    repo = repo or settings.github_env_repo
    branch = data.get("branch") if isinstance(data.get("branch"), str) else None
    branch = branch or (settings.github_branch or "").strip() or "main"
    return CodingAgentConnectionInfo(
        token_configured=bool(token),
        repo_full_name=repo,
        branch=branch,
        source=source if token else "none",
        demo_mode=settings.is_mock,
    )


def save_connection(
    settings: Settings, payload: CodingAgentConnectionRequest
) -> CodingAgentConnectionInfo:
    store = _store(settings)
    data = store.read_connection()
    token = sanitize_github_token(payload.token or "")
    if token:
        data["token_encrypted"] = encrypt_secret(token, settings)
    if payload.repo_full_name is not None:
        data["repo_full_name"] = payload.repo_full_name
    if payload.branch is not None:
        data["branch"] = payload.branch.strip() or None
    store.save_connection(data)
    return connection_info(settings)


def _client(settings: Settings) -> GitHubClient:
    token, _source = _resolve_token(settings)
    if not token:
        raise AppError(
            "Connect a GitHub access token in the Coding Agent before importing or "
            "exporting repositories.",
            status_code=409,
            code="github_token_missing",
        )
    return GitHubClient(token=token, settings=settings)


def list_repositories(settings: Settings) -> GitHubRepositoryListResponse:
    info = connection_info(settings)
    client = _client(settings)
    try:
        repositories = client.list_repositories()
    finally:
        client.close()
    configured = (info.repo_full_name or "").lower()
    items: list[GitHubRepositoryInfo] = []
    seen: set[str] = set()
    for repository in repositories:
        full_name = repository.get("full_name")
        if not isinstance(full_name, str) or not full_name:
            continue
        key = full_name.lower()
        if key in seen:
            continue
        seen.add(key)
        items.append(
            GitHubRepositoryInfo(
                full_name=full_name,
                name=str(repository.get("name") or full_name.split("/")[-1]),
                default_branch=str(repository.get("default_branch") or "main"),
                private=bool(repository.get("private")),
                html_url=(
                    str(repository.get("html_url")) if repository.get("html_url") else None
                ),
                configured=key == configured,
            )
        )
    return GitHubRepositoryListResponse(
        items=items,
        total=len(items),
        configured_repo=info.repo_full_name,
        configured_branch=info.branch,
    )


def list_branches(settings: Settings, repo_full_name: str) -> GitHubBranchListResponse:
    repo = (repo_full_name or "").strip().strip("/")
    if len(repo.split("/")) != 2 or not all(repo.split("/")):
        raise ValidationAppError("Repository must use the owner/name format.")
    client = _client(settings)
    try:
        repository = client.repository(repo)
        branches = client.list_branches(repo)
    finally:
        client.close()
    items: list[GitHubBranchInfo] = []
    for branch in branches:
        name = branch.get("name")
        if not isinstance(name, str) or not name:
            continue
        commit = branch.get("commit")
        sha = commit.get("sha") if isinstance(commit, dict) else None
        items.append(
            GitHubBranchInfo(
                name=name,
                commit_sha=str(sha) if sha else None,
                protected=bool(branch.get("protected")),
            )
        )
    default_branch = repository.get("default_branch")
    return GitHubBranchListResponse(
        items=items,
        total=len(items),
        default_branch=str(default_branch) if default_branch else None,
    )


def _workspace_info(store: WorkspaceStore, meta: dict[str, Any]) -> CodingAgentWorkspaceInfo:
    workspace_id = str(meta["id"])
    files = meta.get("files") if isinstance(meta.get("files"), dict) else {}
    working_paths = set(store.list_working_paths(workspace_id))
    changed = store.changed_paths(workspace_id, meta)
    last_export = meta.get("last_export")
    parsed_export: CodingAgentLastExport | None = None
    if isinstance(last_export, dict) and last_export.get("feature_branch"):
        try:
            parsed_export = CodingAgentLastExport(**last_export)
        except ValueError:
            parsed_export = None
    return CodingAgentWorkspaceInfo(
        id=workspace_id,
        repo_full_name=str(meta.get("repo_full_name") or ""),
        branch=str(meta.get("branch") or "main"),
        commit_sha=str(meta.get("commit_sha") or ""),
        created_at=str(meta.get("created_at") or ""),
        updated_at=str(meta.get("updated_at") or ""),
        file_count=len(set(files) | working_paths),
        changed_count=len(changed),
        last_export=parsed_export,
    )


def import_repository(
    *,
    settings: Settings,
    payload: CodingAgentImportRequest,
    user: User,
    db: Session,
) -> CodingAgentResponse:
    store = _store(settings)
    repo = payload.repo_full_name
    branch = payload.branch
    client = _client(settings)
    files: dict[str, dict[str, Any]] = {}
    skipped = 0
    truncated = False
    try:
        commit_sha = client.branch_commit(repo, branch)
        tree = client.tree(repo, commit_sha)
        raw_entries = tree.get("tree") if isinstance(tree, dict) else None
        if not isinstance(raw_entries, list):
            raise AppError(
                "GitHub returned an invalid repository tree.",
                status_code=502,
                code="github_error",
            )
        candidates: list[tuple[str, str, int]] = []
        for entry in raw_entries:
            if not isinstance(entry, dict) or entry.get("type") != "blob":
                continue
            raw_path = str(entry.get("path") or "")
            try:
                path = safe_relative_path(raw_path)
            except ValidationAppError:
                skipped += 1
                continue
            if path == ".git" or path.startswith(".git/"):
                continue
            if not _is_supported_path(path):
                continue
            size = int(entry.get("size") or 0)
            if size > settings.github_max_file_bytes:
                skipped += 1
                continue
            sha = entry.get("sha")
            if not isinstance(sha, str) or not sha:
                continue
            candidates.append((path, sha, size))
        candidates.sort(key=lambda item: item[0].lower())
        truncated = len(candidates) > settings.github_max_files
        candidates = candidates[: settings.github_max_files]

        meta = store.create_workspace(
            repo_full_name=repo, branch=branch, commit_sha=commit_sha
        )
        workspace_id = str(meta["id"])
        for path, sha, size in candidates:
            try:
                content = client.blob(repo, sha)
                if b"\x00" in content or len(content) > settings.github_max_file_bytes:
                    skipped += 1
                    continue
                _text, encoding, newline = decode_text(content, path)
            except (AppError, ValidationAppError):
                skipped += 1
                continue
            store.write_bytes(workspace_id, path, content, tree="base")
            store.write_bytes(workspace_id, path, content, tree="working")
            files[path] = {
                "sha": sha,
                "size": len(content),
                "language": language_for_path(path),
                "encoding": encoding,
                "newline": newline,
            }
        meta["files"] = files
        store.save_meta(meta)
    finally:
        client.close()

    message = f"Imported {len(files)} file(s) from {repo}@{branch}."
    if truncated:
        message += f" Import stopped at the {settings.github_max_files}-file limit."
    if skipped:
        message += f" Skipped {skipped} unsupported, binary or oversized file(s)."
    store.record_history(
        user_email=user.email,
        workspace_id=workspace_id,
        operation="import",
        status="success",
        detail=message,
    )
    audit(
        db,
        user=user,
        project_id=None,
        action="coding_agent.repository.imported",
        resource_type="coding_agent_workspace",
        resource_id=workspace_id,
        detail=f"{repo}@{branch}@{commit_sha[:12]} files={len(files)} skipped={skipped}",
    )
    db.commit()
    return CodingAgentResponse(
        intent="repo_import",
        message=message,
        workspace=_workspace_info(store, meta),
        demo_mode=settings.is_mock,
    )


def list_workspaces(settings: Settings) -> CodingAgentWorkspaceListResponse:
    store = _store(settings)
    items = [_workspace_info(store, meta) for meta in store.list_workspaces()]
    return CodingAgentWorkspaceListResponse(items=items, total=len(items))


def get_workspace(settings: Settings, workspace_id: str) -> CodingAgentWorkspaceInfo:
    store = _store(settings)
    return _workspace_info(store, store.get_meta(workspace_id))


def list_files(
    settings: Settings, workspace_id: str, *, search: str | None = None
) -> CodingAgentFileListResponse:
    store = _store(settings)
    meta = store.get_meta(workspace_id)
    changed = set(store.changed_paths(workspace_id, meta))
    known = meta.get("files") if isinstance(meta.get("files"), dict) else {}
    paths = sorted(set(known) | set(store.list_working_paths(workspace_id)))
    query = (search or "").strip().lower()
    items: list[CodingAgentFileInfo] = []
    for path in paths:
        if query and query not in path.lower():
            continue
        try:
            working = store.resolve_path(workspace_id, path, tree="working")
        except ValidationAppError:
            continue
        size = working.stat().st_size if working.is_file() else int(
            (known.get(path) or {}).get("size") or 0
        )
        items.append(
            CodingAgentFileInfo(
                path=path,
                name=Path(path).name,
                language=language_for_path(path),
                size_bytes=size,
                changed=path in changed,
            )
        )
    return CodingAgentFileListResponse(
        workspace_id=workspace_id,
        items=items,
        total=len(items),
        changed=len(changed),
    )


def read_file(settings: Settings, workspace_id: str, path: str) -> CodingAgentFileResponse:
    store = _store(settings)
    meta = store.get_meta(workspace_id)
    file_path = safe_relative_path(path)
    if not _is_supported_path(file_path):
        raise ValidationAppError(
            f"{Path(file_path).name} is not a supported code or text configuration file."
        )
    working_bytes = store.read_bytes(workspace_id, file_path, tree="working")
    content, encoding, newline = decode_text(working_bytes, file_path)
    base_exists = store.exists(workspace_id, file_path, tree="base")
    original_content = ""
    if base_exists:
        base_bytes = store.read_bytes(workspace_id, file_path, tree="base")
        original_content, _base_encoding, _base_newline = decode_text(
            base_bytes, file_path
        )
    else:
        base_bytes = b""
    changed = working_bytes != base_bytes if base_exists else True
    return CodingAgentFileResponse(
        workspace_id=workspace_id,
        path=file_path,
        name=Path(file_path).name,
        language=language_for_path(file_path),
        content=content,
        original_content=original_content,
        changed=changed,
        encoding=encoding,
        newline=newline,
        size_bytes=len(working_bytes),
        line_count=len(content.splitlines()),
    )


def _edit_payload(
    record: dict[str, Any], *, status_override: str | None = None
) -> CodingAgentEditProposalInfo:
    payload = record.get("payload") if isinstance(record.get("payload"), dict) else {}
    checks: list[GitHubValidationCheck] = []
    for item in payload.get("validation") or []:
        if not isinstance(item, dict):
            continue
        try:
            checks.append(GitHubValidationCheck(**item))
        except ValueError:
            continue
    source = payload.get("source")
    if source not in {"ai", "manual"}:
        source = "manual"
    stored_status = status_override or str(record.get("status") or "pending")
    status = {
        "pending": "proposed",
        "executed": "applied",
        "rejected": "rejected",
    }.get(stored_status, "proposed")
    path = str(payload.get("path") or "")
    return CodingAgentEditProposalInfo(
        id=str(record.get("id") or ""),
        workspace_id=str(record.get("workspace_id") or ""),
        path=path,
        language=str(payload.get("language") or language_for_path(path)),
        instruction=str(payload.get("instruction") or ""),
        source=source,
        explanation=str(payload.get("explanation") or ""),
        original_content=str(payload.get("original_content") or ""),
        proposed_content=str(payload.get("proposed_content") or ""),
        diff=str(payload.get("diff") or ""),
        added_lines=int(payload.get("added_lines") or 0),
        removed_lines=int(payload.get("removed_lines") or 0),
        changed_lines=int(payload.get("changed_lines") or 0),
        validation_results=checks,
        status=status,
        review_note=record.get("review_note"),
        created_at=str(record.get("created_at") or ""),
        applied_at=record.get("applied_at"),
    )


async def propose_edit(
    *,
    settings: Settings,
    workspace_id: str,
    payload: CodingAgentEditRequest,
    user: User,
    db: Session,
    llm: LLMService,
) -> CodingAgentResponse:
    store = _store(settings)
    meta = store.get_meta(workspace_id)
    path = safe_relative_path(payload.path)
    if not _is_supported_path(path):
        raise ValidationAppError(
            f"{Path(path).name} is not a supported code or text configuration file."
        )
    exists = store.exists(workspace_id, path, tree="working")
    original_text = ""
    if exists:
        original_text, _encoding, _newline = decode_text(
            store.read_bytes(workspace_id, path, tree="working"), path
        )

    if payload.proposed_content is not None:
        proposed = payload.proposed_content
        source = "manual"
        instruction = (payload.instruction or "").strip() or "Manual code edit"
        explanation = (payload.explanation or "").strip() or (
            "Manual code edit proposed for review."
        )
    else:
        instruction = (payload.instruction or "").strip()
        if len(original_text) > MAX_EDITABLE_CHARACTERS:
            raise AppError(
                "This file is too large for a reliable AI edit. Split the change into "
                "smaller edits or use manual edit mode.",
                status_code=413,
                code="code_file_too_large",
            )
        prompt_parts = [
            f"Repository: {meta.get('repo_full_name')}",
            f"Branch: {meta.get('branch')}",
            f"File: {path}",
            f"Language: {language_for_path(path)}",
            "",
            "User instruction:",
            instruction,
            "",
        ]
        if exists:
            prompt_parts.extend(["Current file content:", original_text, ""])
        else:
            prompt_parts.extend(
                ["This file does not exist in the workspace yet. Generate the complete new file.", ""]
            )
        prompt_parts.append("Return the complete file and the requested JSON object.")
        result = await llm.complete_json(
            system=SYSTEM_PROMPT,
            prompt="\n".join(prompt_parts),
            temperature=0.1,
            max_tokens=8192,
            complexity="complex",
        )
        raw_proposed = result.get("proposed_code")
        if not isinstance(raw_proposed, str) or not raw_proposed.strip():
            raise AppError(
                "The AI did not return editable code. Coding Agent edits require a "
                "configured live LLM provider; in demo mode, use manual edit mode.",
                status_code=409,
                code="code_edit_requires_live_llm",
            )
        proposed = _strip_code_fences(raw_proposed)
        source = "ai"
        explanation = (
            str(result.get("explanation")).strip()
            if isinstance(result.get("explanation"), str)
            else ""
        )

    if to_lf(proposed) == to_lf(original_text):
        raise ValidationAppError(
            "The proposed content is identical to the current workspace file."
        )
    validation = validate_code(
        path, proposed, original_content=original_text if exists else None
    )
    diff, added, removed, changed_lines = diff_payload(original_text, proposed, path)
    pending_payload = {
        "path": path,
        "language": language_for_path(path),
        "instruction": instruction,
        "source": source,
        "explanation": explanation,
        "original_content": original_text,
        "proposed_content": proposed,
        "diff": diff,
        "added_lines": added,
        "removed_lines": removed,
        "changed_lines": changed_lines,
        "validation": [item.model_dump() for item in validation],
    }
    record = store.create_pending(
        user_email=user.email,
        workspace_id=workspace_id,
        kind="edit",
        payload=pending_payload,
    )
    store.record_history(
        user_email=user.email,
        workspace_id=workspace_id,
        operation="edit.proposed",
        status="pending",
        path=path,
        detail=f"{source} proposal (+{added}/-{removed})",
    )
    audit(
        db,
        user=user,
        project_id=None,
        action="coding_agent.edit.proposed",
        resource_type="coding_agent_approval",
        resource_id=record["id"],
        detail=f"{path} ({source}, +{added}/-{removed})",
    )
    db.commit()
    return CodingAgentResponse(
        intent="edit_proposal",
        message=(
            "Change proposal validated. Review the diff and approve it before the "
            "workspace file is modified."
        ),
        approval_id=record["id"],
        edit=_edit_payload(record),
        demo_mode=settings.is_mock,
    )


def _collect_changes(
    store: WorkspaceStore, workspace_id: str, meta: dict[str, Any]
) -> tuple[list[CodingAgentChangeInfo], list[dict[str, Any]]]:
    changes: list[CodingAgentChangeInfo] = []
    export_files: list[dict[str, Any]] = []
    for path in store.changed_paths(workspace_id, meta):
        if not store.exists(workspace_id, path, tree="working"):
            continue
        working_bytes = store.read_bytes(workspace_id, path, tree="working")
        base_exists = store.exists(workspace_id, path, tree="base")
        base_bytes = (
            store.read_bytes(workspace_id, path, tree="base") if base_exists else b""
        )
        original_text = ""
        if base_exists:
            try:
                original_text, _encoding, _newline = decode_text(base_bytes, path)
            except ValidationAppError:
                original_text = ""
        try:
            working_text, _encoding, _newline = decode_text(working_bytes, path)
        except ValidationAppError:
            continue
        diff, added, removed, changed_lines = diff_payload(
            original_text, working_text, path
        )
        truncated = len(diff) > _PREVIEW_DIFF_CHARS
        preview_diff = (
            diff
            if not truncated
            else diff[:_PREVIEW_DIFF_CHARS] + "\n... diff truncated in preview ...\n"
        )
        changes.append(
            CodingAgentChangeInfo(
                path=path,
                status="added" if not base_exists else "modified",
                diff=preview_diff,
                added_lines=added,
                removed_lines=removed,
                changed_lines=changed_lines,
                truncated=truncated,
            )
        )
        export_files.append(
            {
                "path": path,
                "content_b64": base64.b64encode(working_bytes).decode("ascii"),
                "sha256": content_sha256(working_bytes),
                "size_bytes": len(working_bytes),
            }
        )
    return changes, export_files


def get_changes(settings: Settings, workspace_id: str) -> list[CodingAgentChangeInfo]:
    store = _store(settings)
    meta = store.get_meta(workspace_id)
    changes, _files = _collect_changes(store, workspace_id, meta)
    return changes


def _safe_commit_message(value: str | None, default: str) -> str:
    cleaned = " ".join((value or "").strip().split())
    return (cleaned or default)[:240]


def _pr_body(commit_message: str, files_payload: list[dict[str, Any]]) -> str:
    paths = "\n".join(f"- {item.get('path')}" for item in files_payload)
    return (
        f"{commit_message}\n\n"
        "Exported from the WorkPilot Coding Agent HITL workspace after explicit approval.\n\n"
        f"Files:\n{paths}"
    )[:4000]


def preview_export(
    *,
    settings: Settings,
    workspace_id: str,
    payload: CodingAgentExportRequest,
    user: User,
    db: Session,
) -> CodingAgentResponse:
    store = _store(settings)
    meta = store.get_meta(workspace_id)
    repo = str(meta.get("repo_full_name") or "")
    base_branch = str(meta.get("branch") or "main")
    feature_branch = (payload.branch or f"workpilot/coding-agent-{workspace_id[:8]}").strip()
    if not feature_branch:
        raise ValidationAppError("Specify an export branch.")
    if feature_branch == base_branch:
        raise ValidationAppError(
            "The export branch must be a different branch from the imported base branch."
        )
    info = connection_info(settings)
    if not info.token_configured:
        raise AppError(
            "Connect a GitHub access token before exporting changes.",
            status_code=409,
            code="github_token_missing",
        )
    changes, export_files = _collect_changes(store, workspace_id, meta)
    commit_message = _safe_commit_message(
        payload.commit_message,
        f"Update {len(changes)} file(s) from WorkPilot Coding Agent",
    )
    if not changes:
        message = "No local changes to export. Modify a file and approve the edit first."
        preview = CodingAgentExportPreview(
            workspace_id=workspace_id,
            repo_full_name=repo,
            base_branch=base_branch,
            feature_branch=feature_branch,
            create_pull_request=payload.create_pull_request,
            commit_message=commit_message,
            changes=[],
            message=message,
        )
        return CodingAgentResponse(
            intent="export_preview",
            message=message,
            export_preview=preview,
            demo_mode=settings.is_mock,
        )

    pending_payload = {
        "repo_full_name": repo,
        "base_branch": base_branch,
        "feature_branch": feature_branch,
        "commit_message": commit_message,
        "create_pull_request": payload.create_pull_request,
        "files": export_files,
    }
    record = store.create_pending(
        user_email=user.email,
        workspace_id=workspace_id,
        kind="export",
        payload=pending_payload,
    )
    message = (
        f"Prepared export of {len(changes)} file(s) to GitHub branch "
        f"'{feature_branch}'. Review the changes and approve before anything is pushed."
    )
    store.record_history(
        user_email=user.email,
        workspace_id=workspace_id,
        operation="export.previewed",
        status="pending",
        detail=f"{len(changes)} file(s) -> {repo}@{feature_branch}",
    )
    audit(
        db,
        user=user,
        project_id=None,
        action="coding_agent.export.previewed",
        resource_type="coding_agent_approval",
        resource_id=record["id"],
        detail=f"{repo}@{feature_branch} files={len(changes)}",
    )
    db.commit()
    preview = CodingAgentExportPreview(
        approval_id=record["id"],
        workspace_id=workspace_id,
        repo_full_name=repo,
        base_branch=base_branch,
        feature_branch=feature_branch,
        create_pull_request=payload.create_pull_request,
        commit_message=commit_message,
        changes=changes,
        message=message,
    )
    return CodingAgentResponse(
        intent="export_preview",
        message=message,
        approval_id=record["id"],
        export_preview=preview,
        demo_mode=settings.is_mock,
    )


def _approve_edit(
    *,
    store: WorkspaceStore,
    record: dict[str, Any],
    settings: Settings,
    user: User,
    db: Session,
) -> CodingAgentResponse:
    workspace_id = str(record["workspace_id"])
    meta = store.get_meta(workspace_id)
    payload = record.get("payload") if isinstance(record.get("payload"), dict) else {}
    path = safe_relative_path(str(payload.get("path") or ""))
    exists = store.exists(workspace_id, path, tree="working")
    current_original = ""
    if exists:
        current_original, _encoding, _newline = decode_text(
            store.read_bytes(workspace_id, path, tree="working"), path
        )
    if to_lf(current_original) != to_lf(str(payload.get("original_content") or "")):
        raise AppError(
            "The workspace file changed after this proposal was created. Generate a new "
            "proposal from the latest file.",
            status_code=409,
            code="coding_edit_conflict",
        )
    files = meta.get("files") if isinstance(meta.get("files"), dict) else {}
    entry = files.get(path) if isinstance(files.get(path), dict) else {}
    encoding = str(entry.get("encoding") or "utf-8")
    newline = str(entry.get("newline") or "LF")
    proposed = str(payload.get("proposed_content") or "")
    encoded = encode_text(proposed, encoding, newline)
    store.write_bytes(workspace_id, path, encoded, tree="working")
    files[path] = {
        "sha": str(entry.get("sha") or ""),
        "size": len(encoded),
        "language": language_for_path(path),
        "encoding": encoding,
        "newline": newline,
    }
    meta["files"] = files
    store.save_meta(meta)
    record["status"] = "executed"
    record["executed_at"] = now_iso()
    record["applied_at"] = record["executed_at"]
    store.save_pending(record)
    store.record_history(
        user_email=user.email,
        workspace_id=workspace_id,
        operation="edit.applied",
        status="success",
        path=path,
        detail=f"+{payload.get('added_lines', 0)}/-{payload.get('removed_lines', 0)}",
    )
    audit(
        db,
        user=user,
        project_id=None,
        action="coding_agent.edit.applied",
        resource_type="coding_agent_approval",
        resource_id=record["id"],
        detail=path,
    )
    db.commit()
    return CodingAgentResponse(
        intent="edit",
        message=(
            f"Approved change applied to {path} in the local workspace. Nothing has "
            "been pushed to GitHub yet."
        ),
        approval_id=str(record["id"]),
        edit=_edit_payload(record, status_override="executed"),
        file=read_file(settings, workspace_id, path),
        workspace=_workspace_info(store, meta),
        demo_mode=settings.is_mock,
    )


def _approve_export(
    *,
    store: WorkspaceStore,
    record: dict[str, Any],
    settings: Settings,
    user: User,
    db: Session,
) -> CodingAgentResponse:
    workspace_id = str(record["workspace_id"])
    meta = store.get_meta(workspace_id)
    payload = record.get("payload") if isinstance(record.get("payload"), dict) else {}
    repo = str(payload.get("repo_full_name") or "")
    base_branch = str(payload.get("base_branch") or "")
    feature_branch = str(payload.get("feature_branch") or "")
    files_payload = payload.get("files") if isinstance(payload.get("files"), list) else []
    if not files_payload:
        raise ValidationAppError("The export approval has no files to upload.")
    if not repo or not base_branch or not feature_branch:
        raise ValidationAppError("The export approval is missing repository details.")
    if feature_branch == base_branch:
        raise ValidationAppError(
            "The export branch must be a different branch from the imported base branch."
        )
    for item in files_payload:
        if not isinstance(item, dict):
            continue
        path = safe_relative_path(str(item.get("path") or ""))
        if not store.exists(workspace_id, path, tree="working"):
            raise AppError(
                f"{path} is no longer present in the workspace. Create a new export preview.",
                status_code=409,
                code="coding_export_conflict",
            )
        current = store.read_bytes(workspace_id, path, tree="working")
        if content_sha256(current) != item.get("sha256"):
            raise AppError(
                f"{path} changed after the export preview was created. Create a new "
                "export preview and approve the latest content.",
                status_code=409,
                code="coding_export_conflict",
            )

    commit_message = _safe_commit_message(
        str(payload.get("commit_message") or ""),
        f"Update {len(files_payload)} file(s) from WorkPilot Coding Agent",
    )
    create_pr = bool(payload.get("create_pull_request"))
    pr_url: str | None = None
    pr_number: int | None = None
    pr_error: str | None = None
    last_commit_sha: str | None = None
    last_commit_url: str | None = None
    file_commit_shas: dict[str, str] = {}
    blob_shas: dict[str, str] = {}
    uploaded_paths: list[str] = []
    client = _client(settings)
    try:
        latest_commit = client.branch_commit(repo, base_branch)
        if not client.branch_exists(repo, feature_branch):
            client.create_branch(repo, branch=feature_branch, sha=latest_commit)
        for item in files_payload:
            path = safe_relative_path(str(item.get("path") or ""))
            content = base64.b64decode(str(item.get("content_b64") or ""))
            message = commit_message
            if len(files_payload) > 1:
                message = f"{commit_message} ({path})"[:240]
            stored = client.upload_file(
                repo,
                path=path,
                content=content,
                branch=feature_branch,
                message=message,
            )
            last_commit_sha = stored.get("commit_sha") or last_commit_sha
            last_commit_url = stored.get("commit_url") or last_commit_url
            file_commit_shas[path] = str(stored.get("commit_sha") or "")
            blob_shas[path] = str(stored.get("blob_sha") or "")
            uploaded_paths.append(path)
        if create_pr:
            try:
                pr = client.create_pull_request(
                    repo,
                    title=commit_message[:160],
                    body=_pr_body(commit_message, files_payload),
                    head=feature_branch,
                    base=base_branch,
                )
                pr_url = str(pr.get("html_url") or "") or None
                if isinstance(pr.get("number"), int):
                    pr_number = pr["number"]
            except AppError as exc:
                pr_error = exc.message
            except Exception as exc:  # noqa: BLE001 - uploads are already durable
                pr_error = (
                    "Files were uploaded, but the pull request could not be opened. "
                    "Open a pull request from the feature branch manually."
                )
                audit(
                    db,
                    user=user,
                    project_id=None,
                    action="coding_agent.export.pull_request.failed",
                    resource_type="coding_agent_approval",
                    resource_id=str(record["id"]),
                    detail=f"{type(exc).__name__}: {pr_error}",
                )
    finally:
        client.close()

    store.copy_working_to_base(workspace_id, uploaded_paths)
    files_meta = meta.get("files") if isinstance(meta.get("files"), dict) else {}
    for path in uploaded_paths:
        working_bytes = store.read_bytes(workspace_id, path, tree="working")
        entry = files_meta.get(path) if isinstance(files_meta.get(path), dict) else {}
        if blob_shas.get(path):
            entry["sha"] = blob_shas[path]
        entry["size"] = len(working_bytes)
        entry["language"] = language_for_path(path)
        entry.setdefault("encoding", "utf-8")
        entry.setdefault("newline", "LF")
        files_meta[path] = entry
    meta["files"] = files_meta
    meta["last_export"] = {
        "feature_branch": feature_branch,
        "commit_sha": last_commit_sha,
        "commit_url": last_commit_url,
        "pr_url": pr_url,
        "exported_at": now_iso(),
    }
    store.save_meta(meta)
    record["status"] = "executed"
    record["executed_at"] = now_iso()
    record["export"] = {
        "feature_branch": feature_branch,
        "commit_sha": last_commit_sha,
        "commit_url": last_commit_url,
        "pr_url": pr_url,
        "pr_number": pr_number,
        "pr_error": pr_error,
        "files": uploaded_paths,
    }
    store.save_pending(record)
    store.record_history(
        user_email=user.email,
        workspace_id=workspace_id,
        operation="export.pushed",
        status="success",
        detail=(
            f"{len(uploaded_paths)} file(s) -> {repo}@{feature_branch}"
            + (f" commit={last_commit_sha}" if last_commit_sha else "")
        ),
    )
    audit(
        db,
        user=user,
        project_id=None,
        action="coding_agent.export.pushed",
        resource_type="coding_agent_approval",
        resource_id=str(record["id"]),
        detail=f"{repo}@{feature_branch} files={len(uploaded_paths)}",
    )
    db.commit()
    message = (
        f"Exported {len(uploaded_paths)} file(s) to GitHub branch '{feature_branch}'."
        + (" Pull request opened." if pr_url else "")
        + (f" Pull request failed: {pr_error}" if pr_error else "")
    )
    result = CodingAgentExportResult(
        approval_id=str(record["id"]),
        workspace_id=workspace_id,
        repo_full_name=repo,
        base_branch=base_branch,
        feature_branch=feature_branch,
        commit_sha=last_commit_sha,
        commit_url=last_commit_url,
        pr_url=pr_url,
        pr_number=pr_number,
        pr_error=pr_error,
        files=uploaded_paths,
        file_commit_shas=file_commit_shas,
        message=message,
    )
    return CodingAgentResponse(
        intent="export",
        message=message,
        approval_id=str(record["id"]),
        export_result=result,
        workspace=_workspace_info(store, meta),
        demo_mode=settings.is_mock,
    )


def approve(
    *,
    settings: Settings,
    approval_id: str,
    user: User,
    db: Session,
) -> CodingAgentResponse:
    store = _store(settings)
    record = store.get_pending(approval_id)
    if record.get("status") != "pending" or record.get("user_email") != user.email:
        raise AppError(
            "Approval was not found or has already been used.",
            status_code=404,
            code="coding_approval_not_found",
        )
    kind = record.get("kind")
    if kind == "edit":
        return _approve_edit(store=store, record=record, settings=settings, user=user, db=db)
    if kind == "export":
        return _approve_export(
            store=store, record=record, settings=settings, user=user, db=db
        )
    raise AppError("Unsupported approval type.", status_code=400, code="coding_approval_invalid")


def reject(
    *,
    settings: Settings,
    payload: CodingAgentRejectRequest,
    user: User,
    db: Session,
) -> CodingAgentResponse:
    store = _store(settings)
    record = store.get_pending(payload.approval_id)
    if record.get("status") != "pending" or record.get("user_email") != user.email:
        raise AppError(
            "Approval was not found or has already been used.",
            status_code=404,
            code="coding_approval_not_found",
        )
    record["status"] = "rejected"
    record["review_note"] = (payload.reason or "").strip()[:1000] or None
    record["rejected_at"] = now_iso()
    store.save_pending(record)
    kind = record.get("kind")
    summary_path = ""
    if kind == "edit":
        pending_payload = record.get("payload") if isinstance(record.get("payload"), dict) else {}
        summary_path = str(pending_payload.get("path") or "")
    store.record_history(
        user_email=user.email,
        workspace_id=str(record.get("workspace_id") or ""),
        operation=f"{kind or 'approval'}.rejected",
        status="rejected",
        path=summary_path,
        detail=str(record.get("review_note") or ""),
    )
    audit(
        db,
        user=user,
        project_id=None,
        action="coding_agent.approval.rejected",
        resource_type="coding_agent_approval",
        resource_id=str(record["id"]),
        detail=f"{kind}: {summary_path or record.get('review_note') or ''}",
    )
    db.commit()
    if kind == "edit":
        return CodingAgentResponse(
            intent="edit",
            message="Edit proposal rejected. The workspace file was not modified.",
            approval_id=str(record["id"]),
            edit=_edit_payload(record, status_override="rejected"),
            demo_mode=settings.is_mock,
        )
    return CodingAgentResponse(
        intent="export",
        message="Export approval rejected. Nothing was pushed to GitHub.",
        approval_id=str(record["id"]),
        demo_mode=settings.is_mock,
    )


def list_pending(
    settings: Settings, *, workspace_id: str | None = None
) -> CodingAgentPendingListResponse:
    store = _store(settings)
    items: list[CodingAgentPendingInfo] = []
    for record in store.list_pending(workspace_id=workspace_id):
        kind = record.get("kind")
        if kind not in {"edit", "export"}:
            continue
        payload = record.get("payload") if isinstance(record.get("payload"), dict) else {}
        if kind == "edit":
            summary = f"Edit {payload.get('path')}"
        else:
            summary = (
                f"Export {len(payload.get('files') or [])} file(s) to "
                f"{payload.get('repo_full_name')}@{payload.get('feature_branch')}"
            )
        items.append(
            CodingAgentPendingInfo(
                id=str(record.get("id") or ""),
                kind=kind,
                workspace_id=str(record.get("workspace_id") or ""),
                status=str(record.get("status") or "pending"),
                summary=summary,
                created_at=str(record.get("created_at") or ""),
            )
        )
    return CodingAgentPendingListResponse(items=items, total=len(items))


def list_history(settings: Settings, *, limit: int | None = None) -> CodingAgentHistoryResponse:
    store = _store(settings)
    bounded = limit or settings.coding_agent_history_limit
    bounded = max(1, min(int(bounded), settings.coding_agent_history_limit))
    items: list[CodingAgentHistoryItem] = []
    for row in store.read_history(limit=bounded):
        try:
            items.append(CodingAgentHistoryItem(**row))
        except ValueError:
            continue
    return CodingAgentHistoryResponse(items=items, total=len(items))
