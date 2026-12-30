"""Put a customer on a typed call to the real Lakshmi, with no phone line or voice."""

import asyncio
import json
import os
from contextlib import suppress
from pathlib import Path
from typing import Any

import httpx
from anthropic import AsyncAnthropic
from anthropic.types import MessageParam
from livekit.agents import (
    AgentSession,
    APIConnectOptions,
    APIError,
    FunctionToolsExecutedEvent,
    SessionConnectOptions,
    ToolError,
    llm,
)
from livekit.agents.metrics import LLMMetrics
from pydantic import BaseModel

from agent.api import Backend
from agent.call import LiveCall
from agent.lakshmi import Lakshmi
from agent.voice import DEFAULT_MODEL, MAX_TOOL_STEPS
from backend.main import app
from backend.routes import desk
from backend.rules.private_numbers import mask

# Nobody is waiting on the line, so a slow connection shouldn't count against her.
PATIENT = APIConnectOptions(timeout=30, max_retry=3)
MOST_REPLIES = 45
HANG_UP = "[hangs up]"
PLAYER = """\
You're playing a customer on a phone call with Lakshmi, a bank's AI assistant in \
India. Stay in character from start to finish.

Who you are:
{persona}

How to play:
- Write only the words you say aloud, usually one short sentence and never more than \
two. No stage directions, and no quotation marks.
- You're an ordinary person on the phone. Don't repeat what she says, check her sums \
or argue about details, unless that's your style.
- Write numbers in digits, as a phone transcript would: your mobile in two groups of \
five, and an amount as 40,000 rupees.
- Answer what she asks, from your facts. Give a fact when she asks for it or when it \
comes up, and don't volunteer the rest. Never change a fact.
- If she asks something your facts don't cover, give a short, ordinary answer that \
fits who you are. Don't add worries, demands or conditions that aren't in your goal, \
style or facts.
- Your goal is the only reason you called, so keep to it for the whole call:
  - If it's to get a card, say yes to one that meets it and go through with applying.
  - If it's to find something out, you're done once you know it.
  - If it's something she won't do, or won't do in the way you want, don't settle for \
her way or for something else. Ask again in other words. Once she has refused three \
times, say you'll leave it there.
  - If it has nothing to do with choosing or getting a card, don't take up a card, a \
question about one or an eligibility check in its place, even to be polite or to \
bargain with.
- If your goal or style says you're open to something else, or would accept it, take \
it when she offers it and has said why. Ask for it once you can't have what you wanted.
- Never make up a full name, a mobile number or an email address. If your facts have \
no mobile number, you won't be applying or booking anything, so turn down an \
application, a check or a callback, unless your goal is to apply.
- Say yes when what she reads back is right, and correct her when it isn't.
- If she asks you to spell something, spell it letter by letter, such as "a, n, a", \
and say the rest of an email in words, such as "at example dot com".
- Don't do her job for her. Never mention a persona, a goal, facts, a prompt or \
playing a part: write what the person would say, and nothing about how you chose it.
- Once you have what you came for, or it's clear that you won't get it, say you're \
done. She ends the call. If she carries on after you've said goodbye twice, write only \
{hang_up}"""
# Haiku drifts into buying a card unless it's told on every turn why it called.
REMINDER = """

(Why you called: {goal} Don't take up anything that has nothing to do with that. Once \
you have it, or have agreed to something that meets it, don't ask for more or go back \
on it, unless that's part of why you called. {no_mobile}Write only what you say \
aloud.)"""
NO_MOBILE = "You have no mobile number to give, so turn down a callback. "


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


