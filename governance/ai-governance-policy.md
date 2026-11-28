# AI Governance Policy — Customer Support Assistant

| | |
|---|---|
| **Version** | 1.0 |
| **Owner** | Head of Customer Operations |
| **Applies to** | `app/` (customer support assistant) and its CI pipeline |
| **Reference frameworks** | NIST AI RMF 1.0 (Govern, Map, Measure, Manage), ISO/IEC 42001 |

## 1. Purpose and Scope

The application is an AI-powered customer support assistant for an online store. It answers routine questions about orders, delivery, returns, account access and opening hours, using a large language model (an OpenAI model when `OPENAI_API_KEY` is configured, otherwise an offline mock model).

**Intended use:** first-line, informational answers to customers.

**Out of scope (not permitted for the AI):** making or implying decisions about credit, loans, refunds above the self-service limit, account suspension or closure, legal matters, medical advice, or employment matters. These are always handled by a human (see §3).

This policy covers the governance controls implemented in the code, the risk register (`governance/risk-register.csv`) and the automated checks in `.github/workflows/governance-checks.yml`.

## 2. Data Protection

- **Data minimisation before the model call.** Every message passes through `app/privacy.py::mask_pii` before it reaches the model. E-mail addresses become `[EMAIL]`, phone numbers become `[PHONE]`, and payment card numbers (Luhn-validated) become `[CARD]`. The model provider never receives these values.
- **Masked data downstream.** The human review queue stores only the masked text.
- **No raw messages in logs.** The audit log stores message length, PII counts and categories, not message text.
- **Secrets.** API keys are read only from environment variables or GitHub Actions secrets and are never committed. The audit logger redacts any field whose name looks like a secret (`password`, `token`, `api_key`, `secret`, `authorization`, ...) and any value that looks like a key (`sk-...`, `ghp_...`, JWTs, `Bearer ...`).
- **Testing.** `tests/test_privacy.py` checks that masking works and that the model receives only masked text.

## 3. Human Oversight

`app/human_review.py::assess_request` checks every (masked) request against defined trigger categories:

| Category | Examples |
|---|---|
| `financial_decision` | loans, credit limits/approval, mortgages, write-offs, refunds or compensation with amounts ≥ 1000 |
| `account_action` | close / delete / suspend / block an account |
| `legal` | lawsuit, lawyer, legal action, court, GDPR complaint |
| `medical` | diagnosis, prescription, medication, dosage |
| `employment` | hire / fire / dismiss / promote an employee |

When a trigger matches:

1. The model is **not** called and no automated decision is produced.
2. The request is added to the review queue with status `PENDING_REVIEW`.
3. The user receives: *"This request requires human review. A member of our support team will look at it and get back to you. No automated decision has been made."*
4. `HUMAN_REVIEW_REQUESTED` and `GOVERNANCE_CONTROL_TRIGGERED` events are logged.
5. A human reviewer sets the item to `APPROVED` or `REJECTED`; a resolved item cannot be changed again.

Customers can ask for a human agent at any time. The trigger list is reviewed quarterly by the policy owner.

## 4. Transparency

- Every AI-generated answer ends with: *"[AI-generated response - may contain errors. Ask for a human agent at any time.]"*
- When a request is routed to a person, the user is told so explicitly and that no automated decision was made.
- When a request is blocked by a governance control, the user receives a neutral refusal.
- This policy and the risk register are kept in the repository and are available to auditors.

## 5. Audit Logging

`app/audit_logger.py` appends one JSON object per line to `logs/audit.log` (path configurable with `AUDIT_LOG_PATH`). Each record contains `timestamp` (UTC, ISO-8601), `event_type`, `request_id` and sanitised `details`.

| Event type | When it is recorded | Details stored |
|---|---|---|
| `REQUEST_RECEIVED` | a user message arrives | channel, message length |
| `PII_MASKED` | PII was detected and masked | counts per PII type |
| `HUMAN_REVIEW_REQUESTED` | request routed to a human | review id, categories, status |
| `AI_RESPONSE_GENERATED` | the model produced an answer | model name, response length |
| `GOVERNANCE_CONTROL_TRIGGERED` | any control acted (PII masking, human oversight, prompt-injection guard) | control name, action |

Not stored: passwords, API keys, tokens, raw messages, unmasked personal data. Logs are excluded from Git, kept for 90 days, and readable only by the governance and security team.

## 6. Incident Reporting

An AI governance incident includes: PII found in a model prompt or log, an AI answer that made a decision reserved for humans, a successful prompt injection, a leaked secret, or a failed governance check on the main branch.

1. **Report** immediately to the Information Security Officer (security channel / `security@<company>`) and open a GitHub issue labelled `ai-governance-incident` (no personal data in the issue).
2. **Contain** — disable the affected feature or set the assistant to human-only mode; rotate any exposed keys.
3. **Investigate** using the audit log (`request_id` links all events of one request).
4. **Notify** — the Data Protection Officer decides within 72 hours whether regulators or customers must be notified (GDPR Art. 33/34).
5. **Learn** — add a regression test, update the risk register and, if needed, this policy.

## 7. Automated Verification

The GitHub Actions workflow `governance-checks.yml` runs on every push and pull request. It fails if `governance/risk-register.csv` or `governance/ai-governance-policy.md` is missing, or if any PII-protection, human-oversight or audit-logging test fails. Merging to `main` requires this check to pass.
