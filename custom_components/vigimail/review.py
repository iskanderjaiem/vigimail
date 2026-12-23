"""What the setup dialog shows before a watch starts."""

from __future__ import annotations

from homeassistant.util import dt as dt_util

from .assistant import ai_name
from .const import Expect, Frequency, Kind
from .coordinator import VigimailCoordinator, show
from .discovery import Preview
from .mailtext import harmless
from .messages import Messages
from .models import Item, WatchConfig

_SHOWN = 4


def describe(
    coordinator: VigimailCoordinator, watch: WatchConfig, preview: Preview
) -> dict[str, str]:
    """Say what a watch will do, and show what it finds today."""
    messages = coordinator.languages.get(watch.language)
    return {
        "name": watch.name,
        "plan": plan(messages, watch, preview, coordinator.hass.config.currency),
        "emails": "\n\n".join(filter(None, (_emails(messages, preview), _words(messages, watch)))),
        "reading": _reading(coordinator, messages, watch, preview) if watch.needs_ai else "",
    }


def plan(messages: Messages, watch: WatchConfig, preview: Preview, currency: str) -> str:
    """Say what the watch is going to do."""
    lines: list[str] = []
    if watch.kind is Kind.CHANGE:
        key = {
            (False, False): "plan_change",
            (False, True): "plan_change_min",
            (True, False): "plan_increase",
            (True, True): "plan_increase_min",
        }[watch.only_increase, bool(watch.min_change)]
        lines.append(messages.get(key, percent=f"{watch.min_change:g}"))
    elif watch.kind is not Kind.ABSENCE:
        lines.append(messages.get(f"plan_{watch.kind}"))
    if watch.kind is Kind.DATES and watch.remind_days:
        moments = {0: "remind_same_day", 1: "remind_day_before"}
        days = [
            messages.get(moments.get(day, "remind_days_before"), days=day)
            for day in sorted(watch.remind_days, reverse=True)
        ]
        lines.append(messages.get("plan_remind", days=messages.join(days)))
    if watch.kind is Kind.TOTAL and watch.limit:
        items = preview.reading.items if preview.reading else []
        unit = items[0].unit if items else currency
        lines.append(messages.get("plan_limit", limit=messages.amount(watch.limit, unit)))
    if watch.read_pdf and watch.needs_ai:
        lines.append(messages.get("plan_pdf"))
    if watch.expect is Expect.MONTH_DAY:
        day = messages.day_number(watch.expect_day)
        lines.append(messages.get("plan_expect_day", day=day, days=watch.expect_grace))
    elif watch.expect is Expect.SILENCE:
        lines.append(messages.get("plan_expect_silence", days=watch.expect_days))
    if watch.frequency is not Frequency.ASAP and watch.needs_ai:
        lines.append(messages.get(f"plan_{watch.frequency}"))
    return " ".join(lines)


def _emails(messages: Messages, preview: Preview) -> str:
    """List the last emails."""
    today = dt_util.now().date()
    lines = []
    for header in preview.headers[:_SHOWN]:
        day = dt_util.as_local(header.date).date()
        shown = messages.day(day, year=day.year != today.year)
        lines.append(f"- {shown} · {harmless(header.sender_text)} · {harmless(header.subject)}")
    if more := len(preview.headers) - len(lines):
        lines.append("- " + messages.get("setup_more", count=more))
    return "\n".join(lines)


def _words(messages: Messages, watch: WatchConfig) -> str:
    """Say what is looked for from now on."""
    if not watch.keywords:
        return ""
    return messages.get("setup_words", words=harmless(", ".join(watch.keywords)))


def reading_lines(
    messages: Messages, watch: WatchConfig, preview: Preview, *, bold: bool = False
) -> list[str]:
    """Say what was read in the last email."""
    reading = preview.reading
    if preview.problem:
        return [messages.get(f"setup_{preview.problem}")]
    if reading is None:
        return []
    if not reading.relevant:
        return [messages.get("setup_irrelevant")]
    lines = [_item(messages, item, bold=bold) for item in reading.items]
    if reading.summary:
        lines.append(harmless(reading.summary))
    if watch.kind is Kind.EVENT:
        lines.append(messages.get("setup_match" if reading.match else "setup_no_match"))
    elif not reading.items and watch.kind is not Kind.DATES:
        lines.append(messages.get("setup_no_value"))
    return lines or [messages.get("setup_nothing")]


def _reading(
    coordinator: VigimailCoordinator, messages: Messages, watch: WatchConfig, preview: Preview
) -> str:
    """Show what was read in the last email, and by whom."""
    lines = reading_lines(messages, watch, preview, bold=True)
    if not lines:
        return ""
    reading = preview.reading
    found = len(reading.items) if reading and reading.relevant and not preview.problem else 0
    listed = [f"- {line}" for line in lines[:found]]
    said = lines[found:]
    if found and said and reading and reading.summary:
        listed.append(f"*{said.pop(0)}*")
    text = "\n".join([*listed, *(["", *said] if listed and said else said)])
    reader = messages.get(
        "labelled",
        label=messages.get("setup_reader"),
        text=ai_name(coordinator.hass, coordinator.ai_entity),
    )
    return f"**{messages.get('setup_last')}**\n{text}\n\n{reader}"


def _item(messages: Messages, item: Item, *, bold: bool) -> str:
    if item.start:
        value = messages.span(item.start, item.end, dt_util.now().date())
    else:
        value = show(messages, item)
    value = f"**{harmless(value)}**" if bold else harmless(value)
    return messages.get("labelled", label=harmless(item.label), text=value) if item.label else value
