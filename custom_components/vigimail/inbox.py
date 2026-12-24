"""The whole inbox, turned into a few notes.

When the person agrees, each new email that is not an advertisement is read once, several
at a time. What stays is a note: a sentence, what the email expects from the person, an
amount, and its dates in a calendar. The emails themselves are not kept.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
import re
from typing import TYPE_CHECKING, Any, Self

from homeassistant.const import CONF_LANGUAGE
from homeassistant.util import dt as dt_util

from .amounts import fold, named_days, names_day_after
from .assistant import AIUnclearError, Gist, Letter
from .const import CONF_READ_ALL, LOGGER, Need, Topic
from .mailbox import MailboxError, MailHeader
from .mailtext import harmless, holds_code
from .models import Pending, known_fields
from .moments import Moment, announced, find, is_same, put

if TYPE_CHECKING:
    from .coordinator import VigimailCoordinator

_KEEP_DAYS = 45
_LATE = timedelta(days=7)
_KEEP_NOTES = 400
_FIRST_DAYS = 7
"""Emails read on the first day, so that the page is not empty."""
_EARLIER_DAYS = 60
"""A flight or an appointment may have been booked long ago."""
_FIRST_MAX = 32
_EARLIER_MAX = 100
_FIRST_HEADERS = 1000
_BATCH = 8
_LENGTH = 2500
_WELCOME = timedelta(minutes=10)
_GATHER = timedelta(minutes=10)
"""One question for several emails, rather than one for each."""
_SEEN = 1500
_MAX_TRIES = 3
# Many shops and clinics put a link to unsubscribe under a delivery or an appointment too
_WORTH = re.compile(
    r"order|deliver|parcel|package|shipp|invoice|\bbill|appointment|booking|reserv|ticket"
    r"|payment|reminder|confirm|commande|livr|colis|factur|rendez|\brdv|billet|paiement|rappel"
    r"|bestell|liefer|paket|rechnung|termin|buchung|zahlung|erinnerung|pedido|entrega|envio"
    r"|cita|pago|recordatorio|ordine|consegna|pacco|bollett|appuntament|prenotazion|pagament"
    r"|promemoria|bezorg|pakket|rekening|afspraak|boeking|betaling|herinnering"
)
# Too common in advertisements to be a reason to read one
_WORTH_TOO = re.compile(
    r"refund|rembours|erstatt|gutschrift|reembolso|rimborso|terugbetal|expedi|versand|verzonden"
    r"|spedi|flight|\bvols?\b|\bflug|vuelo|\bvolo\b|vlucht|travel|\btrip|voyage|reise|viaje|viaggio"
    r"|\breis\b|renew|renouvel|verlanger|renova|rinnov|verleng|expir|visit|besuch|bezoek"
)
# These ones are booked long before
_BOOKED = re.compile(
    r"booking|reserv|ticket|flight|itinerar|appointment|check-?in|\bvols?\b|billet|rendez|\brdv"
    r"|embarquement|buchung|\bflug|termin|\bcita|vuelo|billete|prenotazion|\bvolo\b|bigliett"
    r"|appuntament|boeking|vlucht|afspraak|hotel"
)


@dataclass(slots=True)
class Note:
    """What is remembered of an email."""

    mail: str
    at: str
    sender: str
    sender_name: str
    subject: str
    summary: str
    need: Need = Need.NONE
    topic: Topic = Topic.OTHER
    amount: float | None = None
    unit: str | None = None
    done: bool = False
    until: str = ""
    """The last day it is about."""

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Self:
        """Restore a stored note."""
        known = known_fields(cls, data)
        return cls(**{**known, "need": Need(data["need"]), "topic": Topic(data["topic"])})

    @property
    def date(self) -> datetime:
        """Return when the email came."""
        return dt_util.as_local(datetime.fromisoformat(self.at))

    @property
    def waits(self) -> bool:
        """Return if the person still has something to do."""
        if self.done or self.need not in (Need.ANSWER, Need.PAY, Need.DO):
            return False
        if not self.until:
            return True
        # No check-in after the flight. But a bill that is late still has to be paid
        late = dt_util.now().date() - date.fromisoformat(self.until)
        return late <= (_LATE if self.need is Need.PAY else timedelta(0))

    @property
    def is_news(self) -> bool:
        """Return if it is good to know. What an email announced is not, once it is over."""
        if self.need is not Need.KNOW:
            return False
        today, sent = dt_util.now().date().isoformat(), self.date.date().isoformat()
        return not sent < self.until < today


class Inbox:
    """Read every email that matters, and keep the notes."""

    def __init__(self, coordinator: VigimailCoordinator, saved: Mapping[str, Any]) -> None:
        """Restore what was known before the restart."""
        self._coordinator = coordinator
        self.started: bool = saved.get("started", False)
        self._language: str = saved.get("language", "")
        self._asked_at: str = saved.get("asked_at", "")
        self.notes = [Note.from_dict(note) for note in saved.get("notes", [])]
        self.moments = [Moment.from_dict(moment) for moment in saved.get("moments", [])]
        self._new = [MailHeader.from_dict(header) for header in saved.get("new", [])]
        self._waiting = [Pending.from_dict(pending) for pending in saved.get("waiting", [])]
        self._seen: list[str] = saved.get("seen", [])
        self._done: list[str] = saved.get("done") or [note.mail for note in self.notes if note.done]

    def as_dict(self) -> dict[str, Any]:
        """Return a version to store."""
        return {
            "started": self.started,
            "language": self._language,
            "asked_at": self._asked_at,
            "notes": [asdict(note) for note in self.notes],
            "moments": [asdict(moment) for moment in self.moments],
            "new": [header.as_dict() for header in self._new],
            "waiting": [pending.as_dict() for pending in self._waiting],
            "seen": self._seen,
            "done": self._done,
        }

    @property
    def is_on(self) -> bool:
        """Return if the person agreed."""
        return bool(self._coordinator.config_entry.options.get(CONF_READ_ALL))

    @property
    def is_ready(self) -> bool:
        """Return if the first emails are known, in the language of the person."""
        return self.started and self._language == self._coordinator.language

    @property
    def waiting(self) -> int:
        """Return how many emails are still to be read."""
        return len(self._new) + len(self._waiting)

    @property
    def unread(self) -> list[MailHeader]:
        """Return the emails that just came, the newest first."""
        waiting = [pending.header for pending in self._waiting if not pending.silent]
        return [*waiting, *self._new][::-1]

    # ----------------------------------------------------------------------- reading

    def route(self, header: MailHeader) -> None:
        """Keep a new email for the next reading."""
        if self.is_on and self.started and header.key not in self._seen:
            self._seen = [*self._seen, header.key][-_SEEN:]
            if not holds_code(header.subject):
                self._new.append(header)

    async def async_work(self, *, at_once: bool = False) -> None:
        """Read what waits. Raises when the AI cannot answer."""
        if not self.is_on:
            return
        if self.started and not self.is_ready:
            # The notes are for somebody who reads another language
            self.started, self.notes, self.moments, self._new = False, [], [], []
            self._coordinator.morning.forget()
        if not self.started:
            if not at_once and self._waits_for_the_page():
                return
            await self._first_look()
            at_once = True
        if self._new:
            aside = await self._ads(self._new)
            self._waiting += [Pending(header) for header in self._new if header.uid not in aside]
            self._new = []
        # The page is empty until the first emails are read
        hurry = at_once or not self._coordinator.morning.written
        while self._waiting and (at_once or self._is_ripe()):
            await self._read_some(at_once=at_once, hurry=hurry)
        self._prune()

    def _is_ripe(self) -> bool:
        """Return if it is time to read, or if other emails may come along."""
        oldest = min(pending.header.date for pending in self._waiting)
        if len(self._waiting) < _BATCH // 2 and dt_util.utcnow() - oldest <= _GATHER:
            return False
        # Once the limit of the day is reached, trying is how the person gets told
        return self._coordinator.is_spent or not self._coordinator.allowance.wait

    @property
    def next_reading(self) -> datetime | None:
        """Return when the emails that wait are read, on a day with many of them."""
        coordinator = self._coordinator
        if not self.waiting or coordinator.is_spent or coordinator.ai_back:
            return None
        wait = coordinator.allowance.wait
        return dt_util.utcnow() + wait if wait > _GATHER else None

    async def _ads(self, headers: list[MailHeader]) -> set[int]:
        """Return the advertisements and the newsletters."""
        aside = await self._coordinator.async_imap(self._coordinator.mailbox.ads, headers)
        if aside is not None:
            return aside
        return {
            header.uid
            for header in headers
            if header.bulk and not _WORTH.search(fold(header.subject))
        }

    def _waits_for_the_page(self) -> bool:
        """Return if the person is about to open the page, which tells their language."""
        if self._coordinator.config_entry.options.get(CONF_LANGUAGE):
            return False
        now = dt_util.utcnow()
        self._asked_at = self._asked_at or now.isoformat()
        return now - datetime.fromisoformat(self._asked_at) < _WELCOME

    async def _first_look(self) -> None:
        """Read the last days, and the older emails that still have something to come."""
        coordinator = self._coordinator
        now = dt_util.utcnow()
        since = (now - timedelta(days=_EARLIER_DAYS)).date()
        headers = await coordinator.async_imap(coordinator.mailbox.recent, since, _FIRST_HEADERS)
        aside = await self._ads(headers)
        useful = [
            header
            for header in headers
            if header.uid not in aside and header.sender != coordinator.address
        ]
        limit = now - timedelta(days=_FIRST_DAYS)
        recent = [header for header in useful if header.date > limit][:_FIRST_MAX]
        # The others may still have something to come, even those of this week when there are many
        earlier = [
            header
            for header in useful
            if header not in recent
            and (_WORTH.search(subject := fold(header.subject)) or _WORTH_TOO.search(subject))
        ]
        earlier.sort(key=lambda header: not _BOOKED.search(fold(header.subject)))
        earlier = sorted(earlier[:_EARLIER_MAX], key=lambda header: header.date)
        self._waiting = [Pending(header, silent=True) for header in earlier]
        self._waiting += [Pending(header) for header in reversed(recent)]
        self._seen = [header.key for header in reversed(headers)][-_SEEN:]
        self.started = True
        self._language = coordinator.language
        coordinator.save()

    async def _read_some(self, *, at_once: bool, hurry: bool) -> None:
        """Read a few emails with one question. Ask again right away when somebody waits."""
        coordinator = self._coordinator
        # No need to open emails that nobody can read
        coordinator.check_ai(at_once=at_once)
        taken: list[Pending] = []
        letters: list[Letter] = []
        for pending in self._waiting:
            taken.append(pending)
            if letter := await self._open(pending):
                letters.append(letter)
            if len(letters) == _BATCH:
                break
        gists: list[Gist | None] = []
        if letters:
            try:
                async with coordinator.async_ai(at_once=at_once):
                    gists = await coordinator.assistant.async_sort(
                        letters, coordinator.language, hurry=hurry
                    )
            except AIUnclearError as err:
                LOGGER.debug("The emails could not be sorted: %s", err)
                for pending in taken:
                    pending.tries += 1
                if taken[0].tries < 2:
                    return
                # Better a subject than nothing
                gists = [None] * len(letters)
            if not at_once:
                coordinator.allowance.spend()
        for letter, gist in zip(letters, gists, strict=True):
            self._keep(letter, gist or Gist(harmless(letter.header.subject, 120), Need.KNOW))
        self._waiting = [pending for pending in self._waiting if pending not in taken]
        coordinator.save()
        coordinator.async_update_listeners()

    async def _open(self, pending: Pending) -> Letter | None:
        """Return an email, unless it has nothing to say anymore."""
        header = pending.header
        try:
            text = await self._coordinator.async_text(header)
        except MailboxError as err:
            LOGGER.debug("An email could not be opened: %s", err)
            pending.tries += 1
            if pending.tries < _MAX_TRIES:
                raise
            text = None
        if text is None or holds_code(header.subject, text):
            return None
        if pending.silent:
            today, sent = dt_util.now().date(), dt_util.as_local(header.date).date()
            if not names_day_after(f"{header.subject}\n{text}", sent, today):
                return None
        return Letter(header, text[:_LENGTH], announced(self.moments, header.sender))

    def _keep(self, letter: Letter, gist: Gist) -> None:
        """Write down what an email says."""
        header, amount, summary = letter.header, gist.amount, self._dated(gist, letter)
        outdated: set[str] = set()
        mine = [moment for moment in self.moments if moment.sender == header.sender]
        before = [moment for moment in mine if moment.emails.intersection(gist.outdated)]
        moment = self._planned(letter, gist, summary)
        if moment:
            moved = gist.planned.replaces if gist.planned else ""
            moved = moved or next((known.key for known in before), "")
            if old := find(self.moments, moment, moved):
                outdated |= old.emails
            put(self.moments, moment, moved)
            outdated -= moment.emails
        for known in mine:
            if known in self.moments and (known in before or known.key in gist.cancelled):
                self.moments.remove(known)
                outdated |= known.emails
        self.moments.sort(key=lambda one: one.start)
        # What these ones say does not hold anymore
        self.notes = [note for note in self.notes if note.mail not in outdated]
        self.notes.append(
            Note(
                header.key,
                header.date.isoformat(),
                header.sender,
                harmless(header.sender_name, 80),
                harmless(header.subject, 160),
                summary,
                gist.need,
                gist.topic,
                amount.value if amount else None,
                amount.unit if amount else None,
                header.key in self._done,
                self._last_day(letter, gist, summary),
            )
        )

    @staticmethod
    def _last_day(letter: Letter, gist: Gist, summary: str) -> str:
        """Return the last day that an email is about."""
        if (planned := gist.planned) and planned.start:
            return (planned.end or planned.start)[:10]
        sent = dt_util.as_local(letter.header.date).date()
        days = named_days(summary, sent)
        return max(days).isoformat() if days else ""

    def _planned(self, letter: Letter, gist: Gist, summary: str) -> Moment | None:
        """Return what an email plans, when it is still to come."""
        header, planned = letter.header, gist.planned
        if planned is None or planned.start is None:
            return None
        moment = Moment(
            planned.label,
            planned.start,
            planned.end,
            subject=harmless(header.subject),
            sender=header.sender,
            details=summary,
            mail=header.key,
            topic=gist.topic.value,
        )
        return moment if moment.ends > dt_util.now() else None

    def _dated(self, gist: Gist, letter: Letter) -> str:
        """Write the date instead of `tomorrow`: the sentence will be read another day."""
        messages, summary = self._coordinator.messages, gist.summary
        day = dt_util.as_local(letter.header.date).date()
        for later, words in enumerate(messages.all("day_words")):
            written = messages.get("day_words_date", date=messages.day(day + timedelta(days=later)))
            summary = re.sub(rf"\b(?:{words})\b", written, summary, flags=re.IGNORECASE)
        summary = messages.with_right_weekdays(summary, day)
        return summary[:1].upper() + summary[1:]

    def _prune(self) -> None:
        oldest = dt_util.now() - timedelta(days=_KEEP_DAYS)
        self.notes = sorted(
            (note for note in self.notes if note.date > oldest), key=lambda note: note.at
        )[-_KEEP_NOTES:]
        self.moments = [moment for moment in self.moments if moment.ends > oldest]

    # ------------------------------------------------------------------------ answers

    def agenda(self) -> list[Moment]:
        """Return what is planned according to the emails, the watches included."""
        planned = [
            moment for watch in self._coordinator.watches.values() for moment in watch.state.moments
        ]
        for moment in self.moments:
            twins = [
                known
                for known in planned
                if is_same(known, moment) or (known.mail == moment.mail and known.day == moment.day)
            ]
            for known in twins:
                known.topic = known.topic or moment.topic
                known.add_emails(moment.emails)
            if not twins:
                planned.append(moment)
        return sorted(planned, key=lambda moment: moment.start)

    def finish(self, mail: str) -> None:
        """Tick off an email that waited for the person."""
        self._done = [*self._done, mail][-_KEEP_NOTES:]
        for note in self.notes:
            if note.mail == mail:
                note.done = True
        self._coordinator.save()
        self._coordinator.async_update_listeners()
