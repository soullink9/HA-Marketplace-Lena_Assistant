"""Promises: "tell me when Sam gets home", "if it rains, close the blinds".

Someone asks for something once, for when something else happens; she watches for it, does it, tells them, and
the promise is kept. Made, listed and cancelled with her make_promise tool (llm_api.py). For a time of day there
are reminders; for something every day, habits (takeover.py) or an automation.

- What she can watch: a person getting home, leaving or arriving at a zone; everyone out or home; the weather
  (the weather entity chosen in Configure); the sun; and anything exposed to Assist: a door, a light, an
  appliance's status, a number going above or below something. [Watched] is what a promise waits for, checked
  against each new state. Something that's already so isn't promised: she's told, and says so.
- What she can do then: turn on or off, open or close what she may touch on her own (TakeOver.may_touch: lights,
  switches, fans, covers, exposed to Assist; never locks, doors, garages or anything on the never-touch list,
  even when asked, because nobody's there to say yes when it happens). It goes through a Deed, so Home
  Assistant's Activity shows it as hers.
- Telling them: on a display in a room where someone is right now (seeing.here_now), the one they asked on first;
  not in a bedroom at night, while someone's talking there, or with Do not disturb on. When whoever asked is out,
  or no display sees anyone, on their phone (their person's device trackers), else on the phones for alerts. With
  no phone either it waits for the next time someone comes in (briefing.py) or talks to her.

A promise lasts a day unless they say longer (up to MAX_DAYS). They're kept in a store, so they survive a restart,
and what happened while Home Assistant was off is noticed when it's back.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
import logging
import re
import time
from typing import TYPE_CHECKING, Any
import uuid

from homeassistant.const import STATE_HOME, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import CALLBACK_TYPE, Event, EventStateChangedData, HomeAssistant, State, callback
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import brain, history
from .const import DOMAIN
from .displays import displays
from .hub import OFFLINE_SECONDS

if TYPE_CHECKING:
    from .core import LenaCore  # core.py loads this module


_LOGGER = logging.getLogger(__name__)

MAX_OPEN = 30  # promises waiting at once: each one is a line in every prompt
MAX_DAYS = 30
MAX_THINGS = 20  # "all the lights" may be many; more than this is a mistake
TOLD_HOURS = 24  # a kept promise stays in her context (or waits to be told) this long
COLLECT_SECONDS = 8  # a wall display takes what she says within a few seconds, or it isn't there
SERVICES = ("turn_on", "turn_off", "open", "close")  # what she can promise to do

# What people call the weather: how she says it, how she says it's over, the words for it, and the states Home
# Assistant's weather entities have for it.
WEATHER = [
    (
        "it rains",
        "it stops raining",
        {"rain", "rains", "raining", "rainy", "wet"},
        ["rainy", "pouring", "lightning-rainy", "snowy-rainy", "hail"],
    ),
    ("it snows", "it stops snowing", {"snow", "snows", "snowing", "snowy"}, ["snowy", "snowy-rainy"]),
    (
        "there's a thunderstorm",
        "the thunderstorm is over",
        {"storm", "storms", "stormy", "thunder", "thunderstorm", "lightning"},
        ["lightning", "lightning-rainy"],
    ),
    (
        "the sky clears",
        "the sky isn't clear any more",
        {"sunny", "sunshine", "clear", "clears"},
        ["sunny", "clear-night"],
    ),
    ("it's windy", "the wind drops", {"wind", "windy"}, ["windy", "windy-variant"]),
    ("it's foggy", "the fog lifts", {"fog", "foggy"}, ["fog"]),
]
WEATHER_WORDS = {"weather", "forecast", "outside", "sky", "it", "its", "temperature"}
SUN = {"sunset": "below_horizon", "dark": "below_horizon", "sunrise": "above_horizon", "daylight": "above_horizon"}
FILLER = {
    "the",
    "a",
    "an",
    "to",
    "is",
    "are",
    "gets",
    "get",
    "goes",
    "becomes",
    "it",
    "its",
    "starts",
    "all",
    "our",
    "my",
}
EVERYONE = {"everyone", "everybody", "family", "us", "we", "all"}
ANYONE = {"anyone", "anybody", "someone", "somebody", "nobody", "noone", "house", "home"}
NEGATIVE = {"not", "no", "stops", "stop", "stopped", "never", "without"}
AWAY = {"away", "out", "leaves", "leave", "left", "leaving", "gone", "empty", "not_home"}
HOME = {"home", "arrives", "arrive", "arrived", "here", "back", "returns"}
ON = {"on", "open", "opens", "opened", "detected", "motion", "wet", "running", "starts", "rings", "active", "yes"}
OFF = {"off", "closed", "closes", "close", "shut", "clear", "dry", "inactive"}
DONE = {"done", "finished", "finishes", "complete", "completed", "ends", "ended", "stops", "stopped", "over"}
# What appliances' status sensors say once they've finished.
DONE_STATES = [
    "off",
    "idle",
    "standby",
    "done",
    "complete",
    "completed",
    "finished",
    "finish",
    "end",
    "ended",
    "stopped",
]
DONE_STATES += ["ready", "not running", "inactive", "unemptied", "program ended"]
# States a domain has that people name as they are ("playing", "docked").
KNOWN = {
    "media_player": ["playing", "paused", "idle", "off", "standby", "buffering"],
    "lock": ["locked", "unlocked", "jammed"],
    "vacuum": ["cleaning", "docked", "returning", "idle", "paused", "error"],
    "lawn_mower": ["mowing", "docked", "returning", "paused", "error"],
    "alarm_control_panel": ["disarmed", "armed_home", "armed_away", "armed_night", "triggered", "arming", "pending"],
    "climate": ["off", "heat", "cool", "heat_cool", "auto", "dry", "fan_only"],
    "sun": ["above_horizon", "below_horizon"],
    "timer": ["idle", "active", "paused"],
}
# "above 25", "below -5", "under 20%": a number to cross.
ABOVE = re.compile(
    r"(?:above|over|more than|higher than|warmer than|hotter than|at least|reach(?:es)?|>=?)\s*(-?\d+(?:\.\d+)?)"
)
BELOW = re.compile(
    r"(?:below|under|less than|lower than|colder than|cooler than|at most|drops? to|<=?)\s*(-?\d+(?:\.\d+)?)"
)


class PromiseError(ValueError):
    """She can't promise that; the message says why, for her to say or fix."""


