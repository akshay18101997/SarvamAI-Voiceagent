"""Lakshmi, the India Bharat Bank voice agent."""

import asyncio
import logging
import os
from typing import cast

import httpx
from dotenv import load_dotenv
from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    APIConnectOptions,
    JobContext,
    SessionConnectOptions,
    inference,
)
from livekit.agents.llm import ChatContext, ChatMessage, find_function_tools
from livekit.plugins import anthropic
from livekit.plugins.anthropic.models import Effort

from agent import prompt
from agent.api import Backend, Refused
from agent.call import APOLOGY, LiveCall
from agent.speech import spell_out
from agent.tools import Tools

load_dotenv(override=True)

logger = logging.getLogger("lakshmi")

AGENT_NAME = "lakshmi"
DEFAULT_MODEL = "claude-haiku-5-5"
STT_MODEL = "assemblyai/assemblyai-stt-3-7-realtime-agent"
STT_LANGUAGE = "en-IN"
# Without this, some English sentences with Indian names come back in Hindi script.
STT_CONTEXT = (
    "A phone call in Indian English with Lakshmi, the assistant for India Bharat Bank."
)
TTS_MODEL = "inworld/inworld-tts-2"
TTS_VOICE = "Anjali"
TTS_SPEED = 1.1
# LiveKit waits 10 seconds and tries 4 times, which can leave a caller in silence for
# 40. In live calls, every reply that came at the first try started within 5.
CLAUDE_CONNECTION = APIConnectOptions(timeout=5, max_retry=1)


class Lakshmi(Agent):
    """The assistant that talks to the caller."""

    def __init__(self, call: LiveCall) -> None:
        # The time goes in after her instructions, which have to stay the same on every
        # call to be cached.
        context = ChatContext.empty()
        context.add_message(role="system", content=prompt.clock(call.known))
        super().__init__(
            instructions=prompt.instructions(call.known),
            chat_ctx=context,
            tools=[*find_function_tools(Tools(call))],
        )
        self.call = call

    async def on_user_turn_completed(
        self, turn_ctx: ChatContext, new_message: ChatMessage
    ) -> None:
        """Do what comes between the customer's words and her reply."""
        await self.call.warn_if_time_is_nearly_up()


def claude(name: str) -> anthropic.LLM:
    """Return a Claude model set up for voice, where the first word matters most."""
    return anthropic.LLM(
        model=name,
        effort=cast(Effort, os.getenv("CLAUDE_EFFORT") or "low"),
        max_tokens=2048,
        caching="ephemeral",
    )


def drop_what_was_said(record: logging.LogRecord) -> bool:
    """Take the caller's and Lakshmi's words out of LiveKit's own log lines."""
    for field in [name for name in vars(record) if name.startswith("lk.pii.")]:
        delattr(record, field)
    return True


logging.getLogger("livekit.agents").addFilter(drop_what_was_said)


def voice_session(silence_seconds: float | None) -> AgentSession:
    """Return a session that listens, thinks with Claude and speaks."""
    return AgentSession(
        stt=inference.STT(
            STT_MODEL, language=STT_LANGUAGE, extra_kwargs={"prompt": STT_CONTEXT}
        ),
        llm=claude(os.getenv("CLAUDE_MODEL") or DEFAULT_MODEL),
        tts=inference.TTS(
            TTS_MODEL, voice=TTS_VOICE, extra_kwargs={"speaking_rate": TTS_SPEED}
        ),
        tts_text_transforms=["filter_markdown", "filter_emoji", spell_out],
        turn_handling={"turn_detection": inference.TurnDetector()},
        user_away_timeout=silence_seconds,
        conn_options=SessionConnectOptions(llm_conn_options=CLAUDE_CONNECTION),
        # Past this many, LiveKit takes the tools away and Claude refuses the request.
        max_tool_steps=8,
    )


async def apologize(ctx: JobContext) -> None:
    """Tell a caller that the call can't go ahead, because the backend is down."""
    session = voice_session(None)
    await session.start(Agent(instructions=""), room=ctx.room, record=False)
    await session.say(APOLOGY, allow_interruptions=False)
    session.shutdown()


server = AgentServer()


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
        await call.wrap_up()
        await ctx.delete_room()

    ctx.add_shutdown_callback(hang_up)
    session.on("close", lambda event: ctx.shutdown(event.reason.value))
    await session.start(Lakshmi(call), room=ctx.room, record=False)
    session.say(known["scripts"]["opening"])
    call.start_clock()
