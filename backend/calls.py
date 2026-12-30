"""What a call can save, and the rules it has to meet first."""

import datetime as dt
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import (
    AfterValidator,
    BaseModel,
    StrictBool,
    StringConstraints,
    TypeAdapter,
)

from backend import privacy, records, rules
from backend.database import transaction
from backend.keys import agent_only

BANK = records.load()
CARDS = {card.card_id: card for card in BANK.cards}
CHECKS = TypeAdapter(list[rules.CardCheck])
SAVED_ON_A_CALL = [
    "turns",
    "eligibility_checks",
    "key_facts_read",
    "applications",
    "callbacks",
]

Status = Literal["waiting", "in_progress", "ended"]
Outcome = Literal[
    "application",
    "callback",
    "not_interested",
    "not_eligible",
    "question_answered",
    "stopped",
    "no_outcome",
]


def known_card(card_id: str) -> str:
    """Return a card's id, or say which cards there are."""
    if card_id not in CARDS:
        raise ValueError(f"I don't know that card. Our cards are {', '.join(CARDS)}.")
    return card_id


CardId = Annotated[str, AfterValidator(known_card)]
Mobile = Annotated[str, AfterValidator(rules.indian_mobile)]
Email = Annotated[str, AfterValidator(rules.email_address)]
FreeText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1),
    AfterValidator(rules.mask),
]
Quote = Annotated[str, AfterValidator(rules.mask)]


class Turn(BaseModel):
    """One thing said, and how long the customer waited to hear it.

    Its place is how many things were said before it.
    """

    place: int
    speaker: Literal["caller", "lakshmi"]
    text: FreeText
    wait_seconds: float | None


class CardChoice(BaseModel):
    """The card Lakshmi is talking about."""

    card_id: CardId


class Details(BaseModel):
    """The details Lakshmi has taken down. A callback doesn't need an email."""

    full_name: FreeText
    mobile: Mobile
    email: Email | None


# Details on callers' screens that nobody has agreed to save, so never in the database.
ON_SCREEN: dict[str, Details] = {}


class ApplicationRequest(BaseModel):
    """What a customer gives to ask for a card."""

    card_id: CardId
    full_name: FreeText
    mobile: Mobile
    email: Email
    consent: StrictBool
    consent_words: Quote


class Application(BaseModel):
    """A customer's request for a card. The bank decides on it later."""

    reference: str
    card_id: str
    full_name: str
    mobile: str
    email: str
    consent_words: str
    consented_at: str


class CallbackRequest(BaseModel):
    """What a customer gives to be called back, at a date and time in India."""

    full_name: FreeText
    mobile: Mobile
    date: dt.date
    time: dt.time
    topic: FreeText
    consent: StrictBool
    consent_words: Quote


class Callback(BaseModel):
    """A booked call from the cards team."""

    reference: str
    full_name: str
    mobile: str
    starts_at: str
    topic: str
    consent_words: str
    consented_at: str


class Ending(BaseModel):
    """How a call ended. The outcome is null when the caller hung up."""

    outcome: Outcome | None


class CallView(BaseModel):
    """What the caller's own page shows."""

    status: Status
    card: records.Card | None
    details: Details | None
    application: Application | None
    application_card: records.Card | None
    callback: Callback | None
    bank: records.Company


def stamp(at: dt.datetime) -> str:
    """Return a time as it's saved, such as 2027-01-11T10:00:00+05:30."""
    return at.isoformat(timespec="seconds")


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


def latest_check(db: sqlite3.Connection, call_id: str) -> list[rules.CardCheck]:
    """Return the last eligibility check on a call, or nothing if there wasn't one."""
    row = db.execute(
        "SELECT result FROM eligibility_checks WHERE call_id = ? "
        "ORDER BY check_id DESC LIMIT 1",
        [call_id],
    ).fetchone()
    return CHECKS.validate_json(row["result"]) if row else []


