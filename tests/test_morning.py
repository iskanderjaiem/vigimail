"""The news of the day, on the page and on the speaker."""

from __future__ import annotations

from datetime import datetime, timedelta
import sys
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service

from custom_components.vigimail.const import CONF_MORNING, DOMAIN
from custom_components.vigimail.speak import speakers
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er

from .conftest import BILLS, DENTIST, NOW, READ_ALL, Setup, bill
from .fake_ai import Brain
from .imap_server import FakeImap

SPEAKER = "media_player.kitchen"
MOTION = "binary_sensor.kitchen"
HABIT = {"on": True, "at": "07:30", "days": [0, 1, 2, 3, 4, 5, 6], "targets": [SPEAKER]}
TOMORROW = NOW + timedelta(days=1)


def _at(moment: datetime, hour: int, minute: int = 0) -> datetime:
    return moment.replace(hour=hour, minute=minute)


def _options(**habit: Any) -> dict[str, Any]:
    return {**READ_ALL, CONF_MORNING: HABIT | habit}


@pytest.fixture
def spoken(hass: HomeAssistant) -> list[ServiceCall]:
    """Return what the speaker says."""
    hass.states.async_set(SPEAKER, "idle", {"friendly_name": "Kitchen", "supported_features": 512})
    hass.states.async_set("tts.voice", "unknown")
    return async_mock_service(hass, "tts", "speak")


async def _news(hass: HomeAssistant) -> dict[str, Any]:
    return await hass.services.async_call(DOMAIN, "news", {}, blocking=True, return_response=True)


async def test_every_morning(
    hass: HomeAssistant,
    full: FakeImap,
    brain: Brain,
    setup: Setup,
    later: Any,
    spoken: list[ServiceCall],
) -> None:
    await setup(options=_options())
    # It is nine: better late than never
    assert brain.count("morning") == 1
    [call] = spoken
    assert call.data["entity_id"] == "tts.voice"
    assert call.data["media_player_entity_id"] == SPEAKER
    assert call.data["message"] == "Your day, in a few words."

    facts = brain.last("morning").replace("\xa0", " ")
    assert "Today:\n- 14:00–16:00 | Parcel | Your parcel comes this afternoon." in facts
    assert "Tomorrow:\n- 17:00 | Dentist | Dr Rivera sees you at the clinic." in facts
    said = "The water bill is still to be paid. | €38.20 | email of Tuesday 2026-12-22 | pay"
    assert f"Clear Water | {said}" in facts
    assert "Maya wants to know if Monday suits you. | email of Tuesday 2026-12-22 | answer" in facts

    # Once a day
    await later(hours=1)
    assert len(spoken) == 1
    # Not before the hour, and the page waits for it too
    await later(until=_at(TOMORROW, 7, 29))
    assert (len(spoken), brain.count("morning")) == (1, 1)
    await later(until=_at(TOMORROW, 7, 30))
    assert (len(spoken), brain.count("morning")) == (2, 2)
    assert "Today:\n- 17:00 | Dentist" in brain.last("morning")


async def test_when_somebody_shows_up(
    hass: HomeAssistant,
    full: FakeImap,
    brain: Brain,
    setup: Setup,
    later: Any,
    spoken: list[ServiceCall],
) -> None:
    hass.states.async_set(MOTION, "off")
    await setup(options=_options(motion=MOTION))
    await later(until=_at(TOMORROW, 7, 45))
    assert not spoken
    hass.states.async_set(MOTION, "on")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(spoken) == 1
    hass.states.async_set(MOTION, "off")
    hass.states.async_set(MOTION, "on")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(spoken) == 1

    # Nobody all morning: it says nothing in the evening
    hass.states.async_set(MOTION, "off")
    after = TOMORROW + timedelta(days=1)
    await later(until=_at(after, 7, 45))
    await later(until=_at(after, 18))
    hass.states.async_set(MOTION, "on")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(spoken) == 1


