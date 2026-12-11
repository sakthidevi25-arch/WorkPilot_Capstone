from __future__ import annotations

from typing import Any

import httpx
from pydantic import SecretStr

from app.core.config import Settings
from app.services.providers.base import Complexity, LLMProvider, ProviderError


class OpenAICompatibleProvider(LLMProvider):
    """Provider for OpenAI-compatible chat completion APIs (Groq, OpenRouter)."""

    def __init__(
        self,
        settings: Settings,
        *,
        name: str,
        api_key: SecretStr | None,
        base_url: str,
        model: str,
        simple_model: str = "",
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(settings)
        self.name = name
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._model = model.strip()
        self._simple_model = simple_model.strip()
        self._extra_headers = extra_headers or {}

    @property
    def _key(self) -> str:
        return self._api_key.get_secret_value().strip() if self._api_key else ""

    @property
    def available(self) -> bool:
        return bool(self._key and self._model)

    @property
    def missing_reason(self) -> str | None:
        if not self._key:
            return "missing-key"
        if not self._model:
            return "missing-model"
        return None

    def models_for(self, complexity: Complexity = "standard") -> list[str]:
        if complexity == "simple" and self._simple_model:
            return [self._simple_model]
        return [self._model] if self._model else []

    def _headers(self) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self._key}",
            "Content-Type": "application/json",
        }
        headers.update(self._extra_headers)
        return headers

    def _messages(
        self,
        *,
        system: str,
        prompt: str,
        history: list[dict[str, str]] | None,
    ) -> list[dict[str, str]]:
        messages: list[dict[str, str]] = []
        if system.strip():
            messages.append({"role": "system", "content": system})
        for item in history or []:
            content = (item.get("content") or "").strip()
            if not content:
                continue
            role = item.get("role")
            messages.append(
                {"role": "assistant" if role == "assistant" else "user", "content": content}
            )
        messages.append({"role": "user", "content": prompt})
        return messages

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
        if not self.available:
            raise ProviderError(
                self.name,
                f"{self.name} is not configured ({self.missing_reason}).",
                error_type="configuration_error",
            )

        payload: dict[str, Any] = {
            "model": model or self._model,
            "messages": self._messages(system=system, prompt=prompt, history=history),
            "temperature": (
                self.settings.llm_temperature if temperature is None else temperature
            ),
            "max_tokens": max_tokens or self.settings.llm_max_output_tokens,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        try:
            with httpx.Client(
                timeout=httpx.Timeout(float(self.settings.llm_timeout_seconds)),
                follow_redirects=True,
            ) as client:
                response = client.post(
                    f"{self._base_url}/chat/completions",
                    headers=self._headers(),
                    json=payload,
                )
        except httpx.TimeoutException as exc:
            raise ProviderError(
                self.name,
                f"{self.name} request timed out.",
                retryable=True,
                error_type="timeout",
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(
                self.name,
                f"{self.name} could not be reached.",
                retryable=True,
                error_type="connection_error",
            ) from exc

        status = response.status_code
        if status >= 400:
            raise ProviderError(
                self.name,
                self._http_error_message(status),
                status_code=status,
                retryable=self._is_retryable(status),
                error_type=self._error_type(status),
            )

        try:
            body = response.json()
            choices = body.get("choices") or []
            content = choices[0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ProviderError(
                self.name,
                f"{self.name} returned an unexpected response shape.",
                retryable=False,
                error_type="invalid_response",
            ) from exc

        if isinstance(content, list):
            content = "".join(
                str(part.get("text", "")) if isinstance(part, dict) else str(part)
                for part in content
            )
        text = (content or "").strip()
        if not text:
            raise ProviderError(
                self.name,
                f"{self.name} returned an empty response.",
                retryable=False,
                error_type="empty_response",
            )
        return text

    @staticmethod
    def _is_retryable(status: int) -> bool:
        return status in {408, 425, 429} or 500 <= status < 600

    @staticmethod
    def _error_type(status: int) -> str:
        if status == 429:
            return "rate_limited"
        if status in {408, 504}:
            return "timeout"
        if status in {401, 403}:
            return "auth_error"
        if status == 404:
            return "model_not_found"
        if 500 <= status < 600:
            return "server_error"
        if status in {400, 422}:
            return "invalid_request"
        return "http_error"

    def _http_error_message(self, status: int) -> str:
        if status == 429:
            return f"{self.name} quota or rate limit exceeded (HTTP 429)."
        if status in {401, 403}:
            return f"{self.name} rejected the API key (HTTP {status})."
        if status == 404:
            return f"The configured {self.name} model is not available (HTTP 404)."
        if status in {408, 504}:
            return f"{self.name} timed out (HTTP {status})."
        if 500 <= status < 600:
            return f"{self.name} is temporarily unavailable (HTTP {status})."
        return f"{self.name} rejected the request (HTTP {status})."
