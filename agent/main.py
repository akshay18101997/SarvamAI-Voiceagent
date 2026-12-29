"""Noor, the Dunelark Bank voice agent."""

import os
from typing import cast

import httpx
from dotenv import load_dotenv
from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    JobContext,
    function_tool,
    inference,
)
from livekit.plugins import anthropic
from livekit.plugins.anthropic.models import Effort

load_dotenv(override=True)

AGENT_NAME = "noor"
BACKEND_URL = os.getenv("BACKEND_URL") or "http://127.0.0.1:8000"
DEFAULT_MODEL = "claude-haiku-5-5"
STT_MODEL = "assemblyai/assemblyai-stt-3-7-realtime-agent"
TTS_MODEL = "inworld/inworld-tts-2"
TTS_VOICE = "Olivia"

OPENING = (
    "Hello, I'm Noor, the AI assistant for Dunelark Bank. "
    "I don't know our cards yet, but I can hear you. What can I do for you?"
)
INSTRUCTIONS = """You are Noor, the AI assistant for Dunelark Bank, on a voice call.
You haven't been given the bank's cards yet, so say so if anyone asks about them.
Reply in one or two short spoken sentences, with no lists and no symbols.
If the caller asks whether the backend is running, check it with your tool."""


class Noor(Agent):
    """The assistant that talks to the caller."""

    def __init__(self) -> None:
        super().__init__(instructions=INSTRUCTIONS)

    @function_tool
    async def check_backend(self) -> str:
        """Check whether the Dunelark backend is running."""
        async with httpx.AsyncClient(base_url=BACKEND_URL, timeout=5) as client:
            response = await client.get("/api/health")
        return response.json()["status"]


def claude(name: str) -> anthropic.LLM:
    """Return a Claude model set up for voice, where the first word matters most."""
    return anthropic.LLM(
        model=name,
        effort=cast(Effort, os.getenv("CLAUDE_EFFORT") or "low"),
        max_tokens=2048,
        caching="ephemeral",
    )


def voice_session() -> AgentSession:
    """Return a session that listens, thinks with Claude and speaks."""
    return AgentSession(
        stt=inference.STT(STT_MODEL, language="en"),
        llm=claude(os.getenv("CLAUDE_MODEL") or DEFAULT_MODEL),
        tts=inference.TTS(TTS_MODEL, voice=TTS_VOICE),
        turn_handling={"turn_detection": inference.TurnDetector()},
    )


server = AgentServer()


@server.rtc_session(agent_name=AGENT_NAME)
async def answer(ctx: JobContext) -> None:
    """Answer one call."""
    session = voice_session()
    await session.start(Noor(), room=ctx.room, record=False)
    session.say(OPENING)
