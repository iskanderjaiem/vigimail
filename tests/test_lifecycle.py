"""Restarts, broken servers, actions, diagnostics."""

from __future__ import annotations

from datetime import datetime, timedelta
import threading
import time
from typing import Any
from unittest.mock import patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from custom_components.vigimail.assistant import ai_entities
from custom_components.vigimail.const import DOMAIN
from custom_components.vigimail.models import WatchConfig
from homeassistant.components import ai_task, persistent_notification
from homeassistant.config_entries import SOURCE_REAUTH, SOURCE_RECONFIGURE, ConfigEntryState
from homeassistant.core import Event, HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component

from .conftest import BILLS, NOW, READ_ALL, Setup, bill
from .fake_ai import Brain, FakeAI
from .imap_server import FakeImap


def _months_ago(months: int) -> datetime:
    return NOW - timedelta(days=30 * months)


async def test_a_restart(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    later: Any,
    alerts: list[Event],
) -> None:
    for months in (3, 2, 1):
        bill(mailbox, "45,20 €", _months_ago(months), 4 - months)
    entry = await setup(BILLS)
    read = brain.readings
    assert await hass.config_entries.async_unload(entry.entry_id)

    # The change happens while Home Assistant is off
    bill(mailbox, "52,90 €", NOW + timedelta(minutes=5), 9)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(alerts) == 1
    assert brain.readings == read + 1
    assert hass.states.get("binary_sensor.electricity_alert").state == "on"

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(alerts) == 1
    assert hass.states.get("binary_sensor.electricity_alert").state == "on"
    assert hass.states.get("sensor.electricity").attributes["previous"] == "€45.20"


async def test_notifications_of_home_assistant(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup, later: Any
) -> None:
    for months in (3, 2, 1):
        bill(mailbox, "45,20 €", _months_ago(months), 4 - months)
    entry = await setup(BILLS)
    bill(mailbox, "52,90 €", NOW + timedelta(minutes=5), 9)
    await later(minutes=15)
    notifications = hass.data["persistent_notification"]
    [shown] = [dict(one) for one in notifications.values()]
    assert shown["title"] == "Electricity"

    # A restart empties the notifications of Home Assistant
    await hass.config_entries.async_unload(entry.entry_id)
    notifications.clear()
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    [again] = notifications.values()
    assert again["message"] == shown["message"]

    persistent_notification.async_dismiss(hass, again["notification_id"])
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get("binary_sensor.electricity_alert").state == "off"


async def test_a_server_that_renumbers(
    mailbox: FakeImap, brain: Brain, setup: Setup, later: Any, alerts: list[Event]
) -> None:
    for months in (3, 2, 1):
        bill(mailbox, "45,20 €", _months_ago(months), 4 - months)
    await setup(BILLS)
    mailbox.renumber()
    bill(mailbox, "52,90 €", NOW + timedelta(minutes=5), 9)
    await later(minutes=15)
    assert len(alerts) == 1


async def test_an_email_that_was_read(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup, later: Any
) -> None:
    """A lamp can wait for that. The alert is still there until the person dismisses it."""
    text = "The trip is cancelled."
    brain.read = lambda *_: {"news": "yes", "quote": text, "summary": text}
    watch = {"name": "School", "kind": "event", "senders": ["school.example"], "instruction": "x"}

    def is_read() -> bool | None:
        return hass.states.get("binary_sensor.school_alert").attributes.get("read")

    entry = await setup(watch)
    first = mailbox.add("School <hello@school.example>", "The trip", text)
    await later(minutes=1)
    assert is_read() is False
    # Remembered after a restart
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert is_read() is False
    first.seen = True
    await later(minutes=15)
    assert is_read() is True

    # Read on a phone before the home had the time to tell
    text = "The trip is on again."
    mailbox.add("School <hello@school.example>", "News", text).seen = True
    await later(minutes=1)
    assert hass.states.get("binary_sensor.school_alert").attributes["message"] == text
    assert is_read() is True

    # The numbers do not mean anything any more
    text = "The trip starts at eight."
    mailbox.add("School <hello@school.example>", "Bus", text)
    await later(minutes=1)
    mailbox.renumber()
    await later(minutes=15)
    assert is_read() is False


