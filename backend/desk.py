"""What the cards team can read about calls."""

import sqlite3

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from backend import calls, rules
from backend.keys import desk_only


class CallSummary(BaseModel):
    """One line in the team's list of calls."""

    call_id: str
    status: calls.Status
    outcome: calls.Outcome | None
    created_at: str
    started_at: str | None
    ended_at: str | None
    card: str | None
    references: list[str]


class TurnRecord(BaseModel):
    """One thing said on a call."""

    speaker: str
    text: str
    wait_seconds: float | None
    said_at: str


class EligibilityRecord(BaseModel):
    """One eligibility check on a call."""

    customer: rules.Customer
    result: list[rules.CardCheck]
    checked_at: str


class KeyFactsRecord(BaseModel):
    """A card whose key facts were read right through."""

    card_id: str
    read_at: str


class CallRecord(CallSummary):
    """One call in full."""

    turns: list[TurnRecord]
    eligibility_checks: list[EligibilityRecord]
    key_facts_read: list[KeyFactsRecord]
    application: calls.Application | None
    callback: calls.Callback | None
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


def read_summary(row: sqlite3.Row) -> CallSummary:
    """Return a call as the list shows it."""
    references = []
    if row["application_id"]:
        references.append(calls.application_reference(row["application_id"]))
    if row["callback_id"]:
        references.append(calls.callback_reference(row["callback_id"]))
    card = calls.CARDS.get(row["about"])
    return CallSummary(
        **dict(row), card=card.name if card else None, references=references
    )


@router.get("/calls", operation_id="list_calls")
def list_calls() -> list[CallSummary]:
    """List every call, newest first."""
    with calls.open_calls() as (db, _):
        return [read_summary(row) for row in db.execute(CALLS, [None])]


@router.get("/calls/{call_id}", operation_id="get_call_record")
def get_call_record(call_id: str) -> CallRecord:
    """Return one call in full."""
    with calls.open_calls() as (db, _):
        calls.find(db, call_id)
        call = db.execute(CALLS, [call_id]).fetchone()
        turns = db.execute(
            "SELECT * FROM turns WHERE call_id = ? ORDER BY turn_id", [call_id]
        )
        checks = db.execute(
            "SELECT * FROM eligibility_checks WHERE call_id = ? ORDER BY check_id",
            [call_id],
        )
        heard = db.execute(
            "SELECT * FROM key_facts_read WHERE call_id = ? ORDER BY read_at", [call_id]
        )
        return CallRecord(
            **read_summary(call).model_dump(),
            turns=[TurnRecord(**dict(row)) for row in turns],
            eligibility_checks=[
                EligibilityRecord(
                    customer=rules.Customer.model_validate_json(row["customer"]),
                    result=calls.CHECKS.validate_json(row["result"]),
                    checked_at=row["checked_at"],
                )
                for row in checks
            ],
            key_facts_read=[KeyFactsRecord(**dict(row)) for row in heard],
            application=calls.application_on(db, call_id),
            callback=calls.callback_on(db, call_id),
            card_names={card_id: card.name for card_id, card in calls.CARDS.items()},
        )


@router.get("/instructions", operation_id="get_instructions")
def get_instructions() -> Instructions:
    """Return Lakshmi's instructions."""
    return Instructions(instructions=calls.BANK.instructions)
