"""What only Lakshmi can do, with the agent key."""

import sqlite3

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from backend import clock, exchange_rates
from backend.calls import saved
from backend.calls.comparison import comparison_on, save_value
from backend.calls.ending import finish, open_calls
from backend.calls.models import (
    Application,
    ApplicationRequest,
    Callback,
    CallbackRequest,
    CardChoice,
    Details,
    Ending,
    Turn,
    ValueOfCards,
)
from backend.calls.on_screen import (
    not_as_shown,
    nothing_shown,
    said_about_them,
    write_down,
)
from backend.keys import agent_only
from backend.records import BANK, CARDS, Card, Company, Faq, Objection, Scripts
from backend.rules.applications import CallSoFar, application_refusal
from backend.rules.callback_times import callback_refusal
from backend.rules.card_value import Spending, compare
from backend.rules.consent import consent_refusal
from backend.rules.eligibility import CardCheck, Customer, still_to_ask
from backend.rules.eligibility import check_eligibility as check_every_card

router = APIRouter(prefix="/api", dependencies=[Depends(agent_only)])


class Knowledge(BaseModel):
    """Everything Lakshmi knows about the bank, and the time there."""

    instructions: str
    cards: list[Card]
    faqs: list[Faq]
    objections: list[Objection]
    settings: Company
    scripts: Scripts
    now: str


class WorkedOut(ValueOfCards):
    """A year with every card, and the names of the two on the caller's screen."""

    on_screen: list[str]


def call_so_far(db: sqlite3.Connection, call_id: str) -> CallSoFar:
    """Return what has happened on a call that an application depends on."""
    application = saved.application_on(db, call_id)
    return CallSoFar(
        application=application.reference if application else None,
        checks=saved.latest_check(db, call_id),
        key_facts_heard={
            heard["card_id"] for heard in saved.key_facts_heard(db, call_id)
        },
        said=said_about_them(db, call_id),
    )


@router.get("/knowledge", operation_id="get_knowledge")
def get_knowledge() -> Knowledge:
    """Return everything Lakshmi knows about the bank."""
    return Knowledge(
        instructions=BANK.instructions,
        cards=BANK.cards,
        faqs=BANK.faqs,
        objections=BANK.objections,
        settings=BANK.company,
        scripts=BANK.scripts,
        now=clock.stamp(clock.now(BANK.company)),
    )


@router.post("/calls/{call_id}/start", operation_id="start_call", status_code=204)
def start_call(call_id: str) -> None:
    """Mark the call in progress."""
    with open_calls() as (db, now):
        saved.refuse_if_ended(saved.find(db, call_id))
        db.execute(
            "UPDATE calls SET status = 'in_progress', started_at = ? "
            "WHERE call_id = ? AND status = 'waiting'",
            [clock.stamp(now), call_id],
        )


@router.post("/calls/{call_id}/turns", operation_id="add_turn", status_code=204)
def add_turn(call_id: str, turn: Turn) -> None:
    """Save one thing said, with any private numbers hidden."""
    with open_calls() as (db, now):
        saved.check_in_progress(db, call_id)
        saved.save_turn(db, call_id, turn, now)


@router.post("/calls/{call_id}/card", operation_id="show_card", status_code=204)
def show_card(call_id: str, choice: CardChoice) -> None:
    """Put a card on the caller's screen."""
    with open_calls() as (db, _):
        saved.check_in_progress(db, call_id)
        db.execute(
            "UPDATE calls SET card_id = ? WHERE call_id = ?", [choice.card_id, call_id]
        )


@router.post("/calls/{call_id}/details", operation_id="show_details", status_code=204)
def show_details(call_id: str, details: Details) -> None:
    """Put the customer's details on their screen to check, without saving them."""
    with open_calls() as (db, _):
        saved.check_in_progress(db, call_id)
        if refusal := write_down(db, call_id, details):
            raise HTTPException(409, refusal)


