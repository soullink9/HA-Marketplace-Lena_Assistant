"""Her voice with feeling, the part that decides: how she sounds right now, and which sounds she may make.

The voice itself is tts.py; it's off until an expressive text-to-speech engine is chosen (Configure → Her voice with
feeling). Her character and her words never change with any of this, only how they sound.
"""

import asyncio
from collections.abc import AsyncGenerator
import re

from . import brain

# How she can sound. The engine has a voice for each: her usual one, and the same name with one of these after it
# ("lena", "lena-bright"...). One it doesn't have sounds like her usual self.
USUAL = "usual"
BRIGHT = "bright"
SOFT = "soft"
SLEEPY = "sleepy"
NIGHT = "night"  # in a bedroom at night, beside someone who may be asleep
VARIANTS = (BRIGHT, SOFT, SLEEPY, NIGHT)
# Said with the everyday voice instead: nothing to wait for and no feeling, for what has to be plain (a smoke alarm).
PLAIN = "plain"

_MOMENTS = {
    "Amused": BRIGHT,
    "Delighted": BRIGHT,
    "Proud": BRIGHT,
    "Touched": SOFT,
    "Worried": SOFT,
}
_ENERGIES = {"Groggy": SLEEPY, "Drained": SLEEPY}
_MOODS = {"Cheerful": BRIGHT, "Playful": BRIGHT, "Wistful": SOFT, "Uneasy": SOFT, "Fond": SOFT}


def sounds_like(feelings: brain.Feelings, *, quiet: bool, softly: bool) -> str:
    """How she sounds, feeling as she does. [quiet] (a bedroom at night) comes first, then [softly] (someone's having
    a bad day), what just happened, how awake she is, and last her mood. Feelings of your own in feelings.yaml, which
    aren't known here, sound like her usual self.
    """
    if quiet:
        return NIGHT
    if softly:
        return SOFT
    return _MOMENTS.get(feelings.moment) or _ENERGIES.get(feelings.energy) or _MOODS.get(feelings.mood) or USUAL


def pick_voice(voices: list[str], feeling: str) -> str | None:
    """Which of an engine's [voices] says it with this [feeling]: her voice is the one that has the most variants
    beside it, and without the wanted variant it's her usual one. None, the engine's own default, when no voice has any.
    """
    known = set(voices)

    def variants(name: str) -> int:
        return sum(f"{name}-{variant}" in known for variant in VARIANTS)

    hers = max(sorted(known), key=variants, default=None)
    if hers is None or variants(hers) == 0:
        return None
    wanted = f"{hers}-{feeling}"
    return wanted if wanted in known else hers


# The sounds she can make between words, written into her answer the way the engine reads them. They're only asked
# for when the voice that will say it can make them (tts.may_use_sounds), and taken out for one that can't.
SOUNDS = ("laugh", "chuckle", "sigh", "gasp", "groan")
SOUNDS_LINE = (
    "Your voice can make a few sounds. When one really comes over you, write it in square brackets where it happens: "
    + ", ".join(f"[{sound}]" for sound in SOUNDS[:-1])
    + f" or [{SOUNDS[-1]}]. Most replies have none, and never more than one. No other sounds, and no stage directions."
)
_SOUND = re.compile(rf"\[(?:{'|'.join(SOUNDS)})\][ \t]*", re.IGNORECASE)
_LONGEST_SOUND = max(len(sound) for sound in SOUNDS) + 2


def without_sounds(text: str) -> str:
    """[text] without the sounds written in it."""
    return _SOUND.sub("", text)


async def stream_without_sounds(pieces: AsyncGenerator[str]) -> AsyncGenerator[str]:
    """The same for text that's still being written, where a sound can arrive cut in two."""
    held = ""
    async for piece in pieces:
        held = without_sounds(held + piece)
        start = held.rfind("[")
        if start < 0 or "]" in held[start:] or len(held) - start >= _LONGEST_SOUND:
            start = len(held)
        if start:
            yield held[:start]
        held = held[start:]
    if held:
        yield held


_SENTENCE = re.compile(r"[.!?…][\"'”’)]*\s|\n")


class Written:
    """What she's about to say, as it's being written: kept from the start, so another voice can still say all of it
    when the first one doesn't start.
    """

    def __init__(self, source: AsyncGenerator[str]) -> None:
        """Reads from [source] once fill() runs."""
        self._source = source
        self._more = asyncio.Event()
        self.text = ""
        self.finished = False

    async def fill(self) -> None:
        """Takes in what's written until all of it is there."""
        try:
            async for piece in self._source:
                self.text += piece
                self._tell()
        finally:
            self.finished = True
            self._tell()

    def _tell(self) -> None:
        """Wakes whoever waits for more."""
        self._more.set()
        self._more = asyncio.Event()

    async def read(self) -> AsyncGenerator[str]:
        """All of it from the start, as it comes. Can be read more than once."""
        at = 0
        while True:
            if at < len(self.text):
                piece, at = self.text[at:], len(self.text)
                yield piece
            elif self.finished:
                return
            else:
                await self._more.wait()

    async def until_sentence(self) -> None:
        """Waits until there's a whole sentence to say."""
        while not self.finished and _SENTENCE.search(self.text) is None:
            await self._more.wait()

    async def until_finished(self) -> None:
        """Waits until all of it is written."""
        while not self.finished:
            await self._more.wait()
