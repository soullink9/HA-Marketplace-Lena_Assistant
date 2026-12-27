"""Speaking first: what Lena says without being asked, when someone comes into a room with one of her displays.

The display watches its room's motion and presence sensors (display_settings.py finds them) and asks here (POST
/api/lena/display/briefing) whenever one says someone came in. The answer is usually nothing. It's something, in
this order, the first that applies:

- When she's worried about something at home that she hasn't mentioned yet: once.
- A promise she kept while nobody could be told ("tell me when Sam gets home", promises.py): once.
- Something in the house that isn't like usual (unusual.py), after telling the phones, while it's news: once.
- Welcome home: someone she missed just got home; the first display that
  sees someone within half an hour says it, with a word on anything worth it that happened while they were
  out (from the house's history: someone coming or going, a door, a delivery).
- In the morning (from her morning time in Configure until noon), once a day: a short
  greeting and briefing (the weather, from your own weather sensors first, today's calendar, trash or
  recycling day, anything that needs attention).
- Before you head out: in the morning, on a display by the door (Configure > Your home), when it's going
  to rain or snow today: once a day.
- Asking someone who's having a bad day how they're doing (rough_days.py), a few hours after they said so: once.
- A follow-up: something she was told to come back to ("the vet on Thursday") is due, and the person who
  told her is the only one home. With "Listen for the answer after she asks" on, she asks and listens for the answer.
- Something she's just taken over from the household's daily habits (takeover.py): once, to tell them; or,
  when she asks first (Configure > What she does on her own), to offer, and she listens for the answer.
- A chore that was due a while ago and nobody has ticked off (chores.py): one light nudge each time.
- Something she thought of herself, looking at the house (thinking.py), within the hour.
- A routine that's late today (routines.py).
- Birthdays and holidays (around.py): the first display to see someone that day, unless the morning briefing
  already said it, and the script or scene chosen to celebrate with runs.
- The seasons: the first frost or snow of the winter, a solstice or equinox, the clocks changing.
- Batteries and filters running low: at most once a week, or when one is about to run out.

Each of them is said once for the home, on the display that sees someone first, not again in every room they walk into.
A motion sensor can't tell who came in, so a worry, the morning briefing and the word before heading out count as heard
by everyone who was home. Only someone who wasn't, and is now home alone, hears it too (Briefings._heard).

In time, or not at all: right before a line is said she looks again whether someone's still in the room
(seeing.here_now). If they've gone, or it took so long to write that the motion no longer says anything, it isn't
said and is kept for the next time someone comes in.

First, when the display's room has a camera that tells people apart (Configure > Privacy and memory), the motion has to
be a person: she waits a few seconds for the camera to see one, and a pet, a shadow or an empty room gets
nothing (seeing.someone_there).

In a home with a pet, a room with a camera that only shows a picture gets a look from her first: she says something there
when she sees a person (seeing.person_in_sight). What can't wait or is for someone who's just come home (BY_MOTION)
goes by motion. A room without any camera can't tell who's moving about, so the morning briefing isn't used up on the dog
there: she keeps it for a display where a camera does tell (Briefings._kept_for_a_camera).

How much of this she says is Configure > Displays > What she brings up by herself (brain.BRINGS_UP). Welcome home,
before you head out, follow-ups, late routines, birthdays, the seasons and batteries are the extras that "Everything"
adds; "Only what worries her" leaves the worries, the promises and what's unusual.

Starting a conversation isn't for the door but for someone who's staying: chatting.py does that, through the same gate.

While someone's having a bad day at home, the small things wait for another day (rough_days.SMALL_THINGS).

Every one of them goes through one gate (brain.may_speak): never while someone's talking to her there or playing a
game with her (busy), never twice within half an hour in the same room, and, except for worries (and promises and
what's unusual, for the day's number), not in a bedroom at night, not over a film, a show or TV playing in that room
(around.watching), not while Do not disturb is on (switch.lena_do_not_disturb) and no more than brain.SPEAK_DAILY
times a day. With several displays in a room, one of them does the talking (rooms.py), and the half hour counts for
all of them. What's been said is kept, so a restart of Home Assistant doesn't bring the morning briefing back, and the
last few are on the Lena Spoke first sensor with why. So are the last few times she kept it to herself because it wasn't
a person, or she couldn't tell (kept_quiet.py); those are in Home Assistant's Activity too.

Her lines are written by a model, which takes a while, so they're written ahead (Briefings.prepare_soon) and
said the moment someone comes in. Displays that would say the same thing share one line, and writing ahead
stops while someone's talking to her (Briefings.hold), so her model answers them first. What she said goes into her context on that display for a while
(Hub.note_said, brain.said_aloud), so "say that again" works.
"""

import asyncio
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from datetime import datetime, timedelta
import logging
import time
from typing import TYPE_CHECKING, Any

from aiohttp import web
from homeassistant.const import STATE_HOME
from homeassistant.core import HomeAssistant, State, callback
from homeassistant.helpers import area_registry as ar, device_registry as dr
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.http import KEY_HASS, HomeAssistantView
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import access, brain, chores, history, kept_quiet, rooms
from .const import CONF_DISPLAY_SPEAK_FIRST, CONF_ENTRANCES, CONF_FOLLOW_UP_LISTEN, DOMAIN
from .display_settings import OFF, walking_in
from .displays import display_id_of, displays
from .hub import OFFLINE_SECONDS
from .replies import as_dict, as_list, as_str
from .rough_days import SMALL_THINGS
from .runtime import loaded_core
from .seeing import MOTION_TRUSTED_SECONDS, NOBODY, PERSON, PET, Sight

if TYPE_CHECKING:
    from .core import LenaCore  # core.py loads this module (directly or through hub.py)


_LOGGER = logging.getLogger(__name__)

WHILE_OUT_LINES = 8  # the latest things that happened while someone was out, for the welcome
TRASH_WORDS = ("trash", "garbage", "recycl", "rubbish", "refuse", "bin ", "bins", "yard waste", "compost")


# Writing ahead: her lines are written by a model, which can take most of a minute (longer when it thinks
# first), and someone coming in doesn't wait that long; they've often left again. So what she'd say first on a
# display is written in the background before anyone comes in, and said the moment someone does. A line written
# ahead is said only while it's still about the same thing (Plan.key); a few go stale with the clock too.
PREPARE_MINUTES = 5  # how often she looks again at what she'd say first
STALE_MINUTES = {"morning": 30, "heading_out": 60, "routine": 30}  # these mention the weather or the time
ASKED_DAYS = 7  # only displays that asked lately (where she may speak first) get lines written ahead
BY_MOTION = {"worry", "promise", "reminder", "unusual", "welcome"}  # she doesn't look who it is before saying these
GAME_MINUTES = 2  # a display goes back to its screen this long after the last word in a game (Game.WAITS_MS in the app)
TALK_SECONDS = 30  # after someone starts talking to her, writing ahead waits this long (again with every turn)


