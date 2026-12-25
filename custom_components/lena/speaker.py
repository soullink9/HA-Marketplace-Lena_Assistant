"""Who's talking: the people whose voices she knows, and whose voice a display just heard.

Off until it's turned on (Configure > Privacy and memory), and then only for people who taught her their voice
themselves in the Lena app (Settings > Who's talking). It works like this:

1. The display that hears someone turns the sound into a **voiceprint** itself: a few hundred numbers that say
   what a voice is like, not what was said. The sound isn't sent here for it, or kept anywhere.
2. It sends the voiceprint with the turn (POST /api/lena/display/voice), just before the question goes to her.
3. Here it's compared with the voiceprints of the people she knows, and the answer is a name, "probably" one, or
   "not sure".

Being wrong is worse than not knowing: a name is only given when one person is clearly the closest. The turns of
one conversation add up, so she gets surer while someone keeps talking, and a turn too short to tell ("yes", "stop")
carries on with whoever was just talking on that display. When she's nearly sure she may say who she thinks it is,
as a question; nothing else goes by it. When she isn't sure she's told so, and doesn't guess.

She also gets to know a voice better by hearing it: a turn that is very clearly someone's own adds to what she knows
of them, so she learns how they sound from across the kitchen, and not only while reading aloud close by.

**It isn't proof of who someone is.** A recording or a sibling can sound like them, so nothing is allowed because of
a voice: Home Assistant's permissions stay those of the signed-in user, and what opens the house is asked about
as always (brain.HOUSE_REMINDER). Everything in the house she'd do for anyone, she still does for anyone.

A voiceprint is personal: they're kept only in Home Assistant's own storage (lena.voices), aren't in diagnostics
or in anything her model reads, and are deleted when someone is forgotten, when the setting is turned off and
when Lena is removed.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
import math
from typing import TYPE_CHECKING, Any

from aiohttp import web
from homeassistant.components.http import KEY_HASS_USER
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.http import KEY_HASS, HomeAssistantView
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import access
from .const import CONF_VOICES, DOMAIN
from .displays import display_id_of, displays
from .runtime import loaded_core

if TYPE_CHECKING:
    from .core import LenaCore

# How alike two voiceprints are is the cosine between them: 1 is the same, around 0 is two strangers.
# Measured with the app's model on 99 people recorded in real rooms (docs/development/Voices.md says how, and with
# what results).
SURE = 0.42  # at least this like someone, to be them
MAYBE = 0.32  # and this, to be them probably
MARGIN = 0.07  # and this much more like them than like anyone else she knows
STILL = 0.30  # enough to carry on with whoever was just talking, when nobody else is closer
SAME_TALKER = 0.45  # two turns of a conversation this alike are the same person's: together they say more
TOO_SHORT_SECONDS = 0.6  # less than this says nothing about whose voice it is

# Two people right after each other are heard as one turn. Its voiceprint is a mix of theirs, so the display also sends
# one of each second of it. Those before some moment have to be like one person, and those after it like another.
STRETCH_SURE = 0.30  # each side at least this like someone
STRETCH_MARGIN = 0.10  # and this much more than like anyone else
MAX_STRETCHES = 20

# A turn this soon after the last one on the same display belongs to the same conversation.
CONTINUES = timedelta(seconds=90)
# How long a turn's answer is used for: her model can take a minute or more, with tools, to finish it.
TURN_LASTS = timedelta(minutes=5)

# Teaching her a voice: this many sentences, each clearly the same person as the others.
MIN_PRINTS = 3
MAX_PRINTS = 12
SAME_PERSON = 0.30  # each sentence at least this like the rest, or somebody else was talking too
SOMEONE_ELSES = 0.70  # this like a voice she knows by another name: it's most likely that person
# Getting to know a voice better from everyday turns: only those very clearly like what that person taught her.
CLEARLY = 0.50
CLEARLY_AHEAD = 0.10
CLEARLY_SECONDS = 1.5
LATEST = 20  # about this many turns count: voices change, and so does where someone usually stands
SAVE_AFTER = 300  # seconds; Home Assistant also saves when it stops

PRINT_SIZES = range(64, 1025)  # how many numbers a voiceprint has, whatever the model
MAX_MODEL = 64

type Print = list[float]


# How someone teaches her their voice, for her to pass on.
TEACH = "they can teach you theirs in the Lena app, under Settings, Who's talking, by reading six sentences aloud"


class VoiceError(ValueError):
    """Why she couldn't learn a voice, in words for whoever is teaching her."""


