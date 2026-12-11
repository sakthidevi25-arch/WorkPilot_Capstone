import asyncio
import hashlib
import json
import logging
import re
import threading
import time
from collections import OrderedDict
from typing import Any

from app.core.config import Settings
from app.core.errors import ConfigurationError, LLMError
from app.services.providers import (
    Complexity,
    GeminiProvider,
    LLMProvider,
    OpenAICompatibleProvider,
    ProviderError,
)

logger = logging.getLogger(__name__)


class _NonRetryableLLMError(LLMError):
    """Provider error that will not succeed on retry (e.g. an unknown model)."""


class _RateLimitedLLMError(LLMError):
    """Quota/rate-limit error that should not be retried immediately."""


def _status_from_exception(exc: Exception) -> int | None:
    status = getattr(exc, "status_code", None)
    if status is None:
        status = getattr(exc, "code", None)
    return status if isinstance(status, int) else None


def _translate_provider_error(
    exc: Exception, model: str, provider: str = "gemini"
) -> LLMError:
    """Map raw provider/network failures to clear, safe application errors."""
    status = _status_from_exception(exc)
    error_type = getattr(exc, "error_type", None)
    provider_label = provider.capitalize()
    detail = str(getattr(exc, "message", exc)).strip()

    if error_type == "configuration_error":
        return ConfigurationError(detail)
    if status in (401, 403):
        return ConfigurationError(
            f"{provider_label} rejected the API key. Verify the configured "
            f"{provider_label} API key in backend/.env."
        )
    if status == 404:
        return _NonRetryableLLMError(
            f"The configured {provider_label} model '{model}' is not available. "
            f"Set the matching model environment variable to a model available to your "
            f"{provider_label} account."
        )
    if status == 429:
        return _RateLimitedLLMError(
            f"{provider_label} quota or rate limit exceeded (HTTP 429). "
            "Wait for the quota window to reset or let WorkPilot fall back to another "
            "configured provider."
        )
    if status == 400:
        return _NonRetryableLLMError(
            f"{provider_label} rejected the request. Check the configured model and "
            f"request shape. Provider detail: {detail[:200]}"
        )
    if error_type == "timeout":
        return LLMError(
            f"{provider_label} timed out. WorkPilot will try another configured provider."
        )
    if isinstance(status, int) and 500 <= status < 600:
        return LLMError(
            f"{provider_label} is temporarily unavailable (HTTP {status}). "
            "WorkPilot will try another configured provider."
        )
    return LLMError(
        "The AI service could not be reached. Check your network connection and try again."
    )


class _ResponseCache:
    """Small bounded in-memory TTL cache for repeated LLM requests."""

    def __init__(self, *, enabled: bool, ttl_seconds: int, max_entries: int) -> None:
        self.enabled = enabled
        self.ttl_seconds = max(1, ttl_seconds)
        self.max_entries = max(1, max_entries)
        self._items: OrderedDict[str, tuple[float, str]] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: str) -> str | None:
        if not self.enabled:
            return None
        now = time.monotonic()
        with self._lock:
            item = self._items.get(key)
            if item is None:
                return None
            expires_at, value = item
            if expires_at < now:
                self._items.pop(key, None)
                return None
            self._items.move_to_end(key)
            return value

    def set(self, key: str, value: str) -> None:
        if not self.enabled:
            return
        expires_at = time.monotonic() + self.ttl_seconds
        with self._lock:
            self._items[key] = (expires_at, value)
            self._items.move_to_end(key)
            while len(self._items) > self.max_entries:
                self._items.popitem(last=False)


