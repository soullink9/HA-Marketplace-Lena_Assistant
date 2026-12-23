"""Calls between rooms: "call the kitchen" opens a real two-way conversation between two displays, with video if they
want it, where announce only says something there.

Who may open whose microphone is the whole point, so it's decided here and not in the apps:

- Only someone at a display or phone can start a call there: by asking her on it (call_room, llm_api.py) or in its menu
  (LenaCallView). There's no action for automations, because a call opens the microphone of whoever starts it.
- Nothing opens in the other room until someone there answers. It rings, says who it is, and gives up by itself. There's
  no setting to skip that: a display that answers by itself is a listening device.
- Only wall displays can be called. A phone isn't in a room, and only hears from Home Assistant when its app is used.
- A room that should be quiet (a bedroom at night, a bedtime story, Do not disturb) rings only once whoever is calling
  has said that it should, and softly.
- Each side switches its own camera on and off, and a picture is only passed on from a side that says its camera is on.
- Only two sides, and the same ones for the whole call: whoever answered first has it, and coming back after a lost
  connection takes the key that side was given (LenaCallSoundView).

The sound and pictures go through Home Assistant (one WebSocket for each side), since its address is the only one every
display is sure to reach: no other ports, no servers outside the house. They're passed on as they come and kept nowhere.
When a display can't keep up, pictures are left out first and the sound never waits for them.
"""

import asyncio
from collections import deque
from dataclasses import dataclass, field
import json
import logging
import secrets
import time
from typing import TYPE_CHECKING, Any
import uuid

from aiohttp import WSMsgType, web
from homeassistant.components.http import KEY_HASS_USER
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.http import KEY_HASS, HomeAssistantView

from . import access
from .displays import display_id_of, displays
from .hub import CALL_SECONDS
from .runtime import loaded_core

if TYPE_CHECKING:
    from .core import LenaCore  # core.py loads this module

_LOGGER = logging.getLogger(__name__)

RING_SECONDS = 45
# How long a side that lost its connection has to come back before the call is over.
BACK_SECONDS = 15
# A call someone forgot about ends by itself. (The app ends one earlier, when nobody has said anything for a while.)
LONGEST_SECONDS = 2 * 60 * 60
# A display asks every 3 seconds (hub.py) while one of Lena's screens is on. Not heard from for this long, it wouldn't ring.
REACH_SECONDS = 20
# How long "yes, ring anyway" counts after she said that it should be quiet there.
ANYWAY_SECONDS = 5 * 60
# A side is asked for a whole picture at most this often: they're large, so more of them would only slow it down more.
WHOLE_SECONDS = 1
# How often a side's app is asked whether it's still there, so a dead connection is noticed.
HEARTBEAT_SECONDS = 10

# What a message with sound or a picture begins with. A whole picture can be shown by itself; a change needs all since.
SOUND = 1
WHOLE = 2
CHANGE = 3
# The largest message taken: a whole picture is some tens of kilobytes.
MOST_BYTES = 1024 * 1024
# Sound waiting for a display that can't keep up (32 ms each): older sound is dropped, so nobody hears the past.
MOST_SOUND = 16
MOST_PICTURES = 15
# Bytes of pictures on their way that the display hasn't said it got yet. Whatever's between here and there (a proxy,
# weak Wi-Fi) would otherwise hold seconds of them, and the sound would have to wait behind.
MOST_FLYING = 96 * 1024

# Why a room can't be called right now, or only after asking.
AWAY = "away"
BUSY = "busy"
QUIET = "quiet"

# Why a call ended, as the apps are told.
HUNG_UP = "hung_up"
DECLINED = "declined"
NO_ANSWER = "no_answer"
LOST = "lost"
EMERGENCY = "emergency"
TOO_LONG = "too_long"


class CallError(ValueError):
    """A call that can't be made, in words she can pass on. [quiet]: it can be, once they say it should ring anyway."""

    def __init__(self, message: str, quiet: bool = False) -> None:
        """Says why."""
        super().__init__(message)
        self.quiet = quiet