async def test_a_server_out_of_reach(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup, later: Any
) -> None:
    for months in (3, 2, 1):
        bill(mailbox, "45,20 €", _months_ago(months), 4 - months)
    entry = await setup(BILLS)
    mailbox.offline = True
    await later(minutes=15)
    assert hass.states.get("binary_sensor.alex_home_example_connection").state == "off"
    # What the emails said is still true
    assert hass.states.get("sensor.electricity").state == "45.2"
    mailbox.offline = False
    await later(minutes=15)
    assert hass.states.get("binary_sensor.alex_home_example_connection").state == "on"

    await hass.config_entries.async_unload(entry.entry_id)
    mailbox.offline = True
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_a_password_that_stops_working(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup, later: Any
) -> None:
    entry = await setup(BILLS)
    mailbox.password = "changed"
    for _ in range(2):
        # Servers sometimes refuse a good password for a few minutes
        await later(minutes=15)
        assert not hass.config_entries.flow.async_progress()
    await later(minutes=15)
    [flow] = hass.config_entries.flow.async_progress()
    assert (flow["context"]["source"], flow["step_id"]) == (SOURCE_REAUTH, "reauth_confirm")

    result = await hass.config_entries.flow.async_configure(flow["flow_id"], {"password": "no"})
    assert result["errors"] == {"base": "invalid_auth"}
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"password": "changed"}
    )
    assert result["reason"] == "reauth_successful"
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.state is ConfigEntryState.LOADED
    assert entry.data["password"] == "changed"
    assert entry.data["folder"] == "INBOX"


async def test_a_password_changed_before_a_restart(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup, freezer: Any
) -> None:
    entry = await setup(BILLS)
    mailbox.password = "changed"
    for minutes in (0, 10, 20):
        freezer.tick(timedelta(minutes=minutes and 10))
        await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        assert entry.state is ConfigEntryState.SETUP_RETRY
    freezer.tick(timedelta(minutes=10))
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    [flow] = hass.config_entries.flow.async_progress()
    assert flow["context"]["source"] == SOURCE_REAUTH


async def test_one_sign_in_to_get_started(mailbox: FakeImap, brain: Brain, setup: Setup) -> None:
    for months in range(5, 0, -1):
        bill(mailbox, "45,20 €", _months_ago(months), 6 - months)
    await setup(BILLS)
    # One to look for new emails, one for the search and the reading
    assert mailbox.commands.count("LOGIN") == 2


async def test_emails_stay_with_the_same_ai(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup
) -> None:
    entry = await setup(BILLS)
    assert entry.runtime_data.ai_entity == "ai_task.test_ai"
    another = FakeAI(brain, "A newer AI")
    await hass.data[ai_task.DATA_COMPONENT].async_add_entities([another])
    await hass.async_block_till_done()
    assert ai_entities(hass)[0] in ("ai_task.a_newer_ai", "ai_task.test_ai")
    assert entry.runtime_data.ai_entity == "ai_task.test_ai"
    await hass.config_entries.async_reload(entry.entry_id)
    assert entry.runtime_data.ai_entity == "ai_task.test_ai"
    # Unless the person prefers the new one
    hass.data[ai_task.DATA_PREFERENCES].gen_data_entity_id = "ai_task.a_newer_ai"
    assert entry.runtime_data.ai_entity == "ai_task.a_newer_ai"


def test_settings_left_over_from_another_kind() -> None:
    missing = {"expect": "month_day", "expect_day": 3}
    assert WatchConfig.from_data("x", "x", {"kind": "event", **missing}).expect == "never"
    assert WatchConfig.from_data("x", "x", {"kind": "change", **missing}).expect == "month_day"
    assert WatchConfig.from_data("x", "x", {"kind": "absence"}).expect == "silence"


async def test_another_server(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup
) -> None:
    entry = await setup(BILLS)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
    )
    assert result["step_id"] == "reconfigure"
    form = {
        "host": "localhost",
        "port": 9,
        "security": "none",
        "username": mailbox.username,
        "verify_ssl": True,
    }
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], form | {"host": "127.0.0.1"}
    )
    assert result["errors"] == {"base": "cannot_connect"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], form | {"host": "127.0.0.1", "port": mailbox.port}
    )
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.data["password"] == mailbox.password


async def test_remove(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    hass_storage: dict[str, Any],
) -> None:
    entry = await setup(BILLS)
    await entry.runtime_data.async_save_now()
    assert f"vigimail.{entry.entry_id}" in hass_storage
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert f"vigimail.{entry.entry_id}" not in hass_storage


async def test_devices(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    device_registry: dr.DeviceRegistry,
) -> None:
    entry = await setup(BILLS)
    hub = device_registry.async_get_device_by_identifier((DOMAIN, entry.entry_id), entry.entry_id)
    watch = device_registry.async_get_device_by_identifier((DOMAIN, "watch0"), entry.entry_id)
    assert hub.name == "alex@home.example"
    assert (watch.name, watch.via_device_id) == ("Electricity", hub.id)
    assert watch.config_subentry_id == "watch0" if hasattr(watch, "config_subentry_id") else True

    # A watch that is removed takes its device along
    hass.config_entries.async_remove_subentry(entry, "watch0")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert device_registry.async_get(watch.id) is None
    assert hass.states.get("sensor.electricity_status") is None
    assert entry.state is ConfigEntryState.LOADED


