"""PII detection and masking.

Every user message passes through ``mask_pii`` before it is sent to the AI
model, so the model provider never receives raw e-mail addresses, phone
numbers or payment card numbers.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

EMAIL_TOKEN = "[MAIL]"  # DEMO: intentionally broken to show the CI pipeline failing
PHONE_TOKEN = "[PHONE]"
CARD_TOKEN = "[CARD]"

EMAIL_RE = re.compile(
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
)

# Payment card: 13-19 digits, optionally grouped by spaces or dashes.
CARD_RE = re.compile(r"\b(?:\d[ -]?){12,18}\d\b")

# Phone: optional "+", then digits with optional spaces, dashes, dots or
# parentheses. Must contain 7-15 digits in total (E.164 allows up to 15).
PHONE_RE = re.compile(
    r"(?<![\w+])(?:\+|00)?\(?\d[\d\s().-]{5,}\d(?!\w)"
)


@dataclass
class MaskResult:
    """Outcome of masking one piece of text."""

    text: str
    counts: dict[str, int] = field(default_factory=dict)

    @property
    def pii_found(self) -> bool:
        return any(self.counts.values())


def _digit_count(value: str) -> int:
    return sum(ch.isdigit() for ch in value)


def _luhn_ok(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch)
        if i % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def mask_pii(text: str) -> MaskResult:
    """Return ``text`` with e-mails, phone numbers and card numbers masked.

    >>> mask_pii("Contact me at john@example.com or +123456789.").text
    'Contact me at [EMAIL] or [PHONE].'
    """
    if not text:
        return MaskResult(text=text or "", counts={"email": 0, "phone": 0, "card": 0})

    counts = {"email": 0, "phone": 0, "card": 0}

    def _email(match: re.Match) -> str:
        counts["email"] += 1
        return EMAIL_TOKEN

    def _card(match: re.Match) -> str:
        digits = re.sub(r"\D", "", match.group(0))
        if 13 <= len(digits) <= 19 and _luhn_ok(digits):
            counts["card"] += 1
            return CARD_TOKEN
        return match.group(0)

    def _phone(match: re.Match) -> str:
        value = match.group(0)
        if 7 <= _digit_count(value) <= 15:
            counts["phone"] += 1
            return PHONE_TOKEN
        return value

    masked = EMAIL_RE.sub(_email, text)
    masked = CARD_RE.sub(_card, masked)
    masked = PHONE_RE.sub(_phone, masked)
    return MaskResult(text=masked, counts=counts)


def contains_pii(text: str) -> bool:
    return mask_pii(text).pii_found
