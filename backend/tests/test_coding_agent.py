import json
from pathlib import Path

from app.services.github_sync import GitHubClient

PY_FILE = """def add(a, b):
    return a + b
"""

UPDATED_PY_FILE = """def add(a, b):
    if a is None or b is None:
        raise ValueError("add requires two numbers")
    return a + b
"""

FILES = {
    "src/calc.py": PY_FILE,
    "README.md": "# Demo\n",
    "assets/logo.png": "not-supported",
}


def _patch_import(monkeypatch, files: dict[str, str] | None = None) -> dict[str, bytes]:
    files = files if files is not None else FILES
    blobs: dict[str, bytes] = {}
    entries = []
    for index, (path, content) in enumerate(files.items()):
        sha = f"{index + 1:040d}"
        data = content.encode("utf-8")
        blobs[sha] = data
        entries.append(
            {"path": path, "type": "blob", "sha": sha, "size": len(data)}
        )
    entries.extend(
        [
            {"path": ".git", "type": "commit", "sha": "0" * 40, "size": 0},
            {"path": "assets/logo.png", "type": "blob", "sha": "9" * 40, "size": 4},
        ]
    )
    blobs["9" * 40] = b"\x89PNG"

    monkeypatch.setattr(GitHubClient, "branch_commit", lambda self, repo, branch: "c" * 40)
    monkeypatch.setattr(
        GitHubClient, "tree", lambda self, repo, commit_sha: {"tree": entries}
    )
    monkeypatch.setattr(GitHubClient, "blob", lambda self, repo, sha: blobs[sha])
    return blobs


def _connect(client) -> None:
    response = client.put(
        "/api/coding-agent/connection",
        json={"token": "ghp_test_token", "repo_full_name": "acme/demo", "branch": "main"},
    )
    assert response.status_code == 200, response.text


