"""What each card would earn and cost someone in a year."""

from dataclasses import dataclass
from typing import Annotated

from pydantic import BaseModel, Field, NonNegativeInt

from backend.records import Card, CashbackRate, Company, MilesRate, Rewards
from backend.rules.eligibility import Amount

MONTHS = 12


class Spending(BaseModel):
    """What someone would put on a card. The amounts in India are for a month."""

    supermarkets: Amount
    school_and_bills: Amount
    other_in_india: Amount
    abroad_each_time: Amount
    times_abroad_a_year: NonNegativeInt
    currency_abroad: Annotated[str, Field(pattern="^[A-Z]{3}$")]

    def in_a_month(self, rupees_to_one: float) -> "MonthlySpending":
        """Return an average month in rupees."""
        abroad = self.abroad_each_time * self.times_abroad_a_year * rupees_to_one
        return MonthlySpending(
            supermarkets=self.supermarkets,
            school_and_bills=self.school_and_bills,
            other_in_india=self.other_in_india,
            abroad=abroad / MONTHS,
        )


@dataclass(frozen=True)
class MonthlySpending:
    """An average month on a card, in rupees."""

    supermarkets: float
    school_and_bills: float
    other_in_india: float
    abroad: float

    @property
    def in_india(self) -> float:
        """Everything spent in rupees."""
        return self.supermarkets + self.school_and_bills + self.other_in_india

    @property
    def total(self) -> float:
        """Everything spent."""
        return self.in_india + self.abroad

    def on(self, kind: str) -> float:
        """Return what goes on a kind of spending, as the cards' records name it."""
        return {
            "All spending": self.total,
            "Supermarkets": self.supermarkets,
            "School fees and utility bills": self.school_and_bills,
            "Everything else": self.other_in_india + self.abroad,
            "Spending in rupees": self.in_india,
            "Spending in a foreign currency": self.abroad,
        }[kind]


class CardValue(BaseModel):
    """What a card earns and costs in a year, in rupees. The fees include GST."""

    card_id: str
    name: str
    miles: float
    earned: float
    annual_fee: float
    fee_waived: bool
    fee_abroad: float
    left: float


def per_rupee(rate: CashbackRate | MilesRate) -> float:
    """Return the cashback or the miles that one rupee earns."""
    if isinstance(rate, CashbackRate):
        return rate.percent / 100
    return rate.miles_per_rupee


def rewards_in_a_month(rewards: Rewards, spent: MonthlySpending) -> float:
    """Return a month's cashback in rupees, or its miles."""
    if not rewards.rates:
        return 0
    if spent.total < rewards.min_monthly_spend:
        earned = spent.total * min(per_rupee(rate) for rate in rewards.rates)
    else:
        earned = sum(spent.on(rate.on) * per_rupee(rate) for rate in rewards.rates)
    return earned if rewards.monthly_cap is None else min(earned, rewards.monthly_cap)


def value_of(card: Card, spent: MonthlySpending, company: Company) -> CardValue:
    """Work out a year with one card, for someone who pays every bill in full."""
    with_gst = 1 + company.gst_percent / 100
    rewards = rewards_in_a_month(card.rewards, spent) * MONTHS
    miles = rewards if card.rewards.type == "miles" else 0
    earned = miles / company.miles.miles * company.miles.worth if miles else rewards
    waived_at = card.annual_fee_waived_at_yearly_spend
    waived = waived_at is not None and spent.total * MONTHS >= waived_at
    annual_fee = 0 if waived else card.annual_fee * with_gst
    percent_abroad = card.foreign_currency_fee_percent
    fee_abroad = spent.abroad * MONTHS * percent_abroad / 100 * with_gst
    return CardValue(
        card_id=card.card_id,
        name=card.name,
        miles=miles,
        earned=earned,
        annual_fee=annual_fee,
        fee_waived=waived,
        fee_abroad=fee_abroad,
        left=earned - annual_fee - fee_abroad,
    )


def compare(
    cards: list[Card], spent: MonthlySpending, company: Company
) -> list[CardValue]:
    """Work out every card, with the one that leaves the most first."""
    values = [value_of(card, spent, company) for card in cards]
    return sorted(values, key=lambda value: value.left, reverse=True)


def side_by_side(
    values: list[CardValue], on_screen: str | None, ruled_out: set[str]
) -> list[CardValue]:
    """Return the card on the customer's screen and the best of the rest, in order.

    A card they can't have isn't offered as the other one.
    """
    shown = [value for value in values if value.card_id == on_screen]
    possible = [value for value in values if value.card_id not in ruled_out]
    others = [value for value in possible if value.card_id != on_screen]
    two = [*shown, *others][:2]
    return [value for value in values if value in two]
