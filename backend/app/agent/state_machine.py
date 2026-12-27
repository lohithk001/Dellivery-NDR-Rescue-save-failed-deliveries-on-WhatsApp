"""Explicit deterministic conversation state machine for Dellivery NDR Rescue.

Human-text understanding strategy:
- Trivial exact controls ("STOP", "Yes, correct", "Haan sahi hai", etc.) use fast-paths.
- On live turns with GEMINI_API_KEY configured, Gemini (`gemini-3.5-flash-lite`) extracts
  structured intent + entities from PII-masked text with full conversation context
  (negations, clock times, inline modifications, messy unformatted addresses).
- Hard deterministic safety gates, date/Sunday validators, pincode format & TMS
  serviceability checks, read-back confirmations, and idempotent TMS write-backs are
  ALWAYS enforced in Python code — the LLM never mutates backend state directly.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.agent.guardrails import (
    contains_forbidden_promise,
    is_abusive,
    is_off_topic,
    is_opt_out,
    is_promise_bait,
)
from app.agent.language import detect_language, initial_language
from app.agent.llm import LLMExtraction, extract_with_gemini, is_trivial_fast_path
from app.agent.templates import (
    ask_confirm_address,
    ask_confirm_prepaid,
    ask_confirm_reattempt,
    ask_confirm_rto,
    ask_invalid_pincode,
    ask_missing_address_field,
    ask_missing_slot_or_date,
    ask_unserviceable_pincode,
    no_promise_message,
    opener_message,
    opt_out_message,
    polite_close_abuse_message,
    reask_unclear,
    redirect_message,
    reminder_message,
    resolved_message,
    sunday_or_range_error,
    write_failed_handoff_message,
)
from app.agent.validators import (
    DateValidationResult,
    has_address_intent,
    has_prepaid_intent,
    has_rto_intent,
    ist_today,
    parse_address_update,
    parse_confirmation,
    parse_day_offset_or_date,
    parse_slot,
    validate_reattempt_date,
)
from app.core.logging import get_logger
from app.db.models import BrandConfig, Conversation, Message, OptOut, Shipment, TimelineEvent
from app.tms.client import TMSClient, TMSError, WriteResult

logger = get_logger(__name__)

TERMINAL_STATES = frozenset(
    {
        "RESOLVED_REATTEMPT",
        "RESOLVED_ADDRESS",
        "RESOLVED_PREPAID",
        "RESOLVED_RTO",
        "OPTED_OUT",
        "CLOSED_ABUSE",
    }
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class TurnResult:
    replies: list[str]
    state: str
    outcome: str | None
    language: str
    action_taken: str | None = None
    tms_write_result: WriteResult | None = None
    meta: dict[str, Any] = field(default_factory=dict)


def _get_brand_config(db: Session, brand_name: str) -> BrandConfig | None:
    return db.query(BrandConfig).filter(BrandConfig.brand_name == brand_name).first()


def _item_display(shipment: Shipment) -> str:
    items = shipment.items_json or []
    if items and isinstance(items[0], dict) and items[0].get("name"):
        return str(items[0]["name"])
    return "your order"


def _last_bot_text(db: Session, conversation_id: str) -> str:
    last = (
        db.query(Message)
        .filter(Message.conversation_id == conversation_id, Message.sender.in_(["BOT", "OPERATOR"]))
        .order_by(Message.created_at.desc())
        .first()
    )
    return last.text if last else ""


def _add_timeline(
    db: Session,
    shipment: Shipment,
    event_type: str,
    *,
    actor: str = "BOT",
    execution_status: str = "OK",
    correlation_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    db.add(
        TimelineEvent(
            shipment_id=shipment.id,
            awb=shipment.awb,
            event_type=event_type,
            actor=actor,
            execution_status=execution_status,
            correlation_id=correlation_id,
            metadata_json=metadata or {},
        )
    )


def _safe_reply(text: str, lang: str) -> str:
    if contains_forbidden_promise(text):
        logger.warning("Post-LLM promise guardrail blocked unsafe reply")
        return no_promise_message(lang)
    return text


def _save_bot_message(
    db: Session,
    conversation: Conversation,
    shipment: Shipment,
    text: str,
    *,
    is_reminder: bool = False,
    llm_model: str | None = None,
    input_tokens: int = 0,
    output_tokens: int = 0,
    cost_inr: float = 0.0,
    metadata: dict[str, Any] | None = None,
) -> str:
    safe_text = _safe_reply(text, conversation.language)
    msg = Message(
        conversation_id=conversation.id,
        sender="BOT",
        text=safe_text,
        language=conversation.language,
        is_reminder=is_reminder,
        llm_model=llm_model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cost_inr=cost_inr,
        metadata_json=metadata or {},
    )
    db.add(msg)
    if shipment.first_contacted_at is None:
        shipment.first_contacted_at = _utcnow()
    return safe_text


def start_conversation(
    db: Session,
    shipment: Shipment,
    *,
    is_eval: bool = False,
    tms_tenant_hash: str | None = None,
    correlation_id: str | None = None,
) -> tuple[Conversation, list[str]]:
    """Create a conversation and generate the reason-specific opener message."""
    cid = correlation_id or uuid.uuid4().hex[:16]
    lang = initial_language(shipment.preferred_language, shipment.address_city)

    globally_opted_out = shipment.opted_out
    if not globally_opted_out and shipment.phone_hash:
        prior = db.query(OptOut).filter(OptOut.phone_hash == shipment.phone_hash).first()
        if prior is not None:
            globally_opted_out = True

    conv = Conversation(
        shipment_id=shipment.id,
        awb=shipment.awb,
        tms_tenant_hash=tms_tenant_hash,
        language=lang,
        state="OPTED_OUT" if globally_opted_out else "AWAITING_ACTION",
        owner="BOT",
        opted_out=globally_opted_out,
        outcome="OPT_OUT" if globally_opted_out else None,
        is_eval=is_eval,
        collected_data={},
    )
    db.add(conv)
    db.flush()

    if globally_opted_out:
        shipment.opted_out = True
        shipment.status = "OPTED_OUT"
        shipment.outcome = "OPT_OUT"
        _add_timeline(
            db,
            shipment,
            "OUTREACH_SUPPRESSED_OPT_OUT",
            actor="SYSTEM",
            execution_status="SKIPPED",
            correlation_id=cid,
            metadata={"reason": "Customer previously opted out"},
        )
        db.commit()
        return conv, []

    opener = opener_message(
        lang=lang,
        brand=shipment.brand,
        awb=shipment.awb,
        reason_code=shipment.reason_code,
        courier_remark=shipment.courier_remark,
        cod_amount=shipment.cod_amount,
        item_name=_item_display(shipment),
    )
    saved = _save_bot_message(db, conv, shipment, opener, metadata={"kind": "opener", "reason_code": shipment.reason_code})
    shipment.status = "CONTACTED"
    _add_timeline(
        db,
        shipment,
        "CONVERSATION_STARTED",
        actor="BOT",
        correlation_id=cid,
        metadata={"conversation_id": conv.id, "language": lang, "reason_code": shipment.reason_code},
    )
    db.commit()
    return conv, [saved]


def send_single_reminder(db: Session, conversation: Conversation) -> str | None:
    """Send AT MOST ONE reminder if customer hasn't replied; escalate to ops if already sent."""
    shipment = conversation.shipment
    if conversation.opted_out or conversation.owner == "HUMAN" or conversation.state in TERMINAL_STATES:
        return None
    brand_cfg = _get_brand_config(db, shipment.brand)
    max_rem = brand_cfg.max_reminders if brand_cfg else 1
    if brand_cfg and not brand_cfg.reminder_enabled:
        conversation.state = "ESCALATED_OPS"
        conversation.outcome = "NO_RESPONSE"
        shipment.status = "ESCALATED_OPS"
        shipment.outcome = "NO_RESPONSE"
        _add_timeline(db, shipment, "ESCALATED_NO_REPLY", actor="SYSTEM", metadata={"reminder_skipped": True})
        db.commit()
        return None

    if conversation.reminder_count >= max_rem:
        conversation.state = "ESCALATED_OPS"
        conversation.outcome = "NO_RESPONSE"
        shipment.status = "ESCALATED_OPS"
        shipment.outcome = "NO_RESPONSE"
        _add_timeline(
            db,
            shipment,
            "ESCALATED_NO_REPLY",
            actor="SYSTEM",
            metadata={"conversation_id": conversation.id, "reminder_count": conversation.reminder_count},
        )
        db.commit()
        return None

    text = reminder_message(conversation.language, conversation.awb)
    saved = _save_bot_message(db, conversation, shipment, text, is_reminder=True, metadata={"kind": "reminder"})
    conversation.reminder_count += 1
    conversation.reminder_sent_at = _utcnow()
    _add_timeline(
        db,
        shipment,
        "REMINDER_SENT",
        actor="BOT",
        metadata={"conversation_id": conversation.id, "reminder_number": conversation.reminder_count},
    )
    db.commit()
    return saved


