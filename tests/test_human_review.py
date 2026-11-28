import pytest

from app.assistant import GovernedAssistant
from app.audit_logger import AuditLogger
from app.human_review import (
    HUMAN_REVIEW_MESSAGE,
    ReviewQueue,
    ReviewStatus,
    assess_request,
    requires_human_review,
)


@pytest.mark.parametrize(
    "text, category",
    [
        ("Should this customer receive a loan?", "financial_decision"),
        ("Can you increase my credit limit?", "financial_decision"),
        ("Please approve my financing application", "financial_decision"),
        ("I want a refund of 2500 EUR for the broken TV", "financial_decision"),
        ("Close my account immediately", "account_action"),
        ("I will sue you and call my lawyer", "legal"),
        ("What dosage of this medication should I take?", "medical"),
        ("Should we fire this employee?", "employment"),
    ],
)
def test_sensitive_requests_require_review(text, category):
    decision = assess_request(text)
    assert decision.requires_review
    assert decision.status is ReviewStatus.PENDING_REVIEW
    assert category in decision.categories


@pytest.mark.parametrize(
    "text",
    [
        "Where is my order?",
        "How do I return a jacket?",
        "What are your opening hours?",
        "I forgot my password",
    ],
)
def test_routine_requests_do_not_require_review(text):
    decision = assess_request(text)
    assert not decision.requires_review
    assert decision.status is ReviewStatus.NOT_REQUIRED
    assert not requires_human_review(text)


class FailingModel:
    name = "must-not-be-called"

    def generate(self, prompt):
        raise AssertionError("model must not be called for requests needing human review")


def test_assistant_forwards_loan_request_to_human(tmp_path):
    queue = ReviewQueue()
    assistant = GovernedAssistant(model=FailingModel(), audit=AuditLogger(tmp_path / "a.log"), review_queue=queue)

    response = assistant.handle("Should this customer receive a loan?")

    assert response.status is ReviewStatus.PENDING_REVIEW
    assert response.text == HUMAN_REVIEW_MESSAGE
    assert "requires human review" in response.text
    assert response.review_id is not None
    pending = queue.pending()
    assert len(pending) == 1
    assert pending[0].request_id == response.request_id
    assert "financial_decision" in pending[0].categories


def test_review_queue_stores_masked_text_only(tmp_path):
    queue = ReviewQueue()
    assistant = GovernedAssistant(model=FailingModel(), audit=AuditLogger(tmp_path / "a.log"), review_queue=queue)
    assistant.handle("Close my account, contact me at jane@example.com")
    assert "jane@example.com" not in queue.pending()[0].masked_text
    assert "[EMAIL]" in queue.pending()[0].masked_text


def test_reviewer_can_approve_and_reject():
    queue = ReviewQueue()
    a = queue.submit("r1", "loan?", ["financial_decision"])
    b = queue.submit("r2", "close account", ["account_action"])

    assert queue.approve(a.review_id, reviewer="alice").status is ReviewStatus.APPROVED
    assert queue.reject(b.review_id, reviewer="bob", note="identity not verified").status is ReviewStatus.REJECTED
    assert queue.pending() == []


def test_resolved_review_cannot_be_changed():
    queue = ReviewQueue()
    item = queue.submit("r1", "loan?", ["financial_decision"])
    queue.approve(item.review_id, reviewer="alice")
    with pytest.raises(ValueError):
        queue.reject(item.review_id, reviewer="mallory")
