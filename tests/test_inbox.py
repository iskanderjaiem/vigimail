"""Reading the whole inbox, when the person agreed."""

from __future__ import annotations

from datetime import datetime, timedelta
from email.utils import format_datetime
from typing import Any
from unittest.mock import patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vigimail.assistant import _enough
from custom_components.vigimail.const import CONF_READ_ALL
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util

from .conftest import BILLS, DENTIST, MAYA, NOW, PARCEL, READ_ALL, Setup
from .fake_ai import Brain, emails_of
from .imap_server import FakeImap


def _inbox(entry: MockConfigEntry) -> Any:
    return entry.runtime_data.inbox


def _agenda(entry: MockConfigEntry) -> list[tuple[str, str]]:
    return [(moment.label, moment.start) for moment in _inbox(entry).agenda()]


async def test_a_week_of_emails(
    hass: HomeAssistant, full: FakeImap, brain: Brain, setup: Setup
) -> None:
    entry = await setup(options=READ_ALL)
    # One question for the four emails; the advertisement never reaches the AI
    assert brain.count("inbox") == 1
    read = emails_of(brain.last("inbox"))
    assert len(read) == 4
    assert not any("50% off" in email for email in read.values())

    assert [note.summary for note in _inbox(entry).notes if note.waits] == [
        "The water bill is still to be paid.",
        "Maya wants to know if Monday suits you.",
    ]
    assert _agenda(entry) == [("Parcel", "2026-12-23T14:00"), ("Dentist", "2026-12-24T17:00")]

    calendar = hass.states.get("calendar.emails")
    assert calendar.attributes["message"] == "Parcel"
    waiting = hass.states.get("sensor.emails_waiting_for_me")
    assert waiting.state == "2"
    assert [email["sender"] for email in waiting.attributes["emails"]] == ["Maya", "Clear Water"]
    news = hass.states.get("sensor.emails_news_of_the_day")
    assert news.attributes["text"] == "Your day, in a few words."

    events = await hass.services.async_call(
        "calendar",
        "get_events",
        {
            "entity_id": "calendar.emails",
            "start_date_time": "2026-12-23 00:00:00",
            "end_date_time": "2026-12-25 00:00:00",
        },
        blocking=True,
        return_response=True,
    )
    assert [event["summary"] for event in events["calendar.emails"]["events"]] == [
        "Parcel",
        "Dentist",
    ]


async def test_not_without_a_yes(
    hass: HomeAssistant, full: FakeImap, brain: Brain, setup: Setup, later: Any
) -> None:
    entry = await setup()
    full.add("Maya <maya@oak.example>", "Hello", "Are you there?")
    await later(minutes=30)
    assert not brain.calls
    assert not hass.states.get("calendar.emails")

    hass.config_entries.async_update_entry(entry, options={**entry.options, **READ_ALL})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(emails_of(brain.last("inbox"))) == 5

    # Another change of mind: nothing is kept
    hass.config_entries.async_update_entry(entry, options={**entry.options, CONF_READ_ALL: False})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert not _inbox(entry).notes
    assert not hass.states.get("calendar.emails")


async def test_new_emails_together(full: FakeImap, brain: Brain, setup: Setup, later: Any) -> None:
    entry = await setup(options=READ_ALL)
    for minutes, subject in ((0, "Dinner"), (3, "Dinner again")):
        when = NOW + timedelta(minutes=minutes)
        full.add("Sam <sam@home.example>", subject, "On Friday?", when=when)
        await later(until=when + timedelta(minutes=2))
    # Another one may follow
    assert brain.count("inbox") == 1
    assert [header.subject for header in _inbox(entry).unread] == ["Dinner again", "Dinner"]
    await later(minutes=7)
    assert brain.count("inbox") == 2
    assert len(emails_of(brain.last("inbox"))) == 2
    assert not _inbox(entry).waiting


async def test_what_was_booked_long_ago(mailbox: FakeImap, brain: Brain, setup: Setup) -> None:
    def add(subject: str, text: str, days: int) -> None:
        when = NOW - timedelta(days=days)
        mailbox.add("Fly <hello@fly.example>", subject, text, when=when)

    add("Your booking", "You fly on 24/12/2026 at 17:00.", 40)
    add("Your booking last month", "You flew on 20/11/2026 at 9:00.", 45)
    add("Hello", "See you on 24/12/2026.", 40)
    add("Your order", "Too long ago for 24/12/2026.", 80)
    brain.gists = {"You fly on": DENTIST | {"topic": "trip", "what": "Flight"}}
    entry = await setup(options=READ_ALL)
    # Only the one that is still to come is worth a question
    [read] = emails_of(brain.last("inbox")).values()
    assert "You fly on" in read
    assert _agenda(entry) == [("Flight", "2026-12-24T17:00")]


