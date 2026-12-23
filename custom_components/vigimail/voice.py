"""Questions asked aloud.

An assistant that uses an AI gets tools, see `llm.py`. The one that comes with Home
Assistant learns a few sentences. Both get an answer that is ready to be said: the emails
themselves never reach them, which leaves little room for an email that gives orders.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.util.hass_dict import HassKey

from .assistant import AIMissingError, AIUnavailableError, AIUnclearError, guess_language
from .const import CONF_VOICE, DOMAIN, LOGGER
from .mailbox import MailboxError
from .questions import async_ask

if TYPE_CHECKING:
    from hassil.recognize import RecognizeResult

    from homeassistant.components.conversation import ConversationInput

    from .coordinator import VigimailConfigEntry, VigimailCoordinator

_SENTENCES: HassKey[CALLBACK_TYPE] = HassKey(f"{DOMAIN}_sentences")


@callback
def listening(hass: HomeAssistant) -> list[VigimailCoordinator]:
    """Return the mailboxes whose owner lets the home answer aloud."""
    entries: list[VigimailConfigEntry] = hass.config_entries.async_entries(DOMAIN)
    return [
        entry.runtime_data
        for entry in entries
        if entry.state is ConfigEntryState.LOADED and entry.options.get(CONF_VOICE)
    ]


async def async_answer(hass: HomeAssistant, question: str, language: str = "") -> str:
    """Answer a question with the first mailbox that knows."""
    coordinators = listening(hass)
    reply = ""
    for coordinator in coordinators:
        messages = coordinator.languages.get(
            guess_language(question) or language or coordinator.language
        )
        try:
            answer = await async_ask(coordinator, question, language)
        except (AIMissingError, AIUnavailableError, AIUnclearError, MailboxError) as err:
            LOGGER.info("A question stays without an answer: %s", err or type(err).__name__)
            reply = reply or messages.get("ask_failed")
            continue
        if answer.found:
            return answer.text
        reply = answer.text
    return reply


async def async_news(hass: HomeAssistant) -> str:
    """Tell what matters in the emails of the day."""
    texts = []
    for coordinator in listening(hass):
        await coordinator.async_catch_up()
        text = await coordinator.morning.async_refresh()
        if not coordinator.morning.empty or not texts:
            texts.append(text)
    return " ".join(texts)


def _plain(text: str) -> str:
    """Leave out what nobody hears, and the apostrophe that phones type."""
    return re.sub(r"[?!.,;:¿¡…]", "", text.replace("\u2019", "'")).strip()


def _pattern(sentence: str) -> str:
    """Write a sentence of the assistant as a regular expression."""
    loose = sentence.replace("(", "(?:").replace("[", "(?:").replace("]", ")?")
    return re.sub(r"\s+", r"\\s*", re.sub(r"\{\w+\}", ".+", loose))


@callback
def _asks_an_ai(hass: HomeAssistant) -> bool:
    """Return if somebody in this home talks to an assistant that uses an AI.

    It understands every way to ask, and only turns to Vigimail when it makes sense.
    """
    if "assist_pipeline" not in hass.config.components:
        return False
    from homeassistant.components.assist_pipeline import async_get_pipelines  # noqa: PLC0415 - heavy
    from homeassistant.components.conversation import HOME_ASSISTANT_AGENT  # noqa: PLC0415 - heavy

    plain = (HOME_ASSISTANT_AGENT, f"conversation.{HOME_ASSISTANT_AGENT}")
    return any(pipeline.conversation_engine not in plain for pipeline in async_get_pipelines(hass))


@callback
def async_update_sentences(hass: HomeAssistant) -> None:
    """Teach the assistant its sentences, or make it forget them."""
    if forget := hass.data.pop(_SENTENCES, None):
        forget()
    coordinators = listening(hass)
    if not coordinators or "conversation" not in hass.config.components:
        return
    from homeassistant.components.conversation import get_agent_manager  # noqa: PLC0415 - heavy

    asks, news = ["voice_ask"], ["voice_news"]
    if not _asks_an_ai(hass):
        asks.append("voice_ask_more")
        news.append("voice_news_more")
    everything = coordinators[0].languages.everything

    def sentences(keys: list[str]) -> list[str]:
        return [one for messages in everything for key in keys for one in messages.all(key)]

    about_news = re.compile("|".join(map(_pattern, sentences(news))), re.IGNORECASE)

    async def reply(said: ConversationInput, _: RecognizeResult) -> str:
        # `What is new in my emails` also looks like `something in my emails`
        if about_news.fullmatch(_plain(said.text)):
            return await async_news(hass)
        return await async_answer(hass, said.text, said.language)

    manager = get_agent_manager(hass)
    hass.data[_SENTENCES] = manager.register_trigger(sentences(asks + news), reply)
