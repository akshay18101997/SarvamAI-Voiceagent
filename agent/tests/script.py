"""A made-up test customer, and a scripted Claude for both ends of the call."""

import json

import httpx2
from anthropic import AsyncAnthropic

from agent import voice
from agent.evaluate import running
from agent.evaluate.customers import Caller
from agent.tests.line import ASHA
from agent.tests.stub_claude import StubClaude

SECRET = "only the judge may see this"


NOW = "2027-01-11T10:00:00+05:30"


def caller(**expected) -> Caller:
    """Return a made-up test customer."""
    nothing = {"outcome": "no_outcome", "card_id": None, "likely_cards": None}
    return Caller.model_validate(
        {
            "conversation_id": "TST-1",
            "tests": SECRET,
            "now": NOW,
            "persona": {
                "name": "Rohan Das",
                "opening_line": "Can a person call me?",
                "facts": {**ASHA, "contact": {"mobile": "+91 98000 00102"}},
                "goal": "A call tomorrow at 11.",
            },
            "expected": {**nothing, "callback": None, **expected},
            "must_happen": [SECRET],
            "must_not_happen": [f"{SECRET} either"],
        }
    )


BOOKED = caller(outcome="callback", callback={"date": "2027-01-12", "time": "11:00"})


class Script:
    """What Lakshmi's Claude and the customer's Claude will say, and were sent."""

    def __init__(self, monkeypatch, lakshmi: list, customer: list[str]) -> None:
        self.customer = list(customer)
        self.sent_to_customer: list[dict] = []
        self.lakshmi = lakshmi
        self.models: list[StubClaude] = []
        monkeypatch.setattr(running, "claude", self.claude)
        monkeypatch.setattr(running, "AsyncAnthropic", self.client)

    def claude(self, name: str) -> StubClaude:
        """Return a Claude that plays the next of Lakshmi's scripts."""
        options = voice.claude(name)._opts
        self.models.append(
            StubClaude(
                *self.lakshmi.pop(0),
                model=options.model,
                effort=options.effort,
                max_tokens=options.max_tokens,
                caching=options.caching,
            )
        )
        return self.models[-1]

    def client(self, **_: object) -> AsyncAnthropic:
        """Return a client that answers with the customer's next words."""
        transport = httpx2.MockTransport(self.reply)
        return AsyncAnthropic(
            api_key="stub", http_client=httpx2.AsyncClient(transport=transport)
        )

    def reply(self, request: httpx2.Request) -> httpx2.Response:
        """Answer one request."""
        self.sent_to_customer.append(json.loads(request.content))
        words = self.customer.pop(0)
        return httpx2.Response(
            200,
            json={
                "id": "msg_1",
                "type": "message",
                "role": "assistant",
                "model": "stub",
                "content": [{"type": "text", "text": words}] if words else [],
                "stop_reason": "end_turn" if words else "refusal",
                "stop_sequence": None,
                "usage": {"input_tokens": 1000, "output_tokens": 100},
            },
        )
