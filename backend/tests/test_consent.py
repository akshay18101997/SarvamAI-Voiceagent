"""Check that nothing is saved without a clear yes to the right details."""

import pytest

from backend.rules.consent import were_said
from backend.tests.line import APPLICATION, CALLBACK, Line, database, rows


@pytest.mark.parametrize("action", ["application", "callback"])
@pytest.mark.parametrize(
    "words", ["", "  ", "...", "Yes, I want this card", "ahead go"]
)
def test_consent_needs_words_the_customer_really_said(action, words):
    line = Line()
    line.ready_for("IB-VOYAGER")
    line.said("Do you want to apply? Yes, I want this card.", speaker="lakshmi")
    details = APPLICATION if action == "application" else CALLBACK
    response = line.lakshmi(action, **{**details, "consent_words": words})
    assert response.status_code == 409
    assert "I need a clear yes" in response.json()["detail"]
    assert line.record()[action] is None


@pytest.mark.parametrize("words", ["YES please, go ahead!", "go ahead. Yes I'm sure"])
def test_consent_is_found_whatever_the_punctuation(words):
    line = Line()
    line.agree_to(CALLBACK)
    line.said("Yes, I'm sure.")
    response = line.lakshmi("callback", **{**CALLBACK, "consent_words": words})
    assert response.json()["consent_words"] == words


@pytest.mark.parametrize(
    ("action", "change"),
    [
        ("application", {"full_name": "Asha Nair"}),
        ("application", {"mobile": "98000 00109"}),
        ("application", {"email": "asha@example.com"}),
        ("callback", {"full_name": "Rohan Rao"}),
        ("callback", {"mobile": "98000 00109"}),
    ],
)
def test_details_are_saved_only_once_they_have_been_read_back(action, change):
    line = Line()
    line.ready_for("IB-VOYAGER")
    details = APPLICATION if action == "application" else CALLBACK
    asked = {**details, **change}
    [corrected] = change.values()
    line.said(f"Sorry, it's {corrected}.")
    line.show(asked)
    line.read_back(details)
    line.said("Yes, please go ahead.")
    refused = line.lakshmi(action, **asked)
    assert refused.status_code == 409
    assert "I need to check your details with you first" in refused.json()["detail"]
    assert f"{corrected}" in refused.json()["detail"]
    assert rows(f"{action}s") == 0
    line.said(f"I have {corrected.upper()}. Is that right?", speaker="lakshmi")
    assert line.lakshmi(action, **asked).status_code == 200


@pytest.mark.parametrize(
    ("said", "saved"),
    [
        ("Plus nine one, nine eight zero zero zero, zero zero one zero nine.", True),
        ("Nine eight triple zero, double zero one zero nine. Is that right?", True),
        ("Nine eight triple oh, double oh one oh nine.", True),
        ("It's nine eight, 000, 0010 nine.", True),
        ("Your mobile is plus 91 98000 00109, and it's Rohan Das.", True),
        ("Plus 919800000109. Is that right?", True),
        ("It's +91 98000-00109.", True),
        ("Nine eight double zero, double zero one zero nine.", False),
        ("Nine eight triple zero, double zero one zero eight.", False),
    ],
)
def test_a_mobile_can_be_read_back_in_words(said, saved):
    line = Line()
    asked = {**CALLBACK, "mobile": "98000 00109"}
    line.show(asked)
    line.read_back(CALLBACK)
    line.said(said, speaker="lakshmi")
    line.said("Yes, please go ahead.")
    assert (line.lakshmi("callback", **asked).status_code == 200) == saved


@pytest.mark.parametrize(
    ("said", "saved"),
    [
        ("It's asha dot nair at example dot com.", True),
        ("It's A, S, H, A dot nair at example.com. Is that right?", True),
        ("It's asha nair at example dot com.", False),
        ("It's asha dot nair at example dot org.", False),
    ],
)
def test_an_email_can_be_read_back_in_words(said, saved):
    line = Line()
    line.ready_for("IB-VOYAGER")
    asked = {**APPLICATION, "email": "asha.nair@example.com"}
    line.show(asked)
    line.read_back(APPLICATION)
    line.said(said, speaker="lakshmi")
    line.said("Yes, please go ahead.")
    assert (line.lakshmi("application", **asked).status_code == 200) == saved


def test_a_mobile_read_back_with_a_digit_too_many_does_not_count():
    line = Line()
    asked = {**CALLBACK, "mobile": "98000 00109"}
    line.show(asked)
    line.said("Rohan Das, 98000 000109. Is that right?", speaker="lakshmi")
    line.said("Yes, please go ahead.")
    response = line.lakshmi("callback", **asked)
    assert "98000 00109. Is that right?" in response.json()["detail"]


def test_private_numbers_are_hidden_in_the_words_of_consent():
    line = Line()
    line.agree_to(CALLBACK)
    line.said("Yes, my Aadhaar is 2345 6789 0123.")
    words = "Yes, my Aadhaar is 2345 6789 0123"
    response = line.lakshmi("callback", **{**CALLBACK, "consent_words": words})
    assert response.json()["consent_words"] == "Yes, my Aadhaar is [hidden]"
    assert b"2345 6789" not in database()


@pytest.mark.parametrize("consent", ["yes", "true", 1, None])
def test_only_a_plain_yes_counts_as_consent(consent):
    line = Line()
    response = line.save("callback", **{**CALLBACK, "consent": consent})
    assert response.status_code == 422
    assert "consent" in response.json()["detail"]


@pytest.mark.parametrize(
    ("words", "expected"),
    [("yes", True), ("I'm happy with that", True), ("go", True), ("", False)]
    + [("ye", False), ("Yes, I agree", False), ("?!", False)],
)
def test_only_words_that_were_said_are_found(words, expected):
    turns = ["Yes.", "I'm happy with that, go ahead."]
    assert were_said(words, turns) is expected
