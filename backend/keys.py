"""The keys that let Lakshmi and the team in."""

import os
from math import ceil
from secrets import compare_digest
from time import monotonic

from fastapi import HTTPException, Request

from backend.visitors import scrambled_address

FREE_TRIES = 5
FIRST_WAIT = 30
LONGEST_WAIT = 15 * 60
# How many wrong passcodes in a row each visitor has sent, and when they can try again.
# It's in memory only, which works while there's one backend process.
WRONG: dict[str, tuple[int, float]] = {}


def has_key(request: Request, header: str, setting: str) -> bool:
    """Return whether a request's header holds the key in that setting."""
    key = os.getenv(setting)
    sent = request.headers.get(header, "")
    return bool(key) and compare_digest(sent.encode(), key.encode())


def agent_only(request: Request) -> None:
    """Let Lakshmi in, and nobody else."""
    if not has_key(request, "X-Agent-Key", "AGENT_API_KEY"):
        raise HTTPException(401, "Only Lakshmi can use this, with the agent key.")


def desk_only(request: Request) -> None:
    """Let the cards team in, and nobody else.

    After a few wrong passcodes in a row, each one makes the visitor wait twice as long.
    The right passcode has to wait too, or guessing wouldn't be any slower.
    """
    visitor, now = scrambled_address(request), monotonic()
    wrong, open_again = WRONG.get(visitor, (0, 0.0))
    if now < open_again:
        minutes = ceil((open_again - now) / 60)
        raise HTTPException(
            429,
            "Too many wrong passcodes. Try again in "
            f"{minutes} {'minute' if minutes == 1 else 'minutes'}.",
        )
    if has_key(request, "X-Desk-Passcode", "DESK_PASSCODE"):
        WRONG.pop(visitor, None)
        return
    if request.headers.get("X-Desk-Passcode"):
        note_wrong_passcode(visitor, wrong + 1, now)
    raise HTTPException(
        401, "This page is for the cards team. Please enter the team's passcode."
    )


def note_wrong_passcode(visitor: str, wrong: int, now: float) -> None:
    """Count a wrong passcode, and forget the visitors who gave up long ago."""
    for other, (_, open_again) in list(WRONG.items()):
        if now > open_again + LONGEST_WAIT:
            WRONG.pop(other, None)
    extra = wrong - FREE_TRIES
    wait = min(FIRST_WAIT * 2**extra, LONGEST_WAIT) if extra >= 0 else 0
    WRONG[visitor] = (wrong, now + wait)
