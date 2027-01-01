"""What's sent and saved on a call."""

import datetime as dt
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, StrictBool, StringConstraints

from backend.records import CARDS
from backend.rules.card_value import CardValue
from backend.rules.consent import Agreement
from backend.rules.contact_details import email_address, full_name, indian_mobile
from backend.rules.private_numbers import mask
from backend.rules.shown_details import same_details

Status = Literal["waiting", "in_progress", "ended"]
Outcome = Literal[
    "application",
    "callback",
    "not_interested",
    "not_eligible",
    "question_answered",
    "stopped",
    "broke_down",
    "no_outcome",
]


def known_card(card_id: str) -> str:
    """Return a card's id, or say which cards there are."""
    if card_id not in CARDS:
        raise ValueError(f"I don't know that card. Our cards are {', '.join(CARDS)}.")
    return card_id


FullName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1),
    AfterValidator(full_name),
]
CardId = Annotated[str, AfterValidator(known_card)]
Mobile = Annotated[str, AfterValidator(indian_mobile)]
Email = Annotated[str, AfterValidator(email_address)]
FreeText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1),
    AfterValidator(mask),
]
Quote = Annotated[str, AfterValidator(mask)]


def read_aloud(name: str, mobile: str, email: str | None = None) -> list[str]:
    """Return someone's details the way Lakshmi says them."""
    details = [name, mobile.removeprefix("+91 "), email]
    return [detail for detail in details if detail]


class Turn(BaseModel):
    """One thing said, and how long the customer waited to hear it.

    Its place is how many things were said before it.
    """

    place: int
    speaker: Literal["caller", "lakshmi"]
    text: FreeText
    wait_seconds: float | None


class CardChoice(BaseModel):
    """The card Lakshmi is talking about."""

    card_id: CardId


class ValueOfCards(BaseModel):
    """A year with some cards, the best first, and the exchange rate that was used.

    Their card is what one they already have pays back in a year, if they compared it.
    """

    spent: float
    spent_abroad: float
    currency_abroad: str
    rupees_to_one: float
    rate_from: dt.date | None
    their_card: float | None = None
    cards: list[CardValue]


class Comparison(ValueOfCards):
    """The two cards on a customer's screen, and the names of any they can't have."""

    not_available: list[str]


class Details(BaseModel):
    """The details Lakshmi has taken down. A callback doesn't need an email."""

    full_name: FullName
    mobile: Mobile
    email: Email | None

    def read_aloud(self) -> list[str]:
        """Return what Lakshmi has to say when she reads them back."""
        return read_aloud(self.full_name, self.mobile, self.email)

    def only_lacks_an_email(self, other: "Details") -> bool:
        """Return whether the other details are these ones with an email added."""
        return not self.email and same_details(
            self.model_dump(exclude={"email"}), other.model_dump(exclude={"email"})
        )


class ApplicationRequest(BaseModel):
    """What a customer gives to ask for a card."""

    card_id: CardId
    full_name: FullName
    mobile: Mobile
    email: Email
    consent: StrictBool
    consent_words: Quote

    def agreement(self) -> Agreement:
        """Return what the customer has to have heard and agreed to."""
        details = read_aloud(self.full_name, self.mobile, self.email)
        return Agreement(details, self.consent, self.consent_words)


class Application(BaseModel):
    """A customer's request for a card. The bank decides on it later."""

    reference: str
    card_id: str
    full_name: str
    mobile: str
    email: str
    consent_words: str
    consented_at: str


class CallbackRequest(BaseModel):
    """What a customer gives to be called back, at a date and time in India."""

    full_name: FullName
    mobile: Mobile
    date: dt.date
    weekday: str
    time: dt.time
    topic: FreeText
    consent: StrictBool
    consent_words: Quote

    def agreement(self) -> Agreement:
        """Return what the customer has to have heard and agreed to."""
        details = read_aloud(self.full_name, self.mobile)
        return Agreement(details, self.consent, self.consent_words)


class Callback(BaseModel):
    """A booked call from the cards team."""

    reference: str
    full_name: str
    mobile: str
    starts_at: str
    topic: str
    consent_words: str
    consented_at: str


class Ending(BaseModel):
    """How a call ended. The outcome is null when the caller hung up."""

    outcome: Outcome | None
