"""Where her 3D figure is: on one of the displays she's switched on for, and never on two.

She's one person, so she's in one place. Here is decided where, and a display draws her only while it has been told
that she's there. Each display she's switched on for keeps a request open (POST /api/lena/figure/where, LenaWhereView)
that says what's going on there, and is answered the moment something changes.

**One place.** A display has her for LEASE_SECONDS at a time, counted from when it asked, so it stops drawing her before
that time is over here. To send her somewhere else, the display she's on is told first. Only once it has said that she's
gone, or its time is over because it lost its connection, does the next one get her. After Home Assistant started
nobody gets her until any time given out before must be over, unless a display says that it has her. By herself she
leaves with a bit of a show (FigureTravel.kt), which takes a few seconds: the display goes on asking and has her for as
long, and is told at once when she's needed somewhere else by then.

**Where to**, the first of these that says something:

0. *She's hiding* (hide and seek, games.py): on the display she hid on, whatever goes on elsewhere, or she'd give herself
   away by coming to whoever asks for a hint. It has her stay out of sight when that one doesn't show her at all. While
   they're still counting she's looking for a spot: she flies from one display to the next, never for long, and is
   nowhere for a moment before she hides. Where she looks says nothing about where she hides.
1. *Something's happening on a display*: somebody talks to her there, she speaks, it rings, its camera or a call is on.
   She goes there at once, and stays until it's over. A second one waits its turn, except for what comes out of several
   displays at the same moment (an announcement): then it's one in a room with someone in it.
2. *It just ended*: she stays for REST_SECONDS.
3. *She's asleep*: a bedroom with someone in it, then any room with someone in it, then an empty bedroom, then wherever.
   She follows somebody once they've been in the other room for SETTLED_SECONDS, and doesn't move between two places that
   are as good.
4. *By day* she lives there too, and doesn't follow anybody around: she keeps someone company for a while, wanders off
   through the house, and looks in again. Every stop is in another room than the last, rather one she hasn't been in for
   a while. About half of them are where someone is, and those are longer. In a room it's a tablet rather than a TV.

A phone has her only while something happens on it: it's with someone, not in a room. She's never sent to a display
that's off or shows something else, and no screen is turned on for her.
"""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
import logging
import random
import time
from typing import TYPE_CHECKING, Any

from aiohttp import web
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.http import KEY_HASS, HomeAssistantView
from homeassistant.util import dt as dt_util

from . import access
from .displays import display_id_of, displays
from .runtime import loaded_core

if TYPE_CHECKING:
    from .core import LenaCore  # core.py loads this module

_LOGGER = logging.getLogger(__name__)

# How long a request stays open when nothing changes. The display asks again at once.
WAIT_SECONDS = 3
# How long a display has her after it asked, without asking again: long enough for two requests in a row and a hiccup of
# the Wi-Fi, and short, because she's nowhere else until it's over. A display not heard from for this long is gone too.
LEASE_SECONDS = 10
# After a conversation, or whatever else happened, she stays where she is for this long.
REST_SECONDS = 2 * 60
# By day she's in one place for something between these: with someone who was there when she came, and by herself. Even the
# shortest is a few photos of a slideshow.
COMPANY_SECONDS = (15 * 60, 45 * 60)
ALONE_SECONDS = (6 * 60, 20 * 60)
# With someone in another room than hers, how often she goes there next rather than exploring.
WITH_PEOPLE = 0.5
# A room she was in less than this long ago is less likely to be next, the more so the shorter it's been.
AGAIN_SECONDS = 3 * 60 * 60
# How often it's a TV where there's a choice between that and a tablet.
TO_A_TV = 0.1
# Asleep, she takes a room for one with someone in it, or an empty one, once it's been so for this long.
SETTLED_SECONDS = 5 * 60
# An announcement comes out of several displays within this long: she can still change to one with someone there.
TOGETHER_SECONDS = 5
# Her display showing something else: it may be back in a moment, so she isn't sent off right away.
BACK_SECONDS = 10
# How often she looks around while nobody tells her anything, and how old what the rooms' sensors said may be when
# somebody does: every request of every display has her look.
LOOK_SECONDS = 10
SENSORS_SECONDS = 2
# Looking for a spot to hide: how long she's on each display, how long she's nowhere before she goes back to the same one or
# hides, how many displays she looks at, and when she has to be done, because by then they've counted to twenty.
SPOT_SECONDS = 4
NOWHERE_SECONDS = (1, 3)
MOST_SPOTS = 5
LOOKING_SECONDS = 22
# The night clock's hours in the app (isNight in Display.kt), when she lies on it asleep.
NIGHT_FROM = 22
NIGHT_UNTIL = 6

