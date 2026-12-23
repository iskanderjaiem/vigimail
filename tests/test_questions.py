"""Questions about the emails: typed, asked aloud, or asked by an AI."""

from __future__ import annotations

from collections.abc import Callable
import sys
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest

from custom_components.vigimail import llm as vigimail_llm
from custom_components.vigimail.assistant import is_backed
from custom_components.vigimail.const import CONF_VOICE, DOMAIN
from custom_components.vigimail.voice import _pattern, async_update_sentences
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import llm
from homeassistant.setup import async_setup_component

from .conftest import BILLS, NOW, READ_ALL, Setup, bill
from .fake_ai import Brain, emails_of
from .imap_server import FakeImap

type Ask = Callable[..., Any]


@pytest.fixture
def ask(hass: HomeAssistant) -> Ask:
    """Return how to ask with the action."""

    async def do(question: str, **more: Any) -> dict[str, Any]:
        return await hass.services.async_call(
            DOMAIN, "ask", {"question": question, **more}, blocking=True, return_response=True
        )

    return do


@pytest.fixture
def say(hass: HomeAssistant) -> Ask:
    """Return how to talk to the assistant of Home Assistant."""

    async def do(text: str, language: str = "en") -> str:
        from homeassistant.components.conversation import async_converse

        result = await async_converse(hass, text, None, Context(), language=language)
        return result.response.speech.get("plain", {}).get("speech", "")

    return do


async def test_what_the_home_already_knows(
    full: FakeImap, brain: Brain, setup: Setup, ask: Ask
) -> None:
    await setup(options=READ_ALL)
    brain.plan = {
        "asked": "the arrival of the parcel",
        "certain": True,
        "answer": "It comes today between 14:00 and 16:00.",
        "lines": "1",
    }
    answer = await ask("When does my parcel arrive?")
    assert answer == {
        "answer": "It comes today between 14:00 and 16:00.",
        "found": True,
        "emails": [{"subject": "Your parcel", "sender": "Parcel Pigeon", "date": "2026-12-23"}],
    }
    asked = brain.last("question")
    assert "1. planned 2026-12-23 14:00 to 2026-12-23T16:00 | Parcel" in asked
    assert "€38.20 | not paid yet" in asked
    assert "waits for an answer from the person" in asked
    # Nothing was opened again
    assert not brain.count("answer")


async def test_an_email_that_just_came(
    full: FakeImap, brain: Brain, setup: Setup, later: Any, ask: Ask
) -> None:
    await setup(options=READ_ALL)
    full.add("Sam <sam@home.example>", "Dinner on Friday", "At 8 pm.", when=NOW)
    await later(minutes=1)
    await ask("What did Sam write?")
    assert "1. just came, not opened yet | Sam | Dinner on Friday" in brain.last("question")


async def test_looking_through_the_mailbox(
    full: FakeImap, brain: Brain, setup: Setup, ask: Ask
) -> None:
    await setup()
    brain.plan = {"answer": "", "searches": "parcel pigeon, parcel", "since": "2026-12-01"}
    brain.found = {"found": True, "answer": "The reference is 7731 5520.", "email": "1"}
    answer = await ask("What is the reference of my parcel?")
    assert answer["found"]
    assert answer["answer"] == "The reference is 7731 5520."
    assert answer["emails"][0]["subject"] == "Your parcel"
    [read] = emails_of(brain.last("answer")).values()
    assert "Ref 77315520" in read


async def test_no_code_said_aloud(
    mailbox: FakeImap, brain: Brain, setup: Setup, later: Any, ask: Ask
) -> None:
    """A guest who asks the speaker must not get the code of the bank."""
    await setup(options=READ_ALL)
    mailbox.add(
        "Bank <hello@bank.example>", "Security code", "Your security code: 678300", when=NOW
    )
    mailbox.add("Bank <hello@bank.example>", "OTP 678300", "Valid for 10 minutes.", when=NOW)
    await later(minutes=1)
    brain.plan = {"answer": "", "searches": "security code, code", "since": "2026-12-01"}
    answer = await ask("What is the code of the bank?")
    assert not answer["found"]
    assert not brain.count("answer")
    assert not any("678300" in prompt for _, prompt in brain.calls)