class LLMService:
    """Provider-agnostic async LLM service with bounded fallback and caching.

    Configuration determines the provider order. Groq is the default primary,
    followed by OpenRouter and Gemini when ``LLM_FALLBACK_ENABLED`` is true.
    Every provider implements the same ``LLMProvider`` interface, so agents do
    not contain provider-specific code.
    """

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client: Any | None = None
        self._providers = self._build_providers()
        self._cache = _ResponseCache(
            enabled=settings.llm_cache_enabled,
            ttl_seconds=settings.llm_cache_ttl_seconds,
            max_entries=settings.llm_cache_max_entries,
        )

    def _build_providers(self) -> dict[str, LLMProvider]:
        return {
            "groq": OpenAICompatibleProvider(
                self.settings,
                name="groq",
                api_key=self.settings.groq_api_key,
                base_url=self.settings.groq_base_url,
                model=self.settings.groq_model,
                simple_model=self.settings.groq_simple_model,
            ),
            "openrouter": OpenAICompatibleProvider(
                self.settings,
                name="openrouter",
                api_key=self.settings.openrouter_api_key,
                base_url=self.settings.openrouter_base_url,
                model=self.settings.openrouter_model,
                simple_model=self.settings.openrouter_simple_model,
            ),
            "gemini": GeminiProvider(
                self.settings,
                client_factory=lambda: self._get_client(),
            ),
        }

    @property
    def demo_mode(self) -> bool:
        return self.settings.is_mock

    @property
    def mode_label(self) -> str:
        return self.settings.effective_llm_mode

    @property
    def provider_names(self) -> list[str]:
        return list(self.settings.llm_provider_order)

    @property
    def configured_providers(self) -> list[str]:
        return list(self.settings.configured_llm_providers)

    @property
    def primary_provider(self) -> str:
        configured = self.configured_providers
        return configured[0] if configured else ""

    @property
    def _provider_sequence(self) -> list[LLMProvider]:
        return [
            self._providers[name]
            for name in self.configured_providers
            if name in self._providers
        ]

    @property
    def max_total_seconds(self) -> float:
        """Worst-case time for all bounded retries, including backoff sleeps."""
        providers = self._provider_sequence
        provider_count = max(1, len(providers))
        model_count = max(
            1,
            max((len(provider.models_for("standard")) for provider in providers), default=1),
        )
        attempts = max(1, self.settings.llm_max_retries + 1)
        backoff = sum(1.5 * (attempt + 1) for attempt in range(attempts - 1))
        return (
            provider_count * model_count * attempts * self.settings.llm_timeout_seconds
            + backoff * provider_count * model_count
        )

    @property
    def _overall_timeout(self) -> float:
        return self.max_total_seconds + 5

    def _get_client(self):
        if self.settings.is_mock:
            raise ConfigurationError(
                "No LLM provider is configured. Set GROQ_API_KEY, "
                "OPENROUTER_API_KEY or GEMINI_API_KEY in backend/.env, "
                "or run with LLM_MODE=mock for labelled demo responses."
            )
        if not self.settings.has_gemini_key:
            raise ConfigurationError(
                "GEMINI_API_KEY is missing. Add it to backend/.env or configure "
                "another LLM provider."
            )
        if self._client is None:
            from google import genai
            from google.genai import types

            self._client = genai.Client(
                api_key=self.settings.gemini_api_key.get_secret_value(),
                http_options=types.HttpOptions(
                    timeout=self.settings.llm_timeout_seconds * 1000,
                    retry_options=types.HttpRetryOptions(attempts=1),
                ),
            )
        return self._client

    def _generate_sync(
        self,
        *,
        system: str,
        prompt: str,
        history: list[dict[str, str]] | None,
        temperature: float | None,
        max_tokens: int | None,
        json_mode: bool,
        complexity: Complexity = "standard",
    ) -> str:
        providers = self._provider_sequence
        if not providers:
            raise ConfigurationError(
                "No LLM provider is configured. Set GROQ_API_KEY, "
                "OPENROUTER_API_KEY or GEMINI_API_KEY (and the matching model) "
                "in backend/.env, or set LLM_MODE=mock."
            )

        attempts = max(1, self.settings.llm_max_retries + 1)
        last_error: LLMError | None = None
        failures = 0
        rate_limited_providers: list[str] = []

        for provider_index, provider in enumerate(providers):
            models = provider.models_for(complexity) or [""]
            skip_provider = False
            for model in models:
                if skip_provider:
                    break
                for attempt in range(attempts):
                    try:
                        text = provider.generate(
                            system=system,
                            prompt=prompt,
                            history=history,
                            temperature=temperature,
                            max_tokens=max_tokens,
                            json_mode=json_mode,
                            model=model or None,
                        )
                    except ProviderError as exc:
                        failures += 1
                        last_error = _translate_provider_error(
                            exc, model or "(default)", provider.name
                        )
                        if isinstance(last_error, _RateLimitedLLMError):
                            rate_limited_providers.append(provider.name)
                        logger.warning(
                            "LLM provider %s failed (model=%s, attempt=%d/%d, "
                            "error_type=%s, status=%s)",
                            provider.name,
                            model or "(default)",
                            attempt + 1,
                            attempts,
                            exc.error_type,
                            exc.status_code,
                        )
                        retry_same_model = (
                            exc.retryable and exc.status_code != 429 and attempt < attempts - 1
                        )
                        if retry_same_model:
                            backoff = 1.5 * (attempt + 1)
                            logger.info(
                                "Retrying LLM provider %s after %s (attempt %d/%d)",
                                provider.name,
                                exc.error_type,
                                attempt + 1,
                                attempts,
                            )
                            time.sleep(backoff)
                            continue

                        # Auth/key failures are not model-specific: move on.
                        if exc.status_code in {401, 403}:
                            skip_provider = True
                        break
                    if not text or not text.strip():
                        failures += 1
                        last_error = LLMError(
                            f"{provider.name.capitalize()} returned an empty response. "
                            "Please try again."
                        )
                        logger.warning(
                            "LLM provider %s returned an empty response (model=%s)",
                            provider.name,
                            model or "(default)",
                        )
                        break
                    return text.strip()

            next_provider = (
                providers[provider_index + 1]
                if provider_index + 1 < len(providers)
                else None
            )
            if next_provider is not None and last_error is not None:
                logger.warning(
                    "LLM fallback: %s failed; trying next provider %s",
                    provider.name,
                    next_provider.name,
                )

        if failures and len(rate_limited_providers) == failures:
            raise _RateLimitedLLMError(
                "All configured LLM providers are rate-limited (HTTP 429): "
                f"{', '.join(dict.fromkeys(rate_limited_providers))}. "
                "Wait for a quota reset or add another provider key."
            )
        if last_error is not None:
            raise last_error
        raise ConfigurationError(
            "No usable LLM provider is configured. Set a provider key and model "
            "in backend/.env."
        )

    def _cache_key(
        self,
        *,
        system: str,
        prompt: str,
        history: list[dict[str, str]] | None,
        temperature: float | None,
        max_tokens: int | None,
        json_mode: bool,
        complexity: Complexity,
    ) -> str:
        payload = {
            "system": system,
            "prompt": prompt,
            "history": history or [],
            "temperature": temperature,
            "max_tokens": max_tokens,
            "json_mode": json_mode,
            "complexity": complexity,
        }
        serialized = json.dumps(payload, sort_keys=True, ensure_ascii=True, default=str)
        return hashlib.sha256(serialized.encode("utf-8")).hexdigest()

    async def _complete(
        self,
        *,
        system: str,
        prompt: str,
        history: list[dict[str, str]] | None,
        temperature: float | None,
        max_tokens: int | None,
        json_mode: bool,
        complexity: Complexity,
    ) -> str:
        cache_key = self._cache_key(
            system=system,
            prompt=prompt,
            history=history,
            temperature=temperature,
            max_tokens=max_tokens,
            json_mode=json_mode,
            complexity=complexity,
        )
        cached = self._cache.get(cache_key)
        if cached is not None:
            logger.debug("LLM cache hit")
            return cached

        try:
            result = await asyncio.wait_for(
                asyncio.to_thread(
                    self._generate_sync,
                    system=system,
                    prompt=prompt,
                    history=history,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    json_mode=json_mode,
                    complexity=complexity,
                ),
                timeout=self._overall_timeout,
            )
        except (ConfigurationError, _NonRetryableLLMError, _RateLimitedLLMError):
            raise
        except asyncio.TimeoutError as exc:
            logger.warning(
                "LLM request timed out after %.1f seconds across configured providers",
                self._overall_timeout,
            )
            raise LLMError(
                "The AI service timed out after trying the configured providers. "
                "Check provider status or try again shortly."
            ) from exc
        except LLMError:
            raise
        except Exception as exc:  # noqa: BLE001 - provider errors must not leak
            logger.error("LLM request failed unexpectedly: %s", type(exc).__name__)
            raise LLMError(
                "The AI service could not be reached after several attempts. "
                f"Last error type: {type(exc).__name__}. "
                "Check your connection, provider keys and quota."
            ) from exc

        self._cache.set(cache_key, result)
        return result

    async def complete(
        self,
        *,
        system: str,
        prompt: str,
        history: list[dict[str, str]] | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        complexity: Complexity = "standard",
    ) -> str:
        if self.demo_mode:
            return self._demo_completion(prompt)
        return await self._complete(
            system=system,
            prompt=prompt,
            history=history,
            temperature=temperature,
            max_tokens=max_tokens,
            json_mode=False,
            complexity=complexity,
        )

    async def complete_json(
        self,
        *,
        system: str,
        prompt: str,
        history: list[dict[str, str]] | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        complexity: Complexity = "standard",
    ) -> dict[str, Any]:
        if self.demo_mode:
            return {}
        raw = await self._complete(
            system=system,
            prompt=prompt,
            history=history,
            temperature=temperature,
            max_tokens=max_tokens,
            json_mode=True,
            complexity=complexity,
        )
        return parse_json_object(raw)

    def provider_health(self, *, probe: bool = False) -> list[dict[str, Any]]:
        """Return a secret-free snapshot of every provider in fallback order."""
        return [
            self._providers[name].status(probe=probe)
            for name in self.settings.llm_provider_order
            if name in self._providers
        ]

    def _demo_completion(self, prompt: str) -> str:
        excerpt = re.sub(r"\s+", " ", prompt).strip()[:280]
        return (
            "**Demo mode - no LLM provider API key is configured.**\n\n"
            "This is a locally generated placeholder response, not an AI finding. "
            "Configure `GROQ_API_KEY`, `OPENROUTER_API_KEY` or `GEMINI_API_KEY` in "
            "`backend/.env` for real answers.\n\n"
            f"Request received: {excerpt}"
        )


def parse_json_object(raw: str) -> dict[str, Any]:
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        value = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if not match:
            raise LLMError("The AI service returned malformed JSON. Please try again.") from exc
        try:
            value = json.loads(match.group(0))
        except json.JSONDecodeError as inner:
            raise LLMError("The AI service returned malformed JSON. Please try again.") from inner
    if not isinstance(value, dict):
        raise LLMError("The AI service returned an unexpected JSON shape.")
    return value
