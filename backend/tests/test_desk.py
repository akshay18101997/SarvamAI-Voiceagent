"""Check what the team sees."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import app
from backend.tests.line import APPLICATION, ASHA, CALLBACK, NOW, TEAM, Line


def test_the_team_sees_every_call_newest_first(monkeypatch):
    first = Line("203.0.113.1")
    monkeypatch.setenv("INDIA_BHARAT_NOW", "2027-01-11T10:01:00+05:30")
    second = Line("203.0.113.2")
    first.lakshmi("end", outcome="question_answered")
    calls = TestClient(app).get("/api/desk/calls", headers=TEAM).json()
    assert [call["call_id"] for call in calls] == [second.call_id, first.call_id]
    assert [call["outcome"] for call in calls] == [None, "question_answered"]


def test_the_teams_list_gives_each_call_its_card_and_references():
    looked, booked, applied = Line(), Line(), Line()
    looked.lakshmi("card", card_id="IB-FAMILY")
    booked.save("callback", **CALLBACK)
    applied.ready_for("IB-VOYAGER")
    applied.save("application", **APPLICATION)
    applied.agree_to(CALLBACK)
    applied.save("callback", **CALLBACK)
    applied.lakshmi("card", card_id="IB-STEADY")
    calls = TestClient(app).get("/api/desk/calls", headers=TEAM).json()
    assert [(call["card"], call["references"]) for call in calls] == [
        ("India Bharat Voyager", ["APP-0001", "CB-0002"]),
        (None, ["CB-0001"]),
        ("India Bharat Family", []),
    ]
    assert applied.record()["references"] == ["APP-0001", "CB-0002"]


def test_the_team_sees_a_call_in_full():
    line = Line()
    line.ready_for("IB-VOYAGER")
    line.lakshmi("turns", place=3, speaker="lakshmi", text="Hello", wait_seconds=1.8)
    line.turns += 1
    line.save("application", **APPLICATION)
    line.lakshmi("end", outcome=None)
    record = line.record()
    assert record["turns"][3]["wait_seconds"] == 1.8
    [check] = record["eligibility_checks"]
    assert check["customer"] == ASHA
    assert len(check["result"]) == 5
    assert record["key_facts_read"] == [{"card_id": "IB-VOYAGER", "read_at": NOW}]
    assert record["application"]["reference"] == "APP-0001"
    assert record["outcome"] == "application"
    assert record["card_names"]["IB-HORIZON"] == "India Bharat Horizon"
    assert "visitor" not in record


def test_the_team_can_read_lakshmis_instructions():
    response = TestClient(app).get("/api/desk/instructions", headers=TEAM)
    instructions = Path("backend/instructions.md").read_text("utf-8")
    assert response.json() == {"instructions": instructions}
