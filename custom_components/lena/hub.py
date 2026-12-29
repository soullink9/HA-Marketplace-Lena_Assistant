"""What Lena asks her displays to do, and what they tell her back.

Her tools in Assist set timers, alarms and reminders, change the volume, and say
things on displays: those happen on the tablet or phone, so they're queued here for the display and the
app collects them (POST /api/lena/display/sync). A wall display syncs every few seconds; a phone right
after each answer. At the same time the app reports its own timers, alarms and reminders and its volume,
so she can say how long is left on the pasta, or cancel the right one.

A command is for one display: the one named ("tell the kitchen"), or the one she was asked through.
Nothing here is kept over a restart of Home Assistant: commands are collected within seconds, and
what's set lives on the displays.
"""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from functools import partial
import logging
import re
import time
from typing import Any
import uuid

from aiohttp import web
from homeassistant.components.http import KEY_HASS_USER
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers import area_registry as ar, device_registry as dr
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.http import KEY_HASS, HomeAssistantView
from homeassistant.util import dt as dt_util

from . import access, brain, display_settings
from .const import SIGNAL_AVAILABLE, SIGNAL_PHASE
from .displays import display_id_of, displays
from .runtime import loaded_core

_LOGGER = logging.getLogger(__name__)

KEEP_SECONDS = 15 * 60  # a command no display collected in this long is dropped
# A wall display syncs every 3 seconds while it shows her, and every 30 after a failed sync. Two failed syncs
# in a row, or a minute with another app in front or the screen off, and it can't take an announcement.
OFFLINE_SECONDS = 60
# On a wall display an announcement is for whoever's in the room now: one it couldn't take within this long (off,
# another app in front) is dropped, rather than said to an empty room when the display is back. A phone, which only
# collects after an answer, shows it as a notification then, so there it's kept like any other command.
ANNOUNCE_SECONDS = 60
# How long whoever asked for a call has to get their call screen up (calls.py), once she's said that she's calling:
# a display that comes to it later doesn't start a call nobody is waiting for.
CALL_SECONDS = 45
# How long something she was asked to show waits for its display (opening.py): one that comes on later, or was busy till
# then, doesn't open a camera nobody is waiting for any more.
SHOW_SECONDS = 30
KINDS = ("timer", "alarm", "reminder")
# What a display can be doing, in the words of Home Assistant's Assist satellite states.
PHASES = ("idle", "listening", "processing", "responding")
# How long a phone counts as being in the car after it last said so: it says so before each question there, so one
# that lost its connection on the way isn't still in the car an hour later.
CAR_SECONDS = 15 * 60


class TargetError(ValueError):
    """Which display was meant couldn't be worked out; the message says what to ask."""


@dataclass
class Command:
    """One thing for one display to do."""

    seq: int
    device_id: str
    type: str  # timer, alarm, reminder, cancel, volume, alarm_volume, announce, story, call, show
    data: dict[str, Any]
    at: float = field(default_factory=lambda: time.time())  # looked up each time, so tests can move the clock
    collected: asyncio.Event = field(default_factory=asyncio.Event)

    def as_dict(self) -> dict[str, Any]:
        """What the app gets."""
        return {"seq": self.seq, "type": self.type, **self.data}


@dataclass
class Reported:
    """What a display last said it has: its timers, alarms and reminders, and its volume (0-100)."""

    countdowns: list[dict[str, Any]] = field(default_factory=list)
    volume: int | None = None
    seen: float = 0.0
    wake_word: str | None = None  # the phrase it listens for (WakePhrase name), or None when it doesn't listen
    phase: str | None = None  # what it's doing: idle, listening, processing or responding (PHASES)
    place: str | None = None  # brain.WATCH or brain.CAR: with someone rather than in a room (with_them)
    wall: bool = False  # a wall display, which syncs every few seconds while it shows her (OFFLINE_SECONDS)
    feeling: bool = False  # it says her answers with her voice with feeling (tts.py), so she may laugh in them
    tv: bool = False  # a TV, which leaves the talking to a tablet in its room (rooms.py)
    used: float = 0.0  # when someone last touched it or talked to her on it


