import httpx
from livekit.agents import AgentSession
from livekit.plugins import anthropic

from agent import main
from agent.main import Noor
from agent.tests.stub_claude import StubClaude, calls, says
from backend.main import app


def opus(*replies):
    """Return a stub with the settings the real agent uses."""
    options = main.claude("claude-opus-5-6")._opts
    return StubClaude(
        *replies,
        model=options.model,
        effort=options.effort,
        max_tokens=options.max_tokens,
        caching=options.caching,
    )


async def test_noor_answers_and_uses_her_tool(monkeypatch):
    client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **options: client(transport=httpx.ASGITransport(app), **options),
    )
    async with AgentSession(llm=opus(calls("check_backend"), says("It's up."))) as call:
        await call.start(Noor())
        result = await call.run(user_input="Is the backend running?")
    result.expect.next_event().is_function_call(name="check_backend")
    result.expect.next_event().is_function_call_output(output="ok")
    result.expect.next_event().is_message(role="assistant")
    result.expect.no_more_events()


async def test_requests_follow_the_rules_of_opus_5_6():
    llm = opus(says("Hello."), says("Still there?"))
    async with AgentSession(llm=llm) as call:
        await call.start(Noor())
        await call.say(main.OPENING)
        await call.run(user_input="Hi")
        await call.generate_reply(instructions="Ask if the caller is still there.")
    assert len(llm.requests) == 2
    for request in llm.requests:
        assert request["model"] == "claude-opus-5-6"
        assert request["output_config"] == {"effort": "low"}
        assert request["messages"][-1]["role"] == "user"
        assert request.get("tool_choice", {"type": "auto"})["type"] == "auto"
        assert not {"temperature", "top_p", "top_k", "thinking"} & request.keys()


def model_in_use() -> str:
    """Return the model a new voice session talks to."""
    llm = main.voice_session().llm
    assert isinstance(llm, anthropic.LLM)
    return llm.model


async def test_the_voice_session_uses_the_model_in_the_environment(monkeypatch):
    assert model_in_use() == "claude-opus-5-6"
    monkeypatch.setenv("CLAUDE_MODEL", "claude-haiku-5-5")
    assert model_in_use() == "claude-haiku-5-5"
