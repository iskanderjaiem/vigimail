"""The Vigimail page in the menu of Home Assistant, and what it can ask for."""

from __future__ import annotations

from asyncio import TimerHandle
from collections.abc import Callable, Coroutine
from dataclasses import asdict
from datetime import timedelta
from functools import wraps
import hashlib
from pathlib import Path
from typing import Any, Final
from uuid import uuid4

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey

from .actions import MOST_MINUTES, Action, When, automation, linked, moments, possible
from .advice import advise, async_add_google_ai, page_of_ai
from .assistant import AIMissingError, AISpentError, AIUnavailableError, AIUnclearError, ai_name
from .const import (
    CONF_AT,
    CONF_BACKUP_AI,
    CONF_DAILY_LIMIT,
    CONF_DAYS,
    CONF_MORNING,
    CONF_MOTION,
    CONF_READ_ALL,
    CONF_TARGETS,
    CONF_VOICE,
    DOMAIN,
    LOGGER,
    SIGNAL_NEWS,
    Kind,
)
from .coordinator import VigimailConfigEntry, VigimailCoordinator, Watch, show
from .devices import COLORS, PREFIX, offers, sensors
from .discovery import Proposal, async_propose
from .inbox import Note
from .mailbox import MailboxError
from .mailtext import harmless
from .messages import Languages, Messages
from .moments import Moment
from .questions import Source, async_ask
from .review import plan, reading_lines
from .speak import speakers

URL: Final = "vigimail"
_ICON = "mdi:owl"
_FILES = "/vigimail_files"
_ELEMENT = "vigimail-page"
_SEND_AFTER = 0.3
_NEWS_DAYS = 3
_PROPOSALS: HassKey[dict[str, Proposal]] = HassKey(f"{DOMAIN}_proposals")
_LANGUAGES: HassKey[Languages] = HassKey(f"{DOMAIN}_languages")
_SHOWN: HassKey[bool] = HassKey(f"{DOMAIN}_page")
_REFRESH_AFTER = timedelta(minutes=15)

type _Message = dict[str, Any]
type _Handler = Callable[
    [HomeAssistant, VigimailCoordinator, _Message], Coroutine[Any, Any, dict[str, Any] | None]
]


# ----------------------------------------------------------------------------- the menu


async def async_setup_page(hass: HomeAssistant) -> None:
    """Get the page ready. Home Assistant can also run without an interface."""
    hass.data[_PROPOSALS] = {}
    hass.data[_LANGUAGES] = await Languages.async_load(hass)
    for command in (
        _subscribe,
        _ask,
        _propose,
        _start,
        _offer,
        _automate,
        _remove,
        _dismiss,
        _done,
        _settle,
        _write,
        _add_ai,
        _hush,
    ):
        websocket_api.async_register_command(hass, command)
    if "frontend" not in hass.config.components:
        return
    from homeassistant.components.http import StaticPathConfig  # noqa: PLC0415 - only with a page

    folder = Path(__file__).parent / "frontend"
    await hass.http.async_register_static_paths([StaticPathConfig(_FILES, str(folder), False)])


async def async_show_page(hass: HomeAssistant) -> None:
    """Add the page to the menu."""
    if hass.data.get(_SHOWN) or "frontend" not in hass.config.components:
        return
    hass.data[_SHOWN] = True
    from homeassistant.components import panel_custom  # noqa: PLC0415 - only with a page

    script = Path(__file__).parent / "frontend" / "page.js"
    content = await hass.async_add_executor_job(script.read_bytes)
    # Browsers keep the page until it changes
    version = hashlib.sha1(content, usedforsecurity=False).hexdigest()[:8]
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=URL,
        webcomponent_name=_ELEMENT,
        sidebar_title="Vigimail",
        sidebar_icon=_ICON,
        module_url=f"{_FILES}/page.js?v={version}",
        # The emails of a person are not for every member of the household
        require_admin=True,
    )


