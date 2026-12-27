"""TMS webhook receiver (ndr.created) — complements reliable polling."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.agent.state_machine import start_conversation
from app.core.config import get_settings
from app.db.session import get_db
from app.services.ingestion import upsert_ndr_shipment

router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])


@router.post("/tms")
def receive_tms_webhook(
    payload: dict[str, Any],
    x_webhook_secret: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    secret = get_settings().webhook_secret
    if secret and x_webhook_secret != secret:
        raise HTTPException(status_code=401, detail="Invalid webhook secret")

    event_data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
    cid = uuid.uuid4().hex[:16]
    shipment, created = upsert_ndr_shipment(db, event_data, source="TMS_WEBHOOK", correlation_id=cid)
    conv_id = None
    if created and not shipment.opted_out:
        conv, _ = start_conversation(db, shipment, correlation_id=cid)
        conv_id = conv.id
    return {"status": "accepted", "awb": shipment.awb, "created": created, "conversation_id": conv_id}