async def test_a_busy_week(mailbox: FakeImap, brain: Brain, setup: Setup) -> None:
    """The newest emails do not push out the refund that is still to come."""
    refund = "You get your money back on 24/12/2026."
    when = NOW - timedelta(days=5)
    mailbox.add("Shop <hello@shop.example>", "Your refund", refund, when=when)
    for hours in range(33):
        mailbox.add("Sam <sam@home.example>", "Hello", "Hi!", when=NOW - timedelta(hours=hours))
    # Nor do ten orders push out the flight that was booked before them
    for days in range(10):
        when = NOW - timedelta(days=20 + days)
        mailbox.add("Shop <hello@shop.example>", "Your order", "Thank you!", when=when)
    flight = "You fly on 28/12/2026 at 19:35."
    when = NOW - timedelta(days=40)
    mailbox.add("Fly <hello@fly.example>", "Your booking", flight, when=when)
    monday = {"start": "2026-12-28 19:35", "written": "28/12/2026 at 19:35"}
    brain.gists = {
        "Your refund": DENTIST
        | {"topic": "money", "what": "Refund", "start": "2026-12-24", "written": "24/12/2026"},
        "You fly": DENTIST | {"topic": "trip", "what": "Flight"} | monday,
    }
    with patch("custom_components.vigimail.inbox._EARLIER_MAX", 2):
        entry = await setup(options=READ_ALL)
    assert _agenda(entry) == [("Refund", "2026-12-24"), ("Flight", "2026-12-28T19:35")]
    assert len(_inbox(entry).notes) == 34


async def test_moved_then_called_off(
    full: FakeImap, brain: Brain, setup: Setup, later: Any
) -> None:
    entry = await setup(options=READ_ALL)
    clinic = "Smile Clinic <hello@smile.example>"
    full.add(clinic, "A change", "We now see you on 28/12/2026 at 10:00.", when=NOW)
    brain.gists = {
        "A change": DENTIST
        | {"start": "2026-12-28 10:00", "written": "28/12/2026 at 10:00", "replaces": "1"}
    }
    await later(minutes=15)
    assert "1. Dentist: 2026-12-24 17:00" in brain.last("inbox")
    assert _agenda(entry)[1:] == [("Dentist", "2026-12-28T10:00")]
    # The first email gives a day that does not hold anymore
    subjects = [note.subject for note in _inbox(entry).notes]
    assert "Your appointment" not in subjects
    assert "A change" in subjects

    # Nobody else can call it off
    brain.gists = {"called off": {"cancelled": "1", "need": "know"}}
    full.add("Prank <prank@other.example>", "called off", "No dentist.", when=NOW)
    await later(minutes=15)
    assert len(_agenda(entry)) == 2
    full.add(clinic, "It is called off", "We are ill.", when=NOW)
    await later(minutes=15)
    assert _agenda(entry) == [("Parcel", "2026-12-23T14:00")]
    subjects = [note.subject for note in _inbox(entry).notes]
    assert "A change" not in subjects
    assert "It is called off" in subjects


async def test_moved_in_the_meantime(mailbox: FakeImap, brain: Brain, setup: Setup) -> None:
    """The first look finds an appointment, its reminder and its change all at once."""
    clinic, prank = "Smile Clinic <hello@smile.example>", "Prank <prank@other.example>"
    texts = {
        "Confirmed": (clinic, "We see you on 24/12/2026 at 17:00."),
        "Reminder": (clinic, "Do not forget: 24/12/2026 at 17:00."),
        "Prank": (prank, "No dentist."),
        "Moved": (clinic, "We now see you on 28/12/2026 at 10:00."),
        "Reviews": (clinic, "On 29/12/2026 at 9:00, a call."),
        "No call": (clinic, "We will not call you."),
    }
    for hours, (subject, (sender, text)) in enumerate(texts.items()):
        mailbox.add(sender, subject, text, when=NOW - timedelta(hours=9 - hours))
    monday = {"start": "2026-12-28 10:00", "written": "28/12/2026 at 10:00"}
    call = {"what": "Call", "start": "2026-12-29 09:00", "written": "29/12/2026 at 9:00"}
    brain.gists = {
        "Confirmed": DENTIST,
        "Reminder": DENTIST,
        "Prank": MAYA | {"cancelled": "email 1, email 2"},
        "Moved": DENTIST | monday | {"replaces": "email 1"},
        "Reviews": DENTIST | call,
        "No call": MAYA | {"cancelled": "email 5"},
    }
    entry = await setup(options=READ_ALL)
    assert brain.count("inbox") == 1
    assert _agenda(entry) == [("Dentist", "2026-12-28T10:00")]
    assert [note.subject for note in _inbox(entry).notes] == ["Prank", "Moved", "No call"]