TABLET = "tablet"
TV = "tv"
PHONE = "phone"
KINDS = (TABLET, TV, PHONE)
MAX_RUN = 64


@dataclass
class Screen:
    """A display she's switched on for, as it last said."""

    device_id: str
    kind: str = TABLET
    shows: bool = False  # she could be seen there now: nothing hides her
    has: bool = False  # it's drawing her, or may
    leaving: bool = False  # and she's on her way out there
    busy: float | None = None  # since when something's been happening there
    seen: float = 0.0
    run: str = ""  # which start of its app says so
    number: int = 0  # and which of its requests, so one that got here late changes nothing
    waiting: asyncio.Future[None] | None = None
    hides: bool = False  # what it was last told about her hiding there


@dataclass
class Room:
    """Whether someone's in a room, for a sleeper who isn't woken by every trip to the bathroom."""

    someone: bool
    other_since: float | None = None  # since when it's been the other way round


@dataclass(frozen=True)
class Said:
    """What a display says with a request."""

    run: str
    number: int
    kind: str
    shows: bool
    has: bool
    busy: bool
    leaving: bool = False


@dataclass(frozen=True)
class Answer:
    """What it's told: whether she's [here], whether to be quick about a change, whether that woke her, whether she's
    [hiding] there, so touching her finds her, whether she's only [looking] for a spot to hide there, and whether she's
    [leaving] and has time for it.
    """

    here: bool
    hurry: bool
    woken: bool = False
    hiding: bool = False
    looking: bool = False
    leaving: bool = False

    def as_dict(self) -> dict[str, Any]:
        """What the app gets."""
        return {
            "here": self.here,
            "hurry": self.hurry,
            "woken": self.woken,
            "hiding": self.hiding,
            "looking": self.looking,
            "leaving": self.leaving,
            "seconds": LEASE_SECONDS,
        }


