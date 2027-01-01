"""Check when a callback can be, and the time at the bank."""

import asyncio
import os
import sys
from datetime import date, datetime, time, timedelta

import pytest

from backend import clock, records
from backend.records import BANK
from backend.rules.callback_times import callback_refusal

MONDAY = datetime.fromisoformat("2027-01-11T10:00:00+05:30")


def refusal(when: str, company: records.Company = BANK.company) -> str | None:
    """Return why a callback is refused on Monday January 11, 2027 at 10:00."""
    start = datetime.fromisoformat(when)
    return callback_refusal(start.date(), start.time(), MONDAY, company)


@pytest.mark.parametrize(
    "when",
    [
        "2027-01-11T11:00",
        "2027-01-12T10:00",
        "2027-01-12T11:00",
        "2027-01-15T18:30",
        "2027-01-25T11:00",
    ],
)
def test_callback_times_we_accept(when):
    assert refusal(when) is None


@pytest.mark.parametrize(
    ("when", "reason"),
    [
        ("2027-01-11T10:30", "at least 60 minutes' notice"),
        ("2027-01-08T11:00", "at least 60 minutes' notice"),
        ("2027-01-11T11:15", "start every 30 minutes"),
        ("2027-01-12T09:30", "from 10 AM to 7 PM India time"),
        ("2027-01-12T19:00", "The last call starts at 6:30 PM"),
        ("2027-01-12T21:00", "The last call starts at 6:30 PM"),
        ("2027-01-16T11:00", "We call Monday to Friday"),
        ("2027-01-26T11:00", "up to 14 days ahead"),
    ],
)
def test_callback_times_we_refuse(when, reason):
    said = refusal(when) or "accepted"
    assert reason in said
    assert "We call Monday to Friday, from 10 AM to 7 PM India time." in said


@pytest.mark.parametrize(
    ("day", "accepted"),
    [("2027-01-25", True), ("2027-01-26", False), ("2027-01-27", True)],
)
def test_nobody_calls_on_a_holiday(day, accepted):
    now = MONDAY + timedelta(days=7)
    start = datetime.fromisoformat(f"{day}T11:00")
    said = callback_refusal(start.date(), start.time(), now, BANK.company)
    if accepted:
        assert said is None
    else:
        assert said
        assert said.startswith("We're closed that day, for Republic Day.")


@pytest.mark.parametrize(
    ("weekday", "said"),
    [
        ("Tuesday", None),
        ("Wednesday", "12 January is a Tuesday, not a Wednesday. Ask which they mean."),
    ],
)
def test_the_weekday_has_to_fit_the_date(weekday, said):
    day = date(2027, 1, 12)
    assert callback_refusal(day, time(11), MONDAY, BANK.company, weekday) == said


def test_the_callback_hours_come_from_the_records():
    hours = BANK.company.callbacks.model_copy(
        update={"opens": time(9), "days": ["Tuesday", "Saturday"]}
    )
    company = BANK.company.model_copy(update={"callbacks": hours})
    assert refusal("2027-01-12T09:30", company) is None
    assert refusal("2027-01-16T11:00", company) is None
    assert refusal("2027-01-13T11:00", company)


def test_the_clock_can_be_fixed(monkeypatch):
    monkeypatch.setenv("INDIA_BHARAT_NOW", "2027-01-11T04:30:00+00:00")
    assert clock.now(BANK.company).isoformat() == MONDAY.isoformat()


async def test_the_clock_is_in_india_wherever_the_computer_is():
    code = (
        "from datetime import datetime; from backend import clock, records; "
        "print(datetime.now().astimezone().isoformat()); "
        "print(clock.now(records.load().company).isoformat())"
    )
    environment = {**os.environ, "TZ": "XYZ3"}
    environment.pop("INDIA_BHARAT_NOW", None)
    process = await asyncio.create_subprocess_exec(
        sys.executable, "-c", code, env=environment, stdout=asyncio.subprocess.PIPE
    )
    output, _ = await process.communicate()
    computer, bank = output.decode().split()
    assert computer.endswith("-03:00")
    assert bank.endswith("+05:30")
    gap = datetime.fromisoformat(bank) - datetime.fromisoformat(computer)
    assert abs(gap) < timedelta(minutes=1)
