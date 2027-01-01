"""How Lakshmi listens, thinks and speaks: her models, her voice and their settings."""

import asyncio
import os
from dataclasses import replace
from typing import cast

import httpx2
from anthropic import AsyncClient
from dotenv import load_dotenv
from livekit.agents import (
    AgentSession,
    APIConnectOptions,
    SessionConnectOptions,
    inference,
    stt,
    tts,
)
from livekit.plugins import anthropic
from livekit.plugins.anthropic.models import Effort

from agent.backup import CONNECTIONS, hearing_with_backup, voice_with_backup
from agent.logs import keep_customers_out
from agent.speech import spell_out
from agent.waits import log_request

# Everything that uses Claude or LiveKit comes through this file, so this is where the
# settings are read, and where customers' words are kept out of the logs.
load_dotenv(override=True)
keep_customers_out()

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
# Past this many, LiveKit takes the tools away and Claude refuses the request.
MAX_TOOL_STEPS = 8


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
            # Left open, a connection that has died would be used for the next try too.
            await self.aclose()
            raise httpx2.ReadTimeout("Claude didn't answer in time") from None


def claude(name: str) -> anthropic.LLM:
    """Return a Claude model set up for voice, where the first word matters most."""
    http = httpx2.AsyncClient(transport=ClaudeTransport(), follow_redirects=True)
    model = anthropic.LLM(
        model=name,
        client=AsyncClient(http_client=http, max_retries=0),
        effort=cast(Effort, os.getenv("CLAUDE_EFFORT") or "low"),
        max_tokens=2048,
        caching="ephemeral",
    )
    model.on("metrics_collected", log_request)
    return model


def voice_session(silence_seconds: float | None) -> AgentSession:
    """Return a session that listens, thinks with Claude and speaks.

    With a Deepgram key, Deepgram takes over whenever LiveKit's speech service refuses.
    """
    hearing: stt.STT = inference.STT(
        STT_MODEL, language=STT_LANGUAGE, extra_kwargs={"prompt": STT_CONTEXT}
    )
    speaking: tts.TTS = inference.TTS(
        TTS_MODEL, voice=TTS_VOICE, extra_kwargs={"speaking_rate": TTS_SPEED}
    )
    connections = SessionConnectOptions()
    if os.getenv("DEEPGRAM_API_KEY"):
        hearing = hearing_with_backup(hearing)
        speaking = voice_with_backup(speaking)
        connections = CONNECTIONS
    return AgentSession(
        stt=hearing,
        llm=claude(os.getenv("CLAUDE_MODEL") or DEFAULT_MODEL),
        tts=speaking,
        tts_text_transforms=["filter_markdown", "filter_emoji", spell_out],
        turn_handling={"turn_detection": inference.TurnDetector()},
        user_away_timeout=silence_seconds,
        conn_options=replace(connections, llm_conn_options=CLAUDE_CONNECTION),
        max_tool_steps=MAX_TOOL_STEPS,
    )
