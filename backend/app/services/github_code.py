from __future__ import annotations

import difflib
import json
import logging
import re
import xml.etree.ElementTree as ElementTree
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError, NotFoundError, ValidationAppError
from app.models.conversation import Conversation
from app.models.knowledge import GitHubCodeProposal, Project, User
from app.schemas.knowledge import (
    GitHubBranchInfo,
    GitHubBranchListResponse,
    GitHubCodeCommitRequest,
    GitHubCodeConnection,
    GitHubCodeDirectoryResponse,
    GitHubCodeEntry,
    GitHubCodeFileResponse,
    GitHubCodeProposalInfo,
    GitHubCodeProposalListResponse,
    GitHubCodeProposalRequest,
    GitHubRepositoryInfo,
    GitHubRepositoryListResponse,
    GitHubValidationCheck,
)
from app.services.github_sync import (
    GitHubClient,
    decrypt_integration_token,
    get_integration,
)
from app.services.identity import audit, utcnow_iso
from app.services.llm import LLMService

logger = logging.getLogger(__name__)

MAX_EDITABLE_CHARACTERS = 120_000
MAX_SEARCH_RESULTS = 200

LANGUAGE_BY_EXTENSION = {
    ".cs": "csharp",
    ".csproj": "xml",
    ".sln": "text",
    ".py": "python",
    ".js": "javascript",
    ".jsx": "jsx",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".java": "java",
    ".go": "go",
    ".rb": "ruby",
    ".php": "php",
    ".c": "c",
    ".h": "c",
    ".cpp": "cpp",
    ".hpp": "cpp",
    ".rs": "rust",
    ".kt": "kotlin",
    ".kts": "kotlin",
    ".swift": "swift",
    ".scala": "scala",
    ".sql": "sql",
    ".sh": "shell",
    ".ps1": "powershell",
    ".yml": "yaml",
    ".yaml": "yaml",
    ".json": "json",
    ".xml": "xml",
    ".toml": "toml",
    ".ini": "ini",
    ".config": "xml",
    ".gradle": "groovy",
    ".props": "xml",
    ".targets": "xml",
    ".md": "markdown",
    ".txt": "text",
}

CODE_EXTENSIONS = set(LANGUAGE_BY_EXTENSION) - {".md", ".txt"}
TEXT_EDIT_EXTENSIONS = {".txt"}

SYSTEM_PROMPT = """You are WorkPilot Code Assistant, a senior software engineer editing a \
real source file from GitHub. Return only a JSON object with these keys:
- proposed_code: the complete updated file content, not a patch or excerpt
- explanation: a concise explanation of what changed and why
- change_summary: an array of short bullet strings describing the changes

Rules:
1. Preserve the existing language, framework, naming, formatting, comments and conventions.
2. Make only changes required by the user's instruction. Never refactor unrelated code.
3. Keep imports and using directives coherent; remove or add dependencies only when justified.
4. Do not invent files, APIs, packages or configuration that are not implied by the file.
5. Preserve public behaviour unless the instruction explicitly asks to change it.
6. Return valid, complete code with no Markdown fences and no placeholders.
7. If the request is unsafe, ambiguous or impossible from this file alone, return a short
   explanation in the explanation field and leave proposed_code unchanged.
"""


def _clean_repo(value: str) -> str:
    cleaned = value.strip().strip("/")
    if len(cleaned.split("/")) != 2:
        raise ValidationAppError("Repository must use the owner/name format.")
    return cleaned


