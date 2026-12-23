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
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.vigimail.actions import (
    Action,
    When,
    automation,
    choices,
    chosen,
    linked,
    possible,
    table,
)
from custom_components.vigimail.discovery import async_propose
from homeassistant.components.automation.config import AUTOMATION_BLUEPRINT_SCHEMA
from homeassistant.components.blueprint.models import Blueprint, DomainBlueprints
from homeassistant.const import EntityCategory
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
    brain.read = lambda *_: {"match": True, "quote": text, "summary": "A leak!"}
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
    config = {"id": "vigimail_1", **automation(hass, watch, action)}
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
    hass.states.async_set(hidden.entity_id, "off")
    found = choices(hass)
    # No lock, no gate and no alarm: anybody can send an email
    assert list(found) == ["script.delivery", "scene.movie", "light.porch", "switch.pump"]
    assert table(found) == (
        "1 | script | Delivery\n2 | scene | Movie\n3 | light | Porch\n4 | switch | Pump"
    )
    assert chosen(found, 1, turn_off=True) == "script.delivery"
    assert chosen(found, 3, turn_off=True) == "off:light.porch"
    assert chosen(found, 4, turn_off=False) == "on:switch.pump"
    assert chosen(found, 0, turn_off=False) == chosen(found, 9, turn_off=False) == ""


@pytest.mark.usefixtures("home")
async def test_a_scenario_in_the_sentence(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup
) -> None:
    entry = await setup()
    brain.understanding = {
        "name": "Parcels",
        "kind": "dates",
        "search_words": "parcel",
        "then": "run the delivery script 10 minutes before",
    }
    brain.action = {"number": "1", "turn": "on", "when": "before", "minutes": 10}
    request = "When a parcel is planned, run the delivery script 10 minutes before."
    proposal = await async_propose(entry.runtime_data, request)
    assert proposal.action == Action("script.delivery", When.BEFORE, 10)
    # The AI that reads the emails has nothing to do with the home
    assert proposal.watch.instruction == "When a parcel is planned"
    assert "2 | scene | Movie" in brain.last("action")

    # Nothing that fits, or an AI that does not answer: the person chooses
    brain.action = {"number": "0", "when": "whenever", "minutes": 0}
    proposal = await async_propose(entry.runtime_data, request)
    assert proposal.action == Action("", When.NOW, 15)
    brain.understanding["then"] = "Put my parcels in the calendar"
    proposal = await async_propose(entry.runtime_data, "Put my parcels in the calendar!")
    assert (proposal.action, proposal.then) == (None, "")
    brain.understanding["then"] = "run the delivery script 10 minutes before"
    brain.action = HomeAssistantError("quota exceeded")
    proposal = await async_propose(entry.runtime_data, request)
    assert (proposal.action, proposal.then) == (None, brain.understanding["then"])
