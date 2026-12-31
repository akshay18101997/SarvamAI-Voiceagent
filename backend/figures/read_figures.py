"""Read the figures in what someone says, in digits or in words."""

import re
from dataclasses import dataclass, field
from math import floor, log10
from typing import Any

from backend.rules.customer_names import EMAIL, MOBILE
from backend.rules.private_numbers import DIGITS

ONES = {word: int(digit) for word, digit in DIGITS.items() if digit != "0"}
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
FAIR_ROUNDING = 0.02  # "Roughly 5,000" is fair for 5,062, and not for 5,400.

MONTH = (
    r"(?:january|february|march|april|may|june|july|august|september|october"
    r"|november|december)"
)
DAY = r"\d{1,2}(?:st|nd|rd|th)?"
CONTACT = re.compile(rf"{MOBILE}|{EMAIL}|\b[A-Z]{{2,3}}-\d+\b")  # APP-0001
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
    text = CONTACT.sub(" ; ", text).lower()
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


def same(said: float, exact: float) -> bool:
    """Return whether a figure is the exact one, or a fair rounding of it."""
    if abs(said - exact) < 1:
        return True
    if said % 1000 == 0 and abs(said - exact) <= min(500, exact * FAIR_ROUNDING):
        return True
    size = floor(log10(abs(exact))) if exact else 0
    steps = [10 ** (size - digits) for digits in (1, 2, 3)]
    return any(said % step == 0 and abs(said - exact) <= step / 2 for step in steps)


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
