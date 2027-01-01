"""Check what each card is said to earn and cost."""

from datetime import date

import pytest

from backend import exchange_rates
from backend.exchange_rates import ExchangeRate
from backend.records import BANK, CARDS
from backend.rules.card_value import (
    MonthlySpending,
    Spending,
    compare,
    side_by_side,
    spending_refusal,
    value_of,
)
from backend.tests.line import ASHA, Line


def spending(**amounts: float) -> MonthlySpending:
    """Return a month where everything not named is nothing."""
    nothing = dict.fromkeys(
        ["supermarkets", "school_and_bills", "other_in_india", "abroad"], 0.0
    )
    return MonthlySpending(**{**nothing, **amounts})


def value(card_id: str, **amounts: float):
    return value_of(CARDS[card_id], spending(**amounts), BANK.company)


@pytest.mark.parametrize(
    ("card_id", "figures"),
    [
        ("IB-HORIZON", (3_600_000, 54_000, 11_798.82, 21_240, 20_961.18)),
        ("IB-VOYAGER", (2_400_000, 36_000, 3_538.82, 28_320, 4_141.18)),
        ("IB-EVERYDAY", (0, 12_000, 0, 49_560, -37_560)),
        ("IB-STEADY", (0, 0, 588.82, 49_560, -50_148.82)),
    ],
)
def test_a_lakh_a_month_abroad(card_id, figures):
    names = ("miles", "earned", "annual_fee", "fee_abroad", "left")
    worked_out = value(card_id, abroad=100_000).model_dump(include=set(names))
    assert worked_out == pytest.approx(dict(zip(names, figures, strict=True)))


@pytest.mark.parametrize(
    ("in_india", "fee"), [(4_166, 11_798.82), (4_167, 0), (50_000, 0)]
)
def test_the_annual_fee_is_waived_from_the_spending_in_the_records(in_india, fee):
    worked_out = value("IB-HORIZON", abroad=100_000, other_in_india=in_india)
    assert worked_out.annual_fee == pytest.approx(fee)
    assert worked_out.fee_waived == (fee == 0)


@pytest.mark.parametrize(
    ("amounts", "a_month"),
    [
        ({"supermarkets": 9_000, "other_in_india": 9_000}, 495),
        ({"supermarkets": 12_500, "school_and_bills": 15_000}, 1_075),
        ({"supermarkets": 14_999}, 74.995),  # Too little for the higher rates.
        ({"supermarkets": 15_000}, 750),
        ({"supermarkets": 60_000}, 2_500),  # The most it pays.
        ({"supermarkets": 10_000, "abroad": 10_000}, 550),
    ],
)
def test_familys_cashback(amounts, a_month):
    assert value("IB-FAMILY", **amounts).earned == pytest.approx(a_month * 12)


def test_the_card_that_leaves_the_most_comes_first():
    values = compare(BANK.cards, spending(abroad=100_000), BANK.company)
    assert [each.card_id for each in values][:2] == ["IB-HORIZON", "IB-VOYAGER"]
    assert [each.left for each in values] == sorted(
        (each.left for each in values), reverse=True
    )


@pytest.mark.parametrize(
    ("on_screen", "not_available", "two"),
    [
        (None, set(), ["IB-HORIZON", "IB-VOYAGER"]),
        ("IB-HORIZON", set(), ["IB-HORIZON", "IB-VOYAGER"]),
        ("IB-VOYAGER", set(), ["IB-HORIZON", "IB-VOYAGER"]),
        ("IB-EVERYDAY", set(), ["IB-HORIZON", "IB-EVERYDAY"]),
        ("IB-VOYAGER", {"IB-HORIZON"}, ["IB-VOYAGER", "IB-EVERYDAY"]),
        ("IB-HORIZON", {"IB-HORIZON"}, ["IB-HORIZON", "IB-VOYAGER"]),
        ("IB-HORIZON", set(CARDS), ["IB-HORIZON", "IB-VOYAGER"]),
        (None, set(CARDS) - {"IB-EVERYDAY"}, ["IB-HORIZON", "IB-EVERYDAY"]),
    ],
)
def test_the_card_on_the_screen_goes_beside_the_best_other(
    on_screen, not_available, two
):
    values = compare(BANK.cards, spending(abroad=100_000), BANK.company)
    chosen = side_by_side(values, on_screen, not_available)
    assert [each.card_id for each in chosen] == two


