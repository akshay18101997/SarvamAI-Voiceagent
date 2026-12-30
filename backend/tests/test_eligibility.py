"""Check who is likely to get each card."""

import json
from pathlib import Path

import pytest

from backend.records import BANK
from backend.rules.eligibility import Customer, check_card, check_eligibility

EXAMPLES = json.loads(Path("data/eligibility_examples.json").read_text("utf-8"))


def customer(example: dict) -> Customer:
    """Return the customer an example describes."""
    return Customer(**{name: example[name] for name in Customer.model_fields})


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
