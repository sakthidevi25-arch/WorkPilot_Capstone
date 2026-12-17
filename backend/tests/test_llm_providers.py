from types import SimpleNamespace

import pytest

from app.core.config import Settings
from app.services.llm import LLMService
from app.services.providers import ProviderError


def _settings(tmp_path, **overrides) -> Settings:
    values = {
        "_env_file": None,
        "llm_mode": "live",
        "database_url": f"sqlite:///{(tmp_path / 'providers.db').as_posix()}",
        "chroma_dir": tmp_path / "chroma",
        "llm_cache_enabled": False,
    }
    values.update(overrides)
    return Settings(**values)


def test_groq_falls_back_to_openrouter_on_rate_limit(tmp_path):
    settings = _settings(
        tmp_path,
        groq_api_key="groq-key",
        groq_model="groq-model",
        openrouter_api_key="openrouter-key",
        openrouter_model="openrouter-model",
    )
    service = LLMService(settings)
    calls: list[str] = []

    def groq_fail(**_kwargs):
        calls.append("groq")
        raise ProviderError(
            "groq",
            "Groq quota or rate limit exceeded (HTTP 429).",
            status_code=429,
            retryable=True,
            error_type="rate_limited",
        )

    def openrouter_ok(**_kwargs):
        calls.append("openrouter")
        return "OPENROUTER-OK"

    service._providers["groq"].generate = groq_fail
    service._providers["openrouter"].generate = openrouter_ok

    result = service._generate_sync(
        system="test",
        prompt="hello",
        history=None,
        temperature=0,
        max_tokens=8,
        json_mode=False,
    )

    assert result == "OPENROUTER-OK"
    assert calls == ["groq", "openrouter"]


@pytest.mark.asyncio
async def test_repeated_completion_uses_cache(tmp_path):
    settings = _settings(
        tmp_path,
        groq_api_key="groq-key",
        groq_model="groq-model",
        llm_cache_enabled=True,
        llm_cache_ttl_seconds=60,
    )
    service = LLMService(settings)
    calls = {"count": 0}

    def groq_ok(**_kwargs):
        calls["count"] += 1
        return "CACHED"

    service._providers["groq"].generate = groq_ok

    first = await service.complete(system="test", prompt="same prompt")
    second = await service.complete(system="test", prompt="same prompt")

    assert first == "CACHED"
    assert second == "CACHED"
    assert calls["count"] == 1


def test_primary_provider_is_first_and_fallback_can_be_disabled(tmp_path):
    primary = _settings(
        tmp_path,
        llm_provider="gemini",
        gemini_api_key="key",
        gemini_model="gemini-model",
        openrouter_api_key="key",
        openrouter_model="openrouter-model",
    )
    assert primary.llm_provider_order == ["gemini", "groq", "openrouter"]
    assert primary.configured_llm_providers == ["gemini", "openrouter"]

    no_fallback = _settings(
        tmp_path,
        llm_provider="groq",
        llm_fallback_enabled=False,
        groq_api_key="key",
        groq_model="groq-model",
        openrouter_api_key="key",
        openrouter_model="openrouter-model",
    )
    assert no_fallback.llm_provider_order == ["groq"]
    assert no_fallback.configured_llm_providers == ["groq"]


def test_provider_health_is_secret_free(tmp_path):
    settings = _settings(
        tmp_path,
        llm_provider="groq",
        groq_api_key="super-secret-groq-key",
        groq_model="groq-model",
        openrouter_api_key="super-secret-openrouter-key",
        openrouter_model="openrouter-model",
    )
    service = LLMService(settings)

    statuses = service.provider_health(probe=False)

    assert [item["provider"] for item in statuses] == ["groq", "openrouter", "gemini"]
    assert statuses[0]["status"] == "ready"
    assert statuses[1]["status"] == "ready"
    assert statuses[2]["status"] == "missing-key"
    serialized = str(statuses)
    assert "super-secret-groq-key" not in serialized
    assert "super-secret-openrouter-key" not in serialized


def test_gemini_provider_generates_with_configured_model(tmp_path):
    settings = _settings(
        tmp_path,
        llm_provider="gemini",
        gemini_api_key="test-key",
        gemini_model="gemini-test-model",
    )
    service = LLMService(settings)

    class FakeModels:
        def generate_content(self, **_kwargs):
            return SimpleNamespace(text="Gemini response")

    service._get_client = lambda: SimpleNamespace(models=FakeModels())

    result = service._providers["gemini"].generate(
        system="You are a test assistant.",
        prompt="Say hello.",
        history=None,
        temperature=0,
        max_tokens=16,
        json_mode=False,
        model=None,
    )

    assert result == "Gemini response"
