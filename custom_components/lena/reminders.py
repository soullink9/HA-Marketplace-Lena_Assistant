"""Reminders that find whoever they're for.

A reminder rings on the display it was set on (abilities.set_reminder), which keeps a copy, so it comes on time without a
connection too. By then they may be in another room, or out, and she doesn't talk to empty rooms. So when it's time, a wall
display asks where to say it (POST /api/lena/display/reminder), and looks after it itself when nobody answers:

- Someone's in its room, or was or talked to her there within the last RECENT_MINUTES (whoever sits still goes unnoticed by a motion sensor), or
  nothing can tell, or it's a bedroom at night: it's said there.
- Else she says it on a display in a room where someone is right now, and else it goes to a phone: the one of whoever
  asked, when she knows who that was, else the phones for alerts. When they're out it goes straight to the phone.
- With no phone either, she keeps it for whoever comes in next (briefing.py) or talks to her. Only where she doesn't
  speak first, so nobody's told when they come in, it's said where it was set after all.

A display that's off, or wasn't there when it was set, can't ask: GRACE_SECONDS after its time she sees to it herself. A
phone keeps its own reminders, since it's with someone.

They're kept with who she's talked to (core.presence), so they survive a restart.
"""

from datetime import datetime, timedelta
from functools import partial
from typing import TYPE_CHECKING, Any

from aiohttp import web
from homeassistant.const import STATE_HOME
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.event import async_track_point_in_time
from homeassistant.helpers.http import KEY_HASS, HomeAssistantView
from homeassistant.util import dt as dt_util

from . import access, brain, rooms
from .displays import display_id_of, displays
from .promises import COLLECT_SECONDS
from .runtime import loaded_core

if TYPE_CHECKING:
    from .core import LenaCore  # core.py loads this module

RECENT_MINUTES = 10  # someone noticed in the room this lately may well be sitting there still
GRACE_SECONDS = 20  # how long after its time a display has to ask, before she sees to it without it
LATE_MINUTES = 6  # a display that was off brings up what it missed for this long, at the time it's back
MISSED_HOURS = 12  # how long one that nobody was there for waits for the next one to come in

Reminder = dict[str, Any]  # "at" (milliseconds), "message", "person", "device", "wall", "had", "missed"


