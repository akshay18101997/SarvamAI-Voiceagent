import pytest

from agent import check


@pytest.fixture(autouse=True)
def keys(monkeypatch):
    """Give every test made-up keys, so none can reach a real service."""
    for key in check.KEYS:
        monkeypatch.setenv(key, "wss://test" if key == "LIVEKIT_URL" else "test-key")
    monkeypatch.delenv("CLAUDE_MODEL", raising=False)
    monkeypatch.delenv("CLAUDE_EFFORT", raising=False)
