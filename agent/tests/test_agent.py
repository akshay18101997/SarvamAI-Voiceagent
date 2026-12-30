"""Check how Lakshmi is set up."""

import asyncio
import logging
import os
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import hpack
import httpx
import httpx2
import pytest
from fastapi.testclient import TestClient
from livekit import rtc
from livekit.agents import AgentSession, inference
from livekit.plugins import anthropic

from agent import main, voice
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


def model_in_use() -> str:
    """Return the model a new voice session talks to."""
    llm = voice.voice_session(15).llm
    assert isinstance(llm, anthropic.LLM)
    return llm.model


async def test_the_voice_session_uses_the_model_in_the_environment(monkeypatch):
    assert model_in_use() == "claude-haiku-5-5"
    monkeypatch.setenv("CLAUDE_MODEL", "claude-opus-5-6")
    assert model_in_use() == "claude-opus-5-6"


async def test_lakshmi_listens_for_indian_english():
    stt = voice.voice_session(15).stt
    assert isinstance(stt, inference.STT)
    assert stt._opts.language == "en-IN"
    assert "Indian English" in stt._opts.extra_kwargs["prompt"]


async def test_lakshmi_uses_her_voice_a_little_faster_than_normal():
    tts = voice.voice_session(15).tts
    assert isinstance(tts, inference.TTS)
    assert tts._opts.voice == "Anjali"
    assert tts._opts.extra_kwargs == {"speaking_rate": 1.1}


def test_the_tech_stack_names_the_models_in_use():
    text = (Path(__file__).parents[2] / "docs/TECH_STACK.md").read_text(
        encoding="utf-8"
    )
    speech_to_text = (
        f"`{voice.STT_MODEL}`, set to Indian English (`{voice.STT_LANGUAGE}`)"
    )
    text_to_speech = f"`{voice.TTS_MODEL}`, at {voice.TTS_SPEED} times normal speed"
    for used in [voice.DEFAULT_MODEL, speech_to_text, text_to_speech, voice.TTS_VOICE]:
        assert used in text


async def test_a_lost_connection_to_claude_is_noticed_within_seconds():
    connection = voice.voice_session(15).conn_options.llm_conn_options
    assert (connection.timeout, connection.max_retry) == (5, 1)


async def test_a_stuck_connection_to_claude_is_given_up_on_and_tried_again(monkeypatch):
    monkeypatch.setattr(voice, "SECONDS_TO_CONNECT", 0.05)
    connections = []

    async def never_answer(reader, writer):
        connections.append(writer)
        await reader.read()
        await asyncio.sleep(5)

    server = await asyncio.start_server(never_answer, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    async with httpx2.AsyncClient(transport=voice.ClaudeTransport()) as client:
        with pytest.raises(httpx2.ConnectTimeout):
            await client.get(f"https://127.0.0.1:{port}", timeout=5)
    server.close()
    assert len(connections) == 1 + voice.CONNECTION_RETRIES


async def test_connecting_counts_toward_the_time_limit(monkeypatch):
    async def stuck(self, request):
        await asyncio.Event().wait()

    monkeypatch.setattr(httpx2.AsyncHTTPTransport, "handle_async_request", stuck)
    async with httpx2.AsyncClient(transport=voice.ClaudeTransport()) as client:
        with pytest.raises(httpx2.ReadTimeout):
            await client.get("https://claude.example", timeout=0.05)


async def test_lakshmi_talks_to_claude_over_one_connection():
    llm = voice.voice_session(15).llm
    assert isinstance(llm, anthropic.LLM)
    transport = llm._client._client._transport
    assert isinstance(transport, voice.ClaudeTransport)
    assert transport._pool._http2


def test_the_claude_key_stays_out_of_the_log(caplog):
    with caplog.at_level(logging.DEBUG):
        hpack.Encoder().encode([("x-api-key", "a-made-up-key")])
    assert caplog.text == ""


def test_livekits_own_log_lines_leave_out_what_was_said(caplog):
    said = {"lk.pii.user_input": "My name is Sara.", "language": "en"}
    logging.getLogger("livekit.agents").warning("skipping user input", extra=said)
    [record] = caplog.records
    assert vars(record)["language"] == "en"
    assert "Sara" not in str(vars(record))


def test_an_errors_words_stay_out_of_the_log(caplog):
    said = "My name is Sara."
    try:
        raise ValueError(said)
    except ValueError:
        logging.getLogger("livekit.agents").exception("a tool failed")
        logging.getLogger("asyncio").error(f"Task failed\ntask: {said}")
    assert "ValueError" in caplog.text
    assert "test_agent.py" in caplog.text
    assert "Sara" not in caplog.text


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