def _clean_branch(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValidationAppError("Select a Git branch.")
    return cleaned


def _clean_path(value: str) -> str:
    cleaned = value.strip().lstrip("/")
    if not cleaned:
        raise ValidationAppError("Select a file in the repository.")
    return cleaned


def language_for_path(path: str) -> str:
    return LANGUAGE_BY_EXTENSION.get(Path(path).suffix.lower(), "text")


def is_code_path(path: str) -> bool:
    suffix = Path(path).suffix.lower()
    return suffix in CODE_EXTENSIONS or suffix in TEXT_EDIT_EXTENSIONS


def _decode_file(content: bytes, path: str) -> tuple[str, str, str]:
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


def _to_lf(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _encode_for_commit(text: str, encoding: str, newline: str) -> bytes:
    normalized = _to_lf(text)
    if newline == "CRLF":
        normalized = normalized.replace("\n", "\r\n")
    elif newline == "CR":
        normalized = normalized.replace("\n", "\r")
    try:
        return normalized.encode(encoding if encoding != "utf-8-sig" else "utf-8-sig")
    except (LookupError, UnicodeEncodeError):
        return normalized.encode("utf-8")


def _client_and_integration(
    db: Session, project_id: str, settings: Settings
) -> tuple[GitHubClient, str, str]:
    integration = get_integration(db, project_id)
    if integration is None or not integration.token_encrypted:
        raise AppError(
            "GitHub is not configured for this project. An administrator must connect a "
            "repository and access token before code editing can be used.",
            status_code=409,
            code="github_not_configured",
        )
    if not integration.enabled:
        raise AppError(
            "GitHub integration is disabled for this project.",
            status_code=409,
            code="github_disabled",
        )
    token = decrypt_integration_token(integration, settings)
    if not token:
        raise AppError(
            "The stored GitHub access token is empty. An administrator must save the "
            "GitHub connection again before code editing can be used.",
            status_code=409,
            code="github_token_missing",
        )
    return (
        GitHubClient(token=token, settings=settings),
        integration.repo_full_name,
        integration.branch,
    )


def get_code_connection(db: Session, project_id: str, settings: Settings) -> GitHubCodeConnection:
    integration = get_integration(db, project_id)
    if integration is None:
        return GitHubCodeConnection(demo_mode=settings.is_mock)
    status = integration.last_validation_status or "unverified"
    if status not in {"unverified", "validated", "failed"}:
        status = "unverified"
    return GitHubCodeConnection(
        connected=bool(integration.token_encrypted),
        enabled=integration.enabled,
        repo_full_name=integration.repo_full_name,
        branch=integration.branch,
        root_path=integration.root_path,
        account=integration.account or integration.repo_full_name.split("/", 1)[0],
        token_configured=bool(integration.token_encrypted),
        validated=status == "validated",
        validation_status=status,
        last_validated_at=utcnow_iso(integration.last_validated_at),
        demo_mode=settings.is_mock,
    )


def list_authorized_repositories(
    db: Session, project_id: str, settings: Settings
) -> GitHubRepositoryListResponse:
    client, configured_repo, configured_branch = _client_and_integration(
        db, project_id, settings
    )
    try:
        repositories = client.list_repositories()
    finally:
        client.close()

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
                    str(repository.get("html_url"))
                    if repository.get("html_url")
                    else None
                ),
                configured=key == configured_repo.lower(),
            )
        )
    if configured_repo.lower() not in seen:
        items.insert(
            0,
            GitHubRepositoryInfo(
                full_name=configured_repo,
                name=configured_repo.split("/")[-1],
                default_branch=configured_branch,
                configured=True,
            ),
        )
    return GitHubRepositoryListResponse(
        items=items,
        total=len(items),
        configured_repo=configured_repo,
        configured_branch=configured_branch,
    )


def list_repository_branches(
    db: Session,
    project_id: str,
    *,
    repo_full_name: str,
    settings: Settings,
) -> GitHubBranchListResponse:
    repo = _clean_repo(repo_full_name)
    client, _configured_repo, configured_branch = _client_and_integration(
        db, project_id, settings
    )
    try:
        repository = client.repository(repo)
        branches = client.list_branches(repo)
    finally:
        client.close()

    items: list[GitHubBranchInfo] = []
    seen: set[str] = set()
    for branch in branches:
        name = branch.get("name")
        if not isinstance(name, str) or not name:
            continue
        seen.add(name)
        commit = branch.get("commit")
        sha = commit.get("sha") if isinstance(commit, dict) else None
        items.append(
            GitHubBranchInfo(
                name=name,
                commit_sha=str(sha) if sha else None,
                protected=bool(branch.get("protected")),
            )
        )
    if repo.lower() == _configured_repo.lower() and configured_branch not in seen:
        items.insert(0, GitHubBranchInfo(name=configured_branch))

    default_branch = repository.get("default_branch")
    return GitHubBranchListResponse(
        items=items,
        total=len(items),
        default_branch=str(default_branch) if default_branch else None,
    )


