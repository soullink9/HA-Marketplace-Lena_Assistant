"""Thinking for herself: every half hour in the house's waking hours she looks at how the house is, and decides
whether anything's worth doing, saying or asking. Most of the time nothing is.

Unlike what she looks after by rule (duties.py), nobody wrote down what she might notice: the porch light still on at
noon, the blinds shut on the first sunny day in a week. So it starts as a trial (Configure > What she does on her
own > Thinking for herself):

- Trial (the default): she thinks and decides, and does nothing. Each idea goes on the Lena Ideas to-do list
  (todo.lena_ideas) in plain words ([Thinking.in_words]), with when, why, and whether she'd have done it or what
  would have held it back, so the household can see what she'd be like. How many she had today is on the Lena
  Thoughts sensor (sensor.lena_thoughts).
- On: she does it as herself, and tells someone after; or says it, the next time someone comes into a room with a
  display (briefing.py, kind thought), unless it claims she did something ([CLAIMS_A_DEED]); or asks on the phones, with Yes, Leave it and Stop asking (asks.py).
- Off.

Her model only picks from a numbered list of lights, fans and covers made here: no locks, doors, garage, alarms,
valves, cameras, plugs or thermostats, nothing in a bedroom, nothing on the never-touch list, nothing that's as an
automation set it (automations.py) and nothing somebody told her to stop doing. Whatever it answers, plain rules decide whether it happens ([Thinking.held]): a few times a day at
most, not something somebody just changed, not the same thing twice, no light off or blind open around people after
dark. An answer that isn't one of the choices does nothing.

It runs on the household's own model, with no tools, and gives way to people: never while someone's talking to her
or while she's writing what she'll say first, stopped when either starts (Briefings.hold and _write), and skipped when
nothing in the house has changed.
"""

import asyncio
from datetime import datetime, timedelta
import json
import logging
import re
from typing import TYPE_CHECKING, Any

from homeassistant.core import CALLBACK_TYPE, HomeAssistant, State, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import brain
from .const import CONF_THINKING, DOMAIN, SIGNAL_UPDATED

if TYPE_CHECKING:
    from .core import LenaCore  # core.py loads this module


_LOGGER = logging.getLogger(__name__)

MODES = ("trial", "on", "off")  # Thinking for herself in Configure, in the order the choice shows them
THINK_MINUTES = 30
LOOK_MINUTES = 5  # how often she sees whether it's time: one that was stopped by someone talking is made up soon
THINK_SECONDS = 180  # her model may think a while; nobody's waiting for it
MOST_THINGS = 40  # so the list doesn't crowd out the rest
DOMAINS = ("light", "fan", "cover")
ACTIONS = {"turn_on": "on", "turn_off": "off", "open": "open", "close": "closed"}  # and the state each leads to
MAX_DEEDS = 4  # a day, asks included
MAX_SAYS = 2  # a day
LEFT_ALONE_MINUTES = 60  # something that changed this lately is how somebody wants it
AGAIN_HOURS = 12  # not the same thing again within this
UNDONE_DAYS = 14  # she did it and somebody changed it back: not again for this long
SAY_MINUTES = 60  # what she'd say is about now: forgotten after this
KEEP = 100  # ideas on the to-do list: enough to look back over a week or more of the trial
ON_SENSOR = 20  # the latest of them, as the sensor's attributes: Home Assistant doesn't record more than 16 KB
WORDS_MAX = 200
HELD_BACK = "held back: "  # and what held it back, as what came of an idea
# What came of an idea, in words for the to-do list: in the trial, by what she decided; else by its "done".
WOULD_HAVE = {
    "do": "She'd have done it, and told you after.",
    "ask": "She'd have asked on your phone.",
    "say": "She'd have said it to whoever came in.",
}
OUTCOMES = {
    "done": "She did it.",
    "asked": "She asked on your phone.",
    "to say": "She says it to whoever comes in within the hour.",
    "said": "She said it.",
    "it didn't work": "She tried, and it didn't work.",
}
# Saying something changes nothing in the house, so this is never true when she says it: "I'm turning the tree off",
# "I've kept things as they are", "Turning off the lights".
DEED = r"(?:turn|switch|shut|clos|open|dimm|lower|rais|start|stopp|sett|putt|adjust|leav|keep)"
CLAIMS_A_DEED = re.compile(
    rf"\bI\s*(?:['’](?:m|ve|ll)|am|have|will)?\s+(?:(?:just|already|now|also|going to|gonna)\s+)*"
    rf"(?:{DEED}(?:e|ed|ing|s)?|dim|stop|set|put|left|kept)\b|(?:^|[.!?]\s+){DEED}ing\b",
    re.IGNORECASE,
)


