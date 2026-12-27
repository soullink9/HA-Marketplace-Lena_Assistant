"""Putting something on a display's screen because someone asked: "bring up the back yard camera".

What she can bring up is what the app already has a screen for: the house's cameras (all of them, or one live), a
dashboard, a room's page, the photos or the clock, the timers and alarms, her settings, and home again. She takes it off
the screen the same way ("stop showing the camera"), and with a camera up another one is a word away ("the front door
instead"). It can be on another display too ("put it on the living room TV").

**Only when someone asks.** What's said on a display comes by here before her model (heard, called by conversation.py), and
opening_words.py decides whether it's such a wish: whole sentences only, so everything else goes on to her as always. For
what's worded in some other way, and for what's typed, her model has show_on_display (llm_api.py). It's there only while
somebody talks to her through one of the displays, so no automation gets it, and nothing here ever opens by itself.

**Cameras** show only where someone switched them on, on the display itself (Show the house's cameras), and only the ones
chosen for that display (Configure > Displays). She can't switch that on, and says where it is. This is about showing a
camera to people; looking at one herself and telling what she sees is another thing (seeing.py).

How it gets there: a "show" command, collected like any other (hub.py), at once by the display she was asked on and within
seconds by another. One that isn't collected soon is dropped (hub.SHOW_SECONDS), so a display that comes on later doesn't
open a camera nobody is waiting for. The app says with every sync what it can show and what's up now (report).
"""

from dataclasses import dataclass, field
import re
import time
from typing import TYPE_CHECKING, Any

from homeassistant.components.frontend import DATA_PANELS
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er

from . import display_settings, opening_words as words, rooms
from .const import DOMAIN
from .displays import displays
from .gamebook import plain
from .hub import Command, Reported

if TYPE_CHECKING:
    from .core import LenaCore  # core.py loads this module

# What can be on a display's screen, as the app says it (Shows.kt has the same words) and as the command names it.
CAMERAS, CAMERA, PAGE, ROOM, PHOTOS, CLOCK, TIMERS, SETTINGS, HOME = KINDS = (
    "cameras",
    "camera",
    "page",
    "room",
    "photos",
    "clock",
    "timers",
    "settings",
    "home",
)
CLOSE, BACK, NEXT, PREVIOUS = "close", "back", "next", "previous"

ANSWER_SECONDS = 90  # how long "which one?" waits for its answer
MOST_NAMES = 6  # read out when she asks which one

# What isn't a dashboard but a screen of the app's own, by every name people have for it.
_NAMES = {
    HOME: {
        "home", "home page", "homepage", "home screen", "main screen", "main page", "main dashboard", "home dashboard",
        "dashboard", "dashboards", "default dashboard", "home assistant", "start page", "start screen",
    },
    PHOTOS: {
        "photos", "pictures", "photo album", "album", "slideshow", "slide show", "photo slideshow", "picture slideshow",
        "photo frame", "picture frame", "family photos", "family pictures", "family album", "photo screensaver",
    },
    CLOCK: {"clock", "big clock", "night clock", "screensaver", "screen saver", "clock screen"},
    TIMERS: {
        "timers", "alarms", "reminders", "timer list", "alarm list", "alarms and timers", "timers and alarms",
        "timers screen", "alarms screen", "timers page", "alarms page", "timers and reminders", "alarms and reminders",
        "timer", "timers alarms and reminders", "running timers",
    },
    SETTINGS: {"settings", "lena settings", "lenas settings", "app settings", "settings page", "settings screen"},
}  # fmt: skip
# Of those, what "turn on" can be said of.
_TURNED_ON = {name for name in _NAMES[PHOTOS] | _NAMES[CLOCK] if "show" in name or "frame" in name or "saver" in name}
# The pages Home Assistant has by itself, by the title they have there. The ones in _PLAIN need no "page" or "dashboard".
_BUILT_IN = {
    "energy": ("Energy",),
    "map": ("Map",),
    "logbook": ("Activity", "Logbook"),
    "history": ("History",),
    "calendar": ("Calendar",),
    "todo": ("To-do lists", "To-do list", "Todo", "Shopping list"),
    "media-browser": ("Media",),
    "light": ("Lights",),
    "climate": ("Climate", "Heating"),
    "security": ("Security",),
}
_PLAIN = {"map", "calendar"}
_A_PAGE = re.compile(r"\s+(?:dashboard|page|panel|tab|screen|view|controls|devices)$")
_WHERE = re.compile(r"\s(?:up on|over on|over to|on to|on|in|to|onto|at)\s+(?=\S)")
_CLOSE_WHERE = re.compile(r"\s(?:on|in|from|off|off of)\s+(?=\S)")
_KIND_OF_DISPLAY = re.compile(r"\s*\b(?:tv|television|telly|tablet|display|screen|shield|monitor|wall tablet|1|one)$")
_TVS = {"tv", "television", "telly", "shield"}


