"""Check Lakshmi's eight tools."""

import pytest
from fastapi.testclient import TestClient

from agent import tool_replies
from agent.call import CUT_OFF
from agent.tests.line import APPLICATION, ASHA, CALLBACK, READ_BACK, Line, ended
from agent.tests.stub_claude import calls, ends, says, shows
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


@pytest.mark.parametrize("age", [None, 70])
async def test_the_key_facts_wait_until_a_check_makes_the_card_likely(age):
    first = [calls("check_eligibility", customer={**ASHA, "age": age})] if age else []
    async with Line(
        *first,
        calls("read_key_facts", card_id="IB-HORIZON"),
        says("It earns the most miles abroad."),
    ) as line:
        await line.say("I want to know more about Horizon.")
        assert line.tool_result().startswith("Not read.")
        assert "use show_card" in line.tool_result()
    assert line.record()["key_facts_read"] == []
    assert line.scripts["key_facts"]["IB-HORIZON"] not in str(line.transcript())


async def test_she_gives_the_result_of_a_check_before_any_key_facts():
    async with Line(
        calls("check_eligibility", customer=ASHA), says("You're likely.")
    ) as line:
        await line.say("Can I have Voyager?")
        last = line.tool_result().split("\n")[-1]
    assert last.startswith("Give them this result before anything else.")


async def test_the_key_facts_are_read_word_for_word(monkeypatch):
    async with Line(
        calls("check_eligibility", customer=ASHA),
        says("You're likely to get Steady."),
        calls("read_key_facts", card_id="IB-STEADY"),
        says("Any questions?"),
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
        await line.say("Am I likely to get it?")
        await line.say("Read them, please.")
        script = line.scripts["key_facts"]["IB-STEADY"]
        assert spoken == [(script, {"add_to_chat_ctx": False})]
        assert f"You have just read this aloud: {script}" in line.tool_result()
        assert line.claude.requests[-1]["messages"][-1]["role"] == "user"
    assert [read["card_id"] for read in line.record()["key_facts_read"]] == [
        "IB-STEADY"
    ]


async def test_interrupted_key_facts_do_not_count_as_read(monkeypatch):
    async with Line(
        calls("check_eligibility", customer=ASHA),
        says("You're likely to get Steady."),
        calls("read_key_facts", card_id="IB-STEADY"),
        says("Yes?"),
    ) as line:
        say = line.session.say
        monkeypatch.setattr(
            line.session,
            "say",
            lambda text, **options: say(text, **options).interrupt(),
        )
        await line.say("Am I likely to get it?")
        await line.say("Read them, please.")
        assert "don't count as read" in line.tool_result()
        assert line.claude.requests[-1]["messages"][-1]["role"] == "user"
    assert line.record()["key_facts_read"] == []
    assert line.transcript()[4][1].startswith(CUT_OFF)


async def test_the_key_facts_wait_until_the_customer_has_heard_the_result():
    async with Line(
        calls("check_eligibility", customer=ASHA),
        calls("read_key_facts", card_id="IB-STEADY"),
        says("You're likely to get Steady."),
    ) as line:
        await line.say("That's everything.")
        assert "hasn't heard the result of the check yet" in line.tool_result()
    assert line.record()["key_facts_read"] == []


async def test_a_callback_is_booked_and_then_changed():
    friday = {
        **CALLBACK,
        "weekday": "Friday",
        "date": "2027-01-15",
        "time": "18:30",
    }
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
        ("IB-STEADY", ["23.88 percent", "the months without interest", "no rewards"]),
        ("IB-FAMILY", ["need 15,000 rupees of spending", "waived from 1 lakh 80"]),
        ("IB-EVERYDAY", ["say that they stop at 1,000 rupees a month, even if"]),
        ("IB-VOYAGER", ["give its yearly interest rate of 42 percent"]),
        (
            "IB-HORIZON",
            ["fee for spending abroad, 1.5 percent.", "lounge visits of both"],
        ),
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


@pytest.mark.parametrize(
    ("employment", "papers"),
    [("salaried", "salary slips"), ("self_employed", "income tax returns")],
)
def test_only_the_papers_for_their_kind_of_work_are_named(employment, papers):
    told = tool_replies.application_saved({"reference": "APP-0001"}, employment)
    assert f"their Aadhaar and their {papers}, so name only those." in told