class Outbox:
    """What's on its way to one side of a call: what it's told, then sound, then pictures. A display that's too slow
    for it all gets less of it, never all of it later.
    """

    def __init__(self) -> None:
        """Nothing on its way."""
        self._told: deque[dict[str, Any]] = deque()
        self._sound: deque[bytes] = deque(maxlen=MOST_SOUND)
        self._pictures: deque[bytes] = deque()
        self._more = asyncio.Event()
        self._last = False
        self._sent = 0  # bytes of pictures
        self._got = 0
        self.wants_whole = True  # a change is no use before a whole picture has come

    @callback
    def tell(self, **message: Any) -> None:
        """Something for the app itself."""
        self._told.append(message)
        self._more.set()

    @callback
    def close(self) -> None:
        """Nothing comes after what's already told."""
        self._last = True
        self._sound.clear()
        self._pictures.clear()
        self._more.set()

    @callback
    def pass_on(self, message: bytes) -> bool:
        """Sound or a picture from the other side. False when a whole picture is needed to go on from."""
        if message[0] == SOUND:
            self._sound.append(message)
        else:
            if len(self._pictures) >= MOST_PICTURES:
                self._pictures.clear()
                self.wants_whole = True
            if self.wants_whole and message[0] != WHOLE:
                return False
            self.wants_whole = False
            self._pictures.append(message)
        self._more.set()
        return True

    @callback
    def got(self, count: int) -> None:
        """The display says how many bytes of pictures it has got so far."""
        self._got = min(max(self._got, count), self._sent)
        self._more.set()

    async def send(self, socket: web.WebSocketResponse) -> None:
        """Sends what comes, until [close]."""
        while True:
            if self._told:
                await socket.send_str(json.dumps(self._told.popleft()))
            elif self._last:
                return
            elif self._sound:
                await socket.send_bytes(self._sound.popleft())
            elif self._pictures and self._sent - self._got < MOST_FLYING:
                picture = self._pictures.popleft()
                self._sent += len(picture)
                await socket.send_bytes(picture)
            else:
                self._more.clear()
                await self._more.wait()


@dataclass
class Side:
    """One of the two displays in a call."""

    device_id: str
    name: str  # what the other side sees: the room, or the phone's name
    key: str = field(default_factory=lambda: secrets.token_urlsafe(16))  # what it comes back with
    outbox: Outbox | None = None  # None while it has no connection
    microphone: bool = True
    camera: dict[str, Any] | None = None  # its picture's size and which way up, while its camera is on
    asked_whole: float = 0.0  # when it was last asked for a whole picture (WHOLE_SECONDS)

    @callback
    def tell(self, **message: Any) -> None:
        """Tells its app something, if it's connected."""
        if self.outbox is not None:
            self.outbox.tell(**message)


@dataclass
class Call:
    """One call, from being asked for until it's over."""

    caller: Side
    place: str  # the room that's called
    ringing: set[str]  # the devices there that ring, until one answers
    video: bool  # whether whoever is calling would like to see them
    softly: bool  # it's quiet there, and they said to ring anyway
    who: str | None
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    rings: bool = False  # their screen is up, so it may ring
    answered: Side | None = None
    timer: CALLBACK_TYPE | None = None
    seen: float = 0.0  # when both displays were last counted as there

    def side(self, device_id: str) -> Side | None:
        """This device's side of it."""
        return next((s for s in (self.caller, self.answered) if s is not None and s.device_id == device_id), None)

    def other(self, side: Side) -> Side | None:
        """Whoever [side] is talking with."""
        return self.answered if side is self.caller else self.caller


def with_the(room: str) -> str:
    """ "the Kitchen", but "Mia's room"."""
    named = room.lower().startswith(("the ", "my ", "our ")) or "'s " in room or "’s " in room
    return room if named else f"the {room}"


