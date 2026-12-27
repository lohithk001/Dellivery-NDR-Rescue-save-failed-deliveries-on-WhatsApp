"""FastAPI entrypoint for Dellivery Rescue OS."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import chat, eval as eval_api, health, ops, webhooks
from app.core.config import get_settings, is_serverless_env
from app.core.logging import configure_logging, get_logger
from app.db.session import get_session_factory, init_db
from app.services.reminders import poll_open_ndrs_once, process_due_reminders
from app.tms.client import TMSClient

logger = get_logger(__name__)


async def _background_loop() -> None:
    settings = get_settings()
    while True:
        try:
            db = get_session_factory()()
            try:
                if settings.tms_api_key:
                    client = TMSClient(api_key=settings.tms_api_key)
                    await poll_open_ndrs_once(db, client, auto_start_chat=True)
                process_due_reminders(db, reminder_after_minutes=settings.reminder_after_minutes)
            finally:
                db.close()
        except Exception as exc:
            logger.warning("Background loop iteration failed", extra={"extra_data": {"error": str(exc)}})
        await asyncio.sleep(max(30, settings.poll_interval_seconds))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    db_backend = (
        "postgresql"
        if settings.database_url.startswith("postgresql")
        else ("sqlite" if settings.database_url.startswith("sqlite") else "other")
    )
    if is_serverless_env() and db_backend == "sqlite":
        logger.warning(
            "Using ephemeral SQLite in /tmp on serverless runtime; set a PostgreSQL DATABASE_URL for persistent production state"
        )
    try:
        init_db()
    except Exception as exc:
        logger.error(
            "Database initialization failed during startup; will retry lazily on first request",
            extra={"extra_data": {"error_type": type(exc).__name__, "database_backend": db_backend}},
        )
    task = None
    if settings.enable_background_poller and not is_serverless_env():
        task = asyncio.create_task(_background_loop())
        logger.info("Background NDR poller & reminder loop enabled")
    logger.info(
        "Dellivery Rescue OS backend started",
        extra={
            "extra_data": {
                "env": settings.app_env,
                "database_backend": db_backend,
                "eval_enabled": settings.enable_eval_endpoints,
                "llm_configured": bool(settings.gemini_api_key),
            }
        },
    )
    yield
    if task is not None:
        task.cancel()


def create_app() -> FastAPI:
    settings = get_settings()
    is_prod = settings.app_env.strip().lower() == "production"
    app = FastAPI(
        title="Dellivery Rescue OS API",
        description="AI-powered COD NDR recovery platform with idempotent TMS write-back.",
        version="1.0.0",
        lifespan=lifespan,
        docs_url=None if is_prod else "/docs",
        redoc_url=None if is_prod else "/redoc",
        openapi_url=None if is_prod else "/openapi.json",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(health.router)
    app.include_router(eval_api.router)
    app.include_router(ops.router)
    app.include_router(chat.router)
    app.include_router(webhooks.router)
    return app


app = create_app()
