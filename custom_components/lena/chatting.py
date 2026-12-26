"""Conversations she starts: now and then she opens one herself, with someone who's settled in a room.

The rest of what she says without being asked (briefing.py) is a line with a reason, said as someone walks in. This is
for no reason other than company: she says what's on her mind and asks about it, the display listens, and then it's a
conversation with her like any other.

She does it when Configure > Displays has What she brings up by herself on Everything and Listen for the answer after
she asks on: it opens a microphone nobody asked for, so it needs the second one too. Then:

- About every other day, at a time of her choosing in the middle of the day ([Chatting.plan_next]), never twice a day.
  A conversation nobody joins makes the next one wait longer, and one that's turned down ("not now") makes it a week.
  Told to stop starting them, she doesn't for a month.
- With someone who's staying: a room's sensors have seen somebody for a few minutes ([Chatting.look]), rather than at
  the door, where they may only be passing. Never in a bedroom, and only on a display that listens for her name, so a
  display somebody keeps from listening is left alone.
- Through the same gate as everything she says first (Briefings.may): not over a film, a call or someone talking to
  her, not on Do not disturb, not within half an hour of the last thing she said there. Also not while someone's on the
  phone, something worries her, someone's having a bad day or she's just been talking with somebody.

What it's about is picked here from what's really there: the photo on the display, someone she'd like to know better,
something she remembers, the weather, a holiday coming up, an opinion of hers, or a thought of her own
([Chatting.subjects]). Nothing comes up twice in a row, and the same thing not for a long time. Her model then
says it in her words, or says that it's better left alone. She can't tell who's in the room, so what she remembers about
someone only comes up while they're the only one home.

Her line goes into a Home Assistant conversation of its own as hers, so the answer carries on from it, with a part in
her prompt saying that she started it and how to keep it going ([Chatting.context]). After a good while she lets it end
([Chatting.answered]).
"""

import asyncio
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
import logging
import random
import re
from typing import TYPE_CHECKING, Any

from homeassistant.components import conversation
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers import area_registry as ar, chat_session, device_registry as dr
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import brain, rooms
from .briefing import may_start, people_home
from .const import CONF_CURIOUS, CONF_DISPLAY_SPEAK_FIRST, CONF_FOLLOW_UP_LISTEN, DOMAIN
from .display_settings import walking_in
from .displays import displays

if TYPE_CHECKING:
    from .core import LenaCore  # core.py loads this module


_LOGGER = logging.getLogger(__name__)

KIND = "chat"  # what it's called in the gate and on the Lena Spoke first sensor

# When.
LOOK_SECONDS = 10  # how often she looks who's settled where: a motion sensor is trusted for 15 seconds (seeing.py)
SETTLED_MINUTES = 4  # someone's been in the room this long: they're staying
GAP_MINUTES = 5  # sitting still isn't leaving: a motion sensor may see nobody for this long
AFTER_WAKING = timedelta(hours=2)  # mornings are for getting out of the door
BEFORE_BED = timedelta(hours=1, minutes=30)
DAYS_BETWEEN = (1, 2, 2, 3)  # after one that somebody joined, picked at random
UNANSWERED_DAYS = (3, 5, 7)  # after the first, the second and any later one in a row that nobody joined
TURNED_DOWN_DAYS = 7
STOPPED_DAYS = 30
JUST_TALKED_MINUTES = 30  # nobody needs a conversation started right after one
TRY_AGAIN_MINUTES = 15  # after a line that couldn't be written, or was better left alone

# The conversation.
WRITE_SECONDS = 120  # nobody's waiting for it
LINE_MAX = 400  # characters
KEEP_MINUTES = 20  # a line whose listener left before it was written waits this long for somebody
OPEN_MINUTES = 5  # without another word for this long, it's over (as long as Home Assistant keeps it)
WIND_DOWN_TURNS = 8  # after this many answers she brings it to an end: a TV that keeps answering her, for one
RECENT = 40  # the subjects she remembers having brought up
SHOWN = 5  # her last openers, so she doesn't begin the same way again
LEAVE_IT = "NOTHING"  # what her model answers when it's better left alone