def browse_repository(
    db: Session,
    project_id: str,
    *,
    repo_full_name: str,
    branch: str,
    path: str,
    search: str | None,
    settings: Settings,
) -> GitHubCodeDirectoryResponse:
    repo = _clean_repo(repo_full_name)
    branch = _clean_branch(branch)
    folder = path.strip().strip("/")
    query = (search or "").strip().lower()
    client, _configured_repo, _configured_branch = _client_and_integration(
        db, project_id, settings
    )
    try:
        if query:
            commit_sha = client.branch_commit(repo, branch)
            tree = client.tree(repo, commit_sha)
            raw_entries = tree.get("tree") if isinstance(tree, dict) else None
            if not isinstance(raw_entries, list):
                raise AppError(
                    "GitHub returned an invalid repository tree.",
                    status_code=502,
                    code="github_error",
                )
            matched: list[GitHubCodeEntry] = []
            for entry in raw_entries:
                if not isinstance(entry, dict) or entry.get("type") != "blob":
                    continue
                entry_path = str(entry.get("path") or "")
                if not entry_path or not is_code_path(entry_path):
                    continue
                if folder and not entry_path.startswith(f"{folder}/"):
                    continue
                if query not in entry_path.lower():
                    continue
                matched.append(
                    GitHubCodeEntry(
                        name=Path(entry_path).name,
                        path=entry_path,
                        type="file",
                        size_bytes=int(entry.get("size") or 0),
                        sha=str(entry.get("sha") or "") or None,
                    )
                )
            matched.sort(key=lambda item: item.path.lower())
            truncated = len(matched) > MAX_SEARCH_RESULTS
            matched = matched[:MAX_SEARCH_RESULTS]
            return GitHubCodeDirectoryResponse(
                repo_full_name=repo,
                branch=branch,
                path=folder,
                items=matched,
                total=len(matched),
                search=search,
                truncated=truncated,
            )

        raw_entries = client.list_directory(repo, path=folder, ref=branch)
    finally:
        client.close()

    entries: list[GitHubCodeEntry] = []
    for entry in raw_entries:
        entry_type = entry.get("type")
        entry_path = str(entry.get("path") or "")
        name = str(entry.get("name") or "")
        if not entry_path or not name:
            continue
        if entry_type == "dir":
            entries.append(GitHubCodeEntry(name=name, path=entry_path, type="dir"))
        elif entry_type == "file" and is_code_path(entry_path):
            entries.append(
                GitHubCodeEntry(
                    name=name,
                    path=entry_path,
                    type="file",
                    size_bytes=int(entry.get("size") or 0),
                    sha=str(entry.get("sha") or "") or None,
                )
            )
    entries.sort(key=lambda item: (item.type != "dir", item.name.lower()))
    return GitHubCodeDirectoryResponse(
        repo_full_name=repo,
        branch=branch,
        path=folder,
        items=entries,
        total=len(entries),
    )


def read_code_file(
    db: Session,
    project_id: str,
    *,
    repo_full_name: str,
    branch: str,
    path: str,
    settings: Settings,
) -> GitHubCodeFileResponse:
    repo = _clean_repo(repo_full_name)
    branch = _clean_branch(branch)
    file_path = _clean_path(path)
    if not is_code_path(file_path):
        raise ValidationAppError(
            f"{Path(file_path).name} is not a supported code or text configuration file."
        )
    client, _configured_repo, _configured_branch = _client_and_integration(
        db, project_id, settings
    )
    try:
        sha, content = client.file_content(repo, path=file_path, ref=branch)
        commit_sha = client.branch_commit(repo, branch)
    finally:
        client.close()

    if len(content) > settings.github_max_file_bytes:
        raise AppError(
            f"{Path(file_path).name} exceeds the {settings.github_max_file_mb} MB "
            "GitHub code-editing limit.",
            status_code=413,
            code="file_too_large",
        )
    text, encoding, newline = _decode_file(content, file_path)
    if len(text) > MAX_EDITABLE_CHARACTERS:
        raise AppError(
            "This file is too large for a reliable AI edit. Select a smaller file or split "
            "the change into focused proposals.",
            status_code=413,
            code="code_file_too_large",
        )
    return GitHubCodeFileResponse(
        repo_full_name=repo,
        branch=branch,
        path=file_path,
        name=Path(file_path).name,
        language=language_for_path(file_path),
        content=text,
        sha=sha,
        commit_sha=commit_sha,
        size_bytes=len(content),
        line_count=len(text.splitlines()),
        encoding=encoding,
        newline=newline,
    )


def _new_code_file(
    db: Session,
    project_id: str,
    *,
    repo_full_name: str,
    branch: str,
    path: str,
    settings: Settings,
) -> GitHubCodeFileResponse:
    repo = _clean_repo(repo_full_name)
    branch = _clean_branch(branch)
    file_path = _clean_path(path)
    if not is_code_path(file_path):
        raise ValidationAppError(
            f"{Path(file_path).name} is not a supported code or text configuration file."
        )
    client, _configured_repo, _configured_branch = _client_and_integration(
        db, project_id, settings
    )
    try:
        try:
            client.file_content(repo, path=file_path, ref=branch)
        except AppError as exc:
            if exc.code != "github_not_found":
                raise
        else:
            raise ValidationAppError(
                f"{file_path} already exists on {branch}. Open it and request an edit instead."
            )
        commit_sha = client.branch_commit(repo, branch)
    finally:
        client.close()

    return GitHubCodeFileResponse(
        repo_full_name=repo,
        branch=branch,
        path=file_path,
        name=Path(file_path).name,
        language=language_for_path(file_path),
        content="",
        sha="",
        commit_sha=commit_sha,
        size_bytes=0,
        line_count=0,
        encoding="utf-8",
        newline="LF",
    )


