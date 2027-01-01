"""What each card would earn and cost someone in a year."""

from dataclasses import dataclass
from typing import Annotated

from pydantic import BaseModel, Field, NonNegativeInt

from backend.records import Card, CashbackRate, Company, MilesRate, Rewards
from backend.rules.eligibility import Amount

MONTHS = 12


class Spending(BaseModel):
    """What someone would put on a card. The amounts in India are for a month.

    Nothing is given for spending they haven't mentioned, which isn't the same as 0.
    """

    supermarkets: Amount
    school_and_bills: Amount
    other_in_india: Amount | None
    abroad_each_time: Amount | None
    times_abroad_a_year: NonNegativeInt
    trips_abroad_a_year: NonNegativeInt | None = None
    every_month_confirmed: bool = False
    currency_abroad: Annotated[str, Field(pattern="^[A-Z]{3}$")]
    cashback_on_their_card: Annotated[float, Field(ge=0, le=100)] | None = None

    def in_a_month(self, rupees_to_one: float) -> "MonthlySpending":
        """Return an average month in rupees."""
        each_time = self.abroad_each_time or 0
        abroad = each_time * self.times_abroad_a_year * rupees_to_one
        return MonthlySpending(
            supermarkets=self.supermarkets,
            school_and_bills=self.school_and_bills,
            other_in_india=self.other_in_india or 0,
            abroad=abroad / MONTHS,
        )


def spending_refusal(spending: Spending) -> str | None:
    """Say what to ask before their spending can be worked out, if anything."""
    return not_mentioned(spending) or how_often_is_unclear(spending)


def not_mentioned(spending: Spending) -> str | None:
    """Say what to ask when they travel, and have given only part of their spending.

    Counting the rest as nothing makes a card look worth less than it is.
    """
    bills_in_india = spending.supermarkets or spending.school_and_bills
    if spending.other_in_india is None and not bills_in_india:
        return (
            "They haven't said what they'd spend in India. Ask how much they'd put on "
            "the card in India in a month. If they say it's nothing, use 0."
        )
    if spending.abroad_each_time is None and spending.trips_abroad_a_year:
        return (
            "They travel abroad, and haven't said what they'd spend there. Ask how "
            "much they'd put on the card on each trip. If they say it's nothing, use 0."
        )
    return None


def how_often_is_unclear(spending: Spending) -> str | None:
    """Say what to ask when a monthly amount doesn't fit how often they travel.

    Counting every month for someone who takes a few trips can put the wrong card ahead.
    """
    trips = spending.trips_abroad_a_year
    counts_every_month = spending.times_abroad_a_year == MONTHS
    if not spending.abroad_each_time or not counts_every_month:
        return None
    if spending.every_month_confirmed or trips is None or trips >= MONTHS:
        return None
    return (
        "I can't tell yet how much they spend abroad in a year. Ask whether that's for "
        f"an average month across the whole year, or for each of their {trips} trips."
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
    rewards = rewards_in_a_month(card.rewards, spent) * MONTHS
    miles = rewards if card.rewards.type == "miles" else 0
    earned = miles / company.miles.miles * company.miles.worth if miles else rewards
    waived_at = card.annual_fee_waived_at_yearly_spend
    waived = waived_at is not None and spent.total * MONTHS >= waived_at
    annual_fee = 0 if waived else company.with_gst(card.annual_fee)
    percent_abroad = card.foreign_currency_fee_percent
    fee_abroad = company.with_gst(spent.abroad * MONTHS * percent_abroad / 100)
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
    values: list[CardValue], on_screen: str | None, not_available: set[str]
) -> list[CardValue]:
    """Return the card on the customer's screen and the best of the rest, in order.

    The other one is a card they can have, if there's one left.
    """
    shown = [value for value in values if value.card_id == on_screen]
    others = [value for value in values if value.card_id != on_screen]
    others.sort(key=lambda value: value.card_id in not_available)
    two = [*shown, *others][:2]
    return [value for value in values if value in two]
