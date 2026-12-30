"""Check that private numbers are hidden in what's saved, and that nothing leaks."""

import logging
import socket

from backend.tests.line import APPLICATION, CALLBACK, NOW, Line, database


def test_private_numbers_are_hidden_in_everything_said():
    line = Line()
    private = "2345 6789 0123, 4111 1111 1111 1111 and ABCDE1234F"
    said = f"I'm on +91 98000 00101. My numbers are {private}."
    line.said(said)
    line.said(f"R {private}, {CALLBACK['mobile']}", speaker="lakshmi")
    line.lakshmi("callback", **{**CALLBACK, "topic": said, "full_name": f"R {private}"})
    hidden = "[hidden], [hidden] and [hidden]"
    saved = f"I'm on +91 98000 00101. My numbers are {hidden}."
    record = line.record()
    assert record["turns"][3] == {
        "speaker": "caller",
        "text": saved,
        "wait_seconds": None,
        "said_at": NOW,
    }
    assert record["callback"]["topic"] == saved
    assert record["callback"]["full_name"] == f"R {hidden}"
    for number in [b"2345 6789 0123", b"4111 1111", b"ABCDE1234F"]:
        assert number not in database()


def test_a_number_split_across_turns_is_hidden_where_it_was_already_saved():
    line = Line()
    line.said("My Aadhaar is 2345 6789.")
    assert b"2345 6789" in database()
    line.said("0123.")
    line.said("Please don't share your Aadhaar number.", speaker="lakshmi")
    line.said("My number is 98000.")
    line.said("00101.")
    assert line.transcript() == [
        "My Aadhaar is [hidden].",
        "[hidden].",
        "Please don't share your Aadhaar number.",
        "My number is 98000.",
        "00101.",
    ]
    assert b"2345" not in database()
    assert b"6789" not in database()


def test_a_number_split_between_two_callers_is_not_joined():
    first, second = Line(), Line()
    first.said("2345 6789")
    second.said("0123")
    assert first.transcript() == ["2345 6789"]
    assert second.transcript() == ["0123"]


def test_something_sent_twice_is_saved_once():
    line = Line()
    line.said("I like mangoes")
    line.turns -= 1
    line.said("I like mangoes")
    line.said("I like mangoes")
    assert line.transcript() == ["I like mangoes", "I like mangoes"]


def test_nothing_a_customer_says_reaches_the_logs(caplog, capfd):
    caplog.set_level(logging.DEBUG)
    line = Line()
    line.ready_for("IB-VOYAGER")
    line.said("I like mangoes")
    line.lakshmi("application", **{**APPLICATION, "email": "asha.menon"})
    line.lakshmi("application", **APPLICATION)
    line.lakshmi("application", **APPLICATION)
    line.lakshmi("callback", **CALLBACK)
    line.lakshmi("end", outcome=None)
    printed = caplog.text + "".join(capfd.readouterr())
    for private in ["Asha", "Rohan", "98000", "asha.menon", "mangoes", "Horizon"]:
        assert private not in printed


def test_nothing_is_sent_to_another_computer(monkeypatch):
    reached = []
    connect = socket.socket.connect

    def note(self, address):
        reached.append(address[0])
        return connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", note)
    line = Line()
    line.ready_for("IB-VOYAGER")
    assert line.lakshmi("application", **APPLICATION).status_code == 200
    assert line.lakshmi("callback", **CALLBACK).status_code == 200
    assert set(reached) <= {"127.0.0.1", "::1"}
