"""Check when things can be saved, and how a call's outcome is chosen."""

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.tests.line import APPLICATION, ASHA, CALLBACK, LAKSHMI, Line, ring

client = TestClient(app)


def test_ending_twice_is_harmless():
    line = Line()
    assert line.lakshmi("end", outcome="not_interested").status_code == 204
    first = line.record()
    assert line.lakshmi("end", outcome="callback").status_code == 204
    assert line.lakshmi("end", outcome=None).status_code == 204
    assert line.record() == first
    assert first["outcome"] == "not_interested"


SAVES = {
    "turns": {"place": 3, "speaker": "caller", "text": "Hello", "wait_seconds": None},
    "card": {"card_id": "IB-STEADY"},
    "details": {"full_name": "Asha Menon", "mobile": "9800000101", "email": None},
    "eligibility": ASHA,
    "key-facts": {"card_id": "IB-VOYAGER"},
    "application": APPLICATION,
    "callback": CALLBACK,
}


@pytest.mark.parametrize("action", ["start", *SAVES])
def test_nothing_is_saved_after_a_call_ends(action):
    line = Line()
    line.ready_for("IB-VOYAGER")
    line.lakshmi("end", outcome="stopped")
    before = line.record()
    response = line.lakshmi(action, **SAVES.get(action, {}))
    assert response.status_code == 409
    assert "This call has ended" in response.json()["detail"]
    assert line.record() == before


@pytest.mark.parametrize("action", SAVES)
def test_nothing_is_saved_before_a_call_starts(action):
    call_id = ring().json()["call_id"]
    path = f"/api/calls/{call_id}/{action}"
    response = client.post(path, json=SAVES[action], headers=LAKSHMI)
    assert response.status_code == 409
    assert "hasn't started" in response.json()["detail"]


@pytest.mark.parametrize("claimed", [None, "application", "callback"])
def test_a_hang_up_gets_the_outcome_that_was_saved(claimed):
    nothing, booked, applied, both = (Line(f"203.0.113.{n}") for n in range(4))
    for line in [booked, both]:
        line.save("callback", **CALLBACK)
    for line in [applied, both]:
        line.ready_for("IB-VOYAGER")
        line.agree_to(APPLICATION)
        line.save("application", **APPLICATION)
    outcomes = []
    for line in [nothing, booked, applied, both]:
        line.lakshmi("end", outcome=claimed)
        outcomes.append(line.record()["outcome"])
    assert outcomes == ["no_outcome", "callback", "application", "application"]


def test_the_caller_is_told_when_a_call_breaks_down():
    broken, ordinary = Line("203.0.113.1"), Line("203.0.113.2")
    broken.lakshmi("eligibility", **{**ASHA, "monthly_income": 1})
    assert broken.page()["broke_down"] is False
    broken.lakshmi("end", outcome="broke_down")
    ordinary.lakshmi("end", outcome=None)
    assert broken.page()["broke_down"] is True
    assert ordinary.page()["broke_down"] is False


@pytest.mark.parametrize(
    "claimed", ["stopped", "not_interested", "question_answered", "broke_down"]
)
def test_what_was_saved_counts_for_more_than_what_lakshmi_says(claimed):
    line = Line()
    line.save("callback", **CALLBACK)
    line.lakshmi("end", outcome=claimed)
    assert line.record()["outcome"] == "callback"


@pytest.mark.parametrize("claimed", [None, "stopped", "question_answered", "callback"])
def test_a_call_where_no_card_is_likely_counts_as_not_eligible(claimed):
    line = Line()
    line.lakshmi("eligibility", **{**ASHA, "monthly_income": 1000})
    line.lakshmi("end", outcome=claimed)
    assert line.record()["outcome"] == "not_eligible"


@pytest.mark.parametrize("claimed", [None, "stopped", "not_eligible"])
@pytest.mark.parametrize(
    ("age", "outcome"), [(20, "stopped"), (21, None), (66, "not_eligible")]
)
def test_a_call_with_someone_too_young_counts_as_stopped(age, outcome, claimed):
    line = Line()
    line.lakshmi("eligibility", **{**ASHA, "age": age})
    line.lakshmi("end", outcome=claimed)
    assert line.record()["outcome"] == (outcome or claimed or "no_outcome")


def test_only_the_last_check_decides_whether_someone_is_eligible():
    line = Line()
    line.lakshmi("eligibility", **{**ASHA, "monthly_income": 1000})
    line.lakshmi("eligibility", **ASHA)
    line.lakshmi("end", outcome="not_interested")
    assert line.record()["outcome"] == "not_interested"


def test_a_callback_counts_even_when_no_card_is_likely():
    line = Line()
    line.lakshmi("eligibility", **{**ASHA, "monthly_income": 1000})
    line.save("callback", **CALLBACK)
    line.lakshmi("end", outcome="callback")
    assert line.record()["outcome"] == "callback"
