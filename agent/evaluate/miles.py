"""Work out what the cards that earn miles give."""

from collections.abc import Iterator
from itertools import permutations

from backend.records import Bank, Card


def miles_per_rupee(card: Card) -> list[float]:
    """Return what a card earns in India and then abroad, or nothing if not miles."""
    if card.rewards.type != "miles":
        return []
    return [rate.model_dump()["miles_per_rupee"] for rate in card.rewards.rates]


def miles_as_percent(bank: Bank, cards: list[Card]) -> Iterator[tuple[float, str]]:
    """Work out what a card's miles give back, as a percent of the spending."""
    terms = bank.company.miles
    for card in cards:
        for each in miles_per_rupee(card):
            percent = round(each * terms.worth * 100 / terms.miles, 2)
            yield percent, f"{each:g} miles a rupee"


def miles_compared(bank: Bank) -> Iterator[tuple[float, str]]:
    """Compare what the cards that earn miles give at home, and then abroad."""
    rates = [each for card in bank.cards if (each := miles_per_rupee(card))]
    for first, second in permutations(rates, 2):
        for one, other in zip(first, second, strict=True):
            yield one / other, f"{one:g} / {other:g} miles a rupee"


def spending_to_cover_a_fee(
    bank: Bank, cards: list[Card]
) -> Iterator[tuple[float, str]]:
    """Work out the spending whose miles are worth a card's annual fee."""
    terms = bank.company.miles
    for card in cards:
        fee = card.annual_fee * (1 + bank.company.gst_percent / 100)
        for each in miles_per_rupee(card):
            yield (
                fee / (each * terms.worth / terms.miles),
                f"the spending that covers {card.annual_fee:,g} + GST",
            )


def miles_earned(
    cards: list[Card], amounts: list[float]
) -> Iterator[tuple[float, str]]:
    """Work out the miles on spending in India, abroad or both."""
    amounts = list(dict.fromkeys(amounts))
    amounts += [amount * 12 for amount in amounts]
    for card in cards:
        if card.rewards.type != "miles":
            continue
        home, abroad = miles_per_rupee(card)
        for amount in amounts:
            yield amount * home, f"{amount:,g} x {home:g}"
            yield amount * abroad, f"{amount:,g} x {abroad:g}"
        for first, second in permutations(amounts, 2):
            both = f"{second:,g} x {abroad:g}"
            yield (
                first * home + second * abroad,
                f"{first:,g} x {home:g} + {both}",
            )
            if first > second:
                rest = first - second
                yield (
                    rest * home + second * abroad,
                    f"{rest:,g} x {home:g} + {both}",
                )
