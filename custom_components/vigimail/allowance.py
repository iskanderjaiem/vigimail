"""Spread the questions over the day, so that reading never stops for hours.

A free AI answers so many questions a day, then nothing until the next one. Reading every
email as it comes could use them all by the afternoon. So the emails that nobody waits for
are read with credits, which come back all day long. On a quiet day, an email is read as it
comes. On a busy one the credits run low: more emails are read together, a little later.
What somebody asks never waits.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import datetime, timedelta
from math import exp
from typing import TYPE_CHECKING, Any, NamedTuple

from homeassistant.util import dt as dt_util

if TYPE_CHECKING:
    from .assistant import AISpentError

_DAY = timedelta(days=1)
_ROOM = 4
"""A quarter of a day can be asked in a row, when many emails come at once."""
_KEPT = 0.15
"""For what somebody asks."""
_LONG_BREAK = timedelta(minutes=5)
"""Less than that is a limit by the minute, and no news."""
_PRUDENCE = 0.8
"""Something else may ask the same AI."""
_CEILING = 0.9
_HOPE = 1.2
"""Try a little more after each day without a refusal."""
_TRUST = timedelta(days=14)
"""Plans change: what an AI said is no ceiling for ever."""
_LEAST = 10
_MOST = 5000


class Plan(NamedTuple):
    """What the person allows, and who answers."""

    daily: int
    asked: int
    """How many questions were asked today."""
    ais: list[str]


class Told(NamedTuple):
    """What an AI said of its own plan."""

    limit: int = 0
    """How many questions a day it answers."""
    free: bool = False
    model: str = ""


class Allowance:
    """What may still be asked, and which AI needs a rest."""

    def __init__(self, plan: Callable[[], Plan], saved: Mapping[str, Any]) -> None:
        """Restore what was known."""
        self._plan = plan
        self._credit: float | None = saved.get("credit")
        self._used: float = saved.get("used", 0.0)
        self._share: float = saved.get("share", 0.0)
        self._team: list[str] = saved.get("team", [])
        self._told = {ai: Told(*told) for ai, told in saved.get("told", {}).items()}
        self._back = {ai: datetime.fromisoformat(at) for ai, at in saved.get("back", {}).items()}
        self._at = datetime.fromisoformat(saved["at"]) if "at" in saved else dt_util.utcnow()
        refused = saved.get("refused")
        self._refused = datetime.fromisoformat(refused) if refused else None

    def as_dict(self) -> dict[str, Any]:
        """Return a version to store."""
        return {
            "credit": self._credit,
            "used": round(self._used, 3),
            "share": round(self._share, 3),
            "team": self._team,
            "told": {ai: list(told) for ai, told in self._told.items()},
            "back": {ai: back.isoformat() for ai, back in self._back.items()},
            "at": self._at.isoformat(),
            "refused": self._refused.isoformat() if self._refused else None,
        }

    # -------------------------------------------------------------------------- the pace

    @property
    def daily(self) -> float:
        """Return how many questions a day Vigimail counts on."""
        self._catch_up()
        return self._daily

    @property
    def _daily(self) -> float:
        plan = self._plan()
        # What was learned with other AIs, or with another model, does not hold
        learned = self._share if self._team == plan.ais else 0
        return min(plan.daily, learned or plan.daily)

    @property
    def _is_short(self) -> bool:
        """Return if the AI answers less than the person allows."""
        return self._daily < self._plan().daily

    @property
    def used(self) -> float:
        """Return how many questions the last day took, more or less."""
        self._catch_up()
        return self._used

    @property
    def wait(self) -> timedelta:
        """Return how long the next emails stay together. Nothing when it is time."""
        self._catch_up()
        missing = 1 - (self._credit or 0)
        return _DAY * (missing / self._speed) if missing > 0.001 else timedelta(0)

    def count(self, questions: int) -> None:
        """Count a question, or take one back that got no answer."""
        self._catch_up()
        self._used = max(0.0, self._used + questions)
        if self._is_short:
            # The AI counts them all, those of the person too
            self._credit = max(0.0, (self._credit or 0) - questions)

    def spend(self) -> None:
        """Pay for some emails that nobody waited for."""
        self._catch_up()
        if not self._is_short:
            self._credit = max(0.0, (self._credit or 0) - 1)

    @property
    def _room(self) -> float:
        return max(2.0, self._daily / _ROOM)

    @property
    def _speed(self) -> float:
        """Return how many credits come back in a day."""
        plan, now = self._plan(), dt_util.now()
        kept = _KEPT * plan.daily
        # The AI does not count from midnight to midnight: the room is a part of its day
        speed = self._daily - self._room if self._is_short else plan.daily - kept
        # What the person allows has to last until midnight, whoever asked the rest
        midnight = dt_util.start_of_local_day(now + _DAY)
        left = (plan.daily - plan.asked) / max((midnight - now) / _DAY, 0.001) - kept
        return max(1.0, min(speed, left))

    def _catch_up(self) -> None:
        now = dt_util.utcnow()
        days = max(0.0, (now - self._at) / _DAY)
        self._at = now
        self._used *= exp(-days)
        self._share = min(_MOST, self._share * _HOPE ** min(days, 99))
        if self._refused and now - self._refused < _TRUST and (limit := self._limit):
            self._share = min(self._share, _CEILING * limit)
        credit = self._room if self._credit is None else self._credit + days * self._speed
        self._credit = min(self._room, credit)

    # ---------------------------------------------------------------------- the refusals

    @property
    def _limit(self) -> int:
        return sum(self.told(ai).limit for ai in self._team)

    def refuse(self, ai: str, err: AISpentError) -> None:
        """Let an AI rest. When none is left for hours, plan fewer questions a day."""
        news = self.back(ai) is None
        self._back[ai] = err.back
        if err.wait <= _LONG_BREAK:
            return
        self._told[ai] = err.told
        team = self._plan().ais
        if news and all(self.back(one) for one in team):
            self._catch_up()
            self._team = team
            self._share = max(self._limit / _ROOM or _LEAST, _PRUDENCE * self._used)
            self._refused = dt_util.utcnow()

    def works(self, ai: str) -> None:
        """Forget that an AI needed a rest: it has just answered."""
        self._back.pop(ai, None)

    def back(self, ai: str) -> datetime | None:
        """Return when an AI goes on, nothing when it answers."""
        back = self._back.get(ai)
        return back if back and back > dt_util.utcnow() else None

    def told(self, ai: str) -> Told:
        """Return what an AI said of its own plan, the last time it had enough."""
        return self._told.get(ai, Told())

    @property
    def refused(self) -> datetime | None:
        """Return when these AIs last had enough, all of them, for hours."""
        return self._refused if self._team == self._plan().ais else None
