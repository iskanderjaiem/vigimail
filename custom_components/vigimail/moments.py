"""The dates, hours and slots found in emails.

They are kept the way emails write them, in local time: `2026-12-24` for a whole day,
`2026-12-24T18:00` when there is an hour.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from difflib import SequenceMatcher
import re
from typing import Any, Self

from homeassistant.util import dt as dt_util

from .amounts import fold, squash

_ANSWER = re.compile(r"\s*(\d{4}-\d{2}-\d{2})(?:[T\s]+(\d{1,2}):(\d{2}))?")
_NOON = re.compile(r"\b(?:noon|midi|mittags?|mediodia|mezzogiorno)\b|(?<!\d)12(?!\d)")
_MIDNIGHT = re.compile(
    r"\b(?:midnight|minuit|mitternacht|medianoche|mezzanotte|middernacht)\b"
    r"|(?<![\d.,:])(?:0?0\s?[:.h]\s?0?0|12(?::00)?\s?a\.?m)"
)
_NOTICE = timedelta(hours=1)
# Where people have their address: two of them are not the same sender
_SHARED = re.compile(
    r"(?:gmail|googlemail|outlook|hotmail|live|msn|yahoo|ymail|icloud|me|mac|aol|gmx|web|mail"
    r"|proton|protonmail|pm|orange|wanadoo|free|sfr|laposte|neuf|bbox|t-online|freenet|libero"
    r"|virgilio|tiscali|alice|tin|telefonica|terra|ziggo|kpnmail|xs4all|telenet|bluewin"
    r"|btinternet|sky|comcast|verizon|att|cox)\.(?:com?\.)?[a-z]{2,4}$"
)


@dataclass(slots=True)
class Moment:
    """Something an email plans: a delivery, a booking, a power cut, the end of a trial."""

    label: str
    start: str
    end: str | None = None
    subject: str = ""
    sender: str = ""
    details: str = ""
    mail: str = ""
    """The email it comes from."""
    mails: list[str] = field(default_factory=list)
    """The ones before it that give the same date."""
    topic: str = ""
    reminded: list[int] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Self:
        """Restore a stored moment."""
        return cls(**{name: data[name] for name in cls.__dataclass_fields__ if name in data})

    @property
    def key(self) -> str:
        """Tell this moment from the others."""
        return f"{self.start} {self.label}"

    @property
    def emails(self) -> set[str]:
        """Return all the emails that give this date."""
        return {self.mail, *self.mails}

    def add_emails(self, mails: Iterable[str]) -> None:
        """Remember other emails that give this date."""
        self.mails = [
            mail for mail in dict.fromkeys([*self.mails, *mails]) if mail and mail != self.mail
        ]

    @property
    def all_day(self) -> bool:
        """Return if the email gives no hour."""
        return "T" not in self.start

    @property
    def day(self) -> date:
        """Return the day it starts."""
        return date.fromisoformat(self.start[:10])

    @property
    def begins(self) -> datetime:
        """Return when it starts. A whole day starts at midnight."""
        return _local(self.start)

    @property
    def ends(self) -> datetime:
        """Return when it is over. An hour later when the email only says when it starts."""
        if self.end is None and not self.all_day:
            return self.begins + _NOTICE
        end = self.end or self.start
        return _local(end) if "T" in end else _local(end) + timedelta(days=1)


def _local(written: str) -> datetime:
    return datetime.fromisoformat(written).replace(tzinfo=dt_util.get_default_time_zone())


def parse_moment(answer: object) -> tuple[date, time | None] | None:
    """Read `2026-12-24` or `2026-12-24 18:00`, None when it is neither."""
    match = _ANSWER.match(str(answer or ""))
    if match is None:
        return None
    try:
        day = date.fromisoformat(match[1])
        return day, time(int(match[2]), int(match[3])) if match[2] else None
    except ValueError:
        return None


def write_moment(day: date, hour: time | None) -> str:
    """Write a date the way it is kept."""
    return f"{day.isoformat()}T{hour:%H:%M}" if hour else day.isoformat()


def holds_hour(text: str, hour: time) -> bool:
    """Return if a text gives an hour: `18:00`, `18h`, `6 pm`, `between 6 and 8 pm`."""
    folded = fold(text)
    if hour == time(0):
        return bool(_MIDNIGHT.search(folded))
    if hour == time(12):
        return bool(_NOON.search(folded))
    hours = "|".join({str(hour.hour), str(hour.hour % 12 or 12)})
    minutes = rf"\s?[:.h]\s?{hour.minute:02d}" if hour.minute else ""
    return bool(re.search(rf"(?<![\d.,:])0?(?:{hours}){minutes}(?!\d)", folded))


def announced(moments: Iterable[Moment], sender: str) -> list[Moment]:
    """Return what a sender planned and is still to come. Nobody else can change it."""
    now = dt_util.now()
    return [moment for moment in moments if moment.sender == sender and moment.ends > now][:20]


def find(moments: Iterable[Moment], moment: Moment, replaces: str = "") -> Moment | None:
    """Return what another email already said about the same thing."""
    about = [
        known
        for known in moments
        if (known.sender == moment.sender and known.key == replaces) or is_same(known, moment)
    ]
    exact = (known for known in about if known.key == replaces or known.start == moment.start)
    return next(exact, next(iter(about), None))


def put(moments: list[Moment], moment: Moment, replaces: str = "") -> bool:
    """Add a moment, or bring the one it is about up to date. Return if that changed it."""
    if (old := find(moments, moment, replaces)) is None:
        moments.append(moment)
        return True
    if old.key != replaces:
        # `Tomorrow!` says less than `from 6 to 8 pm`
        if moment.all_day and not old.all_day:
            moment.start, moment.end = old.start, old.end
        elif moment.end is None and moment.start == old.start:
            moment.end = old.end
    if moment.day == old.day:
        moment.reminded = old.reminded
    if not contradicts(old, moment):
        moment.add_emails(old.emails)
    moments[moments.index(old)] = moment
    return (moment.start, moment.end) != (old.start, old.end)


def contradicts(old: Moment, new: Moment) -> bool:
    """Return if what was said before does not hold anymore. `Tomorrow!` still does."""
    if old.day != new.day:
        return True
    if not old.all_day and old.start != new.start:
        return True
    return bool(old.end and new.end and old.end != new.end)


def _house(sender: str) -> str:
    """Return who writes: `shop.example` for `hello@mail.shop.example`."""
    domain = sender.rpartition("@")[2]
    if _SHARED.match(domain):
        return sender
    parts = domain.split(".")
    short = len(parts) > 2 and len(parts[-2]) <= 3
    return ".".join(parts[-3 if short else -2 :])


def is_same(known: Moment, moment: Moment) -> bool:
    """Return if two emails speak of the same thing."""
    if known.day != moment.day or known.mail == moment.mail:
        return False
    names = squash(known.label), squash(moment.label)
    alike = SequenceMatcher(None, *names).ratio() > 0.6
    same_hour = known.start == moment.start or known.all_day or moment.all_day
    if known.sender == moment.sender:
        return alike or same_hour
    # The same company, from another of its addresses
    same_house = _house(known.sender) == _house(moment.sender)
    same_start = known.start == moment.start and not moment.all_day
    return (alike and (same_house or same_hour)) or (same_house and same_start)
