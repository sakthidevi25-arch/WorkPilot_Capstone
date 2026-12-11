import base64

from pydantic import SecretStr

from app.services import incident_github
from app.services.incident_github import download_incident_workbook


class _Response:
    def __init__(self, payload):
        self.status_code = 200
        self._payload = payload

    def json(self):
        return self._payload

    def raise_for_status(self):
        return None


class _Client:
    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def get(self, url, **kwargs):
        if "/git/trees/" in url:
            return _Response({"tree": [{"path": "README.md", "type": "blob"}, {"path": "data/incident_history.xlsx", "type": "blob"}]})
        return _Response({"type": "file", "size": 4, "content": base64.b64encode(b"xlsx").decode()})


class _UploadClient:
    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def upload_file(self, repo, **kwargs):
        assert repo == "owner/repository"
        assert kwargs["path"] == "incident-history/history.xlsx"
        return {"commit_sha": "commit", "blob_sha": "blob", "path": kwargs["path"]}


def test_github_import_auto_discovers_incident_workbook(monkeypatch, settings):
    monkeypatch.setattr(incident_github.httpx, "Client", _Client)
    content, filename, source_url = download_incident_workbook(
        repository_url="https://github.com/sakthidevi25-arch/WorkPilot",
        branch="main",
        path="",
        settings=settings,
    )
    assert content == b"xlsx"
    assert filename == "incident_history.xlsx"
    assert source_url.endswith("/blob/main/data/incident_history.xlsx")


def test_github_upload_uses_environment_repository(monkeypatch, settings):
    upload_settings = settings.model_copy(
        update={
            "github_token": SecretStr("token"),
            "github_owner": "owner",
            "github_repo": "repository",
        }
    )
    monkeypatch.setattr(incident_github, "GitHubClient", _UploadClient)
    destination, source_url = incident_github.upload_incident_workbook(
        content=b"xlsx",
        filename="history.xlsx",
        path="",
        settings=upload_settings,
    )
    assert destination == "incident-history/history.xlsx"
    assert source_url.endswith("/blob/main/incident-history/history.xlsx")
