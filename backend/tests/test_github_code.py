import uuid

from app.core.errors import AppError
from app.services.github_sync import GitHubClient

CSHARP_FILE = """using System;

namespace Payroll;

public class EmployeeService
{
    public decimal CalculateAnnualSalary(decimal monthlySalary)
    {
        return monthlySalary * 12;
    }
}
"""

UPDATED_CSHARP_FILE = """using System;

namespace Payroll;

public class EmployeeService
{
    public decimal CalculateAnnualSalary(decimal monthlySalary)
    {
        if (monthlySalary < 0)
        {
            throw new ArgumentOutOfRangeException(nameof(monthlySalary));
        }

        return monthlySalary * 12;
    }
}
"""


def _default_project(client) -> dict:
    response = client.get("/api/projects")
    assert response.status_code == 200
    return response.json()["items"][0]


def _configure_github(client) -> dict:
    project = _default_project(client)
    response = client.put(
        f"/api/projects/{project['id']}/github",
        json={
            "repo_full_name": "acme/payroll-service",
            "branch": "main",
            "root_path": "",
            "token": "test-token",
            "enabled": True,
        },
    )
    assert response.status_code == 200, response.text
    return project


def _patch_file(
    monkeypatch,
    *,
    state: dict,
    content: str = CSHARP_FILE,
    encoding: str = "utf-8",
) -> None:
    storage = dict(state)
    storage["content"] = content.encode(encoding)
    storage.setdefault("blob_sha", "a" * 40)
    storage.setdefault("commit_sha", "c" * 40)
    state.update(storage)

    def fake_file_content(self, repo, *, path, ref):
        return state["blob_sha"], state["content"]

    def fake_branch_commit(self, repo, branch):
        return state["commit_sha"]

    monkeypatch.setattr(GitHubClient, "file_content", fake_file_content)
    monkeypatch.setattr(GitHubClient, "branch_commit", fake_branch_commit)


def _patch_missing_file(monkeypatch, *, state: dict) -> None:
    state.setdefault("commit_sha", "c" * 40)

    def fake_file_content(self, repo, *, path, ref):
        raise AppError(
            "The file was not found.",
            status_code=404,
            code="github_not_found",
        )

    def fake_branch_commit(self, repo, branch):
        return state["commit_sha"]

    monkeypatch.setattr(GitHubClient, "file_content", fake_file_content)
    monkeypatch.setattr(GitHubClient, "branch_commit", fake_branch_commit)


def _patch_proposal_llm(monkeypatch, client, proposed_code: str = UPDATED_CSHARP_FILE):
    async def fake_complete_json(**_kwargs):
        return {
            "proposed_code": proposed_code,
            "explanation": "Reject negative salaries before calculating the annual amount.",
            "change_summary": [
                "Added a negative-salary guard",
                "Preserved the existing calculation",
            ],
        }

    monkeypatch.setattr(
        client.app.state.workflow.llm, "complete_json", fake_complete_json
    )


