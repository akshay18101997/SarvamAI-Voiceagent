"""How calls end, and what's forgotten once they have."""

import datetime as dt
import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from backend import clock
from backend.calls.models import Details, Outcome
from backend.calls.on_screen import forget
from backend.calls.saved import (
    application_on,
    callback_on,
    customer_checked,
    latest_check,
    reword_turns,
    turns_on,
)
from backend.database import transaction
from backend.records import BANK
from backend.rules.customer_names import hide_customer
from backend.rules.eligibility import is_too_young

SAVED_ON_A_CALL = [
    "turns",
    "eligibility_checks",
    "values_worked_out",
    "words_to_copy",
    "key_facts_read",
    "applications",
    "callbacks",
]


def words_without_customer(turns: list[sqlite3.Row], shown: list[Details]) -> list[str]:
    """Return what was said on a call, with who the customer is hidden.

    The details they gave may have changed, and the earlier ones are theirs too.
    """
    speakers = [turn["speaker"] for turn in turns]
    texts = hide_customer([(turn["speaker"], turn["text"]) for turn in turns])
    for details in shown:
        said = list(zip(speakers, texts, strict=True))
        texts = hide_customer(
            said, details.full_name, details.mobile, details.email or ""
        )
    return texts


def what_ruled_them_out(db: sqlite3.Connection, call_id: str) -> Outcome | None:
    """Return how a call went when the last check left the customer without a card."""
    customer = customer_checked(db, call_id)
    if customer and is_too_young(customer, BANK.eligibility):
        return "stopped"
    checks = latest_check(db, call_id)
    if checks and not any(check.likely for check in checks):
        return "not_eligible"
    return None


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
    if ruled_out := what_ruled_them_out(db, call_id):
        return ruled_out
    if claimed in (None, "application", "callback"):
        return "no_outcome"
    return claimed


def finish(
    db: sqlite3.Connection, call_id: str, claimed: Outcome | None, at: dt.datetime
) -> None:
    """End a call, and save its words without the customer, for the team to copy.

    A customer who agreed to nothing can't be found in the call itself either.
    """
    turns = turns_on(db, call_id)
    words = words_without_customer(turns, forget(call_id))
    db.execute(
        "INSERT INTO words_to_copy (call_id, words) VALUES (?, ?)",
        [call_id, json.dumps(words, ensure_ascii=False)],
    )
    outcome = right_outcome(db, call_id, claimed)
    if outcome not in ("application", "callback"):
        reword_turns(db, turns, words)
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