@callback
def async_hide_page(hass: HomeAssistant) -> None:
    """Remove the page when no mailbox is left."""
    if hass.data.pop(_SHOWN, False):
        from homeassistant.components import frontend  # noqa: PLC0415 - only with a page

        frontend.async_remove_panel(hass, URL)


# ------------------------------------------------------------------------- what it shows


def _note(messages: Messages, note: Note) -> dict[str, Any]:
    return {
        "mail": note.mail,
        "at": note.at,
        "sender": note.sender_name or note.sender,
        "subject": note.subject,
        "summary": note.summary,
        "need": note.need.value,
        "topic": note.topic.value,
        "amount": messages.amount(note.amount, note.unit) if note.amount is not None else None,
    }


def _moment(messages: Messages, moment: Moment) -> dict[str, Any]:
    return {
        "day": moment.start[:10],
        "hours": messages.hours(moment.start, moment.end),
        "until": moment.end if moment.end and moment.end[:10] != moment.start[:10] else None,
        "label": moment.label,
        "details": moment.details or moment.subject,
        "topic": moment.topic,
    }


def _line(messages: Messages, watch: Watch) -> str:
    """Say in a few words where a watch stands."""
    state, kind, today = watch.state, watch.config.kind, dt_util.now().date()
    if kind is Kind.CHANGE:
        return " · ".join(show(messages, item) for item in state.items.values())
    if kind is Kind.TOTAL:
        return messages.amount(state.period_total, state.period_unit) if state.period_unit else ""
    if ahead := [moment for moment in state.moments if moment.ends > dt_util.now()]:
        written = messages.span(ahead[0].start, ahead[0].end, today)
        return messages.get("labelled", label=ahead[0].label, text=written)
    if kind is Kind.EVENT:
        told = [entry for entry in state.history if entry.get("match")]
        return str(told[-1]["text"]) if told else ""
    return ""


def _watch(hass: HomeAssistant, messages: Messages, watch: Watch) -> dict[str, Any]:
    state, alert = watch.state, watch.state.alert
    return {
        "id": watch.config.id,
        "name": watch.config.name,
        "kind": watch.config.kind.value,
        "request": watch.config.instruction,
        "line": _line(messages, watch),
        "alert": alert.message if alert else None,
        "last": state.last_mail,
        "whens": possible(hass, watch),
        "automations": linked(hass, watch),
    }


def _tip(messages: Messages, coordinator: VigimailCoordinator) -> dict[str, Any] | None:
    if (advice := advise(coordinator)) is None:
        return None
    return {
        "key": advice.key,
        "text": messages.get(f"tip_{advice.key}", **advice.values),
        "go": messages.get(f"tip_{advice.key}_go", **advice.values),
        "link": advice.link,
        "settings": advice.settings,
    }


def _mailbox(entry: VigimailConfigEntry, messages: Messages) -> dict[str, Any]:
    shown: dict[str, Any] = {"id": entry.entry_id, "title": entry.title, "ready": False}
    if entry.state is not ConfigEntryState.LOADED:
        return shown | {"reason": entry.reason}
    coordinator = entry.runtime_data
    inbox, morning, habit = coordinator.inbox, coordinator.morning, coordinator.morning.habit
    now = dt_util.now()
    agenda = inbox.agenda()
    ahead = [moment for moment in agenda if moment.ends > now]
    dated = {mail for moment in agenda for mail in moment.emails}
    checked = coordinator.last_check
    return shown | {
        "ready": True,
        "connected": coordinator.last_update_success,
        "checked": checked.isoformat() if checked else None,
        "read_all": inbox.is_on,
        "reading": inbox.waiting if inbox.is_on else 0,
        "next": inbox.next_reading.isoformat() if inbox.next_reading else None,
        "voice": bool(entry.options.get(CONF_VOICE)),
        "ai": ai_name(coordinator.hass, coordinator.ai_entity) if coordinator.ai_entity else None,
        "ai_problem": coordinator.ai_problem,
        "ai_back": coordinator.ai_back.isoformat() if coordinator.ai_back else None,
        "requests": coordinator.calls_today,
        "limit": coordinator.daily_limit,
        "tip": _tip(messages, coordinator),
        "morning": {
            "text": morning.text,
            "written": morning.written,
            "on": habit.on,
            CONF_AT: f"{habit.at:%H:%M}",
            CONF_DAYS: list(habit.days),
            CONF_TARGETS: list(habit.targets),
            CONF_MOTION: habit.motion,
        },
        "agenda": [_moment(messages, moment) for moment in ahead[:40]],
        "waiting": [_note(messages, note) for note in reversed(inbox.notes) if note.waits][:20],
        "news": [
            _note(messages, note)
            for note in reversed(inbox.notes)
            if note.is_news and note.mail not in dated and (now - note.date).days < _NEWS_DAYS
        ][:12],
        "watches": [
            _watch(coordinator.hass, messages, watch) for watch in coordinator.watches.values()
        ],
    }


