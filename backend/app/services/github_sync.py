from __future__ import annotations

import base64
import json
import logging
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError, NotFoundError, ValidationAppError
from app.models.knowledge import GitHubIntegration, KnowledgeDocument, Project, User
from app.rag.chunking import SUPPORTED_EXTENSIONS, file_extension
from app.schemas.knowledge import (
    GitHubConfigInfo,
    GitHubConfigRequest,
    GitHubSyncResponse,
    GitHubValidationCheck,
    GitHubValidationRequest,
    GitHubValidationResponse,
)
from app.services.document_registry import (
    create_document_from_bytes,
    delete_document_record,
    index_document_record,
    update_github_document,
)
from app.services.embeddings import EmbeddingService
from app.services.identity import audit, utcnow_iso
from app.services.secret_store import decrypt_secret, encrypt_secret

logger = logging.getLogger(__name__)

_SYNC_LOCKS: dict[str, threading.Lock] = {}
_SYNC_LOCKS_GUARD = threading.Lock()


def _lock_for(project_id: str) -> threading.Lock:
    with _SYNC_LOCKS_GUARD:
        lock = _SYNC_LOCKS.get(project_id)
        if lock is None:
            lock = threading.Lock()
            _SYNC_LOCKS[project_id] = lock
        return lock


def get_integration(db: Session, project_id: str) -> GitHubIntegration | None:
    return db.execute(
        select(GitHubIntegration).where(GitHubIntegration.project_id == project_id)
    ).scalar_one_or_none()


def sanitize_github_token(value: str | None) -> str:
    """Normalize pasted/env tokens without logging or exposing their contents.

    Handles whitespace/newlines, a UTF-8 BOM, a pasted ``Bearer`` prefix and
    values accidentally wrapped in single or double quotes.
    """
    token = "".join((value or "").replace("\ufeff", "").split())
    for _ in range(3):
        changed = False
        if token.lower().startswith("bearer"):
            token = token[len("bearer") :]
            changed = True
        if len(token) >= 2 and token[0] == token[-1] and token[0] in {"'", '"'}:
            token = token[1:-1]
            changed = True
        if not changed:
            break
    return token


def decrypt_integration_token(integration: GitHubIntegration, settings: Settings) -> str:
    """Return the current normalized token stored for an integration."""
    return sanitize_github_token(
        decrypt_secret(integration.token_encrypted, settings)
    )


def _permissions_from_repository(payload: dict[str, Any]) -> dict[str, bool]:
    raw = payload.get("permissions")
    if not isinstance(raw, dict):
        return {}
    return {
        str(key): bool(value)
        for key, value in raw.items()
        if isinstance(key, str) and isinstance(value, bool)
    }