@dataclass(frozen=True)
class Match:
    """The person a voice is most like: how much, and how much more than the next one."""

    name: str
    alike: float
    ahead: float

    @property
    def sure(self) -> bool:
        """It's them."""
        return self.alike >= SURE and self.ahead >= MARGIN

    @property
    def maybe(self) -> bool:
        """It's probably them, or surely."""
        return self.alike >= MAYBE and self.ahead >= MARGIN


@dataclass(frozen=True)
class Turn:
    """Whose voice a display heard last: a name, or None when she couldn't tell."""

    person: str | None
    at: datetime
    before: str | None = None  # who else was talking there earlier in the same conversation
    maybe: str | None = None  # who it probably was, when she isn't sure: only to say so, as a question
    again: tuple[str, ...] = ()  # whose voice she can't compare it with until they teach her again (another model)
    closest: Match | None = None  # whom it was most like, however little
    voice: Print | None = None  # this conversation's voice so far: its turns added up, longer ones counting more
    several: tuple[str, ...] = ()  # two or more people right after each other, in that order: then person is None


def unit(numbers: object) -> Print | None:
    """A voiceprint scaled to length 1, so the cosine is a plain product; None when it isn't one (the wrong
    type or size, or not real numbers).
    """
    if not isinstance(numbers, Sequence) or isinstance(numbers, str) or len(numbers) not in PRINT_SIZES:
        return None
    if not all(isinstance(n, (int, float)) and not isinstance(n, bool) and math.isfinite(n) for n in numbers):
        return None
    length = math.sqrt(math.fsum(n * n for n in numbers))
    return [n / length for n in numbers] if length > 1e-6 and math.isfinite(length) else None


def alike(a: Print, b: Print) -> float:
    """How alike two voiceprints are (unit() ones), or 0 for two of different sizes."""
    return math.fsum(x * y for x, y in zip(a, b, strict=True)) if len(a) == len(b) else 0.0


def middle(prints: list[Print]) -> Print | None:
    """The voiceprint in the middle of several of the same person: steadier than any one of them."""
    return unit([math.fsum(column) for column in zip(*prints, strict=True)]) if prints else None


def closest(heard: Print, known: dict[str, Print]) -> Match | None:
    """The person among those [known] whose voice [heard] is most like, or None when she knows nobody."""
    by_likeness = sorted(((alike(heard, voice), name) for name, voice in known.items()), reverse=True)
    if not by_likeness:
        return None
    best, name = by_likeness[0]
    return Match(name, best, best - by_likeness[1][0] if len(by_likeness) > 1 else best)


def together(so_far: Print | None, heard: Print, seconds: float) -> Print:
    """A conversation's voice with one more turn: longer turns say more, up to a few seconds."""
    weight = min(seconds, 4.0)
    return [a + b * weight for a, b in zip(so_far or [0.0] * len(heard), heard, strict=True)]


def several(stretches: object, known: dict[str, Print]) -> tuple[str, ...]:
    """The two people heard right after each other in the voiceprints of a turn's [stretches], in that order, when it's
    clear that it was two of those [known]; else nobody. The turn is cut in two wherever that tells them apart best.
    """
    given = [unit(p) for p in stretches[:MAX_STRETCHES]] if isinstance(stretches, list) else []
    prints = [p for p in given if p is not None]
    if len({len(p) for p in prints}) > 1:
        return ()
    names: tuple[str, ...] = ()
    clearest = STRETCH_MARGIN
    for cut in range(1, len(prints)):
        parts = [closest(voice, known) for part in (prints[:cut], prints[cut:]) if (voice := middle(part))]
        sides = [match for match in parts if match is not None and match.alike >= STRETCH_SURE]
        if len(sides) == 2 and sides[0].name != sides[1].name and (ahead := min(m.ahead for m in sides)) >= clearest:
            names, clearest = tuple(m.name for m in sides), ahead
    return names


