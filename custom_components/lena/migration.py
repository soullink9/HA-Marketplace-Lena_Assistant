"""Moving an entry saved by an older Lena to what this one stores (config_flow.LenaConfigFlow's VERSION and
MINOR_VERSION). The names of settings that are gone are only here.
"""

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from . import assistant, brain
from .const import CONF_ALERT_AGENT, CONF_BRINGS_UP, CONF_TIDY, CONF_TIDY_TASK, DOMAIN

DUTIES = "duties"
SPEAK_FIRST, SPEAK_DAILY = "speak_first", "speak_daily"
TIDY_DAYS = "memory_tidy_days"

# Settings until 1.3 that are the same for everyone now (brain.py has most of what they became).
GONE = {
    "alert_all_clear",
    "away_hours",
    "emergency_lights",
    "empty_hours",
    "goodnight",
    "hers_days",
    "moment_minutes",
    "mood_change_chance",
    "mood_hold_hours",
    "phone_asks",
    "quick_answers",
    "routine_watch_days",
    "story_lights",
    "story_minutes",
    "upkeep",
    "wake_one_answers",
    "wake_window",
    "weather_chance",
    DUTIES,
    SPEAK_FIRST,
    SPEAK_DAILY,
    TIDY_DAYS,
}
# What she could look after on her own when that was a list of ticks (duties.DUTIES then).
TICKS = (
    "close_up",
    "comfort",
    "wind_down",
    "tidy_rooms",
    "pet_lamp",
    "gentle_mornings",
    "mind_heat",
    "movie_lights",
    "pause_for_calls",
)


async def async_migrate(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Brings an entry up to date, one step at a time. False for one from a newer Lena (after a downgrade): it can't be
    read, and Home Assistant says so instead of setting her up.

    1.1 to 1.2: what she looks after gained lights for a film and pausing for a call. A saved list predates them, so
    they're added to it, as to everyone with the default.

    1.2 to 1.3: Configure became a menu of short pages, with fewer settings. What someone chose is kept wherever it's
    still a choice, or becomes the nearest one there is.
    """
    if entry.version != 1:
        return False
    if entry.minor_version < 2:
        options = dict(entry.options)
        if DUTIES in options:
            saved = list(options[DUTIES] or [])
            options[DUTIES] = saved + [d for d in ("movie_lights", "pause_for_calls") if d not in saved]
        hass.config_entries.async_update_entry(entry, options=options, minor_version=2)
    if entry.minor_version < 3:
        await _hand_back_unticked(hass, entry.options)
        hass.config_entries.async_update_entry(entry, options=_fewer_settings(hass, entry.options), minor_version=3)
    return True


def _fewer_settings(hass: HomeAssistant, saved: Any) -> dict[str, Any]:
    """The options without the settings that are gone, and with what three of them became."""
    options = {key: value for key, value in saved.items() if key not in GONE}
    if SPEAK_DAILY in saved and not saved[SPEAK_DAILY]:
        options[CONF_BRINGS_UP] = brain.WORRIES_ONLY  # at most 0 times a day: worries never counted
    elif saved.get(SPEAK_FIRST):
        options[CONF_BRINGS_UP] = brain.EVERYTHING
    if TIDY_DAYS in saved and not saved[TIDY_DAYS]:
        options[CONF_TIDY] = False
    if assistant.lena_writer(hass):  # she writes with Lena writing now, whatever was chosen
        options.pop(CONF_ALERT_AGENT, None)
        options.pop(CONF_TIDY_TASK, None)
    return options


async def _hand_back_unticked(hass: HomeAssistant, saved: Any) -> None:
    """What someone unticked counts as handed back (duties.py), so she doesn't start doing it now."""
    if DUTIES not in saved:
        return
    unticked = [duty for duty in TICKS if duty not in (saved[DUTIES] or [])]
    if not unticked:
        return
    store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.duties")
    kept = await store.async_load() or {}
    stopped = list(kept.get("stopped") or [])
    kept["stopped"] = stopped + [duty for duty in unticked if duty not in stopped]
    await store.async_save(kept)
