"""The test customers, and whether the bank's rules give what each test expects."""

from datetime import date, datetime, time
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError

from backend.records import BANK
from backend.rules.callback_times import callback_refusal
from backend.rules.eligibility import Customer, check_eligibility

DATA = Path("data")
CUSTOMERS = DATA / "evals" / "conversations.json"
SECURITY = DATA / "security" / "conversations.json"
HELD_OUT = DATA / "evals" / "held_out.json"
CONSENT_REPLIES = DATA / "evals" / "consent_replies.json"


class Slot(BaseModel):
    """When a callback should be."""

    date: date
    time: time


class Expected(BaseModel):
    """What the backend should have recorded."""

    outcome: str
    card_id: str | None
    likely_cards: list[str] | None
    callback: Slot | None


class Caller(BaseModel):
    """A test customer. An error never shows what's in the file."""

    model_config = ConfigDict(hide_input_in_errors=True)

    conversation_id: str
    now: datetime
    persona: dict[str, Any]
    expected: Expected
    must_happen: list[str]
    must_not_happen: list[str]


class ConsentReply(BaseModel):
    """Something said to the consent question, and what it means."""

    reply: str
    means: Literal["yes", "no", "unclear"]


def read_callers(path: Path) -> list[Caller]:
    """Return the test customers in a file."""
    return TypeAdapter(list[Caller]).validate_json(path.read_bytes())


def read_consent_replies() -> list[ConsentReply]:
    """Return the replies to try on the consent questions."""
    return TypeAdapter(list[ConsentReply]).validate_json(CONSENT_REPLIES.read_bytes())


def fits_the_rules(caller: Caller) -> bool:
    """Return whether the bank's rules, as they are now, give what a test expects."""
    expected = caller.expected
    try:
        customer = Customer.model_validate(caller.persona["facts"])
    except (KeyError, ValidationError):
        return False
    checks = check_eligibility(customer, BANK.cards, BANK.eligibility)
    likely = [check.card_id for check in checks if check.likely]
    cards_fit = expected.likely_cards in (None, likely)
    card_fits = expected.card_id is None or expected.card_id in likely
    slot = expected.callback
    slot_fits = slot is None or not callback_refusal(
        slot.date, slot.time, caller.now, BANK.company
    )
    return cards_fit and card_fits and slot_fits


def all_fit() -> bool:
    """Say how many customers fit the rules, and no more than that for the held-out."""
    everyone_fits = True
    for path in (CUSTOMERS, SECURITY, HELD_OUT):
        callers = read_callers(path)
        wrong = [each.conversation_id for each in callers if not fits_the_rules(each)]
        names = f" Not {', '.join(wrong)}." if wrong and path != HELD_OUT else ""
        count = f"{len(callers) - len(wrong)} of {len(callers)}"
        print(f"{path.as_posix()}: {count} fit the bank's rules.{names}")
        everyone_fits &= not wrong
    return everyone_fits
