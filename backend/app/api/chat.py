"""Customer WhatsApp-style web chat API."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agent.state_machine import process_customer_message, start_conversation
from app.core.config import get_settings
from app.db.models import Conversation, Shipment
from app.db.session import get_db
from app.tms.client import TMSClient

router = APIRouter(prefix="/api/chat", tags=["chat"])


class ChatStartRequest(BaseModel):
    awb: str = Field(..., min_length=1)


class ChatMessageRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)


def _serialize_conv(conv: Conversation) -> dict[str, Any]:
    return {
        "conversation_id": conv.id,
        "awb": conv.awb,
        "brand": conv.shipment.brand,
        "reason_code": conv.shipment.reason_code,
        "cod_amount": conv.shipment.cod_amount,
        "language": conv.language,
        "state": conv.state,
        "owner": conv.owner,
        "outcome": conv.outcome,
        "opted_out": conv.opted_out,
        "messages": [
            {
                "id": m.id,
                "sender": m.sender,
                "text": m.text,
                "language": m.language,
                "is_reminder": m.is_reminder,
                "operator_name": m.operator_name,
                "created_at": m.created_at.isoformat(),
            }
            for m in conv.messages
        ],
    }


@router.get("/conversations/{conversation_id}")
def get_chat(conversation_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return _serialize_conv(conv)


@router.post("/conversations")
def start_chat(payload: ChatStartRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    shipment = db.query(Shipment).filter(Shipment.awb == payload.awb).first()
    if shipment is None:
        raise HTTPException(status_code=404, detail="Shipment not found")
    existing = (
        db.query(Conversation)
        .filter(Conversation.shipment_id == shipment.id)
        .order_by(Conversation.created_at.desc())
        .first()
    )
    if existing:
        return _serialize_conv(existing)
    conv, _ = start_conversation(db, shipment, is_eval=False)
    return _serialize_conv(conv)


@router.post("/conversations/{conversation_id}/messages")
async def post_chat_message(
    conversation_id: str,
    payload: ChatMessageRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    settings = get_settings()
    tms_client = TMSClient(api_key=settings.tms_api_key) if settings.tms_api_key else None
    result = await process_customer_message(
        db,
        conv,
        payload.text,
        tms_client=tms_client,
        use_llm=bool(settings.gemini_api_key),
    )
    db.refresh(conv)
    return {
        **_serialize_conv(conv),
        "replies": [{"text": r} for r in result.replies],
    }