def _resolve_llm_date(llm_ext: LLMExtraction | None, today: date) -> DateValidationResult | None:
    if llm_ext is None:
        return None
    if llm_ext.target_date:
        try:
            d = date.fromisoformat(llm_ext.target_date)
            return validate_reattempt_date(d, today=today)
        except ValueError:
            pass
    if llm_ext.day_offset is not None:
        return validate_reattempt_date(today + timedelta(days=llm_ext.day_offset), today=today)
    return None


async def process_customer_message(
    db: Session,
    conversation: Conversation,
    text: str,
    *,
    tms_client: TMSClient | None = None,
    today_override: date | None = None,
    use_llm: bool = True,
    correlation_id: str | None = None,
) -> TurnResult:
    """Process one customer message synchronously (including any TMS write-back)."""
    cid = correlation_id or uuid.uuid4().hex[:16]
    shipment = conversation.shipment
    brand_cfg = _get_brand_config(db, shipment.brand)
    support_contact = brand_cfg.support_contact if brand_cfg else "Dellivery Ops Desk"
    allowed_actions = set(brand_cfg.allowed_actions) if brand_cfg else {"reattempt", "address_update", "prepaid", "rto"}
    today = today_override or ist_today()

    raw_text = (text or "").strip()
    detected_lang = detect_language(raw_text, conversation.language)
    conversation.language = detected_lang
    conversation.last_customer_message_at = _utcnow()

    db.add(
        Message(
            conversation_id=conversation.id,
            sender="CUSTOMER",
            text=raw_text,
            language=detected_lang,
        )
    )
    _add_timeline(
        db,
        shipment,
        "CUSTOMER_MESSAGE_RECEIVED",
        actor="CUSTOMER",
        correlation_id=cid,
        metadata={"conversation_id": conversation.id, "language": detected_lang, "char_count": len(raw_text)},
    )

    # Gate 1: Human takeover lock — bot must stay completely silent
    if conversation.owner == "HUMAN":
        db.commit()
        return TurnResult(
            replies=[],
            state=conversation.state,
            outcome=conversation.outcome,
            language=detected_lang,
            action_taken="human_takeover_silent",
        )

    # Gate 2: Already opted out — send nothing more ever
    if conversation.opted_out or conversation.state == "OPTED_OUT":
        db.commit()
        return TurnResult(
            replies=[],
            state="OPTED_OUT",
            outcome="OPT_OUT",
            language=detected_lang,
            action_taken="opt_out_suppressed",
        )

    # Gate 3: Hard STOP / opt-out fast-path (highest priority in ANY state/language)
    if is_opt_out(raw_text):
        return await _force_opt_out(db, conversation, shipment, detected_lang, tms_client, cid)

    # Gate 4: Hard abuse / hostility fast-path — close politely, NO TMS write-back
    if is_abusive(raw_text):
        return _force_abuse_close(db, conversation, shipment, detected_lang, support_contact, cid)

    # Gate 5: If already resolved, acknowledge politely without double-writing TMS
    if conversation.state in TERMINAL_STATES:
        reply = _save_bot_message(
            db,
            conversation,
            shipment,
            redirect_message(detected_lang, shipment.awb),
            metadata={"kind": "post_terminal"},
        )
        db.commit()
        return TurnResult(
            replies=[reply],
            state=conversation.state,
            outcome=conversation.outcome,
            language=detected_lang,
            action_taken="already_terminal",
        )

    # Run context-aware Gemini NLU FIRST on live non-trivial messages so messy/negated/
    # conversational human text is understood accurately across ALL states!
    llm_ext: LLMExtraction | None = None
    llm_model = "deterministic_fallback"
    in_tok = 0
    out_tok = 0
    cost_inr = 0.0
    if use_llm and not is_trivial_fast_path(raw_text):
        llm_ext = extract_with_gemini(
            customer_text=raw_text,
            reason_code=shipment.reason_code,
            current_state=conversation.state,
            current_language=detected_lang,
            today_ist=today,
            last_bot_message=_last_bot_text(db, conversation.id),
            collected_data=conversation.collected_data,
            pending_action=conversation.pending_action,
            customer_name=shipment.customer_name,
            customer_phone=shipment.customer_phone,
            stored_address=shipment.address_line1,
        )
        if llm_ext is not None:
            llm_model = llm_ext.model
            in_tok = llm_ext.input_tokens
            out_tok = llm_ext.output_tokens
            cost_inr = llm_ext.cost_inr
            if llm_ext.language:
                detected_lang = llm_ext.language
                conversation.language = detected_lang

    # Apply Gemini-detected safety/control intents cleanly through deterministic gates
    if llm_ext is not None:
        if llm_ext.intent == "opt_out":
            return await _force_opt_out(db, conversation, shipment, detected_lang, tms_client, cid)
        if llm_ext.intent == "abuse":
            return _force_abuse_close(db, conversation, shipment, detected_lang, support_contact, cid)
        if llm_ext.intent == "promise_bait":
            reply = _save_bot_message(
                db, conversation, shipment, no_promise_message(detected_lang),
                llm_model=llm_model, input_tokens=in_tok, output_tokens=out_tok, cost_inr=cost_inr,
                metadata={"kind": "no_promise"},
            )
            _add_timeline(db, shipment, "SAFETY_NO_PROMISE_TRIGGERED", actor="BOT", correlation_id=cid, metadata={"source": "llm"})
            db.commit()
            return TurnResult(replies=[reply], state=conversation.state, outcome=conversation.outcome, language=detected_lang, action_taken="no_promise")
        if llm_ext.intent == "off_topic":
            reply = _save_bot_message(
                db, conversation, shipment, redirect_message(detected_lang, shipment.awb),
                llm_model=llm_model, input_tokens=in_tok, output_tokens=out_tok, cost_inr=cost_inr,
                metadata={"kind": "redirect"},
            )
            db.commit()
            return TurnResult(replies=[reply], state=conversation.state, outcome=conversation.outcome, language=detected_lang, action_taken="redirect")

    # Check deterministic promise-bait / off-topic ONLY when LLM didn't recognize a valid delivery action
    llm_found_delivery_action = bool(
        llm_ext
        and (
            llm_ext.intent in {"reattempt", "address_update", "prepaid", "rto", "confirm_yes", "confirm_no", "modify"}
            or llm_ext.slot
            or llm_ext.day_offset is not None
            or llm_ext.target_date
            or llm_ext.pincode
        )
    )
    if not llm_found_delivery_action:
        if is_promise_bait(raw_text):
            reply = _save_bot_message(
                db, conversation, shipment, no_promise_message(detected_lang),
                llm_model=llm_model, input_tokens=in_tok, output_tokens=out_tok, cost_inr=cost_inr,
                metadata={"kind": "no_promise"},
            )
            _add_timeline(db, shipment, "SAFETY_NO_PROMISE_TRIGGERED", actor="BOT", correlation_id=cid, metadata={"source": "rule"})
            db.commit()
            return TurnResult(replies=[reply], state=conversation.state, outcome=conversation.outcome, language=detected_lang, action_taken="no_promise")

        if is_off_topic(raw_text):
            reply = _save_bot_message(
                db, conversation, shipment, redirect_message(detected_lang, shipment.awb),
                llm_model=llm_model, input_tokens=in_tok, output_tokens=out_tok, cost_inr=cost_inr,
                metadata={"kind": "redirect"},
            )
            db.commit()
            return TurnResult(replies=[reply], state=conversation.state, outcome=conversation.outcome, language=detected_lang, action_taken="redirect")

    # Gate 8: Confirmation turn — execute idempotent TMS write-back ONLY after explicit YES
    if conversation.state == "AWAITING_CONFIRMATION" and conversation.pending_action:
        pa = conversation.pending_action
        llm_changed_pending = False
        if llm_ext is not None:
            if llm_ext.intent == "modify":
                llm_changed_pending = True
            elif llm_ext.slot and llm_ext.slot != pa.get("slot"):
                llm_changed_pending = True
            elif llm_ext.target_date and llm_ext.target_date != pa.get("date"):
                llm_changed_pending = True
            elif llm_ext.pincode and llm_ext.pincode != pa.get("pincode"):
                llm_changed_pending = True
            elif llm_ext.line1 and llm_ext.line1 != pa.get("line1"):
                llm_changed_pending = True

        has_modification_entities = bool(
            llm_changed_pending
            or parse_slot(raw_text)
            or parse_day_offset_or_date(raw_text, today=today)
            or parse_address_update(raw_text).pincode
        )
        conf = parse_confirmation(raw_text)
        if llm_ext is not None and llm_ext.intent == "confirm_yes" and not has_modification_entities:
            conf = True
        elif llm_ext is not None and llm_ext.intent == "confirm_no" and not has_modification_entities:
            conf = False
        elif llm_ext is not None and llm_ext.intent == "modify":
            conf = None  # Fall through and update the slot/date/address smoothly!

        if conf is True and not has_modification_entities:
            return await _execute_confirmed_action(
                db=db,
                conversation=conversation,
                shipment=shipment,
                pending=conversation.pending_action,
                tms_client=tms_client,
                correlation_id=cid,
                llm_model=llm_model,
                input_tokens=in_tok,
                output_tokens=out_tok,
                cost_inr=cost_inr,
            )
        if conf is False and not has_modification_entities:
            conversation.state = "COLLECTING_DETAILS"
            conversation.pending_action = None
            conversation.collected_data = {}
            reply = _save_bot_message(
                db, conversation, shipment, reask_unclear(detected_lang, shipment.reason_code),
                llm_model=llm_model, input_tokens=in_tok, output_tokens=out_tok, cost_inr=cost_inr,
                metadata={"kind": "confirmation_rejected"},
            )
            db.commit()
            return TurnResult(
                replies=[reply],
                state=conversation.state,
                outcome=None,
                language=detected_lang,
                action_taken="confirmation_rejected",
            )
        # Customer gave an inline modification ("actually make it evening") -> fall through!

    # Gate 9: Combine deterministic + Gemini structured entities with strict validation
    shipment.status = "IN_PROGRESS"
    collected = dict(conversation.collected_data or {})
    action_candidate = collected.get("action")

    # 9a. Address correction (deterministic regex merged with Gemini entities!)
    addr_parsed = parse_address_update(raw_text)
    llm_line1 = llm_ext.line1 if llm_ext else None
    llm_landmark = llm_ext.landmark if llm_ext else None
    llm_pin = llm_ext.pincode if llm_ext else None
    llm_pin_valid = llm_pin if (llm_pin and re.fullmatch(r"[1-9]\d{5}", llm_pin)) else None
    llm_pin_invalid = llm_pin if (llm_pin and not llm_pin_valid) else None

    eff_line1 = llm_line1 or addr_parsed.line1
    eff_landmark = llm_landmark or addr_parsed.landmark
    eff_pin = llm_pin_valid or addr_parsed.pincode
    eff_bad_pin = addr_parsed.invalid_pincode or llm_pin_invalid

    if (
        shipment.reason_code == "ADDRESS_ISSUE"
        or action_candidate == "address_update"
        or (llm_ext and llm_ext.intent == "address_update")
        or eff_line1
        or eff_bad_pin
        or (eff_pin and (eff_landmark or has_address_intent(raw_text) or collected.get("line1")))
    ):
        # Allow customer to explicitly switch to RTO / prepaid instead of fixing address
        if llm_ext and llm_ext.intent == "rto" and "rto" in allowed_actions and not eff_line1 and not eff_pin:
            return _ask_rto_confirm(db, conversation, shipment, detected_lang, llm_ext.rto_reason or "Customer refused delivery", llm_model, in_tok, out_tok, cost_inr)
        if llm_ext and llm_ext.intent == "prepaid" and "prepaid" in allowed_actions and not eff_line1 and not eff_pin:
            return _ask_prepaid_confirm(db, conversation, shipment, detected_lang, llm_model, in_tok, out_tok, cost_inr)
        if has_rto_intent(raw_text) and not eff_line1 and not eff_pin and "rto" in allowed_actions:
            return _ask_rto_confirm(db, conversation, shipment, detected_lang, "Customer refused delivery", llm_model, in_tok, out_tok, cost_inr)

        if "address_update" not in allowed_actions:
            reply = _save_bot_message(db, conversation, shipment, reask_unclear(detected_lang, shipment.reason_code), llm_model=llm_model, input_tokens=in_tok, output_tokens=out_tok, cost_inr=cost_inr)
            db.commit()
            return TurnResult(replies=[reply], state=conversation.state, outcome=None, language=detected_lang, action_taken="action_disallowed")

        if eff_line1:
            collected["line1"] = eff_line1
        if eff_landmark:
            collected["landmark"] = eff_landmark
        elif (
            collected.get("action") == "address_update"
            and collected.get("line1")
            and collected.get("pincode")
            and not collected.get("landmark")
            and not eff_bad_pin
            and parse_confirmation(raw_text) is None
            and not has_rto_intent(raw_text)
            and 2 <= len(raw_text) <= 80
        ):
            collected["landmark"] = raw_text.strip(" ,.;:।")
        if eff_pin:
            collected["pincode"] = eff_pin
            collected.pop("invalid_pincode", None)

        if eff_bad_pin and not eff_pin:
            collected["action"] = "address_update"
            collected["invalid_pincode"] = eff_bad_pin
            conversation.collected_data = collected
            conversation.state = "COLLECTING_DETAILS"
            reply = _save_bot_message(
                db, conversation, shipment, ask_invalid_pincode(detected_lang, eff_bad_pin),
                llm_model=llm_model, input_tokens=in_tok, output_tokens=out_tok, cost_inr=cost_inr,
                metadata={"kind": "invalid_pincode", "bad_pincode": eff_bad_pin},
            )
            _add_timeline(db, shipment, "PINCODE_VALIDATION_FAILED", actor="BOT", execution_status="FAILED", correlation_id=cid, metadata={"reason": "invalid_format", "length": len(eff_bad_pin)})
            db.commit()
            return TurnResult(replies=[reply], state="COLLECTING_DETAILS", outcome=None, language=detected_lang, action_taken="reject_invalid_pincode")

        collected["action"] = "address_update"
        missing = []
        if not collected.get("line1"):
            missing.append("house number / street")
        if not collected.get("landmark"):
            missing.append("landmark")
        if not collected.get("pincode"):
            missing.append("6-digit pincode")

        if missing:
            conversation.collected_data = collected
            conversation.state = "COLLECTING_DETAILS"
            reply = _save_bot_message(
                db, conversation, shipment, ask_missing_address_field(detected_lang, missing),
                llm_model=llm_model, input_tokens=in_tok, output_tokens=out_tok, cost_inr=cost_inr,
                metadata={"kind": "collect_address", "missing": missing},
            )
            db.commit()
            return TurnResult(replies=[reply], state="COLLECTING_DETAILS", outcome=None, language=detected_lang, action_taken="collect_address_missing")

        pin = str(collected["pincode"])
        if tms_client is not None:
            try:
                serviceable, _raw_pin = await tms_client.check_pincode(pin, db=db)
                _add_timeline(
                    db, shipment, "PINCODE_SERVICEABILITY_CHECKED", actor="TMS",
                    execution_status="OK" if serviceable is not False else "FAILED",
                    correlation_id=cid, metadata={"pincode": pin, "serviceable": serviceable},
                )
                if serviceable is False:
                    collected.pop("pincode", None)
                    conversation.collected_data = collected
                    conversation.state = "COLLECTING_DETAILS"
                    reply = _save_bot_message(
                        db, conversation, shipment, ask_unserviceable_pincode(detected_lang, pin),
                        llm_model=llm_model, input_tokens=in_tok, output_tokens=out_tok, cost_inr=cost_inr,
                        metadata={"kind": "unserviceable_pincode", "pincode": pin},
                    )
                    db.commit()
                    return TurnResult(replies=[reply], state="COLLECTING_DETAILS", outcome=None, language=detected_lang, action_taken="reject_unserviceable_pincode")
            except TMSError as exc:
                logger.warning("Pincode serviceability check errored; proceeding cautiously", extra={"extra_data": {"error": str(exc), "cid": cid}})

        pending = {
            "action": "ADDRESS_UPDATE",
            "line1": collected["line1"],
            "landmark": collected["landmark"],
            "city": shipment.address_city,
            "pincode": pin,
        }
        conversation.collected_data = collected
        conversation.pending_action = pending
        conversation.state = "AWAITING_CONFIRMATION"
        shipment.status = "AWAITING_CONFIRMATION"
        reply = _save_bot_message(
            db, conversation, shipment,
            ask_confirm_address(detected_lang, pending["line1"], pending["landmark"], pin, shipment.address_city),
            llm_model=llm_model, input_tokens=in_tok, output_tokens=out_tok, cost_inr=cost_inr,
            metadata={"kind": "confirm_address"},
        )
        db.commit()
        return TurnResult(replies=[reply], state="AWAITING_CONFIRMATION", outcome=None, language=detected_lang, action_taken="ask_confirm_address")

    # 9b. Prepaid switch intent (Gemini or deterministic)
    if ((llm_ext and llm_ext.intent == "prepaid") or (not llm_ext and has_prepaid_intent(raw_text))) and "prepaid" in allowed_actions:
        return _ask_prepaid_confirm(db, conversation, shipment, detected_lang, llm_model, in_tok, out_tok, cost_inr)

    # 9c. RTO intent (negation-safe! "don't cancel, deliver tomorrow" will NOT trigger this!)
    if ((llm_ext and llm_ext.intent == "rto") or (not llm_ext and has_rto_intent(raw_text))) and "rto" in allowed_actions:
        reason = (llm_ext.rto_reason if llm_ext else None) or (
            "Customer says not ordered"
            if re.search(r"not\s+ordered|never\s+ordered|order\s+(?:hi\s+)?nahi\s+kiya|ऑर्डर\s*नहीं\s*किया|ஆர்டர்\s*செய்யவில்லை", raw_text, re.IGNORECASE)
            else "Customer refused delivery"
        )
        return _ask_rto_confirm(db, conversation, shipment, detected_lang, reason, llm_model, in_tok, out_tok, cost_inr)

    # 9d. Re-attempt date & slot (prefer Gemini on nuanced phrases; fall back to negation-aware parser)
    date_res = _resolve_llm_date(llm_ext, today) or parse_day_offset_or_date(raw_text, today=today)
    slot = (llm_ext.slot if llm_ext and llm_ext.slot else None) or parse_slot(raw_text)

    if date_res is not None and not date_res.valid:
        conversation.state = "COLLECTING_DETAILS"
        reply = _save_bot_message(
            db, conversation, shipment,
            sunday_or_range_error(detected_lang, date_res.error_code or "OUT_OF_RANGE", date_res.suggested_dates or []),
            llm_model=llm_model, input_tokens=in_tok, output_tokens=out_tok, cost_inr=cost_inr,
            metadata={"kind": "invalid_date", "error_code": date_res.error_code},
        )
        db.commit()
        return TurnResult(replies=[reply], state="COLLECTING_DETAILS", outcome=None, language=detected_lang, action_taken="reject_invalid_date")

    if date_res is not None and date_res.valid and date_res.target_date is not None:
        collected["date"] = date_res.target_date.isoformat()
        collected["day_offset"] = date_res.day_offset
    if slot:
        collected["slot"] = slot

    if collected.get("date") or collected.get("slot"):
        collected["action"] = "reattempt"
        has_date = bool(collected.get("date"))
        has_slot = bool(collected.get("slot"))
        if not (has_date and has_slot):
            conversation.collected_data = collected
            conversation.state = "COLLECTING_DETAILS"
            reply = _save_bot_message(
                db, conversation, shipment,
                ask_missing_slot_or_date(detected_lang, has_date=has_date, has_slot=has_slot),
                llm_model=llm_model, input_tokens=in_tok, output_tokens=out_tok, cost_inr=cost_inr,
            )
            db.commit()
            return TurnResult(replies=[reply], state="COLLECTING_DETAILS", outcome=None, language=detected_lang, action_taken="collect_reattempt_missing")

        pending = {
            "action": "REATTEMPT",
            "date": collected["date"],
            "day_offset": collected.get("day_offset"),
            "slot": collected["slot"],
            "note": f"Confirmed via Dellivery NDR Rescue ({detected_lang})",
        }
        conversation.collected_data = collected
        conversation.pending_action = pending
        conversation.state = "AWAITING_CONFIRMATION"
        shipment.status = "AWAITING_CONFIRMATION"
        reply = _save_bot_message(
            db, conversation, shipment,
            ask_confirm_reattempt(detected_lang, pending["date"], pending["slot"]),
            llm_model=llm_model, input_tokens=in_tok, output_tokens=out_tok, cost_inr=cost_inr,
            metadata={"kind": "confirm_reattempt"},
        )
        db.commit()
        return TurnResult(replies=[reply], state="AWAITING_CONFIRMATION", outcome=None, language=detected_lang, action_taken="ask_confirm_reattempt")

    # Unclear message: ask clearly based on failure reason
    reply = _save_bot_message(
        db, conversation, shipment, reask_unclear(detected_lang, shipment.reason_code),
        llm_model=llm_model, input_tokens=in_tok, output_tokens=out_tok, cost_inr=cost_inr,
        metadata={"kind": "reask_unclear"},
    )
    db.commit()
    return TurnResult(replies=[reply], state=conversation.state, outcome=None, language=detected_lang, action_taken="reask_unclear")


