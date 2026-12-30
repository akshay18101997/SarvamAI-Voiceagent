"""Spell out numbers and addresses for the voice, because Claude can miscount them."""

import re
from collections.abc import AsyncIterable, AsyncIterator

DIGITS = [
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
]
SPELLED_OUT = re.compile(
    r"(?<!\d)(?P<country>\+91[ -]?)?"
    r"(?P<mobile>[6-9](?:[ -]?\d){9}|[6-9]\d{4}, \d{5})(?!\d)"
    r"|\b(?P<reference>[A-Z]{2,3}-\d+)\b"
    r"|(?P<name>[\w.+-]+)@(?P<domain>[\w-]+(?:\.[\w-]+)+)"
)
# The end of what has arrived so far, which may be half a number or half an address.
UNFINISHED = re.compile(r"(?:\+?\d[\d ,-]*)?\S*$")


def spell(text: str) -> str:
    """Return each letter and digit as the voice should say it."""
    names = {".": "dot", "-": "dash", "_": "underscore", "+": "plus"}
    return " ".join(
        DIGITS[int(each)] if each.isdecimal() else names.get(each, each.upper())
        for each in text
    )


def as_spoken(found: re.Match[str]) -> str:
    """Return a mobile number, a reference or an email address in words."""
    if mobile := found["mobile"]:
        digits = re.sub(r"\D", "", mobile)
        country = "plus nine one, " if found["country"] else ""
        return f"{country}{spell(digits[:5])}, {spell(digits[5:])}"
    if reference := found["reference"]:
        return spell(reference.replace("-", ""))
    return f"{spell(found['name'])}, at {found['domain'].replace('.', ' dot ')}"


async def spell_out(text: AsyncIterable[str]) -> AsyncIterator[str]:
    """Spell out the numbers and addresses in what Lakshmi is about to say."""
    held = ""
    async for chunk in text:
        held += chunk
        unfinished = UNFINISHED.search(held)
        ready = unfinished.start() if unfinished else len(held)
        yield SPELLED_OUT.sub(as_spoken, held[:ready])
        held = held[ready:]
    yield SPELLED_OUT.sub(as_spoken, held)
