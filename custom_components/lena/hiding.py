"""Where Lena can hide in the house, and what she can truthfully say about it (the hide and seek in games.py).

Everything in a hint comes from Home Assistant at that moment: the floor, whether a light is on, whether someone's
there, and what stands in the room, going by the names of its devices. Nothing comes from her model, which would soon see
a fridge where there's none. No hint names the room. The ones that fit most rooms come first, and what only one room has
comes last.

She hides on a display that's on, never in the room she's asked in, and in no bedroom at night. Where her figure is switched
on for enough displays she can be seen there (whereabouts.py): she looks at a few of them for a spot first. Otherwise it's
a room with a display to say "found you" to, and she's only seen when it's one of hers that she picked.
"""

from dataclasses import dataclass
import random
import re
from typing import TYPE_CHECKING

from homeassistant.const import STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import callback, split_entity_id
from homeassistant.helpers import area_registry as ar, entity_registry as er, floor_registry as fr

from . import rooms
from .const import DOMAIN
from .displays import displays
from .gamebook import plain
from .seeing import area_of

if TYPE_CHECKING:
    from .core import LenaCore  # core.py loads this module (through games.py)

# What may stand in a room, by the words it goes by in a device's name, and how she says it. Only what stays where it is,
# so no robot vacuum, and no word that's often something else ("range", "switch", "table"). [GIVES_AWAY] says which of
# them are as good as the room's name, for the very end.
THINGS = {
    "lamp": "a lamp", "fan": "a fan", "speaker": "a speaker", "speakers": "a speaker", "soundbar": "a soundbar",
    "blind": "blinds", "blinds": "blinds", "curtain": "curtains", "curtains": "curtains", "fireplace": "a fireplace",
    "piano": "a piano", "printer": "a printer", "computer": "a computer", "desk": "a desk", "heater": "a heater",
    "radiator": "a radiator", "humidifier": "a humidifier", "dehumidifier": "a dehumidifier", "thermostat": "a thermostat",
    "air purifier": "an air purifier", "couch": "a couch", "sofa": "a couch", "bookshelf": "a bookshelf",
    "bookcase": "a bookshelf", "aquarium": "a fish tank", "fish tank": "a fish tank", "christmas tree": "a Christmas tree",
    "treadmill": "a treadmill", "fridge": "a fridge", "refrigerator": "a fridge", "freezer": "a freezer", "oven": "an oven",
    "stove": "a stove", "dishwasher": "a dishwasher", "microwave": "a microwave", "coffee maker": "a coffee maker",
    "coffee machine": "a coffee maker", "kettle": "a kettle", "toaster": "a toaster", "sink": "a sink",
    "washer": "a washing machine", "washing machine": "a washing machine", "dryer": "a dryer", "shower": "a shower",
    "bathtub": "a bathtub", "toilet": "a toilet", "toothbrush": "a toothbrush", "bed": "a bed", "crib": "a crib",
}  # fmt: skip
GIVES_AWAY = {
    "a fridge", "an oven", "a stove", "a dishwasher", "a microwave", "a washing machine", "a dryer", "a shower",
    "a bathtub", "a toilet", "a toothbrush", "a bed", "a crib",
}  # fmt: skip
# Whose names say what's in a room: things in the house, rather than an automation or a list about them.
DEVICES = {
    "binary_sensor", "climate", "cover", "fan", "humidifier", "light", "lock", "media_player", "sensor", "siren", "switch",
    "valve", "water_heater",
}  # fmt: skip
# What goes before a room's name when somebody guesses.
ASKING = re.compile(
    r"^(?:(?:hey|lena|um+|uh+|okay|ok|oh|no|maybe|i think|we think|i guess|i bet|i know|is lena|so|then|and|what about|how about|"
    r"youre|you are|are you|you must be|is she|shes|she is|lena is|is it|its|hiding|on|in|at|up|down|inside|the|my|our)\s+)+"
)
MOST_THINGS = 3  # in one game: with more, she'd be reading out the inventory