async def test_check_now(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup, alerts: list[Event]
) -> None:
    for months in (3, 2, 1):
        bill(mailbox, "45,20 €", _months_ago(months), 4 - months)
    entry = await setup(BILLS)
    bill(mailbox, "52,90 €", NOW, 9)
    await hass.services.async_call(DOMAIN, "check_now", {}, blocking=True)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(alerts) == 1

    bill(mailbox, "60,00 €", NOW + timedelta(minutes=1), 10)
    await hass.services.async_call(
        "button",
        "press",
        {"entity_id": "button.alex_home_example_check_now"},
        blocking=True,
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(alerts) == 2
    await hass.services.async_call(
        "button",
        "press",
        {"entity_id": "button.electricity_dismiss_the_alert"},
        blocking=True,
    )
    assert hass.states.get("binary_sensor.electricity_alert").state == "off"

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "check_now", {"mailbox": "nope"}, blocking=True)
    MockConfigEntry(domain=DOMAIN, title="Another").add_to_hass(hass)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "check_now", {}, blocking=True)
    await hass.services.async_call(DOMAIN, "check_now", {"mailbox": entry.entry_id}, blocking=True)


async def test_add_a_watch_with_an_action(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup
) -> None:
    bill(mailbox, "45,20 €", _months_ago(1))
    entry = await setup()
    answer = await hass.services.async_call(
        DOMAIN,
        "add_watch",
        {"instruction": "Tell me when my electricity bill changes"},
        blocking=True,
        return_response=True,
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    assert answer["name"] == "Electricity"
    assert answer["kind"] == "change"
    assert answer["emails_found"] == 1
    assert list(entry.subentries) == [answer["watch_id"]]
    assert hass.states.get("sensor.electricity").state == "45.2"

    brain.next = [HomeAssistantError("Quota exceeded")]
    with pytest.raises(HomeAssistantError, match="Quota"):
        await hass.services.async_call(
            DOMAIN, "add_watch", {"instruction": "Something else"}, blocking=True
        )


async def test_add_a_watch_without_an_ai(
    hass: HomeAssistant, mailbox: FakeImap, setup: Setup
) -> None:
    await setup()
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "add_watch", {"instruction": "My bills"}, blocking=True
        )


async def test_diagnostics(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    full: FakeImap,
    brain: Brain,
    setup: Setup,
) -> None:
    assert await async_setup_component(hass, "diagnostics", {})
    for months in (3, 2, 1):
        bill(full, "45,20 €", _months_ago(months), 4 - months)
    habit = {"on": True, "at": "07:00", "targets": ["notify.mobile_app_alex"], "motion": None}
    entry = await setup(BILLS, options=READ_ALL | {"morning": habit})
    report = await get_diagnostics_for_config_entry(hass, hass_client, entry)
    assert report["watches"][0]["kind"] == "change"
    assert report["watches"][0]["read_by_ai"] == 2
    assert report["inbox"] == {"started": True, "notes": 4, "dates": 2, "waiting": 0}
    assert report["options"]["morning"]["speakers"] == 1
    text = str(report).lower()
    for private in (
        "secret",
        "maya",
        "dentist",
        "alex",
        "kilowatt",
        "kilowatt & co",
        "45.2",
        "electricity",
        "your bill",
    ):
        assert private not in text


async def test_a_phone_that_is_gone(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup, later: Any
) -> None:
    """The alert still shows up in Home Assistant."""
    for months in (3, 2, 1):
        bill(mailbox, "45,20 €", _months_ago(months), 4 - months)
    await setup(BILLS, options={"notify": ["notify.mobile_app_lost"]})
    bill(mailbox, "52,90 €", NOW + timedelta(minutes=5), 9)
    with patch(
        "custom_components.vigimail.alerts.persistent_notification.async_create"
    ) as notification:
        await later(minutes=15)
    notification.assert_called_once()


async def test_dialog_of_a_flow_left_open(hass: HomeAssistant, mailbox: FakeImap) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["type"] is FlowResultType.FORM
    hass.config_entries.flow.async_abort(result["flow_id"])


async def test_an_email_is_read_as_soon_as_it_comes(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    alerts: list[Event],
) -> None:
    mailbox.announces = True
    text = "Our sensors found a leak."
    brain.read = lambda *_: {"news": "yes", "quote": text, "summary": "A leak."}
    watch = {"name": "Leak", "kind": "event", "senders": ["water.example"], "instruction": "Leaks"}
    entry = await setup(watch)
    # Wait for the listener to be ready, then for the alert. The clock of the test stands still
    for waited in (lambda: "IDLE" in mailbox.commands, lambda: alerts):
        for _ in range(200):
            await hass.async_block_till_done(wait_background_tasks=True)
            if waited():
                break
            await hass.async_add_executor_job(time.sleep, 0.02)
        if not alerts:
            mailbox.add("Water <alert@water.example>", "Leak", text)
    assert alerts[0].data["message"] == "A leak."
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert not [one for one in threading.enumerate() if one.name == "vigimail listener"]
