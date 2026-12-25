"""How someone sounds: tired, upset or happy, and not only the words. A hint for how she answers, nothing more.

Off until it's turned on (Configure > Privacy and memory), and it needs Recognize voices (speaker.py), because what
says something is how someone differs from how **they** usually sound: one person's cheerful is another's every day.
It works like this:

1. The display that hears someone already sends a voiceprint with the turn. It adds nine numbers for how it was said:
   how high and how lively the voice was, how fast, how much of it was voice and not breath (HowSaid.kt). No sound.
2. When she's sure whose voice it is, the turn goes into that person's **usual**: the average of all those numbers. She
   needs a few turns (READY) before she makes anything of it.
3. What's different this time is weighed (tone.json, made by tools/tone_model.py) into one of a few readings, or into
   nothing, which is what it is most of the time. A whisper needs no usual: there's hardly any voice in it.
4. Her prompt says so for that conversation, and her voice with feeling answers softly (tts.py).

She's wrong about it often enough (docs/development/Tone.md has the figures) that it only ever changes **how** she
says something. It decides nothing in the house, isn't remembered as something about a person, isn't told to anyone
else, and she doesn't bring it up herself except, once in a while, to ask whether everything's okay.

Someone's usual is as personal as a voiceprint: it's kept only in Home Assistant's own storage (lena.tone), and deleted
when their voice is forgotten, when this or Recognize voices is turned off and when Lena is removed. What she made of a
turn is never stored.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import json
import math
from pathlib import Path
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import CONF_TONE, DOMAIN
from .speaker import CONTINUES, TURN_LASTS, unit

if TYPE_CHECKING:
    from .core import LenaCore

WEIGHTS_FILE = Path(__file__).parent / "tone.json"

# What she makes of how something was said. Upset and happy sound alike (both are livelier); when she can't tell which
# of the two it is, it's STIRRED.
LOW = "low"
UPSET = "upset"
HAPPY = "happy"
STIRRED = "stirred"
WHISPER = "whisper"
SOFTLY = {LOW, UPSET}  # answered in her soft voice

READY = 6  # turns of someone she needs before she knows how they usually sound
STEADY = 50  # from here on each turn counts for one in this many, so their usual follows them slowly
ENOUGH_SECONDS = 1.0  # less speech than this says too little about how it was said
TURNS = 3  # how many turns of one conversation are weighed together
CLOSE = 1.0  # upset and happy this near each other can't be told apart
VOICED = 2  # which of the nine numbers says how much of it was voice
# A whisper has hardly any voice in it (VOICED), as much between 1000 and 3000 Hz as below, and syllables that still
# stand out. The first alone won't do: from across a real room, one normal sentence in ten has as little clear voice.
SYLLABLES, UNEVEN, BRIGHT = 4, 5, 6  # which of the nine numbers say so
BREATH, WHISPER_BRIGHT, WHISPER_SYLLABLES, WHISPER_UNEVEN = 0.07, 2.0, 2.5, 4.0
MANNERS = 9
ASK_AGAIN = timedelta(hours=4)  # she may ask someone whether they're okay this often

type Numbers = list[float]
type Manner = list[float | None]


@dataclass(frozen=True)
class Weights:
    """tone.json: what each difference from someone's usual says."""

    model: str  # the voice model whose voiceprints they're for (SpeakerModel.NAME)
    calm: list[str]
    feelings: dict[str, list[str]]
    limits: list[list[float]]  # after one turn, two and three: how sure she has to be of each feeling
    weights: dict[str, Numbers]

    def scores(self, different: Numbers) -> Numbers:
        """How much better each feeling explains the difference than being calm does (a logarithm)."""
        each = {
            way: math.fsum(w * d for w, d in zip(numbers, different, strict=False)) + numbers[-1]
            for way, numbers in self.weights.items()
        }

        def together(ways: list[str]) -> float:
            most = max(each[way] for way in ways)
            return most + math.log(math.fsum(math.exp(each[way] - most) for way in ways))

        return [together(ways) - together(self.calm) for ways in self.feelings.values()]

    def reading(self, different: Numbers, turns: int) -> str | None:
        """What someone who sounds this [different] from usual, over so many [turns], sounds like; None when nothing
        stands out.
        """
        scores = dict(zip(self.feelings, self.scores(different), strict=True))
        limits = dict(zip(self.feelings, self.limits[min(turns, len(self.limits)) - 1], strict=True))
        over = {feeling: score - limits[feeling] for feeling, score in scores.items()}
        most = max(over, key=lambda feeling: over[feeling])
        if over[most] <= 0:
            return None
        if most in (UPSET, HAPPY) and abs(scores[UPSET] - scores[HAPPY]) < CLOSE:
            return STIRRED
        return most