class Calls:
    """The calls going on, and which displays can have one. Nothing is kept over a restart of Home Assistant."""

    def __init__(self, hass: HomeAssistant, core: LenaCore) -> None:
        """No calls."""
        self.hass = hass
        self.core = core
        self.calls: dict[str, Call] = {}
        self.can: set[str] = set()  # the devices whose app says it can have calls
        self._heard: dict[str, float] = {}  # when each wall display last asked for anything
        self._told_quiet: dict[tuple[str | None, str], float] = {}  # who she told that it's quiet in which room
        self._stopping: CALLBACK_TYPE | None = None

    @callback
    def async_start(self) -> None:
        """Ends the calls when Home Assistant stops, which would otherwise wait for their connections to close."""

        @callback
        def stopping(_event: Event) -> None:
            self._stopping = None
            self.end_all(LOST)

        self._stopping = self.hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, stopping)

    @callback
    def async_stop(self) -> None:
        """Ends every call (Lena is unloading)."""
        if self._stopping is not None:
            self._stopping()
        self.end_all(LOST)

    # ---- What displays say -----------------------------------------------------------------------

    @callback
    def report(self, device_id: str, can: object) -> None:
        """Whether a device can have calls: it has a microphone, and they aren't switched off in its settings."""
        if can is True:
            self.can.add(device_id)
        else:
            self.can.discard(device_id)

    @callback
    def for_display(self, device_id: str) -> dict[str, Any] | None:
        """The call ringing on a wall display, or None. It asks with every sync, from any of Lena's screens, so a call
        that's over stops ringing by itself.
        """
        self._heard[device_id] = time.time()
        call = next((c for c in self.calls.values() if c.rings and device_id in c.ringing), None)
        if call is None:
            return None
        where = self.core.area_of(call.caller.device_id)[1]
        if call.who:
            title = f"{call.who} is calling" + (f" from {with_the(where)}" if where else "")
        else:
            name = with_the(where) if where else call.caller.name
            title = f"{name[:1].upper()}{name[1:]} is calling"
        return {"id": call.id, "title": title, "video": call.video, "softly": call.softly}

    # ---- Who can be called -------------------------------------------------------------------------

    @callback
    def places(self, device_id: str) -> dict[str, list[dr.BaseDeviceEntry]]:
        """The rooms that can be called from a device, with their displays: every wall display that can have calls and
        isn't in the same room, where the two would only hear each other howl. One in no room goes by its own name.
        """
        found: dict[str, list[dr.BaseDeviceEntry]] = {}
        here = self.core.area_of(device_id)[0]
        for device in displays(self.hass, self.core.entry.entry_id):
            if device.id == device_id or device.id not in self.can or not self.core.hub.shared(device.id):
                continue
            area_id, area = self.core.area_of(device.id)
            if area_id is not None and area_id == here:
                continue
            found.setdefault(area or device.name_by_user or device.name or "a display", []).append(device)
        return dict(sorted(found.items()))

    @callback
    def rooms(self, device_id: str | None) -> list[str]:
        """The rooms her call_room tool can call from this device: none when it can't have calls itself."""
        return list(self.places(device_id)) if device_id is not None and device_id in self.can else []

    @callback
    def state(self, devices: list[dr.BaseDeviceEntry]) -> str:
        """Why a room can't be called now (AWAY, BUSY), or only after asking (QUIET); "" when it can."""
        there = self._there(devices)
        if not there:
            return AWAY
        if all(self.busy(d.id) for d in there):
            return BUSY
        if self.core.presence.get("do_not_disturb") or any(self.core.quiet(d.id) for d in there):
            return QUIET
        return ""

    @callback
    def _there(self, devices: list[dr.BaseDeviceEntry]) -> list[dr.BaseDeviceEntry]:
        """The displays that would ring: showing one of Lena's screens just now, or in a call."""
        lately = time.time() - REACH_SECONDS
        return [d for d in devices if self._heard.get(d.id, 0.0) >= lately or self.busy(d.id)]

    @callback
    def busy(self, device_id: str) -> bool:
        """Whether a device is in a call, or making one."""
        return any(c.side(device_id) is not None for c in self.calls.values())

    @callback
    def talking_in(self, area_id: str | None) -> bool:
        """Whether someone's in this room for a call: there, even when nothing sees them move."""
        return area_id is not None and any(
            self.core.area_of(side.device_id)[0] == area_id
            for call in self.calls.values()
            for side in (call.caller, call.answered)
            if side is not None
        )

    # ---- Calling ---------------------------------------------------------------------------------

    @callback
    def start(self, device_id: str | None, place: str, video: bool, anyway: bool, who: str | None) -> Call:
        """A call from a device to a room (one of [places]). It rings there once the caller's call screen is up ([join]).
        Raises CallError when it can't.
        """
        if device_id is None or device_id not in self.can:
            raise CallError("They can't make a call from the device they're talking through")
        incident = self.core.emergency.incident
        if incident is not None and incident.calling:
            raise CallError("Not during an emergency")
        if self.busy(device_id):
            raise CallError("This display is already in a call")
        places = self.places(device_id)
        if place not in places:
            raise CallError(
                f"There's no display to call in {with_the(place)}. You can call: {', '.join(places) or 'none yet'}"
            )
        devices = places[place]
        match self.state(devices):
            case "away":
                raise CallError(f"The display in {with_the(place)} is off, or isn't showing Lena, so it wouldn't ring")
            case "busy":
                raise CallError(f"They're in another call in {with_the(place)}")
            case "quiet" if not anyway:
                raise CallError(
                    f"It should be quiet in {with_the(place)} now (someone may be asleep, or Do not disturb is on), so "
                    "it hasn't rung. Ask whether to ring softly anyway",
                    quiet=True,
                )
            case state:
                softly = state == QUIET
        device = dr.async_get(self.hass).async_get(device_id)
        name = self.core.area_of(device_id)[1] or (device and (device.name_by_user or device.name)) or "A display"
        call = Call(
            Side(device_id, name),
            place,
            {d.id for d in self._there(devices) if not self.busy(d.id)},
            video,
            softly,
            who,
        )
        self.calls[call.id] = call
        self._after(call, CALL_SECONDS, LOST)
        return call

    @callback
    def ask(self, device_id: str | None, place: str, video: bool, anyway: bool, who: str | None) -> None:
        """A call someone asked her for ([start]): their display opens its call screen once she's done speaking.
        [anyway] only counts after she's told them here that it should be quiet there: her model may not decide that.
        """
        told = time.time() - self._told_quiet.pop((device_id, place), 0.0) <= ANYWAY_SECONDS
        try:
            call = self.start(device_id, place, video, anyway and told, who)
        except CallError as error:
            if error.quiet:
                self._told_quiet[(device_id, place)] = time.time()
            raise
        caller = [d for d in displays(self.hass, self.core.entry.entry_id) if d.id == device_id]
        self.core.hub.send(caller, "call", {"call": call.id, "place": place, "video": video})

    @callback
    def decline(self, device_id: str, call_id: str) -> None:
        """Someone doesn't want to answer on this display. The room's other displays stop too: they're there."""
        call = self.calls.get(call_id)
        if call is not None and call.answered is None and device_id in call.ringing:
            self.end(call, DECLINED)

    @callback
    def end(self, call: Call, why: str) -> None:
        """The call is over: both apps are told why, and their connections closed."""
        if self.calls.pop(call.id, None) is None:
            return
        self._cancel(call)
        for side in (call.caller, call.answered):
            if side is not None and side.outbox is not None:
                side.outbox.tell(type="over", why=why)
                side.outbox.close()
        _LOGGER.debug("The call to %s is over: %s", call.place, why)

    @callback
    def end_all(self, why: str) -> None:
        """Every call is over: an emergency needs the displays, or Lena is unloading."""
        for call in list(self.calls.values()):
            self.end(call, why)

    @callback
    def _after(self, call: Call, seconds: float, why: str) -> None:
        """Ends the call in [seconds], unless something else comes first."""
        self._cancel(call)

        @callback
        def over(_now: Any) -> None:
            call.timer = None
            self.end(call, why)

        call.timer = async_call_later(self.hass, seconds, over)

    @callback
    def _cancel(self, call: Call) -> None:
        if call.timer is not None:
            call.timer()
            call.timer = None

    # ---- The two sides ----------------------------------------------------------------------------

    @callback
    def may_join(self, call_id: str, device_id: str, key: str | None) -> Call | None:
        """The call, when this device may connect to it now: to start it, to answer it, or to come back with the key it
        was given. None otherwise.
        """
        call = self.calls.get(call_id)
        if call is None:
            return None
        side = call.side(device_id)
        if side is None:
            return call if call.rings and call.answered is None and device_id in call.ringing else None
        first = side is call.caller and not call.rings
        return call if first or (key is not None and secrets.compare_digest(key.encode(), side.key.encode())) else None

    @callback
    def join(self, call: Call, device_id: str) -> tuple[Side, Outbox]:
        """This device's side is connected: whoever is calling, so it starts to ring; whoever answers, so they're
        talking; or one of them again after losing the connection. (may_join comes right before.)
        """
        side = call.side(device_id)
        if side is None:
            side = call.answered = Side(device_id, call.place)
        elif side.outbox is not None:
            side.outbox.close()  # its old connection, which only looked alive
        outbox = side.outbox = Outbox()
        if call.answered is None:
            if not call.rings:
                call.rings = True
                self._after(call, RING_SECONDS, NO_ANSWER)
            side.tell(type="ringing", place=call.place, key=side.key, video=call.video)
            return side, outbox
        call.ringing.clear()
        both = [call.caller, call.answered]
        if all(s.outbox is not None for s in both):
            self._after(call, LONGEST_SECONDS, TOO_LONG)
            for one, other in (both, both[::-1]):
                one.tell(
                    type="talking",
                    place=other.name,
                    key=one.key,
                    video=call.video,
                    camera=other.camera,
                    microphone=other.microphone,
                )
        return side, outbox

    @callback
    def left(self, call: Call, side: Side, outbox: Outbox) -> None:
        """A connection ended. In the middle of a call that side can come back; before it was answered, whoever was
        calling has gone.
        """
        if side.outbox is not outbox or call.id not in self.calls:
            return  # it's back already, or it's over
        side.outbox = None
        side.camera = None
        if call.answered is None:
            self.end(call, HUNG_UP)
            return
        self._after(call, BACK_SECONDS, LOST)
        if (other := call.other(side)) is not None:
            other.tell(type="waiting")

    @callback
    def media(self, call: Call, side: Side, message: bytes) -> None:
        """Sound or a picture from one side, for the other: only while they're both there, only with that side's
        microphone or camera on, whatever its app sends.
        """
        other = call.other(side)
        if not message or other is None or other.outbox is None or call.id not in self.calls:
            return
        allowed = side.microphone if message[0] == SOUND else message[0] in (WHOLE, CHANGE) and side.camera is not None
        if not allowed:
            return
        now = time.time()
        if not other.outbox.pass_on(message) and now - side.asked_whole > WHOLE_SECONDS:  # not for each one left out
            side.asked_whole = now
            side.tell(type="whole_picture")
        if now - call.seen > REACH_SECONDS / 2:  # neither syncs from the call screen, and both are there
            call.seen = now
            for one in (side, other):
                self.core.hub.still_there(one.device_id)

    @callback
    def told(self, call: Call, side: Side, message: dict[str, Any]) -> None:
        """What a side's app says: that its microphone or camera goes on or off, that it needs a whole picture, or that
        someone hung up. Only what's known is passed on.
        """
        other = call.other(side)
        match message.get("type"):
            case "hang_up":
                self.end(call, HUNG_UP)
            case "microphone":
                side.microphone = message.get("on") is True
                if other is not None:
                    other.tell(type="microphone", on=side.microphone)
            case "camera":
                sizes = {
                    k: v for k in ("width", "height", "turn") if type(v := message.get(k)) is int and 0 <= v < 8192
                }
                side.camera = sizes if message.get("on") is True and len(sizes) == 3 else None
                if other is not None:
                    if other.outbox is not None:
                        other.outbox.wants_whole = True
                    other.tell(type="camera", camera=side.camera)
            case "got":
                if side.outbox is not None and type(count := message.get("bytes")) is int:
                    side.outbox.got(count)
            case "whole_picture":
                if other is not None:
                    other.tell(type="whole_picture")


