"""What the tests share."""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from datetime import datetime, timedelta
from typing import Any
from unittest.mock import patch

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
    async_mock_service,
)

from custom_components.vigimail.const import (
    CONF_AI_ENTITY,
    CONF_DAILY_LIMIT,
    CONF_FOLDER,
    CONF_MASK_PRIVATE,
    CONF_NOTIFY,
    CONF_POLL_MINUTES,
    CONF_READ_ALL,
    CONF_SECURITY,
    CONF_VOICE,
    DOMAIN,
    EVENT_ALERT,
    PERSISTENT,
    SUBENTRY_WATCH,
)
from homeassistant.components import ai_task
from homeassistant.config_entries import ConfigSubentryDataWithId
from homeassistant.const import (
    CONF_EMAIL,
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_USERNAME,
    CONF_VERIFY_SSL,
)
from homeassistant.core import Event, HomeAssistant, ServiceCall
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util

from .fake_ai import Brain, FakeAI
from .imap_server import FakeImap

NOW = datetime(2026, 12, 23, 9, 0, tzinfo=dt_util.get_time_zone("Europe/Paris"))


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations: None) -> None:
    """Let Home Assistant see Vigimail."""


@pytest.fixture(autouse=True)
def _no_pause() -> Iterator[None]:
    """Ask a busy AI again right away."""
    with patch("custom_components.vigimail.assistant._PAUSE", 0):
        yield


@pytest.fixture(autouse=True)
async def _home(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """Settle in Paris, on a December morning."""
    assert await async_setup_component(hass, "homeassistant", {})
    await hass.config.async_update(time_zone="Europe/Paris", currency="EUR", language="en")
    freezer.move_to(NOW)


@pytest.fixture
def mailbox(socket_enabled: None) -> Iterator[FakeImap]:
    """Return an empty mailbox."""
    server = FakeImap()
    server.start()
    yield server
    server.stop()


@pytest.fixture
async def brain(hass: HomeAssistant) -> Brain:
    """Give Home Assistant an AI."""
    assert await async_setup_component(hass, "ai_task", {})
    mind = Brain()
    await hass.data[ai_task.DATA_COMPONENT].async_add_entities([FakeAI(mind)])
    await hass.async_block_till_done()
    return mind


@pytest.fixture
def phone(hass: HomeAssistant) -> list[ServiceCall]:
    """Return what a phone receives."""
    return async_mock_service(hass, "notify", "mobile_app_alex")


@pytest.fixture
def alerts(hass: HomeAssistant) -> list[Event]:
    """Return the alerts on the event bus."""
    return async_capture_events(hass, EVENT_ALERT)


type Setup = Callable[..., Awaitable[MockConfigEntry]]


@pytest.fixture
async def setup(hass: HomeAssistant, mailbox: FakeImap) -> AsyncIterator[Setup]:
    """Return how to follow the mailbox with some watches."""

    async def build(
        *watches: dict[str, Any], options: dict[str, Any] | None = None, start: bool = True
    ) -> MockConfigEntry:
        entry = MockConfigEntry(
            domain=DOMAIN,
            title=mailbox.username,
            unique_id=mailbox.username,
            data={
                CONF_EMAIL: mailbox.username,
                CONF_USERNAME: mailbox.username,
                CONF_PASSWORD: mailbox.password,
                CONF_HOST: "127.0.0.1",
                CONF_PORT: mailbox.port,
                CONF_SECURITY: "none",
                CONF_VERIFY_SSL: True,
                CONF_FOLDER: "INBOX",
            },
            options={
                CONF_NOTIFY: [PERSISTENT, "notify.mobile_app_alex"],
                CONF_AI_ENTITY: None,
                CONF_DAILY_LIMIT: 40,
                CONF_POLL_MINUTES: 15,
                CONF_MASK_PRIVATE: True,
                **(options or {}),
            },
            subentries_data=[
                ConfigSubentryDataWithId(
                    data={key: value for key, value in watch.items() if key != "name"},
                    subentry_id=f"watch{index}",
                    subentry_type=SUBENTRY_WATCH,
                    title=watch["name"],
                    unique_id=None,
                )
                for index, watch in enumerate(watches)
            ],
        )
        entry.add_to_hass(hass)
        if start:
            assert await hass.config_entries.async_setup(entry.entry_id)
            await hass.async_block_till_done(wait_background_tasks=True)
        return entry

    yield build


@pytest.fixture
def later(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> Callable[..., Awaitable[None]]:
    """Return how to let time pass, and Vigimail do its work."""

    async def wait(until: datetime | None = None, **delta: float) -> None:
        if until is not None:
            freezer.move_to(until)
        else:
            freezer.tick(timedelta(**delta))
        for entry in hass.config_entries.async_loaded_entries(DOMAIN):
            await entry.runtime_data.async_refresh()
            await hass.async_block_till_done(wait_background_tasks=True)

    return wait


BILLS = {
    "name": "Electricity",
    "kind": "change",
    "instruction": "Tell me when my electricity bill changes",
    "senders": ["billing@kilowatt.example"],
    "subjects": ["Your bill"],
}


def bill(box: FakeImap, amount: str, when: datetime, number: int = 1) -> None:
    """Receive a bill."""
    box.add(
        "Kilowatt & Co <billing@kilowatt.example>",
        f"Your bill of {when:%B %Y}",
        f"Hello Alex,\n\nYour bill number {number:06d} is ready.\n"
        f"The total amount is {amount} and will be taken on {when:%d/%m/%Y}.\n\n"
        "Kilowatt & Co, 12 Harbour Street",
        when=when,
    )


READ_ALL = {CONF_READ_ALL: True, CONF_VOICE: True, "language": "en"}
PARCEL = {
    "need": "know",
    "topic": "delivery",
    "summary": "Your parcel comes this afternoon.",
    "what": "Parcel",
    "start": "2026-12-23 14:00",
    "end": "2026-12-23 16:00",
    "written": "today between 14:00 and 16:00",
}
DENTIST = {
    "need": "know",
    "topic": "appointment",
    "summary": "Dr Rivera sees you at the clinic.",
    "what": "Dentist",
    "start": "2026-12-24 17:00",
    "written": "24/12/2026 at 17:00",
}
WATER = {
    "need": "pay",
    "topic": "money",
    "summary": "The water bill is still to be paid.",
    "amount": "€38.20",
}
MAYA = {
    "need": "answer",
    "topic": "message",
    "summary": "Maya wants to know if Monday suits you.",
}


@pytest.fixture
def full(mailbox: FakeImap, brain: Brain) -> FakeImap:
    """Return a mailbox with the emails of an ordinary week, and an AI that knows them."""

    def add(sender: str, subject: str, text: str, hours: float, **details: Any) -> None:
        mailbox.add(sender, subject, text, when=NOW - timedelta(hours=hours), **details)

    clinic = "Smile Clinic <hello@smile.example>"
    pigeon = "Parcel Pigeon <hello@pigeon.example>"
    add("Clear Water <bills@water.example>", "Your water bill", "Please pay €38.20.", 30)
    add("Maya <maya@oak.example>", "Boiler", "Does Monday suit you?\nMaya", 20)
    add(clinic, "Your appointment", "Dr Rivera sees you on 24/12/2026 at 17:00.", 4)
    add(pigeon, "Your parcel", "It comes today between 14:00 and 16:00. Ref 77315520.", 2)
    add("Shop <news@shop.example>", "Up to 50% off", "Buy now!", 3, unsubscribe=True)
    brain.gists = {"water": WATER, "Boiler": MAYA, "appointment": DENTIST, "parcel": PARCEL}
    return mailbox
