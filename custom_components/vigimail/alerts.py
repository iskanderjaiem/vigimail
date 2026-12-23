"""Bring an alert to people."""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import TYPE_CHECKING, Any

from homeassistant.components import persistent_notification
from homeassistant.components.persistent_notification import UpdateType
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util, slugify

from .const import CONF_NOTIFY, DOMAIN, EVENT_ALERT, LOGGER, PERSISTENT
from .models import Alert

if TYPE_CHECKING:
    from .coordinator import VigimailCoordinator, Watch

DISMISS_PREFIX = "VIGIMAIL_DISMISS_"
_NOTIFICATION = "vigimail_"
_TIMEOUT = 30


@callback
def notify_targets(hass: HomeAssistant) -> dict[str, str]:
    """Return what can receive an alert with a readable name, the phones first."""
    services = hass.services.async_services_for_domain("notify")
    entities, devices = er.async_get(hass), dr.async_get(hass)
    phones = {name: name[11:].replace("_", " ") for name in services if name[:11] == "mobile_app_"}
    others: dict[str, str] = {}
    for state in hass.states.async_all("notify"):
        entry = entities.async_get(state.entity_id)
        device = devices.async_get(entry.device_id) if entry and entry.device_id else None
        service = f"mobile_app_{slugify(device.name or '')}" if device else ""
        if device and service in phones:
            # The same phone. Its service can do more: a button, a link
            phones[service] = device.name_by_user or device.name or phones[service]
        else:
            others[state.entity_id] = state.name
    known = {"send_message", "persistent_notification", "notify", *phones}
    others |= {f"notify.{name}": name.replace("_", " ") for name in services if name not in known}
    targets: dict[str, str] = {}
    for group in ({f"notify.{name}": label for name, label in phones.items()}, others):
        for target, label in sorted(group.items(), key=lambda item: item[1].casefold()):
            targets[target] = label[:1].upper() + label[1:]
    return targets


@callback
def usual_targets(hass: HomeAssistant) -> list[str]:
    """Suggest who to tell: the phone, when there is no doubt about which one."""
    phones = [target for target in notify_targets(hass) if _is_phone(target)]
    return [PERSISTENT, *phones] if len(phones) == 1 else [PERSISTENT]


def _is_phone(target: str) -> bool:
    return target.startswith("notify.mobile_app_")


async def async_send(
    hass: HomeAssistant, target: str, message: str, title: str | None, data: dict[str, Any] | None
) -> None:
    """Send a notification. Raises when it cannot be delivered."""
    payload: dict[str, Any] = {"message": message}
    if title:
        payload["title"] = title
    service = target.removeprefix("notify.")
    if hass.services.has_service("notify", service):
        if data and _is_phone(target):
            payload["data"] = data
    else:
        service = "send_message"
        payload["entity_id"] = target
    async with asyncio.timeout(_TIMEOUT):
        await hass.services.async_call("notify", service, payload, blocking=True)


def _body(watch: Watch, alert: Alert) -> str:
    """Write an alert, and which email it comes from."""
    if not (sent := alert.data.get("email_date")):
        return alert.message
    messages = watch.messages
    day = messages.day(dt_util.as_local(datetime.fromisoformat(sent)).date())
    return f"{alert.message}\n{messages.get('source', subject=alert.data['subject'], date=day)}"


@callback
def _show(coordinator: VigimailCoordinator, watch: Watch, body: str) -> None:
    persistent_notification.async_create(
        coordinator.hass,
        body,
        title=watch.config.name,
        notification_id=f"{_NOTIFICATION}{watch.config.id}",
    )


def _device_id(coordinator: VigimailCoordinator, watch: Watch) -> str | None:
    device = dr.async_get(coordinator.hass).async_get_device_by_identifier(
        (DOMAIN, watch.config.id), coordinator.config_entry.entry_id
    )
    return device.id if device else None


@callback
def async_announce(coordinator: VigimailCoordinator, watch: Watch, alert: Alert) -> None:
    """Tell the automations."""
    coordinator.hass.bus.async_fire(
        EVENT_ALERT,
        {
            "device_id": _device_id(coordinator, watch),
            "watch": watch.config.name,
            "watch_id": watch.config.id,
            "mailbox": coordinator.config_entry.title,
            "type": alert.type.value,
            "message": alert.message,
            **alert.data,
        },
    )


async def async_deliver(coordinator: VigimailCoordinator, watch: Watch, alert: Alert) -> None:
    """Tell the person, everywhere it was asked for."""
    hass, entry = coordinator.hass, coordinator.config_entry
    config = watch.config
    body = _body(watch, alert)
    targets = entry.options.get(CONF_NOTIFY, [PERSISTENT])
    device_id = _device_id(coordinator, watch)
    path = f"/config/devices/device/{device_id}" if device_id else "/config/integrations"
    phone = {
        "tag": f"vigimail-{config.id}",
        "group": "vigimail",
        "url": path,
        "clickAction": path,
        "actions": [
            {
                "action": f"{DISMISS_PREFIX}{config.id}",
                "title": watch.messages.get("dismiss"),
            }
        ],
    }
    lost = False
    for target in targets:
        if target == PERSISTENT:
            continue
        try:
            await async_send(hass, target, body, config.name, phone)
        except (HomeAssistantError, ValueError, TimeoutError) as err:
            LOGGER.warning("The alert could not be sent to %s: %s", target, err)
            lost = True
    if PERSISTENT in targets or lost:
        # An alert that finds no phone still shows up in Home Assistant
        _show(coordinator, watch, body)


@callback
def async_restore(coordinator: VigimailCoordinator) -> CALLBACK_TYPE:
    """Show the alerts again after a restart, which empties the notifications.

    From then on, closing a notification in Home Assistant dismisses its alert.
    """
    if PERSISTENT in coordinator.config_entry.options.get(CONF_NOTIFY, [PERSISTENT]):
        for watch in coordinator.watches.values():
            if watch.state.alert:
                _show(coordinator, watch, _body(watch, watch.state.alert))

    @callback
    def closed(update: UpdateType, notifications: dict[str, Any]) -> None:
        if update is UpdateType.REMOVED:
            for notification in notifications:
                coordinator.async_dismiss(notification.removeprefix(_NOTIFICATION))

    return persistent_notification.async_register_callback(coordinator.hass, closed)


@callback
def async_withdraw(coordinator: VigimailCoordinator, watch: Watch) -> None:
    """Remove an alert that is over."""
    hass, entry = coordinator.hass, coordinator.config_entry
    persistent_notification.async_dismiss(hass, f"{_NOTIFICATION}{watch.config.id}")

    async def clear() -> None:
        for target in entry.options.get(CONF_NOTIFY, []):
            if not _is_phone(target):
                continue
            try:
                await async_send(
                    hass,
                    target,
                    "clear_notification",
                    None,
                    {"tag": f"vigimail-{watch.config.id}"},
                )
            except (HomeAssistantError, ValueError, TimeoutError) as err:
                LOGGER.debug("The alert could not be removed from %s: %s", target, err)

    if any(_is_phone(target) for target in entry.options.get(CONF_NOTIFY, [])):
        entry.async_create_background_task(hass, clear(), "vigimail withdraw")
