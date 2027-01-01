"""Check that Lakshmi doesn't say the same thing again after using a tool."""

import pytest

from agent.repeats import NothingTwice
from agent.tests.line import Line
from agent.tests.stub_claude import calls, says

BEFORE = ["Family suits you.", "It costs 999 rupees a year, at 3.5 percent abroad."]
ASKED = "How much do you spend a month?"
ENDING = {
    "ending": {
        "called_for": "a card",
        "kind": "a_card",
        "stopped_selling": False,
        "decision": "undecided",
    }
}


@pytest.mark.parametrize("size", [1, 7, 500])
@pytest.mark.parametrize(
    ("reply", "said"),
    [
        (f"{' '.join(BEFORE)} {ASKED}", ""),
        (f"{ASKED} It's on your screen.", " It's on your screen."),
        (f"It's on your screen. {ASKED}", "It's on your screen."),
        (f"It's here.\n\n{BEFORE[0]} Shall we go on?", "It's here. Shall we go on?"),
        ("Family suits you, and it's here.", "Family suits you, and it's here."),
        ("How much do you earn? 5 lakh?", "How much do you earn? 5 lakh?"),
        ("Family", "Family"),
        ("Thank you for calling. Take care.", " Thank you for calling. Take care."),
        ("Thank you, Asha. It's free.", "Thank you, Asha. It's free."),
    ],
)
def test_only_whole_sentences_already_said_are_left_out(reply, said, size):
    new = NothingTwice([*BEFORE, ASKED])
    pieces = [reply[at : at + size] for at in range(0, len(reply), size)]
    assert "".join(map(new.take, pieces)) + new.rest(goodbye_next=False) == said


@pytest.mark.parametrize("size", [1, 9, 500])
@pytest.mark.parametrize(
    ("reply", "said"),
    [
        ("Thank you for calling, and I hope it's sorted soon. Take care.", ""),
        ("You're welcome. Have a good day!", "You're welcome."),
        ("Thanks for your time. Write to us by email.", " Write to us by email."),
    ],
)
def test_her_own_goodbye_is_left_out_before_the_approved_one(reply, said, size):
    new = NothingTwice([])
    pieces = [reply[at : at + size] for at in range(0, len(reply), size)]
    assert "".join(map(new.take, pieces)) + new.rest(goodbye_next=True) == said


def test_nothing_waits_unless_it_may_be_a_repeat():
    new = NothingTwice([ASKED])
    assert new.take("It costs") == "It costs"
    assert new.take(" 999 rupees. How") == " 999 rupees."
    assert new.take(" often do") == " How often do"


@pytest.mark.usefixtures("backend")
async def test_she_does_not_repeat_her_question_after_showing_a_card():
    async with Line(
        calls("show_card", ASKED, card_id="IB-FAMILY"),
        says(f"Family is on your screen. {ASKED}"),
        says(ASKED),
    ) as line:
        await line.say("Tell me about Family.")
        await line.say("Sorry, what did you ask?")
    assert [text for who, text in line.transcript()[1:] if who == "lakshmi"] == [
        ASKED,
        "Family is on your screen.",
        ASKED,
    ]


@pytest.mark.usefixtures("backend")
async def test_she_can_have_nothing_more_to_say_after_a_tool():
    async with Line(
        calls("show_card", ASKED, card_id="IB-FAMILY"), says(ASKED), says("Thanks.")
    ) as line:
        await line.say("Tell me about Family.")
        await line.say("About 20,000.")
    assert [text for who, text in line.transcript()[1:] if who == "lakshmi"] == [
        ASKED,
        "Thanks.",
    ]


@pytest.mark.usefixtures("backend")
async def test_the_customer_hears_one_goodbye():
    async with Line(
        says("Thank you for your time."),
        calls("end_call", "Sorry to hear it. Take care.", **ENDING),
    ) as line:
        await line.say("I have to go in a minute.")
        await line.say("Bye.")
    assert [text for who, text in line.transcript()[1:] if who == "lakshmi"] == [
        "Thank you for your time.",
        "Sorry to hear it.",
        line.scripts["goodbye"],
    ]