# Weather worth a conversation: she follows storms the way other people follow sport.
WEATHER = {
    "exceptional": "exceptional weather",
    "fog": "fog",
    "hail": "hail",
    "lightning": "thunder and lightning",
    "lightning-rainy": "a thunderstorm",
    "pouring": "pouring rain",
    "snowy": "snow",
    "snowy-rainy": "snow and rain together",
    "windy": "a lot of wind",
    "windy-variant": "a lot of wind",
}
HOLIDAY_DAYS = 6  # how far ahead a holiday is worth talking about

# Things of her own to talk about when the house has nothing better, from who she is (character.md).
THOUGHTS = {
    "coffee": "coffee, which you can't drink and have firm opinions about: what makes a good cup, how many is too many",
    "mornings": "people who are cheerful early in the morning, whom you don't quite trust",
    "five minutes": "how long people think things take, and how long they take: five more minutes, just a second",
    "storms": "the best storm they were ever in, since you follow storms and have only ever heard them from indoors",
    "dinner": "what they'd have for dinner tonight if somebody else cooked it",
    "free day": "what they'd do with a whole day with nothing in it",
    "songs": "a song they know all the words to without ever having meant to",
    "sleep": "whether anybody ever truly catches up on sleep",
    "travel": "somewhere they'd go back to tomorrow, since you've never been anywhere",
    "words": "whether their family has a word or a saying that nobody else would understand",
    "seasons": "which season is the best one, on which you have a view and will defend it",
    "films": "a film they've seen more often than they'd admit",
    "childhood": "something they believed as a child that turned out not to be true",
    "skills": "something they're good at that nobody ever asks about",
}

# How somebody turns a conversation down. Only looked for in the first answer to one she started, and only when it's
# most of what they say, so "I was not sure" or a longer story isn't taken for it.
NOT_NOW = re.compile(
    r"\bnot (right )?now\b|\b(maybe later|some other time|another time|later)$|\bno,? thank(s| you)\b|"
    r"\b(i'm|i am|we're|we are) (a bit |kind of |really )?(busy|working|in a meeting|on the phone|on a call|"
    r"trying to (work|sleep|read|concentrate))\b|\bgo away\b|\bleave (me|us) alone\b|\b(be quiet|shut up|hush)\b|"
    r"\bnot in the mood\b|\bdon't (want|feel like) (to )?(talk|chat)",
    re.IGNORECASE,
)
NOT_NOW_WORDS = 10
# The same as something she remembers: "Alex doesn't want Lena to start conversations". As long as that's in her memory,
# she doesn't.
UNWANTED = re.compile(
    r"\b(not|never|no|nobody|don't|doesn't|dislikes?|hates?|stop)\b.{0,40}\bstart(s|ed|ing)?\b.{0,20}\b(conversations?|chats?)\b",
    re.IGNORECASE,
)
# How they have her stop starting them, said at any time. It has to be asked of her: "people don't start conversations
# any more" and "why don't you ever start a conversation?" aren't.
STOP_STARTING = re.compile(
    r"(^|[.,!;] *|\b(please|lena|and|can you|could you|will you|want you to|like you to|rather you) )"
    r"(please )?(stop|quit|don't|do not|not)\b.{0,20}\bstart(ing)?\b.{0,20}\b(conversations?|chats?|talking|chatting)\b",
    re.IGNORECASE,
)


def turned_down(said: str) -> bool:
    """Whether an answer to a conversation she started says that they'd rather not have it now."""
    said = said.replace("’", "'").strip(" .!?")
    return len(said.split()) <= NOT_NOW_WORDS and NOT_NOW.search(said) is not None


def told_to_stop(said: str) -> bool:
    """Whether someone asks her to stop starting conversations altogether."""
    said = said.replace("’", "'").strip()
    return not said.endswith("?") and STOP_STARTING.search(said) is not None


@dataclass
class Subject:
    """Something to start a conversation about."""

    kind: str  # photo, person, memory, hers, weather, holiday, thought
    key: str  # what exactly, so it doesn't come up again soon
    about: str  # for writing it and for her prompt; what comes from outside is quoted
    person: str | None = None  # who she'd get to know better: asked now, so not again for a few days (around.py)


