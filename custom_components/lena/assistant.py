"""Setting up Lena's voice assistant for you: an Ollama conversation agent called "Lena" and an Assist
pipeline that uses it.

Without this, an install needs a dozen settings typed by hand in two places, and two of the defaults
quietly break her: Home Assistant's agent sends Ollama a context window of 8192, too small for her
character and the house (Ollama cuts the prompt without saying so), and an empty Instructions field
puts Home Assistant's generic "You are a voice assistant" text ahead of who she is.

It only runs when you tick "Set up Lena's voice assistant" (when adding her, or later under Configure),
and it only writes what it made itself: a conversation agent marked as Lena's (its unique id) on the
Ollama server you pick, and a pipeline called "Lena". Running it again puts those settings back. It never
installs Ollama, pulls a model or changes any other agent or pipeline. Her agent ticks Home Assistant's own
Assist ("Device control") and Lena side by side; when Lena starts she puts Assist back on her own agent if
an older setup left it with only Lena ticked (async_fix_agent_apis).
"""

import asyncio
from dataclasses import dataclass
import logging
from types import MappingProxyType
from typing import Any

from homeassistant.components import assist_pipeline
from homeassistant.config_entries import ConfigSubentry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er, llm

from .const import DOMAIN, NAME

_LOGGER = logging.getLogger(__name__)

OLLAMA = "ollama"
DEFAULT_MODEL = "gemma4:12b"

# Marks the agent Lena made, so running setup again finds it and nothing else.
AGENT_UNIQUE_ID = "lena_agent"

# The agent's Instructions field. Home Assistant puts its own generic text there when it's empty, so it
# gets one line, and the rest of her (character, context) comes from the Lena API, after the house's
# devices from Assist.
INSTRUCTIONS = "You are Lena. Who you are and how you talk follow below, after Home Assistant's device list."
# The line setup wrote up to 2026.12.5, when her character came first; replaced by the one above on her own
# agent when it's still word for word this (async_fix_agent_apis), so a line someone wrote is never touched.
OLD_INSTRUCTIONS = "You are Lena. Who you are, how you talk and what's going on in the house follow below."

# The APIs her agent ticks, in this order: Home Assistant's own Assist ("Device control": the devices and
# the tools to control them), then Lena (her character, context and own tools). Home Assistant joins their
# prompts in this order, so hers comes last and her "Before you answer" lines are the last thing the model
# reads (llm_api.py).
AGENT_APIS = [llm.LLM_API_ASSIST, DOMAIN]

# Her character plus the house's devices and her context come to about 8,000 tokens before anyone says a
# word; 32768 leaves room for that, Assist's tool results and a conversation.
CONTEXT_WINDOW = 32768

# The Ollama agent's settings, under the names its own options use (homeassistant.components.ollama).
# No sampling settings: the model's own defaults apply.
AGENT_SETTINGS: dict[str, Any] = {
    "prompt": INSTRUCTIONS,
    "llm_hass_api": AGENT_APIS,
    "num_ctx": CONTEXT_WINDOW,
    "max_history": 20,
    "keep_alive": -1,
    "think": False,
}


class SetupError(Exception):
    """Why setting up her assistant didn't work, in words for the form (a translation key)."""


@dataclass
class SetupResult:
    """What setup made: the agent's entity, and the pipeline's name (None when Home Assistant had no
    speech engines to build one with).
    """

    agent: str
    pipeline: str | None


def ollama_servers(hass: HomeAssistant) -> list[tuple[str, str]]:
    """The Ollama servers set up in Home Assistant, as (entry id, title)."""
    return [(entry.entry_id, entry.title) for entry in hass.config_entries.async_entries(OLLAMA)]


def lena_agent(hass: HomeAssistant) -> str | None:
    """The conversation entity of the agent Lena made, on whichever Ollama server it is, or None. The Lena
    app asks for it (in /api/lena/context) so it talks to her without being told which agent she is.
    """
    registry = er.async_get(hass)
    for entry in hass.config_entries.async_entries(OLLAMA):
        for subentry in entry.subentries.values():
            if subentry.unique_id == AGENT_UNIQUE_ID:
                return _agent_entity(registry, entry.entry_id, subentry.subentry_id)
    return None


def _agent_entity(registry: er.EntityRegistry, entry_id: str, subentry_id: str) -> str | None:
    """The conversation entity Home Assistant made for that agent, once it exists."""
    for entity in er.async_entries_for_config_entry(registry, entry_id):
        if entity.config_subentry_id == subentry_id and entity.domain == "conversation":
            return entity.entity_id
    return None


