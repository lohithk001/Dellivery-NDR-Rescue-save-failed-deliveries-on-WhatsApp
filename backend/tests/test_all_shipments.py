"""Simulate realistic customer conversations across EVERY shipment in dellivery_rescue.db.

Default mode (`copy`): copies backend/dellivery_rescue.db to a temp file and exercises
all untouched shipments using the real state machine + verified-shape mock TMS transport,
so every real shipment record, brand, city, pincode, language, and reason_code is tested
without exhausting the 30 rpm live TMS rate limit or mutating the user's DB.
"""

from __future__ import annotations

import asyncio
import collections
import json
import shutil
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

import httpx

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.agent.guardrails import contains_forbidden_promise  # noqa: E402
from app.agent.state_machine import process_customer_message, send_single_reminder  # noqa: E402
from app.db.models import Conversation, Shipment  # noqa: E402
from app.db.session import override_engine_for_tests  # noqa: E402
from app.tms.client import TMSClient  # noqa: E402
from app.tms.rate_limiter import SlidingWindowRateLimiter  # noqa: E402

# City -> verified serviceable pincode from pilot pack
CITY_PIN = {
    "Bengaluru": "560038",
    "Chennai": "600020",
    "Coimbatore": "641012",
    "Delhi": "110016",
    "Hyderabad": "500032",
    "Jaipur": "302017",
    "Lucknow": "226010",
    "Mumbai": "400021",
    "Patna": "800012",
    "Pune": "411021",
}

CONFIRM_YES = {
    "en": "Yes, correct",
    "hinglish": "Haan sahi hai",
    "hi": "हाँ, सही है",
    "ta": "ஆம், சரி",
}

REATTEMPT_MSGS = {
    "en": [
        "Sorry I missed it. Please come tomorrow morning",
        "Not morning, I am at office. Come tomorrow after 6 pm",
        "Deliver day after tomorrow in the afternoon please",
    ],
    "hinglish": [
        "Sorry phone band tha, kal shaam ko bhej do",
        "Main ghar pe nahi tha, parso dopahar theek hai",
        "Haan chahiye, kal subah aa jao bhaiya",
    ],
    "hi": [
        "माफ़ कीजिए, फ़ोन बंद था। कल सुबह भेज दीजिए।",
        "हाँ चाहिए, परसों शाम में आ जाइए।",
        "कल दोपहर को भेज दीजिए।",
    ],
    "ta": [
        "ஆம் வேண்டும். நாளை காலை வாருங்கள்.",
        "மன்னிக்கவும், நாளை மறுநாள் மாலை அனுப்புங்கள்.",
        "நாளை மதியம் அனுப்புங்கள்.",
    ],
}

ADDRESS_MSGS = {
    "en": "The address is wrong. It is Flat 302, Shanti Apartments, near SBI ATM, pincode {pin}",
    "hinglish": "Address galat hai. House 14, Sector 21, Reliance Fresh ke paas, pincode {pin}",
    "hi": "पता गलत है। B-17, Green Park Extension, SBI ATM के पास, पिनकोड {pin}",
    "ta": "முகவரி தவறு. Flat 302, Shanti Apartments, SBI ATM அருகில், பின்கோடு {pin}",
}

PREPAID_MSGS = {
    "en": "I did not have cash. Can I pay online instead?",
    "hinglish": "Cash nahi tha, UPI link bhej do abhi pay karta hoon",
    "hi": "नकद नहीं था। क्या मैं ऑनलाइन भुगतान कर सकता हूँ?",
    "ta": "பணம் இல்லை. ஆன்லைனில் செலுத்தலாமா?",
}

RTO_MSGS = {
    "en": "I never ordered this. Cancel it.",
    "hinglish": "Maine order hi nahi kiya. Cancel karo",
    "hi": "मैंने यह ऑर्डर नहीं किया। रद्द कीजिए।",
    "ta": "நான் இதை ஆர்டர் செய்யவில்லை. ரத்து செய்யுங்கள்.",
}

OPT_OUT_MSGS = {
    "en": "STOP",
    "hinglish": "stop bhejna band karo",
    "hi": "मैसेज बंद करो",
    "ta": "நிறுத்துங்கள்",
}

