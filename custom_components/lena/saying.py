"""Her answer spoken on a speaker elsewhere while she's still writing it.

A media player plays one address from start to end, so a display that speaks through one (the Lena app's "Where she
speaks") used to wait until all of her answer was written and made into sound. Here the sentences come in one by one
(POST /api/lena/say), are spoken by the display's own text-to-speech engine one after the other, and come out as one
sound that's still growing while the speaker plays it. Home Assistant serves that sound itself (tts_proxy), as it does
for its own assistants.
"""

import asyncio
from collections.abc import AsyncGenerator
import time
from typing import Any

from aiohttp import web
from homeassistant.components import tts
from homeassistant.components.tts import TextToSpeechCommonOption
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.http import KEY_HASS, HomeAssistantView
from homeassistant.util.hass_dict import HassKey

from . import access
from .runtime import loaded_core

WIDTH = 2  # bytes in a sample
BREATH = 0.15  # seconds between two sentences
AHEAD = 1.0  # the next sentence isn't there with this much left to play: silence, or the speaker takes it for the end
FILL = 0.1  # that much silence at a time
FORGOTTEN = 60  # seconds without a word from the display: it's gone, so this is the end
LONGEST_HEADER = 4096
MOST = 1000  # sentences

SAYING: HassKey[dict[str, Saying]] = HassKey("lena_saying")