def agent_apis(ticked: list[str]) -> list[str]:
    """The APIs her agent should tick, given what it ticks now: Assist first and Lena last, keeping any
    other API someone ticked in between.
    """
    others = [api for api in ticked if api not in AGENT_APIS]
    return [AGENT_APIS[0], *others, AGENT_APIS[1]]


def async_fix_agent_apis(hass: HomeAssistant) -> bool:
    """Puts Assist back beside Lena on the agent she made, when it's missing or in the wrong order.

    Up to 2026.12.5 her API carried Assist's tools and prompt inside it, so her setup ticked only "Lena".
    Her API now brings only what's hers, and an agent left with only "Lena" ticked couldn't control the
    house. This changes only the ticked APIs (and the Instructions line, when it's still the one setup
    wrote then), only on her own agent (its unique id), and only when they're wrong. True when it changed
    something.
    """
    changed = False
    for entry in hass.config_entries.async_entries(OLLAMA):
        for subentry in entry.subentries.values():
            if subentry.unique_id != AGENT_UNIQUE_ID:
                continue
            ticked = list(subentry.data.get("llm_hass_api") or [])
            wanted = agent_apis(ticked)
            data = {**subentry.data, "llm_hass_api": wanted}
            if data.get("prompt") == OLD_INSTRUCTIONS:
                data["prompt"] = INSTRUCTIONS
            if data != dict(subentry.data):
                hass.config_entries.async_update_subentry(entry, subentry, data=data)
                _LOGGER.info("Ticked Assist beside Lena on her agent %s", subentry.title)
                changed = True
    return changed


async def async_set_up(hass: HomeAssistant, server: str, model: str) -> SetupResult:
    """Makes (or puts back) her agent on the Ollama server [server] with [model], then her pipeline.
    Raises SetupError when the server isn't an Ollama server or the agent doesn't appear.
    """
    entry = hass.config_entries.async_get_entry(server)
    if entry is None or entry.domain != OLLAMA:
        raise SetupError("no_ollama")
    model = model.strip() or DEFAULT_MODEL
    existing = next((s for s in entry.subentries.values() if s.unique_id == AGENT_UNIQUE_ID), None)
    data = {**AGENT_SETTINGS, "model": model}
    if existing is not None:
        # Keep any other API someone ticked on her agent; Assist and Lena go back in their places.
        data["llm_hass_api"] = agent_apis(list(existing.data.get("llm_hass_api") or []))
    if existing is None:
        subentry = ConfigSubentry(
            data=MappingProxyType(data),
            subentry_type="conversation",
            title=NAME,
            unique_id=AGENT_UNIQUE_ID,
        )
        hass.config_entries.async_add_subentry(entry, subentry)
        subentry_id = subentry.subentry_id
    else:
        hass.config_entries.async_update_subentry(entry, existing, data=data, title=NAME)
        subentry_id = existing.subentry_id

    # Ollama reloads itself when its agents change, and the agent's entity appears a moment later.
    registry = er.async_get(hass)
    agent = None
    for _ in range(80):
        if agent := _agent_entity(registry, entry.entry_id, subentry_id):
            break
        await asyncio.sleep(0.25)
    if agent is None:
        raise SetupError("no_agent")
    return SetupResult(agent, await _async_set_up_pipeline(hass, agent))


async def _async_set_up_pipeline(hass: HomeAssistant, agent: str) -> str | None:
    """A pipeline called "Lena" with her agent, the speech-to-text and text-to-speech engines of your
    preferred pipeline, and "Prefer handling commands locally" off, so every answer is hers (with it on,
    Home Assistant answers simple commands like "turn on the lights" itself, without her). None when
    there's no pipeline to copy the engines from.
    """
    pipeline = next(
        (p for p in assist_pipeline.async_get_pipelines(hass) if p.name == NAME or p.conversation_engine == agent),
        None,
    )
    if pipeline is None:
        preferred = assist_pipeline.async_get_pipeline(hass)
        pipeline = await assist_pipeline.async_create_default_pipeline(
            hass,
            preferred.stt_engine,
            preferred.tts_engine,
            NAME,
        )
        if pipeline is None:
            _LOGGER.info(
                "No pipeline made for Lena: Home Assistant couldn't use the preferred pipeline's speech engines"
            )
            return None
    await assist_pipeline.async_update_pipeline(
        hass,
        pipeline,
        name=NAME,
        conversation_engine=agent,
        prefer_local_intents=False,
    )
    return NAME
