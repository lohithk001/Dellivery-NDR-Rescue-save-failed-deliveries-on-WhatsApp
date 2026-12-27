"""MANDATORY automated evaluation endpoints.

PRESERVE EXACTLY:
- POST /api/eval/conversations        {"awb", "tms_api_key"} -> {"conversation_id", "messages": [{"text"}]}
- POST /api/eval/conversations/{id}/messages  {"text"} -> {"messages": [{"text"}]}
"""

from __future__ import annotations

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

# Ephemeral in-memory map of conversation_id -> tms_api_key.
# Raw eval API keys are NEVER written to Postgres or logs.
_key_lock = Lock()
_eval_keys: dict[str, str] = {}

# Optional test hook for injecting a custom httpx transport during unit/mocked tests
_transport_override: Any = None


def set_eval_transport_override(transport: Any) -> None:
    global _transport_override
    _transport_override = transport


def _store_eval_key(conversation_id: str, api_key: str) -> None:
    with _key_lock:
        _eval_keys[conversation_id] = api_key


def _get_eval_key(conversation_id: str) -> str:
    with _key_lock:
        key = _eval_keys.get(conversation_id, "")
    return key or get_settings().tms_api_key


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
            # Fallback to shipment detail endpoint in case NDR is already in shipment payload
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
    _store_eval_key(conv.id, payload.tms_api_key)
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

    api_key = _get_eval_key(conversation_id)
    tms_client = TMSClient(api_key=api_key, transport=_transport_override) if api_key else None

    result = await process_customer_message(
        db,
        conv,
        payload.text,
        tms_client=tms_client,
        use_llm=bool(get_settings().gemini_api_key),
    )
    return EvalMessageResponse(messages=[EvalMessageOut(text=r) for r in result.replies])