class OpenError(ValueError):
    """It can't be shown, in words she can pass on; [said] is how she says it herself."""


class WhichError(OpenError):
    """More than one thing fits: she asks which."""

    def __init__(self, question: str, ways: dict[str, Plan]) -> None:
        """[ways]: what each answer would do, by the name she offers it under."""
        super().__init__(question)
        self.ways = ways


@dataclass(frozen=True)
class Up:
    """What a display has on its screen besides the dashboards, as it last said or as she just put there."""

    what: str = ""
    camera: str = ""  # which one, when one camera is up


@dataclass
class Shows:
    """What a display says about its screen."""

    cameras: bool = False  # Show the house's cameras is on there
    up: Up = field(default_factory=Up)
    sent: Command | None = None  # what she put there last


@dataclass(frozen=True)
class Plan:
    """What one display is to do, and how she calls it."""

    device: dr.BaseDeviceEntry
    what: str
    name: str = ""  # "the Back Yard camera"
    data: dict[str, Any] = field(default_factory=dict)


class Opening:
    """What each display can show and is showing, and changing it when someone asks."""

    def __init__(self, hass: HomeAssistant, core: LenaCore) -> None:
        """Nothing known until the displays say so."""
        self.hass, self.core = hass, core
        self.shows: dict[str, Shows] = {}
        self._which: dict[str, tuple[float, dict[str, Plan]]] = {}  # asked on a display, and what each answer would do

    # ---- What displays say ---------------------------------------------------------------------

    @callback
    def report(self, device_id: str, screen: object) -> None:
        """What a display can show and has up now, from its sync. An app that says nothing can't be asked to."""
        if not isinstance(screen, dict):
            self.shows.pop(device_id, None)
            return
        shown = self.shows.setdefault(device_id, Shows())
        shown.cameras = screen.get("cameras") is True
        if shown.sent and self.core.hub.waits(shown.sent):
            return  # it's only now being told what to show, so what it says is from before
        up = screen.get("up")
        camera = screen.get("camera")
        shown.up = Up(
            up if isinstance(up, str) and up in KINDS else "", camera[:200] if isinstance(camera, str) else ""
        )

    @callback
    def can(self, device_id: str | None) -> bool:
        """Whether somebody talking to her on this device has a display to show something on."""
        return bool(device_id and self.shows and (device_id in self.shows or self._others(device_id)))

    @callback
    def context(self, device_id: str | None) -> str:
        """Her context line on what's on the screen of the display they're talking to her on."""
        shown = self.shows.get(device_id or "")
        if shown is None or not shown.up.what:
            return ""
        return (
            f"On this display's screen right now: {self._up_name(shown.up)}. They can ask for something else instead, or to "
            "close it (show_on_display). You don't see what's in the picture yourself."
        )

    def _up_name(self, up: Up) -> str:
        """What's up, in words."""
        if up.what == CAMERA:
            return self._camera_called(display_settings.cameras(self.hass).get(up.camera, ""))
        return {
            CAMERAS: "the house's cameras",
            PAGE: "one of the dashboards",
            ROOM: "a room's page",
            PHOTOS: "the photos",
            CLOCK: "the clock",
            TIMERS: "the timers and alarms",
            SETTINGS: "the app's settings",
        }.get(up.what, "home")

    # ---- What's said ---------------------------------------------------------------------------

    @callback
    def heard(self, said: str, device_id: str | None) -> str | None:
        """What she says to a wish about a screen, once it's on its way there. None for anything else, and for what her
        model has to make sense of. In the middle of a story, what's said is for that.
        """
        if device_id is None or not self.can(device_id) or self.core.stories.telling_on(device_id):
            return None
        if answered := self._answered(said, device_id):
            return answered
        up = self._up(device_id)
        wish = words.wish(said, cameras_up=up.what in (CAMERA, CAMERAS), something_up=bool(up.what))
        if wish is None:
            return None
        try:
            plan = self._wanted(wish, device_id)
        except OpenError as error:
            if wish.quiet:
                return None
            if isinstance(error, WhichError):
                self._which[device_id] = (time.monotonic(), error.ways)
            return str(error)
        return self._do(plan, device_id) if plan else None

    def _answered(self, said: str, device_id: str) -> str | None:
        """The answer to which one she just asked."""
        asked_at, ways = self._which.pop(device_id, (0.0, {}))
        if not ways or time.monotonic() - asked_at > ANSWER_SECONDS:
            return None
        if words.tidy(said) in {
            "never mind",
            "nevermind",
            "none",
            "neither",
            "none of them",
            "cancel",
            "forget it",
            "no",
        }:
            return "Okay."
        if (which := words.picked(said, list(ways))) is None:
            return None
        return self._do(list(ways.values())[which], device_id)

    def _wanted(self, wish: words.Wish, asker: str) -> Plan | None:
        """The one thing a wish comes down to; None when it's no wish she can place. Raises OpenError."""
        if wish.do == words.SHOW:
            return self._to_show(wish, asker)
        if wish.do in (words.CLOSE, words.BACK):
            return self._to_close(wish, asker)
        here = self._device(asker)
        if here is None:
            return None
        if wish.do == words.OTHER:
            return self._another(here)
        if self._up(asker).what == CAMERAS:
            return None  # a next one only makes sense with one camera on the screen
        return Plan(here, wish.do, f"the {wish.do} camera")

    def _another(self, here: dr.BaseDeviceEntry) -> Plan | None:
        """ "A different camera": the other one of two, else she asks which."""
        now = self._up(here.id).camera
        others = {key: name for key, name in self._chosen(here).items() if key != now}
        if not others:
            raise OpenError("That's the only camera I may show here.")
        ways = {name: self._camera(here, key, name) for key, name in others.items()}
        if len(ways) == 1:
            return next(iter(ways.values()))
        raise WhichError(f"Which one: {_listed(list(ways)[:MOST_NAMES], 'or')}?", ways)

    # ---- Showing -------------------------------------------------------------------------------

    def _to_show(self, wish: words.Wish, asker: str) -> Plan | None:
        """What to show and where. A camera's name may have a room in it ("the camera in the kitchen"), so the whole of it
        is tried as one before its end is taken for a place ("the driveway in the kitchen").
        """
        here, up = self._here(asker), self._up(asker)
        over = wish.over and up.what in (CAMERA, CAMERAS) and _KIND_OF_DISPLAY.search(wish.what)
        if over and (there := self._place(wish.what, asker)):  # "switch it to the TV"
            return self._thing(wish, "it", there[0], asker, sure=True, places=there)
        if here and (plan := self._thing(wish, wish.what, here, asker, sure=False)):
            return plan
        for cut in reversed(list(_WHERE.finditer(f" {wish.what}"))):
            what, place = f" {wish.what}"[: cut.start()].strip(), f" {wish.what}"[cut.end() :].strip()
            if not what or not (there := self._place(place, asker)):
                continue
            if plan := self._thing(wish, words.without_the(what), there[0], asker, sure=True, places=there):
                return plan
        return self._thing(wish, wish.what, here, asker, sure=True) if here else None

    def _thing(
        self,
        wish: words.Wish,
        what: str,
        device: dr.BaseDeviceEntry,
        asker: str,
        sure: bool,
        places: list[dr.BaseDeviceEntry] | None = None,
    ) -> Plan | None:
        """[what] on [device], or None when it isn't anything she can show. [sure]: how the words are to be read is
        settled, so why it can't be shown may be said. [places]: every display it may be meant for; two TVs make her ask.
        """
        if places and len(places) > 1:
            ways = {_called(d): plan for d in places if (plan := self._found(wish, what, d, asker, sure, there=True))}
            if len(ways) > 1:
                raise WhichError(f"On which one: {_listed(list(ways), 'or')}?", ways)
            return next(iter(ways.values()), None)
        return self._found(wish, what, device, asker, sure, there=bool(places))

    def _found(
        self, wish: words.Wish, what: str, device: dr.BaseDeviceEntry, asker: str, sure: bool, there: bool
    ) -> Plan | None:
        """What [what] is, on [device]. With another display named ([there]), "it" is what's up where they are."""
        up = self._up(asker)
        if wish.bare and not words.is_camera(what):
            return None
        if what in words.IT or (there and what == "camera" and up.what == CAMERA):
            return self._same(device, up) if there and up.what in (CAMERA, CAMERAS) else None
        return (
            self._own_screen(wish, what, device)
            or (None if words.is_past(what) else self._camera_asked(wish, what, device, sure))
            or self._page(wish, what, device)
        )

    def _same(self, device: dr.BaseDeviceEntry, up: Up) -> Plan:
        """What's up on the display they're at, on another one ("put it on the TV")."""
        if up.what == CAMERAS:
            return self._cameras(device)
        name = display_settings.cameras(self.hass).get(up.camera, "")
        return self._camera(device, up.camera, name)

    def _own_screen(self, wish: words.Wish, what: str, device: dr.BaseDeviceEntry) -> Plan | None:
        """The app's own screens: home, the photos, the clock, the timers, her settings."""
        kind = next((kind for kind, names in _NAMES.items() if what in names), None)
        if kind is None or (wish.turn_on and what not in _TURNED_ON):
            return None
        if kind == PHOTOS and not display_settings.photos_for(self.core, device)["album"].get("id"):
            raise OpenError(
                "There's no photo album chosen yet. It's in Home Assistant, in my settings under Displays, Screensaver."
            )
        names = {
            HOME: "the home page",
            PHOTOS: "the photos",
            CLOCK: "the clock",
            TIMERS: "the timers and alarms",
            SETTINGS: "my settings",
        }
        return Plan(device, kind, names[kind])

    def _camera_asked(self, wish: words.Wish, what: str, device: dr.BaseDeviceEntry, sure: bool) -> Plan | None:
        """The cameras, or the one [what] names. Without the word camera, only a camera's own name will do."""
        says_camera = words.is_camera(what)
        if wish.turn_on or not (says_camera or wish.firm):
            return None
        name = words.camera_name(what)
        if not name:
            if not says_camera:
                return None
            plan = self._cameras(device)
            chosen = self._chosen(device)
            if "cameras" not in what.split() and len(chosen) == 1:  # "the camera", in a house with one
                key, only = next(iter(chosen.items()))
                return self._camera(device, key, only)
            return plan
        house = display_settings.cameras(self.hass)
        chosen = self._chosen(device)
        score, found = words.best(name, self._camera_names(chosen))
        if score < 2:
            if not sure:
                return None
            # Named better by a camera that isn't to be shown here: she says so, rather than showing another.
            elsewhere, others = words.best(name, self._camera_names(house))
            if elsewhere > score:
                score, found = elsewhere, others
        if not found or (not says_camera and score < 3 and not (words.is_out(what) and score >= 2)):
            return None
        if not (sure or score == 3 or len(found) == 1):
            return None
        shown = [key for key in found if key in chosen] or found
        ways = {house[key]: key for key in shown}
        if len(ways) > 1:
            self._may(device)
            raise WhichError(
                f"Which one: {_listed(list(ways)[:MOST_NAMES], 'or')}?",
                {called: self._camera(device, key, called) for called, key in ways.items()},
            )
        called, key = next(iter(ways.items()))
        return self._camera(device, key, called)

    def _cameras(self, device: dr.BaseDeviceEntry) -> Plan:
        """All of them, as a grid."""
        self._may(device)
        return Plan(device, CAMERAS, "the cameras")

    def _camera(self, device: dr.BaseDeviceEntry, key: str, name: str) -> Plan:
        """One of them live, when it may be shown there."""
        self._may(device)
        called = self._camera_called(name)
        if key not in self._chosen(device):
            raise OpenError(
                f"{_first_up(called)} isn't one I may show on {self._on(device)}. You can add it in Home Assistant, in my "
                "settings under Displays."
            )
        return Plan(device, CAMERA, called, {"camera": key})

    def _may(self, device: dr.BaseDeviceEntry) -> None:
        """Raises OpenError when a display shows no cameras, and says what to do about it: switched off there, or none
        chosen. Neither is hers to change.
        """
        if not self.shows.get(device.id, Shows()).cameras:
            raise OpenError(
                f"Cameras are switched off on {self._on(device)}. Turn on Show the house's cameras there, in my settings "
                "in the app, and ask me again."
            )
        if not self._chosen(device):
            raise OpenError(
                "No cameras are chosen yet. Choose them in Home Assistant, in my settings under Displays, Cameras "
                "displays may show."
            )

    def _chosen(self, device: dr.BaseDeviceEntry) -> dict[str, str]:
        """The cameras chosen for a display, with their names; one that's gone from Home Assistant isn't there."""
        house = display_settings.cameras(self.hass)
        return {key: house[key] for key in display_settings.cameras_for(self.core, device) if key in house}

    def _camera_names(self, cameras: dict[str, str]) -> list[tuple[str, str]]:
        """Every name for each camera: its own, its aliases in Home Assistant, and the room it's in when it's the only one
        there.
        """
        entities, devices, areas = er.async_get(self.hass), dr.async_get(self.hass), ar.async_get(self.hass)
        names: list[tuple[str, str]] = []
        there: dict[str, list[str]] = {}
        for key, name in cameras.items():
            names.append((key, name))
            device = devices.async_get(key)
            entries = [e for e in er.async_entries_for_device(entities, key) if e.domain == "camera"] if device else []
            if device is None and (entry := entities.async_get(key)):
                entries = [entry]
            names += [(key, alias) for e in entries for alias in e.aliases if isinstance(alias, str)]
            area = next((e.area_id for e in entries if e.area_id), device.area_id if device else None)
            if area:
                there.setdefault(area, []).append(key)
        for area_id, keys in there.items():
            if len(keys) == 1 and (room := areas.async_get_area(area_id)):
                names += [(keys[0], called) for called in (room.name, *room.aliases)]
        return names

    def _page(self, wish: words.Wish, what: str, device: dr.BaseDeviceEntry) -> Plan | None:
        """A dashboard or a room's page by its name. "Open" and "put on" need the word for it: a dashboard called Lights,
        or a garage, isn't what "open the garage" is about.
        """
        if wish.turn_on or wish.quiet or words.is_camera(what):
            return None
        name = _A_PAGE.sub("", what)
        said_so = name != what
        want = _squashed(name)
        for path, titles, on_its_own in self._pages():
            if want in {_squashed(title) for title in titles} and (said_so or on_its_own):
                return Plan(device, PAGE, f"the {titles[0]} page", {"path": path, "title": titles[0]})
        if not (said_so or wish.firm) or "home" not in self._panels():
            return None
        for area in ar.async_get(self.hass).async_list_areas():
            if want in {_squashed(called) for called in (area.name, *area.aliases)}:
                return Plan(
                    device,
                    ROOM,
                    f"the {area.name}",
                    {"path": f"home/areas-{area.id}", "area": area.id, "title": area.name},
                )
        return None

    def _panels(self) -> dict[str, Any]:
        """Home Assistant's dashboards and pages, by their address."""
        return self.hass.data.get(DATA_PANELS, {})

    def _pages(self) -> list[tuple[str, tuple[str, ...], bool]]:
        """The pages she may open: (address, its names, whether the name alone is enough). Not those only for admins: a
        display on the wall is everyone's.
        """
        pages: list[tuple[str, tuple[str, ...], bool]] = []
        for path, panel in self._panels().items():
            if panel.require_admin or path in ("home", "lovelace", "profile", "notfound"):
                continue
            # The map is a dashboard of its own by now, known by its address.
            kind = path if path in _BUILT_IN else panel.component_name
            if titles := _BUILT_IN.get(kind):
                pages.append((path, titles, kind in _PLAIN))
            elif panel.sidebar_title:
                pages.append((path, (panel.sidebar_title,), False))
        return pages

    # ---- Closing -------------------------------------------------------------------------------

    def _to_close(self, wish: words.Wish, asker: str) -> Plan | None:
        """Takes it off the screen they're at, or off the one other display it's on. What was named has to be what's up."""
        what, place = wish.what, None
        for cut in reversed(list(_CLOSE_WHERE.finditer(f" {what}"))):
            if there := self._place(f" {what}"[cut.end() :].strip(), asker):
                place, what = there[0], f" {what}"[: cut.start()].strip()
                break
        what = "" if what in words.IT else what
        here = place or self._here(asker)
        if here is None or not self._is_up(wish, what, here):
            others = [d for d in self._others(asker) if self._up(d.id).what and what and self._is_up(wish, what, d)]
            if place or len(others) != 1:
                return None
            here = others[0]
        return Plan(here, BACK if wish.do == words.BACK else CLOSE, self._up_name(self._up(here.id)))

    def _is_up(self, wish: words.Wish, what: str, device: dr.BaseDeviceEntry) -> bool:
        """Whether [what] is on a display's screen now, so that it's what's to go."""
        up = self._up(device.id)
        if not up.what:
            return False
        if not what:
            return True
        if up.what in (CAMERA, CAMERAS):
            name = words.camera_name(what)
            chosen = self._camera_names(self._chosen(device))
            named = not name or words.best(name, chosen)[0] >= 2
            return named and (words.is_camera(what) or wish.firm)
        said_so = _A_PAGE.sub("", what) != what or what in ("dashboard", "page", "map", "calendar")
        return what in _NAMES.get(up.what, ()) or (up.what in (PAGE, ROOM) and said_so)

    # ---- Which display -------------------------------------------------------------------------

    def _device(self, device_id: str) -> dr.BaseDeviceEntry | None:
        """A display that can show things, by its device."""
        return next(
            (d for d in displays(self.hass, self.core.entry.entry_id) if d.id == device_id and d.id in self.shows), None
        )

    def _here(self, asker: str) -> dr.BaseDeviceEntry | None:
        """The display they're talking to her on, or for a voice satellite the one in its room."""
        if here := self._device(asker):
            return here
        area, _ = self.core.area_of(asker)
        return next((d for d in rooms.in_turn(self.core, self._others(asker)) if area and d.area_id == area), None)

    def _others(self, asker: str) -> list[dr.BaseDeviceEntry]:
        """The wall displays besides this one that can show things."""
        everyone = displays(self.hass, self.core.entry.entry_id)
        return [d for d in everyone if d.id != asker and d.id in self.shows and self.core.hub.shared(d.id)]

    def _place(self, place: str, asker: str) -> list[dr.BaseDeviceEntry]:
        """The display somebody means by "the living room TV", "the tablet in the kitchen" or "the other screen": the first is
        the one to use, and more than one when it isn't clear. Empty when it's no place with a display.
        """
        place = words.without_the(re.sub(r"\s+(?:in|on|at)\s+(?:the\s+|my\s+|our\s+)?", " ", place))
        on_a_wall = rooms.in_turn(self.core, self._others(asker))
        me = self._device(asker)
        if me and self.core.hub.shared(me.id):
            on_a_wall = [me, *on_a_wall]
        if place in ("other screen", "other display", "other 1", "other tablet", "other tv"):
            return [d for d in on_a_wall if d.id != asker]
        kind = None
        room = place
        while match := _KIND_OF_DISPLAY.search(room):
            kind = kind or match[0].strip()
            room = room[: match.start()].strip()
        if not kind:  # "the tablet in the kitchen" is "tablet kitchen" by now
            first, _, rest = place.partition(" ")
            if first in (*_TVS, "tablet", "display", "screen") and rest:
                kind, room = first, rest
        if not room:
            if me and self._is_a(me, kind):
                return [me]
            fitting = [d for d in on_a_wall if self._is_a(d, kind)]
            area, _ = self.core.area_of(asker)
            return [d for d in fitting if area and d.area_id == area][:1] or fitting
        if by_name := [d for d in on_a_wall if _squashed(place) == _squashed(_called(d))]:
            return by_name[:1]
        areas = [
            a.id
            for a in ar.async_get(self.hass).async_list_areas()
            if _squashed(room) in {_squashed(name) for name in (a.name, *a.aliases)}
        ]
        in_room = [d for d in on_a_wall if d.area_id in areas]
        if there := [d for d in in_room if self._is_a(d, kind)] or ([] if kind in _TVS else in_room):
            return there[:1]
        # A display in no room, or one called after another: "the couch tablet".
        return [d for d in on_a_wall if self._is_a(d, kind) and _squashed(room) == _squashed(_bare(d))][:1]

    def _is_a(self, device: dr.BaseDeviceEntry, kind: str | None) -> bool:
        """Whether a display is a TV, or a tablet, when that's what was said."""
        tv = self.core.hub.reported.get(device.id, Reported()).tv
        return tv if kind in _TVS else not tv if kind == "tablet" else True

    def _up(self, device_id: str) -> Up:
        """What a display has up."""
        return self.shows.get(device_id, Shows()).up

    # ---- Doing it ------------------------------------------------------------------------------

    @callback
    def _do(self, plan: Plan, asker: str) -> str:
        """Sends it on its way, and says so in a few words."""
        elsewhere = plan.device.id != asker
        try:
            self._send(plan, asker)
        except OpenError as error:
            return str(error)
        if plan.what in (CLOSE, BACK):
            return f"Okay, it's off {self._on(plan.device)}." if elsewhere else "Okay."
        if elsewhere:
            return f"{_first_up(plan.name)} {_be(plan.name)} on {self._on(plan.device)}."
        return f"Here {_be(plan.name)} {plan.name}."

    @callback
    def _send(self, plan: Plan, asker: str) -> None:
        """Queues it for the display. Another one has to be on, showing her: nothing can open the app from outside."""
        if plan.device.id != asker and not rooms.is_on(self.core, plan.device):
            raise OpenError(
                f"I can't reach {self._on(plan.device)} right now: it's off, or showing another app. Open Lena on it and "
                "ask me again."
            )
        shown = self.shows.setdefault(plan.device.id, Shows())
        (shown.sent,) = self.core.hub.send([plan.device], "show", {"what": plan.what, **plan.data})
        if plan.what in KINDS:  # until its next sync says so itself
            shown.up = Up("" if plan.what == HOME else plan.what, str(plan.data.get("camera", "")))
        elif plan.what in (CLOSE, BACK):
            shown.up = Up()

    @callback
    def for_model(self, asker: str, what: str, name: str | None, room: str | None) -> dict[str, Any]:
        """The same for what her model understood (show_on_display): [what] is one of KINDS or CLOSE. Raises OpenError with
        what there is to choose from.
        """
        there = self._place(plain(room), asker) if room and room.strip() else []
        if room and room.strip() and not there:
            raise OpenError(f"There's no display to show it on called {room}. There are: {self._all_names(asker)}")
        device = there[0] if there else self._here(asker)
        if device is None:
            raise OpenError(f"Say on which display. There are: {self._all_names(asker)}")
        if what == CLOSE:
            plan: Plan | None = Plan(device, CLOSE, self._up_name(self._up(device.id)))
            if not self._up(device.id).what:
                raise OpenError("There's nothing of yours on that screen to close")
        elif what in (CAMERA, CAMERAS):
            asked = f"{plain(name or '')} camera" if what == CAMERA and name else "cameras"
            plan = self._camera_asked(words.Wish(words.SHOW, asked, firm=True), asked, device, sure=True)
            if plan is None:
                raise OpenError(
                    f"There's no camera called {name}. There are: {', '.join(self._chosen(device).values())}"
                )
        elif what in (PAGE, ROOM):
            asked = f"{plain(name or '')} page"
            plan = self._page(words.Wish(words.SHOW, asked, firm=True), asked, device)
            if plan is None:
                pages = [titles[0] for _, titles, _ in self._pages()]
                areas = [a.name for a in ar.async_get(self.hass).async_list_areas()]
                raise OpenError(f"There's no page called {name}. There are: {', '.join(sorted({*pages, *areas}))}")
        else:
            plan = self._own_screen(words.Wish(words.SHOW), what, device)
        assert plan is not None  # _own_screen knows each of the kinds left
        self._send(plan, asker)
        return {
            "closed" if what == CLOSE else "showing": plan.name,
            "on": "this display" if device.id == asker else _called(device),
        }

    def _all_names(self, asker: str) -> str:
        """The displays she can show things on, for her model."""
        here = self._device(asker)
        return ", ".join(_called(d) for d in [*([here] if here else []), *self._others(asker)]) or "none"

    def _on(self, device: dr.BaseDeviceEntry) -> str:
        """A display in a sentence: "the Living Room TV"."""
        name = _called(device)
        return name if plain(name).startswith(("the ", "my ")) or "'" in name or "’" in name else f"the {name}"

    @staticmethod
    def _camera_called(name: str) -> str:
        """A camera in a sentence: "the Back Yard camera", also when its name already says so."""
        if not name:
            return "one of the cameras"
        return f"the {name}" if words.is_camera(plain(name)) else f"the {name} camera"


def _called(device: dr.BaseDeviceEntry) -> str:
    """A display's name."""
    return device.name_by_user or device.name or DOMAIN


def _squashed(name: str) -> str:
    """A name to compare, however it's written: "To-do lists" is "todolist"."""
    return "".join(w.removesuffix("s") for w in words.without_the(plain(name)).split())


def _bare(device: dr.BaseDeviceEntry) -> str:
    """A display's name without what kind it is: "couch" for the Couch tablet."""
    return _KIND_OF_DISPLAY.sub("", plain(_called(device)))


def _listed(names: list[str], last: str) -> str:
    """ "A, B or C"."""
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} {last} {names[-1]}"


def _first_up(text: str) -> str:
    """The first letter as at the start of a sentence."""
    return text[:1].upper() + text[1:]


def _be(name: str) -> str:
    """ "Here's the clock", "here are the photos"."""
    return "are" if name in ("the cameras", "the photos", "the timers and alarms", "my settings") else "is"
