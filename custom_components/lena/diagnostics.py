"""Diagnostics for a bug report: Settings → Devices & services → Lena → ⋮ → Download diagnostics.

What's in it is what helps tell why she behaves as she does: her settings, how she feels and since when, how
many memories and displays she has, and whether her voice assistant is set up. What isn't: anything personal.
Her memories' text, the reasons for her feelings (they name people and what they did), the people, phones,
household and users chosen in her settings are left out or redacted, because diagnostics are attached to public
bug reports.
"""

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .const import (
    CONF_ACCESS_USERS,
    CONF_ALERT_PHONES,
    CONF_CELEBRATE,
    CONF_HOUSEHOLD,
    CONF_PEOPLE,
    CONF_SHOPS,
)
from .displays import displays
from .runtime import LenaConfigEntry

# Settings that name people, their phones, the household's pets and the shops they go to.
TO_REDACT = {
    CONF_ACCESS_USERS,
    CONF_ALERT_PHONES,
    CONF_CELEBRATE,
    CONF_HOUSEHOLD,
    CONF_PEOPLE,
    CONF_SHOPS,
    "mood_reason",
    "moment_reason",
}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: LenaConfigEntry) -> dict[str, Any]:
    """Her settings and state, with everything personal redacted (TO_REDACT) or left out."""
    core = entry.runtime_data
    feelings = core.feelings
    state = {
        "mood": feelings.mood,
        "mood_reason": feelings.mood_reason,
        "mood_since": feelings.mood_since.isoformat() if feelings.mood_since else None,
        "energy": feelings.energy,
        "moment": feelings.moment,
        "moment_reason": feelings.moment_reason,
        "moment_since": feelings.moment_since.isoformat() if feelings.moment_since else None,
        "lingering_moments": len(core.glows),
        "memories": len(core.memory),
        "memories_done": sum(1 for item in core.memory if item.get("status") == "completed"),
        "memory_tidied": core.tidied.isoformat() if core.tidied else None,
        "do_not_disturb": bool(core.presence.get("do_not_disturb")),
        "promises_waiting": len(core.promises.items),
        "chores": len(core.chores.items),
        "phone_asks_waiting": len(core.asks.waiting),
        "emergency_sensors": len(core.emergency.sensors()),
        "emergency_now": core.emergency.incident is not None,
        "thinking": core.thinking.mode,
        "ideas_today": core.thinking.ideas_today(),
        "days_learned": len(core.unusual.days),
        "unusual_now": len(core.unusual.now()),
        "displays": len(displays(hass, entry.entry_id)),
        "character_characters": len(core.character),
    }
    return async_redact_data(
        {
            "entry": {
                "version": entry.version,
                "minor_version": entry.minor_version,
                "data": dict(entry.data),
                "options": dict(entry.options),
            },
            "state": state,
        },
        TO_REDACT,
    )