class Hub:
    """The queue of commands for each display, and what each display last reported."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        """Empty: nothing queued, nothing reported. boot changes with every start, so an app whose
        numbers came from before a restart starts again from the beginning.
        """
        self.hass = hass
        self.entry_id = entry_id
        self.boot = uuid.uuid4().hex
        self._started = time.time()
        self._seq = 0
        self._queue: list[Command] = []
        self.reported: dict[str, Reported] = {}
        self._quiet_timers: dict[str, CALLBACK_TYPE] = {}  # wall display -> its OFFLINE_SECONDS timer
        self._offline: set[str] = set()  # wall displays that stopped syncing
        self._later: set[CALLBACK_TYPE] = set()  # what's still to be looked at (later)
        # What she said aloud on each display on her own lately (announcements, speaking first), for her
        # context there (brain.said_aloud), so she can say it again.
        self.said: dict[str, list[tuple[datetime, str]]] = {}

    @callback
    def async_stop(self) -> None:
        """Stops watching the wall displays (Lena is unloading)."""
        for cancel in self._quiet_timers.values():
            cancel()
        self._quiet_timers.clear()
        for cancel in self._later:
            cancel()
        self._later.clear()

    @callback
    def later(self, seconds: float, look: Callable[[], None]) -> None:
        """Calls [look] in a while, unless Lena is unloaded by then."""

        @callback
        def now(_now: datetime) -> None:
            self._later.discard(cancel)
            look()

        cancel = async_call_later(self.hass, seconds, now)
        self._later.add(cancel)

    # ---- Which display -----------------------------------------------------------------------

    @callback
    def targets(
        self, device_ids: list[str] | None = None, room: str | None = None, asking: str | None = None
    ) -> list[dr.BaseDeviceEntry]:
        """The displays meant: the ones chosen, else the ones in the room named, else the one asked
        through, else the only one there is. Raises TargetError saying what's missing.
        """
        everyone = displays(self.hass, self.entry_id)
        if not everyone:
            raise TargetError(
                "There are no Lena displays yet: the Lena app registers itself once Home Assistant is set up in it"
            )
        if device_ids:
            chosen = [d for d in everyone if d.id in device_ids]
            if len(chosen) != len(set(device_ids)):
                raise TargetError("Choose Lena displays (devices under the Lena integration)")
            return chosen
        if room and room.strip():
            area = find_area(self.hass, room)
            if area is None:
                names = sorted({a.name for a in ar.async_get(self.hass).async_list_areas()})
                raise TargetError(f"There's no room called {room}. The rooms are: {', '.join(names)}")
            here = [d for d in everyone if d.area_id == area.id]
            if not here:
                with_displays = sorted(
                    {a.name for d in everyone if d.area_id and (a := ar.async_get(self.hass).async_get_area(d.area_id))}
                )
                raise TargetError(
                    f"There's no Lena display in the {area.name}"
                    + (f"; there are in: {', '.join(with_displays)}" if with_displays else "")
                )
            return here
        if asking and any(d.id == asking for d in everyone):
            return [d for d in everyone if d.id == asking]
        if len(everyone) == 1:
            return everyone
        rooms = sorted(
            {a.name for d in everyone if d.area_id and (a := ar.async_get(self.hass).async_get_area(d.area_id))}
        )
        raise TargetError("Say which room" + (f": {', '.join(rooms)}" if rooms else ""))

    # ---- Commands ----------------------------------------------------------------------------

    @callback
    def send(self, devices: list[dr.BaseDeviceEntry], kind: str, data: dict[str, Any]) -> list[Command]:
        """Queues a command for each display, and returns them (to wait for with [collected])."""
        self._drop_old()
        sent = []
        for device in devices:
            self._seq += 1
            command = Command(self._seq, device.id, kind, data)
            self._queue.append(command)
            sent.append(command)
        return sent

    @callback
    def waits(self, command: Command) -> bool:
        """Whether its display still has to collect a command."""
        return command in self._queue and not command.collected.is_set()

    @callback
    def withdraw(self, command: Command) -> None:
        """Takes back a command its display hasn't collected, so it isn't done later."""
        if self.waits(command):
            self._queue.remove(command)

    @callback
    def note_said(self, device_id: str, text: str) -> None:
        """Remembers that she said [text] aloud on a display without being asked (brain.said_aloud)."""
        said = self.said.setdefault(device_id, [])
        said.append((dt_util.now(), text))
        del said[: -brain.SAID_KEPT]

    async def collected(self, command: Command, timeout: float) -> bool:
        """Waits until the display has collected [command]; False if it didn't within [timeout] seconds."""
        try:
            async with asyncio.timeout(timeout):
                await command.collected.wait()
            return True
        except TimeoutError:
            return False

    @callback
    def collect(self, device_id: str, after: int, boot: str | None) -> tuple[list[dict[str, Any]], int]:
        """The commands for a display since it last looked (all of this start's, if its numbers are
        from before a restart), and the number to send next time.
        """
        self._drop_old()
        if boot != self.boot:
            after = 0
        mine = [c for c in self._queue if c.device_id == device_id and c.seq > after]
        for command in mine:
            # What she says there is in her context from when the display takes it, not from when it was sent: one
            # that never got there wasn't said.
            if command.type == "announce" and command.data.get("message") and not command.collected.is_set():
                self.note_said(device_id, str(command.data["message"]))
            command.collected.set()
        return [c.as_dict() for c in mine], self._seq

    def _drop_old(self) -> None:
        """Forgets commands nobody collected in time: a call, something to show and an announcement to a wall display soon,
        the rest later.
        """

        def keep(command: Command) -> float:
            if command.type == "call":
                return CALL_SECONDS
            if command.type == "show":
                return SHOW_SECONDS
            reported = self.reported.get(command.device_id)
            on_a_wall = reported is not None and reported.wall
            return ANNOUNCE_SECONDS if command.type == "announce" and on_a_wall else KEEP_SECONDS

        now = time.time()
        self._queue = [c for c in self._queue if now - c.at <= keep(c)]

    # ---- What displays have ------------------------------------------------------------------

    @callback
    def report(
        self,
        device_id: str,
        countdowns: list[dict[str, Any]],
        volume: int | None,
        wake_word: str | None = None,
        phase: str | None = None,
        wall: bool = False,
        place: str | None = None,
        feeling: bool = False,
        tv: bool = False,
        used_ago: float | None = None,
    ) -> None:
        """A display's own list, volume, wake word and what it's doing, as it just reported them. A change
        in what it's doing goes to its Assist satellite at once (SIGNAL_PHASE), so a light can follow it.

        A [wall] display is expected again within OFFLINE_SECONDS; if it doesn't sync by then, its satellite
        is unavailable until it does. Phones sync only after an answer, so they're never marked.
        [used_ago]: seconds since someone used it, or None when nobody has since its app started.
        """
        before = self.reported.get(device_id)
        used = time.time() - used_ago if used_ago is not None else before.used if before else 0.0
        self.reported[device_id] = Reported(
            countdowns, volume, time.time(), wake_word, phase, place=place, wall=wall, feeling=feeling, tv=tv, used=used
        )
        if phase is not None and (before is None or before.phase != phase):
            async_dispatcher_send(self.hass, SIGNAL_PHASE, device_id, phase)
        if cancel := self._quiet_timers.pop(device_id, None):
            cancel()
        if wall:
            self._quiet_timers[device_id] = async_call_later(
                self.hass, OFFLINE_SECONDS, partial(self._went_quiet, device_id)
            )
        if device_id in self._offline:
            self._offline.discard(device_id)
            _LOGGER.info("The Lena display %s is syncing again", self._name(device_id))
            async_dispatcher_send(self.hass, SIGNAL_AVAILABLE, device_id)

    @callback
    def still_there(self, device_id: str) -> None:
        """A display was heard from some other way than by syncing (it's telling a story, stories.py): it's not gone
        quiet, and what it last reported still holds.
        """
        if (reported := self.reported.get(device_id)) is None or not reported.wall:
            return
        reported.seen = time.time()
        if cancel := self._quiet_timers.pop(device_id, None):
            cancel()
        self._quiet_timers[device_id] = async_call_later(
            self.hass, OFFLINE_SECONDS, partial(self._went_quiet, device_id)
        )

    @callback
    def _went_quiet(self, device_id: str, _now: datetime) -> None:
        """A wall display didn't sync for OFFLINE_SECONDS: its satellite is unavailable (logged once)."""
        self._quiet_timers.pop(device_id, None)
        self._offline.add(device_id)
        _LOGGER.info(
            "The Lena display %s stopped syncing (it's off, lost its connection or isn't showing Lena), so it "
            "can't take announcements until it's back",
            self._name(device_id),
        )
        async_dispatcher_send(self.hass, SIGNAL_AVAILABLE, device_id)

    @callback
    def available(self, device_id: str) -> bool:
        """Whether a display can take commands: False only for a wall display that stopped syncing."""
        return device_id not in self._offline

    @callback
    def reachable(self, device_id: str) -> bool:
        """Whether something set on a display now gets there: False for a wall display that's off or isn't showing her,
        and for one that hasn't been heard from since Home Assistant started, once it has had the time.
        """
        heard = device_id in self.reported or time.time() - self._started < OFFLINE_SECONDS
        return heard and self.available(device_id)

    @callback
    def shared(self, device_id: str | None) -> bool:
        """Whether a display hangs on a wall for the whole household, as its app says, rather than being
        someone's own phone.
        """
        return device_id is not None and self.reported.get(device_id, Reported()).wall

    @callback
    def with_them(self, device_id: str | None) -> str | None:
        """Where someone has this device with them, as its app last said: brain.WATCH on their wrist, brain.CAR for a
        phone answering their car, None for anything in a room.
        """
        reported = self.reported.get(device_id) if device_id else None
        if reported is None or (reported.place == brain.CAR and time.time() - reported.seen > CAR_SECONDS):
            return None
        return reported.place

    @callback
    def speaks_with_feeling(self, device_id: str) -> bool:
        """Whether a display said it speaks her answers with her voice with feeling."""
        return self.reported.get(device_id, Reported()).feeling

    def _name(self, device_id: str) -> str:
        """A display's name, for the log."""
        device = dr.async_get(self.hass).async_get(device_id)
        return (device.name_by_user or device.name or device_id) if device else device_id

    @callback
    def countdowns(self, devices: list[dr.BaseDeviceEntry]) -> list[dict[str, Any]]:
        """Every timer, alarm and reminder the displays have, soonest first, with the display's name."""
        out = []
        for device in devices:
            for item in self.reported.get(device.id, Reported()).countdowns:
                out.append({**item, "display": device.name_by_user or device.name})
        return sorted(out, key=lambda c: c.get("at") or 0)