def _strip_code_fences(value: str) -> str:
    cleaned = value.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[^\n]*\n?", "", cleaned)
        cleaned = re.sub(r"\n?```\s*$", "", cleaned)
    return cleaned


def _json_list(value: str) -> list[Any]:
    try:
        parsed = json.loads(value or "[]")
    except json.JSONDecodeError:
        return []
    return parsed if isinstance(parsed, list) else []


def _diff_payload(original: str, proposed: str, path: str) -> tuple[str, int, int, int]:
    original_lf = _to_lf(original)
    proposed_lf = _to_lf(proposed)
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


def _balanced_for_csharp(text: str) -> tuple[bool, str]:
    stack: list[tuple[str, int]] = []
    pairs = {")": "(", "]": "[", "}": "{"}
    line = 1
    index = 0
    state = "normal"
    while index < len(text):
        char = text[index]
        nxt = text[index + 1] if index + 1 < len(text) else ""
        if char == "\n":
            line += 1
        if state == "line":
            if char == "\n":
                state = "normal"
        elif state == "block":
            if char == "*" and nxt == "/":
                state = "normal"
                index += 1
        elif state == "string":
            if char == "\\":
                index += 1
            elif char == '"':
                state = "normal"
        elif state == "verbatim":
            if char == '"' and nxt == '"':
                index += 1
            elif char == '"':
                state = "normal"
        elif state == "char":
            if char == "\\":
                index += 1
            elif char == "'":
                state = "normal"
        else:
            if char == "/" and nxt == "/":
                state = "line"
                index += 1
            elif char == "/" and nxt == "*":
                state = "block"
                index += 1
            elif char == "@" and nxt == '"':
                state = "verbatim"
                index += 1
            elif char == '"':
                state = "string"
            elif char == "'":
                state = "char"
            elif char in "([{":
                stack.append((char, line))
            elif char in ")]}":
                if not stack or stack[-1][0] != pairs[char]:
                    return False, f"Unexpected '{char}' on line {line}."
                stack.pop()
        index += 1
    if state in {"block", "string", "verbatim", "char"}:
        return False, "A string, character literal or block comment is not closed."
    if stack:
        opener, opener_line = stack[-1]
        return False, f"Unclosed '{opener}' from line {opener_line}."
    return True, "Braces, parentheses and brackets are balanced."


