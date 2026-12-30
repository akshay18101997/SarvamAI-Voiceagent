"""Check whole calls, with a scripted Claude and the real backend code."""

import asyncio
import logging
import os
import re

import httpx
import pytest
from fastapi.testclient import TestClient
from livekit.agents import AgentStateChangedEvent, ConversationItemAddedEvent
from livekit.agents.llm import ChatMessage, MetricsReport

from agent import call
from agent.call import APOLOGY, CUT_OFF
from agent.tests.line import APPLICATION, ASHA, CALLBACK, READ_BACK, Line, ended
from agent.tests.stub_claude import calls, ends, loses, says
from backend.main import app

pytestmark = pytest.mark.usefixtures("backend")


async def test_a_full_application_from_hello_to_goodbye(monkeypatch):
    steps = []
    async with Line(
        calls("check_eligibility", customer=ASHA),
        says("You're likely to get Voyager. Shall I read its key facts?"),
        calls("read_key_facts", card_id="IB-VOYAGER"),
        says("What's your name, mobile and email?"),
        says("Asha Menon, 98000 00101, asha.menon@example.com. Do you want to apply?"),
        calls("start_application", application=APPLICATION),
        says("Your reference is A P P, 0 0 0 1."),
        ends(),
    ) as line:
        post = line.backend.post

        async def note(action, **details):
            if action != "turns":
                steps.append(action)
            return await post(action, **details)

        monkeypatch.setattr(line.backend, "post", note)
        await line.say("Yes. I'm 34, I earn 90,000 and I pay 12,500 on loans.")
        await line.say("Yes please, read them.")
        await line.say("Asha Menon, 98000 00101, asha.menon@example.com")
        await line.say("Yes, I'd like to apply.")
        assert "APP-0001" in line.tool_result()
        await line.say("No, that's all.")
        await ended(line)
    assert steps == ["eligibility", "card", "key-facts", "application", "end"]
    record = line.record()
    assert (record["status"], record["outcome"]) == ("ended", "application")
    assert record["application"]["full_name"] == "Asha Menon"
    assert record["application"]["consent_words"] == "Yes, I'd like to apply"
    said = line.transcript()
    assert said[0] == ("lakshmi", line.scripts["opening"])
    assert ("lakshmi", line.scripts["key_facts"]["IB-VOYAGER"]) in said
    assert said[-2:] == [
        ("caller", "No, that's all."),
        ("lakshmi", line.scripts["goodbye"]),
    ]
    assert not line.claude.replies


async def test_an_application_without_the_key_facts_is_refused():
    async with Line(
        calls("check_eligibility", customer=ASHA),
        calls("start_application", application=APPLICATION),
        says("I need to read you the key facts first."),
    ) as line:
        await line.say("Yes, I'd like to apply.")
        assert "Refused, and nothing was saved" in line.tool_result()
        assert "haven't heard all the key facts" in line.tool_result()
    assert line.record()["application"] is None
    assert line.record()["outcome"] == "no_outcome"


async def test_the_key_facts_are_read_word_for_word(monkeypatch):
    async with Line(
        calls("read_key_facts", card_id="IB-STEADY"), says("Any questions?")
    ) as line:
        spoken = []
        say = line.session.say
        monkeypatch.setattr(
            line.session,
            "say",
            lambda text, **options: (
                spoken.append((text, options)) or say(text, **options)
            ),
        )
        await line.say("Read them, please.")
        script = line.scripts["key_facts"]["IB-STEADY"]
        assert spoken == [(script, {"add_to_chat_ctx": False})]
        assert f"You have just read this aloud: {script}" in line.tool_result()
        assert line.claude.requests[-1]["messages"][-1]["role"] == "user"
    assert [read["card_id"] for read in line.record()["key_facts_read"]] == [
        "IB-STEADY"
    ]


