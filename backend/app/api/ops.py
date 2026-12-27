"""Operations Command Center API (M5 + G2)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.agent.pii import mask_phone_display
from app.agent.state_machine import send_single_reminder
from app.core.config import get_settings
from app.db.models import BrandConfig, Conversation, Message, Shipment, TimelineEvent, TMSOperation
from app.db.session import get_db
from app.services.metrics import compute_ops_metrics, get_monitoring_snapshot
from app.services.reminders import poll_open_ndrs_once
from app.tms.client import TMSClient

router = APIRouter(prefix="/api/ops", tags=["ops"])


class OperatorTakeoverRequest(BaseModel):
    operator_name: str = Field(default="Ops Agent", min_length=1, max_length=120)


class OperatorMessageRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)
    operator_name: str = Field(default="Ops Agent", min_length=1, max_length=120)


class BrandConfigUpdate(BaseModel):
    tone: str = Field(default="warm_concise")
    allowed_languages: list[str] = Field(default_factory=lambda: ["en", "hi", "hinglish", "ta"])
    allowed_actions: list[str] = Field(default_factory=lambda: ["reattempt", "address_update", "prepaid", "rto"])
    reminder_enabled: bool = True
    max_reminders: int = Field(default=1, ge=0, le=1)
    escalation_policy: str = "hand_to_ops_after_reminder"
    support_contact: str = "Dellivery Ops Desk"


def _serialize_shipment_row(s: Shipment, latest_conv: Conversation | None) -> dict[str, Any]:
    return {
        "id": s.id,
        "awb": s.awb,
        "ndr_id": s.ndr_id,
        "brand": s.brand,
        "reason_code": s.reason_code,
        "courier_remark": s.courier_remark,
        "attempt_no": s.attempt_no,
        "attempted_at": s.attempted_at.isoformat() if s.attempted_at else None,
        "payment_mode": s.payment_mode,
        "cod_amount": s.cod_amount,
        "customer_name": s.customer_name,
        "customer_phone_masked": mask_phone_display(s.customer_phone),
        "city": s.address_city,
        "pincode": s.address_pincode,
        "status": s.status,
        "outcome": s.outcome,
        "opted_out": s.opted_out,
        "is_eval": s.is_eval,
        "language": latest_conv.language if latest_conv else (s.preferred_language or "unknown"),
        "conversation_id": latest_conv.id if latest_conv else None,
        "conversation_state": latest_conv.state if latest_conv else None,
        "conversation_owner": latest_conv.owner if latest_conv else None,
        "reminder_count": latest_conv.reminder_count if latest_conv else 0,
        "first_contacted_at": s.first_contacted_at.isoformat() if s.first_contacted_at else None,
        "resolved_at": s.resolved_at.isoformat() if s.resolved_at else None,
        "updated_at": s.updated_at.isoformat() if s.updated_at else None,
    }


@router.get("/metrics")
def get_metrics(db: Session = Depends(get_db)) -> dict[str, Any]:
    return compute_ops_metrics(db)


@router.get("/monitoring")
def get_monitoring(db: Session = Depends(get_db)) -> dict[str, Any]:
    return get_monitoring_snapshot(db)


@router.get("/shipments")
def list_shipments(
    q: str | None = Query(default=None, description="Search AWB, NDR ID, or brand"),
    reason_code: str | None = Query(default=None),
    status: str | None = Query(default=None),
    language: str | None = Query(default=None),
    outcome: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    query = db.query(Shipment)
    if q:
        like = f"%{q.strip()}%"
        query = query.filter(or_(Shipment.awb.ilike(like), Shipment.ndr_id.ilike(like), Shipment.brand.ilike(like)))
    if reason_code:
        query = query.filter(Shipment.reason_code == reason_code)
    if status:
        query = query.filter(Shipment.status == status)
    if outcome:
        query = query.filter(Shipment.outcome == outcome)
    if date_from:
        try:
            dt_from = datetime.fromisoformat(date_from)
            query = query.filter(Shipment.created_at >= dt_from)
        except ValueError:
            pass
    if date_to:
        try:
            dt_to = datetime.fromisoformat(date_to)
            query = query.filter(Shipment.created_at <= dt_to)
        except ValueError:
            pass

    all_ships = query.order_by(Shipment.updated_at.desc()).all()
    rows: list[dict[str, Any]] = []
    for s in all_ships:
        latest_conv = (
            db.query(Conversation)
            .filter(Conversation.shipment_id == s.id)
            .order_by(Conversation.created_at.desc())
            .first()
        )
        lang_val = latest_conv.language if latest_conv else (s.preferred_language or "")
        if language and lang_val != language:
            continue
        rows.append(_serialize_shipment_row(s, latest_conv))

    total = len(rows)
    start = (page - 1) * per_page
    end = start + per_page
    return {
        "items": rows[start:end],
        "total": total,
        "page": page,
        "per_page": per_page,
        "next_page": page + 1 if end < total else None,
    }


@router.get("/shipments/{awb}")
def get_shipment_detail(awb: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    s = db.query(Shipment).filter(Shipment.awb == awb).first()
    if s is None:
        raise HTTPException(status_code=404, detail="Shipment not found")

    convs = (
        db.query(Conversation)
        .filter(Conversation.shipment_id == s.id)
        .order_by(Conversation.created_at.desc())
        .all()
    )
    latest_conv = convs[0] if convs else None
    messages = []
    if latest_conv:
        messages = [
            {
                "id": m.id,
                "sender": m.sender,
                "text": m.text,
                "language": m.language,
                "is_reminder": m.is_reminder,
                "operator_name": m.operator_name,
                "llm_model": m.llm_model,
                "cost_inr": m.cost_inr,
                "created_at": m.created_at.isoformat(),
            }
            for m in latest_conv.messages
        ]

    timeline = (
        db.query(TimelineEvent)
        .filter(TimelineEvent.shipment_id == s.id)
        .order_by(TimelineEvent.created_at.asc())
        .all()
    )
    ops = (
        db.query(TMSOperation)
        .filter(TMSOperation.shipment_id == s.id)
        .order_by(TMSOperation.created_at.desc())
        .all()
    )

    return {
        "shipment": {
            **_serialize_shipment_row(s, latest_conv),
            "address_line1": s.address_line1,
            "address_landmark": s.address_landmark,
            "items": s.items_json,
        },
        "conversation": (
            {
                "id": latest_conv.id,
                "language": latest_conv.language,
                "state": latest_conv.state,
                "owner": latest_conv.owner,
                "assigned_operator": latest_conv.assigned_operator,
                "outcome": latest_conv.outcome,
                "pending_action": latest_conv.pending_action,
                "reminder_count": latest_conv.reminder_count,
                "opted_out": latest_conv.opted_out,
                "messages": messages,
            }
            if latest_conv
            else None
        ),
        "timeline": [
            {
                "id": e.id,
                "event_type": e.event_type,
                "actor": e.actor,
                "execution_status": e.execution_status,
                "correlation_id": e.correlation_id,
                "metadata": e.metadata_json,
                "created_at": e.created_at.isoformat(),
            }
            for e in timeline
        ],
        "tms_operations": [
            {
                "id": o.id,
                "idempotency_key": o.idempotency_key,
                "operation_type": o.operation_type,
                "status": o.status,
                "attempts": o.attempts,
                "last_http_status": o.last_http_status,
                "last_error": o.last_error,
                "reconciled": o.reconciled,
                "created_at": o.created_at.isoformat(),
                "updated_at": o.updated_at.isoformat(),
            }
            for o in ops
        ],
    }


@router.post("/conversations/{conversation_id}/takeover")
def takeover_conversation(
    conversation_id: str,
    payload: OperatorTakeoverRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    conv.owner = "HUMAN"
    conv.assigned_operator = payload.operator_name
    conv.shipment.status = "HUMAN_TAKEOVER"
    db.add(
        TimelineEvent(
            shipment_id=conv.shipment_id,
            awb=conv.awb,
            event_type="HUMAN_TAKEOVER_STARTED",
            actor="OPERATOR",
            execution_status="OK",
            metadata_json={"operator": payload.operator_name, "conversation_id": conv.id},
        )
    )
    db.commit()
    return {"conversation_id": conv.id, "owner": conv.owner, "assigned_operator": conv.assigned_operator}


@router.post("/conversations/{conversation_id}/release")
def release_conversation(
    conversation_id: str,
    payload: OperatorTakeoverRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    conv.owner = "BOT"
    conv.assigned_operator = None
    if conv.shipment.status == "HUMAN_TAKEOVER":
        conv.shipment.status = "IN_PROGRESS" if not conv.outcome else "RESOLVED"
    db.add(
        TimelineEvent(
            shipment_id=conv.shipment_id,
            awb=conv.awb,
            event_type="HUMAN_TAKEOVER_RELEASED",
            actor="OPERATOR",
            execution_status="OK",
            metadata_json={"operator": payload.operator_name, "conversation_id": conv.id},
        )
    )
    db.commit()
    return {"conversation_id": conv.id, "owner": conv.owner}


@router.post("/conversations/{conversation_id}/message")
def send_operator_message(
    conversation_id: str,
    payload: OperatorMessageRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    if conv.opted_out:
        raise HTTPException(status_code=409, detail="Customer has opted out (STOP); messaging blocked")
    # Ensure atomic takeover before human message sends so bot cannot collide
    if conv.owner != "HUMAN":
        conv.owner = "HUMAN"
        conv.assigned_operator = payload.operator_name
        conv.shipment.status = "HUMAN_TAKEOVER"
    msg = Message(
        conversation_id=conv.id,
        sender="OPERATOR",
        text=payload.text.strip(),
        language=conv.language,
        operator_name=payload.operator_name,
    )
    db.add(msg)
    if conv.shipment.first_contacted_at is None:
        conv.shipment.first_contacted_at = datetime.now(timezone.utc)
    db.add(
        TimelineEvent(
            shipment_id=conv.shipment_id,
            awb=conv.awb,
            event_type="OPERATOR_MESSAGE_SENT",
            actor="OPERATOR",
            execution_status="OK",
            metadata_json={"operator": payload.operator_name, "char_count": len(payload.text.strip())},
        )
    )
    db.commit()
    return {
        "id": msg.id,
        "sender": msg.sender,
        "text": msg.text,
        "operator_name": msg.operator_name,
        "owner": conv.owner,
        "created_at": msg.created_at.isoformat(),
    }


@router.post("/conversations/{conversation_id}/reminder")
def trigger_single_reminder(conversation_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    sent = send_single_reminder(db, conv)
    return {
        "conversation_id": conv.id,
        "sent": sent is not None,
        "message": sent,
        "state": conv.state,
        "reminder_count": conv.reminder_count,
    }


@router.post("/poll")
async def trigger_tms_poll(db: Session = Depends(get_db)) -> dict[str, Any]:
    settings = get_settings()
    if not settings.tms_api_key:
        raise HTTPException(status_code=400, detail="TMS_API_KEY is not configured on the server")
    client = TMSClient(api_key=settings.tms_api_key)
    return await poll_open_ndrs_once(db, client, auto_start_chat=True, max_pages=5)


@router.get("/brands")
def list_brand_configs(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    cfgs = db.query(BrandConfig).order_by(BrandConfig.brand_name.asc()).all()
    return [
        {
            "brand_name": c.brand_name,
            "tone": c.tone,
            "allowed_languages": c.allowed_languages,
            "allowed_actions": c.allowed_actions,
            "reminder_enabled": c.reminder_enabled,
            "max_reminders": c.max_reminders,
            "escalation_policy": c.escalation_policy,
            "support_contact": c.support_contact,
            "updated_at": c.updated_at.isoformat(),
        }
        for c in cfgs
    ]


@router.put("/brands/{brand_name}")
def upsert_brand_config(brand_name: str, payload: BrandConfigUpdate, db: Session = Depends(get_db)) -> dict[str, Any]:
    cfg = db.query(BrandConfig).filter(BrandConfig.brand_name == brand_name).first()
    if cfg is None:
        cfg = BrandConfig(brand_name=brand_name)
        db.add(cfg)
    cfg.tone = payload.tone
    cfg.allowed_languages = payload.allowed_languages
    cfg.allowed_actions = payload.allowed_actions
    cfg.reminder_enabled = payload.reminder_enabled
    cfg.max_reminders = payload.max_reminders
    cfg.escalation_policy = payload.escalation_policy
    cfg.support_contact = payload.support_contact
    db.commit()
    return {"brand_name": cfg.brand_name, "status": "saved"}
