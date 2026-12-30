"""Check who can start a call, how many there can be and how one ends."""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from livekit import api

from backend.main import app
from backend.routes.caller import agent_name
from backend.tests.line import APPLICATION, ASHA, CALLBACK, LAKSHMI, TEAM, Line, ring

client = TestClient(app)
OPEN_TO_ANYONE = {"health", "create_call", "get_call"}


def operations() -> dict[str, tuple[str, str]]:
    """Return the method and path of every operation."""
    return {
        operation["operationId"]: (method, path.replace("{call_id}", "a-call"))
        for path, methods in client.get("/openapi.json").json()["paths"].items()
        for method, operation in methods.items()
    }


def test_health():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_create_call_lets_the_caller_in_and_sends_for_lakshmi():
    call = ring().json()
    claims = api.TokenVerifier().verify(call["participant_token"])
    assert call["server_url"] == "wss://test.livekit.cloud"
    assert claims.video
    assert claims.video.room == call["call_id"]
    assert claims.video.can_publish_sources == ["microphone"]
    assert claims.room_config
    assert [agent.agent_name for agent in claims.room_config.agents] == [agent_name()]


def test_every_operation_is_described():
    for path in client.get("/openapi.json").json()["paths"].values():
        for operation in path.values():
            assert operation["operationId"]
            assert operation["description"]
            assert all(p["required"] for p in operation.get("parameters", []))


def test_no_operation_has_an_optional_detail():
    schemas = client.get("/openapi.json").json()["components"]["schemas"]
    for name in ["Turn", "CardChoice", "Customer", "ApplicationRequest"] + [
        "CallbackRequest",
        "Ending",
    ]:
        assert schemas[name]["required"] == list(schemas[name]["properties"])


@pytest.mark.parametrize("name", sorted(operations().keys() - OPEN_TO_ANYONE))
def test_each_door_opens_only_with_its_own_key(name):
    method, path = operations()[name]
    team = path.startswith("/api/desk")
    header = "X-Desk-Passcode" if team else "X-Agent-Key"
    other = LAKSHMI if team else TEAM
    [others_key] = other.values()
    for headers in [{}, {header: "wrong"}, {header: ""}, {header: others_key}, other]:
        response = client.request(method, path, headers=headers)
        assert response.status_code == 401
        assert response.json()["detail"].endswith(".")
    right = client.request(method, path, headers=TEAM if team else LAKSHMI)
    assert right.status_code != 401


def test_an_unset_passcode_lets_nobody_in(monkeypatch):
    monkeypatch.setenv("DESK_PASSCODE", "")
    response = client.get("/api/desk/calls", headers={"X-Desk-Passcode": ""})
    assert response.status_code == 401


def test_a_caller_sees_only_their_own_call():
    asha, rohan = Line(), Line()
    asha.ready_for("IB-VOYAGER")
    asha.lakshmi("application", **APPLICATION)
    rohan.lakshmi("callback", **CALLBACK)
    assert asha.call_id != rohan.call_id
    assert asha.page()["application"]["full_name"] == "Asha Menon"
    assert asha.page()["callback"] is None
    assert "Asha" not in str(rohan.page())
    assert len(asha.call_id) == 32
    for guess in ["1", "0" * 32, "%25", asha.call_id[:-1]]:
        response = client.get(f"/api/calls/{guess}")
        assert response.status_code == 404
        assert "Asha" not in response.text
    assert client.get("/api/calls").status_code in (404, 405)


def test_the_page_shows_the_card_lakshmi_is_talking_about():
    line = Line()
    assert line.page()["card"] is None
    line.lakshmi("card", card_id="IB-STEADY")
    assert line.page()["card"]["name"] == "India Bharat Steady"
    assert line.page()["card"]["yearly_interest_percent"] == 23.88


def test_the_page_gets_the_banks_settings_from_the_records():
    line = Line()
    assert line.page()["bank"] == json.loads(Path("data/company.json").read_text())


def test_details_are_on_the_page_before_anything_is_saved(tmp_path):
    line = Line()
    assert line.page()["details"] is None
    taken = {"full_name": "Meera Iyer", "mobile": "9800000103", "email": None}
    assert line.lakshmi("details", **taken).status_code == 204
    assert line.page()["details"] == {**taken, "mobile": "+91 98000 00103"}
    assert line.page()["callback"] is None
    assert b"Meera" not in (tmp_path / "test.db").read_bytes()
    line.lakshmi("details", **{**taken, "full_name": "Meera Iyengar"})
    assert line.page()["details"]["full_name"] == "Meera Iyengar"
    assert Line().page()["details"] is None
    line.lakshmi("end", outcome=None)
    assert line.page()["details"] is None


