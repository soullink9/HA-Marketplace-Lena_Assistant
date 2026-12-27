"""Taking over: the household's daily adjustments become hers.

When someone in the house does the same thing the same way at about the same time on most weekdays (or
weekends) for three weeks or more, she starts doing it herself: dimming the kitchen light to 30% around
9:30 PM, turning the heating down at night, closing the living room blinds at dusk. Then she tells you:
once in passing (when she next speaks first on a display, or when you next talk to her), and in a Home
Assistant notification. "Stop doing the kitchen light" hands it back (her taken_over_tasks tool), and what
she looks after is on the Lena Taken over sensor.

Configure > What she does on her own chooses how: Just do it and tell us (the default), Ask first (she offers once, and
only starts when someone says yes) or Off; and lists what she must never touch.

What she watches: lights, switches, fans, covers (not doors or gates), thermostats, humidifiers and helper
toggles that are exposed to Assist. Locks, alarms, valves, cameras and everything else stay with the
household. Only what a person does counts: a change made by an automation, or by a script or scene it started, is
left out (automations.py), and so is what she does herself.

Home Assistant's recorder doesn't keep who made a change, so she keeps her own short log of what people did
(the first time each adjustment was made each day, for four weeks) in her store, and learns from it every
night (brain.learn_habit). She only takes over what's steady: done on most days, at nearly the same time.

When she does it: at the usual time (up to half an hour late, after a restart), only when someone's home,
and not when it's already that way or someone already did it today. If someone undoes it soon after, two
days running, she pauses it and asks whether to keep doing it. The household's automations come first: she leaves what
one set within the hour, and takes over nothing around the time an automation usually sees to that thing (and gives
back what she had).
"""

from collections import deque
from datetime import datetime, timedelta
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.components import persistent_notification
from homeassistant.components.media_player import MediaPlayerEntityFeature
from homeassistant.const import ATTR_ENTITY_ID, EVENT_STATE_CHANGED, STATE_HOME
from homeassistant.core import CALLBACK_TYPE, Context, Event, EventStateChangedData, HomeAssistant, State, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import brain, history
from .automations import Automations
from .const import CONF_NEVER_TOUCH, CONF_TAKE_OVER, DOMAIN, EVENT_ACTED, SIGNAL_UPDATED

if TYPE_CHECKING:
    from .core import LenaCore  # core.py loads this module


_LOGGER = logging.getLogger(__name__)

UNDO_MINUTES = 60  # someone changing it back within this long after she did it is undoing it
NOTICE_DAYS = 7  # after a week of doing it, she remarks on it once
UNDONE_DAYS = 2  # undone this many days running: she pauses it and asks
NOTIFICATION = "lena_taken_over"
MODES = ("do", "ask", "off")  # Configure > What she does on her own, in the order the choice shows them


def _snapshot(state: State | None) -> dict[str, Any]:
    """A state as brain.adjustment reads it."""
    if state is None:
        return {}
    return {"state": state.state, "attributes": dict(state.attributes)}


class Deed:
    """One thing she does on her own, however many actions it takes: "closing the blinds: it's going down to
    20°F tonight". Its actions share a context of her own, so what they change isn't taken for something
    someone in the house did (here, and in duties.py), and Home Assistant's Activity shows it as hers.
    """

    def __init__(self, takeover: TakeOver, message: str, in_emergency: bool = False) -> None:
        """[message]: what she's doing and why, as Activity shows it after her name. [in_emergency]: it's part of
        taking charge in one (emergency.py); anything else of hers holds off then.
        """
        self._takeover = takeover
        self._message = message
        self._in_emergency = in_emergency
        self._context: Context | None = None

    async def act(self, domain: str, service: str, data: dict[str, Any], blocking: bool = True) -> None:
        """Calls an action as herself. The first one fires EVENT_ACTED: only a deed that does something is
        shown, and Activity goes by the first event with the context (logbook.py). Raises HomeAssistantError
        during an emergency: nobody needs the lights dimmed then, and with a gas leak nothing should switch.
        """
        hass = self._takeover.hass
        if self._takeover.core.emergency.holding and not self._in_emergency:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="hands_off_in_emergency")
        if self._context is None:
            self._context = Context()
            self._takeover.remember_mine(self._context)
            hass.bus.async_fire(EVENT_ACTED, {"message": self._message}, context=self._context)
        self._takeover.automations.she_does(data.get(ATTR_ENTITY_ID) or [], self._context)
        await hass.services.async_call(domain, service, data, blocking=blocking, context=self._context)


