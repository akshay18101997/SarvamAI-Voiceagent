"""What Lakshmi's tools tell Claude once they're done."""

from datetime import datetime
from typing import Any

DETAILS_SHOWN = (
    "They're on the customer's screen, and nothing is saved yet. "
    "Now read them all back, and ask whether they're right."
)
KEY_FACTS_CUT_SHORT = (
    "The customer interrupted, so the key facts don't count as read. "
    "Answer them, then offer to read the key facts again."
)
GOODBYE_CUT_SHORT = (
    "The customer spoke before the goodbye finished. Carry on with the call."
)


def refused(why: str) -> str:
    """Pass on why the backend refused."""
    return (
        "Refused, and nothing was saved. Tell the customer why, "
        f"and what to do next: {why}"
    )


def card_shown(name: str) -> str:
    """Say which card is on the screen."""
    return f"The {name} card is on the customer's screen."


def cards_checked(checks: list[dict[str, Any]], names: dict[str, str]) -> str:
    """Give each card a line of its own, with the reason if it isn't likely."""
    return "\n".join(
        f"{names[check['card_id']]}: "
        + ("likely" if check["likely"] else f"not at the moment. {check['reason']}")
        for check in checks
    )


def key_facts_read(script: str) -> str:
    """Tell Claude what was said, because it didn't see it."""
    return (
        f"You have just read this aloud: {script}\n"
        "Don't repeat any of it. Just ask whether they'd like to apply."
    )


def application_saved(saved: dict[str, Any]) -> str:
    """Give the reference, without promising a card."""
    return (
        f"Saved with the reference {saved['reference']}. "
        "It's a request, and the bank decides on it later."
    )


def callback_booked(saved: dict[str, Any]) -> str:
    """Give the reference, the day and the time."""
    starts_at = datetime.fromisoformat(saved["starts_at"])
    return (
        f"Booked with the reference {saved['reference']}, "
        f"for {starts_at:%A %d %B at %I:%M %p} India time."
    )
