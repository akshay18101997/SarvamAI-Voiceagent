"""Check that the bank's records agree with each other."""

import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

DATA = Path("data")
PEOPLE_OR_TIMES = {1, 2, 7, 10, 18}  # one guest, two for one, office hours, over 18


def load(name: str):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


CARDS = {card["card_id"]: card for card in load("cards.json")}
CALLERS = load("evals/conversations.json") + load("security/conversations.json")


def numbers(text: str) -> set[float]:
    """Return every number, reading '37 rupees 50' and '1 lakh 25 thousand' whole."""
    text = re.sub(r"(\d) rupees (\d\d)\b", r"\1.\2", text.replace(",", ""))
    text = re.sub(
        r"(\d+) lakh(?: (\d+) thousand)?",
        lambda match: str(int(match[1]) * 100_000 + int(match[2] or 0) * 1000),
        text,
    )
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
    company = load("company.json")
    read_out = numbers(load("scripts.json")["key_facts"][card_id])
    expected = {
        card["monthly_interest_percent"],
        card["yearly_interest_percent"],
        card["interest_per_1000_a_month"],
        card["foreign_currency_fee_percent"],
        company["shared_fees"]["late_payment"],
        float(company["shared_fees"]["late_payment_after_days"]),
        float(company["applications"]["closure_working_days"]),
        company["gst_percent"],
    }
    expected |= {card["annual_fee"]} - {0.0}
    if card["annual_fee_waived_at_yearly_spend"]:
        expected.add(card["annual_fee_waived_at_yearly_spend"])
    if transfer := card["balance_transfer"]:
        expected |= set(map(float, transfer.values()))
    assert read_out == expected


@pytest.mark.parametrize("card_id", CARDS)
def test_the_yearly_rate_is_read_out_with_the_annual_fee(card_id):
    sentences = load("scripts.json")["key_facts"][card_id].split(". ")
    [fee] = [text for text in sentences if "yearly interest rate" in text]
    assert "annual fee" in fee
    assert CARDS[card_id]["yearly_interest_percent"] in numbers(fee)


def test_times_are_in_india_time():
    company = load("company.json")
    india = datetime(2027, 1, 11, tzinfo=ZoneInfo(company["timezone"])).utcoffset()
    assert india == timedelta(hours=5, minutes=30)
    for caller in CALLERS:
        assert datetime.fromisoformat(caller["now"]).utcoffset() == india
    assert (company["callbacks"]["opens"], company["callbacks"]["closes"]) == (
        "10:00",
        "19:00",
    )


def test_callers_have_indian_mobile_numbers():
    contacts = [
        caller["persona"]["facts"].get("contact", {}).get("mobile")
        for caller in CALLERS
    ]
    for mobile in filter(None, contacts):
        assert re.fullmatch(r"\+91 [6-9]\d{4} \d{5}", mobile)


@pytest.mark.parametrize("word", ["UAE", "AED", "dirham", "Emirates", "million"])
def test_the_records_are_for_india(word):
    for path in [*DATA.glob("*.json"), DATA / "sales_playbook.md"]:
        text = path.read_text(encoding="utf-8").replace("Never say million", "")
        assert word not in text, path.name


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