@dataclass
class Plan:
    """What she'd say first on a display right now, before it's written."""

    kind: str  # worry, promise, unusual, welcome, morning, heading_out, check_in, follow_up, took_over, chore, thought, routine, celebration, season, upkeep
    key: str  # what it's about: a line written ahead is said only for the same kind and key
    write: Callable[[], Coroutine[Any, Any, str]]
    mark: Callable[[], None]  # remembers it as said, so it isn't said again
    listen: bool = False  # said through the display's announcement, which then listens
    celebrate: bool = False  # the script or scene chosen to celebrate with runs too
    room: str | None = None  # the display's area, for a line that names the room (welcome, morning, celebration)
    kept: tuple[str, str] | None = None  # why it isn't said here now, and what becomes of it (_kept_for_a_camera)

    @property
    def same(self) -> tuple[str, str, str | None]:
        """What makes two displays' lines the same line: what it's about, and the room when it names it."""
        return (self.kind, self.key, self.room)


@dataclass
class Ready:
    """A line being written, or written, ahead for one display."""

    kind: str
    key: str
    at: datetime
    task: asyncio.Task[str]
    room: str | None = None
    plain: bool = False  # her model didn't answer: good enough to say, but written again when there's time

    def usable(self, plan: Plan, now: datetime) -> bool:
        """Whether this is still the line for [plan]: about the same thing, not failed, not stale."""
        if (self.kind, self.key, self.room) != plan.same:
            return False
        if not self.task.done():
            return True
        if self.task.cancelled() or self.task.exception() is not None:
            return False
        limit = STALE_MINUTES.get(self.kind)
        return limit is None or now - self.at < timedelta(minutes=limit)


