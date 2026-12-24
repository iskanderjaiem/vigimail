"""From an email to the home: the blueprints, and the recipes of the documentation."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path
import re
from typing import Any
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.vigimail.actions import Action, When, automation, linked, possible
from custom_components.vigimail.devices import asked, can_go_back, choices, offers, sensors, table
from custom_components.vigimail.discovery import async_propose
from homeassistant.components.automation.config import AUTOMATION_BLUEPRINT_SCHEMA
from homeassistant.components.blueprint.models import Blueprint, DomainBlueprints
from homeassistant.const import EntityCategory, Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util.yaml import load_yaml_dict, parse_yaml

from .conftest import NOW, Setup, bill
from .fake_ai import Brain
from .imap_server import FakeImap

ROOT = Path(__file__).parent.parent
FOLDER = ROOT / "blueprints" / "automation"
RECIPES = re.findall(
    r"```yaml\n(automation:.*?)```", (ROOT / "docs" / "automations.md").read_text("utf-8"), re.S
)
PARIS = ZoneInfo("Europe/Paris")
GROCERIES = {
    "name": "Groceries",
    "kind": "dates",
    "instruction": "Put my grocery deliveries in the calendar",
    "senders": ["orders@greengrocer.example"],
    "remind_days": [],
}


@pytest.fixture(autouse=True)
def folder() -> Iterator[None]:
    """Read the blueprints of this repository."""

    def load(self: DomainBlueprints, path: str) -> Blueprint:
        data = load_yaml_dict(str(FOLDER / path))
        return Blueprint(
            data, expected_domain="automation", path=path, schema=AUTOMATION_BLUEPRINT_SCHEMA
        )

    with patch.object(DomainBlueprints, "_load_blueprint", load):
        yield


@pytest.fixture
def steps(hass: HomeAssistant) -> list[str]:
    """Return what the home did."""
    done: list[str] = []

    async def note(call: ServiceCall) -> None:
        done.append(call.data["what"])

    hass.services.async_register("test", "do", note)
    return done


def _do(what: str) -> list[dict[str, Any]]:
    return [{"action": "test.do", "data": {"what": what}}]


async def _use(hass: HomeAssistant, name: str, **inputs: Any) -> None:
    blueprint = {"path": f"vigimail/{name}.yaml", "input": inputs}
    config = {"automation": {"use_blueprint": blueprint}}
    assert await async_setup_component(hass, "automation", config)
    await hass.async_block_till_done()
    assert hass.states.async_entity_ids("automation")


async def _stop(hass: HomeAssistant) -> None:
    everything = {"entity_id": "all"}
    await hass.services.async_call("automation", "turn_off", everything, blocking=True)


def _slot(box: FakeImap, brain: Brain, when: datetime, start: str, end: str) -> None:
    written = f"24/12/2026 {start} - {end}"
    slot = {
        "label": "Grocery delivery",
        "start": f"2026-12-24 {start}",
        "end": f"2026-12-24 {end}",
        "written": written,
    }
    brain.read = lambda *_: {"relevant": True, "items": [slot], "summary": "They come."}
    sender = "Green Grocer <orders@greengrocer.example>"
    box.add(sender, "Your order", f"We deliver on {written}", when=when)


async def _wait(hass: HomeAssistant, freezer: Any, hour: int, minute: int = 0) -> None:
    """Let the time pass, a minute after the other as it does."""
    goal = datetime(2026, 12, 24, hour, minute, 1, tzinfo=PARIS)
    while datetime.now(PARIS) < goal:
        freezer.move_to(min(goal, datetime.now(PARIS) + timedelta(minutes=5)))
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)


@pytest.fixture
async def morning(freezer: Any) -> None:
    """Start on the morning of the delivery."""
    freezer.move_to(datetime(2026, 12, 24, 9, tzinfo=PARIS))


@pytest.mark.usefixtures("morning")
async def test_before_during_and_after(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    steps: list[str],
    freezer: Any,
) -> None:
    _slot(mailbox, brain, datetime(2026, 12, 23, 9, tzinfo=PARIS), "11:00", "12:00")
    await setup(GROCERIES)
    await _use(
        hass,
        "around",
        calendar="calendar.groceries",
        notice={"minutes": 20},
        before=_do("porch light on"),
        start=_do("vacuum paused"),
        end=_do("porch light off"),
    )
    await _wait(hass, freezer, 10, 30)
    assert not steps
    await _wait(hass, freezer, 10, 50)
    assert steps == ["porch light on"]
    await _wait(hass, freezer, 11, 5)
    assert steps == ["porch light on", "vacuum paused"]
    await _wait(hass, freezer, 12, 5)
    assert steps == ["porch light on", "vacuum paused", "porch light off"]
    await _stop(hass)


@pytest.mark.usefixtures("morning")
async def test_an_email_that_comes_late(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    steps: list[str],
    freezer: Any,
) -> None:
    await setup(GROCERIES)
    await _use(
        hass,
        "around",
        calendar="calendar.groceries",
        before=_do("before"),
        start=_do("start"),
        end=_do("end"),
    )
    # The driver is ten minutes away
    _slot(mailbox, brain, datetime(2026, 12, 24, 9, tzinfo=PARIS), "09:26", "09:40")
    await _wait(hass, freezer, 9, 17)
    assert steps == ["before"]
    # In the end, nobody comes
    brain.read = lambda *_: {"relevant": True, "cancelled": "1", "summary": "Sorry."}
    mailbox.add(
        "Green Grocer <orders@greengrocer.example>",
        "Sorry",
        "Your order is cancelled.",
        when=datetime(2026, 12, 24, 9, 18, tzinfo=PARIS),
    )
    await hass.services.async_call("vigimail", "check_now", blocking=True)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert steps == ["before", "end"]
    await _wait(hass, freezer, 10)
    assert steps == ["before", "end"]
    await _stop(hass)


async def test_a_watch_that_speaks_up(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup, steps: list[str]
) -> None:
    text = "Our sensors found a leak."
    brain.read = lambda *_: {"news": "yes", "quote": text, "summary": "A leak!"}
    leak = {"name": "Leak", "kind": "event", "senders": ["water.example"], "instruction": "Leaks"}
    await setup(leak)
    await _use(
        hass,
        "alert",
        alerts=["event.leak_last_alert"],
        kinds=["happened"],
        actions=_do("{{ title }}: {{ message }}"),
    )
    mailbox.add("Water <alert@water.example>", "Leak", text)
    await hass.services.async_call("vigimail", "check_now", blocking=True)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert steps == ["Leak: A leak!"]
    await _stop(hass)


@pytest.mark.parametrize("recipe", RECIPES)
async def test_recipes(hass: HomeAssistant, recipe: str) -> None:
    """Home Assistant accepts what the documentation says to copy."""
    assert await async_setup_component(hass, "automation", parse_yaml(recipe))
    await hass.async_block_till_done()
    [entity_id] = hass.states.async_entity_ids("automation")
    assert hass.states.get(entity_id).state == "on"
    await _stop(hass)


# ------------------------------------------------------------- scenarios made on the page


@pytest.fixture
async def home(hass: HomeAssistant, steps: list[str]) -> None:
    """Give the home a script, a scene and some devices."""
    script = {"delivery": {"alias": "Delivery", "sequence": _do("delivery")}}
    assert await async_setup_component(hass, "script", {"script": script})
    for entity_id, name in (
        ("scene.movie", "Movie"),
        ("light.porch", "Porch"),
        ("switch.pump", "Pump"),
        ("lock.door", "Door"),
        ("cover.garage", "Garage"),
        ("alarm_control_panel.home", "Alarm"),
    ):
        hass.states.async_set(entity_id, "off", {"friendly_name": name})

    async def note(call: ServiceCall) -> None:
        [entity_id] = call.data["entity_id"]
        steps.append(f"{call.domain}.{call.service} {entity_id}")

    for name in ("scene.turn_on", "light.turn_on", "light.turn_off"):
        hass.services.async_register(*name.split("."), note)


async def _link(hass: HomeAssistant, entry: MockConfigEntry, action: Action) -> dict[str, Any]:
    """Do what the page does."""
    [watch] = entry.runtime_data.watches.values()
    assert action.when in possible(hass, watch)
    config = {"id": "vigimail_1", **automation(hass, watch, action, "vigimail_1")}
    assert await async_setup_component(hass, "automation", {"automation": [config]})
    await hass.async_block_till_done()
    [entity_id] = hass.states.async_entity_ids("automation")
    assert hass.states.get(entity_id).state == "on"
    [found] = linked(hass, watch)
    return found


@pytest.mark.usefixtures("morning", "home")
@pytest.mark.parametrize(
    ("when", "minutes", "before", "after"),
    [
        ("before", 30, (10, 25), (10, 31)),
        ("start", 1, (10, 55), (11, 1)),
        ("end", 1, (11, 55), (12, 1)),
    ],
)
async def test_a_scenario_around_a_delivery(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    steps: list[str],
    freezer: Any,
    when: str,
    minutes: int,
    before: tuple[int, int],
    after: tuple[int, int],
) -> None:
    _slot(mailbox, brain, datetime(2026, 12, 23, 9, tzinfo=PARIS), "11:00", "12:00")
    entry = await setup(GROCERIES)
    found = await _link(hass, entry, Action("script.delivery", When(when), minutes))
    assert found == {"id": "vigimail_1", "name": "Delivery", "on": True, "ours": True}
    await _wait(hass, freezer, *before)
    assert not steps
    await _wait(hass, freezer, *after)
    assert steps == ["delivery"]
    await _wait(hass, freezer, 13)
    assert steps == ["delivery"]
    await _stop(hass)


@pytest.mark.usefixtures("morning", "home")
async def test_a_scenario_for_an_email_that_comes_late(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    steps: list[str],
    freezer: Any,
) -> None:
    entry = await setup(GROCERIES)
    await _link(hass, entry, Action("on:light.porch", When.BEFORE, 30))
    # Tomorrow's delivery can wait, the driver who is ten minutes away cannot
    sent = datetime(2026, 12, 24, 9, tzinfo=PARIS)
    _slot(mailbox, brain, sent, "18:00", "20:00")
    await _wait(hass, freezer, 9, 17)
    assert not steps
    _slot(mailbox, brain, sent, "09:40", "09:50")
    await _wait(hass, freezer, 9, 34)
    assert steps == ["light.turn_on light.porch"]
    await _stop(hass)


BILL = {
    "name": "Internet",
    "kind": "change",
    "instruction": "Tell me when my internet bill changes",
    "senders": ["billing@kilowatt.example"],
}


@pytest.mark.usefixtures("home")
@pytest.mark.parametrize(
    ("when", "amount", "runs"),
    [
        ("now", "46,00 €", True),
        ("now", "45,20 €", False),
        ("above", "50,10 €", True),
        ("above", "46,00 €", False),
        ("below", "39,00 €", True),
        ("below", "46,00 €", False),
    ],
)
async def test_a_scenario_when_a_price_changes(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    later: Any,
    steps: list[str],
    when: str,
    amount: str,
    runs: bool,
) -> None:
    bill(mailbox, "45,20 €", NOW - timedelta(days=30))
    entry = await setup(BILL)
    limit = {"above": 50, "below": 40}.get(when, 0)
    await _link(hass, entry, Action("scene.movie", When(when), 15, limit))
    bill(mailbox, amount, NOW, 2)
    await later(minutes=1)
    assert steps == (["scene.turn_on scene.movie"] if runs else [])
    await _stop(hass)


@pytest.mark.usefixtures("home")
async def test_a_scenario_when_an_email_does_not_come(
    hass: HomeAssistant, mailbox: FakeImap, setup: Setup, later: Any, steps: list[str]
) -> None:
    backup = {
        "name": "Backup",
        "kind": "absence",
        "senders": ["nas@home.example"],
        "expect": "silence",
        "expect_days": 2,
    }
    entry = await setup(backup)
    await _link(hass, entry, Action("off:light.porch"))
    await later(days=1)
    assert not steps
    await later(days=2)
    assert steps == ["light.turn_off light.porch"]
    await _stop(hass)


@pytest.mark.usefixtures("home")
async def test_what_the_home_can_do(
    hass: HomeAssistant, mailbox: FakeImap, setup: Setup, steps: list[str]
) -> None:
    registry = er.async_get(hass)
    hidden = registry.async_get_or_create(
        "switch", "test", "1", suggested_object_id="led", entity_category=EntityCategory.CONFIG
    )
    for entity_id, name, given in (
        (hidden.entity_id, "LED", {}),
        ("light.strip", "Strip", {"supported_color_modes": ["rgb"]}),
        ("cover.bedroom", "Bedroom", {"device_class": "shutter", "supported_features": 3}),
        ("cover.garden", "Garden gate", {"device_class": "gate", "supported_features": 3}),
        ("vacuum.robot", "Robot", {"supported_features": 16}),
        ("climate.living", "Living room", {"supported_features": 1, "min_temp": 7, "max_temp": 30}),
        ("media_player.kitchen", "Kitchen", {"supported_features": 512}),
        ("scene.vigimail_1", "Before", {}),
        ("binary_sensor.front", "Front door", {"device_class": "door"}),
        ("binary_sensor.leak", "Leak", {"device_class": "moisture"}),
    ):
        hass.states.async_set(entity_id, "off", {"friendly_name": name, **given})
    hass.states.async_set("switch.pump", "off", {"friendly_name": "Porch"})

    # No lock, no gate and no alarm: anybody can send an email
    found = choices(hass)
    assert table(found).splitlines() == [
        "1 | script | Delivery",
        "2 | scene | Movie",
        "3 | light | Porch",
        "4 | light | Strip",
        "5 | switch | Porch",
        "6 | thermostat | Living room",
        "7 | shutter | Bedroom",
        "8 | robot vacuum | Robot",
        "9 | speaker | Kitchen",
    ]
    assert table(sensors(hass)) == "1 | door | Front door"
    wanted = {
        (1, "off"): "script.delivery",
        (3, "off"): "off:light.porch",
        (5, "again"): "again:switch.pump",
        (9, "on"): "say:media_player.kitchen",
        # It speaks, and leaves the music alone
        (9, "pause"): "",
        (7, ""): "on:cover.bedroom",
        # This one can only go back to its dock
        (8, "off"): "off:vacuum.robot",
        (8, "pause"): "off:vacuum.robot",
        (8, "on"): "",
    }
    assert {(n, do): asked(hass, found[n - 1], do) for n, do in wanted} == wanted
    # A robot that has started comes home by itself
    assert not can_go_back("on:vacuum.robot")
    assert can_go_back("pause:vacuum.robot")

    words = {group["word"]: group["options"] for group in offers(hass)}
    assert list(words) == [
        "script", "scene", "say", "on", "off", "again", "open", "close", "dock"
    ]  # fmt: skip
    assert words["on"] == [
        {
            "what": "on:climate.living",
            "name": "Living room",
            "back": True,
            "degrees": [7, 30, None, None],
        },
        {"what": "on:light.porch", "name": "Porch (light.porch)", "back": True, "color": False},
        {"what": "on:switch.pump", "name": "Porch (switch.pump)", "back": True},
        {"what": "on:light.strip", "name": "Strip", "back": True, "color": True},
    ]
    assert words["say"] == [{"what": "say:media_player.kitchen", "name": "Kitchen", "back": False}]
    assert words["dock"] == [{"what": "off:vacuum.robot", "name": "Robot", "back": True}]
    assert words["script"] == [{"what": "script.delivery", "name": "Delivery", "back": False}]


@pytest.mark.usefixtures("home")
async def test_a_scenario_in_the_sentence(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup
) -> None:
    hass.states.async_set("binary_sensor.front", "off", {"device_class": "door"})
    hass.states.async_set("light.strip", "off", {"supported_color_modes": ["rgb"]})
    hass.states.async_set("climate.living", "heat", {"supported_features": 1})
    entry = await setup()
    brain.understanding = {
        "name": "Video calls",
        "kind": "dates",
        "search_words": "zoom",
        "then": "turn the strip red and run the delivery script",
    }
    brain.action = {
        "actions": [
            {"number": "4", "do": "on", "color": "Red", "degrees": ""},
            {"number": "1", "do": "", "color": "mauve", "degrees": "0"},
            {"number": "0"},
            {"number": "99"},
            "nonsense",
        ],
        "when": "start",
        "minutes": 0,
        "limit": 0,
        "sensor": "1",
        "back": True,
    }
    request = "During my video calls, turn the strip red and run the delivery script."
    proposal = await async_propose(entry.runtime_data, request)
    assert proposal.actions == [
        Action("on:light.strip", When.START, color="red", back=True),
        Action("script.delivery", When.START, back=True),
    ]
    # The AI that reads the emails has nothing to do with the home
    assert proposal.watch.instruction == "During my video calls"
    assert "2 | scene | Movie" in brain.last("action")
    assert "1 | door | front" in brain.last("action")

    brain.action = {"actions": [{"number": "6", "do": "on", "degrees": "20,5 °C"}], "when": "end"}
    proposal = await async_propose(entry.runtime_data, request)
    assert proposal.actions == [Action("on:climate.living", When.END, degrees=20.5)]

    brain.action = {"actions": [{"number": "1"}], "when": "passing", "sensor": "1"}
    proposal = await async_propose(entry.runtime_data, request)
    assert proposal.actions == [
        Action("script.delivery", When.PASSING, sensor="binary_sensor.front")
    ]

    # Nothing that fits, or an AI that does not answer: the person chooses
    brain.action = {"actions": [], "when": "whenever", "minutes": 0}
    proposal = await async_propose(entry.runtime_data, request)
    assert proposal.actions == [Action("")]
    brain.understanding["then"] = "Put my parcels in the calendar"
    proposal = await async_propose(entry.runtime_data, "Put my parcels in the calendar!")
    assert (proposal.actions, proposal.then) == ([], "")
    brain.understanding["then"] = "run the delivery script 10 minutes before"
    brain.action = HomeAssistantError("quota exceeded")
    proposal = await async_propose(entry.runtime_data, request)
    assert (proposal.actions, proposal.then) == ([], brain.understanding["then"])


# ------------------------------------------------------------------ with real devices


@pytest.fixture
async def devices(hass: HomeAssistant) -> None:
    """Give the home devices that behave like real ones."""
    platforms = [
        Platform.CLIMATE, Platform.COVER, Platform.LIGHT, Platform.SWITCH, Platform.VACUUM
    ]  # fmt: skip
    where = "homeassistant.components.demo.COMPONENTS_WITH_CONFIG_ENTRY_DEMO_PLATFORM"
    with patch(where, platforms):
        assert await async_setup_component(hass, "demo", {})
        await hass.async_block_till_done()
    assert await async_setup_component(hass, "scene", {})
    await hass.async_block_till_done()


async def _call(hass: HomeAssistant, name: str, **data: Any) -> None:
    await hass.services.async_call(*name.split("."), data, blocking=True)
    await hass.async_block_till_done()


LAMP = "light.bed_light"


@pytest.mark.usefixtures("devices")
@pytest.mark.parametrize("how", ["read", "ticked off", "by hand"])
async def test_an_alert_lamp(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup, later: Any, how: str
) -> None:
    """Red until the person has seen the email, then as it was."""
    await _call(hass, "light.turn_on", entity_id=LAMP, brightness=90, color_name="blue")
    before = hass.states.get(LAMP).attributes["rgb_color"]
    bill(mailbox, "39,99 €", NOW - timedelta(days=30))
    entry = await setup(BILL)
    action = Action(f"on:{LAMP}", When.ABOVE, limit=40, color="red", back=True)
    await _link(hass, entry, action)
    bill(mailbox, "49,99 €", NOW, 2)
    await later(minutes=1)
    assert hass.states.get(LAMP).attributes["rgb_color"] == (255, 0, 0)
    alert = hass.states.get("binary_sensor.internet_alert")
    assert (alert.state, alert.attributes["read"]) == ("on", False)

    if how == "read":
        mailbox.mails[-1].seen = True
        await later(minutes=1)
        # Read is not settled: the alert waits for the person
        alert = hass.states.get("binary_sensor.internet_alert")
        assert (alert.state, alert.attributes["read"]) == ("on", True)
    elif how == "ticked off":
        entry.runtime_data.async_dismiss("watch0")
    else:
        await _call(hass, "light.turn_off", entity_id=LAMP)
        entry.runtime_data.async_dismiss("watch0")
    await hass.async_block_till_done()
    lamp = hass.states.get(LAMP)
    if how == "by hand":
        # Nobody wants a lamp that turns on by itself in the night
        assert lamp.state == "off"
    else:
        assert (lamp.state, lamp.attributes["brightness"]) == ("on", 90)
        assert lamp.attributes["rgb_color"] == before
    assert hass.states.get("scene.vigimail_1") is None
    await _stop(hass)


@pytest.mark.usefixtures("devices", "morning")
@pytest.mark.parametrize("called_off", [False, True])
async def test_during_a_call(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    freezer: Any,
    called_off: bool,
) -> None:
    await _call(hass, "light.turn_off", entity_id=LAMP)
    _slot(mailbox, brain, datetime(2026, 12, 23, 9, tzinfo=PARIS), "11:00", "12:00")
    entry = await setup(GROCERIES)
    await _link(hass, entry, Action(f"on:{LAMP}", When.BEFORE, 10, color="red", back=True))
    await _wait(hass, freezer, 10, 45)
    assert hass.states.get(LAMP).state == "off"
    await _wait(hass, freezer, 10, 52)
    assert hass.states.get(LAMP).attributes["rgb_color"] == (255, 0, 0)
    if called_off:
        brain.read = lambda *_: {"relevant": True, "cancelled": "1", "summary": "Sorry."}
        sent = datetime(2026, 12, 24, 10, 53, tzinfo=PARIS)
        sender = "Green Grocer <orders@greengrocer.example>"
        mailbox.add(sender, "Sorry", "It is cancelled.", when=sent)
        await _call(hass, "vigimail.check_now")
        await hass.async_block_till_done(wait_background_tasks=True)
    else:
        await _wait(hass, freezer, 11, 55)
        assert hass.states.get(LAMP).state == "on"
        await _wait(hass, freezer, 12, 5)
    assert hass.states.get(LAMP).state == "off"
    assert hass.states.get("scene.vigimail_1") is None
    await _stop(hass)


@pytest.mark.usefixtures("devices", "morning")
async def test_a_warm_home(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup, freezer: Any
) -> None:
    """An hour and a half before the end, even when the heating was off."""
    await _call(hass, "climate.turn_off", entity_id="climate.hvac")
    _slot(mailbox, brain, datetime(2026, 12, 23, 9, tzinfo=PARIS), "11:00", "14:00")
    entry = await setup(GROCERIES)
    # Home Assistant looks every 15 minutes, never on the hour as the tests do
    freezer.tick(7)
    await _link(hass, entry, Action("on:climate.hvac", When.BEFORE_END, 90, degrees=99))
    await _wait(hass, freezer, 12, 25)
    assert hass.states.get("climate.hvac").state == "off"
    await _wait(hass, freezer, 12, 31)
    heating = hass.states.get("climate.hvac")
    assert heating.state != "off"
    # No more than the thermostat accepts
    assert heating.attributes["temperature"] == heating.attributes["max_temp"]
    await _stop(hass)


@pytest.mark.usefixtures("devices", "morning")
@pytest.mark.parametrize("before", ["cleaning", "docked"])
@pytest.mark.parametrize(("do", "during"), [("pause", "paused"), ("off", "docked")])
async def test_a_robot_out_of_the_way(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    freezer: Any,
    before: str,
    do: str,
    during: str,
) -> None:
    """It gets a break, and goes on with its work, if any, when the call is over."""
    robot = "vacuum.demo_vacuum_0_ground_floor"
    service = "start" if before == "cleaning" else "return_to_base"
    await _call(hass, f"vacuum.{service}", entity_id=robot)
    _slot(mailbox, brain, datetime(2026, 12, 23, 9, tzinfo=PARIS), "11:00", "14:00")
    entry = await setup(GROCERIES)
    await _link(hass, entry, Action(f"{do}:{robot}", When.START, back=True))
    await _wait(hass, freezer, 10, 55)
    assert hass.states.get(robot).state == before
    await _wait(hass, freezer, 11, 5)
    assert hass.states.get(robot).state == (during if before == "cleaning" else "docked")
    assert (hass.states.get("scene.vigimail_1") is None) is (before == "docked")
    await _wait(hass, freezer, 14, 5)
    assert hass.states.get(robot).state == before
    assert hass.states.get("scene.vigimail_1") is None
    await _stop(hass)


@pytest.mark.usefixtures("devices", "morning")
async def test_the_heating_goes_back(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup, freezer: Any
) -> None:
    await _call(hass, "climate.set_temperature", entity_id="climate.hvac", temperature=16)
    _slot(mailbox, brain, datetime(2026, 12, 23, 9, tzinfo=PARIS), "11:00", "12:00")
    entry = await setup(GROCERIES)
    await _link(hass, entry, Action("on:climate.hvac", When.START, degrees=20.5, back=True))
    await _wait(hass, freezer, 11, 5)
    assert hass.states.get("climate.hvac").attributes["temperature"] == 20.5
    await _wait(hass, freezer, 12, 5)
    assert hass.states.get("climate.hvac").attributes["temperature"] == 16
    await _stop(hass)


CAMERA = {
    "name": "Camera",
    "kind": "event",
    "instruction": "When my camera goes offline",
    "senders": ["nvr@home.example"],
}


@pytest.mark.usefixtures("devices")
async def test_restart_a_camera(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup, later: Any
) -> None:
    """Its plug goes off and on again, and the alert ends when the camera is back."""
    plug = "switch.decorative_lights"
    changes = async_capture_events(hass, "state_changed")
    entry = await setup(CAMERA)
    with patch("custom_components.vigimail.actions._REST", 0):
        await _link(hass, entry, Action(f"again:{plug}"))
    text = "The front camera is offline."
    brain.read = lambda *_: {"news": "yes", "quote": text, "summary": text}
    mailbox.add("Recorder <nvr@home.example>", "Camera lost", text)
    await later(minutes=1)
    seen = [event.data for event in changes if event.data["entity_id"] == plug]
    assert [change["new_state"].state for change in seen] == ["off", "on"]
    assert hass.states.get("binary_sensor.camera_alert").state == "on"

    # Only the one who gave the alert can tell that it is over
    brain.read = lambda *_: {"news": "over", "summary": "It is back."}
    for name, state in (("Someone", "on"), ("Recorder", "off")):
        mailbox.add(f"{name} <nvr@home.example>", "Back", f"{name} here: it works again.")
        await later(minutes=1)
        assert hass.states.get("binary_sensor.camera_alert").state == state
    assert hass.states.get(plug).state == "on"
    await _stop(hass)


async def test_said_at_the_door(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    later: Any,
    freezer: Any,
) -> None:
    """A reminder at the right moment, but not each time the children go out."""
    spoken = async_mock_service(hass, "tts", "speak")
    hass.states.async_set("tts.voice", "unknown")
    hass.states.async_set("binary_sensor.front", "off", {"device_class": "door"})
    entry = await setup(CAMERA | {"name": "Pick-up", "instruction": "A parcel waits for me"})
    action = Action("say:media_player.hall", When.PASSING, sensor="binary_sensor.front")
    await _link(hass, entry, action)

    async def go_out() -> int:
        for state in ("on", "off"):
            hass.states.async_set("binary_sensor.front", state, {"device_class": "door"})
            await hass.async_block_till_done()
        return len(spoken)

    assert await go_out() == 0
    text = "Your parcel waits at the bakery."
    brain.read = lambda *_: {"news": "yes", "quote": text, "summary": text}
    mailbox.add("Pigeon <nvr@home.example>", "Your parcel", text)
    await later(minutes=1)
    assert await go_out() == 1
    [call] = spoken
    assert call.data["message"] == text
    assert call.data["media_player_entity_id"] == "media_player.hall"
    freezer.tick(timedelta(minutes=20))
    assert await go_out() == 1
    freezer.tick(timedelta(minutes=50))
    assert await go_out() == 2
    # Two weeks later, the person has forgotten to tick it off
    freezer.tick(timedelta(days=14))
    assert await go_out() == 2
    await _stop(hass)


@pytest.mark.usefixtures("morning")
@pytest.mark.parametrize(
    ("when", "minutes", "time", "words"),
    [
        ("before", 60, (10, 1), "Grocery delivery, in 1 hour."),
        ("before", 45, (10, 16), "Grocery delivery, in 45 minutes."),
        ("start", 1, (11, 1), "Grocery delivery"),
    ],
)
async def test_what_the_speaker_says(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    freezer: Any,
    when: str,
    minutes: int,
    time: tuple[int, int],
    words: str,
) -> None:
    spoken = async_mock_service(hass, "assist_satellite", "announce")
    _slot(mailbox, brain, datetime(2026, 12, 23, 9, tzinfo=PARIS), "11:00", "12:00")
    entry = await setup(GROCERIES)
    await _link(hass, entry, Action("say:assist_satellite.kitchen", When(when), minutes))
    await _wait(hass, freezer, *time)
    [call] = spoken
    assert call.data == {"entity_id": ["assist_satellite.kitchen"], "message": words}
    await _stop(hass)
