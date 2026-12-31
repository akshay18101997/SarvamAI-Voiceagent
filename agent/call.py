"""One live call: its time limits, what goes wrong on it and how it ends."""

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
    CloseEvent,
    CloseReason,
    ConversationItemAddedEvent,
    ErrorEvent,
    ToolError,
    UserStateChangedEvent,
)
from livekit.agents.llm import ChatMessage, LLMError, StopResponse

from agent.api import Backend, Refused
from agent.saving import Saving
from agent.tool_replies import refused
from agent.waits import Waits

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
        self.waits = Waits()
        self.saving = Saving(backend, self.soon, self.lose_backend)
        self.tasks: set[asyncio.Task[Any]] = set()
        self.timers: list[asyncio.Task[None]] = []
        self.outcome: str | None = None
        self.ending = False
        self.something_saved = False  # An application or a callback.
        self.asked_if_there = False
        self.quiet = True  # Whether she has yet to say anything in this reply.
        self.reply_lost = False
        self.lost_replies = 0
        self.time_nearly_up = False
        self.heard_warning = False
        self.listening = asyncio.Event()
        session.on("conversation_item_added", self.on_item)
        session.on("agent_state_changed", self.on_lakshmis_state)
        session.on("user_state_changed", self.on_callers_state)
        session.on("error", self.on_error)
        session.on("close", self.on_close)

    def soon[Result](self, work: Coroutine[Any, Any, Result]) -> asyncio.Task[Result]:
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
        self.waits.turn_ended_at = time.time()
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

    def still_here(self) -> None:
        """Start timing the silence again, because the customer is doing something."""
        self.asked_if_there = False
        self.session.reset_away_timer()

    def on_lakshmis_state(self, event: AgentStateChangedEvent) -> None:
        """Note when Lakshmi starts to speak, and whether she's waiting to hear more."""
        if event.new_state == "listening":
            self.listening.set()
        else:
            self.listening.clear()
        if event.new_state == "speaking":
            self.waits.lakshmi_started_at = event.created_at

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

    def on_close(self, event: CloseEvent) -> None:
        """Note when a call ended because she could no longer hear, think or speak."""
        if event.reason is CloseReason.ERROR:
            self.outcome = "broke_down"

    async def ask_to_say_it_again(self) -> None:
        """Apologize for a lost reply, after whatever was heard of it.

        If Claude sees the apology, it can take it for a mistake and take it back.
        """
        await self.read_out(self.scripts["reply_lost"])
        self.reply_lost = False

    def on_item(self, event: ConversationItemAddedEvent) -> None:
        """Save something said, with how long the caller waited to hear it."""
        item = event.item
        if not isinstance(item, ChatMessage) or not item.text_content:
            return
        if item.role == "user":
            self.on_callers_words(item, item.text_content)
        else:
            self.on_lakshmis_words(item, item.text_content)

    def on_callers_words(self, item: ChatMessage, text: str) -> None:
        """Save what the caller said, and start timing their wait for an answer."""
        self.asked_if_there = False
        self.waits.start(item.metrics)
        if self.heard_warning:
            self.heard_warning = False
            self.waits.caller_stopped_at = None  # They aren't waiting in silence.
        self.save_turn("caller", text, None)

    def on_lakshmis_words(self, item: ChatMessage, text: str) -> None:
        """Save what Lakshmi said. The first words of a lost reply come here too."""
        if "llm_node_ttft" in item.metrics and not self.reply_lost:
            self.lost_replies = 0
        self.save_turn("lakshmi", text, self.waits.end(item.metrics))

    def save_turn(self, speaker: str, text: str, wait: float | None) -> None:
        """Save one thing said, after everything said before it."""
        self.saving.add(speaker, text, wait)

    def lose_backend(self) -> None:
        """Apologize and end the call, because she can't do anything more on it."""
        self.backend.lost = True
        logger.error("the backend stopped answering")
        self.soon(self.finish(APOLOGY))

    async def ask(self, action: str, **details: Any) -> Any:
        """Do something for Claude, once everything said so far has been saved."""
        await self.saving.caught_up()
        if self.backend.lost:
            raise StopResponse
        started_at = time.time()
        try:
            answer = await self.backend.post(action, **details)
        except Refused as refusal:
            raise ToolError(refused(str(refusal))) from None
        except httpx.HTTPError:
            self.lose_backend()
            raise StopResponse from None
        self.waits.tools_took += time.time() - started_at
        self.something_saved |= action in ("application", "callback")
        return answer

    async def read_out(self, script: str) -> bool:
        """Say approved words Claude doesn't see, and return whether all were heard.

        Claude refuses a request that ends with Lakshmi's own words. After a tool, its
        result tells Claude what was said.
        """
        self.waits.lakshmi_started_at = None
        handle = self.session.say(script, add_to_chat_ctx=False)
        await handle.wait_for_playout()
        said = f"{CUT_OFF} {script}" if handle.interrupted else script
        wait = self.waits.until(self.waits.lakshmi_started_at)
        self.save_turn("lakshmi", said, wait)
        return not handle.interrupted

    def break_the_silence(self) -> None:
        """Say that she's working something out, unless she has said anything already.

        Claude gets on with the answer in the meantime.
        """
        if self.quiet:
            self.quiet = False
            self.soon(self.read_out(self.scripts["working_it_out"]))

    async def say_goodbye(self, outcome: str) -> bool:
        """Say goodbye and hang up, unless the customer speaks before the end of it."""
        if self.ending:
            raise StopResponse
        if not await self.read_out(self.scripts["goodbye"]):
            return False
        self.ending = True
        self.outcome = outcome
        # Nothing that was waiting to be said can come after the goodbye.
        self.session.shutdown(drain=False)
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
        await self.saving.caught_up()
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
            await self.saving.send_unsaved()
            await self.backend.post("end", outcome=self.outcome)
        except Refused:
            logger.error("the backend refused to end the call")
        except httpx.HTTPError:
            return False
        return True