def load_weights() -> Weights:
    """Reads tone.json (call it in the executor; it's file I/O)."""
    found = json.loads(WEIGHTS_FILE.read_text(encoding="utf-8"))
    return Weights(found["model"], found["calm"], found["feelings"], found["limits"], found["weights"])


def manner(numbers: object) -> Manner | None:
    """The nine numbers a display sent for how something was said, checked; None when they aren't."""
    if not isinstance(numbers, Sequence) or isinstance(numbers, str) or len(numbers) != MANNERS:
        return None
    out: Manner = []
    for n in numbers:
        if n is not None and (isinstance(n, bool) or not isinstance(n, (int, float)) or not math.isfinite(n)):
            return None
        out.append(None if n is None else float(n))
    return out if out[VOICED] is not None else None


def whispered(said: Manner) -> bool:
    """Whether something was whispered."""
    voiced, bright, syllables, uneven = (said[i] for i in (VOICED, BRIGHT, SYLLABLES, UNEVEN))
    if voiced is None or bright is None or syllables is None or uneven is None:
        return False
    return voiced < BREATH and bright < WHISPER_BRIGHT and syllables >= WHISPER_SYLLABLES and uneven >= WHISPER_UNEVEN


@dataclass
class Usual:
    """How someone usually sounds: the average of their turns. A number that couldn't be told yet is None."""

    model: str
    turns: int = 0
    numbers: Manner = field(default_factory=list)

    def add(self, heard: Manner) -> None:
        """One more turn. Every one counts, whatever it sounded like: if something is always different (a cold, another
        microphone), it's how they sound now.
        """
        self.turns += 1
        share = 1 / min(self.turns, STEADY)
        if not self.numbers:
            self.numbers = list(heard)
            return
        self.numbers = [
            u if h is None else h if u is None else u + share * (h - u)
            for u, h in zip(self.numbers, heard, strict=True)
        ]

    def different(self, heard: Manner) -> Numbers:
        """How [heard] differs from it; what can't be told counts as usual."""
        return [0.0 if u is None or h is None else h - u for u, h in zip(self.numbers, heard, strict=True)]


@dataclass(frozen=True)
class Heard:
    """What she made of the last turns on one display."""

    person: str | None
    at: datetime
    reading: str | None
    learning: bool = False  # she doesn't know yet how this person usually sounds
    different: tuple[Numbers, ...] = ()  # the conversation's last turns, against this person's usual


def _store(hass: HomeAssistant) -> Store[dict[str, Any]]:
    """Where how people usually sound is kept: a file only Home Assistant itself may read."""
    return Store(hass, 1, f"{DOMAIN}.tone", private=True)


async def async_forget_all(hass: HomeAssistant) -> None:
    """Deletes how everyone usually sounds (Lena is being removed)."""
    await _store(hass).async_remove()


