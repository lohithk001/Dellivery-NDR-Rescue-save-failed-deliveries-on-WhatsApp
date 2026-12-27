"""Health check endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db

router = APIRouter(tags=["health"])


@router.get("/health")
@router.get("/api/health")
def health(db: Session = Depends(get_db)) -> dict:
    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False
    settings = get_settings()
    return {
        "status": "ok" if db_ok else "degraded",
        "database": "ok" if db_ok else "error",
        "env": settings.app_env,
        "eval_endpoints_enabled": settings.enable_eval_endpoints,
        "llm_configured": bool(settings.gemini_api_key),
        "llm_model": settings.gemini_model if settings.gemini_api_key else "deterministic_fallback",
        "tms_base_url": settings.tms_base_url,
    }
