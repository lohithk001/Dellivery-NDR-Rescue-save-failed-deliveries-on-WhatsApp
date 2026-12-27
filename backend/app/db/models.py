"""SQLAlchemy 2.0 ORM models for Dellivery Rescue OS.

Portable across PostgreSQL (production) and SQLite (local tests).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_id(prefix: str = "") -> str:
    raw = uuid.uuid4().hex
    return f"{prefix}{raw}" if prefix else raw


class Base(DeclarativeBase):
    pass


class BrandConfig(Base):
    """Per-brand configuration (G2): tone, languages, allowed actions, policies."""

    __tablename__ = "brand_configs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("brd_"))
    brand_name: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    tone: Mapped[str] = mapped_column(String(40), default="warm_concise")  # warm_concise | formal | friendly
    allowed_languages: Mapped[list[str]] = mapped_column(
        JSON, default=lambda: ["en", "hi", "hinglish", "ta"]
    )
    allowed_actions: Mapped[list[str]] = mapped_column(
        JSON, default=lambda: ["reattempt", "address_update", "prepaid", "rto"]
    )
    reminder_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    max_reminders: Mapped[int] = mapped_column(Integer, default=1)
    escalation_policy: Mapped[str] = mapped_column(String(64), default="hand_to_ops_after_reminder")
    support_contact: Mapped[str] = mapped_column(String(120), default="Dellivery Ops Desk")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Shipment(Base):
    """Persisted NDR shipment record."""

    __tablename__ = "shipments"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("shp_"))
    awb: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    ndr_id: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    tms_tenant_hash: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)

    brand: Mapped[str] = mapped_column(String(120), index=True, default="Unknown")
    reason_code: Mapped[str] = mapped_column(String(64), index=True)
    courier_remark: Mapped[str] = mapped_column(Text, default="")
    attempt_no: Mapped[int] = mapped_column(Integer, default=1)
    attempted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    payment_mode: Mapped[str] = mapped_column(String(32), default="COD")
    cod_amount: Mapped[int] = mapped_column(Integer, default=0)

    # Customer PII stored ONLY in DB; masked before LLM prompts and logs
    customer_name: Mapped[str] = mapped_column(String(160), default="Customer")
    customer_phone: Mapped[str] = mapped_column(String(32), default="")
    phone_hash: Mapped[str] = mapped_column(String(64), index=True, default="")
    preferred_language: Mapped[str | None] = mapped_column(String(16), nullable=True)

    address_line1: Mapped[str] = mapped_column(Text, default="")
    address_landmark: Mapped[str] = mapped_column(Text, default="")
    address_city: Mapped[str] = mapped_column(String(120), default="")
    address_pincode: Mapped[str] = mapped_column(String(16), default="")
    items_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)

    # Operational lifecycle
    status: Mapped[str] = mapped_column(String(48), index=True, default="OPEN")
    # OPEN | CONTACTED | IN_PROGRESS | AWAITING_CONFIRMATION | RESOLVED | RTO_CONFIRMED | OPTED_OUT | CLOSED_ABUSE | ESCALATED_OPS | HUMAN_TAKEOVER
    outcome: Mapped[str | None] = mapped_column(String(48), index=True, nullable=True)
    # NEW_DELIVERY_SLOT | ADDRESS_CORRECTED | SWITCH_TO_PREPAID | RTO_CONFIRMED | OPT_OUT | CLOSED_ABUSE | NO_RESPONSE | HUMAN_REVIEW
    opted_out: Mapped[bool] = mapped_column(Boolean, default=False)
    is_eval: Mapped[bool] = mapped_column(Boolean, default=False, index=True)

    first_contacted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    conversations: Mapped[list["Conversation"]] = relationship(
        back_populates="shipment", cascade="all, delete-orphan"
    )
    timeline_events: Mapped[list["TimelineEvent"]] = relationship(
        back_populates="shipment", cascade="all, delete-orphan"
    )
    tms_operations: Mapped[list["TMSOperation"]] = relationship(
        back_populates="shipment", cascade="all, delete-orphan"
    )


class Conversation(Base):
    """Explicit state-machine conversation tied to a shipment."""

    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("cnv_"))
    shipment_id: Mapped[str] = mapped_column(ForeignKey("shipments.id", ondelete="CASCADE"), index=True)
    awb: Mapped[str] = mapped_column(String(120), index=True)
    tms_tenant_hash: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)

    language: Mapped[str] = mapped_column(String(16), index=True, default="en")
    state: Mapped[str] = mapped_column(String(48), index=True, default="AWAITING_ACTION")
    # Explicit states:
    # INIT | AWAITING_ACTION | COLLECTING_DETAILS | AWAITING_CONFIRMATION |
    # WRITING_TMS | RESOLVED_REATTEMPT | RESOLVED_ADDRESS | RESOLVED_PREPAID |
    # RESOLVED_RTO | OPTED_OUT | CLOSED_ABUSE | ESCALATED_OPS
    owner: Mapped[str] = mapped_column(String(16), index=True, default="BOT")  # BOT | HUMAN
    assigned_operator: Mapped[str | None] = mapped_column(String(120), nullable=True)

    pending_action: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    collected_data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    outcome: Mapped[str | None] = mapped_column(String(48), index=True, nullable=True)

    reminder_count: Mapped[int] = mapped_column(Integer, default=0)
    reminder_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    opted_out: Mapped[bool] = mapped_column(Boolean, default=False)
    is_eval: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    eval_key_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_customer_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    shipment: Mapped["Shipment"] = relationship(back_populates="conversations")
    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan", order_by="Message.created_at"
    )


class Message(Base):
    """Single message in a customer conversation."""

    __tablename__ = "messages"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("msg_"))
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )
    sender: Mapped[str] = mapped_column(String(16))  # CUSTOMER | BOT | OPERATOR | SYSTEM
    text: Mapped[str] = mapped_column(Text)
    language: Mapped[str] = mapped_column(String(16), default="en")
    is_reminder: Mapped[bool] = mapped_column(Boolean, default=False)
    operator_name: Mapped[str | None] = mapped_column(String(120), nullable=True)

    llm_model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_inr: Mapped[float] = mapped_column(Float, default=0.0)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    conversation: Mapped["Conversation"] = relationship(back_populates="messages")


class TimelineEvent(Base):
    """Immutable per-shipment audit timeline (PII-scrubbed metadata)."""

    __tablename__ = "timeline_events"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("evt_"))
    shipment_id: Mapped[str] = mapped_column(ForeignKey("shipments.id", ondelete="CASCADE"), index=True)
    awb: Mapped[str] = mapped_column(String(120), index=True)
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    actor: Mapped[str] = mapped_column(String(48), default="SYSTEM")  # SYSTEM | BOT | CUSTOMER | OPERATOR | TMS
    execution_status: Mapped[str] = mapped_column(String(24), default="OK")  # OK | FAILED | PENDING | SKIPPED
    correlation_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    shipment: Mapped["Shipment"] = relationship(back_populates="timeline_events")


class TMSOperation(Base):
    """Persistent outbox for idempotent TMS writes and lost-response reconciliation."""

    __tablename__ = "tms_operations"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_tms_operations_idempotency_key"),
        Index("ix_tms_operations_awb_type", "awb", "operation_type"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("op_"))
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    shipment_id: Mapped[str] = mapped_column(ForeignKey("shipments.id", ondelete="CASCADE"), index=True)
    awb: Mapped[str] = mapped_column(String(120), index=True)
    operation_type: Mapped[str] = mapped_column(String(32))  # REATTEMPT | ADDRESS_UPDATE | PREPAID | RTO | OPT_OUT
    request_payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(24), index=True, default="PENDING")
    # PENDING | IN_FLIGHT | AMBIGUOUS | SUCCEEDED | FAILED
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    response_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    reconciled: Mapped[bool] = mapped_column(Boolean, default=False)
    correlation_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    shipment: Mapped["Shipment"] = relationship(back_populates="tms_operations")


class OptOut(Base):
    """Persistent opt-out registry (stores SHA-256 phone hash, never raw phone)."""

    __tablename__ = "opt_outs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("opt_"))
    awb: Mapped[str] = mapped_column(String(120), index=True)
    phone_hash: Mapped[str] = mapped_column(String(64), index=True)
    reason: Mapped[str] = mapped_column(String(64), default="CUSTOMER_STOP")
    tms_synced: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class TMSRequestLog(Base):
    """PII-free telemetry for outbound TMS calls (ops monitoring)."""

    __tablename__ = "tms_request_logs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("req_"))
    method: Mapped[str] = mapped_column(String(16))
    path_pattern: Mapped[str] = mapped_column(String(120))
    status_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    correlation_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_summary: Mapped[str | None] = mapped_column(String(240), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class PollerCursor(Base):
    """Durable polling checkpoint for TMS NDR feed."""

    __tablename__ = "poller_cursors"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default="tms_ndr_open")
    last_page: Mapped[int] = mapped_column(Integer, default=1)
    last_polled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_status: Mapped[str] = mapped_column(String(32), default="IDLE")
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    events_ingested: Mapped[int] = mapped_column(Integer, default=0)
