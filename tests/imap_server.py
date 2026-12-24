"""A small IMAP server that keeps its emails in memory.

It understands just what Vigimail says, refuses everything that would change the mailbox,
and remembers every command, so the tests can prove that Vigimail only reads.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from email import policy
from email.message import EmailMessage
from email.utils import format_datetime
import re
import select
import socketserver
import threading
from typing import Any
import unicodedata

_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_TOKEN = re.compile(r'"((?:[^"\\]|\\.)*)"|(\S+)')


def _fold(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text.casefold())
    return "".join(char for char in plain if not unicodedata.combining(char))


@dataclass
class StoredMail:
    """An email of the mailbox."""

    uid: int
    date: datetime
    message: EmailMessage
    raw_sender: str | None = None
    """A sender that breaks the rules."""
    category: str = "primary"
    """Where Gmail sorts it."""
    seen: bool = False
    """Somebody has read it."""

    @property
    def raw(self) -> bytes:
        content = self.message.as_bytes(policy=policy.SMTP)
        if self.raw_sender is None:
            return content
        sender = f"From: {self.raw_sender}\r\n".encode()
        return re.sub(rb"^From: .*\r\n", lambda _: sender, content, count=1)

    def header(self, name: str) -> str:
        return str(self.message[name] or "")

    @property
    def text(self) -> str:
        body = self.message.get_body(("plain", "html"))
        return body.get_content() if body else ""

    @property
    def everything(self) -> str:
        return _fold(f"{self.header('From')} {self.header('Subject')} {self.text}")

    @property
    def envelope(self) -> bytes:
        lines = self.raw.split(b"\r\n\r\n", 1)[0].split(b"\r\n")
        kept: list[bytes] = []
        keep = False
        for line in lines:
            if not line.startswith((b" ", b"\t")):
                keep = line.split(b":", 1)[0].lower() in (
                    b"from",
                    b"subject",
                    b"date",
                    b"message-id",
                    b"authentication-results",
                    b"list-unsubscribe",
                    b"precedence",
                )
            if keep:
                kept.append(line)
        return b"\r\n".join(kept) + b"\r\n\r\n"


@dataclass
class FakeImap:
    """The mailbox, and how the server behaves."""

    username: str = "alex@home.example"
    password: str = "secret"
    gmail: bool = False
    validity: int = 7
    mails: list[StoredMail] = field(default_factory=list)
    commands: list[str] = field(default_factory=list)
    login_answer: str | None = None
    """Refuse to sign in, with this answer."""
    offline: bool = False
    hang_up: bool = False
    """Close the connection at the next command, once."""
    announces: bool = False
    """Tell about new emails as they come."""
    slow_search: bool = False
    """Give up on searches through whole emails."""
    folders: list[str] = field(default_factory=lambda: ['(\\HasNoChildren) "/" "INBOX"'])
    port: int = 0
    _next_uid: int = 100
    _server: Any = None

    def start(self, port: int = 0, host: str = "127.0.0.1") -> None:
        if self.gmail:
            self.folders = [
                '(\\HasNoChildren) "/" "INBOX"',
                '(\\HasChildren \\Noselect) "/" "[Gmail]"',
                '(\\All \\HasNoChildren) "/" "[Gmail]/Tous les messages"',
                '(\\HasNoChildren \\Trash) "/" "[Gmail]/Corbeille"',
            ]

        class Server(socketserver.ThreadingTCPServer):
            allow_reuse_address = True
            daemon_threads = True
            block_on_close = False
            box = self

        self._server = Server((host, port), _Connection)
        self.port = self._server.server_address[1]
        threading.Thread(target=self._server.serve_forever, args=(0.05,), daemon=True).start()

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()

    def renumber(self) -> None:
        """Give every email another number, as some servers do after a repair."""
        self.validity += 1
        self._next_uid = 1
        for mail in self.mails:
            mail.uid = self._next_uid
            self._next_uid += 1

    def add(
        self,
        sender: str,
        subject: str,
        text: str = "",
        *,
        when: datetime | None = None,
        html: str | None = None,
        attachment: tuple[str, bytes] | None = None,
        message_id: str | None = None,
        verdict: str | None = None,
        unsubscribe: bool = False,
        category: str = "primary",
    ) -> StoredMail:
        """Receive an email. The verdict is what the server thinks of its sender."""
        when = when or datetime.now(UTC)
        message = EmailMessage(policy=policy.SMTPUTF8)
        if verdict is not None:
            message["Authentication-Results"] = f"mx.mail.example; {verdict}"
        message["From"] = sender
        message["To"] = self.username
        if unsubscribe:
            message["List-Unsubscribe"] = "<https://links.example/unsubscribe>"
        message["Subject"] = subject
        message["Date"] = format_datetime(when)
        message["Message-ID"] = message_id or f"<{self._next_uid}.{self.validity}@mail.example>"
        message.set_content(text)
        if html is not None:
            message.add_alternative(html, subtype="html")
        if attachment is not None:
            name, content = attachment
            message.add_attachment(content, maintype="application", subtype="pdf", filename=name)
        mail = StoredMail(self._next_uid, when, message, category=category)
        self._next_uid += 1
        self.mails.append(mail)
        return mail

    @property
    def next_uid(self) -> int:
        return self._next_uid

    def search(self, criteria: list[str]) -> list[int]:
        found = list(self.mails)
        words = iter(criteria)
        for word in words:
            match word.upper():
                case "ALL":
                    pass
                case "CHARSET":
                    next(words)
                case "UID":
                    numbers = next(words)
                    if ":" in numbers:
                        first = int(numbers.split(":")[0])
                        # The star stands for the last email, whatever its number
                        last = max((mail.uid for mail in self.mails), default=0)
                        found = [mail for mail in found if mail.uid >= min(first, last)]
                    else:
                        found = [mail for mail in found if str(mail.uid) in numbers.split(",")]
                case "UNSEEN":
                    found = [mail for mail in found if not mail.seen]
                case "SINCE":
                    day, month, year = next(words).split("-")
                    since = date(int(year), _MONTHS.index(month) + 1, int(day))
                    found = [mail for mail in found if mail.date.date() >= since]
                case "FROM" | "SUBJECT" as where:
                    text = _fold(next(words))
                    found = [mail for mail in found if text in _fold(mail.header(where))]
                case "TEXT":
                    if self.slow_search:
                        raise TimeoutError
                    text = _fold(next(words))
                    found = [mail for mail in found if text in mail.everything]
                case "HEADER":
                    name, text = next(words), next(words)
                    found = [mail for mail in found if text in mail.header(name)]
                case "X-GM-RAW":
                    next_query = next(words)
                    found = [mail for mail in found if self._gmail_finds(next_query, mail)]
                case other:
                    raise ValueError(f"Unknown search key {other}")
        return sorted(mail.uid for mail in found)

    @staticmethod
    def _gmail_finds(query: str, mail: StoredMail) -> bool:
        """Understand the few words of Gmail that Vigimail uses."""
        recent = re.search(r"newer_than:(\d+)d", query)
        if recent and (datetime.now(UTC) - mail.date).days > int(recent[1]):
            return False
        wanted = re.findall(r"(?<!-)category:(\w+)", query)
        if mail.category in re.findall(r"-category:(\w+)", query):
            return False
        if wanted:
            return mail.category in wanted
        if quoted := re.findall(r'"([^"]+)"', query):
            return any(_fold(text) in mail.everything for text in quoted)
        plain = [word for word in query.split() if ":" not in word]
        return all(_fold(word) in mail.everything for word in plain)


class _Connection(socketserver.StreamRequestHandler):
    """A conversation with a client."""

    known = 0
    """The emails this client has heard of."""
    read = 0
    """And how many of them were read."""

    def _say(self, line: str) -> None:
        self.wfile.write(line.encode() + b"\r\n")

    def _say_news(self, box: FakeImap) -> None:
        if len(box.mails) != self.known:
            self.known = len(box.mails)
            self._say(f"* {self.known} EXISTS")
        read = sum(mail.seen for mail in box.mails)
        if read != self.read:
            self.read = read
            self._say("* 1 FETCH (FLAGS (\\Seen))")

    def handle(self) -> None:
        box: FakeImap = self.server.box  # type: ignore[attr-defined]
        if box.offline:
            return
        capabilities = "IMAP4rev1 AUTH=PLAIN" + (" X-GM-EXT-1" if box.gmail else "")
        self._say(f"* OK [CAPABILITY {capabilities}] ready")
        capabilities += " IDLE" if box.announces else ""
        while line := self.rfile.readline():
            text = line.rstrip(b"\r\n")
            while match := re.search(rb"\{(\d+)\}$", text):
                self._say("+ go ahead")
                literal = self.rfile.read(int(match[1]))
                quoted = literal.replace(b"\\", b"\\\\").replace(b'"', b'\\"')
                text = text[: match.start()] + b'"' + quoted + b'"'
                text += self.rfile.readline().rstrip(b"\r\n")
            if box.hang_up:
                box.hang_up = False
                return
            tag, _, rest = text.decode().partition(" ")
            command, _, arguments = rest.partition(" ")
            if command.upper() == "UID":
                command, _, arguments = arguments.partition(" ")
                command = f"UID {command}"
            command = command.upper()
            box.commands.append(command if command == "LOGIN" else f"{command} {arguments}".strip())
            try:
                if not self._answer(box, tag, command, arguments, capabilities):
                    return
            except TimeoutError:
                return

    def _answer(
        self, box: FakeImap, tag: str, command: str, arguments: str, capabilities: str
    ) -> bool:
        tokens = [
            re.sub(r"\\(.)", r"\1", match[1]) if match[1] is not None else match[2]
            for match in _TOKEN.finditer(arguments)
        ]
        match command:
            case "CAPABILITY":
                self._say(f"* CAPABILITY {capabilities}")
            case "LOGIN" | "AUTHENTICATE":
                if command == "AUTHENTICATE":
                    self._say("+ ")
                    answer = base64.b64decode(self.rfile.readline())
                    _, username, password = answer.decode().split("\0")
                else:
                    username, password = tokens
                if box.login_answer:
                    self._say(f"{tag} NO {box.login_answer}")
                    return True
                if (username, password) != (box.username, box.password):
                    self._say(f"{tag} NO [AUTHENTICATIONFAILED] Invalid credentials (Failure)")
                    return True
            case "LIST":
                for folder in box.folders:
                    self._say(f"* LIST {folder}")
            case "EXAMINE":
                if not any(folder.endswith(f'"{tokens[0]}"') for folder in box.folders):
                    self._say(f"{tag} NO [NONEXISTENT] Unknown Mailbox")
                    return True
                self._say("* FLAGS (\\Seen)")
                self.known = len(box.mails)
                self.read = sum(mail.seen for mail in box.mails)
                self._say(f"* {self.known} EXISTS")
                self._say(f"* OK [UIDVALIDITY {box.validity}] UIDs valid.")
                self._say(f"* OK [UIDNEXT {box.next_uid}] Predicted next UID.")
                self._say(f"{tag} OK [READ-ONLY] Success")
                return True
            case "UID SEARCH":
                self._say("* SEARCH " + " ".join(map(str, box.search(tokens))))
            case "UID FETCH":
                numbers, _, what = arguments.partition(" ")
                self._fetch(box, {int(number) for number in numbers.split(",")}, what)
            case "NOOP":
                self._say_news(box)
            case "IDLE":
                self._say("+ idling")
                while not select.select([self.connection], [], [], 0.02)[0]:
                    self._say_news(box)
                if not self.rfile.readline():
                    return False
            case "LOGOUT":
                self._say("* BYE")
                self._say(f"{tag} OK Success")
                return False
            case _:
                self._say(f"{tag} BAD {command} would change the mailbox, or is unknown")
                return True
        self._say(f"{tag} OK Success")
        return True

    def _fetch(self, box: FakeImap, uids: set[int], what: str) -> None:
        for number, mail in enumerate(box.mails, start=1):
            if mail.uid not in uids:
                continue
            if "RFC822.SIZE" in what:
                self._say(f"* {number} FETCH (UID {mail.uid} RFC822.SIZE {len(mail.raw)})")
                continue
            if "HEADER.FIELDS" in what:
                content, name = mail.envelope, "BODY[HEADER.FIELDS (FROM SUBJECT DATE MESSAGE-ID)]"
            else:
                assert "PEEK" in what, "Reading must not mark the email as read"
                content, name = mail.raw, "BODY[]"
            received = f"{mail.date:%d}-{_MONTHS[mail.date.month - 1]}-{mail.date:%Y %H:%M:%S %z}"
            head = f'* {number} FETCH (UID {mail.uid} INTERNALDATE "{received}" {name} '
            self.wfile.write(f"{head}{{{len(content)}}}\r\n".encode() + content + b")\r\n")