def test_details_on_the_page_are_checked_and_masked():
    line = Line()
    taken = {"full_name": "Asha 2345 6789 0123", "mobile": "98000 00101", "email": None}
    line.lakshmi("details", **taken)
    assert "2345" not in line.page()["details"]["full_name"]
    refused = line.lakshmi("details", **{**taken, "mobile": "58000 00101"})
    assert refused.status_code == 422


def test_the_page_keeps_the_card_that_was_applied_for():
    line = Line()
    line.ready_for("IB-VOYAGER")
    assert line.page()["application_card"] is None
    line.lakshmi("application", **APPLICATION)
    line.lakshmi("card", card_id="IB-STEADY")
    assert line.page()["application_card"]["card_id"] == "IB-VOYAGER"
    assert line.page()["card"]["card_id"] == "IB-STEADY"


def test_the_sixth_call_at_once_is_told_the_line_is_busy():
    lines = [ring(f"203.0.113.{number}").json() for number in range(5)]
    sixth = ring("203.0.113.9")
    assert sixth.status_code == 429
    assert "lines are busy" in sixth.json()["detail"]
    path = f"/api/calls/{lines[0]['call_id']}/end"
    client.post(path, json={"outcome": "stopped"}, headers=LAKSHMI)
    assert ring("203.0.113.9").status_code == 200


def test_a_visitors_twenty_first_call_in_an_hour_is_refused(monkeypatch):
    for _ in range(20):
        Line().lakshmi("end", outcome="question_answered")
    refused = ring()
    assert refused.status_code == 429
    assert "20 calls in the past hour" in refused.json()["detail"]
    assert ring("203.0.113.2").status_code == 200
    monkeypatch.setenv("INDIA_BHARAT_NOW", "2027-01-11T10:59:59+05:30")
    assert ring().status_code == 429
    monkeypatch.setenv("INDIA_BHARAT_NOW", "2027-01-11T11:00:00+05:30")
    assert ring().status_code == 200


def test_a_call_that_never_started_stops_counting_after_two_minutes(monkeypatch):
    for number in range(5):
        ring(f"203.0.113.{number}")
    monkeypatch.setenv("INDIA_BHARAT_NOW", "2027-01-11T10:01:59+05:30")
    assert ring("203.0.113.9").status_code == 429
    monkeypatch.setenv("INDIA_BHARAT_NOW", "2027-01-11T10:02:00+05:30")
    assert ring("203.0.113.9").status_code == 200


def test_a_call_that_crashed_stops_counting_after_ten_minutes(monkeypatch):
    lines = [Line(f"203.0.113.{number}") for number in range(5)]
    monkeypatch.setenv("INDIA_BHARAT_NOW", "2027-01-11T10:09:59+05:30")
    assert ring("203.0.113.9").status_code == 429
    monkeypatch.setenv("INDIA_BHARAT_NOW", "2027-01-11T10:10:00+05:30")
    assert ring("203.0.113.9").status_code == 200
    record = lines[0].record()
    assert (record["status"], record["outcome"]) == ("ended", "no_outcome")
    assert record["ended_at"] == "2027-01-11T10:10:00+05:30"


@pytest.mark.parametrize(
    ("made_already", "same_visitor", "accepted"),
    [(0, False, 5), (0, True, 5), (18, True, 2)],
)
def test_the_limits_hold_when_calls_arrive_together(
    made_already, same_visitor, accepted
):
    for _ in range(made_already):
        Line("203.0.113.1").lakshmi("end", outcome="question_answered")
    visitors = [f"203.0.113.{1 if same_visitor else n}" for n in range(20)]
    with ThreadPoolExecutor(20) as pool:
        codes = [response.status_code for response in pool.map(ring, visitors)]
    assert sorted(codes) == [200] * accepted + [429] * (20 - accepted)


def test_the_database_never_holds_an_address():
    ring("203.0.113.77")
    saved = Path(os.environ["INDIA_BHARAT_DB"]).read_bytes()
    assert b"203.0.113.77" not in saved


