"""From a sentence to a watch: find the emails it is about, and their rhythm."""

from __future__ import annotations

from collections.abc import Iterable
from contextlib import suppress
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from functools import partial
from itertools import pairwise
from math import ceil
import re
from statistics import median
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

from homeassistant.config_entries import ConfigSubentry
from homeassistant.const import CONF_LANGUAGE
from homeassistant.core import callback
from homeassistant.util import dt as dt_util

from .actions import Action
from .amounts import fold, is_month_name, squash
from .assistant import AIMissingError, AIUnavailableError, AIUnclearError, Group
from .const import (
    CONF_EXPECT,
    CONF_EXPECT_DAY,
    CONF_EXPECT_DAYS,
    CONF_EXPECT_GRACE,
    CONF_INSTRUCTION,
    CONF_KEYWORDS,
    CONF_KIND,
    CONF_LIMIT,
    CONF_MIN_CHANGE,
    CONF_ONLY_INCREASE,
    CONF_PERIOD,
    CONF_READ_PDF,
    CONF_REMIND_DAYS,
    CONF_SENDERS,
    CONF_SUBJECTS,
    LOGGER,
    SUBENTRY_WATCH,
    Expect,
    Kind,
    Period,
)
from .learner import template_key
from .mailbox import MailboxAuthError, MailboxError, MailHeader
from .models import Reading, WatchConfig

if TYPE_CHECKING:
    from .coordinator import VigimailCoordinator

HISTORY_DAYS = 365
_MAX_GROUPS = 60
_MAX_SENDERS = 8
_MAX_SUBJECTS = 8
_READ = 3
"""Emails the AI reads, at most, to show an example."""
_COMMON_WORD = 100
_COMMON_PHRASE = 365
"""Emails in a year above which words say nothing: newsletters hold them too."""


@dataclass(slots=True, frozen=True)
class Cadence:
    """How often similar emails come."""

    silence: int
    """Days without an email that would be unusual."""
    month_day: int | None = None
    """The usual day, for a monthly email."""


@dataclass(slots=True)
class Preview:
    """What a watch would have seen."""

    headers: list[MailHeader] = field(default_factory=list)
    cadence: Cadence | None = None
    reading: Reading | None = None
    read_pdf: bool = False
    """The value was only in the attachment."""
    problem: str | None = None
    """`ai_missing`, `ai_down` or `unclear`."""


def group_headers(headers: Iterable[MailHeader], words: Iterable[str] = ()) -> list[Group]:
    """Put emails written from the same template together.

    The ones that mention most of the words come first, then the most frequent.
    """
    wanted = {fold(part) for word in words for part in word.split() if len(part) > 2}
    groups: dict[str, Group] = {}
    for header in headers:
        key = template_key(header.sender, header.subject)
        if group := groups.get(key):
            group.count += 1
            if header.date > group.last:
                group.last, group.subject = header.date, header.subject
        else:
            groups[key] = Group(header.sender, header.sender_name, header.subject, 1, header.date)

    def rank(group: Group) -> tuple[int, int, datetime]:
        shown = fold(f"{group.sender_name} {group.sender} {group.subject}")
        return sum(word in shown for word in wanted), group.count, group.last

    return sorted(groups.values(), key=rank, reverse=True)


def stable_phrase(subject: str) -> str:
    """Return the longest part of a subject that does not change from one email to the next."""
    subject = re.sub(r"^\s*(?:(?:re|fw|fwd|tr|aw|wg|rv)\s*:\s*)+", "", subject, flags=re.IGNORECASE)
    runs: list[list[str]] = [[]]
    for word in subject.split():
        if re.search(r"\d", word) or is_month_name(word.strip(",.;:!?()[]")):
            runs.append([])
        else:
            runs[-1].append(word)
    best = max((" ".join(run) for run in runs), key=len)
    return best.strip(" ,.;:!?-–—|#()[]«»\"'")


def find_cadence(dates: Iterable[datetime]) -> Cadence | None:
    """Return the rhythm of past emails, None when there are too few."""
    days = sorted({dt_util.as_local(moment).date() for moment in dates})
    if len(days) < 4:
        return None
    gaps = [(after - before).days for before, after in pairwise(days)]
    silence = ceil(max(gaps[-12:]) * 1.3) + 3
    middle = median(gaps)
    recent = days[-6:]
    monthly = 26 <= middle <= 33 and all(abs(gap - middle) <= 7 for gap in gaps[-6:])
    if not monthly:
        return Cadence(silence)
    # Days of the month on a circle: the 30th and the 2nd are close
    numbers = [day.day for day in recent]
    if max(numbers) - min(numbers) > 20:
        numbers = [number + 30 if number < 11 else number for number in numbers]
    usual = round(median(numbers))
    return Cadence(silence, (usual - 1) % 30 + 1)


