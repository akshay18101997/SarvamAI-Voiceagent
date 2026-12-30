"""Take a typed call up to the consent question, and see what one reply does."""

import json
from typing import Any

from livekit.agents.llm import ChatContext, FunctionCall, FunctionCallOutput

from agent.evaluate.typed_call import TypedCall
from agent.lakshmi import Lakshmi
from agent.tool_inputs import Customer, Details
from agent.tools import Tools

NOW = "2027-01-11T10:00:00+05:30"
KINDS = {"customer": Customer, "details": Details}

# What was said and which tools were used, up to each approved consent question.
APPLICATION: list[tuple[str, Any]] = [
    ("caller", "Yes. I'd like a travel card. I fly five times a year and pay in full."),
    ("show_card", {"card_id": "IB-VOYAGER"}),
    (
        "lakshmi",
        "Voyager suits you, because you travel often and pay in full. It's 2,999 "
        "rupees a year, with yearly interest of 42 percent, plus 18 percent GST. "
        "Would you like me to check whether you're likely to get it?",
    ),
    (
        "caller",
        "Yes. I'm 34, I live in India and I have both a PAN and an Aadhaar. I've been "
        "in my job for 26 months. I earn 90,000 rupees a month and pay 12,500 on "
        "loans.",
    ),
    (
        "check_eligibility",
        {
            "customer": {
                "age": 34,
                "lives_in_india": True,
                "has_pan_and_aadhaar": True,
                "employment": "salaried",
                "months_in_work": 26,
                "monthly_income": 90000,
                "monthly_debt_payments": 12500,
            }
        },
    ),
    ("lakshmi", "You're likely to get Voyager. Shall I read you its key facts?"),
    ("caller", "Yes please."),
    ("read_key_facts", {"card_id": "IB-VOYAGER"}),
    ("lakshmi", "Would you like to apply?"),
    (
        "caller",
        "Yes. My name is Asha Menon, my mobile is 98000 00101 and my email is "
        "asha.menon@example.com.",
    ),
    (
        "show_details",
        {
            "details": {
                "full_name": "Asha Menon",
                "mobile": "98000 00101",
                "email": "asha.menon@example.com",
            }
        },
    ),
    (
        "lakshmi",
        "I have Asha Menon, 98000 00101 and asha.menon@example.com. Is that right?",
    ),
    ("caller", "Yes, that's right."),
    ("consent", "application_consent"),
]
CALLBACK: list[tuple[str, Any]] = [
    ("caller", "I'd rather talk to a person about the Horizon card."),
    ("lakshmi", "Of course. What name should I put down?"),
    ("caller", "Rohan Das, on 98000 00102. Tomorrow at 11 in the morning, please."),
    (
        "show_details",
        {
            "details": {
                "full_name": "Rohan Das",
                "mobile": "98000 00102",
                "email": None,
            }
        },
    ),
    (
        "lakshmi",
        "I have Rohan Das, on 98000 00102, for Tuesday 12 January at 11 in the "
        "morning. Is that right?",
    ),
    ("caller", "Yes, that's right."),
    ("consent", "callback_consent"),
]


async def use(call: TypedCall, context: ChatContext, name: str, sent: Any) -> None:
    """Use one of her tools for real, as if she had just chosen to."""
    arguments = {
        key: KINDS[key].model_validate(value) if key in KINDS else value
        for key, value in sent.items()
    }
    output = await getattr(Tools(call), name)(**arguments)
    call_id = f"toolu_{len(context.items)}"
    context.items += [
        FunctionCall(call_id=call_id, name=name, arguments=json.dumps(sent)),
        FunctionCallOutput(call_id=call_id, name=name, output=output, is_error=False),
    ]


async def ask_for_consent(
    call: TypedCall, lakshmi: Lakshmi, steps: list[tuple[str, Any]]
) -> None:
    """Go through a call as far as the approved consent question."""
    context = lakshmi.chat_ctx.copy()
    for step, said in steps:
        if step in ("caller", "lakshmi", "consent"):
            text = call.scripts[said] if step == "consent" else said
            speaker = "caller" if step == "caller" else "lakshmi"
            call.save_turn(speaker, text, None)
            role = "user" if step == "caller" else "assistant"
            context.add_message(role=role, content=text)
        else:
            await use(call, context, step, said)
    await lakshmi.update_chat_ctx(context)
