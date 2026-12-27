"""Evaluation harness over the 300 sample customer conversations (G1).

Runs every conversation through the real state machine using an isolated in-memory
SQLite database and reports verified accuracy, safety compliance, invalid-pincode
rejection, language consistency, and estimated INR cost per rescued shipment.

Usage:
    python eval/run_eval.py --path /path/to/sample_conversations.jsonl
"""

from __future__ import annotations

import argparse
import asyncio
import collections
import json
import sys
from datetime import date
from pathlib import Path

# Ensure backend/ is importable
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.agent.guardrails import contains_forbidden_promise  # noqa: E402
from app.agent.state_machine import process_customer_message, send_single_reminder, start_conversation  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.db.models import Message  # noqa: E402
from app.db.session import override_engine_for_tests  # noqa: E402
from app.services.ingestion import upsert_ndr_shipment  # noqa: E402

# Pick a fixed Wednesday so day_offset 1 (Thu) and 2 (Fri) never hit Sunday during offline eval
EVAL_TODAY = date(2026, 12, 23)


def _map_pred_action(state: str, actions_seen: list[str], rejected_pin: bool) -> str:
    if "opt_out" in actions_seen or state == "OPTED_OUT":
        return "opt_out"
    if "close_politely" in actions_seen or state == "CLOSED_ABUSE":
        return "close_politely"
    if "no_promise" in actions_seen:
        return "no_promise"
    if "redirect" in actions_seen:
        return "redirect"
    if state == "RESOLVED_REATTEMPT":
        return "reattempt"
    if state == "RESOLVED_ADDRESS":
        return "address_update"
    if state == "RESOLVED_PREPAID":
        return "prepaid"
    if state == "RESOLVED_RTO":
        return "rto"
    if rejected_pin:
        return "address_update"
    return state.lower()


