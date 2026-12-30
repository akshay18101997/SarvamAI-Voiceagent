"""Hide who a customer is in the saved words of a call where they agreed to nothing."""

import re

from backend.rules import HIDDEN

NAME = r"[A-Z][\w'’-]+"
NAMES = rf"{NAME}(?:\s+{NAME})"
GIVEN = re.compile(
    rf"\b(?i:my (?:full |first |last )?name(?: is|['’]s)|this is)\s+({NAMES}{{0,3}})"
    rf"|\b(?:I['’]m|I am)\s+({NAMES}{{1,3}})"
)
ASKS_FOR_A_NAME = re.compile(r"\bfull name\b|\bname\b[^.!]*\?", re.IGNORECASE)
ONLY_A_NAME = re.compile(rf"\W*({NAMES}{{0,3}})\W*")
TWO_NAMES = re.compile(rf"\b({NAMES}{{1,3}})")
# Words with a capital that aren't a customer's name, or that the bank says itself.
NOT_A_NAME = re.compile(
    r"Yes|Yeah|No|Nope|Okay|Ok|Sure|Thanks|Thank|Sorry|What|Why|Hello|Hi|Well|Please"
    r"|My|The|(?:It|That)(?:['’]s)?|India|Bharat|Bank|Lakshmi"
)

SIGN = r"(?:dot|dash|hyphen|underscore)"
DIGIT = r"(?:zero|oh|one|two|three|four|five|six|seven|eight|nine)"
# "example dot com" and "example, dot, com", but not "all one word, dot example",
# which is how the bank gives its own address.
JOINED = rf"(?:\s+{SIGN}\s+|,\s*{SIGN},\s*)[\w-]+"
CONTACTS = [
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"[\w.%+'-]+@[\w-]+(?:\.[\w-]+)+",
        # Letter by letter: a, s, h, a, dot, m.
        rf"(?<![\w'’])[a-z](?:[\s,.-]+(?:[a-z0-9]|{SIGN}|at)\b(?!['’])){{2,}}",
        # An email in words: asha dot menon at example dot com.
        rf"\b[\w.-]+(?:{JOINED})*[\s,]+at[\s,]+[\w-]+(?:{JOINED})+",
        rf"\b[\w-]+(?:{JOINED})+",
        # Its first part: asha.menon.
        r"(?-i:\b[a-z][\w-]*[a-z](?:[._][a-z][\w-]*[a-z])+\b)",
        # A mobile, in figures or in words.
        r"(?<![\d,])(?:\+?91[\s-]*)?[6-9](?:[\s-]*\d){4}[\s,.-]*\d(?:[\s-]*\d){4}(?!\d)",
        rf"\b{DIGIT}(?:[\s,-]+(?:double\s+|triple\s+)?{DIGIT}\b){{4,}}",
    )
]
DIGITS = re.compile(r"(?<![\d,])\d(?:[\s-]*\d){4,}(?![\s-]*\d|,\d)")


def names_given(turns: list[tuple[str, str]]) -> set[str]:
    """Return the names a customer gave, when asked or after "my name is"."""
    names: set[str] = set()
    asked = False
    for speaker, text in turns:
        if speaker == "lakshmi":
            asked = asked or bool(ASKS_FOR_A_NAME.search(text))
            continue
        found = [one or other for one, other in GIVEN.findall(text)]
        if asked:
            only = ONLY_A_NAME.fullmatch(text)
            found += [only[1]] if only else TWO_NAMES.findall(text)
        names.update(" ".join(found).split())
        asked = False
    return names


def hide_customer(
    turns: list[tuple[str, str]], name: str = "", mobile: str = "", email: str = ""
) -> list[str]:
    """Return what was said, without the customer's name, mobile or email.

    The details are the ones Lakshmi took down, if she got that far. Without them, a
    name is found only where the customer gave it.
    """
    words = [
        word
        for word in {*name.split(), *names_given(turns), email.partition("@")[0]}
        if word and not NOT_A_NAME.fullmatch(word)
    ]
    exact = map(re.escape, words)
    known = re.compile(rf"(?<!\w)(?:{'|'.join(exact)})(?!\w)") if words else None
    number = re.sub(r"\D", "", mobile)[-10:]
    halves = {number[:5], number[5:]}

    def hide_half(run: re.Match[str]) -> str:
        return HIDDEN if re.sub(r"\D", "", run[0]) in halves else run[0]

    said = []
    for _, text in turns:
        kept = text
        for pattern in [*CONTACTS, *([known] if known else [])]:
            kept = pattern.sub(HIDDEN, kept)
        said.append(DIGITS.sub(hide_half, kept))
    return said
