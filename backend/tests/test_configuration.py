from types import SimpleNamespace

import pytest

from app.core.config import Settings
from app.core.errors import ConfigurationError, LLMError
from app.services.embeddings import EmbeddingService
from app.services.llm import (
    LLMService,
    _RateLimitedLLMError,
    _translate_provider_error,
)
from app.workflows.graph import WorkflowRunner


def _live_settings(tmp_path) -> Settings:
    return Settings(
        _env_file=None,
        llm_mode="live",
        gemini_api_key=None,
        database_url=f"sqlite:///{(tmp_path / 'live.db').as_posix()}",
        chroma_dir=tmp_path / "chroma",
    )


def test_live_mode_without_key_is_flagged(tmp_path):
    settings = _live_settings(tmp_path)
    assert settings.has_gemini_key is False
    assert settings.is_mock is False
    assert settings.effective_llm_mode == "missing-key"


@pytest.mark.asyncio
async def test_live_llm_without_key_raises_configuration_error(tmp_path):
    settings = _live_settings(tmp_path)
    service = LLMService(settings)
    with pytest.raises(ConfigurationError):
        await service.complete(system="test", prompt="hello")


@pytest.mark.asyncio
async def test_workflow_live_without_key_fails_fast(tmp_path):
    settings = _live_settings(tmp_path)
    runner = WorkflowRunner(settings)
    with pytest.raises(ConfigurationError):
        await runner.run(user_message="hello", task_mode="auto", history=[])


def test_embeddings_live_without_gemini_key_are_unconfigured(tmp_path):
    settings = _live_settings(tmp_path)
    service = EmbeddingService(settings)
    assert service.backend == "unconfigured"
    with pytest.raises(ConfigurationError):
        service.embed_query("hello")


def test_quota_error_is_reported_as_rate_limit():
    exc = Exception("Resource has been exhausted (e.g. check quota).")
    exc.status_code = 429

    error = _translate_provider_error(exc, "gemini-3.8-flash")

    assert isinstance(error, _RateLimitedLLMError)
    assert "HTTP 429" in error.message
    assert "quota" in error.message.lower()


@pytest.mark.asyncio
async def test_quota_error_is_not_retried(tmp_path):
    settings = Settings(
        _env_file=None,
        llm_mode="live",
        gemini_api_key="test-key",
        llm_max_retries=5,
        database_url=f"sqlite:///{(tmp_path / 'retry.db').as_posix()}",
        chroma_dir=tmp_path / "chroma",
    )
    service = LLMService(settings)
    calls = {"count": 0}

    def fail(**_kwargs):
        calls["count"] += 1
        raise _RateLimitedLLMError("Gemini quota or rate limit exceeded (HTTP 429).")

    service._generate_sync = fail

    with pytest.raises(_RateLimitedLLMError):
        await service.complete(system="test", prompt="hello")
    assert calls["count"] == 1


@pytest.mark.asyncio
async def test_quota_error_is_not_retried_for_json_requests(tmp_path):
    settings = Settings(
        _env_file=None,
        llm_mode="live",
        gemini_api_key="test-key",
        llm_max_retries=5,
        database_url=f"sqlite:///{(tmp_path / 'retry-json.db').as_posix()}",
        chroma_dir=tmp_path / "chroma",
    )
    service = LLMService(settings)
    calls = {"count": 0}

    def fail(**_kwargs):
        calls["count"] += 1
        raise _RateLimitedLLMError("Gemini quota or rate limit exceeded (HTTP 429).")

    service._generate_sync = fail

    with pytest.raises(_RateLimitedLLMError):
        await service.complete_json(system="test", prompt="hello")
    assert calls["count"] == 1


def test_quota_error_tries_next_fallback_model(tmp_path):
    settings = Settings(
        _env_file=None,
        llm_mode="live",
        gemini_api_key="test-key",
        llm_model="primary-model",
        llm_fallback_models="fallback-model",
        database_url=f"sqlite:///{(tmp_path / 'fallback.db').as_posix()}",
        chroma_dir=tmp_path / "chroma",
    )
    service = LLMService(settings)
    calls: list[str] = []

    class FakeModels:
        def generate_content(self, *, model, contents, config):
            calls.append(model)
            if model == "primary-model":
                exc = Exception("quota exceeded")
                exc.status_code = 429
                raise exc
            return SimpleNamespace(text="OK")

    service._get_client = lambda: SimpleNamespace(models=FakeModels())

    result = service._generate_sync(
        system="test",
        prompt="hello",
        history=None,
        temperature=0,
        max_tokens=8,
        json_mode=False,
    )

    assert result == "OK"
    assert calls == ["primary-model", "fallback-model"]