def learned(prints: object) -> list[Print]:
    """The voiceprints someone taught her, checked: enough of them, and all of one voice. Raises VoiceError."""
    given = [unit(p) for p in prints[: MAX_PRINTS + 1]] if isinstance(prints, list) else []
    voices = [p for p in given if p is not None]
    if len(voices) != len(given) or len({len(p) for p in voices}) > 1:
        raise VoiceError("Those aren't voiceprints Lena can use")
    if not MIN_PRINTS <= len(voices) <= MAX_PRINTS:
        raise VoiceError(f"She needs between {MIN_PRINTS} and {MAX_PRINTS} sentences to learn a voice")
    for i, voice in enumerate(voices):
        rest = middle(voices[:i] + voices[i + 1 :])
        if rest is None or alike(voice, rest) < SAME_PERSON:
            raise VoiceError(
                "The sentences didn't all sound like the same person. Try again somewhere quiet, with only one "
                "person talking"
            )
    return voices


def _voices_of(names: Sequence[str]) -> str:
    """Whose voices, in words: "the voices of Alex and Sam"."""
    those = " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)
    return f"the voice{'s' if len(names) > 1 else ''} of {those}"


def _store(hass: HomeAssistant) -> Store[dict[str, Any]]:
    """Where the voiceprints are kept: a file only Home Assistant itself may read."""
    return Store(hass, 1, f"{DOMAIN}.voices", private=True)


async def async_forget_all(hass: HomeAssistant) -> None:
    """Deletes every voiceprint (Lena is being removed)."""
    await _store(hass).async_remove()


