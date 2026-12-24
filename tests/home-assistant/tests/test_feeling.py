"""Her voice with feeling (tts.lena_voice): which voice says it, how, and that she's never left without one."""

import asyncio
from collections.abc import AsyncGenerator
from typing import Any

from homeassistant.components import assist_pipeline, tts
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er, llm
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.lena import brain, feeling, llm_api, tts as her_tts
from custom_components.lena.core import LenaCore
from custom_components.lena.runtime import loaded_core

from .test_lena import OPTIONS, _display, _sync, open_page, setup_with_assist

VOICE = "tts.lena_voice"
WAV = b"RIFF" + bytes(her_tts.HEADER - 4)
# Waking hours all day long, so it doesn't matter when a test runs.
ALWAYS_AWAKE = {"morning": "00:00:00", "bedtime": "23:59:59"}
NIGHTS = {"morning": "06:30:00", "bedtime": "22:30:00"}
HERS = ["lena", "lena-bright", "lena-soft", "lena-sleepy", "lena-night", "someone"]


class Engine(tts.TextToSpeechEntity):
    """A text-to-speech engine: its sound is what it was asked to say, after a WAV header."""

    def __init__(self, name: str, voices: list[str] | None = None, languages: list[str] | None = None) -> None:
        self._attr_name = name
        self._attr_unique_id = name
        self._attr_supported_languages = languages or ["en"]
        self._attr_default_language = self._attr_supported_languages[0]
        self._attr_supported_options = ["voice"] if voices else None
        self.voices = voices
        self.asked: list[tuple[str, str | None]] = []  # what it said, and in which voice
        self.delay = 0.0
        self.problem: str | None = None  # "error", or "silent" for a header with nothing after it

    def async_get_supported_voices(self, language: str) -> list[tts.Voice] | None:
        return [tts.Voice(name, name) for name in self.voices] if self.voices else None

    async def async_stream_tts_audio(self, request: tts.TTSAudioRequest) -> tts.TTSAudioResponse:
        if self.problem == "error":
            raise HomeAssistantError("out of memory")

        async def sound() -> AsyncGenerator[bytes]:
            yield WAV
            await asyncio.sleep(self.delay)
            if self.problem == "silent":
                return
            said = ""
            async for piece in request.message_gen:
                said += piece
                yield piece.encode()
            self.asked.append((said, request.options.get("voice")))

        return tts.TTSAudioResponse("wav", sound())


class WholeEngine(Engine):
    """One that needs all of the text before it starts."""

    def async_supports_streaming_input(self) -> bool:
        return False


async def lena(
    hass: HomeAssistant, expressive: Engine | None, everyday: Engine | None, **options: Any
) -> tuple[LenaCore, MockConfigEntry]:
    """Lena with these two engines, the expressive one chosen in Configure."""
    engines = [engine for engine in (expressive, everyday) if engine is not None]
    assert await async_setup_component(hass, "tts", {})
    await hass.data[tts.DATA_COMPONENT].async_add_entities(engines)
    entry = await setup_with_assist(hass, {**OPTIONS, **ALWAYS_AWAKE, "feeling_voice": "tts.chatterbox", **options})
    core = loaded_core(hass)
    assert core is not None
    core.feelings = brain.Feelings(mood="Content", energy="Steady")
    return core, entry


async def say(hass: HomeAssistant, text: str, **options: Any) -> str:
    """Has her voice say it, as the Lena app and the pipelines do, and returns the sound."""
    stream = tts.async_create_stream(hass, VOICE, options={"preferred_format": "wav", **options})
    stream.async_set_message(text)
    async with asyncio.timeout(5):
        sound = b"".join([chunk async for chunk in stream.async_stream_result()])
    return sound.removeprefix(WAV).decode()


@pytest.mark.parametrize(
    ("felt", "sounds"),
    [
        ({}, feeling.USUAL),
        ({"mood": "Cheerful"}, feeling.BRIGHT),
        ({"mood": "Wistful"}, feeling.SOFT),
        ({"mood": "Cheerful", "energy": "Drained"}, feeling.SLEEPY),
        ({"energy": "Groggy", "moment": "Amused"}, feeling.BRIGHT),
        ({"moment": "Worried"}, feeling.SOFT),
        ({"mood": "Homemade"}, feeling.USUAL),
    ],
)
def test_sounds_like(felt: dict[str, str], sounds: str) -> None:
    """What just happened counts before how awake she is, and that before her mood."""
    assert feeling.sounds_like(brain.Feelings(**felt), quiet=False, softly=False) == sounds
    assert feeling.sounds_like(brain.Feelings(**felt), quiet=False, softly=True) == feeling.SOFT
    assert feeling.sounds_like(brain.Feelings(**felt), quiet=True, softly=True) == feeling.NIGHT


