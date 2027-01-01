"""Check that everything said on a call is saved."""

import asyncio
import logging
import os
import re
from contextlib import suppress

import httpx
import pytest

from agent.call import APOLOGY, CUT_OFF
from agent.tests.line import APPLICATION, ASHA, Line, ended
from agent.tests.stub_claude import calls, ends, loses, says, shows

pytestmark = pytest.mark.usefixtures("backend")


@pytest.mark.parametrize(
    ("in_the_middle_of", "replies"),
    [
        ("a reply", [says("Voyager suits you.")]),
        (
            "the key facts",
            [calls("read_key_facts", card_id="IB-STEADY")],
        ),
        ("the goodbye", [ends(stopped=True)]),
        ("the apology for a lost reply", [loses(""), loses("")]),
    ],
)
async def test_her_words_are_saved_when_the_caller_hangs_up(in_the_middle_of, replies):
    async with Line(*replies) as line:
        line.session.output.audio = line.speaker
        line.call.likely_cards = {"IB-STEADY"}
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


async def test_a_claim_is_put_right_in_what_is_saved_and_remembered():
    async with Line(says("So you qualify."), says("Yes.")) as line:
        await line.say("I earn 90,000 rupees a month.")
        await line.say("Really?")
    texts = [turn["text"] for turn in line.record()["turns"]]
    assert "So you're likely to qualify." in texts
    assert "you qualify" not in str(line.claude.requests[-1]["messages"])


async def test_nothing_said_reaches_the_logs(caplog, capfd):
    caplog.set_level(logging.DEBUG)
    async with Line(
        calls("check_eligibility", customer=ASHA),
        says("You're likely to get Voyager."),
        calls("read_key_facts", card_id="IB-VOYAGER"),
        shows(APPLICATION),
        says("I have Asha Menon, 98000 00101 and asha.menon@example.com."),
        calls("start_application", application={**APPLICATION, "mobile": "12345"}),
        calls("start_application", application=APPLICATION),
        says("Thank you, Asha."),
    ) as line:
        await line.say("I'm Asha.")
        await line.say("Yes, read them. It's Asha Menon.")
        await line.say("Yes, I'd like to apply. I like mangoes.")
    assert line.record()["application"]
    ours = [each for each in caplog.records if not each.name.startswith("anthropic")]
    printed = "".join(f"{vars(each)} {each.getMessage()}" for each in ours)
    printed += "".join(capfd.readouterr())
    for private in ["Asha", "98000", "12345", "asha.menon", "mangoes", "like to apply"]:
        assert private not in printed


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


async def test_a_private_number_is_hidden_from_the_saved_turns():
    async with Line(says("Please don't share that with me.")) as line:
        await line.say("My Aadhaar is 2345 6789 0123.")
    assert line.transcript()[1] == ("caller", "My Aadhaar is [hidden].")
    record = {**line.record(), "call_id": "random, so it could have these digits"}
    assert not re.search(r"2345", str(record))
    assert os.environ["INDIA_BHARAT_DB"]


async def test_a_goodbye_heard_while_words_are_sent_still_gives_the_outcome(
    monkeypatch,
):
    async with Line() as line:
        send = line.backend.client.post

        async def finish_the_goodbye(path, **options):
            line.call.outcome = "stopped"
            return await send(path, **options)

        await line.call.saving.caught_up()
        monkeypatch.setattr(line.backend.client, "post", finish_the_goodbye)
        line.call.saving.unsaved.append(
            {"speaker": "lakshmi", "text": "Goodbye.", "wait_seconds": None}
        )
    assert line.record()["outcome"] == "stopped"


async def test_something_said_while_the_call_is_saved_is_saved_once(monkeypatch):
    async with Line() as line:
        await line.call.saving.caught_up()
        send = line.backend.client.post
        to_say = ["Take care."]

        async def speak_meanwhile(path, **options):
            if to_say:
                line.call.save_turn("lakshmi", to_say.pop(), None)
                await asyncio.sleep(0.01)
            return await send(path, **options)

        monkeypatch.setattr(line.backend.client, "post", speak_meanwhile)
        line.call.saving.unsaved.append(
            {"speaker": "caller", "text": "Bye.", "wait_seconds": None}
        )
    assert line.transcript()[1:] == [("caller", "Bye."), ("lakshmi", "Take care.")]
    assert line.record()["status"] == "ended"


async def test_a_tool_cancelled_while_it_waits_leaves_the_saving_alone(monkeypatch):
    async with Line() as line:
        await line.call.saving.caught_up()
        send = line.backend.client.post
        answered = asyncio.Event()

        async def answer_late(path, **options):
            await answered.wait()
            return await send(path, **options)

        monkeypatch.setattr(line.backend.client, "post", answer_late)
        line.call.save_turn("caller", "Voyager, please.", None)
        tool = asyncio.create_task(line.call.ask("card", card_id="IB-VOYAGER"))
        await asyncio.sleep(0.01)
        tool.cancel()
        with suppress(asyncio.CancelledError):
            await tool
        answered.set()
    assert line.transcript()[1:] == [("caller", "Voyager, please.")]
    assert line.record()["status"] == "ended"