def no_card_is_likely(db: sqlite3.Connection, call_id: str) -> bool:
    """Return whether the last eligibility check found no card at all."""
    checks = latest_check(db, call_id)
    return bool(checks) and not any(check.likely for check in checks)


def forget_customer(
    db: sqlite3.Connection, call_id: str, details: Details | None
) -> None:
    """Hide who the customer is in what was said on a call."""
    turns = db.execute(
        "SELECT turn_id, speaker, text FROM turns WHERE call_id = ? ORDER BY turn_id",
        [call_id],
    ).fetchall()
    said = [(turn["speaker"], turn["text"]) for turn in turns]
    kept = (
        privacy.hide_customer(
            said, details.full_name, details.mobile, details.email or ""
        )
        if details
        else privacy.hide_customer(said)
    )
    db.executemany(
        "UPDATE turns SET text = ? WHERE turn_id = ?",
        [(text, turn["turn_id"]) for text, turn in zip(kept, turns, strict=True)],
    )


def finish(
    db: sqlite3.Connection, call_id: str, outcome: Outcome | None, at: dt.datetime
) -> None:
    """End a call. What was saved and checked counts for more than what Lakshmi says.

    A customer who agreed to nothing can't be found in the call's words afterwards.
    """
    details = ON_SCREEN.pop(call_id, None)
    if application_on(db, call_id):
        outcome = "application"
    elif callback_on(db, call_id):
        outcome = "callback"
    else:
        forget_customer(db, call_id, details)
        if no_card_is_likely(db, call_id):
            outcome = "not_eligible"
        elif outcome in (None, "application", "callback"):
            outcome = "no_outcome"
    db.execute(
        "UPDATE calls SET status = 'ended', outcome = ?, ended_at = ? "
        "WHERE call_id = ?",
        [outcome, stamp(at), call_id],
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
            [status, stamp(now - allowed)],
        ).fetchall()
        for call in abandoned:
            since = dt.datetime.fromisoformat(call["since"])
            finish(db, call["call_id"], None, since + allowed)


def forget_old_calls(db: sqlite3.Connection, now: dt.datetime) -> None:
    """Delete everything about the calls made too long ago to keep."""
    oldest = stamp(now - dt.timedelta(days=BANK.company.calls.keep_days))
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
    with transaction() as db:
        now = rules.now(BANK.company)
        forget_old_calls(db, now)
        end_abandoned_calls(db, now)
        yield db, now


def delete_old_calls() -> None:
    """Delete the calls that are too old to keep."""
    with open_calls():
        pass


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


def add_call(call_id: str, visitor: str) -> None:
    """Save a new call, unless there are too many already."""
    limits = BANK.company.calls
    with open_calls() as (db, now):
        [today] = db.execute(
            "SELECT count(*) FROM calls WHERE created_at >= ?",
            [stamp(now.replace(hour=0, minute=0, second=0, microsecond=0))],
        ).fetchone()
        if today >= limits.max_per_day:
            raise HTTPException(
                429,
                "Lakshmi has taken all the calls she can today. "
                "Please come back tomorrow.",
            )
        [made] = db.execute(
            "SELECT count(*) FROM calls WHERE visitor = ? AND created_at > ?",
            [visitor, stamp(now - dt.timedelta(hours=1))],
        ).fetchone()
        if made >= limits.max_per_visitor_per_hour:
            raise HTTPException(
                429,
                f"You've made {made} calls in the past hour, which is the most we can "
                "take from one visitor. Please try again later.",
            )
        [running] = db.execute(
            "SELECT count(*) FROM calls WHERE status != 'ended'"
        ).fetchone()
        if running >= limits.max_at_once:
            raise HTTPException(
                429,
                "All our lines are busy right now. Please try again in a few minutes.",
            )
        db.execute(
            "INSERT INTO calls (call_id, visitor, status, created_at) "
            "VALUES (?, ?, 'waiting', ?)",
            [call_id, visitor, stamp(now)],
        )