def test_her_feelings_are_known() -> None:
    """Every feeling that changes how she sounds is one of hers (feelings.yaml)."""
    from custom_components.lena.core import load_catalog

    catalog = load_catalog()
    assert set(feeling._MOMENTS) <= set(catalog.moments)
    assert set(feeling._ENERGIES) <= set(catalog.energies)
    assert set(feeling._MOODS) <= set(catalog.moods)


def test_pick_voice() -> None:
    """The voice with variants is hers; without the wanted one it's her usual, and without any the engine's own."""
    assert feeling.pick_voice(HERS, "night") == "lena-night"
    assert feeling.pick_voice(HERS, "usual") == "lena"
    assert feeling.pick_voice(["amy", "lena", "lena-soft"], "bright") == "lena"
    assert feeling.pick_voice(["amy", "lena"], "bright") is None
    assert feeling.pick_voice([], "bright") is None


async def test_without_sounds() -> None:
    """Sounds are taken out, also when one arrives in pieces; other brackets stay."""

    async def written(*pieces: str) -> AsyncGenerator[str]:
        for piece in pieces:
            yield piece

    async def left(*pieces: str) -> str:
        return "".join([piece async for piece in feeling.stream_without_sounds(written(*pieces))])

    assert feeling.without_sounds("Ha. [Chuckle] Three alarms.") == "Ha. Three alarms."
    assert await left("Ha. [chu", "ck", "le] Three", " alarms.") == "Ha. Three alarms."
    assert await left("[sigh]", " Fine.") == " Fine."
    assert await left("Track [4", "] and [not a sound at all", "] and [") == "Track [4] and [not a sound at all] and ["


async def test_says_it_with_feeling(hass: HomeAssistant) -> None:
    """The expressive engine says it in the variant that fits how she feels, sounds and all; the everyday one says
    what has to be plain, without them.
    """
    expressive, everyday = Engine("Chatterbox", HERS), Engine("Piper")
    core, _ = await lena(hass, expressive, everyday)
    assert await say(hass, "Ha. [laugh] Three alarms.") == "Ha. [laugh] Three alarms."
    core.feelings.moment = "Amused"
    await say(hass, "Ha. [laugh] Three alarms.")  # not the one kept from before: she feels different
    await say(hass, "Good night.", feeling="night")
    assert [voice for _, voice in expressive.asked] == ["lena", "lena-bright", "lena-night"]
    assert await say(hass, "[sigh] Smoke in the kitchen.", feeling="plain") == "Smoke in the kitchen."
    assert everyday.asked == [("Smoke in the kitchen.", None)]


async def test_a_bad_day_sounds_softer(hass: HomeAssistant) -> None:
    """While someone at home is having a bad day."""
    expressive = Engine("Chatterbox", HERS)
    core, _ = await lena(hass, expressive, Engine("Piper"))
    core.rough_days.note("sick", "Alex", None)
    await say(hass, "How are you?")
    assert expressive.asked[0][1] == "lena-soft"


@pytest.mark.freeze_time("2026-11-17 10:00:00+00:00")  # 2 AM
async def test_nights(hass: HomeAssistant, hass_client, freezer) -> None:
    """At night she's hushed where she was just spoken to in a bedroom and only sleepy elsewhere, and never plays what
    was kept from another room.
    """
    expressive = Engine("Chatterbox", HERS)
    core, _ = await lena(hass, expressive, Engine("Piper"), bedrooms=["bedroom"], **NIGHTS)
    client = await hass_client()
    bedroom = await _display(hass, client, "bed-tab", "Bedroom tablet", "Bedroom")
    kitchen = await _display(hass, client, "kitchen-tab", "Kitchen tablet", "Kitchen")
    core.feelings.energy = "Drained"
    for device in (bedroom, kitchen):
        core.talked(None, device)
        await say(hass, "Everyone's asleep.")
    core.talked(None, bedroom)
    freezer.tick(her_tts.ANSWERING + 1)  # an announcement, long after: no telling which room
    await say(hass, "Everyone's asleep.")
    assert [voice for _, voice in expressive.asked] == ["lena-night", "lena-sleepy", "lena-sleepy"]


