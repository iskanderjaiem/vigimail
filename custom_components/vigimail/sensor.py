"""Sensors: what the emails say."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, override

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .amounts import CURRENCY_CODES, fold
from .const import Kind, Period, Status
from .coordinator import VigimailConfigEntry, VigimailCoordinator, Watch
from .entity import InboxEntity, MailboxEntity, WatchEntity
from .inbox import Note
from .models import Tracked
from .moments import Moment

PARALLEL_UPDATES = 0
_MAX_STATE = 255


@dataclass(frozen=True, kw_only=True)
class MailboxSensorDescription(SensorEntityDescription):
    """Describe a sensor of the mailbox."""

    value: Callable[[VigimailCoordinator], datetime | int | None]


MAILBOX_SENSORS = (
    MailboxSensorDescription(
        key="ai_calls",
        entity_category=EntityCategory.DIAGNOSTIC,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value=lambda coordinator: coordinator.calls_today,
    ),
    MailboxSensorDescription(
        key="last_check",
        entity_category=EntityCategory.DIAGNOSTIC,
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_registry_enabled_default=False,
        value=lambda coordinator: coordinator.last_check,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VigimailConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the sensors."""
    coordinator = entry.runtime_data
    async_add_entities(MailboxSensor(coordinator, description) for description in MAILBOX_SENSORS)
    if coordinator.inbox.is_on:
        async_add_entities([WaitingSensor(coordinator, "waiting"), DaySensor(coordinator, "day")])
    for watch in coordinator.watches.values():
        entities: list[SensorEntity] = [StatusSensor(coordinator, watch)]
        match watch.config.kind:
            case Kind.EVENT:
                entities.append(LastEventSensor(coordinator, watch))
            case Kind.DATES:
                entities.append(NextDateSensor(coordinator, watch))
            case Kind.TOTAL:
                entities.append(TotalSensor(coordinator, watch))
        entities.append(LastEmailSensor(coordinator, watch))
        async_add_entities(entities, config_subentry_id=watch.config.id)
        if watch.config.kind is Kind.CHANGE:
            _follow_values(entry, coordinator, watch, async_add_entities)


