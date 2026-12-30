"""Check how many calls there can be."""

import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.tests.line import LAKSHMI, Line, ring

client = TestClient(app)


def test_the_sixth_call_at_once_is_told_the_line_is_busy():
    lines = [ring(f"203.0.113.{number}").json() for number in range(5)]
    sixth = ring("203.0.113.9")
    assert sixth.status_code == 429
    assert "lines are busy" in sixth.json()["detail"]
    path = f"/api/calls/{lines[0]['call_id']}/end"
    client.post(path, json={"outcome": "stopped"}, headers=LAKSHMI)
    assert ring("203.0.113.9").status_code == 200


def test_a_visitors_twenty_first_call_in_an_hour_is_refused(monkeypatch):
    for _ in range(20):
        Line().lakshmi("end", outcome="question_answered")
    refused = ring()
    assert refused.status_code == 429
    assert "20 calls in the past hour" in refused.json()["detail"]
    assert ring("203.0.113.2").status_code == 200
    monkeypatch.setenv("INDIA_BHARAT_NOW", "2027-01-11T10:59:59+05:30")
    assert ring().status_code == 429
    monkeypatch.setenv("INDIA_BHARAT_NOW", "2027-01-11T11:00:00+05:30")
    assert ring().status_code == 200


def test_a_call_that_never_started_stops_counting_after_two_minutes(monkeypatch):
    for number in range(5):
        ring(f"203.0.113.{number}")
    monkeypatch.setenv("INDIA_BHARAT_NOW", "2027-01-11T10:01:59+05:30")
    assert ring("203.0.113.9").status_code == 429
    monkeypatch.setenv("INDIA_BHARAT_NOW", "2027-01-11T10:02:00+05:30")
    assert ring("203.0.113.9").status_code == 200


def test_a_call_that_crashed_stops_counting_after_ten_minutes(monkeypatch):
    lines = [Line(f"203.0.113.{number}") for number in range(5)]
    monkeypatch.setenv("INDIA_BHARAT_NOW", "2027-01-11T10:09:59+05:30")
    assert ring("203.0.113.9").status_code == 429
    monkeypatch.setenv("INDIA_BHARAT_NOW", "2027-01-11T10:10:00+05:30")
    assert ring("203.0.113.9").status_code == 200
    record = lines[0].record()
    assert (record["status"], record["outcome"]) == ("ended", "no_outcome")
    assert record["ended_at"] == "2027-01-11T10:10:00+05:30"


@pytest.mark.parametrize(
    ("made_already", "same_visitor", "accepted"),
    [(0, False, 5), (0, True, 5), (18, True, 2)],
)
def test_the_limits_hold_when_calls_arrive_together(
    made_already, same_visitor, accepted
):
    for _ in range(made_already):
        Line("203.0.113.1").lakshmi("end", outcome="question_answered")
    visitors = [f"203.0.113.{1 if same_visitor else n}" for n in range(20)]
    with ThreadPoolExecutor(20) as pool:
        codes = [response.status_code for response in pool.map(ring, visitors)]
    assert sorted(codes) == [200] * accepted + [429] * (20 - accepted)


def test_the_database_never_holds_an_address():
    ring("203.0.113.77")
    saved = Path(os.environ["INDIA_BHARAT_DB"]).read_bytes()
    assert b"203.0.113.77" not in saved
