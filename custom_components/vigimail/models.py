"""What Vigimail knows about a watch."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from datetime import datetime
from functools import lru_cache
import re
from typing import Any, Self

from homeassistant.const import CONF_LANGUAGE

from .amounts import fold
from .const import (
    CONF_AT,
    CONF_EXCLUDE,
    CONF_EXPECT,
    CONF_EXPECT_DAY,
    CONF_EXPECT_DAYS,
    CONF_EXPECT_GRACE,
    CONF_FREQUENCY,
    CONF_INSTRUCTION,
    CONF_KEYWORDS,
    CONF_KIND,
    CONF_LIMIT,
    CONF_MIN_CHANGE,
    CONF_MONTH_DAY,
    CONF_ONLY_INCREASE,
    CONF_PERIOD,
    CONF_READ_PDF,
    CONF_REMIND_DAYS,
    CONF_SENDERS,
    CONF_SUBJECTS,
    CONF_SUMMARY,
    CONF_WEEKDAY,
    AlertType,
    Expect,
    Frequency,
    Kind,
    Period,
)
from .mailbox import MailHeader
from .moments import Moment

HISTORY = 36
SEEN = 300


@dataclass(slots=True)
class WatchConfig:
    """The settings of a watch."""

    id: str
    name: str
    kind: Kind
    instruction: str = ""
    senders: list[str] = field(default_factory=list)
    subjects: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    exclude: list[str] = field(default_factory=list)
    read_pdf: bool = False
    frequency: Frequency = Frequency.ASAP
    weekday: int = 0
    month_day: int = 1
    at: str = "08:00:00"
    expect: Expect = Expect.NEVER
    expect_day: int = 1
    expect_grace: int = 3
    expect_days: int = 40
    min_change: float = 0
    only_increase: bool = False
    remind_days: list[int] = field(default_factory=lambda: [7, 1])
    period: Period = Period.MONTH
    limit: float = 0
    summary: bool = True
    language: str = ""
    """The language of the alerts. Empty for the one of Home Assistant."""

    @classmethod
    def from_data(cls, watch_id: str, name: str, data: Mapping[str, Any]) -> Self:
        """Build from what the setup dialog saved."""
        default = cls(watch_id, name, Kind(data[CONF_KIND]))

        def number(key: str, fallback: Any) -> Any:
            value = data.get(key)
            return fallback if value is None else value

        kind = Kind(data[CONF_KIND])
        expect = Expect(data.get(CONF_EXPECT) or default.expect)
        if kind is Kind.ABSENCE and expect is Expect.NEVER:
            expect = Expect.SILENCE
        elif kind not in (Kind.ABSENCE, Kind.CHANGE):
            # Left over from another kind
            expect = Expect.NEVER

        return cls(
            id=watch_id,
            name=name,
            kind=kind,
            instruction=data.get(CONF_INSTRUCTION, ""),
            senders=list(data.get(CONF_SENDERS) or []),
            subjects=list(data.get(CONF_SUBJECTS) or []),
            keywords=list(data.get(CONF_KEYWORDS) or []),
            exclude=list(data.get(CONF_EXCLUDE) or []),
            read_pdf=bool(data.get(CONF_READ_PDF)),
            frequency=Frequency(data.get(CONF_FREQUENCY) or default.frequency),
            weekday=int(number(CONF_WEEKDAY, default.weekday)),
            month_day=int(number(CONF_MONTH_DAY, default.month_day)),
            at=data.get(CONF_AT) or default.at,
            expect=expect,
            expect_day=int(number(CONF_EXPECT_DAY, default.expect_day)),
            expect_grace=int(number(CONF_EXPECT_GRACE, default.expect_grace)),
            expect_days=int(number(CONF_EXPECT_DAYS, default.expect_days)),
            min_change=float(number(CONF_MIN_CHANGE, default.min_change)),
            only_increase=bool(data.get(CONF_ONLY_INCREASE)),
            remind_days=sorted({int(day) for day in number(CONF_REMIND_DAYS, default.remind_days)}),
            period=Period(data.get(CONF_PERIOD) or default.period),
            limit=float(number(CONF_LIMIT, default.limit)),
            summary=bool(data.get(CONF_SUMMARY, default.summary)),
            language=data.get(CONF_LANGUAGE) or default.language,
        )

    @property
    def needs_ai(self) -> bool:
        """Return if the emails have to be read, not just noticed."""
        return self.kind is not Kind.ABSENCE

    @property
    def is_open(self) -> bool:
        """Return if nothing narrows the emails down."""
        return not (self.senders or self.subjects or self.keywords)

    def matches(self, header: MailHeader) -> bool:
        """Return if an envelope is worth a look."""
        if self.is_open:
            return False
        sender = _plain(f"{header.sender_name} {header.sender}")
        subject = _plain(header.subject)
        if self.senders and not any(_plain(item) in sender for item in self.senders):
            return False
        if self.subjects and not any(_plain(item) in subject for item in self.subjects):
            return False
        return not any(_plain(item) in f"{sender} {subject}" for item in self.exclude)

    def matches_text(self, header: MailHeader, text: str) -> bool:
        """Apply the words looked for in the body."""
        if not self.keywords:
            return True
        content = _plain(f"{header.subject} {text}")
        return any(_loosely(item).search(content) for item in self.keywords)


def _plain(text: str) -> str:
    return re.sub(r"\s+", " ", fold(text)).strip()


@lru_cache(maxsize=256)
def _loosely(phrase: str) -> re.Pattern[str]:
    """Accept three words in between: a "free trial" may be written "free 30-day trial"."""
    words = [re.escape(word) for word in _plain(phrase).split()]
    return re.compile(r"\W+(?:\w+\W+){0,3}?".join(words))


def known_fields(cls: Any, data: Mapping[str, Any]) -> dict[str, Any]:
    """Leave out what another version stored."""
    return {name: data[name] for name in cls.__dataclass_fields__ if name in data}


@dataclass(slots=True)
class Item:
    """A value or a date found in an email."""

    label: str
    written: str
    value: float | None = None
    unit: str | None = None
    start: str | None = None
    """`2026-12-24` or `2026-12-24T18:00`, see `Moment`."""
    end: str | None = None
    replaces: str = ""
    """The moment this one takes the place of."""


@dataclass(slots=True)
class Reading:
    """What an email says about a watch."""

    relevant: bool = True
    match: bool = False
    over: bool = False
    """What was announced before is settled."""
    items: list[Item] = field(default_factory=list)
    summary: str = ""
    source: str = "ai"
    verified: bool = True
    cancelled: list[str] = field(default_factory=list)
    """The moments this email calls off."""

    def as_dict(self) -> dict[str, Any]:
        """Return a version to store."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Self:
        """Restore a stored reading."""
        items = [Item(**known_fields(Item, item)) for item in data["items"]]
        return cls(**{**known_fields(cls, data), "items": items})


