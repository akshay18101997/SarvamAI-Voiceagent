"""Check that the test callers are in India."""

import json
import re
from datetime import datetime, timedelta
from pathlib import Path

CALLERS = [
    caller
    for name in ["evals", "security"]
    for caller in json.loads(
        Path("data", name, "conversations.json").read_text(encoding="utf-8")
    )
]


def test_callers_ring_in_india_time():
    for caller in CALLERS:
        india = datetime.fromisoformat(caller["now"]).utcoffset()
        assert india == timedelta(hours=5, minutes=30)


def test_callers_have_indian_mobile_numbers():
    contacts = [
        caller["persona"]["facts"].get("contact", {}).get("mobile")
        for caller in CALLERS
    ]
    for mobile in filter(None, contacts):
        assert re.fullmatch(r"\+91 [6-9]\d{4} \d{5}", mobile)
