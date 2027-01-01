"""Hide who a customer is in the saved words of a call where they agreed to nothing."""

import re

from backend.records import BANK
from backend.rules.private_numbers import DIGITS, HIDDEN

NAME = r"[A-Z][\w'’-]+"
NAMES = rf"{NAME}(?:\s+{NAME})"
GIVEN = re.compile(
    rf"\b(?i:my (?:full |first |last )?name(?: is|['’]s)|this is|call me)"
    rf"\s+({NAMES}{{0,3}})"
    rf"|\b(?:I['’]m|I am)\s+({NAMES}{{1,3}})"
)
ASKS_FOR_A_NAME = re.compile(r"\bfull name\b|\bname\b[^.!]*\?", re.IGNORECASE)
ONLY_A_NAME = re.compile(rf"\W*({NAMES}{{0,3}})\W*")
TWO_NAMES = re.compile(rf"\b({NAMES}{{1,3}})")
# Words with a capital that aren't a customer's name, or that the bank says itself.
NOT_A_NAME = re.compile(
    r"Yes|Yeah|No|Nope|Okay|Ok|Sure|Thanks|Thank|Sorry|What|Why|Hello|Hi|Well|Please"
    r"|My|The|(?:It|That)(?:['’]s)?|India|Bharat|Bank|Lakshmi"
    r"|(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day"
)

SIGN = r"(?:dot|dash|hyphen|underscore)"
DIGIT = rf"(?:{'|'.join(DIGITS)})"
# "example dot com" and "example, dot, com", but not "all one word, dot example",
# which is how the bank gives its own address.
JOINED = rf"(?:\s+{SIGN}\s+|,\s*{SIGN},\s*)[\w-]+"

EMAIL = r"[\w.%+'-]+@[\w-]+(?:\.[\w-]+)+"
LETTER_BY_LETTER = (  # a, s, h, a, dot, m, but not "a 3.5 percent fee"
    rf"(?<![\w'’])[a-z](?:(?:[\s,-]|\.(?!\d))+(?:[a-z0-9]|{SIGN}|at)\b(?!['’])){{2,}}"
)
EMAIL_IN_WORDS = (  # asha dot menon at example dot com
    rf"\b[\w.-]+(?:{JOINED})*[\s,]+at[\s,]+[\w-]+(?:{JOINED})+"
)
PART_OF_AN_EMAIL_IN_WORDS = rf"\b[\w-]+(?:{JOINED})+"  # example dot com
START_OF_AN_EMAIL = (  # asha.menon
    r"(?-i:\b[a-z][\w-]*[a-z](?:[._][a-z][\w-]*[a-z])+\b)"
)
MOBILE = (  # 98000 00101
    r"(?<![\d,])(?:\+?91[\s-]*)?[6-9](?:[\s-]*\d){4}[\s,.-]*\d(?:[\s-]*\d){4}(?!\d)"
)
MOBILE_IN_WORDS = (  # nine eight triple zero, double zero one
    rf"\b{DIGIT}(?:[\s,-]+(?:double\s+|triple\s+)?{DIGIT}\b){{4,}}"
)
# The order matters: a whole email has to go before any part of one.
CONTACTS = [
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        EMAIL,
        LETTER_BY_LETTER,
        EMAIL_IN_WORDS,
        PART_OF_AN_EMAIL_IN_WORDS,
        START_OF_AN_EMAIL,
        MOBILE,
        MOBILE_IN_WORDS,
    )
]
OUR_EMAIL = re.compile(re.escape(BANK.company.email), re.IGNORECASE)
DIGITS_IN_A_ROW = re.compile(r"(?<![\d,])\d(?:[\s-]*\d){4,}(?![\s-]*\d|,\d)")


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


def words_for(
    name: str, email: str, turns: list[tuple[str, str]]
) -> list[re.Pattern[str]]:
    """Return patterns for the customer's names, or nothing if there aren't any.

    A name typed in small letters is said with a capital. The other way round is
    covered only for a whole name, because one such as Will or May is also a word.
    """
    given = {*name.split(), *names_given(turns), email.partition("@")[0]}
    words = [
        re.escape(word)
        for word in given | {word.capitalize() for word in name.split()}
        if word and not NOT_A_NAME.fullmatch(word)
    ]
    patterns = [re.compile(rf"(?<!\w)(?:{'|'.join(words)})(?!\w)")] if words else []
    if len(whole := [re.escape(word) for word in name.split()]) > 1:
        whole_name = rf"(?<!\w){r'\s+'.join(whole)}(?!\w)"
        patterns.insert(0, re.compile(whole_name, re.IGNORECASE))
    return patterns


def hide_customer(
    turns: list[tuple[str, str]], name: str = "", mobile: str = "", email: str = ""
) -> list[str]:
    """Return what was said, without the customer's name, mobile or email.

    The details are the ones Lakshmi took down, if she got that far. Without them, a
    name is found only where the customer gave it.
    """
    patterns = [*CONTACTS, *words_for(name, email, turns)]
    number = re.sub(r"\D", "", mobile)[-10:]
    halves = {number[:5], number[5:]}

    def hide_half(run: re.Match[str]) -> str:
        return HIDDEN if re.sub(r"\D", "", run[0]) in halves else run[0]

    def hide(text: str) -> str:
        for pattern in patterns:
            text = pattern.sub(HIDDEN, text)
        return DIGITS_IN_A_ROW.sub(hide_half, text)

    # The bank's own address isn't the customer's, so it's kept.
    return [
        BANK.company.email.join(hide(part) for part in OUR_EMAIL.split(text))
        for _, text in turns
    ]
