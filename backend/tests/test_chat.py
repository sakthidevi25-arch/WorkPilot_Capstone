import uuid


def _post_chat(client, message, **kwargs):
    payload = {"message": message, **kwargs}
    return client.post("/api/chat", json=payload)


def test_blank_message_is_rejected(client):
    response = client.post("/api/chat", json={"message": "   "})
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "validation_error"


def test_general_chat_persists_conversation(client):
    workspace = f"test-general-{uuid.uuid4()}"
    response = _post_chat(client, "What can you help me with?", task_mode="auto", workspace=workspace)
    assert response.status_code == 200
    data = response.json()
    assert data["demo_mode"] is True
    assert data["conversation_id"]
    assert data["task_mode"] == "auto"
    assert "Demo mode" in data["message"]["content"]
    assert data["llm_mode"] == "mock"

    detail = client.get(f"/api/conversations/{data['conversation_id']}")
    assert detail.status_code == 200
    messages = detail.json()["messages"]
    assert [message["role"] for message in messages] == ["user", "assistant"]
    assert messages[0]["content"] == "What can you help me with?"

    listing = client.get("/api/conversations", params={"workspace": workspace})
    assert listing.status_code == 200
    assert listing.json()["total"] == 1


def test_code_mode_runs_analysis_tool(client):
    workspace = f"test-code-{uuid.uuid4()}"
    code = (
        "```python\n"
        "import os\n"
        "def run(value):\n"
        "    return eval(value)\n"
        "```"
    )
    response = _post_chat(client, f"Review this code:\n{code}", workspace=workspace)
    assert response.status_code == 200
    data = response.json()
    assert data["task_mode"] == "code_assistant"
    executions = data["tool_executions"]
    assert len(executions) == 1
    assert executions[0]["tool"] == "analyze_code"
    assert executions[0]["status"] == "success"
    assert executions[0]["details"]["issue_count"] >= 1
    assert "not" in data["message"]["content"].lower()
    assert "compiled" in data["message"]["content"].lower() or "executed" in data["message"]["content"].lower()


def test_code_mode_without_code_records_skipped_tool(client):
    response = _post_chat(
        client,
        "Please review my code",
        task_mode="code_assistant",
        workspace=f"test-missing-code-{uuid.uuid4()}",
    )
    assert response.status_code == 200
    data = response.json()
    assert data["tool_executions"][0]["status"] == "skipped"
    assert "No code was detected" in data["message"]["content"]


def test_incident_mode_accepts_user_evidence(client):
    message = (
        "We get HTTP 500 from GET /api/orders. "
        "StackTrace: System.NullReferenceException at OrdersController.Get()\n"
        "2026-01-01 ERROR request failed correlation-id=abc"
    )
    response = _post_chat(
        client,
        message,
        task_mode="incident",
        workspace=f"test-incident-{uuid.uuid4()}",
    )
    assert response.status_code == 200
    data = response.json()
    assert data["task_mode"] == "incident"
    execution = data["tool_executions"][0]
    assert execution["tool"] == "investigate_api_failure"
    assert execution["status"] == "success"
    content = data["message"]["content"]
    assert "Evidence (user-provided)" in content
    assert "possible causes" in content.lower()


def test_documentation_mode_attaches_download_filename(client):
    response = _post_chat(
        client,
        "Write a README for the orders service",
        task_mode="documentation",
        workspace=f"test-docs-{uuid.uuid4()}",
    )
    assert response.status_code == 200
    data = response.json()
    assert data["task_mode"] == "documentation"
    assert data["message"]["metadata"]["filename"].endswith(".md")


def test_project_docs_mode_with_no_documents_is_honest(client):
    response = _post_chat(
        client,
        "What does the architecture document say about authentication?",
        task_mode="project_docs",
        workspace=f"test-docs-empty-{uuid.uuid4()}",
    )
    assert response.status_code == 200
    data = response.json()
    assert data["tool_executions"][0]["status"] == "success"
    assert data["citations"] == []
    assert "No indexed document chunks matched" in data["message"]["content"]


def test_conversations_are_isolated(client):
    first = _post_chat(client, "First conversation about caching", workspace="isolation-a").json()
    second = _post_chat(client, "Second conversation about testing", workspace="isolation-b").json()
    assert first["conversation_id"] != second["conversation_id"]

    first_detail = client.get(f"/api/conversations/{first['conversation_id']}").json()
    second_detail = client.get(f"/api/conversations/{second['conversation_id']}").json()
    assert all("Second conversation" not in item["content"] for item in first_detail["messages"])
    assert all("First conversation" not in item["content"] for item in second_detail["messages"])


def test_rename_and_delete_conversation(client):
    created = _post_chat(client, "Rename me", workspace="rename-test").json()
    conversation_id = created["conversation_id"]
    renamed = client.patch(
        f"/api/conversations/{conversation_id}", json={"title": "Renamed conversation"}
    )
    assert renamed.status_code == 200
    assert renamed.json()["title"] == "Renamed conversation"

    deleted = client.delete(f"/api/conversations/{conversation_id}")
    assert deleted.status_code == 204
    assert client.get(f"/api/conversations/{conversation_id}").status_code == 404