async def test_a_number_that_no_email_gives(
    full: FakeImap, brain: Brain, setup: Setup, ask: Ask
) -> None:
    await setup(options=READ_ALL)
    # The first answer does not hold up: the emails themselves are read
    brain.plan = {"certain": True, "answer": "It comes at 18:30.", "searches": "parcel"}
    brain.found = {"found": True, "answer": "It comes between 14:00 and 16:00.", "email": "1"}
    answer = await ask("When does my parcel arrive?")
    assert answer["answer"] == "It comes between 14:00 and 16:00."
    brain.found = {"found": True, "answer": "The reference is 1234 5678.", "email": "1"}
    answer = await ask("What is the reference of my parcel?")
    assert answer["answer"] == "The reference is 1234 5678. (worth a check in the email)"


async def test_a_first_idea(full: FakeImap, brain: Brain, setup: Setup, ask: Ask) -> None:
    """It may be another parcel: look for the shoes, and otherwise tell what is known."""
    await setup(options=READ_ALL)
    idea = "Your parcel comes between 14:00 and 16:00."
    brain.plan = {"answer": idea, "lines": "1", "searches": "shoes, parcel"}
    assert (await ask("Where are my shoes?"))["answer"] == idea
    assert brain.count("answer") == 1
    brain.found = {"found": True, "answer": "Your shoes left the shop.", "email": "1"}
    assert (await ask("Where are my shoes?"))["answer"] == "Your shoes left the shop."


@pytest.mark.parametrize(
    ("plan", "found"),
    [
        ({"asked": "the unicorn", "answer": ""}, {"found": True, "answer": "Yes"}),
        ({"answer": "", "searches": ""}, {"found": True, "answer": "Yes"}),
        ({"answer": "", "searches": "unicorn"}, {"found": True, "answer": "Yes"}),
        ({"answer": "", "searches": "parcel"}, {"found": False, "answer": "No idea"}),
    ],
)
async def test_nothing_found(
    full: FakeImap, brain: Brain, setup: Setup, ask: Ask, plan: Any, found: Any
) -> None:
    await setup()
    brain.plan, brain.found = plan, found
    answer = await ask("When does my unicorn arrive?")
    assert answer == {"answer": "I did not find it in your emails.", "found": False, "emails": []}
    # In the language of the question
    answer = await ask("Quand est-ce que ma licorne arrive ?")
    assert answer["answer"] == "Je ne l'ai pas trouvé dans vos e-mails."


async def test_values_of_the_watches(
    mailbox: FakeImap, brain: Brain, setup: Setup, ask: Ask
) -> None:
    bill(mailbox, "45,20 €", NOW.replace(day=14))
    await setup(BILLS)
    await ask("How much is my electricity bill?")
    known = brain.last("question").replace("\xa0", " ")
    assert "1. email of 2026-12-14 | Electricity | Total | €45.20" in known


async def test_when_the_ai_does_not_help(
    hass: HomeAssistant, full: FakeImap, brain: Brain, setup: Setup, ask: Ask
) -> None:
    await setup()
    brain.next = [HomeAssistantError("quota exceeded")]
    with pytest.raises(HomeAssistantError, match="quota exceeded"):
        await ask("When does my parcel arrive?")
    hass.states.async_remove("ai_task.test_ai")
    with pytest.raises(ServiceValidationError):
        await ask("When does my parcel arrive?")


async def test_when_the_mailbox_does_not_answer(
    full: FakeImap, brain: Brain, setup: Setup, ask: Ask
) -> None:
    await setup()
    brain.plan = {"answer": "", "searches": "parcel"}
    full.offline = True
    with pytest.raises(HomeAssistantError):
        await ask("When does my parcel arrive?")


# --------------------------------------------------------------------------------- aloud