def expectation(kind: Kind, cadence: Cadence | None) -> dict[str, Any]:
    """Suggest how to notice a missing email."""
    if kind not in (Kind.ABSENCE, Kind.CHANGE):
        return {CONF_EXPECT: Expect.NEVER}
    if cadence is None:
        if kind is Kind.CHANGE:
            return {CONF_EXPECT: Expect.NEVER}
        return {CONF_EXPECT: Expect.SILENCE, CONF_EXPECT_DAYS: 35}
    if cadence.month_day:
        return {
            CONF_EXPECT: Expect.MONTH_DAY,
            CONF_EXPECT_DAY: cadence.month_day,
            CONF_EXPECT_GRACE: 5,
        }
    return {CONF_EXPECT: Expect.SILENCE, CONF_EXPECT_DAYS: cadence.silence}


def history_start(watch: WatchConfig) -> date:
    """Return how far back the emails of a watch matter."""
    today = dt_util.now().date()
    start = today - timedelta(days=HISTORY_DAYS)
    if watch.kind is Kind.TOTAL and watch.period is Period.YEAR:
        return min(start, date(today.year, 1, 1))
    return start


async def async_find_emails(
    coordinator: VigimailCoordinator, watch: WatchConfig
) -> list[MailHeader]:
    """Return the past emails of a watch, the newest first."""
    if watch.is_open:
        return []
    since = history_start(watch)
    if watch.senders or watch.subjects:
        headers = await coordinator.async_imap(
            coordinator.mailbox.search_filter, watch.senders, watch.subjects, since
        )
    else:
        search = partial(coordinator.mailbox.search_words, whole=True)
        headers = await coordinator.async_imap(search, watch.keywords, since)
    return [header for header in headers if watch.matches(header)]


async def _telling(coordinator: VigimailCoordinator, phrases: list[str], since: date) -> list[str]:
    """Leave out the expressions found everywhere: the AI reads each email that holds one."""
    try:
        counts = await coordinator.async_imap(coordinator.mailbox.count_words, phrases, since)
    except MailboxAuthError:
        raise
    except MailboxError as err:
        LOGGER.debug("The expressions were not counted: %s", err)
        return phrases
    telling = [
        phrase
        for phrase in phrases
        if counts[phrase] <= (_COMMON_PHRASE if " " in phrase else _COMMON_WORD)
    ]
    return telling or sorted(phrases, key=lambda phrase: counts[phrase])[:2]


def _without(request: str, then: str) -> str:
    """Leave out what is for the home: the AI that reads the emails has nothing to do with it."""
    rest = request.replace(then, " ").strip(" \n,;.:") if then else ""
    return rest if len(rest) > 10 else request.strip()


async def async_suggest(
    coordinator: VigimailCoordinator, request: str
) -> tuple[str, dict[str, Any], str]:
    """Turn a sentence into the settings of a watch, and what the home does then."""
    assistant = coordinator.assistant
    wish = await assistant.async_understand(request)
    spoken = coordinator.languages.find(wish.language)
    data: dict[str, Any] = {
        CONF_INSTRUCTION: _without(request, wish.then),
        CONF_KIND: wish.kind,
        CONF_SENDERS: [],
        CONF_SUBJECTS: [],
        CONF_KEYWORDS: [],
        CONF_READ_PDF: wish.read_pdf,
        CONF_PERIOD: wish.period,
        CONF_LIMIT: wish.limit,
        CONF_MIN_CHANGE: wish.min_change,
        CONF_ONLY_INCREASE: wish.only_increase,
        CONF_LANGUAGE: spoken.language if spoken else wish.language,
    }
    if wish.kind is Kind.DATES and not wish.remind:
        data[CONF_REMIND_DAYS] = []
    since = dt_util.now().date() - timedelta(days=HISTORY_DAYS)
    if wish.anyone and wish.phrases and wish.kind in (Kind.EVENT, Kind.DATES):
        # The next free trial comes from a company nobody has heard of: listen to everybody
        data[CONF_KEYWORDS] = await _telling(coordinator, wish.phrases, since)
        return wish.name, data, wish.then
    headers = await coordinator.async_imap(coordinator.mailbox.search_words, wish.words, since)
    own = coordinator.address
    others = [header for header in headers if header.sender != own]
    groups = group_headers(others, wish.words)[:_MAX_GROUPS]
    chosen = await assistant.async_choose(request, groups) if groups else []
    if chosen:
        senders = list(dict.fromkeys(group.sender for group in chosen if group.sender))
        phrases = list(dict.fromkeys(stable_phrase(group.subject) for group in chosen))
        data[CONF_SENDERS] = senders[:_MAX_SENDERS]
        # News come under subjects nobody can foresee: the sender is enough
        if (
            wish.kind is not Kind.EVENT
            and len(phrases) <= _MAX_SUBJECTS
            and all(len(phrase) >= 4 for phrase in phrases)
        ):
            data[CONF_SUBJECTS] = phrases
    else:
        data[CONF_KEYWORDS] = wish.words
    return wish.name, data, wish.then


