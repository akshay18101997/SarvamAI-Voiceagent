"""Check that a customer who agreed to nothing can't be found in what was said."""

import pytest

from backend.records import BANK
from backend.rules.customer_names import hide_customer
from backend.tests.line import APPLICATION, ASHA, CALLBACK, Line

DETAILS = {
    "name": "Asha Menon",
    "mobile": "+91 98000 00101",
    "email": "asha.menon@example.com",
}
WHO = {name: APPLICATION[name] for name in ("full_name", "mobile", "email")}


def hidden(text: str, **details: str) -> str:
    """Return one thing the customer said, with their details hidden."""
    return hide_customer([("caller", text)], **details)[0]


@pytest.mark.parametrize(
    ("said", "saved"),
    [
        ("It's 98000 00101.", "It's [hidden]."),
        ("It's +91 98000-00101, thanks", "It's [hidden], thanks"),
        ("It's 98000, 00101.", "It's [hidden]."),
        ("nine eight zero zero zero, double zero one", "[hidden]"),
        ("It's asha.menon@example.com.", "It's [hidden]."),
        ("asha dot menon at example dot com", "[hidden]"),
        ("asha.menon at example dot com", "[hidden]"),
        ("a, s, h, a, dot, m, e, n, o, n", "[hidden]"),
        ("A-S-H-A", "[hidden]"),
        ("At, example, dot, com.", "At, [hidden]."),
        ("a. s. h. a. dot. m. e. n. o. n", "[hidden]"),
        (
            "My name is Asha Menon, and I'm 34.",
            "My name is [hidden] [hidden], and I'm 34.",
        ),
        ("I'm Asha Menon from Kochi.", "I'm [hidden] [hidden] from Kochi."),
        ("Just call me Asha.", "Just call me [hidden]."),
    ],
)
def test_details_are_found_even_if_lakshmi_never_took_them_down(said, saved):
    assert hidden(said) == saved


@pytest.mark.parametrize(
    ("said", "saved"),
    [
        ("Thank you, Asha.", "Thank you, [hidden]."),
        ("Is it Menon's card?", "Is it [hidden]'s card?"),
        ("The first half is 98000.", "The first half is [hidden]."),
        ("So asha.menon, and then?", "So [hidden], and then?"),
        ("it's asha menon here", "it's [hidden] here"),
    ],
)
def test_the_details_lakshmi_took_down_are_hidden_wherever_they_come_up(said, saved):
    assert hidden(said, **DETAILS) == saved


@pytest.mark.parametrize(
    ("answer", "saved"),
    [
        ("Asha Menon.", "[hidden] [hidden]."),
        ("Asha", "[hidden]"),
        ("Sure, it's Asha Menon.", "Sure, it's [hidden] [hidden]."),
        ("No, thanks.", "No, thanks."),
        ("Why do you need it?", "Why do you need it?"),
    ],
)
def test_a_name_is_found_in_the_answer_to_lakshmis_question(answer, saved):
    asked = ("lakshmi", "What's your full name?")
    said = hide_customer([asked, ("caller", answer), ("lakshmi", "Thank you, Asha.")])
    assert said[1] == saved
    assert ("Asha" in said[2]) == ("Asha" not in answer)


@pytest.mark.parametrize(
    "text",
    [
        "I earn 90000 rupees a month, and I spend 98,000 a year.",
        "I spend 12,500 at supermarkets, 15,000 on fees and 5,000 on the rest.",
        "One or two trips a year, and I'm 34.",
        "I'm Indian, and I look at the bill on the 5th.",
        "Please call me Tuesday at 11.",
        "Abroad, there's a 3.5 percent fee on what you spend.",
        f"Our address is {BANK.company.email}, so write to us there.",
        *BANK.scripts.key_facts.values(),
        *(text for text in BANK.scripts.model_dump().values() if isinstance(text, str)),
        *(faq.answer for faq in BANK.faqs),
    ],
)
def test_everything_else_is_kept(text):
    assert hidden(text, **DETAILS) == text
    assert hide_customer([("lakshmi", text)], **DETAILS) == [text]


def test_a_name_that_is_also_a_word_leaves_the_word_alone():
    said = "You will pay nothing, Will, and the bill may come in May."
    kept = "You will pay nothing, [hidden], and the bill may come in [hidden]."
    assert hidden(said, name="Will May") == kept


def talk(line: Line) -> None:
    """Give Asha's details, as on a real call."""
    line.said("What's your full name?", speaker="lakshmi")
    line.said("Asha Menon, on 98000 00101.")
    line.said("a, s, h, a, dot, m, e, n, o, n, at example dot com")
    line.lakshmi("details", **WHO)
    line.said("I spend 25,000 rupees a month.")


@pytest.mark.parametrize("outcome", [None, "not_interested", "question_answered"])
def test_who_someone_is_is_hidden_when_they_agreed_to_nothing(outcome):
    line = Line()
    line.lakshmi("eligibility", **ASHA)
    talk(line)
    line.lakshmi("end", outcome=outcome)
    said = str(line.record()["turns"])
    for private in ("Asha", "Menon", "asha", "menon", "98000", "00101", "a, s, h"):
        assert private not in said
    assert "I spend 25,000 rupees a month." in said


def test_a_refusal_doesnt_undo_hiding_who_someone_is(monkeypatch):
    monkeypatch.setenv("INDIA_BHARAT_NOW", "2027-01-11T10:00:00+05:30")
    line = Line()
    line.show({**CALLBACK, "full_name": "Zubeida Khan"})
    line.said("Thank you, Zubeida.", speaker="lakshmi")
    monkeypatch.setenv("INDIA_BHARAT_NOW", "2027-01-11T11:00:00+05:30")
    assert line.client.get("/api/calls/no-such-call").status_code == 404
    assert "Zubeida" not in str(line.record()["turns"])


def test_who_someone_is_is_hidden_when_a_call_crashes(monkeypatch):
    monkeypatch.setenv("INDIA_BHARAT_NOW", "2027-01-11T10:00:00+05:30")
    line = Line()
    talk(line)
    monkeypatch.setenv("INDIA_BHARAT_NOW", "2027-01-11T11:00:00+05:30")
    record = line.record()
    assert record["status"] == "ended"
    assert "98000" not in str(record["turns"])


@pytest.mark.parametrize("action", ["application", "callback"])
def test_nothing_is_hidden_once_they_agreed_to_something(action):
    line = Line()
    line.ready_for("IB-VOYAGER")
    talk(line)
    asha = {key: APPLICATION[key] for key in ("full_name", "mobile")}
    asked = {"application": APPLICATION, "callback": {**CALLBACK, **asha}}
    assert line.save(action, **asked[action]).status_code == 200
    line.lakshmi("end", outcome=action)
    assert "Asha Menon, on 98000 00101." in line.transcript()
