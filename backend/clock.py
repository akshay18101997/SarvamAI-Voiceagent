"""The time at the bank."""

import os
from datetime import datetime
from zoneinfo import ZoneInfo

from backend.records import Company


def now(company: Company) -> datetime:
    """Return the time at the bank, or the time in INDIA_BHARAT_NOW when it's set."""
    zone = ZoneInfo(company.timezone)
    if fixed := os.getenv("INDIA_BHARAT_NOW"):
        return datetime.fromisoformat(fixed).astimezone(zone)
    return datetime.now(zone)


def stamp(at: datetime) -> str:
    """Return a time as it's saved, such as 2027-01-11T10:00:00+05:30."""
    return at.isoformat(timespec="seconds")
