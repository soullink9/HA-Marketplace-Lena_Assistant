"""What she's said without being asked, and the routines she's learned, as sensors you can look at.

- Lena Spoke first (sensor.lena_spoke_first): how many times she spoke first today (worries not counted),
  with the last few as attributes: when, on which display, why (worry, welcome, morning, heading_out,
  follow_up, routine), what she said and what she'd seen when she looked first. And the last few times she had
  something to say and kept it to herself, with why (kept_quiet.py). For choosing what she brings up (Configure >
  Displays).
- Lena Routines (sensor.lena_routines): how many of the habits she watches are regular, with what she
  believes about each ("around 7:05 AM on weekdays"), so a wrong guess can be spotted.
- Lena Taken over (sensor.lena_taken_over): how many of the household's daily habits she does herself now,
  with each one and when ("turn on Kitchen light at 30%": "around 9:30 PM on weekdays"), paused ones and
  (when she asks first) ones she's offered marked.
- Lena Thoughts (sensor.lena_thoughts): how many ideas of her own she had about the house today (thinking.py), with
  the latest ones as attributes: what, why, and what came of it. They're easier to read on the Lena Ideas to-do
  list (todo.py).
- Lena Unusual (sensor.lena_unusual): how many things in the house aren't like usual now (unusual.py), with how far
  she's got learning what's normal, how much she watches, and what she noticed lately.
"""

from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import kept_quiet
from .entity import LenaEntity
from .runtime import LenaConfigEntry

# The sensors only read the core's state: nothing to queue.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: LenaConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Her five sensors."""
    core = entry.runtime_data
    async_add_entities(
        [
            SpokeFirstSensor(core),
            RoutinesSensor(core),
            TakenOverSensor(core),
            ThoughtsSensor(core),
            UnusualSensor(core),
        ]
    )


class _LenaSensor(LenaEntity, SensorEntity):
    """One of her sensors: for tuning her settings and checking what she's learned, so they're diagnostic
    (listed under Diagnostic on her device, left off generated dashboards). No device class fits a count of
    times or habits.
    """

    _attr_entity_category = EntityCategory.DIAGNOSTIC


class SpokeFirstSensor(_LenaSensor):
    """sensor.lena_spoke_first."""

    _attr_translation_key = "spoke_first"
    _attr_unique_id = "lena_spoke_first"
    _attr_native_unit_of_measurement = "times"

    @property
    def native_value(self) -> int:
        """Times today (worries not counted)."""
        spoken = self._core.presence.get("spoken") or {}
        return int(spoken.get("count") or 0) if spoken.get("date") == dt_util.now().date().isoformat() else 0

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """The last few times, newest first, and the last few times she said nothing, with why."""
        return {
            "recent": list((self._core.presence.get("spoken") or {}).get("log") or []),
            "kept_quiet": kept_quiet.recent(self._core),
        }


class RoutinesSensor(_LenaSensor):
    """sensor.lena_routines."""

    _attr_translation_key = "routines"
    _attr_unique_id = "lena_routines"

    @property
    def native_value(self) -> int:
        """How many of the habits she watches are regular."""
        return sum(1 for text in self._core.routines.describe().values() if text != "not regular yet")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """What she believes about each one."""
        return self._core.routines.describe()


class TakenOverSensor(_LenaSensor):
    """sensor.lena_taken_over."""

    _attr_translation_key = "taken_over"
    _attr_unique_id = "lena_taken_over"

    @property
    def native_value(self) -> int:
        """How many she does herself now."""
        takeover = self._core.takeover
        return sum(1 for key in takeover.tasks if takeover.active(key))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Each one and when, then what she looks after on her own (duties.py) and whether she does."""
        return {**self._core.takeover.describe(), **self._core.duties.describe()}


class ThoughtsSensor(_LenaSensor):
    """sensor.lena_thoughts."""

    _attr_translation_key = "thoughts"
    _attr_unique_id = "lena_thoughts"
    _attr_native_unit_of_measurement = "ideas"

    @property
    def native_value(self) -> int:
        """How many ideas she had today."""
        return self._core.thinking.ideas_today()

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Trial or on, how often she looked today, and her latest ideas."""
        return self._core.thinking.describe()


class UnusualSensor(_LenaSensor):
    """sensor.lena_unusual."""

    _attr_translation_key = "unusual"
    _attr_unique_id = "lena_unusual"

    @property
    def native_value(self) -> int:
        """How many things aren't like usual right now."""
        return len(self._core.unusual.now()) if self._core.unusual.on else 0

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """How far she's got learning, what she watches, and what she noticed."""
        return self._core.unusual.describe()
