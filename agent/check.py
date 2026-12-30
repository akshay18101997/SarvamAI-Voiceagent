"""Check the keys in .env and time Claude: uv run -m agent.check."""

import asyncio
import os
import time
from statistics import median

from aiohttp import ClientError
from livekit import api
from livekit.agents import APIConnectOptions, APIError, function_tool, llm
from livekit.agents.utils import http_context

from agent.backup import deepgrams_hearing, deepgrams_voice
from agent.voice import DEFAULT_MODEL, claude

KEYS = [
    "ANTHROPIC_API_KEY",
    "LIVEKIT_URL",
    "LIVEKIT_API_KEY",
    "LIVEKIT_API_SECRET",
    "AGENT_API_KEY",
    "DESK_PASSCODE",
]
INSTRUCTIONS = "You are on a voice call. Check the backend with your tool when asked."
ROUNDS = 3
# The number has to come back in digits, because only digits are hidden in transcripts.
TO_SAY = "My number is nine eight zero zero zero, zero zero one zero one."


@function_tool
async def check_backend() -> str:
    """Check whether the bank's backend is running."""
    return "ok"


async def round_trip(model: llm.LLM) -> bool:
    """Ask a question that needs a tool, answer it, and return whether it was called."""
    tools: list[llm.Tool] = [check_backend]
    context = llm.ChatContext.empty()
    context.add_message(role="system", content=INSTRUCTIONS)
    context.add_message(role="user", content="Is the backend running? Please check.")
    options = APIConnectOptions(max_retry=0)
    reply = await model.chat(
        chat_ctx=context, tools=tools, conn_options=options
    ).collect()
    if not reply.tool_calls:
        return False
    call = reply.tool_calls[0]
    context.insert(
        [
            llm.FunctionCall(
                call_id=call.call_id, name=call.name, arguments=call.arguments
            ),
            llm.FunctionCallOutput(call_id=call.call_id, output="ok", is_error=False),
        ]
    )
    await model.chat(chat_ctx=context, tools=tools, conn_options=options).collect()
    return True


async def check_claude(name: str) -> str:
    """Return how fast a model starts to answer, or what went wrong."""
    model = claude(name)
    waits: list[float] = []
    model.on("metrics_collected", lambda metrics: waits.append(metrics.ttft))
    try:
        for _ in range(ROUNDS):
            if not await round_trip(model):
                return f"{name}: failed, it didn't call the tool"
    except APIError as error:
        return f"{name}: failed, {error.message}"
    return f"{name}: tool calls work, first output after {median(waits):.2f} s"


async def check_livekit() -> str:
    """Return whether the LiveKit keys work."""
    async with api.LiveKitAPI() as livekit:
        try:
            await livekit.room.list_rooms(api.ListRoomsRequest())
        except (api.TwirpError, ClientError) as error:
            return f"LiveKit: failed, {error}"
    return "LiveKit: connected"


async def check_deepgram() -> str:
    """Have the backup voice say something, and return what the backup heard."""
    if not os.getenv("DEEPGRAM_API_KEY"):
        return "Deepgram: no key, so calls fail when LiveKit's speech credit runs out"
    started_at = time.time()
    try:
        async with http_context.open():
            spoken = await deepgrams_voice().synthesize(TO_SAY).collect()
            heard = await deepgrams_hearing().recognize(spoken)
    except APIError as error:
        return f"Deepgram: failed, {error}"
    words = heard.alternatives[0].text
    return f'Deepgram: said and heard "{words}" in {time.time() - started_at:.1f} s'


async def main() -> None:
    """Check every key, then the services behind them."""
    missing = [key for key in KEYS if not os.getenv(key)]
    if missing:
        print("Missing from .env:", ", ".join(missing))
        return
    print(await check_livekit())
    print(await check_claude(DEFAULT_MODEL))
    print(await check_deepgram())


if __name__ == "__main__":
    asyncio.run(main())
