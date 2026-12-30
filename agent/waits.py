"""Time how long the caller waits to hear each reply, and where the time goes."""

import logging

from livekit.agents.llm import MetricsReport

logger = logging.getLogger("lakshmi")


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
            self.log(metrics, wait, self.turn_ended_at - stopped_at)
        return wait

    def until(self, started_at: float | None) -> float | None:
        """Return how long the caller has waited, or None if this isn't a reply."""
        if started_at is None or self.caller_stopped_at is None:
            return None
        wait = round(started_at - self.caller_stopped_at, 2)
        self.caller_stopped_at = None
        return wait

    def log(self, metrics: MetricsReport, wait: float, turn_took: float) -> None:
        """Log where the time went. Whatever no other part accounts for was Claude."""
        voice = metrics.get("tts_node_ttfb", 0.0) + metrics.get("playback_latency", 0.0)
        logger.info(
            "%s e2e_latency=%.2f llm_node_ttft=%.2f "
            "words=%.2f turn_end=%.2f claude=%.2f tools=%.2f voice=%.2f",
            metrics.get("llm_metadata", {}).get("model_name"),
            wait,
            metrics.get("llm_node_ttft", 0.0),
            self.words_took,
            turn_took - self.words_took,
            wait - turn_took - self.tools_took - voice,
            self.tools_took,
            voice,
        )
