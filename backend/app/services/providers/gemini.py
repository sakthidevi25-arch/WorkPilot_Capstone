from __future__ import annotations

from collections.abc import Callable
from typing import Any

from app.core.config import Settings
from app.services.providers.base import Complexity, LLMProvider, ProviderError


class GeminiProvider(LLMProvider):
    """Gemini chat provider using the existing google-genai client."""

    name = "gemini"

    def __init__(
        self,
        settings: Settings,
        *,
        client_factory: Callable[[], Any],
    ) -> None:
        super().__init__(settings)
        self._client_factory = client_factory

    @property
    def available(self) -> bool:
        return bool(self.settings.has_gemini_key and self.settings.gemini_model_candidates)

    @property
    def missing_reason(self) -> str | None:
        if not self.settings.has_gemini_key:
            return "missing-key"
        if not self.settings.gemini_model_candidates:
            return "missing-model"
        return None

    def models_for(self, complexity: Complexity = "standard") -> list[str]:
        candidates = list(self.settings.gemini_model_candidates)
        simple = self.settings.gemini_simple_model.strip()
        if complexity == "simple" and simple:
            return [simple, *[model for model in candidates if model != simple]]
        return candidates

    def generate(
        self,
        *,
        system: str,
        prompt: str,
        history: list[dict[str, str]] | None,
        temperature: float | None,
        max_tokens: int | None,
        json_mode: bool,
        model: str | None,
    ) -> str:
        from google.genai import types

        candidates = [model] if model else self.models_for("standard")
        if not candidates:
            raise ProviderError(
                self.name,
                "No Gemini model is configured. Set GEMINI_MODEL (or legacy LLM_MODEL).",
                error_type="configuration_error",
            )

        client = self._client_factory()
        contents: list[Any] = []
        for item in history or []:
            role = "user" if item.get("role") == "user" else "model"
            text = (item.get("content") or "").strip()
            if text:
                contents.append(
                    types.Content(role=role, parts=[types.Part.from_text(text=text)])
                )
        contents.append(
            types.Content(role="user", parts=[types.Part.from_text(text=prompt)])
        )

        config_kwargs: dict[str, Any] = {
            "system_instruction": system,
            "temperature": (
                self.settings.llm_temperature if temperature is None else temperature
            ),
            "max_output_tokens": max_tokens or self.settings.llm_max_output_tokens,
        }
        if json_mode:
            config_kwargs["response_mime_type"] = "application/json"

        try:
            response = client.models.generate_content(
                model=candidates[0],
                contents=contents,
                config=types.GenerateContentConfig(**config_kwargs),
            )
        except Exception as exc:  # noqa: BLE001 - provider errors must not leak
            status = getattr(exc, "status_code", None)
            if status is None:
                status = getattr(exc, "code", None)
            if not isinstance(status, int):
                status = None
            raise ProviderError(
                self.name,
                self._error_message(status),
                status_code=status,
                retryable=self._is_retryable(exc, status),
                error_type=self._error_type(exc, status),
            ) from exc

        text = getattr(response, "text", None)
        if not text or not text.strip():
            raise ProviderError(
                self.name,
                "Gemini returned an empty response.",
                retryable=False,
                error_type="empty_response",
            )
        return text.strip()

    @staticmethod
    def _is_retryable(exc: Exception, status: int | None) -> bool:
        if isinstance(exc, TimeoutError):
            return True
        if status in {408, 425, 429} or (status is not None and 500 <= status < 600):
            return True
        return status is None and "timeout" in type(exc).__name__.lower()

    @staticmethod
    def _error_type(exc: Exception, status: int | None) -> str:
        if isinstance(exc, TimeoutError):
            return "timeout"
        if status == 429:
            return "rate_limited"
        if status in {408, 504}:
            return "timeout"
        if status in {401, 403}:
            return "auth_error"
        if status == 404:
            return "model_not_found"
        if status is not None and 500 <= status < 600:
            return "server_error"
        if status in {400, 422}:
            return "invalid_request"
        return "provider_error"

    @staticmethod
    def _error_message(status: int | None) -> str:
        if status == 429:
            return "Gemini quota or rate limit exceeded (HTTP 429)."
        if status in {401, 403}:
            return f"Gemini rejected the API key (HTTP {status})."
        if status == 404:
            return "The configured Gemini model is not available (HTTP 404)."
        if status in {408, 504}:
            return f"Gemini timed out (HTTP {status})."
        if status is not None and 500 <= status < 600:
            return f"Gemini is temporarily unavailable (HTTP {status})."
        if status in {400, 422}:
            return f"Gemini rejected the request (HTTP {status})."
        return "Gemini could not be reached."
