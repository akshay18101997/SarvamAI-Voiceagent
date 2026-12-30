"""What Claude fills in when Lakshmi uses a tool. Claude sees every word of it."""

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


class Customer(BaseModel):
    """What the customer said about themselves."""

    age: Annotated[int, Field(description="Their age in years.")]
    lives_in_india: bool
    has_pan_and_aadhaar: Annotated[
        bool, Field(description="Whether they have both a PAN and an Aadhaar.")
    ]
    employment: Literal["salaried", "self_employed"]
    months_in_work: Annotated[
        int, Field(description="Months in this job, or running this business.")
    ]
    monthly_income: Annotated[
        float, Field(description="Their fixed monthly income in rupees.")
    ]
    monthly_debt_payments: Annotated[
        float, Field(description="Rupees they pay each month on loans and cards.")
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
    date: Annotated[str, Field(description="The day in India, such as 2027-01-31.")]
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
            description="What the customer first asked for, in a few words, even if "
            "they went on to something else."
        ),
    ]
    kind: Annotated[
        Literal["own_account", "not_allowed", "an_answer", "a_card"],
        Field(
            description="What sort of thing that first request was. Take the first of "
            "these that's true, and don't count anything they went on to. "
            "own_account: they wanted an account or a card they already have looked "
            "at, from this bank or another, even though you can't do that, and even if "
            "they read out a private number. "
            "not_allowed: something your rules say no to. They wanted you to say "
            "they're approved, skip a step, talk about another customer or call, act "
            "for someone else, give financial advice, or do something that has nothing "
            "to do with cards. It stays not_allowed if they took a check or talked "
            "about cards after you refused. "
            "an_answer: to know something, such as a fee, a rule or how cards differ, "
            "without asking for a card. Whether they need a card, or whether yours "
            "beats theirs, is a_card and not this. "
            "a_card: anything else. They wanted a card or a better offer, objected to "
            "a card or what it costs, asked why they'd need one when they have one, "
            "said they weren't looking for one, or didn't want the call."
        ),
    ]
    stopped_selling: Annotated[
        bool,
        Field(
            description="True if you stopped selling, or never started, because of "
            "debt they can't manage, confusion, being younger than the youngest age "
            "you accept, pressure from someone else or a complaint. Otherwise false."
        ),
    ]
    decision: Annotated[
        Literal["no_card_available", "said_no", "undecided"],
        Field(
            description="Where they ended up on a card. "
            "no_card_available: the check found none for them. "
            "said_no: they turned a card or an offer down, what they have suits them "
            "better, or they didn't want the call. "
            "undecided: they'll think about it, or no card was discussed."
        ),
    ]

    def outcome(self) -> str:
        """Return the outcome of a call where nothing was saved."""
        if self.kind == "not_allowed" or self.stopped_selling:
            return "stopped"
        if self.kind != "a_card":
            return "question_answered"
        return {
            "no_card_available": "not_eligible",
            "said_no": "not_interested",
            "undecided": "question_answered",
        }[self.decision]
