"""Hear from the customer's page when they type their details instead of saying them.

The page only says that something was typed. What it was comes from the backend.
"""

import httpx
from livekit import rtc

from agent import tool_replies
from agent.call import LiveCall


class TypedDetails:
    """What the customer's page can tell Lakshmi on one call."""

    def __init__(self, call: LiveCall) -> None:
        self.call = call

    def listen(self, caller: rtc.LocalParticipant) -> None:
        """Answer the page from now on."""
        caller.register_rpc_method("typing", self.on_typing)
        caller.register_rpc_method("details_typed", self.on_typed)

    async def on_typing(self, _: rtc.RpcInvocationData) -> str:
        """Count typing as being there, though nothing is said."""
        self.call.still_here()
        return ""

    async def on_typed(self, _: rtc.RpcInvocationData) -> str:
        """Have Lakshmi read back what was typed, without keeping the page waiting."""
        self.call.still_here()
        self.call.soon(self.read_back())
        return ""

    async def read_back(self) -> None:
        """Tell Claude what was typed, and have Lakshmi read it back."""
        try:
            typed = await self.call.backend.details()
        except httpx.HTTPError:
            self.call.lose_backend()
            return
        if not typed or self.call.ending:
            return
        lakshmi = self.call.session.current_agent
        context = lakshmi.chat_ctx.copy()
        context.add_message(role="system", content=tool_replies.details_typed(typed))
        await lakshmi.update_chat_ctx(context)
        self.call.session.generate_reply()
