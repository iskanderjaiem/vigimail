"""What the home can do: its scripts and scenes, its speakers, and the devices to act on."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from typing import Any, Final, NamedTuple

from homeassistant.const import (
    ATTR_DEVICE_CLASS,
    ATTR_RESTORED,
    ATTR_SUPPORTED_FEATURES,
    ATTR_TEMPERATURE,
)
from homeassistant.core import HomeAssistant, State, callback
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN
from .speak import speakers

PREFIX: Final = "vigimail_"
"""How what the page made is recognised."""
ON: Final = "on:"
OFF: Final = "off:"
AGAIN: Final = "again:"
PAUSE: Final = "pause:"
SAY: Final = "say:"


class Way(NamedTuple):
    """Something that can be asked to a device."""

    word: str
    """Where the page shows it."""
    service: str
    features: int = 0
    """What the device must support, one of these."""
    after: str | list[str] = ""
    """The state of the device afterwards. Empty when it can be any but `off`."""


RUN: Final = {"script": "turn_on", "scene": "turn_on", "automation": "trigger"}
CAN_SET_DEGREES: Final = 1
CAN_START_HEATING: Final = 256
_SWITCH: Final = {ON: Way("on", "turn_on", after="on"), OFF: Way("off", "turn_off", after="off")}
# No lock, no gate and no alarm: anybody can send an email. The numbers are the features
# that Home Assistant gives to these devices
DEVICES: Final[dict[str, dict[str, Way]]] = {
    "light": _SWITCH,
    "switch": _SWITCH | {AGAIN: Way("again", "turn_off")},
    "climate": {
        ON: Way("on", "turn_on", CAN_SET_DEGREES | CAN_START_HEATING),
        OFF: Way("off", "turn_off", 128, "off"),
    },
    "cover": {
        ON: Way("open", "open_cover", 1, "open"),
        OFF: Way("close", "close_cover", 2, "closed"),
    },
    "vacuum": {
        ON: Way("go", "start", 8192),
        # Some of them go home by themselves after a while
        PAUSE: Way("pause", "pause", 4, ["paused", "idle", "returning", "docked"]),
        OFF: Way("dock", "return_to_base", 16, ["docked", "returning"]),
    },
    "lawn_mower": {ON: Way("go", "start_mowing", 1), OFF: Way("dock", "dock", 4)},
    "water_heater": {ON: Way("on", "turn_on", 8), OFF: Way("off", "turn_off", 8, "off")},
    "humidifier": _SWITCH,
    "fan": _SWITCH,
    "input_boolean": _SWITCH,
}
COLORS: Final = ("red", "orange", "yellow", "green", "blue", "purple", "white")
_COLOR_MODES: Final = {"hs", "rgb", "rgbw", "rgbww", "xy"}
_COVERS: Final = ("awning", "blind", "curtain", "shade", "shutter")
_SPEAKERS: Final = ("assist_satellite", "media_player")
_PEOPLE: Final = ("door", "motion", "occupancy", "opening", "presence")
_KINDS: Final = {
    "climate": "thermostat",
    "input_boolean": "switch",
    "lawn_mower": "robot mower",
    "vacuum": "robot vacuum",
    "water_heater": "water heater",
}
_WORDS: Final = (*RUN, "say", "on", "off", "again", "open", "close", "go", "pause", "dock")
_MOST = 250


class Choice(NamedTuple):
    """Something of the home, as the AI and the page see it."""

    entity_id: str
    name: str
    kind: str


def supports(state: State, feature: int) -> bool:
    """Return if a device has a feature."""
    return bool(int(state.attributes.get(ATTR_SUPPORTED_FEATURES) or 0) & feature)


def can_go_back(what: str) -> bool:
    """Return if a device can be put back as it was."""
    if what.startswith((f"{ON}vacuum.", f"{OFF}lawn_mower.", f"{ON}lawn_mower.")):
        # A robot that has started comes home by itself. A mower cannot resume its work
        return False
    return what.startswith((ON, OFF, PAUSE))


def _ways(state: State) -> dict[str, Way]:
    """Return what can be asked to a device."""
    return {
        prefix: way
        for prefix, way in DEVICES.get(state.domain, {}).items()
        if not way.features or supports(state, way.features)
    }


@callback
def _known(hass: HomeAssistant, domains: Iterable[str]) -> list[State]:
    """Return what is worth showing: neither hidden, nor gone, nor made by Vigimail."""
    registry = er.async_get(hass)

    def is_shown(state: State) -> bool:
        entry = registry.async_get(state.entity_id)
        if entry and (entry.hidden_by or entry.entity_category or entry.platform == DOMAIN):
            return False
        name = state.object_id if state.domain == "scene" else state.attributes.get("id")
        return not state.attributes.get(ATTR_RESTORED) and not str(name).startswith(PREFIX)

    return [
        state
        for domain in domains
        for state in sorted(hass.states.async_all(domain), key=lambda state: state.name.casefold())
        if is_shown(state)
    ]


@callback
def _devices(hass: HomeAssistant) -> list[State]:
    """Return the devices to act on."""
    return [
        state
        for state in _known(hass, DEVICES)
        if _ways(state)
        and (state.domain != "cover" or state.attributes.get(ATTR_DEVICE_CLASS) in _COVERS)
    ]


@callback
def choices(hass: HomeAssistant) -> list[Choice]:
    """Return what the home can do for the AI: what has a name of its own comes first."""

    def kind(state: State) -> str:
        if state.domain == "cover":
            return str(state.attributes[ATTR_DEVICE_CLASS])
        return _KINDS.get(state.domain, state.domain)

    able = [*_known(hass, RUN), *_devices(hass)]
    found = [Choice(state.entity_id, state.name, kind(state)) for state in able]
    return [*found, *_voices(hass)][:_MOST]


@callback
def _voices(hass: HomeAssistant) -> list[Choice]:
    return [
        Choice(target, name, "speaker")
        for target, name in speakers(hass).items()
        if target.partition(".")[0] in _SPEAKERS
    ]


@callback
def sensors(hass: HomeAssistant) -> list[Choice]:
    """Return what notices somebody: doors, motion, presence."""
    return [
        Choice(state.entity_id, state.name, state.attributes[ATTR_DEVICE_CLASS])
        for state in _known(hass, ["binary_sensor"])
        if state.attributes.get(ATTR_DEVICE_CLASS) in _PEOPLE
    ]


def table(found: list[Choice]) -> str:
    """List things for the AI."""
    return "\n".join(
        f"{number} | {choice.kind} | {choice.name[:60]}"
        for number, choice in enumerate(found, start=1)
    )


@callback
def asked(hass: HomeAssistant, choice: Choice, do: str) -> str:
    """Return what the AI wants from something it picked, nothing when it cannot be done."""
    domain = choice.entity_id.partition(".")[0]
    if domain in RUN:
        return choice.entity_id
    prefix = {"off": OFF, "again": AGAIN, "pause": PAUSE}.get(do, ON)
    if domain in _SPEAKERS:
        # To say something, not to stop the music
        return f"{SAY}{choice.entity_id}" if prefix == ON else ""
    state = hass.states.get(choice.entity_id)
    ways = _ways(state) if state else {}
    if prefix == PAUSE and prefix not in ways:
        # It is out of the way on its dock too
        prefix = OFF
    return f"{prefix}{choice.entity_id}" if prefix in ways else ""


@callback
def offers(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Return what the page can offer, by what happens."""
    words: dict[str, list[tuple[str, str, dict[str, Any]]]] = {word: [] for word in _WORDS}
    for state in _known(hass, RUN):
        words[state.domain].append((state.entity_id, state.name, {}))
    for voice in _voices(hass):
        words["say"].append((f"{SAY}{voice.entity_id}", voice.name, {}))
    for state in _devices(hass):
        for prefix, way in _ways(state).items():
            words[way.word].append(
                (f"{prefix}{state.entity_id}", state.name, _details(prefix, state))
            )
    found = []
    for word, listed in words.items():
        names = Counter(name for _, name, _ in listed)
        options = [
            {
                "what": what,
                "name": f"{name} ({what.partition(':')[2] or what})" if names[name] > 1 else name,
                "back": can_go_back(what),
                **details,
            }
            for what, name, details in sorted(listed, key=lambda one: one[1].casefold())
        ]
        if options:
            found.append({"word": word, "options": options})
    return found


def _details(prefix: str, state: State) -> dict[str, Any]:
    """Return what else can be chosen."""
    if prefix != ON:
        return {}
    if state.domain == "light":
        modes = {str(mode) for mode in state.attributes.get("supported_color_modes") or ()}
        return {"color": bool(modes & _COLOR_MODES)}
    if state.domain == "climate" and supports(state, CAN_SET_DEGREES):
        keys = ("min_temp", "max_temp", "target_temp_step", ATTR_TEMPERATURE)
        return {"degrees": [state.attributes.get(key) for key in keys]}
    return {}
