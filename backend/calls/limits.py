"""How many calls there can be."""

import datetime as dt
import sqlite3

from fastapi import HTTPException

from backend.calls.ending import open_calls
from backend.clock import stamp
from backend.records import BANK


def count(db: sqlite3.Connection, query: str, values: list[str]) -> int:
    """Return the number a query counts."""
    [number] = db.execute(query, values).fetchone()
    return number


def reason_to_refuse(
    db: sqlite3.Connection, visitor: str, now: dt.datetime
) -> str | None:
    """Return why a visitor can't have a call now, in words for them, or None."""
    limits = BANK.company.calls
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    today = count(
        db, "SELECT count(*) FROM calls WHERE created_at >= ?", [stamp(midnight)]
    )
    if today >= limits.max_per_day:
        return (
            "Lakshmi has taken all the calls she can today. Please come back tomorrow."
        )
    made = count(
        db,
        "SELECT count(*) FROM calls WHERE visitor = ? AND created_at > ?",
        [visitor, stamp(now - dt.timedelta(hours=1))],
    )
    if made >= limits.max_per_visitor_per_hour:
        return (
            f"You've made {made} calls in the past hour, which is the most we can "
            "take from one visitor. Please try again later."
        )
    running = count(db, "SELECT count(*) FROM calls WHERE status != 'ended'", [])
    if running >= limits.max_at_once:
        return "All our lines are busy right now. Please try again in a few minutes."
    return None


def add_call(call_id: str, visitor: str) -> None:
    """Save a new call, unless there are too many already."""
    with open_calls() as (db, now):
        if refusal := reason_to_refuse(db, visitor, now):
            raise HTTPException(429, refusal)
        db.execute(
            "INSERT INTO calls (call_id, visitor, status, created_at) "
            "VALUES (?, ?, 'waiting', ?)",
            [call_id, visitor, stamp(now)],
        )