class Voices:
    """The people whose voices she knows, and who's talking on each display."""

    def __init__(self, hass: HomeAssistant, core: LenaCore) -> None:
        """Knows nobody until async_start."""
        self.hass = hass
        self.core = core
        # {person: {"model", "prints", "learned"}}, and "everyday": {"voice", "turns"} once she has heard them talk.
        self.known: dict[str, dict[str, Any]] = {}
        self._taught: dict[str, Print] = {}  # the middle of what each person taught her
        self._middles: dict[str, Print] = {}  # and with how they sound every day: what a voice is compared with
        self._turns: dict[str, Turn] = {}
        self._asked: dict[str, tuple[str | None, str]] = {}  # conversation -> who's talking in it, as her prompt says
        self._store = _store(hass)
        self._unsaved = False  # everyday turns since the last save

    async def async_start(self) -> None:
        """Loads the voices she knows. With the setting off there's nothing to know: what was kept is deleted,
        so turning it off is also how a household takes its voiceprints back.
        """
        saved = await self._store.async_load() or {}
        if not self.on:
            if saved:
                await self._store.async_remove()
            return
        self.known = dict(saved.get("known") or {})
        self._reckon()

    async def async_stop(self) -> None:
        """Saves what she has learned since the last time. Without it a save still to come could bring voiceprints
        back after the setting was turned off.
        """
        if self._unsaved:
            await self._save()

    async def _save(self) -> None:
        """Saves the voices she knows, now."""
        self._unsaved = False
        await self._store.async_save({"known": self.known})

    def _save_later(self) -> dict[str, Any]:
        """What to save, for a save that waited."""
        self._unsaved = False
        return {"known": self.known}

    @property
    def on(self) -> bool:
        """Whether she may tell people apart by voice (Configure > Privacy and memory > Recognize voices)."""
        return bool(self.core.opt(CONF_VOICES))

    @property
    def listening(self) -> bool:
        """Whether displays should send voiceprints: it's on, and there's someone to recognize."""
        return self.on and bool(self.known)

    def _reckon(self) -> None:
        """Works out each person's voice again: half what they taught her, half how they sound every day."""
        self._taught = {name: voice for name, k in self.known.items() if (voice := middle(k["prints"])) is not None}
        self._middles = {
            name: middle([voice, everyday["voice"]]) or voice
            if (everyday := self.known[name].get("everyday"))
            else voice
            for name, voice in self._taught.items()
        }

    def _those_of(self, model: str) -> dict[str, Print]:
        """The voices learned with [model]: another model's voiceprints can't be compared with its own."""
        return {name: voice for name, voice in self._middles.items() if self.known[name]["model"] == model}

    # ---- Learning and forgetting -----------------------------------------------------------------

    async def async_learn(self, person: str, model: str, prints: object) -> None:
        """Learns [person]'s voice (again, if she knew it) from a few sentences. Raises VoiceError."""
        if not self.on:
            raise VoiceError("Recognizing voices is off: turn it on in Lena's settings in Home Assistant first")
        if person not in self.core.names():
            raise VoiceError(f"{person} isn't someone in the household Lena knows")
        if not model or len(model) > MAX_MODEL:
            raise VoiceError("Those aren't voiceprints Lena can use")
        voices = learned(prints)
        voice = middle(voices)
        for name, other in self._those_of(model).items():
            if name != person and voice is not None and alike(voice, other) >= SOMEONE_ELSES:
                raise VoiceError(f"That sounds like {name}, whose voice she already knows")
        self.known[person] = {"model": model, "prints": voices, "learned": dt_util.now().isoformat()}
        self._reckon()
        await self._save()

    async def async_forget(self, person: str) -> bool:
        """Deletes [person]'s voiceprints. False when she didn't have any."""
        if self.known.pop(person, None) is None:
            return False
        self._reckon()
        gone = {d for d, t in self._turns.items() if person in (t.person, t.before, t.maybe, *t.several)}
        self._turns = {d: t for d, t in self._turns.items() if d not in gone}
        self.core.together.forget(person)
        if self.known:
            await self._save()
        else:
            self._unsaved = False
            await self._store.async_remove()
        return True

    def people(self) -> list[dict[str, Any]]:
        """Everyone in the household who could teach her their voice, since when she knows it (None when she
        doesn't) and from which of the app's voice models; then anyone she knows who isn't in the household any
        more, so they can still be forgotten.
        """
        names = list(dict.fromkeys([*self.core.names(), *self.known]))
        return [{"name": n, **{key: self.known.get(n, {}).get(key) for key in ("learned", "model")}} for n in names]

    # ---- Who's talking ---------------------------------------------------------------------------

    @callback
    def hear(
        self,
        device_id: str,
        model: str,
        heard: object,
        seconds: float,
        spoken: bool = False,
        stretches: object = None,
        in_a_group: bool = False,
    ) -> str | None:
        """A display heard someone: whose voice it was, or None when she can't tell (or nothing was heard, for a
        question that was typed). Remembered for the question that comes with it. [spoken] when it was said aloud,
        also when no voiceprint came of it: that's a voice she couldn't tell, not a typed question. [stretches] are
        the voiceprints of each part of it, for two people right after each other. While several people are talking
        there ([in_a_group]), nothing is taken for whoever spoke last just because they did: it could be any of them.
        """
        now = dt_util.utcnow()
        last = self._turns.pop(device_id, None)
        voice = unit(heard)
        if not self.listening or (voice is None and not spoken):
            return None
        going_on = last if last is not None and now - last.at <= CONTINUES else None
        known = self._those_of(model)
        if voice is None:
            turn = Turn(None, now)
        elif both := several(stretches, known):  # nobody's to learn from, or to add up with what comes next
            turn = Turn(None, now, several=both)
        elif seconds < TOO_SHORT_SECONDS:  # it says nothing about whose it is: still whoever was talking
            turn = replace(going_on, at=now) if going_on and not in_a_group else Turn(None, now)
        else:
            # Among several people, whoever spoke last isn't the likeliest to speak now.
            last_time = replace(going_on, person=None) if going_on and in_a_group else going_on
            turn = self._told_apart(voice, seconds, known, now, last_time)
            turn = replace(turn, again=tuple(name for name in self.known if name not in known))
            self._get_to_know(voice, seconds, model)
        before = None
        if going_on is not None:
            before = going_on.person if going_on.person not in (None, turn.person) else going_on.before
        self._turns[device_id] = replace(turn, before=before if before != turn.person else None)
        return turn.person

    @staticmethod
    def _told_apart(voice: Print, seconds: float, known: dict[str, Print], now: datetime, before: Turn | None) -> Turn:
        """Whose [voice] it is among those [known], [before] being the last turn of the same conversation."""
        match = closest(voice, known)
        so_far = before.voice if before is not None else None
        if so_far is not None and alike(voice, unit(so_far) or []) < SAME_TALKER:
            so_far = None  # someone else, or too different to add up
        whole = together(so_far, voice, seconds)
        if match is None:
            return Turn(None, now, voice=whole)
        if not match.sure and so_far is not None:
            all_of_it = closest(unit(whole) or voice, known)
            if all_of_it is not None and (all_of_it.sure, all_of_it.maybe) > (match.sure, match.maybe):
                match = all_of_it
        # Whoever was just talking, still the closest: a cough or the TV behind them doesn't make them a stranger.
        still = before is not None and match.name == before.person and match.alike >= STILL
        return Turn(
            match.name if match.sure or still else None,
            now,
            maybe=match.name if match.maybe and not (match.sure or still) else None,
            closest=match,
            voice=whole,
        )

    @callback
    def _get_to_know(self, voice: Print, seconds: float, model: str) -> None:
        """Adds a turn to how someone sounds every day, when it's very clearly theirs. Judged only by what they
        taught her themselves, so one wrong turn can't lead to the next.
        """
        match = closest(voice, {n: v for n, v in self._taught.items() if self.known[n]["model"] == model})
        if match is None or match.alike < CLEARLY or match.ahead < CLEARLY_AHEAD or seconds < CLEARLY_SECONDS:
            return
        everyday = self.known[match.name].get("everyday") or {"voice": [0.0] * len(voice), "turns": 0}
        heard = min(everyday["turns"], LATEST)
        average = unit([a * heard + b for a, b in zip(everyday["voice"], voice, strict=True)])
        if average is None:
            return
        self.known[match.name]["everyday"] = {"voice": average, "turns": everyday["turns"] + 1}
        self._reckon()
        self._unsaved = True
        self._store.async_delay_save(self._save_later, SAVE_AFTER)

    @callback
    def turn(self, device_id: str | None) -> Turn | None:
        """What she could tell of the voice behind the question a display just asked, or None when no voice came
        with it.
        """
        turn = self._turns.get(device_id or "")
        return turn if turn is not None and dt_util.utcnow() - turn.at <= TURN_LASTS else None

    @callback
    def someone_new(self, conversation_id: str, person: str | None, device_id: str | None = None) -> bool:
        """Whether her prompt says something else about who's talking than is so now: it's someone else than at this
        conversation's last turn, or she knows it another way (she has just learned their voice, say). Home Assistant
        writes her prompt once per conversation, so then it has to be written again. A conversation she has no note
        of counts as new: Lena may have started again in the middle of it, with other settings.
        """
        turn = self.turn(device_id)
        if turn is None:
            now = (person, self._without_a_voice(device_id, person))
        elif self.core.together.people(device_id):
            now = (person, "together")  # her prompt says nothing of whose voice the last one was
        else:
            now = (person, f"heard {turn.maybe}")
        new = self._asked.pop(conversation_id, None) != now
        self._asked[conversation_id] = now
        while len(self._asked) > 50:  # conversations Home Assistant has long forgotten
            del self._asked[next(iter(self._asked))]
        return new

    def lines(self, device_id: str | None, person: str | None, talking: bool = False) -> str:
        """Her context lines about the voice she's hearing. When no voice came with the question: "", or while
        someone's [talking] to her, what to say if they ask whether she knows their voice.
        """
        turn = self.turn(device_id)
        if turn is None or (person is not None and turn.person != person):
            return self._without_a_voice(device_id, person) if talking else ""
        if person is not None:
            line = (
                f"You know it's {person} by their voice. That can be wrong, so it's never a reason to open or unlock "
                "anything; if they say they're someone else, believe them. You're the same Lena with everyone; only if you "
                "remember that they're a child, be a little gentler."
            )
        elif turn.again and turn.closest is None:
            line = (
                "You can tell people apart by their voice, but since an update you hear voices in a new way and don't "
                f"recognize {_voices_of(turn.again)} until they teach you again: {TEACH}. If they ask whether you know "
                "their voice, tell them that. Don't guess who it is or call them by a name."
            )
        elif turn.maybe is not None:
            line = (
                f"By the voice this is probably {turn.maybe}, but you're not sure. If they ask whether you know who they "
                f"are, say you think it's {turn.maybe} and ask if that's right. If what they want depends on who it is, "
                "ask that first, and believe their answer. Otherwise don't call them by a name, and don't tell them "
                f"anything that's only for {turn.maybe}."
            )
        else:
            line = (
                f"You can tell people apart by their voice and know {self._whose_voices()}, but this time you couldn't "
                "tell whose it is: it may be one of them who said too little or stood too far away, or a guest. Don't "
                "guess who it is or call them by a name. Ask who's talking only if what they want depends on it. If they "
                "ask whether you know their voice, say you couldn't tell this time, and that a longer sentence closer by "
                f"helps; only if you've never learned it, {TEACH}."
            )
            if turn.again:
                line += f" Since an update you don't know {_voices_of(turn.again)} until they teach you again."
        if turn.before is not None:
            line += f" A moment ago you were talking with {turn.before} here."
        return line

    def _whose_voices(self) -> str:
        """The voices she knows, in words."""
        return _voices_of(list(self.known))

    def _without_a_voice(self, device_id: str | None, person: str | None) -> str:
        """What she's told when there's no voice to go by. Without it she'd say that she can't tell people by their
        voice at all, when it's only switched off, or nobody has taught her theirs.
        """
        shared = self.core.hub.shared(device_id)
        if not self.on:
            why = (
                "you can learn to, but it's switched off. An admin turns it on in Home Assistant, in Lena's settings "
                "(Configure) under Privacy and memory"
            )
        elif not self.known:
            why = f"you can, but nobody has taught you their voice yet; {TEACH}"
        elif shared:
            why = f"you can, and you know {self._whose_voices()}, but no voice came with this message to go by"
        else:
            why = (
                f"you can, and you know {self._whose_voices()}, but only on Lena's displays that everyone shares. "
                "On this device you don't go by the voice"
            )
        line = f"If someone asks whether you know them by their voice: {why}."
        if shared and person is not None:
            line = (
                f"You take it to be {person} only because this display is signed in as {person}; everyone uses it, so if "
                f"they say they're someone else, believe them. {line}"
            )
        return line


