"""Check who is likely to get each card."""

import json
from pathlib import Path
from typing import Any

import pytest

from backend.records import BANK
from backend.rules.eligibility import (
    Customer,
    check_card,
    check_eligibility,
    still_to_ask,
)

EXAMPLES = json.loads(Path("data/eligibility_examples.json").read_text("utf-8"))


def customer(example: dict) -> Customer:
    """Return the customer an example describes."""
    return Customer(**{name: example[name] for name in Customer.model_fields})


def after(**so_far: Any) -> Customer:
    """Return a customer who has only answered these questions."""
    return Customer(**{**dict.fromkeys(Customer.model_fields), **so_far})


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


@pytest.mark.parametrize(
    ("so_far", "failed"),
    [
        ({"age": 66}, "age"),
        ({"age": 34, "lives_in_india": False}, "residence"),
        ({"lives_in_india": True, "has_pan_and_aadhaar": False}, "documents"),
        ({"employment": "salaried", "months_in_work": 2}, "time_in_work_salaried"),
        ({"months_in_work": 2}, "time_in_work"),  # Too few for any kind of work.
        ({"monthly_income": 24999}, "income"),
        ({"monthly_income": 90000, "monthly_debt_payments": 45001}, "debt"),
    ],
)
def test_one_answer_can_rule_out_every_card(so_far, failed):
    person = after(**so_far)
    checks = check_eligibility(person, BANK.cards, BANK.eligibility)
    assert {check.failed_rule for check in checks} == {failed}
    assert still_to_ask(person, checks) == []


@pytest.mark.parametrize(
    "so_far",
    [
        {},
        {"age": 34, "lives_in_india": True, "has_pan_and_aadhaar": True},
        {"employment": "self_employed"},
        {"months_in_work": 3},
        {"monthly_debt_payments": 90000},
        {"monthly_income": 30000},
    ],
)
def test_the_rest_is_still_to_ask_while_a_card_is_possible(so_far):
    person = after(**so_far)
    checks = check_eligibility(person, BANK.cards, BANK.eligibility)
    assert still_to_ask(person, checks) == [
        name for name in Customer.model_fields if name not in so_far
    ]


def test_the_ages_and_incomes_come_from_the_records():
    young = customer(EXAMPLES[2])
    eligibility = BANK.eligibility.model_copy(update={"min_age": young.age})
    everyday = BANK.cards[0]
    assert not check_card(everyday, young, BANK.eligibility).likely
    assert check_card(everyday, young, eligibility).likely
    dearer = everyday.model_copy(
        update={"min_monthly_income": EXAMPLES[2]["monthly_income"] + 1}
    )
    assert check_card(dearer, young, eligibility).failed_rule == "income"
