"""What a test costs."""

from livekit.agents.metrics import LLMMetrics
from pydantic import BaseModel


class Spend(BaseModel):
    """The tokens used on a call, and what they cost."""

    fresh: int = 0
    written_to_cache: int = 0
    cached: int = 0
    output: int = 0

    @property
    def dollars(self) -> float:
        """Return the cost at Claude Haiku 5.5's prices for a million tokens."""
        return (
            self.fresh * 0.10
            + self.written_to_cache * 0.125
            + self.cached * 0.01
            + self.output * 0.50
        ) / 1_000_000

    def add(self, metrics: LLMMetrics) -> None:
        """Count one of Lakshmi's requests."""
        reused = metrics.prompt_cached_tokens + metrics.cache_creation_tokens
        self.fresh += metrics.prompt_tokens - reused
        self.written_to_cache += metrics.cache_creation_tokens
        self.cached += metrics.prompt_cached_tokens
        self.output += metrics.completion_tokens