def _create_proposal(client, project: dict):
    response = client.post(
        f"/api/projects/{project['id']}/github/code/proposals",
        json={
            "repo_full_name": "acme/payroll-service",
            "branch": "main",
            "path": "src/EmployeeService.cs",
            "instruction": "Reject negative monthly salaries before calculating annual pay.",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_github_code_repositories_branches_and_file_browsing(client, monkeypatch):
    project = _configure_github(client)

    monkeypatch.setattr(
        GitHubClient,
        "list_repositories",
        lambda self: [
            {
                "full_name": "acme/payroll-service",
                "name": "payroll-service",
                "default_branch": "main",
                "private": True,
                "html_url": "https://github.com/acme/payroll-service",
            },
            {
                "full_name": "acme/other",
                "name": "other",
                "default_branch": "main",
                "private": False,
            },
        ],
    )
    monkeypatch.setattr(
        GitHubClient,
        "repository",
        lambda self, repo: {"full_name": repo, "default_branch": "main"},
    )
    monkeypatch.setattr(
        GitHubClient,
        "list_branches",
        lambda self, repo: [
            {"name": "main", "commit": {"sha": "c" * 40}, "protected": True},
            {"name": "release", "commit": {"sha": "d" * 40}, "protected": False},
        ],
    )
    monkeypatch.setattr(
        GitHubClient,
        "list_directory",
        lambda self, repo, *, path, ref: [
            {"name": "src", "path": "src", "type": "dir"},
            {"name": "EmployeeService.cs", "path": "src/EmployeeService.cs", "type": "file", "size": 120, "sha": "a" * 40},
            {"name": "README.md", "path": "README.md", "type": "file", "size": 80, "sha": "b" * 40},
            {"name": "image.png", "path": "image.png", "type": "file", "size": 900, "sha": "e" * 40},
        ],
    )
    _patch_file(monkeypatch, state={})

    repositories = client.get(
        f"/api/projects/{project['id']}/github/code/repositories"
    )
    assert repositories.status_code == 200, repositories.text
    body = repositories.json()
    assert body["configured_repo"] == "acme/payroll-service"
    assert {item["full_name"] for item in body["items"]} == {
        "acme/payroll-service",
        "acme/other",
    }

    branches = client.get(
        f"/api/projects/{project['id']}/github/code/branches",
        params={"repo": "acme/payroll-service"},
    )
    assert branches.status_code == 200, branches.text
    assert {item["name"] for item in branches.json()["items"]} == {"main", "release"}

    files = client.get(
        f"/api/projects/{project['id']}/github/code/files",
        params={"repo": "acme/payroll-service", "branch": "main"},
    )
    assert files.status_code == 200, files.text
    entries = files.json()["items"]
    assert [item["name"] for item in entries] == ["src", "EmployeeService.cs"]
    assert all(item["name"] != "image.png" for item in entries)

    file_response = client.get(
        f"/api/projects/{project['id']}/github/code/file",
        params={
            "repo": "acme/payroll-service",
            "branch": "main",
            "path": "src/EmployeeService.cs",
        },
    )
    assert file_response.status_code == 200, file_response.text
    file_body = file_response.json()
    assert file_body["language"] == "csharp"
    assert "CalculateAnnualSalary" in file_body["content"]
    assert file_body["sha"] == "a" * 40
    assert file_body["commit_sha"] == "c" * 40


def test_code_proposal_creates_diff_and_validation(client, monkeypatch):
    project = _configure_github(client)
    _patch_file(monkeypatch, state={}, encoding="utf-8")
    _patch_proposal_llm(monkeypatch, client)

    proposal = _create_proposal(client, project)
    assert proposal["status"] == "proposed"
    assert proposal["language"] == "csharp"
    assert "ArgumentOutOfRangeException" in proposal["proposed_content"]
    assert "+        if (monthlySalary < 0)" in proposal["diff"]
    assert proposal["added_lines"] >= 1
    assert proposal["removed_lines"] == 0
    assert proposal["change_summary"] == [
        "Added a negative-salary guard",
        "Preserved the existing calculation",
    ]
    assert any(
        item["name"] == "Delimiter balance" and item["status"] == "passed"
        for item in proposal["validation_results"]
    )
    assert any(
        item["name"] == ".NET build" and item["status"] == "skipped"
        for item in proposal["validation_results"]
    )

    listed = client.get(
        f"/api/projects/{project['id']}/github/code/proposals"
    )
    assert listed.status_code == 200
    assert listed.json()["total"] >= 1


def test_commit_uses_feature_branch_and_preserves_crlf(client, monkeypatch):
    project = _configure_github(client)
    state: dict = {}
    _patch_file(monkeypatch, state=state, encoding="utf-8")
    original_crlf = CSHARP_FILE.replace("\n", "\r\n").encode("utf-8")
    state["content"] = original_crlf
    _patch_proposal_llm(monkeypatch, client)

    proposal = _create_proposal(client, project)
    assert proposal["newline"] == "CRLF"

    calls: dict[str, object] = {}

    monkeypatch.setattr(GitHubClient, "branch_exists", lambda self, repo, branch: False)

    def fake_create_branch(self, repo, *, branch, sha):
        calls["branch"] = (repo, branch, sha)
        return {"ref": f"refs/heads/{branch}"}

    def fake_upload_file(self, repo, *, path, content, branch, message):
        calls["upload"] = {
            "repo": repo,
            "path": path,
            "content": content,
            "branch": branch,
            "message": message,
        }
        return {
            "path": path,
            "commit_sha": "f" * 40,
            "commit_url": f"https://github.com/{repo}/commit/{'f' * 40}",
            "blob_sha": "b" * 40,
        }

    def fake_create_pull_request(self, repo, *, title, body, head, base):
        calls["pr"] = {"repo": repo, "head": head, "base": base, "title": title}
        return {"html_url": f"https://github.com/{repo}/pull/7", "number": 7}

    monkeypatch.setattr(GitHubClient, "create_branch", fake_create_branch)
    monkeypatch.setattr(GitHubClient, "upload_file", fake_upload_file)
    monkeypatch.setattr(GitHubClient, "create_pull_request", fake_create_pull_request)

    response = client.post(
        f"/api/projects/{project['id']}/github/code/proposals/{proposal['id']}/commit",
        json={
            "commit_message": "Guard negative monthly salaries",
            "create_pull_request": True,
        },
    )
    assert response.status_code == 200, response.text
    committed = response.json()
    assert committed["status"] == "committed"
    assert committed["feature_branch"].startswith("workpilot/EmployeeService-")
    assert committed["commit_sha"] == "f" * 40
    assert committed["commit_url"].endswith("f" * 40)
    assert committed["pr_url"] == "https://github.com/acme/payroll-service/pull/7"
    assert committed["pr_number"] == 7

    branch_repo, branch_name, branch_sha = calls["branch"]
    assert branch_repo == "acme/payroll-service"
    assert branch_name == committed["feature_branch"]
    assert branch_sha == "c" * 40
    upload = calls["upload"]
    assert upload["branch"] == committed["feature_branch"]
    assert b"\r\n" in upload["content"]
    assert b"\n" not in upload["content"].replace(b"\r\n", b"")
    assert calls["pr"]["base"] == "main"
    assert calls["pr"]["head"] == committed["feature_branch"]


def test_commit_detects_conflict_when_github_file_changed(client, monkeypatch):
    project = _configure_github(client)
    state: dict = {}
    _patch_file(monkeypatch, state=state)
    _patch_proposal_llm(monkeypatch, client)

    proposal = _create_proposal(client, project)
    state["blob_sha"] = "d" * 40
    state["content"] = (CSHARP_FILE + "\n// changed elsewhere\n").encode("utf-8")

    response = client.post(
        f"/api/projects/{project['id']}/github/code/proposals/{proposal['id']}/commit",
        json={"create_pull_request": False},
    )
    assert response.status_code == 409, response.text
    assert response.json()["error"]["code"] == "github_code_conflict"

    fetched = client.get(
        f"/api/projects/{project['id']}/github/code/proposals/{proposal['id']}"
    )
    assert fetched.status_code == 200
    assert fetched.json()["status"] == "conflict"
    assert "changed on GitHub" in fetched.json()["conflict_detail"]


def test_proposal_validation_reject_and_viewer_permissions(client, monkeypatch):
    project = _configure_github(client)
    _patch_file(monkeypatch, state={})
    _patch_proposal_llm(monkeypatch, client)
    proposal = _create_proposal(client, project)

    validation = client.post(
        f"/api/projects/{project['id']}/github/code/proposals/{proposal['id']}/validate"
    )
    assert validation.status_code == 200, validation.text
    assert len(validation.json()["validation_results"]) >= 2

    rejected = client.post(
        f"/api/projects/{project['id']}/github/code/proposals/{proposal['id']}/reject",
        json={"reason": "Prefer a guard clause in the caller."},
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "rejected"
    assert rejected.json()["review_note"] == "Prefer a guard clause in the caller."

    viewer = client.get(
        f"/api/projects/{project['id']}/github/code/repositories",
        headers={"X-WorkPilot-User": "engineer@workpilot.local"},
    )
    assert viewer.status_code == 403


def test_create_new_file_proposal_commit_and_file_url(client, monkeypatch):
    project = _configure_github(client)
    _patch_missing_file(monkeypatch, state={})
    _patch_proposal_llm(
        monkeypatch,
        client,
        proposed_code="public static class QuickSort\n{\n}\n",
    )

    response = client.post(
        f"/api/projects/{project['id']}/github/code/proposals",
        json={
            "repo_full_name": "acme/payroll-service",
            "branch": "main",
            "path": "src/QuickSort.cs",
            "instruction": "Create a QuickSort helper.",
            "create_new": True,
        },
    )
    assert response.status_code == 201, response.text
    proposal = response.json()
    assert proposal["status"] == "proposed"
    assert proposal["is_new_file"] is True
    assert proposal["base_blob_sha"] == ""
    assert proposal["file_url"] == (
        "https://github.com/acme/payroll-service/blob/main/src/QuickSort.cs"
    )
    assert "+public static class QuickSort" in proposal["diff"]

    calls: dict[str, object] = {}
    monkeypatch.setattr(GitHubClient, "branch_exists", lambda self, repo, branch: False)

    def fake_create_branch(self, repo, *, branch, sha):
        calls["branch"] = (repo, branch, sha)
        return {"ref": f"refs/heads/{branch}"}

    def fake_upload_file(self, repo, *, path, content, branch, message):
        calls["upload"] = {
            "path": path,
            "content": content,
            "branch": branch,
        }
        return {
            "path": path,
            "commit_sha": "f" * 40,
            "commit_url": f"https://github.com/{repo}/commit/{'f' * 40}",
            "blob_sha": "b" * 40,
        }

    monkeypatch.setattr(GitHubClient, "create_branch", fake_create_branch)
    monkeypatch.setattr(GitHubClient, "upload_file", fake_upload_file)

    committed = client.post(
        f"/api/projects/{project['id']}/github/code/proposals/{proposal['id']}/commit",
        json={"create_pull_request": False},
    )
    assert committed.status_code == 200, committed.text
    body = committed.json()
    assert body["status"] == "committed"
    assert body["commit_sha"] == "f" * 40
    assert body["file_url"].startswith(
        "https://github.com/acme/payroll-service/blob/workpilot/QuickSort-"
    )
    assert body["file_url"].endswith("/src/QuickSort.cs")
    assert calls["upload"]["path"] == "src/QuickSort.cs"
    assert b"QuickSort" in calls["upload"]["content"]


def test_text_file_can_be_read_and_updated(client, monkeypatch):
    project = _configure_github(client)
    _patch_file(monkeypatch, state={}, content="old palindrome code\n")
    _patch_proposal_llm(monkeypatch, client, proposed_code="new quicksort code\n")

    response = client.post(
        f"/api/projects/{project['id']}/github/code/proposals",
        json={
            "repo_full_name": "acme/payroll-service",
            "branch": "main",
            "path": "Test.txt",
            "instruction": "Replace palindrome code with QuickSort code.",
        },
    )
    assert response.status_code == 201, response.text
    proposal = response.json()
    assert proposal["language"] == "text"
    assert proposal["file_url"] == (
        "https://github.com/acme/payroll-service/blob/main/Test.txt"
    )
    assert "+new quicksort code" in proposal["diff"]


def test_create_new_file_rejects_existing_path(client, monkeypatch):
    project = _configure_github(client)
    _patch_file(monkeypatch, state={})
    _patch_proposal_llm(monkeypatch, client)

    response = client.post(
        f"/api/projects/{project['id']}/github/code/proposals",
        json={
            "repo_full_name": "acme/payroll-service",
            "branch": "main",
            "path": "src/EmployeeService.cs",
            "instruction": "Create a duplicate file.",
            "create_new": True,
        },
    )
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "validation_error"
    assert "already exists" in response.json()["error"]["message"]


def test_chat_routes_github_file_update_to_proposal_tool(client, monkeypatch):
    project = _configure_github(client)
    _patch_file(monkeypatch, state={})
    _patch_proposal_llm(monkeypatch, client)

    response = client.post(
        "/api/chat",
        json={
            "message": (
                "Replace palindrome code with QuickSort code in "
                "src/EmployeeService.cs."
            ),
            "workspace": f"test-github-chat-{uuid.uuid4()}",
            "project_id": project["id"],
        },
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["task_mode"] == "code_assistant"
    assert data["tool_executions"][0]["tool"] == "propose_github_file_update"
    assert data["tool_executions"][0]["status"] == "success"
    proposal = data["message"]["metadata"]["github_proposal"]
    assert proposal["status"] == "proposed"
    assert proposal["file_path"] == "src/EmployeeService.cs"
    assert proposal["is_new_file"] is False
    assert "+        if (monthlySalary < 0)" in proposal["diff"]
    assert "Nothing has been committed" in data["message"]["content"]
