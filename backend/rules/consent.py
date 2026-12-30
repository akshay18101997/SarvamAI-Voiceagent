"""What has to be said on a call before anything a customer gave can be saved."""

import re
from dataclasses import dataclass

from backend.rules.private_numbers import DIGITS

DIGIT_WORDS = re.compile(
    rf"\b(?:(?P<times>double|triple)\s+)?(?P<digit>{'|'.join(DIGITS)})\b", re.IGNORECASE
)
IN_WORDS = str.maketrans({"@": "at", ".": "dot", "_": "underscore", "+": "plus"})


@dataclass(frozen=True)
class Agreement:
    """The details a customer agreed to, and the words they agreed with."""

    details: list[str]
    said_yes: bool
    words: str


@dataclass(frozen=True)
class Said:
    """What each of them has said on a call, oldest first."""

    by_lakshmi: list[str]
    by_customer: list[str]


def in_figures(found: re.Match[str]) -> str:
    """Return a digit that was said as a word, as often as it was meant."""
    times = {"double": 2, "triple": 3}.get((found["times"] or "").casefold(), 1)
    return DIGITS[found["digit"].casefold()] * times


def were_read_back(details: list[str], turns: list[str]) -> bool:
    """Return whether Lakshmi said each detail, whatever the spacing.

    An email counts in its usual form or in words, such as "asha at example dot com",
    and so does a number, such as "nine eight triple zero".
    """
    said, *wanted = (
        re.sub(r"[\s,-]", "", DIGIT_WORDS.sub(in_figures, text))
        .casefold()
        .translate(IN_WORDS)
        for text in [" ".join(turns), *details]
    )
    return all(detail in said for detail in wanted)


def were_said(words: str, turns: list[str]) -> bool:
    """Return whether these words are in what someone said, whatever the punctuation."""
    wanted, said = (
        f" {' '.join(re.findall(r'\w+', text.casefold()))} "
        for text in [words, " ".join(turns)]
    )
    return bool(wanted.strip()) and wanted in said


def consent_refusal(agreement: Agreement, said: Said, question: str) -> str | None:
    """Return what's missing before these details can be saved, for Lakshmi to say.

    She has to have read them back, and the customer has to have said yes, in words
    they really said on this call.
    """
    *others, last = agreement.details
    if not were_read_back(agreement.details, said.by_lakshmi):
        return (
            "I need to check your details with you first. "
            f"I have {', '.join(others)} and {last}. Is that right?"
        )
    if not agreement.said_yes or not were_said(agreement.words, said.by_customer):
        return f"I need a clear yes before I save anything. {question}"
    return None
