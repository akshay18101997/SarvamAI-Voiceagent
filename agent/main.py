"""Answer calls as Lakshmi, the India Bharat Bank voice agent."""

import asyncio
import logging
import os
import time

import httpx
from livekit.agents import Agent, AgentServer, AgentSession, JobContext

from agent.api import Backend, Refused
from agent.call import APOLOGY, LiveCall
from agent.ending import SECONDS_TO_SAVE, wrap_up
from agent.lakshmi import Lakshmi
from agent.time_limits import start_clock
from agent.typed_details import TypedDetails
from agent.voice import voice_session

logger = logging.getLogger("lakshmi")

# The online Lakshmi has a name of her own. The backend asks for her by it. The settings
# have been read by now, in agent/voice.py.
AGENT_NAME = os.getenv("LAKSHMI_NAME") or "lakshmi"
# How long to wait for a caller who isn't here yet, or whose connection has dropped.
SECONDS_ALONE = 15


async def apologize(ctx: JobContext) -> None:
    """Tell a caller that the call can't go ahead, because the backend is down."""
    session = voice_session(None)
    await session.start(Agent(instructions=""), room=ctx.room, record=False)
    await session.say(APOLOGY, allow_interruptions=False)
    session.shutdown()


async def hang_up_when_alone(ctx: JobContext, session: AgentSession) -> None:
    """End the call once there's been nobody to talk to for a while.

    LiveKit ends it when the caller's page says goodbye, but not when they left before
    Lakshmi joined or their connection dropped.
    """
    last_here = time.time()
    while time.time() - last_here < SECONDS_ALONE:
        await asyncio.sleep(0.5)
        if ctx.room.remote_participants:
            last_here = time.time()
    logger.info("nobody is on the call")
    session.shutdown(drain=False)


server = AgentServer(shutdown_process_timeout=SECONDS_TO_SAVE + 15)


@server.rtc_session(agent_name=AGENT_NAME)
async def answer(ctx: JobContext) -> None:
    """Answer one call."""
    # In the terminal there's no web page to create the call, and typing takes time.
    in_terminal = ctx.is_fake_job()
    backend = Backend(ctx.job.room.name)
    try:
        if in_terminal:
            await backend.create_call()
        known, _ = await asyncio.gather(backend.knowledge(), backend.post("start"))
    except (Refused, httpx.HTTPError):
        logger.error("the backend didn't answer when the call started")
        await apologize(ctx)
        ctx.shutdown()
        return

    limits = known["settings"]["calls"]
    session = voice_session(None if in_terminal else limits["silence_seconds"])
    call = LiveCall(session, backend, known)

    async def hang_up() -> None:
        await asyncio.gather(ctx.delete_room(), wrap_up(call))

    ctx.add_shutdown_callback(hang_up)
    session.on("close", lambda event: ctx.shutdown(event.reason.value))
    await session.start(Lakshmi(call), room=ctx.room, record=False)
    session.say(known["scripts"]["opening"])
    start_clock(call)
    if not in_terminal:
        TypedDetails(call).listen(ctx.room.local_participant)
        call.timers.append(call.soon(hang_up_when_alone(ctx, session)))