@callback
def find_area(hass: HomeAssistant, room: str) -> ar.AreaEntry | None:
    """The area someone means by a room's name: exact, then ignoring case and "the", then an alias, then
    one whose name contains it ("kitchen" for "Kitchen & dining").
    """
    areas = ar.async_get(hass).async_list_areas()

    def plain(text: str) -> str:
        return re.sub(r"^the\s+", "", text.strip().lower())

    wanted = plain(room)
    for test in (
        lambda a: a.name == room,
        lambda a: plain(a.name) == wanted,
        lambda a: any(plain(alias) == wanted for alias in a.aliases),
        lambda a: wanted in plain(a.name),
    ):
        found = [a for a in areas if test(a)]
        if len(found) == 1:
            return found[0]
    return None


class LenaSyncView(HomeAssistantView):
    """POST /api/lena/display/sync {"id", "after", "boot", "countdowns": [...], "volume": 0-100, "wake_word",
    "phase", "photo", "place", "wall", "tv", "used", "feeling", "camera", "stories", "games",
    "calls", "screen", "figure", "had"}: a display reports what it has and what it's doing (the photo its slideshow shows, as its address on Home Assistant; "watch" or "car" when it's with someone
    rather than in a room; whether it's a TV, and how many seconds ago someone last used it, rooms.py; whether it speaks
    with feeling, whether it has a camera she may look through, showing.py, whether it can tell a story, stories.py,
    whether it shows games, games.py, whether it can have calls, calls.py, what it can show on its screen and has up now, opening.py, and whether her figure is
    switched on there, looks.py), and collects what it's been asked to do.
    "had" is what was set on the display itself before v2026.12.24's shared settings; the app sends it until it has got
    those (display_settings.adopt).
    Answers {"boot", "seq", "commands": [...], "quiet", "voices", "tone", "emergency", "call", "game", "settings"}:
    quiet is true while it's a bedroom at night, voices while it's a wall display that should say whose voice it hears
    (speaker.py), tone while it should say how it was said too (tone.py), emergency is what a wall display fills its
    screen with and says in one (emergency.py), else null, call is the one ringing on it (calls.py), else null, and game
    is the one being played on it (games.py), else null.
    settings are the home's for its displays (display_settings.for_display).
    With "only": "emergency" it reports nothing and collects nothing, and gets just those last two: a wall display
    asks so from a screen that can't do the rest now (a camera's picture, a conversation, what's ringing).
    """

    url = "/api/lena/display/sync"
    name = "api:lena:display:sync"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        """Reports and collects for one display."""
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
        display_id = str(body.get("id") or "")
        device = next((d for d in displays(hass, core.entry.entry_id) if display_id_of(d) == display_id), None)
        if device is None:
            return self.json_message("Not a registered display: register first", status_code=404)
        emergency = core.emergency.for_display(device.id) if body.get("wall") is True else None
        call = core.calls.for_display(device.id) if body.get("wall") is True else None
        if body.get("only") == "emergency":
            return self.json({"emergency": emergency, "call": call})
        countdowns = [
            {
                "kind": str(c.get("kind", "timer")).lower(),
                "label": str(c.get("label") or "")[:200],
                "at": int(c.get("at") or 0),
                "duration": int(c.get("duration") or 0),
                "ha_id": str(c.get("ha_id") or ""),
                "snoozed": c.get("snoozed") is True,
                "repeat": [
                    d for d in range(1, 8) if isinstance(c.get("repeat"), list) and d in c["repeat"]
                ],  # 1 for Monday
            }
            for c in (body.get("countdowns") or [])[:50]
            if isinstance(c, dict)
        ]
        volume = body.get("volume")
        wake = body.get("wake_word")
        phase = body.get("phase")
        core.hub.report(
            device.id,
            countdowns,
            int(volume) if isinstance(volume, (int, float)) else None,
            str(wake) if isinstance(wake, str) and wake else None,
            phase if phase in PHASES else None,
            body.get("wall") is True,
            place=place if (place := body.get("place")) in brain.PLACES else None,
            feeling=body.get("feeling") is True,
            tv=body.get("tv") is True,
            used_ago=max(0.0, float(used)) if isinstance(used := body.get("used"), (int, float)) else None,
        )
        core.reminders.report(device.id, countdowns)
        core.showing.report(device.id, body.get("camera"))
        core.stories.report(device.id, body.get("stories"))
        core.games.report(device.id, body.get("games"))
        core.calls.report(device.id, body.get("calls"))
        core.opening.report(device.id, body.get("screen"))
        core.looks.report(device.id, body.get("figure"))
        if isinstance(had := body.get("had"), dict):
            user = request.get(KEY_HASS_USER)
            display_settings.adopt(
                core, device, had, wall=body.get("wall") is True, admin=bool(user is not None and user.is_admin)
            )
        photo = body.get("photo")
        core.around.photo_shown(device.id, photo[:500] if isinstance(photo, str) and photo.startswith("/") else None)
        try:
            after = int(body.get("after") or 0)
        except TypeError, ValueError:
            after = 0
        commands, seq = core.hub.collect(device.id, after, body.get("boot"))
        return self.json(
            {
                "boot": core.hub.boot,
                "seq": seq,
                "commands": commands,
                "quiet": core.quiet(device.id),
                "voices": core.voices.listening and core.hub.shared(device.id),
                "tone": core.tone.listening and core.hub.shared(device.id),
                "screens": True,  # she looks after what's asked for the screen (opening.py), so the app needn't
                "emergency": emergency,
                "call": call,
                "game": core.games.for_display(device.id),
                "settings": display_settings.for_display(core, device),
            }
        )
