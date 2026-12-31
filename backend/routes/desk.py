"""What the cards team can read about calls."""

import json
import sqlite3

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from backend.calls import saved
from backend.calls.comparison import values_on
from backend.calls.ending import open_calls
from backend.calls.figures import check_figures
from backend.calls.models import Application, Callback, Outcome, Status, ValueOfCards
from backend.keys import desk_only
from backend.records import BANK, CARDS
from backend.rules.eligibility import CardCheck, Customer


class CallSummary(BaseModel):
    """One line in the team's list of calls."""

    call_id: str
    status: Status
    outcome: Outcome | None
    created_at: str
    started_at: str | None
    ended_at: str | None
    card: str | None
    references: list[str]
    figures_to_check: list[str]


class TurnRecord(BaseModel):
    """One thing said on a call."""

    speaker: str
    text: str
    wait_seconds: float | None
    said_at: str


class EligibilityRecord(BaseModel):
    """One eligibility check on a call."""

    customer: Customer
    result: list[CardCheck]
    checked_at: str


class KeyFactsRecord(BaseModel):
    """A card whose key facts were read right through."""

    card_id: str
    read_at: str


class CallRecord(CallSummary):
    """One call in full."""

    turns: list[TurnRecord]
    words_to_copy: list[str] | None
    eligibility_checks: list[EligibilityRecord]
    key_facts_read: list[KeyFactsRecord]
    application: Application | None
    callback: Callback | None
    card_names: dict[str, str]


class Instructions(BaseModel):
    """What Lakshmi is told to do."""

    instructions: str


router = APIRouter(prefix="/api/desk", dependencies=[Depends(desk_only)])

# One call, or every call when the id is null. The card is the one applied for, or else
# the last one on the caller's screen.
CALLS = """
SELECT calls.*, application_id, callback_id,
    coalesce(applications.card_id, calls.card_id) AS about
FROM calls
LEFT JOIN applications USING (call_id)
LEFT JOIN callbacks USING (call_id)
WHERE calls.call_id = coalesce(?, calls.call_id)
ORDER BY calls.created_at DESC, calls.rowid DESC
"""


def read_summary(
    row: sqlite3.Row, turns: list[sqlite3.Row], values: list[ValueOfCards]
) -> CallSummary:
    """Return a call as the list shows it, with what she said that has no source."""
    references = []
    if row["application_id"]:
        references.append(saved.application_reference(row["application_id"]))
    if row["callback_id"]:
        references.append(saved.callback_reference(row["callback_id"]))
    card = CARDS.get(row["about"])
    return CallSummary(
        **dict(row),
        card=card.name if card else None,
        references=references,
        figures_to_check=check_figures(turns, values).sentences,
    )


def checks_on(db: sqlite3.Connection, call_id: str) -> list[EligibilityRecord]:
    """Return every eligibility check on a call, oldest first."""
    rows = db.execute(
        "SELECT * FROM eligibility_checks WHERE call_id = ? ORDER BY check_id",
        [call_id],
    )
    return [
        EligibilityRecord(
            customer=Customer.model_validate_json(row["customer"]),
            result=saved.CHECKS.validate_json(row["result"]),
            checked_at=row["checked_at"],
        )
        for row in rows
    ]


def words_to_copy(db: sqlite3.Connection, call_id: str) -> list[str] | None:
    """Return each turn without the customer's details, once the call has ended."""
    row = db.execute(
        "SELECT words FROM words_to_copy WHERE call_id = ?", [call_id]
    ).fetchone()
    return json.loads(row["words"]) if row else None


@router.get("/calls", operation_id="list_calls")
def list_calls() -> list[CallSummary]:
    """List every call, newest first."""
    with open_calls() as (db, _):
        calls = [
            (row, saved.turns_on(db, row["call_id"]), values_on(db, row["call_id"]))
            for row in db.execute(CALLS, [None])
        ]
    return [read_summary(row, turns, values) for row, turns, values in calls]


@router.get("/calls/{call_id}", operation_id="get_call_record")
def get_call_record(call_id: str) -> CallRecord:
    """Return one call in full."""
    with open_calls() as (db, _):
        saved.find(db, call_id)
        call = db.execute(CALLS, [call_id]).fetchone()
        turns = saved.turns_on(db, call_id)
        return CallRecord(
            **read_summary(call, turns, values_on(db, call_id)).model_dump(),
            turns=[TurnRecord(**dict(row)) for row in turns],
            words_to_copy=words_to_copy(db, call_id),
            eligibility_checks=checks_on(db, call_id),
            key_facts_read=[
                KeyFactsRecord(**dict(row))
                for row in saved.key_facts_heard(db, call_id)
            ],
            application=saved.application_on(db, call_id),
            callback=saved.callback_on(db, call_id),
            card_names={card_id: card.name for card_id, card in CARDS.items()},
        )


@router.get("/instructions", operation_id="get_instructions")
def get_instructions() -> Instructions:
    """Return Lakshmi's instructions."""
    return Instructions(instructions=BANK.instructions)
