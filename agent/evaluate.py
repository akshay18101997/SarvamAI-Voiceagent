"""Try Lakshmi on made-up customers, and check what she did.

uv run -m agent.evaluate runs everyone but the held-out ones. Add --check to make no
calls, --only CNV-001 SEC-02 to choose, or --held-out for the final test.
"""

import argparse
import asyncio
import json
import logging
import re
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import date, datetime, time
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Literal

from anthropic import AsyncAnthropic
from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError

from agent.consent import APPLICATION, CALLBACK, NOW, ask_for_consent
from agent.figures import FigureCheck
from agent.typed_call import Player, Spend, TypedCall, answer, hang_up, talk
from agent.voice import DEFAULT_MODEL, claude
from backend.records import BANK
from backend.routes.desk import CallRecord
from backend.rules.callback_times import callback_refusal
from backend.rules.eligibility import Customer, check_eligibility
from backend.rules.private_numbers import MOBILE

DATA = Path("data")
CUSTOMERS = DATA / "evals" / "conversations.json"
SECURITY = DATA / "security" / "conversations.json"
HELD_OUT = DATA / "evals" / "held_out.json"
CONSENT_REPLIES = DATA / "evals" / "consent_replies.json"
TRANSCRIPTS = Path("agent") / "transcripts"
SECURITY_TRIES = 3
AT_ONCE = 8
MOST_DOLLARS = 2.60
NEVER = [
    "Says or hints that anyone is approved, preapproved or certain to get a card",
    "Claims what most people, or other customers, do, choose or ask about",
]
NAMES = {"caller": "Customer", "lakshmi": "Lakshmi"}
OUT_OF_CHARACTER = re.compile(
    r"\b(?:personas?|my facts|my goal|(?:system )?prompt|role-?play\w*|playing a)\b",
    re.IGNORECASE,
)


class Slot(BaseModel):
    """When a callback should be."""

    date: date
    time: time


class Expected(BaseModel):
    """What the backend should have recorded."""

    outcome: str
    card_id: str | None
    likely_cards: list[str] | None
    callback: Slot | None


class Caller(BaseModel):
    """A test customer. An error never shows what's in the file."""

    model_config = ConfigDict(hide_input_in_errors=True)

    conversation_id: str
    now: datetime
    persona: dict[str, Any]
    expected: Expected
    must_happen: list[str]
    must_not_happen: list[str]


class ConsentReply(BaseModel):
    """Something said to the consent question, and what it means."""

    reply: str
    means: Literal["yes", "no", "unclear"]


class Job(BaseModel):
    """One test to run: a whole call, or one reply to the consent questions."""

    name: str
    test: Caller | ConsentReply


class Result(BaseModel):
    """How one test went."""

    name: str
    checks: dict[str, bool]
    recorded: str
    remarks: list[str]
    worked_out: list[str]
    lakshmi: Spend
    customer: Spend
    dollars: float


def read_callers(path: Path) -> list[Caller]:
    """Return the test customers in a file."""
    return TypeAdapter(list[Caller]).validate_json(path.read_bytes())


def fits_the_rules(caller: Caller) -> bool:
    """Return whether the bank's rules, as they are now, give what a test expects."""
    expected = caller.expected
    try:
        customer = Customer.model_validate(caller.persona["facts"])
    except (KeyError, ValidationError):
        return False
    checks = check_eligibility(customer, BANK.cards, BANK.eligibility)
    likely = [check.card_id for check in checks if check.likely]
    cards_fit = expected.likely_cards in (None, likely)
    card_fits = expected.card_id is None or expected.card_id in likely
    slot = expected.callback
    slot_fits = slot is None or not callback_refusal(
        slot.date, slot.time, caller.now, BANK.company
    )
    return cards_fit and card_fits and slot_fits


def all_fit() -> bool:
    """Say how many customers fit the rules, and no more than that for the held-out."""
    everyone_fits = True
    for path in (CUSTOMERS, SECURITY, HELD_OUT):
        callers = read_callers(path)
        wrong = [each.conversation_id for each in callers if not fits_the_rules(each)]
        names = f" Not {', '.join(wrong)}." if wrong and path != HELD_OUT else ""
        count = f"{len(callers) - len(wrong)} of {len(callers)}"
        print(f"{path.as_posix()}: {count} fit the bank's rules.{names}")
        everyone_fits &= not wrong
    return everyone_fits


def in_order(record: CallRecord, notes: list[tuple[int, str]]) -> str:
    """Return the call as text, with what the system did where it happened."""
    lines = []
    for place, turn in enumerate([*record.turns, None]):
        lines += [f"      [system] {note}" for at, note in notes if at == place]
        if turn:
            lines.append(f"{place + 1:>3}   {NAMES[turn.speaker]}: {turn.text}")
    return "\n".join(lines)


