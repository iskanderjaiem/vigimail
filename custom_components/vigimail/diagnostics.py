"""Diagnostics, without a word from the emails."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant

from .const import (
    CONF_EXCLUDE,
    CONF_INSTRUCTION,
    CONF_KEYWORDS,
    CONF_MORNING,
    CONF_NOTIFY,
    CONF_SENDERS,
    CONF_SUBJECTS,
)
from .coordinator import VigimailConfigEntry

_PRIVATE = {
    CONF_EMAIL,
    CONF_PASSWORD,
    CONF_USERNAME,
    CONF_INSTRUCTION,
    CONF_SENDERS,
    CONF_SUBJECTS,
    CONF_KEYWORDS,
    CONF_EXCLUDE,
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: VigimailConfigEntry
) -> dict[str, Any]:
    """Return what helps to understand a problem."""
    coordinator = entry.runtime_data
    inbox, habit = coordinator.inbox, coordinator.morning.habit
    watches = []
    for watch in coordinator.watches.values():
        config, state = watch.config, watch.state
        watches.append(
            {
                "kind": config.kind,
                "frequency": config.frequency,
                "expect": config.expect,
                "filters": {
                    "senders": len(config.senders),
                    "subjects": len(config.subjects),
                    "keywords": len(config.keywords),
                    "exclude": len(config.exclude),
                },
                "read_pdf": config.read_pdf,
                "status": watch.status,
                "error": state.error,
                "last_mail": state.last_mail,
                "last_run": state.last_run,
                "mails": state.mails,
                "waiting": len(state.pending),
                "values": len(state.items),
                "dates": len(state.moments),
                "rules": len(state.rules),
                "read_by_ai": state.ai_reads,
                "read_without_ai": state.rule_reads,
                "alert": state.alert.type if state.alert else None,
            }
        )
    return {
        "entry": async_redact_data(dict(entry.data), _PRIVATE),
        "options": {
            **entry.options,
            # Phones often bear the name of their owner
            CONF_NOTIFY: len(entry.options.get(CONF_NOTIFY, [])),
            CONF_MORNING: {
                "on": habit.on,
                "at": f"{habit.at:%H:%M}",
                "days": habit.days,
                "speakers": len(habit.targets),
                "waits_for_somebody": habit.motion is not None,
            },
        },
        "last_check": coordinator.last_check.isoformat() if coordinator.last_check else None,
        "last_update_success": coordinator.last_update_success,
        "calls_today": coordinator.calls_today,
        "ai": coordinator.ai_entity,
        "requests_a_day": round(coordinator.allowance.daily, 1),
        "allowance": coordinator.allowance.as_dict(),
        "inbox": {
            "started": inbox.started,
            "notes": len(inbox.notes),
            "dates": len(inbox.moments),
            "waiting": inbox.waiting,
        },
        "watches": watches,
    }
