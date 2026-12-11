from __future__ import annotations

import base64
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

from app.core.config import Settings
from app.core.errors import AppError, ValidationAppError
from app.services.github_sync import GitHubClient


def _repository_parts(repository_url: str) -> tuple[str, str]:
    value = repository_url.strip().rstrip("/")
    parsed = urlparse(value if "://" in value else f"https://{value}")
    if parsed.netloc.lower() not in {"github.com", "www.github.com"}:
        raise ValidationAppError("Use a GitHub repository URL such as https://github.com/owner/repository.")
    parts = [part for part in parsed.path.split("/") if part]
    if len(parts) < 2:
        raise ValidationAppError("The GitHub repository URL must include an owner and repository name.")
    owner, repo = parts[0], re.sub(r"\.git$", "", parts[1])
    if not re.match(r"^[A-Za-z0-9_.-]+$", owner) or not re.match(r"^[A-Za-z0-9_.-]+$", repo):
        raise ValidationAppError("The GitHub repository URL contains an invalid owner or repository name.")
    return owner, repo


def _headers(settings: Settings) -> dict[str, str]:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "WorkPilot-Incident-Importer"}
    if settings.github_token and settings.github_token.get_secret_value().strip():
        headers["Authorization"] = f"Bearer {settings.github_token.get_secret_value().strip()}"
    return headers


def download_incident_workbook(
    *, repository_url: str, branch: str, path: str, settings: Settings
) -> tuple[bytes, str, str]:
    owner, repo = _repository_parts(repository_url)
    safe_branch = branch.strip() or "main"
    base = settings.github_api_url.rstrip("/")
    headers = _headers(settings)
    timeout = settings.github_timeout_seconds
    try:
        with httpx.Client(timeout=timeout, headers=headers, follow_redirects=True) as client:
            selected_path = path.strip().strip("/")
            if selected_path:
                tree = client.get(f"{base}/repos/{owner}/{repo}/contents/{selected_path}", params={"ref": safe_branch})
                if tree.status_code == 404:
                    raise ValidationAppError(f"GitHub file not found: {selected_path}")
                tree.raise_for_status()
                file_payload = tree.json()
            else:
                tree = client.get(f"{base}/repos/{owner}/{repo}/git/trees/{safe_branch}", params={"recursive": "1"})
                if tree.status_code == 404:
                    raise ValidationAppError(f"GitHub branch not found: {safe_branch}")
                tree.raise_for_status()
                files = [
                    item["path"] for item in tree.json().get("tree", [])
                    if item.get("type") == "blob" and str(item.get("path", "")).lower().endswith((".xlsx", ".xlsm"))
                ]
                if not files:
                    raise ValidationAppError("No .xlsx or .xlsm workbook was found in that GitHub repository. Provide the file path if it is outside the default branch tree.")
                files.sort(key=lambda item: (0 if re.search(r"incident|history|production", item, re.I) else 1, len(item)))
                selected_path = files[0]
                content_response = client.get(f"{base}/repos/{owner}/{repo}/contents/{selected_path}", params={"ref": safe_branch})
                content_response.raise_for_status()
                file_payload = content_response.json()
            if file_payload.get("type") != "file":
                raise ValidationAppError("The selected GitHub path is not a file.")
            size = int(file_payload.get("size") or 0)
            if size > settings.max_upload_bytes:
                raise ValidationAppError(f"The GitHub workbook exceeds the {settings.max_upload_mb} MB upload limit.")
            encoded = file_payload.get("content")
            if encoded:
                content = base64.b64decode("".join(str(encoded).split()))
            else:
                download_url = file_payload.get("download_url")
                if not download_url:
                    raise ValidationAppError("GitHub did not provide a downloadable file for that path.")
                content = client.get(download_url).content
    except ValidationAppError:
        raise
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code in {401, 403}:
            raise AppError("GitHub denied access to this repository. Make it public or configure a GitHub token.", status_code=502, code="github_access_denied") from exc
        raise AppError("GitHub could not provide the requested workbook.", status_code=502, code="github_download_failed") from exc
    except httpx.HTTPError as exc:
        raise AppError("GitHub could not be reached. Check the repository URL and network access.", status_code=502, code="github_unreachable") from exc
    filename = Path(selected_path).name
    return content, filename, f"https://github.com/{owner}/{repo}/blob/{safe_branch}/{selected_path}"


def upload_incident_workbook(
    *, content: bytes, filename: str, path: str, settings: Settings
) -> tuple[str, str]:
    if not settings.github_token or not settings.github_token.get_secret_value().strip():
        raise AppError("GITHUB_TOKEN is not configured in the backend environment.", status_code=409, code="github_token_missing")
    repo = settings.github_env_repo
    if not repo:
        raise AppError("GITHUB_OWNER and GITHUB_REPO are required for GitHub incident uploads.", status_code=409, code="github_repository_missing")
    safe_name = Path(filename).name
    if not safe_name.lower().endswith((".xlsx", ".xlsm")):
        raise ValidationAppError("Upload an Excel workbook in .xlsx or .xlsm format.")
    if not content:
        raise ValidationAppError("The uploaded workbook is empty.")
    if len(content) > settings.max_upload_bytes or len(content) > settings.github_max_file_bytes:
        raise ValidationAppError("The workbook exceeds the configured upload limit.")
    requested = path.strip().strip("/")
    if requested:
        if Path(requested).name != safe_name:
            raise ValidationAppError("The GitHub upload path must end with the selected workbook filename.")
        destination = requested
    else:
        root = (settings.github_root_path or "").strip().strip("/")
        destination = "/".join(part for part in (root, "incident-history", safe_name) if part)
    if ".." in Path(destination).parts:
        raise ValidationAppError("The GitHub upload path cannot contain parent-directory segments.")
    branch = settings.github_branch or "main"
    with GitHubClient(token=settings.github_token.get_secret_value(), settings=settings) as client:
        result = client.upload_file(
            repo,
            path=destination,
            content=content,
            branch=branch,
            message=f"Update incident history: {safe_name}",
        )
    return destination, f"https://github.com/{repo}/blob/{branch}/{destination}"
