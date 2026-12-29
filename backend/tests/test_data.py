"""Check that the bank's records agree with each other."""

import json
import re
from pathlib import Path

import pytest

DATA = Path("data")
PEOPLE_OR_TIMES = {1, 2, 9, 18}  # one guest, two for one, office hours, over 18


def load(name: str):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


CARDS = {card["card_id"]: card for card in load("cards.json")}


def numbers(text: str) -> set[float]:
    """Return every number in a text, reading '241 dirhams 50' as 241.5."""
    text = re.sub(r"(\d) dirhams (\d\d)\b", r"\1.\2", text.replace(",", ""))
    return {float(number) for number in re.findall(r"\d+(?:\.\d+)?", text)}


@pytest.mark.parametrize("card_id", CARDS)
def test_interest_figures_agree(card_id):
    card = CARDS[card_id]
    monthly = card["monthly_interest_percent"]
    assert card["yearly_interest_percent"] == pytest.approx(monthly * 12)
    assert card["interest_per_1000_a_month"] == pytest.approx(monthly * 10)


@pytest.mark.parametrize("card_id", CARDS)
def test_key_facts_give_the_cards_own_figures(card_id):
    card = CARDS[card_id]
    read_out = numbers(load("scripts.json")["key_facts"][card_id])
    expected = {
        card["monthly_interest_percent"],
        card["yearly_interest_percent"],
        card["interest_per_1000_a_month"],
        card["foreign_currency_fee_percent"],
        load("company.json")["shared_fees"]["late_payment"],
        float(load("company.json")["applications"]["cooling_off_working_days"]),
    }
    expected |= {card["annual_fee"]} - {0.0}
    if card["annual_fee_waived_at_yearly_spend"]:
        expected.add(card["annual_fee_waived_at_yearly_spend"])
    if transfer := card["balance_transfer"]:
        expected |= set(map(float, transfer.values()))
    assert read_out == expected


def test_the_opening_gives_the_names_and_says_it_is_a_demo():
    company = load("company.json")
    opening = load("scripts.json")["opening"]
    assert company["agent_name"] in opening
    assert company["name"] in opening
    assert "This is a demo" in opening


def test_faq_figures_are_in_the_records():
    records = ["cards.json", "company.json", "eligibility.json"]
    known = set().union(
        *(numbers((DATA / name).read_text(encoding="utf-8")) for name in records)
    )
    for entry in load("faq.json"):
        unknown = numbers(entry["answer"]) - known - PEOPLE_OR_TIMES
        assert not unknown, entry["faq_id"]


def test_every_card_named_exists():
    for entry in load("faq.json"):
        assert set(entry["cards"]) <= CARDS.keys(), entry["faq_id"]
    for example in load("eligibility_examples.json"):
        named = set(example["likely_cards"]) | example["reasons"].keys()
        assert named == CARDS.keys(), example["example_id"]
