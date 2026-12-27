"""NDR event ingestion & normalization (shared by poller, webhook, and eval endpoint)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.agent.language import normalize_language
from app.agent.pii import hash_phone
from app.db.models import Shipment, TimelineEvent


def _parse_iso(value: Any) -> datetime | None:
    if not value or not isinstance(value, str):
        return None
    try:
        v = value.replace("Z", "+00:00")
        dt = datetime.fromisoformat(v)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def upsert_ndr_shipment(
    db: Session,
    ndr_event: dict[str, Any],
    *,
    fallback_awb: str | None = None,
    tms_tenant_hash: str | None = None,
    is_eval: bool = False,
    source: str = "TMS",
    correlation_id: str | None = None,
) -> tuple[Shipment, bool]:
    """Idempotently ingest an NDR event dict into `shipments` + initial timeline event.

    Returns (shipment, created_bool).
    """
    # Handle nested {"shipment": {...}} wrappers defensively
    src = ndr_event.get("shipment") if isinstance(ndr_event.get("shipment"), dict) and "awb" not in ndr_event else ndr_event
    awb = str(src.get("awb") or fallback_awb or "").strip()
    if not awb:
        raise ValueError("NDR event missing awb")

    ndr_id = str(src.get("ndr_id") or src.get("id") or f"NDR-{awb}").strip()
    customer = src.get("customer") if isinstance(src.get("customer"), dict) else {}
    address = src.get("address") if isinstance(src.get("address"), dict) else {}
    items = src.get("items") if isinstance(src.get("items"), list) else []

    existing = db.query(Shipment).filter(Shipment.awb == awb).first()
    if existing is not None:
        # Update non-terminal metadata only; never overwrite resolved outcomes
        if existing.status == "OPEN":
            if src.get("reason_code"):
                existing.reason_code = str(src["reason_code"])
            if src.get("courier_remark"):
                existing.courier_remark = str(src["courier_remark"])
        db.commit()
        return existing, False

    phone = str(customer.get("phone") or src.get("customer_phone") or "")
    pref_lang = normalize_language(customer.get("preferred_language") or src.get("language") or src.get("preferred_language"))

    shipment = Shipment(
        awb=awb,
        ndr_id=ndr_id,
        tms_tenant_hash=tms_tenant_hash,
        brand=str(src.get("brand") or "Unknown"),
        reason_code=str(src.get("reason_code") or "CUSTOMER_NOT_REACHABLE"),
        courier_remark=str(src.get("courier_remark") or ""),
        attempt_no=int(src.get("attempt_no") or 1),
        attempted_at=_parse_iso(src.get("attempted_at")),
        payment_mode=str(src.get("payment_mode") or "COD"),
        cod_amount=int(src.get("cod_amount") or 0),
        customer_name=str(customer.get("name") or src.get("customer_name") or "Customer"),
        customer_phone=phone,
        phone_hash=hash_phone(phone),
        preferred_language=pref_lang,
        address_line1=str(address.get("line1") or ""),
        address_landmark=str(address.get("landmark") or ""),
        address_city=str(address.get("city") or ""),
        address_pincode=str(address.get("pincode") or ""),
        items_json=items,
        status="OPEN",
        is_eval=is_eval,
    )
    db.add(shipment)
    db.flush()

    db.add(
        TimelineEvent(
            shipment_id=shipment.id,
            awb=shipment.awb,
            event_type="NDR_EVENT_RECEIVED",
            actor=source,
            execution_status="OK",
            correlation_id=correlation_id,
            metadata_json={
                "ndr_id": ndr_id,
                "reason_code": shipment.reason_code,
                "courier_remark": shipment.courier_remark,
                "attempt_no": shipment.attempt_no,
                "brand": shipment.brand,
                "city": shipment.address_city,
            },
        )
    )
    db.commit()
    return shipment, True
