"""Keep Lakshmi from telling a customer that they'll get a card.

The backend can't stop words before they're spoken, so this is done here. "So you
qualify" becomes "So you're likely to qualify", both in the voice and in what's saved.
"""

import re

SURELY = r"(?: (?:already|also|certainly|clearly|definitely|easily|fully|now|still))*"
CLAIM = re.compile(
    rf"\b(?P<you>you)(?:"
    rf"(?:['’](?:ll|d)| will| would| should| do)?{SURELY} (?P<qualify>qualify)"
    rf"|(?:['’](?:re|ve been|ll be|d be)| are| have been| will be| would be){SURELY}"
    rf" (?:(?P<qualified>qualified|approved|pre-?approved)|(?P<eligible>eligible)"
    rf"|(?P<certain>certain to|guaranteed to|sure to|bound to)))\b"
    rf"|\b(?:do |does )?(?P<qualifies>qualify|qualifies) you\b",
    re.IGNORECASE,
)
# What comes before the words, in the same part of the sentence, when she isn't
# claiming anything: "I can't say you're approved", or "do you qualify".
NOT_A_CLAIM = re.compile(
    r"\b(?:\w+n['’]t|not|cannot|never|nobody|no one|only|if|whether|once|when|unless"
    r"|until|before|after)\b|\b(?:do|did|would|could|can|might|may|will) $",
    re.IGNORECASE,
)
PART_OF_A_SENTENCE = re.compile(r"[.,;:!?\n]|\b(?:and|but|so)\b", re.IGNORECASE)
QUALIFIES = r"(?:(?:do|does) )?qualif(?:y|ies) "
# The end of what has arrived so far, which may be the start of a claim.
UNFINISHED = re.compile(
    rf"\b(?:{QUALIFIES})?"
    rf"(?:y|yo|you(?:['’]\w*)?(?: (?:are|have|will|would|should|do|been|be))*{SURELY}"
    r"(?: [\w-]*)?(?: t?)?)$"
    rf"|\b(?:d|do|doe|does|(?:do|does) |{QUALIFIES}|(?:(?:do|does) )?q\w*)$",
    re.IGNORECASE,
)


def as_likely(claim: re.Match[str]) -> str:
    """Return a claim as something that's only likely."""
    if NOT_A_CLAIM.search(PART_OF_A_SENTENCE.split(claim.string[: claim.start()])[-1]):
        return claim[0]
    if qualifies := claim["qualifies"]:
        makes = "makes" if qualifies.casefold() == "qualifies" else "make"
        return f"{makes} you likely to qualify"
    likely = f"{claim['you']}'re likely to"
    if claim["certain"]:
        return likely
    return f"{likely} {'be eligible' if claim['eligible'] else 'qualify'}"


class CarefulWords:
    """One reply, put right as it arrives."""

    def __init__(self) -> None:
        self.said = ""
        self.passed_on = 0

    def take(self, text: str) -> str:
        """Add to the reply, and return what's ready to be said."""
        self.said += text
        unfinished = UNFINISHED.search(self.said, self.passed_on)
        return self.up_to(unfinished.start() if unfinished else len(self.said))

    def rest(self) -> str:
        """Return what was held back, now that the reply is over."""
        return self.up_to(len(self.said))

    def up_to(self, end: int) -> str:
        """Return the reply from where it was left, with any claims put right."""
        ready, start = "", self.passed_on
        for claim in CLAIM.finditer(self.said, start, end):
            ready += self.said[start : claim.start()] + as_likely(claim)
            start = claim.end()
        self.passed_on = end
        return ready + self.said[start:end]