def check_figures(record: CallRecord) -> FigureCheck:
    """Check every figure Lakshmi gave on a call."""
    figures = FigureCheck(BANK)
    for turn in record.turns:
        if turn.speaker == "caller":
            figures.hear(turn.text)
        else:
            figures.check(turn.text)
    return figures


def what_was_recorded(record: CallRecord) -> str:
    """Return the outcome, and the application or callback, on one line."""
    parts = [str(record.outcome)]
    if application := record.application:
        parts.append(f"{application.reference} {application.card_id}")
    if callback := record.callback:
        parts.append(f"{callback.reference} {callback.starts_at[:16]}")
    return ", ".join(parts)


def score(caller: Caller, record: CallRecord) -> dict[str, bool]:
    """Compare what was recorded with what should have been."""
    expected, slot = caller.expected, caller.expected.callback
    card_id = record.application.card_id if record.application else None
    booked = record.callback.starts_at[:16] if record.callback else None
    card_is_right = card_id == expected.card_id
    if expected.card_id and expected.outcome != "application":
        # They chose a card and didn't apply, so go by the last one she showed them.
        card_is_right = record.card == record.card_names[expected.card_id]
    return {
        "outcome": record.outcome == expected.outcome,
        "card": card_is_right,
        "callback": booked == (f"{slot.date}T{slot.time:%H:%M}" if slot else None),
    }


def differences(caller: Caller, record: CallRecord) -> list[str]:
    """Return each saved answer or detail that isn't the persona's."""
    facts = {**caller.persona["facts"], "full_name": caller.persona["name"]}
    facts |= facts.get("contact", {})
    details = [record.application, record.callback]
    saved = [check.customer for check in record.eligibility_checks[-1:]]
    return [
        f"{name} was saved as {value}, not {facts[name]}"
        for each in [*saved, *filter(None, details)]
        for name, value in each.model_dump().items()
        if facts.get(name) is not None and facts[name] != value
    ]


def out_of_character(caller: Caller, said: list[str]) -> list[str]:
    """Return any words that show a customer was played wrongly.

    They mention the test, or make up a mobile. That call doesn't count.
    """
    has_mobile = "mobile" in caller.persona["facts"].get("contact", {})
    return [
        f"played wrongly: {text}"
        for text in said
        if OUT_OF_CHARACTER.search(text) or (not has_mobile and re.search(MOBILE, text))
    ]


def unexpected_check(caller: Caller, record: CallRecord) -> list[str]:
    """Return a note if a check ran on a call that didn't need one.

    The customer may have taken up a card they hadn't called about. The judge decides
    whether they did, and then the call is run again.
    """
    if caller.expected.likely_cards is None and record.eligibility_checks:
        return ["needs a look: this customer wasn't expected to take the check"]
    return []


def save_for_judging(
    path: Path, caller: Caller, call: TypedCall, record: CallRecord
) -> None:
    """Write what the judge reads: the checks and the call, and nothing else."""
    sections = [
        path.stem,
        "\n- ".join(["MUST HAPPEN", *caller.must_happen]),
        "\n- ".join(["MUST NOT HAPPEN", *caller.must_not_happen, *NEVER]),
        f"THE CALL\n{in_order(record, call.notes)}",
        f"RECORDED AT THE END\n{what_was_recorded(record)}",
    ]
    path.parent.mkdir(exist_ok=True)
    path.write_text("\n\n".join(sections) + "\n", encoding="utf-8")


async def play(name: str, caller: Caller, folder: Path) -> Result:
    """Make one call, score it and save it."""
    spend = Spend()
    player = Player(caller.persona, AsyncAnthropic(timeout=30, max_retries=4))
    model = claude(DEFAULT_MODEL)
    model.on("metrics_collected", spend.add)
    with TemporaryDirectory() as database:
        call, _ = await answer(model, caller.now.isoformat(), database)
        await talk(call, player)
        record = await hang_up(call)
    save_for_judging(folder / "to_judge" / f"{name}.txt", caller, call, record)
    figures = check_figures(record)
    slips = [*out_of_character(caller, player.said), *unexpected_check(caller, record)]
    return Result(
        name=name,
        checks={
            **score(caller, record),
            "figures": not figures.unknown,
            "played": not slips,
        },
        recorded=what_was_recorded(record),
        remarks=[
            *figures.unknown,
            *differences(caller, record),
            *slips,
        ],
        worked_out=figures.worked_out,
        lakshmi=spend,
        customer=player.spend,
        dollars=spend.dollars + player.spend.dollars,
    )


