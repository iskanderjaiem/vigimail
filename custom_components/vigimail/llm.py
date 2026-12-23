"""What an assistant that uses an AI can ask Vigimail."""

from __future__ import annotations

from typing import Any, override

import voluptuous as vol

from homeassistant.components.llm import LLMTools
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv, llm

from .const import DOMAIN
from .voice import async_answer, async_news, listening


def _result(text: str) -> Any:
    """Return an answer the way this version of Home Assistant wants it."""
    if result := getattr(llm, "ToolResult", None):
        return result(data={"answer": text})
    return {"answer": text}


class _EmailTool(llm.Tool):
    """Something that only reads."""

    integration = DOMAIN
    if hasattr(llm, "ToolAnnotations"):
        annotations = llm.ToolAnnotations(
            read_only=True, destructive=False, idempotent=True, open_world=False
        )


class AskTool(_EmailTool):
    """Find the answer to a question in the emails."""

    name = f"{DOMAIN}__ask"
    title = "Ask the emails"
    description = (
        "Answers a question about the emails of this home: when a parcel comes, the hour of an "
        "appointment or a flight, the amount of a bill, a reference, what somebody wrote. Use it "
        "whenever the answer may be in an email. The answer is ready to be said aloud."
    )
    parameters = vol.Schema(
        {vol.Required("question", description="The whole question, in the words used"): cv.string}
    )

    @override
    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> Any:
        """Answer."""
        question = self.parameters(tool_input.tool_args)["question"]
        return _result(await async_answer(hass, question, llm_context.language or ""))


class NewsTool(_EmailTool):
    """Tell the news of the day."""

    name = f"{DOMAIN}__news"
    title = "News of the day from the emails"
    description = (
        "Tells what matters in the new emails of this home, and what they plan for today. Use it "
        "for questions such as: anything new in my emails, what do I have today, my morning news."
    )

    @override
    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> Any:
        """Tell the news."""
        return _result(await async_news(hass))


@callback
def async_get_tools(
    hass: HomeAssistant, llm_context: llm.LLMContext, api_id: str
) -> LLMTools | None:
    """Offer the tools when the owner of a mailbox agreed."""
    if api_id != llm.LLM_API_ASSIST or not listening(hass):
        return None
    return LLMTools(tools=[AskTool(), NewsTool()])
