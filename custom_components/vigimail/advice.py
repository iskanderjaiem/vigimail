"""One piece of advice at a time, when the AI is what holds Vigimail back."""

from __future__ import annotations

import asyncio
from datetime import timedelta
import re
from typing import TYPE_CHECKING, Any, Final, NamedTuple

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .assistant import ai_entities, ai_key, ai_name
from .const import CONF_BACKUP_AI, CONF_DAILY_LIMIT, LOGGER

if TYPE_CHECKING:
    from .coordinator import VigimailCoordinator

_RECENT = timedelta(days=3)
_NEARLY = 0.8
"""Emails begin to wait when that much of the limit is used."""
_FAIR = 0.6
"""Something else may need the same AI."""
_GOOGLE: Final = "google_generative_ai_conversation"
_LIGHT = re.compile(r"(?:models/)?gemini-(\d+(?:\.\d+)?)-flash-lite")
_LONG_ANSWER = 19400
"""What Home Assistant gives to the AI tasks of Google by default."""
_READY_SECONDS = 15


class Advice(NamedTuple):
    """What the person can do about it."""

    key: str
    values: dict[str, Any]
    link: str = ""
    settings: dict[str, Any] = {}  # noqa: RUF012 - never changed


@callback
def _platform(coordinator: VigimailCoordinator) -> str:
    """Return the integration of the first AI, nothing when it has no page of its own."""
    ais = coordinator.ais
    entry = er.async_get(coordinator.hass).async_get(ais[0]) if ais else None
    return entry.platform if entry and entry.config_entry_id else ""


@callback
def page_of_ai(coordinator: VigimailCoordinator) -> str:
    """Return where the AIs of the same account are."""
    platform = _platform(coordinator)
    return f"/config/integrations/integration/{platform}" if platform else ""


@callback
def advise(coordinator: VigimailCoordinator) -> Advice | None:
    """Return the advice to show now."""
    hass, allowance, ais = coordinator.hass, coordinator.allowance, coordinator.ais
    if not ais or coordinator.is_hushed:
        return None
    told = [allowance.told(ai_key(hass, ai)) for ai in ais]
    refused = allowance.refused
    if refused and dt_util.utcnow() - refused < _RECENT:
        if len(ais) > 1:
            return None
        values = {"ai": ai_name(hass, ais[0]), "limit": told[0].limit}
        if told[0].free and told[0].limit and _platform(coordinator) == _GOOGLE:
            return Advice("free", values)
        if other := next((ai for ai in ai_entities(hass) if ai not in ais), None):
            values["other"] = ai_name(hass, other)
            return Advice("other", values, settings={CONF_BACKUP_AI: other})
        link = page_of_ai(coordinator)
        return Advice("add", values, link) if link else None
    limit, most = coordinator.daily_limit, sum(one.limit for one in told)
    if not coordinator.is_spent and allowance.used < _NEARLY * limit:
        return None
    more = min(2 * limit, int(_FAIR * most)) if most else 2 * limit
    if more <= limit:
        return None
    return Advice("more", {"limit": limit, "more": more}, settings={CONF_DAILY_LIMIT: more})


def _newest(models: list[Any], used: str) -> tuple[str, str] | None:
    """Return the newest light model and its version, except the one in use."""
    names = [str(model["value"] if isinstance(model, dict) else model) for model in models]
    found = [
        (match[1], name)
        for name in names
        if (match := _LIGHT.fullmatch(name)) and name.removeprefix("models/") != used
    ]
    return max(found, key=lambda one: [int(part) for part in one[0].split(".")], default=None)


async def async_add_google_ai(coordinator: VigimailCoordinator) -> bool:
    """Add another free model of the same Google account, the way the person would do it.

    Return False when the dialog of Home Assistant is not the expected one.
    """
    hass = coordinator.hass
    ais = coordinator.ais
    entry = er.async_get(hass).async_get(ais[0]) if ais else None
    if entry is None or entry.config_entry_id is None or _platform(coordinator) != _GOOGLE:
        return False
    if len(ais) > 1:
        return True
    used = coordinator.allowance.told(ai_key(hass, ais[0])).model
    flows = hass.config_entries.subentries
    result = await flows.async_init(
        (entry.config_entry_id, "ai_task_data"), context={"source": SOURCE_USER}
    )
    for _ in range(2):
        if result["type"] is not FlowResultType.FORM or not (schema := result["data_schema"]):
            break
        fields = {str(key): kind for key, kind in schema.schema.items()}
        chosen: dict[str, Any] = {"name": "Vigimail", "recommended": False}
        if models := fields.get("chat_model"):
            if (newest := _newest(models.config["options"], used)) is None:
                break
            version, model = newest
            chosen["name"] = f"Gemini {version} Flash-Lite"
            chosen |= {"chat_model": model, "max_tokens": _LONG_ANSWER}
        elif "recommended" not in fields:
            break
        chosen = {key: value for key, value in chosen.items() if key in fields}
        result = await flows.async_configure(result["flow_id"], chosen)
    if result["type"] is FlowResultType.FORM:
        flows.async_abort(result["flow_id"])
    if result["type"] is not FlowResultType.CREATE_ENTRY:
        LOGGER.info("The dialog of Google has changed: the person adds the second AI")
        return False
    for _ in range(2 * _READY_SECONDS):
        # Home Assistant starts the integration again
        if len(coordinator.ais) > 1:
            break
        await asyncio.sleep(0.5)
    coordinator.async_wake()
    return True
