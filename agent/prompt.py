"""What Lakshmi knows when a call starts."""

import json
from datetime import datetime, timedelta
from typing import Any

APPROVED = ["application_consent", "callback_consent", "private_details_warning"]
WEEKS = ["This week", "Next week", "The week after"]


def instructions(known: dict[str, Any]) -> str:
    """Return her instructions and the bank's records.

    They're the same on every call, so Claude can keep them cached.
    """
    records = {
        "The cards": known["cards"],
        "Questions and answers": known["faqs"],
        "Objections": known["objections"],
        "The bank's settings": known["settings"],
        "Approved wording": {name: known["scripts"][name] for name in APPROVED},
    }
    sections = [
        f"## {title}\n\n{json.dumps(each, ensure_ascii=False)}"
        for title, each in records.items()
    ]
    return "\n\n".join(
        [known["instructions"].strip(), "# The bank's records", *sections]
    )


def in_words(day: datetime) -> str:
    """Return a date the way she should say it."""
    return f"{day:%A} {day.day} {day:%B %Y}"


def open_days(now: datetime, callbacks: dict[str, Any]) -> list[datetime]:
    """Return the days a callback can be on."""
    holidays = {(each["month"], each["day"]) for each in callbacks["holidays"]}
    days = [
        now + timedelta(days=ahead) for ahead in range(callbacks["max_days_ahead"] + 1)
    ]
    return [
        day
        for day in days
        if f"{day:%A}" in callbacks["days"] and (day.month, day.day) not in holidays
    ]


def by_week(now: datetime, days: list[datetime]) -> str:
    """Return days under the week they're in, so "Tuesday next week" is clear."""
    monday = now - timedelta(days=now.weekday())
    weeks: dict[str, list[str]] = {}
    for day in days:
        week = WEEKS[(day - monday).days // 7]
        weeks.setdefault(week, []).append(f"{in_words(day)} ({day:%Y-%m-%d})")
    return " ".join(f"{week}: {', '.join(names)}." for week, names in weeks.items())


def clock(known: dict[str, Any]) -> str:
    """Return the time in India, and the days a callback can be on."""
    now = datetime.fromisoformat(known["now"])
    days = open_days(now, known["settings"]["callbacks"])
    return (
        f"The call started on {in_words(now)} at {now:%H:%M}, India time. "
        f"A callback can be on one of these days. {by_week(now, days)} "
        "The form in brackets is only for tools."
    )
