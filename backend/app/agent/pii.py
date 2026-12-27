"""PII masking and hashing helpers.

Mandatory rule: never send customer phone numbers, stored names, emails, or stored
addresses to third-party LLM prompts or application logs.
"""

from __future__ import annotations

import hashlib
import re

_PHONE_RE = re.compile(r"(?<!\d)(?:\+?91[\s\-]?)?[6-9]\d{9}(?!\d)")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_LONG_DIGITS_RE = re.compile(r"\b\d{10,16}\b")


def normalize_phone(phone: str) -> str:
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) > 10 and digits.startswith("91"):
        digits = digits[-10:]
    return digits


def hash_phone(phone: str) -> str:
    norm = normalize_phone(phone)
    if not norm:
        return ""
    return hashlib.sha256(f"dlv-phone-v1:{norm}".encode("utf-8")).hexdigest()


def mask_phone_display(phone: str) -> str:
    norm = normalize_phone(phone)
    if len(norm) < 4:
        return "******"
    return f"******{norm[-4:]}"


def mask_text_for_llm(
    text: str,
    *,
    customer_name: str = "",
    customer_phone: str = "",
    stored_address: str = "",
    redact_addresses: bool = False,
) -> str:
    """Redact PII before constructing any third-party LLM prompt."""
    out = text or ""
    if customer_phone:
        norm = normalize_phone(customer_phone)
        if norm:
            out = out.replace(customer_phone, "[PHONE_MASKED]").replace(norm, "[PHONE_MASKED]")
    if customer_name and len(customer_name.strip()) >= 3:
        out = re.sub(re.escape(customer_name.strip()), "[CUSTOMER_NAME]", out, flags=re.IGNORECASE)
        first = customer_name.strip().split()[0]
        if len(first) >= 3:
            out = re.sub(rf"\b{re.escape(first)}\b", "[CUSTOMER_NAME]", out, flags=re.IGNORECASE)
    if stored_address and len(stored_address.strip()) >= 6:
        out = re.sub(re.escape(stored_address.strip()), "[STORED_ADDRESS]", out, flags=re.IGNORECASE)
    out = _EMAIL_RE.sub("[EMAIL_MASKED]", out)
    out = _PHONE_RE.sub("[PHONE_MASKED]", out)
    out = _LONG_DIGITS_RE.sub("[NUMBER_MASKED]", out)
    if redact_addresses:
        out = re.sub(
            r"\b(?:flat|house|h\.?\s*no|plot|apt|apartment|sector|cross|lane|road|nagar|colony|extension)\b[^.\n]{0,60}",
            "[ADDRESS_REDACTED]",
            out,
            flags=re.IGNORECASE,
        )
    return out
