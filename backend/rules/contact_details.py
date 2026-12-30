"""Which names, mobile numbers and email addresses the bank accepts."""

import re

from backend.rules.private_numbers import MOBILE, mask

EMAIL = re.compile(
    r"[a-z0-9_%+'-]+(?:\.[a-z0-9_%+'-]+)*@(?:[a-z0-9-]+\.)+[a-z]{2,}",
    re.IGNORECASE | re.ASCII,
)

LONGEST_NAME = 100
LONGEST_EMAIL = 254


def full_name(text: str) -> str:
    """Return a name without extra spaces, or say what to ask for."""
    if len(text) > LONGEST_NAME or re.search(r"\d", text):
        raise ValueError(
            "That doesn't look like a name. Please tell me your full name again."
        )
    return " ".join(text.split())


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
    if len(email) > LONGEST_EMAIL or not EMAIL.fullmatch(email):
        raise ValueError(
            "That doesn't look like an email address. Please spell it out for me."
        )
    if mask(email) != email:
        raise ValueError(
            "That email looks like it has a private number in it. "
            "Please give me a different one."
        )
    return email
