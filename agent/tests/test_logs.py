"""Check that customers' words stay out of the logs."""

import logging

import hpack
import pytest
from livekit.agents import APIStatusError


def test_the_claude_key_stays_out_of_the_log(caplog):
    with caplog.at_level(logging.DEBUG):
        hpack.Encoder().encode([("x-api-key", "a-made-up-key")])
    assert caplog.text == ""


@pytest.mark.parametrize("name", ["livekit.agents", "livekit.plugins.deepgram"])
def test_livekits_own_log_lines_leave_out_what_was_said(caplog, name):
    said = {"lk.pii.user_input": "My name is Sara.", "language": "en"}
    logging.getLogger(name).warning("skipping user input", extra=said)
    [record] = caplog.records
    assert vars(record)["language"] == "en"
    assert "Sara" not in str(vars(record))


def test_an_errors_words_stay_out_of_the_log(caplog):
    said = "My name is Sara."
    try:
        raise ValueError(said)
    except ValueError:
        logging.getLogger("livekit.agents").exception("a tool failed")
        logging.getLogger("asyncio").error(f"Task failed\ntask: {said}")
    assert "ValueError" in caplog.text
    assert "test_logs.py" in caplog.text
    assert "Sara" not in caplog.text


def test_a_refusal_shows_its_code_and_kind_but_not_its_words(caplog):
    said = "My name is Sara."
    refused = APIStatusError(said, status_code=429, body={"category": "credits"})
    logging.getLogger("livekit.agents").error("the call is closing", exc_info=refused)
    assert "APIStatusError 429 credits" in caplog.text
    assert "Sara" not in caplog.text


def test_a_refusal_with_no_kind_still_shows_its_code(caplog):
    refused = APIStatusError("Sara", status_code=402, body="Sara")
    logging.getLogger("livekit.agents").error("the call is closing", exc_info=refused)
    assert "APIStatusError 402" in caplog.text
    assert "Sara" not in caplog.text
