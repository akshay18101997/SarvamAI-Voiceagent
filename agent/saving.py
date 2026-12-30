"""Save everything said on a call, in the order it was said."""

import asyncio
import logging
from collections.abc import Callable, Coroutine
from typing import Any

import httpx

from agent.api import Backend, Refused

logger = logging.getLogger("lakshmi")


class Saving:
    """What's been said on one call, and how much of it the backend has."""

    def __init__(
        self,
        backend: Backend,
        soon: Callable[[Coroutine[Any, Any, None]], asyncio.Task[None]],
        lose_backend: Callable[[], None],
    ) -> None:
        self.backend = backend
        self.soon = soon
        self.lose_backend = lose_backend
        self.unsaved: list[dict[str, Any]] = []
        self.turns_saved = 0
        self.last: asyncio.Task[None] | None = None
        # The end of the call sends what's left too, so only one of them can at a time.
        self.sending = asyncio.Lock()

    def add(self, speaker: str, text: str, wait: float | None) -> None:
        """Save one thing said, after everything said before it."""
        self.unsaved.append({"speaker": speaker, "text": text, "wait_seconds": wait})
        self.last = self.soon(self.save_after(self.last))

    async def caught_up(self) -> None:
        """Wait until everything said so far has gone, or can't.

        A tool can be cancelled while it waits here, and the saving has to go on.
        """
        if self.last:
            await asyncio.shield(self.last)

    async def save_after(self, before: asyncio.Task[None] | None) -> None:
        """Save what's been said, once everything before it has gone."""
        if before:
            await before
        if self.backend.lost:
            return
        try:
            await self.send_unsaved()
        except httpx.HTTPError:
            self.lose_backend()

    async def send_unsaved(self) -> None:
        """Send everything that isn't saved yet, oldest first.

        When only the backend's answer is lost, the turn is sent again, and its place
        tells the backend that it already has it.
        """
        async with self.sending:
            while self.unsaved:
                try:
                    await self.backend.post(
                        "turns", place=self.turns_saved, **self.unsaved[0]
                    )
                    self.turns_saved += 1
                except Refused:
                    logger.warning("the backend refused to save something said")
                self.unsaved.pop(0)