@pytest.mark.parametrize("problem", ["error", "silent", "slow"])
async def test_never_silent(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, problem: str
) -> None:
    """An expressive engine that fails, makes no sound or takes too long: the everyday voice says all of it, and for a
    while the other isn't asked. A second time in a row is logged, once, and so is that it's back.
    """
    monkeypatch.setattr(her_tts, "PATIENCE", 0.01)
    monkeypatch.setattr(her_tts, "REST", 0)
    expressive, everyday = Engine("Chatterbox", HERS), Engine("Piper")
    await lena(hass, expressive, everyday)
    if problem == "slow":
        expressive.delay = 0.2
    else:
        expressive.problem = problem
    assert await say(hass, "One. [sigh] Two.") == "One. Two."
    assert "doesn't work" not in caplog.text
    await say(hass, "Three.")
    await say(hass, "Four.")
    assert [said for said, _ in everyday.asked] == ["One. Two.", "Three.", "Four."]
    assert caplog.text.count("doesn't work, so she speaks with her everyday voice") == 1

    monkeypatch.setattr(her_tts, "REST", 60)
    await say(hass, "Five.")
    expressive.delay, expressive.problem = 0.0, None
    await say(hass, "Six.")  # still resting
    assert expressive.asked == []
    hass.data[tts.DATA_COMPONENT].get_entity(VOICE)._rests_until = 0
    await say(hass, "Seven.")
    assert expressive.asked == [("Seven.", "lena")]
    assert "voice with feeling is back" in caplog.text


async def test_while_she_writes(hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch) -> None:
    """She starts speaking while the rest is still being written, and waiting for her model isn't held against the
    engine: its time to start counts from the first whole sentence.
    """
    monkeypatch.setattr(her_tts, "PATIENCE", 0.05)
    expressive, everyday = Engine("Chatterbox", HERS), Engine("Piper")
    await lena(hass, expressive, everyday)
    first, rest = asyncio.Event(), asyncio.Event()

    async def writing() -> AsyncGenerator[str]:
        await first.wait()
        yield "The kettle's on. "
        await rest.wait()
        yield "Take your time."

    stream = tts.async_create_stream(hass, VOICE, options={"preferred_format": "wav"})
    assert stream.supports_streaming_input
    stream.async_set_message_stream(writing())
    await asyncio.sleep(0.1)  # longer than she waits for a voice
    first.set()
    sound = stream.async_stream_result()
    heard = await anext(sound)
    assert heard.removeprefix(WAV) == b"The kettle's on. "
    rest.set()
    assert [chunk async for chunk in sound] == [b"Take your time."]
    assert everyday.asked == []


async def test_an_engine_that_needs_all_of_it(hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch) -> None:
    """Its time to start counts from the end of the text."""
    monkeypatch.setattr(her_tts, "PATIENCE_WHOLE", 0.05)
    expressive = WholeEngine("Chatterbox", HERS)
    await lena(hass, expressive, Engine("Piper"))
    core_voice = hass.data[tts.DATA_COMPONENT].get_entity(VOICE)

    async def writing() -> AsyncGenerator[str]:
        for sentence in ("One. ", "Two. ", "Three."):
            yield sentence
            await asyncio.sleep(0.04)

    answer = await core_voice.internal_async_stream_tts_audio(tts.TTSAudioRequest("en", {}, writing()))
    assert b"".join([chunk async for chunk in answer.data_gen]) == WAV + b"One. Two. Three."


async def test_languages(hass: HomeAssistant) -> None:
    """A language only the everyday voice speaks is said by it, with nothing held against the other; one with another
    country is still that language. What an engine speaks is still offered while it's away.
    """
    expressive, everyday = Engine("Chatterbox", HERS), Engine("Piper", languages=["de_DE", "en_US"])
    await lena(hass, expressive, everyday)
    voice = hass.data[tts.DATA_COMPONENT].get_entity(VOICE)
    assert voice.supported_languages == ["de", "de_DE", "en", "en_US"]
    assert voice.default_language == "en"
    for language, text in (("de", "Guten Morgen."), ("en_US", "Good morning.")):
        stream = tts.async_create_stream(hass, VOICE, language, {"preferred_format": "wav"})
        stream.async_set_message(text)
        assert b"".join([chunk async for chunk in stream.async_stream_result()]) == WAV + text.encode()
    assert [said for said, _ in everyday.asked] == ["Guten Morgen."]
    assert [said for said, _ in expressive.asked] == ["Good morning."]

    hass.config.language = "en-GB"
    assert voice.default_language == "en"
    hass.config.language = "fr"
    assert voice.default_language == "de"  # nothing speaks it: the first there is
    hass.states.async_set("tts.chatterbox", "unavailable")
    hass.states.async_set("tts.piper", "unavailable")
    assert "en" in voice.supported_languages
    with pytest.raises(HomeAssistantError):
        await say(hass, "Hello.")