def _page(hass: HomeAssistant, messages: Messages) -> dict[str, Any]:
    entries: list[VigimailConfigEntry] = hass.config_entries.async_entries(DOMAIN)
    return {
        "today": dt_util.now().date().isoformat(),
        "twelve_hours": messages.twelve_hours,
        "mailboxes": [_mailbox(entry, messages) for entry in entries],
        "speakers": [{"id": key, "name": name} for key, name in speakers(hass).items()],
        "sensors": [{"id": sensor.entity_id, "name": sensor.name} for sensor in sensors(hass)],
    }


# ------------------------------------------------------------------------ what it asks


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/page", vol.Optional("language", default=""): str}
)
@websocket_api.require_admin
@callback
def _subscribe(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: _Message
) -> None:
    """Send the page now, and each time something changes."""
    messages = hass.data[_LANGUAGES].get(msg["language"])
    planned: TimerHandle | None = None

    @callback
    def send(**more: Any) -> None:
        nonlocal planned
        planned = None
        content = _page(hass, messages) | more
        connection.send_message(websocket_api.event_message(msg["id"], content))

    @callback
    def plan_to_send() -> None:
        """Send in a moment: changes often come together."""
        nonlocal planned
        if planned is None:
            planned = hass.loop.call_later(_SEND_AFTER, send)

    stop_listening = async_dispatcher_connect(hass, SIGNAL_NEWS, plan_to_send)
    # A scenario was linked to a watch, or changed in the editor
    stop_looking = hass.bus.async_listen("automation_reloaded", callback(lambda _: plan_to_send()))

    @callback
    def stop() -> None:
        stop_listening()
        stop_looking()
        if planned:
            planned.cancel()

    connection.subscriptions[msg["id"]] = stop
    connection.send_result(msg["id"])
    send(texts=messages.page)
    entries: list[VigimailConfigEntry] = hass.config_entries.async_loaded_entries(DOMAIN)
    for entry in entries:
        entry.runtime_data.async_learn_language(msg["language"])
        if entry.runtime_data.inbox.is_on:
            entry.async_create_background_task(
                hass,
                entry.runtime_data.morning.async_refresh(after=_REFRESH_AFTER),
                f"{DOMAIN} refresh",
            )


