"""Speaking up when something clearly isn't normal in the house, without anyone choosing what to watch.

She learns what's normal from Home Assistant's own history (normal.py has the rules), says nothing until she has known
the house for two weeks, and then tells the phones chosen for alerts, and whoever comes into a room with a display:

- open     a door to outside, the garage, a lock, a valve, the freezer's door or a plug with an iron on it has been
           open or on for far longer than it ever was
- odd      a door to outside opens at an hour of the night when none ever does, with nobody up, coming or going
- empty    a door opens or something moves while everyone's out, where that never happens
- still    someone's home and nobody has stirred, long after the latest morning
- temperature   a fridge, a freezer or a room is far from any temperature it has had
- used     the house has used far more electricity, gas or water today than it ever had by this time
- flows    water has been running for hours without a break: a toilet, a pipe
- stopped  something that's always on, such as a freezer, has had no power for hours

What she watches she finds herself: outside doors by what someone chose for the worries and for when everyone leaves, by
their type and by their name; movement by the sensors in the rooms; the meters from Home Assistant's energy dashboard.
What's a worry already (Configure > Worries and alerts) isn't told twice.

**That's normal** on the notification, or said to her (her thats_normal tool), keeps her quiet about that for four
weeks, and the second time for a year. She learns from it anyway: what happened once in the last four weeks is normal.

She's no alarm system: she needs days to know a sensor, waits a few minutes for someone's phone to say they're home, and
would rather miss something than cry wolf. Smoke, gas and leaks are emergency.py's, and never wait for any of this.

Everything stays in Home Assistant: a short summary of each day for four weeks, in her own store.
"""

from collections import deque
from collections.abc import Iterable
from datetime import date, datetime, timedelta
import logging
import re
from typing import TYPE_CHECKING, Any, cast
import uuid

from homeassistant.const import STATE_HOME, STATE_UNAVAILABLE, STATE_UNKNOWN, UnitOfTemperature
from homeassistant.core import CALLBACK_TYPE, Event, EventStateChangedData, HomeAssistant, State, callback
from homeassistant.helpers import area_registry as ar, entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import (
    TrackStates,
    async_call_later,
    async_track_state_change_filtered,
    async_track_time_change,
    async_track_time_interval,
)
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import TemperatureConverter

from . import brain, choices, history, normal, seeing
from .asks import EVENT_ACTION
from .const import CONF_LEAVE_CHECKS, CONF_LOCAL_WEATHER, CONF_UNUSUAL, DOMAIN, SIGNAL_UPDATED

if TYPE_CHECKING:
    from .core import LenaCore  # core.py loads this module


_LOGGER = logging.getLogger(__name__)

LOOK_MINUTES = 5
SETTLE_MINUTES = 15  # after Home Assistant starts, sensors come back one by one
ODD_WAIT_MINUTES = 3  # a door in the night: this long for someone's phone to say they've come or gone
MOVES_WITHIN_MINUTES = 15  # nobody home: movement counts when something moves twice within this
UP_MINUTES = (60, 10)  # somebody's up in the night when things moved this many times, this long before the door
UP_MOVES = 3
AFTER_BEDTIME_MINUTES = 90  # the night starts this long after bedtime, and ends an hour before the morning
WARM_MINUTES = 60  # a temperature has to stay that way
AWAY_HOURS = 24  # with everyone away this long, cold rooms are how they left them ...
FROST_C = 7.0  # ... until the pipes might freeze
MOST_A_DAY = 2  # of what can wait; the rest is rare by itself
AGAIN_HOURS = 12  # the same thing isn't noticed twice within this
FORGET_HOURS = 12  # what happened at one moment is news for this long
SAY_HOURS = 6  # and worth saying aloud for this long
FINE_DAYS = (28, 365)  # That's normal: quiet about it for this long, and the second time
KEEP = 20  # what she noticed, on the sensor and for the notification's button
FINE = "LENA_FINE_"  # the button

# Kinds that go on until they're over; the others happened at one moment.
LASTING = ("open", "still", "temperature", "flows", "stopped")

# Whole words in a name. A door in the house (the bathroom's) can stand open for as long as it likes.
TO_OUTSIDE = re.compile(
    r"\b(front|back|side|main|entry|entrance|entryway|exterior|outside|patio|porch|deck|balcony|terrace|garden|yard|"
    r"backyard|garage|gate|street|sliding|mudroom)\b"
)
INSIDE = re.compile(r"\b(bedroom|bathroom|bath|closet|pantry|cupboard|cabinet|drawer|laundry|office|mailbox|safe)\b")
COLD = re.compile(r"\b(fridge|refrigerator|freezer|deep freeze|icebox)\b")
HOT = re.compile(r"\b(iron|oven|stove|cooktop|hob|space heater|heater|kettle|straightener|curling iron|hot plate)\b")
OUTDOORS = re.compile(
    r"\b(outdoor|outside|exterior|yard|backyard|front yard|driveway|garden|patio|porch|deck|balcony|terrace|street|"
    r"doorbell|pool|weather)\b"
)
# Temperatures that go up and down by themselves, or aren't a room's.
NO_ROOM = re.compile(
    r"\b(oven|grill|bbq|smoker|meat|probe|water|boiler|flow|return|supply|pool|spa|tub|sauna|printer|nozzle|bed|cpu|"
    r"gpu|chip|soc|processor|battery|device|target|setpoint|feels|dew|garage|attic|loft|shed|greenhouse|sunroom|"
    r"conservatory|crawlspace|crawl space|vent|duct|dryer|solar|inverter|charger)\b"
)
DOOR_CLASSES = {"door", "garage_door", "opening", "lock", "garage", "gate"}
METERS = ("electricity", "gas", "water")


