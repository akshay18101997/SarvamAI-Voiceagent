"""Check how Lakshmi is set up."""

import logging
import os
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import httpx
import pytest
from fastapi.testclient import TestClient
from livekit.agents import AgentSession, inference
from livekit.agents.types import NOT_GIVEN
from livekit.plugins import anthropic

from agent import main
from agent.call import APOLOGY
from agent.tests.stub_claude import StubClaude
from backend.main import AGENT_NAME, app


def test_the_backend_sends_for_the_name_she_answers_to():
    assert AGENT_NAME == main.AGENT_NAME == "lakshmi"


def model_in_use() -> str:
    """Return the model a new voice session talks to."""
    llm = main.voice_session(15).llm
    assert isinstance(llm, anthropic.LLM)
    return llm.model


async def test_the_voice_session_uses_the_model_in_the_environment(monkeypatch):
    assert model_in_use() == "claude-haiku-5-5"
    monkeypatch.setenv("CLAUDE_MODEL", "claude-opus-5-6")
    assert model_in_use() == "claude-opus-5-6"


async def test_lakshmi_listens_for_indian_english():
    stt = main.voice_session(15).stt
    assert isinstance(stt, inference.STT)
    assert stt._opts.language == "en-IN"
    assert "Indian English" in stt._opts.extra_kwargs["prompt"]


async def test_lakshmi_uses_her_voice_a_little_faster_than_normal():
    tts = main.voice_session(15).tts
    assert isinstance(tts, inference.TTS)
    assert tts._opts.voice == "Anjali"
    assert tts._opts.extra_kwargs == {"speaking_rate": 1.1}


def test_the_tech_stack_names_the_models_in_use():
    text = (Path(__file__).parents[2] / "docs/TECH_STACK.md").read_text(
        encoding="utf-8"
    )
    speech_to_text = (
        f"`{main.STT_MODEL}`, set to Indian English (`{main.STT_LANGUAGE}`)"
    )
    text_to_speech = f"`{main.TTS_MODEL}`, at {main.TTS_SPEED} times normal speed"
    for used in [main.DEFAULT_MODEL, speech_to_text, text_to_speech, main.TTS_VOICE]:
        assert used in text


async def test_a_lost_connection_to_claude_is_noticed_within_seconds():
    connection = main.voice_session(15).conn_options.llm_conn_options
    assert (connection.timeout, connection.max_retry) == (5, 1)


def test_livekits_own_log_lines_leave_out_what_was_said(caplog):
    said = {"lk.pii.user_input": "My name is Sara.", "language": "en"}
    logging.getLogger("livekit.agents").warning("skipping user input", extra=said)
    [record] = caplog.records
    assert vars(record)["language"] == "en"
    assert "Sara" not in str(vars(record))


class Job:
    """A call sent to Lakshmi, with a scripted Claude and no real room."""

    def __init__(self, monkeypatch, in_terminal: bool = False) -> None:
        self.api = TestClient(app)
        self.call_id = self.api.post("/api/calls").json()["call_id"]
        self.claude = StubClaude()
        self.session = AgentSession(llm=self.claude)
        self.heard: list[str] = []
        self.session.on(
            "conversation_item_added",
            lambda event: self.heard.append(event.item.text_content),
        )
        self.ctx = Mock(room=NOT_GIVEN, delete_room=AsyncMock())
        self.ctx.job.room.name = self.call_id
        self.ctx.is_fake_job.return_value = in_terminal
        self.silence: list[float | None] = []

        def voice_session(silence_seconds):
            self.silence.append(silence_seconds)
            return self.session

        monkeypatch.setattr(main, "voice_session", voice_session)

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
