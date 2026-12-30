"""Check what a call can save, with made-up customers."""

import logging
import os
import socket
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.tests.line import APPLICATION, ASHA, CALLBACK, TEAM, Line

NOW = "2027-01-11T10:00:00+05:30"
ROWS = {
    "applications": "SELECT count(*) FROM applications",
    "callbacks": "SELECT count(*) FROM callbacks",
}


def database() -> bytes:
    """Return everything in the database file."""
    return Path(os.environ["INDIA_BHARAT_DB"]).read_bytes()


def rows(table: str) -> int:
    """Return how many rows a table has."""
    with sqlite3.connect(os.environ["INDIA_BHARAT_DB"]) as db:
        return db.execute(ROWS[table]).fetchone()[0]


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


def everything(line: Line) -> None:
    line.ready_for("IB-VOYAGER")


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
    response = line.lakshmi("application", **{**APPLICATION, "consent": consent})
    assert response.status_code == 409
    assert missing in response.json()["detail"]
    assert next_step in response.json()["detail"]
    assert line.record()["application"] is None
    assert rows("applications") == 0


def test_an_application_is_saved_once_everything_is_in_place():
    line = Line()
    not_likely(line)
    everything(line)
    response = line.lakshmi("application", **APPLICATION)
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
    line.lakshmi("application", **APPLICATION)
    line.lakshmi("key-facts", card_id="IB-FAMILY")
    again = line.lakshmi("application", **{**APPLICATION, "card_id": "IB-FAMILY"})
    assert again.status_code == 409
    assert "already have an application from this call, APP-0001" in again.text
    other.ready_for("IB-VOYAGER")
    second = other.lakshmi("application", **APPLICATION)
    assert second.json()["reference"] == "APP-0002"


def test_two_applications_at_the_same_moment_save_one():
    line = Line()
    line.ready_for("IB-VOYAGER")
    with ThreadPoolExecutor(8) as pool:
        tries = [
            pool.submit(line.lakshmi, "application", **APPLICATION) for _ in range(8)
        ]
    codes = sorted(each.result().status_code for each in tries)
    assert codes == [200] + [409] * 7


def test_an_application_is_never_called_approved():
    line = Line()
    line.ready_for("IB-VOYAGER")
    response = line.lakshmi("application", **APPLICATION)
    line.lakshmi("end", outcome="application")
    for text in [response.text, str(line.page()), str(line.record())]:
        assert "approv" not in text.lower()
    assert b"approv" not in database().lower()


@pytest.mark.parametrize(
    ("date", "time", "reason"),
    [
        ("2027-01-11", "10:30", "60 minutes' notice"),
        ("2027-01-12", "09:30", "can't call then"),
        ("2027-01-12", "19:00", "can't call then"),
        ("2027-01-12", "11:15", "every 30 minutes"),
        ("2027-01-16", "11:00", "can't call then"),
        ("2027-01-26", "11:00", "14 days ahead"),
    ],
)
def test_a_callback_at_a_refused_time_gives_the_hours(date, time, reason):
    line = Line()
    response = line.lakshmi("callback", **{**CALLBACK, "date": date, "time": time})
    assert response.status_code == 409
    assert reason in response.json()["detail"]
    assert "Monday to Friday, from 10 AM to 7 PM India time" in response.text
    assert "The last call starts at 6:30 PM" in response.text
    assert line.record()["callback"] is None


def test_a_callback_needs_a_clear_yes():
    line = Line()
    response = line.lakshmi("callback", **{**CALLBACK, "consent": False})
    assert response.status_code == 409
    assert "I need a clear yes" in response.json()["detail"]
    assert rows("callbacks") == 0


def test_a_callback_is_saved_in_india_time():
    line = Line()
    response = line.lakshmi("callback", **CALLBACK)
    assert response.status_code == 200
    assert response.json() == {
        "reference": "CB-0001",
        "full_name": "Rohan Das",
        "mobile": "+91 98000 00102",
        "starts_at": "2027-01-12T11:00:00+05:30",
        "topic": "The Horizon card",
        "consent_words": "yes, please go ahead",
        "consented_at": NOW,
    }
    assert line.page()["callback"] == response.json()