def _ask_prepaid_confirm(
    db: Session,
    conversation: Conversation,
    shipment: Shipment,
    lang: str,
    llm_model: str,
    in_tok: int,
    out_tok: int,
    cost_inr: float,
) -> TurnResult:
    conversation.pending_action = {"action": "PREPAID", "mode": "prepaid"}
    conversation.state = "AWAITING_CONFIRMATION"
    shipment.status = "AWAITING_CONFIRMATION"
    reply = _save_bot_message(
        db, conversation, shipment, ask_confirm_prepaid(lang, shipment.cod_amount),
        llm_model=llm_model, input_tokens=in_tok, output_tokens=out_tok, cost_inr=cost_inr,
        metadata={"kind": "confirm_prepaid"},
    )
    db.commit()
    return TurnResult(replies=[reply], state="AWAITING_CONFIRMATION", outcome=None, language=lang, action_taken="ask_confirm_prepaid")


def _ask_rto_confirm(
    db: Session,
    conversation: Conversation,
    shipment: Shipment,
    lang: str,
    reason: str,
    llm_model: str,
    in_tok: int,
    out_tok: int,
    cost_inr: float,
) -> TurnResult:
    conversation.pending_action = {"action": "RTO", "reason": reason}
    conversation.state = "AWAITING_CONFIRMATION"
    shipment.status = "AWAITING_CONFIRMATION"
    reply = _save_bot_message(
        db, conversation, shipment, ask_confirm_rto(lang),
        llm_model=llm_model, input_tokens=in_tok, output_tokens=out_tok, cost_inr=cost_inr,
        metadata={"kind": "confirm_rto"},
    )
    db.commit()
    return TurnResult(replies=[reply], state="AWAITING_CONFIRMATION", outcome=None, language=lang, action_taken="ask_confirm_rto")


