"""Save what's left once a call is over, and how it ended."""

import asyncio
import logging

import httpx

from agent.api import Refused
from agent.call import LiveCall

logger = logging.getLogger("lakshmi")

# How long to go on trying to save the end of a call.
SECONDS_TO_SAVE = 45


async def wrap_up(call: LiveCall) -> None:
    """Save what's left, and record how the call ended.

    There's no outcome when the caller hung up or the call was cut short, and the
    backend then works one out from what was saved.
    """
    call.ending = True
    for timer in call.timers:
        timer.cancel()
    await call.saving.caught_up()
    try:
        async with asyncio.timeout(SECONDS_TO_SAVE):
            while not await save_the_end(call):
                await asyncio.sleep(1)
    except TimeoutError:
        logger.error("the end of the call wasn't saved")
    await call.backend.client.aclose()


async def save_the_end(call: LiveCall) -> bool:
    """Return whether the backend answered, and so has everything said."""
    try:
        await call.saving.send_unsaved()
        await call.backend.post("end", outcome=call.outcome)
    except Refused:
        logger.error("the backend refused to end the call")
    except httpx.HTTPError:
        return False
    return True