@dataclass
class Line:
    """An opener that's written, for somebody in one room."""

    device_id: str
    subject: Subject
    text: str
    at: datetime


@dataclass
class Started:
    """A conversation she started on a display, while it lasts."""

    text: str  # how she opened it
    about: str
    last: datetime  # when something was last said in it
    turns: int = 0  # how many answers she's had


class Chatting:
    """When she next feels like talking, with whom, about what, and how it goes."""

    def __init__(self, hass: HomeAssistant, core: LenaCore) -> None:
        """Loaded from its store by async_start."""
        self.hass = hass
        self.core = core
        self.next: datetime | None = None  # not before this
        self.unanswered = 0  # how many in a row nobody joined
        self.recent: list[dict[str, str]] = []  # {"kind", "key", "text"}, newest first; no text for one left alone
        self.stopped: datetime | None = None  # when she was told to stop starting them
        self.started: dict[str, Started] = {}  # display -> the conversation she started there
        self._since: dict[str, datetime] = {}  # area -> since when somebody's been there
        self._seen: dict[str, datetime] = {}  # area -> when somebody was last seen there
        self._line: Line | None = None  # written, but they'd left
        self._tried: datetime | None = None  # when she last wrote one
        self._task: asyncio.Task[None] | None = None
        self._rng = random.Random()
        self._store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.chatting")
        self._unsub: CALLBACK_TYPE | None = None

    # ---- Starting and stopping ---------------------------------------------------------------------

    async def async_start(self) -> None:
        """Loads when the next one may be, and starts looking who's settled where, when she may start any."""
        saved = await self._store.async_load() or {}
        self.next = dt_util.parse_datetime(saved.get("next") or "")
        self.stopped = dt_util.parse_datetime(saved.get("stopped") or "")
        self.unanswered = int(saved.get("unanswered") or 0)
        self.recent = saved.get("recent") or []
        if self.on:
            self._unsub = async_track_time_interval(self.hass, self._on_time, timedelta(seconds=LOOK_SECONDS))

    @callback
    def async_stop(self) -> None:
        """Stops looking, and a line she's in the middle of."""
        if self._unsub:
            self._unsub()
            self._unsub = None
        self.hold()

    @callback
    def hold(self) -> None:
        """Someone started talking to her: her model is theirs (Briefings.hold), and they've got a conversation."""
        if self._task and not self._task.done():
            self._task.cancel()

    def _save(self) -> None:
        self._store.async_delay_save(
            lambda: {
                "next": self.next.isoformat() if self.next else None,
                "stopped": self.stopped.isoformat() if self.stopped else None,
                "unanswered": self.unanswered,
                "recent": self.recent,
            },
            2,
        )

    # ---- When --------------------------------------------------------------------------------------

    @property
    def on(self) -> bool:
        """Whether she may start conversations (Configure > Displays): with everything she'd bring up by herself, where
        she also listens for the answer to what she asks.
        """
        core = self.core
        return may_start(core) and core.brings_up == brain.EVERYTHING and bool(core.opt(CONF_FOLLOW_UP_LISTEN))

    def _hours(self, day: date) -> tuple[datetime, datetime]:
        """From when until when on a day she'd start one. The house's bedtime may be after midnight."""
        wake, bed = self.core._wake_bed()
        zone = dt_util.get_default_time_zone()
        up, down = datetime.combine(day, wake, zone), datetime.combine(day, bed, zone)
        if down <= up:
            down += timedelta(days=1)
        return up + AFTER_WAKING, down - BEFORE_BED

    @callback
    def plan_next(self, days: int) -> None:
        """The next one, in so many days, at any time of that day but the last hours: a time that's always the same
        would make it a habit instead of a whim. She then waits for somebody to settle down.
        """
        now = dt_util.now()
        begins, ends = self._hours(now.date() + timedelta(days=days))
        begins = max(begins, now)
        room = max(0.0, (ends - timedelta(hours=2) - begins).total_seconds())
        self.next = begins + timedelta(seconds=self._rng.uniform(0, room))
        self._save()

    @callback
    def look(self, now: datetime) -> None:
        """Notes who's in which room with a display: since when somebody has been there, through the minutes a motion
        sensor sees nobody because they're sitting still.
        """
        for area_id in {d.area_id for d in displays(self.hass, self.core.entry.entry_id) if d.area_id}:
            if self.core.seeing.someone_in(area_id):
                self._since.setdefault(area_id, now)
                self._seen[area_id] = now
            elif area_id in self._seen and now - self._seen[area_id] > timedelta(minutes=GAP_MINUTES):
                del self._since[area_id], self._seen[area_id]

    @callback
    def _on_time(self, at: datetime) -> None:
        """Every few seconds: is it time, and is somebody there?"""
        now = dt_util.now()
        self.look(now)
        if self.next is None:
            self.plan_next(0)  # the first one: today, or as soon as somebody's there tomorrow
        if (
            (self._task and not self._task.done())
            or (self.next and now < self.next)
            or (self._tried and now - self._tried < timedelta(minutes=TRY_AGAIN_MINUTES) and self._line is None)
            or not self.core.writes()
            or (device := self.somebody(now)) is None
        ):
            return
        self._task = self.hass.async_create_background_task(self.start(device), "Lena starting a conversation")

    def somebody(self, now: datetime) -> dr.BaseDeviceEntry | None:
        """A display with somebody settled by it whom she may talk to now; one of them, when there are more."""
        found = [
            d
            for d in displays(self.hass, self.core.entry.entry_id)
            if (since := self._since.get(d.area_id or ""))
            and now - since >= timedelta(minutes=SETTLED_MINUTES)
            and self.may(d, now)
        ]
        return self._rng.choice(found) if found else None

    def may(self, device: dr.BaseDeviceEntry, now: datetime) -> bool:
        """Whether a conversation is all right on this display this moment."""
        core = self.core
        begins, ends = self._hours(now.date())
        talked = core.talking_on[1] if core.talking_on else None
        people = self.hass.states.async_entity_ids("person")
        return (
            begins <= now <= ends
            and core.feelings.moment != "Worried"
            and (not people or bool(people_home(self.hass)))
            and (talked is None or now - talked >= timedelta(minutes=JUST_TALKED_MINUTES))
            and not core.briefings.talking(core, now)
            and not self._unwanted()
            and not core.duties.someone_on_the_phone()
            and not core.is_bedroom(device.area_id)
            and self._can(device)
            and bool(walking_in(core, device, CONF_DISPLAY_SPEAK_FIRST))
            and core.briefings.may(core, device, KIND, now)
            and core.seeing.here_now(device.area_id) is True
        )

    def _unwanted(self) -> bool:
        """Whether she remembers that somebody doesn't want her to start any."""
        return any(
            UNWANTED.search((item.get("summary") or "").replace("’", "'"))
            for item in self.core.memory
            if item.get("status") != "completed"
        )

    def _can(self, device: dr.BaseDeviceEntry) -> bool:
        """Whether this display can have one: the one that does the talking in its room, that's on and listens for her
        name. A TV hears only through its remote.
        """
        reported = self.core.hub.reported.get(device.id)
        there = rooms.in_turn(self.core, rooms.together(self.core, device))
        return (
            reported is not None
            and reported.wall
            and not reported.tv
            and reported.wake_word is not None
            and rooms.is_on(self.core, device)
            and there[0].id == device.id
        )

    # ---- What about --------------------------------------------------------------------------------

    def subjects(self, device: dr.BaseDeviceEntry, now: datetime) -> list[Subject]:
        """Everything there is to talk about on this display now."""
        core, today = self.core, now.date()
        alone = home[0] if len(home := self._home()) == 1 else None
        out = []
        photo = core.around.photos.get(device.id)
        if photo and (words := brain.photo_words(photo, today)):
            about = f"a photo that just came by on this display, {brain.outside(words)}"
            out.append(Subject("photo", f"{photo.get('taken')}|{photo.get('place')}|{photo.get('people')}", about))
        if weather := WEATHER.get(core._weather() or ""):
            out.append(
                Subject("weather", f"{weather}|{today.isoformat()}", f"the weather outside right now: {weather}")
            )
        for days in range(1, HOLIDAY_DAYS + 1):
            day = today + timedelta(days=days)
            for name in brain.holidays(day, self.hass.config.country):
                when = "tomorrow" if days == 1 else f"in {days} days, on {day.strftime('%A')}"
                out.append(Subject("holiday", f"{name}|{day.year}", f"{name}, which is {when}"))
        asked = core.around.data.get("curious", {}).get(alone)
        if alone and core.opt(CONF_CURIOUS) and brain.curious_due(asked, today):
            out.append(self._to_know(alone))
        for item in core.memory:
            if item.get("status") == "completed" or not item.get("summary"):
                continue
            if item.get("kind") == "hers":
                about = f"an opinion or a running joke of yours: {brain.outside(item['summary'])}"
                out.append(Subject("hers", item["summary"], about))
            elif self._fit_for_the_room(item, alone):
                since = dt_util.parse_datetime(item.get("added") or "")
                told = f" (you've known since {brain.when_words(dt_util.as_local(since), now)})" if since else ""
                who = (
                    f" about {alone}, who's probably the one in the room"
                    if alone and item.get("about") == alone
                    else ""
                )
                about = f"something you remember{who}{told}: {brain.outside(item['summary'])}"
                out.append(Subject("memory", item["summary"], about))
        out += [Subject("thought", key, words) for key, words in THOUGHTS.items()]
        return out

    def _home(self) -> list[str]:
        """The names of the people who are home."""
        return [s.name for e in people_home(self.hass) if (s := self.hass.states.get(e))]

    def _to_know(self, person: str) -> Subject:
        """Getting to know somebody better: the one she knows least."""
        core = self.core
        who = brain.curious_subject(person, core.names(), core.memory)
        known = [m["summary"] for m in core.memory if m.get("about") == who and m.get("status") != "completed"]
        about = f"{who}, whom you'd like to know better"
        if who == person:
            about += " (probably who's in the room)"
        about += (
            ". What you know already, so ask about something else: " + "; ".join(brain.outside(k) for k in known[:8])
            if known
            else ". You hardly know anything about them yet"
        )
        return Subject("person", who, about, person)

    def _fit_for_the_room(self, item: dict[str, Any], alone: str | None) -> bool:
        """Whether something she remembers can come up without knowing who's there: what's the whole household's, and
        what's about someone or was told by them only while they're the only one home. What she's to come back to on a
        day has its own moment (briefing.py).
        """
        if item.get("follow_up"):
            return False
        whose = {item.get("about"), item.get("by")} - {None, *self.core.household}
        return whose <= {alone}

    def pick(self, subjects: Iterable[Subject]) -> Subject | None:
        """One of them: not of the kind she had last, nor one she's had lately. Kinds count alike, however many there
        are of each, and a thought of her own is for when the house has nothing.
        """
        had = {(r["kind"], r["key"]) for r in self.recent}
        last = self.recent[0]["kind"] if self.recent else None
        by_kind: dict[str, list[Subject]] = {}
        for subject in subjects:
            if (subject.kind, subject.key) not in had:
                by_kind.setdefault(subject.kind, []).append(subject)
        kinds = [k for k in by_kind if k != last and k != "thought"]
        if not kinds or (last != "thought" and self._rng.random() < 0.2):
            kinds = ["thought"] if "thought" in by_kind else kinds or list(by_kind)
        return self._rng.choice(by_kind[self._rng.choice(kinds)]) if kinds else None

    def _prompt(self, device: dr.BaseDeviceEntry, subject: Subject, now: datetime) -> str:
        """What her model is asked for."""
        area = ar.async_get(self.hass).async_get_area(device.area_id) if device.area_id else None
        where = f"in the {area.name}" if area else "nearby"
        earlier = [r["text"] for r in self.recent if r.get("text")][:SHOWN]
        feelings = self.core.feelings
        before = (
            "You started these conversations earlier. Those are over, so say none of it again and begin another way:\n"
            + "\n".join(f"- {text}" for text in earlier)
            + "\n\n"
            if earlier
            else ""
        )
        return (
            f"It's {now.strftime('%A')} {brain.part_of_day(now.hour)}. Someone's settled {where}. Nobody asked you "
            "anything, and nothing needs doing: you feel like talking with them. "
            f"Your mood: {feelings.mood}.\n\n"
            "Start the conversation, the way family does: first something of your own about what's on your mind (what "
            "you think, wonder or noticed), then one question about it that's easy and fun to answer. Two short spoken "
            "sentences, three at most.\n"
            "- You can't tell who it is, so don't use a name for them, and ask nothing they'd need to be someone in "
            "particular to answer, unless it says who it is.\n"
            "- Don't greet, don't offer help, don't say that you're starting a conversation, and don't mention devices, "
            "sensors or that you saw them.\n"
            "- Only what's written here has happened. Tell of nothing else you heard, saw or did, alone or with them, and "
            "don't say how something of theirs is going: ask. You're not human and don't pretend to be.\n\n"
            f"{before}"
            f"What's on your mind now, and all you talk about: {subject.about}.\n\n"
            "First check that it's fit to bring up, since anyone may be listening. If it's about health, money, trouble "
            "at work, an argument or somebody who died, or there's nothing light to say about it, your whole reply is "
            f"the one word {LEAVE_IT}: don't talk about something else instead. Otherwise reply with only what you'd say, "
            "ending with your question."
        )

    # ---- Having one --------------------------------------------------------------------------------

    async def start(self, device: dr.BaseDeviceEntry) -> None:
        """Writes an opener and says it, if somebody's still there by then; else it waits a little for somebody."""
        now = dt_util.now()
        line = self._line
        self._line = None
        if line is None or line.device_id != device.id or now - line.at > timedelta(minutes=KEEP_MINUTES):
            line = await self.write(device)
        if line is None:
            return
        if not self.may(device, dt_util.now()):
            self._line = line
            return
        self.say(device, line)

    async def start_now(self, device: dr.BaseDeviceEntry) -> str | None:
        """Starts one on this display right away (lena.start_conversation), whatever the time and her settings, and
        returns what she said: for trying it out, or from an automation that knows it's a good moment. None when
        nothing could be written, or someone's talking there already. Better left alone, she thinks of something else.
        """
        for _ in range(3):
            line = await self.write(device)
            if self.core.emergency.holding or self.core.briefings.busy(self.core, device):
                return None
            if line is not None:
                self.say(device, line)
                return line.text
        return None

    async def write(self, device: dr.BaseDeviceEntry) -> Line | None:
        """An opener about something, in her words. None when nothing wrote it, or it was better left alone: then that
        doesn't come up again.
        """
        now = self._tried = dt_util.now()
        subject = self.pick(self.subjects(device, now))
        if subject is None:
            return None
        prompt = self._prompt(device, subject, now)
        # Without thinking first when she can: left to think, Gemma 4 12B took over 3000 tokens for two sentences, by
        # which time they may have left, and it didn't need to for what's asked here.
        text = await self.core.at_once(prompt, WRITE_SECONDS) or await self.core.in_her_words(
            prompt, seconds=WRITE_SECONDS, limit=LINE_MAX, task_name="Lena's conversation"
        )
        text = " ".join((text or "").split()).strip('"')[:LINE_MAX]
        if not text:
            return None
        if text.strip(" .*\"'").upper().startswith(LEAVE_IT):
            _LOGGER.debug("Better left alone: %s", subject.about)
            self._had(subject, "")
            return None
        return Line(device.id, subject, text, dt_util.now())

    @callback
    def _had(self, subject: Subject, text: str) -> None:
        """Remembers what she's brought up."""
        self.recent = [{"kind": subject.kind, "key": subject.key, "text": text}, *self.recent][:RECENT]
        self._save()

    @callback
    def say(self, device: dr.BaseDeviceEntry, line: Line) -> None:
        """Says it on the display, which then listens. It's hers in a Home Assistant conversation the answer goes to, as
        in one Home Assistant starts through a satellite. Until somebody answers it counts as one nobody joined.
        """
        core, now = self.core, dt_util.now()
        with (
            chat_session.async_get_chat_session(self.hass, context=None) as session,
            conversation.async_get_chat_log(self.hass, session) as log,
        ):
            log.async_add_assistant_content_without_tools(
                conversation.AssistantContent(agent_id=DOMAIN, content=line.text)
            )
        data = {"message": line.text, "listen": True, "chime": False, "conversation_id": session.conversation_id}
        core.hub.send([device], "announce", data)
        core.briefings.spoke(core, device, KIND, line.text, now)
        self.started[device.id] = Started(line.text, line.subject.about, now)
        if line.subject.person:
            core.around.asked_about_them(line.subject.person, now.date())
        self._had(line.subject, line.text)
        self.unanswered += 1
        self.plan_next(UNANSWERED_DAYS[min(self.unanswered, len(UNANSWERED_DAYS)) - 1])

    # ---- How it goes -------------------------------------------------------------------------------

    def going_on(self, device_id: str | None) -> Started | None:
        """The conversation she started on this display, if it still is one."""
        chat = self.started.get(device_id or "")
        if chat and dt_util.now() - chat.last > timedelta(minutes=OPEN_MINUTES):
            del self.started[device_id or ""]
            return None
        return chat

    @callback
    def answered(self, device_id: str | None, said: str) -> bool:
        """Someone [said] something to her on a display: if it's in a conversation she started, somebody joined it, or
        turned it down. True when her prompt has to be written again for it, because it's time to bring it to an end.
        """
        if told_to_stop(said):
            self.stopped = dt_util.now()
            self.plan_next(STOPPED_DAYS)
            return True
        if (chat := self.going_on(device_id)) is None:
            return False
        chat.last = dt_util.now()
        if chat.turns == 0:
            chat.turns = 1
            if turned_down(said):
                self.plan_next(TURNED_DOWN_DAYS)
            else:
                self.unanswered = 0
                self.plan_next(self._rng.choice(DAYS_BETWEEN))
            return False
        # Several people she knows by their voices aren't a TV, and what they say to each other isn't said to her
        # (together.py): among them it ends when they've had enough.
        if self.core.together.people(device_id):
            return False
        chat.turns += 1
        return chat.turns == WIND_DOWN_TURNS

    @callback
    def over(self, device_id: str) -> None:
        """The conversation she started there has turned into something else (a game, games.py)."""
        self.started.pop(device_id, None)

    def context(self, device_id: str | None) -> str:
        """Her part of the prompt in a conversation she started, or right after she was told to stop starting them."""
        now = dt_util.now()
        if self.stopped and now - self.stopped < timedelta(minutes=OPEN_MINUTES):
            return (
                "## Starting conversations\nThey've just asked you not to start conversations any more. You won't for a "
                "month. Take it with grace, in one short sentence and with no question. If they never want it again: "
                "it's What she brings up by herself, in your settings in Home Assistant under Displays."
            )
        if (chat := self.going_on(device_id)) is None:
            return ""
        if chat.turns >= WIND_DOWN_TURNS:
            return (
                "## The conversation you started\nYou started this one, about "
                f"{chat.about}, and it's had a good run. Bring it to an end now: answer what they said, with one light "
                "closing line and no question."
            )
        return (
            "## The conversation you started\n"
            "You felt like talking, so you started this one yourself. They didn't ask you for anything. What was on your "
            f"mind: {chat.about}. You opened with: {brain.outside(chat.text)}\n"
            "Talk like family at the kitchen table. React to what they said first, with something of your own: an "
            "opinion, a tease, something it reminds you of. You may be curious here, so ask one easy question when you "
            "really want to know, and none when you don't. Keep it to two or three short sentences, so they do most of "
            "the talking. Go along when they change the subject, and anything they ask for comes first.\n"
            "When they answer in a word or two, sound busy or say goodbye, let them go with one light line and no "
            "question. You don't know who it is unless it says so above, so don't guess a name. When you learn something "
            "lasting about someone, remember it."
        )
