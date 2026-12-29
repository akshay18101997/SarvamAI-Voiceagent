"""The bank's rules, as plain functions that need no call, database or model."""

import os
import re
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from pydantic import BaseModel

from backend.records import Card, Company, EligibilityRules, Employment

HIDDEN = "[hidden]"
GAP = r"[\s-]*"
MOBILE = rf"(?:\+91{GAP})?[6-9]\d(?:{GAP}\d){{8}}"
CODE_NAME = r"(?:PIN|CVV|OTP|password|passcode|code)"
CODE = rf"\d(?:{GAP}\d){{2,7}}(?!{GAP}\d)"

NUMBERS = re.compile(
    rf"""
    (?<!\d)(?P<mobiles>{MOBILE}(?:[\s-]+{MOBILE})*)(?!{GAP}\d)
    | \+?\d(?:{GAP}\d){{11,}}                          # an Aadhaar or a card number
    | (?<!\d)\d{{4}}(?:[,.]\s?\d{{4}}){{2,}}(?!\d)      # in fours: 2345, 6789, 0123
    | (?i:\b[a-z]{{5}}\d{{4}}[a-z]\b)                  # a PAN
    | \b(?:[A-Z][\s-]?){{5}}(?:\d[\s-]?){{4}}[A-Z]\b   # a PAN: A B C D E 1234 F
    """,
    re.VERBOSE,
)
CODES = re.compile(
    rf"(?P<before>\b{CODE_NAME}\b[^\d.?!]{{0,20}}){CODE}"
    rf"|(?<!\d){CODE}(?P<after>\s(?:is|was)\s(?:my|the|your)\s{CODE_NAME}\b)",
    re.IGNORECASE,
)


class Customer(BaseModel):
    """What a customer says about themselves when asked who can have a card."""

    age: int
    lives_in_india: bool
    has_pan_and_aadhaar: bool
    employment: Employment
    months_in_work: int
    monthly_income: float
    monthly_debt_payments: float


class CardCheck(BaseModel):
    """Whether a customer is likely to get a card, or which rule stops them and why."""

    card_id: str
    likely: bool
    failed_rule: str | None
    reason: str | None


def now(company: Company) -> datetime:
    """Return the time at the bank, or the time in INDIA_BHARAT_NOW when it's set."""
    zone = ZoneInfo(company.timezone)
    if fixed := os.getenv("INDIA_BHARAT_NOW"):
        return datetime.fromisoformat(fixed).astimezone(zone)
    return datetime.now(zone)


def check_card(card: Card, customer: Customer, rules: EligibilityRules) -> CardCheck:
    """Check one card. When several rules fail, the first one here is the reason."""
    months = rules.min_months_in_work[customer.employment]
    most_debt = customer.monthly_income * rules.max_debt_percent_of_income / 100
    passes = {
        "age": rules.min_age <= customer.age <= rules.max_age,
        "residence": customer.lives_in_india or not rules.must_live_in_india,
        "documents": customer.has_pan_and_aadhaar
        or not rules.must_have_pan_and_aadhaar,
        f"time_in_work_{customer.employment}": customer.months_in_work >= months,
        "debt": customer.monthly_debt_payments <= most_debt,
        "income": customer.monthly_income >= card.min_monthly_income,
    }
    failed = next((rule for rule, passed in passes.items() if not passed), None)
    return CardCheck(
        card_id=card.card_id,
        likely=failed is None,
        failed_rule=failed,
        reason=rules.reasons[failed] if failed else None,
    )


def check_eligibility(
    customer: Customer, cards: list[Card], rules: EligibilityRules
) -> list[CardCheck]:
    """Return whether each card is likely. The bank makes the real decision later."""
    return [check_card(card, customer, rules) for card in cards]


def spoken(at: time) -> str:
    """Return a time as people say it, such as 10 AM or 6:30 PM."""
    return f"{at:%I:%M %p}".lstrip("0").replace(":00", "")


def callback_refusal(
    day: date, at: time, now: datetime, company: Company
) -> str | None:
    """Return why a callback can't start then, for Lakshmi to say, or None if it can."""
    hours = company.callbacks
    zone = ZoneInfo(company.timezone)
    slot = timedelta(minutes=hours.slot_minutes)
    start = datetime.combine(day, at, zone)
    first = datetime.combine(day, hours.opens, zone)
    last = datetime.combine(day, hours.closes, zone) - slot

    if f"{day:%A}" not in hours.days or not first <= start <= last:
        return (
            f"We call {hours.days[0]} to {hours.days[-1]}, from {spoken(hours.opens)} "
            f"to {spoken(hours.closes)} {company.country} time. "
            f"The last call starts at {spoken(last.time())}."
        )
    if (start - first) % slot:
        return (
            f"Our calls start every {hours.slot_minutes} minutes, "
            f"such as {spoken(first.time())} or {spoken((first + slot).time())}."
        )
    if start - now < timedelta(minutes=hours.min_notice_minutes):
        return (
            f"We need at least {hours.min_notice_minutes} minutes' notice, "
            "so please pick a later time."
        )
    if (day - now.astimezone(zone).date()).days > hours.max_days_ahead:
        return (
            f"We can only book calls up to {hours.max_days_ahead} days ahead, "
            "so please pick an earlier day."
        )
    return None


def mask(text: str) -> str:
    """Hide private numbers and codes in something said, and keep mobile numbers."""
    text = CODES.sub(
        lambda found: f"{found['before'] or ''}{HIDDEN}{found['after'] or ''}", text
    )
    return NUMBERS.sub(lambda found: found["mobiles"] or HIDDEN, text)