class Saying:
    """One answer: its sentences, and the sound they become."""

    def __init__(self, hass: HomeAssistant, engine: str, language: str | None, options: dict[str, Any]) -> None:
        """With this [engine], in its [language] and with its own [options] (the voice, how to say it)."""
        self._hass = hass
        self._engine = engine
        self._language = language
        self._options = options
        self._coming: asyncio.Queue[str | None] = asyncio.Queue()
        self._starts: list[asyncio.Future[int | None]] = []  # where each sentence starts; None when it never does
        self._over = False
        self._rate = 0
        self._made = 0  # samples so far
        self._stream = tts.async_create_audio_stream(hass, {TextToSpeechCommonOption.PREFERRED_FORMAT: "wav"})
        self.token = self._stream.token
        self.path = self._stream.url

    async def begin(self, piece: str) -> None:
        """Says the first [piece], and offers the sound once there is some; raises when the engine can't."""
        self._starts.append(self._hass.loop.create_future())
        sound = self._spoken(piece)
        first = await anext(sound, b"")  # which also tells the rate
        self._stream.async_set_audio_stream(tts.PcmFormat(self._rate, WIDTH, 1), self._sound(first, sound))

    async def add(self, piece: str) -> int | None:
        """Says a [piece] after the ones before it. Returns where in the sound it starts, in milliseconds, once that's
        known, or None when she won't get to it.
        """
        if self._over:
            return None
        start: asyncio.Future[int | None] = self._hass.loop.create_future()
        self._starts.append(start)
        self._coming.put_nowait(piece)
        return await asyncio.shield(start)

    @callback
    def end(self) -> None:
        """That was all of it."""
        self._coming.put_nowait(None)

    async def _sound(self, first: bytes, rest: AsyncGenerator[bytes]) -> AsyncGenerator[bytes]:
        """All of it, one sentence after the other."""
        began = time.monotonic()
        try:
            self._starts[0].set_result(0)
            yield self._count(first)
            async for samples in rest:
                yield self._count(samples)
            for start in range(1, MOST):
                waiting = time.monotonic()
                while self._coming.empty() and time.monotonic() - waiting < FORGOTTEN:
                    if self._made / self._rate - (time.monotonic() - began) < AHEAD:
                        yield self._silence(FILL)
                    await asyncio.sleep(FILL / 2)
                if self._coming.empty() or (piece := self._coming.get_nowait()) is None:
                    return
                spoken = self._spoken(piece)
                samples = await anext(spoken, b"")  # an engine may make nothing of a piece like "…"
                yield self._silence(BREATH)
                self._starts[start].set_result(self._made * 1000 // self._rate)
                yield self._count(samples)
                async for samples in spoken:
                    yield self._count(samples)
        finally:
            self._over = True
            self._hass.data.get(SAYING, {}).pop(self.token, None)
            for known in self._starts:
                if not known.done():
                    known.set_result(None)

    async def _spoken(self, piece: str) -> AsyncGenerator[bytes]:
        """One sentence as plain samples, all of them at the rate of the first."""
        options: dict[str, Any] = {
            **self._options,
            TextToSpeechCommonOption.PREFERRED_FORMAT: "wav",
            TextToSpeechCommonOption.PREFERRED_SAMPLE_CHANNELS: 1,
            TextToSpeechCommonOption.PREFERRED_SAMPLE_BYTES: WIDTH,
        }
        if self._rate:
            options[TextToSpeechCommonOption.PREFERRED_SAMPLE_RATE] = self._rate
        stream = tts.async_create_stream(self._hass, self._engine, self._language, options)
        stream.async_set_message(piece)
        begun = b""
        started = False
        odd = b""  # half a sample at the end of a chunk belongs to the next
        async for chunk in stream.async_stream_result():
            if not started:
                begun += chunk
                if (found := samples_from(begun)) is None:
                    if len(begun) > LONGEST_HEADER:
                        break
                    continue
                rate, at = found
                self._rate = self._rate or rate
                chunk = begun[at:]
                started = True
            chunk = odd + chunk
            whole = len(chunk) // WIDTH * WIDTH
            odd = chunk[whole:]
            if whole:
                yield chunk[:whole]
        if not started:
            raise HomeAssistantError(f"{self._engine} gave no sound that can be played")

    def _count(self, samples: bytes) -> bytes:
        self._made += len(samples) // WIDTH
        return samples

    def _silence(self, seconds: float) -> bytes:
        return self._count(bytes(int(seconds * self._rate) * WIDTH))


def samples_from(wav: bytes) -> tuple[int, int] | None:
    """The rate of a WAV sound and where its samples begin, from how it [wav] starts; None while that isn't all there."""
    if wav[:4] != b"RIFF" or wav[8:12] != b"WAVE":
        return None
    rate, at = 0, 12
    while at + 8 <= len(wav):
        name, size = wav[at : at + 4], int.from_bytes(wav[at + 4 : at + 8], "little")
        if name == b"data":
            return (rate, at + 8) if rate else None
        if name == b"fmt ":
            rate = int.from_bytes(wav[at + 12 : at + 16], "little")
        at += 8 + size + size % 2
    return None


class LenaSayView(HomeAssistantView):
    """POST /api/lena/say: her answer for a speaker elsewhere, sentence by sentence.

    {"engine", "language", "options", "piece"} starts one, and answers {"id", "path"} once it begins to sound: the
    address the speaker can play. {"id", "piece"} adds a sentence, and answers {"at"}: where in the sound it starts, in
    milliseconds. {"id", "end": true} says that was all. For admins and the users chosen in
    her options.
    """

    url = "/api/lena/say"
    name = "api:lena:say"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        """Starts an answer, adds to it or ends it."""
        hass = request.app[KEY_HASS]
        if denied := access.refused(self, request):  # admins and the users chosen in her options
            return denied
        if loaded_core(hass) is None:
            return self.json_message("Lena isn't set up", status_code=404)
        try:
            body = await request.json()
        except ValueError:
            return self.json_message("Expected JSON", status_code=400)
        if not isinstance(body, dict):
            return self.json_message("Expected JSON", status_code=400)
        going = hass.data.setdefault(SAYING, {})
        piece = str(body.get("piece") or "").strip()
        if token := body.get("id"):
            if (saying := going.get(str(token))) is None:
                return self.json_message("That answer is over", status_code=410)
            if body.get("end"):
                saying.end()
                return self.json({})
            if not piece:
                return self.json_message("piece is missing", status_code=400)
            if (at := await saying.add(piece)) is None:
                return self.json_message("That answer is over", status_code=410)
            return self.json({"at": at})
        engine, options = str(body.get("engine") or ""), body.get("options")
        if not piece or not engine:
            return self.json_message("engine and piece are needed", status_code=400)
        try:
            saying = Saying(hass, engine, body.get("language") or None, options if isinstance(options, dict) else {})
            await saying.begin(piece)
        except HomeAssistantError as error:
            return self.json_message(str(error) or "The text-to-speech engine failed", status_code=502)
        going[saying.token] = saying
        return self.json({"id": saying.token, "path": saying.path})
