import pytest
from fastapi.testclient import TestClient
from livekit import api

from backend.main import AGENT_NAME, app

client = TestClient(app)


@pytest.fixture(autouse=True)
def livekit_keys(monkeypatch):
    monkeypatch.setenv("LIVEKIT_URL", "wss://test.livekit.cloud")
    monkeypatch.setenv("LIVEKIT_API_KEY", "test-key")
    monkeypatch.setenv("LIVEKIT_API_SECRET", "test-secret-that-is-32-characters")


def test_health():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_create_call_lets_the_caller_in_and_sends_for_lakshmi():
    call = client.post("/api/calls").json()
    claims = api.TokenVerifier().verify(call["participant_token"])
    assert call["server_url"] == "wss://test.livekit.cloud"
    assert claims.video
    assert claims.video.room == call["call_id"]
    assert claims.video.can_publish_sources == ["microphone"]
    assert claims.room_config
    assert [agent.agent_name for agent in claims.room_config.agents] == [AGENT_NAME]


def test_each_call_has_its_own_room():
    first, second = (client.post("/api/calls").json() for _ in range(2))
    assert first["call_id"] != second["call_id"]


def test_every_operation_is_described():
    for path in client.get("/openapi.json").json()["paths"].values():
        for operation in path.values():
            assert operation["operationId"]
            assert operation["description"]
            assert all(p["required"] for p in operation.get("parameters", []))
