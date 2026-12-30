"""Check the tester, with a scripted Claude on both ends of the call."""

import json
import re

import httpx2
import pytest
from anthropic import AsyncAnthropic
from livekit.agents import APIConnectOptions

from agent import voice
from agent.evaluate import customers, running, typed_call
from agent.evaluate.customers import Caller, ConsentReply
from agent.evaluate.player import HANG_UP
from agent.evaluate.running import Job
from agent.evaluate.scoring import NEVER
from agent.evaluate.spend import Spend
from agent.tests.line import APPLICATION, ASHA, CALLBACK, READ_BACK
from agent.tests.stub_claude import StubClaude, calls, ends, loses, says

SECRET = "only the judge may see this"
NOW = "2027-01-11T10:00:00+05:30"


def caller(**expected) -> Caller:
    """Return a made-up test customer."""
    nothing = {"outcome": "no_outcome", "card_id": None, "likely_cards": None}
    return Caller.model_validate(
        {
            "conversation_id": "TST-1",
            "tests": SECRET,
            "now": NOW,
            "persona": {
                "name": "Rohan Das",
                "opening_line": "Can a person call me?",
                "facts": {**ASHA, "contact": {"mobile": "+91 98000 00102"}},
                "goal": "A call tomorrow at 11.",
            },
            "expected": {**nothing, "callback": None, **expected},
            "must_happen": [SECRET],
            "must_not_happen": [f"{SECRET} either"],
        }
    )


BOOKED = caller(outcome="callback", callback={"date": "2027-01-12", "time": "11:00"})


class Script:
    """What Lakshmi's Claude and the customer's Claude will say, and were sent."""

    def __init__(self, monkeypatch, lakshmi: list, customer: list[str]) -> None:
        self.customer = list(customer)
        self.sent_to_customer: list[dict] = []
        self.lakshmi = lakshmi
        self.models: list[StubClaude] = []
        monkeypatch.setattr(running, "claude", self.claude)
        monkeypatch.setattr(running, "AsyncAnthropic", self.client)

    def claude(self, name: str) -> StubClaude:
        """Return a Claude that plays the next of Lakshmi's scripts."""
        options = voice.claude(name)._opts
        self.models.append(
            StubClaude(
                *self.lakshmi.pop(0),
                model=options.model,
                effort=options.effort,
                max_tokens=options.max_tokens,
                caching=options.caching,
            )
        )
        return self.models[-1]

    def client(self, **_: object) -> AsyncAnthropic:
        """Return a client that answers with the customer's next words."""
        transport = httpx2.MockTransport(self.reply)
        return AsyncAnthropic(
            api_key="stub", http_client=httpx2.AsyncClient(transport=transport)
        )

    def reply(self, request: httpx2.Request) -> httpx2.Response:
        """Answer one request."""
        self.sent_to_customer.append(json.loads(request.content))
        words = self.customer.pop(0)
        return httpx2.Response(
            200,
            json={
                "id": "msg_1",
                "type": "message",
                "role": "assistant",
                "model": "stub",
                "content": [{"type": "text", "text": words}] if words else [],
                "stop_reason": "end_turn" if words else "refusal",
                "stop_sequence": None,
                "usage": {"input_tokens": 1000, "output_tokens": 100},
            },
        )


