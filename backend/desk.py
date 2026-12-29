"""What the cards team can read about calls."""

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


class Instructions(BaseModel):
    """What Lakshmi is told to do."""

    instructions: str


router = APIRouter(prefix="/api/desk", dependencies=[Depends(desk_only)])


@router.get("/calls", operation_id="list_calls")
def list_calls() -> list[CallSummary]:
    """List every call, newest first."""
    with calls.open_calls() as (db, _):
        rows = db.execute("SELECT * FROM calls ORDER BY created_at DESC, rowid DESC")
        return [CallSummary(**dict(row)) for row in rows]


@router.get("/calls/{call_id}", operation_id="get_call_record")
def get_call_record(call_id: str) -> CallRecord:
    """Return one call in full."""
    with calls.open_calls() as (db, _):
        call = calls.find(db, call_id)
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
            **dict(call),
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
        )


@router.get("/instructions", operation_id="get_instructions")
def get_instructions() -> Instructions:
    """Return Lakshmi's instructions."""
    return Instructions(instructions=calls.BANK.instructions)