class LenaCallView(HomeAssistantView):
    """POST /api/lena/call {"id": "<the app's own id>"}: the rooms that can be called from this display, as {"places":
    [{"name", "state"}]}; the state says why one can't be now (Calls.state).
    With "to": "<a room>" (and "video", "anyway") it calls that room: {"call": "<id>"}, or 409 with why not, and
    "quiet": true when they may ring it anyway. With "decline": "<id>" it declines the one that's ringing here.
    """

    url = "/api/lena/call"
    name = "api:lena:call"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        """Lists, calls or declines for one display."""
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
        device = _display(hass, core, body.get("id") if isinstance(body, dict) else None)
        if device is None:
            return self.json_message("Not a registered display: register first", status_code=404)
        calls = core.calls
        if decline := body.get("decline"):
            calls.decline(device.id, str(decline))
            return self.json({})
        if to := body.get("to"):
            # A wall display is the household's, whoever its app is signed in as (core.asker).
            user = request.get(KEY_HASS_USER)
            who = None if core.hub.shared(device.id) or user is None else core.person_for(user_id=user.id)
            try:
                call = calls.start(device.id, str(to), body.get("video") is True, body.get("anyway") is True, who)
            except CallError as error:
                return self.json({"message": str(error), "quiet": error.quiet}, status_code=409)
            return self.json({"call": call.id})
        places = [{"name": name, "state": calls.state(there)} for name, there in calls.places(device.id).items()]
        return self.json({"places": places})


