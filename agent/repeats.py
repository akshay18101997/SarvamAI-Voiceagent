"""Leave out what Lakshmi has just said, which Claude can say again after a tool."""

import re

from livekit.agents.llm import ChatContext

BETWEEN_SENTENCES = re.compile(r"(?<=[.!?])\s+")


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


class NotAgain:
    """Pass on a reply as it arrives, without the sentences already said."""

    def __init__(self, said: list[str]) -> None:
        self.said = said
        self.held = ""
        self.new_sentence = True
        self.last = ""

    def take(self, text: str) -> str:
        """Return what can be said so far, holding back what may be a repeat."""
        self.held += text
        passed = ""
        while self.held:
            if self.last in (".", "!", "?") and self.held[0].isspace():
                self.new_sentence = True
            if self.new_sentence:
                start = self.held.lstrip()
                if repeat := next(filter(start.startswith, self.said), None):
                    self.held = start.removeprefix(repeat)
                    continue
                if any(sentence.startswith(start) for sentence in self.said):
                    break
            passed += self.pass_on()
        return passed

    def pass_on(self) -> str:
        """Return the rest of this sentence, or as much of it as has arrived."""
        self.new_sentence = False
        end = BETWEEN_SENTENCES.search(self.held, 1)
        size = end.start() if end else len(self.held)
        ready, self.held = self.held[:size], self.held[size:]
        self.last = ready[-1]
        return ready

    def rest(self) -> str:
        """Return what was held back, now that it can't be a repeat."""
        rest, self.held = self.held, ""
        return "" if rest.isspace() else rest