def validate_code(
    file_path: str,
    content: str,
    *,
    original_content: str | None = None,
) -> list[GitHubValidationCheck]:
    checks: list[GitHubValidationCheck] = []
    if not content.strip():
        checks.append(
            GitHubValidationCheck(
                name="Non-empty content",
                status="failed",
                detail="The proposed file is empty.",
            )
        )
        return checks
    checks.append(
        GitHubValidationCheck(
            name="Non-empty content",
            status="passed",
            detail=f"{len(content.splitlines())} line(s) proposed.",
        )
    )
    if b"\x00" in content.encode("utf-8", errors="ignore"):
        checks.append(
            GitHubValidationCheck(
                name="Text encoding",
                status="failed",
                detail="The proposed content contains binary data.",
            )
        )
    else:
        checks.append(
            GitHubValidationCheck(
                name="Text encoding",
                status="passed",
                detail="The proposed content is valid text.",
            )
        )

    extension = Path(file_path).suffix.lower()
    if extension == ".py":
        try:
            compile(content, file_path, "exec")
            checks.append(
                GitHubValidationCheck(
                    name="Python syntax",
                    status="passed",
                    detail="python compile() accepted the proposed file.",
                    command=f"python -m py_compile {file_path}",
                )
            )
        except (SyntaxError, ValueError) as exc:
            checks.append(
                GitHubValidationCheck(
                    name="Python syntax",
                    status="failed",
                    detail=str(exc),
                    command=f"python -m py_compile {file_path}",
                )
            )
    elif extension == ".json":
        try:
            json.loads(content)
            checks.append(
                GitHubValidationCheck(
                    name="JSON syntax",
                    status="passed",
                    detail="The proposed file parses as JSON.",
                )
            )
        except json.JSONDecodeError as exc:
            checks.append(
                GitHubValidationCheck(
                    name="JSON syntax",
                    status="failed",
                    detail=f"Line {exc.lineno}, column {exc.colno}: {exc.msg}",
                )
            )
    elif extension in {".xml", ".csproj", ".props", ".targets", ".config"}:
        try:
            ElementTree.fromstring(content)
            checks.append(
                GitHubValidationCheck(
                    name="XML syntax",
                    status="passed",
                    detail="The proposed file parses as XML.",
                )
            )
        except ElementTree.ParseError as exc:
            checks.append(
                GitHubValidationCheck(
                    name="XML syntax",
                    status="failed",
                    detail=str(exc),
                )
            )
    elif extension in {".yml", ".yaml"}:
        try:
            import yaml

            yaml.safe_load(content)
            checks.append(
                GitHubValidationCheck(
                    name="YAML syntax",
                    status="passed",
                    detail="The proposed file parses as YAML.",
                )
            )
        except ImportError:
            checks.append(
                GitHubValidationCheck(
                    name="YAML syntax",
                    status="skipped",
                    detail="PyYAML is not installed in this environment.",
                )
            )
        except Exception as exc:  # noqa: BLE001 - provider parser details are safe here
            checks.append(
                GitHubValidationCheck(
                    name="YAML syntax",
                    status="failed",
                    detail=str(exc),
                )
            )
    elif extension in {".cs", ".java", ".kt", ".kts"}:
        balanced, detail = _balanced_for_csharp(content)
        checks.append(
            GitHubValidationCheck(
                name="Delimiter balance",
                status="passed" if balanced else "failed",
                detail=detail,
            )
        )

    if extension in {".cs", ".csproj"} or Path(file_path).name.endswith(".sln"):
        checks.append(
            GitHubValidationCheck(
                name=".NET build",
                status="skipped",
                detail=(
                    "Not executed: WorkPilot did not create an isolated local checkout. "
                    "Run dotnet build in your authorized build environment before merging."
                ),
                command="dotnet build",
            )
        )
        checks.append(
            GitHubValidationCheck(
                name=".NET tests",
                status="skipped",
                detail=(
                    "Not executed: repository test commands require an approved, isolated "
                    "build environment."
                ),
                command="dotnet test",
            )
        )

    if original_content is not None and _to_lf(content) == _to_lf(original_content):
        checks.append(
            GitHubValidationCheck(
                name="Substantive change",
                status="failed",
                detail="The proposed file is identical to the original file.",
            )
        )
    return checks


async def create_code_proposal(
    db: Session,
    *,
    project: Project,
    user: User,
    payload: GitHubCodeProposalRequest,
    settings: Settings,
    llm: LLMService,
) -> GitHubCodeProposalInfo:
    if payload.create_new:
        source = _new_code_file(
            db,
            project.id,
            repo_full_name=payload.repo_full_name,
            branch=payload.branch,
            path=payload.path,
            settings=settings,
        )
    else:
        source = read_code_file(
            db,
            project.id,
            repo_full_name=payload.repo_full_name,
            branch=payload.branch,
            path=payload.path,
            settings=settings,
        )
    if payload.conversation_id:
        conversation = db.get(Conversation, payload.conversation_id)
        if conversation is None or conversation.project_id not in {None, project.id}:
            raise ValidationAppError("The conversation does not belong to this project.")

    parent: GitHubCodeProposal | None = None
    if payload.parent_id:
        parent = db.get(GitHubCodeProposal, payload.parent_id)
        if parent is None or parent.project_id != project.id:
            raise NotFoundError("The previous code proposal was not found.")

    prompt_parts = [
        f"Repository: {source.repo_full_name}",
        f"Branch: {source.branch}",
        f"File: {source.path}",
        f"Language: {source.language}",
        "",
        "User instruction:",
        payload.instruction,
        "",
    ]
    if parent is not None:
        prompt_parts.extend(
            [
                "The user is requesting further modifications after reviewing an earlier proposal.",
                f"Earlier instruction: {parent.instruction}",
                "Earlier proposal:",
                parent.proposed_content,
                "",
            ]
        )
    if payload.create_new:
        prompt_parts.extend(
            [
                "This file does not exist on GitHub yet. Generate the complete new file.",
                "",
            ]
        )
    else:
        prompt_parts.extend(
            [
                "Current file content from GitHub:",
                source.content,
                "",
            ]
        )
    prompt_parts.append("Return the complete file and the requested JSON object.")
    result = await llm.complete_json(
        system=SYSTEM_PROMPT,
        prompt="\n".join(prompt_parts),
        temperature=0.1,
        max_tokens=8192,
        complexity="complex",
    )
    proposed = result.get("proposed_code")
    explanation = result.get("explanation")
    summary = result.get("change_summary")
    if not isinstance(proposed, str) or not proposed.strip():
        raise AppError(
            "The AI did not return editable code. Code editing requires a configured live "
            "LLM provider; in demo mode, use chat-based review instead.",
            status_code=409,
            code="code_edit_requires_live_llm",
        )
    proposed = _strip_code_fences(proposed)
    if _to_lf(proposed) == _to_lf(source.content):
        raise ValidationAppError(
            "The AI did not produce a substantive change. Refine the instruction and try again."
        )
    if not isinstance(explanation, str):
        explanation = ""
    change_summary = [str(item) for item in summary if str(item).strip()] if isinstance(summary, list) else []
    validation = validate_code(source.path, proposed, original_content=source.content)
    diff, added, removed, changed = _diff_payload(source.content, proposed, source.path)
    proposal = GitHubCodeProposal(
        project_id=project.id,
        user_id=user.id,
        conversation_id=payload.conversation_id,
        parent_id=payload.parent_id,
        repo_full_name=source.repo_full_name,
        base_branch=source.branch,
        file_path=source.path,
        language=source.language,
        instruction=payload.instruction,
        original_content=source.content,
        proposed_content=proposed,
        diff=diff,
        explanation=explanation.strip(),
        change_summary_json=json.dumps(change_summary),
        validation_json=json.dumps([item.model_dump() for item in validation]),
        status="proposed",
        encoding=source.encoding,
        newline=source.newline,
        base_blob_sha=source.sha,
        base_commit_sha=source.commit_sha,
    )
    db.add(proposal)
    db.flush()
    audit(
        db,
        user=user,
        project_id=project.id,
        action="github.code.proposal.created",
        resource_type="github_code_proposal",
        resource_id=proposal.id,
        detail=f"{source.repo_full_name}@{source.branch}:{source.path} (+{added}/-{removed})",
    )
    db.commit()
    db.refresh(proposal)
    return proposal_to_info(proposal)