@router.post("/calls/{call_id}/value", operation_id="work_out_value")
def work_out_value(call_id: str, spending: Spending) -> WorkedOut:
    """Work out a year with each card, and put two of them on the caller's screen."""
    with open_calls() as (db, now):
        saved.check_in_progress(db, call_id)
        rate = exchange_rates.find(spending.currency_abroad)
        if rate is None:
            raise HTTPException(
                409,
                "I don't have an exchange rate for that currency at the moment. "
                "Ask for the amount in rupees.",
            )
        month = spending.in_a_month(rate.rupees)
        value = ValueOfCards(
            spent=month.total * 12,
            spent_abroad=month.abroad * 12,
            currency_abroad=spending.currency_abroad,
            rupees_to_one=rate.rupees,
            rate_from=rate.as_of,
            cards=compare(BANK.cards, month, BANK.company),
        )
        save_value(db, call_id, value, now)
        shown = comparison_on(db, call_id)
    names = [card.name for card in shown.cards] if shown else []
    return WorkedOut(**value.model_dump(), on_screen=names)


@router.post("/calls/{call_id}/eligibility", operation_id="check_eligibility")
def check_eligibility(call_id: str, customer: Customer) -> list[CardCheck]:
    """Say which cards the customer is likely to get, and why not the others.

    One answer can rule out every card. Nothing is likely until all of them are in.
    """
    checks = check_every_card(customer, BANK.cards, BANK.eligibility)
    with open_calls() as (db, now):
        saved.check_in_progress(db, call_id)
        if questions := still_to_ask(customer, checks):
            wanted = ", ".join(questions).replace("_", " ")
            raise HTTPException(422, f"I still need these answers: {wanted}.")
        saved.save_check(db, call_id, customer, checks, now)
    return checks


@router.post(
    "/calls/{call_id}/key-facts", operation_id="record_key_facts", status_code=204
)
def record_key_facts(call_id: str, choice: CardChoice) -> None:
    """Record that a card's key facts were read right through."""
    with open_calls() as (db, now):
        saved.check_in_progress(db, call_id)
        db.execute(
            "INSERT OR REPLACE INTO key_facts_read (call_id, card_id, read_at) "
            "VALUES (?, ?, ?)",
            [call_id, choice.card_id, clock.stamp(now)],
        )


@router.post("/calls/{call_id}/application", operation_id="start_application")
def start_application(call_id: str, asked: ApplicationRequest) -> Application:
    """Save a customer's request for a card, which the bank decides on later."""
    with open_calls() as (db, now):
        saved.check_in_progress(db, call_id)
        so_far = call_so_far(db, call_id)
        shown = {"full_name": asked.full_name, "mobile": asked.mobile}
        refusal = (
            not_as_shown(call_id, **shown, email=asked.email)
            or application_refusal(
                CARDS[asked.card_id], asked.agreement(), so_far, BANK
            )
            or nothing_shown(call_id)
        )
        if refusal:
            raise HTTPException(409, refusal)
        return saved.save_application(db, call_id, asked, now)


@router.post("/calls/{call_id}/callback", operation_id="schedule_callback")
def schedule_callback(call_id: str, asked: CallbackRequest) -> Callback:
    """Book a call from the cards team, or change the one booked on this call."""
    with open_calls() as (db, now):
        saved.check_in_progress(db, call_id)
        refusal = (
            callback_refusal(asked.date, asked.time, now, BANK.company)
            or not_as_shown(call_id, full_name=asked.full_name, mobile=asked.mobile)
            or consent_refusal(
                asked.agreement(),
                said_about_them(db, call_id),
                BANK.scripts.callback_consent,
            )
            or nothing_shown(call_id)
        )
        if refusal:
            raise HTTPException(409, refusal)
        return saved.save_callback(db, call_id, asked, now)


@router.post("/calls/{call_id}/end", operation_id="end_call", status_code=204)
def end_call(call_id: str, ending: Ending) -> None:
    """End the call, or do nothing if it has already ended."""
    with open_calls() as (db, now):
        if saved.find(db, call_id)["status"] != "ended":
            finish(db, call_id, ending.outcome, now)
