"""Today's exchange rates, from Frankfurter. It's sent nothing about anyone's call."""

from dataclasses import dataclass
from datetime import date
from urllib.request import urlopen

from pydantic import BaseModel, TypeAdapter

ADDRESS = "https://api.frankfurter.dev/v2/rates?base=INR"
SECONDS_TO_WAIT = 20


class Quote(BaseModel):
    """How much of another currency one rupee buys, as Frankfurter sends it."""

    date: date
    quote: str
    rate: float


@dataclass(frozen=True)
class ExchangeRate:
    """How many rupees one of a currency costs, and the day that was true."""

    rupees: float
    as_of: date | None


RUPEE = ExchangeRate(rupees=1, as_of=None)
RATES: dict[str, ExchangeRate] = {}


def refresh() -> None:
    """Get the latest rates. If that fails, the ones from before stay."""
    with urlopen(ADDRESS, timeout=SECONDS_TO_WAIT) as reply:
        quotes = TypeAdapter(list[Quote]).validate_json(reply.read())
    RATES.update(
        {
            each.quote: ExchangeRate(rupees=1 / each.rate, as_of=each.date)
            for each in quotes
            if each.rate > 0
        }
    )


def find(currency: str) -> ExchangeRate | None:
    """Return a currency's rate, or None when there isn't one."""
    return RUPEE if currency == "INR" else RATES.get(currency)
