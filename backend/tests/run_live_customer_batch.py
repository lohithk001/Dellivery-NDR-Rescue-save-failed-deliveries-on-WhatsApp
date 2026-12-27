"""Run real live customer interactions against the user's DB, Gemini 3.5 Flash Lite, and TMS sandbox.

Picks 5 untouched shipments (1 per reason_code across EN, HI, Hinglish, TA) + 1 STOP opt-out + 1 abuse close,
interacts as real customers, writes back to the real TMS sandbox, and verifies each via GET /v1/shipments/{awb}.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.agent.state_machine import process_customer_message  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.db.models import Conversation, Shipment  # noqa: E402
from app.db.session import get_session_factory  # noqa: E402
from app.tms.client import TMSClient  # noqa: E402


async def main() -> None:
    settings = get_settings()
    if not settings.tms_api_key:
        raise RuntimeError("TMS_API_KEY missing in .env")

    db = get_session_factory()()
    tms = TMSClient(api_key=settings.tms_api_key)
    results = []

    try:
        def pick_one(reason: str, exclude_awbs: set[str]):
            q = (
                db.query(Conversation)
                .join(Shipment)
                .filter(
                    Shipment.reason_code == reason,
                    Conversation.state == "AWAITING_ACTION",
                    Conversation.owner == "BOT",
                    ~Shipment.awb.in_(list(exclude_awbs)) if exclude_awbs else True,
                )
                .order_by(Shipment.awb.asc())
                .first()
            )
            return q

        used: set[str] = set()
        plan = []

        c_nr = pick_one("CUSTOMER_NOT_REACHABLE", used)
        if c_nr:
            used.add(c_nr.awb)
            plan.append((c_nr, "en_reattempt_negated", ["Not morning, I am at office. Come tomorrow after 6 pm", "sounds good, go ahead"], True))

        c_addr = pick_one("ADDRESS_ISSUE", used)
        if c_addr:
            used.add(c_addr.awb)
            pin = c_addr.shipment.address_pincode if len(c_addr.shipment.address_pincode or "") == 6 else "560038"
            plan.append((c_addr, "hinglish_invalid_then_valid_addr", [f"Address galat hai. Flat 302, Shanti Apartments, SBI ATM ke paas, pincode {pin[:5]}", f"Sorry, {pin} hai", "Haan sahi hai"], True))

        c_cod = pick_one("COD_NOT_READY", used)
        if c_cod:
            used.add(c_cod.awb)
            plan.append((c_cod, "hi_prepaid", ["नकद नहीं था। क्या मैं ऑनलाइन भुगतान कर सकता हूँ?", "हाँ, सही है"], True))

        c_ref = pick_one("CUSTOMER_REFUSED", used)
        if c_ref:
            used.add(c_ref.awb)
            plan.append((c_ref, "ta_rto", ["நான் இதை ஆர்டர் செய்யவில்லை. ரத்து செய்யுங்கள்.", "ஆம், சரி"], True))

        c_fut = pick_one("FUTURE_DELIVERY_REQUESTED", used)
        if c_fut:
            used.add(c_fut.awb)
            plan.append((c_fut, "hinglish_negated_rto_reattempt", ["cancel mat karo bhai, parso shaam ko bhej dena", "Haan sahi hai"], True))

        c_stop = pick_one("CUSTOMER_NOT_REACHABLE", used)
        if c_stop:
            used.add(c_stop.awb)
            plan.append((c_stop, "hinglish_stop_opt_out", ["stop bhejna band karo", "hello?"], True))

        c_abuse = pick_one("CUSTOMER_NOT_REACHABLE", used)
        if c_abuse:
            used.add(c_abuse.awb)
            plan.append((c_abuse, "en_abuse_no_writeback", ["You people are useless idiots, stop wasting my time"], False))

        for conv, label, turns, verify_tms in plan:
            print(f"\n--- {label} | AWB={conv.awb} | reason={conv.shipment.reason_code} ---")
            for t in turns:
                res = await process_customer_message(
                    db, conv, t, tms_client=tms, use_llm=bool(settings.gemini_api_key)
                )
                print(f"  Customer: {t}")
                print(f"  Bot ({res.state}/{res.language}/{res.action_taken}): {res.replies}")

            tms_status = None
            if verify_tms:
                snap = await tms.get_shipment(conv.awb, db=db)
                tms_status = {
                    "status": snap.get("status"),
                    "payment_mode": snap.get("payment_mode"),
                    "opted_out": snap.get("opted_out"),
                    "next_attempt": snap.get("next_attempt"),
                    "address": snap.get("address"),
                }
                print(f"  TMS verified: {json.dumps(tms_status, ensure_ascii=False)}")

            results.append(
                {
                    "label": label,
                    "awb": conv.awb,
                    "state": conv.state,
                    "outcome": conv.outcome,
                    "tms": tms_status,
                }
            )

        print("\n=== LIVE SUMMARY ===")
        print(json.dumps(results, indent=2, ensure_ascii=False))
    finally:
        db.close()


if __name__ == "__main__":
    asyncio.run(main())
