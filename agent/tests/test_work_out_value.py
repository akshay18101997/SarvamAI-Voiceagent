"""Check the tool that works out what a card is worth."""

import asyncio
from datetime import date

import pytest

from agent.tests.line import ASHA, Line
from agent.tests.stub_claude import calls, says
from backend import exchange_rates

pytestmark = pytest.mark.usefixtures("backend")

SPENDING = {
    "supermarkets": 0,
    "school_and_bills": 0,
    "other_in_india": 0,
    "abroad_each_time": 100_000,
    "times_abroad_a_year": 12,
    "trips_abroad_a_year": None,
    "every_month_confirmed": False,
    "currency_abroad": "INR",
    "cashback_on_their_card": None,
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
        "India Bharat Everyday costs them 37,600 more than it earns: earns 12,000, no "
        "annual fee, "
        "less foreign currency fee 49,600 (3.5 percent)."
    )


async def test_she_leaves_the_sums_to_the_screen():
    said = (await value_for())[-1]
    assert said.startswith(
        "India Bharat Horizon and India Bharat Voyager are now side by side on the "
        "customer's screen"
    )
    assert "In about 40 words, say what each" in said
    assert "Then tell them that both are on their screen" in said
    assert "Don't give a fee or an interest rate yet" in said
    assert "miles used for travel booked with us" in said
    everything_at_home = {"abroad_each_time": 0, "supermarkets": 10_000}
    assert "in full. Then tell them" in (await value_for(**everything_at_home))[-1]
    assert "can't see it, give what it earns" in said
    assert "{" not in said


async def test_she_is_told_which_card_comes_out_ahead():
    said = (await value_for())[-1]
    assert (
        "India Bharat Horizon comes out ahead, and leaves 21,000. "
        "India Bharat Voyager leaves 4,140." in said
    )


async def test_she_is_told_plainly_when_a_card_loses_money():
    said = (await value_for(abroad_each_time=10_000, other_in_india=20_000))[-1]
    assert (
        "India Bharat Voyager comes out ahead, and leaves 829. "
        "India Bharat Everyday loses money: it costs them 1,360 more than it earns."
        in said
    )


async def test_she_is_told_when_neither_card_pays_for_itself():
    said = (await value_for(abroad_each_time=10_000))[-1]
    assert "Neither card covers what it costs." in said
    assert "comes closest, and costs them" in said
    assert "comes out ahead," not in said


@pytest.mark.parametrize(
    ("percent", "verdict"),
    [
        (1, "pays back 12,000 a year, before any fee it has. That's 8,960 less than"),
        (2, "That's 3,040 more than the best of ours leaves, so tell them plainly"),
    ],
)
async def test_she_is_told_how_the_card_they_have_compares(percent, verdict):
    lines = await value_for(cashback_on_their_card=percent)
    assert verdict in lines[-2]


async def test_she_asks_how_often_when_a_monthly_amount_does_not_fit_their_trips():
    said = (await value_for(trips_abroad_a_year=5))[-1]
    assert said.startswith("Refused, and nothing was saved.")
    assert "Ask whether that's for an average month across the whole year" in said


async def test_she_asks_about_spending_they_have_not_mentioned():
    said = (await value_for(other_in_india=None))[-1]
    assert said.startswith("Refused, and nothing was saved.")
    assert "Ask how much they'd put on the card in India" in said


async def test_she_says_which_card_they_cannot_have():
    async with Line(
        calls("check_eligibility", customer={**ASHA, "age": 70}),
        says("Not at the moment."),
        works_out(),
        says("Horizon would have left more."),
    ) as line:
        await line.say("Can I have Horizon? I'm 70.")
        await line.say("What would it have been worth?")
        said = line.tool_result().split("\n")[-1]
    assert "can't have India Bharat Horizon or India Bharat Voyager" in said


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
    assert "40 words, give the exchange rate, say what each" in lines[-1]
    assert "annual fee waived at this spending" in lines[2]


async def test_she_asks_for_rupees_when_a_currency_has_no_rate(monkeypatch):
    monkeypatch.setattr(exchange_rates, "RATES", {})
    lines = await value_for(currency_abroad="USD")
    assert lines[0].endswith("Ask for the amount in rupees.")
