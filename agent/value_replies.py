"""What Claude hears back once a year with each card has been worked out."""

from datetime import datetime
from typing import Any

from agent.amounts import in_words
from agent.tool_inputs import Spending

HOW_IT_ADDS_UP = (
    "give what it earns along with each of its fees and what it leaves. Welcome offers "
    "aren't counted. The figures are right, so never work one out again or take one "
    "back, and don't mention a tool."
)


def what_it_earns(card: dict[str, Any], value: dict[str, Any]) -> str:
    """Say what a card earns in a year, and how when it's in miles."""
    earned = f"earns {in_words(value['earned'])}"
    if not value["miles"]:
        return earned
    rates = " and ".join(
        f"{rate['miles_per_rupee']:g} a rupee on {rate['on'].lower()}"
        for rate in card["rewards"]["rates"]
    )
    return f"{earned} ({in_words(value['miles'])} miles, at {rates})"


def its_annual_fee(card: dict[str, Any], value: dict[str, Any]) -> str:
    """Say what the annual fee comes to, and what waives it."""
    waived_at = card["annual_fee_waived_at_yearly_spend"]
    if not value["annual_fee"]:
        return "annual fee waived at this spending" if waived_at else "no annual fee"
    fee = f"less annual fee {in_words(value['annual_fee'])}"
    if not waived_at:
        return fee
    return f"{fee} (waived from {in_words(waived_at)} of spending a year)"


def what_is_left(left: float) -> str:
    """Say what a card leaves in a year, or what it costs on top of what it earns."""
    if left >= 0:
        return f"leaves {in_words(left)}"
    return f"costs them {in_words(-left)} more than it earns"


def which_is_ahead(two: list[dict[str, Any]]) -> str:
    """Say which of two cards comes out ahead, so that she never works it out."""
    best, other = two
    first, second = what_is_left(best["left"]), what_is_left(other["left"])
    if best["left"] < 0:
        return (
            f"Neither card covers what it costs. {best['name']} comes closest, and "
            f"{first}. {other['name']} {second}."
        )
    loses = "loses money: it " if other["left"] < 0 else ""
    return (
        f"{best['name']} comes out ahead, and {first}. {other['name']} {loses}{second}."
    )


def against_their_card(best: dict[str, Any], theirs: float | None) -> list[str]:
    """Say whether a card the customer already has does better than ours."""
    if theirs is None:
        return []
    ahead = best["left"] - theirs
    verdict = (
        f"{in_words(ahead)} less than {best['name']} leaves"
        if ahead > 0
        else f"{in_words(-ahead)} more than the best of ours leaves, so tell them "
        "plainly that the card they have suits them better, and don't push another"
    )
    return [
        f"The card they have now pays back {in_words(theirs)} a year, before any fee "
        f"it has. That's {verdict}. It's what they asked, so say it first."
    ]


def year_with(card: dict[str, Any], value: dict[str, Any]) -> str:
    """Say what a year with one card leaves, and how that adds up."""
    parts = [what_it_earns(card, value), its_annual_fee(card, value)]
    if value["fee_abroad"]:
        percent = card["foreign_currency_fee_percent"]
        fee = in_words(value["fee_abroad"])
        parts.append(f"less foreign currency fee {fee} ({percent:g} percent)")
    return f"{card['name']} {what_is_left(value['left'])}: {', '.join(parts)}."


def how_to_give(value: dict[str, Any]) -> str:
    """Give the result for the cards on the screen, and how little to say about it."""
    names, not_available = value["on_screen"], value["not_available"]
    two = [card for card in value["cards"] if card["name"] in names]
    rate = "give the exchange rate, " if value["rate_from"] else ""
    miles = any(card["miles"] for card in two)
    travel = ", with the miles used for travel booked with us" if miles else ""
    either = " or ".join(not_available)
    refusal = f"They can't have {either} at the moment, so say so. " if either else ""
    return (
        f"{' and '.join(names)} are now side by side on the customer's screen, with "
        f"what they earn and each fee. {which_is_ahead(two)} In about 40 words, {rate}"
        "say what each of those leaves or costs in a year and which does better, "
        "exactly as it is here, and that it's an estimate if they pay in "
        f"full{travel}. {refusal}Then tell them that both are "
        "on their screen, and ask whether they'd like to go through the fees. Don't "
        "give a fee or an interest rate yet, or describe a card. If they say yes, give "
        "the annual fee with its interest rate, and the fee abroad if they travel. "
        f"If they ask how a card adds up, or can't see it, {HOW_IT_ADDS_UP}"
    )


def value_worked_out(
    value: dict[str, Any], spending: Spending, cards: dict[str, dict[str, Any]]
) -> str:
    """Give each card's year a line of its own, with what it was worked out from."""
    abroad = f", {in_words(value['spent_abroad'])} of it abroad"
    lines = [
        f"In rupees, for a year of spending {in_words(value['spent'])}"
        f"{abroad if value['spent_abroad'] else ''}. The fees include GST. "
        "The best comes first."
    ]
    if value["rate_from"]:
        day = datetime.fromisoformat(value["rate_from"])
        lines.append(
            f"That's at {value['rupees_to_one']:.4g} rupees to one "
            f"{spending.currency_abroad}, the rate on {day:%d %B}."
        )
    lines += [year_with(cards[each["card_id"]], each) for each in value["cards"]]
    lines += against_their_card(value["cards"][0], value["their_card"])
    return "\n".join([*lines, how_to_give(value)])