def _proposal_validation(proposal: GitHubCodeProposal) -> list[GitHubValidationCheck]:
    checks: list[GitHubValidationCheck] = []
    for item in _json_list(proposal.validation_json):
        if not isinstance(item, dict):
            continue
        try:
            checks.append(GitHubValidationCheck(**item))
        except ValueError:
            continue
    return checks


def _github_file_url(proposal: GitHubCodeProposal) -> str:
    ref = proposal.feature_branch if proposal.status == "committed" else proposal.base_branch
    path = quote(proposal.file_path.lstrip("/"), safe="/")
    return f"https://github.com/{proposal.repo_full_name}/blob/{quote(ref, safe='/')}/{path}"


def proposal_to_info(proposal: GitHubCodeProposal) -> GitHubCodeProposalInfo:
    diff, added, removed, changed = _diff_payload(
        proposal.original_content, proposal.proposed_content, proposal.file_path
    )
    status = proposal.status
    if status not in {"proposed", "committed", "rejected", "conflict"}:
        status = "proposed"
    return GitHubCodeProposalInfo(
        id=proposal.id,
        project_id=proposal.project_id,
        conversation_id=proposal.conversation_id,
        parent_id=proposal.parent_id,
        repo_full_name=proposal.repo_full_name,
        base_branch=proposal.base_branch,
        file_path=proposal.file_path,
        language=proposal.language,
        instruction=proposal.instruction,
        original_content=proposal.original_content,
        proposed_content=proposal.proposed_content,
        diff=proposal.diff or diff,
        explanation=proposal.explanation,
        change_summary=[str(item) for item in _json_list(proposal.change_summary_json)],
        validation_results=_proposal_validation(proposal),
        status=status,
        encoding=proposal.encoding,
        newline=proposal.newline,
        base_blob_sha=proposal.base_blob_sha,
        base_commit_sha=proposal.base_commit_sha,
        is_new_file=not bool(proposal.base_blob_sha),
        feature_branch=proposal.feature_branch,
        commit_sha=proposal.commit_sha,
        commit_url=proposal.commit_url,
        file_url=_github_file_url(proposal),
        pr_url=proposal.pr_url,
        pr_number=proposal.pr_number,
        pr_error=proposal.pr_error,
        review_note=proposal.review_note,
        conflict_detail=proposal.conflict_detail,
        added_lines=added,
        removed_lines=removed,
        changed_lines=changed,
        created_at=utcnow_iso(proposal.created_at) or "",
        updated_at=utcnow_iso(proposal.updated_at),
        committed_at=utcnow_iso(proposal.committed_at),
    )


