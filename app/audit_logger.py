"""Audit logging of AI-related events.

Events are appended as JSON Lines (one JSON object per line) to
``logs/audit.log`` by default. Each record has a UTC timestamp, an event type,
the request id and a small ``details`` object.

Before anything is written, ``details`` is sanitised:
  * keys that look like secrets (password, api_key, token, secret, ...) are
    replaced with ``[REDACTED]``;
  * string values are passed through PII masking and an API-key pattern
    filter, so e-mails, phone numbers and keys never reach the log.
Raw user messages should not be logged at all; log lengths, counts and
categories instead.
"""
from __future__ import annotations

import json
import os
import re
import threading
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

from app.privacy import mask_pii

DEFAULT_LOG_PATH = Path(os.environ.get("AUDIT_LOG_PATH", "logs/audit.log"))
REDACTED = "[REDACTED]"

SENSITIVE_KEY_RE = re.compile(
    r"pass(word|wd)?|secret|token|api[_-]?key|authorization|auth|credential|private[_-]?key",
    re.IGNORECASE,
)
SECRET_VALUE_RE = re.compile(
    r"\b(sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|"
    r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+|Bearer\s+\S+)"
)


class EventType(str, Enum):
    REQUEST_RECEIVED = "REQUEST_RECEIVED"
    PII_MASKED = "PII_MASKED"
    HUMAN_REVIEW_REQUESTED = "HUMAN_REVIEW_REQUESTED"
    AI_RESPONSE_GENERATED = "AI_RESPONSE_GENERATED"
    GOVERNANCE_CONTROL_TRIGGERED = "GOVERNANCE_CONTROL_TRIGGERED"


def sanitize(value: Any, key: str | None = None) -> Any:
    """Recursively strip secrets and PII from a value before logging."""
    if key is not None and SENSITIVE_KEY_RE.search(key):
        return REDACTED
    if isinstance(value, Enum):
        value = value.value
    if isinstance(value, dict):
        return {str(k): sanitize(v, str(k)) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [sanitize(v) for v in value]
    if isinstance(value, str):
        return mask_pii(SECRET_VALUE_RE.sub(REDACTED, value)).text
    return value


class AuditLogger:
    def __init__(self, path: str | os.PathLike | None = None) -> None:
        self.path = Path(path) if path else DEFAULT_LOG_PATH
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def log(self, event_type: EventType | str, request_id: str | None = None, **details: Any) -> dict:
        event_value = event_type.value if isinstance(event_type, EventType) else str(event_type)
        if event_value not in EventType._value2member_map_:
            raise ValueError(f"Unknown audit event type: {event_value}")
        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event_type": event_value,
            "request_id": request_id,
            "details": sanitize(details),
        }
        line = json.dumps(record, ensure_ascii=False)
        with self._lock, self.path.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
        return record

    def read_events(self) -> list[dict]:
        if not self.path.exists():
            return []
        with self.path.open(encoding="utf-8") as fh:
            return [json.loads(line) for line in fh if line.strip()]
