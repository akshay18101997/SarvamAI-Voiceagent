"""One live call: what's saved as it goes, its time limits and how it ends."""

import asyncio
import logging
from collections.abc import Coroutine
from contextlib import suppress
from typing import Any

import httpx
from livekit.agents import (
    AgentSession,
    AgentStateChangedEvent,
    ConversationItemAddedEvent,
    ErrorEvent,
    ToolError,
    UserStateChangedEvent,
)
from livekit.agents.llm import ChatMessage, LLMError, StopResponse

from agent.api import Backend, Refused

logger = logging.getLogger("lakshmi")

# The one script that isn't in data/: it's for when the backend can't be reached.
APOLOGY = (
    "I'm sorry, our system has stopped answering, so I can't save anything more "
    "or carry on with this call. Please try again in a little while. Goodbye."
)
CUT_OFF = "[The customer interrupted before the end of this.]"
# Long enough for the key facts, which are the longest thing she says.
SECONDS_TO_FINISH = 60
# After this many in a row, asking the customer to say it again won't help.
LOST_REPLIES_TO_END = 3


class LiveCall:
    """A call in progress."""

    def __init__(
        self, session: AgentSession, backend: Backend, known: dict[str, Any]
    ) -> None:
        self.session = session
        self.backend = backend
        self.known = known
        self.scripts = known["scripts"]
        self.outcome: str | None = None
        self.ending = False
        self.backend_lost = False
        self.asked_if_there = False
        self.reply_lost = False
        self.lost_replies = 0
        self.time_nearly_up = False
        self.heard_warning = False
        self.listening = asyncio.Event()
        self.caller_stopped_at: float | None = None
        self.lakshmi_started_at: float | None = None
        self.saving: asyncio.Task[None] | None = None
        self.tasks: set[asyncio.Task[None]] = set()
        self.timers: list[asyncio.Task[None]] = []
        session.on("conversation_item_added", self.on_item)
        session.on("agent_state_changed", self.on_lakshmis_state)
        session.on("user_state_changed", self.on_callers_state)
        session.on("error", self.on_error)

    def soon(self, work: Coroutine[Any, Any, None]) -> asyncio.Task[None]:
        """Run something alongside the call, and keep hold of it until it's done."""
        task = asyncio.create_task(work)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)
        return task

    def start_clock(self) -> None:
        """Start counting toward the warning and the end of the call."""
        limits = self.known["settings"]["calls"]
        self.timers = [
            self.soon(self.warn_after(limits["warn_after_minutes"] * 60)),
            self.soon(self.end_after(limits["max_minutes"] * 60)),
        ]

    async def warn_after(self, seconds: float) -> None:
        """Note when the time is nearly up."""
        await asyncio.sleep(seconds)
        self.time_nearly_up = True

    async def warn_if_time_is_nearly_up(self) -> None:
        """Say once that the time is nearly up, before replying to the customer.

        Straight after one of her own questions, the customer's answer would cut it off.
        """
        if self.time_nearly_up:
            self.time_nearly_up = False
            self.heard_warning = True
            await self.session.say(self.scripts["time_nearly_up"])

    async def end_after(self, seconds: float) -> None:
        """End the call when its time is up, once she has answered the customer."""
        await asyncio.sleep(seconds)
        with suppress(TimeoutError):
            async with asyncio.timeout(SECONDS_TO_FINISH):
                await self.listening.wait()
        await self.finish(self.scripts["goodbye"])

    def on_callers_state(self, event: UserStateChangedEvent) -> None:
        """Ask a silent caller once whether they're there, then end the call."""
        if event.new_state != "away" or self.ending:
            return
        if self.asked_if_there:
            self.soon(self.finish(self.scripts["goodbye"]))
        else:
            self.asked_if_there = True
            self.soon(self.ask_if_there())

    async def ask_if_there(self) -> None:
        """Ask whether the caller is there, and start timing the silence again."""
        await self.session.say(self.scripts["still_there"])
        self.session.reset_away_timer()

    def on_lakshmis_state(self, event: AgentStateChangedEvent) -> None:
        """Note when Lakshmi starts to speak, and whether she's waiting to hear more."""
        if event.new_state == "listening":
            self.listening.set()
        else:
            self.listening.clear()
        if event.new_state == "speaking":
            self.lakshmi_started_at = event.created_at

    def on_error(self, event: ErrorEvent) -> None:
        """Apologize when a reply from Claude is lost, so she doesn't just go quiet."""
        error = event.error
        if not isinstance(error, LLMError) or error.recoverable or self.ending:
            return
        self.reply_lost = True
        self.lost_replies += 1
        if self.lost_replies == LOST_REPLIES_TO_END:
            self.soon(self.finish(APOLOGY))
        else:
            self.soon(self.ask_to_say_it_again())

    async def ask_to_say_it_again(self) -> None:
        """Apologize for a lost reply, after whatever was heard of it.

        If Claude sees the apology, it can take it for a mistake and take it back.
        """
        await self.read_out(self.scripts["reply_lost"])
        self.reply_lost = False

    def on_item(self, event: ConversationItemAddedEvent) -> None:
        """Save something said, and log how long the caller waited to hear it."""
        item = event.item
        if not isinstance(item, ChatMessage) or not item.text_content:
            return
        if item.role == "user":
            self.asked_if_there = False
            # A late transcript splits a question into two turns, and only the first
            # half has the time the caller stopped.
            self.caller_stopped_at = item.metrics.get(
                "stopped_speaking_at", self.caller_stopped_at
            )
            if self.heard_warning:
                self.heard_warning = False
                self.caller_stopped_at = None  # They aren't waiting in silence.
            self.save_turn("caller", item.text_content, None)
            return
        # The first words of a lost reply come here too.
        if "llm_node_ttft" in item.metrics and not self.reply_lost:
            self.lost_replies = 0
        wait = self.wait_until(item.metrics.get("started_speaking_at"))
        if wait is not None and "llm_node_ttft" in item.metrics:
            logger.info(
                "%s e2e_latency=%.2f llm_node_ttft=%.2f",
                item.metrics.get("llm_metadata", {}).get("model_name"),
                wait,
                item.metrics["llm_node_ttft"],
            )
        self.save_turn("lakshmi", item.text_content, wait)

    def wait_until(self, started_at: float | None) -> float | None:
        """Return how long the caller has waited, or None if this isn't a reply."""
        if started_at is None or self.caller_stopped_at is None:
            return None
        wait = round(started_at - self.caller_stopped_at, 2)
        self.caller_stopped_at = None
        return wait

    def save_turn(self, speaker: str, text: str, wait: float | None) -> None:
        """Save one thing said, after everything said before it."""
        turn = {"speaker": speaker, "text": text, "wait_seconds": wait}
        self.saving = self.soon(self.save(self.saving, turn))

    async def save(
        self, before: asyncio.Task[None] | None, turn: dict[str, Any]
    ) -> None:
        """Send one turn to the backend once the one before has gone."""
        if before:
            await before
        if self.backend_lost:
            return
        try:
            await self.backend.post("turns", **turn)
        except Refused:
            logger.warning("the backend refused to save something said")
        except httpx.HTTPError:
            self.lose_backend()

    def lose_backend(self) -> None:
        """Apologize and end the call, because nothing can be saved any more."""
        self.backend_lost = True
        logger.error("the backend stopped answering")
        self.soon(self.finish(APOLOGY))

    async def ask(self, action: str, **details: Any) -> Any:
        """Do something for Claude, once everything said so far has been saved."""
        if self.saving:
            await self.saving
        if self.backend_lost:
            raise StopResponse
        try:
            return await self.backend.post(action, **details)
        except Refused as refusal:
            raise ToolError(
                "Refused, and nothing was saved. Tell the customer why, "
                f"and what to do next: {refusal}"
            ) from None
        except httpx.HTTPError:
            self.lose_backend()
            raise StopResponse from None

    async def read_out(self, script: str) -> bool:
        """Say approved words Claude doesn't see, and return whether all were heard.

        Claude refuses a request that ends with Lakshmi's own words. After a tool, its
        result tells Claude what was said.
        """
        self.lakshmi_started_at = None
        handle = self.session.say(script, add_to_chat_ctx=False)
        await handle.wait_for_playout()
        said = f"{CUT_OFF} {script}" if handle.interrupted else script
        self.save_turn("lakshmi", said, self.wait_until(self.lakshmi_started_at))
        return not handle.interrupted

    async def say_goodbye(self, outcome: str) -> bool:
        """Say goodbye and hang up, unless the customer speaks before the end of it."""
        if self.ending:
            raise StopResponse
        if not await self.read_out(self.scripts["goodbye"]):
            return False
        self.ending = True
        self.outcome = outcome
        self.session.shutdown()
        return True

    async def finish(self, last_words: str) -> None:
        """Say the last words of the call, right through, and hang up."""
        if self.ending:
            return
        self.ending = True
        await self.session.interrupt(force=True)
        await self.session.say(last_words, allow_interruptions=False)
        self.session.shutdown()

    async def wrap_up(self) -> None:
        """Save what's left, and record how the call ended.

        There's no outcome when the caller hung up or the call was cut short, and the
        backend then works one out from what was saved.
        """
        self.ending = True
        for timer in self.timers:
            timer.cancel()
        if self.saving:
            await self.saving
        try:
            await self.backend.post("end", outcome=self.outcome)
        except (Refused, httpx.HTTPError):
            logger.error("how the call ended wasn't saved")
        await self.backend.client.aclose()