def _command(name: str, **fields: Any) -> Callable[[_Handler], Any]:
    """Offer something to the page, for administrators only."""

    def offer(handler: _Handler) -> Any:
        @websocket_api.websocket_command(
            {
                vol.Required("type"): f"{DOMAIN}/{name}",
                vol.Required("mailbox"): str,
                **{vol.Required(key): kind for key, kind in fields.items()},
            }
        )
        @websocket_api.require_admin
        @websocket_api.async_response
        @wraps(handler)
        async def answer(
            hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: _Message
        ) -> None:
            entry = hass.config_entries.async_get_entry(msg["mailbox"])
            if (
                entry is None
                or entry.domain != DOMAIN
                or entry.state is not ConfigEntryState.LOADED
            ):
                connection.send_error(msg["id"], "not_ready", "")
                return
            try:
                result = await handler(hass, entry.runtime_data, msg)
            except AIMissingError:
                connection.send_error(msg["id"], "ai_missing", "")
            except AISpentError as err:
                connection.send_error(msg["id"], "ai_spent", err.back.isoformat())
            except (AIUnavailableError, AIUnclearError) as err:
                LOGGER.info("The AI did not help the page: %s", err)
                connection.send_error(msg["id"], "ai_down", str(err)[:300])
            except MailboxError as err:
                connection.send_error(msg["id"], "mailbox", str(err)[:300])
            except HomeAssistantError as err:
                connection.send_error(msg["id"], "failed", str(err)[:300])
            else:
                connection.send_result(msg["id"], result)

        return answer

    return offer


def _source(messages: Messages, source: Source) -> str:
    today = dt_util.now().date()
    day = messages.day(source.day, year=source.day.year != today.year)
    return f"{harmless(source.subject)} · {harmless(source.sender)} · {day}"


@_command("ask", question=vol.All(str, vol.Length(min=2, max=500)), language=str)
async def _ask(
    hass: HomeAssistant, coordinator: VigimailCoordinator, msg: _Message
) -> dict[str, Any]:
    """Answer a question."""
    answer = await async_ask(coordinator, msg["question"], msg["language"])
    messages = coordinator.languages.get(msg["language"])
    return {
        "text": answer.text,
        "found": answer.found,
        "sources": [_source(messages, source) for source in answer.sources],
    }


@_command("propose", request=vol.All(str, vol.Length(min=3, max=1500)))
async def _propose(
    hass: HomeAssistant, coordinator: VigimailCoordinator, msg: _Message
) -> dict[str, Any]:
    """Show what a watch would do."""
    proposal = await async_propose(coordinator, msg["request"])
    watch, preview = proposal.watch, proposal.preview
    messages = coordinator.languages.get(watch.language)
    key = uuid4().hex
    kept = hass.data[_PROPOSALS]
    kept[key] = proposal
    for old in list(kept)[:-5]:
        del kept[old]
    return {
        "id": key,
        "name": watch.name,
        "plan": plan(messages, watch, preview, hass.config.currency),
        "count": len(preview.headers),
        "emails": [_source(messages, _header_source(header)) for header in preview.headers[:4]],
        "words": watch.keywords,
        "reading": reading_lines(messages, watch, preview) if watch.needs_ai else [],
        "kind": watch.kind.value,
        "whens": moments(hass, watch.kind),
        "then": proposal.then,
        "actions": [asdict(action) for action in proposal.actions],
        "offers": offers(hass),
    }


def _header_source(header: Any) -> Source:
    return Source(header.subject, header.sender_text, dt_util.as_local(header.date).date())


@_command("start", proposal=str)
async def _start(
    hass: HomeAssistant, coordinator: VigimailCoordinator, msg: _Message
) -> dict[str, Any]:
    """Start the watch that was shown."""
    proposal = hass.data[_PROPOSALS].pop(msg["proposal"], None)
    if proposal is None:
        raise HomeAssistantError("This proposal is gone")
    return {"watch": proposal.async_start(coordinator)}


@_command("offers")
async def _offer(
    hass: HomeAssistant, coordinator: VigimailCoordinator, msg: _Message
) -> dict[str, Any]:
    """Return what the home can do."""
    return {"offers": offers(hass)}


