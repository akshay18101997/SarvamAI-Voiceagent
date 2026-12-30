"""Keep what customers say out of the logs.

LiveKit's own log lines can hold the words, and so can an error's message. When a
service refuses, its code and category say why, such as that the credit has run out.
"""

import logging
import traceback
from typing import Any

from livekit.agents import APIStatusError

PLACES = 3
make_record = logging.getLogRecordFactory()


def without_error_words(*args: Any, **kwargs: Any) -> logging.LogRecord:
    """Make a log line where an error is its type and where it happened."""
    record = make_record(*args, **kwargs)
    if record.exc_info:
        _, error, trace = record.exc_info
        places = "".join(traceback.format_tb(trace)[-PLACES:])
        record.exc_text = f"{what_went_wrong(error)}\n{places}".strip()
        record.exc_info = None
    return record


def what_went_wrong(error: BaseException | None) -> str:
    """Return an error's type, with the code and category if a service refused."""
    kind = type(error).__name__ if error else "Error"
    if not isinstance(error, APIStatusError):
        return kind
    category = error.body.get("category") if isinstance(error.body, dict) else None
    return f"{kind} {error.status_code} {category or ''}".strip()


def drop_what_was_said(record: logging.LogRecord) -> bool:
    """Take the caller's and Lakshmi's words out of LiveKit's own log lines."""
    for field in [name for name in vars(record) if name.startswith("lk.pii.")]:
        delattr(record, field)
    return True


def keep_the_first_line(record: logging.LogRecord) -> bool:
    """Drop the rest of asyncio's message, which quotes the error it's about."""
    record.msg, record.args = record.getMessage().partition("\n")[0], None
    return True


def keep_customers_out() -> None:
    """Set up every logger that could hold something a customer said."""
    logging.setLogRecordFactory(without_error_words)
    plugins = ("livekit.plugins.anthropic", "livekit.plugins.deepgram")
    for name in ("livekit", "livekit.agents", *plugins):
        logging.getLogger(name).addFilter(drop_what_was_said)
    logging.getLogger("asyncio").addFilter(keep_the_first_line)
    # HTTP/2's own log lines show every header, and one of them is the Claude key.
    logging.getLogger("hpack").setLevel(logging.WARNING)
