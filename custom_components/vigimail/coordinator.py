"""Follow a mailbox and speak up when it matters.

The mailbox is checked every few minutes without any AI: only the envelopes of new emails
are read, and compared with what the watches look for. The AI reads an email only when a
watch wants it, and only until the way the sender writes has been learned.
"""

from __future__ import annotations

import asyncio
from collections import Counter
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from difflib import SequenceMatcher
import hashlib
import re
from typing import Any, override

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_EMAIL, CONF_LANGUAGE, EVENT_HOMEASSISTANT_STOP
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from . import learner
from .alerts import async_announce, async_deliver, async_withdraw
from .allowance import Allowance, Plan
from .amounts import is_month_name, names_day_after, squash
from .assistant import (
    AIMissingError,
    AISpentError,
    AIUnavailableError,
    AIUnclearError,
    Assistant,
    ai_entities,
    ai_key,
    pick_ai,
)
from .const import (
    CONF_AI_ENTITY,
    CONF_BACKUP_AI,
    CONF_DAILY_LIMIT,
    CONF_MASK_PRIVATE,
    CONF_MORNING,
    CONF_POLL_MINUTES,
    CONF_VOICE,
    DEFAULT_DAILY_LIMIT,
    DEFAULT_POLL_MINUTES,
    DOMAIN,
    LOGGER,
    SIGNAL_NEWS,
    SUBENTRY_WATCH,
    AlertType,
    Expect,
    Frequency,
    Kind,
    Period,
    Status,
)
from .discovery import async_find_emails
from .inbox import Inbox
from .mailbox import Listener, Mailbox, MailboxAuthError, MailboxError, MailHeader
from .mailtext import harmless, mask_private, message_text
from .messages import Languages, Messages
from .models import HISTORY, SEEN, Alert, Item, Pending, Reading, Tracked, WatchConfig, WatchState
from .moments import Moment, announced, put
from .morning import Morning

STORAGE_VERSION = 1
_TICK = timedelta(minutes=1)
_SAVE_DELAY = 5
_PATIENCE = timedelta(minutes=25)
_MAX_TRIES = 2
_BACKOFF = (1, 2, 5, 15, 30, 60, 120)
_LONG_BREAK = timedelta(minutes=5)
_HUSH = timedelta(days=30)
_LIGHT_OPTIONS = (CONF_BACKUP_AI, CONF_DAILY_LIMIT, CONF_LANGUAGE, CONF_MORNING, CONF_VOICE)
_DOUBLE_DAYS = 3
_DATE = re.compile(
    r"""(?<![\d./-])(?:
        \d{1,2}([./-])\d{1,2}\1\d{2}(?:\d{2})?
        | (?:19|20)\d\d[./-]\d{1,2}(?:[./-]\d{1,2})?
        | \d{1,2}[./-](?:19|20)\d\d
        | \d{1,2}/\d{1,2}
    )(?![\d./-])""",
    re.VERBOSE,
)
_YEAR = re.compile(r"(?:19|20)\d\d")
_KEEP_PAST_DAYS = 60
# What an email announces without a date, `tomorrow` or `on Friday`, is over after that
_RECENT = timedelta(days=10)

type VigimailConfigEntry = ConfigEntry[VigimailCoordinator]


class DailyLimitError(Exception):
    """The AI answered enough questions for today."""


@dataclass(slots=True)
class Watch:
    """A watch at work."""

    config: WatchConfig
    state: WatchState
    messages: Messages

    @property
    def status(self) -> Status:
        """Return what the watch is doing."""
        if not self.state.started:
            return Status.STARTING
        if self.state.error and self.state.pending:
            return Status.WAITING_AI
        return Status.OK if self.state.last_mail else Status.NO_MAIL


def _signature(config: WatchConfig) -> str:
    """Identify what a watch follows. Another signature starts from scratch."""
    parts = (
        config.kind,
        config.instruction,
        config.senders,
        config.subjects,
        config.keywords,
        config.exclude,
        config.read_pdf,
        config.period if config.kind is Kind.TOTAL else "",
    )
    return hashlib.sha1(repr(parts).encode(), usedforsecurity=False).hexdigest()[:12]


def _label_key(label: str, *, whole: bool = False) -> str:
    """Identify what a value is about: a contract number when there is one, else words.

    Dates are left out: some bills come with a new one every month.
    """
    words = [
        word
        for word in _DATE.sub(" ", label).split()
        if not is_month_name(word.strip(".,;:()")) and not _YEAR.fullmatch(word.strip(".,;:()"))
    ]
    digits = re.sub(r"\D", "", "".join(words))
    if len(digits) >= 4 and not whole:
        return digits
    return squash("".join(words)) or "value"


def show(messages: Messages, item: Item | Tracked) -> str:
    """Write a value the way the person writes it."""
    return item.written if item.value is None else messages.amount(item.value, item.unit)


def _about(moment: Moment) -> dict[str, Any]:
    """Return what an automation needs to know."""
    return {"label": moment.label, "start": moment.start, "end": moment.end}


def _parse_time(value: str) -> time:
    return dt_util.parse_time(value) or time(8)


