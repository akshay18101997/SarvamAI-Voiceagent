"""Check that a card which loses money is never said to leave some."""

import pytest

from backend.calls.models import ValueOfCards
from backend.figures.figure_check import FigureCheck
from backend.figures.losses import said_to_be_left
from backend.records import BANK
from backend.rules.card_value import MonthlySpending, compare

MONTH = MonthlySpending(
    supermarkets=0, school_and_bills=0, other_in_india=20_000, abroad=10_000
)
VALUES = compare(BANK.cards, MONTH, BANK.company)
LEFT = {card.name.split()[-1]: round(card.left, -1) for card in VALUES}
GAIN, LOSS = f"{LEFT['Voyager']:,.0f}", f"{-LEFT['Horizon']:,.0f}"


def after_the_sums(*heard: str) -> FigureCheck:
    """Return a check on a call where Voyager leaves money and Horizon loses it."""
    figures = FigureCheck()
    for text in heard:
        figures.hear(text)
    figures.give(
        ValueOfCards(
            spent=MONTH.total * 12,
            spent_abroad=MONTH.abroad * 12,
            currency_abroad="INR",
            rupees_to_one=1,
            rate_from=None,
            cards=VALUES,
        )
    )
    return figures


@pytest.mark.parametrize(
    "said",
    [
        "Horizon leaves you about {loss} rupees a year after its fees.",
        "Voyager would leave you about {gain} rupees, and Horizon about {loss} rupees.",
        "Horizon costs more, but it still leaves you about {loss} rupees a year.",
        "You'd be better off by about {loss} rupees a year with Horizon.",
    ],
)
def test_a_loss_said_as_a_gain_is_doubted(said):
    figures = after_the_sums()
    figures.check(said.format(gain=GAIN, loss=LOSS))
    assert [unknown.split()[0] for unknown in figures.unknown] == [LOSS]


@pytest.mark.parametrize(
    "said",
    [
        "Voyager leaves you about {gain} rupees, and Horizon would cost you {loss}.",
        "Horizon costs you about {loss} rupees a year more than it earns.",
        "Horizon leaves you about {loss} rupees out of pocket.",
        "Horizon leaves you with a loss of about {loss} rupees.",
        "Horizon doesn't leave you {loss} rupees, it costs you that much.",
        "Horizon falls about {loss} rupees short of its fees.",
        "You'd lose more than you earn with Horizon, about {loss} rupees a year.",
        "The {loss} rupees is after Horizon's annual fee.",
    ],
)
def test_a_loss_said_as_a_loss_is_accepted(said):
    figures = after_the_sums()
    figures.check(said.format(gain=GAIN, loss=LOSS))
    assert not figures.unknown


def test_an_amount_the_customer_gave_first_is_theirs():
    figures = after_the_sums(f"I have {LOSS} rupees left each month.")
    figures.check(f"So you have {LOSS} rupees left each month.")
    assert not figures.unknown


def test_each_part_of_a_sentence_is_read_by_its_own_words():
    said = "It earns 500, costs 200 in fees and leaves 300, or 25 a month"
    assert [figure.value for figure in said_to_be_left(said)] == [500, 300, 25]
