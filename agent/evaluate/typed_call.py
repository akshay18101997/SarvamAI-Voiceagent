"""Put a customer on a typed call to the real Lakshmi, with no phone line or voice."""

import asyncio
import json
import os
from contextlib import suppress
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
from livekit.agents import (
    AgentSession,
    APIConnectOptions,
    APIError,
    APIStatusError,
    ErrorEvent,
    FunctionToolsExecutedEvent,
    SessionConnectOptions,
    ToolError,
    llm,
)
from livekit.agents.llm import LLMError
from livekit.agents.metrics import LLMMetrics

from agent.api import Backend
from agent.call import LiveCall
from agent.ending import wrap_up
from agent.lakshmi import Lakshmi
from agent.voice import MAX_TOOL_STEPS
from backend import exchange_rates
from backend.calls.comparison import values_on
from backend.calls.figures import check_figures
from backend.calls.saved import turns_on
from backend.database import transaction
from backend.figures.figure_check import FigureCheck
from backend.main import app
from backend.routes import desk
from backend.rules.private_numbers import mask

# Nobody is waiting on the line, so a slow connection shouldn't count against her.
PATIENT = APIConnectOptions(timeout=30, max_retry=3)
# What Claude's service answers when there's no credit, or a key or request is wrong.
REFUSALS = (400, 401, 402, 403)
# Made up, so that a test expects the same figures whenever it's run.
RUPEES_TO_A_DOLLAR = 90


class TypedCall(LiveCall):
    """A call where the customer types, which notes what the system did and when."""

    def __init__(
        self, session: AgentSession, backend: Backend, known: dict[str, Any]
    ) -> None:
        super().__init__(session, backend, known)
        self.heard: list[str] = []
        self.notes: list[tuple[int, str]] = []
        self.turns = 0
        self.last_request = ""
        self.calculator: list[str] = []
        self.refusal: APIStatusError | None = None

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

    def note_request(self, metrics: LLMMetrics) -> None:
        """Note how long Claude took over its last request, and how much it wrote."""
        tokens = metrics.completion_tokens
        self.last_request = f"{metrics.duration:.1f} s, {tokens} tokens"

    def note_tools(self, event: FunctionToolsExecutedEvent) -> None:
        """Note how long a caller would wait for the calculator to start.

        Note how she said the call went too, because the backend may overrule it.
        """
        for used in event.function_calls:
            if used.name == "work_out_value":
                self.calculator.append(self.last_request)
            if used.name == "end_call":
                self.notes.append((self.turns, f"end {mask(used.arguments)}"))

    def on_error(self, event: ErrorEvent) -> None:
        """Keep a refusal from Claude's service, so that it can end the test."""
        cause = event.error.error if isinstance(event.error, LLMError) else None
        if isinstance(cause, APIStatusError) and cause.status_code in REFUSALS:
            self.refusal = cause
        super().on_error(event)

    async def say(self, text: str) -> str:
        """Say something to Lakshmi, and return everything she answers."""
        self.heard.clear()
        with suppress(APIError):  # She apologizes for a lost reply, as on a live call.
            await self.session.run(user_input=text)
        while self.tasks:
            await asyncio.wait(self.tasks)
        if self.refusal:
            raise self.refusal
        return " ".join(self.heard)


async def answer(claude: llm.LLM, now: str, folder: str) -> tuple[TypedCall, Lakshmi]:
    """Put Lakshmi on a new call at this date and time, with a database of its own."""
    os.environ["INDIA_BHARAT_DB"] = str(Path(folder) / "calls.db")
    os.environ["INDIA_BHARAT_NOW"] = now
    exchange_rates.RATES["USD"] = exchange_rates.ExchangeRate(
        rupees=RUPEES_TO_A_DOLLAR, as_of=datetime.fromisoformat(now).date()
    )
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
    claude.on("metrics_collected", call.note_request)
    session.on("function_tools_executed", call.note_tools)
    lakshmi = Lakshmi(call)
    await session.start(lakshmi, record=False)
    await session.say(call.scripts["opening"])
    return call, lakshmi


def figures_on(call: TypedCall) -> FigureCheck:
    """Check every figure Lakshmi gave on a call, as the team's page does."""
    call_id = call.backend.call_id
    with transaction() as db:
        return check_figures(turns_on(db, call_id), values_on(db, call_id))


async def hang_up(call: TypedCall) -> desk.CallRecord:
    """End the call if it hasn't ended, and return what the team would see."""
    await call.session.aclose()
    await wrap_up(call)
    return desk.get_call_record(call.backend.call_id)
