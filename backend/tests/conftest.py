import pytest

from backend import keys


@pytest.fixture(autouse=True)
def made_up_settings(monkeypatch, tmp_path):
    """Give every test made-up keys, its own database and a clock that stands still."""
    for name, value in {
        "LIVEKIT_URL": "wss://test.livekit.cloud",
        "LIVEKIT_API_KEY": "test-key",
        "LIVEKIT_API_SECRET": "test-secret-that-is-32-characters",
        "AGENT_API_KEY": "a-made-up-agent-key",
        "DESK_PASSCODE": "a-made-up-passcode",
        "INDIA_BHARAT_DB": str(tmp_path / "test.db"),
        "INDIA_BHARAT_NOW": "2027-01-11T10:00:00+05:30",
    }.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(keys, "WRONG", {})
