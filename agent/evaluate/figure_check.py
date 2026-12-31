"""Check that every figure Lakshmi gives is in the records, or worked out from them."""

import re
from itertools import chain
from math import floor, log10
from typing import Any

from agent.evaluate.miles import miles_as_percent, miles_compared, miles_earned
from agent.evaluate.read_figures import SCALES, UNITS, Figure, Known, read_figures
from agent.evaluate.working_out import Mentioned
from backend.records import Bank, Card

SMALL_ENOUGH_TO_IGNORE = 31
FAIR_ROUNDING = 0.02  # "Roughly 5,000" is fair for 5,062, and not for 5,400.
# "Twice the miles" compares two cards. "Three times a year" doesn't.
COMPARES = re.compile(r"\btimes (?!a |an |each |per |in )")
SENTENCES = re.compile(r"(?<=[.?!])\s+")
# Such as "cards that start at 25,000 a month", which isn't about the card she named.
ANY_CARD = re.compile(r"\bcards that\b", re.IGNORECASE)


def same(said: float, exact: float) -> bool:
    """Return whether a figure is the exact one, or a fair rounding of it."""
    if abs(said - exact) < 1:
        return True
    if said % 1000 == 0 and abs(said - exact) <= min(500, exact * FAIR_ROUNDING):
        return True
    size = floor(log10(abs(exact))) if exact else 0
    steps = [10 ** (size - digits) for digits in (1, 2, 3)]
    return any(said % step == 0 and abs(said - exact) <= step / 2 for step in steps)


def known_from(*records: Any) -> Known:
    """Return every figure in some records."""
    known = Known()
    for record in records:
        known.add(record)
    return known


class FigureCheck:
    """Follow one call, and sort each figure Lakshmi gives."""

    def __init__(self, bank: Bank) -> None:
        self.bank = bank
        self.mentioned = Mentioned(bank)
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
        self.worked_out: list[str] = []
        self.unknown: list[str] = []
        self.talking_about = bank.cards  # The cards she named last.

    def give(self, text: str) -> None:
        """Take in what the backend worked out for her, because she should repeat it."""
        self.shared.add_figures(read_figures(text))

    def hear(self, text: str) -> None:
        """Take in what the customer says, because Lakshmi can repeat it."""
        self.mentioned.hear(text)

    def check(self, text: str) -> None:
        """Sort each figure in something Lakshmi says."""
        if text in self.approved:
            return
        named = self.named_in(text)
        self.talking_about = named or self.talking_about
        for sentence in SENTENCES.split(text):
            about_any = ANY_CARD.search(sentence) and not self.named_in(sentence)
            cards = self.bank.cards if about_any or not named else named
            for figure in read_figures(sentence):
                self.sort(figure, sentence, text.lower(), cards)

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
        sources = [self.shared, self.mentioned.heard]
        sources += [self.by_card[card.card_id] for card in cards]
        if not any(known.has(figure) for known in sources):
            how = self.explain(figure, turn)
            if not how:
                self.unknown.append(f"{figure.value:,g} {figure.unit}: {sentence}")
                return
            self.worked_out.append(f"{figure.value:,g} {figure.unit} = {how}")
        self.mentioned.remember(figure)

    def sort_comparison(self, figure: Figure, sentence: str) -> None:
        """Accept how many times the miles one card gives, or keep its sentence."""
        ratios = {round(exact, 2): how for exact, how in miles_compared(self.bank)}
        if how := ratios.get(round(figure.value, 2)):
            self.worked_out.append(f"{figure.value:,g} times = {how}")
        else:
            self.unknown.append(f"{figure.value:,g} times: {sentence}")

    def explain(self, figure: Figure, turn: str) -> str | None:
        """Return the way to work out a figure that comes closest, if there is one."""
        cards, mentioned = self.talking_about, self.mentioned
        if figure.is_percent:
            ways = miles_as_percent(self.bank, cards) if "mile" in turn else iter(())
            return next((how for exact, how in ways if exact == figure.value), None)
        in_rupees = figure.unit in ("rupee", "rupees")
        many = figure.value >= SCALES["lakh"] and "mile" in turn
        if figure.is_miles or (many and not in_rupees):
            ways = chain(
                miles_earned(cards, mentioned.amounts), mentioned.rupees(turn, cards)
            )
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
