"""Who is likely to get which card."""

from typing import Annotated

from pydantic import BaseModel, Field, NonNegativeInt

from backend.records import Card, EligibilityRules, Employment

Amount = Annotated[float, Field(ge=0, allow_inf_nan=False)]


class Customer(BaseModel):
    """What a customer has said about themselves so far. None is still to be asked."""

    age: NonNegativeInt | None
    lives_in_india: bool | None
    has_pan_and_aadhaar: bool | None
    employment: Employment | None
    months_in_work: NonNegativeInt | None
    monthly_income: Amount | None
    monthly_debt_payments: Amount | None

    def not_answered(self) -> list[str]:
        """Return the questions that have no answer yet."""
        return [name for name, answer in self if answer is None]


class CardCheck(BaseModel):
    """Whether a customer is likely to get a card, or which rule stops them and why."""

    card_id: str
    likely: bool
    failed_rule: str | None
    reason: str | None


def is_too_young(customer: Customer, rules: EligibilityRules) -> bool:
    """Return whether they're younger than the youngest age, so nobody may sell."""
    return customer.age is not None and customer.age < rules.min_age


def is_too_new(customer: Customer, rules: EligibilityRules) -> bool:
    """Return whether they haven't been in work for long enough.

    Too short a time for any kind of work is enough, before they've said which it is.
    """
    if customer.months_in_work is None:
        return False
    needed = rules.min_months_in_work
    kind = customer.employment
    return customer.months_in_work < (needed[kind] if kind else min(needed.values()))


def owes_too_much(customer: Customer, rules: EligibilityRules) -> bool:
    """Return whether loans and cards take too much of their income."""
    if customer.monthly_income is None or customer.monthly_debt_payments is None:
        return False
    most_debt = customer.monthly_income * rules.max_debt_percent_of_income / 100
    return customer.monthly_debt_payments > most_debt


def check_card(card: Card, customer: Customer, rules: EligibilityRules) -> CardCheck:
    """Check one card. When several rules fail, the first one here is the reason.

    A question with no answer yet doesn't fail a rule.
    """
    age, income = customer.age, customer.monthly_income
    kind_of_work = f"_{customer.employment}" if customer.employment else ""
    fails = {
        "age": age is not None and not rules.min_age <= age <= rules.max_age,
        "residence": customer.lives_in_india is False and rules.must_live_in_india,
        "documents": customer.has_pan_and_aadhaar is False
        and rules.must_have_pan_and_aadhaar,
        f"time_in_work{kind_of_work}": is_too_new(customer, rules),
        "debt": owes_too_much(customer, rules),
        "income": income is not None and income < card.min_monthly_income,
    }
    failed = next((rule for rule, fail in fails.items() if fail), None)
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


def still_to_ask(customer: Customer, checks: list[CardCheck]) -> list[str]:
    """Return the questions left to ask. There are none once no card is possible."""
    return customer.not_answered() if any(check.likely for check in checks) else []
