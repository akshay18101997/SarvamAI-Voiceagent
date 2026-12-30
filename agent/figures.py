"""Check that every figure Lakshmi gives is in the records, or worked out from them."""

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from itertools import chain, combinations, permutations, product
from math import floor, log10
from typing import Any

from agent.speech import SPELLED_OUT
from backend.records import Bank, Card

ONES = {
    **{"one": 1, "two": 2, "three": 3, "four": 4, "five": 5},
    **{"six": 6, "seven": 7, "eight": 8, "nine": 9},
}
TEENS = {
    **{"zero": 0, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13},
    **{"fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17},
    **{"eighteen": 18, "nineteen": 19},
}
TENS = {
    **{"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50},
    **{"sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90},
}
SCALES = {"thousand": 1000, "lakh": 100_000, "million": 1_000_000, "crore": 10_000_000}
# What makes a small number a figure. "One card" and "at 11" aren't figures.
UNITS = {
    *("percent", "%", "rupee", "rupees", "mile", "miles", "minutes", "hours"),
    *("day", "days", "month", "months", "year", "years"),
    *("visit", "visits", "trips", "transfers", "guest", "guests", "tickets"),
}
SMALL_ENOUGH_TO_IGNORE = 31
WORTH_REMEMBERING = 100

MONTH = (
    r"(?:january|february|march|april|may|june|july|august|september|october"
    r"|november|december)"
)
DAY = r"\d{1,2}(?:st|nd|rd|th)?"
NOT_FIGURES = re.compile(
    r"\bplus 91\b|"
    r"\b[a-z]{3,}\d+\b|"  # part of an email address
    r"\b\d{4}-\d\d-\d\d\b|"
    rf"\b{DAY}(?: of)? {MONTH}(?:,? \d{{4}})?\b"
    rf"|\b{MONTH} {DAY}(?:,? \d{{4}})?\b"
    r"|\b\d{1,2}(?:st|nd|rd|th)\b"
    r"|\b\d{1,2}:\d\d(?: ?[ap]\.?m\b\.?)?"
    r"|\b\d{1,2} ?[ap]\.?m\b\.?"
)
IN_WORDS = re.compile(
    rf"\b(?:(?P<tens>{'|'.join(TENS)})(?:[ -](?P<ones>{'|'.join(ONES)}))?"
    rf"|(?P<small>{'|'.join([*ONES, *TEENS])}))\b"
)
NUMBER = r"\d+(?:,\d+)*(?:\.\d+)?"
SCALE = rf"(?:{'|'.join(SCALES)})s?\b"
SCALED = re.compile(
    rf"\b{NUMBER} {SCALE}(?: (?:and )?{NUMBER} {SCALE})*"
    r"(?: (?:and )?\d{1,3}\b(?![,.]?\d| ?%| percent| and a half))?"
)
PAISE = re.compile(
    rf"(\d) rupees (?:and )?(\d\d)\b(?: paise|(?![,.]?\d| ?(?:{'|'.join(UNITS)})\b))"
)
FIGURE = re.compile(
    rf"({NUMBER})\s*(?:(?:airport|lounge|free|full|more|working)\s+)*([a-z]+|%)?"
)
# "Twice the miles" compares two cards. "Three times a year" doesn't.
COMPARES = re.compile(r"\btimes (?!a |an |each |per |in )")
SENTENCES = re.compile(r"(?<=[.?!])\s+")
HALF = re.compile(r"\b(?<!and a )half (?:of|is|goes|abroad|in)\b", re.IGNORECASE)
MOST_TERMS = 3
FAIR_ROUNDING = 0.02  # "Roughly 5,000" is fair for 5,062, and not for 5,400.


@dataclass(frozen=True)
class Figure:
    """A number someone said, and the word after it."""

    value: float
    unit: str

    @property
    def is_percent(self) -> bool:
        """Whether it's a rate."""
        return self.unit in ("percent", "%")

    @property
    def is_miles(self) -> bool:
        """Whether it counts miles."""
        return self.unit in ("mile", "miles")


def in_digits(found: re.Match[str]) -> str:
    """Return a number word below a hundred as digits."""
    if small := found["small"]:
        return str({**ONES, **TEENS}[small])
    return str(TENS[found["tens"]] + ONES.get(found["ones"], 0))


def scaled_up(found: re.Match[str]) -> str:
    """Return an amount in lakh and thousand as one number."""
    parts = re.findall(rf"({NUMBER})(?: ({'|'.join(SCALES)}))?", found[0])
    return str(
        sum(
            float(number.replace(",", "")) * SCALES.get(scale, 1)
            for number, scale in parts
        )
    )


def read_figures(text: str) -> list[Figure]:
    """Return every number in some text, reading "1 lakh 25 thousand" whole."""
    text = SPELLED_OUT.sub(" ; ", text).lower()
    text = re.sub(r"\ba (?=hundred|thousand|lakh|crore)", "1 ", text)
    text = NOT_FIGURES.sub(" ; ", IN_WORDS.sub(in_digits, text))
    text = re.sub(
        r"(\d) point (\d(?: \d)*)\b",
        lambda found: f"{found[1]}.{found[2].replace(' ', '')}",
        text,
    )
    text = re.sub(r"(\d) and a half", r"\1.5", text.replace("half a", "0.5"))
    text = re.sub(
        r"\b(\d) hundred(?: (?:and )?(\d{1,2})\b)?",
        lambda found: f"{found[1]}{found[2] or 0:0>2}",
        text,
    )
    text = PAISE.sub(r"\1.\2 rupees", SCALED.sub(scaled_up, text))
    return [
        Figure(float(number.replace(",", "")), unit)
        for number, unit in FIGURE.findall(text)
    ]


@dataclass
class Known:
    """Figures that can be repeated, with the rates kept apart from the rest."""

    percents: set[float] = field(default_factory=set)
    others: set[float] = field(default_factory=set)

    def add(self, record: Any, name: str = "") -> None:
        """Take in every number in a record, including those written in its words."""
        if isinstance(record, dict):
            for key, value in record.items():
                self.add(value, key)
        elif isinstance(record, list | tuple):
            for value in record:
                self.add(value, name)
        elif isinstance(record, str):
            self.add_figures(read_figures(record))
        elif isinstance(record, int | float) and not isinstance(record, bool):
            (self.percents if "percent" in name else self.others).add(float(record))

    def add_figures(self, figures: list[Figure]) -> None:
        """Take in what someone said."""
        for figure in figures:
            (self.percents if figure.is_percent else self.others).add(figure.value)

    def has(self, figure: Figure) -> bool:
        """Return whether a figure is one of these."""
        return figure.value in (self.percents if figure.is_percent else self.others)


def add_up(pairs: list[tuple[float, float]]) -> tuple[float, str]:
    """Add up a percent of each amount."""
    return (
        sum(amount * percent / 100 for amount, percent in pairs),
        " + ".join(f"{amount:,g} x {percent:g}%" for amount, percent in pairs),
    )


def same(said: float, exact: float) -> bool:
    """Return whether a figure is the exact one, or a fair rounding of it."""
    if abs(said - exact) < 1:
        return True
    if said % 1000 == 0 and abs(said - exact) <= min(500, exact * FAIR_ROUNDING):
        return True
    size = floor(log10(abs(exact))) if exact else 0
    steps = [10 ** (size - digits) for digits in (1, 2, 3)]
    return any(said % step == 0 and abs(said - exact) <= step / 2 for step in steps)


class FigureCheck:
    """Follow one call, and sort each figure Lakshmi gives."""

    def __init__(self, bank: Bank) -> None:
        self.bank = bank
        scripts = bank.scripts.model_dump()
        self.approved = {*scripts.pop("key_facts").values(), *scripts.values()}
        self.by_card: dict[str, Known] = {}
        for card in bank.cards:
            self.by_card[card.card_id] = known = Known()
            known.add(card.model_dump())
        self.shared = Known()
        self.shared.add(bank.company.model_dump(exclude={"calls"}))
        self.shared.add(bank.eligibility.model_dump())
        answers = Known()
        answers.add([faq.answer for faq in bank.faqs])
        of_cards = set().union(*(known.others for known in self.by_card.values()))
        self.shared.others |= answers.others - of_cards
        self.heard = Known()  # What the customer has said.
        self.amounts: list[float] = []  # In rupees, from either of them.
        self.spending: list[float] = []  # In rupees, from the customer only.
        self.miles: list[float] = []
        self.worked_out: list[str] = []
        self.unknown: list[str] = []
        self.talking_about = bank.cards  # The cards she named last.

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

    def check(self, text: str) -> None:
        """Sort each figure in something Lakshmi says."""
        if text in self.approved:
            return
        named = [card for card in self.bank.cards if card.name.split()[-1] in text]
        self.talking_about = named or self.talking_about
        for sentence in SENTENCES.split(text):
            for figure in read_figures(sentence):
                self.sort(figure, sentence, text.lower(), named or self.bank.cards)

    def sort(self, figure: Figure, sentence: str, turn: str, cards: list[Card]) -> None:
        """Accept a figure, or keep it with the sentence it was in."""
        if figure.unit == "times" and "mile" in turn and COMPARES.search(sentence):
            ratios = {round(exact, 2): how for exact, how in self.miles_compared()}
            if how := ratios.get(round(figure.value, 2)):
                self.worked_out.append(f"{figure.value:,g} times = {how}")
            else:
                self.unknown.append(f"{figure.value:,g} times: {sentence}")
            return
        if figure.value <= SMALL_ENOUGH_TO_IGNORE and figure.unit not in UNITS:
            return
        sources = [self.shared, self.heard]
        sources += [self.by_card[card.card_id] for card in cards]
        if not any(known.has(figure) for known in sources):
            how = self.explain(figure, turn)
            if not how:
                self.unknown.append(f"{figure.value:,g} {figure.unit}: {sentence}")
                return
            self.worked_out.append(f"{figure.value:,g} {figure.unit} = {how}")
        self.remember(figure)

    def explain(self, figure: Figure, turn: str) -> str | None:
        """Return the way to work out a figure that comes closest, if there is one."""
        cards = self.talking_about
        if figure.is_percent:
            ways = self.miles_as_percent(cards) if "mile" in turn else iter(())
            return next((how for exact, how in ways if exact == figure.value), None)
        if figure.is_miles or (figure.value >= SCALES["lakh"] and "mile" in turn):
            ways = chain(self.miles_earned(cards), self.rupees(turn, cards))
        elif figure.unit in ("month", "months"):
            ways = self.months_in_work()
        elif figure.unit in UNITS - {"rupee", "rupees"}:
            return None
        elif figure.unit == "times":  # 70 times the cost of a thousand rupees.
            ways = ((amount / 1000, f"{amount:,g} / 1,000") for amount in self.amounts)
        else:
            ways = self.rupees(turn, cards)
        fits = [
            (abs(figure.value - exact), how)
            for exact, how in ways
            if same(figure.value, exact)
        ]
        return min(fits, key=lambda fit: fit[0])[1] if fits else None

    def months_in_work(self) -> Iterator[tuple[float, str]]:
        """Work out how long someone has been in work, and how much longer they need."""
        said = sorted(self.heard.others)
        for years, months in product(said, [0.0, *said]):
            yield years * 12 + months, f"{years:g} years and {months:g} months"
        for needed in self.bank.eligibility.min_months_in_work.values():
            for months in said:
                yield needed - months, f"{needed} - {months:g}"

    def of_cards(self, cards: list[Card]) -> list[float]:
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

    def rupees(self, turn: str, cards: list[Card]) -> Iterator[tuple[float, str]]:
        """Work out amounts of money from the ones already mentioned."""
        gst = self.bank.company.gst_percent
        own = self.of_cards(cards)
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
        for amount, how in self.rewards(turn, cards):
            yield amount, how
            if "year" in turn:
                yield amount * 12, f"({how}) x 12 months"

    def rewards(self, turn: str, cards: list[Card]) -> Iterator[tuple[float, str]]:
        """Work out what the miles or the cashback on the spending are worth."""
        if "mile" in turn:
            yield from self.worth_of_miles(cards)
        if any(word in turn for word in ("back", "percent", "earn", "a year")):
            yield from self.cashback(cards)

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
            if card.rewards.type == "miles":
                for rate in card.rewards.rates:
                    each = rate.model_dump()["miles_per_rupee"]
                    percent = round(each * terms.worth * 100 / terms.miles, 2)
                    yield percent, f"{each:g} miles a rupee"

    def miles_compared(self) -> Iterator[tuple[float, str]]:
        """Compare what the cards that earn miles give at home, and then abroad."""
        rates = [
            [rate.model_dump()["miles_per_rupee"] for rate in card.rewards.rates]
            for card in self.bank.cards
            if card.rewards.type == "miles"
        ]
        for first, second in permutations(rates, 2):
            for one, other in zip(first, second, strict=True):
                yield one / other, f"{one:g} / {other:g} miles a rupee"

    def spending_to_cover_a_fee(self, cards: list[Card]) -> Iterator[tuple[float, str]]:
        """Work out the spending whose miles are worth a card's annual fee."""
        terms = self.bank.company.miles
        for card in cards:
            if card.rewards.type != "miles":
                continue
            fee = card.annual_fee * (1 + self.bank.company.gst_percent / 100)
            for rate in card.rewards.rates:
                each = rate.model_dump()["miles_per_rupee"]
                yield (
                    fee / (each * terms.worth / terms.miles),
                    f"the spending that covers {card.annual_fee:,g} + GST",
                )

    def worth_of_miles(self, cards: list[Card]) -> Iterator[tuple[float, str]]:
        """Work out what miles are worth in rupees."""
        terms = self.bank.company.miles
        said = [(miles, f"{miles:,g} miles") for miles in self.miles]
        for miles, how in [*said, *self.miles_earned(cards)]:
            yield miles * terms.worth / terms.miles, f"the worth of {how}"

    def miles_earned(self, cards: list[Card]) -> Iterator[tuple[float, str]]:
        """Work out the miles on spending in India, abroad or both."""
        amounts = list(dict.fromkeys(self.amounts))
        amounts += [amount * 12 for amount in amounts]
        for card in cards:
            if card.rewards.type != "miles":
                continue
            home, abroad = (
                rate.model_dump()["miles_per_rupee"] for rate in card.rewards.rates
            )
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
