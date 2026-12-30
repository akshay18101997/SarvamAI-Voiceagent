"""What has to come before an application for a card."""

from dataclasses import dataclass

from backend.records import Bank, Card
from backend.rules.consent import Agreement, Said, consent_refusal
from backend.rules.eligibility import CardCheck


@dataclass(frozen=True)
class CallSoFar:
    """What has happened on a call that an application depends on."""

    application: str | None  # The reference of one that's already saved.
    checks: list[CardCheck]  # From the last eligibility check.
    key_facts_heard: set[str]  # The ids of the cards.
    said: Said


def either(names: list[str]) -> str:
    """Return names as someone would say them, such as Everyday, Family or Steady."""
    *others, last = names
    return f"{', '.join(others)} or {last}" if others else last


def not_likely(card: Card, checks: dict[str, CardCheck], bank: Bank) -> str:
    """Return why someone isn't likely to get a card, and what they could do instead."""
    likely = [
        each.name.split()[-1] for each in bank.cards if checks[each.card_id].likely
    ]
    instead = (
        f"You could look at {either(likely)} instead."
        if likely
        else "I can book a callback from our cards team instead."
    )
    return (
        f"You aren't likely to get the {card.name} card. "
        f"{checks[card.card_id].reason} {instead}"
    )


def application_refusal(
    card: Card, agreement: Agreement, so_far: CallSoFar, bank: Bank
) -> str | None:
    """Return what's missing before an application can start, for Lakshmi to say."""
    if so_far.application:
        return (
            f"You already have an application from this call, {so_far.application}. "
            "If you'd like another card too, I can book a callback."
        )
    if not so_far.checks:
        return (
            "I haven't checked which cards you're likely to get yet. "
            "Can I ask about your age, your work and your income first?"
        )
    checks = {check.card_id: check for check in so_far.checks}
    if not checks[card.card_id].likely:
        return not_likely(card, checks, bank)
    if card.card_id not in so_far.key_facts_heard:
        return (
            f"You haven't heard all the key facts for the {card.name} card yet. "
            "I need to read them right through before we start."
        )
    return consent_refusal(agreement, so_far.said, bank.scripts.application_consent)
