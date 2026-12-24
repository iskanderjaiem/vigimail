"""Setup dialogs.

A mailbox takes an address and a password. A watch takes a sentence: everything else is
worked out from the emails already in the mailbox, shown, and open to correction.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterable, Mapping
from typing import Any, override

import voluptuous as vol

from homeassistant.config_entries import (
    SOURCE_RECONFIGURE,
    SOURCE_USER,
    ConfigEntry,
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    FlowType,
    OptionsFlow,
    SubentryFlowResult,
)
from homeassistant.const import (
    CONF_EMAIL,
    CONF_HOST,
    CONF_LANGUAGE,
    CONF_NAME,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_USERNAME,
    CONF_VERIFY_SSL,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    LanguageSelector,
    LanguageSelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
    TimeSelector,
)

from .alerts import notify_targets, usual_targets
from .assistant import (
    LANGUAGES,
    AIMissingError,
    AIUnavailableError,
    AIUnclearError,
    ai_entities,
    pick_ai,
)
from .const import (
    CONF_AI_ENTITY,
    CONF_AT,
    CONF_BACKUP_AI,
    CONF_DAILY_LIMIT,
    CONF_EXCLUDE,
    CONF_EXPECT,
    CONF_EXPECT_DAY,
    CONF_EXPECT_DAYS,
    CONF_EXPECT_GRACE,
    CONF_FOLDER,
    CONF_FREQUENCY,
    CONF_INSTRUCTION,
    CONF_KEYWORDS,
    CONF_KIND,
    CONF_LIMIT,
    CONF_MASK_PRIVATE,
    CONF_MIN_CHANGE,
    CONF_MONTH_DAY,
    CONF_NOTIFY,
    CONF_ONLY_INCREASE,
    CONF_PERIOD,
    CONF_POLL_MINUTES,
    CONF_READ_ALL,
    CONF_READ_PDF,
    CONF_REMIND_DAYS,
    CONF_SECURITY,
    CONF_SENDERS,
    CONF_SUBJECTS,
    CONF_SUMMARY,
    CONF_VOICE,
    CONF_WEEKDAY,
    DEFAULT_DAILY_LIMIT,
    DEFAULT_POLL_MINUTES,
    DOMAIN,
    LOGGER,
    PERSISTENT,
    SUBENTRY_WATCH,
    Expect,
    Frequency,
    Kind,
    Period,
)
from .coordinator import VigimailCoordinator
from .discovery import Preview, async_preview, async_suggest, expectation
from .mailbox import Mailbox, MailboxAuthError, MailboxError
from .models import WatchConfig
from .providers import (
    BRIDGE,
    Server,
    UnsupportedProviderError,
    async_find_servers,
    password_style,
    split_address,
)
from .review import describe

_GUESS_TIMEOUT = 12
_MISSING = "missing"
_SCHEDULE = "schedule"
_HELP = {
    "google_url": "https://myaccount.google.com/apppasswords",
    "apple_url": "https://account.apple.com/account/manage",
    "yahoo_url": "https://login.yahoo.com/account/security",
}
_AI_HELP = {
    "gemini_url": (
        "https://my.home-assistant.io/redirect/config_flow_start/"
        "?domain=google_generative_ai_conversation"
    ),
    "ollama_url": "https://my.home-assistant.io/redirect/config_flow_start/?domain=ollama",
}

_TEXT = TextSelector()
_TEXTS = TextSelector(TextSelectorConfig(multiple=True))
_LONG_TEXT = TextSelector(TextSelectorConfig(multiline=True))
_PASSWORD = TextSelector(
    TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="current-password")
)
_YES_NO = BooleanSelector()


def _number(low: float, high: float, unit: str | None = None) -> NumberSelector:
    config = NumberSelectorConfig(min=low, max=high, step=1, mode=NumberSelectorMode.BOX)
    if unit:
        config["unit_of_measurement"] = unit
    return NumberSelector(config)


def _choice(key: str, options: list[str]) -> SelectSelector:
    return SelectSelector(
        SelectSelectorConfig(options=options, translation_key=key, mode=SelectSelectorMode.DROPDOWN)
    )


_READING = "reading"
_EVERYTHING = "everything"
_WATCHES = "watches"
_READING_CHOICE = SelectSelector(
    SelectSelectorConfig(
        options=[_EVERYTHING, _WATCHES], translation_key=_READING, mode=SelectSelectorMode.LIST
    )
)


def _notify_selector(hass: HomeAssistant, chosen: Iterable[str] = ()) -> SelectSelector:
    targets = {PERSISTENT: "Home Assistant"} | notify_targets(hass)
    # A phone that is gone can still be unticked
    targets = {target: target for target in chosen if target not in targets} | targets
    options = [SelectOptionDict(value=value, label=label) for value, label in targets.items()]
    return SelectSelector(
        SelectSelectorConfig(options=options, multiple=True, mode=SelectSelectorMode.LIST)
    )


class VigimailConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a mailbox."""

    VERSION = 1

    def __init__(self) -> None:
        """Start empty."""
        self._email = ""
        self._password = ""
        self._servers: list[Server] = []
        self._data: dict[str, Any] = {}

    @staticmethod
    @callback
    @override
    def async_get_options_flow(config_entry: ConfigEntry) -> VigimailOptionsFlow:
        """Change how a mailbox is followed."""
        return VigimailOptionsFlow()

    @classmethod
    @callback
    @override
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        """Add watches to a mailbox."""
        return {SUBENTRY_WATCH: WatchFlow}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the address."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._email = user_input[CONF_EMAIL].strip()
            local, domain = split_address(self._email)
            if not local or "." not in domain or " " in self._email:
                errors[CONF_EMAIL] = "invalid_email"
            else:
                # Someone who closed the window halfway may start over
                await self.async_set_unique_id(self._email.lower(), raise_on_progress=False)
                self._abort_if_unique_id_configured()
                try:
                    self._servers = await async_find_servers(self.hass, self._email)
                except UnsupportedProviderError as err:
                    errors[CONF_EMAIL] = str(err)
                else:
                    return await self._ask_password()
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(
                    {
                        vol.Required(CONF_EMAIL): TextSelector(
                            TextSelectorConfig(type=TextSelectorType.EMAIL, autocomplete="email")
                        )
                    }
                ),
                user_input,
            ),
            errors=errors,
        )

    async def _ask_password(self) -> ConfigFlowResult:
        """Explain the password with the words of the provider."""
        if self._servers[0] is BRIDGE:
            return await self.async_step_server()
        style = password_style(self._servers[0]) if len(self._servers) == 1 else "other"
        return await getattr(self, f"async_step_password_{style}")()

    async def async_step_password_google(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a Google app password."""
        return await self._password_step("password_google", user_input)

    async def async_step_password_apple(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for an Apple app-specific password."""
        return await self._password_step("password_apple", user_input)

    async def async_step_password_yahoo(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a Yahoo app password."""
        return await self._password_step("password_yahoo", user_input)

    async def async_step_password_other(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the password of any other provider."""
        return await self._password_step("password_other", user_input)

    async def _password_step(
        self, step_id: str, user_input: dict[str, Any] | None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            self._password = user_input[CONF_PASSWORD].strip()
            if step_id == "password_google":
                # Google shows the 16 letters in four groups
                self._password = "".join(self._password.split())
            problem = "cannot_connect"
            for server in self._servers:
                guess = len(self._servers) > 1
                problem = await self._try(server, timeout=_GUESS_TIMEOUT if guess else None)
                if not problem:
                    return await self.async_step_preferences()
                if problem == "invalid_auth":
                    break
            if problem == "cannot_connect":
                return await self.async_step_server()
            errors["base"] = problem
        return self.async_show_form(
            step_id=step_id,
            data_schema=vol.Schema({vol.Required(CONF_PASSWORD): _PASSWORD}),
            description_placeholders={"email": self._email, **_HELP},
            errors=errors,
        )

    async def async_step_server(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the server when it cannot be found."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._password = user_input.get(CONF_PASSWORD) or self._password
            problem = await self._try(
                Server(
                    user_input[CONF_HOST].strip(),
                    int(user_input[CONF_PORT]),
                    user_input[CONF_SECURITY],
                ),
                username=user_input[CONF_USERNAME].strip(),
                verify_ssl=user_input[CONF_VERIFY_SSL],
            )
            if not problem:
                return await self.async_step_preferences()
            errors["base"] = problem
        first = self._servers[0] if self._servers else Server("")
        suggested = user_input or {
            CONF_HOST: first.host,
            CONF_PORT: first.port,
            CONF_SECURITY: first.security,
            CONF_USERNAME: self._email,
            CONF_VERIFY_SSL: first is not BRIDGE,
        }
        return self.async_show_form(
            step_id="server",
            data_schema=self.add_suggested_values_to_schema(_server_schema(), suggested),
            errors=errors,
        )

    async def _try(
        self,
        server: Server,
        *,
        username: str | None = None,
        verify_ssl: bool = True,
        timeout: float | None = None,  # noqa: ASYNC109 - for the socket, not for a task
    ) -> str:
        """Sign in. Return what went wrong, or nothing."""
        if username is None:
            local, _ = split_address(self._email)
            username = local if server.username == "local" else self._email
        settings: dict[str, Any] = {
            CONF_HOST: server.host,
            CONF_PORT: server.port,
            CONF_SECURITY: server.security,
            CONF_USERNAME: username,
            CONF_PASSWORD: self._password,
            CONF_VERIFY_SSL: verify_ssl,
        }
        mailbox = Mailbox(**settings, **({"timeout": timeout} if timeout else {}))
        try:
            folder = await self.hass.async_add_executor_job(mailbox.check)
        except MailboxAuthError as err:
            LOGGER.debug("Sign-in refused by %s: %s", server.host, err)
            return "invalid_auth"
        except MailboxError as err:
            LOGGER.debug("No answer from %s: %s", server.host, err)
            return "cannot_connect"
        self._data = {CONF_EMAIL: self._email, **settings, CONF_FOLDER: folder}
        return ""

    async def async_step_preferences(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask what the AI may read, who may ask, and who to tell."""
        errors: dict[str, str] = {}
        if user_input is not None and _READING not in user_input:
            errors[_READING] = "choose_reading"
        elif user_input is not None:
            return self.async_create_entry(
                title=self._email,
                data=self._data,
                description="in_menu",
                options={
                    CONF_READ_ALL: user_input[_READING] == _EVERYTHING,
                    CONF_VOICE: user_input[CONF_VOICE],
                    CONF_NOTIFY: user_input.get(CONF_NOTIFY) or [PERSISTENT],
                    CONF_AI_ENTITY: user_input.get(CONF_AI_ENTITY),
                    CONF_DAILY_LIMIT: DEFAULT_DAILY_LIMIT,
                    CONF_POLL_MINUTES: DEFAULT_POLL_MINUTES,
                    CONF_MASK_PRIVATE: True,
                },
            )
        fields: dict[Any, Any] = {
            # Optional, or the first answer would already be chosen: the person has to say it
            vol.Optional(_READING): _READING_CHOICE,
            vol.Required(CONF_VOICE, default=True): _YES_NO,
            vol.Required(CONF_NOTIFY, default=usual_targets(self.hass)): _notify_selector(
                self.hass
            ),
        }
        if len(readers := ai_entities(self.hass)) > 1:
            fields[vol.Required(CONF_AI_ENTITY, default=pick_ai(self.hass, None))] = EntitySelector(
                EntitySelectorConfig(include_entities=readers)
            )
        return self.async_show_form(
            step_id="preferences",
            data_schema=self.add_suggested_values_to_schema(vol.Schema(fields), user_input),
            errors=errors,
            last_step=True,
        )

    @override
    async def async_on_create_entry(self, result: ConfigFlowResult) -> ConfigFlowResult:
        """Go straight on to the first watch, when nothing else is to be read."""
        entry = result["result"]
        if entry.state is ConfigEntryState.LOADED and not entry.options[CONF_READ_ALL]:
            flow = await self.hass.config_entries.subentries.async_init(
                (entry.entry_id, SUBENTRY_WATCH), context={"source": SOURCE_USER}
            )
            result["next_flow"] = (FlowType.CONFIG_SUBENTRIES_FLOW, flow["flow_id"])
        return result

    # ------------------------------------------------------------------- later changes

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Ask again when the password stopped working."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the new password."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            problem = await self._try_entry(entry, user_input)
            if not problem:
                return self.async_update_reload_and_abort(entry, data=self._data)
            errors["base"] = problem
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_PASSWORD): _PASSWORD}),
            description_placeholders={"email": entry.data[CONF_EMAIL]},
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the server or the password."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            problem = await self._try_entry(entry, user_input)
            if not problem:
                return self.async_update_reload_and_abort(entry, data=self._data)
            errors["base"] = problem
        known = {key: value for key, value in entry.data.items() if key != CONF_PASSWORD}
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(_server_schema(), user_input or known),
            errors=errors,
        )

    async def _try_entry(self, entry: ConfigEntry, user_input: dict[str, Any]) -> str:
        settings = {
            **entry.data,
            **{key: value for key, value in user_input.items() if value != ""},
        }
        self._email = entry.data[CONF_EMAIL]
        self._password = settings[CONF_PASSWORD].strip()
        server = Server(settings[CONF_HOST], int(settings[CONF_PORT]), settings[CONF_SECURITY])
        if password_style(server) == "google":
            self._password = "".join(self._password.split())
        return await self._try(
            server, username=settings[CONF_USERNAME], verify_ssl=settings[CONF_VERIFY_SSL]
        )


def _server_schema() -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_HOST): _TEXT,
            vol.Required(CONF_PORT, default=993): _number(1, 65535),
            vol.Required(CONF_SECURITY, default="ssl"): _choice(
                CONF_SECURITY, ["ssl", "starttls", "none"]
            ),
            vol.Required(CONF_USERNAME): _TEXT,
            vol.Optional(CONF_PASSWORD): _PASSWORD,
            vol.Required(CONF_VERIFY_SSL, default=True): _YES_NO,
        }
    )


class VigimailOptionsFlow(OptionsFlow):
    """Change how a mailbox is followed."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Show the settings."""
        if user_input is not None:
            return self.async_create_entry(
                data={
                    **self.config_entry.options,
                    CONF_READ_ALL: user_input[_READING] == _EVERYTHING,
                    CONF_VOICE: user_input[CONF_VOICE],
                    CONF_LANGUAGE: user_input.get(CONF_LANGUAGE),
                    CONF_AI_ENTITY: user_input.get(CONF_AI_ENTITY),
                    CONF_BACKUP_AI: user_input.get(CONF_BACKUP_AI),
                    CONF_NOTIFY: user_input.get(CONF_NOTIFY) or [PERSISTENT],
                    CONF_DAILY_LIMIT: int(user_input[CONF_DAILY_LIMIT]),
                    CONF_POLL_MINUTES: int(user_input[CONF_POLL_MINUTES]),
                    CONF_MASK_PRIVATE: user_input[CONF_MASK_PRIVATE],
                }
            )
        options = self.config_entry.options
        # A list without any entity would offer all of them
        chosen = {options.get(CONF_AI_ENTITY), options.get(CONF_BACKUP_AI)}
        readers = ({*ai_entities(self.hass)} | chosen) - {None}
        selector = EntitySelector(EntitySelectorConfig(include_entities=sorted(readers)))
        ai: dict[Any, Any] = {vol.Optional(CONF_AI_ENTITY): selector}
        if len(readers) > 1:
            ai[vol.Optional(CONF_BACKUP_AI)] = selector
        # The page may have found one with its country, such as `pt-BR`
        languages = {*LANGUAGES, options.get(CONF_LANGUAGE)} - {None}
        schema = vol.Schema(
            {
                vol.Required(_READING): _READING_CHOICE,
                vol.Required(CONF_VOICE, default=False): _YES_NO,
                vol.Optional(CONF_LANGUAGE): LanguageSelector(
                    LanguageSelectorConfig(languages=sorted(languages), native_name=True)
                ),
                vol.Required(CONF_NOTIFY, default=[PERSISTENT]): _notify_selector(
                    self.hass, options.get(CONF_NOTIFY, ())
                ),
                **(ai if readers else {}),
                vol.Required(CONF_DAILY_LIMIT, default=DEFAULT_DAILY_LIMIT): _number(1, 5000),
                vol.Required(CONF_POLL_MINUTES, default=DEFAULT_POLL_MINUTES): _number(
                    5, 1440, "min"
                ),
                vol.Required(CONF_MASK_PRIVATE, default=True): _YES_NO,
            }
        )
        shown = {**options, _READING: _EVERYTHING if options.get(CONF_READ_ALL) else _WATCHES}
        return self.async_show_form(
            step_id="init", data_schema=self.add_suggested_values_to_schema(schema, shown)
        )


class WatchFlow(ConfigSubentryFlow):
    """Add a watch, or change one."""

    def __init__(self) -> None:
        """Start empty."""
        self._request = ""
        self._name = ""
        self._data: dict[str, Any] = {}
        self._preview = Preview()
        self._task: asyncio.Task[None] | None = None
        self._problem = ""

    @property
    def _coordinator(self) -> VigimailCoordinator:
        coordinator: VigimailCoordinator = self._get_entry().runtime_data
        return coordinator

    @property
    def _ready(self) -> bool:
        return self._get_entry().state is ConfigEntryState.LOADED

    # ------------------------------------------------------------------ in one sentence

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Ask what to keep an eye on."""
        if not self._ready:
            return self.async_abort(reason="mailbox_not_ready")
        if self._coordinator.ai_entity is None:
            return await self.async_step_no_ai()
        errors: dict[str, str] = {}
        if self._problem:
            errors["base"], self._problem = self._problem, ""
        elif user_input is not None:
            self._request = user_input[CONF_INSTRUCTION].strip()
            if len(self._request) >= 5:
                self._name, self._data = "", {}
                return await self.async_step_think()
            errors[CONF_INSTRUCTION] = "too_short"
        schema = vol.Schema({vol.Required(CONF_INSTRUCTION): _LONG_TEXT})
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                schema, {CONF_INSTRUCTION: self._request}
            ),
            errors=errors,
        )

    async def async_step_no_ai(self, _: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Explain what an AI is needed for."""
        return self.async_show_menu(
            step_id="no_ai", menu_options=["user", "manual"], description_placeholders=_AI_HELP
        )

    async def async_step_manual(self, _: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Set up a watch for missing emails, which needs no AI."""
        self._data = {CONF_KIND: Kind.ABSENCE, CONF_INSTRUCTION: ""}
        return await self.async_step_adjust()

    async def async_step_think(self, _: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Understand the request and look through the mailbox."""
        if self._task is None:
            self._task = self.hass.async_create_task(self._think(), "vigimail setup")
        if not self._task.done():
            return self.async_show_progress(
                step_id="think",
                progress_action="search" if self._data else "think",
                progress_task=self._task,
            )
        try:
            await self._task
        except AIMissingError:
            self._problem = "ai_missing"
        except AIUnavailableError as err:
            LOGGER.warning("The AI did not answer during the setup: %s", err)
            self._problem = "ai_down"
        except AIUnclearError:
            self._problem = "ai_unclear"
        except MailboxError as err:
            LOGGER.warning("The mailbox did not answer during the setup: %s", err)
            self._problem = "cannot_connect"
        finally:
            self._task = None
        if self._problem:
            # Back to where the person came from, with what they typed
            back = "adjust" if self._data else "user"
            return self.async_show_progress_done(next_step_id=back)
        found = "review" if self._preview.headers else "review_empty"
        return self.async_show_progress_done(next_step_id=found)

    async def _think(self) -> None:
        coordinator = self._coordinator
        fresh = not self._data
        if fresh:
            async with coordinator.async_signed_in():
                name, data, _ = await async_suggest(coordinator, self._request)
                self._preview = await async_preview(
                    coordinator, self._watch(name, data), try_pdf=True
                )
            if self._preview.read_pdf:
                data[CONF_READ_PDF] = True
            self._name = name
            self._data = data | expectation(Kind(data[CONF_KIND]), self._preview.cadence)
        else:
            read = coordinator.ai_entity is not None
            watch = self._watch(self._name, self._data)
            async with coordinator.async_signed_in():
                self._preview = await async_preview(coordinator, watch, read=read)

    @staticmethod
    def _watch(name: str, data: dict[str, Any]) -> WatchConfig:
        return WatchConfig.from_data("preview", name, data)

    # --------------------------------------------------------------------------- review

    async def async_step_review(self, _: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Show what was understood and found."""
        return self._show_review("review", ["save", "adjust", "rephrase"])

    async def async_step_review_empty(self, _: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Tell that no past email matches."""
        return self._show_review("review_empty", ["adjust", "rephrase", "save"])

    def _show_review(self, step_id: str, options: list[str]) -> SubentryFlowResult:
        if self.source == SOURCE_RECONFIGURE:
            options.remove("rephrase")
        return self.async_show_menu(
            step_id=step_id,
            menu_options=options,
            description_placeholders=describe(
                self._coordinator, self._watch(self._name, self._data), self._preview
            ),
        )

    async def async_step_rephrase(self, _: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Start over with other words."""
        self._data = {}
        return await self.async_step_user()

    async def async_step_save(self, _: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Keep the watch."""
        if self.source == SOURCE_RECONFIGURE:
            return self.async_update_and_abort(
                self._get_entry(),
                self._get_reconfigure_subentry(),
                title=self._name,
                data=self._data,
            )
        return self.async_create_entry(title=self._name, data=self._data)

    # ----------------------------------------------------------------------- fine tuning

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Change a watch."""
        if not self._ready:
            return self.async_abort(reason="mailbox_not_ready")
        subentry = self._get_reconfigure_subentry()
        self._name, self._data = subentry.title, dict(subentry.data)
        return await self.async_step_adjust()

    async def async_step_adjust(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Correct what to follow, and where."""
        errors: dict[str, str] = {}
        if self._problem:
            errors["base"], self._problem = self._problem, ""
        elif user_input is not None:
            self._name = user_input[CONF_NAME].strip()
            for key in (CONF_SENDERS, CONF_SUBJECTS, CONF_KEYWORDS, CONF_EXCLUDE):
                user_input[key] = [
                    text.strip() for text in user_input.get(key) or [] if text.strip()
                ]
            self._data |= {key: value for key, value in user_input.items() if key != CONF_NAME}
            if any(user_input[key] for key in (CONF_SENDERS, CONF_SUBJECTS, CONF_KEYWORDS)):
                return await self.async_step_details()
            errors["base"] = "no_filter"
        kinds = [Kind.ABSENCE] if self._coordinator.ai_entity is None else list(Kind)
        schema = vol.Schema(
            {
                vol.Required(CONF_NAME): _TEXT,
                vol.Required(CONF_KIND): _choice(CONF_KIND, [kind.value for kind in kinds]),
                vol.Optional(CONF_INSTRUCTION): _LONG_TEXT,
                vol.Optional(CONF_SENDERS): _TEXTS,
                vol.Optional(CONF_SUBJECTS): _TEXTS,
                vol.Optional(CONF_KEYWORDS): _TEXTS,
                vol.Optional(CONF_EXCLUDE): _TEXTS,
                vol.Required(CONF_READ_PDF, default=False): _YES_NO,
            }
        )
        return self.async_show_form(
            step_id="adjust",
            data_schema=self.add_suggested_values_to_schema(
                schema, {CONF_NAME: self._name, **self._data, **(user_input or {})}
            ),
            errors=errors,
            last_step=False,
        )

    async def async_step_details(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Correct when to speak up."""
        kind = Kind(self._data[CONF_KIND])
        if user_input is not None:
            for part in (_MISSING, _SCHEDULE):
                user_input |= user_input.pop(part, {})
            if CONF_REMIND_DAYS in user_input:
                days = [day for day in user_input[CONF_REMIND_DAYS] if day.isdecimal()]
                user_input[CONF_REMIND_DAYS] = [int(day) for day in days]
            self._data |= user_input
            return await self.async_step_think()
        watch = self._watch(self._name, self._data)
        fields: dict[Any, Any] = {}
        if kind is Kind.CHANGE:
            fields[vol.Required(CONF_MIN_CHANGE, default=watch.min_change)] = _number(0, 1000, "%")
            fields[vol.Required(CONF_ONLY_INCREASE, default=watch.only_increase)] = _YES_NO
        elif kind is Kind.DATES:
            days = [str(day) for day in sorted({60, 30, 14, 7, 3, 1, 0, *watch.remind_days})]
            fields[
                vol.Required(CONF_REMIND_DAYS, default=[str(day) for day in watch.remind_days])
            ] = SelectSelector(
                SelectSelectorConfig(
                    options=days, multiple=True, custom_value=True, mode=SelectSelectorMode.DROPDOWN
                )
            )
        elif kind is Kind.TOTAL:
            fields[vol.Required(CONF_PERIOD, default=watch.period)] = _choice(
                CONF_PERIOD, [period.value for period in Period]
            )
            fields[vol.Required(CONF_LIMIT, default=watch.limit)] = NumberSelector(
                NumberSelectorConfig(min=0, step="any", mode=NumberSelectorMode.BOX)
            )
            fields[vol.Required(CONF_SUMMARY, default=watch.summary)] = _YES_NO
        if kind in (Kind.CHANGE, Kind.ABSENCE):
            fields[vol.Required(_MISSING)] = section(
                _missing_schema(watch), {"collapsed": kind is Kind.CHANGE}
            )
        # Folded, unless it is all there is to see
        fields[vol.Required(_SCHEDULE)] = section(
            _schedule_schema(watch), {"collapsed": bool(fields)}
        )
        languages = self._coordinator.languages
        spoken = watch.language or languages.get().language
        fields[vol.Required(CONF_LANGUAGE, default=spoken)] = LanguageSelector(
            LanguageSelectorConfig(languages=sorted({*languages.codes, spoken}), native_name=True)
        )
        return self.async_show_form(
            step_id="details", data_schema=vol.Schema(fields), last_step=False
        )


def _missing_schema(watch: WatchConfig) -> vol.Schema:
    expect = [Expect.MONTH_DAY, Expect.SILENCE]
    if watch.kind is Kind.CHANGE:
        expect.insert(0, Expect.NEVER)
    default = watch.expect if watch.expect in expect else Expect.SILENCE
    return vol.Schema(
        {
            vol.Required(CONF_EXPECT, default=default): _choice(
                CONF_EXPECT, [one.value for one in expect]
            ),
            vol.Required(CONF_EXPECT_DAY, default=watch.expect_day): _number(1, 31),
            vol.Required(CONF_EXPECT_GRACE, default=watch.expect_grace): _number(0, 20),
            vol.Required(CONF_EXPECT_DAYS, default=watch.expect_days): _number(1, 800),
        }
    )


def _schedule_schema(watch: WatchConfig) -> vol.Schema:
    at = {vol.Required(CONF_AT, default=watch.at): TimeSelector()}
    if watch.kind is Kind.ABSENCE:
        return vol.Schema(at)
    return vol.Schema(
        {
            vol.Required(CONF_FREQUENCY, default=watch.frequency): _choice(
                CONF_FREQUENCY, [one.value for one in Frequency]
            ),
            vol.Required(CONF_WEEKDAY, default=str(watch.weekday)): _choice(
                CONF_WEEKDAY, [str(day) for day in range(7)]
            ),
            vol.Required(CONF_MONTH_DAY, default=watch.month_day): _number(1, 31),
            **at,
        }
    )
