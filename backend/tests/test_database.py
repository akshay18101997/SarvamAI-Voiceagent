"""Check the database of what calls produce."""

import sqlite3
from contextlib import closing

import pytest

from backend import database


@pytest.fixture(autouse=True)
def own_database(monkeypatch, tmp_path):
    monkeypatch.setenv("INDIA_BHARAT_DB", str(tmp_path / "test.db"))


def test_it_holds_only_what_calls_produce():
    with closing(database.connect()) as db:
        tables = db.execute("SELECT name FROM sqlite_schema WHERE type = 'table'")
        assert {table["name"] for table in tables} == {
            "calls",
            "turns",
            "eligibility_checks",
            "key_facts_read",
            "applications",
            "callbacks",
        }


def test_what_was_saved_is_there_when_it_opens_again():
    at = "2027-01-11T10:00:00+05:30"
    with closing(database.connect()) as db, db:
        db.execute(
            "INSERT INTO calls (call_id, visitor, status, created_at) "
            "VALUES ('call', 'visitor', 'waiting', ?)",
            [at],
        )
    with closing(database.connect()) as db:
        assert db.execute("SELECT created_at FROM calls").fetchone()["created_at"] == at


def test_nothing_is_saved_for_a_call_that_does_not_exist():
    with (
        closing(database.connect()) as db,
        pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"),
    ):
        db.execute("INSERT INTO key_facts_read VALUES ('none', 'IB-STEADY', 'now')")
