"""Binary sensors, to know if there is something to see."""

from __future__ import annotations

from typing import Any, override

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import VigimailConfigEntry, VigimailCoordinator, Watch
from .entity import MailboxEntity, WatchEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VigimailConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the binary sensors."""
    coordinator = entry.runtime_data
    async_add_entities([ConnectedSensor(coordinator)])
    for watch in coordinator.watches.values():
        async_add_entities([AlertSensor(coordinator, watch)], config_subentry_id=watch.config.id)


class ConnectedSensor(MailboxEntity, BinarySensorEntity):
    """Whether the mail server answers."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: VigimailCoordinator) -> None:
        """Attach to the mailbox."""
        super().__init__(coordinator, "connected")

    @property
    @override
    def available(self) -> bool:
        """Always able to tell."""
        return True

    @property
    @override
    def is_on(self) -> bool:
        """Return the result of the last check."""
        return self.coordinator.last_update_success


class AlertSensor(WatchEntity, BinarySensorEntity):
    """Whether a watch has something to say."""

    def __init__(self, coordinator: VigimailCoordinator, watch: Watch) -> None:
        """Attach to the watch."""
        super().__init__(coordinator, watch, "alert")

    @property
    @override
    def is_on(self) -> bool:
        """Return if an alert waits to be seen."""
        return self.watch.state.alert is not None

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the alert."""
        base = {"watch_id": self.watch.config.id, "kind": self.watch.config.kind.value}
        if (alert := self.watch.state.alert) is None:
            return base
        return base | {
            "type": alert.type.value,
            "message": alert.message,
            "since": alert.at,
            "read": alert.read,
            **alert.data,
        }
