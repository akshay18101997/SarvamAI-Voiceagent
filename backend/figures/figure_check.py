"""Check that every figure Lakshmi gives is in the records, or worked out from them."""

import re
from itertools import chain
from typing import Any

from backend.calls.models import ValueOfCards
from backend.figures.losses import said_to_be_left
from backend.figures.miles import miles_as_percent, miles_compared
from backend.figures.read_figures import (
    SCALES,
    UNITS,
    Figure,
    Known,
    read_figures,
    same,
)
from backend.figures.working_out import Mentioned
from backend.records import BANK, Bank, Card

SMALL_ENOUGH_TO_IGNORE = 31
# "Twice the miles" compares two cards. "Three times a year" doesn't.
COMPARES = re.compile(r"\btimes (?!a |an |each |per |in )")
SENTENCES = re.compile(r"(?<=[.?!])\s+")
# Such as "cards that start at 25,000 a month", which isn't about the card she named.
ANY_CARD = re.compile(r"\bcards that\b", re.IGNORECASE)
# "24 lakh miles, worth about 36,000 rupees", and not "the miles are worth it".
WORTH = re.compile(r"\bworth (?!it\b|its\b|the\b|your\b|paying\b)")


def known_from(*records: Any) -> Known:
    """Return every figure in some records."""
    known = Known()
    for record in records:
        known.add(record)
    return known


class Records:
    """The figures in the bank's records. Reading them takes longer than a call does."""

    def __init__(self, bank: Bank) -> None:
        scripts = bank.scripts.model_dump()
        self.approved = {*scripts.pop("key_facts").values(), *scripts.values()}
        self.by_card = {
            card.card_id: known_from(card.model_dump()) for card in bank.cards
        }
        settings = bank.company.model_dump(
            exclude={"calls": True, "callbacks": {"holidays"}}
        )
        self.shared = known_from(settings, bank.eligibility.model_dump())
        answers = known_from([faq.answer for faq in bank.faqs])
        of_cards = set().union(*(known.others for known in self.by_card.values()))
        self.shared.others |= answers.others - of_cards


RECORDS = Records(BANK)


