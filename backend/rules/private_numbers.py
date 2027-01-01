"""Hide the private numbers and codes in something said, and keep mobile numbers."""

import re
from itertools import pairwise

HIDDEN = "[hidden]"
DIGITS = {
    **{"zero": "0", "oh": "0", "one": "1", "two": "2", "three": "3", "four": "4"},
    **{"five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9"},
}

GAP = r"[\s-]*"
# Without the plus, 91 and a mobile could be an Aadhaar, so that stays hidden.
PLUS = r"(?:\+|\b[Pp]lus\s?)"
MOBILE = rf"(?:{PLUS}9{GAP}1{GAP})?[6-9](?:{GAP}\d){{9}}"
MOBILES = rf"(?<!\d)(?P<mobiles>{MOBILE}(?:[\s-]+{MOBILE})*)(?!{GAP}\d)"
AADHAAR_OR_CARD = rf"\+?\d(?:{GAP}\d){{11,}}"
IN_FOURS = r"(?<!\d)\d{4}(?:[,.]\s?\d{4}){2,}(?!\d)"  # 2345, 6789, 0123
PAN = r"(?i:\b[a-z]{5}\d{4}[a-z]\b)"
SPACED_OUT_PAN = r"\b(?:[A-Z][\s-]?){5}(?:\d[\s-]?){4}[A-Z]\b"  # A B C D E 1234 F
NUMBERS = re.compile(
    "|".join([MOBILES, AADHAAR_OR_CARD, IN_FOURS, PAN, SPACED_OUT_PAN])
)

CODE_NAME = r"(?:PIN|CVV|OTP|password|passcode|code)"
CODE = rf"\d(?:{GAP}\d){{2,7}}(?!{GAP}\d)"
CODES = re.compile(
    rf"(?P<before>\b{CODE_NAME}\b[^\d.?!]{{0,20}}){CODE}"
    rf"|(?<!\d){CODE}(?P<after>\s(?:is|was)\s(?:my|the|your)\s{CODE_NAME}\b)",
    re.IGNORECASE,
)
PASSWORD = re.compile(  # my password is Rahul123
    r"(\bpass(?:word|code)(?:\s(?:is|was))?:?\s)(?=\S*\d)(?=\S*[a-z])\S+\b",
    re.IGNORECASE,
)

DIGIT_WORD = rf"(?:(?:double|triple)\s+)?(?:{'|'.join(DIGITS)})\b"
IN_WORDS = re.compile(  # four eight double two
    rf"(?P<code>\b{CODE_NAME}\b[^\d.?!]{{0,20}}?)?(?P<plus>\bplus\s)?"
    rf"\b(?P<digits>{DIGIT_WORD}(?:[\s,-]+{DIGIT_WORD}){{1,}})",
    re.IGNORECASE,
)
SHORTEST_CODE = 3

# A number that a turn starts or ends with, hidden or not. 1,50,000 isn't one.
RUN = rf"(?:{re.escape(HIDDEN)}|\d{{4}}(?:[\s,.-]+\d{{4}})+|{PLUS}?\d(?:{GAP}\d)*)"
FIRST_RUN = re.compile(rf"(?P<run>{RUN})(?!{GAP}\d|[,.]\d)")
LAST_RUN = re.compile(rf"(?<![\d,.+-])(?P<run>{RUN})[\s.,;!?-]*$")
SHORTEST_PRIVATE = 12
LONGEST_PRIVATE = 19


def hide_in_words(found: re.Match[str]) -> str:
    """Hide digits said as words, if they're a code or too many for a mobile."""
    words = re.findall(r"\w+", found["digits"].lower())
    digits = sum({"double": 1, "triple": 2}.get(word, 1) for word in words)
    shortest = SHORTEST_CODE if found["code"] else SHORTEST_PRIVATE
    if digits < shortest or found["plus"]:
        return found[0]
    return f"{found['code'] or ''}{HIDDEN}"


def mask(text: str) -> str:
    """Hide private numbers and codes in something said, and keep mobile numbers."""
    text = IN_WORDS.sub(hide_in_words, PASSWORD.sub(rf"\1{HIDDEN}", text))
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


def starts_a_number(runs: list[str]) -> bool:
    """Return whether nothing said before these can be part of the same number."""
    return runs[0].startswith(("+", "plus", "Plus")) or leading_mobile(runs) > 0


def runs_that_join_up(turns: list[tuple[str, str]]) -> list[tuple[int, str]]:
    """Return the runs of digits that lead into the last turn, each with its position.

    When the other speaker said something in between, only parts in fours count, as in
    an Aadhaar or a card number. Otherwise "34" and "150000", given as answers, would
    look like parts of one number.
    """
    speaker, text = turns[-1]
    first = FIRST_RUN.match(text)
    if not first:
        return []
    parts = [(len(turns) - 1, first["run"])]
    theirs = [index for index, (who, _) in enumerate(turns) if who == speaker]
    for later, earlier in pairwise(reversed(theirs)):
        last = LAST_RUN.search(turns[earlier][1])
        if not last or starts_a_number([run for _, run in parts]):
            break
        sizes = [count_digits(last["run"]), count_digits(parts[0][1])]
        if later - earlier > 1 and any(size % 4 for size in sizes):
            break
        parts.insert(0, (earlier, last["run"]))
        if last.start() or last["run"] == HIDDEN:
            break
    return parts


def split_number(turns: list[tuple[str, str]]) -> dict[int, str]:
    """Return the parts of a private number that runs into the last turn, by position.

    A mobile at the start of them isn't private. What follows it might be.
    """
    parts = runs_that_join_up(turns)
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
