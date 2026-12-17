"""Opt-in LangSmith configuration for LangGraph tracing."""

from __future__ import annotations

import os

from app.core.config import Settings


def configure_langsmith(settings: Settings) -> None:
    """Configure LangChain's process-level tracing environment safely.

    LangGraph and LangChain read these variables when runs are created. Keeping
    the setup opt-in preserves local/demo behavior and avoids sending prompts
    to an external observability service accidentally.
    """
    if not settings.langsmith_enabled:
        return

    os.environ["LANGCHAIN_TRACING_V2"] = "true"
    os.environ["LANGCHAIN_API_KEY"] = settings.langchain_api_key.get_secret_value()
    os.environ["LANGCHAIN_PROJECT"] = settings.langchain_project
    os.environ["LANGCHAIN_ENDPOINT"] = settings.langchain_endpoint
