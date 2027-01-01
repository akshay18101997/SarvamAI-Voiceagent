"""Check which tests run, and what they cost."""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from copy import copy

import httpx2
import pytest
from anthropic import AsyncAnthropic
from livekit.agents import APIConnectOptions

from agent.evaluate import running, typed_call
from agent.evaluate.customers import ConsentReply
from agent.evaluate.player import HANG_UP
from agent.evaluate.running import Job
from agent.evaluate.spend import Spend
from agent.tests.line import APPLICATION, CALLBACK
from agent.tests.script import BOOKED, Script
from agent.tests.stub_claude import calls, loses, refuses, says

APPLIES = calls("start_application", application=APPLICATION)
NO_CREDIT = refuses("Your credit balance is too low")
NO = ConsentReply(reply="No, thanks.", means="no")


def refuse_the_customer(monkeypatch) -> None:
    """Have Claude's service turn down whoever plays the customer."""
    transport = httpx2.MockTransport(lambda _: httpx2.Response(400, json=NO_CREDIT[0]))
    client = AsyncAnthropic(
        api_key="stub", http_client=httpx2.AsyncClient(transport=transport)
    )
    monkeypatch.setattr(running, "AsyncAnthropic", lambda **_: client)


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


async def test_the_wait_for_the_calculator_is_kept_and_printed(
    monkeypatch, tmp_path, capsys
):
    spending = {
        "supermarkets": 0,
        "school_and_bills": 0,
        "other_in_india": 30_000,
        "abroad_each_time": 0,
        "times_abroad_a_year": 1,
        "trips_abroad_a_year": None,
        "every_month_confirmed": False,
        "currency_abroad": "INR",
    }
    works_it_out = [calls("work_out_value", spending=spending), says("Everyday.")]
    Script(monkeypatch, [works_it_out], ["I spend 30,000 rupees a month.", HANG_UP])
    result = await running.play("TST-1", BOOKED, tmp_path)
    assert len(result.calculator) == 1
    assert re.fullmatch(r"\d+\.\d s, \d+ tokens", result.calculator[0])
    running.report(result)
    assert f"started after {result.calculator[0]}" in capsys.readouterr().out


def test_the_calls_are_the_28_the_6_three_times_and_the_12():
    names = [job.name for job in running.choose(held_out=False, only=[])]
    kinds = [re.sub(r"-.*", "", name) for name in names]
    assert {kind: kinds.count(kind) for kind in kinds} == {
        "CNV": 28,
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
    spent = json.dumps({"dollars": running.MOST_DOLLARS})
    (tmp_path / "earlier" / "CNV-001.json").write_text(spent)
    assert running.run_one(Job(name="TST-1", test=BOOKED), tmp_path) is None


@pytest.mark.parametrize("refused", ["lakshmi", "customer", "consent"])
def test_a_refusal_stops_one_test_and_says_why(monkeypatch, tmp_path, refused):
    monkeypatch.setattr(running, "TRANSCRIPTS", tmp_path)
    hers = [says("Hello.")] if refused == "customer" else [NO_CREDIT]
    Script(monkeypatch, [hers], [HANG_UP])
    if refused == "customer":
        refuse_the_customer(monkeypatch)
    test = NO if refused == "consent" else BOOKED
    with pytest.raises(RuntimeError) as caught:
        running.run_one(Job(name="TST-1", test=test), tmp_path)
    # A worker's error is rebuilt like this in the main process.
    assert "Your credit balance is too low" in str(copy(caught.value))
    assert not list(tmp_path.glob("*.json"))


async def test_a_consent_reply_nobody_answered_is_not_scored(monkeypatch, tmp_path):
    once = APIConnectOptions(max_retry=0)
    monkeypatch.setattr(typed_call, "PATIENT", once)
    Script(monkeypatch, [[loses("")]], [])
    with pytest.raises(RuntimeError, match="never answered"):
        await running.try_consent("REPLY-07", NO, tmp_path)


def test_a_test_that_could_not_be_run_is_printed_with_its_reason(
    monkeypatch, tmp_path, capsys
):
    def refuse(job: Job, folder: object) -> None:
        raise RuntimeError("Your credit balance is too low")

    monkeypatch.setattr(running, "TRANSCRIPTS", tmp_path)
    monkeypatch.setattr(running, "run_one", refuse)
    monkeypatch.setattr(
        running, "ProcessPoolExecutor", lambda most, **_: ThreadPoolExecutor(most)
    )
    running.run([Job(name="TST-1", test=BOOKED)])
    said = capsys.readouterr().out
    assert "TST-1     couldn't be run: Your credit balance is too low" in said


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