def test_a_customer_can_change_their_callback_on_the_same_call(monkeypatch):
    line, other = Line(), Line()
    first = line.lakshmi("callback", **CALLBACK).json()
    other.lakshmi("callback", **CALLBACK)
    monkeypatch.setenv("INDIA_BHARAT_NOW", "2027-01-11T10:03:00+05:30")
    line.said("Sorry, make it Friday at 6:30. Yes, that's fine.")
    friday = {"date": "2027-01-15", "time": "18:30", "consent_words": "that's fine"}
    changed = line.lakshmi("callback", **{**CALLBACK, **friday})
    assert changed.status_code == 200
    assert changed.json() == {
        **first,
        "starts_at": "2027-01-15T18:30:00+05:30",
        "consent_words": "that's fine",
        "consented_at": "2027-01-11T10:03:00+05:30",
    }
    assert changed.json()["reference"] == "CB-0001"
    assert line.page()["callback"] == line.record()["callback"] == changed.json()
    assert other.page()["callback"]["reference"] == "CB-0002"
    assert other.page()["callback"]["starts_at"] == first["starts_at"]


@pytest.mark.parametrize(
    "change", [{"time": "19:00"}, {"consent": False}, {"consent_words": ""}]
)
def test_a_refused_change_leaves_the_callback_as_it_was(change):
    line = Line()
    first = line.lakshmi("callback", **CALLBACK).json()
    assert line.lakshmi("callback", **{**CALLBACK, **change}).status_code == 409
    assert line.page()["callback"] == first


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
    asked = {**(APPLICATION if action == "application" else CALLBACK), **change}
    [corrected] = change.values()
    line.said(f"Sorry, it's {corrected}.")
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
    line.said(said, speaker="lakshmi")
    line.said("Yes, please go ahead.")
    asked = {**CALLBACK, "mobile": "98000 00109"}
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
    line.said(said, speaker="lakshmi")
    asked = {**APPLICATION, "email": "asha.nair@example.com"}
    assert (line.lakshmi("application", **asked).status_code == 200) == saved


def test_a_mobile_read_back_with_a_digit_too_many_does_not_count():
    line = Line()
    line.said("Rohan Das, 98000 000109. Is that right?", speaker="lakshmi")
    response = line.lakshmi("callback", **{**CALLBACK, "mobile": "98000 00109"})
    assert "98000 00109. Is that right?" in response.json()["detail"]


def test_private_numbers_are_hidden_in_the_words_of_consent():
    line = Line()
    line.said("Yes, my Aadhaar is 2345 6789 0123.")
    words = "Yes, my Aadhaar is 2345 6789 0123"
    response = line.lakshmi("callback", **{**CALLBACK, "consent_words": words})
    assert response.json()["consent_words"] == "Yes, my Aadhaar is [hidden]"
    assert b"2345 6789" not in database()


@pytest.mark.parametrize("consent", ["yes", "true", 1, None])
def test_only_a_plain_yes_counts_as_consent(consent):
    line = Line()
    response = line.lakshmi("callback", **{**CALLBACK, "consent": consent})
    assert response.status_code == 422
    assert "consent" in response.json()["detail"]


@pytest.mark.parametrize(
    "mobile",
    ["98000 00101", "9800000101", "+91 98000 00101", "+919800000101"]
    + ["+91-98000-00101", " 98000-00101 "],
)
def test_every_mobile_is_saved_the_same_way(mobile):
    line = Line()
    line.ready_for("IB-VOYAGER")
    applied = line.lakshmi("application", **{**APPLICATION, "mobile": mobile})
    booked = line.lakshmi("callback", **{**CALLBACK, "mobile": mobile})
    assert applied.json()["mobile"] == booked.json()["mobile"] == "+91 98000 00101"


