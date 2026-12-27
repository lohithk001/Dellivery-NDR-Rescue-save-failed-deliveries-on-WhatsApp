"""Background worker helpers for NDR polling and single-reminder enforcement."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.agent.state_machine import TERMINAL_STATES, send_single_reminder, start_conversation
from app.core.logging import get_logger
from app.db.models import Conversation, PollerCursor
from app.services.ingestion import upsert_ndr_shipment
from app.tms.client import TMSClient, TMSError
from app.tms.rate_limiter import key_fingerprint

logger = get_logger(__name__)


async def poll_open_ndrs_once(db: Session, tms_client: TMSClient, *, auto_start_chat: bool = True, max_pages: int = 10) -> dict:
    """Poll open NDR events from TMS (paginated 50/page) and persist idempotently."""
    cursor = db.query(PollerCursor).filter(PollerCursor.id == "tms_ndr_open").first()
    if cursor is None:
        cursor = PollerCursor(id="tms_ndr_open", last_page=1, last_status="RUNNING", events_ingested=0)
        db.add(cursor)
        db.commit()

    ingested = 0
    started = 0
    tenant_hash = key_fingerprint(tms_client.api_key)
    try:
        async for ev in tms_client.iter_all_ndr(status="open", per_page=50, max_pages=max_pages, db=db):
            shipment, created = upsert_ndr_shipment(
                db,
                ev,
                tms_tenant_hash=tenant_hash,
                source="TMS_POLLER",
            )
            if created:
                ingested += 1
                if auto_start_chat and not shipment.opted_out:
                    start_conversation(db, shipment, tms_tenant_hash=tenant_hash)
                    started += 1
        cursor.last_polled_at = datetime.now(timezone.utc)
        cursor.last_status = "OK"
        cursor.last_error = None
        cursor.events_ingested += ingested
        db.commit()
        return {"status": "OK", "ingested": ingested, "conversations_started": started}
    except TMSError as exc:
        cursor.last_polled_at = datetime.now(timezone.utc)
        cursor.last_status = "ERROR"
        cursor.last_error = str(exc)[:300]
        db.commit()
        logger.warning("TMS poll failed", extra={"extra_data": {"error": str(exc)}})
        return {"status": "ERROR", "error": str(exc), "ingested": ingested}


def process_due_reminders(db: Session, *, reminder_after_minutes: int = 30) -> dict:
    """Send at most one reminder to silent conversations older than threshold; escalate if already reminded."""
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=reminder_after_minutes)
    candidates = (
        db.query(Conversation)
        .filter(
            Conversation.owner == "BOT",
            Conversation.opted_out.is_(False),
            Conversation.is_eval.is_(False),
            Conversation.last_customer_message_at.is_(None),
            ~Conversation.state.in_(list(TERMINAL_STATES) + ["ESCALATED_OPS"]),
        )
        .all()
    )
    reminded = 0
    escalated = 0
    for conv in candidates:
        ref_time = conv.reminder_sent_at if conv.reminder_count >= 1 else conv.created_at
        if ref_time is None:
            continue
        if ref_time.tzinfo is None:
            ref_time = ref_time.replace(tzinfo=timezone.utc)
        if ref_time > cutoff:
            continue
        before = conv.reminder_count
        msg = send_single_reminder(db, conv)
        if msg is not None and conv.reminder_count > before:
            reminded += 1
        elif conv.state == "ESCALATED_OPS":
            escalated += 1
    return {"reminded": reminded, "escalated": escalated}
