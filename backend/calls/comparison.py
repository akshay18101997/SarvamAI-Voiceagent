"""What each card is worth to a customer, as it was worked out on their call."""

import datetime as dt
import sqlite3

from backend.calls.models import ValueOfCards
from backend.calls.saved import find, latest_check
from backend.clock import stamp
from backend.exchange_rates import ExchangeRate
from backend.records import BANK
from backend.rules.card_value import MONTHS, Spending, compare, side_by_side


def work_out(spending: Spending, rate: ExchangeRate) -> ValueOfCards:
    """Work out a year with every card, from what a customer would spend."""
    month = spending.in_a_month(rate.rupees)
    return ValueOfCards(
        spent=month.total * MONTHS,
        spent_abroad=month.abroad * MONTHS,
        currency_abroad=spending.currency_abroad,
        rupees_to_one=rate.rupees,
        rate_from=rate.as_of,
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


def comparison_on(db: sqlite3.Connection, call_id: str) -> ValueOfCards | None:
    """Return the two cards to put side by side, or nothing if there aren't two."""
    values = values_on(db, call_id)
    if not values:
        return None
    on_screen = find(db, call_id)["card_id"]
    checks = latest_check(db, call_id)
    ruled_out = {check.card_id for check in checks if not check.likely}
    two = side_by_side(values[-1].cards, on_screen, ruled_out)
    return values[-1].model_copy(update={"cards": two}) if len(two) > 1 else None