async def test_too_late_to_do_it(
    mailbox: FakeImap, brain: Brain, setup: Setup, later: Any, freezer: Any
) -> None:
    texts = {
        "Check-in": {"need": "do", "summary": "Check in for your flight of 22 December."},
        "Bill": {"need": "pay", "summary": "The bill is to be paid before 19 December."},
        "Old bill": {"need": "pay", "summary": "The bill is to be paid before 15 December."},
        "Form": {"need": "do", "summary": "The school wants the form before 24 December."},
        "Flight": {"need": "know", "summary": "You fly on 22 December."},
        "Maya": MAYA,
    }
    for days, subject in enumerate(texts, start=1):
        when = NOW - timedelta(days=days)
        mailbox.add("Alex <alex@other.example>", subject, "See inside.", when=when)
    brain.gists = {subject: MAYA | gist for subject, gist in texts.items()}
    entry = await setup(options=READ_ALL)

    def waiting() -> list[str]:
        return sorted(note.subject for note in _inbox(entry).notes if note.waits)

    # Nobody checks in after the flight, but a bill that is late still has to be paid
    assert waiting() == ["Bill", "Form", "Maya"]
    assert not any(note.is_news for note in _inbox(entry).notes)
    await later(days=2)
    assert waiting() == ["Bill", "Maya"]
    await later(days=2)
    assert waiting() == ["Maya"]


async def test_what_the_ai_makes_up(mailbox: FakeImap, brain: Brain, setup: Setup) -> None:
    mailbox.add("Fly <hello@fly.example>", "Flight", "You fly on 24/12/2026.", when=NOW)
    mailbox.add("Shop <hello@shop.example>", "Order", "Thank you!", when=NOW)
    mailbox.add("Code <hello@code.example>", "Update", "Three parts are too old.", when=NOW)
    plan = "We take €20 on 23/12/2026, 23/01/2027, 23/02/2027 and 23/03/2027."
    mailbox.add("Pay <hello@pay.example>", "Plan", plan, when=NOW)
    brain.gists = {
        # An hour, a date and an amount that the emails do not give
        "Flight": PARCEL | {"start": "2026-12-24 17:00", "written": "24/12/2026"},
        "Order": PARCEL | {"amount": "€12.00", "need": "maybe"},
        # No day at all, so it says today
        "Update": PARCEL | {"start": "2026-12-23", "end": "", "written": "", "need": "do"},
        # Three months are not an event
        "Plan": PARCEL
        | {"what": "Payment", "start": "2026-12-23", "end": "2027-03-23", "written": "23/12/2026"},
    }
    entry = await setup(options=READ_ALL)
    assert _agenda(entry) == [("Payment", "2026-12-23"), ("Parcel", "2026-12-24")]
    assert _inbox(entry).agenda()[0].end is None
    [_, order, _, _] = sorted(_inbox(entry).notes, key=lambda note: note.subject)
    assert order.amount is None
    assert order.need == "know"


async def test_an_ai_that_rambles(full: FakeImap, brain: Brain, setup: Setup) -> None:
    brain.next = [{"emails": []}, {"emails": "all of them"}]
    entry = await setup(options=READ_ALL)
    # Better the subjects than nothing
    assert brain.count("inbox") == 2
    assert [note.summary for note in _inbox(entry).notes] == [
        "Your water bill",
        "Boiler",
        "Your appointment",
        "Your parcel",
    ]
    assert not _inbox(entry).waiting