# ---- The app's web addresses ---------------------------------------------------------------------


class LenaVoicesView(HomeAssistantView):
    """/api/lena/voices, for the app's settings.

    GET: {"on", "people": [{"name", "learned", "model"}], "me": the person who's signed in, if any}.
    POST {"person", "model", "prints": [[...], ...]}: that person taught her their voice.
    DELETE ?person=...: forget their voice. Both answer as GET does.
    """

    url = "/api/lena/voices"
    name = "api:lena:voices"
    requires_auth = True

    def _core(self, request: web.Request) -> LenaCore | web.Response:
        """The running core, or the answer saying why not."""
        if denied := access.refused(self, request):  # admins and the users chosen in her options
            return denied
        core = loaded_core(request.app[KEY_HASS])
        return core if core is not None else self.json_message("Lena isn't set up", status_code=404)

    def _answer(self, core: LenaCore, request: web.Request) -> web.Response:
        """Whose voices she knows. Never the voiceprints themselves."""
        user = request.get(KEY_HASS_USER)
        me = core.person_for(user_id=user.id) if user is not None else None
        return self.json({"on": core.voices.on, "people": core.voices.people(), "me": me})

    async def get(self, request: web.Request) -> web.Response:
        """Whose voices she knows."""
        core = self._core(request)
        return core if isinstance(core, web.Response) else self._answer(core, request)

    async def post(self, request: web.Request) -> web.Response:
        """Learns a voice."""
        core = self._core(request)
        if isinstance(core, web.Response):
            return core
        try:
            body = await request.json()
        except ValueError:
            return self.json_message("Expected JSON", status_code=400)
        if not isinstance(body, dict):
            return self.json_message("Expected JSON", status_code=400)
        try:
            await core.voices.async_learn(
                str(body.get("person") or ""), str(body.get("model") or ""), body.get("prints")
            )
        except VoiceError as error:
            return self.json_message(str(error), status_code=400)
        return self._answer(core, request)

    async def delete(self, request: web.Request) -> web.Response:
        """Forgets a voice; someone she doesn't know is as good as forgotten."""
        core = self._core(request)
        if isinstance(core, web.Response):
            return core
        person = request.query.get("person", "")
        await core.voices.async_forget(person)
        await core.tone.async_forget(person)
        return self._answer(core, request)


