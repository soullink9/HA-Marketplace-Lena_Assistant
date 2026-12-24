"""Taking charge in an emergency: smoke, gas, carbon monoxide, a water leak, or someone calling for help.

She's an extra on top of real alarms, never a replacement: she needs Home Assistant, the network and power, and a
smoke detector needs none of them. She can't call emergency services, and says so.

What happens, at once and without the language model (every word here is written in advance, so it works with the
llama.cpp server down, and nothing waits for it):

- **Every room**: each wall display fills its screen with what's wrong, where and what to do, and says it at full
  volume (the "emergency" part of its sync, hub.py); other voice satellites and the speakers chosen in Configure say
  it too. This goes to every room, bedrooms at night and rooms where nobody's seen included, whatever Do not disturb
  says: the rule that she never talks to an empty room is about conversation.
- **The way out**: the lights go to full. Not for a gas leak: a switch can spark, so then nothing is switched at all.
- **Quiet**: what's playing pauses, so she's heard.
- **The phones** chosen for alerts get a critical notification, which rings through silent mode, with buttons to
  answer; Android phones also say it aloud. She can't make a phone call: "calling" is this, again and again.

Then she does it again, every ROUND_SECONDS at first and less often later (_wait), until someone answers. Someone in
the house (on a display, by voice, or on their phone while they're home) answers for the rooms and the phones; someone
who's out answers only for the phones, so nobody at home sleeps through it because of a tap at work. "We need help"
turns it into a call for help. "False alarm" ends it and puts the lights back. When every sensor has been clear for
SETTLE_SECONDS, she says so and it's over; a sensor that's unavailable (it may have burned) isn't clear.

Nobody has to choose the sensors: every smoke, gas, carbon monoxide and water leak sensor in the home is one of hers,
by the type it has in Home Assistant (kind_of). Configure is for the ones that only say so with their name.

While it lasts nothing else of hers happens: what she does on her own holds off (takeover.Deed), and she doesn't
start about anything else (briefing.py). She never touches locks, doors or the garage, here neither. An automation of
your own can, on the lena_emergency event.

The one valve she touches is the water shut-off chosen in Configure, if there is one: a real leak closes it
(_shut_water), and she looks whether it did. Not with smoke or gas about, when the water may be a sprinkler's or the
fire department's, and a motor may spark. She never opens it again: only someone who has seen the leak can tell.

It's kept in a store, so a restart in the middle of one goes on calling. A rehearsal (lena.rehearse_emergency) does all
of it for real, saying each time that it's only a rehearsal, ends by itself, and reports which rooms and phones it
reached.
"""

import asyncio
from collections.abc import Awaitable
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
import logging
import re
from typing import TYPE_CHECKING, Any
import uuid

from homeassistant.components import assist_pipeline, persistent_notification
from homeassistant.components.media_player import MediaPlayerEntityFeature
from homeassistant.const import ATTR_RESTORED, STATE_HOME, STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import CALLBACK_TYPE, Event, EventStateChangedData, HomeAssistant, State, callback
from homeassistant.helpers import area_registry as ar, entity_registry as er
from homeassistant.helpers.event import TrackStates, async_call_later, async_track_state_change_filtered
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util, slugify

from . import brain, calls, history, seeing
from .asks import EVENT_ACTION
from .const import (
    CONF_EMERGENCIES,
    CONF_EMERGENCY_SENSORS,
    CONF_EMERGENCY_SPEAKERS,
    CONF_EMERGENCY_VALVES,
    CONF_FEELING_VOICE,
    DOMAIN,
    EVENT_EMERGENCY,
    OPEN_LENA,
)
from .displays import displays
from .hub import find_area
from .takeover import Deed

if TYPE_CHECKING:
    from .core import LenaCore  # core.py loads this module


_LOGGER = logging.getLogger(__name__)

# The most dangerous first: with several at once, the first one's advice is what everyone hears.
KINDS = ("gas", "smoke", "carbon_monoxide", "help", "water")
# Which binary sensors are which, by device class.
CLASSES = {"gas": "gas", "smoke": "smoke", "carbon_monoxide": "carbon_monoxide", "moisture": "water"}
# A sensor chosen in Configure that has no such class, by the words in its name (UniFi Protect's "Smoke alarm
# detected", a camera hearing the alarm, has none).
NAME_WORDS = {
    "carbon_monoxide": ("carbon monoxide", "co alarm", "co detected"),
    "smoke": ("smoke", "fire"),
    "gas": ("gas",),
    "water": ("leak", "water", "flood", "moisture"),
}

# Home Assistant's type for a leak sensor is moisture, which a rain sensor or a plant's soil has too. Wet is what those
# are for, so one of these in a name means it's only hers when it's chosen in Configure.
WET_WORDS = re.compile(r"\b(rain\w*|soil|plants?|garden|lawn|irrigation|sprinklers?)\b")
LEAK_WORDS = re.compile(r"\b(leak\w*|flood\w*)\b")

ROUND_SECONDS = 30
SETTLE_SECONDS = 60  # clear for this long before it's over: detectors come and go, and a camera hears one in beeps
HELP_MINUTES = 30  # a call for help that was answered ends by itself after this long
HOLD_MINUTES = 60  # she leaves the house alone for this long once it's answered (as long as it takes for gas)
REHEARSAL_ROUNDS = 2
REHEARSAL_SECONDS = 75
REHEARSAL_ENDS_SECONDS = 5  # after everyone has answered
VALVE_SECONDS = 45  # how long a water valve gets to close before she says that the water may still be on
SPEAKER_VOLUME = 0.8  # the speakers chosen for it: loud, but some are far louder than a tablet at full
TAG = "lena-emergency"  # her emergency notification, so each one takes the place of the last
REPORT = "lena_rehearsal"
ANSWER = "LENA_EMERGENCY_"  # the phones' buttons: this, the answer, and the emergency's id

NOT_SHOWING = "isn't showing Lena right now, so it can't say it"

OKAY, NEED_HELP, FALSE_ALARM = "okay", "need_help", "false_alarm"
QUIET_ROOMS = "quiet_rooms"  # on the phones of whoever's out, once one of them has answered
ANSWERED_OUT = {QUIET_ROOMS: "Quiet the rooms", FALSE_ALARM: "False alarm"}
ANSWERS = (OKAY, NEED_HELP, FALSE_ALARM)

