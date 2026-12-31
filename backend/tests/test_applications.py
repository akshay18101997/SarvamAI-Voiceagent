"""Check when an application can be saved."""

from concurrent.futures import ThreadPoolExecutor

import pytest

from backend.tests.line import APPLICATION, ASHA, NOW, Line, database, everything, rows


def no_check(line: Line) -> None:
    line.lakshmi("key-facts", card_id="IB-VOYAGER")


def not_likely(line: Line) -> None:
    line.lakshmi("eligibility", **{**ASHA, "monthly_income": 40000})
    line.lakshmi("key-facts", card_id="IB-VOYAGER")


def no_card_is_likely(line: Line) -> None:
    line.lakshmi("eligibility", **{**ASHA, "age": 20})
    line.lakshmi("key-facts", card_id="IB-VOYAGER")


def a_later_check_is_not_likely(line: Line) -> None:
    line.ready_for("IB-VOYAGER")
    line.lakshmi("eligibility", **{**ASHA, "months_in_work": 2})


def no_key_facts(line: Line) -> None:
    line.lakshmi("eligibility", **ASHA)


def key_facts_for_another_card(line: Line) -> None:
    line.ready_for("IB-FAMILY")


@pytest.mark.parametrize(
    ("before", "consent", "missing", "next_step"),
    [
        (no_check, True, "haven't checked which cards", "Can I ask about your age"),
        (
            not_likely,
            True,
            "needs a higher monthly income",
            "You could look at Everyday, Family or Steady instead.",
        ),
        (no_card_is_likely, True, "aged 21 to 65", "I can book a callback"),
        (a_later_check_is_not_likely, True, "3 months", "I can book a callback"),
        (no_key_facts, True, "all the key facts for the India", "I need to read them"),
        (key_facts_for_another_card, True, "Voyager card yet", "I need to read them"),
        (everything, False, "need a clear yes", "Do you want to apply for this card"),
    ],
)
def test_an_application_is_refused_until_everything_is_in_place(
    before, consent, missing, next_step
):
    line = Line()
    before(line)
    response = line.save("application", **{**APPLICATION, "consent": consent})
    assert response.status_code == 409
    assert missing in response.json()["detail"]
    assert next_step in response.json()["detail"]
    assert line.record()["application"] is None
    assert rows("applications") == 0


def test_an_application_is_saved_once_everything_is_in_place():
    line = Line()
    not_likely(line)
    everything(line)
    response = line.save("application", **APPLICATION)
    assert response.status_code == 200
    assert response.json() == {
        "reference": "APP-0001",
        "card_id": "IB-VOYAGER",
        "full_name": "Asha Menon",
        "mobile": "+91 98000 00101",
        "email": "asha.menon@example.com",
        "consent_words": "yes, please go ahead",
        "consented_at": NOW,
    }
    assert line.page()["application"] == line.record()["application"] == response.json()


def test_a_call_starts_only_one_application():
    line, other = Line(), Line()
    line.ready_for("IB-VOYAGER")
    line.save("application", **APPLICATION)
    line.lakshmi("key-facts", card_id="IB-FAMILY")
    again = line.save("application", **{**APPLICATION, "card_id": "IB-FAMILY"})
    assert again.status_code == 409
    assert "already have an application from this call, APP-0001" in again.text
    other.ready_for("IB-VOYAGER")
    second = other.save("application", **APPLICATION)
    assert second.json()["reference"] == "APP-0002"


def test_two_applications_at_the_same_moment_save_one():
    line = Line()
    line.ready_for("IB-VOYAGER")
    line.agree_to(APPLICATION)
    with ThreadPoolExecutor(8) as pool:
        tries = [
            pool.submit(line.lakshmi, "application", **APPLICATION) for _ in range(8)
        ]
    codes = sorted(each.result().status_code for each in tries)
    assert codes == [200] + [409] * 7


def test_an_application_is_never_called_approved():
    line = Line()
    line.ready_for("IB-VOYAGER")
    response = line.save("application", **APPLICATION)
    line.lakshmi("end", outcome="application")
    for text in [response.text, str(line.page()), str(line.record())]:
        assert "approv" not in text.lower()
    assert b"approv" not in database().lower()


def test_missing_details_are_named_without_repeating_what_was_said():
    line = Line()
    body = {**ASHA, "age": -1, "employment": "Asha runs a shop"}
    del body["monthly_income"]
    response = line.lakshmi("eligibility", **body)
    assert response.status_code == 422
    assert response.json() == {
        "detail": "I still need these details: age, employment, monthly income.",
        "fields": ["age", "employment", "monthly_income"],
    }


def test_nothing_is_likely_or_saved_until_every_question_is_answered():
    line = Line()
    body = {**ASHA, "monthly_income": None, "monthly_debt_payments": None}
    response = line.lakshmi("eligibility", **body)
    assert response.status_code == 422
    assert response.json() == {
        "detail": "I still need these answers: monthly income, monthly debt payments."
    }
    assert line.record()["eligibility_checks"] == []


def test_an_answer_that_rules_out_every_card_is_enough():
    line = Line()
    so_far = {**dict.fromkeys(ASHA), "age": 27, "has_pan_and_aadhaar": False}
    checks = line.lakshmi("eligibility", **so_far).json()
    assert {check["failed_rule"] for check in checks} == {"documents"}
    line.lakshmi("end", outcome="no_outcome")
    record = line.record()
    assert record["outcome"] == "not_eligible"
    assert record["eligibility_checks"][0]["customer"]["monthly_income"] is None


def test_an_unknown_card_is_refused_with_the_ones_we_have():
    response = Line().lakshmi("card", card_id="IB-GOLD")
    assert response.status_code == 422
    assert "Our cards are IB-EVERYDAY, IB-FAMILY" in response.json()["detail"]
