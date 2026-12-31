"""How calls end, and what's forgotten once they have."""

import datetime as dt
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from backend import clock
from backend.calls.models import Details, Outcome
from backend.calls.on_screen import forget
from backend.calls.saved import (
    application_on,
    callback_on,
    latest_check,
    reword_turns,
    turns_on,
)
from backend.database import transaction
from backend.records import BANK
from backend.rules.customer_names import hide_customer

SAVED_ON_A_CALL = [
    "turns",
    "eligibility_checks",
    "values_worked_out",
    "key_facts_read",
    "applications",
    "callbacks",
]


def forget_customer(db: sqlite3.Connection, call_id: str, shown: list[Details]) -> None:
    """Hide who the customer is in what was said on a call.

    The details they gave may have changed, and the earlier ones are theirs too.
    """
    turns = turns_on(db, call_id)
    speakers = [turn["speaker"] for turn in turns]
    texts = hide_customer([(turn["speaker"], turn["text"]) for turn in turns])
    for details in shown:
        said = list(zip(speakers, texts, strict=True))
        texts = hide_customer(
            said, details.full_name, details.mobile, details.email or ""
        )
    reword_turns(db, turns, texts)


def right_outcome(
    db: sqlite3.Connection, call_id: str, claimed: Outcome | None
) -> Outcome:
    """Return how a call went. What was saved counts for more than what she says."""
    if application_on(db, call_id):
        return "application"
    if callback_on(db, call_id):
        return "callback"
    if claimed == "broke_down":
        return claimed
    checks = latest_check(db, call_id)
    if checks and not any(check.likely for check in checks):
        return "not_eligible"
    if claimed in (None, "application", "callback"):
        return "no_outcome"
    return claimed


def finish(
    db: sqlite3.Connection, call_id: str, claimed: Outcome | None, at: dt.datetime
) -> None:
    """End a call. A customer who agreed to nothing can't be found in it afterwards."""
    shown = forget(call_id)
    outcome = right_outcome(db, call_id, claimed)
    if outcome not in ("application", "callback"):
        forget_customer(db, call_id, shown)
    db.execute(
        "UPDATE calls SET status = 'ended', outcome = ?, ended_at = ? "
        "WHERE call_id = ?",
        [outcome, clock.stamp(at), call_id],
    )


def end_abandoned_calls(db: sqlite3.Connection, now: dt.datetime) -> None:
    """End the calls that never started, and the ones that crashed."""
    limits = BANK.company.calls
    for status, minutes in {
        "waiting": limits.never_started_minutes,
        "in_progress": limits.crashed_minutes,
    }.items():
        allowed = dt.timedelta(minutes=minutes)
        abandoned = db.execute(
            "SELECT call_id, coalesce(started_at, created_at) AS since FROM calls "
            "WHERE status = ? AND coalesce(started_at, created_at) <= ?",
            [status, clock.stamp(now - allowed)],
        ).fetchall()
        for call in abandoned:
            since = dt.datetime.fromisoformat(call["since"])
            finish(db, call["call_id"], None, since + allowed)


def forget_old_calls(db: sqlite3.Connection, now: dt.datetime) -> None:
    """Delete everything about the calls made too long ago to keep."""
    oldest = clock.stamp(now - dt.timedelta(days=BANK.company.calls.keep_days))
    for table in SAVED_ON_A_CALL:
        db.execute(
            f"DELETE FROM {table} WHERE call_id IN "  # noqa: S608
            "(SELECT call_id FROM calls WHERE created_at <= ?)",
            [oldest],
        )
    db.execute("DELETE FROM calls WHERE created_at <= ?", [oldest])


@contextmanager
def open_calls() -> Iterator[tuple[sqlite3.Connection, dt.datetime]]:
    """Open the calls as they stand now, with the old and abandoned ones dealt with."""
    now = clock.now(BANK.company)
    # On its own, so that refusing what comes next doesn't undo it.
    with transaction() as db:
        forget_old_calls(db, now)
        end_abandoned_calls(db, now)
    with transaction() as db:
        yield db, now


def delete_old_calls() -> None:
    """Delete the calls that are too old to keep."""
    with open_calls():
        pass
