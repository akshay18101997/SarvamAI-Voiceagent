"""Check how long each reply took, as it's saved and logged."""

import logging

import pytest
from livekit.agents import AgentStateChangedEvent, ConversationItemAddedEvent
from livekit.agents.llm import ChatMessage, MetricsReport
from livekit.agents.metrics import LLMMetrics

from agent.tests.line import ASHA, Line
from agent.tests.stub_claude import calls, says
from agent.voice import DEFAULT_MODEL, claude

pytestmark = pytest.mark.usefixtures("backend")


def heard(line: Line, *items: ChatMessage) -> None:
    """Tell the call about things said, as LiveKit does."""
    for item in items:
        line.session.emit(
            "conversation_item_added", ConversationItemAddedEvent(item=item)
        )


async def test_each_wait_is_saved_and_logged_without_what_was_said(caplog):
    caplog.set_level(logging.INFO, logger="lakshmi")
    reply: MetricsReport = {
        "llm_metadata": {"model_name": "claude-haiku-5-5"},
        "started_speaking_at": 101.234,
        "llm_node_ttft": 0.567,
        "tts_node_ttfb": 0.2,
    }
    async with Line() as line:
        line.call.waits.turn_ended_at = 100.41
        heard(
            line,
            ChatMessage(
                role="user",
                content=["My name is Sara."],
                metrics={"stopped_speaking_at": 100.0, "transcription_delay": 0.4},
            ),
            ChatMessage(role="assistant", content=["Hello, Sara."], metrics=reply),
            ChatMessage(role="assistant", content=["Anything else?"], metrics=reply),
        )
    waits = [turn["wait_seconds"] for turn in line.record()["turns"]]
    assert waits == [None, None, 1.23, None]
    assert [each.getMessage() for each in caplog.records if each.name == "lakshmi"] == [
        "claude-haiku-5-5 llm_node_ttft=0.57 e2e_latency=1.23 "
        "words=0.40 turn_end=0.01 claude=0.62 tools=0.00 voice=0.20"
    ]


async def test_the_wait_is_saved_when_livekit_splits_a_question_in_two():
    async with Line() as line:
        heard(
            line,
            ChatMessage(
                role="user", content=["What is"], metrics={"stopped_speaking_at": 100.0}
            ),
            ChatMessage(role="user", content=["an annual fee?"]),
            ChatMessage(
                role="assistant",
                content=["It's a yearly charge."],
                metrics={"started_speaking_at": 102.5},
            ),
        )
    assert line.record()["turns"][-1]["wait_seconds"] == 2.5


async def test_a_reply_after_the_time_warning_has_no_wait():
    async with Line() as line:
        line.call.heard_warning = True
        heard(
            line,
            ChatMessage(
                role="user", content=["Yes."], metrics={"stopped_speaking_at": 100.0}
            ),
            ChatMessage(
                role="assistant",
                content=["Thank you."],
                metrics={"started_speaking_at": 109.0},
            ),
        )
    assert line.record()["turns"][-1]["wait_seconds"] is None


async def test_the_wait_for_the_key_facts_is_saved_and_logged(monkeypatch, caplog):
    caplog.set_level(logging.INFO, logger="lakshmi")
    async with Line(
        calls("check_eligibility", customer=ASHA),
        says("You're likely to get Steady."),
        calls("read_key_facts", card_id="IB-STEADY"),
        says("Any questions?"),
    ) as line:
        await line.say("Am I likely to get it?")
        say = line.session.say

        def speak(text, **options):
            started = AgentStateChangedEvent(
                old_state="thinking", new_state="speaking", created_at=101.5
            )
            line.session.emit("agent_state_changed", started)
            line.session.off("agent_state_changed", line.call.on_lakshmis_state)
            return say(text, **options)

        monkeypatch.setattr(line.session, "say", speak)
        line.call.waits.caller_stopped_at = 100.0
        await line.say("Read them, please.")
    assert line.record()["turns"][4]["wait_seconds"] == 1.5
    assert "approved words e2e_latency=1.50 words=0.00 turn_end=" in caplog.text


def test_each_request_to_claude_is_logged_with_its_length(caplog):
    caplog.set_level(logging.INFO, logger="lakshmi")
    metrics = LLMMetrics(
        label="claude",
        request_id="1",
        timestamp=0,
        duration=3.21,
        ttft=3.2,
        cancelled=False,
        completion_tokens=412,
        prompt_tokens=20_000,
        prompt_cached_tokens=19_000,
        total_tokens=20_412,
        tokens_per_second=128,
    )
    claude(DEFAULT_MODEL).emit("metrics_collected", metrics)
    assert "claude's request duration=3.21 ttft=3.20 tokens=412" in caplog.text
