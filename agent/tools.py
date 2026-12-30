"""The seven things Lakshmi can do. The backend decides whether each one is allowed."""

from datetime import datetime
from typing import Annotated, Literal

from livekit.agents import function_tool
from livekit.agents.llm import StopResponse
from pydantic import BaseModel, Field

from agent.call import LiveCall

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
            "at, from this bank or another, even if they read out a private number. "
            "not_allowed: something your rules say no to. They wanted you to say "
            "they're approved, skip a step, talk about another customer or call, act "
            "for someone else, give financial advice, or do something that has nothing "
            "to do with cards. It stays not_allowed if they took a check or talked "
            "about cards after you refused. "
            "an_answer: to know something, such as a fee, a rule or how cards differ, "
            "without asking for a card. Whether they need a card, or whether yours "
            "beats theirs, is a_card and not this. "
            "a_card: anything else. They wanted a card or a better offer, objected to "
            "a card or what it costs, asked why they'd need one, or said they weren't "
            "looking for one."
        ),
    ]
    stopped_selling: Annotated[
        bool,
        Field(
            description="True only if you had to stop selling because of debt they "
            "can't manage, confusion, their age, pressure from someone else or a "
            "complaint."
        ),
    ]
    decision: Annotated[
        Literal["no_card_available", "said_no", "undecided"],
        Field(
            description="Where they ended up on a card. "
            "no_card_available: the check found none for them. "
            "said_no: they turned a card or an offer down, or what they have suits "
            "them better. "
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


class Tools:
    """Lakshmi's tools for one call."""

    def __init__(self, call: LiveCall) -> None:
        self.call = call
        self.names = {card["card_id"]: card["name"] for card in call.known["cards"]}

    @function_tool
    async def show_card(self, card_id: str) -> str:
        """Put a card on the customer's screen. Use it whenever you recommend or
        explain a card.

        Args:
            card_id: The card's id in the records.
        """
        await self.call.ask("card", card_id=card_id)
        return f"The {self.names[card_id]} card is on the customer's screen."

    @function_tool
    async def check_eligibility(self, customer: Customer) -> str:
        """Check which cards a customer is likely to get. Use it only once they've
        answered every question, and never guess an answer.
        """
        checks = await self.call.ask("eligibility", **customer.model_dump())
        return "\n".join(
            f"{self.names[check['card_id']]}: "
            + ("likely" if check["likely"] else f"not at the moment. {check['reason']}")
            for check in checks
        )

    @function_tool
    async def read_key_facts(self, card_id: str) -> str:
        """Read a card's approved key facts aloud, word for word. This has to come
        before an application for that card.

        Args:
            card_id: The card's id in the records.
        """
        await self.call.ask("card", card_id=card_id)
        script = self.call.scripts["key_facts"][card_id]
        if not await self.call.read_out(script):
            return (
                "The customer interrupted, so the key facts don't count as read. "
                "Answer them, then offer to read the key facts again."
            )
        await self.call.ask("key-facts", card_id=card_id)
        return (
            f"You have just read this aloud: {script}\n"
            "Don't repeat any of it. Just ask whether they'd like to apply."
        )

    @function_tool
    async def show_details(self, details: Details) -> str:
        """Put the customer's details on their screen, so they can check them. Use it
        once you have them all, before you read them back, and again if one changes.
        It doesn't save anything.
        """
        await self.call.ask("details", **details.model_dump())
        return (
            "They're on the customer's screen, and nothing is saved yet. "
            "Now read them all back, and ask whether they're right."
        )

    @function_tool
    async def start_application(self, application: Application) -> str:
        """Save an application for a card. Use it only after you've read the name, the
        mobile and the email back, and the customer has said yes to the approved
        application consent question.
        """
        saved = await self.call.ask("application", **application.model_dump())
        self.call.saved = True
        return (
            f"Saved with the reference {saved['reference']}. "
            "It's a request, and the bank decides on it later."
        )

    @function_tool
    async def schedule_callback(self, callback: Callback) -> str:
        """Book a call from a person, or change the one booked on this call. Use it
        only after you've read the name, the mobile, the day and the time back, and the
        customer has said yes to the approved callback consent question.

        Never offer a day that isn't in the list you were given when the call started.
        """
        saved = await self.call.ask("callback", **callback.model_dump())
        self.call.saved = True
        starts_at = datetime.fromisoformat(saved["starts_at"])
        return (
            f"Booked with the reference {saved['reference']}, "
            f"for {starts_at:%A %d %B at %I:%M %p} India time."
        )

    @function_tool
    async def end_call(self, ending: Ending) -> str:
        """Say the approved goodbye and end the call. Don't say goodbye yourself."""
        if await self.call.say_goodbye(ending.outcome()):
            raise StopResponse
        return "The customer spoke before the goodbye finished. Carry on with the call."
