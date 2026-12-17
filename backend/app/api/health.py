import logging

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text

from app.api.deps import get_app_settings
from app.core.config import Settings
from app.models.db import get_engine
from app.rag.vectorstore import get_collection
from app.schemas.common import HealthResponse
from app.services.llm import LLMService

logger = logging.getLogger(__name__)
router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health(settings: Settings = Depends(get_app_settings)) -> HealthResponse:
    database = "ready"
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001
        logger.exception("Database health check failed")
        database = "unavailable"

    vector_store = "ready"
    try:
        get_collection(settings).count()
    except Exception:  # noqa: BLE001
        logger.exception("Vector store health check failed")
        vector_store = "unavailable"

    llm = LLMService(settings)
    return HealthResponse(
        status="ok" if database == "ready" and vector_store == "ready" else "degraded",
        app=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        llm_mode=settings.effective_llm_mode,
        llm_configured=settings.has_any_llm_key,
        llm_provider=llm.primary_provider,
        llm_providers=llm.provider_health(probe=False),
        embedding_backend=settings.embedding_backend,
        embedding_model=settings.embedding_model,
        embedding_dimensions=settings.effective_embedding_dimensions,
        demo_mode=settings.is_mock,
        database=database,
        vector_store=vector_store,
    )


@router.get("/health/llm")
def llm_health(
    probe: bool = Query(
        default=False,
        description="Send a tiny test request to each configured provider.",
    ),
    settings: Settings = Depends(get_app_settings),
) -> dict:
    llm = LLMService(settings)
    providers = llm.provider_health(probe=probe)
    configured = [item for item in providers if item.get("configured")]
    healthy = [item for item in configured if item.get("status") in {"ready", "ok"}]
    return {
        "llm_mode": settings.effective_llm_mode,
        "demo_mode": settings.is_mock,
        "primary_provider": llm.primary_provider,
        "fallback_enabled": settings.llm_fallback_enabled,
        "provider_order": llm.provider_names,
        "configured_count": len(configured),
        "healthy_count": len(healthy),
        "providers": providers,
    }
