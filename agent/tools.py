"""The eight things Lakshmi can do. The backend decides whether each one is allowed.

Claude sees each tool's name and description, and what it returns.
"""

from livekit.agents import function_tool
from livekit.agents.llm import StopResponse

from agent import tool_replies, value_replies
from agent.call import LiveCall
from agent.tool_inputs import (
    Application,
    Callback,
    Customer,
    Details,
    Ending,
    Spending,
)


class Tools:
    """Lakshmi's tools for one call."""

    def __init__(self, call: LiveCall) -> None:
        self.call = call
        self.cards = {card["card_id"]: card for card in call.known["cards"]}

    @function_tool
    async def show_card(self, card_id: str) -> str:
        """Put a card on the customer's screen. Use it whenever you recommend or
        explain a card, and when they want to know more about one.

        Args:
            card_id: The card's id in the records.
        """
        await self.call.ask("card", card_id=card_id)
        return tool_replies.card_shown(self.cards[card_id])

    @function_tool
    async def work_out_value(self, spending: Spending) -> str:
        """Work out what each card would earn and cost the customer in a year, and
        what's left. Use it before you say what a card would earn them, whether it
        covers its fee or which card comes out ahead, and again whenever what they
        spend changes. It takes amounts in any currency. Never do these sums yourself.
        """
        self.call.break_the_silence()
        value = await self.call.ask("value", **spending.model_dump())
        return value_replies.value_worked_out(value, spending, self.cards)

    @function_tool
    async def check_eligibility(self, customer: Customer) -> str:
        """Check which cards a customer is likely to get. Use it once they've answered
        every question, or as soon as anything they say seems to rule them out. One
        answer is enough for that, such as not having an Aadhaar yet. Never guess an
        answer.
        """
        checks = await self.call.ask("eligibility", **customer.model_dump())
        likely = {check["card_id"] for check in checks if check["likely"]}
        self.call.likely_cards = likely
        self.call.employment = customer.employment
        self.call.answered_since_check = False
        return tool_replies.cards_checked(checks, self.cards)

    @function_tool
    async def read_key_facts(self, card_id: str) -> str:
        """Read a card's approved key facts aloud, word for word. This has to come
        before an application for that card. Use it only after a check has made the
        card likely and the customer wants to go ahead. It isn't for telling someone
        more about a card.

        Args:
            card_id: The card's id in the records.
        """
        if card_id not in self.call.likely_cards:
            return tool_replies.KEY_FACTS_TOO_SOON
        if not self.call.answered_since_check:
            return tool_replies.RESULT_NOT_HEARD
        await self.call.ask("card", card_id=card_id)
        script = self.call.scripts["key_facts"][card_id]
        if not await self.call.read_out(script):
            return tool_replies.KEY_FACTS_CUT_SHORT
        await self.call.ask("key-facts", card_id=card_id)
        return tool_replies.key_facts_read(script)

    @function_tool
    async def show_details(self, details: Details) -> str:
        """Put the customer's details on their screen, so they can check them. Use it
        once you have them all, before you read them back, and again if one changes.
        It doesn't save anything.
        """
        await self.call.ask("details", **details.model_dump())
        return tool_replies.DETAILS_SHOWN

    @function_tool
    async def start_application(self, application: Application) -> str:
        """Save an application for a card. Use it only after you've read the name, the
        mobile and the email back, and the customer has said yes to the approved
        application consent question.
        """
        saved = await self.call.ask("application", **application.model_dump())
        return tool_replies.application_saved(saved, self.call.employment)

    @function_tool
    async def schedule_callback(self, callback: Callback) -> str:
        """Book a call from a person, or change the one booked on this call. Use it
        only after you've read the name, the mobile, the day and the time back, and the
        customer has said yes to the approved callback consent question.

        Never offer a day that isn't in the list you were given when the call started.
        """
        saved = await self.call.ask("callback", **callback.model_dump())
        return tool_replies.callback_booked(saved)

    @function_tool
    async def end_call(self, ending: Ending) -> str:
        """Say the approved goodbye and end the call. Don't say goodbye yourself."""
        if await self.call.say_goodbye(ending.outcome()):
            raise StopResponse
        return tool_replies.GOODBYE_CUT_SHORT
