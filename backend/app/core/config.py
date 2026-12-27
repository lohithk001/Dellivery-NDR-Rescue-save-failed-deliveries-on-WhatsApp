"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

# Load .env from repo root or backend dir if present
_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(_ROOT / ".env")
load_dotenv(_ROOT / "backend" / ".env")


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def is_serverless_env() -> bool:
    return any(
        bool(os.getenv(var))
        for var in ("VERCEL", "VERCEL_ENV", "AWS_LAMBDA_FUNCTION_NAME", "AWS_EXECUTION_ENV")
    )


def _normalize_database_url(raw: str) -> str:
    url = (raw or "").strip()
    if len(url) >= 2 and url[0] == url[-1] and url[0] in {"'", '"'}:
        url = url[1:-1].strip()
    if url.startswith("postgres://"):
        return "postgresql+psycopg2://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg2://" + url[len("postgresql://") :]
    if (
        is_serverless_env()
        and url.startswith("sqlite:///")
        and ":memory:" not in url
        and not url.startswith("sqlite:////tmp/")
    ):
        # Serverless root filesystems (/var/task) are read-only; redirect relative or
        # non-/tmp SQLite URLs to /tmp so startup cannot fail. Production must use PostgreSQL.
        return "sqlite:////tmp/dellivery_rescue.db"
    return url


def _default_database_url() -> str:
    # Vercel serverless filesystem is read-only except /tmp; real prod MUST set PostgreSQL DATABASE_URL.
    if is_serverless_env():
        return "sqlite:////tmp/dellivery_rescue.db"
    return "sqlite:///./dellivery_rescue.db"


@dataclass(frozen=True)
class Settings:
    app_env: str = field(default_factory=lambda: os.getenv("APP_ENV", "development"))
    log_level: str = field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO"))
    default_timezone: str = field(default_factory=lambda: os.getenv("DEFAULT_TIMEZONE", "Asia/Kolkata"))

    database_url: str = field(
        default_factory=lambda: _normalize_database_url(
            os.getenv("DATABASE_URL") or _default_database_url()
        )
    )
    eval_key_secret: str = field(default_factory=lambda: os.getenv("EVAL_KEY_SECRET", ""))

    tms_base_url: str = field(
        default_factory=lambda: os.getenv("TMS_BASE_URL", "https://d2fx6o52qv8n2b.cloudfront.net").rstrip("/")
    )
    tms_api_key: str = field(default_factory=lambda: os.getenv("TMS_API_KEY", ""))
    tms_rate_limit_per_minute: int = field(
        default_factory=lambda: int(os.getenv("TMS_RATE_LIMIT_PER_MINUTE", "30"))
    )
    tms_timeout_seconds: float = field(
        default_factory=lambda: float(os.getenv("TMS_TIMEOUT_SECONDS", "15"))
    )
    tms_max_retries: int = field(default_factory=lambda: int(os.getenv("TMS_MAX_RETRIES", "4")))

    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    gemini_model: str = field(default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"))
    llm_input_cost_inr_per_1m: float = field(
        default_factory=lambda: float(os.getenv("LLM_INPUT_COST_INR_PER_1M", "8.5"))
    )
    llm_output_cost_inr_per_1m: float = field(
        default_factory=lambda: float(os.getenv("LLM_OUTPUT_COST_INR_PER_1M", "34.0"))
    )
    whatsapp_msg_cost_inr: float = field(
        default_factory=lambda: float(os.getenv("WHATSAPP_MSG_COST_INR", "0.35"))
    )

    enable_eval_endpoints: bool = field(
        default_factory=lambda: _as_bool(os.getenv("ENABLE_EVAL_ENDPOINTS"), default=True)
    )
    enable_background_poller: bool = field(
        default_factory=lambda: _as_bool(os.getenv("ENABLE_BACKGROUND_POLLER"), default=False)
    )
    poll_interval_seconds: int = field(default_factory=lambda: int(os.getenv("POLL_INTERVAL_SECONDS", "120")))
    reminder_after_minutes: int = field(default_factory=lambda: int(os.getenv("REMINDER_AFTER_MINUTES", "30")))
    webhook_secret: str = field(default_factory=lambda: os.getenv("WEBHOOK_SECRET", ""))

    cors_origins_raw: str = field(
        default_factory=lambda: os.getenv(
            "CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
        )
    )

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.cors_origins_raw.split(",") if o.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