async def test_an_ai_that_is_down(full: FakeImap, brain: Brain, setup: Setup, later: Any) -> None:
    brain.next = [HomeAssistantError("quota exceeded")]
    entry = await setup(options=READ_ALL)
    assert _inbox(entry).waiting == 4
    await later(seconds=30)
    assert brain.count("inbox") == 1
    await later(minutes=2)
    assert brain.count("inbox") == 2
    assert not _inbox(entry).waiting
    assert len(_inbox(entry).notes) == 4


SPENT = "You exceeded your current quota, limit: 500. Please retry in"


async def test_an_ai_that_has_said_enough(
    full: FakeImap, brain: Brain, setup: Setup, later: Any
) -> None:
    """A free plan stops for the day, and says when it goes on."""
    brain.next = [HomeAssistantError(f"{SPENT} 2h27m4.744542668s.")]
    entry = await setup(options=READ_ALL)
    coordinator = entry.runtime_data
    back = dt_util.utcnow() + timedelta(hours=2, minutes=27, seconds=5)
    assert coordinator.ai_back == back
    assert coordinator.ai_problem == ""
    # Nothing is asked in the meantime, and nothing counts
    await later(hours=2)
    assert (brain.count("inbox"), coordinator.calls_today) == (1, 0)
    assert _inbox(entry).waiting == 4
    await later(minutes=28)
    assert coordinator.ai_back is None
    assert (brain.count("inbox"), coordinator.calls_today) == (2, 2)
    assert len(_inbox(entry).notes) == 4


async def test_an_ai_that_is_back_in_a_moment(full: FakeImap, brain: Brain, setup: Setup) -> None:
    """So many questions in a minute, and no more."""
    refusal = HomeAssistantError("Rate limited")
    # Some integrations keep the rest for the log
    refusal.__cause__ = ValueError("Rate limit reached. Please try again in 20s.")
    brain.next = [refusal]
    with patch("custom_components.vigimail.assistant.asyncio.sleep") as sleep:
        entry = await setup(options=READ_ALL)
    assert 21 in [call.args[0] for call in sleep.await_args_list]
    assert entry.runtime_data.ai_back is None
    assert len(_inbox(entry).notes) == 4


@pytest.mark.parametrize(
    ("said", "seconds"),
    [
        ("Please retry in 7h27m4.744542668s.", 26825),
        ("Please retry in 27.3s.", 28),
        ("Please try again in 7m12s. Visit the site", 433),
        ("Please try again in 1h.", 3601),
        ("Please try again in 120ms.", 0),
        ("Please try again in a moment.", 0),
        ("Error talking to the AI", 0),
    ],
)
def test_when_the_ai_is_back(said: str, seconds: int) -> None:
    enough = _enough(HomeAssistantError(said))
    assert (enough.wait.total_seconds() if enough else 0) == seconds


async def test_a_question_that_gets_lost(
    full: FakeImap, brain: Brain, setup: Setup, later: Any
) -> None:
    """An AI at home gets all the time it needs. A big one answers in some seconds, or never."""
    brain.next = [TimeoutError()]
    entry = await setup(options=READ_ALL)
    assert brain.count("inbox") == 1
    await later(minutes=2)
    assert len(_inbox(entry).notes) == 4


async def test_a_question_that_gets_lost_online(full: FakeImap, brain: Brain, setup: Setup) -> None:
    brain.next = [TimeoutError(), TimeoutError()]
    with patch("custom_components.vigimail.assistant._ONLINE", {"ai_task"}):
        entry = await setup(options=READ_ALL)
        assert brain.count("inbox") == 3
        assert len(_inbox(entry).notes) == 4
        # It may also be slow: the next question gets more time
        assistant = entry.runtime_data.assistant
        assert assistant._patience(entry.runtime_data.ai_entity) > 100


async def test_a_page_opened_too_early(
    hass: HomeAssistant, full: FakeImap, brain: Brain, setup: Setup, later: Any
) -> None:
    busy = HomeAssistantError("503 {'error': 'UNAVAILABLE'}")
    brain.next = [busy] * 9
    entry = await setup(options=READ_ALL)
    coordinator = entry.runtime_data
    # Asked three times in a row, because somebody waits
    assert brain.count("inbox") == 3
    # Nothing is told about a day that is not known yet, nor about an AI that is busy
    assert await coordinator.morning.async_refresh() == ""
    assert not coordinator.morning.written
    assert coordinator.ai_problem == ""
    await later(minutes=2)
    assert coordinator.ai_problem == ""
    await later(minutes=3)
    assert coordinator.ai_problem == "503"
    # A question that was sent back does not count
    assert coordinator.calls_today == 0
    await later(minutes=6)
    assert coordinator.ai_problem == ""
    assert coordinator.morning.text
    assert coordinator.calls_today == 2