def get_proposal(db: Session, project_id: str, proposal_id: str) -> GitHubCodeProposal:
    proposal = db.get(GitHubCodeProposal, proposal_id)
    if proposal is None or proposal.project_id != project_id:
        raise NotFoundError("Code proposal not found.")
    return proposal


def list_proposals(
    db: Session,
    project_id: str,
    *,
    limit: int = 25,
) -> GitHubCodeProposalListResponse:
    rows = list(
        db.execute(
            select(GitHubCodeProposal)
            .where(GitHubCodeProposal.project_id == project_id)
            .order_by(GitHubCodeProposal.created_at.desc())
            .limit(limit)
        ).scalars()
    )
    items = [proposal_to_info(item) for item in rows]
    return GitHubCodeProposalListResponse(items=items, total=len(items))


def validate_proposal(
    db: Session,
    *,
    project: Project,
    user: User,
    proposal: GitHubCodeProposal,
) -> GitHubCodeProposalInfo:
    if proposal.status not in {"proposed", "conflict"}:
        raise AppError(
            "Only a pending proposal can be validated.",
            status_code=409,
            code="code_proposal_not_pending",
        )
    checks = validate_code(
        proposal.file_path,
        proposal.proposed_content,
        original_content=proposal.original_content,
    )
    proposal.validation_json = json.dumps([item.model_dump() for item in checks])
    proposal.status = "proposed"
    proposal.conflict_detail = None
    audit(
        db,
        user=user,
        project_id=project.id,
        action="github.code.proposal.validated",
        resource_type="github_code_proposal",
        resource_id=proposal.id,
        detail=", ".join(f"{item.name}={item.status}" for item in checks)[:2000],
    )
    db.commit()
    db.refresh(proposal)
    return proposal_to_info(proposal)


def reject_proposal(
    db: Session,
    *,
    project: Project,
    user: User,
    proposal: GitHubCodeProposal,
    reason: str | None,
) -> GitHubCodeProposalInfo:
    if proposal.status != "proposed":
        raise AppError(
            "Only a pending proposal can be rejected.",
            status_code=409,
            code="code_proposal_not_pending",
        )
    proposal.status = "rejected"
    proposal.review_note = (reason or "").strip()[:1000] or None
    audit(
        db,
        user=user,
        project_id=project.id,
        action="github.code.proposal.rejected",
        resource_type="github_code_proposal",
        resource_id=proposal.id,
        detail=proposal.review_note or proposal.file_path,
    )
    db.commit()
    db.refresh(proposal)
    return proposal_to_info(proposal)


def _branch_name(proposal: GitHubCodeProposal) -> str:
    stem = re.sub(r"[^a-zA-Z0-9._-]+", "-", Path(proposal.file_path).stem).strip("-") or "change"
    branch = f"workpilot/{stem}-{proposal.id[:8]}"
    return branch[:120]


def _safe_commit_message(value: str, filename: str) -> str:
    cleaned = " ".join(value.strip().split())
    if not cleaned:
        cleaned = f"Update {filename} via WorkPilot AI"
    return cleaned[:240]


def _pr_body(proposal: GitHubCodeProposal) -> str:
    summary = [str(item) for item in _json_list(proposal.change_summary_json)]
    lines = [
        proposal.explanation.strip() or "Code change generated by WorkPilot AI.",
        "",
        "### Requested change",
        proposal.instruction,
    ]
    if summary:
        lines.extend(["", "### Change summary"])
        lines.extend(f"- {item}" for item in summary)
    checks = _proposal_validation(proposal)
    if checks:
        lines.extend(["", "### Validation"])
        lines.extend(f"- {item.name}: {item.status} - {item.detail}" for item in checks)
    lines.extend(
        [
            "",
            "Generated by WorkPilot AI. Review the diff and run repository tests before merging.",
        ]
    )
    return "\n".join(lines)[:4000]


