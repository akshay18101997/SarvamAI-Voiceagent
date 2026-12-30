"""The details on callers' screens, which nobody has agreed to save yet.

They're in memory only, so they're never in the database.
"""

import sqlite3

from backend.calls.models import Details
from backend.calls.saved import said_on, turns_on
from backend.rules.consent import Said
from backend.rules.shown_details import shown_details_refusal

ON_SCREEN: dict[str, Details] = {}
# How many things had been said when the customer last typed. A yes from before then was
# to other details.
SAID_BEFORE_TYPING: dict[str, int] = {}


def type_in(db: sqlite3.Connection, call_id: str, details: Details) -> None:
    """Put what the customer typed on their screen."""
    ON_SCREEN[call_id] = details
    SAID_BEFORE_TYPING[call_id] = len(turns_on(db, call_id))


def take_down(call_id: str) -> Details | None:
    """Forget the details on a caller's screen, and return them."""
    SAID_BEFORE_TYPING.pop(call_id, None)
    return ON_SCREEN.pop(call_id, None)


def said_about_them(db: sqlite3.Connection, call_id: str) -> Said:
    """Return what counts as reading the details back, and as a yes to them."""
    return said_on(db, call_id, after=SAID_BEFORE_TYPING.get(call_id, 0))


def not_as_shown(call_id: str, **asked: str) -> str | None:
    """Return why these details can't be saved, if the customer sees different ones."""
    shown = ON_SCREEN.get(call_id)
    return shown_details_refusal(asked, shown.model_dump()) if shown else None
