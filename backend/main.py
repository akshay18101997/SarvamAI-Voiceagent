"""The India Bharat Bank backend."""

import asyncio
import logging
import sqlite3
import traceback
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.calls.ending import delete_old_calls
from backend.routes import caller, desk, lakshmi

load_dotenv(override=True)

logger = logging.getLogger("uvicorn.error")

WEB_APP = Path("web") / "dist"
SECONDS_BETWEEN_CLEANUPS = 60 * 60


async def keep_deleting_old_calls() -> None:
    """Delete the calls that are too old, even when nobody visits."""
    while True:
        try:
            await asyncio.to_thread(delete_old_calls)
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
app.include_router(caller.router)
app.include_router(lakshmi.router)
app.include_router(desk.router)


@app.middleware("http")
async def keep_visitors_private(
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


@app.exception_handler(RequestValidationError)
def say_what_to_ask_again(_: Request, error: RequestValidationError) -> JSONResponse:
    """Say which details aren't valid, without repeating what the customer said.

    Lakshmi says the words. The caller's page has its own, and needs only the fields.
    """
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
    fields = [str(each["loc"][-1]) for each in problems]
    return JSONResponse({"detail": " ".join(said), "fields": fields}, status_code=422)


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


# In production the backend serves the web app too. This comes last, because it answers
# every address the operations above don't.
if WEB_APP.is_dir():
    app.mount("/", StaticFiles(directory=WEB_APP, html=True))
