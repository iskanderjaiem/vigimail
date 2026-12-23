"""Calendars: one for all the emails, and one for each watch that finds dates."""

from __future__ import annotations

from datetime import datetime
from typing import override

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import Kind
from .coordinator import VigimailConfigEntry, VigimailCoordinator, Watch
from .entity import InboxEntity, WatchEntity
from .moments import Moment

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VigimailConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the calendars."""
    coordinator = entry.runtime_data
    if coordinator.inbox.is_on:
        async_add_entities([InboxCalendar(coordinator, "agenda")])
    for watch in coordinator.watches.values():
        if watch.config.kind in (Kind.DATES, Kind.EVENT):
            async_add_entities(
                [WatchCalendar(coordinator, watch)], config_subentry_id=watch.config.id
            )


def _event(moment: Moment) -> CalendarEvent:
    start, end = moment.begins, moment.ends
    return CalendarEvent(
        start=start.date() if moment.all_day else start,
        end=end.date() if moment.all_day else end,
        summary=moment.label,
        description=moment.details or moment.subject,
        uid=moment.key,
    )


class _Agenda(CoordinatorEntity[VigimailCoordinator], CalendarEntity):
    """Some dates. On while something is going on."""

    _planned: tuple[tuple[str, str | None], ...] = ()

    @property
    def moments(self) -> list[Moment]:
        """Return the dates."""
        raise NotImplementedError

    @property
    @override
    def event(self) -> CalendarEvent | None:
        """Return what is going on, or what comes next."""
        now = dt_util.now()
        ahead = [moment for moment in self.moments if moment.ends > now]
        return _event(min(ahead, key=lambda moment: moment.begins)) if ahead else None

    @override
    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Return what is planned in a period."""
        return [
            _event(moment)
            for moment in self.moments
            if moment.begins < end_date and moment.ends > start_date
        ]

    @callback
    @override
    def _handle_coordinator_update(self) -> None:
        """Tell the open calendars and the automations when a date changed."""
        super()._handle_coordinator_update()
        planned = tuple((moment.key, moment.end) for moment in self.moments)
        if planned != self._planned:
            self._planned = planned
            self.async_update_event_listeners()


class InboxCalendar(InboxEntity, _Agenda):
    """Everything the emails plan."""

    _attr_name = None

    @property
    @override
    def moments(self) -> list[Moment]:
        """Return the dates."""
        return self.coordinator.inbox.agenda()


class WatchCalendar(WatchEntity, _Agenda):
    """What the emails of a watch plan."""

    # The calendar is what the watch is about: it bears its name
    _attr_name = None

    def __init__(self, coordinator: VigimailCoordinator, watch: Watch) -> None:
        """Attach to the watch."""
        super().__init__(coordinator, watch, "calendar")

    @property
    @override
    def moments(self) -> list[Moment]:
        """Return the dates."""
        return self.watch.state.moments
