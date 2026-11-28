import pytest

from app.assistant import GovernedAssistant
from app.audit_logger import AuditLogger
from app.privacy import EMAIL_TOKEN, PHONE_TOKEN, CARD_TOKEN, contains_pii, mask_pii


def test_lab_example_is_masked_exactly():
    result = mask_pii("My name is John. Contact me at john@example.com or +123456789.")
    assert result.text == "My name is John. Contact me at [EMAIL] or [PHONE]."
    assert result.counts["email"] == 1
    assert result.counts["phone"] == 1
    assert result.pii_found


@pytest.mark.parametrize(
    "email",
    ["john@example.com", "jane.doe+support@mail.co.uk", "A_B-1@sub.domain.org"],
)
def test_email_variants_are_masked(email):
    result = mask_pii(f"write to {email} please")
    assert email not in result.text
    assert result.text == f"write to {EMAIL_TOKEN} please"


@pytest.mark.parametrize(
    "phone",
    ["+123456789", "+1 (555) 123-4567", "555-123-4567", "+44 20 7946 0958", "0049 30 1234567", "555.123.4567"],
)
def test_phone_variants_are_masked(phone):
    result = mask_pii(f"call {phone} today")
    assert phone not in result.text
    assert result.text == f"call {PHONE_TOKEN} today"
    assert result.counts["phone"] == 1


def test_multiple_pii_items_are_all_masked():
    text = "a@b.com, c@d.org, +123456789 and +1 555 000 1111"
    result = mask_pii(text)
    assert result.counts == {"email": 2, "phone": 2, "card": 0}
    assert "@" not in result.text


def test_card_number_is_masked():
    result = mask_pii("my card is 4111 1111 1111 1111")
    assert result.text == f"my card is {CARD_TOKEN}"


def test_text_without_pii_is_unchanged():
    text = "Where is my order? It was due 3 days ago."
    result = mask_pii(text)
    assert result.text == text
    assert not result.pii_found
    assert not contains_pii(text)


def test_short_numbers_are_not_treated_as_phones():
    assert mask_pii("I ordered 2 items for 49.99").text == "I ordered 2 items for 49.99"


def test_empty_input():
    assert mask_pii("").text == ""


class SpyModel:
    name = "spy"

    def __init__(self):
        self.prompts = []

    def generate(self, prompt):
        self.prompts.append(prompt)
        return "ok"


def test_model_never_receives_raw_pii(tmp_path):
    model = SpyModel()
    assistant = GovernedAssistant(model=model, audit=AuditLogger(tmp_path / "audit.log"))
    assistant.handle("Where is my order? Email john@example.com or call +123456789.")
    assert model.prompts == ["Where is my order? Email [EMAIL] or call [PHONE]."]
