"""Events, for automations."""

from __future__ import annotations

from typing import override

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import AlertType, Kind
from .coordinator import VigimailConfigEntry, VigimailCoordinator, Watch
from .entity import WatchEntity
from .models import Alert

PARALLEL_UPDATES = 0

_TYPES: dict[Kind, list[AlertType]] = {
    Kind.CHANGE: [AlertType.CHANGED, AlertType.NEW_ITEM, AlertType.UNREADABLE],
    Kind.EVENT: [AlertType.HAPPENED, AlertType.CANCELLED, AlertType.UNREADABLE],
    Kind.ABSENCE: [],
    Kind.DATES: [
        AlertType.SCHEDULED,
        AlertType.CANCELLED,
        AlertType.DUE,
        AlertType.UNREADABLE,
    ],
    Kind.TOTAL: [AlertType.LIMIT, AlertType.SUMMARY, AlertType.UNREADABLE],
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VigimailConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the events."""
    coordinator = entry.runtime_data
    for watch in coordinator.watches.values():
        async_add_entities([AlertEvent(coordinator, watch)], config_subentry_id=watch.config.id)


class AlertEvent(WatchEntity, EventEntity):
    """Fires when a watch speaks up."""

    def __init__(self, coordinator: VigimailCoordinator, watch: Watch) -> None:
        """Attach to the watch."""
        super().__init__(coordinator, watch, "alert")
        kinds = [*_TYPES[watch.config.kind], AlertType.MISSING]
        self._attr_event_types = [kind.value for kind in kinds]

    @override
    async def async_added_to_hass(self) -> None:
        """Listen."""
        await super().async_added_to_hass()
        self.async_on_remove(
            self.coordinator.async_listen_alerts(self.watch.config.id, self._alert)
        )

    @callback
    def _alert(self, alert: Alert) -> None:
        self._trigger_event(alert.type.value, {"message": alert.message, **alert.data})
        self.async_write_ha_state()

    @callback
    @override
    def _handle_coordinator_update(self) -> None:
        """Only alerts matter here."""