# What's wrong, as a title, and as a sentence with its place ("in the Kitchen", or the sensor's name).
TITLES = {
    "gas": "Gas leak",
    "smoke": "Smoke alarm",
    "carbon_monoxide": "Carbon monoxide",
    "help": "Call for help",
    "water": "Water leak",
}
# What to do, said in the rooms. None of these has a word that counts as an answer (understood), since every display
# may hear the others say it.
ADVICE = {
    "gas": (
        "Don't touch any switches and don't light anything. Get everyone outside now, and call the gas company or the "
        "fire department from out there."
    ),
    "smoke": (
        "Get everyone outside now. Stay low, close doors behind you, and call the fire department from out there."
    ),
    "carbon_monoxide": (
        "You can't see it or smell it. Get everyone outside into fresh air now, and call the fire department from out "
        "there."
    ),
    "help": "If you can hear this, go to them now.",
    "water": "Shut the water off if you can, and keep away from anything electric that's wet.",
}
# Instead of the water advice, once she has the shut-off in hand herself, and what she says about it (_water).
STAY_DRY = "Keep away from anything electric that's wet."
SHUTTING, SHUT, FAILED = "shutting", "shut", "failed"
WATER = {
    SHUTTING: "I'm shutting the water off.",
    SHUT: "The water is off.",
    FAILED: "I tried to shut the water off, but it may still be on.",
}
WATER_REHEARSED = "In a real leak I'd shut the water off now."
OPEN_IT_YOURSELF = " The water is still off. Open it again when you know it's dry."
QUESTION = "How is everyone?"
CANNOT_CALL = "I can't call emergency services myself. If you need them, someone has to call."

# What someone says to her that's a call for help, whole (words). Anything longer is up to her model and her tool.
CALLS = {
    "help",
    "help me",
    "help help",
    "help help help",
    "please help me",
    "somebody help",
    "somebody help me",
    "someone help",
    "someone help me",
    "call for help",
    "get help",
    "send help",
    "we need help",
    "i need help now",
    "emergency",
    "its an emergency",
    "this is an emergency",
    "ive fallen",
    "i fell and i cant get up",
    "ive fallen and i cant get up",
    "i cant get up",
    "i cant breathe",
    "call an ambulance",
    "call the fire department",
    "call the police",
    "call 911",
    "call 999",
    "call 112",
    "fire",
    "theres a fire",
    "the house is on fire",
}
# During an emergency, whole answers without a word that understood() goes by.
WHOLE = {
    "stop": OKAY,
    "stop it": OKAY,
    "be quiet": OKAY,
    "im coming": OKAY,
    "im on my way": OKAY,
    "on my way": OKAY,
    "ive got it": OKAY,
    "i got it": OKAY,
    "all good": OKAY,
    "were good": OKAY,
    "its nothing": FALSE_ALARM,
    "stop the alarm": FALSE_ALARM,
}
LONGEST_ANSWER = 12  # words; more than this is talk, not an answer


def words(text: str) -> str:
    """What was said, plain: "We're OK, Lena!" is "were okay"."""
    plain = re.sub(r"[^a-z0-9 ]", "", text.lower().replace("’", "'").replace("'", "").replace("-", " "))
    plain = re.sub(r"\bwe are\b", "were", plain)
    plain = re.sub(r"\bi am\b", "im", plain)
    plain = re.sub(r"\b(ok|o k|all right|alright)\b", "okay", plain)
    said = [w for w in plain.split() if w not in ("lena", "hey")]
    return " ".join(said)


def understood(text: str) -> str | None:
    """The answer in what someone said during an emergency (okay, need_help or false_alarm), or None when it isn't
    clearly one. When in doubt it's none: she goes on calling, which is the safe mistake.
    """
    said = words(text)
    if said in WHOLE:
        return WHOLE[said]
    heard = said.split()
    if not heard or len(heard) > LONGEST_ANSWER:
        return None
    if "false alarm" in said:
        return None if {"not", "isnt"} & set(heard) else FALSE_ALARM
    negated = {"not", "isnt", "arent", "dont", "doesnt", "never", "nobody", "nobodys", "noone", "noones", "cant"} & set(
        heard
    )
    if "help" in heard:
        # "Don't need help" is an answer; "I can't, help" is not one to be clever about.
        return OKAY if re.search(r"\b(dont|doesnt|no one|noone|nobody) needs? (any )?help\b", said) else NEED_HELP
    if {"hurt", "stuck", "trapped"} & set(heard):
        return OKAY if negated or "no one" in said else NEED_HELP
    # Not "okay" by itself: speech-to-text hears that in noise, and it would stop the calling.
    if {"okay", "fine", "safe"} & set(heard) and len(heard) > 1:
        if re.search(r"\b(is|are) (everyone|everybody|anyone|you|they|it|that)\b", said):
            return None  # a question
        return NEED_HELP if negated else OKAY
    return None


def is_call(text: str) -> bool:
    """Whether someone's calling for help, in so many words."""
    return words(text) in CALLS


@dataclass
class Incident:
    """One emergency, from the first sign until it's over."""

    id: str
    started: str  # ISO
    on: dict[str, dict[str, str]] = field(default_factory=dict)  # sensor -> {"kind", "where"}: detecting now
    seen: dict[str, dict[str, str]] = field(default_factory=dict)  # every one there's been, for the all-clear
    help: dict[str, str] | None = None  # someone's calling for help: {"who", "where", "device"}
    rehearsal: bool = False
    wanted_help: bool = False  # in a rehearsal, someone said they need help: the second time it's meant
    after_rehearsal: bool = False  # a real one that came in the middle of a rehearsal: she says it's real
    round: int = 0
    rooms_answered: str = ""  # who answered in the house ("someone in the Kitchen")
    phones_answered: str = ""  # who answered for the phones
    answered_at: str = ""
    false_alarm: bool = False  # over, but a sensor's still on: it doesn't start again until that has been clear
    lights: dict[str, float | None] = field(default_factory=dict)  # light -> its brightness before, None: it was off
    paused: list[str] = field(default_factory=list)  # the players she paused
    volumes: dict[str, float] = field(default_factory=dict)  # speaker -> its volume before
    water: str = ""  # how shutting it off goes (SHUTTING, SHUT, FAILED); "": she hasn't

    @property
    def kinds(self) -> list[str]:
        """What it is, the most dangerous first."""
        now = {s["kind"] for s in (self.on or self.seen).values()} | ({"help"} if self.help else set())
        return [k for k in KINDS if k in now]

    @property
    def calling(self) -> bool:
        """Whether she's still calling anyone."""
        return not self.false_alarm and not (self.rooms_answered and self.phones_answered)


def wet_anyway(name: str) -> bool:
    """Whether water at a sensor with this [name] (in lower case) is nothing unusual: rain, a plant's soil."""
    return bool(WET_WORDS.search(name)) and not LEAK_WORDS.search(name)


