"""What fits each of her settings, so a list in Configure has only things that make sense there instead of every entity
in the house.

Left out everywhere: her own entities, what's hidden in Home Assistant, and the entities a device has for its own setup
or health (configuration and diagnostic ones). A list says what fits right now. What someone chose before stays in it
(config_flow.py adds that), or the page couldn't be saved any more.
"""

from collections.abc import Callable, Iterable
import re
from typing import TYPE_CHECKING

from homeassistant.components.media_player import MediaPlayerDeviceClass, MediaPlayerEntityFeature
from homeassistant.components.todo import TodoListEntityFeature
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import area_registry as ar, entity_registry as er
from homeassistant.util import slugify

from . import brain, seeing
from .const import DOMAIN

if TYPE_CHECKING:
    from .core import LenaCore  # core.py loads unusual.py, which uses this module

# Doors, windows and what else can be left open, as Home Assistant types them.
OPENINGS = {"door", "garage_door", "opening", "window", "lock"}
PROBLEMS = {
    "carbon_monoxide",
    "cold",
    "gas",
    "heat",
    "moisture",
    "problem",
    "safety",
    "smoke",
    "tamper",
}
# Covers that are blinds of some kind: open is how they are all day, and she may close them.
BLINDS = {"awning", "blind", "curtain", "shade", "shutter"}
# Integrations whose binary sensors someone made for the house, so one without a type can be anything they want.
HELPERS = {"bayesian", "group", "input_boolean", "mqtt", "template", "threshold", "trend"}

WEATHER = {"atmospheric_pressure", "humidity", "illuminance", "irradiance", "precipitation", "precipitation_intensity"}
WEATHER |= {"temperature", "wind_direction", "wind_speed"}
# What only a weather station measures: a device with one of these is outside.
ONLY_OUTSIDE = {"precipitation", "precipitation_intensity", "wind_speed"}
OUTSIDE_WORDS = ("backyard", "balcony", "front yard", "garden", "outdoor", "outside", "patio", "porch", "terrace")

# What people switch on or open, or when they come home, at about the same time every day.
HABITS = ("light", "switch", "fan", "cover", "lock", "media_player", "input_boolean", "humidifier", "person")

WATER_WORDS = ("water", "valve", "shut off", "shutoff", "stopcock")
# Whole words only: "notification" has a cat in it (seeing.kind_of can be looser, with sensors someone chose).
SOMEONE = re.compile(rf"\b({'|'.join((*seeing.PERSON_WORDS, *seeing.PET_WORDS))})(s|ing)?\b")
BEDROOM_WORDS = ("bedroom", "bed room", "nursery")


def _there(hass: HomeAssistant, *domains: str) -> list[State]:
    """The entities of these domains that are for people to use."""
    registry = er.async_get(hass)
    found = []
    for state in hass.states.async_all(domains):
        entry = registry.async_get(state.entity_id)
        if entry is None or (entry.platform != DOMAIN and entry.hidden_by is None and entry.entity_category is None):
            found.append(state)
    return found


def _ids(states: Iterable[State], fits: Callable[[State], bool] = lambda state: True) -> list[str]:
    return sorted(state.entity_id for state in states if fits(state))


def _class(state: State) -> str | None:
    return state.attributes.get("device_class")


def _own(hass: HomeAssistant, state: State) -> bool:
    """Whether someone made this one for the house: a helper, or something in configuration.yaml."""
    entry = er.async_get(hass).async_get(state.entity_id)
    return entry is None or entry.platform in HELPERS


def _words(state: State) -> str:
    return f"{state.name} {state.entity_id}".lower().replace("_", " ").replace("-", " ")


# ---- Your home -------------------------------------------------------------------------------


def people(hass: HomeAssistant) -> list[str]:
    """Everyone in Home Assistant."""
    return sorted(hass.states.async_entity_ids("person"))


def likely_bedrooms(hass: HomeAssistant) -> list[str]:
    """The rooms that are bedrooms by their name or their icon, to start with when she's added."""
    return [
        area.id
        for area in ar.async_get(hass).async_list_areas()
        if any(word in area.name.lower() for word in BEDROOM_WORDS) or "bed" in (area.icon or "").split(":")[-1]
    ]


def local_weather(hass: HomeAssistant) -> list[str]:
    """What a weather station of your own measures: everything on a device with wind or rain, and sensors that say
    they're outside. In a home with neither, every temperature and humidity.
    """
    registry = er.async_get(hass)
    sensors = [s for s in _there(hass, "sensor") if _class(s) in WEATHER]

    def device(state: State) -> str | None:
        entry = registry.async_get(state.entity_id)
        return entry.device_id if entry else None

    stations = {device(s) for s in sensors if _class(s) in ONLY_OUTSIDE} - {None}
    outside = _ids(
        sensors,
        lambda s: (
            _class(s) in ONLY_OUTSIDE or device(s) in stations or any(word in _words(s) for word in OUTSIDE_WORDS)
        ),
    )
    return outside or _ids(sensors, lambda s: _class(s) in {"temperature", "humidity"})


def weather(hass: HomeAssistant) -> list[str]:
    """The weather services."""
    return _ids(_there(hass, "weather"))


# ---- Worries and alerts ----------------------------------------------------------------------


