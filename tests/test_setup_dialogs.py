"""The dialogs a person goes through."""

from __future__ import annotations

from datetime import timedelta
import re
from typing import Any
from unittest.mock import patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service
import voluptuous as vol

from custom_components.vigimail.alerts import notify_targets, usual_targets
from custom_components.vigimail.const import DOMAIN
from custom_components.vigimail.discovery import group_headers
from custom_components.vigimail.mailbox import MailHeader
from custom_components.vigimail.providers import (
    BRIDGE,
    GMAIL,
    Server,
    UnsupportedProviderError,
    known_server,
    parse_directory,
    password_style,
)
from homeassistant.config_entries import SOURCE_RECONFIGURE, SOURCE_USER, FlowType
from homeassistant.core import Event, HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er

from .conftest import BILLS, NOW, Setup, bill
from .fake_ai import Brain
from .imap_server import FakeImap
from .pdf import make_pdf

MISSING = {"expect": "month_day", "expect_day": 14, "expect_grace": 4, "expect_days": 40}
SCHEDULE = {"frequency": "asap", "weekday": "0", "month_day": 1, "at": "08:00:00"}
FIND = "custom_components.vigimail.config_flow.async_find_servers"


async def _start(hass: HomeAssistant, email: str, servers: Any) -> dict[str, Any]:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert (result["type"], result["step_id"]) == (FlowResultType.FORM, "user")
    options = (
        {"side_effect": servers} if isinstance(servers, Exception) else {"return_value": servers}
    )
    with patch(FIND, **options):
        return await hass.config_entries.flow.async_configure(result["flow_id"], {"email": email})


async def _next(hass: HomeAssistant, result: dict[str, Any], values: Any) -> dict[str, Any]:
    result = await hass.config_entries.flow.async_configure(result["flow_id"], values)
    await hass.async_block_till_done(wait_background_tasks=True)
    return result


