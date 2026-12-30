"""Work out the amounts that follow from the records and what's been said on a call."""

import re
from collections.abc import Iterator
from itertools import combinations, permutations, product

from agent.evaluate.read_figures import Figure, Known, read_figures
from backend.records import Bank, Card

WORTH_REMEMBERING = 100
MOST_TERMS = 3
HALF = re.compile(r"\b(?<!and a )half (?:of|is|goes|abroad|in)\b", re.IGNORECASE)


def miles_per_rupee(card: Card) -> list[float]:
    """Return what a card earns in India and then abroad, or nothing if not miles."""
    if card.rewards.type != "miles":
        return []
    return [rate.model_dump()["miles_per_rupee"] for rate in card.rewards.rates]


def amounts_of(cards: list[Card]) -> list[float]:
    """Return the amounts in the cards' records that she might work from."""
    amounts = [
        amount
        for card in cards
        for amount in (
            card.annual_fee,
            card.rewards.monthly_cap,
            card.annual_fee_waived_at_yearly_spend,
            card.min_monthly_income,
            card.interest_per_1000_a_month,
        )
    ]
    return [amount for amount in amounts if amount]


def add_up(pairs: list[tuple[float, float]]) -> tuple[float, str]:
    """Add up a percent of each amount."""
    return (
        sum(amount * percent / 100 for amount, percent in pairs),
        " + ".join(f"{amount:,g} x {percent:g}%" for amount, percent in pairs),
    )


