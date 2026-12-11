import uuid
from io import BytesIO


def _pdf_bytes(text: str) -> bytes:
    from reportlab.pdfgen import canvas

    buffer = BytesIO()
    pdf = canvas.Canvas(buffer)
    pdf.drawString(72, 720, text)
    pdf.save()
    return buffer.getvalue()


def _default_project(client) -> dict:
    response = client.get("/api/projects")
    assert response.status_code == 200
    return response.json()["items"][0]


def _upload_attachment(
    client,
    *,
    filename: str,
    content: bytes,
    destination: str,
    confirm: bool = True,
    conversation_id: str | None = None,
):
    data = {
        "destination": destination,
        "workspace": "WorkPilot Capstone",
        "confirm": "true" if confirm else "false",
    }
    if conversation_id:
        data["conversation_id"] = conversation_id
    return client.post(
        "/api/chat/attachments",
        files={"file": (filename, content, "text/markdown")},
        data=data,
    )


def test_temporary_attachment_is_usable_but_not_permanent(client):
    token = f"temp-{uuid.uuid4()}"
    filename = f"RFC001-{token}.md"
    content = (
        f"# RFC001 Temporary\n\n"
        f"## Cache recovery\n\n"
        f"The temporary runbook marker is {token}. Fail over to the standby cache.\n"
    ).encode("utf-8")

    response = _upload_attachment(
        client, filename=filename, content=content, destination="temporary", confirm=False
    )
    assert response.status_code == 201, response.text
    attachment = response.json()
    assert attachment["status"] == "ready"
    assert attachment["destination"] == "temporary"
    assert attachment["document"] is None
    assert attachment["project_name"] == "WorkPilot Capstone"

    listing = client.get("/api/documents")
    assert listing.status_code == 200
    assert all(item["filename"] != filename for item in listing.json()["items"])

    chat = client.post(
        "/api/chat",
        json={
            "message": f"What does the temporary runbook say about {token}?",
            "task_mode": "project_docs",
            "workspace": "WorkPilot Capstone",
            "attachment_ids": [attachment["id"]],
        },
    )
    assert chat.status_code == 200, chat.text
    body = chat.json()
    assert body["message"]["metadata"]["attachments"][0]["id"] == attachment["id"]
    assert token in body["message"]["content"]

    conversation_id = body["conversation_id"]
    stored = client.get(
        "/api/chat/attachments", params={"conversation_id": conversation_id}
    )
    assert stored.status_code == 200
    assert any(item["id"] == attachment["id"] for item in stored.json()["items"])


def test_pdf_temporary_attachment_extracts_text(client):
    token = f"pdf-{uuid.uuid4()}"
    filename = f"RFC001-{token}.pdf"
    content = _pdf_bytes(f"Temporary PDF runbook marker {token}. Use the standby cache.")

    response = _upload_attachment(
        client, filename=filename, content=content, destination="temporary", confirm=False
    )
    assert response.status_code == 201, response.text
    attachment = response.json()
    assert attachment["status"] == "ready"
    assert attachment["file_type"] == "pdf"

    chat = client.post(
        "/api/chat",
        json={
            "message": f"What does the PDF runbook say about {token}?",
            "task_mode": "project_docs",
            "workspace": "WorkPilot Capstone",
            "attachment_ids": [attachment["id"]],
        },
    )
    assert chat.status_code == 200, chat.text
    assert token in chat.json()["message"]["content"]


