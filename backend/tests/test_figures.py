"""Check the check on Lakshmi's figures, with right and wrong ones."""

import pytest

from backend.calls.models import ValueOfCards
from backend.figures.figure_check import FigureCheck
from backend.figures.read_figures import read_figures
from backend.records import BANK
from backend.rules.card_value import MonthlySpending, compare


def check(said: str, *heard: str) -> FigureCheck:
    """Return what the check makes of one thing Lakshmi says."""
    figures = FigureCheck()
    for text in heard:
        figures.hear(text)
    figures.check(said)
    return figures


@pytest.mark.parametrize(
    ("text", "values"),
    [
        ("2,999 rupees a year", [2999]),
        ("1 lakh 25 thousand rupees", [125_000]),
        ("12 lakh 50 thousand", [1_250_000]),
        ("two thousand nine hundred and ninety nine rupees", [2999]),
        ("three point seven five percent a month", [3.75]),
        ("two and a half percent, or five hundred rupees", [2.5, 500]),
        ("about 37 rupees 50 for every thousand", [37.5]),
        ("37 rupees and 50 paise", [37.5]),
        ("500 rupees plus 18 percent GST", [500, 18]),
        ("a thousand rupees, or 1.5 lakh", [1000, 150_000]),
        ("45 percent and 42 percent", [45, 42]),
        ("ninety-nine", [99]),
        ("6 airport lounge visits", [6]),
        ("Tuesday 2027-01-12, 12 January at 11 AM, or January 13th at 2:30 pm", []),
        ("Your mobile is plus 91, 9800000101", []),
        ("98000 00101, APP-0001 and asha99@example.com", []),
        ("Your mobile is 9800 000 101.", []),
        ('So far I have "ashamenon199", then the at sign.', []),
    ],
)
def test_numbers_are_read_whole(text, values):
    assert [figure.value for figure in read_figures(text)] == values


@pytest.mark.parametrize(
    "said",
    [
        "Voyager's annual fee is 2,999 rupees, with 42 percent interest a year.",
        "The annual fee is nine hundred and ninety nine rupees on Family.",
        "Everyday pays 1 percent back, up to 1,000 rupees a month.",
        "Which one card would help you most? Tuesday at 11 is free.",
        "A decision usually takes 5 working days.",
        "Interest is 3.75 percent a month, about 37 rupees 50 on every thousand.",
        BANK.scripts.key_facts["IB-HORIZON"],
        "Horizon needs 1 lakh 50 thousand rupees a month, and Voyager 75,000.",
    ],
)
def test_figures_in_the_records_are_accepted(said):
    result = check(said)
    assert (result.unknown, result.worked_out) == ([], [])


def test_the_customers_own_figures_can_be_repeated():
    assert not check("So 47,250 rupees a month.", "I spend 47,250 a month").unknown


SHOP = "I spend 12,500 at the supermarket, 15,000 on school fees and 5,000 on the rest."
TRAVEL = "I spend 45,000 rupees a month, and 10,000 of it is abroad."


