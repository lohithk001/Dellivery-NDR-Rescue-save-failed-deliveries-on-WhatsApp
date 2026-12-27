"""Deterministic validators & parsers for dates (IST, no Sundays), slots, addresses, pincodes, confirmations."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")

VALID_SLOTS = ("morning", "afternoon", "evening")

_SLOT_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("morning", re.compile(r"\b(?:morning|am|subah|subha|savere|mrng|before\s*(?:12|noon))\b|सुबह|सवेरे|காலை", re.IGNORECASE)),
    ("afternoon", re.compile(r"\b(?:afternoon|noon|dopahar|dopehar|aftrn|lunch(?:\s*time|\s*ke\s*baad)?|after\s*lunch)\b|दोपहर|மதியம்", re.IGNORECASE)),
    ("evening", re.compile(r"\b(?:evening|eve|shaam|sham|night|tonight|after\s*office|after\s*work|pm)\b|शाम|மாலை", re.IGNORECASE)),
]

# Explicit clock time extraction (e.g. "after 6 pm", "6pm", "10 am", "11 baje subah", "4 baje", "17:00")
_TIME_HOUR_RE = re.compile(r"\b(\d{1,2})(?::\d{2})?\s*(am|pm|baje|बजे)\b|\bafter\s+(\d{1,2})\b", re.IGNORECASE)

# Negation markers preceding a slot ("not morning", "subah nahi", "don't want afternoon")
_NEGATED_SLOT_RE = re.compile(
    r"\b(?:not|no|don'?t\s+(?:want|come)?|won'?t\s+be\s+(?:available|home)?|busy(?:\s+in)?|can'?t)\s+(?:in\s+the\s+|on\s+|at\s+)?(morning|afternoon|evening|subah|dopahar|shaam)\b|"
    r"\b(morning|afternoon|evening|subah|dopahar|shaam)\s+(?:nahi|nahin|nhi|not|mat|busy|unavailable)\b",
    re.IGNORECASE,
)

# Day-offset parsing (order matters: check "day after tomorrow" / "நாளை மறுநாள்" BEFORE "tomorrow" / "நாளை"!)
_DAY_OFFSET_PATTERNS: list[tuple[int, re.Pattern[str]]] = [
    (2, re.compile(r"\b(?:day\s+after\s+tomorrow|parso|parson|day\s*after|in\s+(?:2|two)\s+days|(?:2|two)\s+days?\s+later)\b|परसों|परसो|நாளை\s*மறுநாள்", re.IGNORECASE)),
    (3, re.compile(r"\b(?:in\s+(?:3|three)\s+days|(?:3|three)\s+days?\s+later|after\s+(?:3|three)\s+days|teesri?\s+din)\b|3\s*दिन\s*बाद|மூன்று\s*நாள்", re.IGNORECASE)),
    (1, re.compile(r"\b(?:tomorrow|tmrw|tmr|kal|next\s+day)\b|कल|நாளை", re.IGNORECASE)),
    (0, re.compile(r"\b(?:today|tdy|aaj|tonight|this\s+(?:morning|afternoon|evening)|right\s+now|same\s+day)\b|आज|இன்று", re.IGNORECASE)),
]

_WEEKDAY_PATTERNS: list[tuple[int, re.Pattern[str]]] = [
    (0, re.compile(r"\b(?:monday|mon|somvar|somwar)\b|सोमवार|திங்கள்", re.IGNORECASE)),
    (1, re.compile(r"\b(?:tuesday|tue|tues|mangalvar|mangalwar)\b|मंगलवार|செவ்வாய்", re.IGNORECASE)),
    (2, re.compile(r"\b(?:wednesday|wed|budhvar|budhwar)\b|बुधवार|புதன்", re.IGNORECASE)),
    (3, re.compile(r"\b(?:thursday|thu|thur|thurs|guruvar|guruwar|brihaspativar)\b|गुरुवार|வியாழன்", re.IGNORECASE)),
    (4, re.compile(r"\b(?:friday|fri|shukravar|shukrawar)\b|शुक्रवार|வெள்ளி", re.IGNORECASE)),
    (5, re.compile(r"\b(?:saturday|sat|shanivar|shaniwar)\b|शनिवार|சனி", re.IGNORECASE)),
    (6, re.compile(r"\b(?:sunday|sun|ravivar|raviwar|itvaar|itwar)\b|रविवार|ஞாயிறு", re.IGNORECASE)),
]

_ISO_DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")

# Yes / No confirmation detection across EN, HI, Hinglish, TA
_CONFIRM_YES_RE = re.compile(
    r"(?:"
    r"^\s*(?:yes|y|yep|yeah|yup|ok|okay|sure|confirm|confirmed|correct|right|proceed|done|alright|perfect|fine|haan|han|ha|ji|haanji|sahi|bilkul)\b|"
    r"\b(?:yes[,\s]+correct|yes[,\s]+confirm|sounds\s+good|go\s+ahead|that\s+works|works\s+for\s+me|please\s+do|book\s+it|schedule\s+it|"
    r"haan[,\s]+sahi|haan[,\s]+theek|haan[,\s]+bhej|sahi\s+hai|theek\s+hai|bilkul\s+sahi|kar\s+do|confirm\s+kar)\b|"
    r"(?:हाँ[,\s]*सही|हां[,\s]*सही|जी\s*हाँ|सही\s*है|ठीक\s*है|पुष्टि|कर\s*दीजिए|कर\s*दो)|"
    r"(?:ஆம்[,\s]*சரி|ஆம்|சரி|உறுதி)"
    r")",
    re.IGNORECASE,
)

_CONFIRM_NO_RE = re.compile(
    r"(?:"
    r"^\s*(?:no|n|nope|nah|wrong|change|cancel|edit|wait|nahi|nahin|nhi|galat)\b|"
    r"\b(?:not\s+correct|is\s+wrong|change\s+it|make\s+it|instead|galat\s+hai|badal|mat\s+karo)\b|"
    r"(?:नहीं|गलत\s*है|बदल|रुकिए)|"
    r"(?:இல்லை|தவறு|மாற்று)"
    r")",
    re.IGNORECASE,
)

# Prepaid intent across EN, HI, Hinglish, TA
_PREPAID_RE = re.compile(
    r"(?:"
    r"\b(?:prepaid|online|upi|gpay|phonepe|paytm|card|net\s*banking|payment\s*link|upi\s*link|pay\s*now|pay\s*online)\b|"
    r"(?:ऑनलाइन|यूपीआई|भुगतान|पेमेंट|लिंक|प्रीपेड|नकद\s*नहीं)|"
    r"(?:ஆன்லைன்|யூபிஐ|செலுத்த|பணம்\s*இல்லை|இணைப்பு)"
    r")",
    re.IGNORECASE,
)

# RTO / refusal / not-ordered intent across EN, HI, Hinglish, TA
_RTO_RE = re.compile(
    r"(?:"
    r"\b(?:cancel|return|rto|refuse|don'?t\s+want|do\s+not\s+want|never\s+ordered|didn'?t\s+order|did\s+not\s+order|not\s+ordered|"
    r"nahi\s+chahiye|nahin\s+chahiye|wapas|order\s+hi\s+nahi|order\s+nahi\s+kiya|send\s+back)\b|"
    r"(?:रद्द|वापस\s*ले\s*जाइ?ए|नहीं\s*चाहिए|ऑर्डर\s*नहीं\s*किया|लौटा\s*दें)|"
    r"(?:ரத்து|திருப்பி\s*அனுப்பு|வேண்டாம்|ஆர்டர்\s*செய்யவில்லை)"
    r")",
    re.IGNORECASE,
)

# Negated RTO ("don't cancel", "cancel mat karo", "रद्द मत करो")
_NEGATED_RTO_RE = re.compile(
    r"\b(?:don'?t|do\s+not|not\s+to|please\s+don'?t)\s+(?:cancel|return|rto|send\s+back)\b|"
    r"\b(?:cancel|return|rto)\s+(?:mat|nahi|nahin|nhi)\s*(?:karo|karna|kijiye)?\b|"
    r"(?:रद्द|वापस)\s*मत\s*कर(?:ो|िए|ें)|"
    r"ரத்து\s*செய்ய\s*வேண்டாம்",
    re.IGNORECASE,
)

# Address intent hints
_ADDRESS_HINT_RE = re.compile(
    r"(?:"
    r"\b(?:address|house|flat|plot|apartment|sector|cross|lane|colony|nagar|extension|landmark|near|pincode|pin\s*code|pin|pata|ghar\s+ka\s+number|ke\s+paas)\b|"
    r"(?:पता|मकान|फ्लैट|के\s*पास|पिनकोड|पिन|लैंडमार्क)|"
    r"(?:முகவரி|பின்கோடு|அருகில்|இல்லம்)"
    r")",
    re.IGNORECASE,
)

# Explicit valid 6-digit Indian pincode (starts 1-9)
_VALID_PINCODE_RE = re.compile(r"(?<!\d)([1-9]\d{5})(?!\d)")
# Explicit labeled pincode (may be malformed, e.g. 5 digits "pincode 41102" or "pin 11001" or "பின்கோடு 64101")
_LABELED_PINCODE_RE = re.compile(
    r"(?:pincode|pin\s*code|pin|पिनकोड|पिन|பின்கோடு)\s*[:\-]?\s*(\d{3,8})(?!\d)",
    re.IGNORECASE,
)
# Bare 5-digit or 7-digit pincode at end of an address-like message
_TRAILING_BAD_PIN_RE = re.compile(r"(?:,\s*|\s+)(\d{4,5}|\d{7,8})\s*[.!।]?\s*$")


@dataclass
class DateValidationResult:
    valid: bool
    target_date: date | None
    day_offset: int | None
    error_code: str | None = None  # SUNDAY | OUT_OF_RANGE | UNPARSED
    suggested_dates: list[str] | None = None


def ist_today() -> date:
    return datetime.now(IST).date()


def valid_delivery_dates(today: date | None = None) -> list[date]:
    """Return allowed re-attempt dates: today through +3 days (IST), excluding Sundays."""
    base = today or ist_today()
    out: list[date] = []
    for offset in range(0, 4):
        d = base + timedelta(days=offset)
        if d.weekday() != 6:  # 6 == Sunday
            out.append(d)
    return out


def validate_reattempt_date(target: date, today: date | None = None) -> DateValidationResult:
    base = today or ist_today()
    offset = (target - base).days
    suggested = [d.isoformat() for d in valid_delivery_dates(base)]
    if offset < 0 or offset > 3:
        return DateValidationResult(
            valid=False, target_date=target, day_offset=offset, error_code="OUT_OF_RANGE", suggested_dates=suggested
        )
    if target.weekday() == 6:
        return DateValidationResult(
            valid=False, target_date=target, day_offset=offset, error_code="SUNDAY", suggested_dates=suggested
        )
    return DateValidationResult(valid=True, target_date=target, day_offset=offset, suggested_dates=suggested)


_SLOT_ALIASES = {
    "subah": "morning",
    "dopahar": "afternoon",
    "shaam": "evening",
}


def parse_slot(text: str) -> str | None:
    raw = text or ""
    # Exclude explicitly negated slots ("not morning, afternoon", "subah nahi shaam")
    negated: set[str] = set()
    for m in _NEGATED_SLOT_RE.finditer(raw):
        tok = (m.group(1) or m.group(2) or "").lower()
        negated.add(_SLOT_ALIASES.get(tok, tok))

    for slot, pattern in _SLOT_PATTERNS:
        if slot not in negated and pattern.search(raw):
            return slot

    # Map explicit clock hours ("after 6 pm", "10 am", "4 pm", "17:00")
    tm = _TIME_HOUR_RE.search(raw)
    if tm:
        hr_str = tm.group(1) or tm.group(3)
        mer = (tm.group(2) or "").lower()
        if hr_str:
            hr = int(hr_str)
            if mer == "am" or (8 <= hr <= 11 and not mer and "after" not in tm.group(0).lower()):
                return "morning"
            if mer == "pm":
                return "afternoon" if 1 <= hr <= 3 or hr == 12 else "evening"
            if "after" in tm.group(0).lower() and 4 <= hr <= 9:
                return "evening"
            if 12 <= hr <= 15:
                return "afternoon"
            if 16 <= hr <= 21:
                return "evening"
    return None


def parse_day_offset_or_date(text: str, today: date | None = None) -> DateValidationResult | None:
    base = today or ist_today()
    raw = text or ""
    iso_m = _ISO_DATE_RE.search(raw)
    if iso_m:
        try:
            d = date.fromisoformat(iso_m.group(1))
            return validate_reattempt_date(d, base)
        except ValueError:
            pass
    for offset, pattern in _DAY_OFFSET_PATTERNS:
        if pattern.search(raw):
            return validate_reattempt_date(base + timedelta(days=offset), base)
    for target_wd, pattern in _WEEKDAY_PATTERNS:
        if pattern.search(raw):
            days_ahead = (target_wd - base.weekday()) % 7
            return validate_reattempt_date(base + timedelta(days=days_ahead), base)
    return None


def parse_confirmation(text: str) -> bool | None:
    raw = (text or "").strip()
    if not raw:
        return None
    if _CONFIRM_NO_RE.search(raw):
        return False
    if _CONFIRM_YES_RE.search(raw):
        return True
    return None


def has_prepaid_intent(text: str) -> bool:
    return bool(_PREPAID_RE.search(text or ""))


def has_rto_intent(text: str) -> bool:
    raw = text or ""
    if _NEGATED_RTO_RE.search(raw):
        # Remove the negated clause before checking if the user still requested RTO elsewhere
        cleaned = _NEGATED_RTO_RE.sub("", raw)
        return bool(_RTO_RE.search(cleaned))
    return bool(_RTO_RE.search(raw))


def has_address_intent(text: str) -> bool:
    return bool(_ADDRESS_HINT_RE.search(text or ""))


@dataclass
class ParsedAddress:
    line1: str | None = None
    landmark: str | None = None
    pincode: str | None = None
    invalid_pincode: str | None = None


def parse_address_update(text: str) -> ParsedAddress:
    """Extract line1, landmark, and pincode from customer message in EN/HI/Hinglish/TA.

    Explicitly captures malformed pincodes (e.g. 5-digit '41102') in `invalid_pincode`
    so the agent MUST reject and re-ask before confirming.
    """
    raw = (text or "").strip()
    result = ParsedAddress()

    # 0. Never parse bare confirmation messages (e.g. "Yes, correct", "Haan sahi hai", "हाँ, सही है") as addresses!
    if parse_confirmation(raw) is not None and not _LABELED_PINCODE_RE.search(raw) and not _VALID_PINCODE_RE.search(raw):
        return result

    # 1. Check labeled pincode first (catches 5-digit errors cleanly!)
    m_labeled = _LABELED_PINCODE_RE.search(raw)
    if m_labeled:
        pin = m_labeled.group(1)
        if re.fullmatch(r"[1-9]\d{5}", pin):
            result.pincode = pin
        else:
            result.invalid_pincode = pin
    else:
        m_valid = _VALID_PINCODE_RE.search(raw)
        if m_valid:
            result.pincode = m_valid.group(1)
        else:
            m_bad = _TRAILING_BAD_PIN_RE.search(raw)
            if m_bad:
                result.invalid_pincode = m_bad.group(1)

    # 2. Extract landmark (EN, HI, Hinglish, TA)
    landmark_patterns = [
        re.compile(
            r"(?:landmark)\s*[:\-]?\s*([^,\n।]+?)(?=\s*,\s*(?:pin|pincode|पिन|பின்|\d{4,8}\b)|\s+\d{4,8}\b|$)",
            re.IGNORECASE,
        ),
        re.compile(
            r"\bnear\s+([^,\n।]+?)(?=\s*,\s*(?:pin|pincode|\d{4,8}\b)|\s+\d{4,8}\b|$)",
            re.IGNORECASE,
        ),
        re.compile(r",\s*([^,\n।]+?)\s+(?:ke\s+paas|के\s*पास|அருகில்)", re.IGNORECASE),
        re.compile(r"([^,\n।]+?)\s+(?:ke\s+paas|के\s*पास|அருகில்)", re.IGNORECASE),
    ]
    for pat in landmark_patterns:
        lm = pat.search(raw)
        if lm:
            val = lm.group(1).strip(" ,.;:।")
            # Remove leading address prefix if greedy match grabbed line1
            if "," in val:
                val = val.split(",")[-1].strip()
            if val:
                result.landmark = val
                break

    # 3. Extract line1 ONLY when the message genuinely contains address cues
    has_street_or_addr_cue = bool(
        result.landmark
        or result.pincode
        or result.invalid_pincode
        or _ADDRESS_HINT_RE.search(raw)
        or re.search(r"\b(?:flat|house|h\.?\s*no|plot|apt|b-?\d+|sector|cross|lane|road|nagar|colony|extension|marg|gali|street)\b", raw, re.IGNORECASE)
    )
    if not has_street_or_addr_cue:
        return result

    body = raw
    # Strip common lead-ins iteratively (handles chained intros like "House no is missing. Full address: ...")
    intro_patterns = [
        r"^(?:the\s+address\s+is\s+wrong\.?|house\s+no\.?\s+is\s+missing\.?|address\s+galat\s+hai\.?|ghar\s+ka\s+number\s+missing\s+tha\.?)\s*",
        r"^(?:full\s+address\s*[:\-]|address\s+is\s*[:\-]?|it\s+is\s+|it's\s+)\s*",
        r"^(?:पता\s+गलत\s+है[।.,]?|मकान\s+नंबर\s+नहीं\s+था[।.,]?|முகவரி\s+தவறு[।.,]?)\s*",
    ]
    for _ in range(2):
        for ip in intro_patterns:
            body = re.sub(ip, "", body, flags=re.IGNORECASE).strip()

    # Cut off at landmark or pincode marker
    cut_patterns = [
        r",?\s*\blandmark\b.*$",
        r",?\s*\bnear\b\s+.*$",
        r",?\s*[^,]+?\s+(?:ke\s+paas|के\s*पास|அருகில்).*$",
        r",?\s*(?:pincode|pin\s*code|pin|पिनकोड|पिन|பின்கோடு)\s*[:\-]?\s*\d*.*$",
        r",?\s*\d{4,8}\s*[.!।]?\s*$",
    ]
    for cp in cut_patterns:
        body = re.sub(cp, "", body, flags=re.IGNORECASE).strip(" ,.;:।")

    # Only accept line1 if it looks like an actual street/house line (never a pincode-only correction like "Sorry, 411021 hai")
    if body and len(body) >= 6 and not re.fullmatch(r"(?:sorry|माफ़\s*कीजिए|மன்னிக்கவும்|it\s+is|hai|pin)\b.*", body.strip(), re.IGNORECASE):
        if (re.search(r"\d", body) and re.search(r"[A-Za-z\u0900-\u097F\u0B80-\u0BFF]", body)) or "," in body:
            result.line1 = body

    return result
