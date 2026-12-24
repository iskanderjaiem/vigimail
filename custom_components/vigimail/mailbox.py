"""Read-only access to a mailbox over IMAP.

Vigimail never changes a mailbox: the folder is opened with EXAMINE and messages are
fetched with BODY.PEEK, so nothing is marked as read, moved or deleted.

Everything here blocks and runs in the executor.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from email import message_from_bytes, policy
from email.message import EmailMessage
from email.utils import parseaddr, parsedate_to_datetime
import hashlib
import imaplib
import logging
import re
import socket
import ssl
import threading
from typing import Any, override

from homeassistant.util.ssl import get_default_context, get_default_no_verify_context

from .amounts import fold
from .mailtext import header_text

_LOGGER = logging.getLogger(__name__)

TIMEOUT = 45
# A connection that died without a word is noticed after this long
_LISTEN = 9 * 60
_PAUSES = (30, 120, 600, 1800)
_CHUNK = 200
_MAX_NEW = 5000
_MAX_MESSAGE = 25 * 1024 * 1024
_PARTIAL = 1024 * 1024
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

_UID = re.compile(rb"\bUID (\d+)")
_INTERNALDATE = re.compile(rb'INTERNALDATE "([^"]+)"')
_SIZE = re.compile(rb"RFC822\.SIZE (\d+)")
# What Gmail puts aside by itself
_NO_ADS = "-category:promotions -category:social -category:forums"
_LIST = re.compile(rb'\((?P<flags>[^)]*)\) (?:"(?P<sep>(?:[^"\\]|\\.)*)"|NIL) (?P<name>.+)$')


class MailboxError(Exception):
    """The server cannot be reached, or answered something unexpected."""


class MailboxAuthError(MailboxError):
    """The server refused the address or the password."""


@dataclass(slots=True, frozen=True)
class MailHeader:
    """The envelope of an email."""

    uid: int
    message_id: str
    date: datetime
    sender: str
    sender_name: str
    subject: str
    bulk: bool = False
    """Sent to many people at once, with a link to unsubscribe."""

    @property
    def key(self) -> str:
        """Identify the email, even when the server renumbers its folder."""
        raw = self.message_id or f"{self.sender}|{self.subject}|{self.date.isoformat()}"
        return hashlib.sha1(raw.encode(), usedforsecurity=False).hexdigest()[:16]

    @property
    def sender_text(self) -> str:
        """Return the sender the way a person reads it."""
        return self.sender_name or self.sender

    def as_dict(self) -> dict[str, Any]:
        """Return a version to store."""
        return {
            "uid": self.uid,
            "message_id": self.message_id,
            "date": self.date.isoformat(),
            "sender": self.sender,
            "sender_name": self.sender_name,
            "subject": self.subject,
            "bulk": self.bulk,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MailHeader:
        """Restore a stored header."""
        return cls(**{**data, "date": datetime.fromisoformat(data["date"])})


@dataclass(slots=True)
class Poll:
    """What a mail check found."""

    validity: int
    last_uid: int
    headers: list[MailHeader] = field(default_factory=list)
    unread: set[int] | None = None
    """Among the emails that were asked about. None when the server cannot tell."""


def _quote(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _since(day: date) -> str:
    return f"{day.day:02d}-{_MONTHS[day.month - 1]}-{day.year}"


def _parse_sender(header: str) -> tuple[str, str]:
    """Split a sender into a name and an address, even when it breaks the rules."""
    header = re.sub(r"[\r\n]+", " ", header)
    name, address = parseaddr(header)
    if "@" in address:
        return name, address
    if found := re.search(r"<?([^<>\s,;\"]+@[^<>\s,;\"]+)>?\s*$", header):
        return header[: found.start()].strip(' "'), found[1]
    return header.strip(' "'), ""


def _parse_date(header: str | None, internal: bytes | None) -> datetime:
    """Return when an email was sent, or received when the sender's clock is absurd."""
    now = datetime.now(UTC)
    received: datetime | None = None
    if internal:
        try:
            received = datetime.strptime(internal.decode().strip(), "%d-%b-%Y %H:%M:%S %z")
        except ValueError:
            received = None
    if header:
        try:
            sent = parsedate_to_datetime(header)
        except TypeError, ValueError, IndexError:
            sent = None
        if sent is not None:
            if sent.tzinfo is None:
                sent = sent.replace(tzinfo=UTC)
            if datetime(1995, 1, 1, tzinfo=UTC) < sent < now + timedelta(days=1):
                return sent.astimezone(UTC)
    return (received or now).astimezone(UTC)