@dataclass(frozen=True)
class Spot:
    """A display to hide on."""

    device_id: str
    area_id: str
    tv: bool
    seen: bool  # she can be seen there, rather than only told that she's found


@callback
def spots(core: LenaCore, start: str) -> list[Spot]:
    """Where she could hide when she's asked on the display [start]. Displays that show her count alone when they're in two
    rooms or more, or when that's every room there is. With just one of those she'd always be there, so any display counts.
    """
    on_screen = core.whereabouts.on_screen()
    here, _ = core.area_of(start)
    every: list[Spot] = []
    for device in displays(core.hass, core.entry.entry_id):
        area_id, _ = core.area_of(device.id)
        reported = core.hub.reported.get(device.id)
        if area_id is None or area_id == here or core.quiet(device.id):
            continue
        if core.whereabouts.asleep() and core.is_bedroom(area_id):
            continue
        tv = on_screen.get(device.id) or (reported is not None and reported.tv)
        # A TV that doesn't listen can't be told that she's found.
        hears = reported is not None and reported.wall and (not reported.tv or reported.wake_word is not None)
        if device.id in on_screen or (hears and rooms.is_on(core, device)):
            every.append(Spot(device.id, area_id, bool(tv), device.id in on_screen))
    seen = [spot for spot in every if spot.seen]
    seen_rooms = {spot.area_id for spot in seen}
    if len(seen_rooms) >= 2 or (seen_rooms and seen_rooms == {spot.area_id for spot in every}):
        return seen
    return every


def pick(among: list[Spot], last: str | None, rng: random.Random) -> Spot:
    """One of them: another room than the one she hid in [last], where there is one, and rather a tablet than a TV in it."""
    among = [spot for spot in among if spot.area_id != last] or among
    room = rng.choice(sorted({spot.area_id for spot in among}))
    there = [spot for spot in among if spot.area_id == room]
    return rng.choice([spot for spot in there if not spot.tv] or there)


# ---- What's true about a room -----------------------------------------------------------------------


def on_floor(name: str) -> str:
    """How she says that she's on a floor of this name."""
    said = re.sub(r"^the\s+", "", name.strip(), flags=re.IGNORECASE)
    if said.lower() in ("upstairs", "downstairs", "outside"):
        return f"I'm {said.lower()}."
    small = said[0].lower() + said[1:] if said[1:].islower() or " " in said else said
    return f"I'm {'on' if re.search(r'floor|level|story', said, re.IGNORECASE) else 'in'} the {small}."


@callback
def _floor(core: LenaCore, area_id: str) -> fr.FloorEntry | None:
    """The floor a room is on, if it's on one."""
    area = ar.async_get(core.hass).async_get_area(area_id)
    return fr.async_get(core.hass).async_get_floor(area.floor_id) if area and area.floor_id else None


@callback
def _things(core: LenaCore, area_id: str) -> set[str]:
    """What stands in a room, going by the names of its devices. The room's own name doesn't count: the "Bed" of a
    "Bed Room Lamp" is no bed.
    """
    area = ar.async_get(core.hass).async_get_area(area_id)
    names = [plain(name) for name in (area.name, *area.aliases)] if area else []
    found: set[str] = set()
    for entry in er.async_get(core.hass).entities.values():
        if split_entity_id(entry.entity_id)[0] not in DEVICES or entry.platform == DOMAIN or entry.hidden_by:
            continue
        state = core.hass.states.get(entry.entity_id)
        if state is None or state.state == STATE_UNAVAILABLE or area_of(core.hass, entry.entity_id) != area_id:
            continue
        said = f" {plain(state.name)} "
        for name in names:
            said = said.replace(f" {name} ", "  ")
        found |= {thing for word, thing in THINGS.items() if f" {word} " in said}
    return found


@callback
def _lights(core: LenaCore, area_id: str) -> bool | None:
    """Whether a light is on in a room; None without any."""
    states = [
        state.state
        for state in core.hass.states.async_all("light")
        if state.state != STATE_UNAVAILABLE and area_of(core.hass, state.entity_id) == area_id
    ]
    return STATE_ON in states if states else None


