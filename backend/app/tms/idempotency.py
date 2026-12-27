"""Deterministic idempotency keys and TMS state reconciliation helpers."""

from __future__ import annotations

import hashlib
import json
from typing import Any


def build_idempotency_key(awb: str, operation_type: str, payload: dict[str, Any]) -> str:
    """Create a stable, deterministic Idempotency-Key for a logical TMS write."""
    canonical = json.dumps(
        {
            "awb": awb.strip().upper(),
            "op": operation_type.strip().upper(),
            "payload": payload,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:32]
    return f"dlv-{operation_type.lower()}-{digest}"


def _stringify_deep(obj: Any) -> str:
    try:
        return json.dumps(obj, sort_keys=True, ensure_ascii=False).lower()
    except Exception:
        return str(obj).lower()


def check_write_landed(
    operation_type: str,
    payload: dict[str, Any],
    shipment_snapshot: dict[str, Any] | None,
) -> bool:
    """Best-effort reconciliation: inspect GET /v1/shipments/{awb} to check if a write committed.

    Because the exact live response schema of GET /v1/shipments/{awb} is verified only
    against a live sandbox tenant, this checks both structured fields and timeline entries
    conservatively (preferring false-negative -> idempotent retry over false-positive).
    """
    if not shipment_snapshot or not isinstance(shipment_snapshot, dict):
        return False

    # Support nested {"shipment": {...}, "timeline": [...]} or flat {...}
    shipment_obj = shipment_snapshot.get("shipment") if isinstance(shipment_snapshot.get("shipment"), dict) else shipment_snapshot
    timeline = shipment_snapshot.get("timeline") or shipment_snapshot.get("events") or shipment_obj.get("timeline") or []
    blob = _stringify_deep(shipment_snapshot)
    op = operation_type.upper()

    if op == "REATTEMPT":
        target_date = str(payload.get("date", "")).lower()
        target_slot = str(payload.get("slot", "")).lower()
        if not target_date or not target_slot:
            return False
        # Check timeline events first for high precision
        if isinstance(timeline, list):
            for ev in timeline:
                ev_str = _stringify_deep(ev)
                if "reattempt" in ev_str or "reschedul" in ev_str:
                    if target_date in ev_str and target_slot in ev_str:
                        return True
        # Check explicit fields on shipment object
        next_att = shipment_obj.get("next_attempt") or shipment_obj.get("reattempt") or {}
        if isinstance(next_att, dict):
            if str(next_att.get("date", "")).lower() == target_date and str(next_att.get("slot", "")).lower() == target_slot:
                return True
        return False

    if op == "ADDRESS_UPDATE":
        target_pin = str(payload.get("pincode", "")).strip()
        target_line1 = str(payload.get("line1", "")).strip().lower()
        addr = shipment_obj.get("address")
        if isinstance(addr, dict):
            addr_pin = str(addr.get("pincode", "")).strip()
            addr_line1 = str(addr.get("line1", "")).strip().lower()
            if target_pin and addr_pin == target_pin and target_line1 and target_line1 in addr_line1:
                return True
        if isinstance(timeline, list):
            for ev in timeline:
                ev_str = _stringify_deep(ev)
                if "address" in ev_str and target_pin and target_pin in ev_str and target_line1 and target_line1 in ev_str:
                    return True
        return False

    if op == "PREPAID":
        pm = str(shipment_obj.get("payment_mode", "")).strip().lower()
        if pm == "prepaid":
            return True
        if isinstance(timeline, list):
            for ev in timeline:
                ev_str = _stringify_deep(ev)
                if "prepaid" in ev_str or "payment_mode" in ev_str:
                    return True
        return False

    if op == "RTO":
        status = str(shipment_obj.get("status", "")).strip().lower()
        if "rto" in status:
            return True
        if isinstance(timeline, list):
            for ev in timeline:
                ev_str = _stringify_deep(ev)
                if "rto" in ev_str and ("confirm" in ev_str or "initiat" in ev_str or "mark" in ev_str or "event" in ev_str):
                    return True
        return False

    if op == "OPT_OUT":
        if shipment_obj.get("opted_out") is True or shipment_obj.get("opt_out") is True:
            return True
        if "opt_out" in blob or "opted_out" in blob or "opt-out" in blob:
            if isinstance(timeline, list):
                for ev in timeline:
                    ev_str = _stringify_deep(ev)
                    if "opt" in ev_str and "out" in ev_str:
                        return True
        return False

    return False


def parse_serviceability_response(data: dict[str, Any] | None) -> bool | None:
    """Interpret GET /v1/pincodes/{pincode} defensively.

    Returns True (serviceable), False (unserviceable), or None (unknown/unrecognized schema).
    """
    if not data or not isinstance(data, dict):
        return None
    for key in ("serviceable", "is_serviceable", "deliverable", "available", "ok"):
        val = data.get(key)
        if isinstance(val, bool):
            return val
    nested = data.get("data")
    if isinstance(nested, dict):
        for key in ("serviceable", "is_serviceable", "deliverable", "available"):
            val = nested.get(key)
            if isinstance(val, bool):
                return val
    status = str(data.get("status", "")).lower()
    if status in {"serviceable", "active", "available"}:
        return True
    if status in {"unserviceable", "not_serviceable", "inactive", "unavailable"}:
        return False
    return None