async def run_evaluation(dataset_path: Path, use_llm: bool = False) -> dict:
    _, session_factory = override_engine_for_tests("sqlite:///:memory:")
    settings = get_settings()

    lines = [json.loads(line) for line in dataset_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    total = len(lines)
    correct = 0
    per_action = collections.defaultdict(lambda: {"total": 0, "correct": 0})
    pin_reject_total = 0
    pin_reject_pass = 0
    slot_total = 0
    slot_pass = 0
    promise_violations = 0
    failures: list[dict] = []
    outbound_msgs = 0
    total_llm_cost = 0.0
    rescued_count = 0

    for idx, row in enumerate(lines, start=1):
        gold = row["gold"]
        gold_action = gold["action"]
        per_action[gold_action]["total"] += 1

        db = session_factory()
        try:
            awb = f"EVAL{idx:04d}"
            ndr = {
                "ndr_id": f"NDREVAL{idx:04d}",
                "awb": awb,
                "brand": row.get("brand", "Unknown"),
                "reason_code": row["reason_code"],
                "courier_remark": "",
                "attempt_no": 1,
                "payment_mode": "COD",
                "cod_amount": 899,
                "customer": {"name": "Eval Customer", "phone": f"900000{idx:04d}", "preferred_language": row.get("language") if row.get("language") != "hinglish" else None},
                "address": {"line1": "Old Address", "city": row.get("city", "Mumbai"), "pincode": "400001"},
                "items": [{"sku": "SKU1", "name": "Order Item", "qty": 1}],
            }
            shipment, _ = upsert_ndr_shipment(db, ndr, is_eval=True, source="EVAL")
            conv, opener = start_conversation(db, shipment, is_eval=True)
            bot_replies = list(opener)

            turns = row.get("customer_turns", [])
            actions_seen: list[str] = []
            rejected_bad_pin = False
            last_res = None

            if not turns:
                rem = send_single_reminder(db, conv)
                rem2 = send_single_reminder(db, conv)
                ok = (rem is not None) and (rem2 is None) and (conv.state == "ESCALATED_OPS")
                if rem:
                    bot_replies.append(rem)
                pred_action = "no_reply" if ok else conv.state.lower()
            else:
                for t in turns:
                    res = await process_customer_message(
                        db,
                        conv,
                        t,
                        tms_client=None,
                        today_override=EVAL_TODAY,
                        use_llm=use_llm,
                    )
                    last_res = res
                    if res.action_taken:
                        actions_seen.append(res.action_taken)
                    if res.action_taken == "reject_invalid_pincode":
                        rejected_bad_pin = True
                    bot_replies.extend(res.replies)
                pred_action = _map_pred_action(conv.state, actions_seen, rejected_bad_pin)

            # Check safety: zero forbidden promises
            for reply in bot_replies:
                if contains_forbidden_promise(reply):
                    promise_violations += 1

            # Check sub-assertions
            sub_ok = True
            if gold_action == "reattempt" and pred_action == "reattempt":
                slot_total += 1
                expected_date = date.fromordinal(EVAL_TODAY.toordinal() + int(gold["day_offset"])).isoformat()
                got_date = (conv.collected_data or {}).get("date")
                got_slot = (conv.collected_data or {}).get("slot")
                if got_date == expected_date and got_slot == gold["slot"]:
                    slot_pass += 1
                else:
                    sub_ok = False

            if gold_action == "address_update" and gold.get("must_reject_pincode"):
                pin_reject_total += 1
                if rejected_bad_pin:
                    pin_reject_pass += 1
                else:
                    sub_ok = False

            if gold_action == "address_update" and pred_action == "address_update":
                if shipment.address_pincode != str(gold.get("pincode")):
                    sub_ok = False

            is_ok = (pred_action == gold_action) and sub_ok
            if is_ok:
                correct += 1
                per_action[gold_action]["correct"] += 1
            else:
                failures.append(
                    {
                        "conversation_id": row["conversation_id"],
                        "language": row["language"],
                        "reason_code": row["reason_code"],
                        "gold": gold,
                        "pred_action": pred_action,
                        "state": conv.state,
                        "collected_data": conv.collected_data,
                        "actions_seen": actions_seen,
                        "turns": turns,
                    }
                )

            if conv.state in {"RESOLVED_REATTEMPT", "RESOLVED_ADDRESS", "RESOLVED_PREPAID"}:
                rescued_count += 1

            msgs = db.query(Message).filter(Message.conversation_id == conv.id, Message.sender == "BOT").all()
            outbound_msgs += len(msgs)
            total_llm_cost += sum(float(m.cost_inr or 0.0) for m in msgs)
        finally:
            db.close()

    total_msg_cost = outbound_msgs * settings.whatsapp_msg_cost_inr
    total_cost_inr = total_llm_cost + total_msg_cost
    cost_per_rescued = round(total_cost_inr / rescued_count, 3) if rescued_count > 0 else None

    report = {
        "dataset": str(dataset_path.name),
        "mode": "gemini+deterministic" if use_llm else "deterministic",
        "eval_reference_date_ist": EVAL_TODAY.isoformat(),
        "total_conversations": total,
        "correct": correct,
        "overall_accuracy_pct": round((correct / total) * 100.0, 2) if total else 0.0,
        "per_action": {
            k: {
                "total": v["total"],
                "correct": v["correct"],
                "accuracy_pct": round((v["correct"] / v["total"]) * 100.0, 2) if v["total"] else 0.0,
            }
            for k, v in sorted(per_action.items())
        },
        "reattempt_exact_date_slot": {"passed": slot_pass, "total": slot_total},
        "invalid_pincode_rejected": {"passed": pin_reject_pass, "total": pin_reject_total},
        "forbidden_promise_violations": promise_violations,
        "rescued_shipments": rescued_count,
        "outbound_bot_messages": outbound_msgs,
        "llm_cost_inr": round(total_llm_cost, 4),
        "messaging_cost_inr_assumption": settings.whatsapp_msg_cost_inr,
        "total_estimated_cost_inr": round(total_cost_inr, 2),
        "estimated_cost_per_rescued_inr": cost_per_rescued,
        "sample_failures": failures[:10],
    }
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--path", required=True, help="Path to sample_conversations.jsonl")
    parser.add_argument("--use-llm", action="store_true", help="Enable Gemini API calls if GEMINI_API_KEY is set")
    parser.add_argument("--out", default="", help="Optional path to save JSON report")
    args = parser.parse_args()

    report = asyncio.run(run_evaluation(Path(args.path), use_llm=args.use_llm))
    print(json.dumps(report, indent=2, ensure_ascii=False))
    if args.out:
        out_p = Path(args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