class FigureCheck:
    """Follow one call, and sort each figure Lakshmi gives."""

    def __init__(self) -> None:
        self.bank = BANK
        self.mentioned = Mentioned(BANK)
        self.given: list[float] = []  # By the calculator, in miles or rupees.
        self.losses: list[float] = []  # What it said some cards lose in a year.
        self.worked_out: list[str] = []
        self.unknown: list[str] = []
        self.sentences: list[str] = []  # The ones with an unknown figure.
        self.talking_about = BANK.cards  # The cards she named last.

    def give(self, value: ValueOfCards) -> None:
        """Take in what the backend worked out for her, because she should repeat it."""
        self.given += [value.spent, value.spent_abroad, value.rupees_to_one]
        if value.their_card is not None:
            gaps = [abs(card.left - value.their_card) for card in value.cards]
            self.given += [value.their_card, *gaps]
        for card in value.cards:
            fees = card.annual_fee + card.fee_abroad
            self.given += [card.miles, card.earned, card.annual_fee, card.fee_abroad]
            self.given.append(fees)
            (self.given if card.left >= 0 else self.losses).append(abs(card.left))

    def hear(self, text: str) -> None:
        """Take in what the customer says, because Lakshmi can repeat it."""
        self.mentioned.hear(text)

    def check(self, text: str) -> None:
        """Sort each figure in something Lakshmi says."""
        if text in RECORDS.approved:
            return
        named = self.named_in(text)
        self.talking_about = named or self.talking_about
        for sentence in SENTENCES.split(text):
            about_any = ANY_CARD.search(sentence) and not self.named_in(sentence)
            cards = self.bank.cards if about_any or not named else named
            wrong = [self.wrong_worth(sentence), *self.losses_as_gains(sentence)]
            for figure in read_figures(sentence):
                if figure in wrong:
                    self.doubt(figure, sentence)
                else:
                    self.sort(figure, sentence, text.lower(), cards)

    def wrong_worth(self, sentence: str) -> Figure | None:
        """Return the amount some miles are said to be worth, if it doesn't fit them."""
        before, *after = WORTH.split(sentence, maxsplit=1)
        terms = self.bank.company.miles
        miles = [
            figure.value
            for figure in read_figures(before)
            if figure.is_miles and figure.value > terms.miles  # Not a rate.
        ]
        amounts = read_figures(after[0]) if after else []
        if not miles or not amounts or amounts[0].is_percent:
            return None
        amount = amounts[0]
        fits = any(
            same(amount.value, each * terms.worth / terms.miles * months)
            for each in miles
            for months in (1, 12, 1 / 12)
        )
        return None if fits else amount

    def losses_as_gains(self, sentence: str) -> list[Figure]:
        """Return what a card loses, where she says that it's what the card leaves."""
        return [
            figure
            for figure in said_to_be_left(sentence)
            if any(same(figure.value, loss) for loss in self.losses)
            and not any(same(figure.value, exact) for exact in self.given)
            and not self.mentioned.heard.has(figure)
        ]

    def named_in(self, text: str) -> list[Card]:
        """Return the cards that some text names."""
        return [card for card in self.bank.cards if card.name.split()[-1] in text]

    def sort(self, figure: Figure, sentence: str, turn: str, cards: list[Card]) -> None:
        """Accept a figure, or keep it with the sentence it was in."""
        if figure.unit == "times" and "mile" in turn and COMPARES.search(sentence):
            self.sort_comparison(figure, sentence)
            return
        if figure.value <= SMALL_ENOUGH_TO_IGNORE and figure.unit not in UNITS:
            return
        sources = [RECORDS.shared, self.mentioned.heard]
        sources += [RECORDS.by_card[card.card_id] for card in cards]
        if not any(known.has(figure) for known in sources) and not self.was_given(
            figure
        ):
            how = self.explain(figure, turn)
            if not how:
                self.doubt(figure, sentence)
                return
            self.worked_out.append(f"{figure.value:,g} {figure.unit} = {how}")
        self.mentioned.remember(figure)

    def was_given(self, figure: Figure) -> bool:
        """Return whether the calculator gave her this figure, or she rounded it."""
        return not figure.is_percent and any(
            same(figure.value, exact) for exact in [*self.given, *self.losses]
        )

    def doubt(self, figure: Figure, sentence: str) -> None:
        """Keep a figure that can't be explained, and what she said."""
        self.unknown.append(f"{figure.value:,g} {figure.unit}: {sentence}")
        if sentence not in self.sentences:
            self.sentences.append(sentence)

    def sort_comparison(self, figure: Figure, sentence: str) -> None:
        """Accept how many times the miles one card gives, or keep its sentence."""
        ratios = {round(exact, 2): how for exact, how in miles_compared(self.bank)}
        if how := ratios.get(round(figure.value, 2)):
            self.worked_out.append(f"{figure.value:,g} times = {how}")
        else:
            self.doubt(figure, sentence)

    def explain(self, figure: Figure, turn: str) -> str | None:
        """Return the way to work out a figure that comes closest, if there is one."""
        cards, mentioned = self.talking_about, self.mentioned
        if figure.is_percent:
            ways = miles_as_percent(self.bank, cards) if "mile" in turn else iter(())
            return next((how for exact, how in ways if exact == figure.value), None)
        in_rupees = figure.unit in ("rupee", "rupees")
        many = figure.value >= SCALES["lakh"] and "mile" in turn
        if figure.is_miles or (many and not in_rupees):
            ways = chain(mentioned.miles_earned(cards), mentioned.rupees(turn, cards))
        elif figure.unit in ("month", "months"):
            ways = mentioned.months_in_work()
        elif figure.unit in ("year", "years"):
            ways = mentioned.whole_years()
        elif figure.unit in UNITS and not in_rupees:
            return None
        elif figure.unit == "times":  # 70 times the cost of a thousand rupees.
            ways = mentioned.thousands()
        else:
            ways = mentioned.rupees(turn, cards)
        fits = [
            (abs(figure.value - exact), how)
            for exact, how in ways
            if same(figure.value, exact)
        ]
        return min(fits, key=lambda fit: fit[0])[1] if fits else None
