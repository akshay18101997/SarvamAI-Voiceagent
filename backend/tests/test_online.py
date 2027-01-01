"""Check what keeps the public site safe: its limits, its switch and its logs."""

import asyncio
import datetime as dt
from contextlib import closing
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from backend import database, keys, main
from backend.calls import limits
from backend.calls.ending import SAVED_ON_A_CALL, delete_old_calls
from backend.main import app
from backend.records import BANK
from backend.routes import caller
from backend.tests.line import APPLICATION, CALLBACK, TEAM, Line, ring
from backend.visitors import one_household

client = TestClient(app)
REAL = "CF-Connecting-IP"


def ring_from(address: str, **headers: str) -> int:
    """Ask for a call through the host's servers, and return the answer's status."""
    sent = {
        REAL: address,
        **{name.replace("_", "-"): headers[name] for name in headers},
    }
    through_the_host = TestClient(app, client=("10.0.0.1", 50000))
    return through_the_host.post("/api/calls", headers=sent).status_code


@pytest.fixture
def any_number_at_once(monkeypatch):
    """Let any number of calls run at once."""
    calls = BANK.company.calls.model_copy(update={"max_at_once": 1000})
    company = BANK.company.model_copy(update={"calls": calls})
    monkeypatch.setattr(limits, "BANK", replace(BANK, company=company))


@pytest.fixture
def online(monkeypatch):
    """Take visitors' addresses from the header the host puts them in."""
    monkeypatch.setenv("VISITOR_HEADER", REAL)


@pytest.mark.usefixtures("any_number_at_once", "online")
def test_each_visitor_has_their_own_limit_behind_the_host():
    answers = [ring_from("203.0.113.1") for _ in range(21)]
    assert answers == [200] * 20 + [429]
    assert ring_from("203.0.113.2") == 200


@pytest.mark.usefixtures("any_number_at_once", "online")
def test_a_made_up_address_does_not_get_round_the_limit():
    for call in range(20):
        ring_from("203.0.113.1", X_Forwarded_For=f"198.51.100.{call}")
    faked = {"X_Forwarded_For": "198.51.100.99", "True_Client_IP": "198.51.100.99"}
    assert ring_from("203.0.113.1", **faked) == 429


@pytest.mark.usefixtures("any_number_at_once")
def test_the_header_means_nothing_unless_a_host_sets_it():
    answers = [ring_from(f"198.51.100.{call}") for call in range(21)]
    assert answers[-1] == 429


def test_one_household_counts_as_one_visitor():
    assert one_household("2001:db8:1:2::3") == one_household("2001:db8:1:2:ffff::9")
    assert one_household("2001:db8:1:2::3") != one_household("2001:db8:1:3::3")
    assert one_household("203.0.113.1") == "203.0.113.1"
    assert one_household("testclient") == "testclient"


@pytest.mark.usefixtures("any_number_at_once")
def test_there_is_a_limit_for_the_whole_day(monkeypatch):
    for call in range(30):
        assert ring(f"203.0.113.{call}").status_code == 200
    refused = ring("203.0.113.99")
    assert refused.status_code == 429
    assert "tomorrow" in refused.json()["detail"]
    monkeypatch.setenv("INDIA_BHARAT_NOW", "2027-01-11T23:59:00+05:30")
    assert ring("203.0.113.99").status_code == 429
    monkeypatch.setenv("INDIA_BHARAT_NOW", "2027-01-12T00:00:00+05:30")
    assert ring("203.0.113.99").status_code == 200


@pytest.mark.parametrize("value", ["off", "OFF", " off "])
def test_calls_can_be_switched_off(monkeypatch, value):
    line = Line()
    monkeypatch.setenv("CALLS", value)
    refused = ring()
    assert refused.status_code == 503
    assert "switched off" in refused.json()["detail"]
    line.said("The call that's already running goes on.")
    monkeypatch.setenv("CALLS", "on")
    assert ring().status_code == 200


def knock(passcode: str, visitor: str = "203.0.113.1") -> int:
    """Try a passcode, and return the answer's status."""
    door = TestClient(app, client=(visitor, 50000))
    headers = {"X-Desk-Passcode": passcode} if passcode else {}
    return door.get("/api/desk/calls", headers=headers).status_code


@pytest.fixture
def clock(monkeypatch):
    """Return a clock that moves only when a test moves it."""
    now = [1000.0]
    monkeypatch.setattr(keys, "monotonic", lambda: now[0])
    return now


