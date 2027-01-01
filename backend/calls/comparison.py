"""What each card is worth to a customer, as it was worked out on their call."""

import datetime as dt
import sqlite3

from backend.calls.models import Comparison, ValueOfCards
from backend.calls.saved import find, latest_check
from backend.clock import stamp
from backend.exchange_rates import ExchangeRate
from backend.records import BANK
from backend.rules.card_value import MONTHS, Spending, compare, side_by_side


def work_out(spending: Spending, rate: ExchangeRate) -> ValueOfCards:
    """Work out a year with every card, from what a customer would spend."""
    month = spending.in_a_month(rate.rupees)
    spent, percent = month.total * MONTHS, spending.cashback_on_their_card
    return ValueOfCards(
        spent=spent,
        spent_abroad=month.abroad * MONTHS,
        currency_abroad=spending.currency_abroad,
        rupees_to_one=rate.rupees,
        rate_from=rate.as_of,
        their_card=None if percent is None else spent * percent / 100,
        cards=compare(BANK.cards, month, BANK.company),
    )


def save_value(
    db: sqlite3.Connection, call_id: str, value: ValueOfCards, now: dt.datetime
) -> None:
    """Save what was worked out for a customer."""
    db.execute(
        "INSERT INTO values_worked_out (call_id, value, worked_out_at) "
        "VALUES (?, ?, ?)",
        [call_id, value.model_dump_json(), stamp(now)],
    )


def values_on(db: sqlite3.Connection, call_id: str) -> list[ValueOfCards]:
    """Return everything worked out on a call, oldest first."""
    rows = db.execute(
        "SELECT value FROM values_worked_out WHERE call_id = ? ORDER BY value_id",
        [call_id],
    )
    return [ValueOfCards.model_validate_json(row["value"]) for row in rows]


def put_side_by_side(
    db: sqlite3.Connection, call_id: str, value: ValueOfCards
) -> Comparison:
    """Choose two cards to compare, and say which of them the customer can't have."""
    on_screen = find(db, call_id)["card_id"]
    checks = latest_check(db, call_id)
    not_available = {check.card_id for check in checks if not check.likely}
    two = side_by_side(value.cards, on_screen, not_available)
    return Comparison(
        **value.model_dump(exclude={"cards"}),
        cards=two,
        not_available=[card.name for card in two if card.card_id in not_available],
    )


def comparison_on(db: sqlite3.Connection, call_id: str) -> Comparison | None:
    """Return the last two cards compared on a call, or nothing if none were."""
    values = values_on(db, call_id)
    return put_side_by_side(db, call_id, values[-1]) if values else None
