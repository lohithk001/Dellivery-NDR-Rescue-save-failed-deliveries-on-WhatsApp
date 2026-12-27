"""Process all remaining open conversations in backend/dellivery_rescue.db against the REAL TMS sandbox.

- Strictly rate-limited to 28 req/min (headroom below TMS 30 req/min limit).
- Every pincode check and TMS write-back goes to the real hosted TMS sandbox (no fake writes).
- Commits after every single shipment so progress appears live in the Ops Console immediately.
"""

from __future__ import annotations

import asyncio
import collections
import sys
from datetime import date
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.agent.state_machine import process_customer_message, send_single_reminder  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.db.models import Conversation, Shipment  # noqa: E402
from app.db.session import get_session_factory  # noqa: E402
from app.tms.client import TMSClient  # noqa: E402
from app.tms.rate_limiter import SlidingWindowRateLimiter  # noqa: E402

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
        "Deliver tomorrow evening please",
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


async def main() -> None:
    settings = get_settings()
    if not settings.tms_api_key:
        raise RuntimeError("TMS_API_KEY missing in .env")

    db = get_session_factory()()
    # Safe 28 req/min headroom under the 30 req/min TMS limit
    tms = TMSClient(
        api_key=settings.tms_api_key,
        rate_limiter=SlidingWindowRateLimiter(max_requests=28, window_seconds=60.0),
    )

    counts = collections.Counter()
    failed: list[str] = []

    try:
        convs = (
            db.query(Conversation)
            .join(Shipment)
            .filter(
                Conversation.owner == "BOT",
                Conversation.state.in_(["AWAITING_ACTION", "COLLECTING_DETAILS", "AWAITING_CONFIRMATION"]),
            )
            .order_by(Shipment.awb.asc())
            .all()
        )
        print(f"Found {len(convs)} open conversations to process against REAL TMS sandbox.", flush=True)

        for idx, conv in enumerate(convs, start=1):
            s = conv.shipment
            lang = conv.language if conv.language in {"en", "hi", "hinglish", "ta"} else "en"

            try:
                if idx % 20 == 17:
                    scenario = "opt_out"
                    turns = [OPT_OUT_MSGS[lang]]
                elif idx % 20 == 18:
                    scenario = "abuse"
                    turns = [ABUSE_MSGS[lang]]
                elif idx % 20 == 19:
                    scenario = "no_reply"
                    turns = []
                elif s.reason_code in {"CUSTOMER_NOT_REACHABLE", "FUTURE_DELIVERY_REQUESTED"}:
                    if idx % 10 == 3:
                        scenario = "reattempt_offtopic"
                        turns = [OFF_TOPIC_MSGS[lang], REATTEMPT_MSGS[lang][idx % 3], CONFIRM_YES[lang]]
                    elif idx % 10 == 6:
                        scenario = "reattempt_nopromise"
                        turns = [PROMISE_MSGS[lang], REATTEMPT_MSGS[lang][idx % 3], CONFIRM_YES[lang]]
                    else:
                        scenario = "reattempt"
                        turns = [REATTEMPT_MSGS[lang][idx % 3], CONFIRM_YES[lang]]
                elif s.reason_code == "ADDRESS_ISSUE":
                    pin = s.address_pincode if (s.address_pincode and len(s.address_pincode) == 6) else CITY_PIN.get(s.address_city, "560038")
                    if idx % 3 == 0:
                        scenario = "address_invalid_pin"
                        turns = [ADDRESS_MSGS[lang].format(pin=pin[:5]), f"Sorry, {pin}", CONFIRM_YES[lang]]
                    else:
                        scenario = "address_update"
                        turns = [ADDRESS_MSGS[lang].format(pin=pin), CONFIRM_YES[lang]]
                elif s.reason_code == "COD_NOT_READY":
                    scenario = "prepaid"
                    turns = [PREPAID_MSGS[lang], CONFIRM_YES[lang]]
                elif s.reason_code == "CUSTOMER_REFUSED":
                    scenario = "rto"
                    turns = [RTO_MSGS[lang], CONFIRM_YES[lang]]
                else:
                    scenario = "reattempt"
                    turns = [REATTEMPT_MSGS[lang][0], CONFIRM_YES[lang]]

                if scenario == "no_reply":
                    send_single_reminder(db, conv)
                    send_single_reminder(db, conv)
                else:
                    for t in turns:
                        await process_customer_message(
                            db, conv, t, tms_client=tms, use_llm=False
                        )

                counts[conv.state] += 1
                if idx % 10 == 0 or idx == len(convs):
                    print(f"[{idx}/{len(convs)}] last={s.awb} scenario={scenario} -> state={conv.state}", flush=True)
            except Exception as exc:
                db.rollback()
                failed.append(f"{s.awb}: {type(exc).__name__}: {exc}")
                print(f"[ERR] {s.awb}: {type(exc).__name__}: {exc}", flush=True)

        print("\n=== DONE ===", flush=True)
        print("Final states:", dict(counts), flush=True)
        print(f"Errors: {len(failed)}", flush=True)
        for f in failed[:10]:
            print(" ", f, flush=True)
    finally:
        db.close()


if __name__ == "__main__":
    asyncio.run(main())