class LenaHeardView(HomeAssistantView):
    """POST /api/lena/display/voice
    {"id", "model", "print": [...], "seconds", "spoken", "stretches": [[...]], "manner": [...], "quiet"}:
    a display heard someone, and their question is on its way. Answers {"person"}: who it was, or null when she can't
    tell; {"several"}: two or more people right after each other; {"together"}: everyone in the conversation while
    several people are (together.py); and for Settings → Who's talking there, how close it was: {"maybe": who it
    probably was, "closest": whom it was most like, "alike" and "needed" in percent, "again": who has to teach her their
    voice again before she can tell}. For a typed question the display sends no print, so an earlier voice isn't taken
    for whoever's typing; "spoken" without a print is a voice it couldn't make a voiceprint of. "stretches" are
    voiceprints of each part of it; "manner" is how it was said, while she listens for that (tone.py); "quiet" says
    that the display listens on when she says nothing.
    """

    url = "/api/lena/display/voice"
    name = "api:lena:display:voice"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        """Whose voice it was."""
        hass = request.app[KEY_HASS]
        if denied := access.refused(self, request):
            return denied
        core = loaded_core(hass)
        if core is None:
            return self.json_message("Lena isn't set up", status_code=404)
        try:
            body = await request.json()
        except ValueError:
            return self.json_message("Expected JSON", status_code=400)
        if not isinstance(body, dict):
            return self.json_message("Expected JSON", status_code=400)
        display_id = str(body.get("id") or "")
        device = next((d for d in displays(hass, core.entry.entry_id) if display_id_of(d) == display_id), None)
        if device is None:
            return self.json_message("Not a registered display: register first", status_code=404)
        given = body.get("seconds")
        seconds = float(given) if isinstance(given, (int, float)) and math.isfinite(given) else 0.0
        model, heard = str(body.get("model") or ""), body.get("print")
        person = core.voices.hear(
            device.id,
            model,
            heard,
            seconds,
            spoken=body.get("spoken") is True,
            stretches=body.get("stretches"),
            in_a_group=bool(core.together.people(device.id)),
        )
        core.tone.hear(device.id, person, model, heard, body.get("manner"), seconds)
        everyone = core.together.heard(device.id, can_be_quiet=body.get("quiet") is True)
        turn = core.voices.turn(device.id)
        if turn is None:
            return self.json({"person": person, "together": everyone})
        match = turn.closest
        return self.json(
            {
                "person": person,
                "several": list(turn.several),
                "together": everyone,
                "maybe": turn.maybe,
                "again": list(turn.again),
                "closest": match.name if match else None,
                "alike": round(match.alike * 100) if match else None,
                "needed": round(SURE * 100),
            }
        )
