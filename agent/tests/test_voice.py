"""Check how Lakshmi listens, thinks and speaks."""

import asyncio
from pathlib import Path

import httpx2
import pytest
from h2.config import H2Configuration
from h2.connection import H2Connection
from h2.events import RequestReceived
from livekit.agents import inference
from livekit.plugins import anthropic

from agent import backup, voice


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
    second = f"`{backup.STT_MODEL}` for hearing, set to `{backup.STT_LANGUAGE}`"
    for used in [
        voice.DEFAULT_MODEL,
        speech_to_text,
        text_to_speech,
        voice.TTS_VOICE,
        second,
        f"`{backup.TTS_MODEL}` for the voice",
    ]:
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


async def test_a_stuck_request_is_tried_again_on_a_new_connection():
    requests_on = []

    async def go_silent_after_one(reader, writer):
        mine = len(requests_on)
        requests_on.append(0)
        state = H2Connection(H2Configuration(client_side=False))
        state.initiate_connection()
        while data := await reader.read(65535):
            for event in state.receive_data(data):
                if isinstance(event, RequestReceived):
                    requests_on[mine] += 1
                    if requests_on[0] != 2 or mine:
                        headers = [(":status", "200")]
                        state.send_headers(event.stream_id, headers, end_stream=True)
            writer.write(state.data_to_send())

    server = await asyncio.start_server(go_silent_after_one, "127.0.0.1", 0)
    address = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}"
    transport = voice.ClaudeTransport()
    transport._pool._http1 = False  # HTTP/2 without a certificate.
    async with httpx2.AsyncClient(transport=transport) as client:
        await client.get(address)
        with pytest.raises(httpx2.ReadTimeout):
            await client.get(address, timeout=0.2)
        assert (await client.get(address, timeout=2)).status_code == 200
    server.close()
    assert requests_on == [2, 1]


async def test_lakshmi_talks_to_claude_over_one_connection():
    llm = voice.voice_session(15).llm
    assert isinstance(llm, anthropic.LLM)
    transport = llm._client._client._transport
    assert isinstance(transport, voice.ClaudeTransport)
    assert transport._pool._http2