@pytest.mark.parametrize(
    "mobile",
    ["58000 00101", "98000 0010", "+44 7700 900123", "+1 202 555 0143", "", "none"]
    + ["98000 001011", "2345 6789 0123", "91 98000 00101", "+91 58000 00101"],
)
def test_other_numbers_are_refused(mobile):
    line = Line()
    line.ready_for("IB-VOYAGER")
    for action, details in {"application": APPLICATION, "callback": CALLBACK}.items():
        response = line.lakshmi(action, **{**details, "mobile": mobile})
        assert response.status_code == 422
        assert response.json() == {
            "detail": "That isn't an Indian mobile number. "
            "Please give me ten digits, starting with 6, 7, 8 or 9."
        }


@pytest.mark.parametrize("email", ["asha@example.com", "a.b+cards@mail.example.co.in"])
def test_well_formed_emails_are_accepted(email):
    line = Line()
    line.ready_for("IB-VOYAGER")
    line.said(f"Your email is {email}.", speaker="lakshmi")
    response = line.lakshmi("application", **{**APPLICATION, "email": f" {email} "})
    assert response.json()["email"] == email


@pytest.mark.parametrize(
    "email",
    ["asha", "asha@", "@example.com", "asha@example", "asha menon@example.com"]
    + ["asha@@example.com", "asha..menon@example.com", "asha at example dot com"]
    + ["asha@example.com, rohan@example.com", "234567890123@example.com"],
)
def test_other_emails_are_refused(email):
    line = Line()
    line.ready_for("IB-VOYAGER")
    response = line.lakshmi("application", **{**APPLICATION, "email": email})
    assert response.status_code == 422
    assert "email" in response.json()["detail"]


def test_missing_details_are_named_without_repeating_what_was_said():
    line = Line()
    body = {**ASHA, "age": -1, "employment": "Asha runs a shop"}
    del body["monthly_income"]
    response = line.lakshmi("eligibility", **body)
    assert response.status_code == 422
    assert response.json() == {
        "detail": "I still need these details: age, employment, monthly income."
    }


def test_an_unknown_card_is_refused_with_the_ones_we_have():
    response = Line().lakshmi("card", card_id="IB-GOLD")
    assert response.status_code == 422
    assert "Our cards are IB-EVERYDAY, IB-FAMILY" in response.json()["detail"]


def test_private_numbers_are_hidden_in_everything_said():
    line = Line()
    private = "2345 6789 0123, 4111 1111 1111 1111 and ABCDE1234F"
    said = f"I'm on +91 98000 00101. My numbers are {private}."
    line.said(said)
    line.said(f"R {private}, {CALLBACK['mobile']}", speaker="lakshmi")
    line.lakshmi("callback", **{**CALLBACK, "topic": said, "full_name": f"R {private}"})
    hidden = "[hidden], [hidden] and [hidden]"
    saved = f"I'm on +91 98000 00101. My numbers are {hidden}."
    record = line.record()
    assert record["turns"][3] == {
        "speaker": "caller",
        "text": saved,
        "wait_seconds": None,
        "said_at": NOW,
    }
    assert record["callback"]["topic"] == saved
    assert record["callback"]["full_name"] == f"R {hidden}"
    for number in [b"2345 6789 0123", b"4111 1111", b"ABCDE1234F"]:
        assert number not in database()


def test_a_number_split_across_turns_is_hidden_where_it_was_already_saved():
    line = Line()
    line.said("My Aadhaar is 2345 6789.")
    assert b"2345 6789" in database()
    line.said("0123.")
    line.said("Please don't share your Aadhaar number.", speaker="lakshmi")
    line.said("My number is 98000.")
    line.said("00101.")
    assert line.transcript() == [
        "My Aadhaar is [hidden].",
        "[hidden].",
        "Please don't share your Aadhaar number.",
        "My number is 98000.",
        "00101.",
    ]
    assert b"2345" not in database()
    assert b"6789" not in database()


def test_a_number_split_between_two_callers_is_not_joined():
    first, second = Line(), Line()
    first.said("2345 6789")
    second.said("0123")
    assert first.transcript() == ["2345 6789"]
    assert second.transcript() == ["0123"]