def test_every_kind_of_spending_in_the_records_is_counted():
    kinds = {rate.on for card in BANK.cards for rate in card.rewards.rates}
    month = spending(supermarkets=1, school_and_bills=1, other_in_india=1, abroad=1)
    assert all(month.on(kind) > 0 for kind in kinds)


@pytest.mark.parametrize(
    ("each_time", "times", "a_month"), [(1_000, 12, 90_000), (4_000, 3, 90_000)]
)
def test_trips_and_months_abroad_become_an_average_month(each_time, times, a_month):
    spent = Spending(
        supermarkets=0,
        school_and_bills=0,
        other_in_india=5_000,
        abroad_each_time=each_time,
        times_abroad_a_year=times,
        currency_abroad="USD",
    ).in_a_month(rupees_to_one=90)
    assert (spent.abroad, spent.total) == (a_month, a_month + 5_000)


WORK_TRIPS = {
    "supermarkets": 0,
    "school_and_bills": 0,
    "other_in_india": 40_000,
    "abroad_each_time": 800,
    "times_abroad_a_year": 12,
    "currency_abroad": "USD",
}


def test_an_amount_in_dollars_is_turned_into_rupees(monkeypatch):
    dollar = ExchangeRate(rupees=90, as_of=date(2027, 1, 11))
    monkeypatch.setitem(exchange_rates.RATES, "USD", dollar)
    worked_out = Line().lakshmi("value", **WORK_TRIPS).json()
    assert (worked_out["spent"], worked_out["spent_abroad"]) == (1_344_000, 864_000)
    assert (worked_out["rupees_to_one"], worked_out["rate_from"]) == (90, "2027-01-11")
    assert worked_out["cards"][0] == pytest.approx(
        {
            "card_id": "IB-HORIZON",
            "name": "India Bharat Horizon",
            "miles": 3_312_000,
            "earned": 49_680,
            "annual_fee": 0,
            "fee_waived": True,
            "fee_abroad": 15_292.8,
            "left": 34_387.2,
        }
    )


def test_the_callers_page_compares_two_cards_as_the_call_goes_on():
    line = Line()

    def compared() -> list[str] | None:
        comparison = line.page()["comparison"]
        return comparison and [card["card_id"] for card in comparison["cards"]]

    assert compared() is None
    in_rupees = {**WORK_TRIPS, "currency_abroad": "INR", "abroad_each_time": 72_000}
    worked_out = line.lakshmi("value", **in_rupees).json()
    assert worked_out["on_screen"] == ["India Bharat Horizon", "India Bharat Voyager"]
    assert compared() == ["IB-HORIZON", "IB-VOYAGER"]
    assert line.page()["comparison"]["spent"] == 1_344_000
    line.lakshmi("card", card_id="IB-EVERYDAY")
    assert compared() == ["IB-HORIZON", "IB-EVERYDAY"]
    line.lakshmi("eligibility", **ASHA)  # Not enough income for Horizon.
    assert compared() == ["IB-VOYAGER", "IB-EVERYDAY"]
    line.lakshmi("value", **{**in_rupees, "abroad_each_time": 0})
    assert line.page()["comparison"]["spent"] == 480_000


def test_the_two_cards_stay_after_a_check_that_says_no():
    line = Line()
    in_rupees = {**WORK_TRIPS, "currency_abroad": "INR", "abroad_each_time": 72_000}
    assert line.lakshmi("value", **in_rupees).json()["not_available"] == []
    line.lakshmi("card", card_id="IB-HORIZON")
    before = line.page()["comparison"]
    assert before["not_available"] == []
    only_says_no = {**dict.fromkeys(ASHA), "has_pan_and_aadhaar": False}
    line.lakshmi("eligibility", **only_says_no)
    both = ["India Bharat Horizon", "India Bharat Voyager"]
    assert line.page()["comparison"] == {**before, "not_available": both}
    assert line.lakshmi("value", **in_rupees).json()["not_available"] == both
    line.lakshmi("end", outcome="question_answered")
    assert line.page()["comparison"]["not_available"] == both