def _words(state: State) -> str:
    return f"{state.name} {state.entity_id.split('.', 1)[1]}".lower().replace("_", " ").replace("-", " ")


def _name(state: State) -> str:
    """What someone calls it: the freezer, not "Freezer Power"."""
    short = re.sub(
        r"\s+(active )?(power|temperature|contact|door sensor|motion|occupancy)$", "", state.name, flags=re.I
    )
    return short or state.name


def _length(minutes: float) -> str:
    return history._length(timedelta(minutes=int(minutes)))


def _there(state: State | None) -> bool:
    """Whether it says anything now."""
    return state is not None and state.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN)


class Unusual:
    """What's normal here, and what isn't right now."""

    def __init__(self, hass: HomeAssistant, core: LenaCore) -> None:
        """Loaded from its store by async_start."""
        self.hass = hass
        self.core = core
        self.days: dict[str, normal.Day] = {}  # by date, the last four weeks (normal.summary)
        # From Home Assistant's long-term statistics, every night: {"bands": {entity: [low, high]}, "rests": {entity:
        # hours}, "used": {meter: [[24 hours] of each day]}, "flow": the longest water ran, in hours}
        self.learned: dict[str, Any] = {}
        # {"id", "kind", "entity_id", "at", "words", "urgent", "told", "said", "over"}, newest first. Only the last
        # AGAIN_HOURS to FORGET_HOURS of it matter; the rest is for the sensor.
        self.noticed: list[dict[str, Any]] = []
        self.fine: dict[str, dict[str, Any]] = {}  # "kind|entity" -> {"until", "times"}: someone said that's normal
        self.today: dict[str, Any] = {"date": "", "told": 0}
        self._doors: dict[str, bool] = {}  # doors to outside, and whether each is a window
        self._movement: list[str] = []
        self._moves: deque[tuple[datetime, str]] = deque(maxlen=200)
        self._off_since: dict[str, datetime] = {}  # temperatures that are far off, since when
        self._started = dt_util.utcnow()
        self._store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.unusual")
        self._unsubs: list[CALLBACK_TYPE] = []
        self._timers: set[CALLBACK_TYPE] = set()

    @property
    def on(self) -> bool:
        """Whether she does this at all (Configure > Worries and alerts > Tell us when something's unusual)."""
        return bool(self.core.opt(CONF_UNUSUAL))

    async def async_start(self) -> None:
        """Loads what she knows, and starts learning and looking."""
        saved = await self._store.async_load() or {}
        self.days = saved.get("days") or {}
        self.learned = saved.get("learned") or {}
        self.noticed = saved.get("noticed") or []
        self.fine = saved.get("fine") or {}
        self.today = saved.get("today") or self.today
        if not self.on:
            return
        self._find()
        self._unsubs += [
            async_track_state_change_filtered(
                self.hass, TrackStates(False, set(), {"binary_sensor", "cover", "lock"}), self._on_change
            ).async_remove,
            async_track_time_interval(self.hass, self._on_look, timedelta(minutes=LOOK_MINUTES)),
            async_track_time_change(self.hass, self._on_hour, minute=25, second=0),  # after the hour's statistics
            async_track_time_change(self.hass, self._on_night, hour=3, minute=37, second=0),
            self.hass.bus.async_listen(EVENT_ACTION, self._on_action),
        ]
        if not self.days:
            self._later(SETTLE_MINUTES, self.async_learn)

    @callback
    def async_stop(self) -> None:
        """Stops looking."""
        for cancel in [*self._unsubs, *self._timers]:
            cancel()
        self._unsubs.clear()
        self._timers.clear()

    def _save(self) -> None:
        self._store.async_delay_save(
            lambda: {
                "days": self.days,
                "learned": self.learned,
                "noticed": self.noticed,
                "fine": self.fine,
                "today": self.today,
            },
            2,
        )
        async_dispatcher_send(self.hass, SIGNAL_UPDATED)

    @callback
    def _later(self, minutes: float, action: Any, *args: Any) -> None:
        """Runs [action] in a while, unless she's unloaded before."""

        async def run(now: datetime) -> None:
            self._timers.discard(cancel)
            await action(*args)

        cancel = async_call_later(self.hass, timedelta(minutes=minutes), run)
        self._timers.add(cancel)

    # ---- What there is to watch ------------------------------------------------------------------

    def _find(self) -> None:
        """The doors to outside and the movement sensors, as the house is now."""
        chosen = {*self.core.worries, *(self.core.opt(CONF_LEAVE_CHECKS) or [])}
        self._doors = {}
        self._movement = []
        for state in choices._there(self.hass, "binary_sensor", "cover", "lock"):
            kind, words = state.attributes.get("device_class"), _words(state)
            if kind == "window":
                self._doors[state.entity_id] = True
            elif state.domain == "lock" or (
                kind in DOOR_CLASSES
                and not COLD.search(words)
                and (
                    state.entity_id in chosen
                    or kind in {"garage_door", "garage", "gate"}
                    or (TO_OUTSIDE.search(words) and not INSIDE.search(words))
                )
            ):
                self._doors[state.entity_id] = False
            elif kind in seeing.ROOM_CLASSES and state.domain == "binary_sensor" and self._indoors(state, words):
                self._movement.append(state.entity_id)

    def _indoors(self, state: State, words: str) -> bool:
        """Whether a movement sensor is in one of the rooms, and doesn't only see the pets."""
        area = ar.async_get(self.hass).async_get_area(seeing.camera_area(self.hass, state.entity_id) or "")
        return (
            area is not None
            and not OUTDOORS.search(f"{area.name.lower()} {words}")
            and seeing.kind_of(self.hass, state.entity_id) != seeing.PET
        )

    def _left_open(self) -> dict[str, bool]:
        """What shouldn't be open or on much longer than ever, and whether it can't wait (the freezer's door, an iron).
        Windows are left out: the first warm day of spring isn't news. So are the worries: she tells those herself.
        """
        out = {entity_id: False for entity_id, window in self._doors.items() if not window}
        for state in choices._there(self.hass, "binary_sensor", "valve", "switch"):
            words = _words(state)
            if state.domain == "valve":
                out[state.entity_id] = False
            elif (
                state.domain == "switch"
                and HOT.search(words)
                or state.attributes.get("device_class") in {"door", "opening"}
                and COLD.search(words)
            ):
                out[state.entity_id] = True
        return {entity_id: now for entity_id, now in out.items() if entity_id not in self.core.worries}

    def _temperatures(self) -> list[str]:
        """The fridges and freezers, and one temperature or more for each room."""
        local = self.core.opt(CONF_LOCAL_WEATHER) or []
        registry = er.async_get(self.hass)
        out = []
        for state in choices._there(self.hass, "sensor"):
            if state.attributes.get("device_class") != "temperature" or state.entity_id in local:
                continue
            words = _words(state)
            entry = registry.async_get(state.entity_id)
            room = seeing.area_of(self.hass, state.entity_id)
            area = ar.async_get(self.hass).async_get_area(room) if room else None
            if COLD.search(words) or (
                area is not None
                and not NO_ROOM.search(f"{area.name.lower()} {words}")
                and not OUTDOORS.search(f"{area.name.lower()} {words}")
                and (entry is None or entry.platform != "mobile_app")
            ):
                out.append(state.entity_id)
        return out

    def _powers(self) -> list[str]:
        """Every plug and circuit that measures its power."""
        return [s.entity_id for s in choices._there(self.hass, "sensor") if s.attributes.get("device_class") == "power"]

    async def _meters(self) -> dict[str, dict[str, int]]:
        """What the house uses, from the energy dashboard's settings: {"electricity": {statistic: 1 or -1}, ...}. With
        solar panels it's what comes from the grid and the roof, less what goes back, so a cloudy day isn't news.
        """
        if "energy" not in self.hass.config.components:
            return {}
        from homeassistant.components.energy.data import async_get_manager

        # From Home Assistant 2027.1 on it's "sources", and each says what it measures; 2026.12 has "energy_sources",
        # with that in the type. Once 2027.1 is the oldest Lena supports, only the new one stays.
        prefs = cast(dict[str, Any], (await async_get_manager(self.hass)).data or {})
        out: dict[str, dict[str, int]] = {}
        for source in prefs.get("sources", prefs.get("energy_sources", [])):
            kind = str(source["type"])
            meter = source.get("resource") or ("electricity" if kind in ("grid", "solar", "battery") else kind)
            # "home" is the house's total, which the others already add up to.
            if meter in METERS and kind != "home":
                for key, sign in (("stat_energy_from", 1), ("stat_energy_to", -1)):
                    if statistic := source.get(key):
                        out.setdefault(meter, {})[str(statistic)] = sign
        return out

    # ---- Learning --------------------------------------------------------------------------------

    async def _on_night(self, now: datetime) -> None:
        await self.async_learn()

    async def async_learn(self) -> None:
        """Reads the days she doesn't have yet from the recorder, and four weeks of statistics. What can't be read
        leaves what she knew as it was, for tomorrow night.
        """
        self._find()
        today = dt_util.now().date()
        oldest = today - timedelta(days=normal.LEARN_DAYS)
        self.days = {day: s for day, s in self.days.items() if day >= oldest.isoformat()}
        last = dt_util.parse_date(max(self.days, default=""))
        day = last + timedelta(days=1) if last else oldest
        try:
            while day < today:
                if (found := await self._read_day(day)) is not None:
                    self.days[day.isoformat()] = found
                day += timedelta(days=1)
            await self._read_statistics()
        except Exception as err:  # noqa: BLE001 - the recorder is off or busy: tomorrow night, again
            _LOGGER.debug("Couldn't read what's normal: %s", err)
        self._save()

    async def _read_day(self, day: date) -> normal.Day | None:
        """One day in short, or None when the recorder has nothing from before it."""
        start = dt_util.start_of_local_day(day)
        end = dt_util.start_of_local_day(day + timedelta(days=1))
        people = self.core.people
        things = list(dict.fromkeys([*self._doors, *self._movement, *self._left_open()]))
        changes = await history._between(self.hass, [*people, *things], start - timedelta(days=1), end)

        def known(entity_id: str) -> bool:
            """Whether the recorder knew it when the day began."""
            said = next((s for s in changes.get(entity_id, []) if s.state not in history.QUIET), None)
            return said is not None and said.last_changed <= start

        periods = {e: history._periods(changes[e], history.ACTIVE) for e in things if known(e)}
        if not periods:
            return None
        home = [history._periods(changes[p], {STATE_HOME}) for p in people if known(p)]
        # Without everyone's whereabouts she can't tell that nobody was home.
        empty = normal.empty_times(home, start, end) if people and len(home) == len(people) else []
        doors = [e for e, window in self._doors.items() if not window]
        return normal.summary(start, end, dt_util.get_default_time_zone(), periods, doors, empty)

    async def _read_statistics(self) -> None:
        """What's normal for temperatures, meters and what's always on, from Home Assistant's hourly statistics, which
        it keeps for good: she knows these from the first day. The last day is left out, so what's going wrong now
        isn't learned as normal, and what she's telling about keeps what was normal before.
        """
        start = dt_util.start_of_local_day() - timedelta(days=normal.LEARN_DAYS)
        lately = dt_util.utcnow() - timedelta(days=1)
        held = {f["entity_id"] for f in self.now()}
        before = self.learned
        bands, rests = {}, {}
        for entity_id, hours in (await self._hours(self._temperatures(), start, lately, "mean")).items():
            state = self.hass.states.get(entity_id)
            fahrenheit = state is not None and state.attributes.get("unit_of_measurement") == "°F"
            margin = normal.MARGIN_F if fahrenheit else normal.MARGIN_C
            if usual := normal.band(list(hours.values()), margin):
                bands[entity_id] = list(usual)
        for entity_id, hours in (await self._hours(self._powers(), start, lately, "max")).items():
            if (rest := normal.usual_rest(list(hours.values()))) is not None:
                rests[entity_id] = rest
        for learned, kept in ((bands, before.get("bands") or {}), (rests, before.get("rests") or {})):
            learned.update({e: kept[e] for e in held if e in kept})
        used, flow = {}, None
        for meter, hours in (await self._used(start, dt_util.start_of_local_day())).items():
            used[meter] = self._by_day(hours)
            if meter == "water":
                flow = normal.usual_flow([u for at, u in sorted(hours.items()) if at < lately])
        self.learned = {"bands": bands, "rests": rests, "used": used, "flow": flow}

    @staticmethod
    def _by_day(hours: dict[datetime, float]) -> list[list[float]]:
        """Each whole day's 24 hours, from midnight."""
        days: dict[date, list[float]] = {}
        for at, used in hours.items():
            local = dt_util.as_local(at)
            days.setdefault(local.date(), [0.0] * 24)[local.hour] += used
        return list(days.values())

    async def _hours(
        self, statistics: Iterable[str], start: datetime, end: datetime, value: str
    ) -> dict[str, dict[datetime, float]]:
        """The mean, max or change of each of these for every hour that has one."""
        ids = set(statistics)
        if not ids or "recorder" not in self.hass.config.components:
            return {}
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.statistics import statistics_during_period

        # One unit for each, so meters can be added up. A temperature stays in the unit its sensor shows.
        units = {"energy": "kWh", "volume": "m³", "power": "W"}
        rows = await get_instance(self.hass).async_add_executor_job(
            statistics_during_period, self.hass, start, end, ids, "hour", units, {value}
        )
        return {
            statistic: {
                dt_util.utc_from_timestamp(row["start"]): float(found)
                for row in hours
                if isinstance(found := row.get(value), (int, float))
            }
            for statistic, hours in rows.items()
        }

    async def _used(self, start: datetime, end: datetime) -> dict[str, dict[datetime, float]]:
        """What each meter counted for every hour, never below nothing."""
        meters = await self._meters()
        hours = await self._hours((s for of in meters.values() for s in of), start, end, "change")
        out: dict[str, dict[datetime, float]] = {}
        for meter, statistics in meters.items():
            # An hour that one of them has no figure for yet isn't an hour of using less.
            each = [hours.get(s, {}) for s in statistics]
            whole = set(each[0]).intersection(*each[1:])
            out[meter] = {
                at: max(sum(sign * hours[s][at] for s, sign in statistics.items()), 0.0) for at in sorted(whole)
            }
        return out

    # ---- Looking ---------------------------------------------------------------------------------

    def _ready(self) -> bool:
        """Whether she's looking now: not while the sensors come back after a restart, nor in an emergency."""
        settled = dt_util.utcnow() - self._started >= timedelta(minutes=SETTLE_MINUTES)
        return self.on and settled and not self.core.emergency.holding

    async def _on_look(self, at: datetime) -> None:
        await self.look()

    async def look(self) -> None:
        """Looks at what can be seen from how things are now, and tells what's waiting."""
        if not self._ready():
            return
        self._find()
        await self._over()
        for entity_id, now in self._left_open().items():
            await self._look_open(entity_id, now)
        await self._look_still()
        for entity_id, usual in (self.learned.get("bands") or {}).items():
            await self._look_temperature(entity_id, usual)
        for finding in self.now():
            await self._tell(finding)

    async def _look_open(self, entity_id: str, now: bool) -> None:
        """Whether a door, a lock, a valve or an iron has been open or on for far too long."""
        state = self.hass.states.get(entity_id)
        if state is None or state.state not in history.ACTIVE or self.core.snoozed(entity_id):
            return
        minutes = (dt_util.utcnow() - state.last_changed).total_seconds() / 60
        days = list(self.days.values())
        limit = normal.too_long(days, entity_id, bool(COLD.search(_words(state))))
        if limit is None or minutes < limit or self._told_beside(entity_id):
            return
        most = normal.longest(days, entity_id)
        how = {"lock": "unlocked", "switch": "on"}.get(state.domain, "open")
        if state.attributes.get("device_class") == "lock":
            how = "unlocked"
        usual = f"The longest in the last four weeks was {_length(most)}." if most else "It usually never is."
        nobody = self._empty_since() is not None
        words = f"{_name(state)} has been {how} for {_length(minutes)}. {usual}" + (" Nobody's home." if nobody else "")
        await self._notice("open", entity_id, words, now or nobody or self.core.outside_waking_hours())

    def _told_beside(self, entity_id: str) -> bool:
        """Whether she's noticed the same door already, by its lock or its other sensor."""
        area = seeing.area_of(self.hass, entity_id)
        return any(
            f["kind"] == "open"
            and f["entity_id"] != entity_id
            and area is not None
            and area == seeing.area_of(self.hass, f["entity_id"])
            for f in self.now()
        )

    async def _look_still(self) -> None:
        """Whether someone's home and nobody has stirred, though it's long past the latest morning."""
        now = dt_util.now()
        by = normal.still_by(list(self.days.values()))
        minute = now.hour * 60 + now.minute
        if by is None or not by <= minute < normal.STILL_UNTIL:
            return
        home = [s.name for s in self._people() if s.state == STATE_HOME]
        sensors = [s for e in self._movement if (s := self.hass.states.get(e)) is not None and _there(s)]
        lately = [s for s in sensors if dt_util.utcnow() - s.last_changed < timedelta(hours=36)]
        if not home or len(lately) < 2 or self._stirred(now):  # sensors that never change can't tell
            return
        latest = brain.clock_words(by - normal.STILL_MARGIN)
        who = brain.joined(home)
        words = (
            f"Nobody has stirred yet today, and {who} {'is' if len(home) == 1 else 'are'} home. In the last four weeks "
            f"someone was always up by {latest}. Is everything all right?"
        )
        await self._notice("still", sensors[0].entity_id, words, True)

    def _stirred(self, now: datetime) -> bool:
        """Whether anything says that someone is up: movement, a door, the TV, or talking to her."""
        morning = dt_util.start_of_local_day() + timedelta(minutes=normal.EARLIEST)
        if self.core.talking_on and self.core.talking_on[1] >= morning:
            return True
        players = self.hass.states.async_entity_ids("media_player")
        return any(
            (s := self.hass.states.get(e)) is not None
            and _there(s)
            and (s.last_changed >= morning or (e in self._movement and s.state in history.ACTIVE))
            for e in [*self._movement, *self._doors, *players]
        )

    async def _look_temperature(self, entity_id: str, usual: list[float]) -> None:
        """Whether a fridge, a freezer or a room has been far off for an hour."""
        state = self.hass.states.get(entity_id)
        try:
            value = float(state.state) if state else None
        except ValueError:
            value = None
        if state is None or value is None or usual[0] <= value <= usual[1] or self._explained(state, value, usual):
            self._off_since.pop(entity_id, None)
            return
        since = self._off_since.setdefault(entity_id, dt_util.utcnow())
        if dt_util.utcnow() - since < timedelta(minutes=WARM_MINUTES):
            return
        warm = value > usual[1]
        fahrenheit = state.attributes.get("unit_of_measurement") == "°F"
        # The band has room beyond what it ever was; what she says is only that it's never like this.
        cold = COLD.search(_words(state))
        words = (
            f"{_name(state)} is at {value:g}{'°F' if fahrenheit else '°C'}. That's far {'warmer' if warm else 'colder'} "
            "than it has been in the last four weeks."
        )
        await self._notice("temperature", entity_id, words, bool(cold))

    def _explained(self, state: State, value: float, usual: list[float]) -> bool:
        """Whether a room's temperature is what anyone would expect: a hot day, or a house left cold on purpose while
        everyone's away. Never for a fridge or a freezer.
        """
        if COLD.search(_words(state)):
            return False
        unit = state.attributes.get("unit_of_measurement") or UnitOfTemperature.CELSIUS
        if value > usual[1]:
            weather = self.core.weather_now() or {}
            outside, its_unit = weather.get("temperature"), weather.get("unit") or unit
            if not isinstance(outside, (int, float)):
                return True  # she can't tell a heat wave from a heater
            return TemperatureConverter.convert(outside, its_unit, unit) > usual[1] - (usual[1] - usual[0]) / 2
        away = self._empty_since()
        long = away is not None and dt_util.utcnow() - away > timedelta(hours=AWAY_HOURS)
        return long and TemperatureConverter.convert(value, unit, UnitOfTemperature.CELSIUS) > FROST_C

    async def _on_hour(self, at: datetime) -> None:
        await self.look_at_meters()

    async def look_at_meters(self) -> None:
        """Every hour, once Home Assistant has added up the last one: the meters, and what's always on."""
        if not self._ready():
            return
        try:
            await self._look_stopped()
            await self._look_used()
        except Exception as err:  # noqa: BLE001 - the recorder is busy: in an hour, again
            _LOGGER.debug("Couldn't read the meters: %s", err)

    def _last_hour(self) -> datetime:
        """The start of the last whole hour."""
        return dt_util.utcnow().replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)

    @staticmethod
    def _in_a_row(hours: dict[datetime, float], last: datetime) -> list[float]:
        """What was measured each hour up to [last], back to the first hour that's missing: nothing measured says
        nothing.
        """
        out = []
        while last in hours:
            out.append(hours[last])
            last -= timedelta(hours=1)
        return out[::-1]

    async def _look_stopped(self) -> None:
        """Whether something that's always on has had no power for hours."""
        rests: dict[str, int] = self.learned.get("rests") or {}
        last = self._last_hour()
        peaks = await self._hours(rests, last - timedelta(hours=24), last + timedelta(hours=1), "max")
        found = []
        for entity_id, hours in peaks.items():
            state = self.hass.states.get(entity_id)
            run = normal.stopped(rests[entity_id], self._in_a_row(hours, last))
            if run and state is not None and _there(state) and self._watts(state) <= normal.IDLE_WATTS:
                found.append((run, state))
        if not found:
            return
        # A tripped breaker stops several at once: that's one thing to tell.
        found.sort(key=lambda each: (-each[0], _name(each[1])))
        hours_off = found[0][0]
        rest = rests[found[0][1].entity_id]
        names = brain.joined([_name(state) for _, state in found[:4]])
        one = len(found) == 1
        usual = f"never rests longer than {_length(60 * rest)}" if rest else "is always on"
        words = f"{names} {'has' if one else 'have'} had no power for {_length(60 * hours_off)}." + (
            f" It {usual}." if one else " They're usually always on."
        )
        await self._notice("stopped", found[0][1].entity_id, words, True)

    @staticmethod
    def _watts(state: State) -> float:
        """The power it says it uses now, 0 when that's no number."""
        try:
            value = float(state.state)
        except ValueError:
            return 0.0
        return value * 1000 if state.attributes.get("unit_of_measurement") == "kW" else value

    async def _look_used(self) -> None:
        """Whether the house has used far more than ever by this time, or water hasn't stopped running."""
        last = self._last_hour()
        midnight = dt_util.start_of_local_day()
        for meter, hours in (
            await self._used(min(midnight, last - timedelta(hours=36)), last + timedelta(hours=1))
        ).items():
            flow = self.learned.get("flow") if meter == "water" else None
            if flow is not None and (run := normal.never_stops(flow, self._in_a_row(hours, last))):
                words = (
                    f"Water has been running for {run} hours without a break. In the last four weeks it never ran "
                    f"longer than {_length(60 * flow)}. A toilet or a tap, maybe?"
                )
                await self._notice("flows", "water", words, True)
                continue
            before = (self.learned.get("used") or {}).get(meter) or []
            today = [0.0] * (dt_util.as_local(last).hour + 1)
            for at, used in hours.items():
                if at >= midnight:
                    today[dt_util.as_local(at).hour] += used
            if last >= midnight and (much := normal.used_too_much(before, today)):
                now, most = much
                times = f"{now / most:.1f}".removesuffix(".0") + " times as much" if most > 0 else "far more"
                words = (
                    f"The house has used {times} {meter} today {'as' if most > 0 else 'than'} it ever had by this time in "
                    "the last four weeks."
                )
                await self._notice("used", meter, words, False)

    # ---- As it happens ---------------------------------------------------------------------------

    def _people(self) -> list[State]:
        return [s for p in self.core.people if (s := self.hass.states.get(p)) is not None]

    def _empty_since(self) -> datetime | None:
        """Since when everyone has been out, or None: someone's home, or she can't tell."""
        people = self._people()
        if not people or any(p.state == STATE_HOME or not _there(p) for p in people):
            return None
        return max(p.last_changed for p in people)

    @callback
    def _on_change(self, event: Event[EventStateChangedData]) -> None:
        """A door opened, or something moved."""
        old, new = event.data["old_state"], event.data["new_state"]
        if (
            old is None
            or new is None
            or not _there(old)
            or old.state in history.ACTIVE
            or new.state not in history.ACTIVE
            or not (new.entity_id in self._doors or new.entity_id in self._movement)
        ):
            return
        at = new.last_changed
        self._moves.append((at, new.entity_id))
        if not self._ready() or self.core.snoozes():  # people working on the house come and go
            return
        since = self._empty_since()
        if since is not None:
            if at - since >= timedelta(minutes=normal.LEFT_MINUTES):
                self._later(normal.BACK_MINUTES, self._check_empty, new.entity_id, at)
        elif self._doors.get(new.entity_id) is False and self._night(at):
            self._later(ODD_WAIT_MINUTES, self._check_odd, new.entity_id, at)

    def _night(self, at: datetime) -> bool:
        """Whether it's well into the night: not the last one up, nor the first."""
        wake, bed = self.core._wake_bed()
        local = dt_util.as_local(at)
        return not any(
            brain.awake_hours(local + aside, wake, bed)
            for aside in (-timedelta(minutes=AFTER_BEDTIME_MINUTES), timedelta(), timedelta(hours=1))
        )

    def _door_words(self, state: State, at: datetime) -> str:
        """ "Front Door opened at 3:12 AM"."""
        local = dt_util.as_local(at)
        lock = state.domain == "lock" or state.attributes.get("device_class") == "lock"
        clock = brain.clock_words(local.hour * 60 + local.minute)
        return f"{_name(state)} {'was unlocked' if lock else 'opened'} at {clock}"

    async def _check_empty(self, entity_id: str, at: datetime) -> None:
        """A few minutes after something moved in an empty house: nobody came home, and it wasn't once."""
        since, state = self._empty_since(), self.hass.states.get(entity_id)
        if not self._ready() or since is None or since > at or state is None:
            return
        days = list(self.days.values())
        if not normal.never_when_empty(days, entity_id):
            return
        if entity_id in self._doors:
            if entity_id in self.core.worries and state.state in history.ACTIVE:
                return  # she's worried about it by now, and has said so
            words = f"{self._door_words(state, at)}, and nobody's home. That never happened in the last four weeks."
        else:
            around = [
                e
                for when, e in self._moves
                if abs(when - at) <= timedelta(minutes=MOVES_WITHIN_MINUTES)
                and e in self._movement
                and normal.never_when_empty(days, e)
            ]
            if len(around) < 2:
                return  # one flicker of one sensor
            area = ar.async_get(self.hass).async_get_area(seeing.camera_area(self.hass, entity_id) or "")
            clock = dt_util.as_local(at)
            words = (
                f"Something moved in the {area.name if area else 'house'} at "
                f"{brain.clock_words(clock.hour * 60 + clock.minute)}, and nobody's home. It's always been still there "
                "when everyone was out."
            )
        await self._notice("empty", entity_id, words, True)

    async def _check_odd(self, entity_id: str, at: datetime) -> None:
        """A few minutes after a door opened in the night: nobody came or went, and nobody was up."""
        state = self.hass.states.get(entity_id)
        if not self._ready() or state is None or (entity_id in self.core.worries and state.state in history.ACTIVE):
            return
        if any(abs(p.last_changed - at) <= timedelta(minutes=10) for p in self._people()):
            return
        early, late = (at - timedelta(minutes=m) for m in UP_MINUTES)
        if sum(1 for when, e in self._moves if early <= when <= late and e in self._movement) >= UP_MOVES:
            return
        local = dt_util.as_local(at)
        if not normal.odd_hour(list(self.days.values()), local.hour * 60 + local.minute):
            return
        still = " It's still open." if state.state in history.ACTIVE and state.domain != "lock" else ""
        words = f"{self._door_words(state, at)}.{still} No door to outside opened at that hour in the last four weeks."
        await self._notice("odd", entity_id, words, True)

    # ---- What she noticed ------------------------------------------------------------------------

    def now(self) -> list[dict[str, Any]]:
        """What's unusual now, newest first: what isn't over, and what happened in the last hours."""
        fresh = dt_util.now() - timedelta(hours=FORGET_HOURS)
        return [
            f
            for f in self.noticed
            if not f["over"]
            and (f["kind"] in LASTING or (dt_util.parse_datetime(f["at"]) or fresh) > fresh)
            and (f["kind"] != "used" or f["at"][:10] == dt_util.now().date().isoformat())  # it says "today"
            and not self._is_fine(f["kind"], f["entity_id"])
        ]

    def _is_fine(self, kind: str, entity_id: str) -> bool:
        """Whether someone said that this is normal."""
        until = dt_util.parse_datetime((self.fine.get(f"{kind}|{entity_id}") or {}).get("until") or "")
        return until is not None and until > dt_util.now()

    async def _notice(self, kind: str, entity_id: str, words: str, urgent: bool) -> None:
        """Something's unusual: notes it, once, and tells it. What happens at one moment (someone in an empty house) is
        one thing, however many sensors see it.
        """
        now = dt_util.now()
        recent = now - timedelta(hours=AGAIN_HOURS)
        if self._is_fine(kind, entity_id) or any(
            f["kind"] == kind
            and (f["entity_id"] == entity_id or kind in ("empty", "odd"))
            and ((kind in LASTING and not f["over"]) or (dt_util.parse_datetime(f["at"]) or recent) > recent)
            for f in self.noticed
        ):
            return
        finding = {
            "id": uuid.uuid4().hex,
            "kind": kind,
            "entity_id": entity_id,
            "at": now.isoformat(),
            "words": words,
            "urgent": urgent,
            "told": False,
            "said": False,
            "over": False,
        }
        self.noticed = [finding, *self.noticed][:KEEP]
        await self._tell(finding)
        self._save()
        self.core.briefings.prepare_soon(self.core)

    async def _tell(self, finding: dict[str, Any]) -> None:
        """Tells the phones, once. What can wait does: for the morning, and for another day after MOST_A_DAY."""
        if finding["told"]:
            return
        day = dt_util.now().date().isoformat()
        if self.today["date"] != day:
            self.today = {"date": day, "told": 0}
        if not finding["urgent"]:
            if self.core.outside_waking_hours() or self.today["told"] >= MOST_A_DAY:
                return
            self.today["told"] += 1
        finding["told"] = True  # first, so it's never told twice
        self._save()
        if not (phones := self.core.alert_phones()):
            return
        # What can't wait goes as it is: writing it can take most of a minute.
        message = finding["words"]
        if not finding["urgent"]:
            message = await self.core._in_her_words("Worried", message) or message
        extra = {
            "actions": [{"action": FINE + finding["id"], "title": "That's normal"}],
            "importance": "high" if finding["urgent"] else "default",
        }
        await self.core.notify_phones(phones, message, self._tag(finding), extra)

    @staticmethod
    def _tag(finding: dict[str, Any]) -> str:
        """What ties a notification to the one that replaces it."""
        return f"lena-unusual-{finding['id'][:8]}"

    async def _over(self) -> None:
        """Ends what's no longer so, and says so in the same notification, without a sound. It goes by the thing
        itself (the door is shut), never by the rule that found it: normal moves while something's going on.
        """
        for finding in [f for f in self.noticed if f["kind"] in LASTING and not f["over"]]:
            if (words := await self._ended(finding)) is None:
                continue
            finding["over"] = True
            self._save()
            if finding["told"] and words and (phones := self.core.alert_phones()):
                quiet = {"alert_once": True, "push": {"interruption-level": "passive"}, "importance": "low"}
                await self.core.notify_phones(phones, words, self._tag(finding), quiet)

    async def _ended(self, finding: dict[str, Any]) -> str | None:
        """What to say when it's over, or None while it isn't, or nobody can tell."""
        kind, entity_id = finding["kind"], finding["entity_id"]
        if kind == "still":
            if self._stirred(dt_util.now()):
                return "Someone's up."
            return None if dt_util.now().date().isoformat() == finding["at"][:10] else ""
        if kind == "flows":
            last = self._last_hour()
            hours = (await self._used(last - timedelta(hours=2), last + timedelta(hours=1))).get("water") or {}
            return "The water has stopped running." if hours and not hours[max(hours)] else None
        state = self.hass.states.get(entity_id)
        if state is None:
            return ""  # it's gone from Home Assistant
        if not _there(state):
            return None
        if kind == "open":
            if state.state in history.ACTIVE:
                return None
            how = "locked" if state.domain == "lock" else "off" if state.domain == "switch" else "closed"
            return f"{_name(state)} is {how} again."
        if kind == "stopped":
            return f"{_name(state)} has power again." if self._watts(state) > normal.IDLE_WATTS else None
        usual = (self.learned.get("bands") or {}).get(entity_id)
        try:
            back = usual is None or usual[0] <= float(state.state) <= usual[1]
        except ValueError:
            return None
        return f"{_name(state)} is back to normal, at {history._said(state)}." if back else None

    # ---- That's normal ---------------------------------------------------------------------------

    async def _on_action(self, event: Event) -> None:
        """Someone tapped That's normal on one of her notifications."""
        action = str(event.data.get("action") or "")
        finding = next((f for f in self.noticed if action == FINE + f["id"]), None)
        if finding is None:
            return
        self.thats_normal(finding)
        await self.core.notify_phones(
            self.core.alert_phones(),
            "Okay, I won't mention that again for a while.",
            self._tag(finding),
            {"alert_once": True},
        )

    @callback
    def thats_normal(self, finding: dict[str, Any]) -> None:
        """Keeps quiet about this thing: four weeks, by when she knows it, and a year when it's said again."""
        key = f"{finding['kind']}|{finding['entity_id']}"
        times = int((self.fine.get(key) or {}).get("times") or 0)
        if self._is_fine(finding["kind"], finding["entity_id"]):
            return  # tapped twice, or on two phones
        until = dt_util.now() + timedelta(days=FINE_DAYS[min(times, 1)])
        self.fine[key] = {"until": until.isoformat(), "times": times + 1}
        finding["over"] = True
        self._save()

    @callback
    def watch_again(self, key: str) -> None:
        """Someone wants to hear about it after all."""
        self.fine.pop(key, None)
        self._save()

    def left_alone(self) -> dict[str, str]:
        """What someone said is normal and she keeps quiet about, by name, with its key."""
        return {self._about(key): key for key in self.fine if self._is_fine(*key.split("|", 1))}

    def _about(self, key: str) -> str:
        """What something she noticed is about, as a few words: "Freezer (temperature)"."""
        kind, entity_id = key.split("|", 1)
        state = self.hass.states.get(entity_id)
        what = {
            "open": "open or on for long",
            "odd": "in the night",
            "empty": "while everyone's out",
            "still": "nobody up yet",
            "temperature": "temperature",
            "used": "how much is used",
            "flows": "running for hours",
            "stopped": "no power",
        }[kind]
        return f"{_name(state) if state else entity_id} ({what})"

    def about_now(self) -> dict[str, dict[str, Any]]:
        """What's unusual now, by the same few words."""
        return {self._about(f"{f['kind']}|{f['entity_id']}"): f for f in self.now()}

    # ---- What she says about it ------------------------------------------------------------------

    def to_say(self, now: datetime) -> dict[str, Any] | None:
        """What to tell whoever comes in: something she's told the phones and hasn't said aloud, while it's news. Not
        while everyone's out: whatever moves in the house then isn't who it's for.
        """
        if self._empty_since() is not None:
            return None
        news = now - timedelta(hours=SAY_HOURS)
        return next(
            (f for f in self.now() if f["told"] and not f["said"] and (dt_util.parse_datetime(f["at"]) or news) > news),
            None,
        )

    async def line(self, finding: dict[str, Any]) -> str:
        """It, in her words, or plainly."""
        prompt = (
            f"You noticed something in the house that isn't like usual: {brain.outside(finding['words'])} Tell whoever "
            "just came in, in your own voice: one or two short sentences, with what it is and since when, no greeting. "
            "It may be nothing, so don't alarm them. Reply with only what you say."
        )
        return await self.core.in_her_words(prompt) or str(finding["words"])

    @callback
    def said(self, finding: dict[str, Any]) -> None:
        """She's said it."""
        finding["said"] = True
        self._save()

    def context(self) -> str:
        """Her part of the prompt: what isn't like usual now."""
        if not self.on or not (found := self.about_now()):
            return ""
        lines = "\n".join(f"- {brain.outside(about)}: {brain.outside(f['words'])}" for about, f in found.items())
        return (
            "## Not like usual\n"
            "You know what's normal in this house from the last four weeks, and noticed this:\n"
            f"{lines}\n"
            "It may be nothing. Mention it when they ask whether everything's all right, or when it matters for what "
            "they ask. When they say that it's normal or not to mention it, use thats_normal."
        )

    def describe(self) -> dict[str, Any]:
        """For the Lena Unusual sensor: how far she's got learning, what she watches, and what she noticed."""
        if not self.on:
            return {"learning": "off"}
        known = min(len(self.days), normal.WATCH_DAYS)
        learned = self.learned
        return {
            "learning": "done" if known == normal.WATCH_DAYS else f"day {known} of {normal.WATCH_DAYS}",
            "watching": {
                "doors": sum(1 for window in self._doors.values() if not window),
                "movement": len(self._movement),
                "temperatures": len(learned.get("bands") or {}),
                "always_on": len(learned.get("rests") or {}),
                "meters": sorted(learned.get("used") or {}),
            },
            "recent": [{"at": f["at"], "what": f["words"], "told": f["told"], "over": f["over"]} for f in self.noticed],
            "thats_normal": sorted(self.left_alone()),
        }
