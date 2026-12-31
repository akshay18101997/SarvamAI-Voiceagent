"""Check what callers hear when Claude or the backend stops answering."""

import httpx
import pytest

from agent import ending
from agent.call import APOLOGY
from agent.tests.line import CALLBACK, READ_BACK, Line, ended
from agent.tests.stub_claude import calls, loses, says, shows

pytestmark = pytest.mark.usefixtures("backend")


@pytest.mark.parametrize("failure", [httpx.ConnectError("down"), 500])
async def test_she_apologizes_and_ends_when_the_backend_stops(monkeypatch, failure):
    async with Line(
        calls("schedule_callback", callback=CALLBACK), says("It's booked!")
    ) as line:

        async def fail(*args, **options):
            if isinstance(failure, int):
                return httpx.Response(failure, request=httpx.Request("POST", "/"))
            raise failure

        monkeypatch.setattr(ending, "SECONDS_TO_SAVE", 0.1)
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
        shows(CALLBACK),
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
