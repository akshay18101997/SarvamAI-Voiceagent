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


class Lakshmi(Agent):
    """The assistant that talks to the caller."""

    def __init__(self, instructions: str) -> None:
        super().__init__(instructions=instructions)

    @function_tool
    async def check_backend(self) -> str:
        """Check whether the bank's backend is running."""
        async with httpx.AsyncClient(base_url=BACKEND_URL, timeout=5) as client:
            response = await client.get("/api/health")
        return response.json()["status"]


async def get_instructions() -> str:
    """Return Lakshmi's instructions, which the backend holds."""
    headers = {"X-Agent-Key": os.environ["AGENT_API_KEY"]}
    async with httpx.AsyncClient(base_url=BACKEND_URL, timeout=5) as client:
        response = await client.get("/api/knowledge", headers=headers)
    return response.raise_for_status().json()["instructions"]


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


def log_waits(session: AgentSession) -> None:
    """Log how long the caller waited for each reply, and never what was said."""
    stopped_speaking_at: float | None = None

    def log_wait(event: ConversationItemAddedEvent) -> None:
        nonlocal stopped_speaking_at
        if not isinstance(event.item, ChatMessage):
            return
        metrics = event.item.metrics
        if event.item.role == "user":
            stopped_speaking_at = metrics.get(
                "stopped_speaking_at", stopped_speaking_at
            )
            return
        if "llm_metadata" not in metrics or "llm_node_ttft" not in metrics:
            return
        wait = metrics.get("e2e_latency")
        # A late transcript splits a question into two turns, and LiveKit then leaves
        # the wait off the reply. Only the first half has the time the caller stopped.
        if wait is None and stopped_speaking_at and "started_speaking_at" in metrics:
            wait = metrics["started_speaking_at"] - stopped_speaking_at
        if wait is None:
            return
        stopped_speaking_at = None
        logger.info(
            "%s e2e_latency=%.2f llm_node_ttft=%.2f",
            metrics["llm_metadata"].get("model_name"),
            wait,
            metrics["llm_node_ttft"],
        )

    session.on("conversation_item_added", log_wait)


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
    log_waits(session)
    return session


server = AgentServer()


@server.rtc_session(agent_name=AGENT_NAME)
async def answer(ctx: JobContext) -> None:
    """Answer one call."""
    lakshmi = Lakshmi(await get_instructions())
    session = voice_session()
    await session.start(lakshmi, room=ctx.room, record=False)
    session.say(OPENING)