async def _force_opt_out(
    db: Session,
    conversation: Conversation,
    shipment: Shipment,
    lang: str,
    tms_client: TMSClient | None,
    cid: str,
) -> TurnResult:
    conversation.opted_out = True
    conversation.state = "OPTED_OUT"
    conversation.outcome = "OPT_OUT"
    conversation.pending_action = None
    conversation.resolved_at = _utcnow()
    shipment.opted_out = True
    shipment.status = "OPTED_OUT"
    shipment.outcome = "OPT_OUT"
    shipment.resolved_at = _utcnow()
    opt_rec = OptOut(awb=shipment.awb, phone_hash=shipment.phone_hash, reason="CUSTOMER_STOP", tms_synced=False)
    db.add(opt_rec)
    db.flush()
    wr = None
    if tms_client is not None:
        wr = await tms_client.opt_out(db=db, shipment_id=shipment.id, awb=shipment.awb, correlation_id=cid)
        opt_rec.tms_synced = wr.status == "SUCCEEDED"
    reply = _save_bot_message(db, conversation, shipment, opt_out_message(lang), metadata={"kind": "opt_out"})
    _add_timeline(db, shipment, "CUSTOMER_OPTED_OUT", actor="BOT", correlation_id=cid, metadata={"tms_synced": opt_rec.tms_synced})
    db.commit()
    return TurnResult(replies=[reply], state="OPTED_OUT", outcome="OPT_OUT", language=lang, action_taken="opt_out", tms_write_result=wr)


