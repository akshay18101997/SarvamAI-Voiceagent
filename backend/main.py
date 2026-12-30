"""The India Bharat Bank backend."""

import asyncio
import logging
import os
import sqlite3
import traceback
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from livekit import api
from pydantic import BaseModel

from backend import calls, desk, records, rules
from backend.calls import BANK
from backend.keys import agent_only
from backend.visitors import scrambled_address

load_dotenv(override=True)

logger = logging.getLogger("uvicorn.error")

# The online Lakshmi has a name of her own, so she never answers a call from someone's
# computer, and theirs never answers one from the public page.
AGENT_NAME = os.getenv("LAKSHMI_NAME") or "lakshmi"
WEB_APP = Path("web") / "dist"
SECONDS_BETWEEN_CLEANUPS = 60 * 60


async def keep_deleting_old_calls() -> None:
    """Delete the calls that are too old, even when nobody visits."""
    while True:
        try:
            await asyncio.to_thread(calls.delete_old_calls)
        except sqlite3.Error as error:
            logger.error("old calls weren't deleted: %s", type(error).__name__)
        await asyncio.sleep(SECONDS_BETWEEN_CLEANUPS)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Look after the saved calls for as long as the backend runs."""
    cleaning = asyncio.create_task(keep_deleting_old_calls())
    yield
    cleaning.cancel()


# FastAPI's own pages about the API would have no demo notice.
app = FastAPI(
    title="India Bharat Bank", lifespan=lifespan, docs_url=None, redoc_url=None
)
app.include_router(calls.router)
app.include_router(desk.router)


@app.middleware("http")
async def answer(
    request: Request, handle: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Keep the site out of search engines, and customers out of the log.

    An error's own words can hold what someone sent, so the log gets only its type and
    where it happened.
    """
    try:
        response = await handle(request)
    except Exception as error:
        places = "".join(traceback.format_tb(error.__traceback__)[-3:])
        logger.error("a request failed: %s\n%s", type(error).__name__, places)
        response = JSONResponse({"detail": ""}, status_code=500)
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    return response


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


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.post("/api/calls", operation_id="create_call")
def create_call(request: Request) -> Call:
    """Create a call and ask Lakshmi to join it."""
    if os.getenv("CALLS", "on").strip().lower() == "off":
        raise HTTPException(
            503, "Calls are switched off for now. Please come back another day."
        )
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


# In production the backend serves the web app too. This comes last, because it answers
# every address the operations above don't.
if WEB_APP.is_dir():
    app.mount("/", StaticFiles(directory=WEB_APP, html=True))
