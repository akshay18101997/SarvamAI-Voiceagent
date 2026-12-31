"""Read and write what's saved on a call."""

import datetime as dt
import sqlite3

from fastapi import HTTPException
from pydantic import TypeAdapter

from backend.calls.models import (
    Application,
    ApplicationRequest,
    Callback,
    CallbackRequest,
    Turn,
)
from backend.clock import stamp
from backend.rules.consent import Said
from backend.rules.eligibility import CardCheck, Customer
from backend.rules.private_numbers import mask_split

CHECKS = TypeAdapter(list[CardCheck])


def find(db: sqlite3.Connection, call_id: str) -> sqlite3.Row:
    """Return a call, or refuse if there's no such call."""
    call = db.execute("SELECT * FROM calls WHERE call_id = ?", [call_id]).fetchone()
    if not call:
        raise HTTPException(404, "I can't find that call. Please start a new one.")
    return call


def refuse_if_ended(call: sqlite3.Row) -> None:
    """Refuse to change a call that has ended."""
    if call["status"] == "ended":
        raise HTTPException(
            409,
            "This call has ended, so I can't save anything more. "
            "Please start a new call.",
        )


def check_in_progress(db: sqlite3.Connection, call_id: str) -> None:
    """Refuse unless the call has started and hasn't ended."""
    call = find(db, call_id)
    refuse_if_ended(call)
    if call["status"] == "waiting":
        raise HTTPException(
            409, "This call hasn't started yet. Start it before saving anything."
        )


def application_reference(application_id: int) -> str:
    """Return the reference a customer is given for an application."""
    return f"APP-{application_id:04d}"


def callback_reference(callback_id: int) -> str:
    """Return the reference a customer is given for a callback."""
    return f"CB-{callback_id:04d}"


def read_application(row: sqlite3.Row) -> Application:
    """Return a saved application, with its reference."""
    reference = application_reference(row["application_id"])
    return Application(reference=reference, **dict(row))


def read_callback(row: sqlite3.Row) -> Callback:
    """Return a saved callback, with its reference."""
    return Callback(reference=callback_reference(row["callback_id"]), **dict(row))


def application_on(db: sqlite3.Connection, call_id: str) -> Application | None:
    """Return the application saved on a call."""
    rows = db.execute("SELECT * FROM applications WHERE call_id = ?", [call_id])
    return next(map(read_application, rows), None)


def callback_on(db: sqlite3.Connection, call_id: str) -> Callback | None:
    """Return the callback booked on a call."""
    rows = db.execute("SELECT * FROM callbacks WHERE call_id = ?", [call_id])
    return next(map(read_callback, rows), None)


def latest_check_row(db: sqlite3.Connection, call_id: str) -> sqlite3.Row | None:
    """Return the last eligibility check on a call as it was saved."""
    return db.execute(
        "SELECT * FROM eligibility_checks WHERE call_id = ? "
        "ORDER BY check_id DESC LIMIT 1",
        [call_id],
    ).fetchone()


def latest_check(db: sqlite3.Connection, call_id: str) -> list[CardCheck]:
    """Return the last eligibility check on a call, or nothing if there wasn't one."""
    row = latest_check_row(db, call_id)
    return CHECKS.validate_json(row["result"]) if row else []


def customer_checked(db: sqlite3.Connection, call_id: str) -> Customer | None:
    """Return what the customer said for the last eligibility check."""
    row = latest_check_row(db, call_id)
    return Customer.model_validate_json(row["customer"]) if row else None


def key_facts_heard(db: sqlite3.Connection, call_id: str) -> list[sqlite3.Row]:
    """Return the cards whose key facts were read right through, oldest first."""
    return db.execute(
        "SELECT * FROM key_facts_read WHERE call_id = ? ORDER BY read_at", [call_id]
    ).fetchall()


def turns_on(db: sqlite3.Connection, call_id: str) -> list[sqlite3.Row]:
    """Return everything said on a call, oldest first."""
    return db.execute(
        "SELECT * FROM turns WHERE call_id = ? ORDER BY turn_id", [call_id]
    ).fetchall()


def said_on(db: sqlite3.Connection, call_id: str, after: int = 0) -> Said:
    """Return what each of them has said, after leaving out the first few turns."""
    turns = turns_on(db, call_id)[after:]
    return Said(
        by_lakshmi=[each["text"] for each in turns if each["speaker"] == "lakshmi"],
        by_customer=[each["text"] for each in turns if each["speaker"] == "caller"],
    )


def reword_turns(
    db: sqlite3.Connection, turns: list[sqlite3.Row], texts: list[str]
) -> None:
    """Save turns again where what was said has had something hidden since."""
    for turn, text in zip(turns, texts, strict=True):
        if text != turn["text"]:
            db.execute(
                "UPDATE turns SET text = ? WHERE turn_id = ?", [text, turn["turn_id"]]
            )


def save_turn(
    db: sqlite3.Connection, call_id: str, turn: Turn, now: dt.datetime
) -> None:
    """Save one thing said, hiding any private number it finishes."""
    earlier = turns_on(db, call_id)
    if turn.place < len(earlier):
        return  # It's here already, and Lakshmi never got the answer.
    said = [(each["speaker"], each["text"]) for each in earlier]
    *before, text = mask_split([*said, (turn.speaker, turn.text)])
    reword_turns(db, earlier, before)
    db.execute(
        "INSERT INTO turns (call_id, speaker, text, wait_seconds, said_at) "
        "VALUES (?, ?, ?, ?, ?)",
        [call_id, turn.speaker, text, turn.wait_seconds, stamp(now)],
    )


def save_check(
    db: sqlite3.Connection,
    call_id: str,
    customer: Customer,
    checks: list[CardCheck],
    now: dt.datetime,
) -> None:
    """Save an eligibility check, with what the customer said."""
    db.execute(
        "INSERT INTO eligibility_checks (call_id, customer, result, checked_at) "
        "VALUES (?, ?, ?, ?)",
        [
            call_id,
            customer.model_dump_json(),
            CHECKS.dump_json(checks).decode(),
            stamp(now),
        ],
    )


def save_application(
    db: sqlite3.Connection, call_id: str, asked: ApplicationRequest, now: dt.datetime
) -> Application:
    """Save a customer's request for a card."""
    [saved] = db.execute(
        "INSERT INTO applications "
        "(call_id, card_id, full_name, mobile, email, consent_words, consented_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?) RETURNING *",
        [
            call_id,
            asked.card_id,
            asked.full_name,
            asked.mobile,
            asked.email,
            asked.consent_words,
            stamp(now),
        ],
    )
    return read_application(saved)


def save_callback(
    db: sqlite3.Connection, call_id: str, asked: CallbackRequest, now: dt.datetime
) -> Callback:
    """Book a call from the cards team, or change the one booked on this call."""
    starts_at = dt.datetime.combine(asked.date, asked.time, now.tzinfo)
    [saved] = db.execute(
        "INSERT INTO callbacks "
        "(call_id, full_name, mobile, starts_at, topic, consent_words, "
        "consented_at) VALUES (?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT (call_id) DO UPDATE SET full_name = excluded.full_name, "
        "mobile = excluded.mobile, starts_at = excluded.starts_at, "
        "topic = excluded.topic, consent_words = excluded.consent_words, "
        "consented_at = excluded.consented_at RETURNING *",
        [
            call_id,
            asked.full_name,
            asked.mobile,
            stamp(starts_at),
            asked.topic,
            asked.consent_words,
            stamp(now),
        ],
    )
    return read_callback(saved)
