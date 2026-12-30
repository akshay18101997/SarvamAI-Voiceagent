"""The bank's rules, as plain functions that need no call, database or model."""

import os
import re
from datetime import date, datetime, time, timedelta
from itertools import pairwise
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field, NonNegativeInt

from backend.records import Card, Company, EligibilityRules, Employment

HIDDEN = "[hidden]"
GAP = r"[\s-]*"
# Without the plus, 91 and a mobile could be an Aadhaar, so that stays hidden.
PLUS = r"(?:\+|\b[Pp]lus\s?)"
MOBILE = rf"(?:{PLUS}91{GAP})?[6-9]\d(?:{GAP}\d){{8}}"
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

# A number that a turn starts or ends with, hidden or not. 1,50,000 isn't one.
RUN = rf"(?:{re.escape(HIDDEN)}|\d{{4}}(?:[\s,.-]+\d{{4}})+|{PLUS}?\d(?:{GAP}\d)*)"
FIRST_RUN = re.compile(rf"(?P<run>{RUN})(?!{GAP}\d|[,.]\d)")
LAST_RUN = re.compile(rf"(?<![\d,.+-])(?P<run>{RUN})[\s.,;!?-]*$")
SHORTEST_PRIVATE = 12
LONGEST_PRIVATE = 19

EMAIL = re.compile(
    r"[a-z0-9_%+'-]+(?:\.[a-z0-9_%+'-]+)*@(?:[a-z0-9-]+\.)+[a-z]{2,}",
    re.IGNORECASE | re.ASCII,
)

DIGITS = {
    **{"zero": "0", "oh": "0", "one": "1", "two": "2", "three": "3", "four": "4"},
    **{"five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9"},
}
DIGIT_WORDS = re.compile(
    rf"\b(?:(?P<times>double|triple)\s+)?(?P<digit>{'|'.join(DIGITS)})\b", re.IGNORECASE
)
IN_WORDS = str.maketrans({"@": "at", ".": "dot", "_": "underscore", "+": "plus"})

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
        problem = "We can't call then."
    elif (start - first) % slot:
        problem = (
            f"Our calls start every {hours.slot_minutes} minutes, "
            f"such as {spoken(first.time())} or {spoken((first + slot).time())}."
        )
    elif start - now < timedelta(minutes=hours.min_notice_minutes):
        problem = (
            f"We need at least {hours.min_notice_minutes} minutes' notice, "
            "so please pick a later time."
        )
    elif (day - now.astimezone(zone).date()).days > hours.max_days_ahead:
        problem = (
            f"We can only book calls up to {hours.max_days_ahead} days ahead, "
            "so please pick an earlier day."
        )
    else:
        return None
    return (
        f"{problem} We call {hours.days[0]} to {hours.days[-1]}, "
        f"from {spoken(hours.opens)} to {spoken(hours.closes)} {company.country} time. "
        f"The last call starts at {spoken(last.time())}."
    )


def indian_mobile(text: str) -> str:
    """Return a mobile written as +91 98000 00101, or say what to ask for."""
    if not re.fullmatch(MOBILE, text.strip(), re.ASCII):
        raise ValueError(
            "That isn't an Indian mobile number. "
            "Please give me ten digits, starting with 6, 7, 8 or 9."
        )
    digits = re.sub(r"\D", "", text)[-10:]
    return f"+91 {digits[:5]} {digits[5:]}"


def email_address(text: str) -> str:
    """Return a well-formed email, or say what to ask for."""
    email = text.strip()
    if not EMAIL.fullmatch(email):
        raise ValueError(
            "That doesn't look like an email address. Please spell it out for me."
        )
    if mask(email) != email:
        raise ValueError(
            "That email looks like it has a private number in it. "
            "Please give me a different one."
        )
    return email


def mask(text: str) -> str:
    """Hide private numbers and codes in something said, and keep mobile numbers."""
    text = CODES.sub(
        lambda found: f"{found['before'] or ''}{HIDDEN}{found['after'] or ''}", text
    )
    return NUMBERS.sub(lambda found: found["mobiles"] or HIDDEN, text)


def count_digits(text: str) -> int:
    """Return how many digits there are in some text."""
    return len(re.findall(r"\d", text))


def leading_mobile(runs: list[str]) -> int:
    """Return how many of the first runs make up a whole mobile number."""
    joined = ""
    for size, run in enumerate(runs, 1):
        joined += re.sub(r"[\s-]", "", run)
        if re.fullmatch(MOBILE, joined):
            return size
        if len(joined) > len("plus919800000101"):
            break
    return 0


def split_number(turns: list[tuple[str, str]]) -> dict[int, str]:
    """Return the parts of a private number that runs into the last turn, by position.

    When the other speaker said something in between, only parts in fours count, as in
    an Aadhaar or a card number. Otherwise "34" and "150000", given as answers, would
    look like parts of one number.
    """
    speaker, text = turns[-1]
    first = FIRST_RUN.match(text)
    if not first:
        return {}
    parts = [(len(turns) - 1, first["run"])]
    theirs = [index for index, (who, _) in enumerate(turns) if who == speaker]
    for later, earlier in pairwise(reversed(theirs)):
        last = LAST_RUN.search(turns[earlier][1])
        starts_here = parts[0][1].startswith(("+", "plus", "Plus"))
        if not last or starts_here or leading_mobile([run for _, run in parts]):
            break
        sizes = [count_digits(last["run"]), count_digits(parts[0][1])]
        if later - earlier > 1 and any(size % 4 for size in sizes):
            break
        parts.insert(0, (earlier, last["run"]))
        if last.start() or last["run"] == HIDDEN:
            break
    parts = parts[leading_mobile([run for _, run in parts]) :]
    runs = [run for _, run in parts]
    digits = sum(map(count_digits, runs))
    rest_of_hidden = HIDDEN in runs and digits <= LONGEST_PRIVATE - SHORTEST_PRIVATE
    return dict(parts) if digits >= SHORTEST_PRIVATE or rest_of_hidden else {}


def mask_split(turns: list[tuple[str, str]]) -> list[str]:
    """Hide a private number that one speaker split across turns, oldest turn first."""
    said = [text for _, text in turns]
    for index, run in split_number(turns).items():
        before, _, after = (
            said[index].partition(run)
            if index == len(turns) - 1
            else said[index].rpartition(run)
        )
        said[index] = f"{before}{HIDDEN}{after}"
    return said


def in_figures(found: re.Match[str]) -> str:
    """Return a digit that was said as a word, as often as it was meant."""
    times = {"double": 2, "triple": 3}.get((found["times"] or "").casefold(), 1)
    return DIGITS[found["digit"].casefold()] * times


def were_read_back(details: list[str], turns: list[str]) -> bool:
    """Return whether Lakshmi said each detail, whatever the spacing.

    An email counts in its usual form or in words, such as "asha at example dot com",
    and so does a number, such as "nine eight triple zero".
    """
    said, *wanted = (
        re.sub(r"[\s,-]", "", DIGIT_WORDS.sub(in_figures, text))
        .casefold()
        .translate(IN_WORDS)
        for text in [" ".join(turns), *details]
    )
    return all(detail in said for detail in wanted)


def were_said(words: str, turns: list[str]) -> bool:
    """Return whether these words are in what someone said, whatever the punctuation."""
    wanted, said = (
        f" {' '.join(re.findall(r'\w+', text.casefold()))} "
        for text in [words, " ".join(turns)]
    )
    return bool(wanted.strip()) and wanted in said