def _plain(text: str) -> str:
    """A state or a word as it's compared: "armed_away" and "Armed away" are the same."""
    return " ".join(text.lower().replace("_", " ").replace("-", " ").split())


def _words(text: str) -> set[str]:
    """The words of something someone said, without punctuation."""
    return set(re.findall(r"[a-z0-9_']+", text.lower().replace("'s", "")))


def _number(value: object) -> float | None:
    """A state or attribute as a number, or None."""
    try:
        return float(str(value))
    except ValueError:
        return None


@dataclass
class Watched:
    """What a promise waits for: an entity, what it must become, and that in words ("Sam gets home")."""

    entity_id: str
    words: str
    states: list[str] | None = None  # one of these
    other_than: list[str] | None = None  # anything real but these
    above: float | None = None
    below: float | None = None
    attribute: str | None = None  # the number is in this attribute, not the state (the weather's temperature)
    any_change: bool = False  # it happening at all (a doorbell's event entity)

    def matches(self, state: State | None) -> bool | None:
        """Whether [state] is what the promise waits for; None when it says nothing (unavailable, no number)."""
        if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return None
        if self.states is not None:
            return _plain(state.state) in [_plain(s) for s in self.states]
        if self.other_than is not None:
            return _plain(state.state) not in [_plain(s) for s in self.other_than]
        if self.any_change:
            return False  # only its next change counts (Promises._on_change)
        number = _number(state.attributes.get(self.attribute) if self.attribute else state.state)
        if number is None:
            return None
        return (self.above is not None and number > self.above) or (self.below is not None and number < self.below)

    def as_dict(self) -> dict[str, Any]:
        """For the store, without what isn't set."""
        return {k: v for k, v in vars(self).items() if v is not None and v is not False}


def _crossing(text: str) -> tuple[float | None, float | None]:
    """The number to go above, and the one to go below, in "above 25" or "under 10": one of the two, or neither.
    "At least" and "at most" are close enough to them for a sensor.
    """
    if found := ABOVE.search(text):
        return float(found[1]), None
    if found := BELOW.search(text):
        return None, float(found[1])
    return None, None