async def test_no_voice_at_all(hass: HomeAssistant) -> None:
    """Neither engine there yet, as right after a restart: she still loads, and says why she can't speak."""
    await lena(hass, None, None)
    voice = hass.data[tts.DATA_COMPONENT].get_entity(VOICE)
    assert voice.supported_languages == [hass.config.language] == [voice.default_language]
    assert hass.states.get(VOICE).attributes["everyday_voice"] is None
    with pytest.raises(HomeAssistantError):
        await say(hass, "Hello.")


async def test_the_app_learns_which_voice(hass: HomeAssistant, hass_client) -> None:
    """/api/lena/context names her voice and the everyday one it speaks for: the first by name, or the one chosen.
    Without an expressive engine there's none, and the entity is gone.
    """
    _, entry = await lena(hass, Engine("Chatterbox", HERS), Engine("Piper"))
    client = await hass_client()

    async def named() -> Any:
        return (await (await client.get("/api/lena/context")).json())["voice"]

    assert await named() == {"engine": VOICE, "for": "tts.piper"}
    for options, voice in (
        ({"feeling_voice": "tts.chatterbox", "everyday_voice": "tts.other"}, {"engine": VOICE, "for": "tts.other"}),
        ({}, None),
    ):
        hass.config_entries.async_update_entry(entry, options={**OPTIONS, **options})
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        assert await named() == voice
    assert hass.states.get(VOICE) is None and er.async_get(hass).async_get(VOICE) is None
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert her_tts.voice_for_app(hass) is None


@pytest.mark.freeze_time("2026-11-17 20:00:00+00:00")  # noon
async def test_when_she_may_laugh(hass: HomeAssistant, hass_client, freezer) -> None:
    """Only in what's spoken to her where her voice with feeling answers, and not beside someone asleep. Then her
    prompt has the line about it, once; otherwise it's as it always was.
    """
    assert await async_setup_component(hass, "assist_pipeline", {})
    core, _ = await lena(hass, Engine("Chatterbox", HERS), Engine("Piper"), bedrooms=["bedroom"], **NIGHTS)
    client = await hass_client()
    display = await _display(hass, client, "bed-tab", "Bedroom tablet", "Bedroom")

    async def told(device_id: str | None = None, platform: str = "lena") -> bool:
        asking = llm.LLMContext(
            platform=platform, context=None, language="en", assistant="conversation", device_id=device_id
        )
        prompt = (await llm.async_get_api(hass, "lena", asking)).api_prompt
        assert prompt.count(feeling.SOUNDS_LINE) in (0, 1)
        assert prompt.replace(f"{feeling.SOUNDS_LINE}\n\n", "").count(llm_api.SPOKEN + "\n\n## Right now") == 1
        return feeling.SOUNDS_LINE in prompt

    await _sync(client, "bed-tab")
    assert not await told(display)  # it speaks with another voice
    await client.post("/api/lena/display/sync", json={"id": "bed-tab", "feeling": True})
    assert await told(display)
    assert not await told(display, platform="llama_cpp")  # typed
    freezer.move_to(dt_util.now().replace(hour=23))
    assert not await told(display)
    freezer.move_to(dt_util.now().replace(hour=12))

    assert not await told()  # a voice satellite, and no assistant has Lena Talking
    pipeline = assist_pipeline.async_get_pipeline(hass)
    await assist_pipeline.async_update_pipeline(hass, pipeline, conversation_engine="conversation.lena_talking")
    assert not await told()
    pipeline = assist_pipeline.async_get_pipeline(hass)
    await assist_pipeline.async_update_pipeline(hass, pipeline, tts_engine=VOICE, tts_language="en")
    assert await told()


async def test_configure(hass: HomeAssistant) -> None:
    """Her own voice can't be chosen as one of the two behind it."""
    _, entry = await lena(hass, Engine("Chatterbox", HERS), Engine("Piper"))
    fields = (await open_page(hass, entry, "voice"))["data_schema"].schema
    assert [str(key) for key in fields] == ["feeling_voice"]  # only one it could speak with when that one can't
    listed = fields["feeling_voice"].config["include_entities"]
    assert len(listed) == 2 and VOICE not in listed
    hass.states.async_set("tts.google", "unknown")
    fields = (await open_page(hass, entry, "voice"))["data_schema"].schema
    assert [str(key) for key in fields] == ["feeling_voice", "everyday_voice"]