def view(call_id: str) -> CallView:
    """Return what the caller's page shows."""
    with open_calls() as (db, _):
        call = find(db, call_id)
        application = application_on(db, call_id)
        return CallView(
            status=call["status"],
            card=CARDS.get(call["card_id"]),
            details=ON_SCREEN.get(call_id),
            application=application,
            application_card=CARDS[application.card_id] if application else None,
            callback=callback_on(db, call_id),
            bank=BANK.company,
        )


def said_by(db: sqlite3.Connection, call_id: str, speaker: str) -> list[str]:
    """Return everything one speaker has said on a call."""
    turns = db.execute(
        "SELECT text FROM turns WHERE call_id = ? AND speaker = ? ORDER BY turn_id",
        [call_id, speaker],
    )
    return [turn["text"] for turn in turns]


def consent_refusal(
    db: sqlite3.Connection,
    call_id: str,
    asked: ApplicationRequest | CallbackRequest,
    question: str,
) -> str | None:
    """Return what's missing before these details can be saved, for Lakshmi to say.

    She has to have read them back, and the customer has to have said yes, in words
    they really said on this call.
    """
    details = [asked.full_name, asked.mobile.removeprefix("+91 ")]
    if isinstance(asked, ApplicationRequest):
        details.append(asked.email)
    if not rules.were_read_back(details, said_by(db, call_id, "lakshmi")):
        return (
            "I need to check your details with you first. "
            f"I have {', '.join(details[:-1])} and {details[-1]}. Is that right?"
        )
    if not asked.consent or not rules.were_said(
        asked.consent_words, said_by(db, call_id, "caller")
    ):
        return f"I need a clear yes before I save anything. {question}"
    return None


def either(names: list[str]) -> str:
    """Return names as someone would say them, such as Everyday, Family or Steady."""
    *others, last = names
    return f"{', '.join(others)} or {last}" if others else last


def application_refusal(
    db: sqlite3.Connection, call_id: str, asked: ApplicationRequest
) -> str | None:
    """Return what's missing before an application can start, for Lakshmi to say."""
    card = CARDS[asked.card_id]
    if saved := application_on(db, call_id):
        return (
            f"You already have an application from this call, {saved.reference}. "
            "If you'd like another card too, I can book a callback."
        )
    checks = {check.card_id: check for check in latest_check(db, call_id)}
    if not checks:
        return (
            "I haven't checked which cards you're likely to get yet. "
            "Can I ask about your age, your work and your income first?"
        )
    if not checks[card.card_id].likely:
        likely = [
            CARDS[each].name.split()[-1]
            for each, check in checks.items()
            if check.likely
        ]
        instead = (
            f"You could look at {either(likely)} instead."
            if likely
            else "I can book a callback from our cards team instead."
        )
        return (
            f"You aren't likely to get the {card.name} card. "
            f"{checks[card.card_id].reason} {instead}"
        )
    heard = db.execute(
        "SELECT 1 FROM key_facts_read WHERE call_id = ? AND card_id = ?",
        [call_id, card.card_id],
    ).fetchone()
    if not heard:
        return (
            f"You haven't heard all the key facts for the {card.name} card yet. "
            "I need to read them right through before we start."
        )
    return consent_refusal(db, call_id, asked, BANK.scripts.application_consent)


def callback_refusal(
    db: sqlite3.Connection, call_id: str, asked: CallbackRequest, now: dt.datetime
) -> str | None:
    """Return why a callback can't be booked, for Lakshmi to say."""
    if refusal := rules.callback_refusal(asked.date, asked.time, now, BANK.company):
        return refusal
    return consent_refusal(db, call_id, asked, BANK.scripts.callback_consent)


router = APIRouter(prefix="/api/calls/{call_id}", dependencies=[Depends(agent_only)])


