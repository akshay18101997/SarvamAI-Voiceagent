"""A voice and a speaker that take time, so a call can end mid-sentence."""

import asyncio
import time

from livekit import rtc
from livekit.agents import APIConnectOptions, tts
from livekit.agents.types import DEFAULT_API_CONNECT_OPTIONS
from livekit.agents.voice.io import AudioOutput, AudioOutputCapabilities

SAMPLE_RATE = 8000
SECONDS_EACH_TIME = 2


class Speech(tts.ChunkedStream):
    """Two seconds of silence, whatever the words."""

    async def _run(self, output_emitter: tts.AudioEmitter) -> None:
        output_emitter.initialize(
            request_id="1",
            sample_rate=SAMPLE_RATE,
            num_channels=1,
            mime_type="audio/pcm",
        )
        output_emitter.push(bytes(SAMPLE_RATE * SECONDS_EACH_TIME * 2))
        output_emitter.flush()


class Voice(tts.TTS):
    """A voice that needs no speech service."""

    def __init__(self) -> None:
        super().__init__(
            capabilities=tts.TTSCapabilities(streaming=False),
            sample_rate=SAMPLE_RATE,
            num_channels=1,
        )

    def synthesize(
        self,
        text: str,
        *,
        conn_options: APIConnectOptions = DEFAULT_API_CONNECT_OPTIONS,
    ) -> tts.ChunkedStream:
        """Speak some words."""
        return Speech(tts=self, input_text=text, conn_options=conn_options)


class Speaker(AudioOutput):
    """A speaker that plays each sound for as long as it lasts, until it's stopped."""

    def __init__(self) -> None:
        super().__init__(
            label="test", capabilities=AudioOutputCapabilities(pause=False)
        )
        self.playing = asyncio.Event()
        self.end: asyncio.TimerHandle | None = None
        self.seconds = 0.0

    async def capture_frame(self, frame: rtc.AudioFrame) -> None:
        """Take a piece of sound to play."""
        await super().capture_frame(frame)
        if not self.seconds:
            self.on_playback_started(created_at=time.time())
            self.playing.set()
        self.seconds += frame.duration

    def flush(self) -> None:
        """Finish once everything has been played."""
        super().flush()
        if self.seconds:
            loop = asyncio.get_running_loop()
            self.end = loop.call_later(self.seconds, self.finish, False)

    def clear_buffer(self) -> None:
        """Stop at once."""
        if self.end:
            self.end.cancel()
        if self.seconds:
            self.finish(interrupted=True)

    def finish(self, interrupted: bool) -> None:
        """Say how much was played."""
        played, self.seconds, self.end = self.seconds, 0.0, None
        self.playing.clear()
        self.on_playback_finished(playback_position=played, interrupted=interrupted)
