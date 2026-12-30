"""Check how long each reply took, as it's saved and logged."""

import logging

import pytest
from livekit.agents import AgentStateChangedEvent, ConversationItemAddedEvent
from livekit.agents.llm import ChatMessage, MetricsReport

from agent.tests.line import Line
from agent.tests.stub_claude import calls, says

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
        "claude-haiku-5-5 e2e_latency=1.23 llm_node_ttft=0.57 "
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


async def test_the_wait_for_the_key_facts_is_saved(monkeypatch):
    async with Line(
        calls("read_key_facts", card_id="IB-STEADY"), says("Any questions?")
    ) as line:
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
    assert line.record()["turns"][2]["wait_seconds"] == 1.5