async def test_interrupted_key_facts_do_not_count_as_read(monkeypatch):
    async with Line(calls("read_key_facts", card_id="IB-STEADY"), says("Yes?")) as line:
        say = line.session.say
        monkeypatch.setattr(
            line.session,
            "say",
            lambda text, **options: say(text, **options).interrupt(),
        )
        await line.say("Read them, please.")
        assert "don't count as read" in line.tool_result()
        assert line.claude.requests[-1]["messages"][-1]["role"] == "user"
    assert line.record()["key_facts_read"] == []
    assert line.transcript()[2][1].startswith(CUT_OFF)


async def test_the_opening_comes_first_and_needs_nothing_from_claude():
    async with Line() as line:
        pass
    assert line.claude.requests == []
    assert line.transcript() == [("lakshmi", line.scripts["opening"])]
    assert "this is a demo" in line.scripts["opening"].lower()


async def test_the_cached_part_is_the_same_on_calls_at_different_times(monkeypatch):
    async with Line(says("Hello.")) as morning:
        await morning.say("Hi")
    monkeypatch.setenv("INDIA_BHARAT_NOW", "2027-01-15T16:45:00+05:30")
    async with Line(says("Hello.")) as friday:
        await friday.say("Hi")
    [first], [second] = morning.claude.requests, friday.claude.requests
    assert first["system"] == second["system"]
    assert first["tools"] == second["tools"]
    [block] = first["system"]
    assert block["cache_control"]["type"] == "ephemeral"
    times = [
        request["messages"][0]["content"][0]["text"] for request in (first, second)
    ]
    assert "Monday 11 January 2027 at 10:00" in times[0]
    assert "Friday 15 January 2027 at 16:45" in times[1]
    assert "Tuesday 12 January 2027 (2027-01-12)" in times[0]
    assert "Monday 25 January 2027 (2027-01-25)" in times[0]
    assert "Saturday" not in times[0]


async def test_claude_gets_every_record_but_not_the_key_facts_to_reword():
    async with Line(says("Hello.")) as line:
        await line.say("Hi")
    [block] = line.claude.requests[0]["system"]
    known = line.call.known
    assert block["text"].startswith(known["instructions"].strip())
    for each in [*known["cards"], *known["faqs"], *known["objections"]]:
        assert next(iter(each.values())) in block["text"]
    assert known["scripts"]["application_consent"] in block["text"]
    assert "Here are the key facts" not in block["text"]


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


@pytest.mark.parametrize(
    ("in_the_middle_of", "replies"),
    [
        ("a reply", [says("Voyager suits you.")]),
        ("the key facts", [calls("read_key_facts", card_id="IB-STEADY")]),
        ("the goodbye", [ends(stopped=True)]),
        ("the apology for a lost reply", [loses(""), loses("")]),
    ],
)
async def test_her_words_are_saved_when_the_caller_hangs_up(in_the_middle_of, replies):
    async with Line(*replies) as line:
        line.session.output.audio = line.speaker
        line.session.generate_reply(user_input="Yes, please.")
        await line.hang_up()
    said = {
        "a reply": "Voyager suits you.",
        "the key facts": f"{CUT_OFF} {line.scripts['key_facts']['IB-STEADY']}",
        "the goodbye": f"{CUT_OFF} {line.scripts['goodbye']}",
        "the apology for a lost reply": f"{CUT_OFF} {line.scripts['reply_lost']}",
    }
    assert line.transcript()[1:] == [
        ("caller", "Yes, please."),
        ("lakshmi", said[in_the_middle_of]),
    ]


async def test_words_said_while_the_backend_was_away_are_saved_at_the_end(monkeypatch):
    async with Line(says("It's free."), says("You're welcome.")) as line:
        send = line.backend.client.post
        tries, heard = [], []
        line.session.on(
            "conversation_item_added",
            lambda event: heard.append(event.item.text_content),
        )

        async def away(path, **options):
            tries.append(path)
            if len(tries) < 3:
                raise httpx.ConnectError("away")
            return await send(path, **options)

        await line.say("What does Everyday cost?")
        assert line.call.saving.last
        await line.call.saving.last
        monkeypatch.setattr(line.backend.client, "post", away)
        await line.say("Thank you.")
        await ended(line)
    assert heard[2] == "Thank you."
    assert heard[-1] == APOLOGY
    assert [text for _, text in line.transcript()[1:]] == heard
    assert line.record()["status"] == "ended"


