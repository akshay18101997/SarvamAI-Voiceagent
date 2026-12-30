"""Check who can use the API, and what the caller's page gets."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from livekit import api

from backend.main import app
from backend.routes.caller import agent_name
from backend.tests.line import APPLICATION, CALLBACK, LAKSHMI, TEAM, Line, ring

client = TestClient(app)


OPEN_TO_ANYONE = {"health", "create_call", "get_call", "type_details"}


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
    asha.save("application", **APPLICATION)
    rohan.save("callback", **CALLBACK)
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


@pytest.mark.parametrize(
    "wrong",
    [
        {"mobile": "58000 00101"},
        {"full_name": "Asha 2345 6789 0123"},
        {"full_name": "2345/6789/0123"},
        {"full_name": "Asha " * 21},
        {"email": f"{'a' * 250}@example.com"},
    ],
)
def test_details_are_checked_before_they_go_on_the_page(wrong):
    line = Line()
    taken = {"full_name": "Asha Menon", "mobile": "98000 00101", "email": None}
    assert line.lakshmi("details", **{**taken, **wrong}).status_code == 422
    assert line.page()["details"] is None


def test_the_page_keeps_the_card_that_was_applied_for():
    line = Line()
    line.ready_for("IB-VOYAGER")
    assert line.page()["application_card"] is None
    line.save("application", **APPLICATION)
    line.lakshmi("card", card_id="IB-STEADY")
    assert line.page()["application_card"]["card_id"] == "IB-VOYAGER"
    assert line.page()["card"]["card_id"] == "IB-STEADY"


def test_starting_twice_keeps_the_first_time(monkeypatch):
    line = Line()
    monkeypatch.setenv("INDIA_BHARAT_NOW", "2027-01-11T10:01:00+05:30")
    assert line.lakshmi("start").status_code == 204
    assert line.record()["started_at"] == "2027-01-11T10:00:00+05:30"


def test_a_call_that_does_not_exist_is_not_found():
    path = "/api/calls/none/end"
    response = client.post(path, json={"outcome": None}, headers=LAKSHMI)
    assert response.status_code == 404
    assert client.get("/api/desk/calls/none", headers=TEAM).status_code == 404
