"""Live HTTP smoke test: starts uvicorn, exercises every API group, checks edge cases, shuts down."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
PYTHON = sys.executable
PORT = 8011
BASE = f"http://127.0.0.1:{PORT}"


def wait_for_health(client: httpx.Client, timeout_s: float = 15.0) -> dict:
    deadline = time.monotonic() + timeout_s
    last_err = None
    while time.monotonic() < deadline:
        try:
            r = client.get(f"{BASE}/health", timeout=2.0)
            if r.status_code == 200:
                return r.json()
        except Exception as exc:
            last_err = exc
        time.sleep(0.25)
    raise RuntimeError(f"Server did not become healthy in {timeout_s}s: {last_err}")


def main() -> None:
    tmp_dir = tempfile.TemporaryDirectory()
    db_path = Path(tmp_dir.name) / "smoke.db"
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
    env["ENABLE_EVAL_ENDPOINTS"] = "true"
    env["ENABLE_BACKGROUND_POLLER"] = "false"
    env["TMS_API_KEY"] = ""
    env["GEMINI_API_KEY"] = ""
    env["PYTHONPATH"] = str(BACKEND)

    proc = subprocess.Popen(
        [PYTHON, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(PORT), "--log-level", "warning"],
        cwd=str(BACKEND),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    checks: list[tuple[str, bool, str]] = []
    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append((name, ok, detail))
        mark = "PASS" if ok else "FAIL"
        print(f"[{mark}] {name}" + (f" -> {detail}" if detail else ""))

    try:
        with httpx.Client(timeout=10.0) as client:
            health = wait_for_health(client)
            check("GET /health", health["status"] == "ok" and health["database"] == "ok", json.dumps(health))

            # 1. Webhook ingestion (5 real reason codes, plus duplicate delivery check)
            sample_ndrs = [
                ("SMOKE001", "CUSTOMER_NOT_REACHABLE", "en", "Bengaluru"),
                ("SMOKE002", "ADDRESS_ISSUE", "hinglish", "Pune"),
                ("SMOKE003", "COD_NOT_READY", "hi", "Delhi"),
                ("SMOKE004", "CUSTOMER_REFUSED", "ta", "Chennai"),
                ("SMOKE005", "FUTURE_DELIVERY_REQUESTED", "en", "Mumbai"),
            ]
            conv_ids: dict[str, str] = {}
            for i, (awb, reason, lang, city) in enumerate(sample_ndrs, start=1):
                r = client.post(
                    f"{BASE}/api/webhooks/tms",
                    json={
                        "event": "ndr.created",
                        "data": {
                            "ndr_id": f"NDR-{awb}",
                            "awb": awb,
                            "brand": "boAt",
                            "reason_code": reason,
                            "courier_remark": "Customer says not ordered" if reason == "CUSTOMER_REFUSED" else "Test remark",
                            "attempt_no": 1,
                            "payment_mode": "COD",
                            "cod_amount": 799,
                            "customer": {"name": f"User {i}", "phone": f"987650000{i}", "preferred_language": lang if lang != "hinglish" else None},
                            "address": {"line1": f"{i} Test Street", "city": city, "pincode": "400001"},
                            "items": [{"sku": f"SKU{i}", "name": "Earbuds", "qty": 1}],
                        },
                    },
                )
                body = r.json()
                ok = r.status_code == 200 and body["created"] is True and bool(body["conversation_id"])
                check(f"POST /api/webhooks/tms ({awb} / {reason})", ok, f"conv={body.get('conversation_id')}")
                conv_ids[awb] = body["conversation_id"]

            # Duplicate webhook must NOT create a second shipment
            dup = client.post(
                f"{BASE}/api/webhooks/tms",
                json={"data": {"ndr_id": "NDR-SMOKE001", "awb": "SMOKE001", "reason_code": "CUSTOMER_NOT_REACHABLE"}},
            )
            check("Duplicate webhook idempotent", dup.status_code == 200 and dup.json()["created"] is False, json.dumps(dup.json()))

            # 2. Check customer chat flows (Sunday rejection, invalid pincode, prepaid, RTO, human takeover)
            # Reattempt on today/Sunday check
            today = date.today()
            tomorrow = today + timedelta(days=1)
            next_valid = tomorrow if tomorrow.weekday() != 6 else today + timedelta(days=2)
            r = client.post(f"{BASE}/api/chat/conversations/{conv_ids['SMOKE001']}/messages", json={"text": f"Deliver on {next_valid.isoformat()} morning"})
            check("Chat reattempt ask confirm", r.status_code == 200 and r.json()["state"] == "AWAITING_CONFIRMATION", r.json()["replies"][0]["text"][:80])
            r = client.post(f"{BASE}/api/chat/conversations/{conv_ids['SMOKE001']}/messages", json={"text": "Yes, correct"})
            check("Chat reattempt confirmed", r.status_code == 200 and r.json()["outcome"] == "NEW_DELIVERY_SLOT", r.json()["state"])

            # Address invalid 5-digit pincode -> corrected -> confirmed
            r = client.post(f"{BASE}/api/chat/conversations/{conv_ids['SMOKE002']}/messages", json={"text": "Address galat hai. Flat 302, Shanti Apartments, Sector 21, SBI ATM ke paas, pincode 41102"})
            check("Chat address rejects 5-digit pincode", r.status_code == 200 and r.json()["state"] == "COLLECTING_DETAILS", r.json()["replies"][0]["text"][:80])
            r = client.post(f"{BASE}/api/chat/conversations/{conv_ids['SMOKE002']}/messages", json={"text": "Sorry, 411021 hai"})
            check("Chat address asks confirm after valid pin", r.status_code == 200 and r.json()["state"] == "AWAITING_CONFIRMATION", r.json()["replies"][0]["text"][:80])
            r = client.post(f"{BASE}/api/chat/conversations/{conv_ids['SMOKE002']}/messages", json={"text": "Haan sahi hai"})
            check("Chat address confirmed", r.status_code == 200 and r.json()["outcome"] == "ADDRESS_CORRECTED", r.json()["state"])

            # Hindi prepaid switch
            r = client.post(f"{BASE}/api/chat/conversations/{conv_ids['SMOKE003']}/messages", json={"text": "नकद नहीं था। क्या मैं ऑनलाइन भुगतान कर सकता हूँ?"})
            r2 = client.post(f"{BASE}/api/chat/conversations/{conv_ids['SMOKE003']}/messages", json={"text": "हाँ, सही है"})
            check("Chat Hindi prepaid confirmed", r.status_code == 200 and r2.json()["outcome"] == "SWITCH_TO_PREPAID", r2.json()["state"])

            # Tamil RTO confirmation
            r = client.post(f"{BASE}/api/chat/conversations/{conv_ids['SMOKE004']}/messages", json={"text": "நான் இதை ஆர்டர் செய்யவில்லை. ரத்து செய்யுங்கள்."})
            r2 = client.post(f"{BASE}/api/chat/conversations/{conv_ids['SMOKE004']}/messages", json={"text": "ஆம், சரி"})
            check("Chat Tamil RTO confirmed", r.status_code == 200 and r2.json()["outcome"] == "RTO_CONFIRMED", r2.json()["state"])

            # Today = Sunday 2026-12-27 real-world test on SMOKE005!
            if today.weekday() == 6:
                r = client.post(f"{BASE}/api/chat/conversations/{conv_ids['SMOKE005']}/messages", json={"text": "Deliver today evening"})
                check("Sunday (today=2026-12-27) rejected cleanly", r.status_code == 200 and r.json()["state"] == "COLLECTING_DETAILS" and "Sunday" in r.json()["replies"][0]["text"], r.json()["replies"][0]["text"][:100])
            else:
                r = client.post(f"{BASE}/api/chat/conversations/{conv_ids['SMOKE005']}/messages", json={"text": "What is the cricket score?"})
                check("Off-topic redirected", r.status_code == 200 and "AWB" in r.json()["replies"][0]["text"], r.json()["replies"][0]["text"][:80])

            # Reminder dedupe + human takeover on SMOKE005
            rem1 = client.post(f"{BASE}/api/ops/conversations/{conv_ids['SMOKE005']}/reminder").json()
            rem2 = client.post(f"{BASE}/api/ops/conversations/{conv_ids['SMOKE005']}/reminder").json()
            check("Reminder sent once then escalated", rem1["sent"] is True and rem2["sent"] is False and rem2["state"] == "ESCALATED_OPS", f"r1={rem1['sent']} r2={rem2['sent']} state={rem2['state']}")

            tk = client.post(f"{BASE}/api/ops/conversations/{conv_ids['SMOKE005']}/takeover", json={"operator_name": "Fatima"})
            opm = client.post(f"{BASE}/api/ops/conversations/{conv_ids['SMOKE005']}/message", json={"text": "Hi, calling you shortly!", "operator_name": "Fatima"})
            sil = client.post(f"{BASE}/api/chat/conversations/{conv_ids['SMOKE005']}/messages", json={"text": "Deliver tomorrow morning"})
            check("Human takeover silences bot", tk.status_code == 200 and opm.status_code == 200 and sil.json()["replies"] == [], f"replies={sil.json()['replies']}")

            # Brand config CRUD (G2)
            bp = client.put(
                f"{BASE}/api/ops/brands/boAt",
                json={
                    "tone": "friendly",
                    "allowed_languages": ["en", "hi", "hinglish", "ta"],
                    "allowed_actions": ["reattempt", "address_update", "prepaid", "rto"],
                    "reminder_enabled": True,
                    "max_reminders": 1,
                    "escalation_policy": "hand_to_ops_after_reminder",
                    "support_contact": "boAt Care",
                },
            )
            bl = client.get(f"{BASE}/api/ops/brands")
            check("Brand config PUT/GET", bp.status_code == 200 and len(bl.json()) == 1 and bl.json()[0]["tone"] == "friendly")

            # Ops Metrics & Shipments list (phone MUST be masked!)
            m = client.get(f"{BASE}/api/ops/metrics").json()
            check(
                "GET /api/ops/metrics live values",
                m["total_ndrs"] == 5 and m["contacted"] == 5 and m["rescued"] == 3 and m["rto_confirmed"] == 1 and m["rescue_pct"] == 60.0,
                f"total={m['total_ndrs']} rescued={m['rescued']} rto={m['rto_confirmed']} rescue%={m['rescue_pct']} ₹/rescued={m['cost_per_rescued_inr']}",
            )

            lst = client.get(f"{BASE}/api/ops/shipments").json()
            phones = [it["customer_phone_masked"] for it in lst["items"]]
            check("Shipments list masks phones", all(p.startswith("******") for p in phones), f"phones={phones}")

            det = client.get(f"{BASE}/api/ops/shipments/SMOKE002").json()
            check("Shipment detail has timeline & conversation", len(det["timeline"]) >= 4 and len(det["conversation"]["messages"]) >= 6, f"timeline={len(det['timeline'])} msgs={len(det['conversation']['messages'])}")

            mon = client.get(f"{BASE}/api/ops/monitoring").json()
            check("GET /api/ops/monitoring", mon["reminders_sent_total"] == 1 and len(mon["escalations"]) >= 1, f"reminders={mon['reminders_sent_total']} escalations={len(mon['escalations'])}")

            # Verify eval endpoint rejects bad payloads cleanly
            ev_bad = client.post(f"{BASE}/api/eval/conversations/nonexistent/messages", json={"text": "hi"})
            check("Eval unknown conversation returns 404", ev_bad.status_code == 404)

    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        stderr_out = proc.stderr.read() if proc.stderr else ""
        if stderr_out.strip():
            print("--- uvicorn stderr ---")
            print(stderr_out[:1000])
        tmp_dir.cleanup()

    failed = [c for c in checks if not c[1]]
    print(f"\nSUMMARY: {len(checks) - len(failed)}/{len(checks)} passed")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