def test_code_attachment_can_be_uploaded_to_github_and_used_in_chat(client, monkeypatch):
    project = _default_project(client)
    configured = client.put(
        f"/api/projects/{project['id']}/github",
        json={
            "repo_full_name": "workpilot/sample-coding",
            "branch": "workpilot/coding-sandbox",
            "root_path": "src",
            "token": "test-token",
            "enabled": True,
        },
    )
    assert configured.status_code == 200, configured.text

    def fake_upload(db, *, project, user, filename, content, settings, commit_message=None):
        return {
            "path": f"src/{filename}",
            "commit_sha": "a" * 40,
            "blob_sha": "b" * 40,
            "repo": "workpilot/sample-coding",
            "branch": "workpilot/coding-sandbox",
        }

    monkeypatch.setattr("app.services.chat_attachments.upload_to_github", fake_upload)
    filename = f"calculator-{uuid.uuid4()}.py"
    response = _upload_attachment(
        client,
        filename=filename,
        content=b"def add(left, right):\n    return left + right\n",
        destination="github",
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "indexed"
    assert body["github_path"] == f"src/{filename}"
    assert body["document"]["github_branch"] == "workpilot/coding-sandbox"


def test_permanent_attachment_is_registered_indexed_and_retrievable(client):
    token = f"kb-{uuid.uuid4()}"
    filename = f"RFC002-{token}.md"
    content = (
        f"# RFC002 Knowledge Base\n\n"
        f"## Authentication\n\n"
        f"The permanent knowledge marker is {token}. Requests use a bearer token.\n"
    ).encode("utf-8")

    response = _upload_attachment(
        client, filename=filename, content=content, destination="project"
    )
    assert response.status_code == 201, response.text
    attachment = response.json()
    assert attachment["status"] == "indexed"
    assert attachment["document"]["status"] == "indexed"
    source_id = attachment["document"]["source_id"]

    documents = client.get("/api/documents")
    assert any(item["source_id"] == source_id for item in documents.json()["items"])

    chat = client.post(
        "/api/chat",
        json={
            "message": f"What is the permanent knowledge marker {token}?",
            "task_mode": "project_docs",
            "workspace": "WorkPilot Capstone",
            "attachment_ids": [attachment["id"]],
        },
    )
    assert chat.status_code == 200, chat.text
    body = chat.json()
    assert any(citation["filename"] == filename for citation in body["citations"]), body

    stored = client.get(
        "/api/chat/attachments", params={"conversation_id": body["conversation_id"]}
    )
    assert stored.status_code == 200
    assert any(
        item["id"] == attachment["id"] and item["destination"] == "project"
        for item in stored.json()["items"]
    )

    duplicate = _upload_attachment(
        client, filename=filename, content=content, destination="project"
    )
    assert duplicate.status_code == 201
    duplicate_body = duplicate.json()
    assert duplicate_body["duplicate"] is True
    assert duplicate_body["document"]["source_id"] == source_id

    filenames = [
        item["source_id"]
        for item in client.get("/api/documents").json()["items"]
        if item["filename"] == filename
    ]
    assert filenames == [source_id]


def test_github_attachment_upload_stores_metadata_and_indexes(client, monkeypatch):
    project = _default_project(client)
    configured = client.put(
        f"/api/projects/{project['id']}/github",
        json={
            "repo_full_name": "workpilot/rfc-documents",
            "branch": "main",
            "root_path": "docs/rfcs",
            "token": "test-token",
            "enabled": True,
        },
    )
    assert configured.status_code == 200, configured.text

    calls: list[str] = []

    def fake_upload(db, *, project, user, filename, content, settings, commit_message=None):
        calls.append(filename)
        return {
            "path": f"docs/rfcs/{filename}",
            "commit_sha": "a" * 40,
            "blob_sha": "b" * 40,
            "repo": "workpilot/rfc-documents",
            "branch": "main",
        }

    monkeypatch.setattr(
        "app.services.chat_attachments.upload_to_github", fake_upload
    )

    token = f"gh-{uuid.uuid4()}"
    filename = f"RFC003-{token}.md"
    content = (
        f"# RFC003 GitHub\n\n"
        f"## Deployment\n\n"
        f"The GitHub document marker is {token}. Deploy after migrations.\n"
    ).encode("utf-8")

    response = _upload_attachment(
        client, filename=filename, content=content, destination="github"
    )
    assert response.status_code == 201, response.text
    attachment = response.json()
    assert attachment["status"] == "indexed"
    assert attachment["github_path"] == f"docs/rfcs/{filename}"
    assert attachment["github_commit_sha"] == "a" * 40
    assert attachment["document"]["github_repo"] == "workpilot/rfc-documents"
    assert attachment["document"]["github_branch"] == "main"
    assert calls == [filename]

    duplicate = _upload_attachment(
        client, filename=filename, content=content, destination="github"
    )
    assert duplicate.status_code == 201
    assert duplicate.json()["duplicate"] is True
    assert calls == [filename]


def test_github_failure_still_indexes_local_document(client, monkeypatch):
    project = _default_project(client)
    configured = client.put(
        f"/api/projects/{project['id']}/github",
        json={
            "repo_full_name": "workpilot/rfc-documents",
            "branch": "main",
            "root_path": "docs/rfcs",
            "token": "test-token",
            "enabled": True,
        },
    )
    assert configured.status_code == 200, configured.text

    def failing_upload(*args, **kwargs):
        raise RuntimeError("GitHub outage")

    monkeypatch.setattr(
        "app.services.chat_attachments.upload_to_github", failing_upload
    )

    token = f"ghfail-{uuid.uuid4()}"
    filename = f"RFC004-{token}.md"
    content = (
        f"# RFC004 GitHub failure\n\n"
        f"## Local fallback\n\n"
        f"The fallback marker is {token} and must remain searchable.\n"
    ).encode("utf-8")

    response = _upload_attachment(
        client, filename=filename, content=content, destination="github"
    )
    assert response.status_code == 201, response.text
    attachment = response.json()
    assert attachment["status"] == "indexed"
    assert attachment["github_path"] is None
    assert "GitHub upload failed" in attachment["message"]
    assert attachment["document"]["status"] == "indexed"

    chat = client.post(
        "/api/chat",
        json={
            "message": f"What is the fallback marker {token}?",
            "task_mode": "project_docs",
            "workspace": "WorkPilot Capstone",
        },
    )
    assert chat.status_code == 200, chat.text
    assert any(
        citation["filename"] == filename for citation in chat.json()["citations"]
    )


def test_permanent_attachment_requires_confirmation(client):
    response = _upload_attachment(
        client,
        filename="unconfirmed.txt",
        content=b"# unconfirmed\n\nPermanent upload must be confirmed.\n",
        destination="project",
        confirm=False,
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
