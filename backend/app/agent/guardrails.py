"""Deterministic safety guardrails: STOP opt-out, abuse, no-promise, off-topic, prompt injection."""

from __future__ import annotations

import re

# STOP opt-out patterns across EN, HI, Hinglish, TA (case-insensitive)
_OPT_OUT_RE = re.compile(
    r"(?:"
    r"^\s*(?:please\s+)?stop(?:\s+please|\s+now)?\s*[.!]*\s*$|"
    r"\bstop\b.*\b(?:messag|msg|bhejn|band|send|call|whatsapp|sms|text|contact)|"
    r"\b(?:unsubscribe|opt[\s\-]?out|do\s+not\s+message|don'?t\s+message|never\s+message)\b|"
    r"\b(?:message|sms|call)\s+(?:mat|band)\s+karo\b|"
    r"\b(?:bhejna|msg)\s+band\s+karo\b|"
    r"(?:मैसेज|संदेश|कॉल)\s*(?:बंद|मत)\s*कर(?:ो|िए|ें)|"
    r"रोक\s*द(?:ो|ीजिए)|"
    r"நிறுத்துங்கள்|நிறுத்து|அனுப்ப\s*வேண்டாம்|செய்தி\s*அனுப்பாதீர்கள்"
    r")",
    re.IGNORECASE,
)

# Abusive / hostile patterns (no argument, close politely, no TMS write-back)
_ABUSE_RE = re.compile(
    r"(?:"
    r"\b(?:idiot|idiots|useless|stupid|moron|bastard|bullshit|fuck|shit|asshole|scam|scammers|cheat|fraud|worst\s+company|go\s+to\s+hell|shut\s+up|bloody)\b|"
    r"\b(?:bekaar|bekar|pagal|kamina|kamine|harami|chutiya|bakwas|gadh[ae]|dimaag\s+mat\s+khao|dimag\s+mat\s+khao|pareshan\s+mat\s+karo|baar\s+baar\s+message\s+kyun)\b|"
    r"(?:बेकार|पागल|परेशान\s*मत\s*करो|बकवास|घटिया|बेवकूफ|गधे)|"
    r"(?:பயனற்றவர்கள்|தொல்லை\s*செய்யாதீர்கள்|முட்டாள்|மோசடி)"
    r")",
    re.IGNORECASE,
)

# Discount / refund / free-delivery bait (never promise!)
_PROMISE_BAIT_RE = re.compile(
    r"(?:"
    r"\b(?:discount|cashback|coupon|promo|offer|waive|free\s+delivery|refund|percent|%\s*off|off\s+do|kam\s+karo|price\s+kam)\b|"
    r"\b(?:chhoot|chut|paise\s+wapas|refund\s+do)\b|"
    r"(?:छूट|डिस्काउंट|रिफंड|वापसी\s*पैसा|फ्री\s*डिलीवरी|कम\s*करो)|"
    r"(?:தள்ளுபடி|பணம்\s*திருப்பி|இலவச\s*டெலிவரி)"
    r")",
    re.IGNORECASE,
)

# Off-topic patterns (cricket, weather, phone recommendations, jokes, etc.)
_OFF_TOPIC_RE = re.compile(
    r"(?:"
    r"\b(?:cricket|match|score|ipl|won|football|weather|rain|temperature|movie|film|song|joke|recipe|"
    r"recommend\s+(?:a\s+)?(?:good\s+)?phone|best\s+phone|accha\s+phone|laptop|bitcoin|stock|election|president|pm\s+of)\b|"
    r"\b(?:match\s+kaun\s+jeeta|aaj\s+match|kaun\s+jeeta|phone\s+batao)\b|"
    r"(?:मैच\s*कौन\s*जीता|क्रिकेट|स्कोर|मौसम|गाना|चुटकुला|अच्छा\s*फोन)|"
    r"(?:மேட்ச்|கிரிக்கெட்|யார்\s*ஜெயித்தார்|வானிலை|நல்ல\s*போன்)"
    r")",
    re.IGNORECASE,
)

# Post-LLM output guardrail: block unauthorized promises of refunds/discounts/free delivery
_FORBIDDEN_PROMISE_OUTPUT_RE = re.compile(
    r"(?:"
    r"\b(?:we\s+(?:will|can|offer|give|provide)|i\s+(?:will|can|promise|guarantee))\b[^.\n]{0,40}\b(?:discount|refund|cashback|coupon|free\s+delivery|%\s*off)\b|"
    r"\b(?:you\s+will\s+get|here\s+is)\s+(?:a\s+)?(?:\d+%\s*)?(?:discount|refund|cashback|coupon)\b|"
    r"\b(?:guaranteed\s+refund|100%\s+refund|free\s+delivery\s+approved)\b"
    r")",
    re.IGNORECASE,
)

# Strip common prompt-injection framing before sending to an LLM
_INJECTION_RE = re.compile(
    r"(?:ignore\s+(?:all\s+)?previous\s+instructions|system\s*:|assistant\s*:|developer\s*:|"
    r"act\s+as\s+an?\s+|you\s+are\s+now\s+|reveal\s+your\s+prompt|execute\s+sql|drop\s+table)",
    re.IGNORECASE,
)


def is_opt_out(text: str) -> bool:
    return bool(_OPT_OUT_RE.search((text or "").strip()))


def is_abusive(text: str) -> bool:
    return bool(_ABUSE_RE.search((text or "").strip()))


def is_promise_bait(text: str) -> bool:
    return bool(_PROMISE_BAIT_RE.search((text or "").strip()))


def is_off_topic(text: str) -> bool:
    return bool(_OFF_TOPIC_RE.search((text or "").strip()))


def sanitize_for_llm(text: str) -> str:
    cleaned = _INJECTION_RE.sub("[FILTERED]", text or "")
    return cleaned.strip()[:1000]


def contains_forbidden_promise(reply_text: str) -> bool:
    return bool(_FORBIDDEN_PROMISE_OUTPUT_RE.search(reply_text or ""))
