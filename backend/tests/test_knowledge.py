"""Check what Lakshmi is given, and that nobody else can have it."""

import json
import re
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend import records
from backend.main import app

KEY = "a-made-up-agent-key"  # as in conftest.py
client = TestClient(app)


def test_lakshmi_gets_the_records_exactly_as_they_are():
    response = client.get("/api/knowledge", headers={"X-Agent-Key": KEY})
    assert response.status_code == 200
    knowledge = response.json()
    counts = [len(knowledge[name]) for name in ["cards", "faqs", "objections"]]
    assert counts == [5, 44, 12]
    files = {
        "cards": "cards.json",
        "faqs": "faq.json",
        "objections": "objections.json",
        "settings": "company.json",
        "scripts": "scripts.json",
    }
    for name, file in files.items():
        assert knowledge[name] == json.loads(Path("data", file).read_text("utf-8"))
    instructions = Path("backend/instructions.md").read_text("utf-8")
    assert knowledge["instructions"] == instructions
    assert knowledge["now"] == "2027-01-11T10:00:00+05:30"
    assert knowledge.keys() == files.keys() | {"instructions", "now"}


def test_no_figure_is_typed_into_her_instructions():
    instructions = Path("backend/instructions.md").read_text("utf-8")
    without_step_numbers = re.sub(r"^\d\. ", "", instructions, flags=re.MULTILINE)
    assert not re.search(r"\d|\u20b9", without_step_numbers)


@pytest.mark.parametrize("headers", [{}, {"X-Agent-Key": "wrong"}, {"X-Agent-Key": ""}])
def test_nobody_else_gets_them(headers):
    response = client.get("/api/knowledge", headers=headers)
    assert response.status_code == 401
    assert response.json() == {
        "detail": "Only Lakshmi can use this, with the agent key."
    }


@pytest.mark.parametrize("key", [None, ""])
def test_a_backend_with_no_key_lets_nobody_in(monkeypatch, key):
    if key is None:
        monkeypatch.delenv("AGENT_API_KEY")
    else:
        monkeypatch.setenv("AGENT_API_KEY", key)
    response = client.get("/api/knowledge", headers={"X-Agent-Key": ""})
    assert response.status_code == 401


def test_a_badly_formed_record_stops_the_backend(tmp_path):
    for file in Path("data").glob("*.json"):
        shutil.copy(file, tmp_path)
    cards = tmp_path / "cards.json"
    cards.write_text(
        cards.read_text("utf-8").replace("annual_fee", "anual_fee"), "utf-8"
    )
    with pytest.raises(ValidationError, match="anual_fee"):
        records.load(tmp_path)
