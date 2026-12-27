"""Structured JSON logging with mandatory PII and secret scrubbing."""

from __future__ import annotations

import json
import logging
import re
import sys
from datetime import datetime, timezone
from typing import Any

# Patterns for redacting sensitive values inside arbitrary log strings
_PHONE_RE = re.compile(r"(?<!\d)(?:\+?91[\s\-]?)?[6-9]\d{9}(?!\d)")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/=]+", re.IGNORECASE)
_API_KEY_RE = re.compile(r"(api[_-]?key['\"]?\s*[:=]\s*['\"]?)[A-Za-z0-9\-._~+/=]{8,}", re.IGNORECASE)

_SENSITIVE_KEYS = frozenset(
    {
        "phone",
        "customer_phone",
        "mobile",
        "email",
        "address",
        "line1",
        "address_line1",
        "authorization",
        "tms_api_key",
        "api_key",
        "gemini_api_key",
        "password",
        "secret",
        "token",
    }
)


def scrub_text(text: str) -> str:
    """Redact phone numbers, emails, bearer tokens, and API keys from free text."""
    if not text:
        return text
    cleaned = _BEARER_RE.sub(r"\1[REDACTED]", text)
    cleaned = _API_KEY_RE.sub(r"\1[REDACTED]", cleaned)
    cleaned = _EMAIL_RE.sub("[EMAIL_REDACTED]", cleaned)
    cleaned = _PHONE_RE.sub("[PHONE_REDACTED]", cleaned)
    return cleaned


def scrub_mapping(data: Any) -> Any:
    """Recursively mask sensitive dictionary keys and string patterns."""
    if isinstance(data, dict):
        out: dict[str, Any] = {}
        for k, v in data.items():
            if str(k).lower() in _SENSITIVE_KEYS:
                out[k] = "[REDACTED]"
            else:
                out[k] = scrub_mapping(v)
        return out
    if isinstance(data, list):
        return [scrub_mapping(item) for item in data]
    if isinstance(data, str):
        return scrub_text(data)
    return data


class PIISafeJSONFormatter(logging.Formatter):
    """Outputs single-line JSON logs with PII and secrets stripped."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": scrub_text(record.getMessage()),
        }
        extra = getattr(record, "extra_data", None)
        if isinstance(extra, dict):
            payload["data"] = scrub_mapping(extra)
        if record.exc_info:
            payload["exception"] = scrub_text(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(level: str = "INFO") -> None:
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    # Avoid duplicating handlers on reload
    if any(isinstance(h.formatter, PIISafeJSONFormatter) for h in root.handlers):
        return
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(PIISafeJSONFormatter())
    root.handlers.clear()
    root.addHandler(handler)
    # Keep noisy HTTP client logs strictly controlled so headers never leak
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
