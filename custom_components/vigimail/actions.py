"""What the home does about an email.

Vigimail has no engine of its own for that. The page turns a choice into an ordinary
automation of Home Assistant, which the person can open, change and delete like the others.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import StrEnum
from typing import TYPE_CHECKING, Any, Final

from homeassistant.const import ATTR_TEMPERATURE
from homeassistant.core import HomeAssistant, State, callback
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN, AlertType, Kind
from .devices import (
    AGAIN,
    CAN_START_HEATING,
    DEVICES,
    ON,
    PAUSE,
    PREFIX,
    RUN,
    SAY,
    Way,
    can_go_back,
    sensors,
    supports,
)
from .speak import announcement

if TYPE_CHECKING:
    from .coordinator import Watch

MOST_MINUTES: Final = 2 * 24 * 60
_LATE = 15
"""Calendars prepare their triggers these minutes ahead: an email can come later than that."""
_REST = 10
"""Seconds between switching something off and on again."""
_FORGET_DAYS = 10
"""People are not reminded for ever of what they did not tick off."""


class When(StrEnum):
    """The moment to act."""

    NOW = "now"
    BEFORE = "before"
    START = "start"
    BEFORE_END = "before_end"
    END = "end"
    ABOVE = "above"
    BELOW = "below"
    PASSING = "passing"
    """When somebody opens a door or walks by, for as long as it matters."""


_MOMENTS: Final[dict[Kind, tuple[When, ...]]] = {
    Kind.EVENT: (
        When.NOW, When.PASSING, When.BEFORE, When.START, When.BEFORE_END, When.END
    ),
    Kind.DATES: (
        When.BEFORE, When.START, When.BEFORE_END, When.END, When.PASSING, When.NOW
    ),
    Kind.CHANGE: (When.NOW, When.ABOVE, When.BELOW),
    Kind.ABSENCE: (When.NOW,),
    Kind.TOTAL: (When.ABOVE, When.NOW),
}  # fmt: skip
_NEWS: Final[dict[Kind, AlertType]] = {
    Kind.EVENT: AlertType.HAPPENED,
    Kind.DATES: AlertType.SCHEDULED,
    Kind.CHANGE: AlertType.CHANGED,
    Kind.ABSENCE: AlertType.MISSING,
    Kind.TOTAL: AlertType.LIMIT,
}
_AT_ONCE: Final = (When.NOW, When.ABOVE, When.BELOW)
_LASTING: Final = (*_AT_ONCE, When.BEFORE, When.START)


@dataclass(slots=True, frozen=True)
class Action:
    """Something to do, and when."""

    what: str
    """`script.good_night`, or `on:light.porch`. Empty when the home has no such thing."""
    when: When = When.NOW
    minutes: int = 15
    limit: float = 0
    sensor: str = ""
    """The door or the motion sensor to wait for."""
    color: str = ""
    """For a light, one of the colors."""
    degrees: float | None = None
    """For a thermostat."""
    back: bool = False
    """Put it back as it was, once it is over or once the person has seen the email."""

    @property
    def entity_id(self) -> str:
        """Return what acts."""
        return self.what.rpartition(":")[2]

    @property
    def prefix(self) -> str:
        """Return what it does, nothing for a script or a scene."""
        return self.what.removesuffix(self.entity_id)

    @property
    def domain(self) -> str:
        """Return what kind of thing acts."""
        return self.entity_id.partition(".")[0]

    @property
    def way(self) -> Way:
        """Return what is asked to a device."""
        return DEVICES[self.domain][self.prefix]


@callback
def moments(hass: HomeAssistant, kind: Kind) -> list[When]:
    """Return when a watch of a kind can act, the most useful first."""
    noticed = bool(sensors(hass))
    return [when for when in _MOMENTS[kind] if when is not When.PASSING or noticed]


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
        "alert": find("binary_sensor", "alert"),
        "others": find("sensor", "next_date", "last_event", "last_email", "status"),
    }


@callback
def possible(hass: HomeAssistant, watch: Watch) -> list[When]:
    """Return when a watch can act today. Its first value may still be to come."""
    entities = _entities(hass, watch)
    needs = {When.NOW: "news", When.ABOVE: "values", When.BELOW: "values", When.PASSING: "alert"}
    able = moments(hass, watch.config.kind)
    return [when for when in able if entities[needs.get(when, "calendar")]]


# ----------------------------------------------------------------------- the automations


class _Writer:
    """Writes the automation that does what the person chose."""

    def __init__(self, hass: HomeAssistant, watch: Watch, action: Action, key: str) -> None:
        self._hass = hass
        self._watch = watch
        self._state = hass.states.get(action.entity_id)
        if self._state and action.degrees is not None:
            action = replace(action, degrees=_accepted(self._state, action.degrees))
        self._action = action
        self._scene = f"scene.{key}"
        entities = _entities(hass, watch)
        self._news, self._calendar = entities["news"][:1], entities["calendar"][:1]
        self._alert, self._values = entities["alert"], entities["values"]
        self._by_date = watch.config.kind is Kind.DATES
        """The home follows the dates, and not what the person has seen."""

    def write(self) -> dict[str, Any]:
        """Return the automation."""
        action, name = self._action, self._state.name if self._state else self._action.entity_id
        triggers, conditions = self._beginning()
        steps = self._steps()
        if action.back and action.when in _LASTING and can_go_back(action.what):
            ends, condition = self._ending()
            triggers += ends
            conditions.append(condition)
            steps = self._there_and_back(steps)
        return {
            "alias": f"{self._watch.config.name} → {name}",
            "description": self._watch.messages.get("made_on_page"),
            "triggers": triggers,
            "conditions": conditions,
            "actions": steps,
            "mode": "queued",
        }

    def _beginning(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Write when to act."""
        action, news = self._action, self._news
        match action.when:
            case When.NOW:
                return [_received(news, _NEWS[self._watch.config.kind])], []
            case When.ABOVE | When.BELOW:
                limit = {action.when.value: action.limit}
                return [{"trigger": "numeric_state", "entity_id": self._values, **limit}], []
            case When.START:
                return [_turned(self._calendar, "on")], []
            case When.END:
                return [_turned(self._calendar, "off")], []
            case When.PASSING:
                return [_turned([action.sensor], "on")], self._still_matters()
        edge = "start" if action.when is When.BEFORE else "end"
        hours, minutes = divmod(action.minutes, 60)
        offset = {"offset": {"hours": hours, "minutes": minutes}, "offset_type": "before"}
        coming = {
            "trigger": f"calendar.event_{edge}ed",
            "target": {"entity_id": self._calendar},
            "options": offset,
        }
        # An email of the last minute: act right away
        late = _received(news, AlertType.SCHEDULED, AlertType.HAPPENED) | {"id": "late"}
        soon = _if(
            f"trigger.id != 'late' or ({edge} is not none and now() < {edge} | as_datetime "
            f"| as_local <= now() + timedelta(minutes={action.minutes + _LATE}))",
            f"{{% set {edge} = state_attr('{news[0]}', '{edge}') %}}",
        )
        return [coming, late], [soon]

    def _still_matters(self) -> list[dict[str, Any]]:
        """Write how to speak to somebody who walks by: while it matters, once an hour."""
        last = "this.attributes.last_triggered"
        rested = _if(f"{last} is none or now() - {last} > timedelta(hours=1)")
        if self._by_date:
            return [_is(self._calendar[0], "on"), rested]
        since = f"state_attr('{self._alert[0]}', 'since') | as_datetime"
        recent = _if(f"now() - {since} < timedelta(days={_FORGET_DAYS})")
        return [_is(self._alert[0], "on"), recent, rested]

    def _steps(self) -> list[dict[str, Any]]:
        """Write what to do."""
        action, domain = self._action, self._action.domain
        target = {"target": {"entity_id": action.entity_id}}
        if domain in RUN:
            return [{"action": f"{domain}.{RUN[domain]}", **target}]
        if action.prefix == SAY:
            language = self._watch.messages.language
            return [announcement(self._hass, action.entity_id, self._words(), language)]
        do = {"action": f"{domain}.{action.way.service}", **target}
        if action.prefix == AGAIN:
            back = {"action": f"{domain}.{DEVICES[domain][ON].service}", **target}
            return [do, {"delay": {"seconds": _REST}}, back]
        if action.prefix == PAUSE:
            # At rest on its dock, a robot has nothing to pause
            return [{"if": [_is(action.entity_id, "cleaning")], "then": [do]}]
        if action.color:
            return [do | {"data": {"color_name": action.color}}]
        if action.degrees is None:
            return [do]
        data = {ATTR_TEMPERATURE: action.degrees}
        heat = {"action": "climate.set_temperature", **target, "data": data}
        if self._state is None or not supports(self._state, CAN_START_HEATING):
            return [heat]
        return [{"if": [_is(action.entity_id, "off")], "then": [do]}, heat]

    def _words(self) -> str:
        """Write what the speaker says."""
        action, messages = self._action, self._watch.messages
        told = f"{{{{ state_attr('{self._news[0]}', 'message') }}}}"
        if not self._calendar or action.when in _AT_ONCE:
            return told
        if action.when is When.PASSING and not self._by_date:
            return f"{{{{ state_attr('{self._alert[0]}', 'message') }}}}"
        label = f"{{{{ state_attr('{self._calendar[0]}', 'message') }}}}"
        if action.when is not When.BEFORE:
            return label if action.when in (When.START, When.PASSING) else told
        hours, minutes = divmod(action.minutes, 60)
        if hours and not minutes:
            return messages.get("say_hours", label=label, hours=hours)
        return messages.get("say_minutes", label=label, minutes=action.minutes)

    def _ending(self) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        """Write when to put things back, provided there is something to put back."""
        over = {"id": "over"}
        kept = f"states['{self._scene}'] is not none"
        if not self._by_date and self._action.when in _AT_ONCE:
            # Ticked off, settled by another email, or simply read
            read = {"trigger": "state", "entity_id": self._alert, "attribute": "read", "to": True}
            ends = [_turned(self._alert, "off") | over, read | over]
            return ends, _if(f"trigger.id != 'over' or {kept}")
        called_off = _received(self._news, AlertType.CANCELLED)
        quiet = f"is_state('{self._calendar[0]}', 'off')"
        ends = [_turned(self._calendar, "off") | over, called_off | over]
        return ends, _if(f"trigger.id != 'over' or ({kept} and {quiet})")

    def _there_and_back(self, steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Keep how the device is before acting, in a scene, and put it back in the end."""
        action, scene, entity_id = self._action, self._scene, self._action.entity_id
        # Somebody may have changed it by hand in the meantime: then it stays that way
        if action.degrees is not None:
            now = f"state_attr('{entity_id}', '{ATTR_TEMPERATURE}') | float(0)"
            untouched = f"({now} - {action.degrees:g}) | abs < 0.6"
        elif action.way.after:
            untouched = f"is_state('{entity_id}', {action.way.after!r})"
        else:
            untouched = f"not is_state('{entity_id}', 'off')"
        # A robot only has something to resume when it was at work
        worth = f" and is_state('{entity_id}', 'cleaning')" if action.domain == "vacuum" else ""
        data = {"scene_id": scene.partition(".")[2], "snapshot_entities": [entity_id]}
        keep = {"action": "scene.create", "data": data}
        restore = {"action": "scene.turn_on", "target": {"entity_id": scene}}
        forget = {"action": "scene.delete", "target": {"entity_id": scene}}
        return [
            {
                "if": [{"condition": "trigger", "id": "over"}],
                "then": [{"if": [_if(untouched)], "then": [restore]}, forget],
                "else": [
                    {"if": [_if(f"states['{scene}'] is none{worth}")], "then": [keep]},
                    *steps,
                ],
            }
        ]


@callback
def automation(hass: HomeAssistant, watch: Watch, action: Action, key: str) -> dict[str, Any]:
    """Write the automation that does what the person chose."""
    return _Writer(hass, watch, action, key).write()


def _accepted(state: State, degrees: float) -> float:
    """Return a temperature that a thermostat accepts."""
    lowest, highest = state.attributes.get("min_temp"), state.attributes.get("max_temp")
    return max(lowest or degrees, min(highest or degrees, degrees))


def _if(test: str, before: str = "") -> dict[str, Any]:
    return {"condition": "template", "value_template": f"{before}{{{{ {test} }}}}"}


def _is(entity_id: str, state: str) -> dict[str, Any]:
    return {"condition": "state", "entity_id": entity_id, "state": state}


def _turned(entity_ids: list[str], state: str) -> dict[str, Any]:
    before = "off" if state == "on" else "on"
    return {"trigger": "state", "entity_id": entity_ids, "from": before, "to": state}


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