@router.post("/start", operation_id="start_call", status_code=204)
def start_call(call_id: str) -> None:
    """Mark the call in progress."""
    with open_calls() as (db, now):
        refuse_if_ended(find(db, call_id))
        db.execute(
            "UPDATE calls SET status = 'in_progress', started_at = ? "
            "WHERE call_id = ? AND status = 'waiting'",
            [stamp(now), call_id],
        )


@router.post("/turns", operation_id="add_turn", status_code=204)
def add_turn(call_id: str, turn: Turn) -> None:
    """Save one thing said, with any private numbers hidden."""
    with open_calls() as (db, now):
        check_in_progress(db, call_id)
        earlier = db.execute(
            "SELECT turn_id, speaker, text FROM turns WHERE call_id = ? "
            "ORDER BY turn_id",
            [call_id],
        ).fetchall()
        if turn.place < len(earlier):
            return  # It's here already, and Lakshmi never got the answer.
        *hidden, text = rules.mask_split(
            [(each["speaker"], each["text"]) for each in earlier]
            + [(turn.speaker, turn.text)]
        )
        for each, masked in zip(earlier, hidden, strict=True):
            if masked != each["text"]:
                db.execute(
                    "UPDATE turns SET text = ? WHERE turn_id = ?",
                    [masked, each["turn_id"]],
                )
        db.execute(
            "INSERT INTO turns (call_id, speaker, text, wait_seconds, said_at) "
            "VALUES (?, ?, ?, ?, ?)",
            [call_id, turn.speaker, text, turn.wait_seconds, stamp(now)],
        )


@router.post("/card", operation_id="show_card", status_code=204)
def show_card(call_id: str, choice: CardChoice) -> None:
    """Put a card on the caller's screen."""
    with open_calls() as (db, _):
        check_in_progress(db, call_id)
        db.execute(
            "UPDATE calls SET card_id = ? WHERE call_id = ?", [choice.card_id, call_id]
        )


@router.post("/details", operation_id="show_details", status_code=204)
def show_details(call_id: str, details: Details) -> None:
    """Put the customer's details on their screen to check, without saving them."""
    with open_calls() as (db, _):
        check_in_progress(db, call_id)
        ON_SCREEN[call_id] = details


@router.post("/eligibility", operation_id="check_eligibility")
def check_eligibility(call_id: str, customer: rules.Customer) -> list[rules.CardCheck]:
    """Say which cards the customer is likely to get, and why not the others."""
    checks = rules.check_eligibility(customer, BANK.cards, BANK.eligibility)
    with open_calls() as (db, now):
        check_in_progress(db, call_id)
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
    return checks


@router.post("/key-facts", operation_id="record_key_facts", status_code=204)
def record_key_facts(call_id: str, choice: CardChoice) -> None:
    """Record that a card's key facts were read right through."""
    with open_calls() as (db, now):
        check_in_progress(db, call_id)
        db.execute(
            "INSERT OR REPLACE INTO key_facts_read (call_id, card_id, read_at) "
            "VALUES (?, ?, ?)",
            [call_id, choice.card_id, stamp(now)],
        )


@router.post("/application", operation_id="start_application")
def start_application(call_id: str, asked: ApplicationRequest) -> Application:
    """Save a customer's request for a card, which the bank decides on later."""
    with open_calls() as (db, now):
        check_in_progress(db, call_id)
        if refusal := application_refusal(db, call_id, asked):
            raise HTTPException(409, refusal)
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


@router.post("/callback", operation_id="schedule_callback")
def schedule_callback(call_id: str, asked: CallbackRequest) -> Callback:
    """Book a call from the cards team, or change the one booked on this call."""
    with open_calls() as (db, now):
        check_in_progress(db, call_id)
        if refusal := callback_refusal(db, call_id, asked, now):
            raise HTTPException(409, refusal)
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


@router.post("/end", operation_id="end_call", status_code=204)
def end_call(call_id: str, ending: Ending) -> None:
    """End the call, or do nothing if it has already ended."""
    with open_calls() as (db, now):
        if find(db, call_id)["status"] != "ended":
            finish(db, call_id, ending.outcome, now)
