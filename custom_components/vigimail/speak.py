"""Say something aloud: on a voice satellite, on a speaker, or as a notification."""

from __future__ import annotations

import re
from typing import Any

from homeassistant.const import ATTR_DEVICE_CLASS, ATTR_RESTORED, ATTR_SUPPORTED_FEATURES
from homeassistant.core import HomeAssistant, State, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er

from .alerts import async_send, notify_targets
from .const import DOMAIN, LOGGER

# Written here rather than imported: these components need libraries that a small Home
# Assistant does not have
_CAN_ANNOUNCE = 1
_CAN_PLAY = 512
_QUIET = ("tv", "receiver")


@callback
def speakers(hass: HomeAssistant) -> dict[str, str]:
    """Return what can speak, the satellites and the speakers first, then the phones."""

    def rank(state: State) -> tuple[bool, bool, str]:
        quiet = state.attributes.get(ATTR_DEVICE_CLASS) in _QUIET
        return state.domain != "assist_satellite", quiet, state.name.casefold()

    able = [
        state
        for domain, feature in (
            ("assist_satellite", _CAN_ANNOUNCE),
            ("media_player", _CAN_PLAY),
        )
        for state in hass.states.async_all(domain)
        if state.attributes.get(ATTR_SUPPORTED_FEATURES, 0) & feature
        and not state.attributes.get(ATTR_RESTORED)
    ]
    found = {state.entity_id: state.name for state in sorted(able, key=rank)} | notify_targets(hass)
    same: dict[str, list[str]] = {}
    for target, name in found.items():
        same.setdefault(name, []).append(target)
    for name, targets in same.items():
        if len(targets) > 1:
            marks = _marks(hass, targets)
            found |= {target: f"{name} ({mark})" for target, mark in marks.items()}
    return found


@callback
def _marks(hass: HomeAssistant, targets: list[str]) -> dict[str, str]:
    """Tell two speakers of the same room apart: by their model, or else by their maker."""
    entities, devices = er.async_get(hass), dr.async_get(hass)
    known = [entities.async_get(target) for target in targets]
    owners = [devices.async_get(entry.device_id or "") if entry else None for entry in known]
    for marks in (
        [device.model if device else None for device in owners],
        [entry.platform.replace("_", " ") if entry else None for entry in known],
        [target.partition(".")[2] for target in targets],
    ):
        if all(marks) and len({*marks}) == len(targets):
            return {target: str(mark) for target, mark in zip(targets, marks, strict=True)}
    return {}


def _speaks(code: str | None, language: str) -> bool:
    """Return if `fr-FR` is a way to speak `fr`."""
    return re.split("[-_]", (code or "").lower())[0] == re.split("[-_]", language.lower())[0]


@callback
def _accent(hass: HomeAssistant, engine: str, language: str) -> str | None:
    """Return how an engine calls a language, the one of the country first."""
    if "tts" not in hass.config.components:
        return None
    from homeassistant.components.tts import get_engine_instance  # noqa: PLC0415 - heavy

    codes = getattr(get_engine_instance(hass, engine), "supported_languages", None) or ()
    known = [code for code in codes if _speaks(code, language)]
    here = f"{re.split('[-_]', language)[0]}-{hass.config.country}"
    for wanted in (language, here):
        if found := [code for code in known if code.lower().replace("_", "-") == wanted.lower()]:
            return found[0]
    return next(iter(known), None)


@callback
def _voice(hass: HomeAssistant, language: str) -> dict[str, Any]:
    """Return a voice that speaks a language: the one of an assistant, or else any other."""
    pipelines: list[Any] = []
    if "assist_pipeline" in hass.config.components:
        from homeassistant.components.assist_pipeline import async_get_pipeline, async_get_pipelines  # noqa: PLC0415 - heavy

        pipelines = [async_get_pipeline(hass), *async_get_pipelines(hass)]
    able = [
        pipeline
        for pipeline in pipelines
        if pipeline.tts_engine and pipeline.tts_engine.startswith("tts.")
    ]
    for pipeline in able:
        if _speaks(pipeline.tts_language, language):
            voice = {"entity_id": pipeline.tts_engine, "language": pipeline.tts_language}
            if pipeline.tts_voice:
                voice["options"] = {"voice": pipeline.tts_voice}
            return voice
    engines = [pipeline.tts_engine for pipeline in able]
    engines += sorted(hass.states.async_entity_ids("tts"))
    for engine in engines:
        if accent := _accent(hass, engine, language):
            return {"entity_id": engine, "language": accent}
    if engines:
        return {"entity_id": engines[0]}
    raise HomeAssistantError(translation_domain=DOMAIN, translation_key="no_voice")


@callback
def announcement(hass: HomeAssistant, target: str, text: str, language: str) -> dict[str, Any]:
    """Return the action that says something on a satellite or a speaker."""
    if target.startswith("assist_satellite."):
        name, owner, data = "assist_satellite.announce", target, {"message": text}
    else:
        voice = _voice(hass, language)
        name, owner = "tts.speak", voice.pop("entity_id")
        data = {"media_player_entity_id": target, "message": text, **voice}
    return {"action": name, "target": {"entity_id": owner}, "data": data}


async def async_speak(
    hass: HomeAssistant,
    target: str,
    text: str,
    *,
    title: str,
    language: str,
    strict: bool = False,
) -> None:
    """Say a text. Problems are only raised when somebody waits for it."""
    try:
        if target.partition(".")[0] in ("assist_satellite", "media_player"):
            step = announcement(hass, target, text, language)
            domain, _, service = step["action"].partition(".")
            data = step["target"] | step["data"]
            await hass.services.async_call(domain, service, data, blocking=True)
        else:
            await async_send(hass, target, text, title, {"tag": "vigimail-morning"})
    except HomeAssistantError as err:
        if strict:
            raise
        LOGGER.warning("%s could not speak: %s", target, err)