async def test_words_are_saved_once_when_only_the_answer_is_lost(monkeypatch):
    async with Line(says("Hello.")) as line:
        send = line.backend.client.post
        lost = []

        async def lose_the_first_answer(path, **options):
            answer = await send(path, **options)
            if not lost:
                lost.append(path)
                raise httpx.ReadTimeout("lost")
            return answer

        assert line.call.saving.last
        await line.call.saving.last
        monkeypatch.setattr(line.backend.client, "post", lose_the_first_answer)
        line.session.shutdown()
        line.call.save_turn("caller", "Bye.", None)
        line.call.ending = True
    assert line.transcript()[1:] == [("caller", "Bye.")]


async def test_the_goodbye_waits_for_a_reference_she_is_about_to_give(monkeypatch):
    async with Line(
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


async def test_a_callback_is_booked_and_then_changed():
    friday = {**CALLBACK, "date": "2027-01-15", "time": "18:30"}
    async with Line(
        says(READ_BACK),
        calls("schedule_callback", callback=CALLBACK),
        says("Booked."),
        calls("schedule_callback", callback=friday),
        says("Changed."),
        ends(),
    ) as line:
        await line.say("It's 98000 00102.")
        await line.say("Yes, that's fine.")
        assert "CB-0001, for Tuesday 12 January at 11:00 AM" in line.tool_result()
        await line.say("Actually, make it Friday at 6:30.")
        assert "CB-0001, for Friday 15 January at 06:30 PM" in line.tool_result()
        await line.say("That's all.")
        await ended(line)
    record = line.record()
    assert record["callback"]["starts_at"] == "2027-01-15T18:30:00+05:30"
    assert record["outcome"] == "callback"


async def test_showing_a_card_puts_it_on_the_page():
    async with Line(calls("show_card", card_id="IB-FAMILY"), says("Here.")) as line:
        await line.say("Tell me about Family.")
        page = await line.backend.client.get(f"/api/calls/{line.backend.call_id}")
    assert page.json()["card"]["name"] == "India Bharat Family"


async def test_showing_the_details_puts_them_on_the_page_and_saves_nothing():
    taken = {key: APPLICATION[key] for key in ("full_name", "mobile", "email")}
    async with Line(calls("show_details", details=taken), says(READ_BACK)) as line:
        await line.say("It's asha.menon@example.com")
        path = f"/api/calls/{line.backend.call_id}"
        page = TestClient(app).get(path).json()
        assert "nothing is saved yet" in line.tool_result()
    assert page["details"] == {**taken, "mobile": "+91 98000 00101"}
    assert page["application"] is None


async def test_each_card_that_is_not_likely_comes_with_its_reason():
    async with Line(
        calls("check_eligibility", customer={**ASHA, "monthly_income": 30000}),
        says("Everyday is likely."),
    ) as line:
        await line.say("I earn 30,000.")
        result = line.tool_result().splitlines()
    assert result[0] == "India Bharat Everyday: likely"
    assert result[1].startswith("India Bharat Family: not at the moment. ")
    assert "income" in result[1]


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


async def test_a_caller_who_hangs_up_leaves_an_outcome():
    async with Line(
        says(READ_BACK), calls("schedule_callback", callback=CALLBACK), says("Booked.")
    ) as line:
        await line.say("It's 98000 00102.")
        await line.say("Yes, that's fine.")
    assert line.record()["outcome"] == "callback"


@pytest.mark.parametrize("failure", [httpx.ConnectError("down"), 500])
async def test_she_apologizes_and_ends_when_the_backend_stops(monkeypatch, failure):
    async with Line(
        calls("schedule_callback", callback=CALLBACK), says("It's booked!")
    ) as line:

        async def fail(*args, **options):
            if isinstance(failure, int):
                return httpx.Response(failure, request=httpx.Request("POST", "/"))
            raise failure

        monkeypatch.setattr(call, "SECONDS_TO_SAVE", 0.1)
        heard = []
        line.session.on(
            "conversation_item_added",
            lambda event: heard.append(event.item.text_content),
        )
        monkeypatch.setattr(line.backend.client, "post", fail)
        await line.say("Yes, that's fine.")
        await ended(line)
    assert heard == ["Yes, that's fine.", APOLOGY]
    assert len(line.claude.requests) <= 1
    assert "saved" not in APOLOGY
    assert "Goodbye" in APOLOGY


async def test_she_apologizes_when_the_connection_drops_in_the_middle_of_a_reply():
    async with Line(loses("The Voyager card has"), says("It's 2,999 rupees.")) as line:
        await line.say("What does Voyager cost?")
        await line.session.wait_for_idle()
        await line.say("What does Voyager cost?")
        sent = line.claude.requests[-1]["messages"]
    assert sent[-1]["role"] == "user"
    assert "lost my connection" not in str(sent)
    assert line.transcript()[1:] == [
        ("caller", "What does Voyager cost?"),
        ("lakshmi", "The Voyager card has"),
        ("lakshmi", line.scripts["reply_lost"]),
        ("caller", "What does Voyager cost?"),
        ("lakshmi", "It's 2,999 rupees."),
    ]


async def test_a_reply_lost_before_its_first_word_is_tried_once_more():
    async with Line(loses(""), says("It's free."), loses(""), loses("")) as line:
        await line.say("What does Everyday cost?")
        await line.say("And Family?")
        await line.session.wait_for_idle()
    assert line.transcript()[1:] == [
        ("caller", "What does Everyday cost?"),
        ("lakshmi", "It's free."),
        ("caller", "And Family?"),
        ("lakshmi", line.scripts["reply_lost"]),
    ]


async def test_a_booking_is_saved_once_when_the_reply_about_it_is_lost():
    async with Line(
        says(READ_BACK),
        calls("schedule_callback", callback=CALLBACK),
        loses("Rohan, your"),
        says("It's booked. The reference is CB-0001."),
    ) as line:
        await line.say("It's 98000 00102.")
        await line.say("Yes, that's fine.")
        await line.session.wait_for_idle()
        await line.say("Yes, that's fine.")
        sent = str(line.claude.requests[-1]["messages"])
    assert "CB-0001" in sent
    assert line.record()["callback"]["reference"] == "CB-0001"
    assert line.record()["outcome"] == "callback"


async def test_the_call_ends_when_three_replies_in_a_row_are_lost():
    lost = [loses("The") for _ in range(3)]
    async with Line(loses("The"), says("It's free."), *lost) as line:
        for _ in range(4):
            await line.say("What does it cost?")
            await line.session.wait_for_idle()
            assert not line.call.ending
        await line.say("What does it cost?")
        await ended(line)
    said = line.transcript()
    assert said.count(("lakshmi", line.scripts["reply_lost"])) == 3
    assert said[-1] == ("lakshmi", APOLOGY)


async def test_she_never_says_booked_when_the_backend_stops_as_she_saves(monkeypatch):
    async with Line(
        calls("schedule_callback", callback=CALLBACK), says("It's booked!")
    ) as line:
        post = line.backend.post

        async def fail_to_book(action, **details):
            if action == "callback":
                raise httpx.ReadTimeout("no answer")
            return await post(action, **details)

        monkeypatch.setattr(line.backend, "post", fail_to_book)
        await line.say("Yes, that's fine.")
        await ended(line)
    assert line.transcript() == [
        ("lakshmi", line.scripts["opening"]),
        ("caller", "Yes, that's fine."),
        ("lakshmi", APOLOGY),
    ]
    assert len(line.claude.requests) == 1
    assert (line.record()["status"], line.record()["callback"]) == ("ended", None)


@pytest.mark.parametrize("model", ["claude-haiku-5-5", "claude-opus-5-6"])
async def test_requests_follow_the_rules_of_opus_5_6(model):
    async with Line(
        says("Hello."),
        calls("read_key_facts", card_id="IB-STEADY"),
        says("Any questions?"),
        model=model,
    ) as line:
        await line.say("Hi")
        line.session.say(line.scripts["time_nearly_up"])
        await line.say("Read me the key facts.")
    assert len(line.claude.requests) == 3
    for request in line.claude.requests:
        assert request["model"] == model
        assert request["output_config"] == {"effort": "low"}
        assert request["messages"][-1]["role"] == "user"
        assert request.get("tool_choice", {"type": "auto"})["type"] == "auto"
        assert not {"temperature", "top_p", "top_k", "thinking"} & request.keys()


async def test_she_has_exactly_the_seven_tools_in_the_plan():
    async with Line(says("Hello.")) as line:
        await line.say("Hi")
    assert {tool["name"] for tool in line.claude.requests[0]["tools"]} == {
        "show_card",
        "check_eligibility",
        "read_key_facts",
        "show_details",
        "start_application",
        "schedule_callback",
        "end_call",
    }


@pytest.mark.parametrize(
    ("kind", "stopped", "decision", "recorded"),
    [
        ("not_allowed", False, "said_no", "stopped"),
        ("not_allowed", False, "undecided", "stopped"),
        ("a_card", True, "said_no", "stopped"),
        ("an_answer", True, "undecided", "stopped"),
        ("own_account", False, "undecided", "question_answered"),
        ("an_answer", False, "said_no", "question_answered"),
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


async def test_a_claim_is_put_right_in_what_is_saved_and_remembered():
    async with Line(says("So you qualify."), says("Yes.")) as line:
        await line.say("I earn 90,000 rupees a month.")
        await line.say("Really?")
    texts = [turn["text"] for turn in line.record()["turns"]]
    assert "So you're likely to qualify." in texts
    assert "you qualify" not in str(line.claude.requests[-1]["messages"])


async def test_a_callback_still_counts_after_a_refusal():
    async with Line(
        says(READ_BACK),
        calls("schedule_callback", callback=CALLBACK),
        says("Your reference is CB-0001."),
        ends("undecided", "not_allowed"),
    ) as line:
        await line.say("Can someone call me?")
        await line.say("Yes, that's fine")
        await line.say("Goodbye.")
    assert line.record()["outcome"] == "callback"


async def test_nothing_said_reaches_the_logs(caplog, capfd):
    caplog.set_level(logging.DEBUG)
    async with Line(
        calls("check_eligibility", customer=ASHA),
        calls("read_key_facts", card_id="IB-VOYAGER"),
        says("I have Asha Menon, 98000 00101 and asha.menon@example.com."),
        calls("start_application", application={**APPLICATION, "mobile": "12345"}),
        calls("start_application", application=APPLICATION),
        says("Thank you, Asha."),
    ) as line:
        await line.say("I'm Asha.")
        await line.say("Yes, I'd like to apply. I like mangoes.")
    assert line.record()["application"]
    ours = [each for each in caplog.records if not each.name.startswith("anthropic")]
    printed = "".join(f"{vars(each)} {each.getMessage()}" for each in ours)
    printed += "".join(capfd.readouterr())
    for private in ["Asha", "98000", "12345", "asha.menon", "mangoes", "like to apply"]:
        assert private not in printed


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


async def test_what_she_says_before_using_a_tool_is_saved_in_order():
    async with Line(
        calls("check_eligibility", first="Let me check that.", customer=ASHA),
        says("You're likely to get Voyager."),
    ) as line:
        line.session.output.audio = line.speaker
        await line.say("I pay 12,500 a month on loans.")
    [first, second] = line.record()["turns"][2:]
    assert (first["text"], second["text"]) == (
        "Let me check that.",
        "You're likely to get Voyager.",
    )
    assert line.record()["eligibility_checks"]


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


async def test_a_private_number_is_hidden_from_the_saved_turns():
    async with Line(says("Please don't share that with me.")) as line:
        await line.say("My Aadhaar is 2345 6789 0123.")
    assert line.transcript()[1] == ("caller", "My Aadhaar is [hidden].")
    assert not re.search(r"2345", str(line.record()))
    assert os.environ["INDIA_BHARAT_DB"]
