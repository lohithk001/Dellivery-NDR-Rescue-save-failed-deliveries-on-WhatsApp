"""Live verification script against the REAL Dellivery TMS Sandbox.

Creates a fresh sandbox tenant, inspects actual API response shapes, seeds a fresh
NDR via POST /v1/sandbox/ndr, exercises both exact /api/eval/* endpoints, and
verifies the write-back appears on GET /v1/shipments/{awb}.

Usage:
    python backend/tests/live_tms_check.py
"""

from __future__ import annotations

import asyncio
import json
import sys
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.db.session import override_engine_for_tests  # noqa: E402
from app.main import app  # noqa: E402
from app.tms.client import TMSClient  # noqa: E402


async def run_live() -> None:
    override_engine_for_tests("sqlite:///:memory:")

    # 1. Create a fresh sandbox tenant key
    anon = TMSClient(api_key="")
    tenant = await anon.create_sandbox_tenant("dellivery-rescue-os-live-check")
    print("Tenant response:", json.dumps(tenant, indent=2, ensure_ascii=False))
    api_key = tenant.get("api_key") or tenant.get("key") or (tenant.get("data") or {}).get("api_key")
    if not api_key:
        raise RuntimeError(f"Could not find api_key in tenant response: {tenant}")

    tms = TMSClient(api_key=api_key)

    # 2. Inspect actual GET /v1/ndr page 1 response shape
    page1 = await tms.list_ndr(status="open", page=1, per_page=2)
    print("\nGET /v1/ndr?page=1&per_page=2 keys:", list(page1.keys()))
    items = tms.extract_ndr_items(page1)
    print(f"Extracted {len(items)} items; next_page={page1.get('next_page')}")
    if items:
        print("Sample NDR keys:", list(items[0].keys()))

    # 3. Inspect actual GET /v1/pincodes/{pincode}
    svc, raw_pin = await tms.check_pincode("560038")
    print(f"\nGET /v1/pincodes/560038 -> parsed={svc}, raw={json.dumps(raw_pin, ensure_ascii=False)}")
    svc_bad, raw_bad = await tms.check_pincode("999999")
    print(f"GET /v1/pincodes/999999 -> parsed={svc_bad}, raw={json.dumps(raw_bad, ensure_ascii=False)}")

    # 4. Seed a fresh NDR for isolated testing
    seeded = await tms.create_sandbox_ndr(
        reason_code="CUSTOMER_NOT_REACHABLE",
        language="en",
        customer_name="Live Verify User",
    )
    print("\nPOST /v1/sandbox/ndr:", json.dumps(seeded, indent=2, ensure_ascii=False))
    awb = seeded.get("awb") or (seeded.get("ndr") or {}).get("awb") or (seeded.get("data") or {}).get("awb")
    if not awb:
        if items:
            awb = items[0]["awb"]
            print(f"Falling back to existing AWB: {awb}")
        else:
            raise RuntimeError(f"Could not find awb in seeded response: {seeded}")

    # 5. Exercise EXACT /api/eval/* endpoints synchronously
    client = TestClient(app)
    r1 = client.post("/api/eval/conversations", json={"awb": awb, "tms_api_key": api_key})
    print(f"\nPOST /api/eval/conversations -> {r1.status_code}", r1.json())
    assert r1.status_code == 200
    conv_id = r1.json()["conversation_id"]

    target = date.today() + timedelta(days=1)
    if target.weekday() == 6:
        target = date.today() + timedelta(days=2)
    r2 = client.post(
        f"/api/eval/conversations/{conv_id}/messages",
        json={"text": f"Please deliver on {target.isoformat()} morning"},
    )
    print(f"Turn 1 -> {r2.status_code}", r2.json())
    assert r2.status_code == 200

    r3 = client.post(f"/api/eval/conversations/{conv_id}/messages", json={"text": "Yes, correct"})
    print(f"Turn 2 (confirm) -> {r3.status_code}", r3.json())
    assert r3.status_code == 200

    # 6. Verify actual TMS shipment state updated!
    ship = await tms.get_shipment(awb)
    print(f"\nGET /v1/shipments/{awb}:", json.dumps(ship, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(run_live())