class Briefings:
    """What's been said first on each display, kept between restarts, and what's written ahead."""

    def __init__(self, hass: HomeAssistant) -> None:
        """What she has said first on each display, loaded by async_load."""
        self.hass = hass
        self._store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.briefings")
        # device id -> {"last": iso, "asked": iso, "sensor": the one it watches}
        self._said: dict[str, dict[str, Any]] = {}
        # What the home has heard: "morning", "worry" or "heading_out" -> {"key": the day, or which worry,
        #                                                                 "home": who was home then}
        self._told: dict[str, dict[str, Any]] = {}
        self._ready: dict[str, Ready] = {}  # device id -> the line written ahead for it (shared when the same)
        self._saying: set[asyncio.Task[str]] = set()  # lines a display is waiting for: never stopped
        self._preparing: asyncio.Task[None] | None = None
        self._again = False  # something changed while writing ahead: look again when done
        self._talk_until: datetime | None = None  # someone's talking to her: writing ahead waits till then
        self._after_talk: Callable[[], None] | None = None  # looks again once they're done

    async def async_load(self) -> None:
        """Reads what she has said first, and on which display, from its store."""
        saved = await self._store.async_load() or {}
        self._said = saved.get("displays", {})
        self._told = saved.get("home", {})

    @callback
    def async_stop(self) -> None:
        """Stops writing ahead (Lena is unloading)."""
        if self._preparing:
            self._preparing.cancel()
        for ready in self._ready.values():
            ready.task.cancel()
        self._ready.clear()
        if self._after_talk:
            self._after_talk()
            self._after_talk = None

    @callback
    def hold(self, core: LenaCore) -> None:
        """Someone started talking to her (a turn of her agent, or a display listening): a line being
        written ahead is stopped, so her model answers them first instead of sharing itself with a line
        nobody's waiting for yet, and nothing new is written ahead for TALK_SECONDS after the last turn.
        What was stopped is written again after that. A line a display is already waiting for is kept.
        """
        self._talk_until = dt_util.now() + timedelta(seconds=TALK_SECONDS)
        core.thinking.hold()
        core.chatting.hold()
        stopped = False
        for device_id, ready in list(self._ready.items()):
            if not ready.task.done() and ready.task not in self._saying:
                ready.task.cancel()
                del self._ready[device_id]
                stopped = True
        if self._preparing and not self._preparing.done():
            self._preparing.cancel()
            stopped = True
        if stopped or self._after_talk:  # something stopped earlier still waits: wait from this turn
            self._look_after_talk(core)

    @callback
    def _look_after_talk(self, core: LenaCore) -> None:
        """Writes ahead again TALK_SECONDS from now (from the latest turn, when they keep talking)."""
        if self._after_talk:
            self._after_talk()

        @callback
        def again(now: datetime) -> None:
            self._after_talk = None
            self.prepare_soon(core)

        self._after_talk = async_call_later(self.hass, TALK_SECONDS, again)

    @property
    def writing(self) -> bool:
        """Whether a line is being written right now: ahead, or for a display that's waiting for it."""
        return bool(self._saying) or (self._preparing is not None and not self._preparing.done())

    def talking(self, core: LenaCore, now: datetime) -> bool:
        """Whether someone's talking to her: a turn of her agent within TALK_SECONDS, or a display that's
        listening, thinking or answering.
        """
        if self._talk_until and now < self._talk_until:
            return True
        # A display that stopped syncing (OFFLINE_SECONDS) can't hold it up with a phase it never finished.
        recent = time.time() - OFFLINE_SECONDS
        reported = core.hub.reported.values() if core.hub else []
        return any(r.phase not in (None, "idle") and r.seen >= recent for r in reported)

    def _save(self) -> None:
        self._store.async_delay_save(lambda: {"displays": self._said, "home": self._told}, 5)

    async def something_to_say(
        self, core: LenaCore, device: dr.BaseDeviceEntry, sensor: str | None = None, listens: bool = False
    ) -> tuple[str, bool]:
        """What to say on [device] as someone comes in, and whether to listen for an answer after it, or
        ("", False) most of the time. [sensor]: the one the display watches, which just saw someone.

        In time, or not at all: her line was usually written ahead ([prepare_soon]); one that wasn't is written
        now, and either way, right before it's said, she looks again whether someone's still there
        (seeing.here_now). If they've gone it isn't said and doesn't count as said: the line is kept for the
        next time someone comes in. The same when someone started talking to her meanwhile, or another display
        said it first.

        An app that can't [listens] itself (before this version) gets a line to listen after through the
        display's announcement, and "" here.
        """
        if core.emergency.holding:
            return "", False  # nothing else matters now
        if not may_start(core):  # an app from before this was the home's still asks
            return "", False
        if not self._talks_here(core, device):  # another display in the room asks as well, and says it
            return "", False
        # Motion isn't always a person: when the room's camera tells people apart, she waits a moment for it to
        # see one, and says nothing to a pet or an empty room (seeing.py).
        if not await core.seeing.someone_there(device.area_id):
            unsaid = self._plan(core, device, dt_util.now(), self.busy(core, device))
            if unsaid:
                seen = core.seeing.seen(dt_util.utcnow()).get(device.area_id or "", {})
                detected = Sight(PET if PET in seen else NOBODY)
                kept_quiet.note(core, device, unsaid.kind, kept_quiet.saw(detected, core.seeing.the_pet()), detected)
            return "", False
        came = dt_util.utcnow()
        now = dt_util.now()
        said = self._said.setdefault(device.id, {})
        if said.get("asked", "")[:10] != now.date().isoformat():
            said["asked"] = now.isoformat()  # this display watches a sensor: write ahead for it
            self._save()
        if sensor and said.get("sensor") != sensor:
            said["sensor"] = sensor
            self._save()
        plan = self._plan(core, device, now, self.busy(core, device))
        if plan is None:
            return "", False
        if plan.kept:
            kept_quiet.note(core, device, plan.kind, plan.kept[0], then=plan.kept[1])
            return "", False
        sight: Sight | None = None
        if plan.kind not in BY_MOTION and device.area_id and self.looks_first(core, device):

            def wanted() -> bool:
                """Whether there's still the same to say, and her model isn't busy with someone who talks to her."""
                now = dt_util.now()
                then = self._plan(core, device, now, self.busy(core, device))
                still_on = then is not None and then.same == plan.same and not then.kept
                return still_on and not self.talking(core, now)

            core.thinking.hold()  # her own ideas don't keep her model from answering who's there
            sight = await core.seeing.person_in_sight(device.area_id, wanted)
            if sight.what != PERSON:
                if not sight.dropped:
                    kept_quiet.note(core, device, plan.kind, kept_quiet.saw(sight, core.seeing.the_pet()), sight)
                return "", False
            came, now = dt_util.utcnow(), dt_util.now()
        ready = self._ready.get(device.id)
        if ready is None or not ready.usable(plan, now):
            ready = self._write(core, plan)
            self._ready[device.id] = ready
        self._saying.add(ready.task)  # hold() leaves it be: this display is waiting for it
        try:
            await asyncio.wait([ready.task])
        finally:
            self._saying.discard(ready.task)
        # Nothing below waits until it's marked as said, so two displays never both say it.
        now = dt_util.now()
        still = self._plan(core, device, now, self.busy(core, device))
        if still is None or still.same != plan.same or still.kept:
            return "", False
        here = core.seeing.here_now(device.area_id, sensor, came)
        if here is None or (sight and not here):  # nothing can tell, or she just saw them: only for a moment
            here = dt_util.utcnow() - came <= timedelta(seconds=MOTION_TRUSTED_SECONDS)
        if not here:
            _LOGGER.debug("They've left %s: keeping what she'd say (%s) for the next time", device.name, plan.kind)
            seen_first = f"{kept_quiet.saw(sight, '')}, but " if sight else ""
            kept_quiet.note(core, device, plan.kind, f"{seen_first}they'd left before she could start", sight)
            return "", False
        if self._ready.get(device.id) is ready:
            del self._ready[device.id]
        text = ready.task.result()
        still.mark()
        if text:
            self.spoke(core, device, plan.kind, text, now, kept_quiet.saw(sight, "") if sight else None)
        if still.celebrate:
            self.hass.async_create_task(core.around.celebrate())
        self.prepare_soon(core)  # the next thing, if there is one
        if text and still.listen and not listens:
            core.hub.send([device], "announce", {"message": text, "listen": True, "chime": False})
            return "", False
        if text:
            core.hub.note_said(device.id, text)
        return text, bool(text and still.listen)

    def sensor_of(self, device_id: str) -> str | None:
        """The sensor a display last asked with, for telling whether someone's in its room now."""
        sensor: str | None = self._said.get(device_id, {}).get("sensor")
        return sensor

    def _talks_here(self, core: LenaCore, device: dr.BaseDeviceEntry) -> bool:
        """Whether it's this display, which just asked, that speaks first in its room. Another one only comes before it
        when it's on and speaks first too, so there's always one that does.
        """
        others = [
            d
            for d in rooms.together(core, device)
            if d.id != device.id and rooms.is_on(core, d) and walking_in(core, d, CONF_DISPLAY_SPEAK_FIRST)
        ]
        return not others or rooms.in_turn(core, [device, *others])[0].id == device.id

    def busy(self, core: LenaCore, device: dr.BaseDeviceEntry) -> bool:
        """Whether someone's talking in this display's room right now, to her or in a call, or playing a game with her,
        on any display there. In a game she waits quietly for whoever's thinking, which isn't a gap to speak up in.
        """
        return any(
            core.games.game_on(there.id, GAME_MINUTES) for there in rooms.together(core, device)
        ) or self.occupied(core, device)

    @staticmethod
    def occupied(core: LenaCore, device: dr.BaseDeviceEntry) -> bool:
        """The same without the games: a hint in hide and seek is for whoever plays it (games.py)."""
        recent = time.time() - OFFLINE_SECONDS
        for there in rooms.together(core, device):
            if core.calls.busy(there.id):
                return True
            reported = core.hub.reported.get(there.id)
            # One that stopped syncing (OFFLINE_SECONDS) never said that it was done.
            if reported and reported.phase not in (None, "idle") and (there.id == device.id or reported.seen >= recent):
                return True
        return False

    def _last_here(self, core: LenaCore, device: dr.BaseDeviceEntry) -> datetime | None:
        """When she last spoke first in this display's room, on any display there."""
        there = (self._said.get(d.id, {}).get("last") for d in rooms.together(core, device))
        return dt_util.parse_datetime(max((last for last in there if last), default=""))

    def _gate(
        self, core: LenaCore, device: dr.BaseDeviceEntry, kind: str, now: datetime, busy: bool, last: datetime | None
    ) -> bool:
        """The one gate for everything she says without being asked (brain.may_speak), [last]: when she last did there."""
        if kind in SMALL_THINGS and core.rough_days.at_home():
            return False
        return brain.may_speak(
            kind,
            now,
            last,
            spoken_today(core, now)["count"],
            0 if core.brings_up == brain.WORRIES_ONLY else brain.SPEAK_DAILY,
            core.quiet(device.id) or core.around.watching(device.id),
            busy,
            bool(core.presence.get("do_not_disturb")),
        )

    def may(self, core: LenaCore, device: dr.BaseDeviceEntry, kind: str, now: datetime) -> bool:
        """Whether she may say something of [kind] on [device] now, for what doesn't wait for someone to come in
        (chatting.py).
        """
        if core.emergency.holding:
            return False
        return self._gate(core, device, kind, now, self.busy(core, device), self._last_here(core, device))

    @callback
    def spoke(
        self, core: LenaCore, device: dr.BaseDeviceEntry, kind: str, text: str, now: datetime, saw: str | None = None
    ) -> None:
        """Notes that she said [text] on [device] without being asked, for the gate and the Lena Spoke first sensor.
        [saw]: what she saw when she looked who it was first.
        """
        self._said.setdefault(device.id, {})["last"] = now.isoformat()
        self._save()
        note_spoken(core, now, kind, device.name_by_user or device.name or "", text, saw)

    def _heard(self, kind: str, key: str) -> bool:
        """Whether the home has heard this one (the day's briefing, this worry). With several people home nobody can
        tell who came in, so it counts as heard by them all; someone who's home alone now and was out then hasn't.
        """
        told = self._told.get(kind)
        if told is None or told["key"] != key:
            return False
        home = people_home(self.hass)
        return len(home) != 1 or not told["home"] or home[0] in told["home"]

    @callback
    def _tell(self, kind: str, key: str) -> None:
        """Remembers that the home heard this one, along with who was home. Said again to someone who was out, it adds
        them, so it doesn't start over for the others.
        """
        told = self._told.get(kind)
        before = told["home"] if told and told["key"] == key else []
        self._told[kind] = {"key": key, "home": sorted({*before, *people_home(self.hass)})}
        self._save()

    def _asks(self, device: dr.BaseDeviceEntry, now: datetime) -> bool:
        """Whether this display asked what to say within ASKED_DAYS, as one does when someone comes in."""
        asked = dt_util.parse_datetime(self._said.get(device.id, {}).get("asked") or "")
        return asked is not None and now - asked <= timedelta(days=ASKED_DAYS)

    @staticmethod
    def looks_first(core: LenaCore, device: dr.BaseDeviceEntry) -> bool:
        """Whether she looks who's there before she speaks in this display's room: a pet lives here, and the room has a
        camera she may look at that can't say itself when it sees a person.
        """
        seeing = core.seeing
        return seeing.pet_lives_here() and not seeing.senses_people(device.area_id) and seeing.can_look(device.area_id)

    def _kept_for_a_camera(self, core: LenaCore, device: dr.BaseDeviceEntry, now: datetime) -> tuple[str, str] | None:
        """Why the morning briefing isn't for now, when what moved in this display's room may be the pet: a pet lives
        here and no camera in the room says that it's a person. With everyone out it can only be the pet. Else, where
        she can't look either, the briefing is kept for a display that's on in a room where people can be told apart,
        and that has asked before, so there's one that will say it. Without one, motion is all there is, and she goes
        by it. The second part says what becomes of it ("is saved for the Kitchen").
        """
        seeing = core.seeing
        if seeing.senses_people(device.area_id) or not seeing.pet_lives_here():
            return None
        people = self.hass.states.async_entity_ids("person")
        if people and not people_home(self.hass) and seeing.only_pets_unaccounted():
            return "everyone's out, so it was only the pet", "waits"
        if seeing.can_look(device.area_id):
            return None
        rooms_that_tell = {
            _area_name(core, other) or other.name_by_user or other.name or ""
            for other in displays(self.hass, core.entry.entry_id)
            if seeing.tells_people(other.area_id)
            and rooms.is_on(core, other)
            and self._asks(other, now)
            and walking_in(core, other, CONF_DISPLAY_SPEAK_FIRST)
        }
        if not rooms_that_tell:
            return None
        return "no camera there tells her who it is", f"is saved for the {' or the '.join(sorted(rooms_that_tell))}"

    def _write(self, core: LenaCore, plan: Plan) -> Ready:
        """Starts writing a plan's line in the background. Her own ideas stop for it, as they do for someone talking."""
        core.thinking.hold()
        task = self.hass.async_create_background_task(plan.write(), f"Lena writing: {plan.kind}")
        ready = Ready(plan.kind, plan.key, dt_util.now(), task, plan.room)

        @callback
        def written(done: asyncio.Task[str]) -> None:
            ready.plain = core.wordless

        if task.done():  # it never had to wait
            written(task)
        else:
            task.add_done_callback(written)
        return ready

    def _plan(
        self, core: LenaCore, device: dr.BaseDeviceEntry, now: datetime, busy: bool, ahead: bool = False
    ) -> Plan | None:
        """What she'd say first on [device] now, in this order, the first that applies (see the top of this
        file), or None. Changes nothing until the plan is marked. [ahead] when it's for writing ahead: the
        display's half hour since it last spoke may be over by the time someone comes in, so it doesn't count.
        """
        last = self._last_here(core, device)
        around = core.around
        today = now.date()
        day = today.isoformat()
        everything = core.brings_up == brain.EVERYTHING

        def may(kind: str) -> bool:
            return self._gate(core, device, kind, now, busy, None if ahead else last)

        f = core.feelings
        worry = (
            f"{f.moment_reason}|{f.moment_since.isoformat() if f.moment_since else ''}"
            if f.moment == "Worried"
            else None
        )
        morning = core._wake_bed()[0] <= now.time() < datetime.strptime("12:00", "%H:%M").time()
        welcome = [name for name, at in core.welcomes.items() if now - at < timedelta(minutes=WELCOME_MINUTES)]
        if worry and not self._heard("worry", worry) and may("worry"):
            reason = f.moment_reason

            async def worried() -> str:
                return await core._in_her_words("Worried", reason) or f"Something needs attention: {reason}"

            return Plan("worry", worry, worried, lambda: self._tell("worry", worry))
        if (kept := core.promises.to_tell()) and may("promise"):
            promise = kept

            async def as_promised() -> str:
                return core.promises.late_words(promise, now)

            return Plan("promise", promise["id"], as_promised, lambda: core.promises.told(promise))
        if (missed := core.reminders.to_tell()) and may("reminder"):
            reminder = missed

            async def as_reminded() -> str:
                return core.reminders.late_words(reminder)

            return Plan("reminder", str(reminder["at"]), as_reminded, lambda: core.reminders.told(reminder))
        if (odd := core.unusual.to_say(now)) and may("unusual"):
            noticed = odd
            return Plan(
                "unusual", noticed["id"], lambda: core.unusual.line(noticed), lambda: core.unusual.said(noticed)
            )
        if welcome and may("welcome"):

            def welcomed() -> None:
                for name in welcome:
                    core.welcomes.pop(name, None)
                    core.away_since.pop(name, None)

            return Plan(
                "welcome",
                ", ".join(welcome),
                lambda: welcome_home(core, device, welcome),
                welcomed,
                room=device.area_id,
            )
        if morning and not self._heard("morning", day) and may("morning"):
            # Kept for a camera, nothing below is said either: the pet would only get that instead.
            not_here = None if ahead else self._kept_for_a_camera(core, device, now)
            # The briefing greets the day when it's special.
            celebrate = bool(around.special_days()) and around.said("celebration") != day

            def briefed() -> None:
                self._tell("morning", day)
                if celebrate:
                    around.note_said("celebration", today)

            return Plan(
                "morning",
                day,
                lambda: morning_briefing(core, device),
                briefed,
                celebrate=celebrate,
                room=device.area_id,
                kept=not_here,
            )
        if (
            morning
            and everything
            and not self._heard("heading_out", day)
            and device.area_id in (core.opt(CONF_ENTRANCES) or [])
            and may("heading_out")
        ):
            # Looked at once a day, said or not: on a dry day the line is "" and nothing is said.
            return Plan("heading_out", day, lambda: heading_out(core), lambda: self._tell("heading_out", day))
        if (unwell := core.rough_days.to_ask(now)) and may("check_in"):
            who = unwell
            return Plan(
                "check_in",
                who,
                lambda: core.rough_days.check_in(who),
                lambda: core.rough_days.asked(who),
                listen=bool(core.opt(CONF_FOLLOW_UP_LISTEN)),
            )
        if everything and (item := follow_up_for(core, now)) and may("follow_up"):
            asked = item

            def followed() -> None:
                asked["asked"] = now.isoformat()
                core.memory_changed()

            return Plan(
                "follow_up",
                str(item.get("uid") or item["summary"]),
                lambda: follow_up(core, asked),
                followed,
                listen=bool(core.opt(CONF_FOLLOW_UP_LISTEN)),
            )
        if core.takeover.on and may("took_over") and (plan := taking_over(core, now)):
            return plan
        if (late_chore := core.chores.to_nudge(now)) and may("chore"):
            chore = late_chore
            return Plan(
                "chore",
                f"{chore['name']}|{chores.latest_due(chore, now)}",
                lambda: core.chores.nudge(chore, now),
                lambda: core.chores.nudged(chore),
            )
        if (thought := core.thinking.to_say(now)) and may("thought"):
            idea = thought
            return Plan("thought", idea["at"], lambda: core.thinking.words(idea), lambda: core.thinking.said(idea))
        if everything and (late := core.routines.to_mention(now)) and may("routine"):
            name, words, groups = late
            return Plan(
                "routine",
                name,
                lambda: routine_late(core, words, groups, now),
                lambda: core.routines.mention(name),
            )
        if (
            everything
            and (special := around.special_days())
            and around.said("celebration") != day
            and may("celebration")
        ):
            days = special
            return Plan(
                "celebration",
                ", ".join(days),
                lambda: celebration(core, device, days),
                lambda: around.note_said("celebration", today),
                celebrate=True,
                room=device.area_id,
            )
        if everything and (season := around.season_today(today)) and around.said("season") != day and may("season"):
            what = season
            return Plan(
                "season", "; ".join(what), lambda: seasonal(core, what), lambda: around.note_said("season", today)
            )
        if everything and (low := around.upkeep_to_mention(today)) and may("upkeep"):
            running = low
            return Plan(
                "upkeep",
                ", ".join(str(r.get("id")) for r in running),
                lambda: upkeep(core, running),
                lambda: around.upkeep_mentioned(running, today),
            )
        return None

    @callback
    def prepare_soon(self, core: LenaCore) -> None:
        """Writes ahead, in the background, what she'd say first on each display that watches a Speaking
        first sensor, so it's ready the moment someone comes in. Called every few minutes, and when
        something to say comes up (a worry, someone home, her morning).
        """
        if self._preparing and not self._preparing.done():
            self._again = True
            return
        self._preparing = self.hass.async_create_background_task(self._prepare(core), "Lena writing ahead")

    async def _prepare(self, core: LenaCore) -> None:
        """One display at a time, so her model isn't asked for them all at once."""
        while True:
            self._again = False
            if not core.writes() or not may_start(core):
                self._ready.clear()  # said plainly, a line takes no time to write; and not at all needs none
                return
            now = dt_util.now()
            if self.talking(core, now):
                self._look_after_talk(core)  # once they're done
                return
            for device in displays(self.hass, core.entry.entry_id):
                if not self._asks(device, now):
                    continue
                plan = self._plan(core, device, dt_util.now(), busy=False, ahead=True)
                ready = self._ready.get(device.id)
                if plan is None:
                    self._ready.pop(device.id, None)
                    continue
                if ready and ready.usable(plan, dt_util.now()) and not ready.plain:
                    continue
                # Another display that would say the same thing already has it: one line for both.
                shared = next(
                    (r for r in self._ready.values() if r.usable(plan, dt_util.now()) and not r.plain),
                    None,
                )
                if shared is not None:
                    self._ready[device.id] = shared
                    continue
                ready = self._write(core, plan)
                self._ready[device.id] = ready
                await asyncio.wait([ready.task])
            if not self._again:
                return


