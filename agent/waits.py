"""Time how long the caller waits to hear each reply, and where the time goes."""

import logging

from livekit.agents.llm import MetricsReport
from livekit.agents.metrics import LLMMetrics

logger = logging.getLogger("lakshmi")


def log_request(metrics: LLMMetrics) -> None:
    """Log how long Claude took over one request, and how much it wrote.

    That counts its thinking, and what it asks a tool for. A tool can't start until the
    request is finished.
    """
    logger.info(
        "claude's request duration=%.2f ttft=%.2f tokens=%d",
        metrics.duration,
        metrics.ttft,
        metrics.completion_tokens,
    )


class Waits:
    """The waits on one call. Every time is in seconds, as LiveKit gives it."""

    def __init__(self) -> None:
        self.caller_stopped_at: float | None = None
        self.lakshmi_started_at: float | None = None
        self.turn_ended_at = 0.0
        self.words_took = 0.0
        self.tools_took = 0.0

    def start(self, metrics: MetricsReport) -> None:
        """Start a wait, now that the caller has said something.

        A late transcript splits a question into two turns, and only the first half has
        the time the caller stopped.
        """
        self.caller_stopped_at = metrics.get(
            "stopped_speaking_at", self.caller_stopped_at
        )
        self.words_took = metrics.get("transcription_delay", self.words_took)
        self.tools_took = 0.0

    def end(self, metrics: MetricsReport) -> float | None:
        """Log a reply from Claude, and return how long the caller waited for it."""
        stopped_at = self.caller_stopped_at
        wait = self.until(metrics.get("started_speaking_at"))
        if wait is not None and stopped_at and "llm_node_ttft" in metrics:
            model = metrics.get("llm_metadata", {}).get("model_name")
            voice = metrics.get("tts_node_ttfb", 0) + metrics.get("playback_latency", 0)
            self.log(
                f"{model} llm_node_ttft={metrics['llm_node_ttft']:.2f}",
                wait,
                self.turn_ended_at - stopped_at,
                voice,
            )
        return wait

    def end_script(self, asked_for_at: float) -> float | None:
        """Log approved words, and return how long the caller waited for them."""
        stopped_at, started_at = self.caller_stopped_at, self.lakshmi_started_at
        wait = self.until(started_at)
        if wait is not None and stopped_at and started_at:
            turn_took = self.turn_ended_at - stopped_at
            self.log("approved words", wait, turn_took, started_at - asked_for_at)
        return wait

    def until(self, started_at: float | None) -> float | None:
        """Return how long the caller has waited, or None if this isn't a reply."""
        if started_at is None or self.caller_stopped_at is None:
            return None
        wait = round(started_at - self.caller_stopped_at, 2)
        self.caller_stopped_at = None
        return wait

    def log(self, reply: str, wait: float, turn_took: float, voice: float) -> None:
        """Log where the time went. Whatever no other part accounts for was Claude."""
        logger.info(
            "%s e2e_latency=%.2f "
            "words=%.2f turn_end=%.2f claude=%.2f tools=%.2f voice=%.2f",
            reply,
            wait,
            self.words_took,
            turn_took - self.words_took,
            wait - turn_took - self.tools_took - voice,
            self.tools_took,
            voice,
        )
