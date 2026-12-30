"""Check that customers' words stay out of the logs."""

import logging

import hpack


def test_the_claude_key_stays_out_of_the_log(caplog):
    with caplog.at_level(logging.DEBUG):
        hpack.Encoder().encode([("x-api-key", "a-made-up-key")])
    assert caplog.text == ""


def test_livekits_own_log_lines_leave_out_what_was_said(caplog):
    said = {"lk.pii.user_input": "My name is Sara.", "language": "en"}
    logging.getLogger("livekit.agents").warning("skipping user input", extra=said)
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
