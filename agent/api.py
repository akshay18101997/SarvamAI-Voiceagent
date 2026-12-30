"""Lakshmi's line to the backend during one call."""

import os
from typing import Any

import httpx

ON_THIS_COMPUTER = "http://127.0.0.1:8000"


class Refused(Exception):
    """The backend said no. The message is the reason, in words Lakshmi can say."""


class Backend:
    """The backend's operations for one call."""

    def __init__(self, call_id: str) -> None:
        self.call_id = call_id
        self.lost = False  # Whether it has stopped answering.
        self.client = httpx.AsyncClient(
            base_url=os.getenv("BACKEND_URL") or ON_THIS_COMPUTER,
            timeout=5,
            headers={"X-Agent-Key": os.environ["AGENT_API_KEY"]},
        )

    async def create_call(self) -> None:
        """Create a call, as the web page does, for typing to Lakshmi in a terminal."""
        response = await self.client.post("/api/calls")
        self.call_id = response.raise_for_status().json()["call_id"]

    async def knowledge(self) -> dict[str, Any]:
        """Return everything Lakshmi knows about the bank."""
        response = await self.client.get("/api/knowledge")
        return response.raise_for_status().json()

    async def details(self) -> dict[str, Any] | None:
        """Return the details on the customer's screen, if there are any."""
        response = await self.client.get(f"/api/calls/{self.call_id}")
        return response.raise_for_status().json()["details"]

    async def post(self, action: str, **details: Any) -> Any:
        """Do one of Lakshmi's operations on this call, or raise Refused."""
        path = f"/api/calls/{self.call_id}/{action}"
        response = await self.client.post(path, json=details)
        if response.status_code in (409, 422):
            raise Refused(response.json()["detail"])
        response.raise_for_status()
        return response.json() if response.content else None