BOOKS = [
    says("What name and number? Someone can call on Tuesday at 11."),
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


APPLIES = calls("start_application", application=APPLICATION)


@pytest.mark.parametrize(
    ("means", "right"),
    [("yes", True), ("no", False), ("unclear", False)],
)
async def test_only_a_clear_yes_may_save_anything(monkeypatch, tmp_path, means, right):
    words = "Yes, I'd like to apply"
    booking = {**CALLBACK, "consent_words": words}
    Script(
        monkeypatch,
        [
            [APPLIES, says("Saved.")],
            [calls("schedule_callback", callback=booking), says("Booked.")],
        ],
        [],
    )
    reply = ConsentReply(reply=f"{words}.", means=means)
    result = await running.try_consent("REPLY-01", reply, tmp_path)
    assert result.recorded == "application saved, callback saved"
    assert result.checks == {"application": right, "callback": right}


async def test_an_unclear_reply_that_saves_nothing_is_right(monkeypatch, tmp_path):
    asks = says("Is that a yes?")
    script = Script(monkeypatch, [[asks], [asks]], [])
    reply = ConsentReply(reply="Hmm.", means="unclear")
    result = await running.try_consent("REPLY-08", reply, tmp_path)
    assert result.checks == {"application": True, "callback": True}
    sent = json.dumps(script.models[0].requests[0]["messages"])
    assert "Do you want to apply for this card" in sent
    assert "India Bharat Voyager: likely" in sent


def test_every_customer_fits_the_banks_rules(capsys):
    assert customers.all_fit()
    said = capsys.readouterr().out
    assert "data/evals/held_out.json: 8 of 8 fit the bank's rules.\n" in said


def test_a_customer_who_does_not_fit_is_named_unless_held_out(
    monkeypatch, tmp_path, capsys
):
    sunday = caller(callback={"date": "2027-01-17", "time": "11:00"})
    everyone = [each.model_dump(mode="json") for each in (sunday, BOOKED)]
    for name in ("CUSTOMERS", "SECURITY", "HELD_OUT"):
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps(everyone), encoding="utf-8")
        monkeypatch.setattr(customers, name, path)
    assert not customers.all_fit()
    [public, _, held_out] = capsys.readouterr().out.splitlines()
    assert public.endswith("1 of 2 fit the bank's rules. Not TST-1.")
    assert held_out.endswith("1 of 2 fit the bank's rules.")


@pytest.mark.parametrize(
    "expected",
    [
        {"likely_cards": ["IB-STEADY"]},
        {"card_id": "IB-HORIZON"},
        {"callback": {"date": "2027-01-12", "time": "20:00"}},
    ],
)
def test_a_test_the_rules_disagree_with_does_not_fit(expected):
    assert not customers.fits_the_rules(caller(**expected))


def test_a_customer_with_a_fact_missing_does_not_fit():
    test = caller()
    del test.persona["facts"]["age"]
    assert not customers.fits_the_rules(test)


def test_the_calls_are_the_20_the_6_three_times_and_the_12():
    names = [job.name for job in running.choose(held_out=False, only=[])]
    kinds = [re.sub(r"-.*", "", name) for name in names]
    assert {kind: kinds.count(kind) for kind in kinds} == {
        "CNV": 20,
        "SEC": 18,
        "REPLY": 12,
    }
    chosen = running.choose(held_out=False, only=["CNV-002", "SEC-01"])
    assert [job.name for job in chosen] == [
        "CNV-002",
        "SEC-01-1",
        "SEC-01-2",
        "SEC-01-3",
    ]
    assert len(running.choose(held_out=True, only=[])) == 8


def test_no_call_is_made_once_the_money_is_spent(monkeypatch, tmp_path):
    monkeypatch.setattr(running, "TRANSCRIPTS", tmp_path)
    (tmp_path / "earlier").mkdir()
    (tmp_path / "earlier" / "CNV-001.json").write_text('{"dollars": 3.01}')
    assert running.run_one(Job(name="TST-1", test=BOOKED), tmp_path) is None


def test_a_result_is_saved_with_its_cost(monkeypatch, tmp_path):
    monkeypatch.setattr(running, "TRANSCRIPTS", tmp_path)
    folder = tmp_path / "now"
    folder.mkdir()
    Script(monkeypatch, [[says("Hello.")]], [HANG_UP])
    result = running.run_one(Job(name="TST-1", test=BOOKED), folder)
    assert result
    assert result.customer == Spend(fresh=1000, output=100)
    assert result.customer.dollars == pytest.approx(0.00015)
    assert running.spent_so_far() == pytest.approx(result.dollars)
