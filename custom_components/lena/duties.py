"""Looking after the house: what she does on her own, beside the habits she's taken over (takeover.py).

- Closing up (close_up): everyone's been out for ten minutes, so she turns off the lights and fans left on. A TV
  or speaker still playing may be for the pet, and so may the lights while she only asks first: about those she
  asks on the phones (ask_left_on, asks.py).
- Comfort (comfort): the blinds chosen in Configure close by 11 AM when today's forecast is hot, and at
  sunset before a freezing night. She leaves the thermostat alone: a setpoint from a forecast is a guess.
- Winding down (wind_down): she learns when the house goes to bed (the last light someone switches off at
  night, over the last two weeks; your bedtime in Configure until she knows) and dims bright lights to half
  thirty minutes before.
- Tidying empty rooms (tidy_rooms): a room with a motion, occupancy or presence sensor (a camera's Person
  detected included) where none has seen anyone for half an hour, nothing's playing and it isn't a bedroom at
  night. She dims its lights first, as a warning, and two minutes later turns them (and its fans) off only if
  nothing moved; anything that does puts the lights back as they were. Someone switching a light there counts
  as somebody there.
- A lamp for the pet (pet_lamp): at dusk, with everyone out and a pet at home (a household member who isn't a
  person; cameras can tell better), she turns on the lamp chosen in Configure.
- Gentle mornings (gentle_mornings): she learns when each bedroom usually wakes up (its first light switched
  on in the morning) and brightens its lights a little each minute over the fifteen minutes before. It's
  someone's bedroom, so she always asks first, whatever Configure says. Anyone switching a light there, or an
  automation changing one, stops her for the morning.
- Minding the heat (mind_heat): a window or door left open for five minutes while its room's heating runs
  pauses that heating; it goes back as it was once the room's windows and doors are all closed.
- Lights for a film (movie_lights): a film starts playing on a media player (brain.is_movie), so the lights on
  in its room that are brighter than MOVIE_PERCENT dim to it; when the film ends (the player stops or turns
  off, not a pause) they go back as they were, those nobody changed in the meantime.
- Pausing for a call (pause_for_calls): a phone's call state (the Home Assistant companion app's Phone state
  sensor, Android only) goes to a call while its owner is home, so what's playing in the rooms someone's in
  pauses; once no phone is on a call, what she paused (and nobody touched since) plays again.

Each follows Configure > What she does on her own: Just do it (she does it and tells you after), Ask first (she offers
each once, and only starts after a yes) or Off. What she did goes into her context until she's told someone, and "stop
closing up" (her taken_over_tasks tool) hands one back, until someone asks her to do it again. She only touches what she
may take over (takeover.TakeOver.may_touch): lights, fans, switches, covers, exposed to Assist and not on the
never-touch list; for a call, media players (pause and play only), exposed and not on the never-touch list (may_pause).

The household's automations come first (automations.py). She doesn't switch off what one turned on, or play or heat
again what one stopped; doesn't dim or close what one set within the hour; leaves a film's lights to an automation that
names both that player and the light; and leaves alone for two weeks what an automation put back after her.
"""

from datetime import datetime, timedelta
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.components.media_player import MediaPlayerEntityFeature
from homeassistant.const import EVENT_STATE_CHANGED
from homeassistant.core import CALLBACK_TYPE, Event, EventStateChangedData, HomeAssistant, State, callback
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er
from homeassistant.helpers.event import (
    async_call_later,
    async_track_sunset,
    async_track_time_change,
)
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import brain, history
from .const import CONF_BEDROOMS, CONF_BEDTIME, CONF_COMFORT_COVERS, CONF_PET_LAMP, DOMAIN
from .takeover import Deed

if TYPE_CHECKING:
    from .core import LenaCore  # core.py loads this module


_LOGGER = logging.getLogger(__name__)

# What she looks after, and how she says each.
DUTIES = {
    "close_up": "closing up when everyone leaves (turning off lights and fans left on)",
    "comfort": "closing the blinds on hot days and before freezing nights",
    "wind_down": "dimming bright lights before bedtime",
    "tidy_rooms": "turning off lights in empty rooms",
    "pet_lamp": "putting a lamp on at dusk for a pet home alone",
    "gentle_mornings": "brightening bedroom lights slowly before you usually get up",
    "mind_heat": "pausing the heating while a window or door is left open",
    "movie_lights": "lights for a film (dimming the room's lights when one starts, and putting them back after)",
    "pause_for_calls": "pausing for a call (the TV or music, while someone home is on the phone)",
}
ALWAYS_ASK = {"gentle_mornings"}  # someone's bedroom: she always asks first, whatever Configure says
MORNING_MINUTES = 15  # gentle mornings brighten over this long, up to the usual time
OPEN_MINUTES = 5  # a window or door open this long while the heating runs pauses it
OPENING_CLASSES = {"window", "door", "opening"}
HEATING = {"heat", "heat_cool", "auto"}
CLOSE_UP_MINUTES = 10
EMPTY_MINUTES = 30  # no one seen in a room for this long before she tidies it
WARN_MINUTES = 2  # dimmed this long, as a warning, before she switches off
WIND_DOWN_MINUTES = 30  # before bedtime
BED_EVENINGS = 14  # how many evenings she learns bedtime from
BED_LEAST = 7  # evenings needed before she trusts what she learned
DID_HOURS = 24  # what she did stays in her context this long (or until told)
PRESENCE_CLASSES = {"motion", "occupancy", "presence"}
BUSY_MEDIA = {"playing", "paused", "buffering", "on"}
LEFT_PLAYING = {"playing", "buffering", "on"}  # a player left on when everyone's out
MOVIE_PERCENT = 20  # lights brighter than this dim to it for a film
MOVIE_ENDED = {"idle", "off", "unavailable"}  # a pause isn't the end
ON_A_CALL = "offhook"  # the companion app's Phone state while a call is taken (incoming or outgoing)
CALL_STATES = {"idle", "ringing", ON_A_CALL}
HOT = {"°C": 29.0, "°F": 84.0}
FREEZING = {"°C": 0.0, "°F": 32.0}


