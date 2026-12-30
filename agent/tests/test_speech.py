"""Check how numbers and addresses are spelled out for the voice."""

import pytest

from agent.speech import spell_out


async def spoken(text: str, size: int) -> str:
    """Return what the voice gets when text arrives a few letters at a time."""

    async def arrive():
        for start in range(0, len(text), size):
            yield text[start : start + size]

    return "".join([chunk async for chunk in spell_out(arrive())])


@pytest.mark.parametrize("size", [1, 3, 7, 500])
@pytest.mark.parametrize(
    ("written", "said"),
    [
        (
            "It's 98000 00102. Is that right?",
            "It's nine eight zero zero zero, zero zero one zero two. Is that right?",
        ),
        (
            "It's 98000, 00102, on Tuesday.",
            "It's nine eight zero zero zero, zero zero one zero two, on Tuesday.",
        ),
        (
            "It's 9800 000 102.",
            "It's nine eight zero zero zero, zero zero one zero two.",
        ),
        (
            "On +91 9800000102, yes?",
            "On plus nine one, nine eight zero zero zero, zero zero one zero two, yes?",
        ),
        (
            "Your reference is APP-0001.",
            "Your reference is A P P zero zero zero one.",
        ),
        (
            "I have asha.menon7@example.co.in.",
            "I have A S H A dot M E N O N seven, at example dot co dot in.",
        ),
    ],
)
async def test_numbers_and_addresses_are_spelled_out(size, written, said):
    assert await spoken(written, size) == said


@pytest.mark.parametrize(
    "text",
    [
        "It costs 2,999 rupees plus 18 percent GST.",
        "Spend 1 lakh 80 thousand rupees a year.",
        "On Tuesday 12 January 2027 at 11:00.",
        "You need 3 months in your job.",
        "Voyager needs 75,000, and Horizon 1,50,000, rupees a month.",
    ],
)
async def test_everything_else_is_left_alone(text):
    assert await spoken(text, 2) == text
