"""One live call: what's saved as it goes, its time limits and how it ends."""

import asyncio
import logging
import time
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
from livekit.agents.llm import ChatMessage, LLMError, MetricsReport, StopResponse

from agent.api import Backend, Refused

logger = logging.getLogger("lakshmi")

# The one script that isn't in data/: it's for when the backend can't be reached.
APOLOGY = (
    "I'm sorry, our system has stopped answering, so I can't save anything more "
    "or carry on with this call. Please try again in a little while. Goodbye."
)
CUT_OFF = "[This was cut short before the end.]"
# Long enough for the key facts, which are the longest thing she says.
SECONDS_TO_FINISH = 60
# After this many in a row, asking the customer to say it again won't help.
LOST_REPLIES_TO_END = 3
# How long to go on trying to save the end of a call.
SECONDS_TO_SAVE = 45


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
        self.saved = False  # Whether there's an application or a callback.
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
        self.words_took = 0.0
        self.turn_ended_at = 0.0
        self.tools_took = 0.0
        self.something_saved = False
        self.unsaved: list[dict[str, Any]] = []
        self.turns_saved = 0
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

    async def on_turn_ended(self) -> None:
        """Say once that the time is nearly up, before replying to the customer.

        Straight after one of her own questions, the customer's answer would cut it off.
        """
        self.turn_ended_at = time.time()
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
        last_words = "goodbye" if self.something_saved else "time_up_nothing_saved"
        await self.finish(self.scripts[last_words])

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
            self.words_took = item.metrics.get("transcription_delay", self.words_took)
            self.tools_took = 0.0
            if self.heard_warning:
                self.heard_warning = False
                self.caller_stopped_at = None  # They aren't waiting in silence.
            self.save_turn("caller", item.text_content, None)
            return
        # The first words of a lost reply come here too.
        if "llm_node_ttft" in item.metrics and not self.reply_lost:
            self.lost_replies = 0
        stopped_at = self.caller_stopped_at
        wait = self.wait_until(item.metrics.get("started_speaking_at"))
        if wait is not None and stopped_at and "llm_node_ttft" in item.metrics:
            self.log_wait(item.metrics, wait, self.turn_ended_at - stopped_at)
        self.save_turn("lakshmi", item.text_content, wait)

    def log_wait(self, metrics: MetricsReport, wait: float, turn_took: float) -> None:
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

    def wait_until(self, started_at: float | None) -> float | None:
        """Return how long the caller has waited, or None if this isn't a reply."""
        if started_at is None or self.caller_stopped_at is None:
            return None
        wait = round(started_at - self.caller_stopped_at, 2)
        self.caller_stopped_at = None
        return wait

    def save_turn(self, speaker: str, text: str, wait: float | None) -> None:
        """Save one thing said, after everything said before it."""
        self.unsaved.append({"speaker": speaker, "text": text, "wait_seconds": wait})
        self.saving = self.soon(self.save(self.saving))

    async def save(self, before: asyncio.Task[None] | None) -> None:
        """Save what's been said, once everything before it has gone."""
        if before:
            await before
        if self.backend_lost:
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
        while self.unsaved:
            try:
                await self.backend.post(
                    "turns", place=self.turns_saved, **self.unsaved[0]
                )
                self.turns_saved += 1
            except Refused:
                logger.warning("the backend refused to save something said")
            self.unsaved.pop(0)

    def lose_backend(self) -> None:
        """Apologize and end the call, because she can't do anything more on it."""
        self.backend_lost = True
        logger.error("the backend stopped answering")
        self.soon(self.finish(APOLOGY))

    async def ask(self, action: str, **details: Any) -> Any:
        """Do something for Claude, once everything said so far has been saved."""
        if self.saving:
            await self.saving
        if self.backend_lost:
            raise StopResponse
        started_at = time.time()
        try:
            answer = await self.backend.post(action, **details)
        except Refused as refusal:
            raise ToolError(
                "Refused, and nothing was saved. Tell the customer why, "
                f"and what to do next: {refusal}"
            ) from None
        except httpx.HTTPError:
            self.lose_backend()
            raise StopResponse from None
        self.tools_took += time.time() - started_at
        self.something_saved |= action in ("application", "callback")
        return answer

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
            async with asyncio.timeout(SECONDS_TO_SAVE):
                while not await self.save_the_end():
                    await asyncio.sleep(1)
        except TimeoutError:
            logger.error("the end of the call wasn't saved")
        await self.backend.client.aclose()

    async def save_the_end(self) -> bool:
        """Return whether the backend answered, and so has everything said."""
        try:
            await self.send_unsaved()
            await self.backend.post("end", outcome=self.outcome)
        except Refused:
            logger.error("the backend refused to end the call")
        except httpx.HTTPError:
            return False
        return True
