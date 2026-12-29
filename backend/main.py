"""The India Bharat Bank backend."""

import os
from datetime import timedelta
from secrets import compare_digest
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request
from livekit import api
from pydantic import BaseModel

from backend import records

load_dotenv(override=True)

AGENT_NAME = "lakshmi"
BANK = records.load()

app = FastAPI(title="India Bharat Bank")


class Call(BaseModel):
    """What the caller's browser needs to join a call."""

    call_id: str
    server_url: str
    participant_token: str


class Knowledge(BaseModel):
    """Everything Lakshmi knows about the bank."""

    instructions: str
    cards: list[records.Card]
    faqs: list[records.Faq]
    objections: list[records.Objection]
    settings: records.Company
    scripts: records.Scripts


def agent_only(request: Request) -> None:
    """Let Lakshmi in, who sends the agent key, and nobody else."""
    key = os.getenv("AGENT_API_KEY")
    sent = request.headers.get("X-Agent-Key", "")
    if not key or not compare_digest(sent.encode(), key.encode()):
        raise HTTPException(401, "Only Lakshmi can use this, with the agent key.")


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.post("/api/calls", operation_id="create_call")
def create_call() -> Call:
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
    return Call(
        call_id=call_id,
        server_url=os.environ["LIVEKIT_URL"],
        participant_token=token.to_jwt(),
    )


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
    )