def people_home(hass: HomeAssistant) -> list[str]:
    """The people who are home, by their entity in Home Assistant."""
    return [s.entity_id for s in hass.states.async_all("person") if s.state == STATE_HOME]


def may_start(core: LenaCore) -> bool:
    """Whether she speaks first anywhere: not when that's switched off for the whole home (Configure > Displays)."""
    return bool(core.opt(CONF_DISPLAY_SPEAK_FIRST) != OFF)


WELCOME_MINUTES = 30  # a welcome home waits this long for a display to see them


def spoken_today(core: LenaCore, now: datetime) -> dict[str, Any]:
    """Today's count of times she spoke first (worries not counted), and the last few, with why."""
    spoken = core.presence.setdefault("spoken", {})
    if spoken.get("date") != now.date().isoformat():
        spoken.update({"date": now.date().isoformat(), "count": 0})
    spoken.setdefault("log", [])
    return as_dict(spoken)


def note_spoken(core: LenaCore, now: datetime, kind: str, display: str, text: str, saw: str | None = None) -> None:
    """Records what she said first, where and why, for the Lena Spoke first sensor, and what she [saw] before."""
    spoken = spoken_today(core, now)
    if kind not in brain.ASKED_FOR:
        spoken["count"] = int(spoken.get("count") or 0) + 1
    entry = {"at": now.isoformat(), "kind": kind, "display": display, "text": text[:200]}
    if saw:
        entry["saw"] = saw
    spoken["log"] = [entry, *(spoken.get("log") or [])][:LOG_SIZE]
    core.presence_changed()


