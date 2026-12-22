import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api import (
    chat,
    coding_agent,
    conversations,
    converter,
    documents,
    exports,
    github_code,
    health,
    incidents,
    projects,
    reports,
    sql_assistant,
    tools,
)
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.logging import configure_logging, request_id_var
from app.models.db import get_session_factory, init_db
from app.services.chat_attachments import purge_expired_attachments
from app.services.langsmith import configure_langsmith
from app.workflows.graph import WorkflowRunner

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    configure_langsmith(settings)
    settings.ensure_directories()
    init_db()
    with get_session_factory()() as db:
        purge_expired_attachments(db, settings)
    app.state.settings = settings
    app.state.workflow = WorkflowRunner(settings)
    logger.info(
        "WorkPilot AI starting | environment=%s | llm_mode=%s | demo=%s | "
        "llm_providers=%s | primary=%s",
        settings.app_env,
        settings.effective_llm_mode,
        settings.is_mock,
        ",".join(settings.configured_llm_providers) or "none",
        (settings.configured_llm_providers or ["none"])[0],
    )
    yield
    logger.info("WorkPilot AI shutting down")


def create_app() -> FastAPI:
    settings = get_settings()
    cors_origins = settings.cors_origin_list
    deployed_frontend_origin = "https://workpilot-frontend-93uy.onrender.com"
    if deployed_frontend_origin not in cors_origins:
        cors_origins.append(deployed_frontend_origin)
    app = FastAPI(
        title="WorkPilot AI",
        version=settings.app_version,
        description="Multi-purpose AI engineering assistant API.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )

    app.include_router(health.router)
    app.include_router(chat.router)
    app.include_router(conversations.router)
    app.include_router(projects.router)
    app.include_router(projects.users_router)
    app.include_router(github_code.router)
    app.include_router(documents.router)
    app.include_router(incidents.router)
    app.include_router(tools.router)
    app.include_router(reports.router)
    app.include_router(sql_assistant.router)
    app.include_router(coding_agent.router)
    app.include_router(converter.router)
    app.include_router(exports.router)

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        request_id = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
        token = request_id_var.set(request_id)
        started = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            request_id_var.reset(token)
        duration_ms = int((time.perf_counter() - started) * 1000)
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "%s %s -> %s (%sms)",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
        )
        return response

    @app.exception_handler(AppError)
    async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                }
            },
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        details = [
            {
                "loc": [str(part) for part in error.get("loc", [])],
                "msg": error.get("msg", "Invalid value"),
                "type": error.get("type", "validation_error"),
            }
            for error in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "validation_error",
                    "message": "The request could not be validated.",
                    "details": details,
                }
            },
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(
        _request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        message = str(exc.detail) if exc.detail else "Request failed."
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": "http_error", "message": message, "details": None}},
        )

    @app.exception_handler(Exception)
    async def unexpected_error_handler(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled exception: %s", type(exc).__name__)
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "internal_error",
                    "message": "An unexpected server error occurred. Check the server logs.",
                    "details": None,
                }
            },
        )

    @app.get("/", tags=["meta"])
    def root() -> dict[str, str]:
        return {
            "name": settings.app_name,
            "version": settings.app_version,
            "health": "/health",
            "docs": "/docs",
        }

    return app


app = create_app()
