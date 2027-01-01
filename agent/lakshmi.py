"""Lakshmi herself: what she knows, what she can do and how her replies are fixed."""

from collections.abc import AsyncIterator

from livekit.agents import Agent, FlushSentinel, ModelSettings, llm
from livekit.agents.llm import ChatContext, ChatMessage, find_function_tools

from agent import prompt
from agent.call import LiveCall
from agent.repeats import NothingTwice, just_said
from agent.tools import Tools
from agent.wording import CarefulWords


class Lakshmi(Agent):
    """The assistant that talks to the caller."""

    def __init__(self, call: LiveCall) -> None:
        # The time goes in after her instructions, which have to stay the same on every
        # call to be cached.
        context = ChatContext.empty()
        context.add_message(role="system", content=prompt.clock(call.known))
        super().__init__(
            instructions=prompt.instructions(call.known),
            chat_ctx=context,
            tools=[*find_function_tools(Tools(call))],
        )
        self.call = call

    async def on_user_turn_completed(
        self, turn_ctx: ChatContext, new_message: ChatMessage
    ) -> None:
        """Do what comes between the customer's words and her reply."""
        await self.call.on_turn_ended()

    async def llm_node(
        self,
        chat_ctx: ChatContext,
        tools: list[llm.Tool],
        model_settings: ModelSettings,
    ) -> AsyncIterator[llm.ChatChunk | str | FlushSentinel]:
        """Pass on Claude's reply, without any claim that someone will get a card.

        Leave out what she said just before a tool, and a goodbye of her own before
        the approved one.
        """
        if chat_ctx.items[-1].type == "message":
            self.call.quiet = True  # This isn't the rest of a reply, after a tool.
        words, new = CarefulWords(), NothingTwice(just_said(chat_ctx))
        goodbye_next = False
        reply = Agent.default.llm_node(self, chat_ctx, tools, model_settings)
        async for chunk in reply:
            if isinstance(chunk, llm.ChatChunk) and chunk.delta:
                goodbye_next |= any(
                    tool.name == "end_call" for tool in chunk.delta.tool_calls
                )
            if isinstance(chunk, llm.ChatChunk) and chunk.delta and chunk.delta.content:
                chunk.delta.content = new.take(words.take(chunk.delta.content))
                self.call.quiet = False
            yield chunk
        yield new.take(words.rest()) + new.rest(goodbye_next=goodbye_next)
