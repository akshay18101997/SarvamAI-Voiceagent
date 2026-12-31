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


def test_the_team_is_shown_a_figure_that_nothing_explains():
    line = Line()
    line.said("I'd spend 1 lakh rupees a month, all of it abroad.")
    line.said("Horizon's annual fee is 9,999 rupees plus GST.", speaker="lakshmi")
    assert line.record()["figures_to_check"] == []
    line.said("It earns about 36 lakh miles a year.", speaker="lakshmi")
    wrong = "Voyager earns 24 lakh miles, worth about 24,000 rupees."
    line.said(f"That helps. {wrong}", speaker="lakshmi")
    assert line.record()["figures_to_check"] == [wrong]
    [in_the_list] = TestClient(app).get("/api/desk/calls", headers=TEAM).json()
    assert in_the_list["figures_to_check"] == [wrong]


def test_a_copy_leaves_out_every_detail_the_customer_ever_gave():
    line = Line()
    line.ready_for("IB-VOYAGER")
    misheard = {**APPLICATION, "full_name": "Usha Menen", "mobile": "98000 00102"}
    line.show(misheard)
    line.read_back(misheard)
    line.save("application", **APPLICATION)
    assert line.record()["words_to_copy"] is None
    line.lakshmi("end", outcome=None)
    record = line.record()
    kept = " ".join(turn["text"] for turn in record["turns"])
    copied = " ".join(record["words_to_copy"])
    assert len(record["words_to_copy"]) == len(record["turns"])
    for detail in ("Usha", "Menen", "Asha", "Menon", "00101", "00102", "example.com"):
        assert detail in kept
        assert detail not in copied


def test_the_team_can_read_lakshmis_instructions():
    response = TestClient(app).get("/api/desk/instructions", headers=TEAM)
    instructions = Path("backend/instructions.md").read_text("utf-8")
    assert response.json() == {"instructions": instructions}
