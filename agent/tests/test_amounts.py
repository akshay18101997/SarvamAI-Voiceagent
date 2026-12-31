"""Check how amounts are said."""

import pytest

from agent.amounts import in_words


@pytest.mark.parametrize(
    ("amount", "words"),
    [
        (0, "0"),
        (588.82, "589"),
        (3_538.82, "3,540"),
        (54_000, "54,000"),
        (99_960, "1 lakh"),
        (125_000, "1 lakh 25 thousand"),
        (3_600_000, "36 lakh"),
        (12_345_678, "1 crore 23 lakh"),
    ],
)
def test_an_amount_is_rounded_and_said_in_lakh_and_crore(amount, words):
    assert in_words(amount) == words
