"""Finding the running Lena: her config entry's runtime data (the core, core.LenaCore).

Her web addresses, her tools in Assist and her actions are registered once for Home Assistant, not per
entry, so they look her up here each time they're used. Kept apart from core.py so the modules core.py
loads (hub.py, briefing.py, wake.py) can use it too.
"""

from typing import TYPE_CHECKING

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError

from .const import DOMAIN

if TYPE_CHECKING:
    from .core import LenaCore

type LenaConfigEntry = ConfigEntry[LenaCore]


@callback
def loaded_core(hass: HomeAssistant) -> LenaCore | None:
    """The running core: the runtime data of Lena's config entry while it's loaded (there's only ever one),
    or None before she's added, while she's starting and after she's unloaded.
    """
    entries: list[LenaConfigEntry] = hass.config_entries.async_loaded_entries(DOMAIN)
    return entries[0].runtime_data if entries else None


@callback
def require_core(hass: HomeAssistant) -> LenaCore:
    """The running core, for her actions and tools; an error the user sees when Lena isn't loaded."""
    if (core := loaded_core(hass)) is None:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="not_loaded")
    return core
