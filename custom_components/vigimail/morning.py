"""The news of the day: a few sentences for the page, and for the speaker in the morning."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, time, timedelta
import hashlib
from typing import TYPE_CHECKING, Any

from homeassistant.const import STATE_ON
from homeassistant.core import CALLBACK_TYPE, Event, EventStateChangedData, callback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.util import dt as dt_util

from .assistant import (
    AIMissingError,
    AIUnavailableError,
    AIUnclearError,
    DailyLimitError,
    is_backed,
)
from .const import CONF_AT, CONF_DAYS, CONF_MORNING, CONF_MOTION, CONF_TARGETS, LOGGER
from .inbox import Note
from .messages import Messages
from .moments import Moment
from .speak import async_speak

if TYPE_CHECKING:
    from .coordinator import VigimailCoordinator

_PATIENCE = timedelta(hours=4)
"""How long the home waits for somebody to show up."""
_EARLY = time(5)
"""The page is ready before anybody is up."""
_NEWS = timedelta(hours=26)
_WAITING = timedelta(days=10)
_MOST = 6


@dataclass(slots=True, frozen=True)
class Habit:
    """When and where the home speaks."""

    on: bool
    at: time
    days: tuple[int, ...]
    """Monday is 0."""
    targets: tuple[str, ...]
    motion: str | None
    """Wait until this sensor sees somebody."""

    @classmethod
    def from_options(cls, options: Mapping[str, Any]) -> Habit:
        """Read what was chosen on the page."""
        chosen = options.get(CONF_MORNING) or {}
        return cls(
            on=bool(chosen.get("on")),
            at=dt_util.parse_time(str(chosen.get(CONF_AT, ""))) or time(7, 30),
            days=tuple(chosen.get(CONF_DAYS, range(7))),
            targets=tuple(chosen.get(CONF_TARGETS, ())),
            motion=chosen.get(CONF_MOTION) or None,
        )


@dataclass(slots=True)
class _Facts:
    """What there is to say."""

    today: list[Moment]
    tomorrow: list[Moment]
    waiting: list[Note]
    news: list[Note]
    alerts: list[str]

    def __bool__(self) -> bool:
        return any((self.today, self.tomorrow, self.waiting, self.news, self.alerts))


class Morning:
    """Write the news of the day, and say them when the person is there."""

    def __init__(self, coordinator: VigimailCoordinator, saved: Mapping[str, Any]) -> None:
        """Restore what was known before the restart."""
        self._coordinator = coordinator
        self.text: str = saved.get("text", "")
        self.written: str | None = saved.get("written")
        self.empty: bool = saved.get("empty", True)
        self._about: str = saved.get("about", "")
        self._told: str = saved.get("told", "")

    def as_dict(self) -> dict[str, Any]:
        """Return a version to store."""
        return {
            "text": self.text,
            "written": self.written,
            "empty": self.empty,
            "about": self._about,
            "told": self._told,
        }

    @property
    def habit(self) -> Habit:
        """Return when and where the home speaks."""
        return Habit.from_options(self._coordinator.config_entry.options)

    # --------------------------------------------------------------------- the moment

    @callback
    def async_start(self) -> CALLBACK_TYPE:
        """Notice when somebody shows up."""
        habit = self.habit
        if not (habit.on and habit.motion):
            return lambda: None

        @callback
        def moved(event: Event[EventStateChangedData]) -> None:
            state = event.data["new_state"]
            if state and state.state == STATE_ON and self._is_due(dt_util.now()):
                self._coordinator.async_wake()

        return async_track_state_change_event(self._coordinator.hass, [habit.motion], moved)

    def _is_due(self, now: datetime) -> bool:
        habit = self.habit
        start = datetime.combine(now.date(), habit.at, now.tzinfo)
        return (
            habit.on
            and bool(habit.targets)
            and now.weekday() in habit.days
            and self._told != now.date().isoformat()
            and start <= now < start + _PATIENCE
        )

    def _is_new_day(self, now: datetime) -> bool:
        """Return if the page still shows the news of another day."""
        inbox, habit = self._coordinator.inbox, self.habit
        if not (inbox.is_on and inbox.is_ready) or inbox.waiting:
            return False
        if (written := self._written_at) is None:
            return True
        soon = habit.on and now.weekday() in habit.days and now.time() < habit.at
        return written.date() < now.date() and now.time() >= _EARLY and not soon

    async def async_tick(self, now: datetime) -> None:
        """Speak when it is time and somebody is there. Stay silent when nothing matters."""
        if not self._is_due(now):
            if self._is_new_day(now):
                await self.async_write(at_once=False)
            return
        start = datetime.combine(now.date(), self.habit.at, now.tzinfo)
        if (written := self._written_at) is None or written < start - timedelta(minutes=5):
            await self.async_write(at_once=False)
        habit, hass = self.habit, self._coordinator.hass
        if habit.motion and not hass.states.is_state(habit.motion, STATE_ON):
            return
        self._told = now.date().isoformat()
        self._coordinator.save()
        if not self.empty:
            await self.async_say(habit.targets)

    async def async_say(self, targets: tuple[str, ...], *, strict: bool = False) -> None:
        """Say the news where it was asked for."""
        messages = self._coordinator.messages
        for target in targets:
            await async_speak(
                self._coordinator.hass,
                target,
                self.text,
                title=messages.get("morning"),
                language=self._coordinator.language,
                strict=strict,
            )

    # ----------------------------------------------------------------------- the text

    @property
    def _written_at(self) -> datetime | None:
        return dt_util.as_local(datetime.fromisoformat(self.written)) if self.written else None

    @staticmethod
    def _mark(now: datetime, listed: str) -> str:
        """Identify what there is to say."""
        raw = f"{now.date()}\n{listed}"
        return hashlib.sha1(raw.encode(), usedforsecurity=False).hexdigest()[:12]

    @callback
    def forget(self) -> None:
        """Start again, in another language."""
        self.text, self.written, self.empty, self._about = "", None, True, ""

    async def async_refresh(self, *, after: timedelta = timedelta(0)) -> str:
        """Write the news again when there is something else to say."""
        inbox = self._coordinator.inbox
        if inbox.is_on and not (inbox.is_ready and (self.written or not inbox.waiting)):
            # Still busy with the first emails
            return self.text
        now = dt_util.now()
        if (written := self._written_at) is None or now - written >= after:
            messages = self._coordinator.messages
            if self._mark(now, self._listed(messages, self._facts(now))) != self._about:
                await self.async_write(at_once=not after)
        return self.text

    async def async_write(self, *, at_once: bool = True) -> str:
        """Write the news of the day. An AI that rests is only asked when somebody insists."""
        coordinator = self._coordinator
        messages = coordinator.messages
        now = dt_util.now()
        facts = self._facts(now)
        listed = self._listed(messages, facts)
        plain = self._plain(messages, facts, now)
        text = ""
        if facts:
            try:
                if not at_once:
                    coordinator.check_ai()
                text = await coordinator.assistant.async_morning(listed, coordinator.language)
            except (
                AIMissingError,
                AIUnavailableError,
                AIUnclearError,
                DailyLimitError,
            ) as err:
                LOGGER.debug("The news of the day are told without the AI: %s", err)
            if text and not is_backed(text, listed):
                LOGGER.debug("The AI added something to the news of the day")
                text = ""
        self.text = messages.with_right_weekdays(text or plain, now.date())
        self.empty = not facts
        # Without the AI, the next look at the page is another chance
        self._about = self._mark(now, listed) if text or not facts else ""
        self.written = now.isoformat()
        coordinator.save()
        coordinator.async_update_listeners()
        return self.text

    def _facts(self, now: datetime) -> _Facts:
        coordinator, inbox = self._coordinator, self._coordinator.inbox
        tomorrow = now.date() + timedelta(days=1)
        agenda = inbox.agenda()
        planned = [moment for moment in agenda if moment.ends > now]
        # Told with their hours, or over: `your parcel comes today` was yesterday
        dated = {mail for moment in agenda if moment.day <= tomorrow for mail in moment.emails}
        others = [note for note in inbox.notes if note.mail not in dated]
        return _Facts(
            today=[moment for moment in planned if moment.day < tomorrow][:_MOST],
            tomorrow=[moment for moment in planned if moment.day == tomorrow][:_MOST],
            waiting=[note for note in others if note.waits and note.date > now - _WAITING][-_MOST:],
            news=[note for note in others if note.is_news and note.date > now - _NEWS][-_MOST:],
            alerts=[
                f"{watch.config.name}: {watch.state.alert.message}"
                for watch in coordinator.watches.values()
                if watch.state.alert and datetime.fromisoformat(watch.state.alert.at) > now - _NEWS
            ],
        )

    @staticmethod
    def _amount(messages: Messages, note: Note) -> str:
        return messages.amount(note.amount, note.unit) if note.amount is not None else ""

    def _listed(self, messages: Messages, facts: _Facts) -> str:
        """List the facts for the AI."""

        def planned(moment: Moment) -> str:
            hours = messages.hours(moment.start, moment.end) or "all day"
            return f"- {hours} | {moment.label} | {moment.details}"

        def told(note: Note) -> str:
            return "- " + " | ".join(
                filter(
                    None,
                    (
                        note.sender_name or note.sender,
                        note.summary,
                        self._amount(messages, note),
                        f"email of {note.date:%A %Y-%m-%d}",
                    ),
                )
            )

        def waits(note: Note) -> str:
            return f"{told(note)} | {note.need.value}"

        parts = (
            ("Today", [planned(moment) for moment in facts.today]),
            ("Tomorrow", [planned(moment) for moment in facts.tomorrow]),
            ("Waits for them", [waits(note) for note in facts.waiting]),
            ("Alerts", [f"- {alert}" for alert in facts.alerts]),
            ("New since yesterday", [told(note) for note in facts.news]),
        )
        return "\n\n".join(f"{title}:\n" + "\n".join(lines) for title, lines in parts if lines)

    def _plain(self, messages: Messages, facts: _Facts, now: datetime) -> str:
        """Say the same without the AI."""
        if not facts:
            return messages.get("morning_nothing")

        def planned(moment: Moment) -> str:
            hours = messages.hours(moment.start, moment.end) if moment.day >= now.date() else ""
            return ", ".join(filter(None, (moment.label, hours)))

        parts = (
            ("morning_today", [planned(moment) for moment in facts.today]),
            ("morning_tomorrow", [planned(moment) for moment in facts.tomorrow]),
            ("morning_waiting", [note.summary.rstrip(".") for note in facts.waiting]),
            (
                "morning_news",
                [alert.rstrip(".") for alert in facts.alerts]
                + [note.summary.rstrip(".") for note in facts.news],
            ),
        )
        between = messages.get("morning_between")
        return " ".join(
            messages.get(key, items=between.join(items)) for key, items in parts if items
        )
