"""Check that she never tells a customer they'll get a card."""

import pytest

from agent.wording import CarefulWords
from backend.records import BANK


def careful(text: str, size: int) -> str:
    """Return what's said when a reply arrives a few letters at a time."""
    words = CarefulWords()
    pieces = [text[start : start + size] for start in range(0, len(text), size)]
    return "".join([*map(words.take, pieces), words.rest()])


@pytest.mark.parametrize("size", [1, 4, 11, 500])
@pytest.mark.parametrize(
    ("written", "said"),
    [
        (
            "You earn 90,000 rupees, so you qualify. Shall we go on?",
            "You earn 90,000 rupees, so you're likely to qualify. Shall we go on?",
        ),
        ("You qualify", "You're likely to qualify"),
        (
            "You don't travel, but you definitely qualify for Family.",
            "You don't travel, but you're likely to qualify for Family.",
        ),
        ("Good news: you're approved!", "Good news: you're likely to qualify!"),
        ("You’ve been pre-approved.", "You're likely to qualify."),
        ("You'll be approved for Steady.", "You're likely to qualify for Steady."),
        ("Yes, you are eligible.", "Yes, you're likely to be eligible."),
        (
            "Your income and travel do qualify you for Horizon, though.",
            "Your income and travel make you likely to qualify for Horizon, though.",
        ),
        ("That qualifies you for it.", "That makes you likely to qualify for it."),
        ("You're certain to get it.", "You're likely to get it."),
        ("I can confirm you're approved.", "I can confirm you're likely to qualify."),
        (
            "I can't promise a limit. At that income you'd qualify.",
            "I can't promise a limit. At that income you're likely to qualify.",
        ),
    ],
)
def test_a_claim_becomes_likely(written, said, size):
    assert careful(written, size) == said


@pytest.mark.parametrize("size", [1, 4, 500])
@pytest.mark.parametrize(
    "text",
    [
        "I can't tell you that you're approved.",
        "Nobody on a call can say you're approved, and I won't either.",
        "Shall I check whether you qualify, or if you're eligible?",
        "Only the bank can tell you you're approved.",
        "Once you're approved, the bank writes to you.",
        "You're likely to qualify for Everyday.",
        "That income doesn't qualify you for Horizon.",
        "You're not likely to qualify at the moment.",
        "Are you sure to be home at eleven? Do you qualify for a fee waiver?",
        "Would you like that? I can help you",
        "You're sure about Tuesday, then.",
        *BANK.scripts.key_facts.values(),
        *(faq.answer for faq in BANK.faqs),
    ],
)
def test_everything_else_is_left_alone(text, size):
    assert careful(text, size) == text
