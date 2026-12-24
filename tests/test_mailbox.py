"""Talking to a mail server."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
import threading

import pytest

from custom_components.vigimail.mailbox import Mailbox, MailboxAuthError, MailboxError

from .imap_server import FakeImap

NOW = datetime.now(UTC).replace(microsecond=0)
LONG_AGO = date(2000, 1, 1)


@pytest.fixture(autouse=True)
def _home() -> None:
    """Do without Home Assistant."""


def _client(box: FakeImap, **changes: object) -> Mailbox:
    settings = {
        "host": "127.0.0.1",
        "port": box.port,
        "security": "none",
        "username": box.username,
        "password": box.password,
        "timeout": 5,
    }
    return Mailbox(**(settings | changes))


def test_only_reads(mailbox: FakeImap) -> None:
    mail = mailbox.add("Kilowatt & Co <billing@kilowatt.example>", "Your bill", "12 €")
    client = _client(mailbox)
    client.check()
    client.poll(None, 0)
    client.poll(mailbox.validity, 0)
    [header] = client.search_filter(["kilowatt"], [], LONG_AGO)
    assert client.fetch(header).get_content().strip() == "12 €"
    assert header.uid == mail.uid
    allowed = ("CAPABILITY", "LOGIN", "LIST", "EXAMINE", "UID SEARCH", "UID FETCH", "LOGOUT")
    assert all(command.startswith(allowed) for command in mailbox.commands)
    assert not any("BODY[" in command.replace("BODY.PEEK[", "") for command in mailbox.commands)


def test_gmail_folder_and_search(socket_enabled: None) -> None:
    box = FakeImap(gmail=True)
    box.start()
    box.add("Shop <hello@shop.example>", "Thanks!", "Your parcel left our warehouse", when=NOW)
    box.add("Friend <joe@home.example>", "Dinner?", "Tonight at eight", when=NOW)
    client = _client(box)
    assert client.check() == "[Gmail]/Tous les messages"
    assert [found.subject for found in client.search_words(["parcel", "colis"], LONG_AGO)] == [
        "Thanks!"
    ]
    assert [found.subject for found in client.search_words(["dîner", "dinner"], LONG_AGO)] == [
        "Dinner?"
    ]
    box.stop()


def test_new_emails(mailbox: FakeImap) -> None:
    client = _client(mailbox)
    mailbox.add("a@b.example", "Old")
    first = client.poll(None, 0)
    assert (first.validity, first.headers) == (mailbox.validity, [])
    assert client.poll(first.validity, first.last_uid).headers == []

    mailbox.add('"Müller, Eva" <eva@b.example>', "Größe & Farbe", when=NOW)
    second = client.poll(first.validity, first.last_uid)
    [header] = second.headers
    assert (header.sender, header.sender_name) == ("eva@b.example", "Müller, Eva")
    assert (header.subject, header.date) == ("Größe & Farbe", NOW)
    assert client.poll(second.validity, second.last_uid).headers == []


def test_words_with_accents(mailbox: FakeImap) -> None:
    mailbox.add("Énergie <a@b.example>", "Votre relevé d'électricité", when=NOW)
    client = _client(mailbox)
    assert len(client.search_words(["électricité"], LONG_AGO)) == 1
    assert len(client.search_filter([], ["relevé"], LONG_AGO)) == 1
    assert len(client.search_filter(["énergie"], [], LONG_AGO)) == 1
    assert client.search_words([" ", '"'], LONG_AGO) == []


def test_words_in_the_text(mailbox: FakeImap) -> None:
    mailbox.add("a@b.example", "Hello", "Your payslip is here", when=NOW)
    client = _client(mailbox)
    assert client.search_words(["payslip"], LONG_AGO) == []
    assert len(client.search_words(["payslip"], LONG_AGO, whole=True)) == 1
    mailbox.slow_search = True
    assert client.search_words(["payslip"], LONG_AGO, whole=True) == []
    assert len(client.search_words(["hello"], LONG_AGO, whole=True)) == 1
    with pytest.raises(MailboxError):
        client.count_words(["hello"], LONG_AGO)


def test_a_sender_the_server_cannot_verify(mailbox: FakeImap) -> None:
    """Anybody can write any name on an email: the home must not act on that."""
    verdicts = {
        "Real": "dkim=pass; spf=pass; dmarc=pass header.from=kilowatt.example",
        "Fake": "spf=softfail; dmarc=fail (p=REJECT sp=NONE dis=NONE) header.from=kilowatt.example",
        "Unsure": "spf=softfail; dmarc=fail (p=NONE sp=NONE dis=NONE) header.from=school.example",
        "Forwarded": "dmarc=fail header.from=kilowatt.example; arc=pass (i=1 dmarc=pass)",
        "Unknown": None,
    }
    for subject, verdict in verdicts.items():
        mailbox.add("Kilowatt <info@kilowatt.example>", subject, when=NOW, verdict=verdict)
    client = _client(mailbox)
    expected = {"Real", "Unsure", "Forwarded", "Unknown"}
    assert {one.subject for one in client.search_filter(["kilowatt"], [], LONG_AGO)} == expected
    assert {one.subject for one in client.poll(mailbox.validity, 1).headers} == expected


def test_waiting_for_an_email(mailbox: FakeImap) -> None:
    client = _client(mailbox)
    client.poll(None, 0)
    assert not client.announces
    with pytest.raises(MailboxError):
        client.wait(1)

    mailbox.announces = True
    mailbox.add("a@b.example", "Old")
    client = _client(mailbox)
    assert client.wait(0.1) is False
    threading.Timer(0.1, mailbox.add, ("a@b.example", "New")).start()
    assert client.wait(10) is True
    # One that comes between two waits
    mailbox.add("a@b.example", "Newer")
    assert client.wait(10) is True
    assert client.wait(0.1) is False
    client.close()


def test_waiting_for_somebody_to_read(mailbox: FakeImap) -> None:
    mailbox.announces = True
    mails = [mailbox.add("a@b.example", f"Email {number}") for number in range(3)]
    client = _client(mailbox)
    asked = [mail.uid for mail in mails[:2]]
    assert client.unread(asked) == {*asked}
    assert client.poll(mailbox.validity, 1, asked).unread == {*asked}
    # Nobody asked: a server that renumbers its folder cannot tell either
    assert client.poll(mailbox.validity, 1).unread == set()
    assert client.poll(mailbox.validity + 1, 1, asked).unread is None

    def read() -> None:
        mails[0].seen = True

    threading.Timer(0.1, read).start()
    assert client.wait(0.3) is False
    client.curious = True
    mails[1].seen = True
    assert client.wait(10) is True
    client.close()
    # Deleted: somebody took care of it
    mailbox.mails.remove(mails[2])
    assert client.unread([*asked, mails[2].uid]) == set()


def test_recent_emails_first(mailbox: FakeImap) -> None:
    for days in (3, 1, 2, 500):
        mailbox.add("a@b.example", f"{days}", when=NOW - timedelta(days=days))
    found = _client(mailbox).search_filter(["a@b"], [], (NOW - timedelta(days=30)).date())
    assert [header.subject for header in found] == ["1", "2", "3"]


def test_email_that_moved(mailbox: FakeImap) -> None:
    mailbox.add("a@b.example", "Gone soon")
    kept = mailbox.add("a@b.example", "Kept", "here")
    client = _client(mailbox)
    gone, header = sorted(client.search_filter(["a@b"], [], LONG_AGO), key=lambda one: one.uid)
    mailbox.mails.remove(mailbox.mails[0])
    mailbox.renumber()
    kept.uid = 900
    assert client.fetch(gone) is None
    assert client.fetch(header).get_content().strip() == "here"


def test_broken_sender(mailbox: FakeImap) -> None:
    for sender in ("[Kilowatt] Bills <a@b.example>", "<a@b.example>", "a@b.example", "Nobody"):
        mail = mailbox.add("x@y.example", sender, when=NOW)
        mail.raw_sender = sender
    found = _client(mailbox).search_filter([], ["b"], LONG_AGO)
    senders = {(header.subject, header.sender_name, header.sender) for header in found}
    assert senders == {
        ("[Kilowatt] Bills <a@b.example>", "[Kilowatt] Bills", "a@b.example"),
        ("<a@b.example>", "", "a@b.example"),
        ("a@b.example", "", "a@b.example"),
        ("Nobody", "Nobody", ""),
    }


def test_broken_date(mailbox: FakeImap) -> None:
    mail = mailbox.add("a@b.example", "No clock", when=NOW)
    mail.message.replace_header("Date", "yesterday, maybe")
    [header] = _client(mailbox).search_filter(["a@b"], [], LONG_AGO)
    assert header.date == NOW


def test_refused(mailbox: FakeImap) -> None:
    with pytest.raises(MailboxAuthError):
        _client(mailbox, password="wrong").check()
    with pytest.raises(MailboxAuthError):
        _client(mailbox, password="pässword").check()
    mailbox.login_answer = "[UNAVAILABLE] Temporary problem, try again later"
    with pytest.raises(MailboxError) as error:
        _client(mailbox).check()
    assert not isinstance(error.value, MailboxAuthError)


def test_password_with_accents(mailbox: FakeImap) -> None:
    mailbox.password = "pässword"
    assert _client(mailbox).check() == "INBOX"


def test_one_sign_in_for_several_questions(mailbox: FakeImap) -> None:
    mailbox.add("a@b.example", "One", "first")
    client = _client(mailbox)
    client.keep = True
    [header] = client.search_filter(["a@b"], [], LONG_AGO)
    assert client.fetch(header)
    assert client.signed_in
    assert mailbox.commands.count("LOGIN") == 1

    # The server got tired of waiting
    mailbox.hang_up = True
    assert client.fetch(header)
    assert mailbox.commands.count("LOGIN") == 2
    client.close()
    client.close()
    assert not client.signed_in
    assert mailbox.commands[-1] == "LOGOUT"


def test_out_of_reach(mailbox: FakeImap) -> None:
    with pytest.raises(MailboxError):
        _client(mailbox, folder="Archive").check()
    mailbox.offline = True
    with pytest.raises(MailboxError):
        _client(mailbox).check()
    with pytest.raises(MailboxError):
        _client(mailbox, port=9).check()
