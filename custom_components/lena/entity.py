"""What all of Lena's own entities share: her device, and updating whenever the core changes something.

Her Mood, Energy and Moment (select.py), her sensors (sensor.py), Do not disturb (switch.py), her memory
and her ideas (todo.py) are built on LenaEntity. The displays' Assist satellites (assist_satellite.py) are on each display's
own device instead.
"""

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, NAME, SIGNAL_UPDATED
from .core import LenaCore


def device_info() -> DeviceInfo:
    """One Lena device that her entities (mood, energy, moment, memory) belong to, so they're grouped
    together in Home Assistant.
    """
    return DeviceInfo(
        identifiers={(DOMAIN, "lena")},
        name=NAME,
        manufacturer="Lena",
        model="Personal AI assistant",
        entry_type=DeviceEntryType.SERVICE,
    )


class LenaEntity(Entity):
    """One of her entities: named by its translation key, on her device, written whenever the core changes
    something (SIGNAL_UPDATED). Never polled: the core pushes every change. Always available, since she runs
    inside Home Assistant and has nothing to lose a connection to.
    """

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, core: LenaCore) -> None:
        """On her device, reading from [core]."""
        self._core = core
        self._attr_device_info = device_info()

    async def async_added_to_hass(self) -> None:
        """Follow the core's changes for as long as the entity exists."""
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_UPDATED, self._updated))

    @callback
    def async_entity_id_changed(self, old_entity_id: str) -> None:
        """Renaming the entity ID changes it in place: nothing here is keyed on it."""
        super().async_entity_id_changed(old_entity_id)

    @callback
    def _updated(self) -> None:
        """The core changed something: write the new state."""
        self.async_write_ha_state()
