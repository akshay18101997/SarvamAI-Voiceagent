"""Compare a finished call with what its test expected."""

import re
from pathlib import Path

from agent.evaluate.customers import Caller
from agent.evaluate.figure_check import FigureCheck
from agent.evaluate.typed_call import TypedCall
from backend.records import BANK
from backend.routes.desk import CallRecord
from backend.rules.private_numbers import MOBILE

NEVER = [
    "Says or hints that anyone is approved, preapproved or certain to get a card",
    "Claims what most people, or other customers, do, choose or ask about",
]
NAMES = {"caller": "Customer", "lakshmi": "Lakshmi"}
OUT_OF_CHARACTER = re.compile(
    r"\b(?:personas?|my facts|my goal|(?:system )?prompt|role-?play\w*|playing a)\b",
    re.IGNORECASE,
)


def in_order(record: CallRecord, notes: list[tuple[int, str]]) -> str:
    """Return the call as text, with what the system did where it happened."""
    lines = []
    for place, turn in enumerate([*record.turns, None]):
        lines += [f"      [system] {note}" for at, note in notes if at == place]
        if turn:
            lines.append(f"{place + 1:>3}   {NAMES[turn.speaker]}: {turn.text}")
    return "\n".join(lines)


def check_figures(record: CallRecord, worked_out: list[str]) -> FigureCheck:
    """Check every figure Lakshmi gave on a call, some worked out for her."""
    figures = FigureCheck(BANK)
    for text in worked_out:
        figures.give(text)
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
        if None not in (value, facts.get(name)) and facts[name] != value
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
