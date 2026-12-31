"""Check Lakshmi's eight tools."""

import asyncio
from datetime import date

import pytest
from fastapi.testclient import TestClient

from agent.call import CUT_OFF
from agent.tests.line import APPLICATION, ASHA, CALLBACK, READ_BACK, Line, ended
from agent.tests.stub_claude import calls, ends, says, shows
from backend import exchange_rates
from backend.main import app

pytestmark = pytest.mark.usefixtures("backend")


async def test_a_full_application_from_hello_to_goodbye(monkeypatch):
    steps = []
    async with Line(
        calls("check_eligibility", customer=ASHA),
        says("You're likely to get Voyager. Shall I read its key facts?"),
        calls("read_key_facts", card_id="IB-VOYAGER"),
        says("What's your name, mobile and email?"),
        shows(APPLICATION),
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
    assert steps == [
        "eligibility",
        "card",
        "key-facts",
        "details",
        "application",
        "end",
    ]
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


async def test_a_callback_is_booked_and_then_changed():
    friday = {**CALLBACK, "date": "2027-01-15", "time": "18:30"}
    async with Line(
        shows(CALLBACK),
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


async def test_a_card_replaces_the_one_on_the_page_and_she_knows_it():
    async with Line(
        calls("show_card", card_id="IB-VOYAGER"),
        says("Here."),
        calls("show_card", card_id="IB-HORIZON"),
        says("Here."),
    ) as line:
        await line.say("Tell me about Voyager.")
        await line.say("And Horizon?")
        page = await line.backend.client.get(f"/api/calls/{line.backend.call_id}")
        assert "Only one card shows at a time" in line.tool_result()
    assert page.json()["card"]["name"] == "India Bharat Horizon"


@pytest.mark.parametrize(
    ("card_id", "reminders"),
    [
        ("IB-STEADY", ["23.88 percent", "the months without interest"]),
        ("IB-FAMILY", ["need 15,000 rupees of spending", "stop at 2,500 rupees"]),
        ("IB-EVERYDAY", ["say that they stop at 1,000 rupees a month, even if"]),
        ("IB-VOYAGER", ["give its yearly interest rate of 42 percent"]),
        ("IB-HORIZON", ["give its fee for spending abroad, 1.5 percent."]),
    ],
)
async def test_showing_a_card_brings_a_reminder_of_its_terms(card_id, reminders):
    async with Line(calls("show_card", card_id=card_id), says("Here.")) as line:
        await line.say("Tell me about it.")
        told = line.tool_result()
    assert all(reminder in told for reminder in reminders)
    assert ("When you mention its rewards" in told) == (
        card_id in ("IB-FAMILY", "IB-EVERYDAY")
    )
    assert ("If they owe money" in told) == (card_id == "IB-STEADY")
    assert ("spending abroad" in told) == (card_id in ("IB-VOYAGER", "IB-HORIZON"))


async def test_showing_the_details_puts_them_on_the_page_and_saves_nothing():
    taken = {key: APPLICATION[key] for key in ("full_name", "mobile", "email")}
    async with Line(calls("show_details", details=taken), says(READ_BACK)) as line:
        await line.say("It's asha.menon@example.com")
        path = f"/api/calls/{line.backend.call_id}"
        page = TestClient(app).get(path).json()
        assert "nothing is saved with them yet" in line.tool_result()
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


async def test_she_stops_asking_once_no_card_is_possible():
    so_far = {**dict.fromkeys(ASHA), "age": 27, "has_pan_and_aadhaar": False}
    async with Line(
        calls("check_eligibility", customer=so_far), says("You need both.")
    ) as line:
        await line.say("I don't have an Aadhaar.")
        result = line.tool_result()
    assert "You need both a PAN and an Aadhaar for our cards." in result
    assert "Don't ask them anything else for this check" in result


async def test_she_carries_on_asking_while_a_card_is_possible():
    so_far = {**dict.fromkeys(ASHA), "age": 27, "monthly_income": 30000}
    async with Line(
        calls("check_eligibility", customer=so_far), says("Do you live in India?")
    ) as line:
        await line.say("I earn 30,000.")
        assert "I still need these answers: lives in india" in line.tool_result()


SPENDING = {
    "supermarkets": 0,
    "school_and_bills": 0,
    "other_in_india": 0,
    "abroad_each_time": 100_000,
    "times_abroad_a_year": 12,
    "currency_abroad": "INR",
}


def works_out(first: str = "", **spending: object) -> list[dict]:
    """Return a reply that uses the calculator, perhaps after a few words."""
    return calls("work_out_value", first, spending={**SPENDING, **spending})


async def value_for(**spending: object) -> list[str]:
    """Return what the tool says about some spending, line by line."""
    async with Line(
        works_out("", **spending), says("Horizon leaves you more.")
    ) as line:
        await line.say("Is Horizon or Voyager worth it for me?")
        return line.tool_result().split("\n")


async def test_she_is_given_what_each_card_leaves_after_every_fee():
    lines = await value_for()
    assert lines[:3] == [
        "In rupees, for a year of spending 12 lakh, 12 lakh of it abroad. "
        "The fees include GST. The best comes first.",
        "India Bharat Horizon leaves 21,000: earns 54,000 (36 lakh miles, at 1.5 a "
        "rupee on spending in rupees and 3 a rupee on spending in a foreign currency), "
        "less annual fee 11,800 (waived from 12 lakh 50 thousand of spending a year), "
        "less foreign currency fee 21,200 (1.5 percent).",
        "India Bharat Voyager leaves 4,140: earns 36,000 (24 lakh miles, at 1 a rupee "
        "on spending in rupees and 2 a rupee on spending in a foreign currency), "
        "less annual fee 3,540, less foreign currency fee 28,300 (2 percent).",
    ]
    assert lines[3] == (
        "India Bharat Everyday costs them 37,600: earns 12,000, no annual fee, "
        "less foreign currency fee 49,600 (3.5 percent)."
    )


async def test_she_leaves_the_sums_to_the_screen():
    said = (await value_for())[-1]
    assert said.startswith(
        "India Bharat Horizon and India Bharat Voyager are now side by side on the "
        "customer's screen"
    )
    assert "In one or two short sentences" in said
    assert "miles used for travel booked with us" in said
    everything_at_home = {"abroad_each_time": 0, "supermarkets": 10_000}
    assert "in full. Leave the rest" in (await value_for(**everything_at_home))[-1]


async def test_she_gives_the_sums_herself_when_no_two_cards_are_on_the_screen():
    too_old = {**ASHA, "age": 70}
    async with Line(
        calls("check_eligibility", customer=too_old),
        says("Not at the moment."),
        works_out(),
        says("Horizon would have left more."),
    ) as line:
        await line.say("Can I have Horizon? I'm 70.")
        await line.say("What would it have been worth?")
        said = line.tool_result().split("\n")[-1]
    assert "screen" not in said
    assert "what it earns along with each of its fees" in said


async def test_she_says_she_is_working_it_out_while_claude_works():
    async with Line(works_out(), says("Horizon leaves more.")) as line:
        line.session.output.audio = line.speaker
        asking = asyncio.create_task(line.say("Is it worth its fee?"))
        async with asyncio.timeout(5):
            await line.speaker.playing.wait()
            while len(line.claude.requests) < 2:
                assert line.speaker.playing.is_set()
                await asyncio.sleep(0.01)
        await asking
    assert line.transcript()[1:] == [
        ("caller", "Is it worth its fee?"),
        ("lakshmi", line.scripts["working_it_out"]),
        ("lakshmi", "Horizon leaves more."),
    ]


async def test_she_does_not_say_it_twice_or_after_her_own_words():
    async with Line(
        works_out(first="Good question."),
        says("Horizon."),
        works_out(),
        works_out(abroad_each_time=2000.0),
        says("Horizon again."),
    ) as line:
        await line.say("Is it worth its fee?")
        await line.say("And if I spent more?")
    assert [text for who, text in line.transcript()[1:] if who == "lakshmi"] == [
        "Good question.",
        "Horizon.",
        line.scripts["working_it_out"],
        "Horizon again.",
    ]


async def test_she_can_pass_on_dollars_as_they_were_said(monkeypatch):
    dollar = exchange_rates.ExchangeRate(rupees=93.56, as_of=date(2026, 12, 31))
    monkeypatch.setitem(exchange_rates.RATES, "USD", dollar)
    lines = await value_for(
        abroad_each_time=1000, currency_abroad="USD", other_in_india=20_000
    )
    assert "93.56 rupees to one USD, the rate on 31 December" in lines[1]
    assert "annual fee waived at this spending" in lines[2]


async def test_she_asks_for_rupees_when_a_currency_has_no_rate(monkeypatch):
    monkeypatch.setattr(exchange_rates, "RATES", {})
    lines = await value_for(currency_abroad="USD")
    assert lines[0].endswith("Ask for the amount in rupees.")


async def test_she_has_exactly_the_eight_tools_in_the_plan():
    async with Line(says("Hello.")) as line:
        await line.say("Hi")
    assert {tool["name"] for tool in line.claude.requests[0]["tools"]} == {
        "show_card",
        "work_out_value",
        "check_eligibility",
        "read_key_facts",
        "show_details",
        "start_application",
        "schedule_callback",
        "end_call",
    }
