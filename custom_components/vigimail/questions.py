"""Questions about the emails, typed on the page or asked aloud."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta
from functools import partial
from typing import TYPE_CHECKING

from homeassistant.util import dt as dt_util

from .assistant import Letter, guess_language, is_backed
from .const import Need
from .mailbox import MailHeader
from .mailtext import harmless, holds_code
from .messages import Messages

if TYPE_CHECKING:
    from .coordinator import VigimailCoordinator

_KNOWN = 60
_UNREAD = 10
_OPENED = 6
_LENGTH = 4000
_HISTORY = timedelta(days=365)
_WAITS = {
    Need.ANSWER: "waits for an answer from the person",
    Need.PAY: "not paid yet",
    Need.DO: "still to do",
}


@dataclass(slots=True, frozen=True)
class Source:
    """The email an answer comes from."""

    subject: str
    sender: str
    day: date


@dataclass(slots=True)
class Answer:
    """What the home says."""

    text: str
    found: bool = False
    sources: list[Source] = field(default_factory=list)


async def async_ask(coordinator: VigimailCoordinator, question: str, language: str = "") -> Answer:
    """Answer from the notes when they are enough, or else from the emails themselves."""
    language = guess_language(question) or language or coordinator.language
    messages = coordinator.languages.get(language)
    lines, sources = _known(coordinator, messages)
    assistant = coordinator.assistant
    search = await assistant.async_plan_answer(question, lines, language)
    known = Answer(messages.get("ask_nothing"))
    backed = search.answer and is_backed(search.answer, "\n".join(lines))
    if backed and (search.certain or search.lines):
        used = [sources[number - 1] for number in search.lines if number > 0]
        told = messages.with_right_weekdays(search.answer, dt_util.now().date())
        known = Answer(told, True, list(dict.fromkeys(filter(None, used)))[:3])
        if search.certain:
            return known
    today = dt_util.now().date()
    since = min(search.since or today - _HISTORY, today - timedelta(days=7))
    async with coordinator.async_signed_in():
        headers = await _find(coordinator, search.searches, since)
        letters = [
            Letter(header, text[:_LENGTH])
            for header in headers
            if (text := await coordinator.async_text(header))
            and not holds_code(header.subject, text)
        ]
    if not letters:
        return known
    text, letter = await assistant.async_answer(question, letters, language)
    if not text:
        return known
    if not is_backed(text, "\n".join(f"{one.header.subject}\n{one.text}" for one in letters)):
        text = messages.get("happened_unsure", summary=text)
    text = messages.with_right_weekdays(text, today)
    return Answer(text, True, [_source(letter.header)] if letter else [])


async def _find(
    coordinator: VigimailCoordinator, searches: list[str], since: date
) -> list[MailHeader]:
    """Return the emails that may hold the answer, the best ones first."""
    if not searches:
        return []
    mailbox = coordinator.mailbox
    headers = await coordinator.async_imap(
        partial(mailbox.search_together, limit=_OPENED), searches, since
    )
    if not headers:
        words = {word for search in searches for word in search.split() if len(word) > 3}
        headers = await coordinator.async_imap(mailbox.search_words, sorted(words), since, _OPENED)
    return headers


def _source(header: MailHeader) -> Source:
    return Source(header.subject, header.sender_text, dt_util.as_local(header.date).date())


def _known(
    coordinator: VigimailCoordinator, messages: Messages
) -> tuple[list[str], list[Source | None]]:
    """List what the home remembers, the most useful first."""
    today = dt_util.now().date()
    inbox = coordinator.inbox
    notes = {note.mail: note for note in inbox.notes}
    lines: list[str] = []
    sources: list[Source | None] = []

    def add(parts: Iterable[str | None], source: Source | None) -> None:
        lines.append(" | ".join(filter(None, parts)))
        sources.append(source)

    for header in inbox.unread[:_UNREAD]:
        subject = harmless(header.subject, 120)
        add(("just came, not opened yet", header.sender_text, subject), _source(header))
    for moment in inbox.agenda():
        if moment.day < today - timedelta(days=1):
            continue
        note = notes.get(moment.mail)
        source = Source(note.subject, note.sender_name, note.date.date()) if note else None
        when = moment.start.replace("T", " ") + (f" to {moment.end}" if moment.end else "")
        add((f"planned {when}", moment.label, moment.sender, moment.details), source)
    for watch in coordinator.watches.values():
        for tracked in watch.state.items.values():
            value = (
                tracked.written
                if tracked.value is None
                else messages.amount(tracked.value, tracked.unit)
            )
            add(
                (f"email of {tracked.mail_date[:10]}", watch.config.name, tracked.label, value),
                None,
            )
    for note in reversed(inbox.notes):
        amount = messages.amount(note.amount, note.unit) if note.amount is not None else None
        add(
            (
                f"email of {note.at[:10]}",
                note.sender_name,
                note.summary,
                amount,
                _WAITS.get(note.need) if note.waits else None,
            ),
            Source(note.subject, note.sender_name or note.sender, note.date.date()),
        )
    return lines[:_KNOWN], sources[:_KNOWN]
