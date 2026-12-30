"""The details on callers' screens, which nobody has agreed to save yet.

They're in memory only, so they're never in the database.
"""

import sqlite3
from dataclasses import dataclass

from backend.calls.models import Details
from backend.calls.saved import application_on, find, key_facts_heard, said_on, turns_on
from backend.rules.consent import Said, were_read_back
from backend.rules.shown_details import shown_details_refusal


@dataclass
class OnScreen:
    """What one caller sees, and what they saw before it changed."""

    details: Details
    typed: bool
    said_before: int  # How many things. A yes from before then was to something else.
    earlier: list[Details]


ON_SCREEN: dict[str, OnScreen] = {}
# Each one has to be hidden in the whole call as it ends, so there can't be thousands.
MOST_CHANGES = 20


def put_up(
    db: sqlite3.Connection, call_id: str, details: Details, *, typed: bool
) -> None:
    """Put details on a caller's screen, where they need a yes of their own."""
    before = ON_SCREEN.get(call_id)
    ON_SCREEN[call_id] = OnScreen(
        details,
        typed,
        said_before=len(turns_on(db, call_id)),
        earlier=[*before.earlier, before.details] if before else [],
    )


def type_in(db: sqlite3.Connection, call_id: str, details: Details) -> str | None:
    """Put what the customer typed on their screen, or return why it can't go there."""
    shown = ON_SCREEN.get(call_id)
    if shown and len(shown.earlier) >= MOST_CHANGES:
        return "These have changed too many times. Please tell Lakshmi instead."
    put_up(db, call_id, details, typed=True)
    return None


def write_down(db: sqlite3.Connection, call_id: str, details: Details) -> str | None:
    """Put what Lakshmi heard on the screen, or return why it can't go there.

    What the customer typed stays until she has read it back, because she may have
    misheard them before they typed it. She can still add an email they left out.
    """
    shown = ON_SCREEN.get(call_id)
    if not shown:
        put_up(db, call_id, details, typed=False)
        return None
    different = shown_details_refusal(details.model_dump(), shown.details.model_dump())
    if not different:
        return None
    said = said_about_them(db, call_id).by_lakshmi
    unheard = shown.typed and not were_read_back(shown.details.read_aloud(), said)
    if unheard and not shown.details.only_lacks_an_email(details):
        return different
    put_up(db, call_id, details, typed=unheard)
    return None


def forget(call_id: str) -> list[Details]:
    """Clear a caller's screen, and return everything that has been on it."""
    shown = ON_SCREEN.pop(call_id, None)
    return [*shown.earlier, shown.details] if shown else []


def said_about_them(db: sqlite3.Connection, call_id: str) -> Said:
    """Return what counts as reading the details back, and as a yes to them."""
    shown = ON_SCREEN.get(call_id)
    return said_on(db, call_id, after=shown.said_before if shown else 0)


def not_as_shown(call_id: str, **asked: str) -> str | None:
    """Return why these details can't be saved, if the customer sees different ones."""
    shown = ON_SCREEN.get(call_id)
    return shown_details_refusal(asked, shown.details.model_dump()) if shown else None


def nothing_shown(call_id: str) -> str | None:
    """Return why nothing can be saved, if the customer can't see any details."""
    if call_id in ON_SCREEN:
        return None
    return (
        "Your details have to be on your screen before I save anything. "
        "I'll put them there now, so please check them."
    )


def can_type(db: sqlite3.Connection, call_id: str) -> bool:
    """Return whether Lakshmi needs a customer's details, and hasn't used them yet."""
    needed = call_id in ON_SCREEN or key_facts_heard(db, call_id)
    in_progress = find(db, call_id)["status"] == "in_progress"
    return in_progress and bool(needed) and not application_on(db, call_id)
