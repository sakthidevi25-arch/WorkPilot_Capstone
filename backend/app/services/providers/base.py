from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Literal

from app.core.config import Settings

Complexity = Literal["simple", "standard", "complex"]


class ProviderError(Exception):
    """Normalized provider failure.

    The message is safe to show to application users and must never include an
    API key or authorization header value.
    """

    def __init__(
        self,
        provider: str,
        message: str,
        *,
        status_code: int | None = None,
        retryable: bool = False,
        error_type: str = "provider_error",
    ) -> None:
        super().__init__(message)
        self.provider = provider
        self.message = message
        self.status_code = status_code
        self.retryable = retryable
        self.error_type = error_type


class LLMProvider(ABC):
    """Common interface implemented by every LLM provider."""

    name: str

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @property
    @abstractmethod
    def available(self) -> bool:
        """True when this provider has both a key and a usable model."""

    @property
    @abstractmethod
    def missing_reason(self) -> str | None:
        """A short, secret-free reason when the provider is not available."""

    @abstractmethod
    def models_for(self, complexity: Complexity = "standard") -> list[str]:
        """Return the configured model candidates for a request tier."""

    @abstractmethod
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
        """Generate a completion using the common provider contract."""

    def status(self, *, probe: bool = False) -> dict[str, Any]:
        """Return a secret-free configuration/health snapshot."""
        entry: dict[str, Any] = {
            "provider": self.name,
            "configured": self.available,
            "status": "ready" if self.available else (self.missing_reason or "unavailable"),
            "models": self.models_for("standard"),
        }
        if not probe or not self.available:
            return entry

        import time

        started = time.perf_counter()
        try:
            self.generate(
                system="You are a health check.",
                prompt="Reply with the single word OK.",
                history=None,
                temperature=0.0,
                max_tokens=5,
                json_mode=False,
                model=(self.models_for("simple") or [None])[0],
            )
        except ProviderError as exc:
            entry["status"] = "error"
            entry["error_type"] = exc.error_type
            entry["http_status"] = exc.status_code
        except Exception as exc:  # noqa: BLE001 - health checks must never crash
            entry["status"] = "error"
            entry["error_type"] = type(exc).__name__
        else:
            entry["status"] = "ok"
        entry["latency_ms"] = int((time.perf_counter() - started) * 1000)
        return entry