def test_something_sent_twice_is_saved_once():
    line = Line()
    line.said("I like mangoes")
    line.turns -= 1
    line.said("I like mangoes")
    line.said("I like mangoes")
    assert line.transcript() == ["I like mangoes", "I like mangoes"]


def test_nothing_a_customer_says_reaches_the_logs(caplog, capfd):
    caplog.set_level(logging.DEBUG)
    line = Line()
    line.ready_for("IB-VOYAGER")
    line.said("I like mangoes")
    line.lakshmi("application", **{**APPLICATION, "email": "asha.menon"})
    line.lakshmi("application", **APPLICATION)
    line.lakshmi("application", **APPLICATION)
    line.lakshmi("callback", **CALLBACK)
    line.lakshmi("end", outcome=None)
    printed = caplog.text + "".join(capfd.readouterr())
    for private in ["Asha", "Rohan", "98000", "asha.menon", "mangoes", "Horizon"]:
        assert private not in printed


def test_nothing_is_sent_to_another_computer(monkeypatch):
    reached = []
    connect = socket.socket.connect

    def note(self, address):
        reached.append(address[0])
        return connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", note)
    line = Line()
    line.ready_for("IB-VOYAGER")
    assert line.lakshmi("application", **APPLICATION).status_code == 200
    assert line.lakshmi("callback", **CALLBACK).status_code == 200
    assert set(reached) <= {"127.0.0.1", "::1"}


def test_the_team_sees_every_call_newest_first(monkeypatch):
    first = Line("203.0.113.1")
    monkeypatch.setenv("INDIA_BHARAT_NOW", "2027-01-11T10:01:00+05:30")
    second = Line("203.0.113.2")
    first.lakshmi("end", outcome="question_answered")
    calls = TestClient(app).get("/api/desk/calls", headers=TEAM).json()
    assert [call["call_id"] for call in calls] == [second.call_id, first.call_id]
    assert [call["outcome"] for call in calls] == [None, "question_answered"]


def test_the_teams_list_gives_each_call_its_card_and_references():
    looked, booked, applied = Line(), Line(), Line()
    looked.lakshmi("card", card_id="IB-FAMILY")
    booked.lakshmi("callback", **CALLBACK)
    applied.ready_for("IB-VOYAGER")
    applied.lakshmi("application", **APPLICATION)
    applied.lakshmi("callback", **CALLBACK)
    applied.lakshmi("card", card_id="IB-STEADY")
    calls = TestClient(app).get("/api/desk/calls", headers=TEAM).json()
    assert [(call["card"], call["references"]) for call in calls] == [
        ("India Bharat Voyager", ["APP-0001", "CB-0002"]),
        (None, ["CB-0001"]),
        ("India Bharat Family", []),
    ]
    assert applied.record()["references"] == ["APP-0001", "CB-0002"]


def test_the_team_sees_a_call_in_full():
    line = Line()
    line.ready_for("IB-VOYAGER")
    line.lakshmi("turns", place=3, speaker="lakshmi", text="Hello", wait_seconds=1.8)
    line.lakshmi("application", **APPLICATION)
    line.lakshmi("end", outcome=None)
    record = line.record()
    assert record["turns"][3]["wait_seconds"] == 1.8
    [check] = record["eligibility_checks"]
    assert check["customer"] == ASHA
    assert len(check["result"]) == 5
    assert record["key_facts_read"] == [{"card_id": "IB-VOYAGER", "read_at": NOW}]
    assert record["application"]["reference"] == "APP-0001"
    assert record["outcome"] == "application"
    assert record["card_names"]["IB-HORIZON"] == "India Bharat Horizon"
    assert "visitor" not in record


def test_the_team_can_read_lakshmis_instructions():
    response = TestClient(app).get("/api/desk/instructions", headers=TEAM)
    instructions = Path("backend/instructions.md").read_text("utf-8")
    assert response.json() == {"instructions": instructions}
