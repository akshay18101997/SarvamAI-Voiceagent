"""The database of what calls produce. The bank's own records stay in data/."""

import os
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

DEFAULT_PATH = Path(__file__).parent / "india_bharat.db"

# AUTOINCREMENT keeps a deleted application's reference from being given out again.
# Every time is saved as text in India time, such as 2027-01-11T10:00:00+05:30.
TABLES = """
BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS calls (
    call_id TEXT PRIMARY KEY,
    visitor TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('waiting', 'in_progress', 'ended')),
    card_id TEXT,
    outcome TEXT,
    created_at TEXT NOT NULL,
    started_at TEXT,
    ended_at TEXT
) STRICT;

CREATE TABLE IF NOT EXISTS turns (
    turn_id INTEGER PRIMARY KEY,
    call_id TEXT NOT NULL REFERENCES calls,
    speaker TEXT NOT NULL CHECK (speaker IN ('caller', 'lakshmi')),
    text TEXT NOT NULL,
    wait_seconds REAL,
    said_at TEXT NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS eligibility_checks (
    check_id INTEGER PRIMARY KEY,
    call_id TEXT NOT NULL REFERENCES calls,
    customer TEXT NOT NULL,
    result TEXT NOT NULL,
    checked_at TEXT NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS values_worked_out (
    value_id INTEGER PRIMARY KEY,
    call_id TEXT NOT NULL REFERENCES calls,
    value TEXT NOT NULL,
    worked_out_at TEXT NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS words_to_copy (
    call_id TEXT PRIMARY KEY REFERENCES calls,
    words TEXT NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS key_facts_read (
    call_id TEXT NOT NULL REFERENCES calls,
    card_id TEXT NOT NULL,
    read_at TEXT NOT NULL,
    PRIMARY KEY (call_id, card_id)
) STRICT;

CREATE TABLE IF NOT EXISTS applications (
    application_id INTEGER PRIMARY KEY AUTOINCREMENT,
    call_id TEXT NOT NULL UNIQUE REFERENCES calls,
    card_id TEXT NOT NULL,
    full_name TEXT NOT NULL,
    mobile TEXT NOT NULL,
    email TEXT NOT NULL,
    consent_words TEXT NOT NULL,
    consented_at TEXT NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS callbacks (
    callback_id INTEGER PRIMARY KEY AUTOINCREMENT,
    call_id TEXT NOT NULL UNIQUE REFERENCES calls,
    full_name TEXT NOT NULL,
    mobile TEXT NOT NULL,
    starts_at TEXT NOT NULL,
    topic TEXT NOT NULL,
    consent_words TEXT NOT NULL,
    consented_at TEXT NOT NULL
) STRICT;

COMMIT;
"""


def connect() -> sqlite3.Connection:
    """Open the database, and create its tables the first time."""
    database = sqlite3.connect(os.getenv("INDIA_BHARAT_DB") or DEFAULT_PATH)
    database.row_factory = sqlite3.Row
    database.execute("PRAGMA foreign_keys = ON")
    # Without this, a number hidden after it was saved could still be in the file.
    database.execute("PRAGMA secure_delete = ON")
    database.executescript(TABLES)
    return database


@contextmanager
def transaction() -> Iterator[sqlite3.Connection]:
    """Open the database for one request, and save everything it does or nothing.

    IMMEDIATE makes requests that arrive together take turns, so two can't both see
    the last free line.
    """
    with closing(connect()) as database, database:
        database.execute("BEGIN IMMEDIATE")
        yield database
