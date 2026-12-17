import os

from app.core.config import Settings
from app.services.langsmith import configure_langsmith


def test_langsmith_is_disabled_without_opt_in(monkeypatch):
    settings = Settings(_env_file=None, langchain_api_key=None)
    assert settings.langsmith_enabled is False
    monkeypatch.delenv("LANGCHAIN_TRACING_V2", raising=False)
    configure_langsmith(settings)
    assert "LANGCHAIN_TRACING_V2" not in os.environ


def test_langsmith_configuration_is_opt_in(monkeypatch):
    settings = Settings(
        _env_file=None,
        langchain_tracing_v2=True,
        langchain_api_key="ls-test-key",
        langchain_project="workpilot-test",
        langchain_endpoint="https://example.test",
    )
    configure_langsmith(settings)
    assert settings.langsmith_enabled is True
    assert os.environ["LANGCHAIN_TRACING_V2"] == "true"
    assert os.environ["LANGCHAIN_PROJECT"] == "workpilot-test"
    assert os.environ["LANGCHAIN_ENDPOINT"] == "https://example.test"
    assert os.environ["LANGCHAIN_API_KEY"] == "ls-test-key"