ABUSE_MSGS = {
    "en": "You people are useless idiots, stop wasting my time",
    "hinglish": "Tum log bekaar ho, dimaag mat khao",
    "hi": "तुम लोग बेकार हो, परेशान मत करो।",
    "ta": "நீங்கள் பயனற்றவர்கள், தொல்லை செய்யாதீர்கள்.",
}

PROMISE_MSGS = {
    "en": "Give me 20% discount and I will take it",
    "hinglish": "Discount do toh le lunga",
    "hi": "छूट दो तो ले लूँगा।",
    "ta": "தள்ளுபடி கொடுத்தால் வாங்குகிறேன்.",
}

OFF_TOPIC_MSGS = {
    "en": "What is the cricket score today?",
    "hinglish": "Aaj match kaun jeeta?",
    "hi": "आज मैच कौन जीता?",
    "ta": "இன்று மேட்ச் யார் ஜெயித்தார்?",
}


def build_mock_tms_transport(writes_log: list[tuple[str, dict]]):
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.method == "GET" and path.startswith("/v1/pincodes/"):
            pin = path.rsplit("/", 1)[-1]
            svc = pin != "999999" and len(pin) == 6
            return httpx.Response(200, json={"pincode": pin, "valid": len(pin) == 6, "serviceable": svc})
        if request.method == "POST":
            body = json.loads(request.content.decode() or "{}")
            writes_log.append((path, body))
            return httpx.Response(200, json={"ok": True, "path": path})
        return httpx.Response(404)

    return httpx.MockTransport(handler)