LOG_SIZE = 10


def _area_name(core: LenaCore, device: dr.BaseDeviceEntry) -> str | None:
    """The room a display is in, or None."""
    area = ar.async_get(core.hass).async_get_area(device.area_id) if device.area_id else None
    return area.name if area else None


async def while_out(core: LenaCore, since: datetime) -> list[str]:
    """What happened at home since [since], from the house's history (people coming and going, doors, locks,
    alarms) and what the cameras saw (seeing.py), for "while you were out". Nothing when the recorder can't say.
    """
    hours = max(0.1, (dt_util.utcnow() - since).total_seconds() / 3600)
    # What the cameras saw (a person while the house was empty, how the dog's day went), when chosen.
    seen = await core.seeing.sightings_since(since)
    try:
        answer = await history.what_happened(core.hass, min(hours, history.MAX_HOURS))
    except Exception:  # noqa: BLE001 - no recorder: a plain welcome
        return seen
    return [str(line) for line in as_list(answer.get("happened"))][-WHILE_OUT_LINES:] + seen


async def welcome_home(core: LenaCore, device: dr.BaseDeviceEntry, names: list[str]) -> str:
    """A short welcome home, in her words, with a word on what happened while they were out."""
    who = " and ".join(names)
    room = _area_name(core, device)
    left = [core.away_since[n] for n in names if n in core.away_since]
    happened = await while_out(core, min(left)) if left else []
    recap = (
        " While they were out, at home: " + "; ".join(brain.outside(line) for line in happened) + ". If any of it is "
        "worth a word (a delivery, someone coming or going, a door left open), mention it briefly; skip the rest."
        if happened
        else ""
    )
    prompt = (
        f"{who} just got home after a while away"
        + (f" and walked into the {room}" if room else "")
        + "."
        + recap
        + " Welcome them home in one or two short spoken sentences, warmly, in your own voice. No emoji, "
        "nothing made up. Reply with only what you'd say."
    )
    return await core.in_her_words(prompt, task_name="Lena's welcome home") or f"Welcome home, {who}."


