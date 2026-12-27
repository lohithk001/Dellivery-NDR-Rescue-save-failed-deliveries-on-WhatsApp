"""Health check endpoints."""

from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import text

from app.core.config import get_settings, is_serverless_env
from app.db.session import ensure_db_initialized, get_last_init_error, get_session_factory

router = APIRouter(tags=["health"])


@router.get("/health")
@router.get("/api/health")
def health() -> dict:
    db_ok = True
    db_error: str | None = None
    try:
        ensure_db_initialized()
        db = get_session_factory()()
        try:
            db.execute(text("SELECT 1"))
        finally:
            db.close()
    except Exception as exc:
        db_ok = False
        db_error = type(exc).__name__ or get_last_init_error()
    settings = get_settings()
    db_url = settings.database_url
    if db_url.startswith("postgresql"):
        db_backend = "postgresql"
    elif db_url.startswith("sqlite"):
        db_backend = "sqlite"
    else:
        db_backend = "other"
    return {
        "status": "ok" if db_ok else "degraded",
        "database": "ok" if db_ok else "error",
        "database_backend": db_backend,
        "database_ephemeral": db_backend == "sqlite" and is_serverless_env(),
        "db_error": db_error,
        "env": settings.app_env,
        "eval_endpoints_enabled": settings.enable_eval_endpoints,
        "llm_configured": bool(settings.gemini_api_key),
        "llm_model": settings.gemini_model if settings.gemini_api_key else "deterministic_fallback",
        "tms_base_url": settings.tms_base_url,
    }
