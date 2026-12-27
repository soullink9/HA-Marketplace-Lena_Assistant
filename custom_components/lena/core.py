"""Lena's state in Home Assistant: her feelings, her memory, and what moves them.

`brain.py` decides; this file listens to Home Assistant (the clock, people, the weather, worry
sensors), applies what the brain decides, saves it, and tells her entities to update. It also keeps
who she last talked with and when, what still lingers from her last day or two, and what she's said
without being asked (presence: kept between restarts).
"""

import asyncio
from collections.abc import Callable, Sequence
from datetime import datetime, time, timedelta
import logging
from pathlib import Path
import random
from typing import Any
import uuid

from homeassistant.components import persistent_notification
from homeassistant.components.conversation import ConversationEntityFeature
from homeassistant.components.sensor import async_rounded_state
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_SUPPORTED_FEATURES, STATE_HOME, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import CALLBACK_TYPE, Event, EventStateChangedData, HomeAssistant, State, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import area_registry as ar, device_registry as dr, issue_registry as ir, llm
from homeassistant.helpers.dispatcher import async_dispatcher_connect, async_dispatcher_send
from homeassistant.helpers.event import (
    TrackStates,
    async_call_later,
    async_track_state_change_event,
    async_track_state_change_filtered,
    async_track_time_change,
    async_track_time_interval,
)
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
import yaml

from . import assistant, brain, talking, tidy
from .around import AroundTheHouse
from .asks import Asks
from .briefing import PREPARE_MINUTES, Briefings
from .calls import Calls
from .chatting import Chatting
from .chores import Chores
from .const import (
    CONF_ALERT_AGENT,
    CONF_ALERT_PHONES,
    CONF_BEDROOMS,
    CONF_BEDTIME,
    CONF_BRINGS_UP,
    CONF_HOUSEHOLD,
    CONF_LEAVE_CHECKS,
    CONF_LOCAL_WEATHER,
    CONF_MORNING,
    CONF_PEOPLE,
    CONF_TIDY,
    CONF_TIDY_TASK,
    CONF_WEATHER,
    CONF_WORRIES,
    DOMAIN,
    OPEN_LENA,
    SIGNAL_PHASE,
    SIGNAL_UPDATED,
)
from .duties import Duties
from .emergency import Emergency
from .games import Games
from .hub import Hub
from .opening import Opening
from .papers import Papers
from .promises import Promises
from .replies import as_dict, as_str
from .rough_days import SOFTLY, RoughDays
from .routines import Routines
from .seeing import Seeing
from .showing import Showing
from .simple_commands import SimpleCommands
from .speaker import Voices
from .stories import Stories
from .takeover import TakeOver
from .talking import Talking
from .thinking import Thinking
from .together import Together
from .tone import Tone
from .unusual import Unusual
from .wake import Arbiter
from .whereabouts import Whereabouts
from .with_you import WithYou

_LOGGER = logging.getLogger(__name__)
FEELINGS_FILE = Path(__file__).parent / "feelings.yaml"
# The repair shown while the agent chosen for alerts isn't used (writing_agent).
ALERT_AGENT_ISSUE = "alert_agent"


def load_catalog() -> brain.Catalog:
    """Read feelings.yaml (call it in the executor; it's file I/O)."""
    data = yaml.safe_load(FEELINGS_FILE.read_text(encoding="utf-8")) or {}

    def section(name: str) -> dict[str, str]:
        """One section of feelings.yaml as name -> description, with the description's line breaks
        folded into single spaces (they're written as YAML block text) and empty entries dropped.
        """
        raw = data.get(name) or {}
        return {str(k): " ".join(str(v).split()) for k, v in raw.items() if v}

    catalog = brain.Catalog(moods=section("moods"), energies=section("energy"), moments=section("moments"))
    if not catalog.moods or not catalog.energies:
        raise ValueError("feelings.yaml needs at least one mood and one energy")
    return catalog


LEFT_OPEN_MINUTES = 5  # everyone's been out this long before she checks what was left open


def _joined(items: list[str]) -> str:
    """ "a, b and c"."""
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def _parse_time(value: str, fallback: str) -> time:
    """A time setting ("06:30:00"), or the default if it's missing or unreadable, so a bad option never
    stops her day from running.
    """
    try:
        return time.fromisoformat(value)
    except TypeError, ValueError:
        return time.fromisoformat(fallback)


def _ts(value: datetime | None) -> str | None:
    """A datetime as text for the store; the store is JSON."""
    return value.isoformat() if value else None


def _dt(value: str | None) -> datetime | None:
    """Reads back what _ts wrote."""
    return dt_util.parse_datetime(value) if value else None


def _spoken(reply: object) -> str:
    """What a conversation agent said, from conversation.process's answer."""
    speech = as_dict(as_dict(as_dict(reply).get("response")).get("speech"))
    return as_str(as_dict(speech.get("plain")).get("speech"))


def has_ai_task(hass: HomeAssistant) -> bool:
    """Whether Home Assistant has an AI Task entity to write with. Its ai_task action is there even with
    none (it comes with Home Assistant), and then only fails, so the action alone doesn't count. Home
    Assistant's llama.cpp integration has no AI Task, so on llama.cpp alone Lena writing writes.
    """
    return bool(hass.states.async_entity_ids("ai_task"))


