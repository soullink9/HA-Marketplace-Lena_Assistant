"""Her answer on a speaker elsewhere, spoken while she's still writing it (saying.py)."""

from collections.abc import AsyncGenerator
import struct
from typing import Any
from unittest.mock import patch

from homeassistant.components import tts
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.setup import async_setup_component
import pytest

from custom_components.lena import saying

from .test_lena import setup_with_assist

RATE = 1000
LOUD = 7  # what a letter sounds like, or anything but silence


def wav(samples: bytes, extra: bytes = b"") -> bytes:
    """A WAV sound, with another part before its samples if wanted."""
    fmt = b"fmt " + struct.pack("<IHHIIHH", 16, 1, 1, RATE, RATE * 2, 2, 16)
    return b"RIFF\xff\xff\xff\xffWAVE" + fmt + extra + b"data\xff\xff\xff\xff" + samples


class Engine(tts.TextToSpeechEntity):
    """A tenth of a second for each letter."""

    _attr_name = "Piper"
    _attr_supported_languages = ["en"]
    _attr_default_language = "en"
    _attr_supported_options = [
        "voice",
        "preferred_format",
        "preferred_sample_rate",
        "preferred_sample_channels",
        "preferred_sample_bytes",
    ]

    def __init__(self) -> None:
        self.asked: list[tuple[str, dict[str, Any]]] = []
        self.gives: bytes | None = None  # instead of its sound

    async def async_stream_tts_audio(self, request: tts.TTSAudioRequest) -> tts.TTSAudioResponse:
        text = "".join([piece async for piece in request.message_gen])
        self.asked.append((text, dict(request.options)))
        if text == "Broken.":
            raise HomeAssistantError("out of memory")
        spoken = "" if text == "…" else text  # nothing to say in that one
        whole = self.gives or wav(struct.pack("<h", LOUD) * (len(spoken) * RATE // 10), b"LIST\x03\x00\x00\x00abc\x00")

        async def sound() -> AsyncGenerator[bytes]:
            for at in range(0, len(whole), 33):  # never where a sample or the header ends
                yield whole[at : at + 33]

        return tts.TTSAudioResponse("wav", sound())


@pytest.fixture
async def engine(hass: HomeAssistant) -> Engine:
    """Lena, and an engine to speak with."""
    assert await async_setup_component(hass, "tts", {})
    piper = Engine()
    await hass.data[tts.DATA_COMPONENT].async_add_entities([piper])
    await setup_with_assist(hass)
    return piper


def silent_parts(samples: bytes) -> list[tuple[bool, int]]:
    """What's silence and what isn't, and for how many milliseconds."""
    parts: list[tuple[bool, int]] = []
    for (sample,) in struct.iter_unpack("<h", samples):
        silent = sample == 0
        if parts and parts[-1][0] == silent:
            parts[-1] = (silent, parts[-1][1] + 1)
        else:
            parts.append((silent, 1))
    return parts


async def test_sentence_by_sentence(hass: HomeAssistant, engine: Engine, hass_client: Any) -> None:
    """The sound can be played from the first sentence on, and holds the rest as it comes."""
    client = await hass_client()
    options = {"voice": "amy"}
    answer = await client.post(
        "/api/lena/say",
        json={"engine": "tts.piper", "language": "en", "options": options, "piece": "Good morning, you."},
    )
    assert answer.status == 200, await answer.text()
    begun = await answer.json()
    speaker = await hass_client()
    playing = await speaker.get(begun["path"])
    assert playing.headers["Content-Type"] in ("audio/wav", "audio/x-wav")
    head = await playing.content.readexactly(44 + 2 * 1800)  # there while the next one isn't even written
    assert saying.samples_from(head) == (RATE, 44)

    added = {"id": begun["id"], "piece": "It rains."}
    at = (await (await client.post("/api/lena/say", json=added)).json())["at"]
    assert (await client.post("/api/lena/say", json={"id": begun["id"], "end": True})).status == 200
    samples = head[44:] + await playing.content.read()
    parts = silent_parts(samples)
    assert [length for silent, length in parts if not silent] == [1800, 900]
    assert at == 1800 + parts[1][1] >= 1800 + 150
    assert [text for text, _ in engine.asked] == ["Good morning, you.", "It rains."]
    assert all(options["voice"] == "amy" for _, options in engine.asked)
    assert engine.asked[1][1]["preferred_sample_rate"] == RATE
    late = await client.post("/api/lena/say", json=added)
    assert late.status == 410


async def test_waiting_for_the_next_sentence(hass: HomeAssistant, engine: Engine) -> None:
    """She writes slower than she speaks: the speaker gets silence, not an end, until the display is gone."""
    say = saying.Saying(hass, "tts.piper", None, {})
    with patch.object(saying, "FORGOTTEN", 0.6):
        await say.begin("Hm.")
        stream = tts.async_get_stream(hass, say.token)
        assert stream is not None
        sound = b"".join([chunk async for chunk in stream.async_stream_result()])
    (_, spoken), (silent, waited) = silent_parts(sound[44:])
    assert (spoken, silent) == (300, True)
    assert waited >= 1000
    assert await say.add("Too late.") is None


async def test_a_piece_without_a_sound(hass: HomeAssistant, engine: Engine) -> None:
    """An engine that makes nothing of a piece ("…") doesn't cut off what comes after it."""
    for first, second in (("Hm.", "…"), ("…", "Hm.")):
        say = saying.Saying(hass, "tts.piper", None, {})
        await say.begin(first)
        stream = tts.async_get_stream(hass, say.token)
        assert stream is not None
        assert await say.add(second) is not None
        assert await say.add("And yes.") is not None
        say.end()
        sound = b"".join([chunk async for chunk in stream.async_stream_result()])
        assert [length for silent, length in silent_parts(sound[44:]) if not silent] == [300, 800]


async def test_an_engine_that_fails(hass: HomeAssistant, engine: Engine, hass_client: Any) -> None:
    """The display is told, so it can say the rest itself."""
    client = await hass_client()
    start = {"engine": "tts.piper", "piece": "Broken."}
    assert (await client.post("/api/lena/say", json=start)).status == 502
    assert (await client.post("/api/lena/say", json={**start, "engine": "tts.gone"})).status == 502
    begun = await (await client.post("/api/lena/say", json={**start, "piece": "Fine."})).json()
    failed = await client.post("/api/lena/say", json={"id": begun["id"], "piece": "Broken."})
    assert failed.status == 410
    for sound in (b"nothing like it", wav(b"")[:36] + bytes(saying.LONGEST_HEADER * 2)):
        engine.gives = sound
        assert (await client.post("/api/lena/say", json={**start, "piece": f"Odd {len(sound)}."})).status == 502


async def test_what_the_address_takes(hass: HomeAssistant, engine: Engine, hass_client: Any) -> None:
    """Anything else is refused with a reason."""
    client = await hass_client()
    assert (await client.post("/api/lena/say", data="{")).status == 400
    assert (await client.post("/api/lena/say", json=["Hello."])).status == 400
    assert (await client.post("/api/lena/say", json={"engine": "tts.piper"})).status == 400
    assert (await client.post("/api/lena/say", json={"piece": "Hello."})).status == 400
    assert (await client.post("/api/lena/say", json={"id": "gone", "piece": "Hello."})).status == 410
    begun = await (await client.post("/api/lena/say", json={"engine": "tts.piper", "piece": "Hello."})).json()
    assert (await client.post("/api/lena/say", json={"id": begun["id"]})).status == 400
    await client.post("/api/lena/say", json={"id": begun["id"], "end": True})


async def test_without_lena(hass: HomeAssistant, hass_client: Any) -> None:
    """Her addresses are there before she's set up, and say so."""
    assert await async_setup_component(hass, "lena", {})
    assert (await (await hass_client()).post("/api/lena/say", json={})).status == 404


def test_samples_from() -> None:
    """Where the samples begin is only known once the whole header is there."""
    whole = wav(b"")
    assert saying.samples_from(whole) == (RATE, len(whole))
    assert saying.samples_from(whole[:-1]) is None
    assert saying.samples_from(b"ID3" + bytes(60)) is None
    assert saying.samples_from(b"RIFF\0\0\0\0WAVEdata\0\0\0\0") is None
