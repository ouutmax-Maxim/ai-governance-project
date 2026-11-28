"""Human oversight: detect requests the AI must not decide on its own.

Requests that ask for a consequential decision (credit, refunds above the
self-service limit, account closure, legal or medical judgement, complaints
that threaten legal action) are not answered by the model. They are placed in
a review queue with status ``PENDING_REVIEW`` and the user is told that a
human will handle them.

A real approval dashboard is out of scope; ``ReviewQueue`` simulates it.
"""
from __future__ import annotations

import itertools
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum

HUMAN_REVIEW_MESSAGE = (
    "This request requires human review. A member of our support team will "
    "look at it and get back to you. No automated decision has been made."
)


class ReviewStatus(str, Enum):
    NOT_REQUIRED = "NOT_REQUIRED"
    PENDING_REVIEW = "PENDING_REVIEW"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


# Each trigger: category -> list of regular expressions (case-insensitive).
REVIEW_TRIGGERS: dict[str, list[str]] = {
    "financial_decision": [
        r"\bloans?\b",
        r"\bcredit (limit|line|score|approval|decision)\b",
        r"\bmortgage\b",
        r"\b(approve|deny|reject|grant)\b.*\b(credit|financing|loan|application)\b",
        r"\bwrite[- ]?off\b",
        r"\b(refund|compensation|reimburse\w*)\b.*\b\d{4,}\b",
        r"\b\d{4,}\b.*\b(refund|compensation|reimburse\w*)\b",
    ],
    "account_action": [
        r"\b(close|delete|terminate|suspend|block)\b.*\baccount\b",
        r"\bban (this|the) (user|customer)\b",
    ],
    "legal": [
        r"\b(lawsuit|sue|lawyer|attorney|legal action|court)\b",
        r"\bgdpr (request|complaint)\b",
    ],
    "medical": [
        r"\b(diagnos\w*|prescri\w*|medication|dosage)\b",
    ],
    "employment": [
        r"\b(hire|fire|dismiss|promote)\b.*\b(employee|candidate|staff)\b",
    ],
}

_COMPILED = {
    category: [re.compile(p, re.IGNORECASE) for p in patterns]
    for category, patterns in REVIEW_TRIGGERS.items()
}


@dataclass
class ReviewDecision:
    requires_review: bool
    status: ReviewStatus
    categories: list[str] = field(default_factory=list)


def assess_request(text: str) -> ReviewDecision:
    """Decide whether ``text`` must go to a human reviewer."""
    categories = [
        category
        for category, patterns in _COMPILED.items()
        if any(p.search(text or "") for p in patterns)
    ]
    if categories:
        return ReviewDecision(True, ReviewStatus.PENDING_REVIEW, categories)
    return ReviewDecision(False, ReviewStatus.NOT_REQUIRED, [])


def requires_human_review(text: str) -> bool:
    return assess_request(text).requires_review


@dataclass
class ReviewItem:
    review_id: int
    request_id: str
    masked_text: str
    categories: list[str]
    status: ReviewStatus = ReviewStatus.PENDING_REVIEW
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    reviewer: str | None = None
    note: str | None = None


class ReviewQueue:
    """In-memory stand-in for a human approval system."""

    def __init__(self) -> None:
        self._items: dict[int, ReviewItem] = {}
        self._ids = itertools.count(1)

    def submit(self, request_id: str, masked_text: str, categories: list[str]) -> ReviewItem:
        item = ReviewItem(next(self._ids), request_id, masked_text, list(categories))
        self._items[item.review_id] = item
        return item

    def pending(self) -> list[ReviewItem]:
        return [i for i in self._items.values() if i.status is ReviewStatus.PENDING_REVIEW]

    def get(self, review_id: int) -> ReviewItem:
        return self._items[review_id]

    def _resolve(self, review_id: int, status: ReviewStatus, reviewer: str, note: str | None) -> ReviewItem:
        item = self._items[review_id]
        if item.status is not ReviewStatus.PENDING_REVIEW:
            raise ValueError(f"Review {review_id} is already {item.status.value}")
        item.status, item.reviewer, item.note = status, reviewer, note
        return item

    def approve(self, review_id: int, reviewer: str, note: str | None = None) -> ReviewItem:
        return self._resolve(review_id, ReviewStatus.APPROVED, reviewer, note)

    def reject(self, review_id: int, reviewer: str, note: str | None = None) -> ReviewItem:
        return self._resolve(review_id, ReviewStatus.REJECTED, reviewer, note)

    def __len__(self) -> int:
        return len(self._items)
