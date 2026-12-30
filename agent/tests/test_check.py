import pytest
from livekit.agents import APIStatusError, LanguageCode, stt

from agent import check
from agent.tests.speaker import Voice
from agent.tests.stub_claude import StubClaude, calls, says


class Hearing:
    """Speech recognition that answers with this code."""

    def __init__(self, code: int) -> None:
        self.code = code

    async def recognize(self, _: object) -> stt.SpeechEvent:
        """Hear a phone number, or refuse."""
        if self.code != 200:
            raise APIStatusError("No credit left", status_code=self.code)
        words = stt.SpeechData(LanguageCode("en-IN"), "My number is 98000 00101.")
        return stt.SpeechEvent(
            type=stt.SpeechEventType.FINAL_TRANSCRIPT, alternatives=[words]
        )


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
    assert [line.split(",")[0] for line in lines] == [
        "LiveKit: connected",
        "claude-haiku-5-5: tool calls work",
        "Deepgram: no key",
    ]


async def test_a_model_that_skips_the_tool_is_reported(monkeypatch):
    monkeypatch.setattr(
        check, "claude", lambda name: StubClaude(says("I think so."), model=name)
    )
    assert "failed, it didn't call the tool" in await check.check_claude(
        "claude-haiku-5-5"
    )


@pytest.mark.parametrize(
    ("code", "says"),
    [(200, 'said and heard "My number is 98000 00101."'), (402, "failed")],
)
async def test_the_backup_is_tried_for_real(monkeypatch, code, says):
    monkeypatch.setenv("DEEPGRAM_API_KEY", "a-made-up-key")
    monkeypatch.setattr(check, "deepgrams_voice", Voice)
    monkeypatch.setattr(check, "deepgrams_hearing", lambda: Hearing(code))
    assert says in await check.check_deepgram()
