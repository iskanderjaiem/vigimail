"""Actions."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

import voluptuous as vol

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv

from .assistant import AIMissingError, AIUnavailableError, AIUnclearError
from .const import CONF_INSTRUCTION, DOMAIN
from .coordinator import VigimailConfigEntry
from .discovery import async_propose
from .mailbox import MailboxError
from .questions import async_ask

ATTR_MAILBOX = "mailbox"
ATTR_QUESTION = "question"
SERVICE_ADD_WATCH = "add_watch"
SERVICE_ASK = "ask"
SERVICE_CHECK_NOW = "check_now"
SERVICE_NEWS = "news"


@callback
def _entry(hass: HomeAssistant, call: ServiceCall) -> VigimailConfigEntry:
    """Return the mailbox of a call. It can be left out when there is only one."""
    entries: list[VigimailConfigEntry] = hass.config_entries.async_entries(DOMAIN)
    if wanted := call.data.get(ATTR_MAILBOX):
        entries = [entry for entry in entries if entry.entry_id == wanted]
    elif len(entries) > 1:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="which_mailbox")
    if not entries or entries[0].state is not ConfigEntryState.LOADED:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="mailbox_not_ready")
    return entries[0]


async def _check_now(call: ServiceCall) -> None:
    await _entry(call.hass, call).runtime_data.async_refresh()


@contextmanager
def _explained() -> Iterator[None]:
    """Say what went wrong in the language of the person."""
    try:
        yield
    except AIMissingError as err:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_ai") from err
    except (AIUnavailableError, AIUnclearError) as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="ai_failed",
            translation_placeholders={"error": str(err)},
        ) from err
    except MailboxError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="cannot_connect",
            translation_placeholders={"error": str(err)},
        ) from err


async def _add_watch(call: ServiceCall) -> ServiceResponse:
    """Create a watch from a sentence, for voice assistants and scripts."""
    coordinator = _entry(call.hass, call).runtime_data
    with _explained():
        proposal = await async_propose(coordinator, call.data[CONF_INSTRUCTION], read=False)
    headers = proposal.preview.headers
    return {
        "watch_id": proposal.async_start(coordinator),
        "name": proposal.watch.name,
        "kind": proposal.watch.kind.value,
        "emails_found": len(headers),
        "last_email": headers[0].subject if headers else None,
    }


async def _ask(call: ServiceCall) -> ServiceResponse:
    """Answer a question with the emails."""
    coordinator = _entry(call.hass, call).runtime_data
    with _explained():
        answer = await async_ask(coordinator, call.data[ATTR_QUESTION])
    return {
        "answer": answer.text,
        "found": answer.found,
        "emails": [
            {"subject": source.subject, "sender": source.sender, "date": source.day.isoformat()}
            for source in answer.sources
        ],
    }


async def _news(call: ServiceCall) -> ServiceResponse:
    """Write the news of the day."""
    coordinator = _entry(call.hass, call).runtime_data
    await coordinator.async_catch_up()
    text = await coordinator.morning.async_refresh()
    return {"text": text, "empty": coordinator.morning.empty}


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions."""
    mailbox = {vol.Optional(ATTR_MAILBOX): cv.string}
    hass.services.async_register(DOMAIN, SERVICE_CHECK_NOW, _check_now, schema=vol.Schema(mailbox))
    hass.services.async_register(
        DOMAIN,
        SERVICE_ADD_WATCH,
        _add_watch,
        schema=vol.Schema({**mailbox, vol.Required(CONF_INSTRUCTION): cv.string}),
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_ASK,
        _ask,
        schema=vol.Schema({**mailbox, vol.Required(ATTR_QUESTION): cv.string}),
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_NEWS,
        _news,
        schema=vol.Schema(mailbox),
        supports_response=SupportsResponse.ONLY,
    )
