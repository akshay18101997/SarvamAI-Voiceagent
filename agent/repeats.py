"""Leave out what a customer would hear twice.

Claude can say a sentence again after using a tool. It can also say a goodbye of its
own just before the approved one.
"""

import re

from livekit.agents.llm import ChatContext

BETWEEN_SENTENCES = re.compile(r"(?<=[.!?])\s+")
GOODBYES = (
    "thank you for calling",
    "thanks for calling",
    "thank you for your time",
    "thanks for your time",
    "take care",
    "have a good day",
    "have a nice day",
    "goodbye",
)


def just_said(context: ChatContext) -> list[str]:
    """Return the sentences she has said since the customer last spoke."""
    said: list[str] = []
    for item in reversed(context.items):
        if item.type != "message":
            continue
        if item.role != "assistant":
            break
        said += BETWEEN_SENTENCES.split((item.text_content or "").strip())
    return [sentence for sentence in said if sentence.endswith((".", "!", "?"))]


class NothingTwice:
    """Pass on a reply as it arrives, without what was said or is about to be."""

    def __init__(self, said: list[str]) -> None:
        self.said = said
        self.held = ""
        self.goodbyes = ""
        self.new_sentence = True
        self.last = ""

    def take(self, text: str) -> str:
        """Return what can be said so far, holding back what may be heard twice."""
        self.held += text
        passed = ""
        while self.held:
            if self.last in (".", "!", "?") and self.held[0].isspace():
                self.new_sentence = True
            if self.new_sentence:
                if self.leave_out():
                    continue
                if self.may_be_heard_twice():
                    break
            passed += self.pass_on()
        return passed

    def leave_out(self) -> bool:
        """Drop a sentence already said, or put a goodbye aside, if one comes next."""
        start = self.held.lstrip()
        if repeat := next(filter(start.startswith, self.said), None):
            self.held = start.removeprefix(repeat)
            return True
        end = BETWEEN_SENTENCES.search(start)
        if end and start.lower().startswith(GOODBYES):
            self.goodbyes += f" {start[: end.start()]}"
            self.held = start[end.start() :]
            return True
        return False

    def may_be_heard_twice(self) -> bool:
        """Return whether what has arrived may be the start of either."""
        start = self.held.lstrip()
        return (
            any(sentence.startswith(start) for sentence in self.said)
            or start.lower().startswith(GOODBYES)
            or any(goodbye.startswith(start.lower()) for goodbye in GOODBYES)
        )

    def pass_on(self) -> str:
        """Return the rest of this sentence, or as much of it as has arrived."""
        self.new_sentence = False
        end = BETWEEN_SENTENCES.search(self.held, 1)
        size = end.start() if end else len(self.held)
        ready, self.held = self.held[:size], self.held[size:]
        self.last = ready[-1]
        return ready

    def rest(self, *, goodbye_next: bool) -> str:
        """Return what was held back, apart from a goodbye before the approved one."""
        rest, self.held = self.held, ""
        if goodbye_next and rest.lstrip().lower().startswith(GOODBYES):
            rest = ""
        kept = rest if goodbye_next else self.goodbyes + rest
        return "" if kept.isspace() else kept
