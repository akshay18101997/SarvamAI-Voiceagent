"""Check a call's limits and how it ends."""

import asyncio

import pytest
from livekit.agents import CloseReason
from livekit.agents.llm import ChatMessage

from agent.tests.line import CALLBACK, READ_BACK, Line, ended
from agent.tests.stub_claude import calls, ends, says, shows

pytestmark = pytest.mark.usefixtures("backend")


async def test_silence_gets_one_question_and_then_the_goodbye():
    async with Line(silence_seconds=0.1) as line:
        await ended(line)
    assert line.transcript() == [
        ("lakshmi", line.scripts["opening"]),
        ("lakshmi", line.scripts["still_there"]),
        ("lakshmi", line.scripts["goodbye"]),
    ]
    assert line.record()["outcome"] == "no_outcome"
    assert line.claude.requests == []


async def test_a_caller_who_answers_is_asked_again_only_after_a_new_silence():
    async with Line(says("Good."), silence_seconds=0.5) as line:
        async with asyncio.timeout(5):
            while ("lakshmi", line.scripts["still_there"]) not in line.transcript():
                await asyncio.sleep(0.01)
        await line.say("Yes, I'm here.")
        await ended(line)
    questions = [text for _, text in line.transcript()].count(
        line.scripts["still_there"]
    )
    assert questions == 2


async def test_the_warning_comes_once_after_the_customer_has_spoken():
    async with Line(warn_after_minutes=0) as line:
        agent = line.session.current_agent
        said = ChatMessage(role="user", content=["Yes."])
        await asyncio.sleep(0.05)
        assert line.transcript() == [("lakshmi", line.scripts["opening"])]
        for _ in range(2):
            await agent.on_user_turn_completed(agent.chat_ctx.copy(), said)
    assert line.transcript() == [
        ("lakshmi", line.scripts["opening"]),
        ("lakshmi", line.scripts["time_nearly_up"]),
    ]


async def test_no_warning_comes_before_the_time_is_nearly_up():
    async with Line() as line:
        agent = line.session.current_agent
        said = ChatMessage(role="user", content=["Yes."])
        await agent.on_user_turn_completed(agent.chat_ctx.copy(), said)
    assert line.transcript() == [("lakshmi", line.scripts["opening"])]


async def test_when_time_runs_out_she_says_that_nothing_was_saved():
    async with Line(max_minutes=0.002) as line:
        await ended(line)
    assert line.transcript() == [
        ("lakshmi", line.scripts["opening"]),
        ("lakshmi", line.scripts["time_up_nothing_saved"]),
    ]
    for says_so in ["haven't saved an application", "please call again"]:
        assert says_so in line.scripts["time_up_nothing_saved"]
    assert line.record()["status"] == "ended"


async def test_the_goodbye_waits_for_a_reference_she_is_about_to_give(monkeypatch):
    async with Line(
        shows(CALLBACK),
        says(READ_BACK),
        calls("schedule_callback", callback=CALLBACK),
        says("It's booked, with the reference CB-0001."),
        max_minutes=0.01,
    ) as line:
        post = line.backend.post

        async def book_slowly(action, **details):
            if action == "callback":
                await asyncio.sleep(1)
            return await post(action, **details)

        monkeypatch.setattr(line.backend, "post", book_slowly)
        await line.say("It's 98000 00102.")
        await line.say("Yes, that's fine.")
        await ended(line)
    assert line.transcript()[
        -2:
    ] == [  # Something was saved, so it's the usual goodbye.
        ("lakshmi", "It's booked, with the reference CB-0001."),
        ("lakshmi", line.scripts["goodbye"]),
    ]


async def test_the_real_limits_come_from_the_records():
    async with Line() as line:
        limits = line.call.known["settings"]["calls"]
        assert limits["silence_seconds"] == 15
        assert (limits["warn_after_minutes"], limits["max_minutes"]) == (7, 8)


async def test_a_customer_can_stop_the_goodbye(monkeypatch):
    async with Line(ends(), says("Of course.")) as line:
        say = line.session.say
        monkeypatch.setattr(
            line.session,
            "say",
            lambda text, **options: say(text, **options).interrupt(),
        )
        await line.say("That's all. Oh, one more thing!")
        assert "Carry on with the call" in line.tool_result()
        assert not line.session._closing_task


async def test_a_call_that_breaks_down_is_saved_as_one():
    async with Line() as line:
        line.session._close_soon(reason=CloseReason.ERROR)
        await ended(line)
    assert line.record()["outcome"] == "broke_down"


async def test_a_caller_who_hangs_up_leaves_an_outcome():
    async with Line(
        shows(CALLBACK),
        says(READ_BACK),
        calls("schedule_callback", callback=CALLBACK),
        says("Booked."),
    ) as line:
        await line.say("It's 98000 00102.")
        await line.say("Yes, that's fine.")
    assert line.record()["outcome"] == "callback"


@pytest.mark.parametrize(
    ("kind", "stopped", "decision", "recorded"),
    [
        ("not_allowed", False, "said_no", "stopped"),
        ("not_allowed", False, "undecided", "stopped"),
        ("a_card", True, "said_no", "stopped"),
        ("an_answer", True, "undecided", "stopped"),
        ("own_account", False, "undecided", "question_answered"),
        ("unwanted_call", False, "undecided", "not_interested"),
        ("unwanted_call", True, "undecided", "stopped"),
        ("an_answer", False, "said_no", "not_interested"),
        ("own_account", False, "said_no", "question_answered"),
        ("a_card", False, "went_ahead", "question_answered"),
        ("a_card", False, "no_card_available", "not_eligible"),
        ("a_card", False, "said_no", "not_interested"),
        ("a_card", False, "undecided", "question_answered"),
    ],
)
async def test_the_outcome_comes_from_what_they_called_for(
    kind, stopped, decision, recorded
):
    async with Line(ends(decision, kind, stopped)) as line:
        await line.say("Goodbye.")
    assert line.record()["outcome"] == recorded


async def test_a_callback_still_counts_after_a_refusal():
    async with Line(
        shows(CALLBACK),
        says(READ_BACK),
        calls("schedule_callback", callback=CALLBACK),
        says("Your reference is CB-0001."),
        ends("undecided", "not_allowed"),
    ) as line:
        await line.say("Can someone call me?")
        await line.say("Yes, that's fine")
        await line.say("Goodbye.")
    assert line.record()["outcome"] == "callback"
