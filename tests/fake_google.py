"""The Google integration of Home Assistant, for its AI tasks: each model has its own limit."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    MockModule,
    MockPlatform,
    mock_config_flow,
    mock_integration,
    mock_platform,
)
import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigSubentryDataWithId,
    ConfigSubentryFlow,
    SubentryFlowResult,
)
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.selector import SelectSelector, SelectSelectorConfig

from .fake_ai import Answer, Brain, FakeAI

DOMAIN = "google_generative_ai_conversation"
USUAL = "models/gemini-3.1-flash-lite"
REFUSAL = (
    "Sorry, I had a problem talking to Google Generative AI: 429 RESOURCE_EXHAUSTED. Quota "
    "exceeded for metric: generativelanguage.googleapis.com/generate_content_free_tier_requests, "
    "limit: {limit}, model: {model}\nPlease retry in {back}."
)


class Google:
    """An account, and what it still answers."""

    def __init__(self, hass: HomeAssistant, brain: Brain) -> None:
        self._hass = hass
        self._brain = brain
        self.models = [
            "models/gemini-2.5-flash",
            "models/gemini-2.5-flash-lite",
            USUAL,
            "models/gemini-3.1-flash-lite-preview",
            "models/gemini-3.5-flash-lite",
            "models/gemini-3.8-flash",
        ]
        self.spent: dict[str, str] = {}
        """The models that had enough, and when they are back."""
        self.asked: list[str] = []
        self.limit = 500
        self.in_one_go = True
        """Since 2026.12, the dialog shows everything at once."""
        self.fields: dict[str, Any] = {}
        """Another dialog altogether."""
        self.entry = MockConfigEntry(
            domain=DOMAIN,
            title="Google Generative AI",
            subentries_data=[
                ConfigSubentryDataWithId(
                    data={"recommended": True},
                    subentry_id="first",
                    subentry_type="ai_task_data",
                    title="Google AI Task",
                    unique_id=None,
                )
            ],
        )

    async def start(self) -> None:
        """Add the account to Home Assistant."""

        async def set_up(hass: HomeAssistant, entry: ConfigEntry) -> bool:
            await hass.config_entries.async_forward_entry_setups(entry, [Platform.AI_TASK])
            entry.async_on_unload(entry.add_update_listener(again))
            return True

        async def again(hass: HomeAssistant, entry: ConfigEntry) -> None:
            await hass.config_entries.async_reload(entry.entry_id)

        async def unload(hass: HomeAssistant, entry: ConfigEntry) -> bool:
            return await hass.config_entries.async_unload_platforms(entry, [Platform.AI_TASK])

        async def add_ais(hass: HomeAssistant, entry: ConfigEntry, add: Any) -> None:
            for key, subentry in entry.subentries.items():
                model = subentry.data.get("chat_model", USUAL).removeprefix("models/")
                add([FakeAI(self._answer(model), subentry.title)], config_subentry_id=key)

        module = MockModule(DOMAIN, async_setup_entry=set_up, async_unload_entry=unload)
        # As a custom one: since 2026.12, the others return nothing
        mock_integration(self._hass, module, built_in=False)
        mock_platform(self._hass, f"{DOMAIN}.config_flow", None, built_in=False)
        platform = MockPlatform(async_setup_entry=add_ais)
        mock_platform(self._hass, f"{DOMAIN}.ai_task", platform, built_in=False)
        self.entry.add_to_hass(self._hass)
        assert await self._hass.config_entries.async_setup(self.entry.entry_id)
        await self._hass.async_block_till_done()

    def _answer(self, model: str) -> Any:
        def answer(task: str, instructions: str) -> Answer:
            self.asked.append(model)
            if back := self.spent.get(model):
                return HomeAssistantError(REFUSAL.format(limit=self.limit, model=model, back=back))
            return self._brain(task, instructions)

        return answer

    @contextmanager
    def dialog(self) -> Iterator[None]:
        """Offer the dialog that adds an AI task."""
        google = self

        class AddAI(ConfigSubentryFlow):
            shown = False

            async def async_step_user(
                self, user_input: dict[str, Any] | None = None
            ) -> SubentryFlowResult:
                if user_input is not None and (google.in_one_go or self.shown):
                    return self.async_create_entry(title=user_input.pop("name"), data=user_input)
                fields: dict[Any, Any] = {
                    vol.Required("name", default="Google AI Task"): str,
                    vol.Required("recommended", default=user_input is None): bool,
                }
                if google.in_one_go or user_input is not None:
                    self.shown = True
                    models = SelectSelector(SelectSelectorConfig(options=google.models))
                    fields[vol.Optional("chat_model", default=USUAL)] = models
                    fields[vol.Optional("max_tokens", default=3000)] = int
                shown = google.fields or fields
                return self.async_show_form(step_id="user", data_schema=vol.Schema(shown))

        class Dialogs(ConfigFlow):
            @classmethod
            @callback
            def async_get_supported_subentry_types(
                cls, config_entry: ConfigEntry
            ) -> dict[str, type[ConfigSubentryFlow]]:
                return {"ai_task_data": AddAI}

        with mock_config_flow(DOMAIN, Dialogs):
            yield