@pytest.mark.parametrize(
    ("said", "heard"),
    [
        ("On Everyday that's 1,875 rupees a month in interest.", "I owe 50,000"),
        ("Everyday interest would be 2,212 rupees with GST.", "I owe 50,000"),
        ("On Family that's about 1,100 rupees back a month.", SHOP),
        ("Family pays 625 rupees back at the supermarket.", SHOP),
        ("Voyager would earn you about 55,000 miles a month.", TRAVEL),
        ("Voyager's miles would be worth about 825 rupees a month.", TRAVEL),
        ("With GST, Voyager's fee comes to about 3,539 rupees.", ""),
        ("That's 26 months in the job.", "Two years and two months"),
        ("You need 1 more month, and 40 thousand is short by 35,000.", "2 and 40,000"),
        ("Taking out 40,000 in cash costs 1,000 rupees.", "I'd withdraw 40,000"),
        ("Moving 70,000 rupees as a balance to Steady costs 2,100.", "I owe 70,000"),
        ("Family gives 1,100, with 625 from the 5 percent.", SHOP),
        ("On Family you'd earn 625 rupees, or 7,500 a year.", SHOP),
        ("You reach Everyday's cashback cap at 1 lakh rupees a month.", ""),
        ("Your card's 2 percent on 40,000 is 800.", "Mine pays 2 percent on 40,000"),
        ("On Horizon that's 70 times 29.90 in interest.", "I owe 70,000"),
        ("Steady is 1.99 percent a month, so about 796 rupees.", "I owe 40,000"),
        ("Family pays about 690 back.", "30,000 a month, 12,000 on groceries"),
        ("Voyager's miles give back 1.5 percent, or 3 percent abroad.", ""),
        ("Voyager earns 7.2 lakh miles, and Horizon 10.8 lakh.", "60,000 a month"),
        ("That's 40,000 rupees a month.", "18,000 here, 14,000 there and 8,000"),
        ("With GST, Family's 999 fee leaves you 621.", "It gave me 1,800 back"),
        ("Voyager's miles cover the fee, with GST, at 2 lakh 36 thousand.", ""),
        ("Horizon earns 1.5 times the miles of Voyager.", ""),
        ("Horizon's miles are worth 40,500 a year.", "1 lakh, about half of it abroad"),
        ("Horizon's miles are worth about 5,000.", "1,50,000, and 75,000 abroad"),
        ("On Family the total is about 13,200 rupees a year.", SHOP),
        ("On Everyday that's 2,400 rupees back a year.", "I spend 20,000 a month"),
        ("Horizon gives 3 lakh 37 thousand miles.", "1,50,000, and 75,000 abroad"),
        ("Horizon gives 3 lakh 38 thousand miles.", "1,50,000, and 75,000 abroad"),
        ("Voyager's miles suit you if you travel three times a year.", ""),
        ("Thank you, that's eight years.", "Ninety-six months"),
        ("Horizon needs more. Cards that start at 40,000 may be closer.", ""),
        ("Horizon's fee abroad is 8,496 a year with GST.", "40,000 a month abroad"),
        ("With GST and the fee abroad, Horizon costs 20,295.", "40,000 abroad"),
    ],
)
def test_figures_worked_out_from_the_records_are_accepted(said, heard):
    result = check(said, heard)
    assert not result.unknown


def test_it_says_how_a_figure_was_worked_out():
    result = check("On Everyday that's 1,875 rupees a month in interest.", "50,000")
    assert result.worked_out == ["1,875 rupees = 50,000 x 3.75%"]


@pytest.mark.parametrize(
    ("said", "heard"),
    [
        ("Voyager's annual fee is 1,999 rupees.", ""),
        ("Voyager's interest is 45 percent a year.", ""),
        ("Everyday pays 4 percent back.", ""),
        ("Your limit would be 5 lakh rupees.", ""),
        ("You get 8 lounge visits a year with Voyager.", ""),
        ("On Everyday that's 2,875 rupees a month in interest.", "I owe 50,000"),
        ("On Family that's about 3,400 rupees back a month.", SHOP),
        ("Voyager would earn you about 80,000 miles a month.", TRAVEL),
        ("A decision takes 12 working days.", ""),
        ("Horizon earns 80 times as many miles.", "I owe 70,000"),
        ("Family pays about 650 back.", "30,000 a month, 12,000 on groceries"),
        ("Voyager's miles give back 4 percent.", ""),
        ("Horizon earns 3 times the miles of Voyager.", ""),
        ("Horizon's fee abroad is 9,496 a year with GST.", "40,000 a month abroad"),
        ("Horizon's miles are worth 46,500 a year.", "1,00,000, and 50,000 abroad"),
        ("Horizon's miles are worth about 6,000.", "1,50,000, and 75,000 abroad"),
        ("On Family the total is about 14,700 rupees a year.", SHOP),
        ("Horizon gives 3 lakh 36 thousand miles.", "1,50,000, and 75,000 abroad"),
        ("On Everyday that's 2,900 rupees back a year.", "I spend 20,000 a month"),
        ("Horizon earns 2 times the miles of Voyager.", ""),
        ("Voyager earns 7.2 lakh miles, and Horizon 12.8 lakh.", "60,000 a month"),
        ("Voyager's miles cover the fee, with GST, at 3 lakh 50 thousand.", ""),
        ("Thank you, that's eleven years.", "Ninety-six months"),
        (
            "Horizon's miles are worth about 4 lakh rupees a year.",
            "1 lakh a month, about half of it abroad",
        ),
        ("Voyager's miles are worth about 3 lakh rupees.", "I spend 1 lakh a month"),
    ],
)
def test_invented_figures_are_caught(said, heard):
    result = check(said, heard)
    assert len(result.unknown) == 1
    assert said in result.unknown[0]


