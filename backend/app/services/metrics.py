"""Metrics computed strictly from persisted database records (zero hardcoded values)."""

from __future__ import annotations

import statistics
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Conversation, Message, Shipment, TMSOperation, TMSRequestLog

RESCUED_OUTCOMES = frozenset({"NEW_DELIVERY_SLOT", "ADDRESS_CORRECTED", "SWITCH_TO_PREPAID"})
RESOLVED_OUTCOMES = RESCUED_OUTCOMES | frozenset({"RTO_CONFIRMED", "OPT_OUT", "CLOSED_ABUSE"})


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def compute_ops_metrics(db: Session) -> dict[str, Any]:
    """Compute overview KPIs with explicit definitions and denominators."""
    shipments = db.query(Shipment).all()
    total_ndrs = len(shipments)

    contacted = sum(1 for s in shipments if s.first_contacted_at is not None)
    resolved = sum(1 for s in shipments if s.outcome in RESOLVED_OUTCOMES)
    rescued = sum(1 for s in shipments if s.outcome in RESCUED_OUTCOMES)
    rto_confirmed = sum(1 for s in shipments if s.outcome == "RTO_CONFIRMED")
    opted_out = sum(1 for s in shipments if s.opted_out or s.outcome == "OPT_OUT")
    escalated = sum(1 for s in shipments if s.status == "ESCALATED_OPS")
    pending = sum(
        1
        for s in shipments
        if s.status in {"OPEN", "CONTACTED", "IN_PROGRESS", "AWAITING_CONFIRMATION", "HUMAN_TAKEOVER", "ESCALATED_OPS"}
    )

    rescue_pct = round((rescued / contacted) * 100.0, 1) if contacted > 0 else 0.0

    resolve_minutes: list[float] = []
    for s in shipments:
        c_at = _ensure_utc(s.first_contacted_at)
        r_at = _ensure_utc(s.resolved_at)
        if c_at and r_at and r_at >= c_at:
            resolve_minutes.append((r_at - c_at).total_seconds() / 60.0)

    avg_resolve_min = round(sum(resolve_minutes) / len(resolve_minutes), 2) if resolve_minutes else None
    median_resolve_min = round(statistics.median(resolve_minutes), 2) if resolve_minutes else None

    # Breakdowns
    by_reason: dict[str, int] = {}
    by_status: dict[str, int] = {}
    by_outcome: dict[str, int] = {}
    by_brand: dict[str, int] = {}
    for s in shipments:
        by_reason[s.reason_code] = by_reason.get(s.reason_code, 0) + 1
        by_status[s.status] = by_status.get(s.status, 0) + 1
        if s.outcome:
            by_outcome[s.outcome] = by_outcome.get(s.outcome, 0) + 1
        by_brand[s.brand] = by_brand.get(s.brand, 0) + 1

    # Cost accounting (LLM tokens + outbound messaging)
    settings = get_settings()
    total_llm_cost = float(db.query(func.coalesce(func.sum(Message.cost_inr), 0.0)).scalar() or 0.0)
    outbound_msgs = int(db.query(func.count(Message.id)).filter(Message.sender == "BOT").scalar() or 0)
    total_msg_cost = outbound_msgs * settings.whatsapp_msg_cost_inr
    total_cost_inr = round(total_llm_cost + total_msg_cost, 2)
    cost_per_rescued_inr = round(total_cost_inr / rescued, 2) if rescued > 0 else None

    # TMS operation health
    ops_failed = int(db.query(func.count(TMSOperation.id)).filter(TMSOperation.status == "FAILED").scalar() or 0)
    ops_ambiguous = int(db.query(func.count(TMSOperation.id)).filter(TMSOperation.status == "AMBIGUOUS").scalar() or 0)
    ops_reconciled = int(db.query(func.count(TMSOperation.id)).filter(TMSOperation.reconciled.is_(True)).scalar() or 0)
    ops_succeeded = int(db.query(func.count(TMSOperation.id)).filter(TMSOperation.status == "SUCCEEDED").scalar() or 0)
    human_takeover = int(db.query(func.count(Conversation.id)).filter(Conversation.owner == "HUMAN").scalar() or 0)

    return {
        "total_ndrs": total_ndrs,
        "contacted": contacted,
        "resolved": resolved,
        "rescued": rescued,
        "rescue_pct": rescue_pct,
        "rto_confirmed": rto_confirmed,
        "opted_out": opted_out,
        "escalated": escalated,
        "pending": pending,
        "human_takeover_active": human_takeover,
        "avg_time_to_resolve_minutes": avg_resolve_min,
        "median_time_to_resolve_minutes": median_resolve_min,
        "total_cost_inr": total_cost_inr,
        "cost_per_rescued_inr": cost_per_rescued_inr,
        "by_reason": by_reason,
        "by_status": by_status,
        "by_outcome": by_outcome,
        "by_brand": by_brand,
        "tms_ops": {
            "succeeded": ops_succeeded,
            "reconciled": ops_reconciled,
            "ambiguous": ops_ambiguous,
            "failed": ops_failed,
        },
        "definitions": {
            "rescue_pct": "rescued (NEW_DELIVERY_SLOT + ADDRESS_CORRECTED + SWITCH_TO_PREPAID) / contacted * 100",
            "avg_time_to_resolve_minutes": "mean minutes from first_contacted_at to resolved_at",
            "cost_per_rescued_inr": "(sum(LLM cost_inr) + outbound_bot_msgs * WHATSAPP_MSG_COST_INR) / rescued",
        },
    }


