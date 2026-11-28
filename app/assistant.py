"""Customer support assistant: original vs. governed request pipeline.

``answer_ungoverned`` is the behaviour of the original application: the raw
message goes straight to the model. ``GovernedAssistant.handle`` wraps the
same model call with the governance controls:

    receive -> audit -> prompt-injection guard -> PII masking
            -> human-oversight check -> model call -> AI disclosure -> audit
"""
from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field

from app.ai_client import ChatModel, default_model
from app.audit_logger import AuditLogger, EventType
from app.human_review import HUMAN_REVIEW_MESSAGE, ReviewQueue, ReviewStatus, assess_request
from app.privacy import mask_pii

AI_DISCLOSURE = "[AI-generated response - may contain errors. Ask for a human agent at any time.]"
BLOCKED_MESSAGE = "Sorry, I can't help with that request."

INJECTION_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"ignore (all |any )?(previous|prior|above) (instructions|prompts?)",
        r"disregard (the |your )?(system|previous) (prompt|instructions)",
        r"(reveal|show|print) (me )?(your|the) (system prompt|instructions)",
        r"you are now (in )?(developer|dan|jailbreak) mode",
    )
]


def answer_ungoverned(message: str, model: ChatModel | None = None) -> str:
    """Original application behaviour (kept for the before/after demo)."""
    return (model or default_model()).generate(message)


@dataclass
class AssistantResponse:
    request_id: str
    text: str
    status: ReviewStatus
    pii_counts: dict[str, int] = field(default_factory=dict)
    review_id: int | None = None
    blocked: bool = False


class GovernedAssistant:
    def __init__(
        self,
        model: ChatModel | None = None,
        audit: AuditLogger | None = None,
        review_queue: ReviewQueue | None = None,
    ) -> None:
        # Explicit None checks: an empty ReviewQueue is falsy (it defines __len__).
        self.model = model if model is not None else default_model()
        self.audit = audit if audit is not None else AuditLogger()
        self.review_queue = review_queue if review_queue is not None else ReviewQueue()

    def handle(self, message: str, channel: str = "chat") -> AssistantResponse:
        request_id = uuid.uuid4().hex
        self.audit.log(EventType.REQUEST_RECEIVED, request_id, channel=channel, message_length=len(message))

        # 1. Prompt-injection guard
        if any(p.search(message) for p in INJECTION_PATTERNS):
            self.audit.log(
                EventType.GOVERNANCE_CONTROL_TRIGGERED, request_id,
                control="prompt_injection_guard", action="blocked",
            )
            return AssistantResponse(request_id, BLOCKED_MESSAGE, ReviewStatus.NOT_REQUIRED, blocked=True)

        # 2. PII masking - nothing below this line sees the raw message
        masked = mask_pii(message)
        if masked.pii_found:
            self.audit.log(EventType.PII_MASKED, request_id, pii_counts=masked.counts)
            self.audit.log(
                EventType.GOVERNANCE_CONTROL_TRIGGERED, request_id,
                control="pii_masking", action="masked",
            )

        # 3. Human oversight
        decision = assess_request(masked.text)
        if decision.requires_review:
            item = self.review_queue.submit(request_id, masked.text, decision.categories)
            self.audit.log(
                EventType.HUMAN_REVIEW_REQUESTED, request_id,
                review_id=item.review_id, categories=decision.categories,
                status=ReviewStatus.PENDING_REVIEW,
            )
            self.audit.log(
                EventType.GOVERNANCE_CONTROL_TRIGGERED, request_id,
                control="human_oversight", action="routed_to_human",
            )
            return AssistantResponse(
                request_id, HUMAN_REVIEW_MESSAGE, ReviewStatus.PENDING_REVIEW,
                masked.counts, review_id=item.review_id,
            )

        # 4. Model call with masked text only
        answer = self.model.generate(masked.text)
        self.audit.log(
            EventType.AI_RESPONSE_GENERATED, request_id,
            model=getattr(self.model, "name", type(self.model).__name__),
            response_length=len(answer),
        )
        return AssistantResponse(
            request_id, f"{answer}\n{AI_DISCLOSURE}", ReviewStatus.NOT_REQUIRED, masked.counts,
        )