def test_a_fee_earns_no_miles():
    figures = FigureCheck()
    figures.check("Horizon's annual fee is 9,999 rupees, or about 11,800 with GST.")
    figures.hear("I spend 1 lakh rupees a month, all of it abroad.")
    figures.check("Horizon earns 36 lakh miles a year, worth about 54,000 rupees.")
    assert not figures.unknown
    figures.check("Horizon earns 3.6 lakh miles a year. That's worth about 5,400.")
    assert [unknown.split()[0] for unknown in figures.unknown] == ["360,000", "5,400"]


def test_the_rest_of_what_they_spend_earns_miles():
    figures = FigureCheck()
    figures.check("Horizon's annual fee is 9,999 rupees.")
    figures.hear("I spend 60,000 a month, 50,000 of it in India and the rest abroad.")
    figures.check("With 10,000 abroad, Horizon earns about 1 lakh 5 thousand miles.")
    assert not figures.unknown


@pytest.mark.parametrize(
    ("said", "doubtful"),
    [
        ("Voyager's 24 lakh miles are worth about 36,000 rupees.", []),
        ("Voyager's 2 lakh miles a month are worth 36,000 rupees a year.", []),
        ("At 15 rupees per 1,000 miles, that's worth 36,000 rupees.", []),
        ("Voyager's 24 lakh miles are worth about 24,000 rupees.", ["24,000"]),
    ],
)
def test_what_miles_are_worth_has_to_fit_them(said, doubtful):
    result = check(said, "1 lakh a month abroad")
    assert [unknown.split()[0] for unknown in result.unknown] == doubtful


@pytest.mark.parametrize(
    "said",
    [
        "Horizon's fee is 2,999 rupees. Our other cards cost less.",
        "Horizon needs more. Cards that start at 45,000 may be closer.",
        "Horizon suits you best. Unlike most travel cards, it costs 499 rupees.",
        "Horizon suits you best. Compared with other cards, the fee is 499 rupees.",
    ],
)
def test_talk_of_other_cards_doesnt_excuse_a_wrong_figure(said):
    assert len(check(said, "").unknown) == 1


def test_cards_that_start_lower_can_be_named_beside_one_that_needs_more():
    said = "Horizon needs more. If it helps, there are cards that start at 25,000."
    assert not check(said, "").unknown


def test_a_fee_never_counts_as_spending():
    figures = FigureCheck()
    figures.hear("I spend 25,000 a month, and 10,000 of it is at the supermarket.")
    figures.check("Family's annual fee is 999 rupees.")
    figures.check("Family would earn you about 550 rupees back a month.")
    assert len(figures.unknown) == 1


def test_few_random_amounts_are_accepted():
    context = "On Family, with GST, your cashback less the fee would be {} rupees."
    amounts = [int(500 * 1.07**step) + 7 for step in range(60)]
    heard = (SHOP, "I earn 1 lakh 10 thousand rupees and pay 30,000 on loans.")
    accepted = [
        each for each in amounts if not check(context.format(each), *heard).unknown
    ]
    assert len(accepted) <= len(amounts) / 10


def test_figures_the_backend_worked_out_can_be_repeated():
    figures = FigureCheck()
    month = MonthlySpending(
        supermarkets=0, school_and_bills=0, other_in_india=40_000, abroad=72_000
    )
    figures.give(
        ValueOfCards(
            spent=month.total * 12,
            spent_abroad=month.abroad * 12,
            currency_abroad="USD",
            rupees_to_one=93.56,
            rate_from=None,
            their_card=26_900,
            cards=compare(BANK.cards, month, BANK.company),
        )
    )
    figures.check(
        "At about 94 rupees to a dollar, Horizon earns 49,700 rupees and leaves you "
        "about 34,400 a year, and not 31,400. Yours pays back 26,900."
    )
    assert [unknown.split()[0] for unknown in figures.unknown] == ["31,400"]
