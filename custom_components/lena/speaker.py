"""Who's talking: the people whose voices she knows, and whose voice a display just heard.

Off until it's turned on (Configure > Privacy and memory), and then only for people who taught her their voice
themselves in the Lena app (Settings > Who's talking). It works like this:

1. The display that hears someone turns the sound into a **voiceprint** itself: a few hundred numbers that say
   what a voice is like, not what was said. The sound isn't sent here for it, or kept anywhere.
2. It sends the voiceprint with the turn (POST /api/lena/display/voice), just before the question goes to her.
3. Here it's compared with the voiceprints of the people she knows, and the answer is a name or "not sure".

Being wrong is worse than not knowing: a name is only given when one person is clearly the closest, and a
turn too short to tell ("yes", "stop") carries on with whoever was just talking on that display. When she isn't
sure she's told so, and doesn't guess.

**It isn't proof of who someone is.** A recording or a sibling can sound like them, so nothing is allowed because of
a voice: Home Assistant's permissions stay those of the signed-in user, and what opens the house is asked about
as always (brain.HOUSE_REMINDER). Everything in the house she'd do for anyone, she still does for anyone.

A voiceprint is personal: they're kept only in Home Assistant's own storage (lena.voices), aren't in diagnostics
or in anything her model reads, and are deleted when someone is forgotten, when the setting is turned off and
when Lena is removed.
"""

from collections.abc import Sequence
from dataclasses import dataclass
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
# Measured with the app's model on 73 people (docs/development/Voices.md says how, and with what results).
SURE = 0.45  # at least this like someone, to be them
MARGIN = 0.10  # and this much more like them than like anyone else she knows
STILL = 0.35  # enough to carry on with whoever was just talking, when nobody else is closer
TOO_SHORT_SECONDS = 0.6  # less than this says nothing about whose voice it is

# A turn this soon after the last one on the same display belongs to the same conversation.
CONTINUES = timedelta(seconds=90)
# How long a turn's answer is used for: her model can take a minute or more, with tools, to finish it.
TURN_LASTS = timedelta(minutes=5)

# Teaching her a voice: this many sentences, each clearly the same person as the others.
MIN_PRINTS = 3
MAX_PRINTS = 12
SAME_PERSON = 0.30  # each sentence at least this like the rest, or somebody else was talking too
SOMEONE_ELSES = 0.70  # this like a voice she knows by another name: it's most likely that person
PRINT_SIZES = range(64, 1025)  # how many numbers a voiceprint has, whatever the model
MAX_MODEL = 64

type Print = list[float]


# How someone teaches her their voice, for her to pass on.
TEACH = "they can teach you theirs in the Lena app, under Settings, Who's talking, by reading six sentences aloud"


class VoiceError(ValueError):
    """Why she couldn't learn a voice, in words for whoever is teaching her."""


@dataclass(frozen=True)
class Turn:
    """Whose voice a display heard last: a name, or None when she couldn't tell."""

    person: str | None
    at: datetime
    before: str | None = None  # who else was talking there earlier in the same conversation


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


