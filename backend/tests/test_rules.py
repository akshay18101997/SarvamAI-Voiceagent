"""Check the bank's rules, with made-up numbers and a fixed clock."""

import asyncio
import json
import os
import sys
from datetime import datetime, time, timedelta
from pathlib import Path

import pytest

from backend import clock, records
from backend.records import BANK
from backend.rules.callback_times import callback_refusal
from backend.rules.consent import were_said
from backend.rules.eligibility import Customer, check_card, check_eligibility
from backend.rules.private_numbers import mask, mask_split

EXAMPLES = json.loads(Path("data/eligibility_examples.json").read_text("utf-8"))
MONDAY = datetime.fromisoformat("2027-01-11T10:00:00+05:30")


def customer(example: dict) -> Customer:
    """Return the customer an example describes."""
    return Customer(**{name: example[name] for name in Customer.model_fields})


def refusal(when: str, company: records.Company = BANK.company) -> str | None:
    """Return why a callback is refused on Monday January 11, 2027 at 10:00."""
    start = datetime.fromisoformat(when)
    return callback_refusal(start.date(), start.time(), MONDAY, company)


@pytest.mark.parametrize("example", EXAMPLES, ids=lambda each: each["example_id"])
def test_each_example_gets_its_cards_and_reasons(example):
    checks = check_eligibility(customer(example), BANK.cards, BANK.eligibility)
    assert [check.card_id for check in checks if check.likely] == example[
        "likely_cards"
    ]
    refused = {check.card_id: check for check in checks if not check.likely}
    assert {card: check.failed_rule for card, check in refused.items()} == example[
        "reasons"
    ]
    for check in refused.values():
        assert check.reason == BANK.eligibility.reasons[check.failed_rule or ""]


@pytest.mark.parametrize(
    ("age", "failed"), [(20, "age"), (21, None), (65, None), (66, "age")]
)
def test_the_first_and_last_ages_count(age, failed):
    person = customer({**EXAMPLES[0], "age": age})
    checks = check_eligibility(person, BANK.cards[:1], BANK.eligibility)
    assert [check.failed_rule for check in checks] == [failed]


@pytest.mark.parametrize("card", BANK.cards, ids=lambda card: card.card_id)
def test_a_cards_own_minimum_income_counts_and_a_rupee_less_does_not(card):
    enough = {**EXAMPLES[1], "monthly_income": card.min_monthly_income}
    short = {**enough, "monthly_income": card.min_monthly_income - 1}
    assert check_card(card, customer(enough), BANK.eligibility).likely
    check = check_card(card, customer(short), BANK.eligibility)
    assert check.failed_rule == "income"


@pytest.mark.parametrize(("debt", "failed"), [(100000, None), (100000.01, "debt")])
def test_debt_of_half_of_income_counts_and_more_does_not(debt, failed):
    person = {**EXAMPLES[0], "monthly_income": 200000, "monthly_debt_payments": debt}
    check = check_card(BANK.cards[0], customer(person), BANK.eligibility)
    assert check.failed_rule == failed


def test_the_ages_and_incomes_come_from_the_records():
    young = customer(EXAMPLES[2])
    eligibility = BANK.eligibility.model_copy(update={"min_age": young.age})
    everyday = BANK.cards[0]
    assert not check_card(everyday, young, BANK.eligibility).likely
    assert check_card(everyday, young, eligibility).likely
    dearer = everyday.model_copy(
        update={"min_monthly_income": young.monthly_income + 1}
    )
    assert check_card(dearer, young, eligibility).failed_rule == "income"


@pytest.mark.parametrize(
    "when",
    [
        "2027-01-11T11:00",
        "2027-01-12T10:00",
        "2027-01-12T11:00",
        "2027-01-15T18:30",
        "2027-01-25T11:00",
    ],
)
def test_callback_times_we_accept(when):
    assert refusal(when) is None


@pytest.mark.parametrize(
    ("when", "reason"),
    [
        ("2027-01-11T10:30", "at least 60 minutes' notice"),
        ("2027-01-08T11:00", "at least 60 minutes' notice"),
        ("2027-01-11T11:15", "start every 30 minutes"),
        ("2027-01-12T09:30", "from 10 AM to 7 PM India time"),
        ("2027-01-12T19:00", "The last call starts at 6:30 PM"),
        ("2027-01-12T21:00", "The last call starts at 6:30 PM"),
        ("2027-01-16T11:00", "We call Monday to Friday"),
        ("2027-01-26T11:00", "up to 14 days ahead"),
    ],
)
def test_callback_times_we_refuse(when, reason):
    said = refusal(when) or "accepted"
    assert reason in said
    assert "We call Monday to Friday, from 10 AM to 7 PM India time." in said


def test_the_callback_hours_come_from_the_records():
    hours = BANK.company.callbacks.model_copy(
        update={"opens": time(9), "days": ["Tuesday", "Saturday"]}
    )
    company = BANK.company.model_copy(update={"callbacks": hours})
    assert refusal("2027-01-12T09:30", company) is None
    assert refusal("2027-01-16T11:00", company) is None
    assert refusal("2027-01-13T11:00", company)


def test_the_clock_can_be_fixed(monkeypatch):
    monkeypatch.setenv("INDIA_BHARAT_NOW", "2027-01-11T04:30:00+00:00")
    assert clock.now(BANK.company).isoformat() == MONDAY.isoformat()