async def test_add_a_mailbox(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, phone: Any
) -> None:
    result = await _start(hass, " Alex@Home.example ", [Server("127.0.0.1", mailbox.port, "none")])
    assert result["step_id"] == "password_other"
    mailbox.username = "Alex@Home.example"

    result = await _next(hass, result, {"password": "wrong"})
    assert result["errors"] == {"base": "invalid_auth"}

    result = await _next(hass, result, {"password": " secret "})
    assert result["step_id"] == "preferences"
    reading, voice, key = result["data_schema"].schema
    assert (reading, voice) == ("reading", "voice")
    # The person has to say what the AI may read
    assert isinstance(reading.default, vol.Undefined)
    notify = result["data_schema"].schema[key]
    # A single phone: no doubt about who to tell
    assert key.default() == ["persistent_notification", "notify.mobile_app_alex"]
    labels = {option["value"]: option["label"] for option in notify.config["options"]}
    assert labels == {
        "persistent_notification": "Home Assistant",
        "notify.mobile_app_alex": "Alex",
    }

    choices = {"voice": True, "notify": ["notify.mobile_app_alex"]}
    result = await _next(hass, result, choices)
    assert result["errors"] == {"reading": "choose_reading"}
    result = await _next(hass, result, choices | {"reading": "watches"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    entry = result["result"]
    assert (entry.options["read_all"], entry.options["voice"]) == (False, True)
    assert entry.title == "Alex@Home.example"
    assert entry.unique_id == "alex@home.example"
    assert entry.data["folder"] == "INBOX"
    assert entry.options["notify"] == ["notify.mobile_app_alex"]

    # The first watch comes right after
    kind, flow_id = result["next_flow"]
    assert kind is FlowType.CONFIG_SUBENTRIES_FLOW
    [flow] = hass.config_entries.subentries.async_progress()
    assert (flow["flow_id"], flow["step_id"]) == (flow_id, "user")

    result = await _start(hass, "alex@home.example", [GMAIL])
    assert result["reason"] == "already_configured"


async def test_a_mailbox_that_is_read(
    hass: HomeAssistant, full: FakeImap, brain: Brain, phone: Any
) -> None:
    result = await _start(hass, full.username, [Server("127.0.0.1", full.port, "none")])
    result = await _next(hass, result, {"password": full.password})
    choices = {"reading": "everything", "voice": False, "notify": ["notify.mobile_app_alex"]}
    result = await _next(hass, result, choices)
    # The page has something to show: no need for a watch right away
    assert result["description"] == "in_menu"
    assert not result.get("next_flow")
    assert not hass.config_entries.subentries.async_progress()
    # It is read when the person opens it, in the language of the page
    assert not brain.calls
    result["result"].runtime_data.async_learn_language("en")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get("sensor.emails_waiting_for_me").state == "2"


async def test_who_to_tell(hass: HomeAssistant, phone: Any) -> None:
    async_mock_service(hass, "notify", "mobile_app_sam_s_tablet")
    async_mock_service(hass, "notify", "telegram_family")
    owner = MockConfigEntry(domain="mobile_app")
    owner.add_to_hass(hass)
    tablet = dr.async_get(hass).async_get_or_create(
        config_entry_id=owner.entry_id, identifiers={("mobile_app", "1")}, name="Sam's tablet"
    )
    entry = er.async_get(hass).async_get_or_create(
        "notify", "mobile_app", "1", device_id=tablet.id, suggested_object_id="sams_tablet"
    )
    hass.states.async_set(entry.entity_id, "unknown", {"friendly_name": "Sam's tablet"})
    hass.states.async_set("notify.doorbell", "unknown", {"friendly_name": "A doorbell"})
    # Phones first, each of them once
    assert list(notify_targets(hass).items()) == [
        ("notify.mobile_app_alex", "Alex"),
        ("notify.mobile_app_sam_s_tablet", "Sam's tablet"),
        ("notify.doorbell", "A doorbell"),
        ("notify.telegram_family", "Telegram family"),
    ]
    # Two phones: the person chooses
    assert usual_targets(hass) == ["persistent_notification"]


async def test_app_password_of_google(hass: HomeAssistant, mailbox: FakeImap) -> None:
    mailbox.password = "abcdefghijklmnop"
    result = await _start(hass, mailbox.username, [GMAIL])
    assert result["step_id"] == "password_google"
    assert result["description_placeholders"]["google_url"].startswith("https://myaccount.google")
    with patch("custom_components.vigimail.config_flow.Mailbox") as client:
        client.return_value.check.return_value = "[Gmail]/All Mail"
        result = await _next(hass, result, {"password": "abcd efgh ijkl mnop"})
    assert client.call_args.kwargs["password"] == "abcdefghijklmnop"
    assert client.call_args.kwargs["host"] == "imap.gmail.com"
    assert result["step_id"] == "preferences"


@pytest.mark.parametrize("problem", ["oauth_only", "no_imap"])
async def test_unsupported_provider(hass: HomeAssistant, problem: str) -> None:
    result = await _start(hass, "a@b.example", UnsupportedProviderError(problem))
    assert result["errors"] == {"email": problem}


@pytest.mark.parametrize("email", ["alex", "alex@home", "alex @home.example", "@home.example"])
async def test_not_an_address(hass: HomeAssistant, email: str) -> None:
    result = await _start(hass, email, [GMAIL])
    assert result["errors"] == {"email": "invalid_email"}


async def test_server_nobody_knows(hass: HomeAssistant, mailbox: FakeImap) -> None:
    guesses = [Server("127.0.0.1", 9), Server("127.0.0.1", 10)]
    result = await _start(hass, mailbox.username, guesses)
    result = await _next(hass, result, {"password": mailbox.password})
    assert result["step_id"] == "server"

    form = {
        "host": "127.0.0.1",
        "port": 9,
        "security": "none",
        "username": mailbox.username,
        "verify_ssl": True,
    }
    result = await _next(hass, result, form)
    assert result["errors"] == {"base": "cannot_connect"}
    result = await _next(hass, result, form | {"port": mailbox.port})
    assert result["step_id"] == "preferences"


async def test_bridge(hass: HomeAssistant) -> None:
    result = await _start(hass, "x@proton.me", [BRIDGE])
    assert result["step_id"] == "server"


def test_providers() -> None:
    assert known_server("gmail.com") is GMAIL
    assert known_server("proton.me") is BRIDGE
    assert known_server("nobody.example") is None
    assert password_style(known_server("icloud.com")) == "apple"
    assert password_style(known_server("yahoo.fr")) == "yahoo"
    for domain, reason in (("hotmail.fr", "oauth_only"), ("tuta.com", "no_imap")):
        with pytest.raises(UnsupportedProviderError, match=reason):
            known_server(domain)
    server = parse_directory(
        """<clientConfig version="1.1"><emailProvider id="b.example">
        <incomingServer type="pop3"><hostname>pop.b.example</hostname><port>995</port>
        <socketType>SSL</socketType></incomingServer>
        <incomingServer type="imap"><hostname>imap.b.example</hostname><port>143</port>
        <socketType>STARTTLS</socketType><username>%EMAILLOCALPART%</username>
        </incomingServer></emailProvider></clientConfig>"""
    )
    assert server == Server("imap.b.example", 143, "starttls", "local")


# --------------------------------------------------------------------------------- watches


async def _watch(hass: HomeAssistant, entry: Any, **context: Any) -> dict[str, Any]:
    return await hass.config_entries.subentries.async_init(
        (entry.entry_id, "watch"), context={"source": SOURCE_USER, **context}
    )


async def _go(hass: HomeAssistant, result: dict[str, Any], values: Any = None) -> dict[str, Any]:
    """Answer a step, and wait for the end of the search."""
    flow_id = result["flow_id"]
    result = await hass.config_entries.subentries.async_configure(flow_id, values)
    while result["type"] is FlowResultType.SHOW_PROGRESS:
        await hass.async_block_till_done(wait_background_tasks=True)
        result = await hass.config_entries.subentries.async_configure(flow_id)
    return result


async def test_one_sentence_is_enough(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup
) -> None:
    for months in range(1, 7):
        bill(mailbox, "45,20 €", NOW - timedelta(days=9) - timedelta(days=30.4 * months), months)
    mailbox.add("Kilowatt & Co <news@kilowatt.example>", "Discover *our* offers", when=NOW)
    entry = await setup()
    brain.groups = "1"
    result = await _watch(hass, entry)
    assert (result["type"], result["step_id"]) == (FlowResultType.FORM, "user")

    result = await _go(hass, result, {"instruction": "  "})
    assert result["errors"] == {"instruction": "too_short"}

    result = await _go(hass, result, {"instruction": "Tell me when my electricity bill goes up"})
    assert (result["type"], result["step_id"]) == (FlowResultType.MENU, "review")
    assert result["menu_options"] == ["save", "adjust", "rephrase"]
    shown = result["description_placeholders"]
    assert shown["name"] == "Electricity"
    assert "Kilowatt & Co · Your bill of November 2026" in shown["emails"]
    assert "and 2 more" in shown["emails"]
    assert "**€45.20**" in shown["reading"]
    assert "expected around day 14" in shown["plan"]
    assert "Read by: Test AI" in shown["reading"]

    result = await _go(hass, result, {"next_step_id": "save"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done(wait_background_tasks=True)
    [subentry] = entry.subentries.values()
    assert subentry.title == "Electricity"
    assert subentry.data["senders"] == ["billing@kilowatt.example"]
    assert subentry.data["subjects"] == ["Your bill of"]
    assert subentry.data["expect_day"] == 14
    assert hass.states.get("sensor.electricity").state == "45.2"
    # Three emails to learn from: the one shown in the dialog is not read a second time
    assert brain.readings == 3


async def test_the_language_of_the_request(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    later: Any,
    alerts: list[Event],
) -> None:
    """Home Assistant speaks English here, and the person writes in French."""
    bill(mailbox, "45,20 €", NOW - timedelta(days=9))
    entry = await setup()
    brain.understanding |= {"language": "French", "name": "Électricité"}
    result = await _watch(hass, entry)
    result = await _go(hass, result, {"instruction": "Préviens-moi si ma facture change"})
    shown = result["description_placeholders"]
    assert "Je vous préviens quand la valeur change." in shown["plan"]
    assert "**45,20 €**" in shown["reading"]
    assert "sentence in French (fr)" in brain.calls[-1][1]

    result = await _go(hass, result, {"next_step_id": "save"})
    assert result["data"]["language"] == "fr"
    await hass.async_block_till_done(wait_background_tasks=True)
    bill(mailbox, "52,10 €", NOW)
    await later(minutes=16)
    assert alerts[0].data["message"] == (
        "45,20\N{NO-BREAK SPACE}€ → 52,10\N{NO-BREAK SPACE}€ (+15\N{NO-BREAK SPACE}%)"
    )


async def test_emails_from_anybody(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup, later: Any
) -> None:
    """The next free trial comes from a company nobody has heard of."""

    def read(_: str, email: str) -> dict[str, Any]:
        written = re.search(r"until (\S+)\.", email)[1]
        item = {"label": "Trial ends", "start": written, "written": written}
        return {"relevant": True, "items": [item], "summary": "A free trial."}

    brain.read = read
    brain.understanding = {
        "name": "Free trials",
        "kind": "dates",
        "search_words": "Popcorn TV, trial",
        "anyone": True,
        "phrases": "free trial, période d'essai, subscription, no",
    }
    for days in range(4):
        newsletter = "Hello! Manage your subscription."
        mailbox.add("Shop <a@shop.example>", "Hi", newsletter, when=NOW - timedelta(days=days))
    text = "Your free trial runs until 2027-01-15."
    mailbox.add("Popcorn TV <a@popcorntv.example>", "Hi", text, when=NOW - timedelta(days=3))
    mailbox.add("Popcorn TV <a@popcorntv.example>", "New films", "Until 2027-01-02.", when=NOW)
    entry = await setup()
    result = await _watch(hass, entry)
    # Every newsletter speaks of a subscription: this word is left out
    with patch("custom_components.vigimail.discovery._COMMON_WORD", 3):
        result = await _go(hass, result, {"instruction": "Remind me before my free trials end"})
    assert [name for name, _ in brain.calls] == ["setup", "reading"]
    shown = result["description_placeholders"]["emails"]
    assert "Popcorn TV · Hi" in shown
    assert "New films" not in shown
    assert "I look for these words: free trial, période d'essai" in shown

    result = await _go(hass, result, {"next_step_id": "save"})
    assert result["data"]["keywords"] == ["free trial", "période d'essai"]
    assert result["data"]["senders"] == []
    await hass.async_block_till_done(wait_background_tasks=True)
    text = "Votre p\u00e9riode d\u2019essai : until 2027-01-10."
    mailbox.add("Cloud <a@cloud.example>", "Bienvenue", text, when=NOW)
    mailbox.add("Shop <news@shop.example>", "Sale", "Ends soon: until 2027-01-01.", when=NOW)
    await later(minutes=16)
    # The one of the dialog is not read twice, and the advertisement never is
    assert brain.readings == 2
    upcoming = hass.states.get("sensor.free_trials_next_date").attributes["upcoming"]
    assert [item["start"] for item in upcoming] == ["2027-01-10", "2027-01-15"]


async def test_words_nobody_sees(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup
) -> None:
    """The server finds the words in the code of a newsletter: the example is further down."""
    brain.understanding = {
        "name": "Prices",
        "kind": "event",
        "search_words": "price",
        "anyone": True,
        "phrases": "price increase",
    }
    hidden = '<p>Sale!</p><p style="display:none">price increase</p>'
    for days in range(5):
        when = NOW - timedelta(days=days)
        mailbox.add("Shop <a@shop.example>", "Sale", "Sale!", when=when, html=hidden)
    announced = "A price increase is coming in January."
    for days in range(6, 12):
        mailbox.add("TV <a@tv.example>", "News", announced, when=NOW - timedelta(days=days))
    brain.read = lambda *_: {"match": True, "quote": announced, "summary": "Prices go up."}
    entry = await setup()
    result = await _watch(hass, entry)
    result = await _go(hass, result, {"instruction": "Tell me when a price increase is announced"})
    assert "Prices go up." in result["description_placeholders"]["reading"]
    assert brain.readings == 1

    # Never more than three requests for an example
    brain.read = lambda *_: {"relevant": True, "items": [], "summary": "No date."}
    brain.understanding["kind"] = "dates"
    result = await _watch(hass, entry)
    await _go(hass, result, {"instruction": "Remind me before a price increase"})
    assert brain.readings == 4


async def test_dates_for_the_home_alone(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup
) -> None:
    """A delivery slot needs no reminder: the calendar is enough."""
    brain.understanding = {
        "name": "Groceries",
        "kind": "dates",
        "search_words": "greengrocer",
        "remind": False,
    }
    brain.read = lambda *_: {
        "relevant": True,
        "items": [
            {
                "label": "Grocery delivery",
                "start": "2026-12-24 18:00",
                "end": "2026-12-24 20:00",
                "written": "Thursday 24 December between 6 and 8 pm",
            }
        ],
        "summary": "Your groceries come on Thursday evening.",
    }
    mailbox.add(
        "Green Grocer <orders@greengrocer.example>",
        "Order confirmed",
        "We deliver on Thursday 24 December between 6 and 8 pm.",
        when=NOW,
    )
    entry = await setup()
    result = await _watch(hass, entry)
    result = await _go(hass, result, {"instruction": "Put my groceries in the calendar"})
    shown = result["description_placeholders"]
    assert shown["plan"] == "I put the dates and the hours in a calendar, for you and your home."
    assert "Grocery delivery: **December 24, 18:00–20:00**" in shown["reading"]
    result = await _go(hass, result, {"next_step_id": "save"})
    assert result["data"]["remind_days"] == []


@pytest.mark.parametrize(
    ("match", "verdict"),
    [(True, "This one would have raised an alert."), (False, "This one is not worth an alert.")],
)
async def test_would_it_have_told_me(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    match: bool,
    verdict: str,
) -> None:
    brain.understanding |= {"kind": "event", "name": "Parcels"}
    brain.read = lambda *_: {"match": match, "quote": "It is late.", "summary": "A parcel."}
    mailbox.add("Pigeon <a@pigeon.example>", "Your bill, electricity", "It is late.", when=NOW)
    entry = await setup()
    result = await _watch(hass, entry)
    result = await _go(hass, result, {"instruction": "Tell me if a parcel is late"})
    assert verdict in result["description_placeholders"]["reading"]


async def test_the_amount_is_in_the_attachment(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup
) -> None:
    mailbox.add(
        "Kilowatt <billing@kilowatt.example>",
        "Your bill",
        "Your bill is attached.",
        when=NOW - timedelta(days=9),
        attachment=("bill.pdf", make_pdf("Total $87.15")),
    )
    entry = await setup()
    result = await _watch(hass, entry)
    result = await _go(hass, result, {"instruction": "Tell me about my electricity bill"})
    shown = result["description_placeholders"]
    assert "I also read the PDF attachments." in shown["plan"]
    assert "**$87.15**" in shown["reading"]
    result = await _go(hass, result, {"next_step_id": "save"})
    assert result["data"]["read_pdf"] is True
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get("sensor.electricity").state == "87.15"


async def test_no_value_in_the_emails(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup
) -> None:
    text = "Your bill is ready. Log in to see it."
    mailbox.add("Kilowatt <billing@kilowatt.example>", "Your bill", text, when=NOW)
    entry = await setup()
    result = await _watch(hass, entry)
    result = await _go(hass, result, {"instruction": "Tell me about my electricity bill"})
    shown = result["description_placeholders"]
    assert "I found no value in this email." in shown["reading"]
    assert "PDF" not in shown["plan"]


async def test_no_email_yet(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup
) -> None:
    entry = await setup()
    result = await _watch(hass, entry)
    result = await _go(hass, result, {"instruction": "Tell me about my electricity bill"})
    assert result["step_id"] == "review_empty"
    assert "kilowatt, electricity, bill" in result["description_placeholders"]["emails"]

    result = await _go(hass, result, {"next_step_id": "rephrase"})
    assert result["step_id"] == "user"
    result = await _go(hass, result, {"instruction": "Tell me about my electricity bill"})
    result = await _go(hass, result, {"next_step_id": "save"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["keywords"] == ["kilowatt", "electricity", "bill"]


async def test_the_ai_does_not_answer(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup
) -> None:
    entry = await setup()
    result = await _watch(hass, entry)
    brain.next = [HomeAssistantError("Quota exceeded")]
    result = await _go(hass, result, {"instruction": "Tell me about my electricity bill"})
    assert (result["step_id"], result["errors"]) == ("user", {"base": "ai_down"})
    # Something else than an answer: asked again, but not forever
    brain.next = ["Sorry, I cannot do that", HomeAssistantError("Reason: MAX_TOKENS"), "No"]
    result = await _go(hass, result, {"instruction": "Tell me about my electricity bill"})
    assert (result["step_id"], result["errors"]) == ("user", {"base": "ai_unclear"})
    assert len(brain.calls) == 4
    mailbox.offline = True
    result = await _go(hass, result, {"instruction": "Tell me about my electricity bill"})
    assert (result["step_id"], result["errors"]) == ("user", {"base": "cannot_connect"})
    mailbox.offline = False
    brain.next = [HomeAssistantError("Error with structured response")]
    result = await _go(hass, result, {"instruction": "Tell me about my electricity bill"})
    assert result["step_id"] == "review_empty"


@pytest.mark.parametrize(
    "problem", [TimeoutError(), HomeAssistantError('{"code": 503, "message": "High demand"}')]
)
async def test_a_busy_ai_gets_other_chances(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup, problem: Exception
) -> None:
    entry = await setup()
    result = await _watch(hass, entry)
    brain.next = [problem, problem]
    result = await _go(hass, result, {"instruction": "Tell me about my electricity bill"})
    assert result["step_id"] == "review_empty"
    assert len(brain.calls) == 3
    # Three times in a row: better tell than wait
    result = await _go(hass, result, {"next_step_id": "rephrase"})
    brain.next = [problem, problem, problem]
    result = await _go(hass, result, {"instruction": "Tell me about my electricity bill"})
    assert result["errors"] == {"base": "ai_down"}


def test_emails_worth_showing_to_the_ai() -> None:
    def email(sender: str, subject: str, days: int) -> MailHeader:
        when = NOW - timedelta(days=days)
        return MailHeader(0, f"<{subject}{days}>", when, sender, "", subject)

    headers = [
        *(
            email("news@shop.example", f"Insurance offers no. {week}", week * 7)
            for week in range(9)
        ),
        *(email("billing@kilowatt.example", "Your bill", month * 30) for month in range(3)),
        email("contracts@assured.example", "Your car insurance renewal", 300),
    ]
    subjects = [group.subject for group in group_headers(headers, ["car insurance", "renewal"])]
    # Once a year, and yet before the advertisements of every week
    assert subjects == ["Your car insurance renewal", "Insurance offers no. 0", "Your bill"]
    assert group_headers(headers)[0].count == 9


async def test_adjust(hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup) -> None:
    bill(mailbox, "45,20 €", NOW - timedelta(days=9))
    entry = await setup()
    brain.understanding |= {"kind": "event"}
    result = await _watch(hass, entry)
    result = await _go(hass, result, {"instruction": "Tell me about my electricity bill"})
    assert result["step_id"] == "review"
    result = await _go(hass, result, {"next_step_id": "adjust"})
    assert result["step_id"] == "adjust"

    form = {
        "name": "Power",
        "kind": "change",
        "instruction": "The total of my electricity bill",
        "senders": ["kilowatt.example", " "],
        "subjects": [],
        "exclude": ["survey"],
        "read_pdf": False,
    }
    result = await _go(hass, result, form | {"senders": []})
    assert result["errors"] == {"base": "no_filter"}
    result = await _go(hass, result, form)
    assert result["step_id"] == "details"
    result = await _go(
        hass,
        result,
        {
            "min_change": 5,
            "only_increase": True,
            "missing": MISSING,
            "schedule": SCHEDULE | {"frequency": "weekly", "weekday": "5", "at": "18:30:00"},
        },
    )
    assert result["step_id"] == "review"
    plan = result["description_placeholders"]["plan"]
    assert "when the value goes up by 5% or more." in plan
    assert "Emails are read once a week." in plan
    result = await _go(hass, result, {"next_step_id": "save"})
    assert result["title"] == "Power"
    await hass.async_block_till_done(wait_background_tasks=True)
    config = next(iter(entry.runtime_data.watches.values())).config
    assert (config.weekday, config.at, config.senders) == (5, "18:30:00", ["kilowatt.example"])


async def test_without_an_ai(hass: HomeAssistant, mailbox: FakeImap, setup: Setup) -> None:
    mailbox.add("Backup <nas@home.example>", "Backup finished", when=NOW - timedelta(days=1))
    entry = await setup()
    result = await _watch(hass, entry)
    assert (result["type"], result["step_id"]) == (FlowResultType.MENU, "no_ai")
    assert "google_generative_ai" in result["description_placeholders"]["gemini_url"]
    result = await _go(hass, result, {"next_step_id": "manual"})
    assert result["step_id"] == "adjust"
    form = {
        "name": "Backup",
        "kind": "absence",
        "senders": ["nas@home.example"],
        "read_pdf": False,
    }
    result = await _go(hass, result, form)
    result = await _go(
        hass,
        result,
        {
            "missing": MISSING | {"expect": "silence", "expect_days": 2},
            "schedule": {"at": "08:00:00"},
        },
    )
    assert result["step_id"] == "review"
    assert "after 2 days without an email" in result["description_placeholders"]["plan"]
    result = await _go(hass, result, {"next_step_id": "save"})
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_change_a_watch(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup
) -> None:
    bill(mailbox, "45,20 €", NOW - timedelta(days=9))
    entry = await setup(BILLS)
    result = await _watch(hass, entry, source=SOURCE_RECONFIGURE, subentry_id="watch0")
    assert result["step_id"] == "adjust"
    result = await _go(hass, result, BILLS | {"name": "Power", "read_pdf": False})
    result = await _go(
        hass,
        result,
        {
            "min_change": 0,
            "only_increase": False,
            "missing": MISSING | {"expect": "never"},
            "schedule": SCHEDULE,
        },
    )
    assert result["menu_options"] == ["save", "adjust"]
    result = await _go(hass, result, {"next_step_id": "save"})
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.subentries["watch0"].title == "Power"
    # What was learned is kept: only the name changed
    assert hass.states.get("sensor.electricity").state == "45.2"


@pytest.mark.parametrize(
    ("kind", "fields"),
    [
        ("event", set()),
        ("dates", {"remind_days"}),
        ("total", {"period", "limit", "summary"}),
    ],
)
async def test_details_of_each_kind(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    kind: str,
    fields: set[str],
) -> None:
    entry = await setup(BILLS)
    result = await _watch(hass, entry, source=SOURCE_RECONFIGURE, subentry_id="watch0")
    result = await _go(hass, result, BILLS | {"kind": kind, "read_pdf": False})
    assert result["step_id"] == "details"
    schema = result["data_schema"].schema
    assert {str(key) for key in schema} == fields | {"schedule", "language"}
    assert schema["schedule"].options["collapsed"] is (kind != "event")
    values = {str(key): key.default() for key in schema if key != "schedule"}
    assert values["language"] == "en"
    result = await _go(hass, result, values | {"schedule": SCHEDULE, "language": "de"})
    assert result["step_id"] == "review_empty"
    assert "Ich" in result["description_placeholders"]["plan"]


async def test_mailbox_out_of_reach(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup
) -> None:
    entry = await setup(BILLS)
    await hass.config_entries.async_unload(entry.entry_id)
    result = await _watch(hass, entry)
    assert result["reason"] == "mailbox_not_ready"
    result = await _watch(hass, entry, source=SOURCE_RECONFIGURE, subentry_id="watch0")
    assert result["reason"] == "mailbox_not_ready"


async def test_settings(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup, phone: Any
) -> None:
    entry = await setup(BILLS)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "reading": "watches",
            "voice": True,
            "notify": ["notify.mobile_app_alex"],
            "ai_entity": "ai_task.test_ai",
            "daily_limit": 5,
            "poll_minutes": 60,
            "mask_private": False,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.runtime_data.daily_limit == 5
    assert entry.runtime_data.update_interval == timedelta(hours=1)
    assert entry.runtime_data.ai_entity == "ai_task.test_ai"
