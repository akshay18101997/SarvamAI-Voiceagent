"""Check when a callback can be booked or changed."""

import pytest

from backend.tests.line import CALLBACK, NOW, Line, rows


@pytest.mark.parametrize(
    ("weekday", "date", "time", "reason"),
    [
        ("Monday", "2027-01-11", "10:30", "60 minutes' notice"),
        ("Tuesday", "2027-01-12", "09:30", "can't call then"),
        ("Tuesday", "2027-01-12", "19:00", "can't call then"),
        ("Tuesday", "2027-01-12", "11:15", "every 30 minutes"),
        ("Saturday", "2027-01-16", "11:00", "can't call then"),
        ("Tuesday", "2027-01-26", "11:00", "14 days ahead"),
    ],
)
def test_a_callback_at_a_refused_time_gives_the_hours(weekday, date, time, reason):
    line = Line()
    when = {"weekday": weekday, "date": date, "time": time}
    response = line.save("callback", **{**CALLBACK, **when})
    assert response.status_code == 409
    assert reason in response.json()["detail"]
    assert "Monday to Friday, from 10 AM to 7 PM India time" in response.text
    assert "The last call starts at 6:30 PM" in response.text
    assert line.record()["callback"] is None


def test_a_callback_on_the_wrong_weekday_is_not_booked():
    line = Line()
    response = line.save("callback", **{**CALLBACK, "weekday": "Wednesday"})
    assert response.status_code == 409
    assert "12 January is a Tuesday, not a Wednesday" in response.text
    assert rows("callbacks") == 0


def test_a_callback_needs_a_clear_yes():
    line = Line()
    response = line.save("callback", **{**CALLBACK, "consent": False})
    assert response.status_code == 409
    assert "I need a clear yes" in response.json()["detail"]
    assert rows("callbacks") == 0


def test_a_callback_is_saved_in_india_time():
    line = Line()
    response = line.save("callback", **CALLBACK)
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
    first = line.save("callback", **CALLBACK).json()
    other.save("callback", **CALLBACK)
    monkeypatch.setenv("INDIA_BHARAT_NOW", "2027-01-11T10:03:00+05:30")
    line.said("Sorry, make it Friday at 6:30. Yes, that's fine.")
    friday = {
        "weekday": "Friday",
        "date": "2027-01-15",
        "time": "18:30",
        "consent_words": "that's fine",
    }
    changed = line.save("callback", **{**CALLBACK, **friday})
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
    first = line.save("callback", **CALLBACK).json()
    assert line.save("callback", **{**CALLBACK, **change}).status_code == 409
    assert line.page()["callback"] == first
