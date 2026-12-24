"""What each kind of watch does, from the email to the phone."""

from __future__ import annotations

from datetime import datetime, timedelta
import re
from typing import Any

import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed, async_mock_service

from custom_components.vigimail.const import DOMAIN
from custom_components.vigimail.coordinator import _label_key
from homeassistant.core import Event, HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.setup import async_setup_component

from .conftest import BILLS, NOW, Setup, bill
from .fake_ai import Brain
from .imap_server import FakeImap

PARIS = NOW.tzinfo


def _at(
    year: int, month: int, day: int, hour: int = 9, minute: int = 0, second: int = 0
) -> datetime:
    return datetime(year, month, day, hour, minute, second, tzinfo=PARIS)


def _past_bills(mailbox: FakeImap, amount: str = "45,20 €", count: int = 5) -> None:
    for months in range(count, 0, -1):
        bill(mailbox, amount, _at(2026, 12 - months, 14), 10 - months)


# --------------------------------------------------------------------------------- change


async def test_a_bill_that_changes(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    later: Any,
    phone: list[ServiceCall],
    alerts: list[Event],
) -> None:
    _past_bills(mailbox)
    await setup(BILLS)

    # The current situation is learned without a word
    assert not alerts
    state = hass.states.get("sensor.electricity")
    assert state.state == "45.2"
    assert state.attributes["unit_of_measurement"] == "EUR"
    assert state.attributes["device_class"] == "monetary"
    assert hass.states.get("binary_sensor.electricity_alert").state == "off"
    read = brain.readings
    assert read <= 3

    # The same amount again: nothing to say, and no need for the AI
    bill(mailbox, "45,20 €", _at(2027, 1, 14), 11)
    await later(until=_at(2027, 1, 14, 10))
    assert not alerts
    assert brain.readings == read

    bill(mailbox, "52,90 €", _at(2027, 2, 14), 12)
    await later(until=_at(2027, 2, 14, 10))
    [alert] = alerts
    assert alert.data["type"] == "changed"
    assert alert.data["message"].replace("\xa0", " ") == "€45.20 → €52.90 (+17%)"
    assert (alert.data["old_value"], alert.data["new_value"]) == (45.2, 52.9)
    [call] = phone
    assert call.data["title"] == "Electricity"
    assert "€52.90" in call.data["message"]
    assert "Your bill of February 2027" in call.data["message"]
    assert hass.states.get("sensor.electricity").state == "52.9"
    assert hass.states.get("sensor.electricity").attributes["previous"] == "€45.20"
    assert hass.states.get("binary_sensor.electricity_alert").state == "on"
    assert hass.states.get("event.electricity_last_alert").attributes["event_type"] == "changed"

    # The button of the notification dismisses the alert
    hass.bus.async_fire(
        "mobile_app_notification_action",
        {"action": call.data["data"]["actions"][0]["action"]},
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get("binary_sensor.electricity_alert").state == "off"
    assert phone[-1].data["message"] == "clear_notification"
    assert phone[-1].data["data"]["tag"] == call.data["data"]["tag"]


async def test_the_same_email_twice(
    mailbox: FakeImap, brain: Brain, setup: Setup, later: Any, alerts: list[Event]
) -> None:
    _past_bills(mailbox)
    await setup(BILLS)
    bill(mailbox, "52,90 €", _at(2026, 12, 23, 10), 12)
    bill(mailbox, "52,90 €", _at(2026, 12, 23, 10), 12)
    await later(minutes=90)
    assert len(alerts) == 1


async def test_small_steps_add_up(
    mailbox: FakeImap, brain: Brain, setup: Setup, later: Any, alerts: list[Event]
) -> None:
    _past_bills(mailbox, "100,00 €")
    await setup(BILLS | {"min_change": 10})
    for number, amount in enumerate(("104,00 €", "108,00 €"), start=1):
        bill(mailbox, amount, _at(2027, number, 14), number)
        await later(until=_at(2027, number, 14, 10))
    assert not alerts
    bill(mailbox, "112,00 €", _at(2027, 3, 14), 3)
    await later(until=_at(2027, 3, 14, 10))
    [alert] = alerts
    assert alert.data["message"].replace("\xa0", " ") == "€100.00 → €112.00 (+12%)"


async def test_only_increases(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    later: Any,
    alerts: list[Event],
) -> None:
    _past_bills(mailbox)
    await setup(BILLS | {"only_increase": True})
    bill(mailbox, "39,00 €", _at(2027, 1, 14), 1)
    await later(until=_at(2027, 1, 14, 10))
    assert not alerts
    assert hass.states.get("sensor.electricity").state == "39.0"
    bill(mailbox, "45,20 €", _at(2027, 2, 14), 2)
    await later(until=_at(2027, 2, 14, 10))
    assert alerts[0].data["message"].replace("\xa0", " ") == "€39.00 → €45.20 (+16%)"


def _phone_bill(box: FakeImap, line: str, amount: str, when: datetime) -> None:
    box.add(
        "Moon Mobile <bills@moonmobile.example>",
        "Your phone bill",
        f"Hello Alex,\nYour bill for line {line} is ready.\nThe total is {amount}, "
        f"taken on {when:%d/%m/%Y}.",
        when=when,
    )


async def test_several_contracts_in_one_watch(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    later: Any,
    alerts: list[Event],
) -> None:
    lines = {"0100000001": "0,99 €", "0100000002": "1,99 €", "0900000003": "23,99 €"}
    for month in (11, 12):
        for day, (line, amount) in enumerate(lines.items(), start=10):
            _phone_bill(mailbox, line, amount, _at(2026, month, day))
    await setup(
        {
            "name": "Phones",
            "kind": "change",
            "instruction": "Tell me when a phone line changes price",
            "senders": ["moonmobile.example"],
        }
    )
    assert hass.states.get("sensor.phones_0100000001").state == "0.99"
    assert hass.states.get("sensor.phones_0900000003").state == "23.99"

    _phone_bill(mailbox, "0100000001", "19,99 €", _at(2027, 1, 10))
    _phone_bill(mailbox, "0100000002", "1,99 €", _at(2027, 1, 11))
    await later(until=_at(2027, 1, 12))
    [alert] = alerts
    assert alert.data["message"].startswith("0100000001: €0.99 → €19.99")
    assert hass.states.get("sensor.phones_0100000001").state == "19.99"
    assert hass.states.get("sensor.phones_0100000002").state == "1.99"

    # A line nobody knew yet
    _phone_bill(mailbox, "0700000009", "9,99 €", _at(2027, 1, 13))
    await later(until=_at(2027, 1, 14))
    assert alerts[1].data["type"] == "new_item"
    assert alerts[1].data["message"] == "0700000009: New: €9.99"
    assert hass.states.get("sensor.phones_0700000009").state == "9.99"


async def test_a_contract_named_in_several_ways(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    later: Any,
    alerts: list[Event],
) -> None:
    """The AI adds words around the numbers, and does not always add the same ones."""
    names = ["Mobile line {}", "{}", "Line {}, December 2026", "Amount for {}"]

    def read(_: str, email: str) -> dict[str, Any]:
        line, amount = re.search(r"line (\d+).* is (\S+ €)", email, re.DOTALL).groups()
        item = {"label": names[brain.readings % len(names)].format(line), "value": amount}
        return {"relevant": True, "items": [item], "summary": "A bill."}

    brain.read = read
    lines = {"0100000001": "0,99 €", "0100000002": "1,99 €"}
    for month in (11, 12):
        for day, (line, amount) in enumerate(lines.items(), start=10):
            _phone_bill(mailbox, line, amount, _at(2026, month, day))
    await setup(
        {
            "name": "Phones",
            "kind": "change",
            "instruction": "Tell me when a phone line changes price",
            "senders": ["moonmobile.example"],
        }
    )
    values = [
        state.state
        for state in hass.states.async_all("sensor")
        if state.attributes.get("unit_of_measurement") == "EUR"
    ]
    assert sorted(values) == ["0.99", "1.99"]
    readings = brain.readings

    for day, (line, amount) in enumerate(lines.items(), start=10):
        _phone_bill(mailbox, line, amount, _at(2027, 1, day))
    await later(until=_at(2027, 1, 12))
    assert not alerts
    # What was learned reads each line under its own number
    assert brain.readings == readings

    _phone_bill(mailbox, "0100000002", "9,99 €", _at(2027, 2, 11))
    await later(until=_at(2027, 2, 12))
    [alert] = alerts
    assert "0100000002" in alert.data["message"]
    assert "€1.99 → €9.99" in alert.data["message"]


async def test_several_amounts_for_the_same_contract(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    later: Any,
    alerts: list[Event],
) -> None:
    amounts = {"Plan 1000200030": "10,00 €", "Extras 1000200030": "2,50 €"}
    brain.read = lambda *_: {
        "relevant": True,
        "items": [{"label": label, "value": value} for label, value in amounts.items()],
        "summary": "A bill.",
    }
    text = "Contract 1000200030. Plan 10,00 €. Extras 2,50 €."
    mailbox.add("Kilowatt <billing@kilowatt.example>", "Your bill", text, when=_at(2026, 12, 14))
    await setup(BILLS)
    mailbox.add("Kilowatt <billing@kilowatt.example>", "Your bill", text, when=_at(2027, 1, 14))
    await later(until=_at(2027, 1, 15))
    assert not alerts
    amounts["Extras 1000200030"] = "7,50 €"
    text = text.replace("2,50", "7,50")
    mailbox.add("Kilowatt <billing@kilowatt.example>", "Your bill", text, when=_at(2027, 2, 14))
    await later(until=_at(2027, 2, 15))
    [alert] = alerts
    assert alert.data["message"].startswith("Extras 1000200030: €2.50 → €7.50")


@pytest.mark.parametrize(
    ("label", "key"),
    [
        ("01 00 00 00 02", "0100000002"),
        ("Line 01.00.00.00.02", "0100000002"),
        ("Bill of 05/01/2027", "billof"),
        ("Rent 2027", "rent"),
        ("Rent 12/2026", "rent"),
        ("Loyer (décembre 2026)", "loyer"),
        ("Card 1234", "1234"),
        ("December 2026", "value"),
        ("Électricité", "electricite"),
    ],
)
def test_what_a_value_is_about(label: str, key: str) -> None:
    assert _label_key(label) == key


async def test_a_text_that_changes(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    later: Any,
    alerts: list[Event],
) -> None:
    def read(_request: str, email: str) -> dict[str, Any]:
        value = email.rsplit("Status: ", 1)[1].splitlines()[0]
        return {"relevant": True, "items": [{"label": "Permit", "value": value}], "summary": "-"}

    brain.read = read
    sender, subject = "City <no-reply@city.example>", "Your permit"
    mailbox.add(sender, subject, "Status: Received", when=_at(2026, 12, 1))
    await setup(
        {
            "name": "Building permit",
            "kind": "change",
            "instruction": "Tell me when my permit moves forward",
            "senders": ["city.example"],
        }
    )
    assert hass.states.get("sensor.building_permit").state == "Received"
    mailbox.add(sender, subject, "Status: Accepted", when=_at(2026, 12, 24))
    await later(until=_at(2026, 12, 24, 10))
    assert alerts[0].data["message"] == "“Received” is now “Accepted”"


async def test_a_sender_that_stops_giving_the_value(
    mailbox: FakeImap, brain: Brain, setup: Setup, later: Any, alerts: list[Event]
) -> None:
    _past_bills(mailbox)
    await setup(BILLS)
    mailbox.add(
        "Kilowatt & Co <billing@kilowatt.example>",
        "Your bill of January 2027",
        "Your bill is ready. Sign in to see how much it is.",
        when=_at(2027, 1, 14),
    )
    await later(until=_at(2027, 1, 14, 10))
    assert [alert.data["type"] for alert in alerts] == ["unreadable"]


async def test_bill_that_does_not_come(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    later: Any,
    alerts: list[Event],
) -> None:
    _past_bills(mailbox)
    bill(mailbox, "45,20 €", _at(2026, 12, 14), 10)
    await setup(BILLS | {"expect": "month_day", "expect_day": 14, "expect_grace": 5})
    await later(until=_at(2027, 1, 20, 7, 59))
    assert not alerts
    await later(until=_at(2027, 1, 20, 8, 1))
    [alert] = alerts
    assert alert.data["type"] == "missing"
    assert alert.data["message"] == (
        "The email expected around January 14 has not arrived. "
        "The last one came on December 14, 2026."
    )
    await later(days=3)
    assert len(alerts) == 1

    # It comes at last: the alert is over
    bill(mailbox, "45,20 €", _at(2027, 1, 24), 11)
    await later(until=_at(2027, 1, 24, 10))
    assert hass.states.get("binary_sensor.electricity_alert").state == "off"
    await later(until=_at(2027, 2, 19, 10))
    assert len(alerts) == 1


async def test_reading_once_a_month(
    mailbox: FakeImap, brain: Brain, setup: Setup, later: Any, alerts: list[Event]
) -> None:
    _past_bills(mailbox)
    await setup(BILLS | {"frequency": "monthly", "month_day": 20, "at": "18:30:00"})
    bill(mailbox, "52,90 €", _at(2027, 1, 14), 11)
    await later(until=_at(2027, 1, 15))
    await later(until=_at(2027, 1, 20, 18, 29))
    assert not alerts
    await later(until=_at(2027, 1, 20, 18, 31))
    assert len(alerts) == 1


async def test_a_price_per_kwh(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    later: Any,
    alerts: list[Event],
) -> None:
    """The energy dashboard takes this sensor as the price."""

    def price(written: str, text: str, when: datetime) -> None:
        item = {"label": "Price", "value": written}
        brain.read = lambda *_: {"relevant": True, "items": [item], "summary": "A price."}
        mailbox.add("Kilowatt <info@kilowatt.example>", "Your price", text, when=when)

    price("0,2016 €/kWh", "Prix : 0,2016 €/kWh toutes taxes comprises.", _at(2026, 8, 1))
    await setup({**BILLS, "name": "Price", "senders": ["kilowatt.example"], "subjects": []})
    text = "Votre prix passe de 0,2016 € à 0,1952 € TTC le kWh. Abonnement : 12,44 € par mois."
    price("0,1952 € TTC", text, _at(2026, 12, 23, 10))
    await later(hours=2)
    state = hass.states.get("sensor.price")
    assert (state.state, state.attributes["unit_of_measurement"]) == ("0.1952", "EUR/kWh")
    assert alerts[0].data["message"] == "€0.2016/kWh → €0.1952/kWh (-3.2%)"


# ---------------------------------------------------------------------------------- event

PARCELS = {
    "name": "Late parcel",
    "kind": "event",
    "instruction": "Tell me when a parcel is late",
    "senders": ["parcelpigeon.example"],
}


def _event(sentence: str | None, summary: str = "Your parcel will be two days late.") -> Any:
    def read(_request: str, email: str) -> dict[str, Any]:
        if sentence is None or "late" not in email:
            return {"news": "no", "quote": "", "summary": summary}
        return {"news": "yes", "quote": sentence, "summary": summary}

    return read


async def test_an_announcement(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    later: Any,
    alerts: list[Event],
) -> None:
    brain.read = _event("Sorry, your parcel is running late.")
    mailbox.add("Parcel Pigeon <hi@parcelpigeon.example>", "Oops", "Your parcel is running late.")
    await setup(PARCELS)
    # News from before the watch only tell where things stand
    assert not alerts

    mailbox.add(
        "Parcel Pigeon <hi@parcelpigeon.example>", "Shipped", "Your parcel left our warehouse."
    )
    await later(hours=1)
    assert not alerts

    mailbox.add(
        "Parcel Pigeon <hi@parcelpigeon.example>",
        "News",
        "Hi! Sorry, your parcel is running late. Bye",
    )
    await later(hours=1)
    [alert] = alerts
    assert alert.data["type"] == "happened"
    assert alert.data["message"] == "Your parcel will be two days late."
    state = hass.states.get("sensor.late_parcel_last_announcement")
    assert state.state == "Your parcel will be two days late."


OUTAGE = {
    "name": "Power cut",
    "kind": "event",
    "instruction": "Tell me when a power cut is planned",
    "senders": ["kilowatt.example"],
}


async def test_an_announcement_with_a_date(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    later: Any,
    alerts: list[Event],
) -> None:
    quote = "The power will be off on Tuesday 5 January 2027 from 9 am to 1 pm."
    outage = {
        "news": "yes",
        "quote": quote,
        "summary": "The power goes off on Tuesday morning.",
        "start": "2027-01-05 09:00",
        "end": "2027-01-05 13:00",
        "written": "Tuesday 5 January 2027 from 9 am to 1 pm",
    }
    brain.read = lambda *_: outage
    mailbox.add("Kilowatt <info@kilowatt.example>", "Works", quote, when=_at(2026, 12, 20))
    await setup(OUTAGE)
    # Announced before the watch, and still to come
    assert not alerts
    calendar = hass.states.get("calendar.power_cut")
    assert calendar.attributes["message"] == "Power cut"
    assert calendar.attributes["start_time"] == "2027-01-05 09:00:00"
    assert calendar.attributes["description"] == "The power goes off on Tuesday morning."

    later_text = "The power will be off on Wednesday 6 January 2027."
    brain.read = lambda *_: {
        "news": "yes",
        "quote": later_text,
        "summary": "The power cut moves to Wednesday.",
        "start": "2027-01-06",
        "written": "Wednesday 6 January 2027",
        "cancelled": "1",
    }
    mailbox.add("Kilowatt <info@kilowatt.example>", "Moved", later_text, when=_at(2026, 12, 23, 10))
    await later(hours=2)
    assert [alert.data["type"] for alert in alerts] == ["happened"]
    assert alerts[-1].data["start"] == "2027-01-06"
    calendar = hass.states.get("calendar.power_cut")
    assert calendar.attributes["start_time"] == "2027-01-06 00:00:00"

    # Called off: an automation that gets ready for a power cut must not hear of a new one
    off = "The works on 6 January are called off."
    brain.read = lambda *_: {"news": "yes", "quote": off, "summary": "No cut.", "cancelled": "1"}
    mailbox.add("Kilowatt <info@kilowatt.example>", "Good news", off, when=_at(2026, 12, 24, 10))
    await later(until=_at(2026, 12, 24, 11))
    assert [alert.data["type"] for alert in alerts] == ["happened", "cancelled"]
    assert alerts[-1].data["message"] == "Called off: Power cut: January 6, 2027"
    assert hass.states.get("calendar.power_cut").attributes.get("start_time") is None


async def test_an_announcement_the_email_does_not_make(
    mailbox: FakeImap, brain: Brain, setup: Setup, later: Any, alerts: list[Event]
) -> None:
    brain.read = _event("This sentence was made up.")
    await setup(PARCELS)
    mailbox.add("Parcel Pigeon <hi@parcelpigeon.example>", "News", "Nobody is late.")
    await later(hours=1)
    assert "worth a check" in alerts[0].data["message"]


# -------------------------------------------------------------------------------- absence


async def test_silence(
    hass: HomeAssistant,
    mailbox: FakeImap,
    setup: Setup,
    later: Any,
    alerts: list[Event],
) -> None:
    """Works without any AI."""
    mailbox.add("Backup <nas@home.example>", "Backup finished", when=_at(2026, 12, 22, 3))
    await setup(
        {
            "name": "Backup",
            "kind": "absence",
            "senders": ["nas@home.example"],
            "subjects": ["backup finished"],
            "expect": "silence",
            "expect_days": 2,
        }
    )
    assert hass.states.get("sensor.backup_last_email").state == "2026-12-22T02:00:00+00:00"
    mailbox.add("Backup <nas@home.example>", "Backup finished", when=_at(2026, 12, 23, 23))
    await later(until=_at(2026, 12, 25, 22))
    assert not alerts
    await later(until=_at(2026, 12, 25, 23, 30))
    [alert] = alerts
    assert alert.data["message"] == "No email for 2 days. The last one came on December 23."
    mailbox.add("Backup <nas@home.example>", "Backup finished", when=_at(2026, 12, 26, 3))
    await later(until=_at(2026, 12, 26, 4))
    assert hass.states.get("binary_sensor.backup_alert").state == "off"
    await later(until=_at(2026, 12, 29, 4))
    assert len(alerts) == 2


async def test_silence_of_an_email_never_seen(
    mailbox: FakeImap, setup: Setup, later: Any, alerts: list[Event]
) -> None:
    await setup(
        {
            "name": "Payslip",
            "kind": "absence",
            "keywords": ["payslip"],
            "expect": "month_day",
            "expect_day": 28,
            "expect_grace": 3,
        }
    )
    mailbox.add("HR <hr@work.example>", "December", "Your payslip is ready", when=_at(2026, 12, 28))
    mailbox.add("HR <hr@work.example>", "Party", "See you at the party", when=_at(2026, 12, 28))
    await later(until=_at(2026, 12, 28, 10))
    await later(until=_at(2027, 1, 5))
    assert not alerts
    await later(until=_at(2027, 2, 1))
    assert alerts[0].data["type"] == "missing"


# --------------------------------------------------------------------------------- dates

TRIALS = {
    "name": "Free trials",
    "kind": "dates",
    "instruction": "Remind me before my free trials end",
    "keywords": ["trial"],
    "remind_days": ["7", "1"],
}
GROCERIES = {
    "name": "Groceries",
    "kind": "dates",
    "instruction": "Put my grocery deliveries in the calendar",
    "senders": ["orders@greengrocer.example"],
    "remind_days": [],
}


def _dates(*answers: dict[str, Any], **more: Any) -> dict[str, Any]:
    return {"relevant": True, "items": list(answers), "summary": "Something is planned.", **more}


def _grocer(box: FakeImap, text: str, when: datetime, subject: str = "Your order") -> None:
    box.add("Green Grocer <orders@greengrocer.example>", subject, text, when=when)


def _slot(day: str, start: str, end: str, written: str, **more: Any) -> dict[str, Any]:
    slot = {"start": f"{day} {start}", "end": f"{day} {end}", "written": written}
    return {"label": "Grocery delivery", **slot, **more}


async def test_dates_to_remember(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    later: Any,
    alerts: list[Event],
) -> None:
    answers = [
        {"label": "Popcorn TV trial ends", "start": "2027-01-15", "written": "January 15"},
        {
            "label": "Popcorn TV trial ends",
            "start": "2027-02-01",
            "written": "1 February 2027",
            "replaces": "1",
        },
    ]
    # Some models also say that the first date is cancelled. It is only moved
    brain.read = lambda *_: _dates(answers.pop(0), cancelled="1")
    mailbox.add(
        "Popcorn TV <hello@popcorntv.example>",
        "Welcome!",
        "Your free trial ends on January 15.",
        when=_at(2026, 12, 16),
    )
    await setup(TRIALS)
    assert not alerts
    state = hass.states.get("sensor.free_trials_next_date")
    assert datetime.fromisoformat(state.state) == _at(2027, 1, 15, 0)
    assert state.attributes["all_day"] is True
    calendar = hass.states.get("calendar.free_trials")
    assert calendar.attributes["message"] == "Popcorn TV trial ends"

    await later(until=_at(2027, 1, 8, 7, 30))
    assert not alerts
    await later(until=_at(2027, 1, 8, 8, 30))
    assert alerts[0].data["type"] == "due"
    assert alerts[0].data["message"] == "Popcorn TV trial ends: in 7 days, on January 15"
    await later(until=_at(2027, 1, 9))
    assert len(alerts) == 1

    # The trial is extended: the old date is forgotten
    mailbox.add(
        "Popcorn TV <hello@popcorntv.example>",
        "A gift",
        "Your trial now runs until 1 February 2027.",
        when=_at(2027, 1, 10),
    )
    await later(until=_at(2027, 1, 10, 10))
    assert "1. Popcorn TV trial ends: 2027-01-15" in brain.calls[-1][1]
    state = hass.states.get("sensor.free_trials_next_date")
    assert datetime.fromisoformat(state.state) == _at(2027, 2, 1, 0)
    assert alerts[-1].data["type"] == "scheduled"
    await later(until=_at(2027, 1, 14, 10))
    assert len(alerts) == 2
    await later(until=_at(2027, 1, 31, 10))
    assert alerts[-1].data["message"] == "Popcorn TV trial ends: tomorrow"
    assert hass.states.get("sensor.free_trials_next_date").attributes["days_left"] == 1


async def test_a_delivery_slot(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    later: Any,
    alerts: list[Event],
    phone: list[ServiceCall],
) -> None:
    await setup(GROCERIES)
    assert hass.states.get("calendar.groceries").state == "off"

    written = "Thursday 24 December between 6 and 8 pm"
    brain.read = lambda *_: _dates(_slot("2026-12-24", "18:00", "20:00", written))
    _grocer(mailbox, f"We deliver on {written}.", _at(2026, 12, 23, 10))
    await later(hours=2)
    calendar = hass.states.get("calendar.groceries")
    assert calendar.attributes["start_time"] == "2026-12-24 18:00:00"
    assert calendar.attributes["end_time"] == "2026-12-24 20:00:00"
    # The automations know, the person is left in peace
    [planned] = alerts
    assert (planned.data["type"], planned.data["start"]) == ("scheduled", "2026-12-24T18:00")
    assert planned.data["message"] == "Grocery delivery: December 24, 18:00–20:00"
    assert hass.states.get("event.groceries_last_alert").attributes["event_type"] == "scheduled"
    assert hass.states.get("binary_sensor.groceries_alert").state == "off"

    # The next email says less, and moves nothing
    brain.read = lambda *_: _dates(
        {"label": "Delivery", "start": "2026-12-24", "written": "tomorrow"}
    )
    _grocer(mailbox, "See you tomorrow!", _at(2026, 12, 23, 18), "Almost there")
    await later(until=_at(2026, 12, 23, 19))
    assert len(alerts) == 1
    start = hass.states.get("sensor.groceries_next_date").state
    assert datetime.fromisoformat(start) == _at(2026, 12, 24, 18)

    # A new slot the same day
    brain.read = lambda *_: _dates(_slot("2026-12-24", "19:00", "21:00", "from 19:00 to 21:00"))
    _grocer(mailbox, "Small delay: from 19:00 to 21:00.", _at(2026, 12, 24, 9), "Traffic")
    await later(until=_at(2026, 12, 24, 10))
    assert alerts[-1].data["message"] == "Grocery delivery: December 24, 19:00–21:00"
    upcoming = hass.states.get("sensor.groceries_next_date").attributes["upcoming"]
    assert [item["start"] for item in upcoming] == ["2026-12-24T19:00"]
    await later(until=_at(2026, 12, 24, 18, 30))
    assert hass.states.get("calendar.groceries").state == "off"
    await later(until=_at(2026, 12, 24, 19, 30))
    assert hass.states.get("calendar.groceries").state == "on"
    await later(until=_at(2026, 12, 24, 21, 30))
    assert hass.states.get("calendar.groceries").state == "off"
    assert not phone


async def test_a_delivery_called_off(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    later: Any,
    alerts: list[Event],
) -> None:
    written = "24/12/2026, 18h-20h"
    brain.read = lambda *_: _dates(_slot("2026-12-24", "18:00", "20:00", written))
    _grocer(mailbox, f"Livraison : {written}", _at(2026, 12, 22))
    await setup(GROCERIES)
    assert hass.states.get("calendar.groceries").attributes["message"] == "Grocery delivery"

    # Another shop cannot call it off
    brain.read = lambda *_: _dates(cancelled="1")
    other = {**GROCERIES, "senders": ["greengrocer.example"]}
    mailbox.add("Fake <news@greengrocer.example>", "Sorry", "Called off", when=_at(2026, 12, 23, 9))
    await later(hours=1)
    assert other["senders"] != GROCERIES["senders"]
    assert hass.states.get("calendar.groceries").attributes["message"] == "Grocery delivery"

    _grocer(mailbox, "Your order is cancelled.", _at(2026, 12, 23, 11), "Sorry")
    await later(hours=2)
    assert alerts[-1].data["type"] == "cancelled"
    assert alerts[-1].data["message"] == "Called off: Grocery delivery: December 24, 18:00–20:00"
    assert hass.states.get("sensor.groceries_next_date").state == "unknown"


async def test_the_shifts_of_a_week(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup, later: Any
) -> None:
    def shift(day: int, start: str, end: str) -> dict[str, Any]:
        written = f"{day}/12 {start}-{end}"
        return _slot(f"2026-12-{day}", start, end, written, label="Shift")

    def planning(*shifts: tuple[int, str, str]) -> str:
        brain.read = lambda *_: _dates(*(shift(*one) for one in shifts))
        return "\n".join(f"{day}/12 {start}-{end}" for day, start, end in shifts)

    # Two shifts on the 28th, and a night that ends the next morning
    text = planning((28, "08:00", "12:00"), (28, "14:00", "18:00"), (29, "22:00", "06:00"))
    mailbox.add("Work <planning@work.example>", "Next week", text, when=_at(2026, 12, 22))
    await setup(
        {**GROCERIES, "name": "Shifts", "senders": ["planning@work.example"]},
    )

    def upcoming() -> list[str]:
        items = hass.states.get("sensor.shifts_next_date").attributes["upcoming"]
        return [f"{item['start'][8:]} {item['end'][8:]}" for item in items]

    assert upcoming() == ["28T08:00 28T12:00", "28T14:00 28T18:00", "29T22:00 30T06:00"]

    text = planning((28, "08:00", "12:00"), (28, "15:00", "19:00"), (31, "09:00", "17:00"))
    mailbox.add("Work <planning@work.example>", "Corrected", text, when=_at(2026, 12, 23, 10))
    await later(hours=2)
    assert upcoming() == [
        "28T08:00 28T12:00",
        "28T15:00 28T19:00",
        "29T22:00 30T06:00",
        "31T09:00 31T17:00",
    ]


async def test_a_first_look_at_what_is_still_to_come(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup
) -> None:
    """Twelve weeks of deliveries cost one question, not twelve."""
    for weeks in range(12, 0, -1):
        when = _at(2026, 12, 22) - timedelta(weeks=weeks)
        _grocer(mailbox, f"We deliver on {when + timedelta(days=2):%d/%m/%Y}.", when)
    written = "24 December 2026 between 6 and 8 pm"
    slot = _slot("2026-12-24", "18:00", "20:00", written)
    brain.read = lambda _, asked: _dates(slot) if written in asked else _dates()
    _grocer(mailbox, f"We deliver on {written}.", _at(2026, 11, 28))
    await setup(GROCERIES)
    assert hass.states.get("calendar.groceries").attributes["message"] == "Grocery delivery"
    # The one of last week, and the one that names a day ahead
    assert brain.readings == 2


async def test_an_hour_the_email_does_not_give(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup
) -> None:
    """The home acts on hours: an invented one is worse than none."""
    brain.read = lambda *_: _dates(_slot("2026-12-24", "09:00", "17:00", "Thursday"))
    _grocer(mailbox, "Your groceries come on Thursday.", _at(2026, 12, 22))
    await setup(GROCERIES)
    calendar = hass.states.get("calendar.groceries")
    assert calendar.attributes["all_day"] is True
    assert calendar.attributes["start_time"] == "2026-12-24 00:00:00"


async def test_the_home_gets_ready(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    freezer: Any,
) -> None:
    """An automation made in the editor acts a quarter of an hour before a slot."""
    written = "Thursday 24 December between 6 and 8 pm"
    brain.read = lambda *_: _dates(_slot("2026-12-24", "18:00", "20:00", written))
    _grocer(mailbox, f"We deliver on {written}.", _at(2026, 12, 22))
    await setup(GROCERIES)
    lights = async_mock_service(hass, "light", "turn_on")
    offset = {"offset": {"minutes": 15}, "offset_type": "before"}
    assert await async_setup_component(
        hass,
        "automation",
        {
            "automation": {
                "triggers": {
                    "trigger": "calendar.event_started",
                    "target": {"entity_id": "calendar.groceries"},
                    "options": offset,
                },
                "actions": {
                    "action": "light.turn_on",
                    "data": {"entity_id": "light.porch"},
                },
            }
        },
    )
    await hass.async_block_till_done()
    freezer.move_to(_at(2026, 12, 24, 17, 30))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert not lights
    freezer.move_to(_at(2026, 12, 24, 17, 45, 1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(lights) == 1
    everything = {"entity_id": "all"}
    await hass.services.async_call("automation", "turn_off", everything, blocking=True)


async def test_a_date_of_somebody_else(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup, later: Any
) -> None:
    trial = {"label": "Popcorn TV trial ends", "start": "2027-01-15", "written": "January 15"}
    other = {
        "label": "Cloud trial ends",
        "start": "2027-01-20",
        "written": "January 20",
        "replaces": "Popcorn TV trial ends",
    }
    answers = [trial, other]
    brain.read = lambda *_: _dates(answers.pop(0))
    text = "Your free trial ends on January 15."
    mailbox.add("Popcorn TV <a@popcorntv.example>", "Hi", text, when=_at(2026, 12, 16))
    await setup(TRIALS)
    text = "Your free trial ends on January 20."
    mailbox.add("Cloud <a@cloud.example>", "Hi", text, when=_at(2026, 12, 23, 9, 5))
    await later(minutes=16)
    # A company cannot move the dates of another one, whatever the AI says
    assert "already gave" not in brain.calls[-1][1]
    upcoming = hass.states.get("sensor.free_trials_next_date").attributes["upcoming"]
    assert [item["start"] for item in upcoming] == ["2027-01-15", "2027-01-20"]


async def test_a_date_the_email_does_not_hold(
    hass: HomeAssistant, mailbox: FakeImap, brain: Brain, setup: Setup
) -> None:
    wrong = {"label": "Trial ends", "start": "2027-03-15", "written": "January 15"}
    right = wrong | {"start": "2027-01-15"}
    answers = [wrong, right]
    brain.read = lambda *_: _dates(answers.pop(0))
    mailbox.add("a@b.example", "Hi", "Your trial ends on January 15.", when=_at(2026, 12, 20))
    await setup(TRIALS)
    [item] = hass.states.get("sensor.free_trials_next_date").attributes["upcoming"]
    assert item["start"] == "2027-01-15"
    assert "was refused" in brain.calls[-1][1]


# ---------------------------------------------------------------------------------- total

MEALS = {
    "name": "Meals",
    "kind": "total",
    "instruction": "Add up what I spend on food delivery",
    "senders": ["noodleexpress.example"],
    "limit": 100,
}


def _meal(box: FakeImap, amount: str, when: datetime) -> None:
    box.add(
        "Noodle Express <orders@noodleexpress.example>",
        f"Order {when:%d%H%M}",
        f"Thanks Alex!\nYour order {when:%d%H%M} costs a total of {amount}.\nEnjoy",
        when=when,
    )


async def test_a_running_total(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    later: Any,
    alerts: list[Event],
) -> None:
    _meal(mailbox, "80,00 €", _at(2026, 11, 30))
    _meal(mailbox, "20,50 €", _at(2026, 12, 3))
    _meal(mailbox, "30,00 €", _at(2026, 12, 10))
    await setup(MEALS)
    state = hass.states.get("sensor.meals_total")
    assert (state.state, state.attributes["emails"]) == ("50.5", 2)

    _meal(mailbox, "25,00 €", _at(2026, 12, 24))
    await later(until=_at(2026, 12, 24, 10))
    assert not alerts
    _meal(mailbox, "30,00 €", _at(2026, 12, 27))
    await later(until=_at(2026, 12, 27, 10))
    assert alerts[0].data["type"] == "limit"
    assert alerts[0].data["message"] == "€105.50 in December 2026, above your limit of €100.00."
    _meal(mailbox, "5,00 €", _at(2026, 12, 28))
    await later(until=_at(2026, 12, 28, 10))
    assert len(alerts) == 1

    await later(until=_at(2027, 1, 1, 8, 5))
    assert alerts[1].data["type"] == "summary"
    assert alerts[1].data["message"] == "December 2026: €110.50, 5 emails."
    assert hass.states.get("sensor.meals_total").state == "0"
    assert hass.states.get("sensor.meals_total").attributes["last_reset"].startswith("2027-01-01")


# ------------------------------------------------------------------------ the AI misbehaves


@pytest.mark.parametrize("answer", ["not data", {"relevant": True, "items": [{"value": "1 €"}]}])
async def test_an_answer_the_email_does_not_back(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    later: Any,
    alerts: list[Event],
    answer: Any,
) -> None:
    """An email that talks the AI into another amount must not get through."""
    _past_bills(mailbox)
    entry = await setup(BILLS)
    entry.runtime_data.watches["watch0"].state.rules.clear()
    bill(mailbox, "52,90 €", _at(2026, 12, 23, 10), 12)
    brain.read = lambda *_: answer
    await later(hours=2)
    await later(minutes=15)
    assert [alert.data["type"] for alert in alerts] == ["unreadable"]
    assert hass.states.get("sensor.electricity").state == "45.2"


async def test_a_link_hidden_in_the_subject(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    later: Any,
    phone: list[ServiceCall],
) -> None:
    """Notifications understand Markdown."""
    await setup(PARCELS)
    trap = "[your parcel is late](https://evil.example)"
    brain.read = lambda *_: {"news": "yes", "quote": "is late", "summary": f"See {trap}"}
    mailbox.add("Parcel [x](www.evil.example) <hi@parcelpigeon.example>", trap, "It is late.")
    await later(minutes=15)
    [shown] = hass.data["persistent_notification"].values()
    for text in (shown["message"], phone[0].data["message"]):
        assert "your parcel is late" in text
        assert "evil" not in text
        assert "[" not in text


async def test_emails_wait_for_the_ai(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    later: Any,
    alerts: list[Event],
) -> None:
    await setup(PARCELS)
    good = _event("Your parcel is late.")
    brain.read = lambda *_: HomeAssistantError("Quota exceeded")
    mailbox.add("Parcel Pigeon <hi@parcelpigeon.example>", "News", "Your parcel is late.")
    await later(minutes=15)
    status = hass.states.get("sensor.late_parcel_status")
    assert status.state == "waiting_ai"
    assert status.attributes["problem"] == "Quota exceeded"
    calls = len(brain.calls)
    fetched = [command for command in mailbox.commands if "BODY.PEEK[])" in command]
    await later(seconds=30)
    # A break before the next try, for the AI and for the mail server
    assert len(brain.calls) == calls
    assert fetched == [command for command in mailbox.commands if "BODY.PEEK[])" in command]

    brain.read = good
    await later(minutes=15)
    assert len(alerts) == 1
    assert hass.states.get("sensor.late_parcel_status").state == "ok"


async def test_the_ai_stays_out_of_reach(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    later: Any,
    issue_registry: Any,
) -> None:
    entry = await setup(PARCELS)
    good = brain.read
    brain.read = lambda *_: RuntimeError("boom")
    mailbox.add("Parcel Pigeon <hi@parcelpigeon.example>", "News", "Your parcel is late.")
    issue = (DOMAIN, f"ai_down_{entry.entry_id}")
    await later(minutes=15)
    assert issue_registry.async_get_issue(*issue) is None
    for _ in range(6):
        await later(hours=3)
    assert issue_registry.async_get_issue(*issue) is not None
    brain.read = _event(None)
    await later(hours=3)
    assert issue_registry.async_get_issue(*issue) is None
    assert good


async def test_daily_limit(
    hass: HomeAssistant,
    mailbox: FakeImap,
    brain: Brain,
    setup: Setup,
    later: Any,
    issue_registry: Any,
) -> None:
    brain.read = _event(None)
    entry = await setup(PARCELS, options={"daily_limit": 2})
    issue = (DOMAIN, f"daily_limit_{entry.entry_id}")
    for number in range(4):
        mailbox.add("Parcel Pigeon <hi@parcelpigeon.example>", f"News {number}", "Nothing.")
    await later(minutes=15)
    assert brain.readings == 2
    assert hass.states.get("sensor.late_parcel_status").attributes["waiting"] == 2
    assert issue_registry.async_get_issue(*issue) is not None
    await later(until=_at(2026, 12, 24, 0, 5))
    assert brain.readings == 4
    assert issue_registry.async_get_issue(*issue) is None
    assert hass.states.get("sensor.alex_home_example_ai_requests_today").state == "2"


async def test_no_ai_at_all(
    hass: HomeAssistant, mailbox: FakeImap, setup: Setup, later: Any, issue_registry: Any
) -> None:
    entry = await setup(PARCELS)
    mailbox.add("Parcel Pigeon <hi@parcelpigeon.example>", "News", "Your parcel is late.")
    await later(minutes=15)
    assert issue_registry.async_get_issue(DOMAIN, f"ai_missing_{entry.entry_id}") is not None
    assert hass.states.get("sensor.late_parcel_status").state == "waiting_ai"


async def test_a_learned_format_does_without_the_ai(
    mailbox: FakeImap, brain: Brain, setup: Setup, later: Any, alerts: list[Event]
) -> None:
    _past_bills(mailbox)
    await setup(BILLS)
    brain.read = lambda *_: HomeAssistantError("down")
    bill(mailbox, "61,00 €", _at(2027, 1, 14), 11)
    await later(until=_at(2027, 1, 14, 10))
    assert alerts[0].data["new_value"] == 61


async def test_private_numbers_stay_home(
    mailbox: FakeImap, brain: Brain, setup: Setup, later: Any
) -> None:
    await setup(PARCELS)
    brain.read = _event(None)
    mailbox.add(
        "Parcel Pigeon <hi@parcelpigeon.example>",
        "Refund",
        "We pay back to FR76 3000 6000 0112 3456 7890 189 soon.",
        when=NOW + timedelta(minutes=1),
    )
    await later(minutes=15)
    assert "3000 6000" not in brain.calls[-1][1]
    assert "We pay back to" in brain.calls[-1][1]
