"""Check what a call can save, with made-up customers."""

import logging
import os
import socket
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.tests.line import APPLICATION, ASHA, CALLBACK, TEAM, Line

NOW = "2027-01-11T10:00:00+05:30"


def database() -> bytes:
    """Return everything in the database file."""
    return Path(os.environ["INDIA_BHARAT_DB"]).read_bytes()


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
        (not_likely, True, "needs a higher monthly income", "You could look at"),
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
    assert b"Asha" not in database()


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
    assert b"Rohan" not in database()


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
        "consented_at": NOW,
    }
    assert line.page()["callback"] == response.json()
    again = line.lakshmi("callback", **CALLBACK)
    assert again.status_code == 409
    assert "CB-0001" in again.text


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
    line.lakshmi("turns", speaker="caller", text=said, wait_seconds=None)
    line.lakshmi("callback", **{**CALLBACK, "topic": said, "full_name": f"R {private}"})
    hidden = "[hidden], [hidden] and [hidden]"
    saved = f"I'm on +91 98000 00101. My numbers are {hidden}."
    record = line.record()
    assert record["turns"] == [
        {"speaker": "caller", "text": saved, "wait_seconds": None, "said_at": NOW}
    ]
    assert record["callback"]["topic"] == saved
    assert record["callback"]["full_name"] == f"R {hidden}"
    for number in [b"2345 6789 0123", b"4111 1111", b"ABCDE1234F"]:
        assert number not in database()


def test_nothing_a_customer_says_reaches_the_logs(caplog, capfd):
    caplog.set_level(logging.DEBUG)
    line = Line()
    line.ready_for("IB-VOYAGER")
    line.lakshmi("turns", speaker="caller", text="I like mangoes", wait_seconds=None)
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


def test_the_team_sees_a_call_in_full():
    line = Line()
    line.ready_for("IB-VOYAGER")
    line.lakshmi("turns", speaker="lakshmi", text="Hello", wait_seconds=1.8)
    line.lakshmi("application", **APPLICATION)
    line.lakshmi("end", outcome=None)
    record = line.record()
    assert record["turns"][0]["wait_seconds"] == 1.8
    [check] = record["eligibility_checks"]
    assert check["customer"] == ASHA
    assert len(check["result"]) == 5
    assert record["key_facts_read"] == [{"card_id": "IB-VOYAGER", "read_at": NOW}]
    assert record["application"]["reference"] == "APP-0001"
    assert record["outcome"] == "application"
    assert "visitor" not in record


def test_the_team_can_read_lakshmis_instructions():
    response = TestClient(app).get("/api/desk/instructions", headers=TEAM)
    instructions = Path("backend/instructions.md").read_text("utf-8")
    assert response.json() == {"instructions": instructions}