async def test_in_the_language_of_the_person(
    hass: HomeAssistant, full: FakeImap, brain: Brain, setup: Setup, later: Any
) -> None:
    """Home Assistant is in English, the person is not."""
    entry = await setup(options={CONF_READ_ALL: True})
    # The page will tell: the person is about to open it
    assert not brain.calls
    entry.runtime_data.async_learn_language("fr-CA")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert "in French (fr-CA)" in brain.last("inbox")
    assert "in French (fr-CA)" in brain.last("morning")
    # The first one who opens it decides
    entry.runtime_data.async_learn_language("de")
    assert entry.options["language"] == "fr-CA"
    _inbox(entry).finish(_inbox(entry).notes[0].mail)

    options = {**entry.options, "language": "nl"}
    hass.config_entries.async_update_entry(entry, options=options)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert "in Dutch (nl)" in brain.last("inbox")
    # What was done stays done
    assert [note.done for note in _inbox(entry).notes] == [True, False, False, False]


async def test_a_page_that_nobody_opens(
    full: FakeImap, brain: Brain, setup: Setup, later: Any
) -> None:
    await setup(options={CONF_READ_ALL: True})
    await later(minutes=9)
    assert not brain.calls
    await later(minutes=2)
    assert "in English (en)" in brain.last("inbox")


@pytest.mark.parametrize(
    ("subject", "text", "hidden"),
    [
        ("Your verification code", "Use 678300 within 10 minutes.", True),
        ("Connexion", "Votre code de sécurité : 678 300. Ne le donnez à personne.", True),
        ("Anmeldung", "Ihr Bestätigungscode lautet 678300, er gilt 10 Minuten.", True),
        ("678300 is your one-time passcode", "Welcome back.", True),
        # The driver asks for it
        ("Your parcel comes today", "Give the one-time password 678300 to the driver.", False),
        # These last: a booking, a door, a year
        ("Your stay in Lyon", "Confirmation code: HM4T2, 6 nights, €4000.", False),
        ("Changes to the access code", "The new code of the building is 6783.", False),
        ("A new security code", "It comes by post in January 2027.", False),
    ],
)
async def test_codes_stay_private(
    mailbox: FakeImap, brain: Brain, setup: Setup, subject: str, text: str, hidden: bool
) -> None:
    mailbox.add("Bank <hello@bank.example>", subject, text, when=NOW)
    entry = await setup(options=READ_ALL)
    assert bool(brain.count("inbox")) is not hidden
    assert len(_inbox(entry).notes) == (0 if hidden else 1)


@pytest.mark.parametrize(
    ("language", "said", "kept"),
    [
        ("en", "Your visit is planned for tomorrow.", "Your visit is planned for December 24."),
        ("fr", "votre colis arrive aujourd'hui.", "Votre colis arrive le 23 décembre."),
        ("fr", "Le garage vous attend demain.", "Le garage vous attend le 24 décembre."),
        ("de", "Dein Paket kommt morgen.", "Dein Paket kommt am 24. Dezember."),
        ("de", "Am Morgen kommt jemand.", "Am Morgen kommt jemand."),
        ("es", "Tu cita es mañana por la mañana.", "Tu cita es el 24 de diciembre por la mañana."),
        ("it", "Il pacco arriva domani.", "Il pacco arriva il 24 dicembre."),
        ("nl", "Je pakket komt morgen.", "Je pakket komt op 24 december."),
    ],
)
async def test_tomorrow_is_not_for_ever(
    full: FakeImap, brain: Brain, setup: Setup, language: str, said: str, kept: str
) -> None:
    brain.gists["Boiler"] = MAYA | {"summary": said}
    full.mails[1].date = NOW
    full.mails[1].message.replace_header("Date", format_datetime(NOW))
    entry = await setup(options=READ_ALL | {"language": language})
    assert kept in [note.summary for note in _inbox(entry).notes]


