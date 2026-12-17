import hashlib
import logging
import math
import re
import time
from typing import Any

from app.core.config import Settings
from app.core.errors import ConfigurationError, LLMError

logger = logging.getLogger(__name__)

_TOKEN_RE = re.compile(r"[a-z0-9_]+")


class EmbeddingService:
    """Generate Gemini semantic embeddings, or clearly-labelled demo vectors."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client: Any | None = None

    @property
    def backend(self) -> str:
        return self.settings.embedding_backend

    @property
    def demo_mode(self) -> bool:
        return self.settings.is_mock

    @property
    def dimensions(self) -> int:
        return self.settings.effective_embedding_dimensions

    def _get_client(self):
        if not self.settings.has_gemini_key:
            raise ConfigurationError(
                "GEMINI_API_KEY is required for Gemini embeddings. "
                "Add it to backend/.env or use LLM_MODE=mock for demo embeddings."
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

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if self.demo_mode:
            return [self._hash_embedding(text) for text in texts]
        return self._gemini_embeddings(texts, task_type="RETRIEVAL_DOCUMENT")

    def embed_query(self, text: str) -> list[float]:
        if self.demo_mode:
            return self._hash_embedding(text)
        return self._gemini_embeddings([text], task_type="RETRIEVAL_QUERY")[0]

    def _gemini_embeddings(self, texts: list[str], *, task_type: str) -> list[list[float]]:
        from google.genai import types

        client = self._get_client()
        vectors: list[list[float]] = []
        for start in range(0, len(texts), 50):
            batch = texts[start : start + 50]
            attempts = max(1, self.settings.llm_max_retries + 1)
            for attempt in range(attempts):
                try:
                    response = client.models.embed_content(
                        model=self.settings.embedding_model,
                        contents=batch,
                        config=types.EmbedContentConfig(
                            task_type=task_type,
                            output_dimensionality=self.settings.embedding_dimensions,
                        ),
                    )
                    embeddings = getattr(response, "embeddings", None) or []
                    batch_vectors: list[list[float]] = []
                    for embedding in embeddings:
                        values = getattr(embedding, "values", None)
                        if not values:
                            raise LLMError("Gemini returned an empty embedding.")
                        batch_vectors.append([float(value) for value in values])
                    if len(batch_vectors) != len(batch):
                        raise LLMError("Gemini returned an unexpected number of embeddings.")
                    vectors.extend(batch_vectors)
                    break
                except ConfigurationError:
                    raise
                except LLMError:
                    raise
                except Exception as exc:  # noqa: BLE001
                    status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
                    retryable = status in {408, 425, 429} or (
                        isinstance(status, int) and 500 <= status < 600
                    ) or "timeout" in type(exc).__name__.lower()
                    logger.warning(
                        "Gemini embedding request failed (batch=%d, attempt=%d/%d, "
                        "error_type=%s, status=%s)",
                        start // 50 + 1,
                        attempt + 1,
                        attempts,
                        type(exc).__name__,
                        status if isinstance(status, int) else None,
                    )
                    if not retryable or attempt >= attempts - 1:
                        logger.error("Gemini embedding request failed: %s", type(exc).__name__)
                        raise LLMError(
                            "Embedding generation failed. Check the Gemini key, quota and model name."
                        ) from exc
                    time.sleep(1.5 * (attempt + 1))
        return vectors

    def _hash_embedding(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        tokens = _TOKEN_RE.findall(text.lower())
        if not tokens:
            tokens = [text.lower()[:32] or "empty"]
        for token in tokens:
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            index = int.from_bytes(digest[:4], "big") % self.dimensions
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vector[index] += sign
            # Character trigrams add robustness for partial word matches.
            padded = f"^{token}$"
            for i in range(len(padded) - 2):
                gram = padded[i : i + 3]
                gram_digest = hashlib.sha256(gram.encode("utf-8")).digest()
                gram_index = int.from_bytes(gram_digest[:4], "big") % self.dimensions
                vector[gram_index] += 0.35
        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0:
            return vector
        return [value / norm for value in vector]
