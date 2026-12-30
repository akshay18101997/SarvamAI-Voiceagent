"""Check the details a customer types on the page."""

import logging

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from backend.calls.on_screen import MOST_CHANGES
from backend.main import app
from backend.tests.line import APPLICATION, CALLBACK, Line, database, ring, rows

TYPED = {
    "full_name": "Asha Menon",
    "mobile": "98000 00101",
    "email": "asha.k.menon@example.com",
}
SHOWN = {**TYPED, "mobile": "+91 98000 00101"}


MISHEARD = {**TYPED, "email": "asha.kay.menon@example.com"}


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
    line.ready_for("IB-VOYAGER")
    for name in ["zubeida khan", "Farida Khan"]:
        type_in(line.call_id, full_name=name)
        line.said(f"I have {name.title()}, {TYPED['email']}.", speaker="lakshmi")
    line.lakshmi("end", outcome="not_interested")
    assert line.page()["details"] is None
    for private in [b"Zubeida", b"Farida", b"Khan", b"asha.k.menon"]:
        assert private not in database()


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
    line.lakshmi("key-facts", card_id="IB-VOYAGER")
    refused = type_in(line.call_id, **typed)
    by_voice = line.lakshmi("details", **{**TYPED, **typed})
    assert refused.status_code == by_voice.status_code == 422
    assert refused.json() == by_voice.json()
    assert words in refused.json()["detail"]
    assert refused.json()["fields"] == fields
    assert line.page()["details"] is None


def test_details_can_only_be_typed_when_lakshmi_needs_them():
    early, ended = Line(), Line()
    ended.lakshmi("key-facts", card_id="IB-VOYAGER")
    ended.lakshmi("end", outcome="stopped")
    waiting = ring("203.0.113.2").json()["call_id"]
    calls = [waiting, early.call_id, ended.call_id, "no-such-call"]
    assert [type_in(each).status_code for each in calls] == [409, 409, 409, 404]
    assert early.page()["details"] is None


def test_details_cant_be_typed_once_an_application_is_saved():
    line = Line()
    line.ready_for("IB-VOYAGER")
    line.save("application", **APPLICATION)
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
    line.save("application", **APPLICATION)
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


@pytest.mark.parametrize(
    ("action", "asked"), [("application", APPLICATION), ("callback", CALLBACK)]
)
def test_details_the_customer_cant_see_are_never_saved(action, asked):
    line = Line()
    line.ready_for("IB-VOYAGER")
    refused = line.lakshmi(action, **asked)
    assert refused.status_code == 409
    assert "have to be on your screen" in refused.json()["detail"]


def test_what_lakshmi_heard_waits_until_she_has_read_back_what_was_typed():
    line = Line()
    line.ready_for("IB-VOYAGER")
    type_in(line.call_id)
    refused = line.lakshmi("details", **MISHEARD)
    assert refused.status_code == 409
    assert TYPED["email"] in refused.json()["detail"]
    assert line.page()["details"] == SHOWN
    line.said(f"Asha Menon, 98000 00101, {TYPED['email']}?", speaker="lakshmi")
    assert line.lakshmi("details", **MISHEARD).status_code == 204
    assert line.page()["details"]["email"] == MISHEARD["email"]


def test_a_yes_to_other_details_doesnt_count_once_they_change():
    line = Line()
    line.ready_for("IB-VOYAGER")
    asked = {**APPLICATION, **MISHEARD}
    line.lakshmi("details", **TYPED)
    line.said("Yes, please go ahead.")
    line.lakshmi("details", **MISHEARD)
    line.said(f"Asha Menon, 98000 00101, {MISHEARD['email']}?", speaker="lakshmi")
    assert line.lakshmi("application", **asked).status_code == 409
    line.lakshmi("details", **MISHEARD)
    line.said("Yes, please go ahead.")
    line.lakshmi("details", **MISHEARD)
    assert line.lakshmi("application", **asked).status_code == 200


def test_a_yes_from_before_anything_was_shown_doesnt_count():
    line = Line()
    line.ready_for("IB-VOYAGER")
    line.show(APPLICATION)
    line.read_back(APPLICATION)
    refused = line.lakshmi("application", **APPLICATION)
    assert "I need a clear yes" in refused.json()["detail"]
    line.said("Yes, please go ahead.")
    assert line.lakshmi("application", **APPLICATION).status_code == 200


def test_lakshmi_can_add_an_email_to_what_was_typed():
    line = Line()
    line.ready_for("IB-VOYAGER")
    type_in(line.call_id, email=None)
    line.read_back({**TYPED, "email": None})
    line.said("Yes, and it's asha.menon@example.com.")
    refused = line.lakshmi("application", **APPLICATION)
    assert "Your email isn't on your screen yet." in refused.json()["detail"]
    assert line.save("application", **APPLICATION).status_code == 200


def test_an_email_can_be_added_before_what_was_typed_is_read_back():
    line = Line()
    line.ready_for("IB-VOYAGER")
    type_in(line.call_id, email=None)
    assert line.show({**APPLICATION, "full_name": "Usha Menon"}).status_code == 409
    assert line.show(APPLICATION).status_code == 204
    assert line.page()["details"]["email"] == APPLICATION["email"]
    assert line.show({**APPLICATION, "full_name": "Usha Menon"}).status_code == 409


def test_details_cant_be_typed_without_end():
    line = Line()
    line.lakshmi("key-facts", card_id="IB-VOYAGER")
    codes = [type_in(line.call_id).status_code for _ in range(MOST_CHANGES + 2)]
    assert codes == [*[200] * (MOST_CHANGES + 1), 409]


def test_a_callback_doesnt_need_the_email_on_the_screen():
    line = Line()
    line.agree_to({**CALLBACK, "email": "rohan.das@example.com"})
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
