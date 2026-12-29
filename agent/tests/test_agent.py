import logging

import httpx
import pytest
from livekit.agents import AgentSession, ConversationItemAddedEvent, inference
from livekit.agents.llm import ChatMessage, MetricsReport
from livekit.plugins import anthropic

from agent import main
from agent.main import Lakshmi
from agent.tests.stub_claude import StubClaude, calls, says
from backend.main import AGENT_NAME, app


def stub(model, *replies):
    """Return a stub with the settings the real agent uses."""
    options = main.claude(model)._opts
    return StubClaude(
        *replies,
        model=options.model,
        effort=options.effort,
        max_tokens=options.max_tokens,
        caching=options.caching,
    )


def test_the_backend_sends_for_the_name_she_answers_to():
    assert AGENT_NAME == main.AGENT_NAME == "lakshmi"


def test_her_greeting_says_it_is_a_demo():
    assert "This is a demo" in main.OPENING


async def test_lakshmi_answers_and_uses_her_tool(monkeypatch):
    client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **options: client(transport=httpx.ASGITransport(app), **options),
    )
    llm = stub(main.DEFAULT_MODEL, calls("check_backend"), says("It's up."))
    async with AgentSession(llm=llm) as call:
        await call.start(Lakshmi())
        result = await call.run(user_input="Is the backend running?")
    result.expect.next_event().is_function_call(name="check_backend")
    result.expect.next_event().is_function_call_output(output="ok")
    result.expect.next_event().is_message(role="assistant")
    result.expect.no_more_events()


@pytest.mark.parametrize("model", ["claude-haiku-5-5", "claude-opus-5-6"])
async def test_requests_follow_the_rules_of_opus_5_6(model):
    llm = stub(model, says("Hello."), says("Still there?"))
    async with AgentSession(llm=llm) as call:
        await call.start(Lakshmi())
        await call.say(main.OPENING)
        await call.run(user_input="Hi")
        await call.generate_reply(instructions="Ask if the caller is still there.")
    assert len(llm.requests) == 2
    for request in llm.requests:
        assert request["model"] == model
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
    assert model_in_use() == "claude-haiku-5-5"
    monkeypatch.setenv("CLAUDE_MODEL", "claude-opus-5-6")
    assert model_in_use() == "claude-opus-5-6"


async def test_lakshmi_listens_for_indian_english():
    stt = main.voice_session().stt
    assert isinstance(stt, inference.STT)
    assert stt._opts.language == "en-IN"
    assert "Indian English" in stt._opts.extra_kwargs["prompt"]


async def test_lakshmi_uses_her_voice_a_little_faster_than_normal():
    tts = main.voice_session().tts
    assert isinstance(tts, inference.TTS)
    assert tts._opts.voice == "Anjali"
    assert tts._opts.extra_kwargs == {"speaking_rate": 1.1}


async def test_each_wait_is_logged_without_what_was_said(caplog):
    caplog.set_level(logging.INFO, logger="lakshmi")
    session = main.voice_session()
    waits: MetricsReport = {
        "llm_metadata": {"model_name": "claude-haiku-5-5"},
        "e2e_latency": 1.234,
        "llm_node_ttft": 0.567,
    }
    for item in [
        ChatMessage(role="user", content=["My name is Sara."]),
        ChatMessage(role="assistant", content=["Hello, Sara."], metrics=waits),
    ]:
        session.emit("conversation_item_added", ConversationItemAddedEvent(item=item))
    assert [
        record.getMessage() for record in caplog.records if record.name == "lakshmi"
    ] == ["claude-haiku-5-5 e2e_latency=1.23 llm_node_ttft=0.57"]


async def test_the_wait_is_logged_when_livekit_splits_a_question_in_two(caplog):
    caplog.set_level(logging.INFO, logger="lakshmi")
    session = main.voice_session()
    reply: MetricsReport = {
        "llm_metadata": {"model_name": "claude-haiku-5-5"},
        "started_speaking_at": 102.5,
        "llm_node_ttft": 0.567,
    }
    for item in [
        ChatMessage(
            role="user", content=["What is"], metrics={"stopped_speaking_at": 100.0}
        ),
        ChatMessage(role="user", content=["an annual fee?"]),
        ChatMessage(role="assistant", content=["It's a yearly charge."], metrics=reply),
        ChatMessage(role="assistant", content=["Anything else?"], metrics=reply),
    ]:
        session.emit("conversation_item_added", ConversationItemAddedEvent(item=item))
    assert [
        record.getMessage() for record in caplog.records if record.name == "lakshmi"
    ] == ["claude-haiku-5-5 e2e_latency=2.50 llm_node_ttft=0.57"]


def test_livekits_own_log_lines_leave_out_what_was_said(caplog):
    said = {"lk.pii.user_input": "My name is Sara.", "language": "en"}
    logging.getLogger("livekit.agents").warning("skipping user input", extra=said)
    [record] = caplog.records
    assert vars(record)["language"] == "en"
    assert "Sara" not in str(vars(record))