@callback
def facts(core: LenaCore, area_id: str, tv: bool) -> dict[str, str]:
    """What she could say about being in a room, by what it's about."""
    out: dict[str, str] = {}
    if floor := _floor(core, area_id):
        out["floor"] = on_floor(floor.name)
    if (lit := _lights(core, area_id)) is not None:
        out["light"] = "There's a light on in here." if lit else "The lights are off in here."
    if (someone := core.seeing.someone_in(area_id)) is not None:
        out["company"] = "Somebody's in here with me." if someone else "I'm all by myself in here."
    out["screen"] = "I'm on a TV." if tv else "It's not a TV I'm on."
    for thing in _things(core, area_id):
        out[f"thing {thing}"] = f"There {'are' if thing.endswith('s') else 'is'} {thing} in here."
    return out


@callback
def next_hint(core: LenaCore, spot: Spot, among: list[Spot], told: list[str], rng: random.Random) -> tuple[str, str]:
    """The next hint to where she is, and what it's about, which isn't in [told] yet: the one that fits the most of the
    rooms she could be in. What fits all of them says nothing, so it's left out. At last it's the room's first letter.
    """
    here = facts(core, spot.area_id, spot.tv)
    others = [facts(core, other.area_id, other.tv) for other in among if other.area_id != spot.area_id]
    enough_things = sum(about.startswith("thing ") for about in told) >= MOST_THINGS
    useful: list[tuple[bool, int, float, str]] = []
    for about, hint in here.items():
        fits = sum(other.get(about) == hint for other in others)
        thing = about.removeprefix("thing ")
        if about in told or (thing != about and enough_things) or (others and fits == len(others)):
            continue
        useful.append((thing in GIVES_AWAY, -fits, rng.random(), about))
    if useful:
        about = min(useful)[3]
        return about, here[about]
    _, room = core.area_of(spot.device_id)
    return "letter", f"The room I'm in starts with the letter {plain(room or '?')[:1].upper()}."


@callback
def warmth(core: LenaCore, spot: Spot, asking: str) -> str:
    """How close somebody is who asks on the display [asking]; empty when nothing says which room that's in."""
    area_id, _ = core.area_of(asking)
    if area_id is None:
        return ""
    if area_id == spot.area_id:
        return "You're boiling hot!"
    here, there = _floor(core, area_id), _floor(core, spot.area_id)
    if here is None or there is None:
        return "Not in this room."
    return "You're warm." if here.floor_id == there.floor_id else "You're cold."


@callback
def named(core: LenaCore, said: str) -> tuple[str, bool] | None:
    """The room somebody asks about ("are you in the kitchen?"), or the floor, and which of both: (its id, whether it's a
    room). None when they say anything else.
    """
    text = ASKING.sub("", f"{plain(said)} ").strip()
    text = re.sub(r"\s+(?:tv|tablet|display|screen|lena|right|then|now)$", "", text)
    for area in ar.async_get(core.hass).async_list_areas():
        if text in {re.sub(r"^the\s+", "", plain(name)) for name in (area.name, *area.aliases)}:
            return area.id, True
    for floor in fr.async_get(core.hass).async_list_floors():
        if text in {re.sub(r"^the\s+", "", plain(name)) for name in (floor.name, *floor.aliases)}:
            return floor.floor_id, False
    return None


@callback
def is_there(core: LenaCore, spot: Spot, place: tuple[str, bool]) -> bool:
    """Whether she's in the room, or on the floor, that somebody [named]."""
    where, room = place
    if room:
        return where == spot.area_id
    floor = _floor(core, spot.area_id)
    return floor is not None and floor.floor_id == where


@callback
def can_stay(core: LenaCore, spot: Spot) -> bool:
    """Whether she can still be found where she hid: her display is on, she can be seen there if that's how, and nobody
    has gone to sleep in the room.
    """
    if core.quiet(spot.device_id):
        return False
    if spot.seen:
        return core.whereabouts.can_be_seen(spot.device_id)
    reported = core.hub.reported.get(spot.device_id)
    return reported is not None and core.hub.available(spot.device_id)