class Duties:
    """What she looks after on her own, what she's done, and when the house goes to bed."""

    def __init__(self, hass: HomeAssistant, core: LenaCore) -> None:
        """Loaded from its store by async_start."""
        self.hass = hass
        self.core = core
        self.accepted: list[str] = []  # asking first: what someone said yes to
        self.stopped: list[str] = []  # handed back: she was told to stop, or it was unticked when it was a setting
        self.offered: list[str] = []  # asking first: what she's offered
        self.did: list[dict[str, Any]] = []  # {"at", "what", "told"}
        self.bed: dict[str, int] = {}  # evening -> minutes after noon the last light went off
        self.wound_down = ""  # the evening she last wound down
        self.dimmed: dict[str, dict[str, Any]] = {}  # area id -> {"at", "lights": {entity: brightness}}
        self.wakes: dict[str, dict[str, int]] = {}  # bedroom area -> {day: minute its first light went on}
        self.wake_times: dict[str, dict[str, int]] = {}  # bedroom area -> learned {group: minute}
        self.brightening: dict[str, str] = {}  # bedroom area -> the morning she's brightening it
        self._mornings: dict[str, Deed] = {}  # bedroom area -> this morning's brightening, one deed for all its steps
        self.paused_heat: dict[str, str] = {}  # climate -> the mode it was in before she paused it
        self.movie: dict[str, dict[str, Any]] = {}  # area -> {"player", "lights": {light: brightness before}}
        self.paused_for_call: dict[str, list[str]] = {}  # phone state sensor -> the players she paused
        self._open: dict[str, CALLBACK_TYPE] = {}  # window or door -> its "still open" timer
        self.automations = core.takeover.automations  # which come before all of this
        self._store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.duties")
        self._unsubs: list[CALLBACK_TYPE] = []
        self._close_up: CALLBACK_TYPE | None = None
        self._everyone_out = False  # and closing up has been set for it

    # ---- Settings ----------------------------------------------------------------------------

    def chosen(self, name: str) -> bool:
        """Whether it's hers to look after: not with What she does on her own off, nor handed back."""
        return self.core.takeover.on and name not in self.stopped

    def needs_yes(self, name: str) -> bool:
        """Whether she asks before doing it: always for gentle mornings, else when Configure says so."""
        return name in ALWAYS_ASK or self.core.takeover.mode == "ask"

    def allowed(self, name: str) -> bool:
        """Whether she does it now: chosen, and (when she asks first) someone said yes."""
        return self.chosen(name) and (not self.needs_yes(name) or name in self.accepted)

    def useful(self, name: str) -> bool:
        """Whether it would do anything here yet: blinds or a lamp chosen, a bedroom's waking learned."""
        if name == "comfort":
            return bool(self.core.opt(CONF_COMFORT_COVERS))
        if name == "pet_lamp":
            return bool(self.core.opt(CONF_PET_LAMP))
        if name == "gentle_mornings":
            return bool(self.wake_times)
        if name == "pause_for_calls":
            return bool(self._phones())
        return True

    def waiting(self) -> list[str]:
        """What she'd do if someone said yes (and would do something here)."""
        return [n for n in DUTIES if self.chosen(n) and self.needs_yes(n) and n not in self.accepted and self.useful(n)]

    def to_offer(self) -> list[str]:
        """What she could look after, asking first, and hasn't offered yet."""
        return [n for n in self.waiting() if n not in self.offered]

    def find(self, name: str) -> list[str]:
        """The duties whose words contain [name] ("closing up", "blinds")."""
        wanted = name.casefold().strip()
        return [n for n, words in DUTIES.items() if wanted and (wanted in words or wanted in n.replace("_", " "))]

    def start(self, names: list[str]) -> list[str]:
        """Someone said yes, or wants it back on. Returns them as words."""
        for name in names:
            if name in self.stopped:
                self.stopped.remove(name)
            if name not in self.accepted:
                self.accepted.append(name)
        self._save()
        return [DUTIES[n] for n in names]

    def stop(self, names: list[str]) -> list[str]:
        """Handed back. Returns them as words."""
        for name in names:
            if name not in self.stopped:
                self.stopped.append(name)
        self._save()
        return [DUTIES[n] for n in names]

    def offer_made(self, names: list[str]) -> None:
        """She's offered these."""
        self.offered += [n for n in names if n not in self.offered]
        self._save()

    def describe(self) -> dict[str, str]:
        """Each one she may look after here, and whether she does, for the Lena Taken over sensor and her tool."""
        out = {}
        for name, words in DUTIES.items():
            if not self.useful(name):
                continue
            if self.allowed(name):
                out[words] = "on"
            elif self.chosen(name):
                out[words] = "offered, waiting for a yes" if name in self.offered else "not offered yet"
            elif name in self.stopped:
                out[words] = "handed back"
        return out

    # ---- Starting and stopping -------------------------------------------------------------

    async def async_start(self) -> None:
        """Loads what she's done and learned, and starts looking after the house."""
        saved = await self._store.async_load() or {}
        self.accepted = saved.get("accepted") or []
        self.stopped = saved.get("stopped") or []
        self.offered = saved.get("offered") or []
        self.did = saved.get("did") or []
        self.bed = saved.get("bed") or {}
        self.wound_down = saved.get("wound_down") or ""
        self.wakes = saved.get("wakes") or {}
        self.wake_times = saved.get("wake_times") or {}
        self.paused_heat = saved.get("paused_heat") or {}
        self.movie = saved.get("movie") or {}
        self.paused_for_call = saved.get("paused_for_call") or {}
        if not self.core.takeover.on:
            return
        hass = self.hass
        self._unsubs += [
            hass.bus.async_listen(EVENT_STATE_CHANGED, self._on_change),
            async_track_time_change(hass, self._on_minute, second=15),
            async_track_time_change(hass, self._on_late_morning, hour=10, minute=45, second=0),
            async_track_sunset(hass, self._on_sunset),
            async_track_time_change(hass, self._on_night, hour=3, minute=37, second=0),
        ]
        self._unsubs.append(self.core.track_people(self._on_person))

    @callback
    def async_stop(self) -> None:
        """Stops looking after the house."""
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        if self._close_up:
            self._close_up()
            self._close_up = None
        for room in self.dimmed.values():
            if cancel := room.get("cancel"):
                cancel()
        self.dimmed.clear()
        for cancel in self._open.values():
            cancel()
        self._open.clear()

    def _save(self) -> None:
        self._store.async_delay_save(
            lambda: {
                "accepted": self.accepted,
                "stopped": self.stopped,
                "offered": self.offered,
                "did": self.did,
                "bed": self.bed,
                "wound_down": self.wound_down,
                "wakes": self.wakes,
                "wake_times": self.wake_times,
                "paused_heat": self.paused_heat,
                "movie": self.movie,
                "paused_for_call": self.paused_for_call,
            },
            2,
        )

    def _did(self, what: str) -> None:
        """Remembers what she did, to tell someone."""
        now = dt_util.now()
        self.did = [d for d in self.did if now - (dt_util.parse_datetime(d["at"]) or now) < timedelta(hours=DID_HOURS)]
        self.did.append({"at": now.isoformat(), "what": what, "told": False})
        self._save()

    async def _turn_off(self, entity_ids: list[str], why: str) -> list[str]:
        """Turns these off as herself ([why]: see takeover.Deed). Returns the names of what she turned off."""
        deed = self.core.takeover.deed(why)
        names = []
        for entity_id in entity_ids:
            try:
                await deed.act(entity_id.split(".", 1)[0], "turn_off", {"entity_id": entity_id})
            except Exception as err:  # noqa: BLE001 - one that refuses doesn't stop the rest
                _LOGGER.warning("Couldn't turn off %s: %s", entity_id, err)
                continue
            state = self.hass.states.get(entity_id)
            names.append(state.name if state else entity_id)
        return names

    def _on_now(self, entity_ids: list[str] | None = None, domains: tuple[str, ...] = ("light", "fan")) -> list[str]:
        """What's on among [entity_ids] (or every light and fan), that she may touch."""
        states = (
            [s for e in entity_ids if (s := self.hass.states.get(e)) is not None]
            if entity_ids is not None
            else [s for d in domains for s in self.hass.states.async_all(d)]
        )
        return [
            s.entity_id
            for s in states
            if s.domain in domains and s.state == "on" and self.core.takeover.may_touch(s.entity_id)
        ]

    def lights_on(self, area: str) -> list[str]:
        """The lights that are on in a room and that she may touch."""
        lights = self._on_now(self._rooms().get(area, {}).get("lights", []), ("light",))
        return [e for e in lights if not self.automations.was_put_back(e)]

    def _left_on(self, entity_ids: list[str] | None = None) -> list[str]:
        """The lights and fans that are on because someone left them on (among [entity_ids], or all): what an
        automation turned on is on because the household wants it on.
        """
        return [e for e in self._on_now(entity_ids) if not self.automations.has(e)]

    # ---- Closing up --------------------------------------------------------------------------

    @callback
    def _on_person(self, event: Event[EventStateChangedData]) -> None:
        """Everyone out: closing up in ten minutes, unless someone's back first. Ten minutes from when the last one
        left, and once: a phone on its way reports where it is every few minutes, which changes its person too.
        """
        if self.core._home_counts()[0] != 0:
            self._everyone_out = False
            if self._close_up:
                self._close_up()
                self._close_up = None
            self.hass.async_create_task(self.core.asks.withdraw("left_on"))  # they can see for themselves
        elif not self._everyone_out:
            self._everyone_out = True
            self._close_up = async_call_later(self.hass, timedelta(minutes=CLOSE_UP_MINUTES), self._on_everyone_out)

    async def _on_everyone_out(self, now: datetime) -> None:
        self._close_up = None
        await self.close_up()
        await self.ask_left_on()

    async def close_up(self) -> list[str]:
        """Turns off the lights and fans left on, if everyone's still out. Returns their names."""
        if not self.allowed("close_up") or self.core._home_counts()[0] != 0:
            return []
        # Not where a child is asleep, whom Home Assistant can't see come and go (stories.py).
        left_on = [e for e in self._left_on() if not self.core.stories.asleep_in(self._area(e))]
        names = await self._turn_off(left_on, "closing up: everyone's out")
        if names:
            self._did(f"everyone was out, so you turned off {brain.joined(names)}")
        return names

    async def ask_left_on(self) -> bool:
        """Everyone's out: asks on the phones about what's still on that closing up left alone. Whether she asked."""
        if not self.chosen("close_up") or self.core._home_counts()[0] != 0:
            return False
        left = [] if self.allowed("close_up") else self._left_on()
        left += [
            s.entity_id
            for s in self.hass.states.async_all("media_player")
            if s.state in LEFT_PLAYING and self.core.takeover.may_do(s.entity_id, "turn_off")
        ]
        left = [e for e in left if self.core.asks.may_ask_about(e)]
        names = [s.name for e in left if (s := self.hass.states.get(e))]
        if not names:
            return False
        question = f"Everyone's out, and {brain.joined(names)} {'are' if len(names) > 1 else 'is'} still on. Turn "
        question += "them off?" if len(names) > 1 else "it off?"
        return await self.core.asks.ask("left_on", question, [(e, "turn_off") for e in left])

    # ---- Comfort -----------------------------------------------------------------------------

    async def _forecast(self) -> tuple[dict[str, Any], str]:
        """Today's forecast and its temperature unit."""
        from .briefing import todays_forecast  # briefing.py loads core.py's modules; only needed here

        weather = self.hass.states.get(self.core.weather_entity) if self.core.weather_entity else None
        unit = str(weather.attributes.get("temperature_unit") or "°C") if weather else "°C"
        return await todays_forecast(self.core), unit

    async def _on_late_morning(self, now: datetime) -> None:
        await self.comfort(hot=True)

    @callback
    def _on_sunset(self) -> None:
        self.hass.async_create_task(self.at_sunset())

    async def at_sunset(self) -> None:
        """Sunset: the blinds before a freezing night, and a lamp for the pet home alone."""
        await self.comfort(hot=False)
        await self.pet_lamp()

    async def comfort(self, hot: bool) -> list[str]:
        """On a hot day (late morning) or before a freezing night (sunset), closes the chosen blinds that are
        open. Returns their names.
        """
        covers = self.core.opt(CONF_COMFORT_COVERS) or []
        if not covers or not self.allowed("comfort"):
            return []
        day, unit = await self._forecast()
        if hot:
            high = day.get("temperature")
            if not isinstance(high, (int, float)) or high < HOT.get(unit, HOT["°C"]):
                return []
            why = f"it's going to be hot today ({high:g}{unit})"
        else:
            low = day.get("templow")
            if not isinstance(low, (int, float)) or low > FREEZING.get(unit, FREEZING["°C"]):
                return []
            why = f"it's going down to {low:g}{unit} tonight"
        deed = self.core.takeover.deed(f"closing the blinds: {why}")
        names = []
        for entity_id in covers:
            state = self.hass.states.get(entity_id)
            if state is None or state.state != "open" or entity_id in self.core.takeover.never_touch():
                continue
            if self.automations.busy_with(entity_id):
                continue
            try:
                await deed.act("cover", "close_cover", {"entity_id": entity_id})
            except Exception as err:  # noqa: BLE001 - one that refuses doesn't stop the rest
                _LOGGER.warning("Couldn't close %s: %s", entity_id, err)
                continue
            names.append(state.name)
        if names:
            self._did(f"{why}, so you closed {brain.joined(names)}")
        return names

    # ---- Winding down ------------------------------------------------------------------------

    @callback
    def _on_change(self, event: Event[EventStateChangedData]) -> None:
        """A light someone switched on or off (bedtime and bedrooms waking up, learned), a window or door
        opening or closing (minding the heat), presence in a room she's dimmed (the lights go back), an automation
        changing a light she dimmed (it's that automation's).
        """
        new, old = event.data["new_state"], event.data["old_state"]
        if new is None or old is None:
            return
        theirs = self.core.takeover.by_someone(new)
        if new.domain == "media_player":
            self._player_changed(new, old)
            return
        if new.domain == "sensor" and new.entity_id.endswith("_phone_state"):
            self._phone_changed(new, old)
            return
        if new.domain == "light" and not self.core.takeover.mine(new.context):
            self._light_not_hers(new.entity_id)
            if not theirs and (area := self._area(new.entity_id)):
                self.brightening.pop(area, None)  # an automation is waking that bedroom up, or keeps it dark
        if new.domain in ("light", "fan") and not self.core.takeover.mine(new.context):
            self._changed_while_dimmed(new, old, theirs)
        if new.domain == "light" and theirs:
            at = dt_util.as_local(new.last_updated)
            self._light_by_hand(new.entity_id, old.state, new.state, at)
            if old.state == "on" and new.state == "off" and (at.hour >= 20 or at.hour < 3):
                evening, minutes = brain.after_noon(at)
                self.bed[evening] = max(minutes, self.bed.get(evening, 0))
                self._save()
        if new.domain != "binary_sensor" or new.state == old.state:
            return
        if new.attributes.get("device_class") in OPENING_CLASSES:
            self._opening(new.entity_id, new.state)
        elif self.dimmed and new.state == "on" and self._is_presence(new.entity_id):
            area = self._area(new.entity_id)
            if area in self.dimmed:
                self.hass.async_create_task(self._restore(area))

    def bedtime(self) -> int:
        """When the house goes to bed, in minutes after noon: learned from the last two weeks once she has
        enough evenings, else the bedtime in Configure.
        """
        today = dt_util.now().date()
        recent = sorted(
            m for d, m in self.bed.items() if (today - (dt_util.parse_date(d) or today)).days <= BED_EVENINGS
        )
        if len(recent) >= BED_LEAST:
            return recent[len(recent) // 2]
        hour, minute = (int(x) for x in str(self.core.opt(CONF_BEDTIME) or brain.DEFAULTS["bedtime"]).split(":")[:2])
        return ((hour - 12) % 24) * 60 + minute

    async def wind_down(self, now: datetime) -> list[str]:
        """Thirty minutes before bedtime (or a little after, once an evening), with someone home, dims lights
        brighter than half to half. Returns their names.
        """
        if not self.allowed("wind_down") or not self.core.takeover.someone_home():
            return []
        evening, minutes = brain.after_noon(now)
        past = minutes - (self.bedtime() - WIND_DOWN_MINUTES)
        if self.wound_down == evening or not 0 <= past <= 10:
            return []
        self.wound_down = evening
        self._save()
        deed = self.core.takeover.deed("dimming the lights: it's nearly bedtime")
        names = []
        for entity_id in self._on_now(domains=("light",)):
            state = self.hass.states.get(entity_id)
            brightness = state.attributes.get("brightness") if state else None
            if state is None or not isinstance(brightness, (int, float)) or brain.brightness_step(brightness) <= 50:
                continue
            if self.core.stories.asleep_in(self._area(entity_id)):
                continue  # a story is taking them down, or left them as they are
            if self.automations.busy_with(entity_id):
                continue
            try:
                await deed.act("light", "turn_on", {"entity_id": entity_id, "brightness_pct": 50})
            except Exception as err:  # noqa: BLE001 - one that refuses doesn't stop the rest
                _LOGGER.warning("Couldn't dim %s: %s", entity_id, err)
                continue
            names.append(state.name)
        if names:
            self._did(f"it was nearly bedtime, so you dimmed {brain.joined(names)}")
        return names

    # ---- Tidying empty rooms -----------------------------------------------------------------

    def _area(self, entity_id: str) -> str | None:
        """The area an entity is in: its own, or its device's."""
        entry = er.async_get(self.hass).async_get(entity_id)
        if entry is None:
            return None
        if entry.area_id:
            return entry.area_id
        device = dr.async_get(self.hass).async_get(entry.device_id) if entry.device_id else None
        return device.area_id if device else None

    def _is_presence(self, entity_id: str) -> bool:
        state = self.hass.states.get(entity_id)
        return (
            state is not None
            and state.domain == "binary_sensor"
            and state.attributes.get("device_class") in PRESENCE_CLASSES
        )

    def _rooms(self) -> dict[str, dict[str, list[str]]]:
        """Each area's presence sensors, media players, and lights and fans."""
        rooms: dict[str, dict[str, list[str]]] = {}
        for state in self.hass.states.async_all(("binary_sensor", "media_player", "light", "fan")):
            area = self._area(state.entity_id)
            if area is None:
                continue
            room = rooms.setdefault(area, {"presence": [], "media": [], "lights": []})
            if self._is_presence(state.entity_id):
                room["presence"].append(state.entity_id)
            elif state.domain == "media_player":
                room["media"].append(state.entity_id)
            elif state.domain in ("light", "fan"):
                room["lights"].append(state.entity_id)
        return rooms

    def _empty_since(self, presence: list[str]) -> datetime | None:
        """Since when none of a room's presence sensors has seen anyone, or None while one does."""
        states = [s for e in presence if (s := self.hass.states.get(e)) is not None]
        if not states or any(s.state != "off" for s in states):
            return None
        return max(s.last_changed for s in states)

    async def _looks_empty(self, area_id: str) -> bool:
        """The last check before she dims a room: whether it really looks empty. Her sensors already agree;
        camera presence (seeing.py) can say otherwise: a person or pet its cameras saw lately, or a look at the
        room's camera when she may look at one.
        """
        return not await self.core.seeing.looks_occupied(area_id)

    async def tidy_rooms(self, now: datetime) -> list[str]:
        """Dims the lights of rooms that have been empty for half an hour, as a warning. Returns the areas."""
        if not self.allowed("tidy_rooms"):
            return []
        wake, bed = self.core._wake_bed()
        dimmed = []
        for area, room in self._rooms().items():
            on = self._left_on(room["lights"])
            if area in self.dimmed or not on or not room["presence"]:
                continue
            since = self._empty_since(room["presence"])
            # Someone switched a light on there later than any sensor saw them: they were there then.
            switched_on = [s.last_changed for e in on if (s := self.hass.states.get(e)) is not None]
            if since is None or now - max(since, *switched_on) < timedelta(minutes=EMPTY_MINUTES):
                continue
            if any((s := self.hass.states.get(m)) is not None and s.state in BUSY_MEDIA for m in room["media"]):
                continue
            if brain.quiet_now(self.core.is_bedroom(area), now, wake, bed):
                continue
            if not await self._looks_empty(area):
                continue
            await self._warn(area, on)
            dimmed.append(area)
        return dimmed

    def _room(self, area: str) -> str:
        """An area as words: "the Kitchen"."""
        found = ar.async_get(self.hass).async_get_area(area)
        return f"the {found.name}" if found else "a room"

    async def _warn(self, area: str, on: list[str]) -> None:
        """Dims the room's lights (those that can be), and switches off in two minutes if nothing moves."""
        deed = self.core.takeover.deed(f"dimming the lights in {self._room(area)}: it's been empty for half an hour")
        lights: dict[str, Any] = {}
        for entity_id in on:
            state = self.hass.states.get(entity_id)
            brightness = state.attributes.get("brightness") if state else None
            lights[entity_id] = brightness
            if entity_id.startswith("light.") and isinstance(brightness, (int, float)) and brightness > 51:
                try:
                    await deed.act("light", "turn_on", {"entity_id": entity_id, "brightness_pct": 20})
                except Exception as err:  # noqa: BLE001 - it's still switched off later
                    _LOGGER.debug("Couldn't dim %s: %s", entity_id, err)

        async def off(now: datetime) -> None:
            await self._switch_off(area)

        self.dimmed[area] = {
            "at": dt_util.now(),
            "lights": lights,
            "cancel": async_call_later(self.hass, timedelta(minutes=WARN_MINUTES), off),
        }

    async def _restore(self, area: str) -> None:
        """Someone's there after all: the lights go back as they were."""
        room = self.dimmed.pop(area, None)
        if room is None:
            return
        room["cancel"]()
        await self._put_back(room["lights"], f"putting the lights in {self._room(area)} back: someone's there")

    async def _put_back(self, lights: dict[str, Any], why: str) -> None:
        """The lights she dimmed as a warning go back to their brightness."""
        deed = self.core.takeover.deed(why)
        for entity_id, brightness in lights.items():
            if not entity_id.startswith("light.") or not isinstance(brightness, (int, float)):
                continue
            try:
                await deed.act("light", "turn_on", {"entity_id": entity_id, "brightness": brightness})
            except Exception as err:  # noqa: BLE001 - one that refuses doesn't stop the rest
                _LOGGER.debug("Couldn't put %s back: %s", entity_id, err)

    @callback
    def _changed_while_dimmed(self, new: State, old: State, theirs: bool) -> None:
        """A light or fan in a room she's dimmed changed, and not by her. An automation's doing: that one's no
        longer hers to switch off or put back. Someone switching it, or changing it with their account: they're
        there, so the rest goes back. Any other change may be the light itself, reporting how far it's dimmed.
        """
        area = self._area(new.entity_id)
        if area not in self.dimmed:
            return
        switched = new.state != old.state
        lights = self.dimmed[area]["lights"]
        if theirs:
            if switched or new.context.user_id is not None:
                lights.pop(new.entity_id, None)
                self.hass.async_create_task(self._restore(area))
        elif switched or new.attributes.get("brightness") != old.attributes.get("brightness"):
            lights.pop(new.entity_id, None)

    async def _switch_off(self, area: str) -> list[str]:
        """Two minutes dimmed and nothing moved: off. What an automation turned on meanwhile (it was on already, so
        nothing changed) goes back to its brightness instead.
        """
        room = self.dimmed.pop(area, None)
        if room is None:
            return []
        where = self._room(area)
        automated = {e: level for e, level in room["lights"].items() if self.automations.has(e)}
        await self._put_back(automated, f"putting the lights in {where} back: an automation turned them on")
        names = await self._turn_off(self._left_on(list(room["lights"])), f"turning off {where}: it's still empty")
        if names:
            self._did(f"{where} had been empty for half an hour, so you turned off {brain.joined(names)}")
        return names

    # ---- Every minute ------------------------------------------------------------------------

    async def _on_minute(self, now: datetime) -> None:
        now = dt_util.as_local(now)
        await self.wind_down(now)
        await self.tidy_rooms(now)
        await self.gentle_mornings(now)

    async def _on_night(self, now: datetime) -> None:
        self.learn_wakes(dt_util.as_local(now))

    # ---- A lamp for the pet ------------------------------------------------------------------

    async def _pet_home_alone(self) -> bool:
        """Whether a pet's at home with no one: a household member who isn't a person in Home Assistant
        (Configure > Your home) means a pet lives here, and so does a pet her cameras saw in the last
        hours (seeing.py).
        """
        return bool(self.core.household) or self.core.seeing.pet_seen_lately()

    async def pet_lamp(self) -> list[str]:
        """At dusk, with everyone out and a pet home, turns on the chosen lamp. Returns its name."""
        lamp = self.core.opt(CONF_PET_LAMP)
        state = self.hass.states.get(lamp) if lamp else None
        if state is None or state.state != "off" or not self.allowed("pet_lamp"):
            return []
        if self.automations.was_put_back(lamp):
            return []
        if not self.core.people or self.core._home_counts()[0] != 0 or not await self._pet_home_alone():
            return []
        deed = self.core.takeover.deed(f"turning on {state.name}: it's dark and only a pet is home")
        try:
            await deed.act(state.domain, "turn_on", {"entity_id": state.entity_id})
        except Exception as err:  # noqa: BLE001 - tomorrow, again
            _LOGGER.warning("Couldn't turn on %s: %s", state.entity_id, err)
            return []
        household = brain.joined(self.core.household)
        self._did(f"it got dark with only {household} home, so you turned on {state.name}")
        return [state.name]

    # ---- Gentle mornings ---------------------------------------------------------------------

    def _bedrooms(self) -> list[str]:
        return list(self.core.opt(CONF_BEDROOMS) or [])

    def _light_by_hand(self, entity_id: str, before: str, after: str, at: datetime) -> None:
        """Someone switched a light on or off: in a bedroom in the morning, that's when the room wakes up, and
        it stops her brightening it.
        """
        area = self._area(entity_id)
        if area is None or area not in self._bedrooms():
            return
        self.brightening.pop(area, None)
        if before == "off" and after == "on" and 4 <= at.hour < 11:
            self.wakes.setdefault(area, {}).setdefault(at.date().isoformat(), at.hour * 60 + at.minute)
            self._save()

    def learn_wakes(self, now: datetime) -> dict[str, dict[str, int]]:
        """Learns, for each bedroom, when it usually wakes up (steady, as for taking over); forgets what's
        older than four weeks.
        """
        today = now.date()
        start = today - timedelta(days=brain.TAKE_OVER_LEARN_DAYS)
        since = max(start, dt_util.parse_date(self.core.takeover.since) or today)
        self.wake_times = {}
        for area, days in list(self.wakes.items()):
            kept = {d: m for d, m in days.items() if d >= start.isoformat()}
            self.wakes[area] = kept
            firsts: dict[Any, int | None] = {}
            day = since
            while day < today:
                firsts[day] = kept.get(day.isoformat())
                day += timedelta(days=1)
            if learned := brain.learn_habit(firsts):
                self.wake_times[area] = learned
        self._save()
        return self.wake_times

    async def gentle_mornings(self, now: datetime) -> list[str]:
        """Over the fifteen minutes before a bedroom usually wakes, brightens its lights a little each minute,
        from off to most of the way. Returns the areas brightened this minute.
        """
        if not self.allowed("gentle_mornings"):
            return []
        today = now.date().isoformat()
        done = []
        for area, groups in self.wake_times.items():
            usual = groups.get("weekend" if now.weekday() >= 5 else "weekday")
            if usual is None or area not in self._bedrooms():
                continue
            elapsed = now.hour * 60 + now.minute - (usual - MORNING_MINUTES)
            if not 0 <= elapsed <= MORNING_MINUTES:
                continue
            lights = [
                s.entity_id
                for s in self.hass.states.async_all("light")
                if self._area(s.entity_id) == area
                and self.core.takeover.may_touch(s.entity_id)
                and not self.automations.was_put_back(s.entity_id)
            ]
            if self.brightening.get(area) != today:
                # Only from the start, in a dark room: a light already on means someone's up.
                if elapsed > 1 or not lights or any((s := self.hass.states.get(e)) and s.state == "on" for e in lights):
                    continue
                self.brightening[area] = today
                self._mornings[area] = self.core.takeover.deed(
                    f"slowly brightening {self._room(area)}: it's nearly time to get up"
                )
                found = ar.async_get(self.hass).async_get_area(area)
                self._did(
                    f"it was nearly time to get up, so you slowly brightened the {found.name if found else 'bedroom'}"
                )
            percent = 5 + elapsed * 5
            for entity_id in lights:
                try:
                    await self._mornings[area].act(
                        "light", "turn_on", {"entity_id": entity_id, "brightness_pct": percent}
                    )
                except Exception as err:  # noqa: BLE001 - one that refuses doesn't stop the rest
                    _LOGGER.debug("Couldn't brighten %s: %s", entity_id, err)
            done.append(area)
        return done

    # ---- Minding the heat --------------------------------------------------------------------

    @callback
    def _opening(self, entity_id: str, state: str) -> None:
        """A window or door opened (pausing the heating there if it stays open) or closed (the heating back
        on once all of that room's are closed).
        """
        if cancel := self._open.pop(entity_id, None):
            cancel()
        if state == "on":

            async def still_open(now: datetime) -> None:
                self._open.pop(entity_id, None)
                await self.pause_heat(entity_id)

            self._open[entity_id] = async_call_later(self.hass, timedelta(minutes=OPEN_MINUTES), still_open)
        elif state == "off" and self.paused_heat:
            self.hass.async_create_task(self.resume_heat(self._area(entity_id)))

    def _climates(self, area: str | None) -> list[str]:
        return [s.entity_id for s in self.hass.states.async_all("climate") if area and self._area(s.entity_id) == area]

    async def pause_heat(self, opening: str) -> list[str]:
        """The window or door is still open: the heating in its room goes off. Returns the thermostats."""
        state = self.hass.states.get(opening)
        if state is None or state.state != "on" or not self.allowed("mind_heat"):
            return []
        deed = self.core.takeover.deed(f"pausing the heating: {state.name} was left open")
        names = []
        for entity_id in self._climates(self._area(opening)):
            climate = self.hass.states.get(entity_id)
            if climate is None or climate.state not in HEATING or not self.core.takeover.may_touch(entity_id):
                continue
            if self.automations.was_put_back(entity_id):
                continue
            try:
                await deed.act("climate", "set_hvac_mode", {"entity_id": entity_id, "hvac_mode": "off"})
            except Exception as err:  # noqa: BLE001 - one that refuses doesn't stop the rest
                _LOGGER.warning("Couldn't pause %s: %s", entity_id, err)
                continue
            self.paused_heat[entity_id] = climate.state
            names.append(climate.name)
        if names:
            self._did(
                f"{state.name} was left open with the heating on, so you paused {brain.joined(names)} until it's closed"
            )
        return names

    async def resume_heat(self, area: str | None) -> list[str]:
        """All of a room's windows and doors are closed again: its heating goes back as it was, unless someone
        switched it on meanwhile, or an automation set it.
        """
        openings = [
            s
            for s in self.hass.states.async_all("binary_sensor")
            if s.attributes.get("device_class") in OPENING_CLASSES and self._area(s.entity_id) == area
        ]
        if area is None or any(s.state == "on" for s in openings):
            return []
        deed = self.core.takeover.deed("putting the heating back: the windows and doors are closed")
        resumed = []
        for entity_id in self._climates(area):
            if (mode := self.paused_heat.pop(entity_id, None)) is None:
                continue
            climate = self.hass.states.get(entity_id)
            if climate is None or climate.state != "off" or self.automations.has(entity_id):
                continue
            try:
                await deed.act("climate", "set_hvac_mode", {"entity_id": entity_id, "hvac_mode": mode})
            except Exception as err:  # noqa: BLE001 - one that refuses doesn't stop the rest
                _LOGGER.warning("Couldn't put %s back: %s", entity_id, err)
                continue
            resumed.append(entity_id)
        self._save()
        return resumed

    # ---- Lights for a film --------------------------------------------------------------------

    @callback
    def _player_changed(self, new: State, old: State) -> None:
        """A media player changed: a film starting (the lights dim) or ending (they go back)."""
        started = new.state == "playing" and brain.is_movie(dict(new.attributes))
        was = old.state == "playing" and brain.is_movie(dict(old.attributes))
        if started and not was:
            self.hass.async_create_task(self.movie_started(new.entity_id))
        elif self.movie and (new.state in MOVIE_ENDED or (new.state == "playing" and not started)):
            self.hass.async_create_task(self.movie_ended(new.entity_id))

    async def movie_started(self, player: str) -> list[str]:
        """A film started on [player]: the lights on in its room, brighter than MOVIE_PERCENT, dim to it.
        Returns their names.
        """
        area = self._area(player)
        state = self.hass.states.get(player)
        if area is None or area in self.movie or state is None or not self.allowed("movie_lights"):
            return []
        deed = self.core.takeover.deed(f"dimming the lights: a film started on {state.name}")
        lights: dict[str, int] = {}
        names = []
        seen_to = self.automations.seen_to(player)
        for entity_id in self._on_now(self._rooms().get(area, {}).get("lights", []), ("light",)):
            light = self.hass.states.get(entity_id)
            brightness = light.attributes.get("brightness") if light else None
            if light is None or not isinstance(brightness, (int, float)):
                continue
            if brain.brightness_step(brightness) <= MOVIE_PERCENT:
                continue
            if entity_id in seen_to or self.automations.was_put_back(entity_id):
                continue
            try:
                await deed.act("light", "turn_on", {"entity_id": entity_id, "brightness_pct": MOVIE_PERCENT})
            except Exception as err:  # noqa: BLE001 - one that refuses doesn't stop the rest
                _LOGGER.warning("Couldn't dim %s: %s", entity_id, err)
                continue
            lights[entity_id] = int(brightness)
            names.append(light.name)
        if not names:
            return []
        self.movie[area] = {"player": player, "lights": lights}
        self._save()
        title = state.attributes.get("media_title")
        film = f"the film {brain.outside(title)}" if title else "a film"
        self._did(f"{film} started on {state.name}, so you dimmed {brain.joined(names)}")
        return names

    async def movie_ended(self, player: str) -> list[str]:
        """The film on [player] ended: the lights she dimmed for it go back, those nobody changed since.
        Returns the lights put back.
        """
        area = next((a for a, m in self.movie.items() if m["player"] == player), None)
        if area is None:
            return []
        room = self.movie.pop(area)
        self._save()
        deed = self.core.takeover.deed("putting the lights back: the film is over")
        restored = []
        for entity_id, brightness in room["lights"].items():
            light = self.hass.states.get(entity_id)
            if light is None or light.state != "on":
                continue  # switched off since: they're done with it
            try:
                await deed.act("light", "turn_on", {"entity_id": entity_id, "brightness": brightness})
            except Exception as err:  # noqa: BLE001 - one that refuses doesn't stop the rest
                _LOGGER.warning("Couldn't put %s back: %s", entity_id, err)
                continue
            restored.append(entity_id)
        return restored

    def _light_not_hers(self, entity_id: str) -> None:
        """Someone, or an automation, changed a light she dimmed for a film: it's theirs again, and stays as they
        left it.
        """
        for room in self.movie.values():
            if room["lights"].pop(entity_id, None) is not None:
                self._save()

    # ---- Pausing for a call --------------------------------------------------------------------

    def _phones(self) -> list[str]:
        """The companion app's Phone state sensors (Android; off in the app until switched on there)."""
        return [
            s.entity_id
            for s in self.hass.states.async_all("sensor")
            if s.entity_id.endswith("_phone_state") and s.state in CALL_STATES
        ]

    def someone_on_the_phone(self) -> bool:
        """Whether someone who's home is on a phone call now, as far as the phones say."""
        return any(
            (state := self.hass.states.get(phone)) is not None
            and state.state == ON_A_CALL
            and self._phone_owner(phone)[1]
            for phone in self._phones()
        )

    def _phone_owner(self, phone: str) -> tuple[str | None, bool]:
        """Whose phone it is, by the person whose device tracker is on the same device, and whether they're
        home: (their name or None, home). With no owner found, home is whether anyone is.
        """
        entities = er.async_get(self.hass)
        entry = entities.async_get(phone)
        trackers = (
            {
                e.entity_id
                for e in er.async_entries_for_device(entities, entry.device_id)
                if e.domain == "device_tracker"
            }
            if entry and entry.device_id
            else set()
        )
        for person in self.hass.states.async_all("person"):
            if trackers & set(person.attributes.get("device_trackers") or []):
                return person.name, person.state == "home"
        return None, self.core.takeover.someone_home()

    def may_pause(self, entity_id: str) -> bool:
        """Whether she may pause (and play again) a media player: exposed to Assist, not on the never-touch
        list, and able to pause.
        """
        state = self.hass.states.get(entity_id)
        return (
            state is not None
            and entity_id not in self.core.takeover.never_touch()
            and int(state.attributes.get("supported_features") or 0) & MediaPlayerEntityFeature.PAUSE != 0
            and history._exposed(self.hass, entity_id)
        )

    @callback
    def _phone_changed(self, new: State, old: State) -> None:
        if new.state == ON_A_CALL and old.state != ON_A_CALL:
            self.hass.async_create_task(self.call_started(new.entity_id))
        elif new.state != ON_A_CALL and old.state == ON_A_CALL:
            self.hass.async_create_task(self.call_ended(new.entity_id))

    async def call_started(self, phone: str) -> list[str]:
        """Someone home took a call: what's playing in the rooms someone's in pauses (a room nothing can
        tell about counts as someone's: she can't tell where the call is). Returns the players' names.
        """
        if not self.allowed("pause_for_calls") or phone in self.paused_for_call:
            return []
        who, home = self._phone_owner(phone)
        if not home:
            return []
        deed = self.core.takeover.deed("pausing what's playing: a phone call started")
        paused, names = [], []
        for state in self.hass.states.async_all("media_player"):
            if state.state != "playing" or not self.may_pause(state.entity_id):
                continue
            if self.automations.was_put_back(state.entity_id):
                continue
            if self.core.seeing.someone_in(self._area(state.entity_id)) is False:
                continue
            try:
                await deed.act("media_player", "media_pause", {"entity_id": state.entity_id})
            except Exception as err:  # noqa: BLE001 - one that refuses doesn't stop the rest
                _LOGGER.warning("Couldn't pause %s: %s", state.entity_id, err)
                continue
            paused.append(state.entity_id)
            names.append(state.name)
        if not paused:
            return []
        self.paused_for_call[phone] = paused
        self._save()
        self._did(f"{who or 'someone'} took a phone call, so you paused {brain.joined(names)} until it was over")
        return names

    async def call_ended(self, phone: str) -> list[str]:
        """The call's over: once no phone is on a call, what she paused plays again, if it's still paused by
        her (nobody stopped, played or changed it since). Returns the players played again.
        """
        if not self.paused_for_call:
            return []
        if any((s := self.hass.states.get(p)) and s.state == ON_A_CALL for p in self._phones() if p != phone):
            return []  # another call's still on: everything waits for it
        players = {p for paused in self.paused_for_call.values() for p in paused}
        self.paused_for_call.clear()
        self._save()
        deed = self.core.takeover.deed("playing what was paused: the phone call is over")
        played = []
        for entity_id in sorted(players):
            state = self.hass.states.get(entity_id)
            if state is None or state.state != "paused" or not self.core.takeover.mine(state.context):
                continue
            if self.automations.has(entity_id):
                continue  # one that pauses it too, and plays it again itself or doesn't
            try:
                await deed.act("media_player", "media_play", {"entity_id": entity_id})
            except Exception as err:  # noqa: BLE001 - one that refuses doesn't stop the rest
                _LOGGER.warning("Couldn't play %s again: %s", entity_id, err)
                continue
            played.append(entity_id)
        return played

    # ---- What she says about it ----------------------------------------------------------------

    def context(self, talking: bool) -> str:
        """What she did on her own lately (to tell them), and (asking first) what she could look after."""
        if not self.core.takeover.on:
            return ""
        lines = []
        untold = [d for d in self.did if not d.get("told")]
        if untold:
            lines.append(
                "What you did on your own lately, and haven't told anyone yet (mention it in passing when it fits, "
                "once): "
                + "; ".join(
                    f"at {brain.clock_words((at := dt_util.as_local(dt_util.parse_datetime(d['at']) or dt_util.now())).hour * 60 + at.minute)}, {d['what']}"
                    for d in untold
                )
                + "."
            )
        offers = [DUTIES[n] for n in self.waiting()]
        if offers:
            lines.append(
                "You could also look after these, if they'd like: " + "; ".join(offers) + ". Offer lightly when it "
                "fits; only once someone says yes, start it with taken_over_tasks."
            )
        if talking and (untold or offers):
            for d in untold:
                d["told"] = True
            self.offer_made([n for n in DUTIES if DUTIES[n] in offers])
        return "\n".join(lines)

    def to_tell(self) -> list[dict[str, Any]]:
        """What she did on her own and hasn't told anyone yet."""
        return [d for d in self.did if not d.get("told")] if self.core.takeover.on else []

    def tell_done(self, items: list[dict[str, Any]]) -> None:
        """She's told them."""
        for item in items:
            item["told"] = True
        self._save()
