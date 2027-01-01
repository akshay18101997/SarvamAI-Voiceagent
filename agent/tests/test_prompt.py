"""Check what Claude is sent."""

from collections.abc import Iterator
from typing import Any

import pytest

from agent.tests.line import ASHA, Line
from agent.tests.stub_claude import calls, says

pytestmark = pytest.mark.usefixtures("backend")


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
    assert "Next week: Monday 18 January 2027 (2027-01-18)" in times[0]
    assert "The week after: Monday 25 January 2027 (2027-01-25)" in times[0]
    assert "This week: Friday 15 January 2027 (2027-01-15)" in times[1]
    assert "Saturday" not in times[0]


async def test_a_holiday_isnt_offered_for_a_callback(monkeypatch):
    monkeypatch.setenv("INDIA_BHARAT_NOW", "2027-01-18T10:00:00+05:30")
    async with Line(says("Hello.")) as line:
        await line.say("Hi")
    days = line.claude.requests[0]["messages"][0]["content"][0]["text"]
    assert "Monday 25 January 2027 (2027-01-25), Wednesday 27 January 2027" in days


def parts_of(schema: Any) -> Iterator[dict[str, Any]]:
    """Return a schema and every schema inside it."""
    if isinstance(schema, dict):
        yield schema
    for part in schema.values() if isinstance(schema, dict) else schema:
        if isinstance(part, dict | list):
            yield from parts_of(part)


async def test_a_list_of_choices_has_one_type_because_claude_refuses_two():
    async with Line(says("Hello.")) as line:
        await line.say("Hi")
    tools = line.claude.requests[0]["tools"]
    choices = [part for part in parts_of(tools) if "enum" in part]
    assert choices
    assert all(isinstance(part["type"], str) for part in choices)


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


@pytest.mark.parametrize("model", ["claude-haiku-5-5", "claude-opus-5-6"])
async def test_requests_follow_the_rules_of_opus_5_6(model):
    async with Line(
        says("Hello."),
        calls("check_eligibility", customer=ASHA),
        calls("read_key_facts", card_id="IB-STEADY"),
        says("Any questions?"),
        model=model,
    ) as line:
        await line.say("Hi")
        line.session.say(line.scripts["time_nearly_up"])
        await line.say("Read me the key facts.")
    assert len(line.claude.requests) == 4
    for request in line.claude.requests:
        assert request["model"] == model
        assert request["output_config"] == {"effort": "low"}
        assert request["messages"][-1]["role"] == "user"
        assert request.get("tool_choice", {"type": "auto"})["type"] == "auto"
        assert not {"temperature", "top_p", "top_k", "thinking"} & request.keys()
