"""Whose turn is it: the household's chores, who did them last, and whose turn is next.

"I fed Yuki" is enough: she notes who and when, so "has anyone fed Yuki?" gets a real answer, and says so when
someone just did it already. A chore can have turns ("Alex and Sam take turns with the dishes") and times ("Yuki
eats at 8 and 6", "the plants every three days"). One with times that nobody has said they did gets one light
nudge: half an hour after it was due, the next time someone comes into a room with a display (briefing.py, under
the same rules as everything she says first), or when they talk to her. Set up, noted, undone and removed with her
household_chores tool (llm_api.py); nothing to configure.

She only knows what she's told, so she says a chore hasn't been ticked off, never that it wasn't done. Who did it
is the Home Assistant user talking to her (LenaCore.asker) or the name they say; when she can't tell, it's noted
without a name rather than guessed.
"""

from datetime import date, datetime, time, timedelta
import re
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import brain
from .const import DOMAIN

if TYPE_CHECKING:
    from .core import LenaCore  # core.py loads this module


MAX_CHORES = 20  # each one is a line in every prompt
LOG_KEPT = 10  # the last times each was done
DEFAULT_TIME = "18:00"  # when a chore with days but no time is due
GRACE_MINUTES = 30  # late this long before she says anything
NUDGE_HOURS = 6  # after this long she lets it go
AGAIN_HOURS = 3  # done again within this long: worth mentioning ("Sam already did")
SAME_MINUTES = 10  # the same person saying so twice within this long is one time
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
DAY_GROUPS = {
    "day": range(7),
    "daily": range(7),
    "days": range(7),
    "everyday": range(7),
    "weekday": range(5),
    "weekdays": range(5),
    "weekend": range(5, 7),
    "weekends": range(5, 7),
}
SELF = {"me", "i", "myself", "user", "the user"}  # the model writing "me" as who did it
# Words that don't tell one chore from another, and past tenses said when it's done.
SMALL_WORDS = {"the", "a", "an", "our", "my", "to", "just", "have", "has", "been", "i", "we", "of", "it", "up"}
VERBS = {"fed": "feed", "took": "take", "taken": "take", "did": "do", "done": "do", "swept": "sweep", "gave": "give"}
VERBS |= {"given": "give", "made": "make", "ran": "run", "put": "put", "bought": "buy", "cleaned": "clean"}


class ChoreError(ValueError):
    """Something's missing or unclear; the message says what, for her to ask or fix."""


def _key(name: str) -> frozenset[str]:
    """The words that make a chore that chore: "fed the dogs" and "feed the dog" are the same one."""
    words = [VERBS.get(w, w) for w in re.findall(r"[a-z0-9']+", name.lower()) if w not in SMALL_WORDS]

    def stem(word: str) -> str:
        for ending in ("ing", "ed", "s"):
            if word.endswith(ending) and len(word) - len(ending) >= 3:
                word = word[: -len(ending)]
                # "emptied" and "empty", "mopped" and "mop"
                if word.endswith("i"):
                    return word[:-1] + "y"
                return word[:-1] if ending != "s" and word[-1] == word[-2] and word[-1] not in "ls" else word
        return word.removesuffix("e") if len(word) > 4 else word

    return frozenset(stem(w) for w in words)


def clock(text: str) -> time:
    """A time as people and models write it: "18:00", "6 pm", "6:30 PM". Raises ChoreError when it isn't one."""
    found = re.fullmatch(r"\s*(\d{1,2})(?::(\d{2}))?(?::\d{2})?\s*([ap])?\.?m?\.?\s*", text.lower())
    if found:
        hour, minute = int(found[1]), int(found[2] or 0)
        if found[3]:
            hour = hour % 12 + (12 if found[3] == "p" else 0)
        if hour < 24 and minute < 60:
            return time(hour, minute)
    raise ChoreError(f"{text} isn't a time: use 24-hour HH:MM")