def _import_workspace(client, monkeypatch, repo: str = "acme/demo") -> dict:
    _connect(client)
    _patch_import(monkeypatch)
    response = client.post(
        "/api/coding-agent/import",
        json={"repo_full_name": repo, "branch": "main"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_coding_agent_connection_requires_token_and_stores_it_encrypted(client, settings):
    connection_file = Path(settings.coding_agent_dir) / "connection.json"
    connection_file.unlink(missing_ok=True)

    info = client.get("/api/coding-agent/connection")
    assert info.status_code == 200, info.text
    assert info.json()["token_configured"] is False
    assert info.json()["source"] == "none"

    missing = client.post(
        "/api/coding-agent/import",
        json={"repo_full_name": "acme/demo", "branch": "main"},
    )
    assert missing.status_code == 409, missing.text
    assert missing.json()["error"]["code"] == "github_token_missing"

    saved = client.put(
        "/api/coding-agent/connection",
        json={
            "token": "  Bearer ghp_test_secret_token_123  ",
            "repo_full_name": "acme/demo",
            "branch": "main",
        },
    )
    assert saved.status_code == 200, saved.text
    body = saved.json()
    assert body["token_configured"] is True
    assert body["source"] == "stored"
    assert body["repo_full_name"] == "acme/demo"
    assert "token" not in body
    assert "ghp_test_secret_token_123" not in saved.text
    stored = connection_file.read_text(encoding="utf-8")
    assert "ghp_test_secret_token_123" not in stored
    assert json.loads(stored)["token_encrypted"]


def test_coding_agent_import_lists_and_reads_files(client, monkeypatch):
    body = _import_workspace(client, monkeypatch)
    workspace = body["workspace"]
    workspace_id = workspace["id"]
    assert workspace["repo_full_name"] == "acme/demo"
    assert workspace["branch"] == "main"
    assert workspace["file_count"] == 2
    assert workspace["changed_count"] == 0
    assert "Imported 2 file(s)" in body["message"]

    listing = client.get(f"/api/coding-agent/workspaces/{workspace_id}/files")
    assert listing.status_code == 200, listing.text
    paths = [item["path"] for item in listing.json()["items"]]
    assert paths == ["README.md", "src/calc.py"]

    searched = client.get(
        f"/api/coding-agent/workspaces/{workspace_id}/files", params={"search": "calculator"}
    )
    assert searched.json()["total"] == 0
    searched = client.get(
        f"/api/coding-agent/workspaces/{workspace_id}/files", params={"search": "calc"}
    )
    assert [item["path"] for item in searched.json()["items"]] == ["src/calc.py"]

    file_response = client.get(
        f"/api/coding-agent/workspaces/{workspace_id}/file", params={"path": "src/calc.py"}
    )
    assert file_response.status_code == 200, file_response.text
    file_body = file_response.json()
    assert file_body["content"] == PY_FILE
    assert file_body["language"] == "python"
    assert file_body["changed"] is False

    unsupported = client.get(
        f"/api/coding-agent/workspaces/{workspace_id}/file",
        params={"path": "assets/logo.png"},
    )
    assert unsupported.status_code == 422, unsupported.text

    traversal = client.get(
        f"/api/coding-agent/workspaces/{workspace_id}/file",
        params={"path": "src/../../outside.py"},
    )
    assert traversal.status_code == 422, traversal.text

    listed = client.get("/api/coding-agent/workspaces")
    assert listed.status_code == 200
    assert any(item["id"] == workspace_id for item in listed.json()["items"])

    fetched = client.get(f"/api/coding-agent/workspaces/{workspace_id}")
    assert fetched.status_code == 200
    assert fetched.json()["id"] == workspace_id


def test_coding_agent_edit_requires_approval_and_reject_leaves_file_unchanged(
    client, monkeypatch
):
    workspace_id = _import_workspace(client, monkeypatch)["workspace"]["id"]

    proposed = client.post(
        f"/api/coding-agent/workspaces/{workspace_id}/edits",
        json={
            "path": "src/calc.py",
            "proposed_content": UPDATED_PY_FILE,
            "instruction": "Add a guard for missing values",
            "explanation": "Manual guard",
        },
    )
    assert proposed.status_code == 200, proposed.text
    proposal_body = proposed.json()
    approval_id = proposal_body["approval_id"]
    assert approval_id
    edit = proposal_body["edit"]
    assert edit["status"] == "proposed"
    assert edit["source"] == "manual"
    assert edit["added_lines"] == 2
    assert any(
        check["name"] == "Python syntax" and check["status"] == "passed"
        for check in edit["validation_results"]
    )

    before = client.get(
        f"/api/coding-agent/workspaces/{workspace_id}/file", params={"path": "src/calc.py"}
    )
    assert before.json()["content"] == PY_FILE
    assert before.json()["changed"] is False
    pending = client.get("/api/coding-agent/pending", params={"workspace_id": workspace_id})
    assert [item["id"] for item in pending.json()["items"]] == [approval_id]

    approved = client.post("/api/coding-agent/approve", json={"approval_id": approval_id})
    assert approved.status_code == 200, approved.text
    approved_body = approved.json()
    assert approved_body["edit"]["status"] == "applied"
    assert approved_body["file"]["content"] == UPDATED_PY_FILE
    assert approved_body["file"]["changed"] is True
    assert approved_body["workspace"]["changed_count"] == 1

    again = client.post("/api/coding-agent/approve", json={"approval_id": approval_id})
    assert again.status_code == 404

    second = client.post(
        f"/api/coding-agent/workspaces/{workspace_id}/edits",
        json={
            "path": "src/calc.py",
            "proposed_content": "def add(a, b):\n    return a + b + 0\n",
            "instruction": "No-op style edit",
        },
    )
    assert second.status_code == 200, second.text
    second_id = second.json()["approval_id"]
    rejected = client.post(
        "/api/coding-agent/reject",
        json={"approval_id": second_id, "reason": "Not needed"},
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["edit"]["status"] == "rejected"
    after_reject = client.get(
        f"/api/coding-agent/workspaces/{workspace_id}/file", params={"path": "src/calc.py"}
    )
    assert after_reject.json()["content"] == UPDATED_PY_FILE

    identical = client.post(
        f"/api/coding-agent/workspaces/{workspace_id}/edits",
        json={"path": "src/calc.py", "proposed_content": UPDATED_PY_FILE},
    )
    assert identical.status_code == 422, identical.text

    history = client.get("/api/coding-agent/history")
    assert history.status_code == 200
    operations = [item["operation"] for item in history.json()["items"]]
    assert "edit.proposed" in operations
    assert "edit.applied" in operations
    assert "edit.rejected" in operations


def test_coding_agent_ai_edit_requires_live_llm_and_accepts_provider_output(
    client, monkeypatch
):
    workspace_id = _import_workspace(client, monkeypatch)["workspace"]["id"]

    unavailable = client.post(
        f"/api/coding-agent/workspaces/{workspace_id}/edits",
        json={"path": "src/calc.py", "instruction": "Validate the inputs"},
    )
    assert unavailable.status_code == 409, unavailable.text
    assert unavailable.json()["error"]["code"] == "code_edit_requires_live_llm"

    async def fake_complete_json(**_kwargs):
        return {
            "proposed_code": f"```python\n{UPDATED_PY_FILE}```",
            "explanation": "Raise a ValueError when inputs are missing.",
            "change_summary": ["Added input validation"],
        }

    monkeypatch.setattr(client.app.state.workflow.llm, "complete_json", fake_complete_json)
    response = client.post(
        f"/api/coding-agent/workspaces/{workspace_id}/edits",
        json={"path": "src/calc.py", "instruction": "Validate the inputs"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["edit"]["source"] == "ai"
    assert body["edit"]["status"] == "proposed"
    assert body["edit"]["proposed_content"] == UPDATED_PY_FILE
    assert body["edit"]["explanation"] == "Raise a ValueError when inputs are missing."


def test_coding_agent_export_preview_requires_approval_and_tracks_conflicts(
    client, monkeypatch
):
    workspace_id = _import_workspace(client, monkeypatch)["workspace"]["id"]
    state: dict = {"branches": set(), "uploads": [], "prs": []}

    def fake_branch_commit(self, repo, branch):
        return "d" * 40

    def fake_branch_exists(self, repo, branch):
        return branch in state["branches"]

    def fake_create_branch(self, repo, *, branch, sha):
        state["branches"].add(branch)
        return {"object": {"sha": sha}}

    def fake_upload_file(self, repo, *, path, content, branch, message):
        state["uploads"].append(
            {"repo": repo, "path": path, "content": content, "branch": branch, "message": message}
        )
        return {
            "commit_sha": "e" * 40,
            "commit_url": f"https://github.com/{repo}/commit/{'e' * 40}",
            "blob_sha": "f" * 40,
        }

    def fake_create_pull_request(self, repo, *, title, body, head, base):
        state["prs"].append({"repo": repo, "title": title, "head": head, "base": base})
        return {"html_url": f"https://github.com/{repo}/pull/7", "number": 7}

    monkeypatch.setattr(GitHubClient, "branch_commit", fake_branch_commit)
    monkeypatch.setattr(GitHubClient, "branch_exists", fake_branch_exists)
    monkeypatch.setattr(GitHubClient, "create_branch", fake_create_branch)
    monkeypatch.setattr(GitHubClient, "upload_file", fake_upload_file)
    monkeypatch.setattr(GitHubClient, "create_pull_request", fake_create_pull_request)

    empty_preview = client.post(
        f"/api/coding-agent/workspaces/{workspace_id}/export/preview",
        json={"commit_message": "Nothing to export"},
    )
    assert empty_preview.status_code == 200, empty_preview.text
    assert empty_preview.json()["approval_id"] is None
    assert empty_preview.json()["export_preview"]["changes"] == []
    assert state["uploads"] == []

    edit = client.post(
        f"/api/coding-agent/workspaces/{workspace_id}/edits",
        json={"path": "src/calc.py", "proposed_content": UPDATED_PY_FILE},
    )
    assert edit.status_code == 200, edit.text
    applied = client.post(
        "/api/coding-agent/approve", json={"approval_id": edit.json()["approval_id"]}
    )
    assert applied.status_code == 200, applied.text

    same_branch = client.post(
        f"/api/coding-agent/workspaces/{workspace_id}/export/preview",
        json={"branch": "main"},
    )
    assert same_branch.status_code == 422, same_branch.text

    preview = client.post(
        f"/api/coding-agent/workspaces/{workspace_id}/export/preview",
        json={
            "commit_message": "Validate add() inputs",
            "branch": "workpilot/coding-demo",
            "create_pull_request": True,
        },
    )
    assert preview.status_code == 200, preview.text
    preview_body = preview.json()
    approval_id = preview_body["approval_id"]
    assert approval_id
    preview_info = preview_body["export_preview"]
    assert preview_info["approval_id"] == approval_id
    assert preview_info["feature_branch"] == "workpilot/coding-demo"
    assert preview_info["base_branch"] == "main"
    assert len(preview_info["changes"]) == 1
    assert preview_info["changes"][0]["path"] == "src/calc.py"
    assert preview_info["changes"][0]["status"] == "modified"
    assert "raise ValueError" in preview_info["changes"][0]["diff"]
    assert state["uploads"] == []

    exported = client.post("/api/coding-agent/approve", json={"approval_id": approval_id})
    assert exported.status_code == 200, exported.text
    result = exported.json()["export_result"]
    assert result["feature_branch"] == "workpilot/coding-demo"
    assert result["files"] == ["src/calc.py"]
    assert result["pr_url"] == "https://github.com/acme/demo/pull/7"
    assert result["pr_number"] == 7
    assert result["commit_sha"] == "e" * 40
    assert state["branches"] == {"workpilot/coding-demo"}
    assert len(state["uploads"]) == 1
    assert state["uploads"][0]["branch"] == "workpilot/coding-demo"
    assert state["uploads"][0]["content"] == UPDATED_PY_FILE.encode("utf-8")
    assert state["prs"][0]["head"] == "workpilot/coding-demo"
    assert state["prs"][0]["base"] == "main"
    assert exported.json()["workspace"]["changed_count"] == 0

    first_edit = client.post(
        f"/api/coding-agent/workspaces/{workspace_id}/edits",
        json={
            "path": "src/calc.py",
            "proposed_content": UPDATED_PY_FILE + "\n# first comment\n",
        },
    )
    assert first_edit.status_code == 200, first_edit.text
    first_approved = client.post(
        "/api/coding-agent/approve",
        json={"approval_id": first_edit.json()["approval_id"]},
    )
    assert first_approved.status_code == 200, first_approved.text
    stale_preview = client.post(
        f"/api/coding-agent/workspaces/{workspace_id}/export/preview",
        json={"commit_message": "Stale export", "branch": "workpilot/coding-demo"},
    )
    assert stale_preview.status_code == 200, stale_preview.text
    stale_id = stale_preview.json()["approval_id"]
    assert stale_id
    second_edit = client.post(
        f"/api/coding-agent/workspaces/{workspace_id}/edits",
        json={
            "path": "src/calc.py",
            "proposed_content": UPDATED_PY_FILE + "\n# second comment\n",
        },
    )
    assert second_edit.status_code == 200, second_edit.text
    applied_edit = client.post(
        "/api/coding-agent/approve",
        json={"approval_id": second_edit.json()["approval_id"]},
    )
    assert applied_edit.status_code == 200, applied_edit.text
    uploads_before = len(state["uploads"])
    conflict = client.post("/api/coding-agent/approve", json={"approval_id": stale_id})
    assert conflict.status_code == 409, conflict.text
    assert conflict.json()["error"]["code"] == "coding_export_conflict"
    assert len(state["uploads"]) == uploads_before

    history = client.get("/api/coding-agent/history")
    operations = [item["operation"] for item in history.json()["items"]]
    assert "export.previewed" in operations
    assert "export.pushed" in operations


def test_coding_agent_unknown_workspace_returns_404(client):
    response = client.get("/api/coding-agent/workspaces/does-not-exist")
    assert response.status_code == 404

    files = client.get("/api/coding-agent/workspaces/does-not-exist/files")
    assert files.status_code == 404

    approval = client.post("/api/coding-agent/approve", json={"approval_id": "missing"})
    assert approval.status_code == 404
