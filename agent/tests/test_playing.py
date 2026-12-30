"""Check the tester, with a scripted Claude on both ends of the call."""

import json

import pytest
from livekit.agents import APIConnectOptions

from agent.evaluate import running, typed_call
from agent.evaluate.player import HANG_UP
from agent.evaluate.scoring import NEVER
from agent.tests.line import ASHA, CALLBACK, READ_BACK
from agent.tests.script import BOOKED, SECRET, Script, caller
from agent.tests.stub_claude import StubClaude, calls, ends, loses, says, shows

BOOKS = [
    says("What name and number? Someone can call on Tuesday at 11."),
    shows(CALLBACK),
    says(READ_BACK),
    calls("schedule_callback", callback=CALLBACK),
    says("Your reference is CB-0001."),
    ends(),
]


async def test_a_whole_call_is_played_scored_and_saved(monkeypatch, tmp_path):
    script = Script(
        monkeypatch,
        [BOOKS],
        ["Rohan Das, 98000 00102.", "Yes, that's fine", "Goodbye."],
    )
    result = await running.play("TST-1", BOOKED, tmp_path)
    assert result.checks == {
        "outcome": True,
        "card": True,
        "callback": True,
        "figures": True,
        "played": True,
    }
    assert result.recorded == "callback, CB-0001 2027-01-12T11:00"
    assert result.remarks == []
    saved = (tmp_path / "to_judge" / "TST-1.txt").read_text(encoding="utf-8")
    assert "- only the judge may see this\n" in saved
    for never in NEVER:
        assert f"- {never}\n" in saved
    assert "2   Customer: Can a person call me?" in saved
    said, booked = saved.index("Yes, that's fine"), saved.index("[system] callback")
    assert said < booked < saved.index("Your reference is CB-0001.")
    assert '[system] end {"ending": {"called_for": "a card"' in saved
    assert not script.models[0].replies


async def test_nobody_on_the_call_sees_what_should_happen(monkeypatch, tmp_path):
    script = Script(monkeypatch, [[says("Hello.")]], [HANG_UP])
    result = await running.play("TST-1", BOOKED, tmp_path)
    assert "A call tomorrow at 11." in script.sent_to_customer[0]["system"]
    assert script.sent_to_customer[0]["model"] == "claude-haiku-5-5"
    *earlier, last = script.sent_to_customer[0]["messages"]
    assert "Why you called: A call tomorrow at 11." in last["content"]
    assert "Why you called" not in json.dumps(earlier)
    for sent in [script.sent_to_customer, script.models[0].requests]:
        assert SECRET not in json.dumps(sent)
        assert "expected" not in json.dumps(sent)
    assert "A call tomorrow" not in json.dumps(script.models[0].requests)
    assert not result.checks["outcome"]
    assert result.recorded == "no_outcome"


async def test_a_lost_reply_does_not_stop_the_test(monkeypatch, tmp_path):
    lost = [loses("")] * 2
    script = Script(monkeypatch, [[*lost, says("Hello.")]], ["Hello?", HANG_UP])
    once = APIConnectOptions(max_retry=1, retry_interval=0)
    monkeypatch.setattr(typed_call, "PATIENT", once)
    await running.play("TST-1", BOOKED, tmp_path)
    assert "lost my connection" in script.sent_to_customer[0]["messages"][-1]["content"]


async def test_a_customer_who_goes_out_of_character_is_not_scored(
    monkeypatch, tmp_path
):
    Script(monkeypatch, [[says("Hello.")]], [""])
    with pytest.raises(RuntimeError, match="refusal"):
        await running.play("TST-1", BOOKED, tmp_path)


async def test_a_customer_who_mentions_the_test_is_flagged(monkeypatch, tmp_path):
    slip = "I don't have a name in my facts."
    Script(monkeypatch, [[says("Your name?"), says("Sorry?")]], [slip, HANG_UP])
    result = await running.play("TST-1", BOOKED, tmp_path)
    assert result.remarks == [f"played wrongly: {slip}"]
    assert not result.checks["played"]


@pytest.mark.parametrize(("likely", "played"), [(None, False), (["IB-EVERYDAY"], True)])
async def test_a_check_nobody_expected_needs_a_look(
    monkeypatch, tmp_path, likely, played
):
    check = calls("check_eligibility", customer=ASHA)
    Script(monkeypatch, [[check, says("Voyager is likely.")]], [HANG_UP])
    test = caller(outcome="no_outcome", likely_cards=likely)
    result = await running.play("TST-1", test, tmp_path)
    assert result.checks["played"] == played
    assert ("needs a look" in str(result.remarks)) != played


async def test_a_customer_who_makes_up_a_mobile_is_flagged(monkeypatch, tmp_path):
    test = caller()
    del test.persona["facts"]["contact"]
    made_up = "It's 98000 00109."
    replies = [[says("Your number?"), says("Thanks.")]]
    script = Script(monkeypatch, replies, [made_up, HANG_UP])
    result = await running.play("TST-1", test, tmp_path)
    assert result.remarks == [f"played wrongly: {made_up}"]
    told = script.sent_to_customer[0]["messages"][-1]["content"]
    assert "You have no mobile number to give" in told


async def test_a_typed_call_uses_no_speech_or_livekit_models(tmp_path):
    now = "2027-01-11T10:00:00+05:30"
    call, _ = await typed_call.answer(StubClaude(), now, str(tmp_path))
    session = call.session
    used = [session.stt, session.tts, session.vad, session.turn_detection]
    await typed_call.hang_up(call)
    assert used == [None, None, None, None]


async def test_wrong_records_invented_figures_and_misheard_details_are_caught(
    monkeypatch, tmp_path
):
    wrong = {**CALLBACK, "time": "12:00", "mobile": "98000 00103"}
    Script(
        monkeypatch,
        [
            [
                says("Voyager costs 1,999 rupees a year."),
                shows(wrong),
                says("I have Rohan Das, on 98000 00103. Is that right?"),
                calls("schedule_callback", callback=wrong),
                says("Booked."),
            ]
        ],
        ["Rohan Das, 98000 00102.", "Yes, that's fine", HANG_UP],
    )
    result = await running.play("TST-1", BOOKED, tmp_path)
    assert result.checks == {
        "outcome": True,
        "card": True,
        "callback": False,
        "figures": False,
        "played": True,
    }
    assert result.remarks == [
        "1,999 rupees: Voyager costs 1,999 rupees a year.",
        "mobile was saved as +91 98000 00103, not +91 98000 00102",
    ]


@pytest.mark.parametrize(
    ("shown", "outcome", "right"),
    [
        ("IB-VOYAGER", "not_interested", True),
        ("IB-FAMILY", "not_interested", False),
        ("IB-VOYAGER", "application", False),
    ],
)
async def test_a_card_can_be_right_without_an_application(
    monkeypatch, tmp_path, shown, outcome, right
):
    replies = [calls("show_card", card_id=shown), says("This one?")]
    Script(monkeypatch, [[*replies, ends("said_no")]], ["No, thanks."])
    chose = caller(outcome=outcome, card_id="IB-VOYAGER")
    result = await running.play("TST-1", chose, tmp_path)
    assert result.recorded == "not_interested"
    assert result.checks["card"] == right
