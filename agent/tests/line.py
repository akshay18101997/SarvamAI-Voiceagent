"""Put Lakshmi on a call where Claude is scripted and the caller types."""

import asyncio
import os
from typing import Any

from fastapi.testclient import TestClient
from livekit.agents import (
    AgentSession,
    APIConnectOptions,
    CloseReason,
    SessionConnectOptions,
)

from agent.api import Backend
from agent.call import LiveCall
from agent.ending import wrap_up
from agent.lakshmi import Lakshmi
from agent.tests.speaker import Speaker, Voice
from agent.tests.stub_claude import StubClaude
from agent.time_limits import start_clock
from agent.voice import DEFAULT_MODEL, claude
from backend.main import app

ASHA = {
    "age": 34,
    "lives_in_india": True,
    "has_pan_and_aadhaar": True,
    "employment": "salaried",
    "months_in_work": 26,
    "monthly_income": 90000,
    "monthly_debt_payments": 12500,
}
APPLICATION = {
    "card_id": "IB-VOYAGER",
    "full_name": "Asha Menon",
    "mobile": "98000 00101",
    "email": "asha.menon@example.com",
    "consent": True,
    "consent_words": "Yes, I'd like to apply",
}
CALLBACK = {
    "full_name": "Rohan Das",
    "mobile": "98000 00102",
    "weekday": "Tuesday",
    "date": "2027-01-12",
    "time": "11:00",
    "topic": "The Horizon card",
    "consent": True,
    "consent_words": "Yes, that's fine",
}


READ_BACK = "I have Rohan Das, on 98000 00102. Is that right?"


class Line:
    """One call to Lakshmi, from the opening to the end."""

    def __init__(
        self, *replies: list[dict], model: str = DEFAULT_MODEL, **limits: float
    ) -> None:
        options = claude(model)._opts
        self.claude = StubClaude(
            *replies,
            model=options.model,
            effort=options.effort,
            max_tokens=options.max_tokens,
            caching=options.caching,
        )
        self.limits = limits
        self.backend = Backend("")

    async def __aenter__(self) -> "Line":
        await self.backend.create_call()
        await self.backend.post("start")
        known = await self.backend.knowledge()
        limits = known["settings"]["calls"]
        limits.update(self.limits)
        self.scripts = known["scripts"]
        self.session = AgentSession(
            llm=self.claude,
            tts=Voice(),
            user_away_timeout=self.limits.get("silence_seconds"),
            conn_options=SessionConnectOptions(
                llm_conn_options=APIConnectOptions(max_retry=1)
            ),
        )
        self.call = LiveCall(self.session, self.backend, known)
        await self.session.start(Lakshmi(self.call))
        await self.session.say(self.scripts["opening"])
        start_clock(self.call)
        self.speaker = Speaker()
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.session.aclose()
        await wrap_up(self.call)

    async def say(self, text: str) -> None:
        """Say something to Lakshmi, and wait until she has answered."""
        await self.session.run(user_input=text)

    async def hang_up(self) -> None:
        """Leave while Lakshmi is in the middle of saying something."""
        async with asyncio.timeout(5):
            await self.speaker.playing.wait()
        self.session._close_soon(reason=CloseReason.PARTICIPANT_DISCONNECTED)
        await ended(self)

    def tool_result(self) -> str:
        """Return what the last tool told Claude."""
        last = self.claude.requests[-1]["messages"][-1]
        assert last["role"] == "user"
        return last["content"][0]["content"]

    def record(self) -> dict[str, Any]:
        """Return what the team sees."""
        path = f"/api/desk/calls/{self.backend.call_id}"
        headers = {"X-Desk-Passcode": os.environ["DESK_PASSCODE"]}
        return TestClient(app).get(path, headers=headers).json()

    def transcript(self) -> list[tuple[str, str]]:
        """Return who said what, as it was saved."""
        return [(turn["speaker"], turn["text"]) for turn in self.record()["turns"]]


async def ended(line: Line) -> None:
    """Wait until the call is over."""
    async with asyncio.timeout(5):
        while not line.session._closing_task:
            await asyncio.sleep(0.01)
        await line.session._closing_task