def _goes(above: float | None, below: float | None, unit: str) -> str:
    """ "goes above 25°F"."""
    return f"goes above {above:g}{unit}" if above is not None else f"goes below {below:g}{unit}"


def condition(state: State, becomes: str) -> Watched:
    """What someone meant by [state]'s thing becoming [becomes] ("open", "finished", "above 25"). Raises
    PromiseError saying what it can become, so she can ask or try again.
    """
    entity_id, name, domain = state.entity_id, state.name, state.domain
    text, words = _plain(becomes), _words(becomes)
    above, below = _crossing(becomes.lower())
    unit = str(state.attributes.get("unit_of_measurement") or "")

    def is_now(what: str, states: list[str]) -> Watched:
        return Watched(entity_id, f"{name} is {what}", states=states)

    if domain == "event":
        return Watched(entity_id, f"{name} happens", any_change=True)
    if above is not None or below is not None:
        attribute = {"climate": "current_temperature", "weather": "temperature"}.get(domain)
        if attribute:
            unit = str(state.attributes.get("temperature_unit") or "°")
        elif _number(state.state) is None:
            raise PromiseError(f"{name} isn't a number; it's {state.state} now")
        return Watched(entity_id, f"{name} {_goes(above, below, unit)}", attribute=attribute, above=above, below=below)
    options = [str(o) for o in state.attributes.get("options") or KNOWN.get(domain, [])]
    if exact := [o for o in options if _plain(o) == text or _plain(o) == _plain(" ".join(words - FILLER))]:
        return is_now(_plain(exact[0]), exact)
    if domain in ("cover", "valve"):
        if words & OFF:
            return is_now("closed", ["closed"])
        if words & ON:
            return is_now("open", ["open"])
        raise PromiseError(f"{name} can become open or closed")
    if domain == "lock" and words & {"unlocks", "open", "opens"}:
        return is_now("unlocked", ["unlocked", "open"])
    if domain == "sensor":
        if _number(state.state) is not None:
            raise PromiseError(f"{name} is a number ({state.state}{unit} now): say above or below what")
        if words & DONE:
            return is_now("finished", [*DONE_STATES, *(o for o in options if _plain(o) in DONE_STATES)])
        if options:
            raise PromiseError(f"{name} can become: {', '.join(options[:12])}")
        return is_now(text, [text])  # it says what it likes: compared as it is
    if domain == "media_player":
        if words & DONE:
            return is_now("finished", ["idle", "off", "standby"])
        if words & ON or words & {"plays", "starts"}:
            return Watched(entity_id, f"{name} is on", other_than=["off", "standby"])
    if domain == "climate" and "on" in words:
        return Watched(entity_id, f"{name} is on", other_than=["off"])
    opening = state.attributes.get("device_class") in ("door", "garage_door", "window", "opening")
    if domain not in KNOWN and state.state in ("on", "off"):
        if words & (OFF | DONE) or ("on" not in words and words & NEGATIVE):
            return is_now("closed" if opening else "off", ["off"])
        if words & ON:
            return is_now("open" if opening else "on", ["on"])
        raise PromiseError(f"{name} can become {'open or closed' if opening else 'on or off'}")
    raise PromiseError(f"{name} can become: {', '.join(map(_plain, options)) or state.state}")


