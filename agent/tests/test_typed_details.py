"""Check what Lakshmi does when a customer types their details."""

import asyncio
import logging
from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from agent.call import APOLOGY
from agent.tests.line import APPLICATION, ASHA, Line, ended
from agent.tests.stub_claude import calls, ends, says
from agent.typed_details import TypedDetails
from backend.main import app

pytestmark = pytest.mark.usefixtures("backend")

MISHEARD = {
    "full_name": "Asha Menon",
    "mobile": "98000 00101",
    "email": "asha.mennon@example.com",
}
TYPED = {**MISHEARD, "email": "asha.menon@example.com"}
NOBODY = Mock()  # The page sends no details with its messages.


def read_back(details: dict[str, str]) -> list[dict]:
    """Return a reply that reads details back."""
    return says(f"I have {', '.join(details.values())}. Is that right?")


def send(line: Line, details: dict[str, str]) -> Response:
    """Send what was typed on the page to the backend."""
    path = f"/api/calls/{line.backend.call_id}/typed-details"
    return TestClient(app).post(path, json=details)


async def type_in(line: Line, details: dict[str, str]) -> None:
    """Type details on the page, and wait until Lakshmi has answered."""
    assert send(line, details).status_code == 200
    assert await TypedDetails(line.call).on_typed(NOBODY) == ""
    await asyncio.gather(*line.call.tasks - set(line.call.timers))
    await line.session.wait_for_idle()
    await line.call.saving.caught_up()


async def test_she_reads_back_a_typed_email_and_saves_that_one(caplog):
    caplog.set_level(logging.DEBUG)
    async with Line(
        calls("show_details", details=MISHEARD),
        read_back(MISHEARD),
        read_back(TYPED),
        calls("start_application", application=APPLICATION),
        says("It's saved."),
    ) as line:
        await line.backend.post("eligibility", **ASHA)
        await line.backend.post("key-facts", card_id="IB-VOYAGER")
        await line.say("It's Asha Menon, 98000 00101, asha menon at example dot com.")
        await type_in(line, TYPED)
        told = line.claude.requests[2]["messages"][-1]
        assert told["role"] == "user"
        assert TYPED["email"] in str(told["content"])
        assert TYPED["email"] in line.transcript()[-1][1]
        assert line.record()["application"] is None
        await line.say("Yes, I'd like to apply.")
    assert line.record()["application"]["email"] == TYPED["email"]
    ours = [each for each in caplog.records if not each.name.startswith("anthropic")]
    assert TYPED["email"] not in "".join(f"{vars(each)}" for each in ours)


async def test_the_page_can_say_that_someone_is_typing_or_has_typed():
    async with Line() as line:
        caller = Mock()
        typed = TypedDetails(line.call)
        typed.listen(caller)
        listening = [each.args for each in caller.register_rpc_method.call_args_list]
    assert listening == [
        ("typing", typed.on_typing),
        ("details_typed", typed.on_typed),
    ]


async def test_she_doesnt_ask_whether_someone_who_is_typing_is_there():
    async with Line(silence_seconds=0.4) as line:
        typed = TypedDetails(line.call)
        for _ in range(10):
            await typed.on_typing(NOBODY)
            await asyncio.sleep(0.1)
        assert line.transcript() == [("lakshmi", line.scripts["opening"])]
        await ended(line)
    assert ("lakshmi", line.scripts["still_there"]) in line.transcript()


async def test_a_message_without_any_details_changes_nothing():
    async with Line() as line:
        await TypedDetails(line.call).on_typed(NOBODY)
        await asyncio.gather(*line.call.tasks - set(line.call.timers))
        assert line.transcript() == [("lakshmi", line.scripts["opening"])]
        assert line.claude.requests == []


async def test_nothing_is_read_back_after_the_goodbye(monkeypatch):
    async with Line(ends(), read_back(TYPED)) as line:
        await line.backend.post("key-facts", card_id="IB-VOYAGER")
        read_out = line.call.read_out

        async def typed_meanwhile(script):
            heard = await read_out(script)
            assert send(line, TYPED).status_code == 200
            await TypedDetails(line.call).read_back()
            return heard

        monkeypatch.setattr(line.call, "read_out", typed_meanwhile)
        await line.say("That's all.")
        await ended(line)
    assert line.transcript()[-1] == ("lakshmi", line.scripts["goodbye"])


async def test_details_typed_once_the_call_is_ending_get_no_reply():
    async with Line() as line:
        await line.backend.post("key-facts", card_id="IB-VOYAGER")
        line.call.ending = True
        await type_in(line, TYPED)
        assert line.claude.requests == []


async def test_what_she_misheard_never_replaces_what_was_typed():
    async with Line(
        calls("show_details", details=MISHEARD),
        says("Let me check that."),
        read_back(TYPED),
    ) as line:
        await line.backend.post("key-facts", card_id="IB-VOYAGER")
        assert send(line, TYPED).status_code == 200
        await line.say("It's asha menon at example dot com.")
        assert "Refused" in line.tool_result()
        assert TYPED["email"] in line.tool_result()
        await type_in(line, TYPED)
        assert TYPED["email"] in line.transcript()[-1][1]


async def test_she_apologizes_when_she_cant_get_the_typed_details(monkeypatch):
    async with Line() as line:

        async def unreachable():
            raise httpx.ConnectError("down")

        monkeypatch.setattr(line.backend, "details", unreachable)
        await TypedDetails(line.call).on_typed(NOBODY)
        await ended(line)
    assert line.transcript()[-1] == ("lakshmi", APOLOGY)