class VigimailCoordinator(DataUpdateCoordinator[None]):
    """Look after one mailbox and its watches."""

    config_entry: VigimailConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: VigimailConfigEntry,
        mailbox: Mailbox,
        languages: Languages,
    ) -> None:
        """Prepare."""
        minutes = int(entry.options.get(CONF_POLL_MINUTES, DEFAULT_POLL_MINUTES))
        super().__init__(
            hass,
            LOGGER,
            config_entry=entry,
            name=f"Vigimail {entry.title}",
            update_interval=timedelta(minutes=minutes),
        )
        self.mailbox = mailbox
        self.languages = languages
        self.address: str = entry.data[CONF_EMAIL].lower()
        self.assistant = Assistant(
            hass, lambda: self.ai_entity, self._count_call, self._ai_answered
        )
        self.allowance = Allowance(self._ai_plan, {})
        self.watches: dict[str, Watch] = {}
        self.calls_today = 0
        self.last_check: datetime | None = None
        self.device_id = ""
        self.alert_listeners: dict[str, list[Callable[[Alert], None]]] = {}
        self._calls_day = ""
        self._validity: int | None = None
        self._last_uid = 0
        self._signed_in = 0
        self._refused_since: datetime | None = None
        self._last_ai: str | None = None
        self._hushed_until: datetime | None = None
        self._ai_failures = 0
        self._ai_retry_at: datetime | None = None
        self._ai_error = ""
        self._previews: dict[str, Reading] = {}
        self._imap_lock = asyncio.Lock()
        self._work_lock = asyncio.Lock()
        self.adding = asyncio.Lock()
        self._more = False
        self._told = False
        self._listener: Listener | None = None
        self._stop_watching: CALLBACK_TYPE = lambda: None
        self._settings = self._weighty()
        self._store = self._storage(hass, entry.entry_id)
        self.inbox = Inbox(self, {})
        self.morning = Morning(self, {})

    # ------------------------------------------------------------------------- lifecycle

    async def async_prepare(self) -> None:
        """Restore what was known before the restart."""
        saved = await self._store.async_load() or {}
        self._validity = saved.get("validity")
        self._last_uid = saved.get("last_uid", 0)
        self._calls_day = saved.get("calls_day", "")
        self.calls_today = saved.get("calls_today", 0)
        if last_check := saved.get("last_check"):
            self.last_check = datetime.fromisoformat(last_check)
        if refused := saved.get("refused_since"):
            self._refused_since = datetime.fromisoformat(refused)
        self._last_ai = saved.get("last_ai")
        if hushed := saved.get("hushed_until"):
            self._hushed_until = datetime.fromisoformat(hushed)
        self.allowance = Allowance(self._ai_plan, saved.get("allowance", {}))
        self._previews = {
            key: Reading.from_dict(reading) for key, reading in saved.get("previews", {}).items()
        }
        self.inbox = Inbox(self, saved.get("inbox", {}))
        self.morning = Morning(self, saved.get("morning", {}))
        if not self.inbox.is_on:
            # The person changed their mind: nothing is kept
            self.inbox, self.morning = Inbox(self, {}), Morning(self, {})
        states = saved.get("watches", {})
        for subentry in self.config_entry.subentries.values():
            if subentry.subentry_type != SUBENTRY_WATCH:
                continue
            config = WatchConfig.from_data(subentry.subentry_id, subentry.title, subentry.data)
            signature = _signature(config)
            state: WatchState | None = None
            if stored := states.get(subentry.subentry_id):
                state = WatchState.from_dict(stored)
            if state is None or state.signature != signature:
                state = WatchState(created=dt_util.utcnow().isoformat(), signature=signature)
            self.watches[config.id] = Watch(config, state, self.languages.get(config.language))
        self._new_day()

    @callback
    def async_start(self) -> CALLBACK_TYPE:
        """Begin to work. Return how to stop."""
        stop_waiting = async_at_started(self.hass, self._tick)
        stop_ticking = async_track_time_interval(
            self.hass, self._tick, _TICK, name=self.name, cancel_on_shutdown=True
        )

        self._stop_watching = self.morning.async_start()
        stop_telling = self.async_add_listener(
            lambda: async_dispatcher_send(self.hass, SIGNAL_NEWS)
        )
        stop_with_home = self.hass.bus.async_listen_once(
            EVENT_HOMEASSISTANT_STOP, self.async_stop_listening
        )
        if self.mailbox.announces:

            def arrived() -> None:
                with suppress(RuntimeError):
                    self.hass.loop.call_soon_threadsafe(self._mail_came)

            self._listener = Listener(self.mailbox, arrived)
            self._listener.start()

        @callback
        def stop() -> None:
            stop_waiting()
            stop_ticking()
            self._stop_watching()
            stop_telling()
            stop_with_home()

        return stop

    @callback
    def _mail_came(self) -> None:
        """Look at the mailbox right away: the home waits for this email."""
        LOGGER.debug("The mail server announced an email")
        self.config_entry.async_create_task(self.hass, self.async_request_refresh())

    async def async_stop_listening(self, _: Event | None = None) -> None:
        """Close the connection that waits for emails."""
        listener, self._listener = self._listener, None
        if listener:
            await self.hass.async_add_executor_job(listener.stop)

    @property
    def messages(self) -> Messages:
        """Return the texts in the language of the person, or else of Home Assistant."""
        return self.languages.get(self.config_entry.options.get(CONF_LANGUAGE, ""))

    @property
    def language(self) -> str:
        """Return the language of what Vigimail writes by itself."""
        return self.config_entry.options.get(CONF_LANGUAGE) or self.hass.config.language

    @callback
    def async_learn_language(self, language: str) -> None:
        """Write the way the person who opens the page reads.

        Many people keep Home Assistant in English and use it in their own language.
        """
        entry = self.config_entry
        if language and not entry.options.get(CONF_LANGUAGE):
            options = {**entry.options, CONF_LANGUAGE: language}
            self.hass.config_entries.async_update_entry(entry, options=options)

    @callback
    def is_light_change(self) -> bool:
        """Return if the new settings only change what the home says, and when.

        Everything else needs a new start.
        """
        before, self._settings = self._settings, self._weighty()
        if before != self._settings:
            return False
        self._stop_watching()
        self._stop_watching = self.morning.async_start()
        self.async_wake()
        return True

    def _weighty(self) -> str:
        """Identify the settings that need a new start."""
        entry = self.config_entry
        options = {key: value for key, value in entry.options.items() if key not in _LIGHT_OPTIONS}
        watches = {
            key: (subentry.title, dict(subentry.data)) for key, subentry in entry.subentries.items()
        }
        return repr((entry.title, dict(entry.data), options, watches))

    async def async_save_now(self) -> None:
        """Save before leaving."""
        await self._store.async_save(self._data())

    @staticmethod
    def _storage(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
        return Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}", private=True, atomic_writes=True
        )

    @classmethod
    async def async_forget(cls, hass: HomeAssistant, entry_id: str) -> None:
        """Remove everything that was remembered about a mailbox."""
        await cls._storage(hass, entry_id).async_remove()

    @callback
    def _tick(self, _: HomeAssistant | datetime) -> None:
        self.async_wake()

    @callback
    def async_wake(self) -> None:
        """Work in the background."""
        self._more = True
        if not self._work_lock.locked():
            self.config_entry.async_create_background_task(
                self.hass, self.async_work(), f"{self.name} work"
            )

    @callback
    def save(self) -> None:
        """Save in a moment."""
        self._store.async_delay_save(self._data, _SAVE_DELAY)

    @callback
    def _data(self) -> dict[str, Any]:
        return {
            "validity": self._validity,
            "last_uid": self._last_uid,
            "calls_day": self._calls_day,
            "calls_today": self.calls_today,
            "last_check": self.last_check.isoformat() if self.last_check else None,
            "refused_since": self._refused_since.isoformat() if self._refused_since else None,
            "last_ai": self._last_ai,
            "hushed_until": self._hushed_until.isoformat() if self._hushed_until else None,
            "allowance": self.allowance.as_dict(),
            "previews": {key: reading.as_dict() for key, reading in self._previews.items()},
            "watches": {key: watch.state.as_dict() for key, watch in self.watches.items()},
            "inbox": self.inbox.as_dict(),
            "morning": self.morning.as_dict(),
        }

    # --------------------------------------------------------------------------- mailbox

    async def async_imap[*Ts, T](self, method: Callable[[*Ts], T], *args: *Ts) -> T:
        """Talk to the mail server, one conversation at a time."""
        async with self._imap_lock:
            return await self.hass.async_add_executor_job(method, *args)

    @asynccontextmanager
    async def async_signed_in(self) -> AsyncIterator[None]:
        """Stay signed in for several questions: mail servers dislike frequent sign-ins."""
        self._signed_in += 1
        self.mailbox.keep = True
        try:
            yield
        finally:
            self._signed_in -= 1
            if not self._signed_in:
                self.mailbox.keep = False
                if self.mailbox.signed_in:
                    await self.async_imap(self.mailbox.close)

    async def async_text(self, header: MailHeader, *, read_pdf: bool = False) -> str | None:
        """Return the text of an email as the AI may see it, None when it is gone."""
        message = await self.async_imap(self.mailbox.fetch, header)
        if message is None:
            return None

        def read() -> str:
            text = message_text(message, read_pdf=read_pdf)
            masked = self.config_entry.options.get(CONF_MASK_PRIVATE, True)
            return mask_private(text) if masked else text

        return await self.hass.async_add_executor_job(read)

    @override
    async def _async_update_data(self) -> None:
        """Look for new emails."""
        try:
            asked = [alert.mail for alert in self._unread_alerts() if alert.mail]
            poll = await self.async_imap(self.mailbox.poll, self._validity, self._last_uid, asked)
            renumbered = self._validity is not None and poll.validity != self._validity
            headers = poll.headers
            if renumbered and self.last_check:
                # The server renumbered the folder: catch up by date
                since = self.last_check.date() - timedelta(days=1)
                headers = await self.async_imap(self.mailbox.search_filter, [], [], since)
        except MailboxAuthError as err:
            now = dt_util.utcnow()
            if self._refused_since is None:
                self._refused_since = now
                # Must outlive a setup that fails
                await self.async_save_now()
            # Mail servers sometimes refuse a good password for a few minutes
            if self.last_check is None or now - self._refused_since >= _PATIENCE:
                raise ConfigEntryAuthFailed(
                    translation_domain=DOMAIN, translation_key="auth_failed"
                ) from err
            raise UpdateFailed(translation_domain=DOMAIN, translation_key="busy") from err
        except MailboxError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="cannot_connect",
                translation_placeholders={"error": str(err)},
            ) from err
        if renumbered:
            for alert in self._unread_alerts():
                alert.mail = None
        self._mark_read(asked, poll.unread)
        self._refused_since = None
        self._validity, self._last_uid = poll.validity, poll.last_uid
        for header in headers:
            self._route(header)
        self.last_check = dt_util.utcnow()
        self.save()
        self.async_wake()

    @callback
    def _route(self, header: MailHeader) -> None:
        """Hand an email to the watches it concerns."""
        if header.sender == self.address:
            return
        for watch in self.watches.values():
            # Before its first look at the mailbox, a watch will find the email by itself
            if watch.state.started and watch.config.matches(header):
                self._enqueue(watch, header)
        self.inbox.route(header)

    @callback
    def _enqueue(self, watch: Watch, header: MailHeader, *, silent: bool = False) -> None:
        key = header.key
        state = watch.state
        if key in state.seen:
            return
        state.seen = [*state.seen, key][-SEEN:]
        state.pending.append(Pending(header, silent))
        if not watch.config.keywords:
            self._note(watch, header)

    @callback
    def _note(self, watch: Watch, header: MailHeader) -> None:
        """Remember that an email came."""
        state = watch.state
        state.mails += 1
        if state.last_mail_at is None or header.date > state.last_mail_at:
            state.last_mail = header.date.isoformat()
        if state.alert and state.alert.type is AlertType.MISSING:
            self._clear(watch)

    # ------------------------------------------------------------------------------ work

    async def async_work(self) -> None:
        """Do what is due, and what came up in the meantime."""
        async with self._work_lock:
            self._more = True
            while self._more:
                self._more = False
                await self._work()

    async def _work(self) -> None:
        """Do what is due: first looks, waiting emails, reminders."""
        self._new_day()
        # Nothing to read while the mail server is out of reach
        if self.last_update_success:
            async with self.async_signed_in():
                for watch in list(self.watches.values()):
                    if not watch.state.started and not await self._first_look(watch):
                        break
                await self._read_waiting()
                await self._look_at_alerts()
                await self._read_inbox()
        now = dt_util.now()
        for watch in list(self.watches.values()):
            await self._check_calendar(watch, now)
        await self.morning.async_tick(now)
        self.async_update_listeners()

    def _unread_alerts(self) -> list[Alert]:
        """Return the alerts about an email that nobody has read yet, as far as we know."""
        alerts = (watch.state.alert for watch in self.watches.values())
        return [alert for alert in alerts if alert and alert.mail and not alert.read]

    @callback
    def _mark_read(self, asked: list[int], unread: set[int] | None) -> None:
        """Remember which emails somebody has read, for a lamp that waits for that."""
        if unread is not None:
            for alert in self._unread_alerts():
                alert.read = alert.mail in asked and alert.mail not in unread
        if self._listener:
            self._listener.listen_for_reading(bool(self._unread_alerts()))

    async def _look_at_alerts(self) -> None:
        """See if somebody was faster, and has read an email before it was told."""
        told, self._told = self._told, False
        asked = [alert.mail for alert in self._unread_alerts() if alert.mail]
        if told and asked:
            with suppress(MailboxError):
                self._mark_read(asked, await self.async_imap(self.mailbox.unread, asked))
                self.async_update_listeners()

    async def _first_look(self, watch: Watch) -> bool:
        """Learn the current situation from past emails, without a word."""
        config, state = watch.config, watch.state
        try:
            headers = await async_find_emails(self, config)
        except MailboxError as err:
            LOGGER.debug("First look postponed for %s: %s", config.name, err)
            return False
        headers = [header for header in headers if header.sender != self.address]
        now = dt_util.utcnow()

        def recent(days: int) -> list[MailHeader]:
            return [header for header in headers if header.date > now - timedelta(days=days)]

        useful: list[MailHeader] = []
        if config.kind is Kind.CHANGE:
            useful = (recent(45) if len(recent(45)) > 3 else headers[:3])[:8]
        elif config.kind is Kind.DATES:
            useful = recent(120)[:12]
        elif config.kind is Kind.EVENT:
            # What was announced last week may still be to come
            useful = recent(30)[:5]
        elif config.kind is Kind.TOTAL:
            period = self._period_key(config, now)
            useful = [item for item in headers if self._period_key(config, item.date) == period]
        if headers and not config.keywords:
            state.last_mail = headers[0].date.isoformat()
        state.mails = len(headers)
        state.seen = [header.key for header in reversed(headers)][-SEEN:]
        state.pending = [Pending(header, silent=True) for header in reversed(useful)]
        state.started = True
        self.save()
        return True

    async def _read_waiting(self) -> None:
        """Read the emails that wait, the oldest first."""
        if not self.hass.is_running:
            # The AI may not be there yet
            return
        now = dt_util.now()
        waiting = [
            (watch, pending)
            for watch in self.watches.values()
            if self._is_time(watch, now)
            for pending in watch.state.pending
        ]
        waiting.sort(key=lambda item: item[1].header.date)
        for watch, pending in waiting:
            if self.watches.get(watch.config.id) is not watch:
                continue
            try:
                await self._read_one(watch, pending)
            except (AIMissingError, DailyLimitError, AIUnavailableError) as err:
                watch.state.error = self._ai_trouble(err)
                pending.needs_ai = True
                continue
            except AIUnclearError as err:
                LOGGER.info("An email could not be read for %s: %s", watch.config.name, err)
                pending.tries += 1
                if pending.tries < _MAX_TRIES:
                    continue
                if not pending.silent:
                    await self._tell(
                        watch,
                        AlertType.UNREADABLE,
                        watch.messages.get("unreadable"),
                        header=pending.header,
                    )
            except MailboxError as err:
                LOGGER.debug("Reading stopped: %s", err)
                break
            else:
                watch.state.error = None
            if pending in watch.state.pending:
                watch.state.pending.remove(pending)
            self.save()
            self.async_update_listeners()
        for watch in self.watches.values():
            # Emails still waiting for the AI are read as soon as it is back, not next month
            if self._is_time(watch, now) and not watch.state.pending:
                watch.state.last_run = now.isoformat()

    async def async_catch_up(self) -> None:
        """Read what waits right now: somebody is looking."""
        async with self._work_lock, self.async_signed_in():
            await self._read_inbox(at_once=True)
        if self._more:
            # Something else came up in the meantime
            self.async_wake()

    async def _read_inbox(self, *, at_once: bool = False) -> None:
        """Read the emails that nobody asked for, when the person agreed."""
        if not self.hass.is_running:
            return
        try:
            await self.inbox.async_work(at_once=at_once)
        except (AIMissingError, DailyLimitError, AIUnavailableError) as err:
            self._ai_trouble(err)
        except MailboxError as err:
            LOGGER.debug("Reading stopped: %s", err)

    def _is_time(self, watch: Watch, now: datetime) -> bool:
        """Return if a watch reads its emails now."""
        config, state = watch.config, watch.state
        if config.frequency is Frequency.ASAP or not state.last_run:
            # The first look does not wait for the chosen day
            return True
        last = dt_util.as_local(datetime.fromisoformat(state.last_run))
        return last < self._last_due(config, now)

    @staticmethod
    def _last_due(config: WatchConfig, now: datetime) -> datetime:
        """Return the last moment a watch was meant to run."""
        at = _parse_time(config.at)
        day = now.date()
        if datetime.combine(day, at, now.tzinfo) > now:
            day -= timedelta(days=1)
        if config.frequency is Frequency.WEEKLY:
            day -= timedelta(days=(day.weekday() - config.weekday) % 7)
        elif config.frequency is Frequency.MONTHLY:
            while day != _month_day(day, config.month_day):
                day -= timedelta(days=1)
        return datetime.combine(day, at, now.tzinfo)

    async def _read_one(self, watch: Watch, pending: Pending) -> None:
        """Read an email, and act on it."""
        config, state, header = watch.config, watch.state, pending.header
        if config.kind is Kind.ABSENCE and not config.keywords:
            self._remember_mail(watch, header, Reading(source="none"))
            return
        if pending.needs_ai:
            self.check_ai()
        text = await self.async_text(header, read_pdf=config.read_pdf)
        if text is None:
            LOGGER.debug("An email for %s is gone", config.name)
            return
        if not config.matches_text(header, text):
            return
        if config.keywords and not pending.tries:
            self._note(watch, header)
        if self._is_double(watch, header, text):
            return
        if config.kind is Kind.ABSENCE:
            self._remember_mail(watch, header, Reading(source="none"))
            return
        if pending.silent and config.kind in (Kind.DATES, Kind.EVENT):
            now = dt_util.now()
            sent = dt_util.as_local(header.date)
            content = f"{header.subject}\n{text}"
            if sent < now - _RECENT and not names_day_after(content, sent.date(), now.date()):
                # The first look is only after what is still to come
                return
        reading = await self._read(watch, header, text)
        self._remember_print(watch, header, text)
        if not reading.relevant:
            return
        if not reading.items or config.kind is Kind.EVENT:
            self._remember_mail(watch, header, reading)
        if not reading.items:
            template = learner.template_key(header.sender, header.subject)
            if template in state.samples and not pending.silent:
                # This sender used to give a value: something changed in its emails
                await self._tell(
                    watch, AlertType.UNREADABLE, watch.messages.get("unreadable"), header=header
                )
                return
        if config.kind is Kind.EVENT:
            await self._apply_event(watch, pending, reading)
        elif config.kind is Kind.DATES:
            await self._plan(watch, pending, reading)
        elif config.kind is Kind.TOTAL:
            await self._apply_total(watch, pending, reading)
        else:
            await self._apply_change(watch, pending, reading)

    # ----------------------------------------------------------------------- reading

    async def _read(self, watch: Watch, header: MailHeader, text: str) -> Reading:
        """Read an email with what was learned, or with the AI."""
        config, state = watch.config, watch.state
        if (cached := self._previews.pop(self._preview_key(config, header), None)) is not None:
            self._learn(watch, header, text, cached)
            return cached
        learned: Reading | None = None
        template = learner.template_key(header.sender, header.subject)
        rule = state.rules.get(template)
        if rule and (found := learner.apply(rule, text)):
            written = watch.messages.amount(found.value, found.unit)
            learned = Reading(
                items=[Item(found.label, written, found.value, found.unit)], source="rule"
            )
            rule["reads"] += 1
            # A change is worth a second opinion before it is told
            sure = config.kind is Kind.TOTAL or not self._is_change(watch, learned.items[0])
            if sure and rule["reads"] % learner.SPOT_CHECK_EVERY:
                state.rule_reads += 1
                return learned
        known = [item.label for item in state.items.values()]
        moments = announced(state.moments, header.sender)
        try:
            async with self.async_ai():
                reading = await self.assistant.async_read(config, header, text, known, moments)
        except AIMissingError, AIUnavailableError, DailyLimitError:
            if learned:
                state.rule_reads += 1
                return learned
            raise
        state.ai_reads += 1
        self._learn(watch, header, text, reading)
        return reading

    @callback
    def _learn(self, watch: Watch, header: MailHeader, text: str, reading: Reading) -> None:
        """Keep what surrounds the value, to do without the AI next time."""
        if watch.config.kind not in (Kind.CHANGE, Kind.TOTAL) or len(reading.items) != 1:
            return
        item = reading.items[0]
        if item.value is None or item.value < 0:
            return
        state = watch.state
        template = learner.template_key(header.sender, header.subject)
        sample = learner.make_sample(text, item.label, item.value, item.unit)
        state.rules.pop(template, None)
        if sample is None:
            state.samples.pop(template, None)
            return
        previous = state.samples.get(template, [])
        for other in reversed(previous):
            if rule := learner.learn(other, sample, text, item.value):
                state.rules[template] = rule
                break
        state.samples[template] = [*previous, sample][-2:]

    def _preview_key(self, config: WatchConfig, header: MailHeader) -> str:
        parts = (config.kind, config.instruction, config.read_pdf, config.language)
        raw = f"{'|'.join(map(str, parts))}|{header.key}"
        return hashlib.sha1(raw.encode(), usedforsecurity=False).hexdigest()[:20]

    @callback
    def remember(self, config: WatchConfig, header: MailHeader, reading: Reading) -> None:
        """Keep the reading shown during the setup, so the watch does not ask twice."""
        self._previews[self._preview_key(config, header)] = reading
        self._previews = dict(list(self._previews.items())[-20:])
        self.save()

    # ------------------------------------------------------------------------------ AI

    @property
    def ais(self) -> list[str]:
        """Return the AIs that may read the emails, the chosen one first.

        When it has answered all it may, another one of the same account goes on. Emails only
        go to another company when the person says so.
        """
        options = self.config_entry.options
        main = pick_ai(self.hass, options.get(CONF_AI_ENTITY), self._last_ai)
        if main is None:
            return []
        self._last_ai = main
        registry = er.async_get(self.hass)
        accounts = {
            ai: entry.config_entry_id
            for ai in ai_entities(self.hass)
            if (entry := registry.async_get(ai)) and entry.config_entry_id
        }
        found = [main, *(ai for ai, account in accounts.items() if account == accounts.get(main))]
        backup = options.get(CONF_BACKUP_AI)
        if backup and self.hass.states.get(backup):
            found.insert(1, backup)
        return list(dict.fromkeys(found))

    @property
    def ai_entity(self) -> str | None:
        """Return the AI that reads the emails now."""
        ais = self.ais
        return next((ai for ai in ais if not self._ai_rest(ai)), ais[0] if ais else None)

    def _ai_rest(self, ai: str) -> datetime | None:
        return self.allowance.back(ai_key(self.hass, ai))

    def _ai_plan(self) -> Plan:
        """Return what the pace depends on."""
        ais = sorted(ai_key(self.hass, ai) for ai in self.ais)
        return Plan(self.daily_limit, self.calls_today, ais)

    @property
    def ai_problem(self) -> str:
        """Return why the AI does not answer, nothing when all is well.

        Free plans are often busy for a minute: nobody has to know.
        """
        # What follows is for programmers
        return self._ai_error.partition("{")[0].strip(" :\n") if self._ai_failures > 2 else ""

    @property
    def _ai_rests_until(self) -> datetime | None:
        """Return when the first AI goes on, when all of them have reached their own limit."""
        backs = [self._ai_rest(ai) for ai in self.ais]
        return min(back for back in backs if back) if backs and all(backs) else None

    @property
    def ai_back(self) -> datetime | None:
        """Return when an AI goes on, after all of them stopped. A few minutes are no news."""
        back = self._ai_rests_until
        return back if back and back - dt_util.utcnow() > _LONG_BREAK else None

    @property
    def daily_limit(self) -> int:
        """Return how many questions the AI may get in a day."""
        return int(self.config_entry.options.get(CONF_DAILY_LIMIT, DEFAULT_DAILY_LIMIT))

    @callback
    def _new_day(self) -> None:
        today = dt_util.now().date().isoformat()
        if self._calls_day != today:
            self._calls_day, self.calls_today = today, 0
            ir.async_delete_issue(self.hass, DOMAIN, self._issue("daily_limit"))

    @callback
    def _count_call(self, more: int) -> None:
        self._new_day()
        self.calls_today = max(0, self.calls_today + more)
        self.allowance.count(more)
        self.save()

    @callback
    def _ai_answered(self, entity_id: str, refusal: AISpentError | None) -> None:
        """Remember which AI needs a rest, and which one is back."""
        key = ai_key(self.hass, entity_id)
        if refusal:
            self.allowance.refuse(key, refusal)
        else:
            self.allowance.works(key)

    @property
    def is_hushed(self) -> bool:
        """Return if the person wants no advice for now."""
        return self._hushed_until is not None and dt_util.utcnow() < self._hushed_until

    @callback
    def async_hush(self) -> None:
        """Keep the advice for later."""
        self._hushed_until = dt_util.utcnow() + _HUSH
        self.save()
        self.async_update_listeners()

    @property
    def is_spent(self) -> bool:
        """Return if the AI has answered all that the person allows in a day."""
        return self.calls_today >= self.daily_limit

    @callback
    def check_ai(self, *, at_once: bool = False) -> None:
        """Refuse to ask when it is pointless, or too much for one day."""
        if self.ai_entity is None:
            raise AIMissingError
        if self.is_spent:
            raise DailyLimitError
        resting = self._ai_rests_until or (
            self._ai_retry_at and dt_util.utcnow() < self._ai_retry_at
        )
        if resting and not at_once:
            raise AIUnavailableError("The AI gets a break")

    @asynccontextmanager
    async def async_ai(self, *, at_once: bool = False) -> AsyncIterator[None]:
        """Ask the AI within the limits. Not right after a failure, unless somebody is there."""
        self.check_ai(at_once=at_once)
        yield
        self._ai_works()

    @callback
    def _ai_trouble(self, err: Exception) -> str:
        """Tell the person when the AI cannot answer. Return why."""
        if isinstance(err, AIUnavailableError):
            self._ai_down(err)
            return self._ai_error or str(err)
        key = "ai_missing" if isinstance(err, AIMissingError) else "daily_limit"
        self._ai_problem(key)
        return key

    def _issue(self, key: str) -> str:
        return f"{key}_{self.config_entry.entry_id}"

    @callback
    def _ai_problem(self, key: str, **placeholders: str) -> None:
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            self._issue(key),
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=key,
            translation_placeholders={
                "mailbox": self.config_entry.title,
                "limit": str(self.daily_limit),
                **placeholders,
            },
        )

    @callback
    def _ai_down(self, err: AIUnavailableError) -> None:
        now = dt_util.utcnow()
        if isinstance(err, AISpentError):
            # It says when it goes on: trying before is pointless
            self._ai_error = str(err)[:200]
            self._ai_retry_at = None if self._ai_rests_until else err.back
            return
        if self._ai_rests_until or (self._ai_retry_at and now < self._ai_retry_at):
            return
        self._ai_error = str(err)[:200]
        minutes = _BACKOFF[min(self._ai_failures, len(_BACKOFF) - 1)]
        self._ai_failures += 1
        self._ai_retry_at = now + timedelta(minutes=minutes)
        LOGGER.info("The AI did not answer, next try in %s minutes: %s", minutes, err)
        if self._ai_failures >= len(_BACKOFF):
            self._ai_problem("ai_down", error=self._ai_error)

    @callback
    def _ai_works(self) -> None:
        self._ai_failures = 0
        self._ai_retry_at = None
        for key in ("ai_down", "ai_missing"):
            ir.async_delete_issue(self.hass, DOMAIN, self._issue(key))

    # -------------------------------------------------------------------------- doubles

    @staticmethod
    def _print(header: MailHeader, text: str) -> str:
        raw = f"{header.sender}|{squash(header.subject)}|{squash(text)}"
        return hashlib.sha1(raw.encode(), usedforsecurity=False).hexdigest()[:16]

    def _is_double(self, watch: Watch, header: MailHeader, text: str) -> bool:
        """Return if the same email came twice, as some senders do."""
        mark = self._print(header, text)
        return any(
            mark == known
            and abs(header.date - datetime.fromisoformat(moment)) < timedelta(days=_DOUBLE_DAYS)
            for known, moment in watch.state.prints
        )

    def _remember_print(self, watch: Watch, header: MailHeader, text: str) -> None:
        mark = [self._print(header, text), header.date.isoformat()]
        watch.state.prints = [*watch.state.prints, mark][-20:]

    # -------------------------------------------------------------------------- history

    @callback
    def _remember_mail(
        self, watch: Watch, header: MailHeader, reading: Reading, item: Item | None = None
    ) -> None:
        entry: dict[str, Any] = {
            "date": header.date.isoformat(),
            "subject": header.subject,
            "source": reading.source,
        }
        if item:
            entry |= {"label": item.label, "value": item.value, "unit": item.unit}
            entry["text"] = show(watch.messages, item)
            if item.start:
                entry["when"] = item.start
        else:
            entry["text"] = reading.summary
        if watch.config.kind is Kind.EVENT:
            entry["match"] = reading.match
        history = sorted([*watch.state.history, entry], key=lambda one: one["date"])
        watch.state.history = history[-HISTORY:]

    # --------------------------------------------------------------------------- change

    @staticmethod
    def _item_key(state: WatchState, key: str, *, alone: bool) -> str:
        """Recognise a value the AI may name a little differently."""
        if key in state.items or not state.items:
            return key
        named = [known for known in state.items if not known.isdigit()]
        if key.isdigit() or not named:
            return key
        if alone and len(state.items) == 1:
            return named[0]
        closest = max(named, key=lambda known: SequenceMatcher(None, key, known).ratio())
        return closest if SequenceMatcher(None, key, closest).ratio() > 0.8 else key

    @staticmethod
    def _differs(known: Tracked, item: Item) -> bool:
        if known.value is not None and item.value is not None:
            # Half a cent for a bill, much less for a price per kWh
            step = min(0.005, max(abs(known.value) * 0.0005, 0.000005))
            return abs(known.value - item.value) >= step or known.unit != item.unit
        return squash(known.written) != squash(item.written)

    def _is_change(self, watch: Watch, item: Item) -> bool:
        key = self._item_key(watch.state, _label_key(item.label), alone=True)
        known = watch.state.items.get(key)
        return known is None or self._differs(known, item)

    async def _apply_change(self, watch: Watch, pending: Pending, reading: Reading) -> None:
        """Compare the values of an email with the ones before."""
        state, messages, header = watch.state, watch.messages, pending.header
        alone = len(reading.items) == 1
        numbers = Counter(_label_key(item.label) for item in reading.items)
        lines: list[str] = []
        first: dict[str, Any] = {}
        kind = AlertType.CHANGED
        before = bool(state.items)
        for item in reading.items:
            self._remember_mail(watch, header, reading, item)
            # A contract can come with several amounts in the same email
            several = numbers[_label_key(item.label)] > 1
            key = self._item_key(state, _label_key(item.label, whole=several), alone=alone)
            known = state.items.get(key)
            moment = header.date.isoformat()
            if known is None:
                state.items[key] = Tracked(
                    item.label, item.written, item.value, item.unit, moment, header.subject
                )
                if before:
                    new = show(messages, item)
                    text = messages.get("new_item", new=new)
                    lines.append(self._labelled(watch, item.label, text))
                    first = first or {"label": item.label, "new": new}
                    kind = AlertType.NEW_ITEM if len(lines) == 1 else kind
                continue
            if datetime.fromisoformat(known.mail_date) > header.date:
                continue
            if self._differs(known, item):
                told = self._compare(watch, known, item)
                if told:
                    lines.append(self._labelled(watch, known.label, told["text"]))
                    first = first or {"label": known.label, **told["data"]}
                    kind = AlertType.CHANGED
                known.previous = show(messages, known)
                known.changed_at = moment
                known.written, known.value, known.unit = item.written, item.value, item.unit
            known.mail_date, known.subject = moment, header.subject
        if lines and not pending.silent:
            await self._tell(watch, kind, "\n".join(lines), header=header, data=first)

    @staticmethod
    def _labelled(watch: Watch, label: str, text: str) -> str:
        """Name the value when a watch follows several."""
        if len(watch.state.items) < 2 or not label:
            return text
        return watch.messages.get("labelled", label=label, text=text)

    @staticmethod
    def _compare(watch: Watch, known: Tracked, item: Item) -> dict[str, Any] | None:
        """Return what to say about a change, None when it is not worth it."""
        config, messages = watch.config, watch.messages
        new = show(messages, item)
        if known.value is None or item.value is None or known.unit != item.unit:
            old = show(messages, known)
            return {
                "text": messages.get("changed_text", old=old, new=new),
                "data": {"old": old, "new": new},
            }
        reference = known.value if known.reference is None else known.reference
        percent = (item.value - reference) / abs(reference) * 100 if reference else None
        small = config.min_change and percent is not None and abs(percent) < config.min_change
        if small:
            # Small steps add up: keep comparing with the value last told
            known.reference = reference
            return None
        known.reference = None
        if config.only_increase and item.value <= reference:
            return None
        old = messages.amount(reference, known.unit)
        data = {
            "old": old,
            "new": new,
            "old_value": reference,
            "new_value": item.value,
            "unit": item.unit,
        }
        if percent is None or abs(percent) >= 1000:
            return {"text": messages.get("changed", old=old, new=new), "data": data}
        shown = messages.amount(round(percent, 0 if abs(percent) >= 10 else 1), "%")
        data["percent"] = round(percent, 1)
        text = messages.get(
            "changed_percent", old=old, new=new, percent=shown if percent < 0 else f"+{shown}"
        )
        return {"text": text, "data": data}

    # ---------------------------------------------------------------------------- event

    async def _apply_event(self, watch: Watch, pending: Pending, reading: Reading) -> None:
        """Tell about an email that announces what the person waits for."""
        told, sender = watch.state.alert, harmless(pending.header.sender_text)
        if told and reading.over and told.data.get("sender") == sender:
            # The camera is back, the parcel was collected
            self.async_dismiss(watch.config.id)
        called_off = await self._plan(watch, pending, reading)
        if not reading.match or pending.silent or (called_off and not reading.items):
            return
        summary = reading.summary or harmless(pending.header.subject)
        text = (
            summary if reading.verified else watch.messages.get("happened_unsure", summary=summary)
        )
        data = {
            key: value
            for item in reading.items[:1]
            for key, value in (("label", item.label), ("start", item.start), ("end", item.end))
        }
        await self._tell(watch, AlertType.HAPPENED, text, header=pending.header, data=data)

    # ---------------------------------------------------------------------------- dates

    async def _plan(self, watch: Watch, pending: Pending, reading: Reading) -> bool:
        """Keep the calendar of a watch up to date. Return if something was called off."""
        config, state, header = watch.config, watch.state, pending.header
        now = dt_util.now()
        if config.kind is Kind.EVENT and reading.items and reading.cancelled:
            # Another date instead of the first one
            reading.items[0].replaces = reading.cancelled[0]
        moved = {item.replaces for item in reading.items}
        gone = [
            moment
            for moment in announced(state.moments, header.sender)
            if moment.key in reading.cancelled and moment.key not in moved
        ]
        state.moments = [moment for moment in state.moments if moment not in gone]
        fresh: list[Moment] = []
        for item in reading.items:
            if item.start is None:
                continue
            moment = Moment(
                item.label,
                item.start,
                item.end,
                subject=harmless(header.subject),
                sender=header.sender,
                details=reading.summary,
                mail=header.key,
            )
            if moment.ends <= now:
                continue
            if config.kind is Kind.DATES:
                self._remember_mail(watch, header, reading, item)
            if put(state.moments, moment, item.replaces):
                fresh.append(moment)
        state.moments.sort(key=lambda moment: moment.start)
        if pending.silent:
            return bool(gone)
        # The dates of a person who wants no reminder are for the home alone
        home_only = config.kind is Kind.DATES and not config.remind_days
        for moment in gone:
            text = watch.messages.get("cancelled", text=self._written(watch, moment))
            await self._tell(
                watch,
                AlertType.CANCELLED,
                text,
                header=header,
                data=_about(moment),
                quiet=home_only,
            )
        for moment in fresh if config.kind is Kind.DATES else ():
            await self._tell(
                watch,
                AlertType.SCHEDULED,
                self._written(watch, moment),
                header=header,
                data=_about(moment),
                quiet=True,
            )
        return bool(gone)

    @staticmethod
    def _written(watch: Watch, moment: Moment) -> str:
        when = watch.messages.span(moment.start, moment.end, dt_util.now().date())
        return watch.messages.get("labelled", label=moment.label, text=when)

    async def _remind(self, watch: Watch, now: datetime) -> None:
        """Remind of the dates that come close."""
        config, state = watch.config, watch.state
        today = now.date()
        if now.time() < _parse_time(config.at):
            return
        lines: list[str] = []
        first: Moment | None = None
        for known in state.moments:
            left = (known.day - today).days
            due = [days for days in config.remind_days if left <= days]
            if left < 0 or not due or min(due) in known.reminded:
                continue
            known.reminded = due
            first = first or known
            key = {0: "due_today", 1: "due_tomorrow"}.get(left, "due_days")
            day = watch.messages.day(known.day, year=known.day.year != today.year)
            line = watch.messages.get(key, label=known.label, days=left, date=day)
            hours = watch.messages.hours(known.start, known.end)
            lines.append(f"{line}, {hours}" if hours else line)
        if first:
            data = _about(first) | {"days": (first.day - today).days}
            await self._tell(watch, AlertType.DUE, "\n".join(lines), data=data)

    # ---------------------------------------------------------------------------- total

    @staticmethod
    def _period_key(config: WatchConfig, moment: datetime) -> str:
        day = dt_util.as_local(moment)
        return f"{day.year}" if config.period is Period.YEAR else f"{day.year}-{day.month:02d}"

    async def _apply_total(self, watch: Watch, pending: Pending, reading: Reading) -> None:
        """Add the amounts of an email to the running total."""
        config, state, header = watch.config, watch.state, pending.header
        amounts = [item for item in reading.items if item.value is not None]
        for item in amounts:
            self._remember_mail(watch, header, reading, item)
        period = self._period_key(config, header.date)
        if state.period_key is None or period > state.period_key:
            await self._close_period(watch, period, silent=pending.silent)
        if period != state.period_key or not amounts:
            return
        if state.period_unit is None:
            state.period_unit = amounts[0].unit
        state.period_total = round(
            state.period_total
            + sum(item.value or 0 for item in amounts if item.unit == state.period_unit),
            2,
        )
        state.period_count += 1
        if config.limit and state.period_total >= config.limit and not state.limit_told:
            state.limit_told = True
            if not pending.silent:
                messages = watch.messages
                text = messages.get(
                    "limit",
                    total=messages.amount(state.period_total, state.period_unit),
                    period=messages.period(period),
                    limit=messages.amount(config.limit, state.period_unit),
                )
                await self._tell(
                    watch,
                    AlertType.LIMIT,
                    text,
                    header=header,
                    data={"total": state.period_total, "unit": state.period_unit},
                )

    async def _close_period(self, watch: Watch, period: str, *, silent: bool = False) -> None:
        """Sum up a month or a year, and start the next one."""
        state, messages = watch.state, watch.messages
        if state.period_key and state.period_count and watch.config.summary and not silent:
            text = messages.get(
                "summary",
                period=messages.period(state.period_key),
                total=messages.amount(state.period_total, state.period_unit),
                count=state.period_count,
            )
            data = {
                "period": state.period_key,
                "total": state.period_total,
                "unit": state.period_unit,
                "count": state.period_count,
            }
            await self._tell(watch, AlertType.SUMMARY, text, data=data)
        state.period_key = period
        state.period_total, state.period_count, state.limit_told = 0, 0, False

    # ------------------------------------------------------------------------- calendar

    async def _check_calendar(self, watch: Watch, now: datetime) -> None:
        """Do what depends on the date and not on an email."""
        if not watch.state.started:
            return
        oldest = now.date() - timedelta(days=_KEEP_PAST_DAYS)
        watch.state.moments = [moment for moment in watch.state.moments if moment.day >= oldest]
        if watch.config.kind is Kind.DATES:
            await self._remind(watch, now)
        if watch.config.kind is Kind.TOTAL and not watch.state.pending:
            period = self._period_key(watch.config, now)
            late_enough = now.time() >= _parse_time(watch.config.at)
            if watch.state.period_key is None or (period > watch.state.period_key and late_enough):
                await self._close_period(watch, period)
                self.save()
        await self._check_missing(watch, now)

    async def _check_missing(self, watch: Watch, now: datetime) -> None:
        """Notice the email that did not come."""
        config, state, messages = watch.config, watch.state, watch.messages
        if config.expect is Expect.NEVER or state.pending:
            return
        created = dt_util.as_local(datetime.fromisoformat(state.created))
        last = dt_util.as_local(state.last_mail_at) if state.last_mail_at else None
        if config.expect is Expect.MONTH_DAY:
            due = self._last_expected(config, now)
            limit = datetime.combine(
                due + timedelta(days=config.expect_grace + 1), _parse_time(config.at), now.tzinfo
            )
            # An email a little early still counts
            here = last is not None and last.date() >= due - timedelta(days=12)
            mark = due.isoformat()
            text = messages.get("missing_day", day=messages.day(due))
        else:
            start = last or created
            limit = start + timedelta(days=config.expect_days)
            here = False
            mark = start.date().isoformat()
            text = messages.get("missing_silence", days=(now - start).days)
        if (
            here
            or now < limit
            or limit < created
            or state.missing_told == mark
            # A mailbox out of reach says nothing about the email
            or self.last_check is None
            or self.last_check < limit
        ):
            return
        state.missing_told = mark
        if last:
            day = messages.day(last.date(), year=last.year != now.year)
            text += " " + messages.get("missing_last", date=day)
        data = {"last": last.isoformat() if last else None}
        await self._tell(watch, AlertType.MISSING, text, data=data)

    @staticmethod
    def _last_expected(config: WatchConfig, now: datetime) -> date:
        """Return the last expected day whose tolerance is over."""
        day = _month_day(now.date(), config.expect_day)
        while day + timedelta(days=config.expect_grace) >= now.date():
            day = _month_day(day.replace(day=1) - timedelta(days=1), config.expect_day)
        return day

    # --------------------------------------------------------------------------- alerts

    async def _tell(
        self,
        watch: Watch,
        kind: AlertType,
        text: str,
        *,
        header: MailHeader | None = None,
        data: dict[str, Any] | None = None,
        quiet: bool = False,
    ) -> None:
        """Speak up. Quietly: for the automations only."""
        details = dict(data or {})
        if header:
            details |= {
                "subject": harmless(header.subject),
                "sender": harmless(header.sender_text),
                "email_date": header.date.isoformat(),
            }
        alert = Alert(kind, text, dt_util.utcnow().isoformat(), details)
        if not quiet:
            if header:
                alert.mail, self._told = header.uid, True
            watch.state.alert = alert
        self.save()
        self.async_update_listeners()
        for listener in list(self.alert_listeners.get(watch.config.id, [])):
            listener(alert)
        async_announce(self, watch, alert)
        if not quiet:
            await async_deliver(self, watch, alert)

    @callback
    def _clear(self, watch: Watch) -> None:
        watch.state.alert = None
        async_withdraw(self, watch)

    @callback
    def async_dismiss(self, watch_id: str) -> None:
        """Forget an alert the person has seen."""
        if (watch := self.watches.get(watch_id)) and watch.state.alert:
            self._clear(watch)
            self.save()
            self.async_update_listeners()

    @callback
    def async_listen_alerts(
        self, watch_id: str, listener: Callable[[Alert], None]
    ) -> CALLBACK_TYPE:
        """Hear about the alerts of a watch."""
        listeners = self.alert_listeners.setdefault(watch_id, [])
        listeners.append(listener)
        return lambda: listeners.remove(listener)


def _month_day(day: date, number: int) -> date:
    """Return a day of the month of a date. The 31st is the last day of shorter months."""
    following = (day.replace(day=28) + timedelta(days=4)).replace(day=1)
    last = (following - timedelta(days=1)).day
    return day.replace(day=min(number, last))