def test_only_the_card_they_cannot_have_is_marked():
    line = Line()
    in_rupees = {**WORK_TRIPS, "currency_abroad": "INR", "abroad_each_time": 72_000}
    line.lakshmi("value", **in_rupees)
    line.lakshmi("card", card_id="IB-HORIZON")
    line.lakshmi("eligibility", **ASHA)  # Not enough income for Horizon.
    assert line.page()["comparison"]["not_available"] == ["India Bharat Horizon"]


@pytest.mark.parametrize(
    ("unclear", "changes"),
    [
        (True, {"trips_abroad_a_year": 5}),
        (True, {"trips_abroad_a_year": 11}),
        (False, {"trips_abroad_a_year": 5, "every_month_confirmed": True}),
        (False, {"trips_abroad_a_year": 5, "times_abroad_a_year": 5}),
        (False, {"trips_abroad_a_year": 5, "times_abroad_a_year": 1}),
        (False, {"trips_abroad_a_year": 5, "abroad_each_time": 0}),
        (False, {"trips_abroad_a_year": 12}),
        (False, {"trips_abroad_a_year": None}),
        (False, {}),
    ],
)
def test_a_monthly_amount_has_to_fit_how_often_they_travel(unclear, changes):
    refusal = spending_refusal(Spending.model_validate({**WORK_TRIPS, **changes}))
    assert bool(refusal) == unclear


@pytest.mark.parametrize(
    ("changes", "ask_about"),
    [
        ({"other_in_india": None}, "in India"),
        ({"abroad_each_time": None, "trips_abroad_a_year": 4}, "on each trip"),
        ({"other_in_india": None, "supermarkets": 9_000}, None),
        ({"other_in_india": 0}, None),
        ({"abroad_each_time": None, "trips_abroad_a_year": 0}, None),
        ({"abroad_each_time": None, "trips_abroad_a_year": None}, None),
        ({"abroad_each_time": 0, "trips_abroad_a_year": 4}, None),
    ],
)
def test_spending_they_have_not_mentioned_is_asked_about(changes, ask_about):
    spent = Spending(
        **{
            "supermarkets": 0,
            "school_and_bills": 0,
            "other_in_india": 20_000,
            "abroad_each_time": 5_000,
            "times_abroad_a_year": 4,
            "currency_abroad": "INR",
            **changes,
        }
    )
    refusal = spending_refusal(spent)
    assert ask_about in refusal if ask_about else refusal is None


def test_spending_nobody_mentioned_counts_as_nothing_once_it_is_allowed():
    spent = Spending(
        supermarkets=9_000,
        school_and_bills=0,
        other_in_india=None,
        abroad_each_time=None,
        times_abroad_a_year=0,
        currency_abroad="INR",
    )
    assert spent.in_a_month(1).total == 9_000


def test_the_cashback_on_their_own_card_is_worked_out_too():
    line = Line()
    line.lakshmi("value", **{**WORK_TRIPS, "currency_abroad": "INR"})
    assert line.page()["comparison"]["their_card"] is None
    at_home = {**WORK_TRIPS, "currency_abroad": "INR", "abroad_each_time": 0}
    said = line.lakshmi("value", **at_home, cashback_on_their_card=2)
    assert said.json()["their_card"] == pytest.approx(9_600)


def test_an_unclear_amount_is_not_worked_out():
    line = Line()
    in_rupees = {**WORK_TRIPS, "currency_abroad": "INR", "trips_abroad_a_year": 5}
    refused = line.lakshmi("value", **in_rupees)
    assert refused.status_code == 409
    assert "an average month across the whole year, or for each of" in refused.text
    assert line.page()["comparison"] is None
    sure = {**in_rupees, "every_month_confirmed": True}
    assert line.lakshmi("value", **sure).status_code == 200


def test_a_currency_without_a_rate_is_asked_for_in_rupees():
    refused = Line().lakshmi("value", **WORK_TRIPS)
    assert refused.status_code == 409
    assert refused.json()["detail"].endswith("Ask for the amount in rupees.")


@pytest.mark.parametrize(
    "wrong",
    [{"currency_abroad": "dollars"}, {"supermarkets": -1}, {"times_abroad_a_year": -1}],
)
def test_spending_that_makes_no_sense_is_asked_for_again(wrong):
    assert Line().lakshmi("value", **{**WORK_TRIPS, **wrong}).status_code == 422