def _follow_values(
    entry: VigimailConfigEntry,
    coordinator: VigimailCoordinator,
    watch: Watch,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create a sensor for each value, as the emails reveal them."""
    known: set[str] = set()

    @callback
    def look() -> None:
        # Wait for the end of the first look at the mailbox: it tells how many values there are
        if not watch.state.started or any(waiting.silent for waiting in watch.state.pending):
            return
        fresh = [key for key in watch.state.items if key not in known]
        if fresh:
            known.update(fresh)
            async_add_entities(
                [ValueSensor(coordinator, watch, key) for key in fresh],
                config_subentry_id=watch.config.id,
            )

    look()
    entry.async_on_unload(coordinator.async_add_listener(look))


class MailboxSensor(MailboxEntity, SensorEntity):
    """A sensor of the mailbox."""

    entity_description: MailboxSensorDescription

    def __init__(
        self, coordinator: VigimailCoordinator, description: MailboxSensorDescription
    ) -> None:
        """Attach to the mailbox."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    @override
    def native_value(self) -> datetime | int | None:
        """Return the value."""
        return self.entity_description.value(self.coordinator)

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Tell how much is left for today."""
        if self.entity_description.key != "ai_calls":
            return None
        return {"daily_limit": self.coordinator.daily_limit, "ai": self.coordinator.ai_entity}


class ValueSensor(WatchEntity, SensorEntity):
    """A value followed from one email to the next."""

    _unrecorded_attributes = frozenset({"history"})

    def __init__(self, coordinator: VigimailCoordinator, watch: Watch, key: str) -> None:
        """Attach to a value."""
        super().__init__(coordinator, watch, f"item_{key}")
        self._key = key
        self._attr_translation_key = "value"
        tracked = self._tracked
        # The only value of a watch bears the name of the watch
        if len(watch.state.items) > 1 and tracked.label:
            self._attr_name = tracked.label
        else:
            self._attr_name = None

    @property
    def _tracked(self) -> Tracked:
        return self.watch.state.items[self._key]

    @property
    @override
    def native_value(self) -> float | str:
        """Return the value, or the text of it."""
        tracked = self._tracked
        return tracked.written[:_MAX_STATE] if tracked.value is None else tracked.value

    @property
    @override
    def native_unit_of_measurement(self) -> str | None:
        """Return the currency or the unit."""
        return self._tracked.unit if self._tracked.value is not None else None

    @property
    @override
    def device_class(self) -> SensorDeviceClass | None:
        """Let Home Assistant write money the local way."""
        return SensorDeviceClass.MONETARY if self._tracked.unit in CURRENCY_CODES else None

    @property
    @override
    def suggested_display_precision(self) -> int | None:
        """Show cents."""
        tracked = self._tracked
        cents = tracked.value is not None and round(tracked.value, 2) == tracked.value
        return 2 if tracked.unit in CURRENCY_CODES and cents else None

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return where the value comes from, and the ones before."""
        tracked = self._tracked
        mine = fold(tracked.label)
        history = [
            {"date": entry["date"][:10], "value": entry["value"], "text": entry["text"]}
            for entry in self.watch.state.history
            if "value" in entry
            and (len(self.watch.state.items) == 1 or fold(entry.get("label", "")) == mine)
        ]
        return {
            "label": tracked.label,
            "previous": tracked.previous,
            "changed_at": tracked.changed_at,
            "email_date": tracked.mail_date,
            "email_subject": tracked.subject,
            "history": history,
        }


class LastEventSensor(WatchEntity, SensorEntity):
    """The last thing an email announced."""

    def __init__(self, coordinator: VigimailCoordinator, watch: Watch) -> None:
        """Attach to the watch."""
        super().__init__(coordinator, watch, "last_event")

    @property
    def _last(self) -> dict[str, Any] | None:
        return next((one for one in reversed(self.watch.state.history) if one.get("match")), None)

    @property
    @override
    def native_value(self) -> str | None:
        """Return what happened."""
        return self._last["text"][:_MAX_STATE] if self._last else None

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the email it comes from."""
        if (last := self._last) is None:
            return None
        return {"email_date": last["date"], "email_subject": last["subject"]}


class NextDateSensor(WatchEntity, SensorEntity):
    """When the next thing starts, for the automations that wait for an hour."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _unrecorded_attributes = frozenset({"upcoming"})

    def __init__(self, coordinator: VigimailCoordinator, watch: Watch) -> None:
        """Attach to the watch."""
        super().__init__(coordinator, watch, "next_date")

    @property
    def _upcoming(self) -> list[Moment]:
        now = dt_util.now()
        return [
            moment
            for moment in self.watch.state.moments
            # Today lasts all day
            if (moment.day >= now.date() if moment.all_day else moment.begins > now)
        ]

    @property
    @override
    def native_value(self) -> datetime | None:
        """Return the next start."""
        return self._upcoming[0].begins if self._upcoming else None

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return everything to come."""
        upcoming = self._upcoming
        following = upcoming[0] if upcoming else None
        return {
            "label": following.label if following else None,
            "all_day": following.all_day if following else None,
            "end": following.end if following else None,
            "days_left": (following.day - dt_util.now().date()).days if following else None,
            "upcoming": [
                {"label": moment.label, "start": moment.start, "end": moment.end}
                for moment in upcoming
            ],
        }


class TotalSensor(WatchEntity, SensorEntity):
    """The running total."""

    _attr_state_class = SensorStateClass.TOTAL
    _unrecorded_attributes = frozenset({"history"})

    def __init__(self, coordinator: VigimailCoordinator, watch: Watch) -> None:
        """Attach to the watch."""
        super().__init__(coordinator, watch, "total")

    @property
    @override
    def native_value(self) -> float:
        """Return the total of the period."""
        return self.watch.state.period_total

    @property
    @override
    def native_unit_of_measurement(self) -> str | None:
        """Return the currency."""
        return self.watch.state.period_unit or self.hass.config.currency

    @property
    @override
    def device_class(self) -> SensorDeviceClass | None:
        """Let Home Assistant write money the local way."""
        money = self.native_unit_of_measurement in CURRENCY_CODES
        return SensorDeviceClass.MONETARY if money else None

    @property
    @override
    def last_reset(self) -> datetime | None:
        """Return the start of the period."""
        if not (key := self.watch.state.period_key):
            return None
        year, _, month = key.partition("-")
        start = date(int(year), int(month or 1), 1)
        return dt_util.start_of_local_day(start)

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the details."""
        config, state = self.watch.config, self.watch.state
        return {
            "period": state.period_key,
            "emails": state.period_count,
            "limit": config.limit or None,
            "resets": "monthly" if config.period is Period.MONTH else "yearly",
            "history": [
                {"date": entry["date"][:10], "value": entry["value"], "text": entry["text"]}
                for entry in state.history
                if "value" in entry
            ],
        }


class LastEmailSensor(WatchEntity, SensorEntity):
    """When the last email came."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator: VigimailCoordinator, watch: Watch) -> None:
        """Attach to the watch."""
        super().__init__(coordinator, watch, "last_email")
        # It is the whole point of a watch for missing emails, a detail for the others
        if watch.config.kind is not Kind.ABSENCE:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    @override
    def native_value(self) -> datetime | None:
        """Return the date of the email."""
        return self.watch.state.last_mail_at


class WaitingSensor(InboxEntity, SensorEntity):
    """How many emails wait for the person."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    _unrecorded_attributes = frozenset({"emails"})

    @property
    def _waiting(self) -> list[Note]:
        return [note for note in reversed(self.coordinator.inbox.notes) if note.waits]

    @property
    @override
    def native_value(self) -> int:
        """Return the number."""
        return len(self._waiting)

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return what they want."""
        return {
            "emails": [
                {
                    "sender": note.sender_name or note.sender,
                    "summary": note.summary,
                    "need": note.need.value,
                    "date": note.at,
                }
                for note in self._waiting[:20]
            ]
        }


class DaySensor(InboxEntity, SensorEntity):
    """The news of the day, for the dashboards."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _unrecorded_attributes = frozenset({"text"})

    @property
    @override
    def native_value(self) -> datetime | None:
        """Return when they were written: they are too long for a state."""
        written = self.coordinator.morning.written
        return datetime.fromisoformat(written) if written else None

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the text."""
        return {"text": self.coordinator.morning.text}


class StatusSensor(WatchEntity, SensorEntity):
    """What the watch is doing."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: VigimailCoordinator, watch: Watch) -> None:
        """Attach to the watch."""
        super().__init__(coordinator, watch, "status")
        self._attr_options = [status.value for status in Status]

    @property
    @override
    def native_value(self) -> str:
        """Return the status."""
        return self.watch.status.value

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return how the emails are read."""
        state = self.watch.state
        return {
            "waiting": len(state.pending),
            "read_by_ai": state.ai_reads,
            "read_without_ai": state.rule_reads,
            "problem": state.error,
        }
