import json
import uuid

import httpx
import pytest

from app.core.errors import AppError
from app.services.github_sync import GitHubClient, sanitize_github_token


MEMBER_HEADERS = {"X-WorkPilot-User": "engineer@workpilot.local"}


def _create_project(client) -> dict:
    response = client.post(
        "/api/projects",
        json={"name": f"GitHub Settings {uuid.uuid4().hex[:8]}"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _patch_success(monkeypatch, *, permissions=None, default_branch="main"):
    calls: list[tuple[str, str]] = []

    def fake_repository(self, repo):
        calls.append(("repository", repo))
        return {
            "full_name": repo,
            "name": repo.split("/", 1)[1],
            "default_branch": default_branch,
            "private": True,
            "permissions": permissions if permissions is not None else {"pull": True, "push": True},
            "owner": {"login": repo.split("/", 1)[0]},
        }

    def fake_branch_commit(self, repo, branch):
        calls.append(("branch", branch))
        return "a" * 40

    def fake_list_directory(self, repo, *, path, ref):
        calls.append(("folder", path))
        return [{"name": "README.md", "path": f"{path}/README.md", "type": "file"}]

    def fake_create_blob(self, repo, *, content):
        calls.append(("create-blob", content))
        return {"sha": "b" * 40}

    monkeypatch.setattr(GitHubClient, "repository", fake_repository)
    monkeypatch.setattr(GitHubClient, "branch_commit", fake_branch_commit)
    monkeypatch.setattr(GitHubClient, "list_directory", fake_list_directory)
    monkeypatch.setattr(GitHubClient, "create_blob", fake_create_blob)
    return calls


def test_github_configuration_is_admin_only_and_hides_token(client, settings):
    project = _create_project(client)
    project_id = project["id"]
    secret = f"ghp_{uuid.uuid4().hex}"

    for method, path, payload in [
        ("get", f"/api/projects/{project_id}/github", None),
        (
            "put",
            f"/api/projects/{project_id}/github",
            {
                "repo_full_name": "acme/private-repo",
                "branch": "main",
                "token": secret,
                "enabled": True,
            },
        ),
        ("post", f"/api/projects/{project_id}/github/validate", {}),
        ("delete", f"/api/projects/{project_id}/github", None),
    ]:
        if payload is None:
            response = getattr(client, method)(
                path, headers=MEMBER_HEADERS
            )
        else:
            response = getattr(client, method)(
                path, json=payload, headers=MEMBER_HEADERS
            )
        assert response.status_code == 403, response.text

    configured = client.put(
        f"/api/projects/{project_id}/github",
        json={
            "repo_full_name": "acme/private-repo",
            "branch": "develop",
            "root_path": "docs",
            "token": secret,
            "enabled": True,
        },
    )
    assert configured.status_code == 200, configured.text
    body = configured.json()
    assert body["connected"] is True
    assert body["token_configured"] is True
    assert body["validated"] is False
    assert body["validation_status"] == "unverified"
    assert body["account"] == "acme"
    assert secret not in configured.text

    fetched = client.get(f"/api/projects/{project_id}/github")
    assert fetched.status_code == 200
    assert secret not in fetched.text
    assert fetched.json()["validation_status"] == "unverified"

    activity = client.get(f"/api/projects/{project_id}/activity")
    assert activity.status_code == 200
    assert secret not in activity.text

    from app.models.db import get_session_factory
    from app.services.github_sync import get_integration
    from app.services.secret_store import decrypt_secret

    session_factory = get_session_factory()
    with session_factory() as db:
        integration = get_integration(db, project_id)
        assert integration is not None
        assert integration.token_encrypted != secret
        assert decrypt_secret(integration.token_encrypted, settings) == secret


def test_update_without_token_keeps_encrypted_credential(client, settings):
    project = _create_project(client)
    project_id = project["id"]
    secret = f"github_pat_{uuid.uuid4().hex}"

    configured = client.put(
        f"/api/projects/{project_id}/github",
        json={
            "repo_full_name": "acme/payroll-service",
            "branch": "main",
            "token": secret,
            "enabled": True,
        },
    )
    assert configured.status_code == 200, configured.text

    updated = client.put(
        f"/api/projects/{project_id}/github",
        json={
            "repo_full_name": "acme/payroll-service",
            "branch": "release",
            "root_path": "src",
            "enabled": False,
        },
    )
    assert updated.status_code == 200, updated.text
    body = updated.json()
    assert body["branch"] == "release"
    assert body["enabled"] is False
    assert body["token_configured"] is True
    assert body["validation_status"] == "unverified"

    from app.models.db import get_session_factory
    from app.services.github_sync import get_integration
    from app.services.secret_store import decrypt_secret

    session_factory = get_session_factory()
    with session_factory() as db:
        integration = get_integration(db, project_id)
        assert integration is not None
        assert decrypt_secret(integration.token_encrypted, settings) == secret


def test_connect_validates_repository_branch_and_permissions(client, monkeypatch):
    project = _create_project(client)
    project_id = project["id"]
    calls = _patch_success(monkeypatch)

    response = client.put(
        f"/api/projects/{project_id}/github",
        json={
            "repo_full_name": "acme/payroll-service",
            "branch": "main",
            "root_path": "src",
            "token": "test-token",
            "enabled": True,
            "validate": True,
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["connected"] is True
    assert body["validated"] is True
    assert body["validation_status"] == "validated"
    assert body["last_validated_at"] is not None
    assert body["last_validation_error"] is None
    assert body["account"] == "acme"
    assert body["permissions"] == {"pull": True, "push": True}
    assert ("branch", "main") in calls
    assert ("create-blob", "") in calls
    assert ("folder", "src") in calls
    assert "test-token" not in response.text

    code_connection = client.get(
        f"/api/projects/{project_id}/github/code/connection"
    )
    assert code_connection.status_code == 200
    connection = code_connection.json()
    assert connection["validated"] is True
    assert connection["validation_status"] == "validated"
    assert connection["account"] == "acme"


def test_connect_requires_real_contents_write_permission(client, monkeypatch):
    project = _create_project(client)
    project_id = project["id"]

    def fake_repository(self, repo):
        return {
            "full_name": repo,
            "default_branch": "main",
            "size": 128,
            "permissions": {"pull": True, "push": True},
            "owner": {"login": "acme"},
        }

    def fake_branch_commit(self, repo, branch):
        return "a" * 40

    def deny_write(self, repo, *, content):
        raise AppError(
            "GitHub denied access.",
            status_code=502,
            code="github_auth_failed",
            details={"required": "contents=write"},
        )

    monkeypatch.setattr(GitHubClient, "repository", fake_repository)
    monkeypatch.setattr(GitHubClient, "branch_commit", fake_branch_commit)
    monkeypatch.setattr(GitHubClient, "create_blob", deny_write)

    response = client.put(
        f"/api/projects/{project_id}/github",
        json={
            "repo_full_name": "acme/payroll-service",
            "branch": "main",
            "token": "read-only-token",
            "enabled": True,
            "validate": True,
        },
    )
    assert response.status_code == 400, response.text
    body = response.json()
    assert body["error"]["code"] == "github_write_permission_denied"
    assert "contents" in body["error"]["message"].lower()
    assert "read and write" in body["error"]["message"].lower()
    assert "read-only-token" not in response.text

    fetched = client.get(f"/api/projects/{project_id}/github")
    assert fetched.json()["connected"] is False
    assert fetched.json()["token_configured"] is False


def test_connect_allows_empty_repository_with_write_access(client, monkeypatch):
    project = _create_project(client)
    project_id = project["id"]

    def fake_repository(self, repo):
        return {
            "full_name": repo,
            "default_branch": "main",
            "size": 0,
            "permissions": {"pull": True, "push": True},
            "owner": {"login": "acme"},
        }

    def empty_repo(self, repo, branch):
        raise AppError(
            "Git Repository is empty.",
            status_code=502,
            code="github_not_found",
        )

    def fake_create_blob(self, repo, *, content):
        return {"sha": "c" * 40}

    monkeypatch.setattr(GitHubClient, "repository", fake_repository)
    monkeypatch.setattr(GitHubClient, "branch_commit", empty_repo)
    monkeypatch.setattr(GitHubClient, "create_blob", fake_create_blob)

    response = client.put(
        f"/api/projects/{project_id}/github",
        json={
            "repo_full_name": "acme/empty-service",
            "branch": "main",
            "token": "write-token",
            "enabled": True,
            "validate": True,
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["validated"] is True

    validation = client.post(f"/api/projects/{project_id}/github/validate", json={})
    assert validation.status_code == 200, validation.text
    result = validation.json()
    assert result["valid"] is True
    assert "first GitHub upload will create" in result["message"]
    checks = {check["name"]: check["status"] for check in result["checks"]}
    assert checks["Base branch"] == "warning"
    assert checks["Contents write"] == "passed"


def test_validation_endpoint_records_status_for_stored_connection(client, monkeypatch):
    project = _create_project(client)
    project_id = project["id"]

    configured = client.put(
        f"/api/projects/{project_id}/github",
        json={
            "repo_full_name": "acme/payroll-service",
            "branch": "main",
            "root_path": "",
            "token": "test-token",
            "enabled": True,
        },
    )
    assert configured.status_code == 200, configured.text
    assert configured.json()["validation_status"] == "unverified"

    _patch_success(monkeypatch)
    validation = client.post(
        f"/api/projects/{project_id}/github/validate",
        json={},
    )
    assert validation.status_code == 200, validation.text
    body = validation.json()
    assert body["valid"] is True
    assert body["status"] == "validated"
    assert body["account"] == "acme"
    assert body["last_validated_at"] is not None

    fetched = client.get(f"/api/projects/{project_id}/github")
    assert fetched.json()["validation_status"] == "validated"
    assert fetched.json()["validated"] is True


def test_invalid_token_is_rejected_without_saving_or_claiming_connection(client, monkeypatch):
    project = _create_project(client)
    project_id = project["id"]
    secret = f"ghp_invalid_{uuid.uuid4().hex}"

    def fail_repository(self, repo):
        raise AppError(
            "GitHub rejected the access token.",
            status_code=502,
            code="github_auth_failed",
        )

    monkeypatch.setattr(GitHubClient, "repository", fail_repository)

    response = client.put(
        f"/api/projects/{project_id}/github",
        json={
            "repo_full_name": "acme/payroll-service",
            "branch": "main",
            "token": secret,
            "enabled": True,
            "validate": True,
        },
    )
    assert response.status_code == 400, response.text
    assert "token" in response.json()["error"]["message"].lower()
    assert secret not in response.text

    fetched = client.get(f"/api/projects/{project_id}/github")
    assert fetched.status_code == 200
    assert fetched.json()["connected"] is False
    assert fetched.json()["token_configured"] is False

    test = client.post(
        f"/api/projects/{project_id}/github/validate",
        json={
            "repo_full_name": "acme/payroll-service",
            "branch": "main",
            "token": secret,
        },
    )
    assert test.status_code == 200, test.text
    body = test.json()
    assert body["valid"] is False
    assert body["status"] == "failed"
    assert body["error_code"] == "github_auth_failed"
    assert body["checks"][-1]["status"] == "failed"
    assert secret not in test.text


def test_read_only_token_and_missing_branch_have_clear_errors(client, monkeypatch):
    project = _create_project(client)
    project_id = project["id"]

    _patch_success(monkeypatch, permissions={"pull": True, "push": False})
    read_only = client.post(
        f"/api/projects/{project_id}/github/validate",
        json={
            "repo_full_name": "acme/payroll-service",
            "branch": "main",
            "token": "test-token",
        },
    )
    assert read_only.status_code == 200, read_only.text
    body = read_only.json()
    assert body["valid"] is False
    assert body["error_code"] == "github_permission_denied"
    assert "cannot write" in body["message"].lower()

    def fake_repository(self, repo):
        return {
            "full_name": repo,
            "default_branch": "main",
            "permissions": {"pull": True, "push": True},
            "owner": {"login": "acme"},
        }

    def missing_branch(self, repo, branch):
        raise AppError(
            "The GitHub repository, branch or path could not be found.",
            status_code=404,
            code="github_not_found",
        )

    monkeypatch.setattr(GitHubClient, "repository", fake_repository)
    monkeypatch.setattr(GitHubClient, "branch_commit", missing_branch)
    missing = client.post(
        f"/api/projects/{project_id}/github/validate",
        json={
            "repo_full_name": "acme/payroll-service",
            "branch": "release-missing",
            "token": "test-token",
        },
    )
    assert missing.status_code == 200, missing.text
    body = missing.json()
    assert body["valid"] is False
    assert body["error_code"] == "github_not_found"
    assert "release-missing" in body["message"]


def test_environment_connection_bootstraps_unvalidated_default_project(client, settings):
    project = _create_project(client)
    from app.core.config import Settings
    from app.models.db import get_session_factory
    from app.services.github_sync import (
        bootstrap_environment_integration,
        get_integration,
    )
    from app.services.secret_store import decrypt_secret

    env_settings = Settings(
        database_url=settings.database_url,
        default_project_slug=project["slug"],
        github_token="env-github-token",
        github_owner="acme",
        github_repo="bootstrap-repo",
        github_branch="main",
        github_root_path="docs",
    )
    bootstrap_environment_integration(env_settings)
    bootstrap_environment_integration(env_settings)

    response = client.get(f"/api/projects/{project['id']}/github")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["connected"] is True
    assert body["token_configured"] is True
    assert body["validated"] is False
    assert body["validation_status"] == "unverified"
    assert body["repo_full_name"] == "acme/bootstrap-repo"
    assert body["account"] == "acme"
    assert body["branch"] == "main"
    assert body["root_path"] == "docs"
    assert "env-github-token" not in response.text

    session_factory = get_session_factory()
    with session_factory() as db:
        integration = get_integration(db, project["id"])
        assert integration is not None
        assert decrypt_secret(integration.token_encrypted, env_settings) == "env-github-token"
        assert integration.last_validation_status == "unverified"


def test_environment_connection_refreshes_stale_token_but_not_admin_token(client, settings):
    project = _create_project(client)
    from app.core.config import Settings
    from app.models.db import get_session_factory
    from app.services.github_sync import (
        bootstrap_environment_integration,
        get_integration,
    )
    from app.services.secret_store import decrypt_secret

    older = Settings(
        database_url=settings.database_url,
        default_project_slug=project["slug"],
        github_token="stale-environment-token",
        github_owner="acme",
        github_repo="bootstrap-repo",
        github_branch="main",
    )
    bootstrap_environment_integration(older)
    with get_session_factory()() as db:
        integration = get_integration(db, project["id"])
        assert integration is not None
        assert decrypt_secret(integration.token_encrypted, older) == "stale-environment-token"

    newer = Settings(
        database_url=settings.database_url,
        default_project_slug=project["slug"],
        github_token='  "Bearer refreshed-environment-token"  ',
        github_owner="acme",
        github_repo="bootstrap-repo",
        github_branch="main",
    )
    bootstrap_environment_integration(newer)
    with get_session_factory()() as db:
        integration = get_integration(db, project["id"])
        assert integration is not None
        assert decrypt_secret(integration.token_encrypted, newer) == "refreshed-environment-token"
        assert integration.last_validation_status == "unverified"

    saved = client.put(
        f"/api/projects/{project['id']}/github",
        json={
            "repo_full_name": "acme/admin-repo",
            "branch": "main",
            "token": "admin-managed-token",
            "enabled": True,
        },
    )
    assert saved.status_code == 200, saved.text

    third = Settings(
        database_url=settings.database_url,
        default_project_slug=project["slug"],
        github_token="environment-token-must-not-override-admin",
        github_owner="acme",
        github_repo="bootstrap-repo",
        github_branch="main",
    )
    bootstrap_environment_integration(third)
    with get_session_factory()() as db:
        integration = get_integration(db, project["id"])
        assert integration is not None
        assert decrypt_secret(integration.token_encrypted, third) == "admin-managed-token"
        assert integration.repo_full_name == "acme/admin-repo"


def test_token_normalization_strips_whitespace_quotes_and_bearer_prefix(client, settings):
    assert sanitize_github_token('  "Bearer ghp_example" \n') == "ghp_example"
    assert sanitize_github_token("\ufeff'github_pat_example'\r\n") == "github_pat_example"
    assert sanitize_github_token("   ") == ""

    project = _create_project(client)
    secret = f"github_pat_{uuid.uuid4().hex}"
    response = client.put(
        f"/api/projects/{project['id']}/github",
        json={
            "repo_full_name": "acme/payroll-service",
            "branch": "main",
            "token": f'  "Bearer {secret}"  ',
            "enabled": True,
        },
    )
    assert response.status_code == 200, response.text
    assert secret not in response.text

    from app.models.db import get_session_factory
    from app.services.github_sync import get_integration
    from app.services.secret_store import decrypt_secret

    with get_session_factory()() as db:
        integration = get_integration(db, project["id"])
        assert integration is not None
        assert decrypt_secret(integration.token_encrypted, settings) == secret


def test_missing_token_is_rejected_for_save_and_validation(client):
    project = _create_project(client)
    saved = client.put(
        f"/api/projects/{project['id']}/github",
        json={
            "repo_full_name": "acme/payroll-service",
            "branch": "main",
            "enabled": True,
        },
    )
    assert saved.status_code == 422, saved.text
    assert "token" in saved.json()["error"]["message"].lower()

    validated = client.post(
        f"/api/projects/{project['id']}/github/validate",
        json={"repo_full_name": "acme/payroll-service", "branch": "main"},
    )
    assert validated.status_code == 422, validated.text
    assert "token" in validated.json()["error"]["message"].lower()


def test_github_client_uses_bearer_header_and_maps_401(settings, monkeypatch):
    client = GitHubClient(token='  "Bearer ghp_invalid_token" \n', settings=settings)
    seen: dict[str, str | None] = {}

    def fake_request(method, path, *, params=None, json=None):
        seen["authorization"] = client._client.headers.get("Authorization")
        return httpx.Response(401, json={"message": "Bad credentials"})

    monkeypatch.setattr(client._client, "request", fake_request)
    try:
        with pytest.raises(AppError) as error:
            client.repository("acme/payroll-service")
    finally:
        client.close()

    assert error.value.code == "github_auth_failed"
    assert "invalid, expired or revoked" in error.value.message
    assert seen["authorization"] == "Bearer ghp_invalid_token"


def test_github_client_maps_403_to_permission_error(settings, monkeypatch):
    client = GitHubClient(token="ghp_read_only_token", settings=settings)

    def fake_request(method, path, *, params=None, json=None):
        return httpx.Response(
            403,
            json={"message": "Resource not accessible by personal access token"},
            headers={"x-accepted-github-permissions": "contents=write"},
        )

    monkeypatch.setattr(client._client, "request", fake_request)
    try:
        with pytest.raises(AppError) as error:
            client.repository("acme/payroll-service")
    finally:
        client.close()

    assert error.value.code == "github_permission_denied"
    assert "contents" in error.value.message.lower()
    assert "contents=write" in error.value.message


def test_upload_is_not_reported_successful_without_commit_confirmation(settings, monkeypatch):
    client = GitHubClient(token="ghp_valid_token", settings=settings)

    def missing(*_args, **_kwargs):
        raise AppError(
            "The file was not found.",
            status_code=404,
            code="github_not_found",
        )

    def no_commit_confirmation(*_args, **_kwargs):
        return {"content": {"sha": "b" * 40, "path": "Test.txt"}}

    monkeypatch.setattr(client, "_get", missing)
    monkeypatch.setattr(client, "_put", no_commit_confirmation)
    try:
        with pytest.raises(AppError) as error:
            client.upload_file(
                "acme/payroll-service",
                path="Test.txt",
                content=b"hello",
                branch="main",
                message="Update Test.txt",
            )
    finally:
        client.close()

    assert "did not return a commit SHA" in error.value.message


def test_github_config_json_never_contains_token_field(client):
    project = _create_project(client)
    response = client.put(
        f"/api/projects/{project['id']}/github",
        json={
            "repo_full_name": "acme/payroll-service",
            "branch": "main",
            "token": "test-token",
            "enabled": True,
        },
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert "token" not in payload
    assert "token_encrypted" not in payload
    assert json.dumps(payload).find("test-token") == -1
