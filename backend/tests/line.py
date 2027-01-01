"""Play Lakshmi's part, the caller's and the team's through the API."""

import os
import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient
from httpx2 import Response

from backend.main import app

LAKSHMI = {"X-Agent-Key": "a-made-up-agent-key"}
TEAM = {"X-Desk-Passcode": "a-made-up-passcode"}

ASHA = {
    "age": 34,
    "lives_in_india": True,
    "has_pan_and_aadhaar": True,
    "employment": "salaried",
    "months_in_work": 26,
    "monthly_income": 90000,
    "monthly_debt_payments": 12500,
}
APPLICATION = {
    "card_id": "IB-VOYAGER",
    "full_name": "Asha Menon",
    "mobile": "98000 00101",
    "email": "asha.menon@example.com",
    "consent": True,
    "consent_words": "yes, please go ahead",
}
CALLBACK = {
    "full_name": "Rohan Das",
    "mobile": "+91 98000 00102",
    "weekday": "Tuesday",
    "date": "2027-01-12",
    "time": "11:00",
    "topic": "The Horizon card",
    "consent": True,
    "consent_words": "yes, please go ahead",
}


def ring(visitor: str = "203.0.113.1") -> Response:
    """Ask for a call from an address."""
    return TestClient(app, client=(visitor, 50000)).post("/api/calls")


class Line:
    """One call where the details have been read back and the customer has said yes."""

    def __init__(self, visitor: str = "203.0.113.1") -> None:
        self.client = TestClient(app)
        self.turns = 0
        self.call_id = ring(visitor).json()["call_id"]
        self.lakshmi("start")
        for details in [APPLICATION, CALLBACK]:
            self.read_back(details)
        self.said("Yes, please go ahead.")

    def said(self, text: str, speaker: str = "caller") -> None:
        """Save something said on the call."""
        turn = {"speaker": speaker, "text": text, "wait_seconds": None}
        self.lakshmi("turns", place=self.turns, **turn)
        self.turns += 1

    def transcript(self) -> list[str]:
        """Return what was saved after the customer's first yes."""
        return [turn["text"] for turn in self.record()["turns"][3:]]

    def lakshmi(self, action: str, **body: object) -> Response:
        """Do one of Lakshmi's operations."""
        path = f"/api/calls/{self.call_id}/{action}"
        return self.client.post(path, json=body, headers=LAKSHMI)

    def save(self, action: str, **asked: object) -> Response:
        """Have the customer see, hear and agree to the details, then save them."""
        self.agree_to(asked)
        return self.lakshmi(action, **asked)

    def agree_to(self, asked: dict) -> None:
        """Show details and read them back, and have the customer say yes."""
        self.show(asked)
        self.read_back(asked)
        self.said("Yes, please go ahead.")

    def show(self, asked: dict) -> Response:
        """Put details on the customer's screen."""
        shown = {name: asked.get(name) for name in ("full_name", "mobile", "email")}
        return self.lakshmi("details", **shown)

    def read_back(self, details: dict) -> None:
        """Say the details, as Lakshmi does before she asks whether they're right."""
        said = f"{details['full_name']}, {details['mobile']}, {details.get('email')}"
        self.said(said, speaker="lakshmi")

    def page(self) -> dict:
        """Return what the caller sees."""
        return self.client.get(f"/api/calls/{self.call_id}").json()

    def record(self) -> dict:
        """Return what the team sees."""
        path = f"/api/desk/calls/{self.call_id}"
        return self.client.get(path, headers=TEAM).json()

    def ready_for(self, card_id: str) -> None:
        """Do everything that has to come before an application."""
        self.lakshmi("eligibility", **ASHA)
        self.lakshmi("key-facts", card_id=card_id)


NOW = "2027-01-11T10:00:00+05:30"


ROWS = {
    "applications": "SELECT count(*) FROM applications",
    "callbacks": "SELECT count(*) FROM callbacks",
}


def database() -> bytes:
    """Return everything in the database file."""
    return Path(os.environ["INDIA_BHARAT_DB"]).read_bytes()


def rows(table: str) -> int:
    """Return how many rows a table has."""
    with sqlite3.connect(os.environ["INDIA_BHARAT_DB"]) as db:
        return db.execute(ROWS[table]).fetchone()[0]


def everything(line: Line) -> None:
    line.ready_for("IB-VOYAGER")
