"""Check that private numbers are hidden, and other numbers kept."""

import pytest

from backend.rules.private_numbers import mask, mask_split


@pytest.mark.parametrize(
    "said",
    [
        "4111 1111 1111 1111",
        "4111-1111-1111-1111",
        "4222222222222",
        "3782 822463 10005",
        "4111 1111 1111 1111 123",
        "2345 6789 0123",
        "234567890123",
        "2345-6789-0123",
        "2345, 6789, 0123",
        "9876 5432 1012",
        "91 98000 00101",
        "+91 2345 6789 01",
        "ABCDE1234F",
        "abcde1234f",
        "ABCDE 1234 F",
        "A B C D E 1 2 3 4 F",
        "two three four five, six seven eight nine, zero one two three",
        "four triple one, four double one one, four triple one",
    ],
)
def test_private_numbers_are_hidden(said):
    assert mask(said) == "[hidden]"
    assert mask(f"It's {said}, thanks.") == "It's [hidden], thanks."


@pytest.mark.parametrize(
    ("said", "saved"),
    [
        ("my OTP is 482913", "my OTP is [hidden]"),
        ("the CVV is 123", "the CVV is [hidden]"),
        ("My PIN is 4 8 2 9.", "My PIN is [hidden]."),
        ("482913 is my OTP", "[hidden] is my OTP"),
        (
            "+91 98000 00101, Aadhaar 2345 6789 0123",
            "+91 98000 00101, Aadhaar [hidden]",
        ),
        ("98000 00101 and ABCDE1234F", "98000 00101 and [hidden]"),
        ("My password is Rahul123.", "My password is [hidden]."),
        ("My PIN is four eight double two.", "My PIN is [hidden]."),
    ],
)
def test_only_the_private_part_is_hidden(said, saved):
    assert mask(said) == saved


@pytest.mark.parametrize(
    "said",
    [
        "+91 98000 00101",
        "+919800000101",
        "+91-98000-00101",
        "98000 00101",
        "9800000101",
        "Try 98000 00101 or 70000 00102.",
        "98000 00101 98000 00102",
        "It's plus 91 9 8 0 0 0 0 0 1 0 1",
        "1,25,000",
        "125000",
        "I earn \u20b912,50,000 a year",
        "It costs 1234 a month",
        "January 11, 2027 at 18:30",
        "nine eight triple zero, double zero one zero one",
        "plus nine one nine eight zero zero zero, zero zero one zero one",
        "My password is not working, and I have one or two cards.",
    ],
)
def test_mobiles_and_amounts_are_kept(said):
    assert mask(said) == said


def after(*turns: str) -> list[str]:
    """Return a conversation once each turn is saved. Lakshmi's start with a dash."""
    saved: list[tuple[str, str]] = []
    for turn in turns:
        speaker = "lakshmi" if turn.startswith("-") else "caller"
        texts = mask_split([*saved, (speaker, mask(turn))])
        speakers = [who for who, _ in saved] + [speaker]
        saved = list(zip(speakers, texts, strict=True))
    return [text for _, text in saved]


@pytest.mark.parametrize(
    ("said", "saved"),
    [
        (["It's 2345 6789", "0123"], ["It's [hidden]", "[hidden]"]),
        (["2345", "6789", "0123."], ["[hidden]", "[hidden]", "[hidden]."]),
        (["It's 2345 67.", "89 0123, okay?"], ["It's [hidden].", "[hidden], okay?"]),
        (["2345, 6789,", "0123"], ["[hidden],", "[hidden]"]),
        (["2345-6789-", "0123"], ["[hidden]-", "[hidden]"]),
        (["It's 4111 1111", "1111 1111"], ["It's [hidden]", "[hidden]"]),
        (["4111", "1111", "1111", "1111"], ["[hidden]"] * 4),
        (["4111 1111 1111", "1111"], ["[hidden]", "[hidden]"]),
        (["It's 4111", "1111 1111 1111"], ["It's [hidden]", "[hidden]"]),
        (["98000", "00101", "2345 6789 0123"], ["98000", "00101", "[hidden]"]),
        (["2345 6789", "-Please stop there.", "0123"],)
        + (["[hidden]", "-Please stop there.", "[hidden]"],),
        (["-It's 2345 6789", "-0123"], ["-It's 2345 6789", "-0123"]),
        (["98000 00101", "2345 6789", "0123"], ["98000 00101", "[hidden]", "[hidden]"]),
        (["98000", "00101", "2345 6789", "0123"],)
        + (["98000", "00101", "[hidden]", "[hidden]"],),
    ],
)
def test_a_private_number_split_across_turns_is_hidden(said, saved):
    assert after(*said) == saved


@pytest.mark.parametrize(
    "said",
    [
        ["98000", "00101"],
        ["+91", "98000 00101"],
        ["34", "+91 9", "8000 0010", "1"],
        ["+91 98000", "00101", "Thank you"],
        ["98000 00101", "34", "26"],
        ["34", "98000", "00101"],
        ["34", "98000 00101"],
        ["I'm 34.", "-How long?", "26", "-Your income?", "150000", "-Loans?", "12500"],
        ["1,50,000", "12,50,000"],
        ["I earn 1,50,000.", "20000"],
        ["It costs 3.5", "200000000"],
        ["2345 6789", "-Sorry?", "I said hello", "0123"],
        ["2345 6789", "is my flat number"],
    ],
)
def test_mobiles_and_other_numbers_split_across_turns_are_kept(said):
    assert after(*said) == said