async def test_only_some_days(
    full: FakeImap, brain: Brain, setup: Setup, later: Any, spoken: list[ServiceCall]
) -> None:
    # The 24th is a Thursday
    await setup(options=_options(days=[4]))
    await later(until=_at(TOMORROW, 7, 45))
    assert not spoken
    await later(until=_at(TOMORROW + timedelta(days=1), 7, 45))
    assert len(spoken) == 1


async def test_silent_when_nothing_matters(
    mailbox: FakeImap, brain: Brain, setup: Setup, later: Any, spoken: list[ServiceCall]
) -> None:
    entry = await setup(options=_options())
    assert not spoken
    assert not brain.calls
    assert entry.runtime_data.morning.text == "Nothing important in your emails today."


async def test_without_the_ai(
    hass: HomeAssistant, full: FakeImap, brain: Brain, setup: Setup, later: Any
) -> None:
    brain.day = HomeAssistantError("quota exceeded")
    await setup(options=READ_ALL)
    plain = (
        "Today: Parcel, 14:00–16:00. Tomorrow: Dentist, 17:00. Waiting for you: The water bill "
        "is still to be paid; Maya wants to know if Monday suits you."
    )
    assert (await _news(hass))["text"] == plain
    # An hour that no email gives is not told either
    brain.day = {"text": "Your parcel comes at 18:30."}
    assert (await _news(hass))["text"] == plain
    brain.day = {"text": "Your parcel comes at 14:00."}
    assert (await _news(hass))["text"] == "Your parcel comes at 14:00."


async def test_the_right_weekday_without_the_ai(
    hass: HomeAssistant, full: FakeImap, brain: Brain, setup: Setup
) -> None:
    """What was read before may hold a weekday that the AI guessed."""
    brain.day = HomeAssistantError("quota exceeded")
    entry = await setup(options=READ_ALL)
    for note in entry.runtime_data.inbox.notes:
        note.summary = "The technician comes on Friday 28 December."
    assert "comes on Monday 28 December" in (await _news(hass))["text"]


async def test_written_again_when_something_changed(
    hass: HomeAssistant, full: FakeImap, brain: Brain, setup: Setup, later: Any
) -> None:
    entry = await setup(options=READ_ALL)
    assert await _news(hass) == {"text": "Your day, in a few words.", "empty": False}
    assert brain.count("morning") == 1
    # What the person did is not told again
    for note in list(entry.runtime_data.inbox.notes):
        entry.runtime_data.inbox.finish(note.mail)
    await _news(hass)
    assert brain.count("morning") == 2
    assert "Waits for them" not in brain.last("morning")
    # An email of a minute ago is not left out
    full.add("Smile Clinic <hello@smile.example>", "Two visits", "24/12/2026 at 17:00.", when=NOW)
    brain.gists["Two visits"] = DENTIST | {"what": "Hygienist"}
    await entry.runtime_data.async_refresh()
    await _news(hass)
    assert "Hygienist" in brain.last("morning")


async def test_the_page_before_breakfast(
    full: FakeImap, brain: Brain, setup: Setup, later: Any
) -> None:
    entry = await setup(options=READ_ALL)
    written = entry.runtime_data.morning.written
    await later(until=_at(TOMORROW, 4, 50))
    assert entry.runtime_data.morning.written == written
    await later(until=_at(TOMORROW, 5, 1))
    assert entry.runtime_data.morning.written != written
    assert brain.count("morning") == 2


async def test_the_alerts_of_the_watches(
    mailbox: FakeImap, brain: Brain, setup: Setup, later: Any, phone: list[ServiceCall]
) -> None:
    for month in (10, 11):
        bill(mailbox, "45,20 €", NOW.replace(month=month, day=14), month)
    await setup(BILLS, options=READ_ALL)
    bill(mailbox, "52,90 €", NOW, 12)
    await later(minutes=15)
    await later(until=_at(TOMORROW, 6))
    facts = brain.last("morning").replace("\xa0", " ")
    assert "Alerts:\n- Electricity: €45.20 → €52.90 (+17%)" in facts


