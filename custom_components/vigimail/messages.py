"""The sentences Vigimail writes to people, in their language."""

from __future__ import annotations

from datetime import date, time, timedelta
import json
from pathlib import Path
import re
from typing import Any

from homeassistant.core import HomeAssistant

from .amounts import format_amount, named_days

_FOLDER = Path(__file__).parent / "messages"
FALLBACK = "en"
# Where most people write 6:00 PM
_TWELVE_HOURS = {"US", "CA", "AU", "NZ", "PH", "IN"}
# {days:day|days} takes the first word when `days` is 1
_PLURAL = re.compile(r"\{(\w+):([^|}]*)\|([^}]*)\}")


class Messages:
    """Sentences in one language."""

    def __init__(self, language: str, texts: dict[str, Any]) -> None:
        """Keep the sentences."""
        self.language = language
        self.twelve_hours = False
        self._texts = texts

    def get(self, key: str, **values: Any) -> str:
        """Return a sentence with its values."""
        text = _PLURAL.sub(
            lambda match: match[2] if values.get(match[1]) == 1 else match[3],
            str(self._texts[key]),
        )
        for name, value in values.items():
            # Not str.format: a value written by a third party may hold braces
            text = text.replace(f"{{{name}}}", str(value))
        return text

    def all(self, key: str) -> list[str]:
        """Return several ways to say the same thing."""
        return list(self._texts[key])

    @property
    def page(self) -> dict[str, Any]:
        """Return what the page says."""
        return {
            key.removeprefix("page_"): text
            for key, text in self._texts.items()
            if key.startswith("page_") or key == "months"
        }

    def amount(self, value: float, unit: str | None) -> str:
        """Write an amount."""
        return format_amount(value, unit, self.language)

    def day(self, value: date, *, year: bool = False) -> str:
        """Write a date, `21 December`."""
        month = self._texts["months"][value.month - 1]
        key = "date_with_year" if year else "date"
        return self.get(key, day=self.day_number(value.day), month=month, year=value.year)

    def hour(self, moment: str | None) -> str:
        """Write the hour of `2026-12-24T18:00`, nothing for a whole day."""
        _, _, written = (moment or "").partition("T")
        if written and self.twelve_hours:
            hour = time.fromisoformat(written)
            return f"{hour.hour % 12 or 12}:{hour:%M %p}"
        return written

    def hours(self, start: str, end: str | None) -> str:
        """Write `18:00–20:00`, or the hour it starts when it lasts longer than a day."""
        same_day = end is not None and end[:10] == start[:10]
        return "–".join(filter(None, (self.hour(start), self.hour(end) if same_day else "")))

    def span(self, start: str, end: str | None, today: date) -> str:
        """Write `24 December, 18:00–20:00` or `14 July – 18 July`."""
        parts = [(start, self.hours(start, end))]
        if end and end[:10] != start[:10]:
            parts.append((end, self.hour(end)))
        written = []
        for moment, hours in parts:
            day = date.fromisoformat(moment[:10])
            written.append(
                ", ".join(filter(None, (self.day(day, year=day.year != today.year), hours)))
            )
        return " – ".join(written)

    def with_right_weekdays(self, text: str, today: date) -> str:
        """Correct `Friday 28 December` when it is a Monday: an AI often guesses."""
        names = self.all("weekdays")

        def right(match: re.Match[str]) -> str:
            if len(days := named_days(match[3], today)) != 1:
                return match[0]
            [named] = days
            near = [
                day
                for year in (today.year - 1, today.year, today.year + 1)
                if (day := _in_year(named, year))
                and timedelta(days=-300) <= day - today <= timedelta(days=330)
            ]
            said = [name.casefold() for name in names].index(match[1].casefold())
            if not near or any(day.weekday() == said for day in near):
                return match[0]
            name = names[min(near, key=lambda day: abs(day - today)).weekday()]
            if match[1][0].isupper():
                name = name[0].upper() + name[1:]
            return f"{name}{match[2]}{match[3]}"

        pattern = (
            rf"\b({'|'.join(names)})\b(,? (?:le |den |el |il )?)"
            r"(\d{1,2}\S* (?:de )?[^\W\d]+|[^\W\d]+ \d{1,2})"
        )
        return re.sub(pattern, right, text, flags=re.IGNORECASE)

    def day_number(self, day: int) -> str:
        """Write the day of a month. Some languages have a word for the first."""
        return str(self._texts["first"]) if day == 1 else str(day)

    def join(self, parts: list[str]) -> str:
        """Write a list: `one, two and three`."""
        *others, last = parts
        return f"{', '.join(others)} {self._texts['and']} {last}" if others else last

    def period(self, key: str) -> str:
        """Write `2026-12` or `2026`."""
        year, _, month = key.partition("-")
        return f"{self._texts['months'][int(month) - 1]} {year}" if month else year


def _in_year(day: date, year: int) -> date | None:
    try:
        return day.replace(year=year)
    except ValueError:
        return None


def load_all() -> dict[str, Messages]:
    """Return every language, completed with English sentences."""
    english = json.loads((_FOLDER / f"{FALLBACK}.json").read_text("utf-8"))
    return {
        path.stem: Messages(path.stem, english | json.loads(path.read_text("utf-8")))
        for path in sorted(_FOLDER.glob("*.json"))
    }


class Languages:
    """Every language Vigimail writes."""

    def __init__(self, hass: HomeAssistant, known: dict[str, Messages]) -> None:
        """Keep the languages."""
        self._hass = hass
        self._known = known

    @classmethod
    async def async_load(cls, hass: HomeAssistant) -> Languages:
        """Load the languages."""
        known = await hass.async_add_executor_job(load_all)
        known[FALLBACK].twelve_hours = hass.config.country in _TWELVE_HOURS
        return cls(hass, known)

    @property
    def everything(self) -> list[Messages]:
        """Return the sentences in every language."""
        return list(self._known.values())

    @property
    def codes(self) -> list[str]:
        """Return the languages to choose from."""
        return list(self._known)

    def find(self, language: str) -> Messages | None:
        """Return the sentences in a language, None when nobody translated them."""
        code = language.lower()
        return self._known.get(code) or self._known.get(code.partition("-")[0])

    def get(self, language: str = "") -> Messages:
        """Return the sentences in a language, or else in the one of Home Assistant."""
        home = self._hass.config.language
        return self.find(language) or self.find(home) or self._known[FALLBACK]