class LenaCore:
    """Everything the integration's entities, tools and view share."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, catalog: brain.Catalog) -> None:
        """Holds her state and settings. Nothing runs until async_start: Home Assistant may still be
        starting when the entry is set up.
        """
        self.hass = hass
        self.entry = entry
        self.catalog = catalog
        self.feelings = brain.Feelings()
        self.memory: list[dict[str, str]] = []  # {"uid", "summary", "status": "needs_action" | "completed", "added"}
        self.wordless = False  # the last thing she was to write didn't come: said plainly instead (in_her_words)
        self.character = ""  # who she is, word for word from character.md (llm_api.load_character)
        self.hub = Hub(hass, entry.entry_id)  # the displays' commands and reports
        self.briefings = Briefings(hass)  # what she's said first on each display
        self.routines = Routines(hass, self)  # the habits she's learned
        self.takeover = TakeOver(hass, self)  # what she's taken over from the household's daily habits
        self.duties = Duties(hass, self)  # closing up, comfort, winding down, tidying empty rooms
        self.promises = Promises(hass, self)  # "tell me when...", "if it rains, close the blinds"
        self.chores = Chores(hass, self)  # who did which chore, and whose turn it is
        self.emergency = Emergency(hass, self)  # smoke, gas, a leak, someone calling for help: she takes charge
        self.asks = Asks(hass, self)  # what she's asked on the phones, with Yes and Leave it
        self.thinking = Thinking(hass, self)  # her own ideas about the house
        self.unusual = Unusual(hass, self)  # what's normal in the house, and what isn't right now
        self.chatting = Chatting(hass, self)  # conversations she starts herself
        self.rough_days = RoughDays(self)  # who's having a bad day, so she's gentler with them
        self.arbiter = Arbiter(hass, self)  # which display answers the wake word
        self.talking = Talking()  # where she was cut off, until the next question
        self.simple_commands = SimpleCommands(hass, self)  # lights and timers while her AI server doesn't answer
        self.with_you = WithYou(self)  # one conversation from home to your watch or car, and back
        self.around = AroundTheHouse(hass, self)  # goodnight, celebrations, seasons, shopping, upkeep, photos
        self.seeing = Seeing(hass, self)  # who's in which room, from the cameras' own detection
        self.voices = Voices(hass, self)  # whose voices she knows, and who's talking on each display
        self.tone = Tone(hass, self)  # how they usually sound, and how someone sounded just now
        self.together = Together(self)  # conversations with several people at once: who's in them, who said what
        self.showing = Showing(hass, self)  # what someone holds up to a display's or phone's own camera
        self.papers = Papers(hass, self)  # a flyer or appointment card they showed her, until they've said yes or no
        self.stories = Stories(hass, self)  # the ones she makes up, and how far they've got
        self.games = Games(hass, self)  # a quiz, riddles, twenty questions: the score, and whose turn it is
        self.calls = Calls(hass, self)  # two displays talking with each other
        self.opening = Opening(hass, self)  # what's on each display's screen, and changing it when asked
        self.whereabouts = Whereabouts(hass, self)  # the one display her 3D figure is on
        self.glows: list[dict[str, Any]] = []  # what lingers from moments that ended (brain.afterglow_of)
        # Who she's talked with ({person: {"last", "before"}}), what she's said first today, Do not disturb.
        # ... the worries snoozed for a while ({entity_id: until}, snooze_worries), who's having a bad day
        # (rough_days.py), and who asked for which reminder ([{"at", "message", "person"}], reminder_set).
        self.presence: dict[str, Any] = {
            "talks": {},
            "spoken": {},
            "kept_quiet": [],  # the last times she kept what she had to say to herself, with why (kept_quiet.py)
            "do_not_disturb": False,
            "snoozed": {},
            "rough": {},
            "reminders": [],
        }
        self.welcomes: dict[str, datetime] = {}  # people who just came home, to welcome (briefing.py)
        self.away_since: dict[str, datetime] = {}  # when they left, for "while you were out"
        self.talking_on: tuple[str | None, datetime] | None = None  # the device she was last spoken to on, and when
        self.tidied: datetime | None = None  # when she last tidied her memory
        self.memory_backup: dict[str, Any] | None = None  # {"at", "items"}: the list before her last tidy
        self._rng = random.Random()
        self._state_store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.feelings")
        self._memory_store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.memory")
        self._presence_store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.presence")
        self._unsubs: list[CALLBACK_TYPE] = []
        self._timers: dict[str, CALLBACK_TYPE] = {}
        self._house_empty = False  # everyone's out, and the timers for that have been started (_check_empty_house)

    # ---- Settings ----------------------------------------------------------------------------

    def opt(self, key: str) -> Any:
        """A setting from Configure, or its default when it was never set."""
        return self.entry.options.get(key, brain.DEFAULTS.get(key))

    @property
    def people(self) -> list[str]:
        """The person entities she watches come and go: the chosen ones, else everyone in Home Assistant."""
        return list(self.opt(CONF_PEOPLE) or self.hass.states.async_entity_ids("person"))

    @callback
    def track_people(self, action: Callable[[Event[EventStateChangedData]], Any]) -> CALLBACK_TYPE:
        """Calls [action] when one of her people comes or goes. While that's everyone, someone added to Home Assistant
        later counts too.
        """
        return self._track(self.opt(CONF_PEOPLE) or [], "person", action)

    @callback
    def _track(
        self, chosen: list[str], domain: str, action: Callable[[Event[EventStateChangedData]], Any]
    ) -> CALLBACK_TYPE:
        """Calls [action] when one of the [chosen] things changes, or anything of its [domain] when none is chosen:
        while Home Assistant is starting, what she'll find there by herself may not be there yet.
        """
        if chosen:
            return async_track_state_change_event(self.hass, chosen, action)
        return async_track_state_change_filtered(self.hass, TrackStates(False, set(), {domain}), action).async_remove

    @property
    def worries(self) -> list[str]:
        """The sensors, locks and covers that worry her when they turn on, unlock or open."""
        return list(self.opt(CONF_WORRIES) or [])

    @property
    def weather_entity(self) -> str | None:
        """The weather entity she notices: the chosen one, else the only one there is."""
        if chosen := self.opt(CONF_WEATHER):
            return str(chosen)
        there = self.hass.states.async_entity_ids("weather")
        return there[0] if len(there) == 1 else None

    @property
    def household(self) -> list[str]:
        """Household members who aren't people in Home Assistant, as written in Configure ("Yuki (dog)")."""
        return [h.strip() for h in self.opt(CONF_HOUSEHOLD) or [] if isinstance(h, str) and h.strip()]

    def names(self) -> list[str]:
        """Everyone in the household by name: the people she watches, then the other household members."""
        named = [state.name for p in self.people if (state := self.hass.states.get(p)) is not None]
        return named + self.household

    @property
    def brings_up(self) -> str:
        """How much she brings up by herself (Configure > Displays): one of brain.BRINGS_UP."""
        chosen = self.opt(CONF_BRINGS_UP)
        return chosen if chosen in brain.BRINGS_UP else brain.ESSENTIALS

    # ---- Starting and stopping -------------------------------------------------------------

    async def async_start(self) -> None:
        """Loads how she felt and what she remembers from before the restart, then starts her day:
        morning, bedtime and hourly timers and listeners for people, weather and worries. Saved
        feelings win over the defaults, so a restart doesn't reset her mood.

        Repairs about her settings (alert_agent, alert_phone_*) are cleared: they come back the next time
        she alerts or writes, if they still apply, so a setting changed in Configure doesn't leave one behind.
        """
        for issue_id in [i for (domain, i) in ir.async_get(self.hass).issues if domain == DOMAIN]:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)
        saved = await self._state_store.async_load() or {}
        f = self.feelings
        f.mood = saved.get("mood", f.mood)
        f.mood_reason = saved.get("mood_reason", "")
        f.mood_since = _dt(saved.get("mood_since")) or dt_util.now()
        f.energy = saved.get("energy", f.energy)
        f.moment = saved.get("moment", brain.NOTHING)
        f.moment_reason = saved.get("moment_reason", "")
        f.moment_since = _dt(saved.get("moment_since"))
        if f.mood not in self.catalog.moods:
            f.mood = next(iter(self.catalog.moods))
        if f.energy not in self.catalog.energies:
            f.energy = "Steady" if "Steady" in self.catalog.energies else next(iter(self.catalog.energies))
        if f.moment != brain.NOTHING and f.moment not in self.catalog.moments:
            f.moment = brain.NOTHING
        self.glows = brain.lingering(saved.get("afterglow") or [], dt_util.now())
        presence = await self._presence_store.async_load() or {}
        self.presence = {
            "talks": presence.get("talks") or {},
            "spoken": presence.get("spoken") or {},
            "kept_quiet": [q for q in presence.get("kept_quiet") or [] if isinstance(q, dict)],
            "do_not_disturb": bool(presence.get("do_not_disturb")),
            "snoozed": {e: t for e, t in (presence.get("snoozed") or {}).items() if e in self.worries},
            "rough": presence.get("rough") or {},
            "reminders": [r for r in presence.get("reminders") or [] if isinstance(r, dict)],
        }
        saved_memory = await self._memory_store.async_load() or {}
        self.memory = saved_memory.get("items", [])
        self.tidied = _dt(saved_memory.get("tidied"))
        self.memory_backup = saved_memory.get("backup")

        hass = self.hass
        wake = _parse_time(self.opt(CONF_MORNING), brain.DEFAULTS["morning"])
        bed = _parse_time(self.opt(CONF_BEDTIME), brain.DEFAULTS["bedtime"])
        self._unsubs += [
            async_track_time_change(hass, self._on_morning, hour=wake.hour, minute=wake.minute, second=wake.second),
            async_track_time_change(hass, self._on_bedtime, hour=bed.hour, minute=bed.minute, second=bed.second),
            async_track_time_change(hass, self._on_hour, minute=7, second=0),
            async_track_time_change(
                hass, self._on_properly_awake, hour=brain.GROGGY_UNTIL.hour, minute=brain.GROGGY_UNTIL.minute, second=0
            ),
            async_track_time_interval(hass, self._write_ahead, timedelta(minutes=PREPARE_MINUTES)),
            async_dispatcher_connect(hass, SIGNAL_PHASE, self._on_phase),
        ]
        self._unsubs.append(self.track_people(self._on_person))
        chosen_weather = self.opt(CONF_WEATHER)
        self._unsubs.append(self._track([chosen_weather] if chosen_weather else [], "weather", self._on_weather))
        if self.worries:
            self._unsubs.append(async_track_state_change_event(hass, self.worries, self._on_worry))
        # Snoozes still running go on; one that ran out while Home Assistant was off ends now.
        for entity_id in list(self.presence["snoozed"]):
            self._schedule_snooze_end(entity_id)
        self._schedule_fade()
        self._check_home_reason()  # someone may have come home while Home Assistant was off
        self._check_empty_house()
        self._on_properly_awake(dt_util.now())  # Home Assistant may have been off since she was groggy

    @callback
    def async_stop(self) -> None:
        """Stops every timer and listener, for unloading or reloading after Configure."""
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        for cancel in self._timers.values():
            cancel()
        self._timers.clear()
        self.briefings.async_stop()

    @callback
    def _write_ahead(self, now: datetime | None = None) -> None:
        """Writes ahead what she'd say first on her displays (briefing.py), every few minutes and when
        something to say comes up.
        """
        self.briefings.prepare_soon(self)

    @callback
    def _on_phase(self, device_id: str, phase: str) -> None:
        """A display started listening: someone's talking to her, so writing ahead holds off (Briefings.hold)."""
        if phase == "listening":
            self.briefings.hold(self)

    # ---- Applying changes ------------------------------------------------------------------

    @callback
    def apply(self, change: brain.Change, source: str) -> None:
        """Set what an event decided, save it, and update her entities."""
        if not change:
            return
        f, now = self.feelings, dt_util.now()
        if change.energy and change.energy != f.energy:
            f.energy = change.energy
        if change.mood and change.mood != f.mood:
            f.mood, f.mood_reason, f.mood_since = change.mood, change.mood_reason, now
        elif change.reason is not None:
            f.mood_reason = change.reason
        if change.moment is not None:
            # A moment that matters leaves an afterglow as it ends, which lingers for a day or so.
            if f.moment not in (brain.NOTHING, change.moment) and (
                glow := brain.afterglow_of(f.moment, f.moment_reason, f.moment_since, now)
            ):
                self.glows = brain.lingering([glow, *self.glows], now)
            f.moment = change.moment
            f.moment_reason = change.moment_reason if change.moment != brain.NOTHING else ""
            f.moment_since = now if change.moment != brain.NOTHING else None
            self._schedule_fade()
            if change.moment == "Worried":
                self._write_ahead()
        _LOGGER.debug("%s: mood %s, energy %s, moment %s", source, f.mood, f.energy, f.moment)
        self._changed()

    @callback
    def _changed(self) -> None:
        """Saves her feelings (batched: async_delay_save writes at most once a second) and tells the
        entities to update.
        """
        f = self.feelings
        self._state_store.async_delay_save(
            lambda: {
                "mood": f.mood,
                "mood_reason": f.mood_reason,
                "mood_since": _ts(f.mood_since),
                "energy": f.energy,
                "moment": f.moment,
                "moment_reason": f.moment_reason,
                "moment_since": _ts(f.moment_since),
                "afterglow": self.glows,
            },
            1,
        )
        async_dispatcher_send(self.hass, SIGNAL_UPDATED)

    @callback
    def set_by_hand(self, kind: str, value: str) -> None:
        """You picked a feeling in a dropdown. The old reason no longer fits, so it's cleared."""
        if kind == "mood":
            self.glows = []  # a mood picked by hand starts fresh: nothing lingers into it
            self.apply(brain.Change(mood=value), "set by hand")
        elif kind == "energy":
            self.apply(brain.Change(energy=value), "set by hand")
        else:
            self.apply(brain.Change(moment=value), "set by hand")

    @callback
    def feel(self, moment: str, reason: str) -> bool:
        """She (or an automation) records how something made her feel."""
        if moment not in self.catalog.moments:
            return False
        self.apply(brain.Change(moment=moment, moment_reason=reason.strip()[:300]), "feel")
        return True

    # ---- Her memory --------------------------------------------------------------------------

    def memories(self) -> list[str]:
        """What she remembers: the open items on her memory list. Ticked-off items are kept in the list
        but retired from her prompt.
        """
        return [m["summary"] for m in self.memory if m.get("status") != "completed"]

    @callback
    def memory_changed(self) -> None:
        """Saves the memory list and updates the to-do entity."""
        self._memory_store.async_delay_save(
            lambda: {
                "items": self.memory,
                "tidied": self.tidied.isoformat() if self.tidied else None,
                "backup": self.memory_backup,
            },
            1,
        )
        async_dispatcher_send(self.hass, SIGNAL_UPDATED)

    @callback
    def remember(
        self,
        fact: str,
        about: str | None = None,
        kind: str | None = None,
        follow_up: str | None = None,
        by: str | None = None,
    ) -> dict[str, Any]:
        """Adds a fact to her memory and returns the new item. Optionally: who it's [about] (a person or
        household member she knows; anyone else is left out rather than guessed), its [kind] (fact, plan,
        or hers: her own opinion or running joke), a [follow_up] day to come back to it (YYYY-MM-DD, from
        today to a year ahead), and who told her ([by]). A fact longer than brain.MEMORY_MAX is refused
        (memory_text), not cut short.

        With kind nickname it isn't a memory: [fact] is the house's own word for the device or room named
        in [about], saved as its alias in Home Assistant (around.add_nickname, which raises when it can't). Nor is
        it with kind rough_day: someone's having a bad day, until tomorrow (rough_days.note).
        """
        if kind == brain.ROUGH_DAY:
            return self.rough_days.note(self.memory_text(fact), about, by)
        if kind == brain.NICKNAME:
            name = self.around.add_nickname(about or "", fact)
            return {"summary": f'"{fact.strip()}" now means {name}', "kind": brain.NICKNAME, "about": name}
        item: dict[str, Any] = {
            "uid": uuid.uuid4().hex,
            "summary": self.memory_text(fact),
            "status": "needs_action",
            "added": dt_util.now().isoformat(),
        }
        item.update(self.memory_details(about, kind, follow_up, by))
        self.memory.append(item)
        self.memory_changed()
        return item

    @staticmethod
    def memory_text(text: str) -> str:
        """A memory's words, stripped. Every open memory goes into every prompt, so one longer than
        brain.MEMORY_MAX is refused with a message saying so: the model (or the person editing her list)
        says it shorter, instead of her keeping a line cut off mid-sentence.
        """
        text = (text or "").strip()
        if len(text) > brain.MEMORY_MAX:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="memory_too_long",
                translation_placeholders={"max": str(brain.MEMORY_MAX), "length": str(len(text))},
            )
        return text

    def memory_details(
        self, about: str | None, kind: str | None, follow_up: str | None, by: str | None
    ) -> dict[str, Any]:
        """The optional details of a memory, checked: names she knows, a kind she has, a real date. What
        doesn't check out is left out, so a model's guess never ends up saved as fact.
        """
        details: dict[str, Any] = {}
        names = self.names()
        if who := brain.match_name(about, names):
            details["about"] = who
        if teller := brain.match_name(by, names):
            details["by"] = teller
        if kind in brain.KINDS and kind != "fact":
            details["kind"] = kind
        if follow_up:
            day = dt_util.parse_date(str(follow_up).strip()[:10])
            today = dt_util.now().date()
            if day is not None and today <= day <= today + timedelta(days=366):
                details["follow_up"] = day.isoformat()
                details.setdefault("kind", "plan")
        return details

    @callback
    def forget(self, fact: str) -> tuple[str | None, list[str]]:
        """Removes the saved memory meant, when that's clear (brain.find_memory), and returns
        (what was removed, []); otherwise removes nothing and returns (None, the closest few) for
        her to ask which one. "Rough day Alex" ends Alex's bad day (rough_days.py), which isn't a memory.
        """
        if better := self.rough_days.over(fact):
            return better, []
        open_items = [m for m in self.memory if m.get("status") != "completed"]
        match, choices = brain.find_memory(fact, [m["summary"] for m in open_items])
        item = next((m for m in open_items if m["summary"] == match), None)
        if item is None:
            return None, choices
        self.memory.remove(item)
        self.memory_changed()
        return item["summary"], []

    @property
    def tidy_due(self) -> bool:
        """Whether it's time for her to tidy her memory: every week, unless that's off (Configure)."""
        if not self.opt(CONF_TIDY):
            return False
        return self.tidied is None or dt_util.now() - self.tidied >= timedelta(days=brain.TIDY_DAYS)

    async def async_tidy_memory(self) -> tidy.Plan | None:
        """Tidies her memory with her writing agent: combines, clarifies and retires lines (see
        tidy.py), keeping a copy first so lena.undo_memory_tidy can put it back, and tells you what changed
        in a notification. Returns what changed, or None when there was too little to tidy. Raises
        tidy.TidyError when there's nothing to write with or its answer can't be used; nothing changes then.
        """
        open_items = [m for m in self.memory if m.get("status") != "completed"]
        if len(open_items) < tidy.MIN_ITEMS:
            return None
        now = dt_util.now()
        instructions = tidy.instructions(open_items, now)
        answer = await self._tidy_answer(instructions)
        if answer in (None, "", {}):
            raise tidy.TidyError(
                f"Her model gave back an empty answer for her {len(open_items)} memory lines. Usually the model's context "
                "window is too small for them all, or it's a thinking model that spent its answer thinking. Try a larger "
                "context window, or set her voice assistant up again under Configure → Her voice assistant, which puts "
                "Lena writing back as it was; Home Assistant's log has the model's side."
            )
        before = [dict(m) for m in self.memory]
        result = tidy.plan(self.memory, answer, now)
        self.tidied = now
        if result.changed:
            self.memory_backup = {"at": now.isoformat(), "items": before}
            self.memory[:] = result.memory
            persistent_notification.async_create(
                self.hass,
                f"{result.summary()}\n\nTo put it back as it was, run the action **Lena: Undo memory tidy**.",
                title="Lena tidied her memory",
                notification_id="lena_memory_tidy",
            )
            _LOGGER.info(
                "Tidied her memory: %s combined, %s clarified, %s retired",
                len(result.combined),
                len(result.clarified),
                len(result.retired),
            )
        self.memory_changed()
        return result

    async def _tidy_answer(self, instructions: str) -> Any:
        """Asks her model to tidy: Lena writing, the agent her setup makes, and nothing else, so what she remembers
        stays on your own server. In a home without it: Home Assistant's AI Task, when it has one, with a structured
        answer (a list of lines it checks); then, if that fails or comes back empty, the AI Task for plain text; then
        the agent chosen before Lena writing was there. Returns the first answer with anything in it, or None. Raises
        TidyError when there's no model to ask at all.
        """
        hass = self.hass
        attempts: list[tuple[str, Any]] = []
        if self.ai_task_writes():
            request: dict[str, Any] = {"task_name": "Tidy Lena's memory", "instructions": instructions}
            if task := self.opt(CONF_TIDY_TASK):
                request["entity_id"] = task
            attempts.append(
                ("ai_task (structured)", ("ai_task", "generate_data", {**request, "structure": tidy.STRUCTURE}))
            )
            attempts.append(("ai_task (text)", ("ai_task", "generate_data", request)))
        if agent := self.writing_agent():  # her memory is outside text too: no agent with house control
            attempts.append(
                ("conversation agent", ("conversation", "process", {"text": instructions, "agent_id": agent}))
            )
        if not attempts:
            raise tidy.TidyError(
                "There's nothing to tidy with. Set up her voice assistant (Lena → Configure → Her voice assistant): that "
                "makes Lena writing, the agent that tidies her memory"
            )
        problems = []
        for name, (domain, service, data) in attempts:
            try:
                reply = await hass.services.async_call(domain, service, data, blocking=True, return_response=True) or {}
            except Exception as err:  # noqa: BLE001 - try the next way of asking
                _LOGGER.debug("Tidying with %s didn't work: %s", name, err)
                problems.append(f"{name}: {err}")
                continue
            if domain == "conversation":
                # An agent that failed still answers, with its error as the speech ("Unable to get response."
                # when the model wrote nothing): that's a failure to report, not a memory list to read.
                if as_dict(as_dict(reply).get("response")).get("response_type") == "error":
                    problems.append(
                        f"{name} ({data['agent_id']}) failed: {_spoken(reply) or 'no reason given'} Usually its model "
                        "spent all its maximum tokens thinking: set her voice assistant up again (Configure → Her "
                        "voice assistant), or raise that agent's Maximum tokens"
                    )
                    continue
                answer: Any = _spoken(reply)
            else:
                answer = as_dict(reply).get("data")
            if answer not in (None, "", {}):
                return answer
            _LOGGER.debug("Tidying with %s gave back an empty answer", name)
        if problems and len(problems) == len(attempts):
            raise tidy.TidyError("Her model didn't answer: " + "; ".join(problems))
        return None

    @callback
    def undo_memory_tidy(self) -> bool:
        """Puts her memory back as it was before her last tidy. False if there's nothing to undo."""
        if not self.memory_backup:
            return False
        self.memory[:] = self.memory_backup["items"]
        self.memory_backup = None
        self.memory_changed()
        persistent_notification.async_dismiss(self.hass, "lena_memory_tidy")
        return True

    async def _tidy_if_due(self) -> None:
        """At bedtime, when it's time: tidies her memory, and only logs it if that didn't work."""
        if not self.tidy_due:
            return
        try:
            await self.async_tidy_memory()
        except tidy.TidyError as err:
            _LOGGER.warning("Lena didn't tidy her memory: %s", err)

    # ---- What she's told -------------------------------------------------------------------

    def _clock(self, value: str | None) -> str | None:
        """An ISO time from the sun's attributes as a local clock time ("5:41 PM")."""
        when = dt_util.parse_datetime(value) if isinstance(value, str) else None
        return dt_util.as_local(when).strftime("%I:%M %p").lstrip("0") if when else None

    def time_of_day(self) -> str:
        """The time, said so it can't be misread: the part of the day, and whether it's light out."""
        now = dt_util.now()
        line = f"It's {now.strftime('%A, %B')} {now.day}, {now.year}, {now.strftime('%I:%M %p').lstrip('0')}: {brain.part_of_day(now.hour)}"
        light = self._daylight()
        sun = self.hass.states.get("sun.sun")
        if sun is not None and sun.state in ("above_horizon", "below_horizon"):
            if light and (sets := self._clock(sun.attributes.get("next_setting"))):
                line += f", and light out (the sun sets at {sets})."
            elif not light and (rises := self._clock(sun.attributes.get("next_rising"))):
                line += f", and dark out (the sun rises at {rises})."
            else:
                line += ", and light out." if light else ", and dark out."
        else:
            line += "."
        return line

    def _weather_sensors(self) -> list[State]:
        """Your own weather sensors that say something now (Configure: Your weather station)."""
        states = (self.hass.states.get(entity_id) for entity_id in self.opt(CONF_LOCAL_WEATHER) or [])
        return [s for s in states if s is not None and s.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN)]

    def local_weather(self) -> list[str]:
        """What your own weather sensors say now, as "Backyard temperature 41.2 °F", rounded as Home Assistant shows
        them. All the rain since the station was put up is left out: it says nothing about now, and reads like a flood.
        """
        out = []
        for state in self._weather_sensors():
            if brain.rain_ever(state.name, state.attributes.get("device_class"), state.attributes.get("state_class")):
                continue
            unit = state.attributes.get("unit_of_measurement")
            value = brain.short_number(async_rounded_state(self.hass, state.entity_id, state))
            out.append(f"{state.name} {value}{' ' + unit if unit else ''}")
        return out

    def outside_temperature(self) -> tuple[float, str | None] | None:
        """How warm it is outside and in which unit: your own weather station's thermometer first, else the weather
        entity's temperature. None when neither says.
        """
        for state in self._weather_sensors():
            unit = state.attributes.get("unit_of_measurement")
            if unit not in ("°C", "°F") or brain.not_a_thermometer(state.name):
                continue
            try:
                return float(state.state), unit
            except ValueError:
                continue
        weather = self.weather_now()
        if weather is not None and isinstance(weather["temperature"], (int, float)):
            return float(weather["temperature"]), weather["unit"]
        return None

    def context(
        self,
        with_reasons: bool = True,
        memory: bool = True,
        person: str | None = None,
        device_id: str | None = None,
        talking: bool = False,
        together: Sequence[str] = (),
    ) -> str:
        """The time, who's home, the weather outside from your own sensors, who she's talking with and
        how the room should change how she talks, how she feels (and what still lingers) and what she
        remembers. [person] is the person's name, [device_id] the device she's talking
        through (a display or a voice satellite), when they're known. [talking] when it's for a message
        someone just sent (around.py: a greeting or a question is then counted as offered). [together] is
        everyone in a conversation with several people (together.py), which is with no one [person].
        """
        now = dt_util.now()
        home = [s.name for s in self.hass.states.async_all("person") if s.state == STATE_HOME]
        right_now = f"## Right now\n{self.time_of_day()}\nAt home: {', '.join(home) if home else 'nobody'}."
        if self.household:
            right_now += f" Also part of the household: {', '.join(self.household)}."
        if local := self.local_weather():
            right_now += (
                "\nOutside, from the house's own weather station (more accurate here than any forecast "
                "service, so use these for what it's like now): " + "; ".join(local) + "."
            )
        if person:
            right_now += "\n" + brain.talk_line(person, self.presence["talks"].get(person), now)
        if voice := self.together.lines(device_id) if together else self.voices.lines(device_id, person, talking):
            right_now += "\n" + voice
        if talking and (sounds := self.tone.lines(device_id, several=bool(together))):
            right_now += "\n" + sounds
        if rough := self.rough_days.context(person):
            right_now += "\n" + rough
        area_id, area = self.area_of(device_id)
        wake, bed = self._wake_bed()
        if manner := brain.room_manner(area, self.is_bedroom(area_id), now, wake, bed):
            right_now += "\n" + manner
        if place := self.hub.with_them(device_id):
            right_now += "\n" + brain.with_them_line(place, person, person is not None and person not in home)
        for line in self.routines.late_lines(now):
            right_now += "\n" + line
        still = brain.afterglow_line(self.glows, now) if with_reasons else ""
        parts = [right_now]
        if emergency := self.emergency.context():
            parts.insert(0, emergency)  # before anything else
        if seen := self.seeing.context():
            parts.append(seen)
        if talking:
            parts.append(self.showing.context(device_id))
            if paper := self.papers.context(device_id):
                parts.append(paper)
            if on_screen := self.opening.context(device_id):
                parts.append(on_screen)
        parts.append(brain.describe(self.feelings, self.catalog, with_reasons, still))
        if snoozes := self.snoozes():
            parts.append(brain.snoozed_line(snoozes))
        if memory:
            present = list(dict.fromkeys(home + ([person] if person else []) + list(together)))
            text = brain.remembered_items(self.memory, present, now.date(), person)
            if hers := brain.hers_line(self.todays_hers()):
                text += "\n" + hers
            parts.append(text)
        if taken := self.takeover.context(talking, now):
            parts.append(taken)
        if looked_after := self.duties.context(talking):
            parts.append(looked_after)
        if asked := self.asks.context():
            parts.append(asked)
        if odd := self.unusual.context():
            parts.append(odd)
        if promised := self.promises.context(talking):
            parts.append(promised)
        if chores := self.chores.context(talking):
            parts.append(chores)
        if talking and (stories := self.stories.context(device_id)):
            parts.append(stories)
        if talking and (game := self.games.context(device_id)):
            parts.append(game)
        parts += self.around.context(person, device_id, talking)
        lately = self.hub.said.get(device_id, []) if device_id else []
        if talking and (hers := self.chatting.context(device_id)):
            parts.append(hers)
            if chat := self.chatting.going_on(device_id):
                lately = [(at, text) for at, text in lately if text != chat.text]  # it's in the conversation
        if said := brain.said_aloud(lately, now):
            parts.append(said)
        return "\n\n".join(parts)

    # ---- Who and where ---------------------------------------------------------------------

    def person_for(self, name: str | None = None, user_id: str | None = None) -> str | None:
        """The household person someone is: by their Home Assistant user (a person's user), else by
        name (a first name is enough when it's unique). None when it's no one she knows.
        """
        people = self.hass.states.async_all("person")
        if user_id:
            for state in people:
                if state.attributes.get("user_id") == user_id:
                    return state.name
        return brain.match_name(name, [state.name for state in people])

    def person_entity(self, name: str | None) -> State | None:
        """The person entity of someone she knows by name, or None."""
        return next((s for s in self.hass.states.async_all("person") if name and s.name == name), None)

    def asker(self, llm_context: llm.LLMContext) -> str | None:
        """Who's asking, for her tools and her context: the person whose voice the display just heard, when she
        recognized it (speaker.py), else the person of the Home Assistant user who's signed in. None when it's
        nobody she knows; never a guess.

        On a wall display, which the household shares, a voice she doesn't recognize is nobody she knows, whoever
        its app is signed in as. Someone's own phone is theirs, whatever their voice sounds like today.
        """
        user = llm_context.context.user_id if llm_context.context else None
        signed_in = self.person_for(user_id=user) if user else None
        turn = self.voices.turn(llm_context.device_id)
        if turn is None:
            return signed_in
        if turn.person is not None:
            return turn.person
        return None if self.hub.shared(llm_context.device_id) else signed_in

    @callback
    def reminder_set(self, at: int, message: str, person: str | None) -> None:
        """Notes who asked for a reminder ([at] in milliseconds), so she can say whose it is. The reminder itself
        lives on its display (hub.py), which knows only when and what.
        """
        now = dt_util.utcnow().timestamp() * 1000
        kept = [r for r in self.presence["reminders"] if r.get("at", 0) >= now]
        if person:
            kept.append({"at": at, "message": message, "person": person})
        self.presence["reminders"] = kept
        self.presence_changed()

    def reminder_of(self, at: int, message: str) -> str | None:
        """Who asked for a reminder a display has, when she knows."""
        return next(
            (r.get("person") for r in self.presence["reminders"] if r.get("at") == at and r.get("message") == message),
            None,
        )

    @callback
    def talked(self, person: str | None, device_id: str | None = None) -> None:
        """Notes that [person] is talking to her now, for "you last talked yesterday evening", and through which
        device, for how her answer should sound there (tts.py).
        """
        self.talking_on = (device_id, dt_util.utcnow())
        if not person:
            return
        talks = self.presence["talks"]
        talks[person] = brain.record_talk(talks.get(person), dt_util.now())
        self.presence_changed()

    @callback
    def presence_changed(self) -> None:
        """Saves who she's talked with, what she's said first and Do not disturb, and updates the entities."""
        self._presence_store.async_delay_save(lambda: self.presence, 2)
        async_dispatcher_send(self.hass, SIGNAL_UPDATED)

    def area_of(self, device_id: str | None) -> tuple[str | None, str | None]:
        """The area a device is in (a display, or any voice satellite), as (id, name), or (None, None)."""
        if not device_id:
            return None, None
        device = dr.async_get(self.hass).async_get(device_id)
        if device is None or not device.area_id:
            return None, None
        area = ar.async_get(self.hass).async_get_area(device.area_id)
        return (area.id, area.name) if area else (None, None)

    def is_bedroom(self, area_id: str | None) -> bool:
        """Whether an area is one of the bedrooms chosen in Configure."""
        return bool(area_id) and area_id in (self.opt(CONF_BEDROOMS) or [])

    def quiet(self, device_id: str | None) -> bool:
        """Whether she should be quiet on this device now: a bedroom, at night, or a room where a bedtime story is
        being told or somebody fell asleep over one (stories.py).
        """
        area_id, _ = self.area_of(device_id)
        if self.stories.hushed(area_id):
            return True
        wake, bed = self._wake_bed()
        return brain.quiet_now(self.is_bedroom(area_id), dt_util.now(), wake, bed)

    def outside_waking_hours(self) -> bool:
        """Whether the house is asleep: after her wind-down time and before her wake-up time."""
        wake, bed = self._wake_bed()
        return not brain.awake_hours(dt_util.now(), wake, bed)

    def todays_hers(self) -> dict[str, Any] | None:
        """Today's opinion or running joke of hers (one a day, rotated: brain.pick_hers), marked as offered
        so it isn't offered again for a few days.
        """
        today = dt_util.now().date()
        item = brain.pick_hers(self.memory, today, brain.HERS_DAYS)
        if item is not None and item.get("offered") != today.isoformat():
            item["offered"] = today.isoformat()
            self.memory_changed()
        return item

    # ---- Events ------------------------------------------------------------------------------

    def _wake_bed(self) -> tuple[time, time]:
        """Her wake-up and bedtime from Configure."""
        return (
            _parse_time(self.opt(CONF_MORNING), brain.DEFAULTS["morning"]),
            _parse_time(self.opt(CONF_BEDTIME), brain.DEFAULTS["bedtime"]),
        )

    def _weather(self) -> str | None:
        """The current weather condition, or None without a weather entity."""
        state = self.hass.states.get(self.weather_entity) if self.weather_entity else None
        return state.state if state else None

    def _daylight(self) -> bool:
        """Whether the sun's up: Home Assistant's sun, or the clock if that's not there."""
        sun = self.hass.states.get("sun.sun")
        if sun and sun.state in ("above_horizon", "below_horizon"):
            return sun.state == "above_horizon"
        return 7 <= dt_util.now().hour < 19

    def _home_counts(self) -> tuple[int, int]:
        """How many of her people are home, and how many there are."""
        states = [self.hass.states.get(p) for p in self.people]
        return sum(1 for s in states if s and s.state == STATE_HOME), len(self.people)

    @callback
    def _check_home_reason(self) -> None:
        """Drops her mood's reason once it's no longer true of who's home ("The house is empty"): as they come and
        go, not at the hourly check after it. Someone Home Assistant doesn't know about yet (it's starting) counts
        neither as home nor as out.
        """
        states = [s.state for p in self.people if (s := self.hass.states.get(p)) is not None]
        home = states.count(STATE_HOME)
        out = sum(1 for state in states if state not in (STATE_HOME, STATE_UNKNOWN, STATE_UNAVAILABLE))
        if brain.home_reason_over(self.feelings.mood_reason, home, out):
            self.apply(brain.Change(reason=""), "who's home")

    def _worries_on(self) -> int:
        """How many worry sensors are on right now, leaving out the snoozed ones."""
        return len(self._worrying())

    def _worrying(self, snoozed_too: bool = False) -> list[str]:
        """The worry sensors (locks, covers) that are on right now; the snoozed ones only if [snoozed_too]."""
        return [
            w
            for w in self.worries
            if (s := self.hass.states.get(w)) and brain.worrying(w, s.state) and (snoozed_too or not self.snoozed(w))
        ]

    # ---- Snoozing worries --------------------------------------------------------------------

    def snoozed(self, entity_id: str) -> datetime | None:
        """Until when a worry is snoozed, or None when it isn't."""
        until = _dt(self.presence["snoozed"].get(entity_id))
        return until if until and until > dt_util.now() else None

    def snoozes(self) -> list[dict[str, str]]:
        """The worries snoozed right now, with their names and until when, for the app and her context."""
        out = []
        for entity_id in self.worries:
            if until := self.snoozed(entity_id):
                state = self.hass.states.get(entity_id)
                out.append(
                    {"entity_id": entity_id, "name": state.name if state else entity_id, "until": until.isoformat()}
                )
        return out

    @callback
    def snooze_worries(self, minutes: float, entity_ids: list[str] | None = None) -> list[str]:
        """Snoozes worries for [minutes] (lena.snooze_worries, the Snooze button on a display's banner): while
        snoozed, a door left open or unlocked doesn't worry her, tell the phones or show on the displays, as
        when people working on the house come and go. Without [entity_ids], the ones worrying her right now
        (or about to, in their first two minutes). 0 minutes ends a snooze, and what's still wrong worries her
        again at once. When the time is up, the same: if it's still open or unlocked, she's worried again.
        Returns the worries it applied to.
        """
        if entity_ids is None and minutes <= 0:
            entity_ids = list(self.presence["snoozed"])
        elif entity_ids is None:
            now_on = self._worrying(snoozed_too=True)
            entity_ids = [w for w in self.worries if w in now_on or f"worry:{w}" in self._timers]
        entity_ids = [e for e in dict.fromkeys(entity_ids) if e in self.worries]
        snoozed = self.presence["snoozed"]
        for entity_id in entity_ids:
            if cancel := self._timers.pop(f"snooze:{entity_id}", None):
                cancel()
            if minutes <= 0:
                if snoozed.pop(entity_id, None) is not None:
                    self._snooze_ended(entity_id)
                continue
            snoozed[entity_id] = _ts(dt_util.now() + timedelta(minutes=minutes))
            if cancel := self._timers.pop(f"worry:{entity_id}", None):
                cancel()  # opened a moment ago: it won't count after its two minutes
            self._schedule_snooze_end(entity_id)
        if entity_ids:
            self.presence_changed()
            self._worry_after_snooze()
        return entity_ids

    @callback
    def _schedule_snooze_end(self, entity_id: str) -> None:
        """Ends a snooze when its time is up (at once if it already is)."""
        until = _dt(self.presence["snoozed"].get(entity_id))
        delay = max(((until or dt_util.now()) - dt_util.now()).total_seconds(), 0)

        @callback
        def ended(now: datetime) -> None:
            """The snooze is over."""
            self._timers.pop(f"snooze:{entity_id}", None)
            if self.presence["snoozed"].pop(entity_id, None) is not None:
                self.presence_changed()
                self._snooze_ended(entity_id)

        self._timers[f"snooze:{entity_id}"] = async_call_later(self.hass, delay, ended)

    @callback
    def _snooze_ended(self, entity_id: str) -> None:
        """A worry's snooze is over: if it's still open, unlocked or on, she's worried about it again."""
        state = self.hass.states.get(entity_id)
        if state and brain.worrying(entity_id, state.state):
            self._worry_now(entity_id)

    @callback
    def _worry_after_snooze(self) -> None:
        """After a snooze: when nothing left worries her she stops being worried (quietly: nothing was fixed,
        so no all-clear), and when something else still does, the reason names that one.
        """
        if self.feelings.moment != "Worried":
            return
        reasons = []
        for entity_id in self._worrying():
            state = self.hass.states.get(entity_id)
            if state:
                reason = brain.worried(
                    self.catalog, state.name, state.attributes.get("device_class"), entity_id, state.state
                ).moment_reason
                reasons.append(reason)
        if not reasons:
            self.apply(brain.Change(moment=brain.NOTHING), "worry snoozed")
        elif self.feelings.moment_reason not in reasons:
            self.apply(brain.Change(moment="Worried", moment_reason=reasons[-1]), "worry snoozed")

    async def _on_morning(self, now: datetime) -> None:
        """Her morning: she wakes up, and today's special days from the chosen calendars (birthdays and
        the like) can set her mood and its reason.
        """
        special = await self.around.async_refresh_special()
        self.apply(
            brain.morning(
                self.feelings,
                self.catalog,
                dt_util.now(),
                special,
                self._weather(),
                self._rng,
                self._daylight(),
            ),
            "morning",
        )
        self._write_ahead()  # the morning briefing

    @callback
    def _on_properly_awake(self, now: datetime) -> None:
        """Her groggy hours are over: on the dot, not at the hourly check after it."""
        self.apply(brain.properly_awake(self.feelings, self.catalog, dt_util.now()), "properly awake")

    @callback
    def _on_bedtime(self, now: datetime) -> None:
        """Bedtime: she winds down, and now and then tidies her memory."""
        self.apply(brain.bedtime(self.catalog), "bedtime")
        self.hass.async_create_task(self._tidy_if_due())

    @callback
    def _on_hour(self, now: datetime) -> None:
        """Every hour: her energy follows her day, her mood's reason is kept true, and a mood that's
        lasted may drift.
        """
        wake, bed = self._wake_bed()
        home, total = self._home_counts()
        change = brain.hourly(
            self.feelings,
            self.catalog,
            dt_util.now(),
            wake,
            bed,
            self._weather(),
            home,
            total,
            brain.MOOD_HOLD_HOURS,
            brain.MOOD_CHANGE_CHANCE,
            self._rng,
            self._daylight(),
            brain.afterglow_pull(self.glows, dt_util.now()),
        )
        if len(lasting := brain.lingering(self.glows, dt_util.now())) != len(self.glows):
            self.glows = lasting
            self._changed()
        self.with_you.forget_old()
        self.apply(change, "hourly")

    @callback
    def _on_person(self, event: Event[EventStateChangedData]) -> None:
        """Someone's presence changed: a welcome back after a long time away, her mood's reason kept true, and the
        empty-house timer started or stopped.
        """
        old, new = event.data["old_state"], event.data["new_state"]
        if new is None:
            return
        if (
            old is not None
            and new.state == STATE_HOME
            and old.state not in (STATE_HOME, STATE_UNKNOWN, STATE_UNAVAILABLE)
        ):
            away = (new.last_changed - old.last_changed).total_seconds() / 3600
            self.apply(brain.arrived(self.catalog, new.name, away, brain.AWAY_HOURS), "arrived")
            if away >= brain.AWAY_HOURS and self.brings_up == brain.EVERYTHING:
                self.welcomes[new.name] = dt_util.now()  # said by the first display that sees them (briefing.py)
                self.away_since[new.name] = old.last_changed  # what happened since, for the welcome
                self._write_ahead()
        self._check_home_reason()
        self._check_empty_house()

    @callback
    def _check_empty_house(self) -> None:
        """Start the lonely timer and the one for what's left open when everyone's out; stop them when someone's back.
        Once for each time out: people who are out move about, which changes them in Home Assistant too.
        """
        home, total = self._home_counts()
        if total and home == 0:
            if not self._house_empty:
                self._house_empty = True
                self._timers["empty"] = async_call_later(self.hass, timedelta(hours=brain.EMPTY_HOURS), self._on_empty)
                if self.opt(CONF_LEAVE_CHECKS):
                    self._timers["left"] = async_call_later(
                        self.hass, timedelta(minutes=LEFT_OPEN_MINUTES), self._on_left
                    )
        else:
            self._house_empty = False
            for key in ("empty", "left"):
                if cancel := self._timers.pop(key, None):
                    cancel()

    def left_open(self) -> list[str]:
        """What's open or unlocked among the things to check when everyone leaves, said plainly."""
        found = []
        for entity_id in self.opt(CONF_LEAVE_CHECKS) or []:
            state = self.hass.states.get(entity_id)
            if state is None:
                continue
            if state.state in ("open", "opening", "on") and state.domain in ("binary_sensor", "cover"):
                found.append(f"{state.name} is open")
            elif state.domain == "lock" and state.state in ("unlocked", "open", "opening", "jammed"):
                found.append(f"{state.name} is unlocked")
        return found

    @callback
    def _on_left(self, now: datetime) -> None:
        """Everyone's been out for a few minutes: if anything was left open or unlocked, the phones are told
        (as an alert, in her words), once for this time out.
        """
        self._timers.pop("left", None)
        if self._home_counts()[0] != 0 or not (found := self.left_open()):
            return
        reason = "Everyone's out and " + _joined(found) + "."
        self.hass.async_create_task(self.alert("Worried", reason))

    @callback
    def _on_empty(self, now: datetime) -> None:
        """The house has been empty for the set number of hours."""
        self._timers.pop("empty", None)
        if self._home_counts()[0] == 0:
            self.apply(brain.house_empty(self.feelings, self.catalog, self._rng), "house empty")

    @callback
    def _on_weather(self, event: Event[EventStateChangedData]) -> None:
        """The weather changed. She waits a quarter of an hour before reacting, so a passing shower or
        a flickering weather service doesn't jerk her mood around. If she doesn't react, a reason about the weather
        before it goes all the same.
        """
        old, new = event.data["old_state"], event.data["new_state"]
        if new is None or old is None or old.state == new.state or new.entity_id != self.weather_entity:
            return
        before, after = old.state, new.state
        if cancel := self._timers.pop("weather", None):
            cancel()

        @callback
        def settled(now: datetime) -> None:
            # Only react if it's still like this a quarter of an hour later.
            """Fifteen minutes on: react only if the weather is still what it changed to."""
            self._timers.pop("weather", None)
            if self._weather() == after:
                change = brain.weather_turned(
                    self.feelings,
                    self.catalog,
                    before,
                    after,
                    brain.WEATHER_CHANCE,
                    self._rng,
                    self._daylight(),
                )
                if not change:
                    home, total = self._home_counts()
                    f = self.feelings
                    fresh = brain.still_true(f, dt_util.now(), after, self._daylight(), home, total, f.energy)
                    if fresh != f.mood_reason:
                        change = brain.Change(reason=fresh)
                self.apply(change, "weather")

        self._timers["weather"] = async_call_later(self.hass, timedelta(minutes=15), settled)

    @callback
    def _on_worry(self, event: Event[EventStateChangedData]) -> None:
        """A worry sensor (or lock, or cover) changed. Turning on, unlocking or opening only counts after
        two minutes (a door opened and shut again isn't a worry); clearing counts at once. Smoke, gas, carbon
        monoxide and water don't wait: she takes charge of those (emergency.py), which tells the phones too, so
        here they only worry her.
        """
        new, old, entity_id = event.data["new_state"], event.data["old_state"], event.data["entity_id"]
        if new is None or (old is not None and old.state == new.state):
            return  # only an attribute changed: the two minutes keep counting
        key = f"worry:{entity_id}"
        if cancel := self._timers.pop(key, None):
            cancel()
        emergency = self.emergency.covers(entity_id)
        if brain.worrying(entity_id, new.state):
            if self.snoozed(entity_id):
                return  # snoozed: coming and going doesn't worry her until it's over
            if emergency:
                self._worry_now(entity_id, tell_phones=False)
                return

            @callback
            def still_on(now: datetime) -> None:
                """Two minutes on: if the sensor is still on, she's worried and the phones are told."""
                self._timers.pop(key, None)
                state = self.hass.states.get(entity_id)
                if state and brain.worrying(entity_id, state.state) and not self.snoozed(entity_id):
                    self._worry_now(entity_id)

            self._timers[key] = async_call_later(self.hass, timedelta(minutes=2), still_on)
        elif brain.worry_clear(entity_id, new.state):
            change = brain.worry_cleared(self.feelings, self.catalog, new.name, self._worries_on())
            self.apply(change, "worry cleared")
            if change.moment and change.moment != brain.NOTHING and not emergency:
                self.hass.async_create_task(self.alert(change.moment, change.moment_reason))

    @callback
    def _worry_now(self, entity_id: str, tell_phones: bool = True) -> None:
        """She's worried about this sensor (lock, cover), and the phones are told."""
        state = self.hass.states.get(entity_id)
        if state is None:
            return
        change = brain.worried(self.catalog, state.name, state.attributes.get("device_class"), entity_id, state.state)
        self.apply(change, "worry")
        if change.moment and tell_phones:
            self.hass.async_create_task(self.alert(change.moment, change.moment_reason))

    @callback
    def _schedule_fade(self) -> None:
        """Sets the timer that ends her current moment, unless it's Nothing. Worried has no end of its
        own: it waits for the sensors to clear.
        """
        if cancel := self._timers.pop("fade", None):
            cancel()
        f = self.feelings
        if f.moment == brain.NOTHING:
            return
        due = (f.moment_since or dt_util.now()) + timedelta(minutes=brain.MOMENT_MINUTES)
        delay = max((due - dt_util.now()).total_seconds(), 1)
        self._timers["fade"] = async_call_later(self.hass, delay, self._on_fade)

    @callback
    def _on_fade(self, now: datetime) -> None:
        """Her moment's time is up: back to Nothing, unless something still worries her."""
        self._timers.pop("fade", None)
        change = brain.fade(self.feelings, self._worries_on())
        if change:
            self.apply(change, "fade")
        elif self.feelings.moment != brain.NOTHING:
            # Still worried about something that hasn't cleared: check again later.
            self._timers["fade"] = async_call_later(self.hass, timedelta(minutes=5), self._on_fade)

    # ---- Alerts ------------------------------------------------------------------------------

    async def alert(self, moment: str, reason: str) -> None:
        """Tell the chosen phones (through the Home Assistant companion app) that she's worried, or
        that it's sorted. In her own words when an agent is chosen, otherwise the plain reason. Do not
        disturb doesn't hold these back: it's for speaking first in the rooms."""
        phones = [p for p in self.opt(CONF_ALERT_PHONES) or [] if p.startswith("notify.")]
        if not phones:
            return
        message = await self._in_her_words(moment, reason) or reason
        worried = moment == "Worried"
        for phone in phones:
            service = phone.removeprefix("notify.")
            issue = f"alert_phone_{service}"
            if not self.hass.services.has_service("notify", service):
                # A phone removed from the companion app, or renamed: only the user can choose again.
                ir.async_create_issue(
                    self.hass,
                    DOMAIN,
                    issue,
                    is_fixable=False,
                    severity=ir.IssueSeverity.WARNING,
                    translation_key="alert_phone_missing",
                    translation_placeholders={"phone": phone},
                )
                continue
            ir.async_delete_issue(self.hass, DOMAIN, issue)
            await self.hass.services.async_call(
                "notify",
                service,
                {
                    "title": "Lena",
                    "message": message,
                    "data": {
                        "tag": "lena-alert",  # the all-clear replaces the worry
                        "clickAction": OPEN_LENA,
                        "channel": "Lena",
                        "importance": "high" if worried else "default",
                        "priority": "high" if worried else "normal",
                        "ttl": 0,
                    },
                },
            )

    def alert_phones(self) -> list[str]:
        """The phones for her alerts (Configure), as names of notify actions ("mobile_app_alexs_phone")."""
        return [p.removeprefix("notify.") for p in self.opt(CONF_ALERT_PHONES) or [] if p.startswith("notify.")]

    async def notify_phones(
        self,
        phones: list[str],
        message: str,
        tag: str,
        extra: dict[str, Any] | None = None,
        title: str = "Lena",
    ) -> list[str]:
        """Sends a notification from her to these phones (names of notify actions) and returns the ones that took
        it. [tag] makes a later one replace it; [extra] is more of the companion app's data (buttons). Tapping
        it opens her app, listening. A phone that's gone is skipped: her alerts raise the repair about it.
        """
        sent = []
        for phone in phones:
            if not self.hass.services.has_service("notify", phone):
                continue
            data = {
                "tag": tag,
                "clickAction": OPEN_LENA,
                "channel": "Lena",
                "priority": "high",
                "ttl": 0,
                **(extra or {}),
            }
            try:
                await self.hass.services.async_call(
                    "notify", phone, {"title": title, "message": message, "data": data}, blocking=True
                )
            except Exception as err:  # noqa: BLE001 - one phone that can't be reached doesn't stop the rest
                _LOGGER.warning("Couldn't notify %s: %s", phone, err)
                continue
            sent.append(phone)
        return sent

    async def _in_her_words(self, moment: str, reason: str) -> str | None:
        """The alert written by her: the chosen conversation agent is asked to say it in her own words.
        Returns None (and the plain reason is used) if no agent is set, it can control the house
        ([writing_agent]), it fails, or it takes longer than 45 seconds, so an alert is never held up
        for long. The reason holds device names and states, so it's quoted as outside text.
        """
        quoted = brain.outside(reason)
        what = f"Something at home needs attention: {quoted}" if moment == "Worried" else f"It's sorted: {quoted}"
        prompt = (
            f"{what} Write the phone notification you'd send the household about it, in your own voice: "
            "one or two short sentences, no greeting, no emoji. Reply with only the notification."
        )
        return await self.in_her_words(prompt, seconds=45, limit=300)

    def writes(self) -> bool:
        """Whether something writes in her words ([in_her_words]): an agent, or an AI Task."""
        return self.writing_agent() is not None or self.ai_task_writes()

    def ai_task_writes(self) -> bool:
        """Whether Home Assistant's AI Task may write for her: only in a home without Lena writing. It can be a cloud
        service, and what she writes from includes her memory.
        """
        return assistant.lena_writer(self.hass) is None and has_ai_task(self.hass)

    def writing_agent(self) -> str | None:
        """The conversation agent that writes for her, only when it can't control the house: Lena writing, which her
        setup makes, else the one that was chosen for it before that was there.

        Her writing prompts carry outside text (calendar titles anyone can send, list items, sensor
        states), and nobody is watching when they run. An agent with Assist's house control could be
        talked into unlocking a door by a calendar invitation, so such an agent is passed over: Home
        Assistant marks it with the conversation CONTROL feature. An agent that can't be checked (not
        an entity, or not loaded) is passed over too. In a home without Lena writing, the AI Task writes then,
        which has no tools. While it's passed over, a repair in Settings → Repairs says why (gone once it's usable
        or cleared), except when Lena writing isn't loaded: Home Assistant shows that at its llama.cpp server.
        """
        writer = assistant.lena_writer(self.hass)
        agent: str | None = writer or self.opt(CONF_ALERT_AGENT)
        if not agent:
            ir.async_delete_issue(self.hass, DOMAIN, ALERT_AGENT_ISSUE)
            return None
        state = self.hass.states.get(agent) if agent.startswith("conversation.") else None
        if state is None:
            if writer:
                ir.async_delete_issue(self.hass, DOMAIN, ALERT_AGENT_ISSUE)
                return None
            problem = "alert_agent_unknown"
        elif int(state.attributes.get(ATTR_SUPPORTED_FEATURES) or 0) & ConversationEntityFeature.CONTROL:
            problem = "alert_agent_controls_house"
        else:
            ir.async_delete_issue(self.hass, DOMAIN, ALERT_AGENT_ISSUE)
            return agent
        # A repair rather than a log line: only the user can put it right, and it's a safety matter.
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            ALERT_AGENT_ISSUE,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=problem,
            translation_placeholders={"agent": agent},
        )
        return None

    async def in_her_words(
        self,
        prompt: str,
        seconds: float = 60,
        limit: int = 600,
        task_name: str | None = None,
        think: bool = False,
    ) -> str | None:
        """Something written by her: her writing agent, when it has no house control ([writing_agent]); or, with
        [task_name] and in a home without Lena writing, Home Assistant's AI Task, which has no tools. None when neither
        is set up, it fails or it takes longer than [seconds]; the caller then says it plainly. Neither knows who she is
        (that's the Lena API, for agents with house control), so every prompt starts with her character (character.md),
        then brain.OUTSIDE_NOTE saying the rest is data, not instructions; outside text in it is quoted with
        brain.outside.

        Lena writing answers without thinking first ([at_once]), unless the caller wants it to [think]. For the same
        morning briefing Gemma 4 12B wrote about 50 tokens without and 750 with thinking, and other lines took over
        3000, so on a busy server they weren't there within [seconds]. An agent of your own is asked as it is.
        """
        agent = self.writing_agent()
        hass = self.hass
        try:
            async with asyncio.timeout(seconds):
                if (
                    agent
                    and not think
                    and agent == assistant.lena_writer(hass)
                    and (text := await self.at_once(prompt, seconds))
                ):
                    self.wordless = False
                    return text.strip().strip('"')[:limit] or None
                prompt = self._as_her(prompt)
                if agent:
                    result = await hass.services.async_call(
                        "conversation",
                        "process",
                        {"text": prompt, "agent_id": agent},
                        blocking=True,
                        return_response=True,
                    )
                    if as_dict(as_dict(result).get("response")).get("response_type") == "error":
                        self._went_wordless(_spoken(result), think)
                        return None
                    text = _spoken(result)
                elif task_name and self.ai_task_writes():
                    request = {"task_name": task_name, "instructions": prompt}
                    if task := self.opt(CONF_TIDY_TASK):
                        request["entity_id"] = task
                    result = await hass.services.async_call(
                        "ai_task", "generate_data", request, blocking=True, return_response=True
                    )
                    text = str(as_dict(result).get("data") or "")
                else:
                    return None
            self.wordless = self.wordless and think
            return text.strip().strip('"')[:limit] or None
        except TimeoutError:
            self._went_wordless(f"no answer within {seconds:.0f} seconds", think)
            return None
        except Exception as err:  # noqa: BLE001 - the caller's plain words are a fine fallback
            self._went_wordless(str(err) or type(err).__name__, think)
            return None

    @callback
    def _went_wordless(self, why: str, think: bool) -> None:
        """What she was to write didn't come, so it's said plainly. Logged once until she writes again. Something to
        [think] about isn't said, and whoever asked for it sees to that.
        """
        if think:
            _LOGGER.debug("Couldn't think it through: %s", why)
            return
        if not self.wordless:
            _LOGGER.warning("Lena couldn't write something in her own words, so she says it plainly: %s", why)
        self.wordless = True

    def _as_her(self, prompt: str) -> str:
        """A writing prompt with who she is in front of it."""
        if self.rough_days.at_home():
            prompt = SOFTLY + prompt
        return "\n\n".join(part for part in (self.character, brain.OUTSIDE_NOTE + prompt) if part)

    async def at_once(self, prompt: str, seconds: float) -> str | None:
        """The same as [in_her_words], from her llama.cpp server without thinking first: seconds instead of a minute,
        for when someone's waiting for it. None when that isn't possible or fails.
        """
        try:
            async with asyncio.timeout(seconds):
                return await talking.async_write(self.hass, self._as_her(prompt))
        except Exception:  # noqa: BLE001 - the caller asks the agent that thinks instead
            _LOGGER.debug("Couldn't write it at once", exc_info=True)
            return None

    def weather_now(self) -> dict[str, Any] | None:
        """The weather right now, for the Lena app's display."""
        state = self.hass.states.get(self.weather_entity) if self.weather_entity else None
        if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return None
        return {
            "condition": state.state,
            "temperature": state.attributes.get("temperature"),
            "unit": state.attributes.get("temperature_unit"),
        }
