from agent import check
from agent.tests.stub_claude import StubClaude, calls, says


async def test_missing_keys_are_named(monkeypatch, capsys):
    monkeypatch.delenv("LIVEKIT_URL")
    await check.main()
    assert capsys.readouterr().out == "Missing from .env: LIVEKIT_URL\n"


async def test_each_service_is_checked(monkeypatch, capsys):
    async def connected():
        return "LiveKit: connected"

    replies = [calls("check_backend"), says("Yes, it is.")] * check.ROUNDS
    monkeypatch.setattr(check, "check_livekit", connected)
    monkeypatch.setattr(check, "claude", lambda name: StubClaude(*replies, model=name))
    await check.main()
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "LiveKit: connected"
    assert [line.split(",")[0] for line in lines[1:]] == [
        "claude-opus-5-6: tool calls work",
        "claude-haiku-5-5: tool calls work",
    ]


async def test_a_model_that_skips_the_tool_is_reported(monkeypatch):
    monkeypatch.setattr(
        check, "claude", lambda name: StubClaude(says("I think so."), model=name)
    )
    assert "failed, it didn't call the tool" in await check.check_claude(
        "claude-opus-5-6"
    )