def test_ending_twice_is_harmless():
    line = Line()
    assert line.lakshmi("end", outcome="not_interested").status_code == 204
    first = line.record()
    assert line.lakshmi("end", outcome="callback").status_code == 204
    assert line.lakshmi("end", outcome=None).status_code == 204
    assert line.record() == first
    assert first["outcome"] == "not_interested"


def test_starting_twice_keeps_the_first_time(monkeypatch):
    line = Line()
    monkeypatch.setenv("INDIA_BHARAT_NOW", "2027-01-11T10:01:00+05:30")
    assert line.lakshmi("start").status_code == 204
    assert line.record()["started_at"] == "2027-01-11T10:00:00+05:30"


SAVES = {
    "turns": {"place": 3, "speaker": "caller", "text": "Hello", "wait_seconds": None},
    "card": {"card_id": "IB-STEADY"},
    "details": {"full_name": "Asha Menon", "mobile": "9800000101", "email": None},
    "eligibility": ASHA,
    "key-facts": {"card_id": "IB-VOYAGER"},
    "application": APPLICATION,
    "callback": CALLBACK,
}


@pytest.mark.parametrize("action", ["start", *SAVES])
def test_nothing_is_saved_after_a_call_ends(action):
    line = Line()
    line.ready_for("IB-VOYAGER")
    line.lakshmi("end", outcome="stopped")
    before = line.record()
    response = line.lakshmi(action, **SAVES.get(action, {}))
    assert response.status_code == 409
    assert "This call has ended" in response.json()["detail"]
    assert line.record() == before


@pytest.mark.parametrize("action", SAVES)
def test_nothing_is_saved_before_a_call_starts(action):
    call_id = ring().json()["call_id"]
    path = f"/api/calls/{call_id}/{action}"
    response = client.post(path, json=SAVES[action], headers=LAKSHMI)
    assert response.status_code == 409
    assert "hasn't started" in response.json()["detail"]


@pytest.mark.parametrize("claimed", [None, "application", "callback"])
def test_a_hang_up_gets_the_outcome_that_was_saved(claimed):
    nothing, booked, applied, both = (Line(f"203.0.113.{n}") for n in range(4))
    for line in [booked, both]:
        line.lakshmi("callback", **CALLBACK)
    for line in [applied, both]:
        line.ready_for("IB-VOYAGER")
        line.lakshmi("application", **APPLICATION)
    outcomes = []
    for line in [nothing, booked, applied, both]:
        line.lakshmi("end", outcome=claimed)
        outcomes.append(line.record()["outcome"])
    assert outcomes == ["no_outcome", "callback", "application", "application"]


@pytest.mark.parametrize("claimed", ["stopped", "not_interested", "question_answered"])
def test_what_was_saved_counts_for_more_than_what_lakshmi_says(claimed):
    line = Line()
    line.lakshmi("callback", **CALLBACK)
    line.lakshmi("end", outcome=claimed)
    assert line.record()["outcome"] == "callback"


@pytest.mark.parametrize("claimed", [None, "stopped", "question_answered", "callback"])
def test_a_call_where_no_card_is_likely_counts_as_not_eligible(claimed):
    line = Line()
    line.lakshmi("eligibility", **{**ASHA, "monthly_income": 1000})
    line.lakshmi("end", outcome=claimed)
    assert line.record()["outcome"] == "not_eligible"


def test_only_the_last_check_decides_whether_someone_is_eligible():
    line = Line()
    line.lakshmi("eligibility", **{**ASHA, "monthly_income": 1000})
    line.lakshmi("eligibility", **ASHA)
    line.lakshmi("end", outcome="not_interested")
    assert line.record()["outcome"] == "not_interested"


def test_a_callback_counts_even_when_no_card_is_likely():
    line = Line()
    line.lakshmi("eligibility", **{**ASHA, "monthly_income": 1000})
    line.lakshmi("callback", **CALLBACK)
    line.lakshmi("end", outcome="callback")
    assert line.record()["outcome"] == "callback"


def test_a_call_that_does_not_exist_is_not_found():
    path = "/api/calls/none/end"
    response = client.post(path, json={"outcome": None}, headers=LAKSHMI)
    assert response.status_code == 404
    assert client.get("/api/desk/calls/none", headers=TEAM).status_code == 404
