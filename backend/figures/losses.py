"""Tell whether she says that an amount is what a card leaves, or what it loses."""

import re

from backend.figures.read_figures import Figure, read_figures

# "Voyager leaves you 500, and Horizon costs you 200" says two things.
PARTS = re.compile(r"[,;:]\s+|\s+(?:and|but|while|so|or)\s+(?!\d)")
LOSS = re.compile(
    r"\b(?:costs?|costing|los(?:e|es|ing|s)|short|behind|minus|negative|worse off"
    r"|out of pocket)\b|(?:n['’]t|\bnot|\bnever) (?:leave|cover)\b",
    re.IGNORECASE,
)
GAIN = re.compile(
    r"\b(?:leav(?:e|es|ing)|left|earns?|gains?|saves?|ahead|better off)\b",
    re.IGNORECASE,
)


def said_to_be_left(sentence: str) -> list[Figure]:
    """Return the figures that she says a card leaves or earns.

    A part with no such word of its own follows the part before it, as in "Voyager
    leaves you 500, and Horizon 200".
    """
    left: list[Figure] = []
    is_gain = False
    for part in PARTS.split(sentence):
        if LOSS.search(part):
            is_gain = False
        elif GAIN.search(part):
            is_gain = True
        if is_gain:
            left += read_figures(part)
    return left
