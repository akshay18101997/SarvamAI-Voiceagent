"""When a person from the bank can call a customer back."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from backend.records import Company


def spoken(at: time) -> str:
    """Return a time as people say it, such as 10 AM or 6:30 PM."""
    return f"{at:%I:%M %p}".lstrip("0").replace(":00", "")


def holiday_on(day: date, company: Company) -> str | None:
    """Return the name of the bank's holiday on a day, or None if it's open."""
    for holiday in company.callbacks.holidays:
        if (holiday.month, holiday.day) == (day.month, day.day):
            return holiday.name
    return None


def problem_with(day: date, at: time, now: datetime, company: Company) -> str | None:
    """Return what's wrong with a time for a callback, or None if it's fine."""
    hours = company.callbacks
    zone = ZoneInfo(company.timezone)
    slot = timedelta(minutes=hours.slot_minutes)
    start = datetime.combine(day, at, zone)
    first = datetime.combine(day, hours.opens, zone)
    last = datetime.combine(day, hours.closes, zone) - slot

    if f"{day:%A}" not in hours.days or not first <= start <= last:
        return "We can't call then."
    if (start - first) % slot:
        return (
            f"Our calls start every {hours.slot_minutes} minutes, "
            f"such as {spoken(first.time())} or {spoken((first + slot).time())}."
        )
    if start - now < timedelta(minutes=hours.min_notice_minutes):
        return (
            f"We need at least {hours.min_notice_minutes} minutes' notice, "
            "so please pick a later time."
        )
    if (day - now.astimezone(zone).date()).days > hours.max_days_ahead:
        return (
            f"We can only book calls up to {hours.max_days_ahead} days ahead, "
            "so please pick an earlier day."
        )
    if holiday := holiday_on(day, company):
        return f"We're closed that day, for {holiday}."
    return None


def when_we_call(company: Company) -> str:
    """Return the callback hours, for Lakshmi to say."""
    hours = company.callbacks
    any_day = date.today()
    closes = datetime.combine(any_day, hours.closes)
    last = closes - timedelta(minutes=hours.slot_minutes)
    return (
        f"We call {hours.days[0]} to {hours.days[-1]}, "
        f"from {spoken(hours.opens)} to {spoken(hours.closes)} {company.country} time. "
        f"The last call starts at {spoken(last.time())}."
    )


def callback_refusal(
    day: date, at: time, now: datetime, company: Company, weekday: str | None = None
) -> str | None:
    """Return why a callback can't start then, for Lakshmi to say, or None if it can.

    The weekday is the one the customer asked for, which may not fit the date.
    """
    if weekday and weekday != f"{day:%A}":
        return (
            f"{day.day} {day:%B} is a {day:%A}, not a {weekday}. Ask which they mean."
        )
    problem = problem_with(day, at, now, company)
    return f"{problem} {when_we_call(company)}" if problem else None
