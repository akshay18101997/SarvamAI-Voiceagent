"""Check how Lakshmi answers a call."""

import asyncio
import os
from unittest.mock import AsyncMock, Mock

import httpx
import pytest
from fastapi.testclient import TestClient
from livekit import rtc
from livekit.agents import AgentSession

from agent import main
from agent.api import Backend
from agent.call import APOLOGY
from agent.tests.speaker import Speaker, Voice
from agent.tests.stub_claude import StubClaude
from backend.main import app
from backend.routes.caller import agent_name


def test_the_backend_sends_for_the_name_she_answers_to():
    assert agent_name() == main.AGENT_NAME == "lakshmi"


async def test_the_backends_address_is_read_when_a_call_starts(monkeypatch):
    assert str(Backend("").client.base_url) == "http://127.0.0.1:8000"
    monkeypatch.setenv("BACKEND_URL", "https://backend.example")
    assert str(Backend("").client.base_url) == "https://backend.example"


class NobodyListening(Speaker):
    """LiveKit's speaker while there's nobody in the room: it waits for somebody."""

    async def capture_frame(self, frame: rtc.AudioFrame) -> None:
        """Wait to play a piece of sound."""
        await asyncio.Event().wait()


class Job:
    """A call sent to Lakshmi, with a scripted Claude and no real room."""

    def __init__(self, monkeypatch, in_terminal: bool = False) -> None:
        self.api = TestClient(app)
        self.call_id = self.api.post("/api/calls").json()["call_id"]
        self.claude = StubClaude()
        self.session = AgentSession(llm=self.claude, tts=Voice())
        self.heard: list[str] = []
        self.session.on(
            "conversation_item_added",
            lambda event: self.heard.append(event.item.text_content),
        )
        self.ctx = Mock(delete_room=AsyncMock())
        self.ctx.room.remote_participants = {"caller": Mock()}
        self.ctx.job.room.name = self.call_id
        self.ctx.is_fake_job.return_value = in_terminal
        self.silence: list[float | None] = []

        def voice_session(silence_seconds):
            self.silence.append(silence_seconds)
            return self.session

        monkeypatch.setattr(main, "voice_session", voice_session)
        start = self.session.start
        monkeypatch.setattr(
            self.session,
            "start",
            lambda agent, room, record: start(agent, record=record),
        )

    async def hung_up(self) -> dict:
        """Wait for Lakshmi to hang up, and return the call as the team sees it."""
        async with asyncio.timeout(5):
            while not self.ctx.shutdown.called:
                await asyncio.sleep(0.01)
        [hang_up] = self.ctx.add_shutdown_callback.call_args.args
        await hang_up()
        [call] = self.calls()
        return call

    def calls(self) -> list[dict]:
        """Return the calls the team sees, newest first."""
        headers = {"X-Desk-Passcode": os.environ["DESK_PASSCODE"]}
        return self.api.get("/api/desk/calls", headers=headers).json()


@pytest.mark.usefixtures("backend")
async def test_she_answers_a_call_and_records_how_it_ends(monkeypatch):
    job = Job(monkeypatch)
    await main.answer(job.ctx)
    await job.session.wait_for_idle()
    [opening] = job.heard
    assert opening.startswith("Hello, I'm Lakshmi, the AI assistant")
    assert "This is a demo" in opening
    assert job.claude.requests == []
    assert job.silence == [15]
    assert [call["status"] for call in job.calls()] == ["in_progress"]
    await job.session.aclose()
    job.ctx.shutdown.assert_called_once()
    [hang_up] = job.ctx.add_shutdown_callback.call_args.args
    await hang_up()
    job.ctx.delete_room.assert_awaited_once()
    [call] = job.calls()
    assert (call["status"], call["outcome"]) == ("ended", "no_outcome")


@pytest.mark.usefixtures("backend")
async def test_a_call_ends_at_once_when_the_caller_left_before_she_joined(monkeypatch):
    monkeypatch.setattr(main, "SECONDS_ALONE", 0.05)
    job = Job(monkeypatch)
    job.session.output.audio = NobodyListening()
    job.ctx.room.remote_participants = {}
    await main.answer(job.ctx)
    call = await job.hung_up()
    assert job.heard == []
    assert (call["status"], call["outcome"]) == ("ended", "no_outcome")


@pytest.mark.usefixtures("backend")
async def test_a_call_ends_when_the_callers_connection_drops(monkeypatch):
    monkeypatch.setattr(main, "SECONDS_ALONE", 0.8)
    job = Job(monkeypatch)
    await main.answer(job.ctx)
    await asyncio.sleep(1.5)
    assert not job.ctx.shutdown.called  # They're still here.
    job.ctx.room.remote_participants = {}
    call = await job.hung_up()
    assert (call["status"], call["outcome"]) == ("ended", "no_outcome")
    assert len(job.heard) == 1


@pytest.mark.usefixtures("backend")
async def test_typing_to_her_makes_its_own_call_and_has_no_silence_limit(monkeypatch):
    job = Job(monkeypatch, in_terminal=True)
    await main.answer(job.ctx)
    assert job.silence == [None]
    assert [call["status"] for call in job.calls()] == ["in_progress", "waiting"]
    await job.session.aclose()


async def test_she_apologizes_when_the_backend_is_down_at_the_start(monkeypatch):
    job = Job(monkeypatch)
    client = httpx.AsyncClient
    down = httpx.MockTransport(lambda request: httpx.Response(503))
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **options: client(transport=down, **options)
    )
    await main.answer(job.ctx)
    assert job.heard == [APOLOGY]
    job.ctx.shutdown.assert_called_once()
    assert job.claude.requests == []