@_command(
    "automation",
    watch=str,
    what=vol.Match(r"^((on|off|again|pause|say):)?[a-z_]+\.[a-z0-9_]+$"),
    when=vol.Coerce(When),
    minutes=vol.All(vol.Coerce(int), vol.Range(min=1, max=MOST_MINUTES)),
    limit=vol.Coerce(float),
    sensor=vol.Any("", cv.entity_id),
    color=vol.In(("", *COLORS)),
    degrees=vol.Any(None, vol.Coerce(float)),
    back=bool,
)
async def _automate(
    hass: HomeAssistant, coordinator: VigimailCoordinator, msg: _Message
) -> dict[str, Any]:
    """Write an automation. The page saves it the way the editor of Home Assistant does."""
    watch = coordinator.watches.get(msg["watch"])
    if watch is None or msg["when"] not in possible(hass, watch):
        raise HomeAssistantError("This watch cannot do that yet")
    if msg["when"] is When.PASSING and not msg["sensor"]:
        raise HomeAssistantError("A door or a motion sensor is missing")
    action = Action(
        msg["what"],
        msg["when"],
        msg["minutes"],
        msg["limit"],
        msg["sensor"],
        msg["color"],
        msg["degrees"],
        msg["back"],
    )
    key = f"{PREFIX}{uuid4().hex[:12]}"
    return {"id": key, "config": automation(hass, watch, action, key)}


@_command("remove", watch=str)
async def _remove(hass: HomeAssistant, coordinator: VigimailCoordinator, msg: _Message) -> None:
    """Delete a watch."""
    if msg["watch"] in coordinator.config_entry.subentries:
        hass.config_entries.async_remove_subentry(coordinator.config_entry, msg["watch"])


@_command("dismiss", watch=str)
async def _dismiss(hass: HomeAssistant, coordinator: VigimailCoordinator, msg: _Message) -> None:
    """Forget an alert."""
    coordinator.async_dismiss(msg["watch"])


@_command("done", mail=str)
async def _done(hass: HomeAssistant, coordinator: VigimailCoordinator, msg: _Message) -> None:
    """Tick off an email that waited for the person."""
    coordinator.inbox.finish(msg["mail"])


_MORNING = vol.Schema(
    {
        vol.Required("on"): bool,
        vol.Required(CONF_AT): vol.Match(r"^\d\d:\d\d$"),
        vol.Required(CONF_DAYS): [vol.All(int, vol.Range(min=0, max=6))],
        vol.Required(CONF_TARGETS): [str],
        vol.Required(CONF_MOTION): vol.Any(None, cv.entity_id),
    }
)
_SETTINGS = vol.Schema(
    {
        vol.Optional(CONF_READ_ALL): bool,
        vol.Optional(CONF_VOICE): bool,
        vol.Optional(CONF_MORNING): _MORNING,
        vol.Optional(CONF_BACKUP_AI): cv.entity_id,
        vol.Optional(CONF_DAILY_LIMIT): vol.All(int, vol.Range(min=1, max=5000)),
    }
)


@_command("settings", settings=_SETTINGS)
async def _settle(hass: HomeAssistant, coordinator: VigimailCoordinator, msg: _Message) -> None:
    """Keep a choice made on the page."""
    entry = coordinator.config_entry
    hass.config_entries.async_update_entry(entry, options={**entry.options, **msg["settings"]})


@_command("add_ai")
async def _add_ai(
    hass: HomeAssistant, coordinator: VigimailCoordinator, msg: _Message
) -> dict[str, Any]:
    """Add a second free AI, or tell where the person can do it."""
    async with coordinator.adding:
        done = await async_add_google_ai(coordinator)
    return {"link": "" if done else page_of_ai(coordinator)}


@_command("hush")
async def _hush(hass: HomeAssistant, coordinator: VigimailCoordinator, msg: _Message) -> None:
    """Keep the advice for later."""
    coordinator.async_hush()


@_command("morning", say=vol.Any(None, [str]))
async def _write(
    hass: HomeAssistant, coordinator: VigimailCoordinator, msg: _Message
) -> dict[str, Any]:
    """Write the news of the day again, or say them now."""
    morning = coordinator.morning
    if msg["say"] is None:
        await coordinator.async_catch_up()
        await morning.async_write()
    else:
        await morning.async_refresh()
        await morning.async_say(tuple(msg["say"]), strict=True)
    return {"text": morning.text}
