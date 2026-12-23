"""Buttons."""

from __future__ import annotations

from typing import override

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import VigimailConfigEntry, VigimailCoordinator, Watch
from .entity import MailboxEntity, WatchEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VigimailConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the buttons."""
    coordinator = entry.runtime_data
    async_add_entities([CheckNowButton(coordinator)])
    for watch in coordinator.watches.values():
        async_add_entities([DismissButton(coordinator, watch)], config_subentry_id=watch.config.id)


class CheckNowButton(MailboxEntity, ButtonEntity):
    """Look for new emails without waiting."""

    def __init__(self, coordinator: VigimailCoordinator) -> None:
        """Attach to the mailbox."""
        super().__init__(coordinator, "check_now")

    @property
    @override
    def available(self) -> bool:
        """A failed check is a good reason to press again."""
        return True

    @override
    async def async_press(self) -> None:
        """Check."""
        await self.coordinator.async_request_refresh()


class DismissButton(WatchEntity, ButtonEntity):
    """Mark an alert as seen."""

    def __init__(self, coordinator: VigimailCoordinator, watch: Watch) -> None:
        """Attach to the watch."""
        super().__init__(coordinator, watch, "dismiss")

    @override
    async def async_press(self) -> None:
        """Dismiss."""
        self.coordinator.async_dismiss(self.watch.config.id)