async def test_asked_aloud(
    hass: HomeAssistant, full: FakeImap, brain: Brain, setup: Setup, say: Ask
) -> None:
    assert await async_setup_component(hass, "conversation", {})
    entry = await setup(options=READ_ALL)
    brain.plan = {"certain": True, "answer": "It comes today between 14:00 and 16:00."}
    said = "It comes today between 14:00 and 16:00."
    for question in (
        "When does my parcel arrive?",
        "where is my package",
        "Ask my emails when the parcel comes",
        "When is my next appointment?",
        "What do I still have to pay?",
    ):
        assert await say(question) == said
    asked = brain.count("question")
    assert await say("What\u2019s new in my emails?") == "Your day, in a few words."
    assert await say("What does my day look like?") == "Your day, in a few words."
    # The news were ready, and the question was not asked for nothing
    assert brain.count("question") == asked
    assert brain.count("morning") == 1

    assert await say("Quand arrive mon colis ?", "fr") == said
    assert "in French (fr)" in brain.last("question")

    brain.next = [HomeAssistantError("quota exceeded")]
    assert "try again" in (await say("When does my parcel arrive?")).lower()

    # Not without the consent of the person
    hass.config_entries.async_update_entry(entry, options={**entry.options, CONF_VOICE: False})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert await say("When does my parcel arrive?") != said


async def test_next_to_an_assistant_with_an_ai(
    hass: HomeAssistant, full: FakeImap, brain: Brain, setup: Setup, say: Ask
) -> None:
    assert await async_setup_component(hass, "conversation", {})
    await setup(options=READ_ALL)
    brain.plan = {"certain": True, "answer": "It comes today."}
    engines = [SimpleNamespace(conversation_engine="conversation.google_ai")]
    assist = SimpleNamespace(async_get_pipelines=lambda _: engines)
    hass.config.components.add("assist_pipeline")
    with patch.dict(sys.modules, {"homeassistant.components.assist_pipeline": assist}):
        async_update_sentences(hass)
        # It understands by itself, and has better answers about a washing machine
        assert await say("When is my washing machine done?") != "It comes today."
        assert await say("When does my parcel arrive?") == "It comes today."
        engines[0].conversation_engine = "conversation.home_assistant"
        async_update_sentences(hass)
        assert await say("When is my flight?") == "It comes today."


async def test_asked_by_an_ai(
    hass: HomeAssistant, full: FakeImap, brain: Brain, setup: Setup
) -> None:
    pytest.importorskip("homeassistant.components.llm")
    await setup(options=READ_ALL)
    brain.plan = {"certain": True, "answer": "It comes today."}
    context = llm.LLMContext(
        platform="test", context=Context(), language="en", assistant=None, device_id=None
    )
    assert vigimail_llm.async_get_tools(hass, context, "another_api") is None
    tools = vigimail_llm.async_get_tools(hass, context, llm.LLM_API_ASSIST).tools
    results = [
        await tool.async_call(hass, llm.ToolInput(tool.name, arguments), context)
        for tool, arguments in zip(
            tools, ({"question": "When does my parcel arrive?"}, {}), strict=True
        )
    ]
    texts = [getattr(result, "data", result)["answer"] for result in results]
    assert texts == ["It comes today.", "Your day, in a few words."]


def test_sentences_as_expressions() -> None:
    import re

    pattern = _pattern("(read|sum up) my (email|emails) [for {question}]")
    assert re.fullmatch(pattern, "sum up my emails")
    assert re.fullmatch(pattern, "read my email for today")
    assert not re.fullmatch(pattern, "read my book")


SOURCES = (
    "planned 2026-12-24 17:00 | Dentist\n"
    "planned 2026-12-23 20:00 to 2026-12-23T22:00 | Parcel\n"
    "email | 1 234,56 € | client 4417 0932 | 38,20 €"
)


@pytest.mark.parametrize(
    ("answer", "backed"),
    [
        ("À 17:00.", True),
        ("Entre 20:00 et 22:00.", True),
        ("Um 17.00 Uhr", True),
        ("At 5:00 PM", True),
        ("Am 24.12.2026 um 17:00", True),
        ("Le 24 décembre 2026, 2 colis", True),
        ("1234,56 €", True),
        ("Client 44170932", True),
        ("Client 4417-0932", True),
        ("À 17:30", False),
        ("Entre 19:00 et 21:00", False),
        ("39,20 €", False),
        ("Référence 55123", False),
    ],
)
def test_backed_by_the_emails(answer: str, backed: bool) -> None:
    assert is_backed(answer, SOURCES) is backed
