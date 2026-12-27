"""MANDATORY automated evaluation endpoints.

PRESERVE EXACTLY:
- POST /api/eval/conversations                {"awb", "tms_api_key"} -> {"conversation_id", "messages": [{"text"}]}
- POST /api/eval/conversations/{id}/messages  {"text"} -> {"messages": [{"text"}]}

Serverless-safe: when EVAL_KEY_SECRET or TMS_API_KEY is configured, encrypts the
per-conversation eval key with Fernet before persisting ciphertext to `conversations.eval_key_enc`
so follow-up turns work across cold starts / separate serverless instances (never plaintext).
"""

from __future__ import annotations

import base64
import hashlib
import uuid
from threading import Lock
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agent.state_machine import process_customer_message, start_conversation
from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.models import Conversation
from app.db.session import get_db
from app.services.ingestion import upsert_ndr_shipment
from app.tms.client import TMSClient, TMSError
from app.tms.rate_limiter import key_fingerprint

logger = get_logger(__name__)
router = APIRouter(prefix="/api/eval", tags=["eval"])

# Fast in-process cache backed by Fernet-encrypted DB ciphertext for serverless instances
_key_lock = Lock()
_eval_keys: dict[str, str] = {}

# Optional test hook for injecting a custom httpx transport during unit/mocked tests
_transport_override: Any = None


def set_eval_transport_override(transport: Any) -> None:
    global _transport_override
    _transport_override = transport


def _fernet_instance():  # type: ignore[no-untyped-def]
    settings = get_settings()
    seed = settings.eval_key_secret or settings.tms_api_key or settings.gemini_api_key
    if not seed:
        return None
    from cryptography.fernet import Fernet  # type: ignore[import-untyped]

    derived = base64.urlsafe_b64encode(hashlib.sha256(f"dlv-eval-v1:{seed}".encode("utf-8")).digest())
    return Fernet(derived)


def _encrypt_key(api_key: str) -> str | None:
    f = _fernet_instance()
    if f is None or not api_key:
        return None
    return f.encrypt(api_key.encode("utf-8")).decode("ascii")


def _decrypt_key(token: str | None) -> str:
    if not token:
        return ""
    f = _fernet_instance()
    if f is None:
        return ""
    try:
        return f.decrypt(token.encode("ascii")).decode("utf-8")
    except Exception:
        return ""


def _store_eval_key(conv: Conversation, api_key: str, db: Session) -> None:
    enc = _encrypt_key(api_key)
    if enc:
        conv.eval_key_enc = enc
        db.commit()
    elif get_settings().app_env.strip().lower() == "production":
        logger.error("EVAL_KEY_SECRET missing in production; cannot persist encrypted eval key")
    with _key_lock:
        _eval_keys[conv.id] = api_key


def _get_eval_key(conv: Conversation) -> str:
    # Prefer encrypted DB ciphertext so behavior is identical across serverless instances
    decrypted = _decrypt_key(conv.eval_key_enc)
    if decrypted:
        return decrypted
    with _key_lock:
        key = _eval_keys.get(conv.id, "")
    if key:
        return key
    return get_settings().tms_api_key


def _ensure_enabled() -> None:
    if not get_settings().enable_eval_endpoints:
        raise HTTPException(status_code=404, detail="Evaluation endpoints are disabled")


class StartEvalRequest(BaseModel):
    awb: str = Field(..., min_length=1)
    tms_api_key: str = Field(..., min_length=1)


class EvalMessageOut(BaseModel):
    text: str


class StartEvalResponse(BaseModel):
    conversation_id: str
    messages: list[EvalMessageOut]


class EvalMessageRequest(BaseModel):
    text: str


class EvalMessageResponse(BaseModel):
    messages: list[EvalMessageOut]


@router.post("/conversations", response_model=StartEvalResponse)
async def create_eval_conversation(
    payload: StartEvalRequest,
    db: Session = Depends(get_db),
) -> StartEvalResponse:
    _ensure_enabled()
    cid = uuid.uuid4().hex[:16]
    client = TMSClient(api_key=payload.tms_api_key, transport=_transport_override)
    tenant_hash = key_fingerprint(payload.tms_api_key)

    ndr_data: dict[str, Any] | None = None
    try:
        ndr_data = await client.get_ndr_by_awb(payload.awb, db=db)
        if ndr_data is None:
            ship_data = await client.get_shipment(payload.awb, db=db)
            if ship_data:
                ndr_data = ship_data
    except TMSError as exc:
        logger.warning(
            "Failed to fetch NDR from TMS during eval start",
            extra={"extra_data": {"cid": cid, "status_code": exc.status_code, "error": str(exc)}},
        )
        raise HTTPException(status_code=502, detail=f"TMS lookup failed: {exc}") from exc

    if not ndr_data:
        raise HTTPException(status_code=404, detail=f"NDR not found in TMS for AWB {payload.awb}")

    shipment, _ = upsert_ndr_shipment(
        db,
        ndr_data,
        fallback_awb=payload.awb,
        tms_tenant_hash=tenant_hash,
        is_eval=True,
        source="TMS_EVAL",
        correlation_id=cid,
    )
    conv, replies = start_conversation(
        db,
        shipment,
        is_eval=True,
        tms_tenant_hash=tenant_hash,
        correlation_id=cid,
    )
    _store_eval_key(conv, payload.tms_api_key, db)
    return StartEvalResponse(
        conversation_id=conv.id,
        messages=[EvalMessageOut(text=r) for r in replies],
    )


@router.post("/conversations/{conversation_id}/messages", response_model=EvalMessageResponse)
async def send_eval_message(
    conversation_id: str,
    payload: EvalMessageRequest,
    db: Session = Depends(get_db),
) -> EvalMessageResponse:
    _ensure_enabled()
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")

    api_key = _get_eval_key(conv)
    tms_client = TMSClient(api_key=api_key, transport=_transport_override) if api_key else None

    result = await process_customer_message(
        db,
        conv,
        payload.text,
        tms_client=tms_client,
        use_llm=bool(get_settings().gemini_api_key),
    )
    return EvalMessageResponse(messages=[EvalMessageOut(text=r) for r in result.replies])