class Reminders:
    """The reminders still to come on her wall displays, and the ones nobody has heard."""

    def __init__(self, hass: HomeAssistant, core: LenaCore) -> None:
        """Nothing runs until async_start."""
        self.hass = hass
        self.core = core
        self._timers: dict[int, CALLBACK_TYPE] = {}  # by when they're due
        self._seen_to: list[Reminder] = []  # the last few that were due, and no display asked about

    @property
    def items(self) -> list[Reminder]:
        """All of them, as they're saved."""
        reminders: list[Reminder] = self.core.presence["reminders"]
        return reminders

    @callback
    def async_start(self) -> None:
        """Looks after the ones from before a restart, too."""
        for item in self.items:
            self._watch(item)

    @callback
    def async_stop(self) -> None:
        """Stops waiting for them (Lena is unloading)."""
        for cancel in self._timers.values():
            cancel()
        self._timers.clear()

    # ---- Keeping them ----------------------------------------------------------------------------

    @callback
    def set(self, devices: list[dr.BaseDeviceEntry], at: int, message: str, person: str | None) -> None:
        """Notes a reminder that's just been set for [devices], at [at] in milliseconds, and who asked for it."""
        now = dt_util.utcnow().timestamp() * 1000
        too_old = now - MISSED_HOURS * 3_600_000
        self._keep([r for r in self.items if r.get("at", 0) >= (too_old if r.get("device") else now)])
        for device in devices:
            reported = self.core.hub.reported.get(device.id)
            item: Reminder = {"at": at, "message": message, "person": person, "device": device.id}
            item["wall"] = reported is None or reported.wall
            self._keep([*self.items, item])
            self._watch(item)

    @callback
    def report(self, device_id: str, countdowns: list[dict[str, Any]]) -> None:
        """What a display says it has. One that it had, and hasn't any more before its time, was cancelled there. Another
        display of its room may have got it instead (rooms.py).
        """
        there = {(c["at"], c["label"]) for c in countdowns if c["kind"] == "reminder"}
        now = dt_util.utcnow().timestamp() * 1000
        changed = False
        for at, message in there:
            same = [r for r in self.items if r["at"] == at and r["message"] == message and not r.get("missed")]
            item = next((r for r in same if r.get("device") == device_id), None) or next(
                (r for r in same if not r.get("had")), None
            )
            if item is not None and not (item.get("had") and item.get("device") == device_id):
                item.update(device=device_id, had=True)
                changed = True
        for item in list(self.items):
            gone = item.get("device") == device_id and (item["at"], item["message"]) not in there
            if gone and item.get("had") and now < item["at"]:
                self._take(item)
        if changed:
            self.core.presence_changed()

    def whose(self, at: int, message: str) -> str | None:
        """Who asked for a reminder a display has, when she knows."""
        return next((r.get("person") for r in self.items if r.get("at") == at and r.get("message") == message), None)

    def without_display(self, devices: list[dr.BaseDeviceEntry]) -> list[dict[str, Any]]:
        """The ones for [devices] that those don't have, as they'd report them (hub.Hub.countdowns): the display was off."""
        names = {d.id: d.name_by_user or d.name for d in devices}
        now = dt_util.utcnow().timestamp() * 1000
        return [
            {"kind": "reminder", "label": r["message"], "at": r["at"], "display": names[r["device"]]}
            for r in self.items
            if r.get("device") in names and r.get("wall") and not r.get("had") and r["at"] > now
        ]

    @callback
    def cancel(self, cancelled: list[dict[str, Any]]) -> None:
        """Forgets the ones that were just cancelled."""
        gone = {(c.get("at"), c.get("label")) for c in cancelled if c["kind"] == "reminder"}
        for item in [r for r in self.items if (r["at"], r["message"]) in gone]:
            self._take(item)

    @callback
    def _keep(self, items: list[Reminder]) -> None:
        self.core.presence["reminders"] = items
        self.core.presence_changed()

    @callback
    def _take(self, item: Reminder) -> None:
        """Takes one off the list, so it's only seen to once."""
        self._keep([r for r in self.items if r is not item])

    # ---- When it's time --------------------------------------------------------------------------

    @callback
    def _watch(self, item: Reminder) -> None:
        """Looks after one a little after its time. One that was due while Home Assistant was off, too: by then the
        displays have had a moment to say what they have.
        """
        if not item.get("device") or item.get("missed") or item["at"] in self._timers:
            return
        due = dt_util.utc_from_timestamp(item["at"] / 1000 + GRACE_SECONDS)
        soonest = dt_util.utcnow() + timedelta(seconds=GRACE_SECONDS)
        self._timers[item["at"]] = async_track_point_in_time(
            self.hass, partial(self._on_time, item["at"]), max(due, soonest)
        )

    @callback
    def _on_time(self, at: int, now: datetime) -> None:
        """Whatever was due [at] that no display has asked about."""
        self._timers.pop(at, None)
        for item in [r for r in self.items if r["at"] == at and r.get("device") and not r.get("missed")]:
            self._take(item)
            device = dr.async_get(self.hass).async_get(item["device"])
            reported = self.core.hub.reported.get(item["device"])
            if not item.get("wall") or (reported is not None and not reported.wall):
                continue  # a phone's own
            self._seen_to = [*self._seen_to[-9:], item]
            late = now - dt_util.utc_from_timestamp(at / 1000)
            if item.get("had") and (
                late > timedelta(minutes=1) or (device is not None and rooms.is_on(self.core, device))
            ):
                continue  # it said it itself: its app is from before it could ask, or couldn't reach Home Assistant
            if late < timedelta(hours=MISSED_HOURS):
                self._send(item, device)

    @callback
    def is_here(self, device: dr.BaseDeviceEntry, at: int, message: str) -> bool:
        """A display's reminder is due: whether to say it there. When not, she's looking for them, or has seen to it
        already: one that came due while the display was off is only a few minutes late there (Timers.rearm in the app).
        """

        def this(r: Reminder) -> bool:
            return bool(r["message"] == message and 0 <= at - r["at"] <= LATE_MINUTES * 60_000)

        if any(this(r) for r in self._seen_to):
            return False
        item = next(
            (
                r
                for r in sorted(self.items, key=lambda r: r.get("device") != device.id)
                if this(r) and not r.get("missed")
            ),
            {"at": at, "message": message, "person": None, "device": device.id, "wall": True},
        )
        self._take(item)
        if not self._out(item) and self._may_be_there(device):
            return True
        self._send(item, device)
        return False

    def _out(self, item: Reminder) -> bool:
        """Whether whoever asked is out, or everyone is when she doesn't know who that was."""
        if (who := self.core.person_entity(item.get("person"))) is not None:
            return who.state != STATE_HOME
        people = [s for p in self.core.people if (s := self.hass.states.get(p)) is not None]
        return bool(people) and all(s.state != STATE_HOME for s in people)

    def _may_be_there(self, device: dr.BaseDeviceEntry) -> bool:
        """Whether someone's in a display's room, or was lately, or may be asleep there. When nothing can tell, too."""
        talking = self.core.talking_on
        if talking and talking[0] == device.id and dt_util.utcnow() - talking[1] < timedelta(minutes=RECENT_MINUTES):
            return True
        seeing, sensor = self.core.seeing, self.core.briefings.sensor_of(device.id)
        return (
            self.core.quiet(device.id)
            or seeing.here_now(device.area_id, sensor) is not False
            or seeing.noticed_within(timedelta(minutes=RECENT_MINUTES), device.area_id, sensor)
        )

    @callback
    def _send(self, item: Reminder, device: dr.BaseDeviceEntry | None) -> None:
        """Finds whoever it's for, while the display that asked gets its answer."""
        self.core.entry.async_create_background_task(self.hass, self._find(item, device), "Lena reminder")

    async def _find(self, item: Reminder, device: dr.BaseDeviceEntry | None) -> None:
        """Says it where someone is, else on a phone, else where it was set (see the top of this file)."""
        core = self.core
        on = device is not None and rooms.is_on(core, device)
        out = self._out(item)
        if not out:
            if device is not None and on and self._may_be_there(device) and await self._say(device, item["message"]):
                return
            whose = f"for {item['person']}: " if item.get("person") else ""
            for there in core.promises.rooms_with_someone(item.get("device")):
                if await self._say(there, item["message"], whose):
                    return
        who = core.person_entity(item.get("person"))
        phones = (core.around.phones_of(who.entity_id) if who else []) or core.alert_phones()
        if await core.notify_phones(phones, f"Reminder: {item['message']}", f"lena-reminder-{item['at']}"):
            return
        speaks_first = device is not None and core.briefings.sensor_of(device.id) is not None
        if not out and on and device is not None and not speaks_first and await self._say(device, item["message"]):
            return
        self._keep([*self.items, {**item, "missed": True}])

    async def _say(self, device: dr.BaseDeviceEntry, message: str, whose: str = "") -> bool:
        """Has a display say it. False when it didn't take it within a few seconds."""
        said = f"Reminder {whose}{message}" if whose else f"Reminder: {message}"
        (command,) = self.core.hub.send([device], "announce", {"message": said, "chime": True})
        if await self.core.hub.collected(command, COLLECT_SECONDS):
            return True
        self.core.hub.withdraw(command)
        return False

    # ---- The ones nobody heard -------------------------------------------------------------------

    def to_tell(self) -> Reminder | None:
        """One that nobody was there for, for the next time someone comes in: when whoever asked is home."""
        oldest = (dt_util.utcnow() - timedelta(hours=MISSED_HOURS)).timestamp() * 1000
        return next((r for r in self.items if r.get("missed") and r["at"] > oldest and not self._out(r)), None)

    def context(self, talking: bool) -> str:
        """Her part of the prompt when someone's [talking] to her: one that nobody heard yet, to tell them now."""
        if not talking or (item := self.to_tell()) is None:
            return ""
        self.told(item)
        return f"## A reminder nobody heard\nTell them now, in a few words: {brain.outside(self.late_words(item))}"

    @staticmethod
    def late_words(item: Reminder) -> str:
        """Telling them after its time, with when that was."""
        at = dt_util.as_local(dt_util.utc_from_timestamp(item["at"] / 1000))
        return (
            f"There was a reminder at {brain.clock_words(at.hour * 60 + at.minute)}, "
            f"when I didn't see anybody: {item['message']}"
        )

    @callback
    def told(self, item: Reminder) -> None:
        """She's told someone."""
        self._take(item)


class LenaReminderView(HomeAssistantView):
    """POST /api/lena/display/reminder {"id", "at", "message"}: a wall display's reminder is due. Answers {"here"}: true
    when it's to be said there, false when she tells them somewhere else.
    """

    url = "/api/lena/display/reminder"
    name = "api:lena:display:reminder"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        """Where to say it."""
        hass = request.app[KEY_HASS]
        if denied := access.refused(self, request):
            return denied
        core = loaded_core(hass)
        if core is None:
            return self.json_message("Lena isn't set up", status_code=404)
        try:
            body = await request.json()
            display_id, at, message = str(body["id"]), int(body["at"]), str(body["message"])
        except ValueError, TypeError, KeyError:
            return self.json_message("Expected JSON with id, at and message", status_code=400)
        device = next((d for d in displays(hass, core.entry.entry_id) if display_id_of(d) == display_id), None)
        if device is None:
            return self.json_message("Not a registered display: register first", status_code=404)
        return self.json({"here": core.reminders.is_here(device, at, message[:200])})
