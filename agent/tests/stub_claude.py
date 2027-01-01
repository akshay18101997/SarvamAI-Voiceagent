"""A stand-in for the Claude API that plays scripted replies and keeps each request."""

import json
from collections.abc import AsyncIterator
from itertools import count
from typing import Any

import httpx2
from anthropic import AsyncClient
from livekit.plugins import anthropic

TOOL_CALLS = count(1)
LOST = {"type": "the connection is lost here"}
START = {
    "type": "message_start",
    "message": {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "stub",
        "content": [],
        "stop_reason": None,
        "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1},
    },
}


def block(index: int, start: dict[str, Any], delta: dict[str, Any]) -> list[dict]:
    """Return the events that stream one content block."""
    return [
        {"type": "content_block_start", "index": index, "content_block": start},
        {"type": "content_block_delta", "index": index, "delta": delta},
        {"type": "content_block_stop", "index": index},
    ]


def message(stop_reason: str, content: list[dict]) -> list[dict]:
    """Return one reply, which starts with a thinking block as Claude's can."""
    thinking = block(
        0,
        {"type": "thinking", "thinking": "", "signature": ""},
        {"type": "signature_delta", "signature": "stub"},
    )
    end = {"stop_reason": stop_reason, "stop_sequence": None}
    usage = {"output_tokens": 5}
    return [
        START,
        *thinking,
        *content,
        {"type": "message_delta", "delta": end, "usage": usage},
        {"type": "message_stop"},
    ]


def says(text: str) -> list[dict]:
    """Return a reply that says something."""
    delta = {"type": "text_delta", "text": text}
    return message("end_turn", block(1, {"type": "text", "text": ""}, delta))


def loses(text: str) -> list[dict]:
    """Return a reply whose connection is lost after a few words, or before any."""
    if not text:
        return [LOST]
    return [*says(text)[:-3], LOST]


def refuses(reason: str) -> list[dict]:
    """Return what Claude's service sends when it turns a request down."""
    error = {"type": "invalid_request_error", "message": reason}
    return [{"type": "error", "error": error}]


def calls(tool: str, first: str = "", **arguments: Any) -> list[dict]:
    """Return a reply that calls a tool, perhaps after a few words."""
    tool_id = f"toolu_{next(TOOL_CALLS)}"
    start = {"type": "tool_use", "id": tool_id, "name": tool, "input": {}}
    delta = {"type": "input_json_delta", "partial_json": json.dumps(arguments)}
    words = says(first)[4:-2] if first else []
    return message("tool_use", [*words, *block(2, start, delta)])


def shows(asked: dict[str, Any]) -> list[dict]:
    """Return a reply that puts the details about to be saved on the screen."""
    details = {name: asked.get(name) for name in ("full_name", "mobile", "email")}
    return calls("show_details", details=details)


def ends(
    decision: str = "undecided", kind: str = "a_card", stopped: bool = False
) -> list[dict]:
    """Return a reply that ends the call."""
    ending = {
        "called_for": "a card",
        "kind": kind,
        "stopped_selling": stopped,
        "decision": decision,
    }
    return calls("end_call", ending=ending)


async def stream(events: list[dict]) -> AsyncIterator[bytes]:
    """Send a reply piece by piece, as far as its connection lasts."""
    for event in events:
        if event is LOST:
            raise httpx2.ReadTimeout("lost")
        yield f"event: {event['type']}\ndata: {json.dumps(event)}\n\n".encode()


class StubClaude(anthropic.LLM):
    """LiveKit's Claude plugin, talking to scripted replies instead of the API."""

    def __init__(self, *replies: list[dict], **options: Any) -> None:
        self.requests: list[dict[str, Any]] = []
        self.replies = list(replies)
        transport = httpx2.MockTransport(self.reply)
        client = AsyncClient(
            api_key="stub", http_client=httpx2.AsyncClient(transport=transport)
        )
        super().__init__(client=client, api_key="stub", **options)

    def reply(self, request: httpx2.Request) -> httpx2.Response:
        """Answer one request with the next scripted reply."""
        if request.method == "GET":
            return httpx2.Response(200, json={"data": [], "has_more": False})
        self.requests.append(json.loads(request.content))
        events = self.replies.pop(0)
        if events[0]["type"] == "error":
            return httpx2.Response(400, json=events[0])
        headers = {"content-type": "text/event-stream"}
        return httpx2.Response(200, headers=headers, content=stream(events))
