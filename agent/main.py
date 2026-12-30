"""Lakshmi, the India Bharat Bank voice agent."""

import asyncio
import logging
import os
import time
from collections.abc import AsyncIterator
from typing import cast

import httpx
import httpx2
from anthropic import AsyncClient
from dotenv import load_dotenv
from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    APIConnectOptions,
    FlushSentinel,
    JobContext,
    ModelSettings,
    SessionConnectOptions,
    inference,
    llm,
)
from livekit.agents.llm import ChatContext, ChatMessage, find_function_tools
from livekit.plugins import anthropic
from livekit.plugins.anthropic.models import Effort

from agent import prompt
from agent.api import Backend, Refused
from agent.call import APOLOGY, SECONDS_TO_SAVE, LiveCall
from agent.speech import spell_out
from agent.tools import Tools
from agent.wording import CarefulWords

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
# A new connection normally takes a fraction of a second, so one that's stuck is worth
# giving up on.
SECONDS_TO_CONNECT = 1
CONNECTION_RETRIES = 3
# How long to wait for a caller who isn't here yet, or whose connection has dropped.
SECONDS_ALONE = 15
# Past this many, LiveKit takes the tools away and Claude refuses the request.
MAX_TOOL_STEPS = 8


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
        await self.call.on_turn_ended()

    async def llm_node(
        self,
        chat_ctx: ChatContext,
        tools: list[llm.Tool],
        model_settings: ModelSettings,
    ) -> AsyncIterator[llm.ChatChunk | str | FlushSentinel]:
        """Pass on Claude's reply, without any claim that someone will get a card."""
        words = CarefulWords()
        reply = Agent.default.llm_node(self, chat_ctx, tools, model_settings)
        async for chunk in reply:
            if isinstance(chunk, llm.ChatChunk) and chunk.delta and chunk.delta.content:
                chunk.delta.content = words.take(chunk.delta.content)
            yield chunk
        yield words.rest()


class ClaudeTransport(httpx2.AsyncHTTPTransport):
    """One connection to Claude for the whole call.

    LiveKit drops a request when the customer goes on talking. With HTTP/1.1 that closes
    the connection, and the reply then waits for a new one.
    """

    def __init__(self) -> None:
        super().__init__(
            http2=True,
            retries=CONNECTION_RETRIES,
            limits=httpx2.Limits(keepalive_expiry=120),
        )

    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        """Send a request, giving up quickly on a new connection that's stuck.

        The time limit covers connecting and waiting for an answer together.
        """
        timeout = request.extensions["timeout"]
        request.extensions["timeout"] = {**timeout, "connect": SECONDS_TO_CONNECT}
        try:
            async with asyncio.timeout(timeout["read"]):
                return await super().handle_async_request(request)
        except TimeoutError:
            raise httpx2.ReadTimeout("Claude didn't answer in time") from None


def claude(name: str) -> anthropic.LLM:
    """Return a Claude model set up for voice, where the first word matters most."""
    http = httpx2.AsyncClient(transport=ClaudeTransport(), follow_redirects=True)
    return anthropic.LLM(
        model=name,
        client=AsyncClient(http_client=http, max_retries=0),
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
# HTTP/2's own log lines show every header, and one of them is the Claude key.
logging.getLogger("hpack").setLevel(logging.WARNING)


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
        max_tool_steps=MAX_TOOL_STEPS,
    )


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
        await asyncio.gather(ctx.delete_room(), call.wrap_up())

    ctx.add_shutdown_callback(hang_up)
    session.on("close", lambda event: ctx.shutdown(event.reason.value))
    await session.start(Lakshmi(call), room=ctx.room, record=False)
    session.say(known["scripts"]["opening"])
    call.start_clock()
    if not in_terminal:
        call.timers.append(call.soon(hang_up_when_alone(ctx, session)))