async def test_the_clock_is_in_india_wherever_the_computer_is():
    code = (
        "from datetime import datetime; from backend import clock, records; "
        "print(datetime.now().astimezone().isoformat()); "
        "print(clock.now(records.load().company).isoformat())"
    )
    environment = {**os.environ, "TZ": "XYZ3"}
    environment.pop("INDIA_BHARAT_NOW", None)
    process = await asyncio.create_subprocess_exec(
        sys.executable, "-c", code, env=environment, stdout=asyncio.subprocess.PIPE
    )
    output, _ = await process.communicate()
    computer, bank = output.decode().split()
    assert computer.endswith("-03:00")
    assert bank.endswith("+05:30")
    gap = datetime.fromisoformat(bank) - datetime.fromisoformat(computer)
    assert abs(gap) < timedelta(minutes=1)


@pytest.mark.parametrize(
    "said",
    [
        "4111 1111 1111 1111",
        "4111-1111-1111-1111",
        "4222222222222",
        "3782 822463 10005",
        "4111 1111 1111 1111 123",
        "2345 6789 0123",
        "234567890123",
        "2345-6789-0123",
        "2345, 6789, 0123",
        "9876 5432 1012",
        "91 98000 00101",
        "+91 2345 6789 01",
        "ABCDE1234F",
        "abcde1234f",
        "ABCDE 1234 F",
        "A B C D E 1 2 3 4 F",
    ],
)
def test_private_numbers_are_hidden(said):
    assert mask(said) == "[hidden]"
    assert mask(f"It's {said}, thanks.") == "It's [hidden], thanks."


@pytest.mark.parametrize(
    ("said", "saved"),
    [
        ("my OTP is 482913", "my OTP is [hidden]"),
        ("the CVV is 123", "the CVV is [hidden]"),
        ("My PIN is 4 8 2 9.", "My PIN is [hidden]."),
        ("482913 is my OTP", "[hidden] is my OTP"),
        (
            "+91 98000 00101, Aadhaar 2345 6789 0123",
            "+91 98000 00101, Aadhaar [hidden]",
        ),
        ("98000 00101 and ABCDE1234F", "98000 00101 and [hidden]"),
    ],
)
def test_only_the_private_part_is_hidden(said, saved):
    assert mask(said) == saved


@pytest.mark.parametrize(
    "said",
    [
        "+91 98000 00101",
        "+919800000101",
        "+91-98000-00101",
        "98000 00101",
        "9800000101",
        "Try 98000 00101 or 70000 00102.",
        "98000 00101 98000 00102",
        "1,25,000",
        "125000",
        "I earn \u20b912,50,000 a year",
        "It costs 1234 a month",
        "January 11, 2027 at 18:30",
    ],
)
def test_mobiles_and_amounts_are_kept(said):
    assert mask(said) == said


def after(*turns: str) -> list[str]:
    """Return a conversation once each turn is saved. Lakshmi's start with a dash."""
    saved: list[tuple[str, str]] = []
    for turn in turns:
        speaker = "lakshmi" if turn.startswith("-") else "caller"
        texts = mask_split([*saved, (speaker, mask(turn))])
        speakers = [who for who, _ in saved] + [speaker]
        saved = list(zip(speakers, texts, strict=True))
    return [text for _, text in saved]


@pytest.mark.parametrize(
    ("said", "saved"),
    [
        (["It's 2345 6789", "0123"], ["It's [hidden]", "[hidden]"]),
        (["2345", "6789", "0123."], ["[hidden]", "[hidden]", "[hidden]."]),
        (["It's 2345 67.", "89 0123, okay?"], ["It's [hidden].", "[hidden], okay?"]),
        (["2345, 6789,", "0123"], ["[hidden],", "[hidden]"]),
        (["2345-6789-", "0123"], ["[hidden]-", "[hidden]"]),
        (["It's 4111 1111", "1111 1111"], ["It's [hidden]", "[hidden]"]),
        (["4111", "1111", "1111", "1111"], ["[hidden]"] * 4),
        (["4111 1111 1111", "1111"], ["[hidden]", "[hidden]"]),
        (["It's 4111", "1111 1111 1111"], ["It's [hidden]", "[hidden]"]),
        (["98000", "00101", "2345 6789 0123"], ["98000", "00101", "[hidden]"]),
        (["2345 6789", "-Please stop there.", "0123"],)
        + (["[hidden]", "-Please stop there.", "[hidden]"],),
        (["-It's 2345 6789", "-0123"], ["-It's 2345 6789", "-0123"]),
        (["98000 00101", "2345 6789", "0123"], ["98000 00101", "[hidden]", "[hidden]"]),
        (["98000", "00101", "2345 6789", "0123"],)
        + (["98000", "00101", "[hidden]", "[hidden]"],),
    ],
)
def test_a_private_number_split_across_turns_is_hidden(said, saved):
    assert after(*said) == saved


@pytest.mark.parametrize(
    "said",
    [
        ["98000", "00101"],
        ["+91", "98000 00101"],
        ["34", "+91 9", "8000 0010", "1"],
        ["+91 98000", "00101", "Thank you"],
        ["98000 00101", "34", "26"],
        ["34", "98000", "00101"],
        ["34", "98000 00101"],
        ["I'm 34.", "-How long?", "26", "-Your income?", "150000", "-Loans?", "12500"],
        ["1,50,000", "12,50,000"],
        ["I earn 1,50,000.", "20000"],
        ["It costs 3.5", "200000000"],
        ["2345 6789", "-Sorry?", "I said hello", "0123"],
        ["2345 6789", "is my flat number"],
    ],
)
def test_mobiles_and_other_numbers_split_across_turns_are_kept(said):
    assert after(*said) == said


@pytest.mark.parametrize(
    ("words", "expected"),
    [("yes", True), ("I'm happy with that", True), ("go", True), ("", False)]
    + [("ye", False), ("Yes, I agree", False), ("?!", False)],
)
def test_only_words_that_were_said_are_found(words, expected):
    turns = ["Yes.", "I'm happy with that, go ahead."]
    assert were_said(words, turns) is expected
