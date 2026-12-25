"""A bad day: someone says they're sick, slept terribly or are having a hard time, and she's gentler with them until
the next morning.

"I'm sick today" is enough: her agent notes it with remember_fact (kind rough_day), and it isn't a memory, so it's
gone by itself. Until then:

- She's still herself, only softer with that person: her context says so when they (or someone she can't tell) are
  talking to her. She doesn't tell anyone else about it.
- While they're home she leaves the small things she'd say first for another day (SMALL_THINGS), asks no
  getting-to-know-you questions, and what she does say is written softly (LenaCore.in_her_words). Worries, promises
  and the morning briefing still come.
- A few hours later she asks how they're doing, once, when they're home and someone comes into a room with a display
  (briefing.py, kind check_in).

"I'm feeling better" ends it (forget_fact). Kept with who she's talked with (LenaCore.presence).
"""

from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.const import STATE_HOME
from homeassistant.exceptions import ServiceValidationError
from homeassistant.util import dt as dt_util

from . import brain
from .const import DOMAIN

if TYPE_CHECKING:
    from .core import LenaCore  # core.py loads this module


ASK_HOURS = 3  # how long after they said it she asks how they're doing
LEAST_HOURS = (
    12  # it lasts until the next morning that's at least this far off: said in the evening, the day after counts
)
# What can wait while someone's having a bad day at home (briefing.Plan.kind).
SMALL_THINGS = {"chat", "took_over", "chore", "thought", "routine", "season", "upkeep"}
SOFTLY = "Someone at home is having a hard day: you're entirely yourself, only softer and a little shorter. Don't mention it. "


class RoughDays:
    """Who's having a bad day, since when, and whether she's asked how they are."""

    def __init__(self, core: LenaCore) -> None:
        """Reads and changes the core's presence, which is saved between restarts."""
        self.core = core

    def now(self) -> dict[str, dict[str, Any]]:
        """Everyone having one right now: {name: {"what", "since", "until", "asked"}}, after forgetting the ones
        that are over.
        """
        rough: dict[str, dict[str, Any]] = self.core.presence.setdefault("rough", {})
        now = dt_util.now()
        for who in [w for w, r in rough.items() if (dt_util.parse_datetime(r["until"]) or now) <= now]:
            del rough[who]
        return rough

    def note(self, what: str, about: str | None, by: str | None) -> dict[str, Any]:
        """Someone's having a bad day: who it's [about], else who said so, else the only person home. Refused with
        a message when she can't tell who, rather than guessed.
        """
        at_home = [s.name for s in self.core.hass.states.async_all("person") if s.state == STATE_HOME]
        who = brain.match_name(about, self.core.names()) or by or (at_home[0] if len(at_home) == 1 else None)
        if who is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="rough_day_whose")
        now = dt_util.now()
        wake, _ = self.core._wake_bed()
        until = now.replace(hour=wake.hour, minute=wake.minute, second=0, microsecond=0)
        while until - now < timedelta(hours=LEAST_HOURS):
            until += timedelta(days=1)
        summary = brain.outside(what)
        self.now()[who] = {"what": what.strip(), "since": now.isoformat(), "until": until.isoformat(), "asked": False}
        self.core.presence_changed()
        return {
            "summary": f"{who}: {summary}, until {brain.when_ahead(until, now)}",
            "kind": brain.ROUGH_DAY,
            "about": who,
        }

    def over(self, text: str) -> str | None:
        """They're better ("rough day Alex", as her context tells her to say it): forgotten. Returns whose it was."""
        rough, said = self.now(), text.lower()
        if "rough day" not in said:
            return None
        who = next((w for w in rough if w.lower() in said), None) or (next(iter(rough)) if len(rough) == 1 else None)
        if who is None:
            return None
        del rough[who]
        self.core.presence_changed()
        return f"{who}'s rough day"

    def _home(self, who: str) -> bool:
        """Whether they're home; for someone who isn't a person in Home Assistant, whether anyone is."""
        person = self.core.person_entity(who)
        return person.state == STATE_HOME if person else self.core.takeover.someone_home()

    def at_home(self) -> bool:
        """Whether someone having a bad day is home."""
        return any(self._home(who) for who in self.now())

    def context(self, person: str | None) -> str:
        """Her part of the prompt when [person] (None: she can't tell who) is talking to her."""
        now = dt_util.now()
        lines = []
        for who, day in self.now().items():
            if person not in (None, who):
                continue
            since = dt_util.as_local(dt_util.parse_datetime(day["since"]) or now)
            lines.append(
                (f"If this is {who} you're talking with: they're" if person is None else f"{who} is")
                + f" having a rough day (said {brain.when_words(since, now)}: {brain.outside(day['what'])}). You're still "
                "entirely yourself, humor and all, only gentler with them today: a little softer and shorter, no "
                "pushing, and what can wait waits. Don't keep bringing it up. When they say they're better, call "
                f"forget_fact with: rough day {who}."
            )
        return "\n".join(lines)

    def to_ask(self, now: datetime) -> str | None:
        """Someone home to ask how they're doing: a few hours after they said it, once, in the house's waking hours."""
        wake, bed = self.core._wake_bed()
        if not brain.awake_hours(now, wake, bed):
            return None
        for who, day in self.now().items():
            since = dt_util.parse_datetime(day["since"]) or now
            if not day["asked"] and now - since >= timedelta(hours=ASK_HOURS) and self._home(who):
                return who
        return None

    def asked(self, who: str) -> None:
        """She's asked them."""
        if who in self.now():
            self.now()[who]["asked"] = True
            self.core.presence_changed()

    async def check_in(self, who: str) -> str:
        """Asking how they're doing, in her words. What it is stays out of it: others may be in the room."""
        prompt = (
            f"{who} told you earlier that they're having a rough day, and someone just came in, probably them. Ask {who} "
            "how they're doing now, in one short, warm spoken sentence, in your own voice. Don't say what was wrong. "
            "Reply with only what you'd say."
        )
        return await self.core.in_her_words(prompt, task_name="Lena checking in") or f"How are you doing, {who}?"