class Emergency:
    """Watches for emergencies and takes charge of one."""

    def __init__(self, hass: HomeAssistant, core: LenaCore) -> None:
        """Loaded from its store by async_start."""
        self.hass = hass
        self.core = core
        self.incident: Incident | None = None
        self.reached: dict[str, int] = {}  # display -> the last round it took
        self.phoned: set[str] = set()  # the phones that took a notification
        # Sensors that were on already when she first saw them: something she can't tell (it may have been so for
        # weeks), so they only count once they've been clear. The ones she has seen before are in _known.
        self._unseen: set[str] = set()
        self._known: set[str] = set()
        self._watched: set[str] = set()  # the ones that are hers, also while one can't say what it is
        self._store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.emergency")
        self._unsubs: list[CALLBACK_TYPE] = []
        self._timers: dict[str, CALLBACK_TYPE] = {}
        self._deeds: dict[str, Deed] = {}  # what she's doing now, one line each in Home Assistant's Activity

    # ---- Settings ----------------------------------------------------------------------------

    @property
    def on(self) -> bool:
        """Configure > Emergencies > Take charge in an emergency."""
        return bool(self.core.opt(CONF_EMERGENCIES))

    def kind_of(self, entity_id: str, chosen: bool) -> str | None:
        """What a sensor being on means, or None when it's no emergency sensor. One [chosen] for it in Configure may
        say so with its name alone; any other has to be of the right class. A diagnostic entity is never one: "Smoke
        detection" there says that a camera's setting is on, not that there's smoke.
        """
        entry = er.async_get(self.hass).async_get(entity_id)
        if not entity_id.startswith("binary_sensor.") or (entry is not None and entry.entity_category is not None):
            return None
        state = self.hass.states.get(entity_id)
        device_class = state.attributes.get("device_class") if state else None
        if device_class is None and entry is not None:
            device_class = entry.device_class or entry.original_device_class
        name = f"{state.name if state else ''} {entity_id.replace('.', ' ').replace('_', ' ')}".lower()
        if device_class in CLASSES and (chosen or CLASSES[device_class] != "water" or not wet_anyway(name)):
            return CLASSES[device_class]
        if not chosen:
            return None
        return next((kind for kind, said in NAME_WORDS.items() if any(w in name for w in said)), None)

    def sensors(self) -> dict[str, str]:
        """The sensors she watches and what each one means: every smoke, gas, carbon monoxide and water leak sensor in
        the home, and those chosen in Configure.
        """
        return {
            entity_id: kind
            for entity_id in dict.fromkeys(
                [*self._chosen_sensors(), *self.hass.states.async_entity_ids("binary_sensor")]
            )
            if (kind := self._hers(entity_id))
        }

    def _chosen_sensors(self) -> list[str]:
        return list(self.core.opt(CONF_EMERGENCY_SENSORS) or [])

    def _hers(self, entity_id: str) -> str | None:
        """What it means when this sensor is on, or None when it isn't one of hers."""
        return self.kind_of(entity_id, entity_id in self._chosen_sensors())

    def covers(self, entity_id: str) -> bool:
        """Whether a worry is hers to take charge of, so the usual two minutes' wait and alert aren't needed."""
        return self.on and (entity_id in self._watched or self._hers(entity_id) is not None)

    # ---- Starting and stopping ---------------------------------------------------------------

    async def async_start(self) -> None:
        """Loads an emergency a restart interrupted, and starts watching the sensors."""
        saved = await self._store.async_load() or {}
        if not self.on:
            return
        self._unsubs.append(self.hass.bus.async_listen(EVENT_ACTION, self._on_button))
        self._known = set(saved.get("known") or [])
        sensors = self.sensors()
        for entity_id in sensors:
            self._meet(self.hass.states.get(entity_id))
        # Every binary sensor, so one that's added, or only gets there once Home Assistant has started, is hers at once.
        everything = TrackStates(False, set(), {"binary_sensor"})
        self._unsubs.append(async_track_state_change_filtered(self.hass, everything, self._on_sensor).async_remove)
        if saved.get("incident"):
            fields = Incident.__dataclass_fields__
            incident = Incident(**{k: v for k, v in saved["incident"].items() if k in fields})
            for entity_id in [e for e in incident.on if self._state(e) is not None and e not in sensors]:
                del incident.on[entity_id]  # no longer one of her sensors
            self.incident = incident
            self._settle_later()
            if incident.water == SHUTTING:
                self._later("water", VALVE_SECONDS, self._water_checked)
            if incident.calling:
                _LOGGER.warning(
                    "Still in an emergency after a restart (%s): she goes on calling", self._about(incident)
                )
                self._next_round(0)
            elif incident.help:
                self._over_later()
        for entity_id in sensors:
            if self._state(entity_id) == STATE_ON:
                self._detected(entity_id)
        self._save()

    @callback
    def async_stop(self) -> None:
        """Stops watching and calling; what's going on is in the store."""
        for cancel in [*self._unsubs, *self._timers.values()]:
            cancel()
        self._unsubs.clear()
        self._timers.clear()

    def _save(self) -> None:
        """Written at once: a restart in an emergency isn't a rare thing."""
        incident = self.incident if self.incident and not self.incident.rehearsal else None
        data = {"incident": asdict(incident) if incident else None, "known": sorted(self._known)}
        self.hass.async_create_task(self._store.async_save(data))

    def _state(self, entity_id: str) -> str | None:
        state = self.hass.states.get(entity_id)
        return state.state if state else None

    @callback
    def _later(self, name: str, seconds: float, then: Any) -> None:
        """One timer of each name; a new one takes the last one's place."""
        self._cancel(name)

        async def due(now: datetime) -> None:
            self._timers.pop(name, None)
            result = then()
            if isinstance(result, Awaitable):
                await result

        self._timers[name] = async_call_later(self.hass, seconds, due)

    @callback
    def _cancel(self, name: str) -> None:
        if cancel := self._timers.pop(name, None):
            cancel()

    # ---- What sets it off --------------------------------------------------------------------

    @callback
    def _meet(self, state: State | None) -> None:
        """Her first look at one of her sensors: on already, and it only counts once it has been clear. While Home
        Assistant starts, one that hasn't said anything yet (only its last registration is there) waits for its turn.
        """
        if state is None or state.attributes.get(ATTR_RESTORED):
            return
        self._watched.add(state.entity_id)
        if state.entity_id in self._known or state.entity_id in self._unseen:
            return
        if state.state == STATE_ON:
            self._unseen.add(state.entity_id)
        else:
            self._known.add(state.entity_id)

    @callback
    def _on_sensor(self, event: Event[EventStateChangedData]) -> None:
        """A binary sensor changed. When it's one of hers, on starts it at once, off starts the wait for the all-clear.
        Anything else (unavailable) changes nothing.
        """
        new, old, entity_id = event.data["new_state"], event.data["old_state"], event.data["entity_id"]
        if new is None or (old is not None and old.state == new.state):
            return
        if entity_id not in self._watched:
            if self._hers(entity_id) is None:
                return
            # The state before says whether it was there already: turning on now is news, being on from the start isn't.
            self._meet(old)
            self._meet(new)
            self._save()
        if new.state == STATE_ON:
            self._detected(entity_id)
        elif new.state == STATE_OFF:
            if entity_id in self._unseen:
                self._unseen.discard(entity_id)
                self._known.add(entity_id)
                self._save()
            if self.incident and self.incident.on.pop(entity_id, None):
                self._save()
                self._settle_later()

    @callback
    def _detected(self, entity_id: str) -> None:
        """A sensor detects something: an emergency starts, or this one is added to it."""
        kind = self._hers(entity_id)
        if kind is None:
            return
        if entity_id in self._unseen:
            _LOGGER.warning(
                "%s was already on when Lena started watching it, so she takes no charge of it until it has been off",
                entity_id,
            )
            return
        source = {"kind": kind, "where": self._place(entity_id)}
        incident = self._real()
        self._cancel("settle")
        new = entity_id not in incident.seen
        incident.on[entity_id] = source
        incident.seen[entity_id] = source
        if incident.round and new:
            # It's spreading, or there's something else: whoever answered didn't know about this one.
            incident.rooms_answered = incident.phones_answered = ""
            incident.false_alarm = False
        self._save()
        if not incident.round or new:
            self._begin(incident)

    def _real(self) -> Incident:
        """The emergency going on, or a new one. A rehearsal makes way for it."""
        rehearsing = self.incident is not None and self.incident.rehearsal
        if self.incident is None or rehearsing:
            before = self.incident
            self._forget()
            self.incident = Incident(uuid.uuid4().hex, dt_util.now().isoformat(), after_rehearsal=rehearsing)
            if before is not None:  # what to put back stays known; it isn't put back now
                self.incident.lights, self.incident.volumes = before.lights, before.volumes
                self.incident.paused = before.paused
        return self.incident

    def _forget(self) -> None:
        """No emergency: nothing waits any more."""
        for name in list(self._timers):
            self._cancel(name)
        self.incident = None
        self.reached.clear()
        self.phoned.clear()
        self._deeds.clear()

    @callback
    def call_for_help(self, who: str | None = None, device_id: str | None = None, where: str | None = None) -> None:
        """Someone's calling for help, from a display or satellite ([device_id]) or a room ([where])."""
        incident = self._real()
        room = where or self.core.area_of(device_id)[1] or ""
        incident.help = {"who": who or "", "where": f"in the {room}" if room else "", "device": device_id or ""}
        incident.rooms_answered = incident.phones_answered = ""
        incident.false_alarm = False
        self._cancel("over")
        self._save()
        self._begin(incident)

    def _place(self, entity_id: str) -> str:
        """Where a sensor is: "in the Kitchen", or its name when it's in no room."""
        area_id = seeing.camera_area(self.hass, entity_id)
        area = ar.async_get(self.hass).async_get_area(area_id) if area_id else None
        if area:
            return f"in the {area.name}"
        state = self.hass.states.get(entity_id)
        return f"({state.name if state else entity_id})"

    # ---- Calling -----------------------------------------------------------------------------

    @callback
    def _begin(self, incident: Incident) -> None:
        """Everything at once: the lights, the quiet, the rooms and the phones. None waits for another."""
        _LOGGER.warning("Emergency%s: %s", " (a rehearsal)" if incident.rehearsal else "", self._about(incident))
        self._tell_automations("started")
        self.core.calls.end_all(calls.EMERGENCY)  # every display is needed
        self.hass.async_create_task(self._light_up(incident))
        self.hass.async_create_task(self._hush(incident))
        self._next_round(0)

    def _tell_automations(self, status: str) -> None:
        """The lena_emergency event, for your own automations and Home Assistant's Activity."""
        incident = self.incident
        assert incident is not None
        self.hass.bus.async_fire(
            EVENT_EMERGENCY,
            {
                "status": status,
                "kind": incident.kinds[0],
                "what": self._about(incident),
                "rehearsal": incident.rehearsal,
            },
        )

    @callback
    def _next_round(self, seconds: float) -> None:
        if seconds:
            self._later("round", seconds, self._call)
        else:
            self._cancel("round")
            self.hass.async_create_task(self._call())

    @staticmethod
    def _wait(rounds: int) -> int:
        """Seconds until she calls again, after so many times: every half minute for five minutes, every two
        for the next half hour, every five for two hours, then every fifteen. A phone only takes so many
        notifications a day.
        """
        if rounds < 10:
            return ROUND_SECONDS
        if rounds < 25:
            return 120
        return 300 if rounds < 49 else 900

    async def _call(self) -> None:
        """Calls everyone who hasn't answered, once more. The next time is set first, so nothing that hangs (a phone's
        push service, a speaker) can hold it up.
        """
        incident = self.incident
        if incident is None or not incident.calling:
            return
        incident.round += 1
        self._shut_water(incident)  # before she says how that stands
        if not incident.rehearsal:
            self._save()
            self._next_round(self._wait(incident.round))
        elif incident.round < REHEARSAL_ROUNDS:
            self._next_round(ROUND_SECONDS)
        jobs: list[Awaitable[None]] = []
        if not incident.rooms_answered:  # the displays take it themselves, at their next sync (for_display)
            jobs += [self._satellites(self.spoken(incident)), self._speakers(incident, self.spoken(incident))]
        if not incident.phones_answered:
            jobs += [self._phone(incident, phone) for phone in self.core.alert_phones()]
        await asyncio.gather(*jobs)

    # ---- What she says -----------------------------------------------------------------------

    def _about(self, incident: Incident) -> str:
        """What's wrong and where, in a sentence: "Smoke alarm in the Kitchen. Water leak in the Basement."."""
        lines = []
        for kind in incident.kinds:
            if kind == "help":
                assert incident.help is not None
                who = incident.help["who"] or "Someone"
                lines.append(f"{who} is calling for help {incident.help['where']}".strip() + ".")
                continue
            sources = [s["where"] for s in (incident.on or incident.seen).values() if s["kind"] == kind]
            lines.append(f"{TITLES[kind]} {brain.joined(list(dict.fromkeys(sources)))}.")
        return " ".join(lines)

    @staticmethod
    def _rehearsing(incident: Incident) -> str:
        if incident.rehearsal:
            return "This is only a rehearsal. "
        return "This is real, not the rehearsal. " if incident.after_rehearsal else ""

    def spoken(self, incident: Incident) -> str:
        """What the rooms hear, each time: whoever just woke up needs all of it."""
        about = f"{self._rehearsing(incident)}{self._about(incident)} {self._advice(incident)}"
        return about if incident.kinds == ["help"] else f"{about} {QUESTION}"

    def _water(self, incident: Incident) -> str:
        """How the water shut-off stands, in a sentence, or "" when that says nothing."""
        if "water" not in incident.kinds or not (valves := self._valves()):
            return ""
        if incident.rehearsal:
            return WATER_REHEARSED
        if all(self._closed(e) for e in valves):
            return WATER[SHUT]
        # Closed by her and open now: someone opened it again, and knows.
        return "" if incident.water == SHUT else WATER.get(incident.water, "")

    def _advice(self, incident: Incident) -> str:
        """What to do, for the most dangerous kind there is, and how the water stands when there's a leak."""
        water, advice = self._water(incident), ADVICE[incident.kinds[0]]
        if incident.kinds[0] == "water" and water and water != WATER[FAILED]:
            advice = STAY_DRY
        return f"{water} {advice}".strip()

    def for_display(self, device_id: str) -> dict[str, Any] | None:
        """What a wall display shows and says now, or None when there's nothing (or the rooms have answered). It says it
        once for each new round.
        """
        incident = self.incident
        if incident is None or incident.false_alarm or incident.rooms_answered or not incident.round:
            return None
        self.reached[device_id] = incident.round
        say = self.spoken(incident)
        called_here = incident.help is not None and incident.help["device"] == device_id
        if called_here and incident.kinds == ["help"]:
            # Whoever called is here, maybe on the floor: they hear that it's working, not that someone needs them.
            say = self._rehearsing(incident) + (
                f"I'm calling everyone's phones, and every room. {CANNOT_CALL}"
                if incident.round == 1
                else "I'm still calling everyone. Hang on."
            )
        buttons = {OKAY: "We're okay", NEED_HELP: "We need help", FALSE_ALARM: "False alarm"}
        if incident.help:
            buttons = {OKAY: "I'm okay now" if called_here else "I'm coming", FALSE_ALARM: "False alarm"}
        return {
            "id": incident.id,
            "round": incident.round,
            "kind": incident.kinds[0],
            "title": TITLES[incident.kinds[0]],
            "about": self._about(incident),
            "advice": self._advice(incident),
            "say": say,
            "sound": not called_here,  # the alarm first, but not over whoever called: they need to hear her
            "rehearsal": incident.rehearsal,
            "buttons": [{"answer": answer, "title": title} for answer, title in buttons.items()],
        }

    # ---- Rooms, lights and phones ------------------------------------------------------------

    async def _do(self, domain: str, service: str, data: dict[str, Any], what: str, blocking: bool = True) -> bool:
        """Calls an action as part of the emergency; one that fails never stops the rest. [what], for Home Assistant's
        Activity, which has one line for it however many rounds it takes.
        """
        if self.incident is not None and self.incident.rehearsal:
            what = f"rehearsing an emergency: {what}"
        deed = self._deeds.setdefault(what, self.core.takeover.deed(what, in_emergency=True))
        try:
            await deed.act(domain, service, data, blocking=blocking)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("In the emergency, %s.%s didn't work: %s", domain, service, err)
            return False
        return True

    def _way_out(self) -> list[str]:
        """The lights for the way out: every light she may touch (exposed to Assist, not under Never touch these)."""
        lights = [e for e in self.hass.states.async_entity_ids("light") if self.core.takeover.may_touch(e)]
        return [e for e in lights if self._state(e) != STATE_UNAVAILABLE]

    async def _light_up(self, incident: Incident) -> None:
        """The lights to full, for the way out (or for whoever comes to help). Not for a leak, which needs none, and
        with gas about nothing is switched: a switch or relay can spark.
        """
        if "gas" in incident.kinds or incident.kinds == ["water"] or not (lights := self._way_out()):
            return
        for entity_id in lights:
            state = self.hass.states.get(entity_id)
            if entity_id not in incident.lights and state is not None:
                on = state.state == STATE_ON
                incident.lights[entity_id] = float(state.attributes.get("brightness") or 255) if on else None
        why = f"turning on the lights for the way out: {self._about(incident)}"
        await self._do("light", "turn_on", {"entity_id": lights, "brightness_pct": 100}, why)

    def _valves(self) -> list[str]:
        """The water shut-off chosen in Configure, as far as it's in Home Assistant."""
        return [e for e in self.core.opt(CONF_EMERGENCY_VALVES) or [] if self.hass.states.get(e)]

    def _closed(self, entity_id: str) -> bool:
        """Whether a water valve is closed for sure; a switch that runs one is off then."""
        return self._state(entity_id) == (STATE_OFF if entity_id.startswith("switch.") else "closed")

    @callback
    def _shut_water(self, incident: Incident) -> None:
        """Closes the chosen water valves in a leak; called each round, so one that didn't close is tried again. Once
        they've been closed she leaves them, whatever someone does with them after.
        """
        if incident.rehearsal or incident.water == SHUT or "water" not in incident.kinds:
            return
        if {"smoke", "gas"} & {s["kind"] for s in incident.seen.values()}:
            return  # a sprinkler's water, or the fire department's; and nothing switches with gas about
        still_open = [e for e in self._valves() if not self._closed(e)]
        if not still_open:
            if incident.water:
                self._water_checked()
            return
        if not incident.water:
            incident.water = SHUTTING
            self._later("water", VALVE_SECONDS, self._water_checked)
        why = f"shutting the water off: {self._about(incident)}"
        for domain, service in (("valve", "close_valve"), ("switch", "turn_off")):
            if entities := [e for e in still_open if e.startswith(f"{domain}.")]:
                self.hass.async_create_task(self._do(domain, service, {"entity_id": entities}, why))

    @callback
    def _water_checked(self) -> None:
        """The valves have had their time: is the water off? Whoever answered already hears it too."""
        incident = self.incident
        if incident is None or incident.water not in (SHUTTING, FAILED):
            return
        before, valves = incident.water, self._valves()
        incident.water = SHUT if valves and all(self._closed(e) for e in valves) else FAILED
        self._save()
        if incident.water == before:
            return
        self._cancel("water")
        if incident.water == FAILED:
            _LOGGER.warning("The water may still be on: %s didn't close", brain.joined([self._name(e) for e in valves]))
        said = WATER[incident.water] + (f" {ADVICE['water']}" if incident.water == FAILED else "")
        if incident.phones_answered:
            buttons = None if incident.rooms_answered else ANSWERED_OUT
            self.hass.async_create_task(self._tell_phones(said, buttons))
        if incident.rooms_answered:
            self.hass.async_create_task(self._tell_rooms(said))

    def _still_off(self, incident: Incident) -> str:
        """For the end of a leak: that the water she shut off is still off."""
        if incident.rehearsal or not incident.water or not any(self._closed(e) for e in self._valves()):
            return ""
        return OPEN_IT_YOURSELF

    async def _hush(self, incident: Incident) -> None:
        """Pauses what's playing, so she's heard."""
        speakers = self._chosen_speakers()
        playing = [
            s.entity_id
            for s in self.hass.states.async_all("media_player")
            if s.state == "playing"
            and s.entity_id not in speakers  # what she says there takes its place
            and int(s.attributes.get("supported_features") or 0) & MediaPlayerEntityFeature.PAUSE
            and history._exposed(self.hass, s.entity_id)
        ]
        if playing and await self._do(
            "media_player", "media_pause", {"entity_id": playing}, "pausing what's playing, so everyone hears her"
        ):
            incident.paused = list(dict.fromkeys(incident.paused + playing))

    def _other_satellites(self) -> list[str]:
        """The house's voice satellites that aren't Lena displays, and can say something now."""
        return [
            e.entity_id
            for e in er.async_get(self.hass).entities.values()
            if e.domain == "assist_satellite"
            and e.platform != DOMAIN
            and (state := self.hass.states.get(e.entity_id)) is not None
            and state.state != STATE_UNAVAILABLE
        ]

    async def _satellites(self, text: str) -> None:
        """Every other voice satellite says it, each on its own: one still busy with the last round is skipped."""

        async def say(entity_id: str) -> None:
            try:
                await self.hass.services.async_call(
                    "assist_satellite", "announce", {"entity_id": entity_id, "message": text}, blocking=True
                )
            except Exception as err:  # noqa: BLE001 - the next round tries again
                _LOGGER.debug("%s couldn't say it this time: %s", entity_id, err)

        await asyncio.gather(*(say(e) for e in self._other_satellites()))

    def _chosen_speakers(self) -> list[str]:
        """The speakers chosen for emergencies that are there."""
        chosen = self.core.opt(CONF_EMERGENCY_SPEAKERS) or []
        return [e for e in chosen if self._state(e) not in (None, STATE_UNAVAILABLE)]

    def _voice(self) -> str | None:
        """The text-to-speech that speaks on speakers: the one her displays' assistant uses, or the first there is.
        Never her voice with feeling, which can start seconds late (tts.py): the everyday one, unless it's all there is.
        """
        from .tts import everyday_voice, her_voice  # tts.py loads core.py, which loads this module

        pipeline = next(
            (p for p in assist_pipeline.async_get_pipelines(self.hass) if p.name == "Lena"), None
        ) or assist_pipeline.async_get_pipeline(self.hass)
        with_feeling = {her_voice(self.hass), self.core.opt(CONF_FEELING_VOICE)}
        usable = [
            e
            for e in (pipeline.tts_engine, everyday_voice(self.hass, self.core))
            if e and self._state(e) not in (None, STATE_UNAVAILABLE)
        ]
        plain = next((e for e in usable if e not in with_feeling), None)
        return plain or next(iter([*usable, *self.hass.states.async_entity_ids("tts")]), None)

    async def _speakers(self, incident: Incident, text: str) -> None:
        """The chosen speakers say it, loudly."""
        speakers, voice = self._chosen_speakers(), self._voice()
        if not speakers or voice is None:
            return
        for entity_id in speakers:
            state = self.hass.states.get(entity_id)
            volume = state.attributes.get("volume_level") if state else None
            if entity_id in incident.volumes or not isinstance(volume, (int, float)):
                continue
            incident.volumes[entity_id] = float(volume)
            if volume < SPEAKER_VOLUME:
                await self._do(
                    "media_player",
                    "volume_set",
                    {"entity_id": entity_id, "volume_level": SPEAKER_VOLUME},
                    "turning a speaker up for an emergency",
                )
        await self._do(
            "tts",
            "speak",
            {"entity_id": voice, "media_player_entity_id": speakers, "message": text},
            f"telling every room: {self._about(incident)}",
            blocking=False,
        )

    def _speaks(self, phone: str) -> bool:
        """Whether a phone's companion app can say a message aloud: Android's can."""
        return any(
            entry.data.get("os_name") == "Android"
            and slugify(f"mobile_app_{entry.data.get('device_name') or entry.title}") == phone
            for entry in self.hass.config_entries.async_entries("mobile_app")
        )

    async def _phone(self, incident: Incident, phone: str) -> None:
        """One phone, loudly: a critical notification with the answers as buttons, and on Android spoken too.

        On an iPhone "critical" rings through silent mode and Focus, once that's allowed for the app. Android plays it
        as an alarm (the alarm_stream channel), which silent mode doesn't mute; Do not disturb lets it through when
        the phone's owner allows that channel to.
        """
        about = f"{self._rehearsing(incident)}{self._about(incident)}"
        since = dt_util.as_local(dt_util.parse_datetime(incident.started) or dt_util.now())
        home = [s.name for s in self.hass.states.async_all("person") if s.state == STATE_HOME]
        message = (
            f"{about} Since {since.strftime('%I:%M %p').lstrip('0')}. "
            f"At home: {brain.joined(home) if home else 'nobody'}. "
        )
        if water := self._water(incident):
            message += f"{water} "
        if "gas" in incident.kinds:
            message += "Don't switch anything on or off at home, not from here either. "
        message += CANNOT_CALL
        buttons = {OKAY: "I'm coming", FALSE_ALARM: "False alarm"}
        if not incident.help:
            buttons = {OKAY: "I've got it", NEED_HELP: "We need help", FALSE_ALARM: "False alarm"}
        sent = await self.core.notify_phones(
            [phone],
            message,
            TAG,
            {
                "channel": "alarm_stream",
                "importance": "high",
                "sticky": "true",
                "car_ui": True,
                "clickAction": OPEN_LENA,
                "push": {
                    "sound": {"name": "default", "critical": 1, "volume": 1.0},
                    "interruption-level": "critical",
                },
                "actions": self._buttons(incident, buttons),
            },
            title=f"{'Rehearsal: ' if incident.rehearsal else ''}{TITLES[incident.kinds[0]]} at home",
        )
        self.phoned.update(sent)
        if sent and self._speaks(phone):
            await self.core.notify_phones(
                [phone], "TTS", f"{TAG}-voice", {"tts_text": about, "media_stream": "alarm_stream_max"}
            )

    @staticmethod
    def _buttons(incident: Incident, titles: dict[str, str]) -> list[dict[str, str]]:
        """Buttons on a phone's notification. The emergency's id in them is one nobody can guess."""
        return [{"action": f"{ANSWER}{a.upper()}_{incident.id}", "title": title} for a, title in titles.items()]

    # ---- Answers -----------------------------------------------------------------------------

    async def _on_button(self, event: Event) -> None:
        """Someone answered on a phone."""
        incident, action = self.incident, str(event.data.get("action") or "")
        if incident is None or not action.startswith(ANSWER) or not action.endswith(f"_{incident.id}"):
            return
        answer = action.removeprefix(ANSWER).removesuffix(f"_{incident.id}").lower()
        who = self.core.person_for(user_id=event.context.user_id) if event.context.user_id else None
        person = self.core.person_entity(who)
        at_home = person is not None and person.state == STATE_HOME
        if answer in ANSWERS:
            await self.answer(answer, who, at_home=at_home)
        elif answer == QUIET_ROOMS:
            await self.answer(OKAY, who)

    async def heard(self, text: str, who: str | None, device_id: str | None) -> str | None:
        """What someone said to her, before her model gets it: a call for help, or an answer while she's calling. What
        she says back, or None when it's neither, and it's an ordinary thing to say.
        """
        if not self.on:
            return None
        incident = self.incident
        if incident is not None and not incident.false_alarm and (answer := understood(text)):
            return await self.answer(answer, who, device_id=device_id)
        if not is_call(text):
            return None
        self.call_for_help(who, device_id)
        return f"I'm calling everyone's phones, and every room. {CANNOT_CALL}"

    async def answer(
        self, answer: str, who: str | None = None, device_id: str | None = None, at_home: bool = True
    ) -> str:
        """Someone answered: [who], when she knows, on a display ([device_id]) or a phone. [at_home]: they're in the house,
        so the rooms can stop too. Returns what she says back.
        """
        incident = self.incident
        if incident is None or incident.false_alarm:
            return "There's no emergency right now."
        room = self.core.area_of(device_id)[1]
        by = who or (f"someone in the {room}" if room else "someone at home" if at_home else "someone")
        if answer == FALSE_ALARM:
            await self._false_alarm(incident, by)
            return "Okay, a false alarm. I've told everyone."
        if answer == NEED_HELP:
            if incident.rehearsal and not incident.wanted_help:
                incident.wanted_help = True
                return "That's how you'd ask for help. If you really need it, say it again."
            self.call_for_help(who, device_id)
            return f"I'm calling everyone for help. {CANNOT_CALL}"
        incident.phones_answered = by
        if at_home:
            incident.rooms_answered = by
        incident.answered_at = dt_util.now().isoformat()
        if not incident.calling:
            self._cancel("round")
        self._tell_automations("answered")
        _LOGGER.warning("The emergency was answered by %s", by)
        reply = await self._answered(incident, by[0].upper() + by[1:], who, device_id)
        if incident.rooms_answered:
            await self._volumes_back(incident)
        self._save()
        return reply

    async def _answered(self, incident: Incident, by: str, who: str | None, device_id: str | None) -> str:
        """Tells everyone who answered ([by]), and returns what she says to them."""
        if incident.help:
            asked = incident.help
            if (device_id and device_id == asked["device"]) or (who and who == asked["who"]):
                # Whoever called says they're okay after all.
                incident.help = None
                await self._tell_phones("They say they're okay now.")
                await self._tell_rooms("They say they're okay now.")
                if not incident.on:
                    await self._volumes_back(incident)
                    self._forget()
                return "I'm glad. I've told everyone."
            incident.rooms_answered = incident.rooms_answered or by  # the rooms hear who's coming, and that's enough
            self._cancel("round")
            await self._tell_phones(f"{by} is coming. {self._about(incident)}")
            await self._tell_rooms(f"{by} is coming.")
            self._over_later()
            return "Good. I've told them you're coming."
        if not incident.rooms_answered:
            await self._tell_phones(
                f"{by} answered. I'm still telling every room, until someone at home answers. {self._about(incident)}",
                ANSWERED_OUT,
            )
            return "Good. I'm still telling every room, until someone there answers."
        still = f" It's still going: {self._about(incident)} {self._water(incident)}".rstrip() if incident.on else ""
        await self._tell_phones(f"{by} answered.{still}")
        if incident.rehearsal:
            self._later("rehearsal", REHEARSAL_ENDS_SECONDS, self._rehearsed)
            return "Good. That's how you'd answer me."
        return "Good. I'll stop calling." + (" It's still going, so please be careful." if incident.on else "")

    async def _false_alarm(self, incident: Incident, by: str) -> None:
        """Nothing's wrong: everything goes back, and it doesn't start again while the same sensors stay on."""
        incident.false_alarm = True
        self._cancel("round")
        self._tell_automations("false_alarm")
        _LOGGER.warning("The emergency was a false alarm, said %s", by)
        self._cancel("water")
        await self._put_back(incident)
        await self._tell_phones(f"False alarm, said {by}.{self._still_off(incident)}")
        await self._tell_rooms(f"It was a false alarm.{self._still_off(incident)}")
        if incident.rehearsal:
            self._report(incident, by)
        if incident.rehearsal or not incident.on:
            self._forget()
        self._save()

    async def _tell_phones(self, message: str, buttons: dict[str, str] | None = None) -> None:
        """How it stands, on the phones, as an ordinary notification in the place of the loud one."""
        incident = self.incident
        assert incident is not None
        phones = self.core.alert_phones()
        message = self._rehearsing(incident) + message
        extra = {"actions": self._buttons(incident, buttons)} if buttons else None
        await asyncio.gather(*(self.core.notify_phones([p], message, TAG, extra) for p in phones))

    async def _tell_rooms(self, message: str) -> None:
        """How it stands, once, in every room that heard it: everyone's awake and wondering."""
        incident = self.incident
        assert incident is not None
        message = self._rehearsing(incident) + message
        rooms = [d for d in displays(self.hass, self.core.entry.entry_id) if d.id in self.reached]
        self.core.hub.send(rooms, "announce", {"message": message, "listen": False, "chime": False})
        self.hass.async_create_task(self._satellites(message))
        await self._speakers(incident, message)

    async def _put_back(self, incident: Incident) -> None:
        """The lights, the speakers' volume and what was playing, as they were. No light while there's gas about."""
        if "gas" not in incident.kinds or incident.rehearsal:
            off = [e for e, before in incident.lights.items() if before is None]
            why = "putting the lights back: it's over"
            if off:
                await self._do("light", "turn_off", {"entity_id": off}, why)
            for entity_id, before in incident.lights.items():
                if before is not None:
                    await self._do("light", "turn_on", {"entity_id": entity_id, "brightness": int(before)}, why)
        if still := [e for e in incident.paused if self._state(e) == "paused"]:
            await self._do("media_player", "media_play", {"entity_id": still}, "playing again what she paused")
        await self._volumes_back(incident)

    async def _volumes_back(self, incident: Incident) -> None:
        """The speakers' volume, as it was."""
        for entity_id, volume in list(incident.volumes.items()):
            await self._do(
                "media_player",
                "volume_set",
                {"entity_id": entity_id, "volume_level": volume},
                "turning a speaker back down",
            )
        incident.volumes.clear()

    # ---- Over --------------------------------------------------------------------------------

    @callback
    def _settle_later(self) -> None:
        """When every sensor is clear, it's over in a minute, unless one comes back."""
        incident = self.incident
        if incident is not None and incident.seen and not incident.on and not incident.rehearsal:
            self._later("settle", SETTLE_SECONDS, self._clear)

    async def _clear(self) -> None:
        """Every sensor has been clear for a while. Someone who called for help still needs it."""
        incident = self.incident
        if incident is None:
            return
        if incident.false_alarm:
            self._forget()
            self._save()
            return
        if incident.help:
            return
        self._cancel("round")
        nobody = "" if incident.rooms_answered or incident.phones_answered else " Nobody answered me, so please check."
        nobody += self._still_off(incident)
        message = f"It's clear again: {self._about(incident)}"
        self._tell_automations("over")
        await self._tell_phones(message + nobody)
        await self._tell_rooms("It's clear again." + nobody)
        await self._volumes_back(incident)
        self._forget()
        self._save()

    @callback
    def _over_later(self) -> None:
        """A call for help that was answered ends quietly after HELP_MINUTES; sensors still on keep it going."""

        async def over() -> None:
            incident = self.incident
            if incident is None:
                return
            incident.help = None
            if incident.on:
                self._save()
                return
            await self._volumes_back(incident)
            self._forget()
            self._save()

        self._later("over", HELP_MINUTES * 60, over)

    @property
    def holding(self) -> bool:
        """Whether she keeps her hands off the house: while she's calling, for an hour after someone answered, and as
        long as there's gas about.
        """
        incident = self.incident
        if incident is None or incident.false_alarm:
            return False
        if incident.calling or "gas" in incident.kinds:
            return True
        answered = dt_util.parse_datetime(incident.answered_at) if incident.answered_at else None
        return answered is not None and dt_util.now() - answered < timedelta(minutes=HOLD_MINUTES)

    def context(self) -> str:
        """Her part of the prompt while it's going on, so her model knows what everyone's talking about."""
        incident = self.incident
        if incident is None or incident.false_alarm:
            return ""
        if incident.rehearsal:
            return "## Rehearsal\nThe household is rehearsing an emergency with you. Nothing's wrong."
        answered = incident.rooms_answered or incident.phones_answered
        return (
            f"## Emergency right now\n{brain.outside(self._about(incident))} {ADVICE[incident.kinds[0]]} "
            + (f"{answered[0].upper()}{answered[1:]} has answered. " if answered else "You're calling everyone. ")
            + "Be calm, short and clear: no jokes, nothing else first. You can't call emergency services; they have to. "
            "When they say how they are, use your emergency tool."
        )

    # ---- Rehearsing --------------------------------------------------------------------------

    def rehearse(self, kind: str, room: str | None = None) -> dict[str, Any]:
        """Does all of it, as if there were [kind] in [room], for a little over a minute, and says so every time.
        Returns who she's calling and what's missing; when it's over, a notification says who it reached. Raises
        ValueError when there's a real one, or it's switched off.
        """
        if not self.on:
            raise ValueError("Taking charge in an emergency is switched off (Configure > Emergencies)")
        if self.incident is not None and not self.incident.false_alarm:
            raise ValueError("There's an emergency (or a rehearsal) going on already")
        if self.incident is not None:
            raise ValueError("A sensor is still on after a false alarm. Rehearse once it's clear")
        if not room:  # a room with a display, so it sounds like yours
            room = next((r for d in self._walls() if (r := self.core.area_of(d)[1])), "Kitchen")
        elif area := find_area(self.hass, room):
            room = area.name
        where = f"in the {room}"
        incident = Incident(uuid.uuid4().hex, dt_util.now().isoformat(), rehearsal=True)
        if kind == "help":
            incident.help = {"who": "", "where": where, "device": ""}
        else:
            incident.on = {"rehearsal": {"kind": kind, "where": where}}
        self.incident = incident
        self._begin(incident)
        self._later("rehearsal", REHEARSAL_SECONDS, self._rehearsed)
        return self.plan(kind)

    def plan(self, kind: str) -> dict[str, Any]:
        """Whom and what she reaches in an emergency, and what's missing."""
        walls = self._walls()
        ready = [n for i, n in walls.items() if self.core.hub.available(i)]
        phones = [p for p in self.core.alert_phones() if self.hass.services.has_service("notify", p)]
        watching = [self._name(e) for e in self.sensors() if e not in self._unseen]
        missing = []
        if not watching:
            missing.append("No smoke, gas, carbon monoxide or water sensor to watch")
        if not phones:
            missing.append("No phone to call: choose them under Phones to tell")
        if not ready and not self._other_satellites() and not self._chosen_speakers():
            missing.append("No room that can say it")
        if self._chosen_speakers() and self._voice() is None:
            missing.append("No text-to-speech for the speakers")
        missing += [f"{n} {NOT_SHOWING}" for n in walls.values() if n not in ready]
        valves = list(self.core.opt(CONF_EMERGENCY_VALVES) or [])
        missing += [
            f"{self._name(e)} can't be reached, so she can't shut the water off with it"
            for e in valves
            if self._state(e) in (None, STATE_UNAVAILABLE)
        ]
        missing += [
            f"{self._name(e)} was on already when she started watching it: it counts once it has been off"
            for e in self.sensors()
            if e in self._unseen
        ]
        return {
            "watching": watching,
            "displays": ready,
            "satellites": [self._name(e) for e in self._other_satellites()],
            "speakers": [self._name(e) for e in self._chosen_speakers()],
            "phones": phones,
            "lights": 0 if kind in ("gas", "water") else len(self._way_out()),
            "water_valves": [self._name(e) for e in valves],
            "missing": missing,
        }

    def _name(self, entity_id: str) -> str:
        state: State | None = self.hass.states.get(entity_id)
        return state.name if state else entity_id

    def _walls(self) -> dict[str, str]:
        """The wall displays, by device id: the ones that said so in their last sync."""
        return {
            d.id: d.name_by_user or d.name or d.id
            for d in displays(self.hass, self.core.entry.entry_id)
            if (reported := self.core.hub.reported.get(d.id)) is not None and reported.wall
        }

    async def _rehearsed(self) -> None:
        """The rehearsal's time is up."""
        incident = self.incident
        if incident is None:
            return
        self._cancel("round")
        self._tell_automations("over")
        await self._put_back(incident)
        await self._tell_phones("It's over.")
        await self._tell_rooms("It's over. Well done, everyone.")
        self._report(incident, incident.rooms_answered or incident.phones_answered)
        self._forget()

    def _report(self, incident: Incident, by: str) -> None:
        """How the rehearsal went, as a notification in Home Assistant."""
        plan, walls = self.plan(incident.kinds[0]), self._walls()
        said = [name for device, name in walls.items() if device in self.reached]
        silent = [name for device, name in walls.items() if device not in self.reached]
        phones = self.core.alert_phones()
        lines = [
            f"**Displays that said it:** {', '.join(said) or 'none'}",
            f"**Displays that didn't:** {', '.join(silent) or 'none'}",
            f"**Satellites and speakers told:** {', '.join(plan['satellites'] + plan['speakers']) or 'none'}",
            f"**Phones that took it:** {', '.join(p for p in phones if p in self.phoned) or 'none'}",
            f"**Phones that didn't:** {', '.join(p for p in phones if p not in self.phoned) or 'none'}",
            f"**Lights turned on:** {len(incident.lights)}",
            f"**Water valve she'd close in a leak:** {', '.join(plan['water_valves']) or 'none'}",
            f"**Answered by:** {by or 'nobody'}",
            f"**Sensors she watches:** {', '.join(plan['watching']) or 'none'}",
            *(f"- {line}" for line in plan["missing"] if not line.endswith(NOT_SHOWING)),  # they're above
            "",
            "Did every phone ring, also one that's silenced? She's an extra: test your real alarms too.",
        ]
        persistent_notification.async_create(
            self.hass, "\n".join(lines), title="How the emergency rehearsal went", notification_id=REPORT
        )
