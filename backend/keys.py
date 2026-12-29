"""The keys that let Lakshmi and the team in."""

import os
from secrets import compare_digest

from fastapi import HTTPException, Request


def check_key(request: Request, header: str, setting: str, refusal: str) -> None:
    """Refuse a request unless its header holds the key in that setting."""
    key = os.getenv(setting)
    sent = request.headers.get(header, "")
    if not key or not compare_digest(sent.encode(), key.encode()):
        raise HTTPException(401, refusal)


def agent_only(request: Request) -> None:
    """Let Lakshmi in, and nobody else."""
    refusal = "Only Lakshmi can use this, with the agent key."
    check_key(request, "X-Agent-Key", "AGENT_API_KEY", refusal)


def desk_only(request: Request) -> None:
    """Let the cards team in, and nobody else."""
    refusal = "This page is for the cards team. Please enter the team's passcode."
    check_key(request, "X-Desk-Passcode", "DESK_PASSCODE", refusal)