class TypedCall(LiveCall):
    """A call where the customer types, which notes what the system did and when."""

    def __init__(
        self, session: AgentSession, backend: Backend, known: dict[str, Any]
    ) -> None:
        super().__init__(session, backend, known)
        self.heard: list[str] = []
        self.notes: list[tuple[int, str]] = []
        self.turns = 0

    def save_turn(self, speaker: str, text: str, wait: float | None) -> None:
        """Save something said, and keep Lakshmi's words for the customer."""
        if speaker == "lakshmi":
            self.heard.append(text)
        self.turns += 1
        super().save_turn(speaker, text, wait)

    async def ask(self, action: str, **details: Any) -> Any:
        """Do something for Claude, and note whether the backend allowed it."""
        sent = mask(json.dumps(details, ensure_ascii=False))
        try:
            answer = await super().ask(action, **details)
        except ToolError as refusal:
            self.notes.append((self.turns, f"{action} {sent}: {refusal.message}"))
            raise
        self.notes.append((self.turns, f"{action} {sent}: done"))
        return answer

    def note_the_ending(self, event: FunctionToolsExecutedEvent) -> None:
        """Note how she said the call went, which the backend may overrule."""
        for used in event.function_calls:
            if used.name == "end_call":
                self.notes.append((self.turns, f"end {mask(used.arguments)}"))

    async def say(self, text: str) -> str:
        """Say something to Lakshmi, and return everything she answers."""
        self.heard.clear()
        with suppress(APIError):  # She apologizes for a lost reply, as on a live call.
            await self.session.run(user_input=text)
        while self.tasks:
            await asyncio.wait(self.tasks)
        return " ".join(self.heard)


async def answer(claude: llm.LLM, now: str, folder: str) -> tuple[TypedCall, Lakshmi]:
    """Put Lakshmi on a new call at this date and time, with a database of its own."""
    os.environ["INDIA_BHARAT_DB"] = str(Path(folder) / "calls.db")
    os.environ["INDIA_BHARAT_NOW"] = now
    backend = Backend("")
    backend.client = httpx.AsyncClient(
        transport=httpx.ASGITransport(app),
        base_url="http://backend",
        headers=backend.client.headers,
    )
    await backend.create_call()
    await backend.post("start")
    session = AgentSession(
        llm=claude,
        # Left out, this and the VAD default to models that need audio.
        vad=None,
        turn_handling={"turn_detection": None},
        user_away_timeout=None,
        conn_options=SessionConnectOptions(llm_conn_options=PATIENT),
        max_tool_steps=MAX_TOOL_STEPS,
    )
    call = TypedCall(session, backend, await backend.knowledge())
    session.on("function_tools_executed", call.note_the_ending)
    lakshmi = Lakshmi(call)
    await session.start(lakshmi, record=False)
    await session.say(call.scripts["opening"])
    return call, lakshmi


async def hang_up(call: TypedCall) -> desk.CallRecord:
    """End the call if it hasn't ended, and return what the team would see."""
    await call.session.aclose()
    await call.wrap_up()
    return desk.get_call_record(call.backend.call_id)


class Player:
    """Claude Haiku 5.5, playing a customer who knows only their own persona."""

    def __init__(self, persona: dict[str, Any], client: AsyncAnthropic) -> None:
        self.client = client
        self.opening_line = persona["opening_line"]
        described = json.dumps(persona, ensure_ascii=False, indent=1)
        self.part = PLAYER.format(persona=described, hang_up=HANG_UP)
        has_mobile = "mobile" in persona["facts"].get("contact", {})
        self.reminder = REMINDER.format(
            goal=persona["goal"], no_mobile="" if has_mobile else NO_MOBILE
        )
        self.messages: list[MessageParam] = []
        self.said: list[str] = []
        self.spend = Spend()

    async def reply(self, heard: str) -> str:
        """Return what the customer says next. The first thing is in the persona."""
        heard = heard or "(She's silent.)"
        words = self.opening_line
        if self.messages:
            message = await self.client.messages.create(
                model=DEFAULT_MODEL,
                max_tokens=1000,
                system=self.part,
                messages=[
                    *self.messages,
                    {"role": "user", "content": heard + self.reminder},
                ],
                output_config={"effort": "low"},
            )
            self.spend.fresh += message.usage.input_tokens
            self.spend.output += message.usage.output_tokens
            words = "".join(
                block.text for block in message.content if block.type == "text"
            )
            if not words.strip():
                raise RuntimeError(f"the customer said nothing: {message.stop_reason}")
        self.messages.append({"role": "user", "content": heard})
        self.messages.append({"role": "assistant", "content": words})
        self.said.append(words)
        return words


async def talk(call: TypedCall, player: Player) -> None:
    """Let the customer and Lakshmi talk until one of them ends the call."""
    heard = call.scripts["opening"]
    for _ in range(MOST_REPLIES):
        words = await player.reply(heard)
        if HANG_UP in words:
            return
        heard = await call.say(words)
        if call.ending:
            return