def _is_forged(verdicts: Iterable[object]) -> bool:
    """Return if the mail server says that the sender is not who it claims to be.

    The server writes its verdict above the ones that came with the email.
    """
    for verdict in map(str, verdicts):
        if found := re.search(r"\bdmarc\s*=\s*(\w+)", verdict, re.IGNORECASE):
            # `arc`: the email was fine before another mailbox forwarded it. `p=none`: a
            # small company that is not sure of its own settings, and says so
            excused = re.search(
                r"\barc\s*=\s*pass\b|\b(?:p|action)\s*=\s*none\b", verdict, re.IGNORECASE
            )
            return found[1].lower() == "fail" and not excused
    return False


class Mailbox:
    """An IMAP mailbox."""

    def __init__(
        self,
        *,
        host: str,
        port: int,
        security: str,
        username: str,
        password: str,
        verify_ssl: bool = True,
        folder: str | None = None,
        timeout: float = TIMEOUT,
    ) -> None:
        """Remember how to connect."""
        self._host = host
        self._port = port
        self._security = security
        self._username = username
        self._password = password
        self._verify_ssl = verify_ssl
        self._folder = folder
        self._timeout = timeout
        self._client: imaplib.IMAP4 | None = None
        self._heard: imaplib.IMAP4 | None = None
        self.keep = False
        """Stay signed in from one question to the next, until `close`."""
        self.announces = False
        """The server can tell about a new email right away."""
        self.curious = False
        """Somebody wants to know as well when an email is read."""
        self._sorts_ads: bool | None = None

    def twin(self) -> Mailbox:
        """Return another connection to the same folder."""
        return Mailbox(
            host=self._host,
            port=self._port,
            security=self._security,
            username=self._username,
            password=self._password,
            verify_ssl=self._verify_ssl,
            folder=self._folder,
            timeout=self._timeout,
        )

    # ------------------------------------------------------------------ connection

    def _open(self) -> imaplib.IMAP4:
        context: ssl.SSLContext = (
            get_default_context() if self._verify_ssl else get_default_no_verify_context()
        )
        if self._security == "ssl":
            return imaplib.IMAP4_SSL(
                self._host, self._port, ssl_context=context, timeout=self._timeout
            )
        client = imaplib.IMAP4(self._host, self._port, timeout=self._timeout)
        if self._security == "starttls":
            client.starttls(context)
        return client

    def _login(self, client: imaplib.IMAP4) -> None:
        try:
            if self._password.isascii() and self._username.isascii():
                client.login(self._username, self._password)
            else:
                secret = f"\0{self._username}\0{self._password}".encode()
                client.authenticate("PLAIN", lambda _: secret)
        except imaplib.IMAP4.abort as err:
            raise MailboxError(f"The connection was closed while signing in: {err}") from err
        except imaplib.IMAP4.error as err:
            reason = str(err)
            if re.search(
                r"UNAVAILABLE|INUSE|SERVERBUG|LIMIT|temporar|try again|later", reason, re.I
            ):
                raise MailboxError(f"The server is busy: {reason}") from err
            raise MailboxAuthError(reason) from err

    def _connected(self) -> imaplib.IMAP4:
        """Return a connection that is signed in, with the folder open read-only."""
        if self._client is not None:
            try:
                self._client.noop()
            except imaplib.IMAP4.error, OSError, EOFError:
                # Servers hang up on quiet clients
                self.close()
            else:
                return self._client
        self._client = client = self._open()
        self._login(client)
        # Many servers only tell what they can do once signed in
        status, answer = client.capability()
        if status == "OK" and answer and answer[-1]:
            client.capabilities = tuple(answer[-1].decode("ascii", "replace").upper().split())
        self.announces = "IDLE" in client.capabilities
        if self._folder is None:
            self._folder = self._best_folder(client)
        status, answer = client.select(_quote(self._folder), readonly=True)
        if status != "OK":
            raise MailboxError(f"The folder {self._folder} cannot be opened: {answer}")
        return client

    @contextmanager
    def _session(self) -> Iterator[imaplib.IMAP4]:
        """Lend the connection. It is closed afterwards, unless it should be kept."""
        done = False
        try:
            yield self._connected()
            done = True
        except MailboxError:
            raise
        except (imaplib.IMAP4.error, OSError, EOFError, ValueError) as err:
            raise MailboxError(f"{type(err).__name__}: {err}") from err
        finally:
            if not (done and self.keep):
                self.close()

    @property
    def signed_in(self) -> bool:
        """Return if a connection was kept."""
        return self._client is not None

    def close(self) -> None:
        """Sign out."""
        client, self._client = self._client, None
        if client is None:
            return
        try:
            client.logout()
        except imaplib.IMAP4.error, OSError, EOFError, ValueError:
            with suppress(OSError):
                client.shutdown()

    def hang_up(self) -> None:
        """Interrupt the conversation of another thread."""
        if (client := self._client) is not None:
            with suppress(OSError, AttributeError):
                client.socket().shutdown(socket.SHUT_RDWR)

    @staticmethod
    def _folders(client: imaplib.IMAP4) -> list[tuple[set[str], str]]:
        status, lines = client.list()
        folders: list[tuple[set[str], str]] = []
        if status != "OK":
            return folders
        for line in lines:
            literal: bytes | None = None
            if isinstance(line, tuple):
                line, literal = line[0], line[1]
            if not isinstance(line, bytes) or not (match := _LIST.match(line)):
                continue
            name = literal if literal is not None else match["name"].strip()
            if name.startswith(b'"') and name.endswith(b'"'):
                name = name[1:-1].replace(b'\\"', b'"').replace(b"\\\\", b"\\")
            flags = {flag.casefold() for flag in match["flags"].decode("ascii", "ignore").split()}
            folders.append((flags, name.decode("ascii", "replace")))
        return folders

    def _best_folder(self, client: imaplib.IMAP4) -> str:
        """Prefer the folder with every email: bills often skip the inbox."""
        for flags, name in self._folders(client):
            if "\\all" in flags and "\\noselect" not in flags:
                return name
        return "INBOX"

    @staticmethod
    def _is_gmail(client: imaplib.IMAP4) -> bool:
        return "X-GM-EXT-1" in (str(item).upper() for item in client.capabilities)

    # ---------------------------------------------------------------- what is offered

    def check(self) -> str:
        """Sign in and return the folder that will be watched."""
        with self._session():
            assert self._folder is not None
            return self._folder

    def poll(self, validity: int | None, last_uid: int, asked: Iterable[int] = ()) -> Poll:
        """Return the headers of the emails received since the last check.

        Also tell which emails among some others are still unread.
        """
        # What is new is announced when the folder is opened
        self.close()
        with self._session() as client:
            current = self._number(client, "UIDVALIDITY") or 0
            newest = (self._number(client, "UIDNEXT") or 0) - 1
            if newest < 0:
                uids = self._uids(client, "ALL")
                newest = max(uids, default=0)
            if validity is None or validity != current:
                # First check, or the server renumbered everything
                return Poll(current, newest)
            unread = self._unread(client, asked)
            if newest <= last_uid:
                return Poll(current, last_uid, unread=unread)
            uids = [uid for uid in self._uids(client, "UID", f"{last_uid + 1}:*") if uid > last_uid]
            headers = self._headers(client, sorted(uids)[-_MAX_NEW:])
            return Poll(current, max([newest, last_uid, *uids]), headers, unread)

    def unread(self, asked: Iterable[int]) -> set[int]:
        """Return which of these emails nobody has read yet."""
        with self._session() as client:
            return self._unread(client, asked)

    def _unread(self, client: imaplib.IMAP4, asked: Iterable[int]) -> set[int]:
        numbers = ",".join(map(str, asked))
        return set(self._uids(client, "UID", numbers, "UNSEEN")) if numbers else set()

    def wait(self, duration: float) -> bool:
        """Wait until the server announces something. Return if it did.

        The connection stays open for the next time.
        """
        self.keep = True
        with self._session() as client:
            # `FETCH`: somebody read an email, on a phone for example
            telling = ("EXISTS", "FETCH") if self.curious else ("EXISTS",)
            # Something may have come between two waits
            news = any(client.response(kind)[1] != [None] for kind in telling)
            again, self._heard = self._heard is client, client
            if again and news:
                return True
            with client.idle(duration) as announcements:
                return any(kind in telling for kind, _ in announcements)

    def search_words(
        self, words: Iterable[str], since: date, limit: int = 300, *, whole: bool = False
    ) -> list[MailHeader]:
        """Return the emails that mention one of the words, the newest first.

        Gmail always looks through whole emails. Elsewhere this can take long, so only the
        sender and the subject are compared unless `whole` is set.
        """
        words = [word for word in (re.sub(r'["\\\r\n]', " ", w).strip() for w in words) if word]
        if not words:
            return []
        if whole:
            try:
                return self._search_words(words, since, limit, ("TEXT",))
            except MailboxAuthError:
                raise
            except MailboxError as err:
                _LOGGER.debug("Searching through whole emails failed: %s", err)
        return self._search_words(words, since, limit, ("SUBJECT", "FROM"))

    def ads(self, headers: list[MailHeader]) -> set[int] | None:
        """Return the advertisements that Gmail put aside, None when nobody sorts them."""
        if not headers:
            return set()
        with self._session() as client:
            if not self._ads_are_aside(client):
                return None
            numbers = ",".join(str(header.uid) for header in headers)
            aside = "{category:promotions category:social category:forums}"
            return set(self._uids(client, "UID", numbers, "X-GM-RAW", _quote(aside)))

    def _ads_are_aside(self, client: imaplib.IMAP4) -> bool:
        """Return if Gmail sorts this mailbox into categories."""
        if not self._is_gmail(client):
            return False
        if self._sorts_ads is None:
            self._sorts_ads = bool(self._gmail_uids(client, "category:promotions"))
        return self._sorts_ads

    def recent(self, since: date, limit: int) -> list[MailHeader]:
        """Return the last emails, the newest first, without what Gmail puts aside."""
        with self._session() as client:
            if self._ads_are_aside(client):
                days = max(1, (datetime.now(UTC).date() - since).days)
                uids = self._gmail_uids(client, f"newer_than:{days}d -from:me {_NO_ADS}")
            else:
                uids = set(self._uids(client, "SINCE", _since(since)))
            return self._newest(client, uids, limit)

    def search_together(
        self, searches: Iterable[str], since: date, limit: int = 12
    ) -> list[MailHeader]:
        """Return the emails that hold all the words of a search, for several searches.

        The emails of the first search come first, the newest ones before the others.
        """
        ranks: dict[int, int] = {}
        with self._session() as client:
            for rank, search in enumerate(searches):
                words = re.sub(r'["\\\r\n{}():]', " ", search).split()
                for uid in self._together(client, words, since) if words else ():
                    ranks.setdefault(uid, rank)
            chosen = sorted(ranks, key=lambda uid: (ranks[uid], -uid))[:limit]
            headers = {header.uid: header for header in self._headers(client, sorted(chosen))}
        return [headers[uid] for uid in chosen if uid in headers]

    def _together(self, client: imaplib.IMAP4, words: list[str], since: date) -> set[int]:
        if self._is_gmail(client):
            days = max(1, (datetime.now(UTC).date() - since).days)
            aside = "-category:promotions -category:social"
            return self._gmail_uids(client, f"{' '.join(words)} newer_than:{days}d {aside}")
        return set.intersection(*(self._word_uids(client, since, "TEXT", word) for word in words))

    def _search_words(
        self, words: list[str], since: date, limit: int, places: tuple[str, ...]
    ) -> list[MailHeader]:
        with self._session() as client:
            return self._newest(client, self._mentions(client, words, since, places), limit)

    def count_words(self, words: Iterable[str], since: date) -> dict[str, int]:
        """Return how many emails hold each of the words, in their text too."""
        with self._session() as client:
            return {word: len(self._mentions(client, [word], since, ("TEXT",))) for word in words}

    def _mentions(
        self, client: imaplib.IMAP4, words: list[str], since: date, places: tuple[str, ...]
    ) -> set[int]:
        if self._is_gmail(client):
            days = max(1, (datetime.now(UTC).date() - since).days)
            either = " ".join(f'"{word}"' for word in words)
            return self._gmail_uids(client, f"{{{either}}} newer_than:{days}d -from:me")
        uids: set[int] = set()
        for word in words:
            for place in places:
                uids |= self._word_uids(client, since, place, word)
        return uids

    def search_filter(
        self, senders: Iterable[str], subjects: Iterable[str], since: date, limit: int = 400
    ) -> list[MailHeader]:
        """Return candidates for a watch, the newest first. The caller filters precisely."""
        with self._session() as client:
            uids: set[int] = set()
            senders, subjects = list(senders), list(subjects)
            for sender in senders:
                uids |= self._word_uids(client, since, "FROM", sender)
            if not senders:
                for subject in subjects:
                    uids |= self._word_uids(client, since, "SUBJECT", subject)
            if not senders and not subjects:
                uids = set(self._uids(client, "SINCE", _since(since)))
            return self._newest(client, uids, limit)

    def fetch(self, header: MailHeader) -> EmailMessage | None:
        """Return a whole email, None when it is gone."""
        with self._session() as client:
            uid = header.uid
            size = self._size(client, uid)
            if size is None and header.message_id:
                # The email moved, or the server renumbered the folder
                found = self._uids(client, "HEADER", "Message-ID", _quote(header.message_id))
                if not found:
                    return None
                uid = max(found)
                size = self._size(client, uid)
            if size is None:
                return None
            what = "(BODY.PEEK[])" if size <= _MAX_MESSAGE else f"(BODY.PEEK[]<0.{_PARTIAL}>)"
            status, data = client.uid("FETCH", str(uid), what)
            if status != "OK":
                return None
            for item in data:
                if isinstance(item, tuple):
                    return message_from_bytes(item[1], policy=policy.default)
            return None

    # ------------------------------------------------------------------------ helpers

    @staticmethod
    def _number(client: imaplib.IMAP4, code: str) -> int | None:
        _, data = client.response(code)
        try:
            return int(data[-1]) if data and data[-1] else None
        except TypeError, ValueError:
            return None

    @staticmethod
    def _uids(client: imaplib.IMAP4, *criteria: str) -> list[int]:
        status, data = client.uid("SEARCH", *criteria)
        if status != "OK":
            raise MailboxError(f"The search failed: {data}")
        return [int(uid) for line in data if line for uid in line.split() if uid.isdigit()]

    def _literal_uids(self, client: imaplib.IMAP4, value: str, *criteria: str) -> set[int]:
        """Search for a text that is not plain ASCII."""
        client.literal = value.encode()  # type: ignore[assignment]
        try:
            status, data = client.uid("SEARCH", "CHARSET", "UTF-8", *criteria)
        except imaplib.IMAP4.abort:
            raise
        except imaplib.IMAP4.error:
            return set()
        finally:
            client.literal = None
        if status != "OK":
            return set()
        return {int(uid) for line in data if line for uid in line.split() if uid.isdigit()}

    def _word_uids(self, client: imaplib.IMAP4, since: date, place: str, word: str) -> set[int]:
        if word.isascii():
            return set(self._uids(client, "SINCE", _since(since), place, _quote(word)))
        found = self._literal_uids(client, word, "SINCE", _since(since), place)
        plain = fold(word)
        if not found and plain.isascii():
            found = set(self._uids(client, "SINCE", _since(since), place, _quote(plain)))
        return found

    def _gmail_uids(self, client: imaplib.IMAP4, query: str) -> set[int]:
        if query.isascii():
            return set(self._uids(client, "X-GM-RAW", _quote(query)))
        return self._literal_uids(client, query, "X-GM-RAW")

    def _newest(self, client: imaplib.IMAP4, uids: set[int], limit: int) -> list[MailHeader]:
        headers = self._headers(client, sorted(uids)[-limit:])
        return sorted(headers, key=lambda header: header.date, reverse=True)

    @staticmethod
    def _size(client: imaplib.IMAP4, uid: int) -> int | None:
        status, data = client.uid("FETCH", str(uid), "(RFC822.SIZE)")
        if status != "OK":
            return None
        for item in data:
            line = item[0] if isinstance(item, tuple) else item
            if line and (match := _SIZE.search(line)):
                return int(match[1])
        return None

    @staticmethod
    def _headers(client: imaplib.IMAP4, uids: list[int]) -> list[MailHeader]:
        headers: list[MailHeader] = []
        fields = (
            "(UID INTERNALDATE BODY.PEEK[HEADER.FIELDS "
            "(FROM SUBJECT DATE MESSAGE-ID AUTHENTICATION-RESULTS LIST-UNSUBSCRIBE PRECEDENCE)])"
        )
        for start in range(0, len(uids), _CHUNK):
            chunk = uids[start : start + _CHUNK]
            status, data = client.uid("FETCH", ",".join(map(str, chunk)), fields)
            if status != "OK":
                raise MailboxError(f"The headers cannot be read: {data}")
            for index, item in enumerate(data):
                if not isinstance(item, tuple):
                    continue
                # Some servers write the UID after the headers
                tail = data[index + 1] if index + 1 < len(data) else b""
                about = item[0] + b" " + (tail if isinstance(tail, bytes) else b"")
                if not (uid := _UID.search(about)):
                    continue
                internal = _INTERNALDATE.search(about)
                message = message_from_bytes(item[1], policy=policy.compat32)
                # Decoded after the split: a name may hold a comma
                name, address = _parse_sender(str(message["From"] or ""))
                if _is_forged(message.get_all("Authentication-Results") or ()):
                    _LOGGER.info("Left aside: the server could not verify the sender %s", address)
                    continue
                headers.append(
                    MailHeader(
                        uid=int(uid[1]),
                        message_id=re.sub(r"\s+", "", str(message["Message-ID"] or "")),
                        date=_parse_date(
                            str(message["Date"]) if message["Date"] else None,
                            internal[1] if internal else None,
                        ),
                        sender=address.lower(),
                        sender_name=header_text(name),
                        subject=header_text(message["Subject"]),
                        bulk=bool(message["List-Unsubscribe"])
                        or str(message["Precedence"]).lower() in ("bulk", "junk", "list"),
                    )
                )
        return headers


class Listener(threading.Thread):
    """Hears about new emails as they come, on a connection of its own."""

    def __init__(self, mailbox: Mailbox, arrived: Callable[[], None]) -> None:
        """Remember whom to tell. `arrived` is called from this thread."""
        super().__init__(name="vigimail listener", daemon=True)
        self._mailbox = mailbox.twin()
        self._arrived = arrived
        self._over = threading.Event()

    @override
    def run(self) -> None:
        """Wait for emails until `stop`. The regular checks go on in any case."""
        failures = 0
        while not self._over.is_set():
            try:
                came = self._mailbox.wait(_LISTEN)
            except MailboxError as err:
                if self._over.is_set():
                    break
                _LOGGER.debug("The server stopped announcing emails: %s", err)
                self._over.wait(_PAUSES[min(failures, len(_PAUSES) - 1)])
                failures += 1
                continue
            failures = 0
            if came and not self._over.is_set():
                self._arrived()
        self._mailbox.close()

    def listen_for_reading(self, wanted: bool) -> None:
        """Also hear when an email is read."""
        self._mailbox.curious = wanted

    def stop(self) -> None:
        """Hang up, and wait for the end."""
        self._over.set()
        self._mailbox.hang_up()
        self.join(5)
