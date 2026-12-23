"""What the home does about an email.

Vigimail has no engine of its own for that. The page turns a choice into an ordinary
automation of Home Assistant, which the person can open, change and delete like the others.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Any, Final

from homeassistant.const import ATTR_RESTORED
from homeassistant.core import HomeAssistant, State, callback
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN, AlertType, Kind

if TYPE_CHECKING:
    from .coordinator import Watch

PREFIX: Final = "vigimail_"
"""How the automations made on the page are recognised."""
_ON = "on:"
_OFF = "off:"
_RUN: Final = {"script": "turn_on", "scene": "turn_on", "automation": "trigger"}
# No lock, no gate and no alarm: anybody can send an email
_SWITCH: Final = ("light", "switch", "fan", "input_boolean")
_MOST = 250
MOST_MINUTES: Final = 2 * 24 * 60
_LATE = 15
"""Calendars prepare their triggers these minutes ahead: an email can come later than that."""


class When(StrEnum):
    """The moment to act."""

    NOW = "now"
    BEFORE = "before"
    START = "start"
    END = "end"
    ABOVE = "above"
    BELOW = "below"


_MOMENTS: Final[dict[Kind, tuple[When, ...]]] = {
    Kind.EVENT: (When.NOW, When.BEFORE, When.START, When.END),
    Kind.DATES: (When.BEFORE, When.START, When.END, When.NOW),
    Kind.CHANGE: (When.NOW, When.ABOVE, When.BELOW),
    Kind.ABSENCE: (When.NOW,),
    Kind.TOTAL: (When.ABOVE, When.NOW),
}
_NEWS: Final[dict[Kind, AlertType]] = {
    Kind.EVENT: AlertType.HAPPENED,
    Kind.DATES: AlertType.SCHEDULED,
    Kind.CHANGE: AlertType.CHANGED,
    Kind.ABSENCE: AlertType.MISSING,
    Kind.TOTAL: AlertType.LIMIT,
}


@dataclass(slots=True, frozen=True)
class Action:
    """Something to do, and when."""

    what: str
    """`script.good_night`, or `on:light.porch`. Empty when the home has no such thing."""
    when: When = When.NOW
    minutes: int = 15
    limit: float = 0


def moments(kind: Kind) -> list[When]:
    """Return when a watch of a kind can act, the most useful first."""
    return list(_MOMENTS[kind])


@callback
def choices(hass: HomeAssistant) -> dict[str, State]:
    """Return what the home can do: scripts, scenes and automations first, then devices."""
    registry = er.async_get(hass)

    def is_useful(state: State) -> bool:
        entry = registry.async_get(state.entity_id)
        if entry and (entry.hidden_by or entry.entity_category or entry.platform == DOMAIN):
            return False
        ours = str(state.attributes.get("id", "")).startswith(PREFIX)
        return not ours and not state.attributes.get(ATTR_RESTORED)

    return {
        state.entity_id: state
        for domain in (*_RUN, *_SWITCH)
        for state in sorted(hass.states.async_all(domain), key=lambda state: state.name.casefold())
        if is_useful(state)
    }


def table(found: dict[str, State]) -> str:
    """List what the home can do for the AI."""
    return "\n".join(
        f"{number} | {state.domain.replace('input_boolean', 'switch')} | {state.name[:60]}"
        for number, state in enumerate(list(found.values())[:_MOST], start=1)
    )


def chosen(found: dict[str, State], number: int, *, turn_off: bool) -> str:
    """Return what the AI picked in the list."""
    known = list(found.values())[:_MOST]
    if not 0 < number <= len(known):
        return ""
    state = known[number - 1]
    if state.domain in _RUN:
        return state.entity_id
    return f"{_OFF if turn_off else _ON}{state.entity_id}"


# ---------------------------------------------------------------------- the automations


@callback
def _entities(hass: HomeAssistant, watch: Watch) -> dict[str, list[str]]:
    """Return the entities of a watch by what they are for."""
    registry = er.async_get(hass)

    def find(domain: str, *keys: str) -> list[str]:
        ids = (f"{watch.config.id}_{key}" for key in keys)
        found = (registry.async_get_entity_id(domain, DOMAIN, unique_id) for unique_id in ids)
        return [entity_id for entity_id in found if entity_id]

    values = (
        ["total"] if watch.config.kind is Kind.TOTAL else [f"item_{k}" for k in watch.state.items]
    )
    return {
        "news": find("event", "alert"),
        "calendar": find("calendar", "calendar"),
        "values": find("sensor", *values),
        "others": find("sensor", "next_date", "last_event", "last_email", "status")
        + find("binary_sensor", "alert"),
    }


@callback
def possible(hass: HomeAssistant, watch: Watch) -> list[When]:
    """Return when a watch can act today. Its first value may still be to come."""
    entities = _entities(hass, watch)
    needs = {
        When.NOW: "news",
        When.BEFORE: "calendar",
        When.START: "calendar",
        When.END: "calendar",
        When.ABOVE: "values",
        When.BELOW: "values",
    }
    return [when for when in moments(watch.config.kind) if entities[needs[when]]]


@callback
def automation(hass: HomeAssistant, watch: Watch, action: Action) -> dict[str, Any]:
    """Write the automation that does what the person chose."""
    entities = _entities(hass, watch)
    news, calendar = entities["news"][:1], entities["calendar"][:1]
    conditions: list[dict[str, Any]] = []
    triggers: list[dict[str, Any]]
    if action.when is When.NOW:
        triggers = [_received(news, _NEWS[watch.config.kind])]
    elif action.when in (When.ABOVE, When.BELOW):
        limit = {action.when.value: action.limit}
        triggers = [{"trigger": "numeric_state", "entity_id": entities["values"], **limit}]
    elif action.when is When.BEFORE:
        hours, minutes = divmod(action.minutes, 60)
        triggers = [
            {
                "trigger": "calendar.event_started",
                "target": {"entity_id": calendar},
                "options": {
                    "offset": {"hours": hours, "minutes": minutes},
                    "offset_type": "before",
                },
            },
            _received(news, AlertType.SCHEDULED, AlertType.HAPPENED) | {"id": "late"},
        ]
        # An email of the last minute: act right away
        conditions = [
            {
                "condition": "template",
                "value_template": f"{{% set start = state_attr('{news[0]}', 'start') %}}"
                "{{ trigger.id != 'late' or (start is not none and now() < "
                "start | as_datetime | as_local <= now() + "
                f"timedelta(minutes={action.minutes + _LATE})) }}}}",
            }
        ]
    else:
        begins = action.when is When.START
        triggers = [
            {
                "trigger": "state",
                "entity_id": calendar,
                "from": "off" if begins else "on",
                "to": "on" if begins else "off",
            }
        ]
    entity_id = action.what.removeprefix(_ON).removeprefix(_OFF)
    domain = entity_id.partition(".")[0]
    service = _RUN.get(domain) or ("turn_off" if action.what.startswith(_OFF) else "turn_on")
    state = hass.states.get(entity_id)
    return {
        "alias": f"{watch.config.name} → {state.name if state else entity_id}",
        "description": watch.messages.get("made_on_page"),
        "triggers": triggers,
        "conditions": conditions,
        "actions": [{"action": f"{domain}.{service}", "target": {"entity_id": entity_id}}],
        "mode": "queued",
    }


def _received(news: list[str], *kinds: AlertType) -> dict[str, Any]:
    return {
        "trigger": "event.received",
        "target": {"entity_id": news},
        "options": {"event_type": [kind.value for kind in kinds]},
    }


@callback
def linked(hass: HomeAssistant, watch: Watch) -> list[dict[str, Any]]:
    """Return the automations that listen to a watch, whoever made them."""
    if "automation" not in hass.config.components:
        return []
    from homeassistant.components.automation import automations_with_entity  # noqa: PLC0415 - heavy

    found = {
        automation_id: None
        for entity_ids in _entities(hass, watch).values()
        for entity_id in entity_ids
        for automation_id in automations_with_entity(hass, entity_id)
    }
    return [
        {
            "id": state.attributes.get("id"),
            "name": state.name.removeprefix(f"{watch.config.name} → "),
            "on": state.state == "on",
            "ours": str(state.attributes.get("id", "")).startswith(PREFIX),
        }
        for automation_id in found
        if (state := hass.states.get(automation_id))
    ]
