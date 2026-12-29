"""The India Bharat Bank backend."""

import os
from datetime import timedelta
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import FastAPI
from livekit import api
from pydantic import BaseModel

load_dotenv(override=True)

AGENT_NAME = "lakshmi"

app = FastAPI(title="India Bharat Bank")


class Call(BaseModel):
    """What the caller's browser needs to join a call."""

    call_id: str
    server_url: str
    participant_token: str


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
