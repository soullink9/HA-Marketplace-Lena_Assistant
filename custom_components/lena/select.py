"""Her Mood, Energy and Moment, as dropdowns you can watch, use in automations, or set by hand."""

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .core import LenaCore
from .entity import LenaEntity
from .runtime import LenaConfigEntry

# Setting a feeling only changes the core's state: nothing to queue.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: LenaConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Her three feelings as selects: you can see them, use them in automations and set them by hand."""
    core = entry.runtime_data
    async_add_entities(
        [
            FeelingSelect(core, "mood"),
            FeelingSelect(core, "energy"),
            FeelingSelect(core, "moment"),
        ]
    )


class FeelingSelect(LenaEntity, SelectEntity):
    """select.lena_mood, select.lena_energy and select.lena_moment."""

    def __init__(self, core: LenaCore, kind: str) -> None:
        """One of her feelings: kind is mood, energy or moment. Its name comes from translations/en.json and
        its icon from icons.json, by the same key.
        """
        super().__init__(core)
        self._kind = kind
        self._attr_translation_key = kind
        self._attr_unique_id = f"lena_{kind}"

    @property
    def options(self) -> list[str]:
        """The feelings defined in feelings.yaml for this kind."""
        cat = self._core.catalog
        return {"mood": cat.mood_options, "energy": cat.energy_options}.get(self._kind, cat.moment_options)()

    @property
    def current_option(self) -> str:
        """What she feels now."""
        feeling: str = getattr(self._core.feelings, self._kind)
        return feeling

    @property
    def extra_state_attributes(self) -> dict[str, str | None]:
        """Why she feels it, and since when, for dashboards and automations (energy has no reason: it
        just follows her day).
        """
        f = self._core.feelings
        if self._kind == "mood":
            return {"reason": f.mood_reason or None, "since": f.mood_since.isoformat() if f.mood_since else None}
        if self._kind == "moment":
            return {"reason": f.moment_reason or None, "since": f.moment_since.isoformat() if f.moment_since else None}
        return {}

    async def async_select_option(self, option: str) -> None:
        """Set by hand; the core clears the old reason, which no longer fits."""
        self._core.set_by_hand(self._kind, option)
