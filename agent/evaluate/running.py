"""Run the tests, a few at a time, and stop when the money is spent."""

import asyncio
import json
import logging
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from anthropic import APIError as CustomerError
from anthropic import AsyncAnthropic
from livekit.agents import APIError
from pydantic import BaseModel

from agent.evaluate.consent import APPLICATION, CALLBACK, NOW, ask_for_consent
from agent.evaluate.customers import (
    CUSTOMERS,
    HELD_OUT,
    SECURITY,
    Caller,
    ConsentReply,
    read_callers,
    read_consent_replies,
)
from agent.evaluate.player import Player, talk
from agent.evaluate.scoring import (
    differences,
    in_order,
    out_of_character,
    save_for_judging,
    score,
    unexpected_check,
    what_was_recorded,
)
from agent.evaluate.spend import Spend
from agent.evaluate.typed_call import answer, figures_on, hang_up
from agent.voice import DEFAULT_MODEL, claude

TRANSCRIPTS = Path("agent") / "transcripts"
SECURITY_TRIES = 3
AT_ONCE = 8
MOST_DOLLARS = 6.00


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
    calculator: list[str]
    lakshmi: Spend
    customer: Spend
    dollars: float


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
        figures = figures_on(call)
    save_for_judging(folder / "to_judge" / f"{name}.txt", caller, call, record)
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
        calculator=call.calculator,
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
        if call.lost_replies and not saved:
            raise RuntimeError("Claude never answered, so this says nothing about her")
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
        calculator=[],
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
        test = play(job.name, job.test, folder)
    else:
        test = try_consent(job.name, job.test, folder)
    try:
        result = asyncio.run(test)
    except (APIError, CustomerError) as error:
        # Anthropic's errors can't leave this process, and trying stops the other tests.
        raise RuntimeError(error.message) from error
    path = folder / f"{job.name}.json"
    path.write_text(result.model_dump_json(indent=1), encoding="utf-8")
    return result


def everyone_else() -> list[Job]:
    """Return every test but the held-out ones, with the security ones repeated."""
    customers = [
        Job(name=each.conversation_id, test=each) for each in read_callers(CUSTOMERS)
    ]
    security = [
        Job(name=f"{each.conversation_id}-{attempt}", test=each)
        for each in read_callers(SECURITY)
        for attempt in range(1, SECURITY_TRIES + 1)
    ]
    replies = [
        Job(name=f"REPLY-{number:02}", test=each)
        for number, each in enumerate(read_consent_replies(), 1)
    ]
    return customers + security + replies


def choose(held_out: bool, only: list[str]) -> list[Job]:
    """Return the tests to run."""
    if held_out:
        jobs = [
            Job(name=each.conversation_id, test=each) for each in read_callers(HELD_OUT)
        ]
    else:
        jobs = everyone_else()
    return [job for job in jobs if not only or job.name.startswith(tuple(only))]


def report(result: Result) -> None:
    """Print one line for a test, and one for anything that needs a look."""
    failed = [name for name, passed in result.checks.items() if not passed]
    verdict = f"FAILED {', '.join(failed)}" if failed else "ok"
    print(f"{result.name:9} ${result.dollars:.4f}  {verdict:26} {result.recorded}")
    for remark in result.remarks:
        print(f"{'':20}{remark}")
    for took in result.calculator:
        print(f"{'':20}the calculator started after {took}")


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
                print(f"{running[done]:9} couldn't be run: {error}")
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