def whose(heard: Print, known: dict[str, Print], seconds: float, talking: str | None = None) -> str | None:
    """Whose voice was heard among those [known], or None when it isn't clear. [seconds] is how much was said,
    [talking] who was just talking on that display.
    """
    if seconds < TOO_SHORT_SECONDS:
        return talking
    closest = sorted(((alike(heard, voice), name) for name, voice in known.items()), reverse=True)
    if not closest:
        return None
    best, name = closest[0]
    next_best = closest[1][0] if len(closest) > 1 else 0.0
    if best >= SURE and best - next_best >= MARGIN:
        return name
    # Whoever was just talking, still the closest: a cough or the TV behind them doesn't make them a stranger.
    return name if name == talking and best >= STILL else None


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
        # {person: {"model", "prints", "learned"}}
        self.known: dict[str, dict[str, Any]] = {}
        self._middles: dict[str, Print] = {}
        self._turns: dict[str, Turn] = {}
        self._asked: dict[str, tuple[str | None, str]] = {}  # conversation -> who's talking in it, as her prompt says
        self._store = _store(hass)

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

    @property
    def on(self) -> bool:
        """Whether she may tell people apart by voice (Configure > Privacy and memory > Recognize voices)."""
        return bool(self.core.opt(CONF_VOICES))

    @property
    def listening(self) -> bool:
        """Whether displays should send voiceprints: it's on, and there's someone to recognize."""
        return self.on and bool(self.known)

    def _reckon(self) -> None:
        """Works out each person's middle voiceprint again."""
        self._middles = {name: voice for name, k in self.known.items() if (voice := middle(k["prints"])) is not None}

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
        await self._store.async_save({"known": self.known})

    async def async_forget(self, person: str) -> bool:
        """Deletes [person]'s voiceprints. False when she didn't have any."""
        if self.known.pop(person, None) is None:
            return False
        self._reckon()
        self._turns = {d: t for d, t in self._turns.items() if person not in (t.person, t.before)}
        if self.known:
            await self._store.async_save({"known": self.known})
        else:
            await self._store.async_remove()
        return True

    def people(self) -> list[dict[str, Any]]:
        """Everyone in the household who could teach her their voice, and since when she knows it (None when
        she doesn't); then anyone she knows who isn't in the household any more, so they can still be forgotten.
        """
        names = list(dict.fromkeys([*self.core.names(), *self.known]))
        return [{"name": n, "learned": self.known.get(n, {}).get("learned")} for n in names]

    # ---- Who's talking ---------------------------------------------------------------------------

    @callback
    def hear(self, device_id: str, model: str, heard: object, seconds: float, spoken: bool = False) -> str | None:
        """A display heard someone: whose voice it was, or None when she can't tell (or nothing was heard, for a
        question that was typed). Remembered for the question that comes with it. [spoken] when it was said aloud,
        also when no voiceprint came of it: that's a voice she couldn't tell, not a typed question.
        """
        now = dt_util.utcnow()
        last = self._turns.pop(device_id, None)
        voice = unit(heard)
        if not self.listening or (voice is None and not spoken):
            return None
        going_on = last if last is not None and now - last.at <= CONTINUES else None
        person = None
        if voice is not None:
            person = whose(voice, self._those_of(model), seconds, going_on.person if going_on else None)
        before = None
        if going_on is not None:
            before = going_on.person if going_on.person not in (None, person) else going_on.before
        self._turns[device_id] = Turn(person, now, before if before != person else None)
        return person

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
        now = (person, self._without_a_voice(device_id, person) if turn is None else "heard")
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
        else:
            line = (
                f"You can tell people apart by their voice and know {self._whose_voices()}, but this time you couldn't "
                "tell whose it is: it may be one of them who said too little or stood too far away, or a guest. Don't "
                "guess who it is or call them by a name. Ask who's talking only if what they want depends on it. If they "
                "ask whether you know their voice, say you couldn't tell this time, and that a longer sentence closer by "
                f"helps; only if you've never learned it, {TEACH}."
            )
        if turn.before is not None:
            line += f" A moment ago you were talking with {turn.before} here."
        return line

    def _whose_voices(self) -> str:
        """The voices she knows, in words: "the voices of Alex and Sam"."""
        names = list(self.known)
        together = " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)
        return f"the voice{'s' if len(names) > 1 else ''} of {together}"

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

    GET: {"on", "people": [{"name", "learned"}], "me": the person who's signed in, if any}.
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
        await core.voices.async_forget(request.query.get("person", ""))
        return self._answer(core, request)


class LenaHeardView(HomeAssistantView):
    """POST /api/lena/display/voice {"id", "model", "print": [...], "seconds", "spoken"}: a display heard someone, and
    their question is on its way. Answers {"person"}: who it was, or null when she can't tell. For a typed question
    the display sends no print, so an earlier voice isn't taken for whoever's typing; "spoken" without a print is a
    voice it couldn't make a voiceprint of.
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
        seconds = body.get("seconds")
        person = core.voices.hear(
            device.id,
            str(body.get("model") or ""),
            body.get("print"),
            float(seconds) if isinstance(seconds, (int, float)) and math.isfinite(seconds) else 0.0,
            spoken=body.get("spoken") is True,
        )
        return self.json({"person": person})