@pytest.mark.asyncio
async def test_temporary_provider_error_is_not_reworded_as_unreachable(tmp_path):
    settings = Settings(
        _env_file=None,
        llm_mode="live",
        gemini_api_key="test-key",
        llm_max_retries=0,
        database_url=f"sqlite:///{(tmp_path / 'transient.db').as_posix()}",
        chroma_dir=tmp_path / "chroma",
    )
    service = LLMService(settings)

    def fail(**_kwargs):
        raise LLMError("Gemini is temporarily unavailable. Please try again shortly.")

    service._generate_sync = fail

    with pytest.raises(LLMError) as error:
        await service.complete(system="test", prompt="hello")
    assert error.value.message == (
        "Gemini is temporarily unavailable. Please try again shortly."
    )


@pytest.mark.asyncio
async def test_temporary_provider_error_is_not_reworded_for_json(tmp_path):
    settings = Settings(
        _env_file=None,
        llm_mode="live",
        gemini_api_key="test-key",
        llm_max_retries=0,
        database_url=f"sqlite:///{(tmp_path / 'transient-json.db').as_posix()}",
        chroma_dir=tmp_path / "chroma",
    )
    service = LLMService(settings)

    def fail(**_kwargs):
        raise LLMError("Gemini is temporarily unavailable. Please try again shortly.")

    service._generate_sync = fail

    with pytest.raises(LLMError) as error:
        await service.complete_json(system="test", prompt="hello")
    assert error.value.message == (
        "Gemini is temporarily unavailable. Please try again shortly."
    )


def test_mock_mode_is_always_labelled(tmp_path):
    settings = Settings(
        _env_file=None,
        llm_mode="mock",
        gemini_api_key=None,
        database_url=f"sqlite:///{(tmp_path / 'mock.db').as_posix()}",
        chroma_dir=tmp_path / "chroma",
    )
    assert settings.is_mock is True
    assert settings.effective_llm_mode == "mock"
    assert settings.embedding_backend == "hash"
    assert "hash" in settings.collection_name


def test_gemini_embeddings_use_document_and_query_tasks(tmp_path):
    settings = Settings(
        _env_file=None,
        llm_mode="live",
        gemini_api_key="test-key",
        embedding_model="gemini-embedding-001",
        database_url=f"sqlite:///{(tmp_path / 'embeddings.db').as_posix()}",
        chroma_dir=tmp_path / "chroma",
    )
    service = EmbeddingService(settings)
    calls: list[str] = []

    class FakeModels:
        def embed_content(self, *, model, contents, config):
            assert model == "gemini-embedding-001"
            calls.append(config.task_type)
            return SimpleNamespace(
                embeddings=[SimpleNamespace(values=[0.1, 0.2, 0.3]) for _ in contents]
            )

    service._get_client = lambda: SimpleNamespace(models=FakeModels())
    assert service.embed_documents(["architecture text"])[0] == [0.1, 0.2, 0.3]
    assert service.embed_query("architecture query") == [0.1, 0.2, 0.3]
    assert calls == ["RETRIEVAL_DOCUMENT", "RETRIEVAL_QUERY"]


def test_production_without_key_fails_closed_instead_of_demo_mode(tmp_path):
    settings = Settings(
        _env_file=None,
        app_env="production",
        llm_mode="auto",
        llm_provider="groq",
        database_url=f"sqlite:///{(tmp_path / 'production.db').as_posix()}",
        chroma_dir=tmp_path / "chroma",
    )

    assert settings.llm_provider_order == ["gemini", "groq", "openrouter"]
    assert settings.is_mock is False
    assert settings.effective_llm_mode == "missing-key"
    assert settings.embedding_backend == "unconfigured"