def commit_proposal(
    db: Session,
    *,
    project: Project,
    user: User,
    proposal: GitHubCodeProposal,
    payload: GitHubCodeCommitRequest,
    settings: Settings,
) -> GitHubCodeProposalInfo:
    if proposal.status == "committed":
        raise AppError(
            "This proposal has already been committed.",
            status_code=409,
            code="code_proposal_already_committed",
        )
    if proposal.status not in {"proposed", "conflict"}:
        raise AppError(
            "Only a pending proposal can be committed.",
            status_code=409,
            code="code_proposal_not_pending",
        )

    client, _configured_repo, _configured_branch = _client_and_integration(
        db, project.id, settings
    )
    try:
        if proposal.base_blob_sha:
            latest_sha, _latest_bytes = client.file_content(
                proposal.repo_full_name,
                path=proposal.file_path,
                ref=proposal.base_branch,
            )
            if latest_sha != proposal.base_blob_sha:
                proposal.status = "conflict"
                proposal.conflict_detail = (
                    "The file changed on GitHub after this proposal was generated "
                    f"(expected blob {proposal.base_blob_sha[:12]}, found {latest_sha[:12]}). "
                    "Generate a new proposal from the latest revision."
                )
                audit(
                    db,
                    user=user,
                    project_id=project.id,
                    action="github.code.proposal.conflict",
                    resource_type="github_code_proposal",
                    resource_id=proposal.id,
                    detail=proposal.conflict_detail,
                )
                db.commit()
                raise AppError(
                    proposal.conflict_detail,
                    status_code=409,
                    code="github_code_conflict",
                    details={"current_blob_sha": latest_sha},
                )
        else:
            try:
                client.file_content(
                    proposal.repo_full_name,
                    path=proposal.file_path,
                    ref=proposal.base_branch,
                )
            except AppError as exc:
                if exc.code != "github_not_found":
                    raise
            else:
                proposal.status = "conflict"
                proposal.conflict_detail = (
                    "The file was created on GitHub after this proposal was generated. "
                    "Open the existing file and generate a new proposal."
                )
                audit(
                    db,
                    user=user,
                    project_id=project.id,
                    action="github.code.proposal.conflict",
                    resource_type="github_code_proposal",
                    resource_id=proposal.id,
                    detail=proposal.conflict_detail,
                )
                db.commit()
                raise AppError(
                    proposal.conflict_detail,
                    status_code=409,
                    code="github_code_conflict",
                )

        latest_commit = client.branch_commit(proposal.repo_full_name, proposal.base_branch)
        feature_branch = proposal.feature_branch or _branch_name(proposal)
        if not client.branch_exists(proposal.repo_full_name, feature_branch):
            client.create_branch(
                proposal.repo_full_name,
                branch=feature_branch,
                sha=latest_commit,
            )
        commit_message = _safe_commit_message(
            payload.commit_message or "", Path(proposal.file_path).name
        )
        commit_bytes = _encode_for_commit(
            proposal.proposed_content, proposal.encoding, proposal.newline
        )
        stored = client.upload_file(
            proposal.repo_full_name,
            path=proposal.file_path,
            content=commit_bytes,
            branch=feature_branch,
            message=commit_message,
        )
        proposal.status = "committed"
        proposal.feature_branch = feature_branch
        proposal.commit_sha = stored["commit_sha"]
        proposal.commit_url = stored.get("commit_url") or None
        proposal.committed_at = datetime.now(timezone.utc)
        proposal.conflict_detail = None
        proposal.pr_error = None

        if payload.create_pull_request:
            try:
                pr = client.create_pull_request(
                    proposal.repo_full_name,
                    title=(
                        payload.pr_title
                        or commit_message
                    )[:160],
                    body=payload.pr_body or _pr_body(proposal),
                    head=feature_branch,
                    base=proposal.base_branch,
                )
                proposal.pr_url = str(pr.get("html_url") or "") or None
                pr_number = pr.get("number")
                proposal.pr_number = int(pr_number) if isinstance(pr_number, int) else None
            except AppError as exc:
                proposal.pr_error = exc.message
                audit(
                    db,
                    user=user,
                    project_id=project.id,
                    action="github.code.pull_request.failed",
                    resource_type="github_code_proposal",
                    resource_id=proposal.id,
                    detail=exc.message,
                )
            except Exception as exc:  # noqa: BLE001 - the commit is already durable
                logger.warning(
                    "GitHub pull request creation failed: %s", type(exc).__name__
                )
                proposal.pr_error = (
                    "The commit was created, but the pull request could not be opened. "
                    "Open a pull request from the feature branch manually."
                )
                audit(
                    db,
                    user=user,
                    project_id=project.id,
                    action="github.code.pull_request.failed",
                    resource_type="github_code_proposal",
                    resource_id=proposal.id,
                    detail=proposal.pr_error,
                )
    finally:
        client.close()

    audit(
        db,
        user=user,
        project_id=project.id,
        action="github.code.proposal.committed",
        resource_type="github_code_proposal",
        resource_id=proposal.id,
        detail=(
            f"{proposal.repo_full_name}:{proposal.file_path} "
            f"branch={proposal.feature_branch} commit={proposal.commit_sha}"
        ),
    )
    db.commit()
    db.refresh(proposal)
    return proposal_to_info(proposal)
