# AI Governance Project — Customer Support Assistant (Lab 7)

![AI Governance Checks](../../actions/workflows/governance-checks.yml/badge.svg)

An AI customer support assistant with governance controls added: PII masking, human oversight, audit logging, a risk register, a governance policy, and CI checks in GitHub Actions.

## Structure

```
app/
  assistant.py       original (answer_ungoverned) vs governed pipeline (GovernedAssistant)
  ai_client.py       model backends: offline mock (default) or OpenAI (if OPENAI_API_KEY set)
  privacy.py         PII detection & masking (email, phone, card)
  human_review.py    human-oversight triggers, PENDING_REVIEW status, simulated review queue
  audit_logger.py    JSON-lines audit log with secret/PII sanitisation
  main.py            CLI: interactive, --original, --demo
governance/
  risk-register.csv
  ai-governance-policy.md
tests/
  test_privacy.py  test_human_review.py  test_audit_logging.py
.github/workflows/governance-checks.yml
```

## Request pipeline

```
user message
  -> REQUEST_RECEIVED logged
  -> prompt-injection guard ........ blocked? -> GOVERNANCE_CONTROL_TRIGGERED, refuse
  -> mask_pii (email/phone/card) ... found?   -> PII_MASKED + GOVERNANCE_CONTROL_TRIGGERED
  -> assess_request ................ needs human? -> PENDING_REVIEW, HUMAN_REVIEW_REQUESTED,
                                                    "This request requires human review."
  -> model.generate(masked text)    -> AI_RESPONSE_GENERATED, answer + AI disclosure
```

## Run

```bash
pip install -r requirements-dev.txt
python -m pytest -v                 # all governance tests
python -m app.main --demo           # before/after demonstration
python -m app.main --original       # chat with the original (ungoverned) assistant
python -m app.main                  # chat with the governed assistant
cat logs/audit.log                  # audit trail
```

To use a real model instead of the mock: `pip install -r requirements.txt` and set `OPENAI_API_KEY` (never commit it; in CI use repository secrets).

## Demonstration checklist

| Requirement | How to show it |
|---|---|
| Original vs modified app | `python -m app.main --demo` prints both replies per message |
| PII masking | demo message 2: `model received: '... [EMAIL] or [PHONE] ...'` |
| Human review | demo message 3: status `PENDING_REVIEW`, "This request requires human review." |
| Audit log | `logs/audit.log` (last events are printed by the demo) |
| CI runs automatically | push any commit → Actions tab → *AI Governance Checks* |
| CI fails when a test fails | see below |

### Show the pipeline failing

```bash
git checkout -b demo/failing-check
# break the control, e.g. in app/privacy.py change EMAIL_TOKEN = "[EMAIL]" to "[MAIL]"
git commit -am "demo: break PII masking" && git push -u origin demo/failing-check
```

Open a pull request: *Check 3: PII protection tests* goes red and the workflow fails. Deleting `governance/risk-register.csv` also fails the workflow at *Check 1*. Close the PR afterwards.

## Using this with a forked application

The lab asks you to fork an existing AI app. The governance modules are standalone, so you can copy `app/privacy.py`, `app/human_review.py`, `app/audit_logger.py`, `tests/`, `governance/` and `.github/` into your fork. Then wrap the fork's model call the same way `GovernedAssistant.handle` does: mask first, check for human review, then call the model with the masked text.