async def heading_out(core: LenaCore) -> str:
    """A heads-up by the door when the day's weather calls for it (rain, snow), or "" when it doesn't."""
    day = await todays_forecast(core)
    rain = day.get("precipitation_probability")
    condition = str(day.get("condition") or "")
    wet = (isinstance(rain, (int, float)) and rain >= 50) or condition in (
        "rainy",
        "pouring",
        "snowy",
        "snowy-rainy",
        "hail",
        "lightning-rainy",
    )
    if not wet:
        return ""
    what = condition.replace("-", " ") or "rain"
    prompt = (
        f"Someone's by the front door in the morning, probably heading out. Today's forecast: {what}"
        + (f", {rain}% chance of rain" if isinstance(rain, (int, float)) else "")
        + ". In one short spoken sentence, in your own voice, tell them what to take (an umbrella, a coat). "
        "Reply with only what you'd say."
    )
    return await core.in_her_words(prompt, task_name="Lena's heads-up") or f"Take an umbrella: it's {what} today."


def follow_up_for(core: LenaCore, now: datetime) -> dict[str, Any] | None:
    """A due follow-up she can ask about now: told her by the one person who's home (or by no one in
    particular when someone's home), so she asks the right person.
    """
    home = [s.name for s in core.hass.states.async_all("person") if s.state == "home"]
    if not home:
        return None
    for item in core.memory:
        if not brain.follow_up_due(item, now.date()):
            continue
        by = item.get("by")
        if (by and home == [by]) or (not by and len(home) == 1):
            return item
    return None


async def follow_up(core: LenaCore, item: dict[str, Any]) -> str:
    """Asking how something went, in her words."""
    who = item.get("by") or "them"
    prompt = (
        f"You remember this: {brain.outside(item['summary'])} It's time to ask {who} how it went. Ask in one short, "
        "natural spoken sentence, in your own voice, as someone who remembered. Reply with only what you'd say."
    )
    return (
        await core.in_her_words(prompt, task_name="Lena's follow-up")
        or f"You told me: {item['summary']} How did it go?"
    )


async def routine_late(core: LenaCore, name: str, groups: dict[str, Any], now: datetime) -> str:
    """Noticing a habit hasn't happened yet today, gently, in her words."""
    line = brain.routine_line(name, groups, now)
    prompt = (
        f"You noticed something about the household's day: {brain.outside(line)} Mention it in one short, light spoken "
        "sentence, in your own voice: noticing, not nagging. Reply with only what you'd say."
    )
    return await core.in_her_words(prompt, task_name="Lena noticing") or line


def taking_over(core: LenaCore, now: datetime) -> Plan | None:
    """What she'd say first about running the house, the first that applies: a habit she's just taken over
    (or, asking first, offers to), what she did on her own and hasn't told anyone (duties.py), something else
    she could look after (asking first), or a habit she's now done for a week.
    """
    takeover, duties = core.takeover, core.duties
    if keys := takeover.to_tell() or takeover.to_offer():
        offer = takeover.waiting(keys[0])
        return Plan(
            "took_over",
            ",".join(keys),
            lambda: took_over(core, keys, offer),
            lambda: takeover.told(keys),
            listen=offer,  # she asks, and listens for the answer
        )
    if did := duties.to_tell():
        return Plan(
            "took_over",
            "did:" + did[-1]["at"],
            lambda: did_on_her_own(core, did),
            lambda: duties.tell_done(did),
        )
    if names := duties.to_offer():
        return Plan(
            "took_over",
            "offer:" + ",".join(names),
            lambda: offer_duties(core, names),
            lambda: duties.offer_made(names),
            listen=True,
        )
    if week := takeover.to_notice(now):
        return Plan(
            "took_over",
            "week:" + ",".join(week),
            lambda: a_week_on(core, week),
            lambda: takeover.noticed(week),
        )
    return None