@dataclass
class Whereabouts:
    """Where she is, and where she's going. Nothing is kept over a restart: the display that has her says so."""

    hass: HomeAssistant
    core: "LenaCore"
    clock: Callable[[], float] = time.monotonic
    rng: random.Random = field(default_factory=random.Random)
    screens: dict[str, Screen] = field(default_factory=dict)  # by device
    on: str | None = None  # the display that has her
    until: float = 0.0  # when that's over, if it isn't heard from
    to: str | None = None  # where she belongs; not [on] while she's on her way
    hurry: bool = False  # something's happening where she's going
    woken: bool = False  # and she was asleep until then
    hidden: str | None = None  # the display she's hiding on, in a game of hide and seek
    looks: list[str] = field(default_factory=list)  # the displays where she looks for a spot first, one after another
    _looks_until: float = 0.0  # when she has to be done with it
    _next_at: float | None = None  # when she goes on from the one she's on
    _nowhere_until: float = 0.0  # until then she's on none of them
    _sleeps: bool = False
    rooms: dict[str, Room] = field(default_factory=dict)  # by area, those where something can tell
    _people: dict[str, bool] = field(default_factory=dict)  # whether someone's in each of them this moment
    _noticed_at: float | None = None  # when that was looked up
    _free_at: float = field(init=False)  # nobody gets her before this
    _rest_until: float = 0.0
    _roam_at: float = 0.0
    _left: dict[str, float] = field(default_factory=dict)  # when she was last in each room
    _missed_at: float | None = None  # since when the display she belongs on has been away
    _timer: CALLBACK_TYPE | None = None

    def __post_init__(self) -> None:
        """A display may still have her from before this start."""
        self._free_at = self.clock() + LEASE_SECONDS

    @callback
    def async_stop(self) -> None:
        """Lets go of the open requests (Lena is unloading)."""
        if self._timer:
            self._timer()
            self._timer = None
        for screen in self.screens.values():
            self._answer(screen)
        self.screens.clear()

    # ---- What displays say -------------------------------------------------------------------

    async def ask(self, device_id: str, said: Said) -> Answer:
        """A display says what's going on there, and waits until what it's told changes, or for WAIT_SECONDS."""
        screen = self._hear(device_id, said)
        if screen is None:
            return Answer(here=False, hurry=False)  # overtaken by a newer request, so nobody listens to this answer
        self.look()
        if self.on == device_id != self.to and not said.has:
            self.on = None  # she has left there
            self.look()
        if not self._news(screen):
            waiting: asyncio.Future[None] = self.hass.loop.create_future()
            screen.waiting = waiting
            try:
                async with asyncio.timeout(WAIT_SECONDS):
                    await waiting
            except TimeoutError:
                pass
            if screen.number != said.number or screen.run != said.run or self.screens.get(device_id) is not screen:
                return Answer(here=False, hurry=False)
            screen.waiting = None
        here = self._here(screen)
        screen.hides = here and self._hides(device_id)
        screen.seen = self.clock()
        leaving = screen.leaving and self.on == device_id != self.to and not self.hurry
        if here or leaving:
            self.until = screen.seen + LEASE_SECONDS
        looking = here and self.hidden is not None and not screen.hides
        return Answer(here, self.hurry, here and self.woken, screen.hides, looking, leaving)

    @callback
    def _hear(self, device_id: str, said: Said) -> Screen | None:
        """Takes over what a display says; None when it's older than what it said before."""
        now = self.clock()
        screen = self.screens.get(device_id)
        if screen is None:
            screen = self.screens[device_id] = Screen(device_id)
            self._noticed_at = None  # its room may not have been looked into yet
        elif screen.run == said.run and screen.number >= said.number:
            return None
        self._answer(screen)  # its older request
        screen.run, screen.number, screen.seen = said.run, said.number, now
        screen.kind, screen.shows, screen.has, screen.leaving = (
            said.kind,
            said.shows,
            said.has,
            said.has and said.leaving,
        )
        if said.busy and screen.busy is None:
            screen.busy = now
        elif not said.busy and screen.busy is not None:
            screen.busy = None
            if device_id == self.to:
                self._rest_until = now + REST_SECONDS
                self._roam_at = self._rest_until + self._a_while(screen)
        if said.has and self.on is None:  # from before this start, so nobody else has her
            self.on, self.until, self._free_at = device_id, now + LEASE_SECONDS, now
            if self.to is None:
                self.to, self._roam_at = device_id, now + self._a_while(screen)
        return screen

    @callback
    def gone(self, device_id: str, run: str, number: int) -> None:
        """A display doesn't show Lena any more, so she isn't there either."""
        screen = self.screens.get(device_id)
        if screen is None or (screen.run == run and screen.number >= number):
            return
        self._answer(screen)
        del self.screens[device_id]
        if self.on == device_id:
            self.on = None
        self.look()

    def _here(self, screen: Screen) -> bool:
        """Whether a display may show her."""
        return self.on == self.to == screen.device_id

    def _news(self, screen: Screen) -> bool:
        """Whether there's something to tell a display. One she's leaving knows that much: only whether it has to be quick
        now, or whether she stays after all. One that has her is told when she has been found there.
        """
        here = self._here(screen)
        if screen.leaving:
            return here or self.hurry
        return here != screen.has or (here and screen.hides != self._hides(screen.device_id))

    def _hides(self, device_id: str) -> bool:
        """Whether she's hiding on a display, and not just looking there for a spot."""
        return self.hidden == device_id and not self.looks

    @staticmethod
    def _answer(screen: Screen) -> None:
        """Ends a display's open request, which looks up what to tell it."""
        if screen.waiting is not None and not screen.waiting.done():
            screen.waiting.set_result(None)

    # ---- Hide and seek -----------------------------------------------------------------------

    @callback
    def on_screen(self) -> dict[str, bool]:
        """The displays she could be seen on now, phones aside, and whether each is a TV."""
        return {s.device_id: s.kind == TV for s in self.screens.values() if s.shows and s.kind != PHONE}

    @callback
    def can_be_seen(self, device_id: str) -> bool:
        """Whether she can be seen on a display now, or somebody's talking to her there."""
        screen = self.screens.get(device_id)
        return screen is not None and (screen.shows or screen.busy is not None)

    @callback
    def hide(self, device_id: str, among: list[str] | None = None) -> None:
        """She goes to this display and stays there until she comes out. On one that doesn't show her, she's nowhere. While
        they count she looks for a spot on the displays [among] which she's hiding, as far as she can be seen there: some
        of them, in any order, and more than once where there are few. The last one can be the one she hides on.
        """
        self.hidden = device_id
        self.looks.clear()
        places = sorted(set(among or ()) & set(self.on_screen()))
        while places and len(self.looks) < MOST_SPOTS:
            self.rng.shuffle(places)
            if len(places) > 1 and self.looks[-1:] == places[:1]:
                places.append(places.pop(0))
            self.looks += places
            if len(places) == 1:
                break  # back and forth to the only one there is would be silly
        del self.looks[MOST_SPOTS:]
        self._looks_until = self.clock() + LOOKING_SECONDS
        self._next_at = None
        self._nowhere_until = 0.0
        self.look()

    def _spot(self, now: float) -> str | None:
        """Where she is in a game of hide and seek: on the next display where she looks for a spot, or on the one she
        hides on. In between she may be nowhere.
        """
        if self.looks and now >= self._looks_until:
            self.looks.clear()
            self._pause(now)
        while self.looks:
            there = self.screens.get(self.looks[0])
            if there is None or not there.shows or there.busy is not None:
                self._next_at = None  # she isn't in anybody's way
            elif self.on != self.looks[0] or self._next_at is None:
                self._next_at = now + SPOT_SECONDS if self.on == self.looks[0] else None
                return self.looks[0]
            elif now < self._next_at:
                return self.looks[0]
            else:
                self._next_at = None
            self.looks.pop(0)
            if not self.looks:
                self._pause(now)
        return None if now < self._nowhere_until else self.hidden

    def _pause(self, now: float) -> None:
        """She has looked at enough, and for a moment nobody sees her."""
        self._nowhere_until = now + self.rng.uniform(*NOWHERE_SECONDS)

    @callback
    def come_out(self) -> None:
        """The game is over: she stays where she was found for a moment, and then goes about the house as always."""
        self.hidden = None
        self.looks.clear()
        now = self.clock()
        self._rest_until = now + REST_SECONDS
        if (here := self.screens.get(self.to or "")) is not None:
            self._roam_at = self._rest_until + self._a_while(here)
        self.look()

    # ---- Where to ----------------------------------------------------------------------------

    @callback
    def look(self, _now: datetime | None = None) -> None:
        """Decides where she belongs, moves her on when the way is free, and tells the displays it matters to."""
        now = self.clock()
        for device_id in [d for d, s in self.screens.items() if now - s.seen > LEASE_SECONDS]:
            self._answer(self.screens.pop(device_id))
        if self.on is not None and now >= self.until:
            self.on = None
        if self._noticed_at is None or now - self._noticed_at >= SENSORS_SECONDS:
            self._notice(now)
        to = self._where(now)
        if to != self.to:
            _LOGGER.debug("Her figure goes from %s to %s", self.to, to)
            if self.to is not None:
                self._left[self._room(self.to)] = now
            self.to = to
        if self.on is None and self.to in self.screens and now >= self._free_at:
            self.on, self.until = self.to, now + LEASE_SECONDS
            if self.hidden is not None:
                self._spot(now)  # from now on her time there counts
        for screen in self.screens.values():
            if self._news(screen):
                self._answer(screen)
        self._look_again(now)

    @callback
    def _look_again(self, now: float) -> None:
        """Looks once more when something's due; not at all while no display has her switched on."""
        if self._timer:
            self._timer()
            self._timer = None
        if self.screens:
            soon: list[float] = [self.until, self._free_at, self._rest_until, self._roam_at]
            if self.hidden is not None:
                soon += [self._next_at or 0.0, self._nowhere_until, self._looks_until]
            due = [at - now for at in soon if at > now]
            self._timer = async_call_later(self.hass, min([LOOK_SECONDS, *due]) + 0.05, self.look)

    def _where(self, now: float) -> str | None:
        """The display she belongs on now; the module's text says by which rules."""
        if self.hidden is not None:
            self.woken, self._missed_at = False, None
            to = self._spot(now)
            # From one spot to the next, she doesn't dawdle.
            self.hurry = bool(self.looks) or now < self._nowhere_until
            return to
        here = self.screens.get(self.to or "")
        if busy := self._busiest(here, now):
            if not self.hurry or busy is not here:
                self.woken, self._sleeps = self._sleeps, False
            self.hurry = True
            self._missed_at = None
            return busy.device_id
        self.hurry = self.woken = False
        if here is None and self.to is not None:
            if self._missed_at is None:
                self._missed_at = now
            if now - self._missed_at < BACK_SECONDS:
                return self.to
        self._missed_at = None
        if here is not None and now < self._rest_until:
            return self.to
        if here is None and now < self._free_at:
            return None  # the others are still coming back
        places = [s for s in self.screens.values() if s.shows]
        places = [s for s in places if s.kind != PHONE] or places  # a home with nothing but phones
        if not places:
            return here.device_id if here else None
        self._sleeps = self.asleep()
        if self._sleeps:
            self._roam_at = now  # once she's up, she goes somewhere
            best = min(self._bed(s) for s in places)
            beds = [s for s in places if self._bed(s) == best]
            return (here if here in beds else self._one_of(beds)).device_id
        if here is not None and now < self._roam_at:
            return here.device_id
        there = self._roam(places, now)
        self._roam_at = now + self._a_while(there)
        return there.device_id

    def _busiest(self, here: Screen | None, now: float) -> Screen | None:
        """The display where something's happening that she's needed for, if any. She stays with what she's in."""
        busy = [s for s in self.screens.values() if s.busy is not None]
        if not busy:
            return None
        first = min(busy, key=lambda s: (not self._someone(s), s.kind == TV, s.busy or 0.0))
        if here is None or here.busy is None:
            return first
        # An announcement that began in an empty room, and comes out of a display with someone there too.
        starting = now - here.busy < TOGETHER_SECONDS and self._area(here) in self.rooms
        return first if starting and self._someone(first) and not self._someone(here) else here

    def _bed(self, screen: Screen) -> int:
        """How good a display is to sleep on; less is better."""
        area = self._area(screen)
        room = self.rooms.get(area or "")
        someone = room is not None and room.someone
        if self.core.is_bedroom(area):
            return 0 if someone else 2
        return 1 if someone else 3

    def _roam(self, places: list[Screen], now: float) -> Screen:
        """Where she goes next by day: another room, wherever there is one."""
        here = self._room(self.to) if self.to is not None else None
        places = [s for s in places if self._room(s.device_id) != here] or places
        with_someone = [s for s in places if self._someone(s)]
        if with_someone and self.rng.random() < WITH_PEOPLE:
            room = self._one_of_rooms(with_someone, now)
            return self._one_of([s for s in with_someone if self._room(s.device_id) == room])
        empty = [s for s in places if not self._someone(s)] or places
        kind = self._one_of(empty).kind
        empty = [s for s in empty if s.kind == kind]
        room = self._one_of_rooms(empty, now)
        return self.rng.choice([s for s in empty if self._room(s.device_id) == room])

    def _one_of_rooms(self, places: list[Screen], now: float) -> str:
        """The room of one of these, rather one she hasn't been in for a while."""
        rooms = sorted({self._room(s.device_id) for s in places})
        ago = [min(AGAIN_SECONDS, now - self._left.get(room, now - AGAIN_SECONDS)) + 1 for room in rooms]
        return self.rng.choices(rooms, ago)[0]

    def _one_of(self, places: list[Screen]) -> Screen:
        """Any of these, mostly a tablet."""
        tvs = [s for s in places if s.kind == TV]
        others = [s for s in places if s.kind != TV]
        if tvs and others:
            return self.rng.choice(tvs if self.rng.random() < TO_A_TV else others)
        return self.rng.choice(places)

    def _a_while(self, screen: Screen) -> float:
        """How long she stays on a display by day."""
        return self.rng.uniform(*(COMPANY_SECONDS if self._someone(screen) else ALONE_SECONDS))

    # ---- What she goes by --------------------------------------------------------------------

    def asleep(self) -> bool:
        """Whether she's asleep: while the house is, and whenever the night clock shows her so."""
        hour = dt_util.now().hour
        return (
            self.core.outside_waking_hours()
            or hour >= NIGHT_FROM
            or hour < NIGHT_UNTIL
            or self.core.feelings.energy == "Drained"
        )

    def _room(self, device_id: str) -> str:
        """The room of a display, or the display itself when it isn't in one."""
        area_id, _ = self.core.area_of(device_id)
        return area_id or device_id

    def _area(self, screen: Screen) -> str | None:
        """The room a display is in."""
        area_id, _ = self.core.area_of(screen.device_id)
        return area_id

    def _sees(self, area_id: str) -> bool | None:
        """Whether someone's in a room this moment; None when nothing there can tell."""
        if self.core.stories.asleep_in(area_id) or self.core.calls.talking_in(area_id):
            return True  # too still for a sensor
        return self.core.seeing.someone_in(area_id)

    def _someone(self, screen: Screen) -> bool:
        """Whether someone's in a display's room this moment, as far as anything can tell."""
        return self._people.get(self._area(screen) or "", False)

    def _notice(self, now: float) -> None:
        """Looks into the rooms that have her displays. Whoever's there the first time has been there."""
        self._noticed_at = now
        areas = {area for screen in self.screens.values() if (area := self._area(screen))}
        self._people = {area: someone for area in areas if (someone := self._sees(area)) is not None}
        self.rooms = {area: self.rooms.get(area) or Room(someone) for area, someone in self._people.items()}
        for area, room in self.rooms.items():
            if self._people[area] == room.someone:
                room.other_since = None
            elif room.other_since is None:
                room.other_since = now
            elif now - room.other_since >= SETTLED_SECONDS:
                room.someone, room.other_since = self._people[area], None


