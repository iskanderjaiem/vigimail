"""The Vigimail page: what it shows, and what it can ask for."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    MockUser,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.vigimail import page
from custom_components.vigimail.const import CONF_MORNING, CONF_READ_ALL, DOMAIN
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util

from .conftest import BILLS, DENTIST, NOW, READ_ALL, Setup, bill
from .fake_ai import Brain
from .imap_server import FakeImap


class Browser:
    """Somebody who looks at the page."""

    def __init__(self, hass: HomeAssistant, client: Any, entry: MockConfigEntry) -> None:
        self._hass = hass
        self._client = client
        self._entry = entry
        self.content: dict[str, Any] = {}
        self.texts: dict[str, Any] = {}

    async def open(self, language: str = "en") -> dict[str, Any]:
        """Open the page. Return the mailbox it shows."""
        await self._client.send_json_auto_id({"type": f"{DOMAIN}/page", "language": language})
        assert (await self._client.receive_json(timeout=5))["success"]
        box = await self.look()
        self.texts = self.content.pop("texts")
        return box

    async def look(self) -> dict[str, Any]:
        """Wait for something new on the page."""
        async_fire_time_changed(self._hass, dt_util.utcnow() + timedelta(seconds=1))
        self.content = (await self._client.receive_json(timeout=5))["event"]
        return self.content["mailboxes"][0]

    async def __call__(self, command: str, **details: Any) -> dict[str, Any]:
        """Click on something. Return the answer, or the error."""
        await self._client.send_json_auto_id(
            {"type": f"{DOMAIN}/{command}", "mailbox": self._entry.entry_id, **details}
        )
        while True:
            answer = await self._client.receive_json(timeout=5)
            if answer["type"] == "result":
                return answer["result"] if answer["success"] else answer["error"]


@pytest.fixture
def browse(hass: HomeAssistant, hass_ws_client: Any) -> Any:
    """Return how to look at the page."""

    async def start(entry: MockConfigEntry) -> Browser:
        return Browser(hass, await hass_ws_client(hass), entry)

    return start


async def test_what_the_page_shows(
    hass: HomeAssistant, full: FakeImap, brain: Brain, setup: Setup, browse: Any
) -> None:
    hass.states.async_set(
        "media_player.kitchen", "idle", {"friendly_name": "Kitchen", "supported_features": 512}
    )
    hass.states.async_set(
        "binary_sensor.kitchen", "off", {"friendly_name": "Motion", "device_class": "motion"}
    )
    hass.states.async_set("binary_sensor.leak", "off", {"device_class": "moisture"})
    bill(full, "45,20 €", NOW - timedelta(days=9))
    browser = await browse(await setup(BILLS, options=READ_ALL))
    box = await browser.open()
    assert browser.texts["day_title"] == "Your day"
    assert browser.content["today"] == "2026-12-23"
    assert browser.content["speakers"] == [{"id": "media_player.kitchen", "name": "Kitchen"}]
    assert browser.content["sensors"] == [{"id": "binary_sensor.kitchen", "name": "Motion"}]
    assert box["ready"]
    assert box["connected"]
    assert box["ai"] == "Test AI"
    assert box["morning"]["text"] == "Your day, in a few words."
    assert box["morning"]["at"] == "07:30"
    assert [(moment["label"], moment["hours"]) for moment in box["agenda"]] == [
        ("Parcel", "14:00–16:00"),
        ("Dentist", "17:00"),
    ]
    assert [(note["need"], note["sender"]) for note in box["waiting"]] == [
        ("answer", "Maya"),
        ("pay", "Clear Water"),
    ]
    assert box["waiting"][1]["amount"].replace("\xa0", " ") == "€38.20"
    [watch] = box["watches"]
    assert (watch["name"], watch["line"].replace("\xa0", " ")) == ("Electricity", "€45.20")

    # In the language of the person, not of the home
    other = await browse(hass.config_entries.async_entries(DOMAIN)[0])
    box = await other.open("fr")
    assert other.texts["day_title"] == "Votre journée"
    assert box["waiting"][1]["amount"].replace("\xa0", " ") == "38,20 €"


async def test_only_for_administrators(
    full: FakeImap, brain: Brain, setup: Setup, browse: Any, hass_admin_user: MockUser
) -> None:
    entry = await setup(options=READ_ALL)
    hass_admin_user.groups = []
    browser = await browse(entry)
    assert (await browser("ask", question="Any news?", language="en"))["code"] == "unauthorized"
    with pytest.raises(AssertionError):
        await browser.open()


async def test_a_question(full: FakeImap, brain: Brain, setup: Setup, browse: Any) -> None:
    browser = await browse(await setup(options=READ_ALL))
    brain.plan = {"certain": True, "answer": "It comes between 14:00 and 16:00.", "lines": "1"}
    assert await browser("ask", question="When does my parcel arrive?", language="en") == {
        "text": "It comes between 14:00 and 16:00.",
        "found": True,
        "sources": ["Your parcel · Parcel Pigeon · December 23"],
    }


async def test_what_goes_wrong(
    hass: HomeAssistant, full: FakeImap, brain: Brain, setup: Setup, browse: Any
) -> None:
    entry = await setup(options=READ_ALL)
    browser = await browse(entry)
    question = {"question": "When does my parcel arrive?", "language": "en"}
    brain.next = [HomeAssistantError("quota exceeded")]
    assert await browser("ask", **question) == {"code": "ai_down", "message": "quota exceeded"}
    brain.next = [HomeAssistantError("Quota exceeded. Please retry in 3h0m9.5s.")]
    back = (dt_util.utcnow() + timedelta(hours=3, seconds=10)).isoformat()
    assert await browser("ask", **question) == {"code": "ai_spent", "message": back}
    brain.plan = {"answer": "", "searches": "parcel"}
    full.offline = True
    assert (await browser("ask", **question))["code"] == "mailbox"
    assert (await browser("start", proposal="unknown"))["code"] == "failed"
    hass.states.async_remove("ai_task.test_ai")
    assert (await browser("ask", **question))["code"] == "ai_missing"
    await hass.config_entries.async_unload(entry.entry_id)
    assert (await browser("ask", **question))["code"] == "not_ready"


async def test_a_watch_from_the_page(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup, browse: Any
) -> None:
    for month in (10, 11, 12):
        bill(mailbox, "45,20 €", NOW.replace(month=month, day=14), month)
    entry = await setup()
    browser = await browse(entry)
    await browser.open()
    found = await browser("propose", request="Tell me when my electricity bill changes")
    assert found["name"] == "Electricity"
    assert found["count"] == 3
    assert found["emails"][0] == "Your bill of December 2026 · Kilowatt & Co · December 14"
    assert found["reading"]
    assert not entry.subentries

    asked = len(brain.calls)
    started = await browser("start", proposal=found["id"])
    await hass.async_block_till_done(wait_background_tasks=True)
    [subentry] = entry.subentries.values()
    assert started == {"watch": subentry.subentry_id}
    assert hass.states.get("sensor.electricity").state == "45.2"
    # What was read for the preview is not read again
    assert len(brain.calls) - asked <= 2

    await browser("remove", watch=subentry.subentry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert not entry.subentries
    assert not hass.states.get("sensor.electricity")
    # Clicked twice
    assert await browser("remove", watch=subentry.subentry_id) is None


async def test_only_the_last_proposals(
    mailbox: FakeImap, brain: Brain, setup: Setup, browse: Any
) -> None:
    browser = await browse(await setup())
    keys = [(await browser("propose", request=f"Bill number {n}"))["id"] for n in range(6)]
    assert (await browser("start", proposal=keys[0]))["code"] == "failed"
    assert "watch" in await browser("start", proposal=keys[-1])


async def test_what_is_done(
    hass: HomeAssistant,
    full: FakeImap,
    brain: Brain,
    setup: Setup,
    browse: Any,
    later: Any,
    phone: Any,
) -> None:
    bill(full, "45,20 €", NOW - timedelta(days=40))
    browser = await browse(await setup(BILLS, options=READ_ALL))
    box = await browser.open()
    await browser("done", mail=box["waiting"][0]["mail"])
    assert hass.states.get("sensor.emails_waiting_for_me").state == "1"

    bill(full, "52,90 €", NOW, 12)
    await later(minutes=1)
    assert hass.states.get("binary_sensor.electricity_alert").state == "on"
    await browser("dismiss", watch="watch0")
    assert hass.states.get("binary_sensor.electricity_alert").state == "off"


async def test_the_page_follows(
    hass: HomeAssistant, full: FakeImap, brain: Brain, setup: Setup, browse: Any
) -> None:
    entry = await setup(options=READ_ALL)
    browser = await browse(entry)
    box = await browser.open()
    assert len(box["waiting"]) == 2
    entry.runtime_data.inbox.finish(box["waiting"][0]["mail"])
    assert len((await browser.look())["waiting"]) == 1


async def test_the_settings(
    hass: HomeAssistant, full: FakeImap, brain: Brain, setup: Setup, browse: Any
) -> None:
    entry = await setup()
    browser = await browse(entry)
    await browser.open("fr")
    coordinator = entry.runtime_data
    habit = {
        "on": True,
        "at": "06:45",
        "days": [0, 1],
        "targets": ["media_player.kitchen"],
        "motion": None,
    }
    await browser("settings", settings={"voice": True, "morning": habit})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.options[CONF_MORNING] == habit
    assert entry.options["voice"]
    # Nothing to start again for that
    assert entry.runtime_data is coordinator

    await browser("settings", settings={"read_all": True})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.runtime_data is not coordinator
    assert brain.count("inbox") == 1
    assert "in French (fr)" in brain.last("inbox")
    assert entry.options["daily_limit"] == 40

    for wrong in ({"morning": habit | {"at": "soon"}}, {"password": "x"}, {"voice": "maybe"}):
        assert (await browser("settings", settings=wrong))["code"] == "invalid_format"


async def test_opened_long_after(
    hass: HomeAssistant, full: FakeImap, brain: Brain, setup: Setup, browse: Any, later: Any
) -> None:
    """Everything was read in English, the language of the home: once more in French."""
    entry = await setup(options={CONF_READ_ALL: True})
    await later(minutes=11)
    await later(minutes=16)
    assert "in English (en)" in brain.last("morning")
    assert (brain.count("inbox"), brain.count("morning")) == (1, 1)

    browser = await browse(entry)
    async with entry.runtime_data._work_lock:
        # Busy with something else: the old notes must not be told in the meantime
        await browser.open("fr")
        await asyncio.sleep(0)
    await later(minutes=1)
    assert "in French (fr)" in brain.last("inbox")
    assert "in French (fr)" in brain.last("morning")
    # Not one more than needed
    assert (brain.count("inbox"), brain.count("morning")) == (2, 2)
    # Nothing in the other language in the meantime
    while not (box := await browser.look())["morning"]["text"]:
        pass
    assert box["morning"]["text"] == "Your day, in a few words."
    assert len(box["waiting"]) == 2


async def test_told_once(mailbox: FakeImap, brain: Brain, setup: Setup, browse: Any) -> None:
    """An appointment is not news as well, even after three emails about it."""
    for hours, subject in enumerate(("Reminder", "Confirmed", "Booked")):
        text = "We see you on 24/12/2026 at 17:00."
        when = NOW - timedelta(hours=hours)
        mailbox.add("Smile Clinic <hello@smile.example>", subject, text, when=when)
    brain.gists = dict.fromkeys(("Reminder", "Confirmed", "Booked"), DENTIST)
    browser = await browse(await setup(options=READ_ALL))
    box = await browser.open()
    assert [moment["label"] for moment in box["agenda"]] == ["Dentist"]
    assert box["news"] == []
    assert brain.last("morning").count("Dr Rivera") == 1


async def test_said_now(
    hass: HomeAssistant, full: FakeImap, brain: Brain, setup: Setup, browse: Any
) -> None:
    spoken = async_mock_service(hass, "tts", "speak")
    browser = await browse(await setup(options=READ_ALL))
    assert (await browser("morning", say=["media_player.kitchen"]))["code"] == "failed"
    hass.states.async_set("tts.voice", "unknown")
    answer = await browser("morning", say=["media_player.kitchen"])
    assert answer == {"text": "Your day, in a few words."}
    assert len(spoken) == 1
    brain.day = {"text": "Another way to say it."}
    assert await browser("morning", say=None) == {"text": "Another way to say it."}
    assert len(spoken) == 1


async def test_fresh_when_somebody_looks(
    hass: HomeAssistant, full: FakeImap, brain: Brain, setup: Setup, browse: Any, later: Any
) -> None:
    entry = await setup(options=READ_ALL)
    browser = await browse(entry)
    await browser.open()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert brain.count("morning") == 1
    # The parcel came since then
    await later(until=NOW.replace(hour=17))
    await browser.open()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert brain.count("morning") == 2
    assert "Parcel |" not in brain.last("morning")


async def test_a_mailbox_out_of_reach(
    hass: HomeAssistant, mailbox: FakeImap, setup: Setup, browse: Any
) -> None:
    mailbox.offline = True
    entry = await setup(start=False)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    browser = await browse(entry)
    box = await browser.open()
    assert not box["ready"]
    assert box["reason"]
    assert browser.texts["closed"]


async def test_in_the_menu(hass: HomeAssistant, mailbox: FakeImap, setup: Setup) -> None:
    hass.config.components.add("frontend")
    assert await async_setup_component(hass, "http", {})
    with (
        patch.object(hass.http, "async_register_static_paths", AsyncMock()) as files,
        patch("homeassistant.components.panel_custom.async_register_panel", AsyncMock()) as panel,
        patch("homeassistant.components.frontend.async_remove_panel") as remove,
    ):
        entry = await setup()
        [[served]] = files.call_args.args
        assert served.url_path == "/vigimail_files"
        assert panel.call_count == 1
        shown = panel.call_args.kwargs
        assert shown["frontend_url_path"] == "vigimail"
        assert shown["sidebar_title"] == "Vigimail"
        assert shown["require_admin"]
        assert shown["module_url"].startswith("/vigimail_files/page.js?v=")
        await hass.config_entries.async_reload(entry.entry_id)
        assert panel.call_count == 1
        assert not remove.called
        await hass.config_entries.async_remove(entry.entry_id)
        remove.assert_called_once_with(hass, page.URL)


async def test_a_scenario_from_the_page(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup, browse: Any
) -> None:
    bill(mailbox, "45,20 €", NOW - timedelta(days=9))
    hass.states.async_set("light.porch", "off", {"friendly_name": "Porch"})
    browser = await browse(await setup(BILLS))
    box = await browser.open()
    [watch] = box["watches"]
    assert (watch["whens"], watch["automations"]) == (["now", "above", "below"], [])

    choice = {
        "what": "on:light.porch",
        "when": "above",
        "minutes": 15,
        "limit": 50,
        "sensor": "",
        "color": "red",
        "degrees": None,
        "back": False,
    }
    [group, *_] = (await browser("offers"))["offers"]
    assert group == {
        "word": "on",
        "options": [
            {"what": "on:light.porch", "name": "Porch", "back": True, "color": False},
        ],
    }
    answer = await browser("automation", watch="watch0", **choice)
    assert answer["config"]["alias"] == "Electricity → Porch"
    # The page saves it the way the editor of Home Assistant does
    saved = {"id": answer["id"], **answer["config"]}
    assert await async_setup_component(hass, "automation", {"automation": [saved]})
    hass.bus.async_fire("automation_reloaded")
    [watch] = (await browser.look())["watches"]
    assert watch["automations"] == [
        {"id": answer["id"], "name": "Porch", "on": True, "ours": True},
    ]

    # A bill has no hour, and only the watches of this mailbox can be used
    assert (await browser("automation", watch="watch0", **choice | {"when": "before"}))[
        "code"
    ] == "failed"
    assert (await browser("automation", watch="other", **choice))["code"] == "failed"
    wrongs = ({"what": "light"}, {"when": "whenever"}, {"minutes": 0}, {"color": "mauve"})
    for wrong in (*wrongs, {"what": "open:light.porch"}, {"sensor": "door"}):
        answer = await browser("automation", watch="watch0", **choice | wrong)
        assert answer["code"] == "invalid_format"


async def test_which_door(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup, browse: Any
) -> None:
    hass.states.async_set("light.porch", "off", {"friendly_name": "Porch"})
    waiting = {"name": "To collect", "kind": "event", "instruction": "My parcels to collect"}
    browser = await browse(await setup(waiting | {"senders": ["pigeon.example"]}))
    [watch] = (await browser.open())["watches"]
    # Nothing at home notices that somebody comes by
    assert "passing" not in watch["whens"]
    choice = {
        "watch": "watch0",
        "what": "on:light.porch",
        "when": "passing",
        "minutes": 15,
        "limit": 0,
        "color": "",
        "degrees": None,
        "back": False,
    }
    door = "binary_sensor.front_door"
    assert (await browser("automation", sensor=door, **choice))["code"] == "failed"

    hass.states.async_set(door, "off", {"device_class": "door"})
    brain.understanding = brain.understanding | {"kind": "event"}
    assert "passing" in (await browser("propose", request="My parcels to collect"))["whens"]
    assert (await browser("automation", sensor="", **choice))["code"] == "failed"
    assert (await browser("automation", sensor=door, **choice))["config"]["alias"]


async def test_what_was_understood(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup, browse: Any
) -> None:
    hass.states.async_set("light.porch", "off", {"friendly_name": "Porch"})
    browser = await browse(await setup())
    brain.understanding = brain.understanding | {"then": "turn off the porch"}
    entry = {"number": "1", "do": "off", "color": "", "degrees": ""}
    brain.action = {"actions": [entry], "when": "above", "limit": 50}
    found = await browser("propose", request="Above €50, turn off the porch")
    assert found["then"] == "turn off the porch"
    assert found["whens"] == ["now", "above", "below"]
    assert found["actions"] == [
        {
            "what": "off:light.porch",
            "when": "above",
            "minutes": 15,
            "limit": 50.0,
            "sensor": "",
            "color": "",
            "degrees": None,
            "back": False,
        }
    ]
    assert [group["word"] for group in found["offers"]] == ["on", "off"]
