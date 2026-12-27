"""Multilingual script & lexicon detector for English, Hindi, Hinglish, and Tamil."""

from __future__ import annotations

import re

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_TAMIL_RE = re.compile(r"[\u0B80-\u0BFF]")

# Roman-script Hindi tokens verified from pilot pack + common logistics usage
_HINGLISH_TOKENS = frozenset(
    {
        "haan", "han", "ha", "nahi", "nahin", "nhi", "kal", "parso", "parson", "aaj",
        "subah", "subha", "dopahar", "dopehar", "shaam", "sham", "ghar", "pata", "galat",
        "bhej", "bhejo", "bhejna", "chahiye", "chahie", "kya", "kyun", "kyon", "karo",
        "kar", "karta", "karti", "sakta", "sakti", "hoon", "hun", "hai", "hain", "tha",
        "thi", "theek", "thik", "sahi", "paas", "pe", "mein", "me", "ko", "se", "ka",
        "ki", "ke", "bhai", "bhaiya", "yaar", "mat", "band", "bekaar", "bekar", "pagal",
        "dimaag", "dimag", "pareshan", "maine", "mera", "meri", "wapas", "jao", "abhi",
        "chhoot", "do", "toh", "le", "lunga", "lungi", "pehle", "phir", "fir", "kaun",
        "jeeta", "accha", "acha", "batao", "aaraha", "aajao", "nakad",
    }
)

_CITY_DEFAULT_LANG: dict[str, str] = {
    "chennai": "ta",
    "coimbatore": "ta",
    "madurai": "ta",
    "delhi": "hi",
    "lucknow": "hi",
    "patna": "hi",
    "jaipur": "hi",
    "mumbai": "hinglish",
    "pune": "en",
    "bengaluru": "en",
    "bangalore": "en",
    "hyderabad": "en",
}

_SUPPORTED = frozenset({"en", "hi", "hinglish", "ta"})


def normalize_language(lang: str | None) -> str | None:
    if not lang:
        return None
    low = lang.strip().lower()
    if low in _SUPPORTED:
        return low
    if low in {"hindi", "hin"}:
        return "hi"
    if low in {"tamil", "tam"}:
        return "ta"
    if low in {"english", "eng"}:
        return "en"
    if low in {"hi-latn", "hing", "roman"}:
        return "hinglish"
    return None


def initial_language(preferred_language: str | None, city: str | None = None) -> str:
    """Choose initial opener language when preferred_language may be null (30.6% of seed data)."""
    norm = normalize_language(preferred_language)
    if norm:
        return norm
    if city:
        return _CITY_DEFAULT_LANG.get(city.strip().lower(), "en")
    return "en"


def detect_language(text: str, current_language: str = "en") -> str:
    """Detect customer language from message script and Roman-Hindi lexicon."""
    raw = (text or "").strip()
    if not raw:
        return current_language if current_language in _SUPPORTED else "en"

    # Script checks take highest priority
    if _TAMIL_RE.search(raw):
        return "ta"
    if _DEVANAGARI_RE.search(raw):
        return "hi"

    # Preserve existing language on bare control words like "STOP" / "ok" / bare digits
    stripped_alpha = re.sub(r"[^a-zA-Z\s]", " ", raw.lower()).split()
    if not stripped_alpha:
        return current_language if current_language in _SUPPORTED else "en"
    if stripped_alpha == ["stop"] or stripped_alpha in (["ok"], ["okay"], ["hi"], ["hello"]):
        return current_language if current_language in _SUPPORTED else "en"

    hits = sum(1 for tok in stripped_alpha if tok in _HINGLISH_TOKENS)
    if hits >= 2 or (hits == 1 and len(stripped_alpha) <= 4 and stripped_alpha[0] in _HINGLISH_TOKENS):
        return "hinglish"
    if hits == 1 and current_language == "hinglish":
        return "hinglish"
    if hits == 1 and any(tok in {"parso", "dopahar", "subah", "shaam", "galat", "bhejo", "chahiye", "nahi", "haan", "sahi", "bekaar", "pagal", "band", "mat"} for tok in stripped_alpha):
        return "hinglish"

    # Clear multi-word English message
    if len(stripped_alpha) >= 2 and hits == 0:
        return "en"
    return current_language if current_language in _SUPPORTED else "en"
