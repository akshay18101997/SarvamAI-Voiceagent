import httpx
import pytest

from agent import check
from backend.main import app


@pytest.fixture(autouse=True)
def keys(monkeypatch, tmp_path):
    """Give every test made-up keys, so none can reach a real service, and a backend
    with its own database and a clock that stands still.
    """
    monkeypatch.setenv("INDIA_BHARAT_DB", str(tmp_path / "test.db"))
    monkeypatch.setenv("INDIA_BHARAT_NOW", "2027-01-11T10:00:00+05:30")
    for key in check.KEYS:
        made_up = (
            "wss://test" if key == "LIVEKIT_URL" else "a-made-up-test-key-of-32-letters"
        )
        monkeypatch.setenv(key, made_up)
    monkeypatch.delenv("BACKEND_URL", raising=False)
    monkeypatch.delenv("CLAUDE_MODEL", raising=False)
    monkeypatch.delenv("CLAUDE_EFFORT", raising=False)
    monkeypatch.delenv("DEEPGRAM_API_KEY", raising=False)


@pytest.fixture
def backend(monkeypatch):
    """Send Lakshmi's requests to the backend's code, with no server running."""
    client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **options: client(transport=httpx.ASGITransport(app), **options),
    )
