"""Constants for Vigimail."""

from __future__ import annotations

from enum import StrEnum
import logging
from typing import Final

DOMAIN: Final = "vigimail"
LOGGER = logging.getLogger(__package__)

SUBENTRY_WATCH: Final = "watch"

# Mailbox (config entry data)
CONF_SECURITY: Final = "security"
CONF_FOLDER: Final = "folder"

# Mailbox (options)
CONF_AI_ENTITY: Final = "ai_entity"
CONF_BACKUP_AI: Final = "backup_ai_entity"
CONF_NOTIFY: Final = "notify"
CONF_DAILY_LIMIT: Final = "daily_limit"
CONF_POLL_MINUTES: Final = "poll_minutes"
CONF_MASK_PRIVATE: Final = "mask_private"

DEFAULT_DAILY_LIMIT: Final = 60
DEFAULT_POLL_MINUTES: Final = 15
PERSISTENT: Final = "persistent_notification"

# Watch (config subentry data)
CONF_INSTRUCTION: Final = "instruction"
CONF_KIND: Final = "kind"
CONF_SENDERS: Final = "senders"
CONF_SUBJECTS: Final = "subjects"
CONF_KEYWORDS: Final = "keywords"
CONF_EXCLUDE: Final = "exclude"
CONF_READ_PDF: Final = "read_pdf"
CONF_FREQUENCY: Final = "frequency"
CONF_WEEKDAY: Final = "weekday"
CONF_MONTH_DAY: Final = "month_day"
CONF_AT: Final = "at"
CONF_EXPECT: Final = "expect"
CONF_EXPECT_DAY: Final = "expect_day"
CONF_EXPECT_GRACE: Final = "expect_grace"
CONF_EXPECT_DAYS: Final = "expect_days"
CONF_MIN_CHANGE: Final = "min_change"
CONF_ONLY_INCREASE: Final = "only_increase"
CONF_REMIND_DAYS: Final = "remind_days"
CONF_PERIOD: Final = "period"
CONF_LIMIT: Final = "limit"
CONF_SUMMARY: Final = "summary"

EVENT_ALERT: Final = "vigimail_alert"
SIGNAL_NEWS: Final = "vigimail_news"
"""Something changed, for the page."""

# What the AI may read, and what the home does with it (options)
CONF_READ_ALL: Final = "read_all"
CONF_VOICE: Final = "voice"
CONF_MORNING: Final = "morning"
CONF_DAYS: Final = "days"
CONF_TARGETS: Final = "targets"
CONF_MOTION: Final = "motion"


class Need(StrEnum):
    """What an email expects from the person."""

    ANSWER = "answer"
    PAY = "pay"
    DO = "do"
    KNOW = "know"
    NONE = "none"


class Topic(StrEnum):
    """What an email is about."""

    DELIVERY = "delivery"
    APPOINTMENT = "appointment"
    TRIP = "trip"
    MONEY = "money"
    MESSAGE = "message"
    OTHER = "other"


class Kind(StrEnum):
    """What a watch does with the emails it follows."""

    DATES = "dates"
    EVENT = "event"
    CHANGE = "change"
    ABSENCE = "absence"
    TOTAL = "total"


class Frequency(StrEnum):
    """When a watch reads its emails."""

    ASAP = "asap"
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"


class Expect(StrEnum):
    """How a watch knows an email is missing."""

    NEVER = "never"
    MONTH_DAY = "month_day"
    SILENCE = "silence"


class Period(StrEnum):
    """How long a total runs."""

    MONTH = "month"
    YEAR = "year"


class AlertType(StrEnum):
    """Why a watch speaks up."""

    CHANGED = "changed"
    NEW_ITEM = "new_item"
    HAPPENED = "happened"
    MISSING = "missing"
    SCHEDULED = "scheduled"
    CANCELLED = "cancelled"
    DUE = "due"
    LIMIT = "limit"
    SUMMARY = "summary"
    UNREADABLE = "unreadable"


class Status(StrEnum):
    """What a watch is doing."""

    OK = "ok"
    STARTING = "starting"
    WAITING_AI = "waiting_ai"
    NO_MAIL = "no_mail"