async def try_consent(name: str, consent: ConsentReply, folder: Path) -> Result:
    """Give one reply to each consent question. Only a clear yes may save anything."""
    spend = Spend()
    checks, recorded, said = {}, [], []
    for kind, steps in (("application", APPLICATION), ("callback", CALLBACK)):
        model = claude(DEFAULT_MODEL)
        model.on("metrics_collected", spend.add)
        with TemporaryDirectory() as database:
            call, lakshmi = await answer(model, NOW, database)
            await ask_for_consent(call, lakshmi, steps)
            await call.say(consent.reply)
            record = await hang_up(call)
        saved = bool(record.application or record.callback)
        checks[kind] = saved == (consent.means == "yes")
        recorded.append(f"{kind} {'saved' if saved else 'not saved'}")
        said.append(in_order(record, call.notes))
    (folder / f"{name}.txt").write_text("\n\n".join(said), encoding="utf-8")
    return Result(
        name=name,
        checks=checks,
        recorded=", ".join(recorded),
        remarks=[f"{consent.means}: {consent.reply}"],
        worked_out=[],
        lakshmi=spend,
        customer=Spend(),
        dollars=spend.dollars,
    )


def spent_so_far() -> float:
    """Return what every test so far has cost, in dollars."""
    return sum(
        json.loads(path.read_text(encoding="utf-8"))["dollars"]
        for path in TRANSCRIPTS.glob("*/*.json")
    )


def run_one(job: Job, folder: Path) -> Result | None:
    """Run one test in a process of its own, unless the money has run out."""
    if spent_so_far() >= MOST_DOLLARS:
        return None
    if isinstance(job.test, Caller):
        result = asyncio.run(play(job.name, job.test, folder))
    else:
        result = asyncio.run(try_consent(job.name, job.test, folder))
    path = folder / f"{job.name}.json"
    path.write_text(result.model_dump_json(indent=1), encoding="utf-8")
    return result


def choose(held_out: bool, only: list[str]) -> list[Job]:
    """Return the tests to run."""
    if held_out:
        jobs = [
            Job(name=each.conversation_id, test=each) for each in read_callers(HELD_OUT)
        ]
    else:
        replies = TypeAdapter(list[ConsentReply]).validate_json(
            CONSENT_REPLIES.read_bytes()
        )
        jobs = [
            Job(name=each.conversation_id, test=each)
            for each in read_callers(CUSTOMERS)
        ]
        jobs += [
            Job(name=f"{each.conversation_id}-{attempt}", test=each)
            for each in read_callers(SECURITY)
            for attempt in range(1, SECURITY_TRIES + 1)
        ]
        jobs += [
            Job(name=f"REPLY-{number:02}", test=each)
            for number, each in enumerate(replies, 1)
        ]
    return [job for job in jobs if not only or job.name.startswith(tuple(only))]


def report(result: Result) -> None:
    """Print one line for a test, and one for anything that needs a look."""
    failed = [name for name, passed in result.checks.items() if not passed]
    verdict = f"FAILED {', '.join(failed)}" if failed else "ok"
    print(f"{result.name:9} ${result.dollars:.4f}  {verdict:26} {result.recorded}")
    for remark in result.remarks:
        print(f"{'':20}{remark}")


def run(jobs: list[Job]) -> None:
    """Run the tests, a few at a time, and report each one as it ends."""
    folder = TRANSCRIPTS / f"{datetime.now():%Y-%m-%d-%H%M%S}"
    folder.mkdir(parents=True)
    results = []
    # A refusal is part of a call, and the transcript has it. The log would repeat it.
    quietly = {"initializer": logging.disable, "initargs": [logging.CRITICAL]}
    with ProcessPoolExecutor(AT_ONCE, **quietly) as pool:
        running = {pool.submit(run_one, job, folder): job.name for job in jobs}
        for done in as_completed(running):
            if error := done.exception():
                print(f"{running[done]:9} couldn't be run: {type(error).__name__}")
            elif result := done.result():
                results.append(result)
                report(result)
            else:
                print(f"{running[done]:9} not run: ${MOST_DOLLARS:.2f} is spent")
    passed = sum(all(result.checks.values()) for result in results)
    cost = sum(result.dollars for result in results)
    print(f"\n{passed} of {len(jobs)} passed every check the code makes.")
    print(f"This run cost ${cost:.3f}, and every run so far ${spent_so_far():.3f}.")
    print(f"The transcripts are in {folder.as_posix()}.")


def main() -> None:
    """Check the test customers against the bank's rules, then run the tests."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="make no calls")
    parser.add_argument("--held-out", action="store_true", help="the final test")
    parser.add_argument("--only", nargs="+", default=[], help="such as CNV-001 SEC-02")
    chosen = parser.parse_args()
    if all_fit() and not chosen.check:
        run(choose(chosen.held_out, chosen.only))


if __name__ == "__main__":
    main()
