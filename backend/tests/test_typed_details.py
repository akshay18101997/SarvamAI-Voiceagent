"""Check the details a customer types on the page."""

import logging

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from backend.main import app
from backend.tests.line import APPLICATION, CALLBACK, Line, database, ring, rows

TYPED = {
    "full_name": "Asha Menon",
    "mobile": "98000 00101",
    "email": "asha.k.menon@example.com",
}
SHOWN = {**TYPED, "mobile": "+91 98000 00101"}


def type_in(call_id: str, **details: str | None) -> Response:
    """Send what the customer typed, as the page does."""
    path = f"/api/calls/{call_id}/typed-details"
    return TestClient(app).post(path, json={**TYPED, **details})


def test_typed_details_go_on_the_screen_and_nowhere_else(caplog):
    caplog.set_level(logging.DEBUG)
    line = Line()
    line.lakshmi("key-facts", card_id="IB-VOYAGER")
    assert type_in(line.call_id).json() == SHOWN
    assert type_in(line.call_id, mobile="12345").status_code == 422
    assert line.page()["details"] == SHOWN
    for private in ["asha.k.menon", "12345"]:
        assert private.encode() not in database()
        assert private not in caplog.text


def test_typed_details_are_gone_when_the_call_ends_without_a_yes():
    line = Line()
    type_in(line.call_id)
    line.lakshmi("end", outcome="not_interested")
    assert line.page()["details"] is None
    assert b"asha.k.menon" not in database()


@pytest.mark.parametrize(
    ("typed", "words", "fields"),
    [
        ({"mobile": "12345"}, "That isn't an Indian mobile number.", ["mobile"]),
        ({"email": "asha"}, "doesn't look like an email address", ["email"]),
        ({"full_name": " "}, "I still need these details: full name.", ["full_name"]),
        (
            {"mobile": "", "email": "asha@"},
            "That isn't an Indian mobile number.",
            ["mobile", "email"],
        ),
    ],
)
def test_a_mistake_gets_lakshmis_words_and_names_the_field(typed, words, fields):
    line = Line()
    refused = type_in(line.call_id, **typed)
    by_voice = line.lakshmi("details", **{**TYPED, **typed})
    assert refused.status_code == by_voice.status_code == 422
    assert refused.json() == by_voice.json()
    assert words in refused.json()["detail"]
    assert refused.json()["fields"] == fields
    assert line.page()["details"] is None


def test_details_can_only_be_typed_during_a_call():
    line = Line()
    line.lakshmi("end", outcome="stopped")
    waiting = ring("203.0.113.2").json()["call_id"]
    refusals = [type_in(each) for each in (waiting, line.call_id, "no-such-call")]
    assert [each.status_code for each in refusals] == [409, 409, 404]


def test_details_cant_be_typed_once_an_application_is_saved():
    line = Line()
    line.ready_for("IB-VOYAGER")
    line.lakshmi("application", **APPLICATION)
    refused = type_in(line.call_id)
    assert refused.status_code == 409
    assert "Your application is saved" in refused.json()["detail"]


def test_the_page_knows_when_details_can_be_typed():
    line = Line()
    can_type = [line.page()["can_type_details"]]
    for action, body in {
        "details": {**CALLBACK, "email": None},
        "end": {"outcome": "stopped"},
    }.items():
        line.lakshmi(action, **body)
        can_type.append(line.page()["can_type_details"])
    assert can_type == [False, True, False]


def test_details_can_be_typed_from_the_key_facts_until_the_application():
    line = Line()
    line.ready_for("IB-VOYAGER")
    assert line.page()["can_type_details"]
    line.lakshmi("application", **APPLICATION)
    assert not line.page()["can_type_details"]


@pytest.mark.parametrize(
    ("action", "asked", "table"),
    [("application", APPLICATION, "applications"), ("callback", CALLBACK, "callbacks")],
)
def test_only_the_details_on_the_screen_can_be_saved(action, asked, table):
    line = Line()
    line.ready_for("IB-VOYAGER")
    type_in(line.call_id, full_name="Asha Kumari Menon")
    refused = line.lakshmi(action, **asked)
    assert refused.status_code == 409
    for shown in ["Asha Kumari Menon", "+91 98000 00101", "asha.k.menon@example.com"]:
        assert shown in refused.json()["detail"]
    assert rows(table) == 0


def test_the_same_details_written_another_way_can_be_saved():
    line = Line()
    line.ready_for("IB-VOYAGER")
    type_in(line.call_id, full_name="asha  menon", email="Asha.Menon@example.com")
    line.said("Asha Menon, 98000 00101, asha.menon@example.com?", speaker="lakshmi")
    line.said("Yes, please go ahead.")
    assert line.lakshmi("application", **APPLICATION).status_code == 200


def test_a_callback_doesnt_need_the_email_on_the_screen():
    line = Line()
    line.lakshmi("details", **{**CALLBACK, "email": "rohan.das@example.com"})
    assert line.lakshmi("callback", **CALLBACK).status_code == 200


def test_typed_details_still_need_a_read_back_and_a_yes():
    line = Line()
    line.ready_for("IB-VOYAGER")
    type_in(line.call_id)
    asked = {**APPLICATION, **TYPED}
    assert line.lakshmi("application", **asked).status_code == 409
    line.said(f"Asha Menon, 98000 00101, {TYPED['email']}. Right?", speaker="lakshmi")
    assert line.lakshmi("application", **asked).status_code == 409
    line.said("Yes, please go ahead.")
    assert line.lakshmi("application", **asked).json()["email"] == TYPED["email"]
