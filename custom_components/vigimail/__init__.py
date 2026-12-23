"""Vigimail: ask your home about your emails."""

from __future__ import annotations

from functools import partial

from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_USERNAME,
    CONF_VERIFY_SSL,
    Platform,
)
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.typing import ConfigType

from .alerts import DISMISS_PREFIX, async_restore
from .const import CONF_FOLDER, CONF_SECURITY, DOMAIN, SIGNAL_NEWS
from .coordinator import VigimailConfigEntry, VigimailCoordinator
from .mailbox import Mailbox
from .messages import Languages
from .page import async_hide_page, async_setup_page, async_show_page
from .services import async_setup_services
from .voice import async_update_sentences

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.CALENDAR,
    Platform.EVENT,
    Platform.SENSOR,
]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the actions and the page."""
    async_setup_services(hass)
    await async_setup_page(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: VigimailConfigEntry) -> bool:
    """Follow a mailbox."""
    # Even without an answer from the mail server: the page tells what is wrong
    await async_show_page(hass)
    data = entry.data
    mailbox = Mailbox(
        host=data[CONF_HOST],
        port=data[CONF_PORT],
        security=data[CONF_SECURITY],
        username=data[CONF_USERNAME],
        password=data[CONF_PASSWORD],
        verify_ssl=data[CONF_VERIFY_SSL],
        folder=data.get(CONF_FOLDER),
    )
    languages = await Languages.async_load(hass)
    coordinator = VigimailCoordinator(hass, entry, mailbox, languages)
    await coordinator.async_prepare()
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    devices = dr.async_get(hass)
    emails = devices.async_get_device_by_identifier(
        (DOMAIN, f"{entry.entry_id}_emails"), entry.entry_id
    )
    if emails and not coordinator.inbox.is_on:
        devices.async_remove_device(emails.id)
    device = devices.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, entry.entry_id)},
        name=entry.title,
        manufacturer="Vigimail",
        model=languages.get().get("model_mailbox"),
        entry_type=dr.DeviceEntryType.SERVICE,
    )
    coordinator.device_id = device.id
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    @callback
    def phone_action(event: Event) -> None:
        """Dismiss an alert from the button of a notification."""
        action = str(event.data.get("action", ""))
        if action.startswith(DISMISS_PREFIX):
            coordinator.async_dismiss(action.removeprefix(DISMISS_PREFIX))

    entry.async_on_unload(hass.bus.async_listen("mobile_app_notification_action", phone_action))
    entry.async_on_unload(async_restore(coordinator))
    entry.async_on_unload(coordinator.async_start())
    entry.async_on_unload(entry.add_update_listener(_async_updated))
    entry.async_on_unload(entry.async_on_state_change(partial(_async_state_changed, hass)))
    return True


@callback
def _async_state_changed(hass: HomeAssistant) -> None:
    """Say the sentences only while a mailbox can answer, and keep the page up to date."""
    async_update_sentences(hass)
    async_dispatcher_send(hass, SIGNAL_NEWS)


async def _async_updated(hass: HomeAssistant, entry: VigimailConfigEntry) -> None:
    """Start again with the new settings or watches, unless they change little."""
    if entry.runtime_data.is_light_change():
        _async_state_changed(hass)
    else:
        await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: VigimailConfigEntry) -> bool:
    """Stop following a mailbox."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.async_stop_listening()
        await entry.runtime_data.async_save_now()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: VigimailConfigEntry) -> None:
    """Forget a mailbox."""
    await VigimailCoordinator.async_forget(hass, entry.entry_id)
    if not [other for other in hass.config_entries.async_entries(DOMAIN) if other is not entry]:
        async_hide_page(hass)
