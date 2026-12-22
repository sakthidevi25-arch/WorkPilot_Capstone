import os
import tempfile
from pathlib import Path

import pytest

TEST_DIR = Path(tempfile.mkdtemp(prefix="workpilot-tests-"))

# Must be set before the app/settings modules are imported.
os.environ["LLM_MODE"] = "mock"
os.environ["GEMINI_API_KEY"] = ""
os.environ["GROQ_API_KEY"] = ""
os.environ["OPENROUTER_API_KEY"] = ""
os.environ["GITHUB_TOKEN"] = ""
os.environ["GITHUB_OWNER"] = ""
os.environ["GITHUB_REPO"] = ""
os.environ["GITHUB_BRANCH"] = ""
os.environ["GITHUB_ROOT_PATH"] = ""
os.environ["DATABASE_URL"] = f"sqlite:///{(TEST_DIR / 'test.db').as_posix()}"
os.environ["CHROMA_DIR"] = str(TEST_DIR / "chroma")
os.environ["CONVERTER_DIR"] = str(TEST_DIR / "conversions")
os.environ["CONVERTER_RETENTION_HOURS"] = "24"
os.environ["SQL_ASSISTANT_DIR"] = str(TEST_DIR / "sql_assistant")
os.environ["CODING_AGENT_DIR"] = str(TEST_DIR / "coding_agent")
os.environ["LOG_LEVEL"] = "WARNING"
os.environ["APP_ENV"] = "test"


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def settings():
    from app.core.config import get_settings

    return get_settings()


@pytest.fixture(scope="session")
def workflow(settings):
    from app.workflows.graph import WorkflowRunner

    return WorkflowRunner(settings)