def test_wrong_passcodes_are_slowed_down_more_each_time(clock):
    right = TEAM["X-Desk-Passcode"]
    assert [knock("a guess") for _ in range(6)] == [401] * 5 + [429]
    assert knock(right) == 429
    assert knock(right, visitor="203.0.113.2") == 200
    clock[0] += 31
    assert knock("a guess") == 401
    clock[0] += 31
    assert knock(right) == 429
    clock[0] += 31
    assert knock(right) == 200
    assert [knock("a guess") for _ in range(5)] == [401] * 5


def test_the_wait_is_never_longer_than_a_quarter_of_an_hour(clock):
    for _ in range(20):
        knock("a guess")
        clock[0] += 15 * 60 + 1
    assert knock(TEAM["X-Desk-Passcode"]) == 200


def test_opening_the_page_without_a_passcode_is_not_a_guess(clock):
    assert [knock("") for _ in range(20)] == [401] * 20
    assert knock(TEAM["X-Desk-Passcode"]) == 200


def test_visitors_who_gave_up_are_forgotten(clock):
    knock("a guess", visitor="203.0.113.1")
    clock[0] += 16 * 60
    knock("a guess", visitor="203.0.113.2")
    assert len(keys.WRONG) == 1


def rows(table: str) -> int:
    """Count what's in a table, without anything tidying up first."""
    with closing(database.connect()) as db:
        [count] = db.execute(f"SELECT count(*) FROM {table}").fetchone()  # noqa: S608
        return count


def test_everything_about_a_call_is_deleted_after_seven_days(monkeypatch):
    old = Line()
    old.ready_for("IB-VOYAGER")
    old.save("application", **APPLICATION)
    old.agree_to(CALLBACK)
    old.save("callback", **CALLBACK)
    assert rows("callbacks") == 1
    old.lakshmi("end", outcome=None)
    made = dt.datetime.fromisoformat("2027-01-11T10:00:00+05:30")
    week = dt.timedelta(days=7)
    monkeypatch.setenv(
        "INDIA_BHARAT_NOW", (made + week - dt.timedelta(minutes=1)).isoformat()
    )
    delete_old_calls()
    assert rows("calls") == rows("applications") == 1
    monkeypatch.setenv("INDIA_BHARAT_NOW", (made + week).isoformat())
    delete_old_calls()
    for table in ["calls", *SAVED_ON_A_CALL]:
        assert rows(table) == 0
    new = Line()
    new.ready_for("IB-VOYAGER")
    saved = new.save("application", **APPLICATION).json()
    assert saved["reference"] == "APP-0002"


def test_old_calls_are_deleted_as_the_backend_starts(monkeypatch):
    Line()
    monkeypatch.setenv("INDIA_BHARAT_NOW", "2027-01-20T10:00:00+05:30")
    with TestClient(app) as running:
        for _ in range(50):
            running.get("/api/health")
            if not rows("calls"):
                break
    assert rows("calls") == 0


def test_the_backend_runs_without_exchange_rates(caplog):
    with TestClient(app) as running:
        for _ in range(50):
            assert running.get("/api/health").status_code == 200
            if "exchange rates" in caplog.text:
                break
    assert "there are no new exchange rates: URLError" in caplog.text


async def test_a_job_that_fails_is_tried_again_in_a_minute(monkeypatch):
    waits = []
    outcomes = iter([OSError("slow"), None])

    def job() -> None:
        if outcome := next(outcomes):
            raise outcome

    async def sleep(seconds: float) -> None:
        waits.append(seconds)
        if len(waits) == 2:
            raise asyncio.CancelledError

    monkeypatch.setattr(main.asyncio, "sleep", sleep)
    with pytest.raises(asyncio.CancelledError):
        await main.every_hour(job, "it failed")
    assert waits == [60, 60 * 60]


def test_search_engines_are_asked_not_to_list_the_site():
    for path in ["/api/health", "/nothing-here"]:
        assert "noindex" in client.get(path).headers["X-Robots-Tag"]


def test_the_api_has_no_public_pages_of_its_own():
    assert client.get("/docs").status_code == 404
    assert client.get("/redoc").status_code == 404


def test_an_error_does_not_put_a_customer_in_the_log(monkeypatch, caplog):
    said = "Asha Menon, 98000 00101, from 203.0.113.1"

    def fail(*_: object) -> None:
        raise RuntimeError(said)

    monkeypatch.setattr(caller, "add_call", fail)
    failed = ring()
    assert failed.status_code == 500
    assert "Asha" not in failed.text
    assert "RuntimeError" in caplog.text
    for private in ["Asha", "98000", "203.0.113"]:
        assert private not in caplog.text