@dataclass(slots=True)
class Proposal:
    """A watch ready to start."""

    watch: WatchConfig
    data: dict[str, Any]
    preview: Preview
    then: str = ""
    """What the home has to do, in the words of the person."""
    actions: list[Action] = field(default_factory=list)
    """The same, among what the home can do."""

    @callback
    def async_start(self, coordinator: VigimailCoordinator) -> str:
        """Add the watch. Return its identifier."""
        subentry = ConfigSubentry(
            data=MappingProxyType(self.data),
            subentry_type=SUBENTRY_WATCH,
            title=self.watch.name,
            unique_id=None,
        )
        coordinator.hass.config_entries.async_add_subentry(coordinator.config_entry, subentry)
        return subentry.subentry_id


async def async_propose(
    coordinator: VigimailCoordinator, request: str, *, read: bool = True
) -> Proposal:
    """Turn a sentence into a watch, and show what it would have seen."""
    async with coordinator.async_signed_in():
        name, data, then = await async_suggest(coordinator, request)
        watch = WatchConfig.from_data("preview", name, data)
        preview = await async_preview(coordinator, watch, read=read, try_pdf=read)
    actions: list[Action] = []
    if read and then:
        # The person can still choose by hand
        with suppress(AIMissingError, AIUnavailableError, AIUnclearError):
            actions = await coordinator.assistant.async_choose_actions(request, then)
        if actions and not actions[0].what and squash(then) == squash(request):
            # `Put my shifts in the calendar` is for Vigimail, not for the home
            then, actions = "", []
    data |= expectation(watch.kind, preview.cadence)
    if preview.read_pdf:
        data[CONF_READ_PDF] = True
    return Proposal(WatchConfig.from_data("preview", name, data), data, preview, then, actions)


async def async_preview(
    coordinator: VigimailCoordinator,
    watch: WatchConfig,
    *,
    read: bool = True,
    try_pdf: bool = False,
) -> Preview:
    """Show what a watch finds in the mailbox today."""
    preview = Preview(headers=await async_find_emails(coordinator, watch))
    preview.cadence = find_cadence(header.date for header in preview.headers)
    if not (read and watch.needs_ai and preview.headers):
        return preview
    # A server also finds words in the parts of an email that nobody sees: look a bit further
    further = 12 if watch.keywords else _READ
    tries = [(watch, header) for header in preview.headers[:further]]
    if try_pdf and not watch.read_pdf and watch.kind is not Kind.EVENT:
        # Many bills only give their amount in the attachment
        tries.append((replace(watch, read_pdf=True), preview.headers[0]))
    texts: dict[int, str] = {}
    unclear = False
    for config, header in tries:
        if len(texts) == _READ and header.uid not in texts:
            continue
        text = await coordinator.async_text(header, read_pdf=config.read_pdf)
        if text is None or text == texts.get(header.uid) or not config.matches_text(header, text):
            continue
        texts[header.uid] = text
        try:
            reading = await coordinator.assistant.async_read(config, header, text, now=True)
        except AIMissingError:
            preview.problem = "ai_missing"
            return preview
        except AIUnavailableError:
            preview.problem = "ai_down"
            return preview
        except AIUnclearError:
            unclear = True
            continue
        found = bool(reading.items) or watch.kind is Kind.EVENT
        if found:
            coordinator.remember(config, header, reading)
        if found or preview.reading is None:
            preview.reading, preview.read_pdf = reading, config.read_pdf and found
        if found:
            return preview
    if unclear and preview.reading is None:
        preview.problem = "unclear"
    return preview
