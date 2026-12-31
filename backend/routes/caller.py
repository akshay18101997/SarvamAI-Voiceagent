"""What the caller's own page uses."""

import os
from datetime import timedelta
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from livekit import api
from pydantic import BaseModel

from backend.calls.comparison import comparison_on
from backend.calls.ending import open_calls
from backend.calls.limits import add_call
from backend.calls.models import (
    Application,
    Callback,
    Details,
    Status,
    ValueOfCards,
)
from backend.calls.on_screen import ON_SCREEN, can_type, type_in
from backend.calls.saved import (
    application_on,
    callback_on,
    check_in_progress,
    find,
)
from backend.records import BANK, CARDS, Card, Company
from backend.visitors import scrambled_address

router = APIRouter(prefix="/api/calls")


class Call(BaseModel):
    """What the caller's browser needs to join a call."""

    call_id: str
    server_url: str
    participant_token: str


class CallView(BaseModel):
    """What the caller's own page shows."""

    status: Status
    broke_down: bool
    card: Card | None
    comparison: ValueOfCards | None
    details: Details | None
    can_type_details: bool
    application: Application | None
    application_card: Card | None
    callback: Callback | None
    bank: Company


def agent_name() -> str:
    """Return the name to ask for Lakshmi by.

    The online Lakshmi has a name of her own, so she never answers a call from someone's
    computer, and theirs never answers one from the public page.
    """
    return os.getenv("LAKSHMI_NAME") or "lakshmi"


def caller_token(call_id: str) -> str:
    """Return a token that lets the caller join, and sends for Lakshmi when they do."""
    lakshmi = api.RoomAgentDispatch(agent_name=agent_name())
    return (
        api.AccessToken()
        .with_identity("caller")
        .with_ttl(timedelta(minutes=10))
        .with_grants(
            api.VideoGrants(
                room_join=True, room=call_id, can_publish_sources=["microphone"]
            )
        )
        .with_room_config(api.RoomConfiguration(agents=[lakshmi]))
        .to_jwt()
    )


@router.post("", operation_id="create_call")
def create_call(request: Request) -> Call:
    """Create a call and ask Lakshmi to join it."""
    if os.getenv("CALLS", "on").strip().lower() == "off":
        raise HTTPException(
            503, "Calls are switched off for now. Please come back another day."
        )
    call_id = uuid4().hex
    call = Call(
        call_id=call_id,
        server_url=os.environ["LIVEKIT_URL"],
        participant_token=caller_token(call_id),
    )
    add_call(call_id, scrambled_address(request))
    return call


@router.get("/{call_id}", operation_id="get_call")
def get_call(call_id: str) -> CallView:
    """Return the caller's own call, which only someone with its long id can find."""
    with open_calls() as (db, _):
        call = find(db, call_id)
        application = application_on(db, call_id)
        shown = ON_SCREEN.get(call_id)
        return CallView(
            status=call["status"],
            broke_down=call["outcome"] == "broke_down",
            card=CARDS.get(call["card_id"]),
            comparison=comparison_on(db, call_id),
            details=shown.details if shown else None,
            can_type_details=can_type(db, call_id),
            application=application,
            application_card=CARDS[application.card_id] if application else None,
            callback=callback_on(db, call_id),
            bank=BANK.company,
        )


@router.post("/{call_id}/typed-details", operation_id="type_details")
def type_details(call_id: str, details: Details) -> Details:
    """Put the details the customer typed on their screen, without saving them."""
    with open_calls() as (db, _):
        check_in_progress(db, call_id)
        if application_on(db, call_id):
            raise HTTPException(
                409, "Your application is saved, so its details can't be changed here."
            )
        if not can_type(db, call_id):
            raise HTTPException(409, "Lakshmi doesn't need your details yet.")
        if refusal := type_in(db, call_id, details):
            raise HTTPException(409, refusal)
        return details
