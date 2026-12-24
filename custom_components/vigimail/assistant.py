"""Everything that is asked to the AI, and the checks on what it answers.

The AI is whichever one Home Assistant is set up with, through its AI Task entities. It
never gets a tool: it reads, and answers with data. What it answers is not taken at face
value: an amount or a date has to be written in the email.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterable, Sequence
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
import hashlib
import json
import re
from typing import Any

import voluptuous as vol

from homeassistant.components import ai_task
from homeassistant.components.ai_task import AITaskEntityFeature
from homeassistant.const import ATTR_FRIENDLY_NAME, ATTR_SUPPORTED_FEATURES, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    ObjectSelector,
    ObjectSelectorConfig,
    SelectSelector,
    SelectSelectorConfig,
    TextSelector,
)
from homeassistant.util import dt as dt_util

from . import prompts
from .actions import MOST_MINUTES, Action, When
from .allowance import Told
from .amounts import (
    NUMBER_RE,
    Amount,
    date_agrees,
    decimal_separator,
    parse_amount,
    parse_number,
    squash,
    unit_near,
)
from .const import LOGGER, Kind, Need, Period, Topic
from .devices import COLORS, Choice, asked, choices, sensors, table
from .mailbox import MailHeader
from .mailtext import harmless
from .models import Item, Reading, WatchConfig
from .moments import Moment, holds_hour, parse_moment, write_moment

_TIMEOUT = 150
# Somebody is waiting during the setup: several short tries, since free plans are
# sometimes overloaded
_SETUP_TRIES = (40, 60, 60)
_PAUSE = 4
# These answer in a few seconds. When they do not, asking again helps more than waiting
_ONLINE = {
    "anthropic", "cloud", "google_generative_ai_conversation", "open_router", "openai_conversation"
}  # fmt: skip
_ONLINE_SECONDS = 7
# Some say when they go on: "Please retry in 7h27m4.7s", "Please try again in 20s"
_BACK_IN = re.compile(
    r"try (?:again )?in (?:(\d+)h)?(?:(\d+)m(?!s))?(?:(\d+)(?:\.\d+)?s)?", re.IGNORECASE
)
# "free_tier_requests, limit: 500", "requests per day (RPD): Limit 200"
_SO_MANY = re.compile(r"requests?[^.;*]{0,60}?\blimit:? (\d+)", re.IGNORECASE)
_FREE = re.compile(r"free[_ -](?:tier|plan)", re.IGNORECASE)
_MODEL = re.compile(r"\bmodel: ([\w./-]*\w)", re.IGNORECASE)
# Somebody who is there waits that long, rather than having to ask again
_SHORT_BREAK = timedelta(seconds=30)
_LEAST_PATIENCE = 40
# How the texts of Vigimail address the person
_MANNERS = {"de": "du", "en": "you", "es": "tú", "fr": "vous", "it": "tu", "nl": "je"}
# The model rambled or broke off: asking again right away makes sense
_HICCUP = re.compile(r"max_tokens|structured response|json", re.IGNORECASE)
_HOUR = re.compile(r"(?<![\d:])([01]?\d|2[0-3])\s?[:h]\s?([0-5]\d)(?![\d:])")
_DAY = re.compile(r"(?<!\d)\d{1,2}([./-])\d{1,2}\1(?:\d{4}|\d{2})?(?!\d)|(?<!\d)\d{4}-\d\d-\d\d")
_GROUPS = re.compile(r"(?<=\d)[\s.,'\u2019-](?=\d)")
_SEASON = timedelta(days=60)
_EMAIL_NUMBER = re.compile(r"e-?mail\s*#?(\d+)", re.IGNORECASE)
_BUSY = re.compile(r"\b(?:502|503|529)\b|overloaded|high demand", re.IGNORECASE)
LANGUAGES = {
    "ar": "Arabic", "cs": "Czech", "da": "Danish", "de": "German", "el": "Greek", "en": "English",
    "es": "Spanish", "fi": "Finnish", "fr": "French", "he": "Hebrew", "hu": "Hungarian",
    "it": "Italian", "ja": "Japanese", "ko": "Korean", "nb": "Norwegian", "nl": "Dutch",
    "pl": "Polish", "pt": "Portuguese", "ro": "Romanian", "ru": "Russian", "sv": "Swedish",
    "tr": "Turkish", "uk": "Ukrainian", "zh": "Chinese",
}  # fmt: skip

# Small words, enough to recognise a language in a sentence
_SMALL_WORDS = {
    "de": "der die das den dem ein eine mein meine meinen meiner mir mich wenn und im in ist zu",
    "en": "the my me our when if of from to and is are any tell look out put for in on with",
    "es": "el la los las un una de del mis mi me cuando si y en para con por es",
    "fr": "le la les l d un une de du des mes mon ma moi quand si et en dans sur pour avec sans n",
    "it": "il lo la i gli le l un una di del della dei delle mie mia mio mi quando se e nel per",
    "nl": "de het een van mijn me mij wanneer als en in op is voor met niet er",
    "pt": "o a os as um uma de do da dos das meus minhas meu minha me quando se e no na para com",
}

_TEXT = TextSelector()
_YES_NO = BooleanSelector()
_NUMBER = NumberSelector(NumberSelectorConfig(min=0, mode=NumberSelectorMode.BOX, step="any"))
_MOST_ACTIONS = 4


class AIMissingError(Exception):
    """Home Assistant has no AI that can do the job."""


class DailyLimitError(Exception):
    """The AI answered enough questions for today."""


class AIUnavailableError(Exception):
    """The AI did not answer. Trying later makes sense."""


class AISpentError(AIUnavailableError):
    """The AI has answered all it may for now, and says when it goes on."""

    def __init__(self, reason: str, wait: timedelta, told: Told | None = None) -> None:
        """Remember when to ask again."""
        super().__init__(reason)
        self.wait = wait
        self.back = dt_util.utcnow() + wait
        self.told = told or Told()


class AIBusyError(AIUnavailableError):
    """The AI has too much to do. Trying again in a moment makes sense."""


class AIFullError(AIBusyError):
    """The AI sent the question back: it has too many of them. It rarely lasts."""


class AIUnclearError(Exception):
    """The AI answered something the email does not say."""


@dataclass(slots=True)
class Understanding:
    """What the AI made of a request."""

    name: str
    kind: Kind
    words: list[str]
    period: Period = Period.MONTH
    limit: float = 0
    min_change: float = 0
    only_increase: bool = False
    read_pdf: bool = False
    language: str = ""
    anyone: bool = False
    """The next email may come from a sender nobody knows yet."""
    phrases: list[str] = field(default_factory=list)
    """What the text of such an email holds."""
    remind: bool = True
    """The dates are for a person, not only for the home."""
    then: str = ""
    """What the home has to do, in the words of the person."""


@dataclass(slots=True)
class Letter:
    """An email ready to be read, with what its sender planned before."""

    header: MailHeader
    text: str
    moments: list[Moment] = field(default_factory=list)


@dataclass(slots=True)
class Gist:
    """What an email says, in a few words."""

    summary: str = ""
    need: Need = Need.NONE
    topic: Topic = Topic.OTHER
    amount: Item | None = None
    planned: Item | None = None
    cancelled: list[str] = field(default_factory=list)
    """The moments this email calls off."""
    outdated: list[str] = field(default_factory=list)
    """The emails before it, from the same sender, whose date it moves or calls off."""


@dataclass(slots=True)
class Search:
    """A first answer, or where to look for a better one."""

    answer: str = ""
    certain: bool = False
    lines: list[int] = field(default_factory=list)
    searches: list[str] = field(default_factory=list)
    since: date | None = None


@dataclass(slots=True)
class Group:
    """Emails that look alike."""

    sender: str
    sender_name: str
    subject: str
    count: int
    last: datetime


@callback
def ai_entities(hass: HomeAssistant) -> list[str]:
    """Return the AI entities that can read a text."""
    return [
        state.entity_id
        for state in hass.states.async_all(ai_task.DOMAIN)
        if state.attributes.get(ATTR_SUPPORTED_FEATURES, 0) & AITaskEntityFeature.GENERATE_DATA
    ]


@callback
def pick_ai(hass: HomeAssistant, chosen: str | None, last: str | None = None) -> str | None:
    """Return the AI to use.

    A chosen AI is never swapped for another one: it may have been chosen because it is
    local, and emails must not leave the house behind the person's back. For the same
    reason, the last one is kept when a new one shows up.
    """
    if chosen:
        return chosen
    preferences = hass.data.get(ai_task.DATA_PREFERENCES)
    preferred = getattr(preferences, "gen_data_entity_id", None)
    if preferred and hass.states.get(preferred):
        return str(preferred)
    if last and hass.states.get(last):
        return last
    return next(iter(ai_entities(hass)), None)


@callback
def ai_key(hass: HomeAssistant, entity_id: str) -> str:
    """Identify an AI with its settings: another model has another limit."""
    entry = er.async_get(hass).async_get(entity_id)
    account = hass.config_entries.async_get_entry(entry.config_entry_id or "") if entry else None
    if entry is None or account is None:
        return entity_id
    subentry = account.subentries.get(entry.config_subentry_id or "")
    settings = subentry.data if subentry else account.options
    mark = repr(sorted(settings.items(), key=lambda item: item[0])).encode()
    return f"{entity_id} {hashlib.sha1(mark, usedforsecurity=False).hexdigest()[:8]}"


@callback
def ai_name(hass: HomeAssistant, entity_id: str | None) -> str:
    """Return the name of an AI, to show who reads the emails."""
    if entity_id is None:
        return "-"
    state = hass.states.get(entity_id)
    return str(state.attributes.get(ATTR_FRIENDLY_NAME, entity_id)) if state else entity_id


def _objects(**fields: bool) -> ObjectSelector:
    """Return a list of small records. The value tells if a field is required."""
    return ObjectSelector(
        ObjectSelectorConfig(
            multiple=True,
            fields={
                name: {"label": name, "required": required, "selector": {"text": {}}}
                for name, required in fields.items()
            },
        )
    )


def _parse(data: Any) -> dict[str, Any]:
    """Accept an object, or the text of one."""
    if isinstance(data, str):
        start, end = data.find("{"), data.rfind("}")
        if start < 0 or end < start:
            raise AIUnclearError("The answer holds no data")
        try:
            data = json.loads(data[start : end + 1])
        except ValueError as err:
            raise AIUnclearError("The answer is not valid JSON") from err
    if not isinstance(data, dict):
        raise AIUnclearError("The answer is not an object")
    return data


def _float(value: Any) -> float:
    try:
        return max(0.0, float(value or 0))
    except TypeError, ValueError:
        return 0.0


def _is_quoted(written: str, content: str) -> bool:
    """Return if an email holds these words, even put together from several lines."""
    if squash(written) in squash(content):
        return True
    numbers = re.findall(r"\d+", written)
    return bool(numbers) and set(numbers) <= set(re.findall(r"\d+", content))


def _coming_year(day: date, sent: date, written: str) -> date:
    """Correct `8 January` in an email of December: it is the next one."""
    if day > sent - timedelta(days=60) or str(day.year) in written:
        return day
    with suppress(ValueError):
        following = day.replace(year=day.year + 1)
        if sent <= following <= sent + timedelta(days=300):
            return following
    return day


def _lasts(item: Item) -> timedelta:
    """Return how long something lasts, in days."""
    start, end = parse_moment(item.start), parse_moment(item.end)
    return end[0] - start[0] if start and end else timedelta(0)


def _pointed(answer: Any, moments: Sequence[Moment]) -> list[Moment]:
    """Return the moments an answer points at, by their numbers or by their names."""
    text = _EMAIL_NUMBER.sub(" ", str(answer or ""))
    numbers = {int(number) for number in re.findall(r"\d+", text)}
    pointed = [moment for index, moment in enumerate(moments, start=1) if index in numbers]
    if pointed or not (named := squash(text)):
        return pointed
    return [moment for moment in moments if squash(moment.label) in named]


def _has_number(text: str, value: float, decimal: str | None) -> bool:
    if any(
        (number := parse_number(match[1], decimal)) is not None
        and abs(number - abs(value)) < 0.0005
        for match in NUMBER_RE.finditer(text)
    ):
        return True
    split = re.finditer(r"\d{1,6}\s?[€$£]\s?\d{2}(?!\d)", text)
    return any(
        (amount := parse_amount(match[0])) is not None and abs(amount.value - abs(value)) < 0.0005
        for match in split
    )


def _full_unit(content: str, amount: Amount, decimal: str | None, currency: str) -> str | None:
    """Return the unit of an amount, with the `per kWh` that the answer may have left out."""
    for match in NUMBER_RE.finditer(content):
        if parse_number(match[1], decimal) == amount.value:
            unit = unit_near(content, match.start(), match.end(), currency)
            if unit and unit.startswith(f"{amount.unit}/"):
                return unit
    return amount.unit


def _word_list(answer: Any, shortest: int) -> list[str]:
    """Read words separated by commas. The very short ones would be found everywhere."""
    words = answer if isinstance(answer, list) else re.split(r"[,;\n]", str(answer or ""))
    cleaned = [harmless(word, 40).strip(" .\"'") for word in words]
    return list(dict.fromkeys(word for word in cleaned if len(word) >= shortest))[:12]


def _choice[T: (Need, Topic, When)](kind: type[T], answer: Any, fallback: T) -> T:
    try:
        return kind(str(answer or "").strip().lower())
    except ValueError:
        return fallback


def _numbers(answer: Any) -> list[int]:
    return [int(number) for number in re.findall(r"\d+", str(answer or ""))]


def _enough(err: HomeAssistantError) -> AISpentError | None:
    """Return what the AI says about its own limit, nothing when it is something else."""
    # Some integrations keep what the AI says for the log
    said = f"{err} {err.__cause__ or ''}"
    found = _BACK_IN.search(said)
    hours, minutes, seconds = (int(part or 0) for part in found.groups()) if found else (0, 0, 0)
    wait = timedelta(hours=hours, minutes=minutes, seconds=seconds)
    if not wait:
        return None
    limit = max((int(number) for number in _SO_MANY.findall(said)), default=0)
    model = _MODEL.search(said)
    told = Told(limit, bool(_FREE.search(said)), model[1] if model else "")
    return AISpentError(str(err), wait + timedelta(seconds=1), told)


def _degrees(answer: Any) -> float | None:
    """Return a temperature such as `20.5` or `20,5 °C`."""
    found = re.search(r"\d+(?:[.,]\d+)?", str(answer or ""))
    return float(found[0].replace(",", ".")) or None if found else None


def _word(answer: Any) -> str:
    return str(answer or "").strip().lower()


def _picked(listed: list[Choice], answer: Any) -> Choice | None:
    """Return a line of a list by its number."""
    number = next(iter(_numbers(answer)), 0)
    return listed[number - 1] if 0 < number <= len(listed) else None


def is_backed(answer: str, sources: str) -> bool:
    """Return if the hours, the amounts and the references of an answer come from the emails.

    The days are left out: people write them in too many ways.
    """

    def numbers(text: str) -> set[str]:
        plain = _GROUPS.sub("", _DAY.sub(" ", _HOUR.sub(" ", text)))
        return set(re.findall(r"\d{3,}", plain))

    def is_known(number: str) -> bool:
        # A long reference is sometimes cut in another way
        return number in known or (len(number) > 4 and number in digits)

    def is_told(hour: int, minutes: int) -> bool:
        # Half past five in the afternoon is 17:30
        return any(holds_hour(sources, time(one % 24, minutes)) for one in (hour, hour + 12))

    year, digits = dt_util.now().year, re.sub(r"\D", "", sources)
    # `17.00 Uhr` looks like an amount
    hours = {f"{int(hour)}{minutes}" for hour, minutes in _HOUR.findall(sources)}
    known = numbers(sources) | hours | {str(year), str(year + 1)}
    return all(map(is_known, numbers(answer))) and all(
        is_told(int(hour), int(minutes)) for hour, minutes in _HOUR.findall(answer)
    )


def guess_language(text: str) -> str:
    """Recognise the language of a sentence, nothing when in doubt."""
    words = re.findall(r"[^\W\d_]+", text.lower())
    scores = {
        code: sum(word in small.split() for word in words) for code, small in _SMALL_WORDS.items()
    }
    best, second = sorted(scores, key=scores.__getitem__, reverse=True)[:2]
    return best if scores[best] >= 2 and scores[best] > scores[second] else ""


def _language_code(answer: Any) -> str:
    """Read the language the AI names: `fr`, `fr-FR` or `French`."""
    text = str(answer or "").strip().lower()
    for code, name in LANGUAGES.items():
        if text == name.lower():
            return code
    return text if re.fullmatch(r"[a-z]{2,3}(-[a-z0-9]{2,8})*", text) else ""


def _letter(header: MailHeader, text: str) -> str:
    """Return an email as the AI sees it."""
    sent = dt_util.as_local(header.date)
    return (
        f"From: {header.sender_name} <{header.sender}>\n"
        f"Date: {sent:%A %Y-%m-%d}\nSubject: {header.subject}\n\n{text}"
    )


def _planned(moments: Iterable[Moment]) -> list[str]:
    return [f"{moment.label}: {moment.start.replace('T', ' ')}" for moment in moments]


class Assistant:
    """Talk to the AI."""

    def __init__(
        self,
        hass: HomeAssistant,
        entity_id: Callable[[], str | None],
        on_call: Callable[[int], None] | None = None,
        on_answer: Callable[[str, AISpentError | None], None] | None = None,
    ) -> None:
        """Remember which AI to use, and who wants to know whether it answers."""
        self._hass = hass
        self._entity_id = entity_id
        self._on_call = on_call
        self._on_answer = on_answer
        # One question at a time: free plans count the questions per minute
        self._lock = asyncio.Lock()
        # How many seconds each AI usually takes
        self._usual: dict[str, float] = {}

    def _language(self, code: str = "", *, spoken: bool = False) -> str:
        """Name a language for the AI. The one of Home Assistant by default.

        When it speaks to the person, it does it the way the rest of Vigimail does.
        """
        code = code or self._hass.config.language
        short = code.split("-")[0]
        named = f"{LANGUAGES.get(short, code)} ({code})"
        if spoken and (manner := _MANNERS.get(short)):
            named += f', calling the person "{manner}"'
        return named

    async def _ask(
        self,
        name: str,
        instructions: str,
        fields: dict[Any, Any],
        *,
        patience: float = _TIMEOUT,
    ) -> dict[str, Any]:
        """Ask the AI, or the next one when it has answered all it may."""
        refusals: dict[str, AISpentError] = {}
        while True:
            entity_id = self._entity_id()
            if entity_id is None:
                raise AIMissingError
            if entity_id in refusals:
                # All of them had enough. The first one that goes on tells when
                raise min(refusals.values(), key=lambda refusal: refusal.back)
            try:
                answer = await self._ask_one(entity_id, name, instructions, fields, patience)
            except AISpentError as err:
                if err.wait <= _SHORT_BREAK or not self._on_answer:
                    raise
                LOGGER.info("%s has reached its own limit until %s", entity_id, err.back)
                self._on_answer(entity_id, err)
                refusals[entity_id] = err
            else:
                if self._on_answer:
                    self._on_answer(entity_id, None)
                return answer

    async def _ask_one(
        self,
        entity_id: str,
        name: str,
        instructions: str,
        fields: dict[Any, Any],
        patience: float,
    ) -> dict[str, Any]:
        state = self._hass.states.get(entity_id)
        if state is None or state.state == STATE_UNAVAILABLE:
            raise AIUnavailableError(f"{entity_id} is not available")
        async with self._lock:
            if self._on_call:
                self._on_call(1)
            limit = min(patience, self._patience(entity_id))
            begin = self._hass.loop.time()
            try:
                async with asyncio.timeout(limit):
                    result = await ai_task.async_generate_data(
                        self._hass,
                        task_name=f"Vigimail {name}",
                        entity_id=entity_id,
                        instructions=instructions,
                        structure=vol.Schema(fields),
                    )
            except TimeoutError as err:
                self._usual[entity_id] = max(limit / 3, self._usual.get(entity_id, 0))
                lost = AIFullError if limit < patience else AIBusyError
                raise lost("The AI took too long") from err
            except ServiceValidationError as err:
                raise AIUnavailableError(str(err) or err.__class__.__name__) from err
            except HomeAssistantError as err:
                reason = str(err) or err.__class__.__name__
                enough = _enough(err)
                if enough or _BUSY.search(reason):
                    if self._on_call:
                        # Nobody counts this one
                        self._on_call(-1)
                    raise (enough or AIFullError(reason)) from err
                if _HICCUP.search(reason):
                    raise AIUnclearError(reason) from err
                raise AIUnavailableError(reason) from err
            except Exception as err:
                # The AI integrations do not wrap every error of their libraries
                LOGGER.debug("Unexpected error from %s", entity_id, exc_info=True)
                raise AIUnavailableError(f"{type(err).__name__}: {err}") from err
            took = self._hass.loop.time() - begin
            self._usual[entity_id] = max(took, 0.8 * self._usual.get(entity_id, 0))
        return _parse(result.data)

    def _patience(self, entity_id: str) -> float:
        """Return how long an answer may take. A question sometimes gets lost on its way.

        Each time it does, the next one gets twice as long: the AI may simply be slow.
        """
        if entity_id not in self._usual:
            entry = er.async_get(self._hass).async_get(entity_id)
            if entry is None or entry.platform not in _ONLINE:
                return _TIMEOUT
            self._usual[entity_id] = _ONLINE_SECONDS
        return max(_LEAST_PATIENCE, 6 * self._usual[entity_id])

    async def _ask_again(
        self, name: str, instructions: str, fields: dict[Any, Any]
    ) -> dict[str, Any]:
        """Insist when the AI is full, or when it lost the question."""
        for _ in range(2):
            try:
                return await self._ask(name, instructions, fields)
            except AISpentError as err:
                await self._wait_for(err)
            except AIFullError as err:
                LOGGER.debug("Asking again: %s", err)
                await asyncio.sleep(_PAUSE)
        return await self._ask(name, instructions, fields)

    @staticmethod
    async def _wait_for(err: AISpentError) -> None:
        """Wait for an AI that is soon back. Give up when it takes hours."""
        if err.wait > _SHORT_BREAK:
            raise err
        LOGGER.debug("Asking again when the AI is back: %s", err)
        await asyncio.sleep(err.wait.total_seconds())

    # --------------------------------------------------------------- setting up a watch

    async def _ask_now(
        self, name: str, instructions: str, fields: dict[Any, Any]
    ) -> dict[str, Any]:
        """Give the AI a few chances to answer something usable."""
        *tries, last = _SETUP_TRIES
        for patience in tries:
            try:
                return await self._ask(name, instructions, fields, patience=patience)
            except AISpentError as err:
                await self._wait_for(err)
            except (AIUnclearError, AIBusyError) as err:
                LOGGER.debug("Asking again: %s", err)
                if isinstance(err, AIBusyError):
                    await asyncio.sleep(_PAUSE)
        return await self._ask(name, instructions, fields, patience=last)

    async def async_understand(self, request: str) -> Understanding:
        """Turn a sentence into settings."""
        # Many people use Home Assistant in English, and write in their own language
        spoken = guess_language(request)
        answer = await self._ask_now(
            "setup",
            prompts.understand(
                request,
                self._language(spoken),
                self._hass.config.country,
                dt_util.now().date().isoformat(),
                sure=bool(spoken),
            ),
            {
                vol.Required("language"): _TEXT,
                vol.Required("name"): _TEXT,
                vol.Required("kind"): SelectSelector(
                    SelectSelectorConfig(options=[kind.value for kind in Kind])
                ),
                vol.Required("search_words"): _TEXT,
                vol.Optional("anyone"): _YES_NO,
                vol.Optional("phrases"): _TEXT,
                vol.Optional("remind"): _YES_NO,
                vol.Optional("period"): SelectSelector(
                    SelectSelectorConfig(options=[period.value for period in Period])
                ),
                vol.Optional("limit"): _NUMBER,
                vol.Optional("min_change"): _NUMBER,
                vol.Optional("only_increase"): _YES_NO,
                vol.Optional("read_pdf"): _YES_NO,
                vol.Optional("then"): _TEXT,
            },
        )
        try:
            kind = Kind(str(answer.get("kind", "")).strip().lower())
        except ValueError:
            kind = Kind.EVENT
        return Understanding(
            name=harmless(answer.get("name"), 60) or request.strip()[:40],
            kind=kind,
            words=_word_list(answer.get("search_words"), 2),
            anyone=answer.get("anyone") is True,
            phrases=_word_list(answer.get("phrases"), 4),
            remind=answer.get("remind") is not False,
            period=Period.YEAR if answer.get("period") == Period.YEAR else Period.MONTH,
            limit=_float(answer.get("limit")),
            min_change=min(_float(answer.get("min_change")), 1000),
            only_increase=answer.get("only_increase") is True,
            read_pdf=answer.get("read_pdf") is True,
            then=harmless(answer.get("then"), 200),
            language=spoken or _language_code(answer.get("language")),
        )

    async def async_choose(self, request: str, groups: list[Group]) -> list[Group]:
        """Pick the emails a request is about, among the ones found in the mailbox."""
        table = "\n".join(
            f"{number} | {group.sender_name} <{group.sender}> | {group.subject[:110]} | "
            f"{group.count} | {group.last.date().isoformat()}"
            for number, group in enumerate(groups, start=1)
        )
        answer = await self._ask_now(
            "search",
            prompts.choose(request, table),
            {vol.Required("groups"): _TEXT},
        )
        numbers = {int(number) for number in re.findall(r"\d+", str(answer.get("groups")))}
        return [group for index, group in enumerate(groups, start=1) if index in numbers]

    async def async_choose_actions(self, request: str, then: str) -> list[Action]:
        """Find what the home has to do in what it can do."""
        found, doors = choices(self._hass), sensors(self._hass)
        answer = await self._ask_now(
            "action",
            prompts.choose_actions(request, then, table(found), table(doors)),
            {
                vol.Required("actions"): _objects(number=True, do=True, color=True, degrees=True),
                vol.Required("when"): _TEXT,
                vol.Required("minutes"): _NUMBER,
                vol.Required("limit"): _NUMBER,
                vol.Required("sensor"): _TEXT,
                vol.Required("back"): _YES_NO,
            },
        )
        when, limit = _choice(When, answer.get("when"), When.NOW), _float(answer.get("limit"))
        if when in (When.ABOVE, When.BELOW) and not limit:
            # `When my bill goes up`
            when = When.NOW
        door = _picked(doors, answer.get("sensor")) if when is When.PASSING else None
        common = {
            "when": when,
            "minutes": min(int(_float(answer.get("minutes"))), MOST_MINUTES) or 15,
            "limit": limit,
            "sensor": door.entity_id if door else "",
            "back": answer.get("back") is True,
        }
        actions: dict[str, Action] = {}
        entries = answer.get("actions")
        for entry in entries[:_MOST_ACTIONS] if isinstance(entries, list) else ():
            choice = _picked(found, entry.get("number")) if isinstance(entry, dict) else None
            what = asked(self._hass, choice, _word(entry.get("do"))) if choice else ""
            if not what:
                continue
            color = _word(entry.get("color"))
            actions[what] = Action(
                what,
                color=color if color in COLORS else "",
                degrees=_degrees(entry.get("degrees")),
                **common,
            )
        return list(actions.values()) or [Action("", **common)]

    # -------------------------------------------------------------------- reading an email

    async def async_read(
        self,
        watch: WatchConfig,
        header: MailHeader,
        text: str,
        known: Sequence[str] = (),
        moments: Sequence[Moment] = (),
        *,
        now: bool = False,
    ) -> Reading:
        """Read an email for a watch. Asks again once when the answer does not hold up."""
        ask = self._ask_now if now else self._ask
        prompt, fields = self._question(watch, header, text, known, moments)
        problem: AIUnclearError | None = None
        for _ in range(2):
            asked = prompt + (prompts.again(str(problem)) if problem else "")
            try:
                answer = await ask("reading", asked, fields)
                return self._checked(watch, header, text, answer, moments)
            except AIUnclearError as err:
                LOGGER.debug("Answer refused for %s: %s", watch.name, err)
                problem = err
        assert problem is not None
        raise problem

    def _question(
        self,
        watch: WatchConfig,
        header: MailHeader,
        text: str,
        known: Sequence[str],
        moments: Sequence[Moment],
    ) -> tuple[str, dict[Any, Any]]:
        """Return the question for a kind of watch, and the shape of the answer."""
        request, language = watch.instruction or watch.name, self._language(watch.language)
        email, planned = _letter(header, text), _planned(moments)
        called_off = {vol.Required("cancelled"): _TEXT} if planned else {}
        if watch.kind is Kind.EVENT:
            return prompts.read_event(request, language, email, planned), {
                vol.Required("facts"): _TEXT,
                vol.Required("news"): _TEXT,
                vol.Required("quote"): _TEXT,
                vol.Required("start"): _TEXT,
                vol.Required("end"): _TEXT,
                vol.Required("written"): _TEXT,
                **called_off,
                vol.Required("summary"): _TEXT,
            }
        if watch.kind is Kind.DATES:
            question = prompts.read_dates(request, language, email, planned)
            items = _objects(
                label=True,
                start=True,
                end=True,
                written=True,
                **({"replaces": True} if planned else {}),
            )
        else:
            labels = [label for label in known if label][:20]
            question = prompts.read_value(request, language, email, labels)
            items = _objects(label=True, value=True)
        return question, {
            vol.Required("relevant"): _YES_NO,
            vol.Required("items"): items,
            **called_off,
            vol.Required("summary"): _TEXT,
        }

    def _checked(
        self,
        watch: WatchConfig,
        header: MailHeader,
        text: str,
        answer: dict[str, Any],
        moments: Sequence[Moment],
    ) -> Reading:
        """Turn an answer into a reading, or refuse it."""
        reading = Reading(
            relevant=answer.get("relevant") is not False,
            summary=harmless(answer.get("summary"), 300),
            cancelled=[moment.key for moment in _pointed(answer.get("cancelled"), moments)],
        )
        content = f"{header.subject}\n{text}"
        if watch.kind is Kind.EVENT:
            news = _word(answer.get("news"))
            reading.match, reading.over = news == "yes", news == "over"
            quote = squash(harmless(answer.get("quote"), 1000))
            reading.verified = not reading.match or (len(quote) > 5 and quote in squash(content))
            if reading.match and answer.get("start"):
                # The news is worth telling, even with a date that does not hold up
                with suppress(AIUnclearError):
                    planned = answer | {"label": watch.name}
                    if item := self._checked_moment(header, content, planned, ()):
                        reading.items.append(item)
            return reading
        if not reading.relevant:
            return reading
        entries = answer.get("items")
        for entry in entries if isinstance(entries, list) else []:
            if not isinstance(entry, dict):
                continue
            item = (
                self._checked_moment(header, content, entry, moments)
                if watch.kind is Kind.DATES
                else self._checked_value(content, entry)
            )
            if item:
                reading.items.append(item)
        return reading

    def _checked_value(self, content: str, entry: dict[str, Any]) -> Item | None:
        written = harmless(entry.get("value"))
        if not written:
            return None
        decimal = decimal_separator(content)
        currency = self._hass.config.currency or "EUR"
        amount = parse_amount(written, decimal=decimal, home_currency=currency)
        if amount is None:
            if squash(written) not in squash(content):
                raise AIUnclearError(f'"{written}" is not in the email')
            return Item(harmless(entry.get("label"), 80), written)
        shown = amount.value * 100 if amount.hundredths else amount.value
        if not _has_number(content, shown, decimal):
            raise AIUnclearError(f'"{written}" is not in the email')
        unit = _full_unit(content, amount, decimal, currency)
        return Item(harmless(entry.get("label"), 80), written, amount.value, unit)

    @staticmethod
    def _checked_moment(
        header: MailHeader, content: str, entry: dict[str, Any], moments: Sequence[Moment]
    ) -> Item | None:
        written = harmless(entry.get("written"))
        if (first := parse_moment(entry.get("start"))) is None:
            raise AIUnclearError(f'"{entry.get("start")}" is not a date')
        day, hour = first
        day = _coming_year(day, header.date.date(), written)
        if written and not _is_quoted(written, content):
            raise AIUnclearError(f'"{written}" is not in the email')
        if date_agrees(written, day) is False:
            raise AIUnclearError(f'"{written}" is not {day.isoformat()}')
        sent = header.date.date()
        if not sent - timedelta(days=366) <= day <= sent + timedelta(days=366 * 12):
            return None
        last_day, last_hour = parse_moment(entry.get("end")) or (day, None)
        last_day = _coming_year(last_day, header.date.date(), written)
        # An hour that the email does not give is left out: the home acts on them
        if hour and not holds_hour(content, hour):
            hour = last_hour = None
        if last_hour and not holds_hour(content, last_hour):
            last_hour = None
        if hour and last_hour and last_day == day and last_hour <= hour:
            # From 10 pm to 6 am
            last_day += timedelta(days=1)
        if hour is None and last_hour:
            last_hour = None
        replaced = _pointed(entry.get("replaces"), moments)
        has_end = last_day > day or (last_hour is not None and last_day == day)
        return Item(
            harmless(entry.get("label"), 80) or harmless(header.subject, 60),
            written,
            start=write_moment(day, hour),
            end=write_moment(last_day, last_hour) if has_end else None,
            replaces=replaced[0].key if replaced else "",
        )

    # ------------------------------------------------------------------- the whole inbox

    @staticmethod
    def _now() -> str:
        return f"{dt_util.now():%A %Y-%m-%d, %H:%M}"

    async def async_sort(
        self, letters: Sequence[Letter], language: str = "", *, hurry: bool = False
    ) -> list[Gist | None]:
        """Say what each email expects from the person. None for the ones it forgot."""
        ask = self._ask_again if hurry else self._ask
        answer = await ask(
            "inbox",
            prompts.sort_emails(
                self._language(language),
                self._language(language, spoken=True),
                self._now(),
                [_letter(letter.header, letter.text) for letter in letters],
                [_planned(letter.moments) for letter in letters],
            ),
            {
                vol.Required("emails"): _objects(
                    number=True,
                    need=True,
                    topic=True,
                    summary=True,
                    # Empty when there is none. A field that may be left out sometimes is
                    amount=True,
                    what=True,
                    start=True,
                    end=True,
                    written=True,
                    replaces=True,
                    cancelled=True,
                )
            },
        )
        entries = answer.get("emails")
        gists: list[Gist | None] = [None] * len(letters)
        for entry in entries if isinstance(entries, list) else []:
            if not isinstance(entry, dict) or len(number := _numbers(entry.get("number"))) != 1:
                continue
            if 1 <= number[0] <= len(letters) and gists[number[0] - 1] is None:
                gists[number[0] - 1] = self._gist(letters, number[0] - 1, entry)
        if not any(gists):
            raise AIUnclearError("The answer is about none of the emails")
        return gists

    def _gist(self, letters: Sequence[Letter], index: int, entry: dict[str, Any]) -> Gist:
        """Keep what holds up in an answer about an email."""
        letter = letters[index]
        header, moments = letter.header, letter.moments
        before = f"{entry.get('replaces') or ''} {entry.get('cancelled') or ''}"
        earlier = {int(number) - 1 for number in _EMAIL_NUMBER.findall(before)}
        content = f"{header.subject}\n{letter.text}"
        gist = Gist(
            summary=harmless(entry.get("summary"), 240) or harmless(header.subject, 120),
            need=_choice(Need, entry.get("need"), Need.KNOW),
            topic=_choice(Topic, entry.get("topic"), Topic.OTHER),
            cancelled=[moment.key for moment in _pointed(entry.get("cancelled"), moments)],
            outdated=[
                other.header.key
                for number, other in enumerate(letters[:index])
                if number in earlier and other.header.sender == header.sender
            ],
        )
        label = harmless(entry.get("what"), 80)
        label = label[:1].upper() + label[1:]
        # The end of a sale is not for the calendar, a payment is
        matters = gist.need is not Need.NONE or gist.topic is Topic.MONEY
        if entry.get("start") and label and matters:
            with suppress(AIUnclearError):
                planned = self._checked_moment(header, content, entry | {"label": label}, moments)
                # Without any words for it, the day it was sent is a wild guess
                sent = dt_util.as_local(header.date).date().isoformat()
                if planned and (planned.written or (planned.start or "")[:10] != sent):
                    if _lasts(planned) > _SEASON:
                        # A contract, a payment in ten times: only the start is an event
                        planned.end = None
                    gist.planned = planned
        if entry.get("amount"):
            with suppress(AIUnclearError):
                amount = self._checked_value(content, {"label": label, "value": entry["amount"]})
                gist.amount = amount if amount and amount.value is not None else None
        return gist

    async def async_plan_answer(
        self, question: str, known: list[str], language: str = ""
    ) -> Search:
        """Answer from what the home knows, or say what to search for."""
        answer = await self._ask_now(
            "question",
            prompts.plan_answer(
                question,
                self._language(language, spoken=True),
                self._hass.config.country,
                self._now(),
                known,
            ),
            {
                vol.Required("asked"): _TEXT,
                vol.Required("certain"): _YES_NO,
                vol.Required("answer"): _TEXT,
                vol.Required("lines"): _TEXT,
                vol.Required("searches"): _TEXT,
                vol.Required("since"): _TEXT,
            },
        )
        since = parse_moment(answer.get("since"))
        return Search(
            answer=harmless(answer.get("answer"), 400),
            certain=answer.get("certain") is True,
            lines=[number for number in _numbers(answer.get("lines")) if number <= len(known)],
            searches=_word_list(answer.get("searches") or answer.get("asked"), 2),
            since=since[0] if since else None,
        )

    async def async_answer(
        self, question: str, letters: Sequence[Letter], language: str = ""
    ) -> tuple[str, Letter | None]:
        """Answer a question with emails. Nothing when they do not hold the answer."""
        answer = await self._ask_now(
            "answer",
            prompts.answer_question(
                question,
                self._language(language, spoken=True),
                self._now(),
                [_letter(letter.header, letter.text) for letter in letters],
            ),
            {
                vol.Required("found"): _YES_NO,
                vol.Required("answer"): _TEXT,
                vol.Optional("email"): _TEXT,
            },
        )
        text = harmless(answer.get("answer"), 400)
        if answer.get("found") is False or not text:
            return "", None
        numbers = [number for number in _numbers(answer.get("email")) if number <= len(letters)]
        return text, letters[numbers[0] - 1] if numbers and numbers[0] else None

    async def async_morning(self, facts: str, language: str = "") -> str:
        """Put the news of the day into words."""
        answer = await self._ask_now(
            "morning",
            prompts.morning(self._language(language, spoken=True), self._now(), facts),
            {vol.Required("text"): _TEXT},
        )
        return harmless(answer.get("text"), 900)
