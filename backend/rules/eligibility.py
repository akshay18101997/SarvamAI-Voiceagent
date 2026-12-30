"""Who is likely to get which card."""

from typing import Annotated

from pydantic import BaseModel, Field, NonNegativeInt

from backend.records import Card, EligibilityRules, Employment

Amount = Annotated[float, Field(ge=0, allow_inf_nan=False)]


class Customer(BaseModel):
    """What a customer says about themselves when asked who can have a card."""

    age: NonNegativeInt
    lives_in_india: bool
    has_pan_and_aadhaar: bool
    employment: Employment
    months_in_work: NonNegativeInt
    monthly_income: Amount
    monthly_debt_payments: Amount


class CardCheck(BaseModel):
    """Whether a customer is likely to get a card, or which rule stops them and why."""

    card_id: str
    likely: bool
    failed_rule: str | None
    reason: str | None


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
