"""Check that Deepgram takes over when LiveKit's speech service refuses."""

import asyncio

import pytest
from livekit.agents import (
    Agent,
    AgentSession,
    APIConnectOptions,
    APIStatusError,
    CloseReason,
    inference,
    stt,
    tts,
)
from livekit.agents.types import DEFAULT_API_CONNECT_OPTIONS
from livekit.plugins import deepgram

from agent import voice
from agent.backup import CONNECTIONS
from agent.tests.speaker import Speaker, Voice
from agent.tests.stub_claude import StubClaude


@pytest.fixture
def _deepgram_key(monkeypatch):
    monkeypatch.setenv("DEEPGRAM_API_KEY", "a-made-up-key")


class Refusal(tts.ChunkedStream):
    """What a voice service answers once its credit has run out."""

    async def _run(self, output_emitter: tts.AudioEmitter) -> None:
        raise APIStatusError("No credit left", status_code=429, retryable=False)


class RefusingVoice(Voice):
    """A voice service whose credit has run out."""

    def __init__(self) -> None:
        super().__init__()
        self.asked: list[str] = []

    def synthesize(
        self,
        text: str,
        *,
        conn_options: APIConnectOptions = DEFAULT_API_CONNECT_OPTIONS,
    ) -> tts.ChunkedStream:
        """Refuse to speak."""
        self.asked.append(text)
        return Refusal(tts=self, input_text=text, conn_options=conn_options)


def talking_with(voice_service: tts.TTS) -> AgentSession:
    """Return a session with this voice, and a speaker to hear it on."""
    session = AgentSession(
        llm=StubClaude(), tts=voice_service, conn_options=CONNECTIONS
    )
    session.output.audio = Speaker()
    return session


@pytest.mark.usefixtures("_deepgram_key")
async def test_livekit_comes_first_and_deepgram_second():
    session = voice.voice_session(15)
    assert isinstance(session.stt, stt.FallbackAdapter)
    assert isinstance(session.tts, tts.FallbackAdapter)
    assert [type(one) for one in session.stt._stt_instances] == [
        inference.STT,
        deepgram.STT,
    ]
    assert [type(one) for one in session.tts._tts_instances] == [
        inference.TTS,
        deepgram.TTSv2,
    ]
    assert session.stt.capabilities.aligned_transcript == "word"
    assert not any(status.needs_resampling for status in session.tts._status)
    assert session.tts._sticky  # The voice changes once on a call at most.


@pytest.mark.usefixtures("_deepgram_key")
async def test_deepgram_hears_indian_english_in_india_and_never_trains_on_it():
    session = voice.voice_session(15)
    assert isinstance(session.stt, stt.FallbackAdapter)
    assert isinstance(session.tts, tts.FallbackAdapter)
    hearing = session.stt._stt_instances[1]
    speaking = session.tts._tts_instances[1]
    assert isinstance(hearing, deepgram.STT)
    assert isinstance(speaking, deepgram.TTSv2)
    assert hearing._opts.language == "en-IN"
    assert not hearing._opts.filler_words
    assert hearing._opts.numerals  # Numbers are hidden only when they're digits.
    assert speaking._opts.model == "flux-meena-en"
    assert speaking._opts.speed == voice.TTS_SPEED  # As fast as her usual voice.
    for service, address in [
        (hearing, hearing._opts.endpoint_url),
        (speaking, speaking._opts.base_url),
    ]:
        assert address.startswith("https://api.in.deepgram.com/")
        assert service._opts.mip_opt_out


async def test_the_caller_hears_the_second_voice_when_the_first_refuses():
    first = RefusingVoice()
    session = talking_with(tts.FallbackAdapter([first, Voice()], sticky=True))
    await session.start(Agent(instructions=""))
    async with asyncio.timeout(10):
        await session.say("Hello, I'm Lakshmi.")
        await session.say("Is now a good time?")
    assert "Is now a good time?" not in first.asked
    await session.aclose()


async def test_a_call_ends_within_seconds_when_both_voices_refuse():
    session = talking_with(tts.FallbackAdapter([RefusingVoice(), RefusingVoice()]))
    closed = asyncio.get_running_loop().create_future()
    session.on("close", closed.set_result)
    await session.start(Agent(instructions=""))
    async with asyncio.timeout(5):
        for _ in range(CONNECTIONS.max_unrecoverable_errors + 1):
            await session.say("Hello, I'm Lakshmi.")
        assert (await closed).reason is CloseReason.ERROR