class Tone:
    """How the people whose voices she knows usually sound, and how someone sounded just now on each display."""

    def __init__(self, hass: HomeAssistant, core: LenaCore) -> None:
        """Knows nothing until async_start."""
        self.hass = hass
        self.core = core
        self.usual: dict[str, Usual] = {}
        self._weights: Weights | None = None
        self._heard: dict[str, Heard] = {}  # by device id
        self._told: dict[str, str] = {}  # conversation -> what her prompt says about it
        self._asked: dict[str, datetime] = {}  # when she last might have asked someone how they are
        self._store = _store(hass)

    async def async_start(self) -> None:
        """Loads how people usually sound. Off, there's nothing to know: what was kept is deleted, and so is that of
        someone whose voice she no longer knows.
        """
        saved = await self._store.async_load() or {}
        if not self.on:
            if saved:
                await self._store.async_remove()
            return
        self._weights = await self.hass.async_add_executor_job(load_weights)
        self.usual = {
            person: Usual(u["model"], u["turns"], u["numbers"])
            for person, u in (saved.get("usual") or {}).items()
            if person in self.core.voices.known
        }

    @property
    def on(self) -> bool:
        """Whether she listens to how something is said (Configure > Privacy and memory > Hear how people sound)."""
        return bool(self.core.opt(CONF_TONE)) and self.core.voices.on

    @property
    def listening(self) -> bool:
        """Whether displays should say how something was said: it's on, and there's a voice she knows."""
        return self.on and self.core.voices.listening

    @callback
    def _save(self) -> None:
        """Keeps how people usually sound. Right away and not with a delay as elsewhere: a save still waiting when
        this is turned off would bring back what turning it off deletes.
        """
        self.core.entry.async_create_task(self.hass, self._store.async_save(self._data()), "lena_tone")

    def _data(self) -> dict[str, Any]:
        """What's kept."""
        return {"usual": {p: {"model": u.model, "turns": u.turns, "numbers": u.numbers} for p, u in self.usual.items()}}

    async def async_forget(self, person: str) -> None:
        """Their voice was forgotten, so how they usually sound is too."""
        self.usual.pop(person, None)
        self._asked.pop(person, None)
        self._heard = {device: heard for device, heard in self._heard.items() if heard.person != person}
        if self.usual:
            await self._store.async_save(self._data())
        else:
            await self._store.async_remove()

    # ---- Hearing it ------------------------------------------------------------------------------

    @callback
    def hear(self, device_id: str, person: str | None, model: str, heard: object, how: object, seconds: float) -> None:
        """A display heard a turn: [person] whose voice it was (None: not sure), its voiceprint [heard] and [how] it was
        said. A turn without them (typed, or too short) leaves nothing for her to go by.
        """
        now = dt_util.utcnow()
        last = self._heard.pop(device_id, None)
        voice, said = unit(heard), manner(how)
        if not self.listening or self._weights is None or voice is None or said is None or seconds < ENOUGH_SECONDS:
            return
        if whispered(said):
            self._heard[device_id] = Heard(person, now, WHISPER)  # not how they usually sound, so it isn't learned
            return
        if person is None or model != self._weights.model:
            self._heard[device_id] = Heard(person, now, None)
            return
        usual = self.usual.get(person)
        if usual is None or usual.model != model:
            usual = self.usual[person] = Usual(model)
        numbers: Manner = [*voice, *said]
        reading: str | None = None
        different: tuple[Numbers, ...] = ()
        learning = usual.turns < READY
        if not learning:
            going_on = last is not None and last.person == person and now - last.at <= CONTINUES
            before = last.different if last is not None and going_on else ()
            different = (*before, usual.different(numbers))[-TURNS:]
            together = [math.fsum(column) / len(different) for column in zip(*different, strict=True)]
            reading = self._weights.reading(together, len(different))
        if not self.core.games.game_on(device_id):  # nobody shouts "giraffe!" the way they usually talk
            usual.add(numbers)
            self._save()
        self._heard[device_id] = Heard(person, now, reading, learning, different)

    def _now(self, device_id: str | None) -> Heard | None:
        """What she made of the question a display just asked, or None when she had nothing to go by."""
        heard = self._heard.get(device_id or "")
        return heard if heard is not None and dt_util.utcnow() - heard.at <= TURN_LASTS else None

    def reading(self, device_id: str | None) -> str | None:
        """How whoever is talking on a display sounds, when it stands out."""
        heard = self._now(device_id)
        return heard.reading if heard is not None else None

    # ---- What she does with it -------------------------------------------------------------------

    def softly(self, device_id: str | None) -> bool:
        """Whether her voice answers softly there."""
        return self.reading(device_id) in SOFTLY

    def hushed(self, device_id: str | None) -> bool:
        """Whether her voice answers as quietly as in a bedroom at night: they whispered."""
        return self.reading(device_id) == WHISPER

    @callback
    def changed(self, conversation_id: str, device_id: str | None, several: bool = False) -> bool:
        """Whether her prompt says something else about how they sound than is so now. Home Assistant writes her prompt
        once per conversation, so then it has to be written again. Nothing to say is the same as nothing said, and
        with [several] people talking it never says anything about it (lines).
        """
        now = "" if several else self.reading(device_id) or ""
        if now == self._told.pop(conversation_id, ""):
            if now:
                self._told[conversation_id] = now
            return False
        if now:
            self._told[conversation_id] = now
            while len(self._told) > 50:  # conversations Home Assistant has long forgotten
                del self._told[next(iter(self._told))]
        return True

    @callback
    def lines(self, device_id: str | None, several: bool = False) -> str:
        """Her context lines about how whoever she's talking with sounds; "" while this is off. With [several] people
        talking (together.py) her prompt is for all of them and isn't written again for each turn, so it doesn't say
        how one of them sounded; her voice still goes along with it.
        """
        if not self.on or not self.core.hub.shared(device_id):
            return ""
        if several:
            return (
                "You can't tell from their voices how each of them feels, so don't tell anyone that they sound tired, or "
                "like anything else: go by the words. If one of them asks how they sound, say that with several people "
                "talking you can't tell."
            )
        heard = self._now(device_id)
        if heard is None or heard.reading is None:
            if heard is None or heard.person is None:
                hears, say = "You can't tell from their voice how they feel", "that takes a voice you recognize"
            elif heard.learning:
                hears, say = "You can't tell yet from their voice how they feel", "you're still learning how they sound"
            else:
                hears = "You hear nothing special in their voice: they sound the way they always do"
                say = "they sound like they always do to you, and you don't catch everything"
            return (
                f"{hears}. So don't tell them they sound tired, or like they've had a long day, or like anything else, even "
                "when their words say so: go by the words. If they ask how they sound, or whether you can hear how they "
                f"feel, tell them that: {say}."
            )
        if heard.reading == WHISPER:
            return (
                "They whispered. Someone may be asleep, or it isn't for everyone's ears: answer in as few and as quiet "
                "words as you can, without mentioning it."
            )
        return f"{SOUNDS[heard.reading]} {HINT}{self._may_ask(heard)}"

    def _may_ask(self, heard: Heard) -> str:
        """Whether she may ask how they are: only when they sound low or upset, and once in a few hours."""
        if heard.reading not in SOFTLY or heard.person is None:
            return ""
        now = dt_util.utcnow()
        asked = self._asked.get(heard.person)
        if asked is not None and TURN_LASTS < now - asked < ASK_AGAIN:
            return " Don't ask how they are: you had the chance earlier."
        if asked is None or now - asked >= ASK_AGAIN:
            self._asked[heard.person] = now
        return " If their words fit it too, you may ask once, lightly, whether everything's okay."


SOUNDS = {
    LOW: "They sound flatter and quieter than they usually do, as people do when they're tired or down.",
    UPSET: "They sound more strained than they usually do, as people do when they're upset, worried or annoyed.",
    HAPPY: "They sound brighter than they usually do, as people do when they're happy or excited.",
    STIRRED: "They sound livelier than they usually do. That can be excitement or annoyance: go by their words.",
}
HINT = (
    "It's only a hint and often wrong: what they say counts for more. You're entirely yourself, and do what they ask as "
    "always; just answer the way you'd answer a friend who sounds like that. Don't mention how they sound, unless they "
    "ask: then say what you hear, and that you can be wrong."
)