def get_monitoring_snapshot(db: Session) -> dict[str, Any]:
    """Return operational monitoring data (failed TMS calls, pending/ambiguous writes, reminders)."""
    failed_reqs = (
        db.query(TMSRequestLog)
        .filter((TMSRequestLog.status_code >= 400) | (TMSRequestLog.status_code.is_(None)))
        .order_by(TMSRequestLog.created_at.desc())
        .limit(50)
        .all()
    )
    pending_ops = (
        db.query(TMSOperation)
        .filter(TMSOperation.status.in_(["PENDING", "IN_FLIGHT", "AMBIGUOUS", "FAILED"]))
        .order_by(TMSOperation.updated_at.desc())
        .limit(50)
        .all()
    )
    escalated_convs = (
        db.query(Conversation)
        .filter(Conversation.state.in_(["ESCALATED_OPS", "CLOSED_ABUSE"]) | (Conversation.owner == "HUMAN"))
        .order_by(Conversation.updated_at.desc())
        .limit(50)
        .all()
    )
    reminded_count = int(db.query(func.count(Conversation.id)).filter(Conversation.reminder_count >= 1).scalar() or 0)

    return {
        "failed_tms_requests": [
            {
                "id": r.id,
                "method": r.method,
                "path_pattern": r.path_pattern,
                "status_code": r.status_code,
                "latency_ms": r.latency_ms,
                "attempt": r.attempt,
                "correlation_id": r.correlation_id,
                "error_summary": r.error_summary,
                "created_at": r.created_at.isoformat(),
            }
            for r in failed_reqs
        ],
        "pending_or_failed_operations": [
            {
                "id": o.id,
                "awb": o.awb,
                "operation_type": o.operation_type,
                "status": o.status,
                "attempts": o.attempts,
                "last_http_status": o.last_http_status,
                "last_error": o.last_error,
                "reconciled": o.reconciled,
                "idempotency_key": o.idempotency_key,
                "updated_at": o.updated_at.isoformat(),
            }
            for o in pending_ops
        ],
        "escalations": [
            {
                "conversation_id": c.id,
                "awb": c.awb,
                "state": c.state,
                "owner": c.owner,
                "outcome": c.outcome,
                "reminder_count": c.reminder_count,
                "updated_at": c.updated_at.isoformat(),
            }
            for c in escalated_convs
        ],
        "reminders_sent_total": reminded_count,
    }
