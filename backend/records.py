"""Load the bank's records from data/, and stop at once if one is badly formed."""

from dataclasses import dataclass
from datetime import time
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, PlainSerializer, TypeAdapter

ROOT = Path(__file__).parent.parent
Employment = Literal["salaried", "self_employed"]
ClockTime = Annotated[time, PlainSerializer(lambda at: f"{at:%H:%M}", return_type=str)]


class Record(BaseModel):
    """A record that refuses fields it doesn't know, so a typo can't go unnoticed."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class CashbackRate(Record):
    """What one kind of spending earns in cashback."""

    on: str
    percent: float


class MilesRate(Record):
    """What one kind of spending earns in miles."""

    on: str
    miles_per_rupee: float


class Rewards(Record):
    """What a card earns."""

    type: Literal["cashback", "miles", "none"]
    rates: list[CashbackRate | MilesRate]
    min_monthly_spend: float
    monthly_cap: float | None


class BalanceTransfer(Record):
    """The terms for moving a balance from another bank."""

    interest_free_months: int
    fee_percent: float


class Card(Record):
    """A credit card."""

    card_id: str
    name: str
    in_short: str
    best_for: str
    not_for: str
    min_monthly_income: float
    annual_fee: float
    annual_fee_waived_at_yearly_spend: float | None
    monthly_interest_percent: float
    yearly_interest_percent: float
    yearly_interest_on_cash_percent: float
    interest_per_1000_a_month: float
    foreign_currency_fee_percent: float
    rewards: Rewards
    welcome_offer: str | None
    benefits: list[str]
    balance_transfer: BalanceTransfer | None
    free_additional_cards: int


class Faq(Record):
    """A question customers ask, and the answer."""

    faq_id: str
    topic: str
    cards: list[str]
    question: str
    answer: str


class Objection(Record):
    """A reason customers give for saying no, and how to answer it."""

    objection_id: str
    title: str
    sounds_like: list[str]
    approach: str
    never: str


class CallLimits(Record):
    """How long a call lasts, how many there can be, and how long they're kept."""

    max_minutes: int
    warn_after_minutes: int
    silence_seconds: int
    max_at_once: int
    max_per_visitor_per_hour: int
    max_per_day: int
    keep_days: int
    never_started_minutes: int
    crashed_minutes: int


class Holiday(Record):
    """A day the bank is closed, on the same date every year."""

    name: str
    month: int
    day: int


class Callbacks(Record):
    """When a person can call a customer back."""

    days: list[str]
    holidays: list[Holiday]
    opens: ClockTime
    closes: ClockTime
    slot_minutes: int
    min_notice_minutes: int
    max_days_ahead: int


class Applications(Record):
    """How long the bank takes, in working days."""

    decision_working_days: int
    delivery_working_days: int
    closure_working_days: int


class SharedFees(Record):
    """The fees every card has."""

    late_payment: float
    late_payment_after_days: int
    cash_withdrawal_percent: float
    cash_withdrawal_minimum: float
    replacement_card: float
    extra_additional_card_a_year: float


class Repayment(Record):
    """How customers pay a card back."""

    interest_free_days: int
    interest_on_cash_starts: str
    minimum_payment_percent: float
    minimum_payment_floor: float


class Miles(Record):
    """What miles are worth."""

    miles: int
    worth: float
    expire_after_years: int


class Company(Record):
    """The bank's settings."""

    name: str
    country: str
    currency: str
    timezone: str
    agent_name: str
    email: str
    gst_percent: float
    calls: CallLimits
    callbacks: Callbacks
    applications: Applications
    shared_fees: SharedFees
    repayment: Repayment
    miles: Miles

    def with_gst(self, amount: float) -> float:
        """Return an amount with GST added."""
        return amount * (1 + self.gst_percent / 100)


class EligibilityRules(Record):
    """Who can have a card. Each card has its own minimum income."""

    version: str
    min_age: int
    max_age: int
    must_live_in_india: bool
    must_have_pan_and_aadhaar: bool
    min_months_in_work: dict[Employment, int]
    max_debt_percent_of_income: float
    min_monthly_income: str
    reasons: dict[str, str]


class Scripts(Record):
    """Wording that is read out word for word."""

    version: str
    approved_by: str
    opening: str
    key_facts: dict[str, str]
    application_consent: str
    callback_consent: str
    private_details_warning: str
    time_nearly_up: str
    time_up_nothing_saved: str
    working_it_out: str
    still_there: str
    reply_lost: str
    goodbye: str


@dataclass(frozen=True)
class Bank:
    """Everything the backend knows about the bank."""

    instructions: str
    cards: list[Card]
    faqs: list[Faq]
    objections: list[Objection]
    company: Company
    eligibility: EligibilityRules
    scripts: Scripts


def load(data: Path = ROOT / "data") -> Bank:
    """Read and check every record."""

    def read[T](kind: type[T], name: str) -> T:
        return TypeAdapter(kind).validate_json((data / name).read_bytes())

    return Bank(
        instructions=(ROOT / "backend" / "instructions.md").read_text(encoding="utf-8"),
        cards=read(list[Card], "cards.json"),
        faqs=read(list[Faq], "faq.json"),
        objections=read(list[Objection], "objections.json"),
        company=read(Company, "company.json"),
        eligibility=read(EligibilityRules, "eligibility.json"),
        scripts=read(Scripts, "scripts.json"),
    )


BANK = load()
CARDS = {card.card_id: card for card in BANK.cards}