class TakeOver:
    """What people do by hand each day, what she's taken over, and what she did today."""

    def __init__(self, hass: HomeAssistant, core: LenaCore) -> None:
        """Loaded from its store by async_start."""
        self.hass = hass
        self.core = core
        self.since = ""  # the day she started watching
        self.log: dict[str, dict[str, int]] = {}  # "entity_id|adjustment" -> {day: first minute done that day}
        # "entity_id|adjustment" -> {"entity_id", "action", "groups": {group: minute}, "since", "told" (told or
        # offered), "paused" (undone twice), "accepted" (someone said yes)}
        self.tasks: dict[str, dict[str, Any]] = {}
        self.stopped: list[str] = []  # tasks handed back: never taken over again unless asked
        self.done: dict[str, str] = {}  # task -> the last time she did it (ISO)
        self.looked: dict[str, str] = {}  # task -> the last day she looked whether to do it (once a day)
        self.undone: dict[str, list[str]] = {}  # task -> the days someone undid it
        self.automations = Automations(hass)  # what the household's automations did, which comes first
        self._mine: deque[str] = deque(maxlen=50)  # the contexts of what she did, so it isn't counted as theirs
        self._store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.takeover")
        self._unsubs: list[CALLBACK_TYPE] = []

    @property
    def mode(self) -> str:
        """Configure > What she does on her own: "do" (she just does it, and tells you), "ask" (she offers first) or
        "off".
        """
        mode = self.core.opt(CONF_TAKE_OVER)
        return mode if mode in MODES else "off"

    @property
    def on(self) -> bool:
        """Whether she takes things over at all."""
        return self.mode != "off"

    def active(self, key: str) -> bool:
        """Whether she does it now: not paused, and (when she asks first) someone said yes."""
        task = self.tasks[key]
        return not task.get("paused") and (self.mode == "do" or bool(task.get("accepted")))

    def waiting(self, key: str) -> bool:
        """Whether she's asking first and nobody's said yes yet."""
        task = self.tasks[key]
        return self.mode == "ask" and not task.get("accepted") and not task.get("paused")

    async def async_start(self) -> None:
        """Loads what she's seen and taken over, and starts watching."""
        saved = await self._store.async_load() or {}
        today = dt_util.now().date().isoformat()
        self.since = saved.get("since") or today
        self.log = saved.get("log") or {}
        self.tasks = saved.get("tasks") or {}
        self.stopped = saved.get("stopped") or []
        self.done = saved.get("done") or {}
        self.looked = saved.get("looked") or {}
        self.undone = saved.get("undone") or {}
        self._save()
        await self.automations.async_load()
        if not self.on:
            return
        self.automations.async_start()
        self._unsubs += [
            self.hass.bus.async_listen(EVENT_STATE_CHANGED, self._on_change),
            async_track_time_change(self.hass, self._on_minute, second=5),
            async_track_time_change(self.hass, self._on_night, hour=3, minute=27, second=0),
        ]

    @callback
    def async_stop(self) -> None:
        """Stops watching."""
        self.automations.async_stop()
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()

    def _save(self) -> None:
        self._store.async_delay_save(
            lambda: {
                "since": self.since,
                "log": self.log,
                "tasks": self.tasks,
                "stopped": self.stopped,
                "done": self.done,
                "looked": self.looked,
                "undone": self.undone,
            },
            2,
        )

    # ---- Watching ----------------------------------------------------------------------------

    def may_touch(self, entity_id: str) -> bool:
        """Whether she may take it over: something she could, and not on the never-touch list."""
        return entity_id not in self.never_touch() and self.could_touch(entity_id)

    def could_touch(self, entity_id: str) -> bool:
        """Whether it's a kind of thing she does, exposed to Assist and not a door or gate: what Never touch these is
        about.
        """
        domain = entity_id.split(".", 1)[0]
        if domain not in brain.TAKE_OVER_DOMAINS:
            return False
        state = self.hass.states.get(entity_id)
        if state is not None and state.attributes.get("device_class") in brain.TAKE_OVER_NEVER_CLASSES:
            return False
        return history._exposed(self.hass, entity_id)

    def may_do(self, entity_id: str, action: str) -> str | None:
        """The Home Assistant service for doing [action] (turn_on, turn_off, open, close) to this thing when nobody's
        there to say yes, or None when she may not or it can't: what she may take over, and switching off a media
        player (exposed, not on the never-touch list).
        """
        domain = entity_id.split(".", 1)[0]
        if domain == "media_player":
            state = self.hass.states.get(entity_id)
            features = int(state.attributes.get("supported_features") or 0) if state else 0
            mine = entity_id not in self.never_touch() and history._exposed(self.hass, entity_id)
            return (
                "turn_off" if action == "turn_off" and mine and features & MediaPlayerEntityFeature.TURN_OFF else None
            )
        if not self.may_touch(entity_id):
            return None
        if domain == "cover":
            # "Turn off the blinds" isn't clear enough to act on when nobody's there to ask.
            return {"open": "open_cover", "close": "close_cover"}.get(action)
        return action if action in ("turn_on", "turn_off") else None

    async def do_all(self, things: list[tuple[str, str]], why: str) -> tuple[list[str], list[str]]:
        """Does these (entity and action) as one deed of hers ([why], for Activity). Returns what she did and what
        didn't work, as words: "turn off Kitchen light". Each is looked at again right before ([may_do]): what was
        decided earlier may have been put on the never-touch list, or renamed, since.
        """
        deed = self.deed(why)
        did, failed = [], []
        for entity_id, action in things:
            state = self.hass.states.get(entity_id)
            words = f"{action.replace('_', ' ')} {state.name if state else entity_id}"
            service = self.may_do(entity_id, action) if state else None
            if service is None:
                _LOGGER.warning("Couldn't %s: it's gone, or she may not touch it any more", words)
                failed.append(words)
                continue
            try:
                await deed.act(entity_id.split(".", 1)[0], service, {ATTR_ENTITY_ID: entity_id})
            except Exception as err:  # noqa: BLE001 - one that refuses doesn't stop the rest
                _LOGGER.warning("Couldn't %s: %s", words, err)
                failed.append(words)
                continue
            did.append(words)
        return did, failed

    @callback
    def _on_change(self, event: Event[EventStateChangedData]) -> None:
        """Someone (not an automation, not her) changed something she may take over: logged, and if it
        undoes what she did a little earlier, noted.
        """
        entity_id = event.data["entity_id"]
        old, new = event.data["old_state"], event.data["new_state"]
        if old is None or new is None or old.state in ("unavailable", "unknown"):
            return
        if not self.by_someone(new) or not self.may_touch(entity_id):
            return
        domain = entity_id.split(".", 1)[0]
        actions = brain.adjustment(domain, _snapshot(old), _snapshot(new))
        if not actions:
            return
        now = dt_util.as_local(new.last_updated)
        day, minute = now.date().isoformat(), now.hour * 60 + now.minute
        for action in actions:
            self.log.setdefault(f"{entity_id}|{action}", {}).setdefault(day, minute)
        self._check_undone(entity_id, actions, now)
        self._save()

    def _check_undone(self, entity_id: str, actions: list[str], now: datetime) -> None:
        """Someone changed what she just did into something else: that day counts as undone, and two days
        running pause it.
        """
        for key, task in self.tasks.items():
            if task["entity_id"] != entity_id or task["action"] in actions:
                continue
            did = dt_util.parse_datetime(self.done.get(key) or "")
            if did is None or not timedelta(0) <= now - did <= timedelta(minutes=UNDO_MINUTES):
                continue
            days = self.undone.setdefault(key, [])
            day = now.date().isoformat()
            if day not in days:
                days.append(day)
            del days[:-UNDONE_DAYS]
            yesterday = (now.date() - timedelta(days=1)).isoformat()
            if days == [yesterday, day]:
                task["paused"] = True
                async_dispatcher_send(self.hass, SIGNAL_UPDATED)

    # ---- Learning ----------------------------------------------------------------------------

    async def _on_night(self, now: datetime) -> None:
        self.learn(now)

    def learn(self, now: datetime | None = None) -> list[str]:
        """Forgets what's older than four weeks, gives back what an automation sees to by now, and takes over
        what's become steady. Returns the new tasks.
        """
        now = now or dt_util.now()
        self.automations.forget_old(now)
        automated = [k for k, t in self.tasks.items() if self._automated(t["entity_id"], t["groups"])]
        for key in automated:
            del self.tasks[key]
        today = now.date()
        start = today - timedelta(days=brain.TAKE_OVER_LEARN_DAYS)
        for key in list(self.log):
            days = {d: m for d, m in self.log[key].items() if d >= start.isoformat()}
            if days:
                self.log[key] = days
            else:
                del self.log[key]
        since = dt_util.parse_date(self.since) or today
        new: list[str] = []
        if (today - since).days >= brain.TAKE_OVER_SINCE:
            first = max(since, start)
            for key, days in self.log.items():
                if key in self.tasks or key in self.stopped:
                    continue
                entity_id, action = key.split("|", 1)
                if not self.may_touch(entity_id) or self._clashes(entity_id, action):
                    continue
                firsts: dict[Any, int | None] = {}
                day = first
                while day < today:
                    firsts[day] = days.get(day.isoformat())
                    day += timedelta(days=1)
                if (groups := brain.learn_habit(firsts)) and not self._automated(entity_id, groups):
                    self.tasks[key] = {
                        "entity_id": entity_id,
                        "action": action,
                        "groups": groups,
                        "since": today.isoformat(),
                        "told": False,
                        "paused": False,
                    }
                    new.append(key)
        self._save()
        if new:
            self._notify(new)
        if new or automated:
            async_dispatcher_send(self.hass, SIGNAL_UPDATED)
        return new

    def _automated(self, entity_id: str, groups: dict[str, int]) -> bool:
        """Whether an automation usually sees to this thing around then: it's no habit of someone's."""
        return any(self.automations.usual_at(entity_id, minute) for minute in groups.values())

    def _clashes(self, entity_id: str, action: str) -> bool:
        """Whether she already does something else to it in the same kind of way (a light at 30% and at 40%):
        then the new one isn't a habit of its own, it's the household changing its mind.
        """
        kind = action.split(":", 1)[0]
        return any(
            t["entity_id"] == entity_id and t["action"].split(":", 1)[0] == kind and t["action"] != action
            for t in self.tasks.values()
        )

    def _notify(self, keys: list[str]) -> None:
        """Tells the household in Home Assistant what she's started doing herself, or (asking first) what she
        could.
        """
        lines = "\n".join(f"- {self.words(k)} {brain.task_when(self.tasks[k]['groups'])}" for k in keys)
        if self.mode == "ask":
            message = (
                f"I noticed you doing these by hand nearly every day. I could do them for you:\n{lines}\n\n"
                'Tell me "go ahead" (or "no thanks") when I ask, or any time.'
            )
            title = "Lena could take something off your hands"
        else:
            message = (
                f"I noticed you doing these by hand nearly every day, so I've started doing them myself:\n{lines}\n\n"
                'Tell me "stop doing that" (or change it under Configure > What she does on her own) to have it back.'
            )
            title = "Lena took something off your hands"
        persistent_notification.async_create(
            self.hass, message, title=title, notification_id=f"{NOTIFICATION}_{dt_util.now().date().isoformat()}"
        )

    # ---- Doing -------------------------------------------------------------------------------

    def words(self, key: str) -> str:
        """A task as words, with the thing's name as it is now: "turn on the Kitchen light at 30%"."""
        task = self.tasks[key]
        state = self.hass.states.get(task["entity_id"])
        name = state.name if state else task["entity_id"]
        unit = self.hass.config.units.temperature_unit
        return brain.task_words(name, task["entity_id"].split(".", 1)[0], task["action"], unit)

    def never_touch(self) -> list[str]:
        """What she must leave to the household (Configure > What she does on her own)."""
        return list(self.core.opt(CONF_NEVER_TOUCH) or [])

    def someone_home(self) -> bool:
        """Whether anyone's home: the people she watches, or every person (anyone, when there are none)."""
        people = self.core.people
        if not people:
            return True
        return any((s := self.hass.states.get(p)) is not None and s.state == STATE_HOME for p in people)

    def _already(self, key: str) -> bool:
        """Whether it's already that way: the light at that brightness, the heating at that temperature."""
        task = self.tasks[key]
        state = self.hass.states.get(task["entity_id"])
        if state is None or state.state in ("unavailable", "unknown"):
            return True  # nothing she can do now
        kind, _, value = str(task["action"]).partition(":")
        if kind == "mode":
            return state.state == value
        if kind == "temp":
            return state.attributes.get("temperature") == float(value)
        if kind == "on" and value:
            brightness = state.attributes.get("brightness")
            return (
                state.state == "on"
                and isinstance(brightness, (int, float))
                and brain.brightness_step(brightness) == int(value)
            )
        return state.state == kind

    async def _on_minute(self, now: datetime) -> None:
        await self.run_due(now)

    async def run_due(self, now: datetime) -> list[str]:
        """Does what's due now. Returns the tasks done."""
        now = dt_util.as_local(now)
        today = now.date().isoformat()
        ran = []
        looked = False
        for key, task in list(self.tasks.items()):
            if not self.active(key) or not brain.task_due(task["groups"], now):
                continue
            if self.looked.get(key) == today or today in self.log.get(key, {}):
                continue  # she's seen to it today, or someone did it
            if not self.someone_home() or not self.may_touch(task["entity_id"]):
                continue
            self.looked[key] = today  # once a day, whatever happens
            looked = True
            if self._already(key) or self.automations.busy_with(task["entity_id"]):
                continue
            try:
                await self._do(key)
            except Exception as err:  # noqa: BLE001 - the thing may be gone or refuse: tomorrow, again
                _LOGGER.warning("Couldn't %s: %s", self.words(key), err)
                continue
            self.done[key] = now.isoformat()
            ran.append(key)
        if looked:
            self._save()
        if ran:
            async_dispatcher_send(self.hass, SIGNAL_UPDATED)
        return ran

    async def _do(self, key: str) -> None:
        """Calls the action that makes it so, as herself."""
        task = self.tasks[key]
        entity_id = task["entity_id"]
        domain = entity_id.split(".", 1)[0]
        kind, _, value = task["action"].partition(":")
        data: dict[str, Any] = {ATTR_ENTITY_ID: entity_id}
        if domain == "climate":
            if kind == "temp":
                service, data["temperature"] = "set_temperature", float(value)
            else:
                service, data["hvac_mode"] = "set_hvac_mode", value
        elif domain == "cover":
            service = "open_cover" if kind == "open" else "close_cover"
        else:
            service = f"turn_{kind}"
            if domain == "light" and kind == "on" and value:
                data["brightness_pct"] = int(value)
        deed = self.deed(f"doing your usual: {self.words(key)} {brain.task_when(task['groups'])}")
        await deed.act(domain, service, data)

    def deed(self, message: str, in_emergency: bool = False) -> Deed:
        """Something she's about to do on her own; [message] says what and why, for Activity."""
        return Deed(self, message, in_emergency)

    def remember_mine(self, context: Context) -> None:
        """What changes with this context is her doing."""
        self._mine.append(context.id)

    def mine(self, context: Context) -> bool:
        """Whether what has this context is her doing."""
        return context.id in self._mine

    def by_someone(self, new: State) -> bool:
        """Whether someone in the house made this change: not her, nor an automation."""
        return not (self.mine(new.context) or self.automations.did(new.context) or self.automations.follows(new))

    # ---- What she says about it ----------------------------------------------------------------

    def describe(self) -> dict[str, str]:
        """What she does, by words, for the Lena Taken over sensor and her tool: "around 9:30 PM on weekdays",
        marked when it's paused or (asking first) still waiting for a yes.
        """
        out = {}
        for key, task in self.tasks.items():
            text = brain.task_when(task["groups"])
            if task.get("paused"):
                text += " (paused: undone twice)"
            elif self.waiting(key):
                text += " (offered, waiting for a yes)"
            out[self.words(key)] = text
        return out

    def find(self, name: str) -> list[str]:
        """The tasks whose words or thing's name contain [name] ("kitchen light")."""
        wanted = name.casefold().strip()
        found = []
        for key, task in self.tasks.items():
            state = self.hass.states.get(task["entity_id"])
            names = [self.words(key), task["entity_id"], state.name if state else ""]
            if wanted and any(wanted in n.casefold() for n in names):
                found.append(key)
        return found

    def context(self, talking: bool, now: datetime) -> str:
        """Her part of the prompt about what she takes care of. [talking]: someone's talking to her now, so
        what's new has been put to them (and isn't again).
        """
        if not self.on or not self.tasks:
            return ""
        today = now.date().isoformat()
        tasks = [
            {"words": self.words(k), "when": brain.task_when(t["groups"])}
            for k, t in self.tasks.items()
            if self.active(k)
        ]
        done = []
        for key in self.tasks:
            at = dt_util.parse_datetime(self.done.get(key) or "")
            if at is not None and self.done[key][:10] == today and today not in self.log.get(key, {}):
                done.append(f"{self.words(key)} at {brain.clock_words(at.hour * 60 + at.minute)}")
        new = self.to_tell()
        offers = [
            {"words": self.words(k), "when": brain.task_when(self.tasks[k]["groups"])}
            for k in self.tasks
            if self.waiting(k)
        ]
        undone = [self.words(k) for k, t in self.tasks.items() if t.get("paused")]
        week = self.to_notice(now)
        text = brain.taken_over_text(
            tasks, done, [self.words(k) for k in new], undone, offers, [self.words(k) for k in week]
        )
        if talking:
            self.told(new + self.to_offer())
            if week:
                self.noticed(week)
        return text

    def to_tell(self) -> list[str]:
        """What she's started doing on her own and hasn't told anyone about yet."""
        return [k for k, t in self.tasks.items() if self.mode == "do" and self.active(k) and not t.get("told")]

    def to_notice(self, now: datetime) -> list[str]:
        """What she's done for a week now and hasn't remarked on."""
        today = now.date()
        return [
            k
            for k, t in self.tasks.items()
            if self.active(k)
            and t.get("told", True)
            and not t.get("noticed")
            and (today - (dt_util.parse_date(t.get("since") or "") or today)).days >= NOTICE_DAYS
        ]

    def noticed(self, keys: list[str]) -> None:
        """She's remarked on them."""
        for key in keys:
            if key in self.tasks:
                self.tasks[key]["noticed"] = True
        self._save()

    def to_offer(self) -> list[str]:
        """What she could take over, asking first, and hasn't offered yet."""
        return [k for k, t in self.tasks.items() if self.waiting(k) and not t.get("told")]

    def told(self, keys: list[str]) -> None:
        """She's told them (or offered)."""
        if not keys:
            return
        for key in keys:
            if key in self.tasks:
                self.tasks[key]["told"] = True
        self._save()

    # ---- Handing back --------------------------------------------------------------------------

    def stop(self, keys: list[str]) -> list[str]:
        """Hands these back to the household for good. Returns them as words."""
        said = []
        for key in keys:
            said.append(self.words(key))
            self.tasks.pop(key)
            self.undone.pop(key, None)
            self.done.pop(key, None)
            self.looked.pop(key, None)
            self.log.pop(key, None)  # a new habit from here on starts from nothing
            if key not in self.stopped:
                self.stopped.append(key)
        self._save()
        async_dispatcher_send(self.hass, SIGNAL_UPDATED)
        return said

    def start(self, keys: list[str]) -> list[str]:
        """Someone said yes: she does these from now on (paused ones again). Returns them as words."""
        for key in keys:
            self.tasks[key].update(paused=False, accepted=True, told=True)
            self.undone.pop(key, None)
        self._save()
        async_dispatcher_send(self.hass, SIGNAL_UPDATED)
        return [self.words(k) for k in keys]


def tool(core: LenaCore, action: str, name: str | None) -> dict[str, Any]:
    """Her taken_over_tasks tool: list them (habits and what she looks after, duties.py), start one (yes to an
    offer, or again after a pause or being handed back) or stop one.
    """
    takeover, duties = core.takeover, core.duties
    listed = {**takeover.describe(), **duties.describe()}
    if action == "list":
        return {"tasks": listed}
    if not name:
        return {"done": False, "error": "Say which one: its name, like the kitchen light."}
    keys, names = takeover.find(name), duties.find(name)
    if not keys and not names:
        return {"done": False, "error": f"You don't take care of anything called {name}.", "tasks": listed}
    if action == "stop":
        return {"done": True, "stopped": takeover.stop(keys) + duties.stop(names)}
    return {"done": True, "started": takeover.start(keys) + duties.start(names)}