def _number(device: Any, things: list[str]) -> int | None:
    """Which of [things] her model means, from 1: by its number, or by its name, which it often gives instead. None
    when it's neither, or when several have that name.
    """
    named = str(device).strip(" «»").casefold()
    number = int(named) if named.isdecimal() else None
    if number is None:
        found = [n for n, name in enumerate(things, 1) if name.strip().casefold() == named]
        number = found[0] if len(found) == 1 else None
    return number if number is not None and 1 <= number <= len(things) else None


def decided(answer: str | None, things: list[str]) -> dict[str, Any] | None:
    """What her model decided: {"decision", "why"} and, for do and ask, "device" (its number in [things], from 1) and
    "action"; for say and ask, "words". None when it isn't one of the choices she was given, whatever else it says.
    """
    start = (answer or "").find("{")
    if not answer or start < 0:
        return None
    try:
        found, _ = json.JSONDecoder().raw_decode(answer[start:])
    except ValueError:
        return None
    if not isinstance(found, dict):
        return None
    decision = found.get("decision")
    if decision in list(ACTIONS) and found.get("action") in (decision, None):
        # "turn_off" where "do" was asked for: her model does that now and then, and it's as clear.
        decision, found["action"] = "do", decision
    if decision not in ("nothing", "say", "do", "ask"):
        return None
    out: dict[str, Any] = {"decision": decision, "why": " ".join(str(found.get("why") or "").split())[:WORDS_MAX]}
    if decision in ("say", "ask"):
        out["words"] = " ".join(str(found.get("words") or "").split())[:WORDS_MAX]
        if not out["words"]:
            return None
    if decision in ("do", "ask"):
        device = _number(found.get("device"), things)
        if device is None or found.get("action") not in ACTIONS:
            return None
        out.update(device=device, action=found["action"])
    return out


