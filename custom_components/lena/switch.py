"""Do not disturb (switch.lena_do_not_disturb): while it's on, she doesn't speak first in the rooms.

Worries still reach the displays and the phones: that's what she speaks up for. It's an ordinary switch,
so Home Assistant's own automations can turn it on for a nap, a call or guests.
"""

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import LenaEntity
from .runtime import LenaConfigEntry

# Turning it on or off only changes the core's state: nothing to queue.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: LenaConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Her Do not disturb switch."""
    async_add_entities([DoNotDisturb(entry.runtime_data)])


class DoNotDisturb(LenaEntity, SwitchEntity):
    """switch.lena_do_not_disturb, kept between restarts."""

    _attr_translation_key = "do_not_disturb"
    _attr_unique_id = "lena_do_not_disturb"

    @property
    def is_on(self) -> bool:
        """Whether Do not disturb is on."""
        return bool(self._core.presence.get("do_not_disturb"))

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turns Do not disturb on: she doesn't speak first."""
        self._core.presence["do_not_disturb"] = True
        self._core.presence_changed()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turns Do not disturb off."""
        self._core.presence["do_not_disturb"] = False
        self._core.presence_changed()