async def did_on_her_own(core: LenaCore, did: list[dict[str, Any]]) -> str:
    """Telling them what she did on her own while they weren't looking, in her words."""
    what = "; ".join(str(d["what"]) for d in did)
    prompt = (
        f"While looking after the house, on your own: {brain.outside(what)}. Someone just came in. Tell them in one "
        "or two short spoken sentences, in your own voice, lightly, as someone who keeps the house. Reply with only "
        "what you'd say."
    )
    return await core.in_her_words(prompt, task_name="Lena telling") or f"Just so you know: {what}."


async def offer_duties(core: LenaCore, names: list[str]) -> str:
    """Asking first: offering to look after more of the house, in her words."""
    from .duties import DUTIES  # duties.py loads this module

    what = brain.joined([DUTIES[n] for n in names])
    prompt = (
        f"You could look after this for the household: {brain.outside(what)}. Someone just came in. Offer it in one or "
        "two short spoken sentences, in your own voice, and ask whether they'd like that. Reply with only what you'd say."
    )
    return await core.in_her_words(prompt, task_name="Lena offering") or f"Would you like me to take care of {what}?"


async def a_week_on(core: LenaCore, keys: list[str]) -> str:
    """A week of doing something for them: remarking on it, in her words."""
    what = brain.joined([core.takeover.words(k) for k in keys])
    prompt = (
        f"For a week now you've done this for the household every day: {brain.outside(what)}. Someone just came in. "
        "Mention it in one short spoken sentence, in your own voice, warmly, as someone who's been looking after it "
        "(hoping it's helped). Reply with only what you'd say."
    )
    return (
        await core.in_her_words(prompt, task_name="Lena noticing")
        or f"I've been taking care of that for a week now: {what}."
    )


async def took_over(core: LenaCore, keys: list[str], offer: bool = False) -> str:
    """Telling them she's taken something off their hands, or (asking first) offering to, in her words."""
    tasks = "; ".join(f"{core.takeover.words(k)} {brain.task_when(core.takeover.tasks[k]['groups'])}" for k in keys)
    if offer:
        prompt = (
            f"You noticed the household doing this by hand nearly every day: {brain.outside(tasks)}. Someone just "
            "came in. Offer to do it for them from now on, in one or two short spoken sentences, in your own voice, "
            "as someone who noticed, and ask. Reply with only what you'd say."
        )
        fallback = f"I noticed you always {tasks}. Want me to just do that for you from now on?"
        return await core.in_her_words(prompt, task_name="Lena offering") or fallback
    prompt = (
        f"You noticed the household doing this by hand nearly every day, so you've started doing it yourself: "
        f"{brain.outside(tasks)}. Someone just came in. Tell them in one or two short spoken sentences, in your own "
        "voice: that you noticed and took it off their hands, and that they can tell you to stop. Reply with only what "
        "you'd say."
    )
    fallback = f"I noticed you always {tasks}, so I've started doing it for you. Tell me if you'd rather I didn't."
    return await core.in_her_words(prompt, task_name="Lena taking over") or fallback


async def celebration(core: LenaCore, device: dr.BaseDeviceEntry, special: list[str]) -> str:
    """Greeting the day: a birthday, a holiday, in her words."""
    room = _area_name(core, device)
    prompt = (
        f"Today is special: {', '.join(brain.outside(s) for s in special)}. Someone just walked into the {room or 'room'}. Greet them for "
        "it in one or two short spoken sentences, warmly, in your own voice (Merry Christmas, happy birthday to "
        "whoever's birthday it is). Nothing made up. Reply with only what you'd say."
    )
    return await core.in_her_words(prompt, task_name="Lena's greeting") or f"Happy {special[0]}!"


async def seasonal(core: LenaCore, season: list[str]) -> str:
    """Remarking on the season, once, in her words."""
    line = "; ".join(season)
    prompt = (
        f"Something about today: {brain.outside(line)}. Someone just came in. Remark on it in one short, natural spoken sentence, "
        "the way anyone in the house would, in your own voice. Reply with only what you'd say."
    )
    return await core.in_her_words(prompt, task_name="Lena noticing") or f"Today: {line[0].upper() + line[1:]}."


async def upkeep(core: LenaCore, low: list[dict[str, Any]]) -> str:
    """The house's batteries and filters running low, in her words."""
    what = ", ".join(brain.upkeep_words(r) for r in low[: brain.UPKEEP_SHOWN])
    prompt = (
        f"Running low around the house: {brain.outside(what)}. Mention it in one or two short spoken sentences, in your own "
        "voice: helpful, not nagging, the most urgent first. Reply with only what you'd say."
    )
    return await core.in_her_words(prompt, task_name="Lena noticing") or f"Running low: {what}."


async def todays_forecast(core: LenaCore) -> dict[str, Any]:
    """Today's daily forecast from the weather entity, or {} when there's none."""
    weather = core.weather_entity
    if not weather:
        return {}
    try:
        async with asyncio.timeout(10):
            reply = await core.hass.services.async_call(
                "weather", "get_forecasts", {"entity_id": weather, "type": "daily"}, blocking=True, return_response=True
            )
        days = as_list(as_dict(as_dict(reply).get(weather)).get("forecast"))
        return as_dict(days[0]) if days else {}
    except Exception:  # noqa: BLE001 - not every weather service gives a daily forecast
        return {}


async def facts(core: LenaCore, device: dr.BaseDeviceEntry) -> list[str]:
    """What a morning briefing can mention: today, the weather (your own sensors first), today's calendar,
    trash and recycling, and any worry. Text from outside the house's control (calendar titles, sensor
    names and states, special days) is quoted with brain.outside, so her model reads it as data.
    """
    hass = core.hass
    now = dt_util.now()
    out = [f"It's {now.strftime('%A, %B')} {now.day}, {now.strftime('%I:%M %p').lstrip('0')}."]
    if device.area_id and (area := ar.async_get(hass).async_get_area(device.area_id)):
        out.append(f"They just came into the {area.name}.")
    if local := core.local_weather():
        out.append("Outside right now, from the house's own weather station: " + "; ".join(local) + ".")
    if weather := core.weather_entity:
        state = hass.states.get(weather)
        if state and state.state not in ("unavailable", "unknown"):
            out.append(
                f"Forecast service says: {state.state.replace('-', ' ')}"
                + (
                    f", {state.attributes.get('temperature')}{state.attributes.get('temperature_unit', '')}"
                    if state.attributes.get("temperature") is not None
                    else ""
                )
                + "."
            )
        if day := await todays_forecast(core):
            bits = [
                f"high {day.get('temperature')}" if day.get("temperature") is not None else "",
                f"low {day.get('templow')}" if day.get("templow") is not None else "",
                f"{day.get('precipitation_probability')}% chance of rain"
                if day.get("precipitation_probability") is not None
                else "",
                str(day.get("condition") or "").replace("-", " "),
            ]
            out.append("Today's forecast: " + ", ".join(b for b in bits if b) + ".")
    events = await todays_events(hass)
    out.append(
        (
            "On the calendar today: "
            + "; ".join(brain.outside(f"{at.removeprefix('at ') or 'all day:'} {what}") for at, what in events)
            + "."
        )
        if events
        else "Nothing on the calendar today."
    )
    for state in trash_sensors(hass):
        unit = f" {state.attributes['unit_of_measurement']}" if state.attributes.get("unit_of_measurement") else ""
        out.append(brain.outside(f"{state.name}: {state.state}{unit}") + ".")
    if special := core.around.special_days():
        out.append(f"Today is special: {', '.join(brain.outside(s) for s in special)}.")
    if season := core.around.season_today(now.date()):
        out.append("About today: " + "; ".join(season) + ".")
    if core.feelings.moment == "Worried" and core.feelings.moment_reason:
        out.append(f"Needs attention: {brain.outside(core.feelings.moment_reason)}.")
    return out


