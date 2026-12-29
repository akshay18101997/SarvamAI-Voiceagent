"""Lakshmi, the India Bharat Bank voice agent."""

import logging
import os
from typing import cast

import httpx
from dotenv import load_dotenv
from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    ConversationItemAddedEvent,
    JobContext,
    function_tool,
    inference,
)
from livekit.agents.llm import ChatMessage
from livekit.plugins import anthropic
from livekit.plugins.anthropic.models import Effort

load_dotenv(override=True)

logger = logging.getLogger("lakshmi")

AGENT_NAME = "lakshmi"
BACKEND_URL = os.getenv("BACKEND_URL") or "http://127.0.0.1:8000"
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

OPENING = (
    "Hello, I'm Lakshmi, the AI assistant for India Bharat Bank. "
    "This is a demo, and the bank is made up. "
    "I don't know our cards yet, but I can hear you. What can I do for you?"
)
INSTRUCTIONS = """You are Lakshmi, the AI assistant for India Bharat Bank.
You are on a voice call. You haven't been given the bank's cards yet, so say so if
anyone asks about them.
Reply in one or two short spoken sentences, with no lists and no symbols.
Say money in rupees, in lakh and crore, and never in million.
If the caller asks whether the backend is running, check it with your tool."""


class Lakshmi(Agent):
    """The assistant that talks to the caller."""

    def __init__(self) -> None:
        super().__init__(instructions=INSTRUCTIONS)

    @function_tool
    async def check_backend(self) -> str:
        """Check whether the bank's backend is running."""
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


def drop_what_was_said(record: logging.LogRecord) -> bool:
    """Take the caller's and Lakshmi's words out of LiveKit's own log lines."""
    for field in [name for name in vars(record) if name.startswith("lk.pii.")]:
        delattr(record, field)
    return True


logging.getLogger("livekit.agents").addFilter(drop_what_was_said)


def log_wait(event: ConversationItemAddedEvent) -> None:
    """Log how long the caller waited for a reply, and never what was said."""
    if not isinstance(event.item, ChatMessage):
        return
    metrics = event.item.metrics
    if (
        "llm_metadata" in metrics
        and "e2e_latency" in metrics
        and "llm_node_ttft" in metrics
    ):
        logger.info(
            "%s e2e_latency=%.2f llm_node_ttft=%.2f",
            metrics["llm_metadata"].get("model_name"),
            metrics["e2e_latency"],
            metrics["llm_node_ttft"],
        )


def voice_session() -> AgentSession:
    """Return a session that listens, thinks with Claude and speaks."""
    session = AgentSession(
        stt=inference.STT(
            STT_MODEL, language=STT_LANGUAGE, extra_kwargs={"prompt": STT_CONTEXT}
        ),
        llm=claude(os.getenv("CLAUDE_MODEL") or DEFAULT_MODEL),
        tts=inference.TTS(
            TTS_MODEL, voice=TTS_VOICE, extra_kwargs={"speaking_rate": TTS_SPEED}
        ),
        turn_handling={"turn_detection": inference.TurnDetector()},
    )
    session.on("conversation_item_added", log_wait)
    return session


server = AgentServer()


@server.rtc_session(agent_name=AGENT_NAME)
async def answer(ctx: JobContext) -> None:
    """Answer one call."""
    session = voice_session()
    await session.start(Lakshmi(), room=ctx.room, record=False)
    session.say(OPENING)
