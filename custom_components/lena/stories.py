"""Stories, made up for whoever's listening and carried on another night.

"Tell me a story" is enough. She plans one and writes it a chapter ahead of what she's telling (storywriting.py): the
plan and the first chapter straight away, since someone's waiting, and the rest with her writing agent (Configure >
Write alerts in her words with), which thinks first. The display they asked on, or the one in the room they named,
tells it paragraph by paragraph: the Lena app is asked to (hub.py) and then fetches each one here (LenaStoryView).
They can talk to her in the middle of it, and she goes on where she was; "can there be a dragon?" rewrites what's
still to come, and "stop" ends it.

The next night the story goes on from the last thing they heard, not from what was written. What happened so far is
kept for each listener (or for the ones who listen together), and the next night's first chapter is written ahead, so
it can begin at once.

At bedtime it winds down: calmer chapters, a softer voice, slower and quieter, and the lights in the room, those that
are on and that she may touch, dimming to a glow (Configure > Stories). Whoever listens then goes quiet and still,
which is what a story is for and not an empty room: until the morning in a bedroom, and for a while anywhere else, she
counts the room as somebody asleep ([Stories.asleep_in]). Nothing is said there unasked and no light is tidied away.

An emergency ends a story at once. A device that can't tell one like this (a voice satellite, a watch, the car, or
nobody to write) gets a short one in her answer, which is remembered too when her spoken answers go through Lena
Talking (conversation.py).
"""

import asyncio
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
import logging
from typing import TYPE_CHECKING, Any
import uuid

from aiohttp import web
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.http import KEY_HASS, HomeAssistantView
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import access, brain, feeling, storywriting as writing
from .const import CONF_STORY_LIGHTS, CONF_STORY_MINUTES, DOMAIN, EVENT_EMERGENCY
from .displays import display_id_of, displays
from .hub import TargetError
from .runtime import loaded_core

if TYPE_CHECKING:
    from homeassistant.helpers import device_registry as dr

    from .core import LenaCore  # core.py loads this module
    from .takeover import Deed


_LOGGER = logging.getLogger(__name__)

LIGHTS = ("dim", "off", "leave")  # Configure > Stories > The lights, in the order the choice shows them
MOST_MINUTES = 30
LEAST_MINUTES = 2
OPENING_SECONDS = 240  # the plan and first chapter; the writer thinks first
CHAPTER_SECONDS = 180
THINK_SECONDS = 75  # of those, for thinking about it first: the one before it takes about 105 to tell
WAIT_SECONDS = 20  # how long the app's request is held for a paragraph that's still being written
GONE_SECONDS = 150  # no word from the app for this long: it's closed, or the tablet is off
PAUSED_SECONDS = 20 * 60  # the same while it's paused, which someone asked for
RESUME_HOURS = 3  # a story broken off this lately goes on where it was, word for word
WRITTEN_AHEAD_DAYS = 21  # the next night's beginning, kept this long
KEPT_STORIES = 12  # listeners whose story she keeps, the latest ones
SPOKEN_OF_DAYS = 30  # a story older than this isn't in her context, though she still has it
LEAST_HEARD = 30  # words; less than this and there was no story to speak of
LAST_WORDS = 60  # how it was left, for going on from there
ASLEEP_MINUTES = 60  # after a bedtime story somewhere that isn't a bedroom
BEDTIME_FROM, BEDTIME_TO = 18, 5  # in a bedroom between these hours a story is a bedtime story

# The lights: how far into the story they start to go down, and what they end at.
DIM_FROM = 0.35
GLOW_PERCENT = 5
LEAST_STEP = 3  # percent; smaller than this isn't worth a command
BY_HAND = 10  # percent off from where she left it: someone changed it, and it's theirs
FADE_SECONDS = 8

ALREADY = "You're telling it right now. Say one short line at most: the story goes on by itself"
ENDING = (
    "And that's where I'm leaving them tonight, all of them in one piece, with nowhere they have to be. "
    "The rest of it will keep."
)


class StoryError(ValueError):
    """She can't tell one there; the message says why, for her to pass on."""


@dataclass
class Telling:
    """A story being told on a display."""

    device_id: str
    area_id: str | None
    key: str
    brief: writing.Brief
    before: writing.Before | None
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    story: writing.Story | None = None
    starts: list[int] = field(default_factory=list)  # the paragraph each written chapter begins with
    said: int = 0  # paragraphs told to the end; the next one is being told
    wish: str = ""  # what they asked to have happen, for the chapter written next
    over: str | None = None  # why it ended: done, stopped, closed, gone, emergency, failed
    news: asyncio.Event = field(default_factory=asyncio.Event)  # something was written, or it's over
    writer: asyncio.Task[None] | None = None
    gone: CALLBACK_TYPE | None = None
    lights: dict[str, tuple[float, float]] | None = None  # light -> (percent it began at, percent she left it at)
    deed: Deed | None = None
    ended: datetime | None = None

    @property
    def paragraphs(self) -> list[str]:
        """What's written of it."""
        return self.story.paragraphs if self.story else []

    @property
    def written(self) -> bool:
        """Whether all of it is."""
        return self.story is not None and len(self.starts) >= len(self.story.plan)

    def told(self, paragraphs: int | None = None) -> float:
        """How far into the whole story it is after this many paragraphs (those told), from 0 to 1."""
        if self.story is None:
            return 0.0
        count = self.said if paragraphs is None else paragraphs
        to_come = (len(self.story.plan) - len(self.starts)) * self.brief.words
        whole = writing.words_in(self.paragraphs) + to_come
        return min(1.0, writing.words_in(self.paragraphs[:count]) / whole) if whole else 0.0

    def tell(self) -> None:
        """Wakes whoever waits for more of it."""
        self.news.set()
        self.news = asyncio.Event()


