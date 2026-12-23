"""What the entities of Vigimail have in common."""

from __future__ import annotations

from typing import override

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import VigimailCoordinator, Watch


class MailboxEntity(CoordinatorEntity[VigimailCoordinator]):
    """Something about the mailbox."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: VigimailCoordinator, key: str) -> None:
        """Attach to the mailbox."""
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)})


class InboxEntity(CoordinatorEntity[VigimailCoordinator]):
    """Something about all the emails."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: VigimailCoordinator, key: str) -> None:
        """Attach to the emails."""
        super().__init__(coordinator)
        entry, messages = coordinator.config_entry, coordinator.messages
        first, *_ = coordinator.hass.config_entries.async_entries(DOMAIN)
        name = messages.get("name_emails")
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry.entry_id}_emails")},
            # The address only helps when there are several
            name=name if entry is first else f"{name} {coordinator.address.partition('@')[0]}",
            manufacturer="Vigimail",
            model=messages.get("model_emails"),
            entry_type=DeviceEntryType.SERVICE,
            via_device_id=coordinator.device_id,
        )

    @property
    @override
    def available(self) -> bool:
        """What was read stays true while the mail server is out of reach."""
        return True


class WatchEntity(CoordinatorEntity[VigimailCoordinator]):
    """Something about a watch."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: VigimailCoordinator, watch: Watch, key: str) -> None:
        """Attach to the watch."""
        super().__init__(coordinator)
        self.watch = watch
        self._attr_unique_id = f"{watch.config.id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, watch.config.id)},
            name=watch.config.name,
            manufacturer="Vigimail",
            model=watch.messages.get(f"model_{watch.config.kind}"),
            entry_type=DeviceEntryType.SERVICE,
            via_device_id=coordinator.device_id,
        )

    @property
    @override
    def available(self) -> bool:
        """What was read stays true while the mail server is out of reach."""
        return True