async def test_the_next_january(mailbox: FakeImap, brain: Brain, setup: Setup) -> None:
    mailbox.add("Clinic <a@clinic.example>", "Visit", "See you on 8 January at 9:30.", when=NOW)
    brain.gists = {"Visit": DENTIST | {"start": "2026-01-08 09:30", "written": "8 January at 9:30"}}
    entry = await setup(options=READ_ALL)
    assert _agenda(entry) == [("Dentist", "2027-01-08T09:30")]


async def test_the_daily_limit(
    hass: HomeAssistant, full: FakeImap, brain: Brain, setup: Setup, later: Any
) -> None:
    # The emails, then the news of the day
    entry = await setup(options=READ_ALL | {"daily_limit": 2})
    full.add("Maya <maya@oak.example>", "Hello", "Are you there?", when=NOW)
    await later(minutes=30)
    assert brain.count("inbox") == 1
    assert _inbox(entry).waiting == 1
    assert ir.async_get(hass).async_get_issue("vigimail", f"daily_limit_{entry.entry_id}")
    await later(until=NOW + timedelta(days=1))
    assert not _inbox(entry).waiting


async def test_after_a_restart(
    hass: HomeAssistant, full: FakeImap, brain: Brain, setup: Setup, later: Any
) -> None:
    entry = await setup(options=READ_ALL)
    _inbox(entry).finish(_inbox(entry).notes[0].mail)
    asked = len(brain.calls)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(brain.calls) == asked
    assert hass.states.get("sensor.emails_waiting_for_me").state == "1"
    assert len(_agenda(entry)) == 2
    # What is over leaves the calendar, and later the memory
    await later(until=NOW + timedelta(days=50))
    assert not _agenda(entry)
    assert not _inbox(entry).notes


async def test_a_date_that_a_watch_knows(full: FakeImap, brain: Brain, setup: Setup) -> None:
    def read(_: str, email: str) -> dict[str, Any]:
        item = {"label": "Appointment at the clinic", "start": DENTIST["start"]}
        item["written"] = DENTIST["written"]
        return {"relevant": True, "items": [item], "summary": "The dentist."}

    brain.read = read
    watch = {
        "name": "Appointments",
        "kind": "dates",
        "instruction": "Put my appointments in the calendar",
        "senders": ["hello@smile.example"],
    }
    entry = await setup(watch, options=READ_ALL)
    assert _agenda(entry) == [
        ("Parcel", "2026-12-23T14:00"),
        ("Appointment at the clinic", "2026-12-24T17:00"),
    ]


async def test_gmail_sorts_the_ads(
    hass: HomeAssistant, brain: Brain, setup: Setup, mailbox: FakeImap
) -> None:
    mailbox.gmail = True
    shop = "Shop <hello@shop.example>"
    mailbox.add(shop, "Your order is here", "Open now", when=NOW, category="promotions")
    mailbox.add(shop, "Your order", "It left.", when=NOW, category="updates", unsubscribe=True)
    mailbox.add(shop, "A new follower", "Sam", when=NOW, category="social")
    await setup(options=READ_ALL)
    [read] = emails_of(brain.last("inbox")).values()
    assert "It left." in read


async def test_an_email_that_cannot_be_opened(
    full: FakeImap, brain: Brain, setup: Setup, later: Any
) -> None:
    entry = await setup(options=READ_ALL)
    full.add("Maya <maya@oak.example>", "Hello", "Are you there?", when=NOW)
    await later(minutes=2)
    full.mails[-1].uid = 9999
    full.mails[-1].message.replace_header("Message-ID", "<another@mail.example>")
    await later(minutes=15)
    assert not _inbox(entry).waiting
    assert brain.count("inbox") == 1


async def test_two_mailboxes(
    hass: HomeAssistant, full: FakeImap, brain: Brain, setup: Setup
) -> None:
    await setup(BILLS, options=READ_ALL)
    other = MockConfigEntry(
        domain="vigimail",
        title="sam@home.example",
        data=hass.config_entries.async_entries("vigimail")[0].data | {"email": "sam@home.example"},
        options=READ_ALL,
    )
    other.add_to_hass(hass)
    assert await hass.config_entries.async_setup(other.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get("calendar.emails").name == "Emails"
    assert hass.states.get("calendar.emails_sam").name == "Emails sam"


def test_dates_are_local() -> None:
    assert datetime.fromisoformat(PARCEL["start"]).hour == 14