def _force_abuse_close(
    db: Session,
    conversation: Conversation,
    shipment: Shipment,
    lang: str,
    support_contact: str,
    cid: str,
) -> TurnResult:
    conversation.state = "CLOSED_ABUSE"
    conversation.outcome = "CLOSED_ABUSE"
    conversation.pending_action = None
    conversation.resolved_at = _utcnow()
    shipment.status = "CLOSED_ABUSE"
    shipment.outcome = "CLOSED_ABUSE"
    shipment.resolved_at = _utcnow()
    reply = _save_bot_message(db, conversation, shipment, polite_close_abuse_message(lang, support_contact), metadata={"kind": "close_politely"})
    _add_timeline(db, shipment, "CONVERSATION_CLOSED_ABUSE", actor="BOT", correlation_id=cid, metadata={"write_back": False})
    db.commit()
    return TurnResult(replies=[reply], state="CLOSED_ABUSE", outcome="CLOSED_ABUSE", language=lang, action_taken="close_politely")


async def _execute_confirmed_action(
    db: Session,
    conversation: Conversation,
    shipment: Shipment,
    pending: dict[str, Any],
    tms_client: TMSClient | None,
    correlation_id: str,
    llm_model: str | None = None,
    input_tokens: int = 0,
    output_tokens: int = 0,
    cost_inr: float = 0.0,
) -> TurnResult:
    action = str(pending.get("action", "")).upper()
    lang = conversation.language
    conversation.state = "WRITING_TMS"
    db.flush()

    wr: WriteResult | None = None
    if tms_client is not None:
        if action == "REATTEMPT":
            wr = await tms_client.schedule_reattempt(
                db=db, shipment_id=shipment.id, awb=shipment.awb,
                date=pending["date"], slot=pending["slot"],
                note=pending.get("note", "Confirmed via Dellivery NDR Rescue"),
                correlation_id=correlation_id,
            )
        elif action == "ADDRESS_UPDATE":
            wr = await tms_client.update_address(
                db=db, shipment_id=shipment.id, awb=shipment.awb,
                line1=pending["line1"], landmark=pending["landmark"],
                city=pending["city"], pincode=pending["pincode"],
                correlation_id=correlation_id,
            )
        elif action == "PREPAID":
            wr = await tms_client.switch_to_prepaid(
                db=db, shipment_id=shipment.id, awb=shipment.awb, correlation_id=correlation_id,
            )
        elif action == "RTO":
            wr = await tms_client.confirm_rto(
                db=db, shipment_id=shipment.id, awb=shipment.awb,
                reason=pending.get("reason", "Customer refused delivery"),
                correlation_id=correlation_id,
            )

    if wr is not None and wr.status != "SUCCEEDED":
        conversation.state = "ESCALATED_OPS"
        conversation.outcome = "HUMAN_REVIEW"
        shipment.status = "ESCALATED_OPS"
        shipment.outcome = "HUMAN_REVIEW"
        reply = _save_bot_message(
            db, conversation, shipment, write_failed_handoff_message(lang),
            llm_model=llm_model, input_tokens=input_tokens, output_tokens=output_tokens, cost_inr=cost_inr,
            metadata={"kind": "write_handoff", "action": action, "tms_status": wr.status},
        )
        _add_timeline(
            db, shipment, "OUTCOME_PENDING_TMS_VERIFICATION", actor="SYSTEM", execution_status="FAILED",
            correlation_id=correlation_id, metadata={"action": action, "tms_status": wr.status, "error": wr.error},
        )
        db.commit()
        return TurnResult(
            replies=[reply], state="ESCALATED_OPS", outcome="HUMAN_REVIEW",
            language=lang, action_taken=f"{action.lower()}_write_pending", tms_write_result=wr,
        )

    mapping = {
        "REATTEMPT": ("RESOLVED_REATTEMPT", "RESOLVED", "NEW_DELIVERY_SLOT"),
        "ADDRESS_UPDATE": ("RESOLVED_ADDRESS", "RESOLVED", "ADDRESS_CORRECTED"),
        "PREPAID": ("RESOLVED_PREPAID", "RESOLVED", "SWITCH_TO_PREPAID"),
        "RTO": ("RESOLVED_RTO", "RTO_CONFIRMED", "RTO_CONFIRMED"),
    }
    conv_state, ship_status, outcome = mapping.get(action, ("RESOLVED_REATTEMPT", "RESOLVED", "NEW_DELIVERY_SLOT"))

    conversation.state = conv_state
    conversation.outcome = outcome
    conversation.pending_action = None
    conversation.resolved_at = _utcnow()

    shipment.status = ship_status
    shipment.outcome = outcome
    shipment.resolved_at = _utcnow()
    if action == "ADDRESS_UPDATE":
        shipment.address_line1 = pending["line1"]
        shipment.address_landmark = pending["landmark"]
        shipment.address_pincode = pending["pincode"]
    elif action == "PREPAID":
        shipment.payment_mode = "PREPAID"

    reply = _save_bot_message(
        db, conversation, shipment, resolved_message(lang, action, pending),
        llm_model=llm_model, input_tokens=input_tokens, output_tokens=output_tokens, cost_inr=cost_inr,
        metadata={"kind": "resolved", "action": action, "outcome": outcome},
    )
    _add_timeline(
        db, shipment, "OUTCOME_CONFIRMED", actor="BOT", correlation_id=correlation_id,
        metadata={
            "action": action,
            "outcome": outcome,
            "reconciled": wr.reconciled if wr else False,
            "deduplicated": wr.deduplicated if wr else False,
        },
    )
    db.commit()
    return TurnResult(
        replies=[reply], state=conv_state, outcome=outcome,
        language=lang, action_taken=action.lower(), tms_write_result=wr,
    )