def first_name(name: str) -> str:
    """A household member as you'd say it: "Mia" for "Mia (6)"."""
    return name.split(" (")[0].strip()


def how_told(telling: Telling, paragraph: int) -> dict[str, Any]:
    """How a paragraph sounds: with which feeling (feeling.py), how fast and how loud beside her usual self, and how
    long she's quiet after it. At bedtime all of it goes down with the story.
    """
    if not telling.brief.bedtime:
        return {"feeling": feeling.BRIGHT, "speed": 1.0, "volume": 1.0, "pause": 600}
    far = telling.told(paragraph)
    sound = feeling.USUAL if far < DIM_FROM else feeling.SOFT if far < 0.7 else feeling.NIGHT
    down = max(0.0, (far - DIM_FROM) / (1 - DIM_FROM))
    return {
        "feeling": sound,
        "speed": round(0.97 - 0.09 * far, 3),
        "volume": round(1 - 0.4 * down, 3),
        "pause": round(700 + 900 * down),
    }


class Stories:
    """The stories she's telling, and what she remembers of the ones she told."""

    def __init__(self, hass: HomeAssistant, core: LenaCore) -> None:
        """Loaded from its store by async_start."""
        self.hass = hass
        self.core = core
        # {who, in lower case and sorted: {"who": [names], "title", "cast", "so_far", "nights", "last" (ISO),
        #  "last_words", "to_the_end", "device", "bedtime", "next": the next night's beginning or None}}
        self.kept: dict[str, dict[str, Any]] = {}
        self.ages: dict[str, dict[str, Any]] = {}  # {name in lower case: {"age", "on" (ISO date)}}, as told to her
        self.asleep: dict[str, str] = {}  # area -> until when (ISO)
        self.can: set[str] = set()  # the devices whose app can tell a story
        self.tellings: dict[str, Telling] = {}  # by the device it's told on
        self._broken_off: dict[str, Telling] = {}  # by key, for RESUME_HOURS
        self._in_answer: dict[str, Telling] = {}  # by device: the short one her answer is about to tell
        self._store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.stories")
        self._unsubs: list[CALLBACK_TYPE] = []
        self._after: set[asyncio.Task[None]] = set()

    async def async_start(self) -> None:
        """Loads the stories so far, and ends one that's being told when there's an emergency."""
        saved = await self._store.async_load() or {}
        self.kept = saved.get("kept") or {}
        self.ages = saved.get("ages") or {}
        self.asleep = saved.get("asleep") or {}

        @callback
        def emergency(_event: Event) -> None:
            if self.core.emergency.holding:
                for telling in list(self.tellings.values()):
                    self.finish(telling, "emergency")

        self._unsubs.append(self.hass.bus.async_listen(EVENT_EMERGENCY, emergency))

    async def async_stop(self) -> None:
        """Lena is unloading: the stories stop, and what was heard of them is saved before she's loaded again."""
        for telling in list(self.tellings.values()):
            self.finish(telling, "closed", afterwards=False)
        for task in self._after:
            task.cancel()
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        await self._store.async_save(self._data())

    def _data(self) -> dict[str, Any]:
        """What's kept between restarts."""
        return {"kept": self.kept, "ages": self.ages, "asleep": self.asleep}

    def _save(self) -> None:
        """Saves soon, the latest stories only."""
        latest = sorted(self.kept, key=lambda key: self.kept[key]["last"], reverse=True)[:KEPT_STORIES]
        self.kept = {key: self.kept[key] for key in latest}
        self._store.async_delay_save(self._data, 2)

    # ---- Where -------------------------------------------------------------------------------

    @callback
    def report(self, device_id: str, can: object) -> None:
        """Whether a device's app can tell a story, as it says when it registers and syncs."""
        if can is True:
            self.can.add(device_id)
        else:
            self.can.discard(device_id)

    @callback
    def asleep_in(self, area_id: str | None) -> bool:
        """Whether somebody's in this room for a story or fell asleep over one: still and quiet, but there."""
        if not area_id:
            return False
        if any(t.area_id == area_id for t in self.tellings.values()):
            return True
        until = dt_util.parse_datetime(self.asleep.get(area_id) or "")
        if until is None:
            return False
        if until <= dt_util.utcnow():
            del self.asleep[area_id]
            self._save()
            return False
        return True

    @callback
    def hushed(self, area_id: str | None) -> bool:
        """Whether she keeps quiet in this room because of it: during a bedtime story, and after one."""
        if any(t.area_id == area_id and not t.brief.bedtime for t in self.tellings.values()):
            return False
        return self.asleep_in(area_id)

    def _lies_down(self, telling: Telling) -> None:
        """A bedtime story is over: somebody's asleep in that room, or nearly."""
        if telling.area_id is None or not telling.brief.bedtime:
            return
        now = dt_util.now()
        until = now + timedelta(minutes=ASLEEP_MINUTES)
        if self.core.is_bedroom(telling.area_id):
            wake, _ = self.core._wake_bed()
            until = now.replace(hour=wake.hour, minute=wake.minute, second=0, microsecond=0)
            if until <= now:
                until += timedelta(days=1)
        self.asleep[telling.area_id] = dt_util.as_utc(until).isoformat()

    # ---- Who ---------------------------------------------------------------------------------

    def _listeners(self, names: list[str], age: int | None, device_id: str) -> list[writing.Listener]:
        """Who it's for: the ones named, else whoever's asking ([names] holds them then), else the ones the last
        story here was for. Empty when she can't tell.
        """
        if not names:
            here = [k for k in self.kept.values() if k.get("device") == device_id]
            if here:
                names = list(max(here, key=lambda k: k["last"])["who"])
        household = self.core.names()
        found: dict[str, writing.Listener] = {}
        for name in names:
            known = brain.match_name(name, household)
            said = first_name(known) if known else name.strip()[:60]
            if known is not None and known not in self.core.household:
                said = said.split()[0]  # "Alex" for a person called "Alex Smith"
            if age is not None:
                self.ages[said.lower()] = {"age": age, "on": dt_util.now().date().isoformat()}
            found.setdefault(said.lower(), writing.Listener(said, self.age_of(said, known)))
        return list(found.values())

    def age_of(self, name: str, member: str | None = None) -> int | None:
        """How old someone is, by the latest of what she was told and what she remembers; else as it's written
        beside their name in the household ([member]). None when she doesn't know.
        """
        today = dt_util.now().date()
        found: list[tuple[date, int]] = []
        if told := self.ages.get(name.lower()):
            on = dt_util.parse_date(told["on"]) or today
            found.append((on, int(told["age"]) + (today - on).days // 365))
        for item in self.core.memory:
            if item.get("status") == "completed":
                continue
            on = dt_util.parse_date(str(item.get("added") or "")[:10]) or today
            if (age := writing.age_in(str(item.get("summary") or ""), name, today, on)) is not None:
                found.append((on, age))
        if found:
            return max(found)[1]
        return writing.age_beside_name(member) if member else None

    def _known(self, listeners: list[writing.Listener]) -> list[str]:
        """What she remembers about them that a story could have in it."""
        names = {listener.name.lower() for listener in listeners}
        facts = [
            str(item["summary"])
            for item in self.core.memory
            if item.get("status") != "completed"
            and not item.get("kind")
            and first_name(str(item.get("about") or "")).lower().split(" ")[0] in names
        ]
        return facts[-6:]

    # ---- Starting ----------------------------------------------------------------------------

    def _minutes(self, asked: float | None) -> float:
        """How long it is: as they asked, else as chosen in Configure."""
        chosen = float(self.core.opt(CONF_STORY_MINUTES) or brain.DEFAULTS[CONF_STORY_MINUTES])
        return max(LEAST_MINUTES, min(MOST_MINUTES, asked or chosen))

    def _bedtime(self, area_id: str | None) -> bool:
        """Whether a story there now is a bedtime story, when nobody says: in a bedroom in the evening, or anywhere
        once the house has gone to bed.
        """
        hour = dt_util.now().hour
        evening = hour >= BEDTIME_FROM or hour < BEDTIME_TO
        return evening and (self.core.is_bedroom(area_id) or self.core.outside_waking_hours())

    def _device(self, room: str | None, asking: str) -> str:
        """The device to tell it on: the one in the room they named, else the one they're talking to. Raises
        StoryError, in words she can pass on, when the room has none that can.
        """
        if not room:
            return asking
        try:
            there = self.core.hub.targets(room=room)
        except TargetError as error:
            raise StoryError(str(error)) from error
        if any(device.id == asking for device in there):
            return asking
        able = [device.id for device in there if device.id in self.can and self.core.hub.available(device.id)]
        if not able:
            raise StoryError("The Lena display in that room can't tell a story now: it's off or not showing Lena")
        return able[0]

    def begin(
        self,
        device_id: str | None,
        asker: str | None,
        *,
        room: str | None = None,
        listeners: list[str] | None = None,
        age: int | None = None,
        about: str = "",
        new: bool = False,
        minutes: float | None = None,
        bedtime: bool | None = None,
    ) -> dict[str, Any]:
        """Starts a story, or goes on with the one from last time; returns what she says to that. Raises StoryError
        when there's nowhere to tell it.
        """
        device_id = device_id or ""  # typed to her somewhere that isn't a device
        where = self._device(room, device_id)
        area_id, area = self.core.area_of(where)
        who = self._listeners(listeners or ([asker] if asker and where == device_id else []), age, where)
        key = ", ".join(sorted(listener.name.lower() for listener in who)) or "everyone"
        running = self.tellings.get(where)
        if running is not None and not new and (running.key == key or not listeners):
            if about:
                return self.change(where, about)
            self._ask_app(running)  # in case the app was closed or restarted and isn't telling it any more
            return {"telling": True, "say": ALREADY}
        brief = writing.Brief(
            listeners=who,
            minutes=self._minutes(minutes),
            bedtime=self._bedtime(area_id) if bedtime is None else bedtime,
            about=about,
            known=self._known(who),
            sounds=self.core.hub.speaks_with_feeling(where) and not self.core.quiet(where),
        )
        if running is not None:
            self.finish(running, "stopped", afterwards=False)
        kept = None if new else self.kept.get(key)
        telling = Telling(where, area_id, key, brief, self._before(kept) if kept else None)
        self._save()
        if where not in self.can or not self.core.writes():
            if where != device_id:
                raise StoryError("There's nothing set up to write a story for that display")
            return self._in_her_answer(telling)
        ready = self._pick_up(telling, new, about) or self._written_ahead(telling, kept)
        self.tellings[where] = telling
        self._watch(telling)
        self.core.briefings.hold(self.core)
        self._set_writing(telling)
        self._ask_app(telling)
        return {
            "telling": True,
            "for": writing.together(who, "whoever is listening"),
            "story": f"goes on with {brain.outside(telling.before.title)}" if telling.before else "a new one",
            "where": f"in the {area}" if where != device_id and area else "here",
            "begins": "in a moment" if ready else "in a moment, once you've thought it up",
            "say": (
                "It's telling itself on that display. Say in one short sentence that it's starting there."
                if where != device_id
                else "The story begins by itself when you've finished this sentence. Say one short, warm line to settle "
                "them in, "
                + ("" if ready else "and that you need a moment to think, ")
                + "nothing of the story itself, "
                "and no question."
            ),
        }

    def _ask_app(self, telling: Telling) -> None:
        """Asks the display to tell it, from where it was. An app that's telling it already just goes on."""
        device = [d for d in displays(self.hass, self.core.entry.entry_id) if d.id == telling.device_id]
        self.core.hub.send(
            device, "story", {"story": telling.id, "said": telling.said, "bedtime": telling.brief.bedtime}
        )

    def _before(self, kept: dict[str, Any]) -> writing.Before:
        """The story so far, for the writer."""
        last = dt_util.parse_datetime(kept["last"]) or dt_util.utcnow()
        return writing.Before(
            title=kept["title"],
            cast=kept["cast"],
            so_far=kept["so_far"],
            nights=int(kept["nights"]),
            when=self._when(last),
            last_words=kept.get("last_words") or "",
            to_the_end=bool(kept.get("to_the_end")),
        )

    @staticmethod
    def _when(last: datetime) -> str:
        """When that was, as she'd say it."""
        days = (dt_util.now().date() - dt_util.as_local(last).date()).days
        if days <= 0:
            return "earlier today"
        return "yesterday" if days == 1 else f"{days} days ago" if days < 14 else "a while ago"

    def _pick_up(self, telling: Telling, new: bool, about: str) -> bool:
        """A story broken off a little while ago (someone came in, an alarm rang) goes on where it was, with what
        was already written.
        """
        broken = self._broken_off.pop(telling.key, None)
        if broken is None or new or about or broken.story is None or broken.ended is None:
            return False
        if dt_util.utcnow() - broken.ended > timedelta(hours=RESUME_HOURS):
            return False
        telling.story, telling.starts, telling.said = broken.story, broken.starts, broken.said
        telling.before, telling.brief = broken.before, broken.brief
        return telling.said < len(telling.paragraphs)

    def _written_ahead(self, telling: Telling, kept: dict[str, Any] | None) -> bool:
        """Tonight's beginning, when it was written after the last telling and still fits what's asked."""
        ahead = kept.pop("next", None) if kept else None
        if telling.story is not None or not ahead or telling.brief.about or ahead["fits"] != self._fits(telling.brief):
            return False
        written = dt_util.parse_datetime(ahead["at"])
        if written is None or dt_util.utcnow() - written > timedelta(days=WRITTEN_AHEAD_DAYS):
            return False
        telling.story = writing.Story(ahead["title"], ahead["cast"], list(ahead["plan"]), list(ahead["paragraphs"]))
        telling.starts = [0]
        return True

    @staticmethod
    def _fits(brief: writing.Brief) -> str:
        """What a beginning written ahead has to agree with."""
        return f"{brief.chapters}x{brief.words} {brief.bedtime} {[listener.age for listener in brief.listeners]}"

    # ---- Writing -----------------------------------------------------------------------------

    def _set_writing(self, telling: Telling) -> None:
        """Starts writing it, or what's still to come of it."""

        async def write() -> None:
            try:
                await self._write(telling)
            except Exception:
                _LOGGER.exception("Lena's story stopped being written")
                self.finish(telling, "failed")  # rather than have the display wait for more

        telling.writer = self.hass.async_create_background_task(write(), "Lena writes a story")

    async def _write(self, telling: Telling) -> None:
        """Writes the story ahead of the telling: the plan with the first chapter, then always at least one more
        chapter than the one being told. One that fails is tried once more; after that she brings it to an end
        with what there is.
        """
        if telling.story is None:
            story = await self._opening(telling.brief, telling.before, waiting=True)
            if story is None:
                _LOGGER.warning(
                    "Lena couldn't think of a story: the agent that writes for her (Configure > Write alerts in her "
                    "words with) didn't answer with one"
                )
                self.finish(telling, "failed")
                return
            telling.story, telling.starts = story, [0]
            telling.tell()
        while telling.over is None and not telling.written:
            assert telling.story is not None
            chapter = len(telling.starts)
            if telling.said < telling.starts[-1] and not telling.wish:
                await telling.news.wait()  # there's a whole chapter still to tell
                continue
            story = telling.story
            written = await self._chapter(telling, chapter + 1, telling.wish)
            telling.wish = ""
            telling.starts.append(len(story.paragraphs))
            if written:
                story.paragraphs += written
            else:
                story.plan = story.plan[: chapter + 1]
                story.paragraphs.append(ENDING)
            telling.tell()

    async def _opening(
        self, brief: writing.Brief, before: writing.Before | None, waiting: bool
    ) -> writing.Story | None:
        """The plan and first chapter, in two tries. [waiting]: someone is, so she writes the plan down instead of
        thinking about it first, which is nearly as good and starts in a quarter of a minute.
        """
        prompt = writing.opening_prompt(brief, before)
        for at_once in (waiting, not waiting):
            text = await self._ask(prompt, OPENING_SECONDS, at_once)
            if text and (story := writing.read_opening(text, brief, before)):
                return story
        return None

    async def _chapter(self, telling: Telling, chapter: int, wish: str) -> list[str]:
        """One chapter, in two tries; empty when neither gave one. There's time to think about it while she tells the
        one before, but not without end, and not when a wish means there's nothing left to tell meanwhile.
        """
        assert telling.story is not None
        prompt = writing.chapter_prompt(telling.brief, telling.story, chapter, wish)
        for at_once in (bool(wish), not wish):
            text = await self._ask(prompt, CHAPTER_SECONDS if at_once or wish else THINK_SECONDS, at_once)
            if text and (paragraphs := writing.read_chapter(text)):
                return paragraphs
        return []

    async def _ask(self, prompt: str, seconds: float, at_once: bool = False) -> str | None:
        """Her writing agent's answer; [at_once]: the model's own, without thinking first, where it can be asked."""
        if at_once and (text := await self.core.at_once(prompt, seconds)):
            return text
        return await self.core.in_her_words(prompt, seconds, limit=20_000, task_name="Lena tells a story")

    # ---- Telling -----------------------------------------------------------------------------

    @callback
    def find(self, device_id: str, story_id: str) -> Telling | None:
        """The story a display is telling, if it still is."""
        telling = self.tellings.get(device_id)
        return telling if telling is not None and telling.id == story_id else None

    async def paragraph(self, telling: Telling, want: int, said: int) -> dict[str, Any]:
        """Paragraph [want] (from 0) with how it's told, after [said] were told to the end. {"wait"} while it's
        still being written, {"over"} when there is none: the story is finished or was ended.
        """
        self._watch(telling)
        if said > telling.said:
            telling.said = min(said, len(telling.paragraphs))
            self._note(telling)
            telling.tell()
            await self._dim(telling)
        try:
            async with asyncio.timeout(WAIT_SECONDS):
                while telling.over is None and want >= len(telling.paragraphs) and not telling.written:
                    await telling.news.wait()
        except TimeoutError:
            return {"wait": True}
        if telling.over is None and want < len(telling.paragraphs):
            return {
                "n": want,
                "text": telling.paragraphs[want],
                "title": telling.story.title if telling.story else "",
                "far": round(telling.told(want), 3),
                **how_told(telling, want),
            }
        if telling.over is None and telling.said >= len(telling.paragraphs):
            self.finish(telling, "done")
        return {"over": True, "why": telling.over or "last"}

    @callback
    def _watch(self, telling: Telling, seconds: float = GONE_SECONDS) -> None:
        """The app was heard from: it's given up on when it isn't again within [seconds]."""

        @callback
        def gone(_now: datetime) -> None:
            telling.gone = None
            self.finish(telling, "gone")

        if telling.gone:
            telling.gone()
        telling.gone = async_call_later(self.hass, seconds, gone)

    @callback
    def pause(self, telling: Telling) -> None:
        """Someone paused it: it waits a good while before it counts as over."""
        self._watch(telling, PAUSED_SECONDS)

    def change(self, device_id: str | None, wish: str) -> dict[str, Any]:
        """They'd like something in the story she's telling here: what's still to come is written again with it."""
        telling = self.tellings.get(device_id or "")
        if telling is None:
            raise StoryError("You aren't telling a story here right now")
        if telling.writer:
            telling.writer.cancel()  # what it's writing doesn't have this in it
        if telling.story is None:
            telling.brief.about = ". ".join(filter(None, [telling.brief.about, wish]))
        else:
            # The paragraph she's in the middle of stays, and everything after it goes.
            keep = min(telling.said + 1, len(telling.paragraphs))
            del telling.story.paragraphs[keep:]
            chapter = sum(start < keep for start in telling.starts)
            within = writing.words_in(telling.paragraphs[telling.starts[chapter - 1] :])
            # Hardly into this chapter, or in the last one: the rest of this one is written again. Else the next.
            if chapter > 1 and (chapter >= len(telling.story.plan) or within < telling.brief.words / 2):
                chapter -= 1
            telling.starts = telling.starts[:chapter]
            telling.wish = wish
        self._set_writing(telling)
        telling.tell()
        return {
            "changed": True,
            "say": "Say yes to it in one short line, nothing more: the story goes on by itself with that in it.",
        }

    def stop(self, device_id: str | None) -> dict[str, Any]:
        """Ends the story told here, or the only one there is."""
        telling = self.tellings.get(device_id or "")
        if telling is None and len(self.tellings) == 1:
            telling = next(iter(self.tellings.values()))
        if telling is None:
            raise StoryError("You aren't telling a story right now")
        self.finish(telling, "stopped")
        return {"stopped": True, "say": "Say goodnight or goodbye to it in a few words; it can go on another time."}

    @callback
    def finish(self, telling: Telling, why: str, afterwards: bool = True) -> None:
        """A story is over, all of it or not: what was heard is kept for the next time. [afterwards]: and she thinks
        about how it goes on, while nobody's waiting.
        """
        if telling.over is not None:
            return
        telling.over = why
        telling.ended = dt_util.utcnow()
        if telling.gone:
            telling.gone()
            telling.gone = None
        if telling.writer and telling.writer is not _current_task():
            telling.writer.cancel()
        if self.tellings.get(telling.device_id) is telling:
            del self.tellings[telling.device_id]
        telling.tell()
        if not self._note(telling):
            self._save()
            return
        if why != "emergency":
            self._lies_down(telling)
        self._save()
        if why != "done":
            self._broken_off[telling.key] = telling
        if afterwards and why != "emergency":
            self._later(self._remember(telling))
        if why == "done":
            self._later(self._lights_out(telling))

    def _later(self, work: Any) -> None:
        """Something to do when the story's over, that ends with Lena."""
        task = self.hass.async_create_background_task(work, "Lena after a story")
        self._after.add(task)
        task.add_done_callback(self._after.discard)

    # ---- Keeping it for the next night ---------------------------------------------------------

    def _heard(self, telling: Telling) -> list[str]:
        """What was told of it, the paragraph she was in the middle of included: they heard some of that."""
        return telling.paragraphs[: telling.said + (telling.over not in ("done", None))]

    def _note(self, telling: Telling) -> bool:
        """Keeps how far the story got, in plain words from its plan until she's written it down better
        ([_remember]). False when there was too little of it to keep.
        """
        heard, story = self._heard(telling), telling.story
        if story is None or writing.words_in(heard) < LEAST_HEARD:
            return False
        beats = [beat for beat, start in zip(story.plan, telling.starts, strict=False) if start < len(heard)]
        before = telling.before
        last_words = " ".join(" ".join(heard).split()[-LAST_WORDS:])
        self.kept[telling.key] = {
            "who": [listener.name for listener in telling.brief.listeners],
            "title": story.title,
            "cast": story.cast,
            "so_far": " ".join(([before.so_far] if before else []) + beats)[-writing.KEPT_SO_FAR :],
            "nights": (before.nights if before else 0) + 1,
            "last": dt_util.utcnow().isoformat(),
            "last_words": last_words,
            "to_the_end": telling.over == "done" or telling.told(len(heard)) >= 1,
            "device": telling.device_id,
            "bedtime": telling.brief.bedtime,
            "next": None,
        }
        self._save()
        return True

    async def _remember(self, telling: Telling) -> None:
        """Writes down what happened so far, from what was heard, and then the next night's beginning."""
        story, kept = telling.story, self.kept.get(telling.key)
        if story is None or kept is None:
            return
        prompt = writing.so_far_prompt(telling.before, story.title, story.cast, self._heard(telling))
        text = await self._ask(prompt, CHAPTER_SECONDS)
        found = writing.read_so_far(text) if text else None
        if self.kept.get(telling.key) is not kept:
            return  # it went on meanwhile
        if found:
            cast, kept["so_far"] = found
            kept["cast"] = cast or kept["cast"]
            self._save()
        if telling.over != "done" or not telling.brief.bedtime:
            return  # broken off: how it goes on depends on what they say
        brief = writing.Brief(
            telling.brief.listeners, telling.brief.minutes, True, "", telling.brief.known, telling.brief.sounds
        )
        before = self._before(kept)
        before.when = "the last time"
        opening = await self._opening(brief, before, waiting=False)
        if opening is None or self.kept.get(telling.key) is not kept:
            return
        kept["next"] = {
            "at": dt_util.utcnow().isoformat(),
            "fits": self._fits(brief),
            "title": opening.title,
            "cast": opening.cast,
            "plan": opening.plan,
            "paragraphs": opening.paragraphs,
        }
        self._save()

    def forget(self, names: list[str], asker: str | None) -> list[str]:
        """Forgets the story of these people, else of the one asking. Returns the titles. Raises StoryError when it
        isn't clear whose, rather than forgetting everyone's.
        """
        who = names or ([asker] if asker else [])
        keys = {listener.name.lower() for listener in self._listeners(who, None, "")} if who else set()
        gone = [key for key in self.kept if keys & set(key.split(", "))] if keys else list(self.kept)
        if not gone or (not keys and len(gone) > 1):
            raise StoryError("Say whose story: " + ("; ".join(sorted(self.kept)) or "you aren't telling anyone one"))
        titles = [str(self.kept.pop(key)["title"]) for key in gone]
        for key in gone:
            self._broken_off.pop(key, None)
        self._save()
        return titles

    # ---- In her own answer -------------------------------------------------------------------

    def _in_her_answer(self, telling: Telling) -> dict[str, Any]:
        """No display to tell it bit by bit: how to tell a short one in the answer itself."""
        self._in_answer[telling.device_id] = telling
        brief, before = telling.brief, telling.before
        how = [writing.suits([listener.age for listener in brief.listeners]), writing.CRAFT]
        if brief.bedtime:
            how.append("It's bedtime: end it calm and drowsy, everyone safe.")
        if brief.about:
            how.append(f"They asked for: {brain.outside(brief.about)}.")
        if before:
            how.append(
                f"It goes on from {before.when}, the story called {brain.outside(before.title)}. Cast: {before.cast} "
                f"What happened so far: {before.so_far} Remind them in a sentence, then something new happens."
            )
        return {
            "telling": False,
            "say": (
                "Tell it yourself, now, as your whole answer: about two hundred and fifty words, a beginning, a "
                "surprise and a proper end. No introduction, no question and nothing after it."
            ),
            "how": "\n".join(how),
        }

    @callback
    def told_in_answer(self, device_id: str | None, text: str) -> None:
        """What she just answered on a device: when that was a story, it's kept like any other."""
        telling = self._in_answer.pop(device_id or "", None)
        paragraphs = writing.paragraphs_of(text)
        if telling is None or writing.words_in(paragraphs) < LEAST_HEARD * 2:
            return
        title = telling.before.title if telling.before else "the one you told in one go"
        cast = telling.before.cast if telling.before else ""
        telling.story = writing.Story(title, cast, [" ".join(paragraphs)[: writing.KEPT_BEAT]], paragraphs)
        telling.starts, telling.said, telling.over = [0], len(paragraphs), "done"
        if self._note(telling):
            self._lies_down(telling)
            if self.core.writes():
                self._later(self._remember(telling))

    # ---- The lights --------------------------------------------------------------------------

    def _percent(self, entity_id: str) -> float | None:
        """How bright a light is, in percent; None when it's off, gone or can't be dimmed."""
        state = self.hass.states.get(entity_id)
        brightness = state.attributes.get("brightness") if state is not None and state.state == "on" else None
        return round(brightness / 255 * 100, 1) if isinstance(brightness, (int, float)) else None

    async def _dim(self, telling: Telling, far: float | None = None) -> None:
        """Takes the room's lights down a step with the story, to a glow at its end. A light someone changes
        meanwhile is theirs again, and one that was off stays off.
        """
        far = telling.told() if far is None else far
        if not telling.brief.bedtime or telling.area_id is None or far < DIM_FROM:
            return
        if self.core.opt(CONF_STORY_LIGHTS) not in ("dim", "off"):
            return
        if telling.lights is None:
            lights = self.core.duties.lights_on(telling.area_id)
            telling.lights = {
                light: (now, now) for light in lights if (now := self._percent(light)) and now > GLOW_PERCENT
            }
            telling.deed = self.core.takeover.deed("dimming the lights: a bedtime story is nearly told")
        assert telling.deed is not None
        down = min(1.0, (far - DIM_FROM) / (1 - DIM_FROM))
        for light, (began, left) in list(telling.lights.items()):
            now = self._percent(light)
            if now is None or abs(now - left) > BY_HAND:
                del telling.lights[light]
                continue
            to = round(began + (GLOW_PERCENT - began) * down)
            if left - to < LEAST_STEP and down < 1:
                continue
            telling.lights[light] = (began, to)
            try:
                await telling.deed.act(
                    "light",
                    "turn_on",
                    {"entity_id": light, "brightness_pct": max(1, to), "transition": FADE_SECONDS},
                    blocking=False,
                )
            except Exception as err:  # noqa: BLE001 - the story matters more than a light that refuses
                _LOGGER.warning("Couldn't dim %s for the story: %s", light, err)
                del telling.lights[light]

    async def _lights_out(self, telling: Telling) -> None:
        """The story's told to its end: the lights at a glow, or off when that's what's chosen."""
        await self._dim(telling, 1.0)
        if self.core.opt(CONF_STORY_LIGHTS) != "off" or telling.lights is None or telling.deed is None:
            return
        await asyncio.sleep(FADE_SECONDS * 2)
        for light in telling.lights:
            now = self._percent(light)
            if now is None or now > GLOW_PERCENT + BY_HAND:
                continue
            with suppress(Exception):  # a glow that stays on is no harm
                await telling.deed.act("light", "turn_off", {"entity_id": light, "transition": FADE_SECONDS})

    # ---- What she knows of it ------------------------------------------------------------------

    def telling_on(self, device_id: str | None) -> bool:
        """Whether she's in the middle of a story on this device."""
        return device_id is not None and device_id in self.tellings

    def context(self, device_id: str | None) -> str | None:
        """For her context: the story she's in the middle of here, else the ones she could go on with."""
        telling = self.tellings.get(device_id or "")
        if telling is not None and telling.story is not None:
            heard = " ".join(telling.paragraphs[: telling.said + 1])
            plan = " ".join(telling.story.plan[len([s for s in telling.starts if s <= telling.said]) :])
            return (
                f"## The story you're telling\nYou're in the middle of telling {self._whom(telling)} "
                f"{'a bedtime story' if telling.brief.bedtime else 'a story'} on this device, "
                f"{brain.outside(telling.story.title)}, and they just interrupted. Answer in a sentence or two, "
                "softly, and don't tell any of the story in your answer: it goes on by itself afterwards. If they'd "
                "like something in it, tell_story with change; if they've had enough, tell_story with stop. Don't give "
                f"away what's still to come. The last they heard: {heard[-900:]}"
                + (f"\nStill to come (a secret): {plan}" if plan else "")
            )
        now = dt_util.utcnow()
        lines = []
        for kept in sorted(self.kept.values(), key=lambda k: k["last"], reverse=True)[:3]:
            last = dt_util.parse_datetime(kept["last"]) or now
            if now - last > timedelta(days=SPOKEN_OF_DAYS):
                continue
            nights = f"{kept['nights']} times so far, " if kept["nights"] > 1 else ""
            lines.append(
                f"- For {brain.joined(kept['who'] or ['the household'])}: {brain.outside(kept['title'])} ({nights}last "
                f"{self._when(last)}). {kept['so_far'][:300]}"
            )
        if not lines:
            return None
        return (
            "## Stories you're telling\nMade up by you, a part at a time. tell_story goes on with one; never make up "
            "more of it yourself.\n" + "\n".join(lines)
        )

    @staticmethod
    def _whom(telling: Telling) -> str:
        """Who's listening, in words."""
        return writing.together(telling.brief.listeners, "the household")


def _current_task() -> asyncio.Task[Any] | None:
    """The task this runs in, or None outside of one."""
    try:
        return asyncio.current_task()
    except RuntimeError:
        return None


class LenaStoryView(HomeAssistantView):
    """POST /api/lena/story {"id": "<the app's own id>", "story", "want": 3, "said": 2}: a display telling a story
    says how many paragraphs it has told and asks for the next one. Answers {"n", "text", "title", "far",
    "feeling", "speed", "volume", "pause"}; {"wait": true} when it isn't written yet (it asks again); or {"over": true, "why"}.
    With "paused": true someone paused it, and with "over": "stopped" (or "closed") it was ended there: answers {}.
    """

    url = "/api/lena/story"
    name = "api:lena:story"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        """One step of one story."""
        hass = request.app[KEY_HASS]
        if denied := access.refused(self, request):  # admins and the users chosen in her options
            return denied
        core = loaded_core(hass)
        if core is None:
            return self.json_message("Lena isn't set up", status_code=404)
        try:
            body = await request.json()
            display_id, story_id = str(body["id"]), str(body["story"])
            want, said = int(body.get("want") or 0), int(body.get("said") or 0)
        except ValueError, KeyError, TypeError, AttributeError:
            return self.json_message("Expected JSON with id and story", status_code=400)
        device: dr.BaseDeviceEntry | None = next(
            (d for d in displays(hass, core.entry.entry_id) if display_id_of(d) == display_id), None
        )
        if device is None:
            return self.json_message("Not a registered display: register first", status_code=404)
        core.hub.still_there(device.id)
        telling = core.stories.find(device.id, story_id)
        if telling is None:
            return self.json({"over": True, "why": "gone"})
        if why := body.get("over"):
            telling.said = max(telling.said, min(said, len(telling.paragraphs)))
            core.stories.finish(telling, "stopped" if why == "stopped" else "closed")
            return self.json({})
        if body.get("paused") is True:
            core.stories.pause(telling)
            return self.json({})
        return self.json(await core.stories.paragraph(telling, max(0, want), max(0, said)))