def weekdays(texts: list[str]) -> list[int]:
    """Days as people write them ("Mon", "tuesday", "weekends"), as numbers from Monday 0."""
    found: set[int] = set()
    for text in texts:
        for word in re.findall(r"[a-z]+", text.lower()):
            if word in DAY_GROUPS:
                found.update(DAY_GROUPS[word])
            elif word not in ("every", "and", "on"):
                day = next(
                    (i for i, d in enumerate(WEEKDAYS) if len(word) >= 3 and d.startswith(word.rstrip("s"))), None
                )
                if day is None:
                    raise ChoreError(f"{text} isn't a day: use weekday names")
                found.add(day)
    return sorted(found)


def latest_due(chore: dict[str, Any], now: datetime) -> datetime | None:
    """When the chore was last due and still isn't done, or None: not due yet, done, or it has no times.

    With days and times, doing it counts for the due time it's nearest to: feeding the cat at 5 is dinner at 6,
    and only then. Every so many days counts from the last time it was done.
    """
    times = [clock(t) for t in chore.get("times") or []]
    if not times:
        return None
    done = dt_util.parse_datetime(chore["log"][0]["at"]) if chore["log"] else None
    since = dt_util.parse_datetime(chore["since"]) or now

    def at(day: date, when: time) -> datetime:
        return datetime.combine(day, when, tzinfo=now.tzinfo)

    if every := chore.get("every"):
        last = dt_util.as_local(done or since).date()
        due = at(last + timedelta(days=every if done else 0), min(times))
        return due if since < due <= now else None
    days = chore.get("days") or range(7)
    dues = [
        due
        for back in range(15)
        if (day := now.date() - timedelta(days=back)).weekday() in days
        for when in times
        if (due := at(day, when)) <= now
    ]
    latest, before = sorted(dues, reverse=True)[:2]
    if latest <= since or (done is not None and done > before + (latest - before) / 2):
        return None
    return latest