class Thinking:
    """Her half-hourly look at the house, and what came of it."""

    def __init__(self, hass: HomeAssistant, core: LenaCore) -> None:
        """Loaded from its store by async_start."""
        self.hass = hass
        self.core = core
        # Ideas, newest first: {"at", "decision", "what", "why", "done" (done, said, asked, trial, or what held it
        # back)}. Thoughts that came to nothing are only counted.
        self.ideas: list[dict[str, str]] = []
        self.today: dict[str, Any] = {"date": "", "thoughts": 0, "ideas": 0, "deeds": 0, "says": 0}
        self.did: dict[str, str] = {}  # "entity_id|action" -> when she last did or asked it (or would have: trial)
        self.undone: dict[str, str] = {}  # "entity_id|action" -> when somebody changed it back
        self.say: dict[str, str] | None = None  # {"at", "words"}: waiting for someone to come in
        self._last: datetime | None = None  # when she last thought
        self._seen = ""  # the house as it was then
        self._task: asyncio.Task[None] | None = None
        self._store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.thinking")
        self._unsub: CALLBACK_TYPE | None = None

    @property
    def mode(self) -> str:
        """Trial, on or off (Configure). Off too when she takes nothing over at all."""
        mode = self.core.opt(CONF_THINKING)
        return mode if mode in MODES and self.core.takeover.on else "off"

    async def async_start(self) -> None:
        """Loads her latest ideas, and starts looking."""
        saved = await self._store.async_load() or {}
        self.ideas = saved.get("ideas") or []
        self.today = saved.get("today") or self.today
        self.did = saved.get("did") or {}
        self.undone = saved.get("undone") or {}
        if self.mode != "off":
            self._unsub = async_track_time_interval(self.hass, self._on_time, timedelta(minutes=LOOK_MINUTES))

    @callback
    def async_stop(self) -> None:
        """Stops looking, and a thought she's in the middle of."""
        if self._unsub:
            self._unsub()
            self._unsub = None
        self.hold()

    @callback
    def hold(self) -> None:
        """Someone started talking to her, or what she'll say first is being written: her model is for that. She
        thinks again a little later.
        """
        if self._task and not self._task.done():
            self._task.cancel()
            self._last = None

    def _save(self) -> None:
        self._store.async_delay_save(
            lambda: {"ideas": self.ideas, "today": self.today, "did": self.did, "undone": self.undone}, 2
        )
        async_dispatcher_send(self.hass, SIGNAL_UPDATED)

    # ---- When --------------------------------------------------------------------------------------

    @callback
    def _on_time(self, at: datetime) -> None:
        now = dt_util.now()
        wake, bed = self.core._wake_bed()
        if (
            (self._task and not self._task.done())
            or (self._last and now - self._last < timedelta(minutes=THINK_MINUTES))
            or not brain.awake_hours(now, wake, bed)
            or not self.core.writes()
            or self.core.briefings.talking(self.core, now)
            # Both look at the same moment, five minutes after she loads too: what somebody will hear goes first.
            or self.core.briefings.writing
        ):
            return
        self._last = now
        self._task = self.hass.async_create_background_task(self.think(), "Lena thinking for herself")

    # ---- What she sees -----------------------------------------------------------------------------

    def _things(self) -> list[tuple[State, str | None]]:
        """The lights, fans and covers she may decide about, with their area: see the top of this file."""
        takeover, duties = self.core.takeover, self.core.duties
        stopped = {key.split("|", 1)[0] for key in takeover.stopped}
        bedrooms = duties._bedrooms()
        things = []
        for state in (s for d in DOMAINS for s in self.hass.states.async_all(d)):
            area = duties._area(state.entity_id)
            if (
                state.state in ACTIONS.values()
                and state.entity_id not in stopped
                and area not in bedrooms
                and takeover.may_touch(state.entity_id)
                and not takeover.automations.has(state.entity_id)
            ):
                things.append((state, area))
        return things[:MOST_THINGS]

    def _someone_in(self, area: str | None) -> str:
        """Whether somebody's in that room, as words."""
        found = self.core.seeing.someone_in(area)
        return "can't tell whether anyone's there" if found is None else "someone's there" if found else "nobody there"

    def _dark(self) -> bool:
        """Whether the sun is down (never, without Home Assistant's sun)."""
        sun = self.hass.states.get("sun.sun")
        return sun is not None and sun.state == "below_horizon"

    def _house(self, things: list[tuple[State, str | None]], now: datetime) -> tuple[list[str], list[str]]:
        """The house as she reads it, and what of it counts as a change since the last time (the same without how
        long ago). Names and the weather come from outside, so they're quoted.
        """
        areas = ar.async_get(self.hass)
        lines, changes = [], []
        home, people = self.core._home_counts()
        where = f"{home} of {people} people home." if people else "Someone may be home."
        weather = self.core.weather_now()
        outside = f" Weather: {brain.outside(weather['condition'])}." if weather else ""
        light = "dark" if self._dark() else "light"
        lines.append(f"{where} It's {light} outside.{outside}")
        changes.append(lines[0])
        for n, (state, area_id) in enumerate(things, 1):
            area = areas.async_get_area(area_id) if area_id else None
            how = state.state
            if state.domain == "light" and isinstance(level := state.attributes.get("brightness"), (int, float)):
                how += f" at {round(level / 255 * 100)}%"
            for_long = int((now - state.last_changed).total_seconds() // 60)
            long = f"{for_long} minutes" if for_long < 120 else f"{for_long // 60} hours"
            what = f"{brain.outside(state.name)} ({state.domain}, {brain.outside(area.name) if area else 'no room'})"
            who = self._someone_in(area_id)
            lines.append(f"{n}. {what}: {how} for {long}; {who}")
            changes.append(f"{state.entity_id} {how} {who}")
        return lines, changes

    def _prompt(self, house: list[str], now: datetime) -> str:
        """The question to her model."""
        earlier = [
            f"- {i['what']} ({i['why']})"
            for i in self.ideas
            if i["at"][:10] == now.date().isoformat() and i["decision"] != "say"
        ]
        return (
            "You're looking over the house on your own; nobody asked you anything. Decide whether one small thing is "
            "worth doing, asking or saying now. Nearly always the right answer is nothing: people like their house how "
            "they left it. Only act on something they'd clearly thank you for, that you can see from the lines below.\n"
            f"It's {now.strftime('%A')} {brain.clock_words(now.hour * 60 + now.minute)}.\n"
            + "\n".join(house)
            + (("\nYour ideas earlier today (don't repeat them):\n" + "\n".join(earlier)) if earlier else "")
            + "\n\nEmpty rooms in the evening, closing up when everyone leaves and dimming before bed are already seen "
            "to: leave those. Don't change what's in use, or what changed in the last hour.\n"
            "- nothing: the usual. Also when all you have is a remark: about the weather, how someone's day is going, or "
            "that everything's fine.\n"
            "- do: change one numbered thing (turn_on or turn_off a light or fan, open or close a cover). A light left on "
            "for hours where nobody is, or one outside in daylight, is this: turn it off, don't mention it.\n"
            "- ask: the same, when you're not sure they'd want it. words: the question, answered with yes or no.\n"
            "- say: rarely, for what they'd want to know and see to themselves, and no numbered thing can fix. words: one "
            "short sentence, in your own voice. Saying it changes nothing in the house, so never say that you did, are "
            "doing or will do something.\n"
            'Reply with only JSON: {"decision": "nothing", "device": null, "action": null, "words": null, '
            '"why": "a few words"}. decision is nothing, do, ask or say. For do and ask, device is the '
            "thing's number in the list above, such as 2."
        )

    # ---- Thinking ----------------------------------------------------------------------------------

    async def think(self) -> None:
        """One look at the house: asks her model, checks what it decided, and does it, or notes it (trial)."""
        now = dt_util.now()
        if self.today["date"] != now.date().isoformat():
            self.today = {"date": now.date().isoformat(), "thoughts": 0, "ideas": 0, "deeds": 0, "says": 0}
        self._look_back(now)
        things = self._things()
        house, changes = self._house(things, dt_util.utcnow())
        if not things or (seen := "\n".join(changes)) == self._seen:
            return
        answer = await self.core.in_her_words(
            self._prompt(house, now), seconds=THINK_SECONDS, limit=2000, task_name="Lena thinking", think=True
        )
        if answer is None:
            return  # no answer: she looks again next time
        self._seen = seen
        self.today["thoughts"] += 1
        idea = decided(answer, [state.name for state, _ in things])
        if idea is None:
            _LOGGER.debug("Her thought wasn't one of the choices: %s", answer)
        elif idea["decision"] != "nothing":
            await self._act_on(idea, things, now)
        self._save()

    async def _act_on(self, idea: dict[str, Any], things: list[tuple[State, str | None]], now: datetime) -> None:
        """Does, says or asks it when she may, and notes it either way."""
        decision, why = idea["decision"], idea["why"] or "it seemed right"
        if decision == "do" and self.core.takeover.mode == "ask":
            decision = "ask"
        self.today["ideas"] += 1
        if decision == "say":
            what = idea["words"]
            held = None
            if CLAIMS_A_DEED.search(what):
                held = f"{HELD_BACK}she'd be saying she did something she didn't"
            elif self.today["says"] >= MAX_SAYS:
                held = f"{HELD_BACK}she says at most {MAX_SAYS} a day"
            if held is None:
                self.today["says"] += 1
        else:
            thing, area = things[idea["device"] - 1]
            what = f"{idea['action'].replace('_', ' ')} {thing.name}"
            held = self.held(thing.entity_id, area, idea["action"], now)
            if held is None and decision == "ask" and not self.core.asks.may_ask_about(thing.entity_id):
                held = f"{HELD_BACK}you'd rather not be asked about it"
            if held is None:
                self.today["deeds"] += 1
                self.did[f"{thing.entity_id}|{idea['action']}"] = now.isoformat()
        if held is not None:
            done = held
        elif self.mode != "on":
            done = "trial"
        elif decision == "say":
            self.say = {"at": now.isoformat(), "words": what}
            self.core.briefings.prepare_soon(self.core)
            done = "to say"
        elif decision == "ask":
            question = idea.get("words") or f"Shall I {what}? {why[0].upper() + why[1:]}."
            asked = await self.core.asks.ask("thought", question, [(thing.entity_id, idea["action"])])
            done = "asked" if asked else f"{HELD_BACK}she couldn't ask on a phone"
        else:
            did, _ = await self.core.takeover.do_all([(thing.entity_id, idea["action"])], f"her own idea: {why}")
            done = "done" if did else "it didn't work"
            if did:
                self.core.duties._did(f"it was your own idea to {what} ({why})")
        entry = {"at": now.isoformat(), "decision": decision, "what": what, "why": why, "done": done}
        self.ideas = [entry, *self.ideas][:KEEP]

    def held(self, entity_id: str, area: str | None, action: str, now: datetime) -> str | None:
        """What keeps her from doing this now, or None. Looked at after her model answered, which can take minutes:
        the house may have changed. The trial goes by the same rules, so it shows what would really happen.
        """
        state = self.hass.states.get(entity_id)
        service = self.core.takeover.may_do(entity_id, action)
        key = f"{entity_id}|{action}"
        undone = dt_util.parse_datetime(self.undone.get(key) or "")
        last = dt_util.parse_datetime(self.did.get(key) or "")
        reason = None
        if state is None or service is None:
            reason = "she can't, or may not"
        elif self.core.takeover.automations.has(entity_id):
            reason = "an automation set it that way"
        elif state.state == ACTIONS[action]:
            reason = "it already is"
        elif self.today["deeds"] >= MAX_DEEDS:
            reason = f"at most {MAX_DEEDS} a day"
        elif dt_util.utcnow() - state.last_updated < timedelta(minutes=LEFT_ALONE_MINUTES):
            reason = "it changed within the last hour"
        elif undone and now - undone < timedelta(days=UNDONE_DAYS):
            reason = "somebody changed it back last time"
        elif last and now - last < timedelta(hours=AGAIN_HOURS):
            reason = "she did, or thought of it, earlier today"
        elif action == "turn_off" and self.core.seeing.someone_in(area):
            reason = "someone's in the room"
        elif self._dark() and self.core.takeover.someone_home():
            # A light that goes out over someone the sensors missed, or blinds that open on a lit room.
            if state.domain == "light" and action == "turn_off":
                reason = "it's dark and someone's home"
            elif action == "open":
                reason = "it's dark out and someone's home"
        return f"{HELD_BACK}{reason}" if reason else None

    def _look_back(self, now: datetime) -> None:
        """What she did lately that somebody changed back: not again for a while. Forgets what no longer counts."""
        for key, at in list(self.did.items()):
            when = dt_util.parse_datetime(at) or now
            entity_id, action = key.split("|", 1)
            state = self.hass.states.get(entity_id)
            if (
                self.mode == "on"
                and state is not None
                and state.state in ACTIONS.values()
                and state.state != ACTIONS[action]
                and now - when < timedelta(hours=AGAIN_HOURS)
                and any(i["at"] == at and i["done"] == "done" for i in self.ideas)
            ):
                self.undone[key] = now.isoformat()
            if now - when >= timedelta(hours=AGAIN_HOURS) or key in self.undone:
                del self.did[key]
        for key, at in list(self.undone.items()):
            if now - (dt_util.parse_datetime(at) or now) >= timedelta(days=UNDONE_DAYS):
                del self.undone[key]

    # ---- Saying it ---------------------------------------------------------------------------------

    def to_say(self, now: datetime) -> dict[str, str] | None:
        """Something she thought of telling whoever comes in, while it's still about now."""
        if self.say and now - (dt_util.parse_datetime(self.say["at"]) or now) >= timedelta(minutes=SAY_MINUTES):
            self.say = None
        return self.say

    async def words(self, say: dict[str, str]) -> str:
        """It's in her words already."""
        return say["words"]

    def said(self, say: dict[str, str]) -> None:
        """She's said it."""
        self.say = None
        for idea in self.ideas:
            if idea["at"] == say["at"]:
                idea["done"] = "said"
        self._save()

    # ---- Lena Ideas and Lena Thoughts --------------------------------------------------------------

    @staticmethod
    def in_words(idea: dict[str, str]) -> tuple[str, str]:
        """An idea as an item of the to-do list: what, and under it what came of it, then when and why. In that order,
        since Home Assistant shows only three lines of it on a phone. It's Markdown there, where only an empty line
        starts a new one.
        """
        at = dt_util.as_local(dt_util.parse_datetime(idea["at"]) or dt_util.now())
        what, decision, done = idea["what"], idea["decision"], idea["done"]
        title = {"say": f"Say: “{what}”", "ask": f"Ask first: {what}?"}.get(decision, what[:1].upper() + what[1:])
        when = f"{at.strftime('%a, %b')} {at.day}, {brain.clock_words(at.hour * 60 + at.minute)}"
        if done.startswith(HELD_BACK):
            outcome = f"Held back: {done.removeprefix(HELD_BACK)}."
        elif done == "trial":
            outcome = WOULD_HAVE[decision]
        else:
            outcome = OUTCOMES.get(done, done)
        return title, f"{outcome}\n\n{when}. Why: {idea['why']}"

    def ideas_today(self) -> int:
        """How many ideas she's had today."""
        return int(self.today["ideas"]) if self.today["date"] == dt_util.now().date().isoformat() else 0

    def describe(self) -> dict[str, Any]:
        """For the sensor: the mode, how often she looked today, and her latest ideas."""
        looked = self.today["thoughts"] if self.today["date"] == dt_util.now().date().isoformat() else 0
        return {"mode": self.mode, "looked_today": looked, "recent": self.ideas[:ON_SENSOR]}
