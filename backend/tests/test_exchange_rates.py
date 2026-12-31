"""Check the exchange rates, without asking for real ones."""

from datetime import date
from io import BytesIO
from urllib.error import URLError

import pytest
from pydantic import ValidationError

from backend import exchange_rates

SENT = b"""[
    {"date": "2027-01-11", "base": "INR", "quote": "USD", "rate": 0.0125},
    {"date": "2027-01-10", "base": "INR", "quote": "XXX", "rate": 0}
]"""


def answer_with(monkeypatch, sent: bytes) -> list:
    asked = []

    def urlopen(address, timeout):
        asked.append(address)
        return BytesIO(sent)

    monkeypatch.setattr(exchange_rates, "urlopen", urlopen)
    return asked


def test_a_rate_says_how_many_rupees_and_from_which_day(monkeypatch):
    asked = answer_with(monkeypatch, SENT)
    exchange_rates.refresh()
    dollar = exchange_rates.find("USD")
    assert dollar == exchange_rates.ExchangeRate(80, date(2027, 1, 11))
    assert exchange_rates.find("XXX") is None
    assert asked == [exchange_rates.ADDRESS]


def test_a_rupee_needs_no_rate():
    assert exchange_rates.find("INR") == exchange_rates.RUPEE
    assert exchange_rates.find("USD") is None


@pytest.mark.parametrize("sent", [b"", b"<html>", b'[{"quote": "USD"}]'])
def test_the_rates_from_before_stay_when_new_ones_cannot_be_read(monkeypatch, sent):
    answer_with(monkeypatch, SENT)
    exchange_rates.refresh()
    answer_with(monkeypatch, sent)
    with pytest.raises(ValidationError):
        exchange_rates.refresh()
    assert exchange_rates.RATES["USD"].rupees == 80


def test_a_lost_connection_leaves_the_rates_alone():
    with pytest.raises(URLError):
        exchange_rates.refresh()
    assert exchange_rates.RATES == {}
