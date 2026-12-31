"""Warn the customer when a call's time is nearly up, and end the call when it is."""

import asyncio
from contextlib import suppress

from agent.call import LiveCall

# Long enough for the key facts, which are the longest thing she says.
SECONDS_TO_FINISH = 60


def start_clock(call: LiveCall) -> None:
    """Start counting toward the warning and the end of the call."""
    limits = call.known["settings"]["calls"]
    call.timers = [
        call.soon(warn_after(call, limits["warn_after_minutes"] * 60)),
        call.soon(end_after(call, limits["max_minutes"] * 60)),
    ]


async def warn_after(call: LiveCall, seconds: float) -> None:
    """Note when the time is nearly up."""
    await asyncio.sleep(seconds)
    call.time_nearly_up = True


async def end_after(call: LiveCall, seconds: float) -> None:
    """End the call when its time is up, once she has answered the customer."""
    await asyncio.sleep(seconds)
    with suppress(TimeoutError):
        async with asyncio.timeout(SECONDS_TO_FINISH):
            await call.listening.wait()
    last_words = "goodbye" if call.something_saved else "time_up_nothing_saved"
    await call.finish(call.scripts[last_words])