class Mentioned:
    """What has come up on a call, and the amounts that can be worked out from it.

    Each way of working something out gives the exact amount, and the sum in words.
    """

    def __init__(self, bank: Bank) -> None:
        self.bank = bank
        self.heard = Known()  # What the customer has said.
        self.amounts: list[float] = []  # In rupees, from either of them.
        self.spending: list[float] = []  # In rupees, from the customer only.
        self.miles: list[float] = []

    def hear(self, text: str) -> None:
        """Take in what the customer says, because Lakshmi can repeat it."""
        figures = read_figures(text)
        self.heard.add_figures(figures)
        for figure in figures:
            self.remember(figure)
            if figure.value in self.amounts:
                self.spending.append(figure.value)
                if HALF.search(text):  # "1 lakh a month, about half of it abroad"
                    self.amounts.append(figure.value / 2)

    def remember(self, figure: Figure) -> None:
        """Keep an amount that a later figure could be worked out from."""
        if figure.is_miles:
            self.miles.append(figure.value)
        elif figure.value >= WORTH_REMEMBERING and not figure.is_percent:
            self.amounts.append(figure.value)

    def thousands(self) -> Iterator[tuple[float, str]]:
        """Work out how many times a thousand rupees goes into each amount."""
        for amount in self.amounts:
            yield amount / 1000, f"{amount:,g} / 1,000"

    def months_in_work(self) -> Iterator[tuple[float, str]]:
        """Work out how long someone has been in work, and how much longer they need."""
        said = sorted(self.heard.others)
        for years, months in product(said, [0.0, *said]):
            yield years * 12 + months, f"{years:g} years and {months:g} months"
        for needed in self.bank.eligibility.min_months_in_work.values():
            for months in said:
                yield needed - months, f"{needed} - {months:g}"

    def whole_years(self) -> Iterator[tuple[float, str]]:
        """Turn months the customer gave into years, when they come out exactly."""
        for months in sorted(self.heard.others):
            if months % 12 == 0:
                yield months / 12, f"{months:g} / 12 months"

    def rupees(self, turn: str, cards: list[Card]) -> Iterator[tuple[float, str]]:
        """Work out amounts of money from the ones already mentioned."""
        gst = self.bank.company.gst_percent
        own = amounts_of(cards)
        said = list(dict.fromkeys(self.amounts))
        for amount in [*said, *own]:
            yield amount, f"{amount:,g}"
            yield amount * 12, f"{amount:,g} x 12 months"
            yield amount / 12, f"{amount:,g} / 12 months"
            if "gst" in turn:
                yield amount * gst / 100, f"{amount:,g} x {gst:g}%"
                yield amount * (1 + gst / 100), f"{amount:,g} + {gst:g}% GST"
        for amount, percent in product(said, self.rates(turn, cards)):
            exact, how = amount * percent / 100, f"{amount:,g} x {percent:g}%"
            yield exact, how
            yield exact * 12, f"{how} x 12 months"
            if "gst" in turn:
                yield exact * (1 + gst / 100), f"{how} + {gst:g}% GST"
        yield from self.sums(turn, cards, said, own)
        if "mile" in turn:
            yield from self.spending_to_cover_a_fee(cards)
            yield from self.worth_of_miles(turn, cards)
        if any(word in turn for word in ("back", "percent", "earn", "a year")):
            for amount, how in self.cashback(cards):
                yield amount, how
                if "year" in turn:
                    yield amount * 12, f"({how}) x 12 months"

    def sums(
        self, turn: str, cards: list[Card], said: list[float], own: list[float]
    ) -> Iterator[tuple[float, str]]:
        """Add up amounts, or take one from another."""
        gst = self.bank.company.gst_percent
        for first, second in permutations([*said, *own], 2):
            if first in said:
                yield first - second, f"{first:,g} - {second:,g}"
                yield second - first, f"{second:,g} - {first:,g}"
        for first, second in combinations(said, 2):
            yield first + second, f"{first:,g} + {second:,g}"
        for some in combinations(dict.fromkeys(self.spending), 3):
            how = " + ".join(f"{amount:,g}" for amount in some)
            yield sum(some), how
            yield sum(some) * 12, f"({how}) x 12 months"
        for fee, amount in product([card.annual_fee for card in cards], said):
            with_gst = fee * (1 + gst / 100)
            if fee and "gst" in turn:
                yield amount - with_gst, f"{amount:,g} - ({fee:,g} + {gst:g}% GST)"

    def rates(self, turn: str, cards: list[Card]) -> list[float]:
        """Return the rates that go with what she's talking about."""
        company = self.bank.company
        rates = []
        for card in cards:
            transfer = card.balance_transfer
            rates += [
                ("interest", card.monthly_interest_percent),
                ("interest", card.yearly_interest_percent),
                ("percent a month", card.monthly_interest_percent),
                ("percent a year", card.yearly_interest_percent),
                ("currency", card.foreign_currency_fee_percent),
                ("abroad", card.foreign_currency_fee_percent),
                ("balance", transfer.fee_percent if transfer else 0),
            ]
        rates += [
            ("withdraw", company.shared_fees.cash_withdrawal_percent),
            ("cash", company.shared_fees.cash_withdrawal_percent),
            ("minimum", company.repayment.minimum_payment_percent),
            ("income", self.bank.eligibility.max_debt_percent_of_income),
        ]
        rates += [("percent", percent) for percent in self.heard.percents]
        return [percent for topic, percent in rates if topic in turn and percent]

    def cashback(self, cards: list[Card]) -> Iterator[tuple[float, str]]:
        """Work out the cashback on one, two or three kinds of spending.

        Only what the customer spends earns any. What's left of a total earns the
        lowest rate.
        """
        spent = list(dict.fromkeys(self.spending))
        for card in cards:
            if card.rewards.type != "cashback":
                continue
            percents = [rate.model_dump()["percent"] for rate in card.rewards.rates]
            if cap := card.rewards.monthly_cap:
                for percent in percents:
                    yield cap * 100 / percent, f"{cap:,g} / {percent:g}%"
            for terms in range(1, min(MOST_TERMS, len(percents)) + 1):
                for amounts in combinations(spent, terms):
                    for chosen in permutations(percents, terms):
                        pairs = list(zip(amounts, chosen, strict=True))
                        yield add_up(pairs)
                        for total in spent:
                            if total > sum(amounts):
                                left = total - sum(amounts)
                                yield add_up([*pairs, (left, min(percents))])

    def miles_as_percent(self, cards: list[Card]) -> Iterator[tuple[float, str]]:
        """Work out what a card's miles give back, as a percent of the spending."""
        terms = self.bank.company.miles
        for card in cards:
            for each in miles_per_rupee(card):
                percent = round(each * terms.worth * 100 / terms.miles, 2)
                yield percent, f"{each:g} miles a rupee"

    def miles_compared(self) -> Iterator[tuple[float, str]]:
        """Compare what the cards that earn miles give at home, and then abroad."""
        rates = [each for card in self.bank.cards if (each := miles_per_rupee(card))]
        for first, second in permutations(rates, 2):
            for one, other in zip(first, second, strict=True):
                yield one / other, f"{one:g} / {other:g} miles a rupee"

    def spending_to_cover_a_fee(self, cards: list[Card]) -> Iterator[tuple[float, str]]:
        """Work out the spending whose miles are worth a card's annual fee."""
        terms = self.bank.company.miles
        for card in cards:
            fee = card.annual_fee * (1 + self.bank.company.gst_percent / 100)
            for each in miles_per_rupee(card):
                yield (
                    fee / (each * terms.worth / terms.miles),
                    f"the spending that covers {card.annual_fee:,g} + GST",
                )

    def worth_of_miles(
        self, turn: str, cards: list[Card]
    ) -> Iterator[tuple[float, str]]:
        """Work out what miles are worth in rupees.

        The miles earned already cover a year, so only miles she has named are
        multiplied by 12.
        """
        terms = self.bank.company.miles
        said = [(miles, f"{miles:,g} miles") for miles in self.miles]
        if "year" in turn:
            said += [(miles * 12, f"{how} x 12 months") for miles, how in said]
        for miles, how in [*said, *self.miles_earned(cards)]:
            yield miles * terms.worth / terms.miles, f"the worth of {how}"

    def miles_earned(self, cards: list[Card]) -> Iterator[tuple[float, str]]:
        """Work out the miles on spending in India, abroad or both."""
        amounts = list(dict.fromkeys(self.amounts))
        amounts += [amount * 12 for amount in amounts]
        for card in cards:
            if card.rewards.type != "miles":
                continue
            home, abroad = miles_per_rupee(card)
            for amount in amounts:
                yield amount * home, f"{amount:,g} x {home:g}"
                yield amount * abroad, f"{amount:,g} x {abroad:g}"
            for first, second in permutations(amounts, 2):
                both = f"{second:,g} x {abroad:g}"
                yield (
                    first * home + second * abroad,
                    f"{first:,g} x {home:g} + {both}",
                )
                if first > second:
                    rest = first - second
                    yield (
                        rest * home + second * abroad,
                        f"{rest:,g} x {home:g} + {both}",
                    )
