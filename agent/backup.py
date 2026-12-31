"""Deepgram, which hears and speaks for Lakshmi when LiveKit's speech service refuses.

LiveKit's free speech runs out each month. Every call asks LiveKit first, so she goes
back to it on her own once there's credit again.
"""

from livekit.agents import APIConnectOptions, SessionConnectOptions, stt, tts
from livekit.plugins import deepgram

# Deepgram's servers in India, which are the closest to Lakshmi in Mumbai.
SERVERS = "https://api.in.deepgram.com"
STT_MODEL = "nova-3"
STT_LANGUAGE = "en-IN"
TTS_MODEL = "flux-priya-en"
TTS_SPEED = 1.1
# Each service is tried again before the next one, so trying them all again would only
# leave the caller in silence.
ONCE = APIConnectOptions(max_retry=0)
CONNECTIONS = SessionConnectOptions(stt_conn_options=ONCE, tts_conn_options=ONCE)


def deepgrams_hearing() -> stt.STT:
    """Return Deepgram's speech recognition, set to Indian English."""
    return deepgram.STT(
        model=STT_MODEL,
        language=STT_LANGUAGE,
        filler_words=False,  # A yes is checked word for word, so "um" gets in the way.
        numerals=True,  # Numbers are only hidden from what's saved when they're digits.
        base_url=f"{SERVERS}/v1/listen",
        mip_opt_out=True,  # Deepgram doesn't train on the calls.
    )


def deepgrams_voice() -> tts.TTS:
    """Return Deepgram's voice, which is Indian English too."""
    return deepgram.TTSv2(
        model=TTS_MODEL,
        speed=TTS_SPEED,
        base_url=f"{SERVERS}/v2/speak",
        mip_opt_out=True,
    )


def hearing_with_backup(first: stt.STT) -> stt.STT:
    """Return speech recognition that goes on with Deepgram if the first one fails."""
    return stt.FallbackAdapter([first, deepgrams_hearing()])


def voice_with_backup(first: tts.TTS) -> tts.TTS:
    """Return a voice that goes on as Deepgram's if the first one fails.

    A call that has switched keeps the second voice, so it doesn't change again.
    """
    return tts.FallbackAdapter([first, deepgrams_voice()], sticky=True)