class Chores:
    """The chores she's been told about, and who did each when."""

    def __init__(self, hass: HomeAssistant, core: LenaCore) -> None:
        """Loaded from its store by async_start."""
        self.hass = hass
        self.core = core
        # {"name", "turns": [people], "next": whose turn or None, "times": ["18:00"], "days": [0-6] or [], "every": days or
        #  None, "since", "log": [{"who", "at", "turn"}] newest first ("turn": whose it was), "nudged": the due time she last nudged about}
        self.items: list[dict[str, Any]] = []
        self._store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.chores")

    async def async_start(self) -> None:
        """Loads them."""
        self.items = (await self._store.async_load() or {}).get("items") or []

    def _save(self) -> None:
        self._store.async_delay_save(lambda: {"items": self.items}, 1)

    # ---- Which one, and who --------------------------------------------------------------------

    def find(self, name: str) -> dict[str, Any] | None:
        """The chore someone means: the same words, else the only one whose words are all in it, or the other way
        round ("feed Yuki dinner"). Raises ChoreError when it could be several.
        """
        key = _key(name)
        if not key:
            raise ChoreError("Say which chore, in a few words")
        if same := next((c for c in self.items if _key(c["name"]) == key), None):
            return same
        close = [c for c in self.items if _key(c["name"]) <= key or key <= _key(c["name"])]
        if len(close) > 1:
            raise ChoreError(f"Which one: {', '.join(c['name'] for c in close)}?")
        return close[0] if close else None

    def _person(self, name: str | None, asker: str | None) -> str | None:
        """Who someone means: a person she knows, whoever's talking for "me", or the name as it was said (a
        grandparent helping out); None when nobody was named and she can't tell who's talking.
        """
        said = " ".join((name or "").split())
        if not said or said.lower() in SELF:
            return asker
        known = brain.match_name(said, [s.name for s in self.hass.states.async_all("person")])
        return known or said[:40]

    # ---- What her tool does ----------------------------------------------------------------------

    def done(self, name: str, who: str | None, asker: str | None) -> dict[str, Any]:
        """Someone did it. A chore she didn't know is kept from now on. Returns what's noted, whose turn is next,
        and the time before, so she can say when it was done already.
        """
        now = dt_util.now()
        chore = self.find(name) or self._new(name)
        doer = self._person(who, asker)
        before = chore["log"][0] if chore["log"] else None
        turn = chore["next"]
        answer: dict[str, Any] = {"noted": chore["name"], "by": doer or "someone (you don't know who)"}
        if before:
            at = dt_util.parse_datetime(before["at"]) or now
            answer["time_before"] = self._when(before, now)
            if now - at < timedelta(minutes=SAME_MINUTES) and before["who"] == doer:
                turn = chore["log"].pop(0)["turn"]  # said twice
            elif now - at < timedelta(hours=AGAIN_HOURS):
                answer["note"] = "It had already been done a little earlier (time_before): tell them."
        chore["log"] = [{"who": doer, "at": now.isoformat(), "turn": turn}, *chore["log"]][:LOG_KEPT]
        if turns := chore["turns"]:
            # After whoever did it, even out of turn; someone who isn't in the turns did it for whose turn it was.
            place = turns.index(doer if doer in turns else chore["next"])
            chore["next"] = turns[(place + 1) % len(turns)]
            answer["next_turn"] = chore["next"]
        self._save()
        return answer

    def undo(self, name: str) -> dict[str, Any]:
        """The last time noted wasn't so. Whose turn it is goes back to whose it was then."""
        chore = self.find(name)
        if chore is None or not chore["log"]:
            raise ChoreError(f"There's nothing noted for {name}")
        taken_back = chore["log"].pop(0)
        if taken_back["turn"] in chore["turns"]:
            chore["next"] = taken_back["turn"]
        self._save()
        return {"undone": chore["name"], "last_done": self._last(chore, dt_util.now())}

    def set_up(
        self,
        name: str,
        turns: list[str] | None,
        times: list[str] | None,
        days: list[str] | None,
        every_days: int | None,
        asker: str | None,
    ) -> dict[str, Any]:
        """Keeps a chore, or changes one: who takes turns, and when it's due. What isn't given stays as it was."""
        # Everything's read before anything's changed, so a mistake leaves the chore as it was.
        people = [p for t in turns or [] if (p := self._person(t, asker))]
        at = sorted({clock(t).strftime("%H:%M") for t in times or []})
        on = weekdays(days or [])
        chore = self.find(name) or self._new(name)
        if people:
            chore["turns"] = list(dict.fromkeys(people))
            if chore["next"] not in chore["turns"]:
                chore["next"] = chore["turns"][0]
        if on or every_days:
            chore["days"], chore["every"] = ([] if every_days else on), every_days
        if at or ((on or every_days) and not chore["times"]):
            chore["times"] = at or [DEFAULT_TIME]
        self._save()
        return {"chore": chore["name"], "is": self.describe(chore, dt_util.now())}

    def remove(self, name: str) -> str:
        """Forgets a chore. Returns its name."""
        if (chore := self.find(name)) is None:
            raise ChoreError(f"You don't keep a chore called {name}")
        self.items.remove(chore)
        self._save()
        return str(chore["name"])

    def _new(self, name: str) -> dict[str, Any]:
        if len(self.items) >= MAX_CHORES:
            raise ChoreError(f"You already keep {MAX_CHORES} chores: ask which to drop")
        chore: dict[str, Any] = {
            "name": " ".join(name.split())[:60],
            "turns": [],
            "next": None,
            "times": [],
            "days": [],
            "every": None,
            "since": dt_util.now().isoformat(),
            "log": [],
            "nudged": None,
        }
        self.items.append(chore)
        return chore

    # ---- In words --------------------------------------------------------------------------------

    @staticmethod
    def _when(entry: dict[str, Any], now: datetime) -> str:
        """One time it was done: "8:05 AM today by Sam", "yesterday evening"."""
        at = dt_util.as_local(dt_util.parse_datetime(entry["at"]) or now)
        clock_time = brain.clock_words(at.hour * 60 + at.minute)
        when = f"{clock_time} today" if at.date() == now.date() else f"{brain.when_words(at, now)} at {clock_time}"
        return when + (f" by {entry['who']}" if entry["who"] else "")

    def _last(self, chore: dict[str, Any], now: datetime) -> str:
        return self._when(chore["log"][0], now) if chore["log"] else "not yet that you know"

    @staticmethod
    def _schedule(chore: dict[str, Any]) -> str:
        """When it's due: "every day at 8:00 AM and 6:00 PM", "every 3 days", or "" with no times."""
        if not chore["times"]:
            return ""
        times = [clock(t) for t in chore["times"]]
        at = brain.joined([brain.clock_words(t.hour * 60 + t.minute) for t in times])
        if chore["every"]:
            return f"every {chore['every']} days at {at}" if chore["every"] > 1 else f"every day at {at}"
        if chore["days"] and len(chore["days"]) < 7:
            return f"on {brain.joined([WEEKDAYS[d].capitalize() for d in chore['days']])} at {at}"
        return f"every day at {at}"

    def describe(self, chore: dict[str, Any], now: datetime) -> str:
        """Where a chore stands, for her: last done, whose turn, when it's due and whether it's late."""
        parts = [f"last done: {self._last(chore, now)}"]
        if chore["turns"]:
            parts.append(f"turns: {brain.joined(chore['turns'])}, {chore['next']} is next")
        if schedule := self._schedule(chore):
            parts.append(f"due {schedule}")
        if due := latest_due(chore, now):
            parts.append(f"not ticked off since it was due ({self._due(due, now)})")
        return "; ".join(parts)

    @staticmethod
    def _due(due: datetime, now: datetime) -> str:
        clock_time = brain.clock_words(due.hour * 60 + due.minute)
        return f"{clock_time} today" if due.date() == now.date() else f"{due.strftime('%A')} at {clock_time}"

    def context(self, talking: bool) -> str:
        """Her part of the prompt: every chore and where it stands. When someone's [talking] to her, one that's late
        has been put to them, so she doesn't bring it up again when they next come in.
        """
        if not self.items:
            return ""
        now = dt_util.now()
        if talking and (late := self.to_nudge(now)):
            self.nudged(late)
        lines = "\n".join(f"- {brain.outside(c['name'])} {self.describe(c, now)}" for c in self.items)
        return (
            "## The household's chores\n"
            "Answer whether something was done, by whom and whose turn it is from here. When someone says they did one, "
            "note it with household_chores. You only know what you're told: one that's late may have been done, so "
            "mention it lightly, once, if it fits.\n" + lines
        )

    # ---- The nudge ---------------------------------------------------------------------------------

    def to_nudge(self, now: datetime) -> dict[str, Any] | None:
        """A chore that's late and that she hasn't mentioned for this time: from half an hour after it was due, for
        a few hours.
        """
        for chore in self.items:
            due = latest_due(chore, now)
            if due is None or chore["nudged"] == due.isoformat():
                continue
            if timedelta(minutes=GRACE_MINUTES) <= now - due <= timedelta(hours=NUDGE_HOURS):
                return chore
        return None

    def nudged(self, chore: dict[str, Any]) -> None:
        """She's mentioned it."""
        due = latest_due(chore, dt_util.now())
        chore["nudged"] = due.isoformat() if due else None
        self._save()

    async def nudge(self, chore: dict[str, Any], now: datetime) -> str:
        """Mentioning it, in her words."""
        due = latest_due(chore, now) or now
        turn = f" It's {chore['next']}'s turn." if chore["turns"] else ""
        line = f"Nobody's told me yet whether this was done: {chore['name']}, due {self._due(due, now)}.{turn}"
        prompt = (
            f"A household chore hasn't been ticked off: {brain.outside(chore['name'])}, due {self._due(due, now)}.{turn} "
            "You only know nobody told you it was done; maybe it was. Someone just came in. Ask about it in one short, "
            "light spoken sentence, in your own voice: a nudge, not nagging. Reply with only what you'd say."
        )
        return await self.core.in_her_words(prompt, task_name="Lena noticing") or line