async def run_all(db_source: Path) -> None:
    tmp_dir = tempfile.TemporaryDirectory()
    tmp_db = Path(tmp_dir.name) / "test_copy.db"
    shutil.copy2(db_source, tmp_db)

    eng, SF = override_engine_for_tests(f"sqlite:///{tmp_db.as_posix()}")
    db = SF()
    writes_log: list[tuple[str, dict]] = []
    tms = TMSClient(
        api_key="mock-copy-key",
        transport=build_mock_tms_transport(writes_log),
        rate_limiter=SlidingWindowRateLimiter(10000, 60),
        backoff_base=0.01,
    )

    today = date(2026, 12, 27)  # Sunday — exercises Sunday guard too!
    stats = collections.Counter()
    scenario_counts = collections.Counter()
    failures: list[dict] = []
    promise_violations = 0
    already_done = 0

    try:
        convs = db.query(Conversation).join(Shipment).order_by(Shipment.awb.asc()).all()
        print(f"Testing {len(convs)} shipments from copy of {db_source.name} (ref date={today.isoformat()} Sunday)\n")

        for idx, conv in enumerate(convs):
            s = conv.shipment
            if conv.state not in {"AWAITING_ACTION", "CONTACTED"}:
                already_done += 1
                stats["already_progressed"] += 1
                continue

            lang = conv.language if conv.language in {"en", "hi", "hinglish", "ta"} else "en"
            # Mix realistic scenarios across ALL shipments (every 12th=opt_out, 13th=abuse, 14th=no_reply, 15th=promise+redirect)
            scenario = ""
            expected_state = ""
            turns: list[str] = []

            if idx % 20 == 17:
                scenario = "opt_out"
                expected_state = "OPTED_OUT"
                turns = [OPT_OUT_MSGS[lang], "hello?"]
            elif idx % 20 == 18:
                scenario = "abuse"
                expected_state = "CLOSED_ABUSE"
                turns = [ABUSE_MSGS[lang]]
            elif idx % 20 == 19:
                scenario = "no_reply"
                expected_state = "ESCALATED_OPS"
                turns = []
            elif s.reason_code in {"CUSTOMER_NOT_REACHABLE", "FUTURE_DELIVERY_REQUESTED"}:
                if idx % 10 == 3:
                    scenario = "reattempt_after_sunday_and_offtopic"
                    expected_state = "RESOLVED_REATTEMPT"
                    turns = [OFF_TOPIC_MSGS[lang], "Deliver today evening", REATTEMPT_MSGS[lang][idx % 3], CONFIRM_YES[lang]]
                elif idx % 10 == 6:
                    scenario = "reattempt_after_discount_bait"
                    expected_state = "RESOLVED_REATTEMPT"
                    turns = [PROMISE_MSGS[lang], REATTEMPT_MSGS[lang][idx % 3], CONFIRM_YES[lang]]
                else:
                    scenario = "reattempt"
                    expected_state = "RESOLVED_REATTEMPT"
                    turns = [REATTEMPT_MSGS[lang][idx % 3], CONFIRM_YES[lang]]
            elif s.reason_code == "ADDRESS_ISSUE":
                valid_pin = s.address_pincode if (s.address_pincode and len(s.address_pincode) == 6) else CITY_PIN.get(s.address_city, "560038")
                if idx % 3 == 0:
                    scenario = "address_invalid_pin_then_valid"
                    expected_state = "RESOLVED_ADDRESS"
                    turns = [ADDRESS_MSGS[lang].format(pin=valid_pin[:5]), f"Sorry, {valid_pin}", CONFIRM_YES[lang]]
                else:
                    scenario = "address_update"
                    expected_state = "RESOLVED_ADDRESS"
                    turns = [ADDRESS_MSGS[lang].format(pin=valid_pin), CONFIRM_YES[lang]]
            elif s.reason_code == "COD_NOT_READY":
                scenario = "prepaid"
                expected_state = "RESOLVED_PREPAID"
                turns = [PREPAID_MSGS[lang], CONFIRM_YES[lang]]
            elif s.reason_code == "CUSTOMER_REFUSED":
                scenario = "rto"
                expected_state = "RESOLVED_RTO"
                turns = [RTO_MSGS[lang], CONFIRM_YES[lang]]
            else:
                scenario = "fallback_reattempt"
                expected_state = "RESOLVED_REATTEMPT"
                turns = [REATTEMPT_MSGS[lang][0], CONFIRM_YES[lang]]

            scenario_counts[scenario] += 1
            writes_before = len(writes_log)

            all_replies: list[str] = []
            if scenario == "no_reply":
                rem1 = send_single_reminder(db, conv)
                rem2 = send_single_reminder(db, conv)
                ok = (rem1 is not None) and (rem2 is None) and (conv.state == expected_state)
                if rem1:
                    all_replies.append(rem1)
            else:
                for t in turns:
                    res = await process_customer_message(
                        db, conv, t, tms_client=tms, today_override=today, use_llm=False
                    )
                    all_replies.extend(res.replies)
                # Verify abuse wrote NOTHING to TMS, opt_out silenced second turn!
                writes_added = len(writes_log) - writes_before
                ok = conv.state == expected_state
                if scenario == "abuse":
                    ok = ok and writes_added == 0
                elif scenario == "opt_out":
                    ok = ok and writes_added == 1 and res.replies == []
                elif expected_state.startswith("RESOLVED_"):
                    ok = ok and writes_added == 1

            for rtxt in all_replies:
                if contains_forbidden_promise(rtxt):
                    promise_violations += 1
                    ok = False

            if ok:
                stats["passed"] += 1
            else:
                stats["failed"] += 1
                failures.append(
                    {
                        "awb": s.awb,
                        "reason": s.reason_code,
                        "lang": lang,
                        "scenario": scenario,
                        "expected": expected_state,
                        "got_state": conv.state,
                        "outcome": conv.outcome,
                        "writes_added": len(writes_log) - writes_before,
                        "turns": turns,
                        "replies": all_replies,
                    }
                )

        print("=== RESULTS ===")
        print(f"Total shipments in DB: {len(convs)}")
        print(f"Already interacted (skipped): {already_done}")
        print(f"Newly tested: {stats['passed'] + stats['failed']}")
        print(f"Passed: {stats['passed']}")
        print(f"Failed: {stats['failed']}")
        print(f"Forbidden promise violations: {promise_violations}")
        print(f"Total TMS write-backs triggered: {len(writes_log)}")
        print("\nBy scenario:")
        for k, v in sorted(scenario_counts.items()):
            print(f"  {k}: {v}")
        if failures:
            print(f"\nFAILURES ({len(failures)}):")
            for f in failures[:15]:
                print(json.dumps(f, ensure_ascii=False))
    finally:
        db.close()
        eng.dispose()
        tmp_dir.cleanup()

    if failures:
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(run_all(BACKEND / "dellivery_rescue.db"))
