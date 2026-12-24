"""The AI answers so many questions a day: the pace, the second AI, and the advice."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import datetime, timedelta
from itertools import pairwise
from typing import Any

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vigimail.advice import advise
from custom_components.vigimail.allowance import Allowance, Plan, Told
from custom_components.vigimail.assistant import AISpentError, _enough
from homeassistant.components import ai_task
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .conftest import NOW, READ_ALL, Setup
from .fake_ai import Brain, FakeAI
from .fake_google import DOMAIN as GOOGLE, REFUSAL, USUAL, Google
from .imap_server import FakeImap
from .test_page import browse  # noqa: F401 - a fixture

BACK = "7h27m4.744542668s"
LITE = "gemini-3.1-flash-lite"


def _inbox(entry: MockConfigEntry) -> Any:
    return entry.runtime_data.inbox


# ------------------------------------------------------------------------------ the pace


class Days:
    """Some days with a mailbox that is never empty, minute by minute."""

    def __init__(self, freezer: FrozenDateTimeFactory, daily: int, able: int = 0) -> None:
        self._freezer = freezer
        self.daily, self.able = daily, able
        self.asked = self.answered = 0
        self.reads: list[datetime] = []
        self.refusals: list[datetime] = []
        self.allowance = Allowance(lambda: Plan(daily, self.asked, ["ai"]), {})

    def ask(self) -> bool:
        """Ask the AI, which begins its day at nine."""
        now = dt_util.now()
        if self.able and self.answered >= self.able:
            back = now.replace(hour=9, minute=0) + timedelta(days=now.hour >= 9)
            if self.allowance.back("ai") is None:
                self.refusals.append(now)
            self.allowance.refuse("ai", AISpentError("", back - now, Told(self.able, True)))
            return False
        self.asked += 1
        self.answered += 1
        self.allowance.count(1)
        self.allowance.works("ai")
        return True

    def live(self, days: int, questions: dict[str, int] | None = None) -> None:
        """Read as soon as the pace allows it. `questions` are asked every day at some hours."""
        for _ in range(days * 24 * 60):
            now = dt_util.now()
            if (now.hour, now.minute) == (0, 0):
                self.asked = 0
            if (now.hour, now.minute) == (9, 0):
                self.answered = 0
            for _ in range((questions or {}).get(f"{now:%H:%M}", 0)):
                self.ask()
            ready = self.asked < self.daily and self.allowance.back("ai") is None
            if ready and not self.allowance.wait and self.ask():
                self.allowance.spend()
                self.reads.append(now)
            self._freezer.tick(60)

    @property
    def longest(self) -> timedelta:
        """Return the longest time without reading."""
        return max(later - before for before, later in pairwise(self.reads))

    def on(self, day: int) -> int:
        """Return how many times emails were read on a day."""
        return sum(read.day == day for read in self.reads)


@pytest.fixture
def days(freezer: FrozenDateTimeFactory) -> Any:
    """Return how to live some days, from midnight on."""
    freezer.move_to(datetime(2026, 12, 1, tzinfo=dt_util.get_default_time_zone()))
    return lambda *limits: Days(freezer, *limits)


def test_a_full_mailbox(days: Any) -> None:
    """It never stops for long, and never asks more than the person allows."""
    life = days(60)
    life.live(3)
    assert life.longest <= timedelta(minutes=40)
    assert [life.on(day) for day in (1, 2, 3)] == [58, 51, 51]


def test_questions_have_their_share(days: Any) -> None:
    life = days(60)
    life.live(3, {"08:00": 3, "20:00": 5})
    assert life.longest <= timedelta(minutes=75)
    assert all(life.on(day) + 8 <= 60 for day in (1, 2, 3))


def test_a_small_free_plan(days: Any) -> None:
    """After one refusal, the questions last all day. Then it tries a little more."""
    life = days(60, 20)
    life.live(1)
    assert len(life.refusals) == 1
    life.live(12, {"19:00": 3})
    assert len(life.refusals) == 1
    life.reads = [read for read in life.reads if read.day > 1]
    assert life.longest <= timedelta(hours=3, minutes=30)
    assert all(life.on(day) >= 12 for day in range(2, 13))
    life.live(17)
    assert len(life.refusals) == 2


def test_a_big_free_plan(days: Any) -> None:
    """Something else has used it all. That is no reason to read less."""
    life = days(60, 500)
    life.answered = 500
    life.live(4)
    assert len(life.refusals) == 1
    assert life.on(4) == 51


def test_what_is_learned_is_kept(days: Any, freezer: FrozenDateTimeFactory) -> None:
    life = days(60, 20)
    life.live(2)
    before = life.allowance
    after = Allowance(lambda: Plan(60, life.asked, ["ai"]), before.as_dict())
    assert after.as_dict() == before.as_dict()
    assert round(after.daily, 3) == round(before.daily, 3) < 20
    # Another model, or a second AI: what was learned does not hold
    assert Allowance(lambda: Plan(60, 0, ["other"]), before.as_dict()).daily == 60
    # Not even for ever
    freezer.tick(timedelta(days=9999))
    assert after.daily == 60


@pytest.mark.parametrize(
    ("said", "told"),
    [
        (REFUSAL.format(limit=500, model=LITE, back=BACK), Told(500, True, LITE)),
        (
            "Rate limit reached for gpt-5-mini in organization org-1 on requests per day (RPD): "
            "Limit 200, Used 200, Requested 1. Please try again in 7m12s.",
            Told(200),
        ),
        ("Rate limited. Please try again in 6m0s.", Told()),
    ],
)
def test_what_the_ai_tells(said: str, told: Told) -> None:
    assert _enough(HomeAssistantError(said)).told == told


async def test_a_busy_day(full: FakeImap, brain: Brain, setup: Setup, later: Any) -> None:
    """An email every ten minutes, and few questions: more of them are read together."""
    entry = await setup(options=READ_ALL | {"daily_limit": 24})
    inbox, read, told = _inbox(entry), [], []
    for number in range(12 * 6):
        order = ("Shop <shop@shop.example>", f"Order {number}", "It is on its way.")
        full.add(*order, when=dt_util.now())
        before = brain.count("inbox")
        await later(minutes=10)
        if brain.count("inbox") > before:
            read.append(dt_util.now())
        told.append(inbox.next_reading)
    # The page tells when the next ones are read
    assert any(told)
    assert max(b - a for a, b in pairwise(read)) <= timedelta(minutes=100)
    assert entry.runtime_data.calls_today < 24
    assert inbox.waiting < 10
    # Somebody who looks does not wait
    await entry.runtime_data.async_catch_up()
    assert not inbox.waiting


async def test_no_email_is_opened_for_nothing(
    full: FakeImap, brain: Brain, setup: Setup, later: Any
) -> None:
    brain.next = [HomeAssistantError(f"Please retry in {BACK}")]
    await setup(options=READ_ALL)
    full.commands.clear()
    for _ in range(3):
        await later(minutes=5)
    assert not any("BODY.PEEK[]" in command for command in full.commands)


async def test_a_look_at_the_page_asks_nothing_from_an_ai_that_rests(
    full: FakeImap, brain: Brain, setup: Setup, later: Any
) -> None:
    entry = await setup(options=READ_ALL)
    morning, look = entry.runtime_data.morning, timedelta(minutes=15)
    order = ("Shop <shop@shop.example>", "Your order", "It is on its way.")
    full.add(*order, when=dt_util.now())
    brain.next = [HomeAssistantError(f"Please retry in {BACK}")]
    await later(minutes=20)
    assert entry.runtime_data.ai_back
    # Another day has other news
    await later(until=dt_util.now().replace(hour=1, minute=0) + timedelta(days=1))
    entry.runtime_data.allowance.refuse(
        entry.runtime_data._ai_plan().ais[0], AISpentError("", timedelta(hours=8), Told())
    )
    asked, written = len(brain.calls), morning.written
    assert await morning.async_refresh(after=look)
    assert morning.written != written
    assert len(brain.calls) == asked
    # Unless the person insists
    await morning.async_write()
    assert len(brain.calls) > asked


async def test_an_ai_that_is_back_early(
    full: FakeImap, brain: Brain, setup: Setup, later: Any
) -> None:
    """The person has just paid for more, and asks something."""
    brain.next = [HomeAssistantError(f"Please retry in {BACK}")]
    entry = await setup(options=READ_ALL)
    assert entry.runtime_data.ai_back
    brain.plan = {"certain": True, "answer": "Nothing new.", "lines": ""}
    await entry.runtime_data.assistant.async_plan_answer("Any news?", "", "en")
    assert entry.runtime_data.ai_back is None
    await later(minutes=1)
    assert len(_inbox(entry).notes) == 4


# --------------------------------------------------------------------------- a second AI


@pytest.fixture
async def google(hass: HomeAssistant, brain: Brain) -> AsyncIterator[Google]:
    """Return a Google account that Vigimail reads with."""
    hass.states.async_remove("ai_task.test_ai")
    account = Google(hass, brain)
    with account.dialog():
        await account.start()
        yield account


@pytest.mark.parametrize("in_one_go", [True, False])
async def test_a_second_free_model(
    hass: HomeAssistant,
    full: FakeImap,
    google: Google,
    setup: Setup,
    later: Any,
    browse: Any,  # noqa: F811
    in_one_go: bool,
) -> None:
    google.spent = {LITE: BACK}
    google.in_one_go = in_one_go
    entry = await setup(options=READ_ALL)
    coordinator = entry.runtime_data
    assert (coordinator.ai_entity, _inbox(entry).waiting) == ("ai_task.google_ai_task", 4)
    browser = await browse(entry)
    tip = (await browser.open())["tip"]
    assert tip["key"] == "free"
    assert "Google AI Task answers 500 requests a day for free" in tip["text"]

    assert await browser("add_ai") == {"link": ""}
    # A double click
    assert await browser("add_ai") == {"link": ""}
    await hass.async_block_till_done(wait_background_tasks=True)
    [_, added] = google.entry.subentries.values()
    assert added.title == "Gemini 3.5 Flash-Lite"
    assert added.data == {
        "recommended": False,
        "chat_model": "models/gemini-3.5-flash-lite",
        "max_tokens": 19400,
    }
    # It reads on right away, and the tip is gone
    assert coordinator.ai_entity == "ai_task.gemini_3_5_flash_lite"
    assert len(_inbox(entry).notes) == 4
    assert coordinator.ai_back is None
    assert (await (await browse(entry)).open())["tip"] is None
    # The first one is back
    google.spent = {}
    await later(hours=8)
    assert coordinator.ai_entity == "ai_task.google_ai_task"
    # Both have enough: the first one that is back counts
    google.spent = {LITE: BACK, "gemini-3.5-flash-lite": "1h0m0s"}
    with pytest.raises(AISpentError) as error:
        await coordinator.assistant.async_plan_answer("Any news?", "", "en")
    assert error.value.back == coordinator.ai_back
    assert coordinator.ai_back == dt_util.utcnow() + timedelta(hours=1, seconds=1)


@pytest.mark.parametrize("trouble", ["no other model", "another dialog"])
async def test_a_dialog_that_has_changed(
    hass: HomeAssistant,
    full: FakeImap,
    google: Google,
    setup: Setup,
    browse: Any,  # noqa: F811
    trouble: str,
) -> None:
    """The person adds the AI by hand, and no dialog is left open."""
    google.spent = {LITE: BACK}
    if trouble == "no other model":
        google.models = [USUAL, "models/gemini-3.8-flash"]
    else:
        google.fields = {"model_family": str}
    browser = await browse(await setup(options=READ_ALL))
    assert await browser("add_ai") == {"link": f"/config/integrations/integration/{GOOGLE}"}
    assert len(google.entry.subentries) == 1
    assert not hass.config_entries.subentries.async_progress()


async def test_another_model_for_the_same_ai(
    hass: HomeAssistant, full: FakeImap, google: Google, setup: Setup, later: Any
) -> None:
    google.spent = {LITE: BACK}
    entry = await setup(options=READ_ALL)
    assert entry.runtime_data.ai_back
    [first] = google.entry.subentries.values()
    data = {"recommended": False, "chat_model": "models/gemini-3.5-flash-lite"}
    hass.config_entries.async_update_subentry(google.entry, first, data=data)
    await hass.async_block_till_done()
    await later(minutes=1)
    assert entry.runtime_data.ai_back is None
    assert len(_inbox(entry).notes) == 4


async def test_another_company_only_when_allowed(
    hass: HomeAssistant,
    full: FakeImap,
    brain: Brain,
    setup: Setup,
    browse: Any,  # noqa: F811
) -> None:
    other = Brain()
    other.gists = brain.gists
    await hass.data[ai_task.DATA_COMPONENT].async_add_entities([FakeAI(other, "Another")])
    brain.next = [HomeAssistantError(f"Please retry in {BACK}")]
    entry = await setup(options=READ_ALL | {"ai_entity": "ai_task.test_ai"})
    assert not other.calls
    browser = await browse(entry)
    tip = (await browser.open())["tip"]
    assert (tip["key"], tip["go"]) == ("other", "Use Another too")
    assert tip["settings"] == {"backup_ai_entity": "ai_task.another"}
    await browser("settings", settings=tip["settings"])
    await hass.async_block_till_done(wait_background_tasks=True)
    assert other.count("inbox") == 1
    assert len(_inbox(entry).notes) == 4
    assert entry.runtime_data.ai_entity == "ai_task.another"


async def test_not_now(
    hass: HomeAssistant,
    full: FakeImap,
    google: Google,
    setup: Setup,
    later: Any,
    browse: Any,  # noqa: F811
) -> None:
    """The advice comes back a month later, when it still makes sense."""
    google.spent = {LITE: BACK}
    google.limit = 0
    entry = await setup(options=READ_ALL)
    browser = await browse(entry)
    tip = (await browser.open())["tip"]
    # It did not say how many: the person adds another AI by hand
    assert (tip["key"], tip["link"]) == ("add", f"/config/integrations/integration/{GOOGLE}")
    await browser("hush")
    assert (await (await browse(entry)).open())["tip"] is None
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert (await (await browse(entry)).open())["tip"] is None
    google.spent = {}
    await later(until=NOW + timedelta(days=31))
    google.spent = {LITE: BACK}
    full.add("Maya <maya@oak.example>", "Hello", "Are you there?", when=dt_util.now())
    await later(minutes=11)
    assert advise(entry.runtime_data).key == "add"


async def test_the_person_may_allow_more(
    hass: HomeAssistant,
    full: FakeImap,
    brain: Brain,
    setup: Setup,
    later: Any,
    browse: Any,  # noqa: F811
) -> None:
    entry = await setup(options=READ_ALL | {"daily_limit": 2})
    full.add("Maya <maya@oak.example>", "Hello", "Are you there?", when=NOW)
    await later(minutes=30)
    assert _inbox(entry).waiting == 1
    browser = await browse(entry)
    tip = (await browser.open())["tip"]
    assert (tip["key"], tip["go"]) == ("more", "Allow 4 a day")
    await browser("settings", settings=tip["settings"])
    await hass.async_block_till_done(wait_background_tasks=True)
    await later(minutes=1)
    assert entry.runtime_data.daily_limit == 4
    assert not _inbox(entry).waiting


async def test_no_more_than_the_ai_can(
    hass: HomeAssistant,
    full: FakeImap,
    google: Google,
    setup: Setup,
    later: Any,
    browse: Any,  # noqa: F811
) -> None:
    """Twenty questions a day: allowing more of them would not help."""
    google.spent, google.limit = {LITE: BACK}, 20
    entry = await setup(options=READ_ALL | {"daily_limit": 12})
    google.spent = {}
    await later(until=NOW + timedelta(days=5))
    entry.runtime_data.calls_today = 12
    assert advise(entry.runtime_data) is None
    # Its plan has changed
    google.spent, google.limit = {LITE: BACK}, 100
    with pytest.raises(AISpentError):
        await entry.runtime_data.assistant.async_plan_answer("Any news?", "", "en")
    google.spent = {}
    await later(until=NOW + timedelta(days=10))
    entry.runtime_data.calls_today = 12
    assert advise(entry.runtime_data).settings == {"daily_limit": 24}


async def test_two_ais_in_the_settings(
    hass: HomeAssistant, full: FakeImap, brain: Brain, setup: Setup
) -> None:
    entry = await setup(options=READ_ALL)

    async def dialog() -> Any:
        return await hass.config_entries.options.async_init(
            entry.entry_id, context={"source": SOURCE_USER}
        )

    assert "backup_ai_entity" not in (await dialog())["data_schema"].schema
    await hass.data[ai_task.DATA_COMPONENT].async_add_entities([FakeAI(brain, "Another")])
    result = await dialog()
    assert "backup_ai_entity" in result["data_schema"].schema
    given = {"reading": "everything", "notify": ["persistent_notification"]}
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        given
        | {"voice": True, "daily_limit": 60, "poll_minutes": 15, "mask_private": True}
        | {"ai_entity": "ai_task.test_ai", "backup_ai_entity": "ai_task.another"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.runtime_data.ais == ["ai_task.test_ai", "ai_task.another"]


async def test_a_link_only_to_a_page_that_exists(
    hass: HomeAssistant,
    full: FakeImap,
    brain: Brain,
    setup: Setup,
    browse: Any,  # noqa: F811
) -> None:
    """An AI from the configuration file has no page of its own."""
    brain.next = [HomeAssistantError(f"Please retry in {BACK}")]
    entry = await setup(options=READ_ALL)
    assert er.async_get(hass).async_get("ai_task.test_ai").config_entry_id is None
    browser = await browse(entry)
    assert (await browser.open())["tip"] is None
    assert await browser("add_ai") == {"link": ""}
