"""tts.lena_voice: her voice with feeling. She sounds amused, worried or sleepy when she is, soft beside someone who's
asleep, and can laugh or sigh.

It makes no sound itself. It stands in front of two text-to-speech engines Home Assistant already has: an expressive
one, asked for the variant of her voice that fits how she feels
(feeling.py), and the everyday one (Piper), which says it instead when the expressive one doesn't start in time, isn't
there, or doesn't speak the language. So a voice server that's off or out of memory never leaves her silent.

It's there while an expressive engine is chosen (Configure → Her voice). The Lena app switches to it by
itself (/api/lena/context names it); for a voice satellite, choose it as its assistant's text-to-speech.
"""

import asyncio
from collections.abc import AsyncGenerator, Mapping
import logging
from typing import Any, override
import uuid

from homeassistant.components import assist_pipeline, tts
from homeassistant.components.tts import TextToSpeechCommonOption, TextToSpeechEntity, TTSAudioRequest, TTSAudioResponse
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er, llm
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import assistant, feeling as feelings
from .const import CONF_EVERYDAY_VOICE, CONF_FEELING_VOICE, DOMAIN
from .conversation import UNIQUE_ID as TALKING_ID
from .core import LenaCore
from .entity import LenaEntity
from .runtime import LenaConfigEntry, loaded_core

_LOGGER = logging.getLogger(__name__)

PARALLEL_UPDATES = 0  # nothing is polled, and two rooms may hear her at once

UNIQUE_ID = "lena_voice"
OPTION_FEELING = "feeling"

# How long the expressive engine gets to start, in seconds, once there's something to say: a sentence for one that
# speaks while she's still writing, all of it for one that can't.
PATIENCE = 5
PATIENCE_WHOLE = 15
REST = 60  # after it didn't start, how long it isn't asked again, so she isn't late every time
HEADER = 44  # a WAV file's header, which an engine can send long before the first sound
ANSWERING = 120  # someone was spoken to this recently (seconds): what's said now is her answer to them
AT_NIGHT = "at night"