class LenaCallSoundView(HomeAssistantView):
    """GET /api/lena/call/<id>, a WebSocket: one side of a call, with the app's own id in the X-Lena-Display header and,
    when it comes back after losing its connection, the key it was given in X-Lena-Key.

    Binary messages are sound and pictures, each beginning with what it is (SOUND, WHOLE, CHANGE), and go to the other
    side as they are. Sound is 16 kHz, 16-bit, mono, little-endian; pictures are H.264. The rest is JSON with a "type":
    from here ringing, talking, waiting (the other side lost its connection), microphone, camera, whole_picture and over
    (with "why"); from the app microphone, camera, whole_picture, hang_up and got (with "bytes", of all pictures so far on this
    connection).
    """

    url = "/api/lena/call/{call_id}"
    name = "api:lena:call:sound"
    requires_auth = True

    async def get(self, request: web.Request, call_id: str) -> web.StreamResponse:
        """One side, for as long as it's connected."""
        hass = request.app[KEY_HASS]
        if denied := access.refused(self, request):  # admins and the users chosen in her options
            return denied
        core = loaded_core(hass)
        if core is None:
            return self.json_message("Lena isn't set up", status_code=404)
        device = _display(hass, core, request.headers.get("X-Lena-Display"))
        key = request.headers.get("X-Lena-Key")
        call = core.calls.may_join(call_id, device.id, key) if device is not None else None
        if device is None or call is None:  # it's over, someone answered it on another display, or it was never theirs
            return self.json_message("There's no such call for this display", status_code=404)
        side, outbox = core.calls.join(call, device.id)  # at once, so only one display in the room answers
        socket = web.WebSocketResponse(heartbeat=HEARTBEAT_SECONDS, max_msg_size=MOST_BYTES, compress=False)
        sending: asyncio.Task[None] | None = None
        try:
            await socket.prepare(request)
            sending = hass.async_create_background_task(_send(outbox, socket), f"lena call {call.place}")
            async for message in socket:
                if message.type is WSMsgType.BINARY:
                    core.calls.media(call, side, message.data)
                elif message.type is WSMsgType.TEXT and (said := _json(message.data)) is not None:
                    core.calls.told(call, side, said)
        finally:
            if sending is not None:
                sending.cancel()
            core.calls.left(call, side, outbox)
        return socket


async def _send(outbox: Outbox, socket: web.WebSocketResponse) -> None:
    """Sends one side what's for it, then closes its connection. When that's gone, the reading notices."""
    try:
        await outbox.send(socket)
        await socket.close()
    except ConnectionError as error:
        _LOGGER.debug("A display in a call can't be reached any more: %s", error)


def _json(text: str) -> dict[str, Any] | None:
    """An app's message, or None when it isn't one."""
    try:
        said = json.loads(text)
    except ValueError:
        return None
    return said if isinstance(said, dict) else None


def _display(hass: HomeAssistant, core: LenaCore, display_id: object) -> dr.BaseDeviceEntry | None:
    """The registered display with this id of the app's own."""
    return next((d for d in displays(hass, core.entry.entry_id) if display_id_of(d) == display_id), None)