async def test_where_the_home_speaks(
    hass: HomeAssistant, full: FakeImap, brain: Brain, setup: Setup, phone: list[ServiceCall]
) -> None:
    satellites = async_mock_service(hass, "assist_satellite", "announce")
    for entity_id, name, features in (
        ("media_player.tv", "TV", 512),
        ("media_player.old", "Old radio", 1),
        (SPEAKER, "Kitchen", 512),
        ("assist_satellite.hall", "Hall", 1),
    ):
        kind = {"device_class": "tv"} if name == "TV" else {}
        attributes = {"friendly_name": name, "supported_features": features, **kind}
        hass.states.async_set(entity_id, "idle", attributes)
    assert list(speakers(hass).values()) == ["Hall", "Kitchen", "TV", "Alex"]

    # Two speakers in the same room
    registry, devices = er.async_get(hass), dr.async_get(hass)
    owner = MockConfigEntry(domain="cast")
    owner.add_to_hass(hass)

    def add(platform: str, model: str) -> None:
        device = devices.async_get_or_create(
            config_entry_id=owner.entry_id, identifiers={(platform, model)}, model=model
        )
        entry = registry.async_get_or_create(
            "media_player", platform, model, device_id=device.id, config_entry=owner
        )
        details = {"friendly_name": "Bedroom", "supported_features": 512}
        hass.states.async_set(entry.entity_id, "idle", details)

    add("cast", "Hub")
    assert "Bedroom" in speakers(hass).values()
    add("cast", "Mini")
    assert list(speakers(hass).values())[1:3] == ["Bedroom (Hub)", "Bedroom (Mini)"]
    add("apple_tv", "Mini")
    names = list(speakers(hass).values())
    assert len({*names}) == len(names)

    entry: MockConfigEntry = await setup(options=READ_ALL)
    morning = entry.runtime_data.morning
    await morning.async_say(("assist_satellite.hall", "notify.mobile_app_alex"))
    assert satellites[0].data["message"] == "Your day, in a few words."
    assert phone[0].data["message"] == "Your day, in a few words."
    assert phone[0].data["title"] == "Your day"

    # A speaker needs a voice
    await morning.async_say((SPEAKER,))
    with pytest.raises(HomeAssistantError):
        await morning.async_say((SPEAKER,), strict=True)


async def test_a_voice_that_speaks_the_language(
    hass: HomeAssistant, full: FakeImap, brain: Brain, setup: Setup, spoken: list[ServiceCall]
) -> None:
    """The assistant speaks English, the news are in French."""
    english = SimpleNamespace(tts_engine="tts.voice", tts_language="en-US", tts_voice="Amy")
    french = SimpleNamespace(tts_engine="tts.other", tts_language="fr-FR", tts_voice="Remi")
    known: list[Any] = [english, french]
    assist = SimpleNamespace(
        async_get_pipeline=lambda _: english, async_get_pipelines=lambda _: known
    )
    entry = await setup(options=READ_ALL | {"language": "fr"})
    morning = entry.runtime_data.morning
    hass.config.components.add("assist_pipeline")
    with patch.dict(sys.modules, {"homeassistant.components.assist_pipeline": assist}):
        await morning.async_say((SPEAKER,))
        assert spoken[-1].data["entity_id"] == "tts.other"
        assert spoken[-1].data["options"] == {"voice": "Remi"}

        # No French assistant: the same engine, with another accent
        known.remove(french)
        engine = SimpleNamespace(supported_languages=["en-US", "fr-CA", "fr-FR"])
        voices = SimpleNamespace(get_engine_instance=lambda *_: engine)
        hass.config.components.add("tts")
        hass.config.country = "FR"
        with patch.dict(sys.modules, {"homeassistant.components.tts": voices}):
            await morning.async_say((SPEAKER,))
            assert spoken[-1].data["entity_id"] == "tts.voice"
            assert spoken[-1].data["language"] == "fr-FR"
            assert "options" not in spoken[-1].data
            # Better an accent than silence
            engine.supported_languages = ["en-US"]
            await morning.async_say((SPEAKER,))
            assert "language" not in spoken[-1].data