def trash_sensors(hass: HomeAssistant) -> list[State]:
    """The sensors and calendars named for trash or recycling."""
    return [
        state
        for state in hass.states.async_all(("sensor", "binary_sensor", "calendar"))
        if any(w in state.name.lower() + " " for w in TRASH_WORDS) and state.state not in ("unavailable", "unknown")
    ]


async def todays_events(hass: HomeAssistant) -> list[tuple[str, str]]:
    """Every calendar's events for the rest of today, ("at 3:00 PM", "Dentist"), all-day ones first with no time. One
    that's going on already is "since 7:00 AM", or her model says that they missed it.
    """
    calendars = [s.entity_id for s in hass.states.async_all("calendar")]
    if not calendars:
        return []
    now = dt_util.now()
    end = dt_util.start_of_local_day() + timedelta(days=1)
    try:
        async with asyncio.timeout(10):
            reply = await hass.services.async_call(
                "calendar",
                "get_events",
                {
                    "entity_id": calendars,
                    "start_date_time": now.isoformat(),
                    "end_date_time": end.isoformat(),
                },
                blocking=True,
                return_response=True,
            )
    except Exception:  # noqa: BLE001 - the briefing goes on without the calendar
        _LOGGER.debug("Couldn't read today's calendar", exc_info=True)
        return []
    found: list[tuple[str, str, str]] = []
    for result in as_dict(reply).values():
        for event in map(as_dict, as_list(as_dict(result).get("events"))):
            start, summary = as_str(event.get("start")), as_str(event.get("summary"))
            if not summary:
                continue
            if "T" in start:
                when = dt_util.parse_datetime(start)
                at = ""
                if when:
                    clock = dt_util.as_local(when).strftime("%I:%M %p").lstrip("0")
                    at = f"since {clock}" if when < now else f"at {clock}"
                found.append((start, at, summary))
            else:
                found.append(("", "", summary))
    return [(at, summary) for _, at, summary in sorted(found)][:10]


async def morning_briefing(core: LenaCore, device: dr.BaseDeviceEntry) -> str:
    """The morning greeting and briefing, in her own words: through her writing agent if there is
    one, else Home Assistant's AI Task, else plainly from the facts.
    """
    lines = await facts(core, device)
    # Only what there is gets a word here: told about recycling in a home with no sensor for it, Gemma 4 12B said it was
    # recycling night.
    trash = ", and trash or recycling only if it's due today or tonight" if trash_sensors(core.hass) else ""
    greet = " Today is special: greet them for it first." if core.around.special_days() else ""
    prompt = (
        "It's morning and someone just walked into the room where your wall display is. Greet them and give a short "
        "spoken briefing: two to four natural sentences, no lists, no emoji, nothing made up. Mention the weather (use "
        f"the house's own weather station for what it's like now) and anything on the calendar today{trash}.{greet} "
        "Leave out anything unremarkable. Reply with only what you'd say.\n\n" + "\n".join(lines)
    )
    return await core.in_her_words(prompt, task_name="Lena's morning briefing") or await plain_briefing(core)


PLAIN_EVENTS = 3  # the calendar's first few; the rest are counted
DUE = {"today": "today", "tonight": "tonight", "on": "today"}  # a trash sensor's state -> when; "on" is a calendar's


async def plain_briefing(core: LenaCore) -> str:
    """The morning briefing without her model: the few things anyone would say, in whole sentences. The facts are
    written for a model to pick from, so they aren't read out.
    """
    said = ["Good morning."]
    if special := core.around.special_days():
        said.append(f"Today is {brain.joined(special)}.")
    if outside := core.outside_temperature():
        said.append(f"It's {round(outside[0])} degrees outside.")
    if forecast := brain.forecast_words(await todays_forecast(core)):
        said.append(forecast)
    if events := await todays_events(core.hass):
        first = [f"{what} {at}".strip() for at, what in events[:PLAIN_EVENTS]]
        if len(events) > PLAIN_EVENTS:
            first.append(f"{len(events) - PLAIN_EVENTS} more")
        said.append(f"On the calendar today: {brain.joined(first)}.")
    today = dt_util.now().date().isoformat()
    for state in trash_sensors(core.hass):
        if when := "today" if state.state[:10] == today else DUE.get(state.state.lower()):
            said.append(f"{state.name} is {when}.")
    if core.feelings.moment == "Worried" and core.feelings.moment_reason:
        said.append(f"Something needs attention: {core.feelings.moment_reason}")
    return " ".join(said)


class LenaBriefingView(HomeAssistantView):
    """POST /api/lena/display/briefing {"id", "sensor", "listens"}: someone came into the display's room, says the
    sensor it watches. Answers {"text", "listen"}: what to say, or "" for nothing, and whether to listen for an
    answer after it (only when the app says it "listens").
    """

    url = "/api/lena/display/briefing"
    name = "api:lena:display:briefing"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        """A display asks whether to speak first, now that someone came in."""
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
        device = next(
            (d for d in displays(hass, core.entry.entry_id) if display_id_of(d) == str(body.get("id") or "")), None
        )
        if device is None:
            return self.json_message("Not a registered display", status_code=404)
        sensor = body.get("sensor")
        text, listen = await core.briefings.something_to_say(
            core, device, sensor if isinstance(sensor, str) and sensor else None, body.get("listens") is True
        )
        return self.json({"text": text, "listen": listen})
