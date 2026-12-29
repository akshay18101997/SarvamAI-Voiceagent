"""The India Bharat Bank backend."""

import hmac
import os
from datetime import timedelta
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from livekit import api
from pydantic import BaseModel

from backend import calls, desk, records, rules
from backend.calls import BANK
from backend.keys import agent_only

load_dotenv(override=True)

AGENT_NAME = "lakshmi"

app = FastAPI(title="India Bharat Bank")
app.include_router(calls.router)
app.include_router(desk.router)


class Call(BaseModel):
    """What the caller's browser needs to join a call."""

    call_id: str
    server_url: str
    participant_token: str


class Knowledge(BaseModel):
    """Everything Lakshmi knows about the bank, and the time there."""

    instructions: str
    cards: list[records.Card]
    faqs: list[records.Faq]
    objections: list[records.Objection]
    settings: records.Company
    scripts: records.Scripts
    now: str


@app.exception_handler(RequestValidationError)
def say_what_to_ask_again(_: Request, error: RequestValidationError) -> JSONResponse:
    """Say which details aren't valid, without repeating what the customer said."""
    problems = error.errors()
    said = [
        str(each["ctx"]["error"]) for each in problems if each["type"] == "value_error"
    ]
    unclear = [
        str(each["loc"][-1]).replace("_", " ")
        for each in problems
        if each["type"] != "value_error"
    ]
    if unclear:
        said.append(f"I still need these details: {', '.join(unclear)}.")
    return JSONResponse({"detail": " ".join(said)}, status_code=422)


def scrambled_address(request: Request) -> str:
    """Return a visitor's address, scrambled so the database never holds the real one.

    The secret matters: a plain hash of an address can be undone by trying them all.
    """
    address = request.client.host if request.client else ""
    secret = os.environ["LIVEKIT_API_SECRET"]
    return hmac.new(secret.encode(), address.encode(), "sha256").hexdigest()


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.post("/api/calls", operation_id="create_call")
def create_call(request: Request) -> Call:
    """Create a call and ask Lakshmi to join it."""
    call_id = uuid4().hex
    token = (
        api.AccessToken()
        .with_identity("caller")
        .with_ttl(timedelta(minutes=10))
        .with_grants(
            api.VideoGrants(
                room_join=True, room=call_id, can_publish_sources=["microphone"]
            )
        )
        .with_room_config(
            api.RoomConfiguration(agents=[api.RoomAgentDispatch(agent_name=AGENT_NAME)])
        )
    )
    call = Call(
        call_id=call_id,
        server_url=os.environ["LIVEKIT_URL"],
        participant_token=token.to_jwt(),
    )
    calls.add_call(call_id, scrambled_address(request))
    return call


@app.get("/api/calls/{call_id}", operation_id="get_call")
def get_call(call_id: str) -> calls.CallView:
    """Return the caller's own call, which only someone with its long id can find."""
    return calls.view(call_id)


@app.get(
    "/api/knowledge", operation_id="get_knowledge", dependencies=[Depends(agent_only)]
)
def get_knowledge() -> Knowledge:
    """Return everything Lakshmi knows about the bank."""
    return Knowledge(
        instructions=BANK.instructions,
        cards=BANK.cards,
        faqs=BANK.faqs,
        objections=BANK.objections,
        settings=BANK.company,
        scripts=BANK.scripts,
        now=calls.stamp(rules.now(BANK.company)),
    )