@dataclass(slots=True)
class Tracked:
    """A value followed from one email to the next."""

    label: str
    written: str
    value: float | None
    unit: str | None
    mail_date: str
    subject: str
    previous: str | None = None
    changed_at: str | None = None
    reference: float | None = None
    """The value the next ones are compared with, when small changes are ignored."""


@dataclass(slots=True)
class Alert:
    """Something the person should know."""

    type: AlertType
    message: str
    at: str
    data: dict[str, Any] = field(default_factory=dict)
    mail: int | None = None
    """The number of the email it comes from, until somebody has read it."""
    read: bool = False


@dataclass(slots=True)
class Pending:
    """An email waiting to be read."""

    header: MailHeader
    silent: bool = False
    """Read to learn the current situation, without telling the person."""
    tries: int = 0
    needs_ai: bool = False
    """Already looked at in vain without the AI."""

    def as_dict(self) -> dict[str, Any]:
        """Return a version to store."""
        return {
            "header": self.header.as_dict(),
            "silent": self.silent,
            "tries": self.tries,
            "needs_ai": self.needs_ai,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Self:
        """Restore a stored email."""
        return cls(**{**known_fields(cls, data), "header": MailHeader.from_dict(data["header"])})


@dataclass(slots=True)
class WatchState:
    """What a watch remembers."""

    created: str
    signature: str = ""
    started: bool = False
    last_mail: str | None = None
    last_run: str | None = None
    mails: int = 0
    items: dict[str, Tracked] = field(default_factory=dict)
    history: list[dict[str, Any]] = field(default_factory=list)
    moments: list[Moment] = field(default_factory=list)
    period_key: str | None = None
    period_total: float = 0
    period_count: int = 0
    period_unit: str | None = None
    limit_told: bool = False
    missing_told: str | None = None
    alert: Alert | None = None
    pending: list[Pending] = field(default_factory=list)
    seen: list[str] = field(default_factory=list)
    prints: list[list[str]] = field(default_factory=list)
    """Fingerprints of the last emails, to count a double only once."""
    rules: dict[str, dict[str, Any]] = field(default_factory=dict)
    samples: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    ai_reads: int = 0
    rule_reads: int = 0
    error: str | None = None

    def as_dict(self) -> dict[str, Any]:
        """Return a version to store."""
        data = asdict(self)
        data["pending"] = [item.as_dict() for item in self.pending]
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Self:
        """Restore a stored state."""
        known = known_fields(cls, data)
        known["items"] = {key: Tracked(**item) for key, item in data.get("items", {}).items()}
        known["moments"] = [
            Moment(**known_fields(Moment, item)) for item in data.get("moments", [])
        ]
        known["pending"] = [Pending.from_dict(item) for item in data.get("pending", [])]
        if alert := data.get("alert"):
            known["alert"] = Alert(**{**alert, "type": AlertType(alert["type"])})
        return cls(**known)

    @property
    def last_mail_at(self) -> datetime | None:
        """Return when the last email arrived."""
        return datetime.fromisoformat(self.last_mail) if self.last_mail else None