def _permissions_from_json(value: str | None) -> dict[str, bool]:
    if not value:
        return {}
    try:
        data = json.loads(value)
    except (TypeError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {
        str(key): bool(item)
        for key, item in data.items()
        if isinstance(key, str) and isinstance(item, bool)
    }


def integration_to_info(integration: GitHubIntegration | None) -> GitHubConfigInfo:
    if integration is None:
        return GitHubConfigInfo()
    status = integration.last_validation_status or "unverified"
    if status not in {"unverified", "validated", "failed"}:
        status = "unverified"
    return GitHubConfigInfo(
        connected=True,
        repo_full_name=integration.repo_full_name,
        branch=integration.branch,
        root_path=integration.root_path,
        account=integration.account or integration.repo_full_name.split("/", 1)[0],
        enabled=integration.enabled,
        token_configured=bool(integration.token_encrypted),
        validated=status == "validated",
        validation_status=status,
        last_validated_at=utcnow_iso(integration.last_validated_at),
        last_validation_error=integration.last_validation_error,
        permissions=_permissions_from_json(integration.permissions_json),
        last_synced_at=utcnow_iso(integration.last_synced_at),
        last_commit_sha=integration.last_commit_sha,
        last_error=integration.last_error,
    )


def _apply_validation(
    integration: GitHubIntegration, result: GitHubValidationResponse
) -> None:
    integration.account = result.account
    integration.last_validated_at = datetime.now(timezone.utc)
    integration.last_validation_status = result.status
    integration.last_validation_error = None if result.valid else result.message
    integration.permissions_json = json.dumps(result.permissions)


def save_integration(
    db: Session,
    *,
    project: Project,
    user: User,
    payload: GitHubConfigRequest,
    settings: Settings,
) -> GitHubIntegration:
    integration = get_integration(db, project.id)
    provided_token = sanitize_github_token(payload.token)
    token = provided_token
    if not token and integration is not None:
        token = decrypt_integration_token(integration, settings)
    if not token:
        raise ValidationAppError("A GitHub access token is required for the first connection.")

    repo_full_name = payload.repo_full_name
    branch = payload.branch or "main"
    root_path = payload.root_path
    result: GitHubValidationResponse | None = None
    if payload.validate_connection:
        result = validate_repository_access(
            repo_full_name=repo_full_name,
            branch=branch,
            root_path=root_path,
            token=token,
            settings=settings,
        )
        if not result.valid:
            raise AppError(
                result.message,
                status_code=400,
                code=result.error_code or "github_validation_failed",
                details={"checks": [check.model_dump() for check in result.checks]},
            )

    if integration is None:
        integration = GitHubIntegration(
            project_id=project.id,
            repo_full_name=repo_full_name,
            branch=branch,
            root_path=root_path,
            token_encrypted=encrypt_secret(token, settings),
            enabled=payload.enabled,
            account=repo_full_name.split("/", 1)[0],
            last_validation_status="unverified",
            created_by=user.id,
        )
        db.add(integration)
        if result is not None:
            _apply_validation(integration, result)
    else:
        changed = (
            integration.repo_full_name != repo_full_name
            or integration.branch != branch
            or integration.root_path != root_path
            or bool(provided_token)
        )
        integration.repo_full_name = repo_full_name
        integration.branch = branch
        integration.root_path = root_path
        integration.enabled = payload.enabled
        integration.last_error = None
        if provided_token:
            integration.token_encrypted = encrypt_secret(provided_token, settings)
            # An administrator explicitly replaced the credential. Treat this
            # connection as admin-managed so environment bootstrap values do
            # not silently overwrite the latest token on the next restart.
            integration.created_by = user.id
        if result is not None:
            _apply_validation(integration, result)
        elif changed or not integration.last_validation_status:
            integration.account = repo_full_name.split("/", 1)[0]
            integration.last_validated_at = None
            integration.last_validation_status = "unverified"
            integration.last_validation_error = None
            integration.permissions_json = "{}"

    audit(
        db,
        user=user,
        project_id=project.id,
        action="github.integration.updated",
        resource_type="github_integration",
        resource_id=integration.id,
        detail=repo_full_name,
    )
    db.commit()
    db.refresh(integration)
    return integration


def remove_integration(
    db: Session,
    *,
    project: Project,
    user: User,
) -> None:
    integration = get_integration(db, project.id)
    if integration is None:
        raise NotFoundError("GitHub is not connected to this project.")
    audit(
        db,
        user=user,
        project_id=project.id,
        action="github.integration.removed",
        resource_type="github_integration",
        resource_id=integration.id,
        detail=integration.repo_full_name,
    )
    db.delete(integration)
    db.commit()


class GitHubClient:
    def __init__(self, *, token: str, settings: Settings) -> None:
        token = sanitize_github_token(token)
        if not token:
            raise AppError(
                "A GitHub access token is required before contacting GitHub.",
                status_code=409,
                code="github_token_missing",
            )
        self._client = httpx.Client(
            base_url=settings.github_api_url.rstrip("/"),
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "WorkPilot-AI",
            },
            timeout=settings.github_timeout_seconds,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "GitHubClient":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def _send(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> Any:
        try:
            response = self._client.request(method, path, params=params, json=json_body)
        except httpx.TimeoutException as exc:
            raise AppError(
                "GitHub did not respond before the timeout.",
                status_code=504,
                code="github_timeout",
            ) from exc
        except httpx.HTTPError as exc:
            raise AppError(
                "GitHub could not be reached.",
                status_code=502,
                code="github_unavailable",
            ) from exc
        if response.status_code >= 400:
            github_message = ""
            try:
                error_body = response.json()
                if isinstance(error_body, dict):
                    raw_message = error_body.get("message")
                    if isinstance(raw_message, str):
                        github_message = raw_message.strip()
            except ValueError:
                github_message = ""
            if response.status_code == 401:
                raise AppError(
                    "GitHub rejected the access token (HTTP 401). The token is invalid, "
                    "expired or revoked. Generate a new token and save the GitHub "
                    "connection again.",
                    status_code=502,
                    code="github_auth_failed",
                )
            if response.status_code == 403:
                lowered = github_message.lower()
                sso_header = response.headers.get("x-github-sso")
                accepted = response.headers.get("x-accepted-github-permissions")
                error_code = "github_permission_denied"
                if "rate limit" in lowered:
                    message = "GitHub API rate limit exceeded. Try again later."
                    error_code = "github_rate_limited"
                elif sso_header:
                    message = (
                        "GitHub requires SAML SSO authorization for this token. "
                        "Authorize the token for the organization, then retry."
                    )
                elif (
                    "not accessible by personal access token" in lowered
                    or "resource not accessible" in lowered
                ):
                    message = (
                        "GitHub denied access. The token does not grant access to this "
                        "repository or its contents. Update the fine-grained token's "
                        "Repository access and Contents: Read and write permission."
                    )
                elif github_message:
                    message = f"GitHub denied access: {github_message}"
                else:
                    message = (
                        "GitHub denied access. The token may lack the required "
                        "repository permissions."
                    )
                if accepted and accepted not in message:
                    message = f"{message} Required permission: {accepted}."
                raise AppError(message, status_code=502, code=error_code)
            if response.status_code == 404:
                raise AppError(
                    "The GitHub repository, branch or path could not be found, "
                    "or the token cannot access it.",
                    status_code=404,
                    code="github_not_found",
                )
            if response.status_code == 409:
                raise AppError(
                    github_message
                    or "GitHub reported a conflict. Refresh the branch and try again.",
                    status_code=409,
                    code="github_conflict",
                )
            if response.status_code == 422:
                raise AppError(
                    github_message
                    or "GitHub rejected the request as invalid. Check the file path, "
                    "content encoding and branch.",
                    status_code=422,
                    code="github_validation_failed",
                )
            message = github_message or f"GitHub returned HTTP {response.status_code}."
            raise AppError(message, status_code=502, code="github_error")
        if response.status_code == 204:
            return None
        try:
            payload = response.json()
        except ValueError as exc:
            raise AppError(
                "GitHub returned an invalid response.",
                status_code=502,
                code="github_error",
            ) from exc
        return payload

    def _get(self, path: str, *, params: dict[str, Any] | None = None) -> Any:
        return self._send("GET", path, params=params)

    def _put(self, path: str, *, json_body: dict[str, Any]) -> Any:
        return self._send("PUT", path, json_body=json_body)

    def _post(self, path: str, *, json_body: dict[str, Any]) -> Any:
        return self._send("POST", path, json_body=json_body)

    def branch_commit(self, repo: str, branch: str) -> str:
        payload = self._get(f"/repos/{repo}/commits/{quote(branch, safe='')}")
        if not isinstance(payload, dict):
            raise AppError(
                "GitHub returned an unexpected commit response.",
                status_code=502,
                code="github_error",
            )
        sha = payload.get("sha")
        if not isinstance(sha, str) or not sha:
            raise AppError(
                "GitHub did not return a commit SHA for the configured branch.",
                status_code=502,
                code="github_error",
            )
        return sha

    def tree(self, repo: str, commit_sha: str) -> dict[str, Any]:
        return self._get(f"/repos/{repo}/git/trees/{commit_sha}", params={"recursive": "1"})

    def blob(self, repo: str, blob_sha: str) -> bytes:
        payload = self._get(f"/repos/{repo}/git/blobs/{blob_sha}")
        encoded = payload.get("content")
        encoding = payload.get("encoding")
        if not isinstance(encoded, str):
            raise AppError(
                "GitHub did not return file content.",
                status_code=502,
                code="github_error",
            )
        if encoding == "base64":
            try:
                return base64.b64decode(encoded)
            except ValueError as exc:
                raise AppError(
                    "GitHub returned undecodable file content.",
                    status_code=502,
                    code="github_error",
                ) from exc
        return encoded.encode("utf-8")

    def list_repositories(self) -> list[dict[str, Any]]:
        payload = self._get(
            "/user/repos",
            params={"per_page": 100, "sort": "updated", "affiliation": "owner,collaborator,organization_member"},
        )
        if not isinstance(payload, list):
            raise AppError(
                "GitHub returned an invalid repository list.",
                status_code=502,
                code="github_error",
            )
        return [item for item in payload if isinstance(item, dict)]

    def repository(self, repo: str) -> dict[str, Any]:
        payload = self._get(f"/repos/{repo}")
        if not isinstance(payload, dict):
            raise AppError(
                "GitHub returned an invalid repository response.",
                status_code=502,
                code="github_error",
            )
        return payload

    def list_branches(self, repo: str) -> list[dict[str, Any]]:
        payload = self._get(f"/repos/{repo}/branches", params={"per_page": 100})
        if not isinstance(payload, list):
            raise AppError(
                "GitHub returned an invalid branch list.",
                status_code=502,
                code="github_error",
            )
        return [item for item in payload if isinstance(item, dict)]

    def list_directory(self, repo: str, *, path: str, ref: str) -> list[dict[str, Any]]:
        quoted = quote(path.strip("/"), safe="/")
        endpoint = f"/repos/{repo}/contents/{quoted}" if quoted else f"/repos/{repo}/contents"
        payload = self._get(endpoint, params={"ref": ref})
        if not isinstance(payload, list):
            if isinstance(payload, dict) and payload.get("type") == "file":
                return [payload]
            raise AppError(
                "The selected GitHub path is not a directory.",
                status_code=422,
                code="github_not_a_directory",
            )
        return [item for item in payload if isinstance(item, dict)]

    def file_content(self, repo: str, *, path: str, ref: str) -> tuple[str, bytes]:
        quoted = quote(path.strip("/"), safe="/")
        payload = self._get(f"/repos/{repo}/contents/{quoted}", params={"ref": ref})
        if not isinstance(payload, dict) or payload.get("type") != "file":
            raise AppError(
                "The selected GitHub path is not a file.",
                status_code=422,
                code="github_not_a_file",
            )
        sha = payload.get("sha")
        if not isinstance(sha, str) or not sha:
            raise AppError(
                "GitHub did not return a file SHA.",
                status_code=502,
                code="github_error",
            )
        encoded = payload.get("content")
        encoding = payload.get("encoding")
        if isinstance(encoded, str) and encoding == "base64":
            try:
                return sha, base64.b64decode(encoded)
            except ValueError as exc:
                raise AppError(
                    "GitHub returned undecodable file content.",
                    status_code=502,
                    code="github_error",
                ) from exc
        return sha, self.blob(repo, sha)

    def branch_exists(self, repo: str, branch: str) -> bool:
        try:
            self._get(f"/repos/{repo}/git/ref/heads/{quote(branch, safe='')}")
            return True
        except AppError as exc:
            if exc.code == "github_not_found":
                return False
            raise

    def create_branch(self, repo: str, *, branch: str, sha: str) -> dict[str, Any]:
        payload = self._post(
            f"/repos/{repo}/git/refs",
            json_body={"ref": f"refs/heads/{branch}", "sha": sha},
        )
        if not isinstance(payload, dict):
            raise AppError(
                "GitHub returned an invalid branch response.",
                status_code=502,
                code="github_error",
            )
        return payload

    def create_blob(self, repo: str, *, content: str) -> dict[str, Any]:
        return self._send(
            "POST",
            f"/repos/{repo}/git/blobs",
            json_body={"content": content, "encoding": "utf-8"},
        )

    def create_pull_request(
        self,
        repo: str,
        *,
        title: str,
        body: str,
        head: str,
        base: str,
    ) -> dict[str, Any]:
        payload = self._post(
            f"/repos/{repo}/pulls",
            json_body={"title": title, "body": body, "head": head, "base": base},
        )
        if not isinstance(payload, dict):
            raise AppError(
                "GitHub returned an invalid pull request response.",
                status_code=502,
                code="github_error",
            )
        return payload

    def upload_file(
        self,
        repo: str,
        *,
        path: str,
        content: bytes,
        branch: str,
        message: str,
    ) -> dict[str, str]:
        """Create or update a file through the GitHub contents API."""
        quoted = quote(path, safe="/")
        existing_sha: str | None = None
        try:
            existing = self._get(
                f"/repos/{repo}/contents/{quoted}", params={"ref": branch}
            )
            if isinstance(existing, dict) and isinstance(existing.get("sha"), str):
                existing_sha = existing["sha"]
        except AppError as exc:
            if exc.code != "github_not_found":
                raise

        body: dict[str, Any] = {
            "message": message,
            "content": base64.b64encode(content).decode("ascii"),
            "branch": branch,
        }
        if existing_sha:
            body["sha"] = existing_sha
        payload = self._put(f"/repos/{repo}/contents/{quoted}", json_body=body)

        commit = payload.get("commit")
        stored = payload.get("content")
        commit_sha = commit.get("sha") if isinstance(commit, dict) else None
        commit_url = commit.get("html_url") if isinstance(commit, dict) else None
        blob_sha = stored.get("sha") if isinstance(stored, dict) else None
        content_path = stored.get("path") if isinstance(stored, dict) else path
        if not isinstance(commit_sha, str) or not commit_sha:
            raise AppError(
                "GitHub stored the file but did not return a commit SHA.",
                status_code=502,
                code="github_error",
            )
        if not isinstance(blob_sha, str) or not blob_sha:
            raise AppError(
                "GitHub stored the file but did not return a blob SHA.",
                status_code=502,
                code="github_error",
            )
        return {
            "path": str(content_path or path),
            "commit_sha": commit_sha,
            "commit_url": str(commit_url or ""),
            "blob_sha": blob_sha,
        }


def _validation_failure(
    *,
    message: str,
    error_code: str | None,
    repo_full_name: str,
    account: str,
    branch: str,
    root_path: str,
    checks: list[GitHubValidationCheck],
    check_name: str,
) -> GitHubValidationResponse:
    checks = [
        *checks,
        GitHubValidationCheck(name=check_name, status="failed", detail=message),
    ]
    return GitHubValidationResponse(
        valid=False,
        status="failed",
        message=message,
        error_code=error_code or "github_validation_failed",
        repo_full_name=repo_full_name,
        account=account,
        branch=branch,
        root_path=root_path,
        checks=checks,
    )


def validate_repository_access(
    *,
    repo_full_name: str,
    branch: str,
    root_path: str,
    token: str,
    settings: Settings,
) -> GitHubValidationResponse:
    """Validate a token, repository, base branch and optional storage folder."""
    normalized_repo = repo_full_name.strip().strip("/")
    normalized_branch = (branch or "main").strip()
    normalized_root = (root_path or "").strip().strip("/")
    normalized_token = sanitize_github_token(token)
    account = normalized_repo.split("/", 1)[0]
    checks: list[GitHubValidationCheck] = []

    if not normalized_token:
        return _validation_failure(
            message=(
                "A GitHub access token is required. Add GITHUB_TOKEN to the backend "
                "environment or save a token in Settings > GitHub Integration."
            ),
            error_code="github_token_missing",
            repo_full_name=normalized_repo,
            account=account,
            branch=normalized_branch,
            root_path=normalized_root,
            checks=checks,
            check_name="Authentication",
        )

    try:
        with GitHubClient(token=normalized_token, settings=settings) as client:
            repository = client.repository(normalized_repo)
            full_name = str(repository.get("full_name") or normalized_repo)
            owner = repository.get("owner")
            if isinstance(owner, dict) and isinstance(owner.get("login"), str):
                account = owner["login"]
            default_branch = str(repository.get("default_branch") or "main")
            permissions = _permissions_from_repository(repository)
            checks.append(
                GitHubValidationCheck(
                    name="Repository access",
                    status="passed",
                    detail=f"Token can read {full_name}.",
                )
            )

            if permissions.get("pull") is False:
                return _validation_failure(
                    message=(
                        f"The token cannot read {full_name}. Grant Contents: Read "
                        "permission to the repository."
                    ),
                    error_code="github_permission_denied",
                    repo_full_name=full_name,
                    account=account,
                    branch=normalized_branch,
                    root_path=normalized_root,
                    checks=checks,
                    check_name="Token permissions",
                )
            if permissions.get("push") is False:
                return _validation_failure(
                    message=(
                        f"The token can read {full_name} but cannot write to it. "
                        "Grant Contents: Read and write so approved changes can be committed."
                    ),
                    error_code="github_permission_denied",
                    repo_full_name=full_name,
                    account=account,
                    branch=normalized_branch,
                    root_path=normalized_root,
                    checks=checks,
                    check_name="Token permissions",
                )
            checks.append(
                GitHubValidationCheck(
                    name="Contents read",
                    status="passed",
                    detail="Token can read repository contents.",
                )
            )

            repository_is_empty = False
            try:
                client.branch_commit(full_name, normalized_branch)
                checks.append(
                    GitHubValidationCheck(
                        name="Base branch",
                        status="passed",
                        detail=f"Branch '{normalized_branch}' exists.",
                    )
                )
            except AppError as exc:
                if "empty" in exc.message.lower() or repository.get("size") == 0:
                    repository_is_empty = True
                    checks.append(
                        GitHubValidationCheck(
                            name="Base branch",
                            status="warning",
                            detail=(
                                f"Repository is empty; the first GitHub upload will create "
                                f"'{normalized_branch}'."
                            ),
                        )
                    )
                elif exc.code == "github_not_found":
                    message = f"Base branch '{normalized_branch}' was not found in {full_name}."
                    return _validation_failure(
                        message=message,
                        error_code=exc.code,
                        repo_full_name=full_name,
                        account=account,
                        branch=normalized_branch,
                        root_path=normalized_root,
                        checks=checks,
                        check_name="Base branch",
                    )
                else:
                    return _validation_failure(
                        message=exc.message,
                        error_code=exc.code,
                        repo_full_name=full_name,
                        account=account,
                        branch=normalized_branch,
                        root_path=normalized_root,
                        checks=checks,
                        check_name="Base branch",
                    )

            try:
                client.create_blob(full_name, content="")
                checks.append(
                    GitHubValidationCheck(
                        name="Contents write",
                        status="passed",
                        detail="Contents read/write permission confirmed.",
                    )
                )
                checks.append(
                    GitHubValidationCheck(
                        name="Workflow files",
                        status="warning",
                        detail=(
                            "Editing files under .github/workflows additionally requires "
                            "Workflows: Read and write."
                        ),
                    )
                )
            except AppError as exc:
                if exc.code in {"github_auth_failed", "github_permission_denied"}:
                    message = (
                        f"GitHub allowed read access to {full_name} but denied write access. "
                        "Update the fine-grained token's Contents permission to Read and "
                        "write, then retry."
                    )
                    error_code = "github_write_permission_denied"
                else:
                    message = exc.message
                    error_code = exc.code
                return _validation_failure(
                    message=message,
                    error_code=error_code,
                    repo_full_name=full_name,
                    account=account,
                    branch=normalized_branch,
                    root_path=normalized_root,
                    checks=checks,
                    check_name="Contents write",
                )

            if repository_is_empty:
                checks.append(
                    GitHubValidationCheck(
                        name="Storage folder",
                        status="warning",
                        detail=(
                            f"Folder '{normalized_root}' will be created on the first GitHub "
                            "upload."
                        )
                        if normalized_root
                        else "Using the repository root.",
                    )
                )
            elif normalized_root:
                try:
                    client.list_directory(
                        full_name, path=normalized_root, ref=normalized_branch
                    )
                    checks.append(
                        GitHubValidationCheck(
                            name="Storage folder",
                            status="passed",
                            detail=f"Folder '{normalized_root}' exists on {normalized_branch}.",
                        )
                    )
                except AppError as exc:
                    message = (
                        f"Storage folder '{normalized_root}' was not found in "
                        f"{full_name}@{normalized_branch}."
                        if exc.code == "github_not_found"
                        else exc.message
                    )
                    return _validation_failure(
                        message=message,
                        error_code=exc.code,
                        repo_full_name=full_name,
                        account=account,
                        branch=normalized_branch,
                        root_path=normalized_root,
                        checks=checks,
                        check_name="Storage folder",
                    )
            else:
                checks.append(
                    GitHubValidationCheck(
                        name="Storage folder",
                        status="skipped",
                        detail="Using the repository root.",
                    )
                )

        message = f"GitHub connection validated for {full_name}@{normalized_branch}."
        if repository_is_empty:
            message = (
                f"GitHub connection validated for {full_name}. The repository is empty; "
                f"the first GitHub upload will create '{normalized_branch}'."
            )
        return GitHubValidationResponse(
            valid=True,
            status="validated",
            message=message,
            repo_full_name=full_name,
            account=account,
            branch=normalized_branch,
            default_branch=default_branch,
            root_path=normalized_root,
            permissions=permissions,
            checks=checks,
        )
    except AppError as exc:
        if exc.code == "github_auth_failed":
            message = exc.message
        elif exc.code == "github_not_found":
            message = f"Repository {normalized_repo} was not found or the token cannot access it."
        else:
            message = exc.message
        return _validation_failure(
            message=message,
            error_code=exc.code,
            repo_full_name=normalized_repo,
            account=account,
            branch=normalized_branch,
            root_path=normalized_root,
            checks=checks,
            check_name="Repository access",
        )
    except Exception as exc:  # noqa: BLE001 - validation must never leak internals
        logger.warning("GitHub validation failed: %s", type(exc).__name__)
        return _validation_failure(
            message="GitHub validation failed unexpectedly. Check the backend logs and try again.",
            error_code="github_validation_failed",
            repo_full_name=normalized_repo,
            account=account,
            branch=normalized_branch,
            root_path=normalized_root,
            checks=checks,
            check_name="Repository access",
        )


def validate_integration(
    db: Session,
    *,
    project: Project,
    user: User,
    payload: GitHubValidationRequest,
    settings: Settings,
) -> GitHubValidationResponse:
    integration = get_integration(db, project.id)
    repo_full_name = (payload.repo_full_name or "").strip()
    branch = (payload.branch or "").strip()
    root_value = payload.root_path
    provided_token = sanitize_github_token(payload.token)

    if not repo_full_name:
        if integration is None:
            raise ValidationAppError("Enter a repository in owner/name format.")
        repo_full_name = integration.repo_full_name
    if not branch:
        branch = integration.branch if integration is not None else "main"
    if root_value is None:
        root_path = integration.root_path if integration is not None else ""
    else:
        root_path = str(root_value).strip().strip("/")

    token = provided_token
    if not token and integration is not None:
        token = decrypt_integration_token(integration, settings)
    if not token:
        raise ValidationAppError(
            "Enter a GitHub access token before testing the connection."
        )

    result = validate_repository_access(
        repo_full_name=repo_full_name,
        branch=branch,
        root_path=root_path,
        token=token,
        settings=settings,
    )

    uses_stored_target = (
        integration is not None
        and not provided_token
        and integration.repo_full_name == repo_full_name
        and integration.branch == branch
        and integration.root_path == root_path
    )
    if integration is not None and uses_stored_target:
        _apply_validation(integration, result)
        result.last_validated_at = utcnow_iso(integration.last_validated_at)

    audit(
        db,
        user=user,
        project_id=project.id,
        action="github.integration.validated",
        resource_type="github_integration",
        resource_id=integration.id if integration is not None else None,
        detail=f"{repo_full_name}@{branch} status={result.status} "
        f"message={result.message}",
    )
    db.commit()
    return result


def bootstrap_environment_integration(settings: Settings) -> None:
    """Create or refresh the default project's integration from env values.

    Environment-managed connections (``created_by`` is ``None``) always track
    the latest ``GITHUB_TOKEN``/repository values, so rotating the token in
    ``.env`` replaces a stale stored credential after a restart. Connections
    whose token was explicitly replaced by an administrator are left intact.
    """
    if not settings.has_github_env_connection:
        return
    repo_full_name = settings.github_env_repo
    token = sanitize_github_token(
        settings.github_token.get_secret_value() if settings.github_token else ""
    )
    branch = (settings.github_branch or "main").strip() or "main"
    root_path = (settings.github_root_path or "").strip().strip("/")
    if not repo_full_name or not token:
        return

    from app.models.db import get_session_factory

    session_factory = get_session_factory()
    with session_factory() as db:
        project = db.execute(
            select(Project).where(Project.slug == settings.default_project_slug)
        ).scalar_one_or_none()
        if project is None:
            return
        integration = get_integration(db, project.id)
        if integration is not None and integration.created_by is not None:
            return
        if integration is None:
            integration = GitHubIntegration(
                project_id=project.id,
                repo_full_name=repo_full_name,
                branch=branch,
                root_path=root_path,
                token_encrypted=encrypt_secret(token, settings),
                enabled=True,
                account=repo_full_name.split("/", 1)[0],
                last_validation_status="unverified",
            )
            db.add(integration)
            audit(
                db,
                user=None,
                project_id=project.id,
                action="github.integration.bootstrap",
                resource_type="github_integration",
                resource_id=integration.id,
                detail=f"{repo_full_name} from environment",
            )
            db.commit()
            return

        try:
            stored_token = decrypt_integration_token(integration, settings)
        except AppError:
            stored_token = ""
        if (
            stored_token == token
            and integration.repo_full_name == repo_full_name
            and integration.branch == branch
            and integration.root_path == root_path
        ):
            return

        integration.repo_full_name = repo_full_name
        integration.branch = branch
        integration.root_path = root_path
        integration.token_encrypted = encrypt_secret(token, settings)
        integration.enabled = True
        integration.account = repo_full_name.split("/", 1)[0]
        integration.last_validation_status = "unverified"
        integration.last_validated_at = None
        integration.last_validation_error = None
        integration.permissions_json = "{}"
        audit(
            db,
            user=None,
            project_id=project.id,
            action="github.integration.environment_refreshed",
            resource_type="github_integration",
            resource_id=integration.id,
            detail=f"{repo_full_name} refreshed from environment",
        )
        db.commit()


def _in_root(path: str, root_path: str) -> bool:
    if not root_path:
        return True
    root = root_path.strip("/")
    return path == root or path.startswith(f"{root}/")


def _safe_error(exc: Exception) -> str:
    if isinstance(exc, AppError):
        return exc.message
    return f"Unexpected {type(exc).__name__}."


def upload_to_github(
    db: Session,
    *,
    project: Project,
    user: User,
    filename: str,
    content: bytes,
    settings: Settings,
    commit_message: str | None = None,
) -> dict[str, str]:
    """Upload one document to the project's configured GitHub repository."""
    integration = get_integration(db, project.id)
    if integration is None:
        raise AppError(
            "GitHub is not connected to this project.",
            status_code=409,
            code="github_not_configured",
        )
    if not integration.enabled or not integration.token_encrypted:
        raise AppError(
            "GitHub uploads are not enabled for this project.",
            status_code=409,
            code="github_disabled",
        )
    if len(content) > settings.github_max_file_bytes:
        raise AppError(
            f"File exceeds the {settings.github_max_file_mb} MB GitHub upload limit.",
            status_code=413,
            code="file_too_large",
        )

    root = (integration.root_path or "").strip("/")
    filename = Path(filename).name
    path = f"{root}/{filename}" if root else filename
    token = decrypt_integration_token(integration, settings)
    if not token:
        raise AppError(
            "The stored GitHub access token is empty. Save the GitHub connection again.",
            status_code=409,
            code="github_token_missing",
        )
    with GitHubClient(token=token, settings=settings) as client:
        result = client.upload_file(
            integration.repo_full_name,
            path=path,
            content=content,
            branch=integration.branch,
            message=commit_message or f"Add {filename} via WorkPilot AI",
        )

    integration.last_commit_sha = result["commit_sha"]
    integration.last_error = None
    audit(
        db,
        user=user,
        project_id=project.id,
        action="github.document.uploaded",
        resource_type="github_integration",
        resource_id=integration.id,
        detail=result["path"],
    )
    db.commit()
    return {
        **result,
        "repo": integration.repo_full_name,
        "branch": integration.branch,
    }


def get_github_destination(db: Session, project_id: str) -> tuple[bool, str | None, str | None]:
    integration = get_integration(db, project_id)
    if integration is None:
        return False, None, None
    return (
        bool(integration.enabled and integration.token_encrypted),
        integration.repo_full_name,
        integration.branch,
    )


def sync_project(
    db: Session,
    *,
    project: Project,
    user: User,
    settings: Settings,
    embeddings: EmbeddingService,
) -> GitHubSyncResponse:
    integration = get_integration(db, project.id)
    if integration is None:
        raise NotFoundError("GitHub is not connected to this project.")
    if not integration.enabled:
        raise AppError(
            "GitHub synchronization is disabled for this project.",
            status_code=409,
            code="github_disabled",
        )

    lock = _lock_for(project.id)
    if not lock.acquire(blocking=False):
        raise AppError(
            "A GitHub sync is already running for this project.",
            status_code=409,
            code="github_sync_in_progress",
        )

    try:
        token = decrypt_integration_token(integration, settings)
        if not token:
            raise AppError(
                "The stored GitHub access token is empty. Save the GitHub connection again.",
                status_code=409,
                code="github_token_missing",
            )
        counts = {"added": 0, "updated": 0, "unchanged": 0, "deleted": 0, "failed": 0}
        errors: list[str] = []

        with GitHubClient(token=token, settings=settings) as client:
            commit_sha = client.branch_commit(integration.repo_full_name, integration.branch)
            tree = client.tree(integration.repo_full_name, commit_sha)
            entries = tree.get("tree") or []
            if not isinstance(entries, list):
                raise AppError(
                    "GitHub returned an invalid repository tree.",
                    status_code=502,
                    code="github_error",
                )

            candidates: list[dict[str, Any]] = []
            for entry in entries:
                if not isinstance(entry, dict) or entry.get("type") != "blob":
                    continue
                path = str(entry.get("path") or "")
                if not path or not _in_root(path, integration.root_path):
                    continue
                if file_extension(path) not in SUPPORTED_EXTENSIONS:
                    continue
                size = int(entry.get("size") or 0)
                if size > settings.github_max_file_bytes:
                    errors.append(f"{path}: skipped because it exceeds the GitHub file size limit.")
                    counts["failed"] += 1
                    continue
                blob_sha = str(entry.get("sha") or "")
                if not blob_sha:
                    continue
                candidates.append({"path": path, "sha": blob_sha, "size": size})

            if len(candidates) > settings.github_max_files:
                raise AppError(
                    f"Repository contains more than {settings.github_max_files} supported files. "
                    "Narrow the root path or raise GITHUB_MAX_FILES.",
                    status_code=413,
                    code="github_too_many_files",
                )

            existing_documents = list(
                db.execute(
                    select(KnowledgeDocument).where(
                        KnowledgeDocument.project_id == project.id,
                        KnowledgeDocument.source == "github",
                    )
                ).scalars().all()
            )
            existing_by_path = {
                document.github_path: document
                for document in existing_documents
                if document.github_path
            }
            seen_paths: set[str] = set()

            for candidate in candidates:
                path = candidate["path"]
                blob_sha = candidate["sha"]
                seen_paths.add(path)
                existing = existing_by_path.get(path)
                try:
                    if (
                        existing is not None
                        and existing.github_blob_sha == blob_sha
                        and existing.status == "indexed"
                    ):
                        counts["unchanged"] += 1
                        continue
                    if (
                        existing is not None
                        and existing.github_blob_sha == blob_sha
                        and existing.status != "indexed"
                    ):
                        index_document_record(
                            db, existing, settings=settings, embeddings=embeddings
                        )
                        if existing.status == "indexed":
                            counts["updated"] += 1
                        else:
                            counts["failed"] += 1
                            errors.append(f"{path}: {existing.error_message or 'indexing failed'}")
                        continue

                    content = client.blob(integration.repo_full_name, blob_sha)
                    filename = Path(path).name
                    if existing is not None:
                        updated = update_github_document(
                            db,
                            document=existing,
                            user=user,
                            content=content,
                            settings=settings,
                            embeddings=embeddings,
                            github_sha=commit_sha,
                            github_blob_sha=blob_sha,
                            filename=filename,
                            github_repo=integration.repo_full_name,
                            github_branch=integration.branch,
                        )
                        if updated.status == "indexed":
                            counts["updated"] += 1
                        else:
                            counts["failed"] += 1
                            errors.append(f"{path}: {updated.error_message or 'indexing failed'}")
                    else:
                        created, _duplicate = create_document_from_bytes(
                            db,
                            project=project,
                            user=user,
                            filename=filename,
                            content=content,
                            settings=settings,
                            embeddings=embeddings,
                            source="github",
                            github_repo=integration.repo_full_name,
                            github_branch=integration.branch,
                            github_path=path,
                            github_sha=commit_sha,
                            github_blob_sha=blob_sha,
                        )
                        if created.status == "indexed":
                            counts["added"] += 1
                        else:
                            counts["failed"] += 1
                            errors.append(f"{path}: {created.error_message or 'indexing failed'}")
                except Exception as exc:  # noqa: BLE001 - continue syncing other files
                    db.rollback()
                    logger.warning("GitHub file sync failed for %s: %s", path, type(exc).__name__)
                    counts["failed"] += 1
                    errors.append(f"{path}: {_safe_error(exc)}")

            for document in existing_documents:
                if document.github_path and document.github_path not in seen_paths:
                    try:
                        delete_document_record(
                            db, document=document, settings=settings, user=user
                        )
                        counts["deleted"] += 1
                    except Exception as exc:  # noqa: BLE001
                        db.rollback()
                        counts["failed"] += 1
                        errors.append(f"{document.filename}: {_safe_error(exc)}")

        integration = get_integration(db, project.id)
        if integration is not None:
            integration.last_synced_at = datetime.now(timezone.utc)
            integration.last_commit_sha = commit_sha
            integration.last_error = (
                f"{len(errors)} file(s) failed during the last sync." if errors else None
            )
            audit(
                db,
                user=user,
                project_id=project.id,
                action="github.sync.completed",
                resource_type="github_integration",
                resource_id=integration.id,
                detail=(
                    f"added={counts['added']} updated={counts['updated']} "
                    f"unchanged={counts['unchanged']} deleted={counts['deleted']} "
                    f"failed={counts['failed']}"
                ),
            )
            db.commit()

        return GitHubSyncResponse(
            status="completed",
            added=counts["added"],
            updated=counts["updated"],
            unchanged=counts["unchanged"],
            deleted=counts["deleted"],
            failed=counts["failed"],
            commit_sha=commit_sha,
            message=(
                "GitHub synchronization completed."
                if not errors
                else "GitHub synchronization completed with file-level errors."
            ),
            errors=errors[:20],
        )
    except Exception as exc:
        integration = get_integration(db, project.id)
        if integration is not None:
            integration.last_error = _safe_error(exc)
            db.commit()
        raise
    finally:
        lock.release()