def read(body: dict[str, Any]) -> Said | None:
    """What a display's request says, or None when it isn't one."""
    run, number, kind = body.get("run"), body.get("number"), body.get("kind")
    if not isinstance(run, str) or not 0 < len(run) <= MAX_RUN or not isinstance(number, int) or kind not in KINDS:
        return None
    return Said(
        run=run,
        number=number,
        kind=kind,
        shows=body.get("shows") is True,
        has=body.get("has") is True,
        busy=body.get("busy") is True,
        leaving=body.get("leaving") is True,
    )


class LenaWhereView(HomeAssistantView):
    """POST /api/lena/figure/where {"id": "<the app's own id>", "run", "number", "kind": "tablet", "tv" or "phone",
    "shows", "has", "busy", "leaving"}: a display her figure is switched on for says whether she'd be seen there now,
    whether it has her, whether something's happening there (somebody talks to her, she speaks, it rings), and whether
    she's on her way out. Answers {"here", "hurry", "woken", "hiding", "looking", "leaving", "seconds"} when that changes,
    or after WAIT_SECONDS: whether it may show her, or she's [leaving] and it may until she's out, for so many seconds
    from when it asked. [run] and [number] tell its requests apart. With "gone": true it doesn't show Lena any more. {"id",
    "found": true} says that somebody touched her there while she was hiding (games.py), and answers {"found"}.
    """

    url = "/api/lena/figure/where"
    name = "api:lena:figure:where"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        """Hears and answers one display."""
        hass = request.app[KEY_HASS]
        if denied := access.refused(self, request):  # admins and the users chosen in her options
            return denied
        core = loaded_core(hass)
        if core is None:
            return self.json_message("Lena isn't set up", status_code=404)
        try:
            body = await request.json()
        except ValueError:
            return self.json_message("Expected JSON", status_code=400)
        found = isinstance(body, dict) and body.get("found") is True
        said = read(body) if isinstance(body, dict) else None
        if said is None and not found:
            return self.json_message("Expected run, number and kind", status_code=400)
        device = _display(hass, core.entry.entry_id, str(body.get("id") or ""))
        if device is None:
            return self.json_message("Not a registered display: register first", status_code=404)
        if said is None or found:
            return self.json({"found": core.games.touched(device.id)})
        if body.get("gone") is True:
            core.whereabouts.gone(device.id, said.run, said.number)
            return self.json(Answer(here=False, hurry=False).as_dict())
        return self.json((await core.whereabouts.ask(device.id, said)).as_dict())


@callback
def _display(hass: HomeAssistant, entry_id: str, display_id: str) -> dr.BaseDeviceEntry | None:
    """The display with the app's own id."""
    return next((d for d in displays(hass, entry_id) if display_id_of(d) == display_id), None)
