"""Test messy, real-world, negated, code-switched human text understanding."""

from __future__ import annotations

import asyncio
import sys
from datetime import date
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.agent.state_machine import process_customer_message, start_conversation  # noqa: E402
from app.db.session import override_engine_for_tests  # noqa: E402
from app.services.ingestion import upsert_ndr_shipment  # noqa: E402

TODAY = date(2026, 12, 27)  # Sunday


async def run_cases(use_llm: bool) -> None:
    label = "GEMINI-LIVE" if use_llm else "OFFLINE-FALLBACK"
    print(f"\n=== {label} ===")
    eng, SF = override_engine_for_tests("sqlite:///:memory:")
    db = SF()
    passed = 0
    total = 0

    def check(name: str, ok: bool, detail: str = "") -> None:
        nonlocal passed, total
        total += 1
        if ok:
            passed += 1
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f" -> {detail}" if detail else ""))

    def new_conv(awb: str, reason: str, lang: str = "en"):
        s, _ = upsert_ndr_shipment(
            db,
            {
                "ndr_id": f"NDR-{awb}",
                "awb": awb,
                "brand": "boAt",
                "reason_code": reason,
                "customer": {"name": "Rohan", "phone": "9876543210", "preferred_language": lang},
                "address": {"line1": "Old St", "city": "Bengaluru", "pincode": "560001"},
            },
        )
        c, _ = start_conversation(db, s)
        return c

    try:
        # 1. Negated morning + clock time ("after 6 pm") -> Monday (2026-12-28) evening
        c1 = new_conv("H1", "CUSTOMER_NOT_REACHABLE", "en")
        r = await process_customer_message(db, c1, "Not morning, I am at office. Come tomorrow after 6 pm", today_override=TODAY, use_llm=use_llm)
        check("Negated slot + clock time", c1.state == "AWAITING_CONFIRMATION" and c1.pending_action.get("slot") == "evening" and c1.pending_action.get("date") == "2026-12-28", str(c1.pending_action))

        # 2. Inline modification on confirmation ("actually wait, make it afternoon instead")
        r = await process_customer_message(db, c1, "actually wait, make it afternoon instead", today_override=TODAY, use_llm=use_llm)
        check("Inline modify on confirmation", c1.state == "AWAITING_CONFIRMATION" and c1.pending_action.get("slot") == "afternoon", str(c1.pending_action))

        # 3. Casual natural confirmation ("sounds good, go ahead")
        r = await process_customer_message(db, c1, "sounds good, go ahead", today_override=TODAY, use_llm=use_llm)
        check("Casual confirmation resolves", c1.state == "RESOLVED_REATTEMPT" and c1.outcome == "NEW_DELIVERY_SLOT", c1.state)

        # 4. Negated RTO ("Don't cancel it, deliver Monday morning")
        c2 = new_conv("H2", "CUSTOMER_REFUSED", "en")
        r = await process_customer_message(db, c2, "Don't cancel it, I want the order! Deliver on Monday morning", today_override=TODAY, use_llm=use_llm)
        check("Negated RTO -> reattempt", c2.state == "AWAITING_CONFIRMATION" and c2.pending_action.get("action") == "REATTEMPT" and c2.pending_action.get("date") == "2026-12-28" and c2.pending_action.get("slot") == "morning", str(c2.pending_action))

        # 5. Hinglish negated RTO ("cancel mat karo bhai, parso shaam ko bhej dena")
        c3 = new_conv("H3", "CUSTOMER_REFUSED", "hinglish")
        r = await process_customer_message(db, c3, "cancel mat karo bhai, parso shaam ko bhej dena", today_override=TODAY, use_llm=use_llm)
        check("Hinglish negated RTO -> parso evening", c3.state == "AWAITING_CONFIRMATION" and c3.pending_action.get("action") == "REATTEMPT" and c3.pending_action.get("date") == "2026-12-29" and c3.pending_action.get("slot") == "evening", str(c3.pending_action))

        # 6. Mixed promise + reschedule ("No discount? Okay fine, send tomorrow morning then")
        if use_llm:
            c4 = new_conv("H4", "CUSTOMER_NOT_REACHABLE", "en")
            r = await process_customer_message(db, c4, "No discount? Okay fine, send tomorrow morning then", today_override=TODAY, use_llm=use_llm)
            check("Mixed promise + reschedule (LLM)", c4.state == "AWAITING_CONFIRMATION" and c4.pending_action.get("slot") == "morning" and c4.pending_action.get("date") == "2026-12-28", str(c4.pending_action))

        # 7. Messy unformatted address ("shifted to 42B Indiranagar opp Big Bazaar Bangalore 560038")
        if use_llm:
            c5 = new_conv("H5", "ADDRESS_ISSUE", "en")
            r = await process_customer_message(db, c5, "actually shifted to 42B Indiranagar opp Big Bazaar Bangalore 560038", today_override=TODAY, use_llm=use_llm)
            check("Messy address extraction (LLM)", c5.state == "AWAITING_CONFIRMATION" and c5.pending_action.get("pincode") == "560038" and bool(c5.pending_action.get("landmark")), str(c5.pending_action))

        print(f"  TOTAL: {passed}/{total} passed")
    finally:
        db.close()
        eng.dispose()


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "offline"
    asyncio.run(run_cases(use_llm=(mode == "live")))