def phones(hass: HomeAssistant) -> dict[str, str]:
    """The phones with the Home Assistant app, as its notify actions and the phones' names."""
    names = {
        slugify(f"mobile_app_{name}"): str(name)
        for entry in hass.config_entries.async_entries("mobile_app")
        if (name := entry.data.get("device_name"))
    }
    services = [s for s in hass.services.async_services_for_domain("notify") if s.startswith("mobile_app_")]
    return {
        f"notify.{s}": names.get(s, s.removeprefix("mobile_app_").replace("_", " ").capitalize())
        for s in sorted(services)
    }


def worries(hass: HomeAssistant) -> list[str]:
    """What can be wrong: leaks, smoke and other problems, something left open or unlocked, and helpers of your own."""

    def fits(state: State) -> bool:
        kind = _class(state)
        if state.domain == "cover":
            return kind not in BLINDS
        if state.domain == "lock" or kind in OPENINGS | PROBLEMS:
            return True
        return kind is None and _own(hass, state)

    return _ids(_there(hass, *brain.WORRY_DOMAINS), fits)


def leave_checks(hass: HomeAssistant) -> list[str]:
    """What can be left open or unlocked."""

    def fits(state: State) -> bool:
        kind = _class(state)
        if state.domain == "cover":
            return kind not in BLINDS
        return state.domain == "lock" or kind in OPENINGS or (kind is None and _own(hass, state))

    return _ids(_there(hass, "binary_sensor", "cover", "lock"), fits)


def routines(hass: HomeAssistant) -> list[str]:
    """What people switch on or open every day. No motion sensors: moving about is no habit."""
    doors = _ids(_there(hass, "binary_sensor"), lambda s: _class(s) in OPENINGS or (not _class(s) and _own(hass, s)))
    return sorted([*_ids(_there(hass, *HABITS)), *doors])


# ---- Emergencies -----------------------------------------------------------------------------


def emergency_sensors(core: LenaCore) -> list[str]:
    """The ones she doesn't find by their type, but that say in their name what they're for."""
    kind_of = core.emergency.kind_of
    return _ids(
        core.hass.states.async_all("binary_sensor"),
        lambda s: kind_of(s.entity_id, True) is not None and kind_of(s.entity_id, False) is None,
    )


def emergency_speakers(hass: HomeAssistant) -> list[str]:
    """Speakers that can be given something to play. A TV may be off, and says nothing then."""
    return _ids(
        _there(hass, "media_player"),
        lambda s: (
            _class(s) != MediaPlayerDeviceClass.TV
            and bool(int(s.attributes.get("supported_features") or 0) & MediaPlayerEntityFeature.PLAY_MEDIA)
        ),
    )


def emergency_valves(hass: HomeAssistant) -> list[str]:
    """Valves, and switches that say they run one."""
    return _ids(
        _there(hass, "valve", "switch"),
        lambda s: s.domain == "valve" or any(word in _words(s) for word in WATER_WORDS),
    )


# ---- What she does on her own ----------------------------------------------------------------


def may_touch(core: LenaCore, *domains: str) -> list[str]:
    """What she may use by herself: exposed to Assist, and never a door, garage or gate."""
    return _ids(
        _there(core.hass, *(domains or brain.TAKE_OVER_DOMAINS)), lambda s: core.takeover.could_touch(s.entity_id)
    )


def never_ask(core: LenaCore) -> list[str]:
    """What she may ask about on the phones: what she may use by herself, and what's playing."""
    players = _ids(
        _there(core.hass, "media_player"), lambda s: core.takeover.may_do(s.entity_id, "turn_off") is not None
    )
    return sorted([*may_touch(core), *players])


def comfort_covers(hass: HomeAssistant) -> list[str]:
    """Blinds, and covers that don't say what they are."""
    return _ids(_there(hass, "cover"), lambda s: _class(s) is None or _class(s) in BLINDS)


# ---- Special days and shopping ---------------------------------------------------------------


def calendars(hass: HomeAssistant) -> list[str]:
    """The calendars."""
    return _ids(_there(hass, "calendar"))


def celebrate(hass: HomeAssistant) -> list[str]:
    """Scripts and scenes."""
    return _ids(_there(hass, "script", "scene"))


def shops(hass: HomeAssistant) -> list[str]:
    """Every zone but your home."""
    return _ids(_there(hass, "zone"), lambda s: s.entity_id != "zone.home")


def shopping_lists(hass: HomeAssistant) -> list[str]:
    """The to-do lists things can be added to."""
    return _ids(
        _there(hass, "todo"),
        lambda s: bool(int(s.attributes.get("supported_features") or 0) & TodoListEntityFeature.CREATE_TODO_ITEM),
    )


# ---- Privacy and memory, and her voice -------------------------------------------------------


def detections(hass: HomeAssistant) -> list[str]:
    """The cameras' sensors that see a person or a pet."""
    return _ids(
        _there(hass, "binary_sensor"),
        lambda s: seeing.kind_of(hass, s.entity_id) is not None and SOMEONE.search(_words(s)) is not None,
    )


def look_cameras(hass: HomeAssistant) -> list[str]:
    """The cameras."""
    return _ids(_there(hass, "camera"))


def voices(hass: HomeAssistant) -> list[str]:
    """The text-to-speech engines. Not her own voice, which stands for the others (tts.py)."""
    return _ids(_there(hass, "tts"))
