"""Check the figures Lakshmi gave on a call."""

import sqlite3

from backend.calls.models import ValueOfCards
from backend.figures.figure_check import FigureCheck


def check_figures(turns: list[sqlite3.Row], values: list[ValueOfCards]) -> FigureCheck:
    """Compare each figure with the records, the customer's words and the calculator.

    It needs no database, so that a long list of calls never holds up a live one.
    """
    figures = FigureCheck()
    for value in values:
        figures.give(value)
    for turn in turns:
        if turn["speaker"] == "caller":
            figures.hear(turn["text"])
        else:
            figures.check(turn["text"])
    return figures
