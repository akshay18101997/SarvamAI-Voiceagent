"""A stand-in for the Claude API that plays scripted replies and keeps each request."""

import json
from itertools import count
from typing import Any

import httpx2
from anthropic import AsyncClient
from livekit.plugins import anthropic

TOOL_CALLS = count(1)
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


def calls(tool: str, **arguments: Any) -> list[dict]:
    """Return a reply that calls a tool."""
    tool_id = f"toolu_{next(TOOL_CALLS)}"
    start = {"type": "tool_use", "id": tool_id, "name": tool, "input": {}}
    delta = {"type": "input_json_delta", "partial_json": json.dumps(arguments)}
    return message("tool_use", block(1, start, delta))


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
        body = "".join(
            f"event: {event['type']}\ndata: {json.dumps(event)}\n\n" for event in events
        )
        headers = {"content-type": "text/event-stream"}
        return httpx2.Response(200, headers=headers, text=body)