class Promises:
    """The promises she's made: what each waits for, what she'll do and say then, and which are kept."""

    def __init__(self, hass: HomeAssistant, core: LenaCore) -> None:
        """Loaded from its store by async_start."""
        self.hass = hass
        self.core = core
        # {"id", "watch": Watched.as_dict(), "message", "do": {"action", "things"} or None, "who", "device",
        #  "until", "kept" (when it happened) or None, "told", "said" (what she told them)}
        self.items: list[dict[str, Any]] = []
        self._store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.promises")
        self._unsubs: list[CALLBACK_TYPE] = []
        self._watching: CALLBACK_TYPE | None = None

    # ---- Starting and stopping ---------------------------------------------------------------

    async def async_start(self) -> None:
        """Loads them and starts watching. Once Home Assistant has started, looks whether any happened while
        it was off (not before: its phones and displays aren't there yet to tell anyone).
        """
        self.items = (await self._store.async_load() or {}).get("items") or []
        self._watch()
        self._unsubs.append(async_at_started(self.hass, self._look))

    @callback
    def async_stop(self) -> None:
        """Stops watching."""
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        if self._watching:
            self._watching()
            self._watching = None

    def _changed(self) -> None:
        """Saves them, and watches what the open ones wait for."""
        self._store.async_delay_save(lambda: {"items": self.items}, 1)
        self._watch()

    @callback
    def _watch(self) -> None:
        if self._watching:
            self._watching()
            self._watching = None
        if entity_ids := {str(p["watch"]["entity_id"]) for p in self.open()}:
            self._watching = async_track_state_change_event(self.hass, sorted(entity_ids), self._on_change)

    # ---- Making them ---------------------------------------------------------------------------

    def open(self) -> list[dict[str, Any]]:
        """The ones still waiting, after forgetting those whose time is up and those kept a day ago."""
        now = dt_util.now()

        def current(promise: dict[str, Any]) -> bool:
            if promise.get("kept"):
                kept = dt_util.parse_datetime(promise["kept"])
                return kept is not None and now - kept < timedelta(hours=TOLD_HOURS)
            until = dt_util.parse_datetime(promise["until"])
            return until is not None and now < until

        self.items = [p for p in self.items if current(p)]
        return [p for p in self.items if not p.get("kept")]

    def watched(self, watch: str, becomes: str, who: str | None) -> Watched:
        """What someone means by [watch] becoming [becomes]: a person, everyone, the weather, the sun or
        something in the house by its name. Raises PromiseError (or HistoryError) saying what's missing.
        """
        words, become = _words(watch), _words(becomes)
        core, both = self.core, words | become
        above, below = _crossing(becomes.lower())
        crossing = above is not None or below is not None
        people = {s.name: s for s in self.hass.states.async_all("person")}
        if words & {"me", "i", "myself"} and not who:
            raise PromiseError("You don't know who's asking: use the person's name")
        name = who if words & {"me", "i", "myself"} else brain.match_name(watch, list(people))
        if name and name in people:
            return self._person(people[name], becomes, become)
        if words - FILLER and words - FILLER <= EVERYONE | ANYONE | {"no", "one"}:
            return self._everyone(words, become, len(people))
        weather_only = words - FILLER <= WEATHER_WORDS.union(*(kind[2] for kind in WEATHER))
        if weather_only and (kind := next((k for k in WEATHER if both & k[2]), None)):
            begins, ends, _, states = kind
            if not core.weather_entity:
                raise PromiseError(
                    "No weather entity is chosen under Configure, so you can't tell. A rain sensor works"
                )
            if both & NEGATIVE or "dry" in both:
                return Watched(core.weather_entity, ends, other_than=states)
            return Watched(core.weather_entity, begins, states=states)
        if weather_only and crossing and core.weather_entity and (sky := self.hass.states.get(core.weather_entity)):
            unit = str(sky.attributes.get("temperature_unit") or "°")
            return Watched(
                sky.entity_id,
                f"it {_goes(above, below, unit)} outside",
                attribute="temperature",
                above=above,
                below=below,
            )
        if sun := next((s for s in SUN if s in both), None):
            return Watched("sun.sun", f"it's {sun}", states=[SUN[sun]])
        return condition(history.find(self.hass, watch), becomes)

    def _person(self, state: State, becomes: str, become: set[str]) -> Watched:
        """Someone getting home, leaving, or arriving at one of the house's zones."""
        name = state.name
        if become & AWAY or (become & NEGATIVE and become & HOME):
            return Watched(state.entity_id, f"{name} leaves", other_than=[STATE_HOME])
        zones = [z.name for z in self.hass.states.async_all("zone") if z.entity_id != "zone.home"]
        if zone := next((z for z in zones if z.lower() in becomes.lower()), None):
            return Watched(state.entity_id, f"{name} gets to {zone}", states=[zone])
        if become & HOME:
            return Watched(state.entity_id, f"{name} gets home", states=[STATE_HOME])
        raise PromiseError(f"{name} can become: {', '.join(['home', 'away', *zones])}")

    @staticmethod
    def _everyone(words: set[str], become: set[str], people: int) -> Watched:
        """The house empty, someone home, or everyone home: how many people are in Home Assistant's home zone."""
        nobody = bool(words & {"nobody", "noone", "no"})
        if become & AWAY or nobody or (become & NEGATIVE and become & HOME):
            return Watched("zone.home", "everyone's out", below=1)
        if not become & HOME:
            raise PromiseError("Everyone can become: home, or away")
        if words & EVERYONE:
            return Watched("zone.home", "everyone's home", above=max(people - 1, 0))
        return Watched("zone.home", "someone gets home", above=0)

    def things(self, names: list[str], action: str) -> list[str]:
        """What she'll do [action] to: each name as an exact name, else everything it could mean ("the living
        room blinds"), by the words in its name, aliases, room and kind. Only what she may touch on her own.
        Raises PromiseError when there's nothing by that name, or nothing she may touch.
        """
        kinds = {
            "light": "light lights lamp lamps",
            "cover": "blind blinds curtain curtains shade shades shutter shutters cover covers",
            "fan": "fan fans",
            "switch": "switch switches plug plugs",
        }
        entities, areas = er.async_get(self.hass), ar.async_get(self.hass)
        devices = dr.async_get(self.hass)
        found: list[str] = []
        for name in names:
            wanted = _words(name) - {"the", "all", "every", "my", "our", "in"}
            exact, possible, off_limits = [], [], []
            for state in self.hass.states.async_all():
                entry = entities.async_get(state.entity_id)
                device = devices.async_get(entry.device_id) if entry and entry.device_id else None
                area_id = (entry.area_id if entry else None) or (device.area_id if device else None)
                area = areas.async_get_area(area_id) if area_id else None
                called = [state.name, *(a for a in (entry.aliases if entry else []) if isinstance(a, str))]
                kind = kinds.get(state.domain, state.domain)
                full = _words(" ".join([*called, area.name if area else "", kind]))
                same = state.entity_id == name.strip() or any(wanted == _words(c) - {"the"} for c in called)
                if not same and not (wanted and wanted <= full):
                    continue
                if not self.core.takeover.may_touch(state.entity_id) or not service_for(state.entity_id, action):
                    off_limits.append(state.name)
                elif same:
                    exact.append(state.entity_id)
                else:
                    possible.append(state.entity_id)
            if not (chosen := exact or possible):
                if off_limits:
                    raise PromiseError(
                        f"You can't promise to {action.replace('_', ' ')} {off_limits[0]}: on your own you only do lights, "
                        "switches, fans and blinds that are shared with you. Offer to tell them when it happens instead"
                    )
                raise PromiseError(f"Nothing called {name} is shared with you")
            found += [e for e in chosen if e not in found]
        if len(found) > MAX_THINGS:
            raise PromiseError(f"That's {len(found)} things: say which ones")
        return found

    def make(
        self,
        watch: str,
        becomes: str,
        message: str | None = None,
        action: str | None = None,
        things: list[str] | None = None,
        days: float = 1,
        who: str | None = None,
        device_id: str | None = None,
    ) -> dict[str, Any]:
        """Promises to tell [who] (and do something) once [watch] becomes [becomes]. Returns what she tells the
        model; nothing is promised when it's already so. Raises PromiseError when it can't be promised.
        """
        watched = self.watched(watch, becomes, who)
        do = None
        if action:
            if not things:
                raise PromiseError("Say what to do it to, by its name")
            do = {"action": action, "things": self.things(things, action)}
        doing = self._doing(do)
        if watched.matches(self.hass.states.get(watched.entity_id)):
            return {
                "promised": False,
                "already": f"It's already so: {watched.words}.",
                "note": "Say so. If they wanted something done, do it now with your other tools.",
            }
        same = {"watch": watched.as_dict(), "do": do, "who": who}
        self.items = [p for p in self.items if p.get("kept") or {k: p.get(k) for k in same} != same]
        if len(self.open()) >= MAX_OPEN:
            raise PromiseError(f"You've already made {MAX_OPEN} promises: ask which to drop")
        until = dt_util.now() + timedelta(days=min(max(days, 0.05), MAX_DAYS))
        text = " ".join((message or "").split())[: brain.MEMORY_MAX]
        self.items.append(
            {
                "id": uuid.uuid4().hex[:8],
                **same,
                "message": text,
                "device": device_id,
                "until": until.isoformat(),
                "kept": None,
                "told": False,
            }
        )
        self._changed()
        made = {"promised": True, "when": watched.words, "until": brain.when_ahead(until, dt_util.now())}
        return {**made, "then": doing} if doing else made

    def cancel(self, which: str) -> list[str]:
        """Drops the open promises [which] fits ("Sam", "the blinds", "all"). Returns them in words."""
        wanted = _words(which) - FILLER
        everything = bool(_words(which) & {"all", "everything"}) and not wanted
        dropped = [p for p in self.open() if everything or (wanted and wanted <= _words(self.describe(p)))]
        self.items = [p for p in self.items if p not in dropped]
        if dropped:
            self._changed()
        return [self.describe(p) for p in dropped]

    # ---- In words --------------------------------------------------------------------------------

    def _doing(self, do: dict[str, Any] | None) -> str:
        """What she'll do, in words: "close the Living room blinds"."""
        if not do:
            return ""
        names = [s.name if (s := self.hass.states.get(e)) else e for e in do["things"]]
        return f"{do['action'].replace('_', ' ')} {brain.joined(names)}"

    def describe(self, promise: dict[str, Any]) -> str:
        """An open promise in words: "when Sam gets home, tell Alex «Sam's home»"."""
        doing = self._doing(promise.get("do"))
        telling = f"tell {promise.get('who') or 'them'}"
        if promise.get("message"):
            telling += f" {brain.outside(promise['message'])}"
        return f"when {promise['watch']['words']}, " + (f"{doing}, and {telling}" if doing else telling)

    def context(self, talking: bool) -> str:
        """Her part of the prompt about her promises: the open ones, and the ones kept in the last day. When
        someone's [talking] to her, the ones she couldn't tell anyone about are told now.
        """
        waiting = self.open()
        kept = [p for p in self.items if p.get("kept")]
        if not waiting and not kept:
            return ""
        now = dt_util.now()
        lines = [
            f"- {self.describe(p)} (until {brain.when_ahead(dt_util.parse_datetime(p['until']) or now, now)})"
            for p in waiting
        ]
        for p in kept:
            at = dt_util.parse_datetime(p["kept"]) or now
            state = "told them" if p.get("told") else "you haven't told anyone yet, so tell them now"
            lines.append(
                f"- Kept {brain.when_words(at, now)}: {p['watch']['words']}; {state}: {brain.outside(p['said'])}"
            )
            if talking and not p.get("told"):
                p["told"] = True
                self._changed()
        return (
            "## Promises you've made\n"
            "You keep these by yourself when they happen, once; make or cancel them with make_promise.\n"
            + "\n".join(lines)
        )

    # ---- Keeping them ----------------------------------------------------------------------------

    @callback
    def _look(self, hass: HomeAssistant) -> None:
        """Whether something she waits for is already so (Home Assistant was off when it happened)."""
        for promise in self.open():
            watched = Watched(**promise["watch"])
            if watched.matches(self.hass.states.get(watched.entity_id)):
                self._keep(promise)

    @callback
    def _on_change(self, event: Event[EventStateChangedData]) -> None:
        """Something she watches changed: keeps the promises it was for."""
        old, new = event.data["old_state"], event.data["new_state"]
        for promise in self.open():
            if promise["watch"]["entity_id"] != event.data["entity_id"]:
                continue
            watched = Watched(**promise["watch"])
            if watched.any_change:
                real = [s for s in (old, new) if s and s.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN)]
                happened = len(real) == 2 and real[0].state != real[1].state
            else:
                happened = watched.matches(new) is True and watched.matches(old) is not True
            if happened:
                self._keep(promise)

    @callback
    def _keep(self, promise: dict[str, Any]) -> None:
        """It happened: marked as kept first, so it's never done twice, then done and told."""
        promise["kept"] = dt_util.now().isoformat()
        promise["said"] = promise.get("message") or ""
        self._changed()
        self.hass.async_create_task(self._carry_out(promise))

    async def _carry_out(self, promise: dict[str, Any]) -> None:
        """Does what was promised and tells them; what couldn't be done is said as it is."""
        what = promise["watch"]["words"]
        what = what[0].upper() + what[1:]
        failed = await self._do(promise)
        if failed:
            # Not the message made then: it may say it's done.
            promise["said"] = (
                f"{what}, but I couldn't {promise['do']['action'].replace('_', ' ')} {brain.joined(failed)}."
            )
        elif not promise["said"]:
            doing = self._doing(promise.get("do"))
            promise["said"] = f"{what}. You asked me to {doing}: done." if doing else f"{what}."
        promise["told"] = await self._tell(promise)
        self._changed()

    async def _do(self, promise: dict[str, Any]) -> list[str]:
        """The promised action, as herself. Returns the names of what didn't work."""
        do = promise.get("do")
        if not do:
            return []
        deed = self.core.takeover.deed(f"keeping a promise: {promise['watch']['words']}")
        failed = []
        for entity_id in do["things"]:
            state = self.hass.states.get(entity_id)
            service = service_for(entity_id, do["action"])
            try:
                # Looked at again: it may have been put on the never-touch list, or renamed, since.
                if service is None or state is None or not self.core.takeover.may_touch(entity_id):
                    raise PromiseError("she may not touch it any more")  # noqa: TRY301 - told like any failure
                await deed.act(entity_id.split(".", 1)[0], service, {"entity_id": entity_id})
            except Exception as err:  # noqa: BLE001 - one that refuses doesn't stop the rest
                _LOGGER.warning("Couldn't keep a promise to %s %s: %s", do["action"], entity_id, err)
                failed.append(state.name if state else entity_id)
        return failed

    # ---- Telling them ------------------------------------------------------------------------------

    async def _tell(self, promise: dict[str, Any]) -> bool:
        """Tells whoever asked, wherever they are now (see the top of this file). False when nobody could be
        told yet.
        """
        who = self.core.person_entity(promise.get("who"))
        out = who is not None and who.state != STATE_HOME
        if not out:
            for device in self._rooms(promise.get("device")):
                (command,) = self.core.hub.send([device], "announce", {"message": promise["said"], "chime": True})
                if await self.core.hub.collected(command, COLLECT_SECONDS):
                    return True
                self.core.hub.withdraw(command)
        phones = (self.core.around.phones_of(who.entity_id) if who else []) or self.core.alert_phones()
        return bool(await self.core.notify_phones(phones, promise["said"], f"lena-promise-{promise['id']}"))

    def _rooms(self, asked: str | None) -> list[dr.BaseDeviceEntry]:
        """The displays she can say it on now, the one it was asked on first."""
        core = self.core
        if core.presence.get("do_not_disturb"):
            return []

        def someone_there(device: dr.BaseDeviceEntry) -> bool:
            reported = core.hub.reported.get(device.id)
            return (
                reported is not None
                and reported.wall
                and reported.seen >= time.time() - OFFLINE_SECONDS
                and reported.phase in (None, "idle")
                and not core.quiet(device.id)
                and core.seeing.here_now(device.area_id, core.briefings.sensor_of(device.id)) is True
            )

        rooms = [d for d in displays(self.hass, core.entry.entry_id) if someone_there(d)]
        return sorted(rooms, key=lambda d: d.id != asked)

    def to_tell(self) -> dict[str, Any] | None:
        """A kept promise nobody could be told about, for the next time someone comes in: when whoever asked is
        home, if she knows who that was.
        """
        self.open()  # forgets the old ones
        for promise in self.items:
            if promise.get("kept") and not promise.get("told"):
                who = self.core.person_entity(promise.get("who"))
                if who is None or who.state == STATE_HOME:
                    return promise
        return None

    @staticmethod
    def late_words(promise: dict[str, Any], now: datetime) -> str:
        """Telling them later than it happened: with when that was, since "Sam just got home" isn't news now."""
        at = dt_util.as_local(dt_util.parse_datetime(promise["kept"]) or now)
        return f"I said I'd tell you: {promise['said']} That was at {brain.clock_words(at.hour * 60 + at.minute)}."

    def told(self, promise: dict[str, Any]) -> None:
        """She's told someone."""
        promise["told"] = True
        self._changed()


def service_for(entity_id: str, action: str) -> str | None:
    """The Home Assistant service for one of SERVICES on this thing ("close" on a cover is close_cover), or
    None when it can't do that.
    """
    domain = entity_id.split(".", 1)[0]
    if domain == "cover":
        # "Turn off the blinds" isn't clear enough to act on when nobody's there to ask.
        return {"open": "open_cover", "close": "close_cover"}.get(action)
    return action if action in ("turn_on", "turn_off") else None
