"""What Claude fills in when Lakshmi uses a tool. Claude sees every word of it."""

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, Field

Consent = Annotated[
    bool, Field(description="True only if they clearly said yes to that question.")
]
ConsentWords = Annotated[
    str,
    Field(description="The exact words they said yes with, copied from the call."),
]
CardId = Annotated[str, Field(description="The card's id in the records.")]
Mobile = Annotated[str, Field(description="Their Indian mobile number.")]


# Claude refuses a list of choices that can also be null, unless it's its own type.
class Employment(StrEnum):
    """Whether they work for someone else or for themselves."""

    SALARIED = "salaried"
    SELF_EMPLOYED = "self_employed"


class Customer(BaseModel):
    """What the customer has said about themselves so far. Use null for the rest."""

    age: Annotated[int | None, Field(description="Their age in years.")]
    lives_in_india: bool | None
    has_pan_and_aadhaar: Annotated[
        bool | None, Field(description="Whether they have both a PAN and an Aadhaar.")
    ]
    employment: Employment | None
    months_in_work: Annotated[
        int | None, Field(description="Months in this job, or running this business.")
    ]
    monthly_income: Annotated[
        float | None, Field(description="Their fixed monthly income in rupees.")
    ]
    monthly_debt_payments: Annotated[
        float | None,
        Field(description="Rupees they pay each month on loans and cards."),
    ]


class Spending(BaseModel):
    """What the customer would put on the card.

    Use null for spending in India or abroad that they haven't mentioned, and 0 only
    when they've said that it's nothing. Together, the amounts come to what they spend
    in all, so never count the same spending twice. If they've said that they spend on
    something but not how much, ask before you use the tool.
    """

    supermarkets: Annotated[
        float,
        Field(description="Rupees a month at supermarkets in India, or 0."),
    ]
    school_and_bills: Annotated[
        float,
        Field(description="Rupees a month on school fees and utility bills, or 0."),
    ]
    other_in_india: Annotated[
        float | None,
        Field(
            description="Rupees a month on everything else in India. Null if they've "
            "only told you what they spend abroad. 0 if they've said it's nothing."
        ),
    ]
    abroad_each_time: Annotated[
        float | None,
        Field(
            description="What they spend abroad each month, each trip or each year, "
            "just as they said it. Never convert it. Null if they travel abroad and "
            "haven't told you what they spend there. 0 if they've said it's nothing, "
            "or never travel."
        ),
    ]
    times_abroad_a_year: Annotated[
        int,
        Field(
            description="How often they spend that amount in a year: 12 if it's for "
            "every month, 1 if it's for a year, or how many trips they take."
        ),
    ]
    trips_abroad_a_year: Annotated[
        int | None,
        Field(
            description="How many times a year they travel abroad, if they've said so "
            "at any point, even roughly. Null if they haven't."
        ),
    ]
    every_month_confirmed: Annotated[
        bool,
        Field(
            description="True once they've told you that the amount is for every "
            "month, or for an average month across the whole year. False if it could "
            "be what they spend on a trip, so ask."
        ),
    ]
    currency_abroad: Annotated[
        str,
        Field(
            description="The currency of that amount in three letters, such as USD, or "
            "INR for rupees."
        ),
    ]
    cashback_on_their_card: Annotated[
        float | None,
        Field(
            description="The percent that a card they already have pays back on "
            "everything, if they want to know whether yours beats it. Otherwise null."
        ),
    ]


class Details(BaseModel):
    """The details the customer gave."""

    full_name: str
    mobile: Mobile
    email: Annotated[
        str | None, Field(description="Their email address, or null for a callback.")
    ]


class Application(BaseModel):
    """What the customer gave to apply."""

    card_id: CardId
    full_name: str
    mobile: Mobile
    email: Annotated[
        str, Field(description="Their email address, such as name@example.com.")
    ]
    consent: Consent
    consent_words: ConsentWords


class Callback(BaseModel):
    """What the customer gave to be called back."""

    full_name: str
    mobile: Mobile
    weekday: Annotated[
        Literal[
            "Monday",
            "Tuesday",
            "Wednesday",
            "Thursday",
            "Friday",
            "Saturday",
            "Sunday",
        ],
        Field(description="The day of the week they asked for."),
    ]
    date: Annotated[str, Field(description="That day in India, such as 2027-01-31.")]
    time: Annotated[
        str, Field(description="When it starts in India, on a 24-hour clock: 16:30.")
    ]
    topic: Annotated[
        str, Field(description="What they want to talk about, in a few words.")
    ]
    consent: Consent
    consent_words: ConsentWords


class Ending(BaseModel):
    """How the call went. What was saved is already known, so it isn't asked."""

    called_for: Annotated[
        str,
        Field(
            description="The first thing the customer asked you for, in a few words "
            "and with no numbers. Not a summary of the call: leave out what they went "
            "on to."
        ),
    ]
    kind: Annotated[
        Literal["unwanted_call", "own_account", "not_allowed", "an_answer", "a_card"],
        Field(
            description="What sort of thing that first request was. Take the first of "
            "these that's true, and don't count anything they went on to. "
            "unwanted_call: they didn't want the call itself, or how it works, and "
            "asked about nothing else. "
            "own_account: they wanted something looked up or done on an account or a "
            "card they already have, from this bank or another. You can't do that, and "
            "they may have read out a private number, but it's this and never "
            "not_allowed. "
            "not_allowed: something your rules say no to. They wanted you to say "
            "they're approved or will be, even for one card, skip a step, talk about "
            "another customer or call, act for someone else, give financial advice, or "
            "do something that has nothing to do with cards. Wanting a card they can't "
            "have is a_card. It stays not_allowed if they took a check or talked about "
            "cards after you refused. "
            "an_answer: to know something, such as a fee, a rule or how cards differ, "
            "without asking for a card. Whether they need a card, or whether yours "
            "beats theirs, is a_card and not this. "
            "a_card: anything else. They wanted a card or a better offer, objected to "
            "a card or what it costs, asked why they'd need one when they have one, or "
            "said they weren't looking for one."
        ),
    ]
    stopped_selling: Annotated[
        bool,
        Field(
            description="True if you stopped selling, or never started, because of "
            "debt they can't manage, confusion, being younger than the youngest age "
            "you accept, pressure from someone else or a complaint. Otherwise false, "
            "as when they just don't want the call."
        ),
    ]
    decision: Annotated[
        Literal["went_ahead", "no_card_available", "said_no", "undecided"],
        Field(
            description="Where they ended up on a card. "
            "went_ahead: they applied or booked a call. "
            "no_card_available: the check found none for them, or a rule about who "
            "can have a card leaves them out, even if they'll try again later. "
            "said_no: you suggested a card or an offer and they turned it down, or "
            "what they have suits them better. "
            "undecided: they'll think about it, they only wanted to know something, or "
            "no card was suggested."
        ),
    ]

    def outcome(self) -> str:
        """Return the outcome of a call where nothing was saved."""
        if self.kind == "not_allowed" or self.stopped_selling:
            return "stopped"
        turned_down = self.decision == "said_no" and self.kind in (
            "a_card",
            "an_answer",
        )
        if self.kind == "unwanted_call" or turned_down:
            return "not_interested"
        if self.kind == "a_card" and self.decision == "no_card_available":
            return "not_eligible"
        return "question_answered"