async def async_setup_entry(
    hass: HomeAssistant, entry: LenaConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Adds it while an expressive engine is chosen; without one it's removed rather than left behind."""
    core = entry.runtime_data
    if core.opt(CONF_FEELING_VOICE):
        async_add_entities([LenaVoice(core)])
    elif entity_id := her_voice(hass):
        er.async_get(hass).async_remove(entity_id)


@callback
def her_voice(hass: HomeAssistant) -> str | None:
    """Her voice's entity, or None while it's switched off."""
    return er.async_get(hass).async_get_entity_id("tts", DOMAIN, UNIQUE_ID)


@callback
def _engine(hass: HomeAssistant, entity_id: str | None) -> TextToSpeechEntity | None:
    """A text-to-speech engine that's there and working right now."""
    if not entity_id or (state := hass.states.get(entity_id)) is None or state.state == STATE_UNAVAILABLE:
        return None
    engine = tts.get_engine_instance(hass, entity_id)
    return engine if isinstance(engine, TextToSpeechEntity) else None


@callback
def everyday_voice(hass: HomeAssistant, core: LenaCore) -> str | None:
    """The ordinary engine: the one chosen, else the one of Lena's voice assistant, which her displays speak with, else
    the first by name. Never one of hers.
    """
    if chosen := core.opt(CONF_EVERYDAY_VOICE):
        return str(chosen)
    not_it = {her_voice(hass), core.opt(CONF_FEELING_VOICE)}
    pipeline = assistant.pipeline(hass)
    if pipeline and pipeline.tts_engine not in not_it and hass.states.get(pipeline.tts_engine or "") is not None:
        return pipeline.tts_engine
    others = [state for state in hass.states.async_all("tts") if state.entity_id not in not_it]
    return min(others, key=lambda state: state.name.lower()).entity_id if others else None


@callback
def voice_for_app(hass: HomeAssistant) -> dict[str, str | None] | None:
    """For the Lena app: her voice ("engine") and the everyday one it speaks for ("for"), so a display where someone
    chose another voice keeps it. None while it's switched off.
    """
    core, engine = loaded_core(hass), her_voice(hass)
    if core is None or engine is None:
        return None
    return {"engine": engine, "for": everyday_voice(hass, core)}


@callback
def may_use_sounds(hass: HomeAssistant, core: LenaCore, llm_context: llm.LLMContext) -> bool:
    """Whether she may write a laugh or a sigh into this answer: only for what's spoken to her (it came through Lena
    Talking), where her voice with feeling will say it, and not beside someone asleep. A display says so itself; any
    other satellite when every assistant that has Lena Talking also has her voice.
    """
    engine, device_id = her_voice(hass), llm_context.device_id
    if engine is None or llm_context.platform != DOMAIN or core.quiet(device_id):
        return False
    if device_id is not None and device_id in core.hub.reported:
        return core.hub.speaks_with_feeling(device_id)
    talking = er.async_get(hass).async_get_entity_id("conversation", DOMAIN, TALKING_ID)
    used = [p for p in assist_pipeline.async_get_pipelines(hass) if p.conversation_engine == talking]
    return bool(used) and all(p.tts_engine == engine for p in used)


def _speaks(engine: TextToSpeechEntity, language: str) -> str | None:
    """The engine's own name for [language] ("en" for "en-US"), or None when it doesn't speak it."""
    languages = engine.supported_languages
    if language in languages:
        return language
    base = _base(language)
    return next((known for known in languages if _base(known) == base), None)


def _base(language: str) -> str:
    """A language without its country: "en" for "en-US" and "en_GB"."""
    return language.replace("_", "-").split("-")[0].lower()


class LenaVoice(LenaEntity, TextToSpeechEntity):
    """Her voice, in front of the two engines."""

    _attr_unique_id = UNIQUE_ID
    _attr_translation_key = "voice"
    _attr_supported_options = [OPTION_FEELING]

    def __init__(self, core: LenaCore) -> None:
        """On her device, beside her feelings and memory."""
        super().__init__(core)
        self._languages: set[str] = set()
        self._failures = 0  # times in a row the expressive engine didn't start
        self._rests_until = 0.0  # on the event loop's clock

    # ---- What Home Assistant asks of a text-to-speech engine ----------------------------------

    @property
    @override
    def supported_languages(self) -> list[str]:
        """What either engine speaks, with and without the country. An engine that's away for a while keeps its
        languages here, or Home Assistant would refuse an assistant that's set to one of them.
        """
        for engine in (self._expressive(), self._everyday()):
            if engine is not None:
                self._languages.update(engine.supported_languages, map(_base, engine.supported_languages))
        return sorted(self._languages) or [self.hass.config.language]

    @property
    @override
    def default_language(self) -> str:
        """Home Assistant's own language, when one of them speaks it."""
        languages, wanted = self.supported_languages, self.hass.config.language
        if wanted in languages:
            return wanted
        return _base(wanted) if _base(wanted) in languages else languages[0]

    @property
    @override
    def default_options(self) -> Mapping[str, Any]:
        """How she feels now, unless whoever asks says how it should sound.

        Home Assistant keeps what was said to play it again, by its words and these options, so the same words in
        another mood are made anew. At night it depends on the room as well, which isn't known yet when Home
        Assistant asks (it does before she's heard the question), so what's said then is never one kept from before.
        """
        if self._core.outside_waking_hours() or self._core.tone.listening:
            return {OPTION_FEELING: f"{AT_NIGHT} {uuid.uuid4().hex[:8]}"}
        return {OPTION_FEELING: self._sounds_like(None)}

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any]:
        """Which engines are behind it. The Lena app also knows it by these as hers, not one to choose from."""
        return {
            CONF_FEELING_VOICE: self._core.opt(CONF_FEELING_VOICE),
            CONF_EVERYDAY_VOICE: everyday_voice(self.hass, self._core),
        }

    @override
    async def async_stream_tts_audio(self, request: TTSAudioRequest) -> TTSAudioResponse:
        """Says it: with feeling, or with the everyday voice when that's asked for or the expressive one can't."""
        written = feelings.Written(request.message_gen)
        self._core.entry.async_create_background_task(self.hass, written.fill(), "lena_voice_text")
        feeling = self._feeling(str(request.options.get(OPTION_FEELING, feelings.USUAL)))
        if feeling != feelings.PLAIN and (sound := await self._with_feeling(written, request.language, feeling)):
            return sound
        return await self._plainly(written, request.language)

    # ---- With feeling -----------------------------------------------------------------------

    def _expressive(self) -> TextToSpeechEntity | None:
        """The expressive engine, when it's there."""
        return _engine(self.hass, self._core.opt(CONF_FEELING_VOICE))

    def _sounds_like(self, device_id: str | None) -> str:
        """How she sounds now, on this device when it's known."""
        core = self._core
        return feelings.sounds_like(
            core.feelings,
            quiet=core.quiet(device_id) or core.tone.hushed(device_id),
            softly=core.rough_days.at_home() or core.tone.softly(device_id),
        )

    def _feeling(self, asked: str) -> str:
        """How to say it: as [asked], or at night, by the room she was just spoken to in."""
        if not asked.startswith(AT_NIGHT):
            return asked
        device_id, when = self._core.talking_on or (None, None)
        answering = when is not None and (dt_util.utcnow() - when).total_seconds() < ANSWERING
        return self._sounds_like(device_id if answering else None)

    async def _with_feeling(self, written: feelings.Written, language: str, feeling: str) -> TTSAudioResponse | None:
        """The expressive engine's sound once it has really started, or None when the everyday voice should say it."""
        now = self.hass.loop.time()
        if now < self._rests_until:
            return None
        engine = self._expressive()
        if engine is None:
            self._didnt_start("it isn't there, or not available")
            return None
        if (spoken := _speaks(engine, language)) is None:
            return None  # nothing wrong with it: the everyday voice speaks this language
        options = dict(engine.default_options or {})
        if TextToSpeechCommonOption.VOICE in (engine.supported_options or []):
            voices = [voice.voice_id for voice in engine.async_get_supported_voices(spoken) or []]
            if voice := feelings.pick_voice(voices, feeling):
                options[TextToSpeechCommonOption.VOICE] = voice
        request = TTSAudioRequest(spoken, options, written.read())
        start = asyncio.create_task(_started(engine, request))
        too_late = asyncio.create_task(_too_late(written, engine.async_supports_streaming_input()))
        try:
            await asyncio.wait({start, too_late}, return_when=asyncio.FIRST_COMPLETED)
            if not start.done():
                self._didnt_start("it took too long to start")
                return None
            sound = start.result()
        except Exception as error:  # noqa: BLE001 - whatever is wrong with it, the everyday voice says it
            self._didnt_start(str(error) or type(error).__name__)
            return None
        finally:
            start.cancel()
            too_late.cancel()
        if self._failures > 1:
            _LOGGER.info("Lena's voice with feeling is back")
        self._failures = 0
        return sound

    def _didnt_start(self, why: str) -> None:
        """It isn't asked again for a while. Once can be a restart; the second time in a row it's a problem, logged
        once until it works again.
        """
        self._failures += 1
        self._rests_until = self.hass.loop.time() + REST
        if self._failures == 2:
            _LOGGER.warning(
                "Lena's voice with feeling (%s) doesn't work, so she speaks with her everyday voice: %s",
                self._core.opt(CONF_FEELING_VOICE),
                why,
            )

    # ---- Plainly ----------------------------------------------------------------------------

    def _everyday(self) -> TextToSpeechEntity | None:
        """The ordinary engine, when it's there."""
        return _engine(self.hass, everyday_voice(self.hass, self._core))

    async def _plainly(self, written: feelings.Written, language: str) -> TTSAudioResponse:
        """The everyday voice, which would read a [sigh] out loud, so it gets the text without them."""
        engine = self._everyday()
        if engine is None:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="no_everyday_voice")
        return await engine.internal_async_stream_tts_audio(
            TTSAudioRequest(
                _speaks(engine, language) or engine.default_language,
                dict(engine.default_options or {}),
                feelings.stream_without_sounds(written.read()),
            )
        )


async def _started(engine: TextToSpeechEntity, request: TTSAudioRequest) -> TTSAudioResponse:
    """The engine's answer once there's sound in it, rather than only a file's header."""
    response = await engine.internal_async_stream_tts_audio(request)
    first = b""
    async for chunk in response.data_gen:
        first += chunk
        if len(first) > HEADER:
            break
    else:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="no_sound")

    async def everything() -> AsyncGenerator[bytes]:
        yield first
        async for chunk in response.data_gen:
            yield chunk

    return TTSAudioResponse(response.extension, everything())


async def _too_late(written: feelings.Written, streams: bool) -> None:
    """Returns when the engine should have started by now."""
    if streams:
        await written.until_sentence()
    else:
        await written.until_finished()
    await asyncio.sleep(PATIENCE if streams else PATIENCE_WHOLE)
