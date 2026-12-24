"""Setting up Lena's voice assistant for you: a llama.cpp conversation agent called "Lena", an Assist
pipeline that uses it, and a second agent, "Lena writing", that tidies her memory and writes her alerts.

Lena runs on llama.cpp's llama-server, through Home Assistant's own llama.cpp integration (an
OpenAI-compatible connection to the server). Without this, an install needs a handful of settings typed
by hand in two places, and an empty Instructions field puts Home Assistant's generic "You are a voice
assistant" text ahead of who she is.

It only runs when you ask for it (when adding her, or later under Configure > Her voice assistant), and it only writes
what it made itself: a conversation agent marked as Lena's (its unique id) on the llama.cpp server you pick, her writing
agent beside it, and a pipeline called "Lena". Running it again puts those settings back. It never installs llama.cpp,
downloads a model or changes any other agent or pipeline. Her agent ticks Home Assistant's own Assist ("Device control")
and Lena side by side; her writing agent ticks nothing, so outside text in what it writes can't control the house
(core.writing_agent).

Her context window isn't an agent setting here: llama-server sets it for the model it serves
(LLAMA_ARG_CTX_SIZE, see llama-cpp/docker-compose.example.yml). When llama-server can't fit the size it was
given, it shrinks it quietly, as low as 4096, and her prompt is then cut with no error anywhere, so setup asks
llama-server what it gives the model (context_size) and stops with a clear error when it's less than
CONTEXT_WINDOW.
"""

import asyncio
from dataclasses import dataclass
import logging
from types import MappingProxyType
from typing import Any

import aiohttp
from homeassistant.components import assist_pipeline
from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er, llm
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import DOMAIN, NAME

_LOGGER = logging.getLogger(__name__)

LLAMA_CPP = "llama_cpp"
# The name llama-server gives the model in router mode: its file name without ".gguf".
DEFAULT_MODEL = "gemma-4-12b-it-qat-q4_0"

# Marks the agent Lena made, so running setup again finds it and nothing else.
AGENT_UNIQUE_ID = "lena_agent"

# The agent's Instructions field. Home Assistant puts its own generic text there when it's empty, so it
# gets one line, and the rest of her (character, context) comes from the Lena API, after the house's
# devices from Assist.
INSTRUCTIONS = "You are Lena. Who you are and how you talk follow below, after Home Assistant's device list."

# The APIs her agent ticks, in this order: Home Assistant's own Assist ("Device control": the devices and
# the tools to control them), then Lena (her character, context and own tools). Home Assistant joins their
# prompts in this order, so hers comes last and her "Before you answer" lines are the last thing the model
# reads (llm_api.py).
AGENT_APIS = [llm.LLM_API_ASSIST, DOMAIN]

# Her writing agent: the one that tidies her memory and writes her alerts (core.writing_agent). It ticks nothing.
WRITER_UNIQUE_ID = "lena_writer"
WRITER_NAME = f"{NAME} writing"
WRITER_INSTRUCTIONS = "You write for Lena, a household assistant. Do exactly what each request asks."

# The most a writing agent's answer may take, thinking included. llama-server lets a model think whenever its
# chat template can (Gemma 4 can) unless the server is started with thinking off, and that server may serve
# more than Lena, so she can't turn it off. Home Assistant's llama.cpp integration counts the thinking against
# its agent's maximum tokens (3000 when "Recommended" is on) and drops it, so rewriting a long memory could
# spend all 3000 thinking and leave no answer ("Unable to get response"). This leaves room for the thinking
# and a full memory list after it, within her context window (CONTEXT_WINDOW) with the request's own tokens.
WRITER_MAX_TOKENS = 16384

# Her character plus the house's devices and her context come to about 8,000 tokens before anyone says a
# word; 32768 leaves room for that, Assist's tool results and a conversation. llama-server sets it
# (LLAMA_ARG_CTX_SIZE in the compose example, which tools/check.py keeps equal to this).
CONTEXT_WINDOW = 32768

# How long setup waits for llama-server to say its context size: in router mode, asking loads the model first.
PROPS_TIMEOUT = 120

# The llama.cpp agent's settings, under the names its own options use (homeassistant.components.llama_cpp).
# "Recommended" leaves sampling to Home Assistant's own recommended values for the agent.
AGENT_SETTINGS: dict[str, Any] = {
    "prompt": INSTRUCTIONS,
    "llm_hass_api": AGENT_APIS,
    "recommended": True,
}


# Her writing agent's settings. "Recommended" off is the only way to set its maximum tokens; temperature and
# top_p are Home Assistant's own recommended values for a llama.cpp agent.
WRITER_SETTINGS: dict[str, Any] = {
    "prompt": WRITER_INSTRUCTIONS,
    "llm_hass_api": [],
    "recommended": False,
    "max_tokens": WRITER_MAX_TOKENS,
    "temperature": 0.7,
    "top_p": 1.0,
}


class SetupError(Exception):
    """Why setting up her assistant didn't work, in words for the form (a translation key)."""


@dataclass
class SetupResult:
    """What setup made: her agent's entity, the pipeline's name (None when Home Assistant had no speech
    engines to build one with), and her writing agent's entity.
    """

    agent: str
    pipeline: str | None
    writer: str


def llama_cpp_servers(hass: HomeAssistant) -> list[tuple[str, str]]:
    """The llama.cpp servers set up in Home Assistant, as (entry id, title)."""
    return [(entry.entry_id, entry.title) for entry in hass.config_entries.async_entries(LLAMA_CPP)]


def lena_agent(hass: HomeAssistant) -> str | None:
    """The conversation entity of the agent Lena made, on whichever llama.cpp server it is, or None. The Lena
    app asks for it (in /api/lena/context) so it talks to her without being told which agent she is.
    """
    return _made(hass, AGENT_UNIQUE_ID)


def lena_writer(hass: HomeAssistant) -> str | None:
    """The conversation entity of Lena writing, on whichever llama.cpp server it is, or None without one."""
    return _made(hass, WRITER_UNIQUE_ID)


def _made(hass: HomeAssistant, unique_id: str) -> str | None:
    """The conversation entity of the agent setup marked [unique_id], or None."""
    registry = er.async_get(hass)
    for entry in hass.config_entries.async_entries(LLAMA_CPP):
        for subentry in entry.subentries.values():
            if subentry.unique_id == unique_id:
                return agent_entity(registry, entry.entry_id, subentry.subentry_id)
    return None


def pipeline(hass: HomeAssistant) -> assist_pipeline.Pipeline | None:
    """Lena's voice assistant (Settings > Voice assistants): the one her setup made, by its name, or one that talks to
    her agent or to Lena Talking; else the preferred one. Its speech-to-text and text-to-speech are her displays' too.
    """
    registry, agent = er.async_get(hass), lena_agent(hass)

    def hers(engine: str) -> bool:
        entry = registry.async_get(engine)
        return engine == agent or (entry is not None and entry.platform == DOMAIN)

    pipelines = assist_pipeline.async_get_pipelines(hass)
    if found := next((p for p in pipelines if p.name == NAME or hers(p.conversation_engine)), None):
        return found
    try:
        return assist_pipeline.async_get_pipeline(hass)
    except assist_pipeline.PipelineNotFound:
        return None


def vision_server(hass: HomeAssistant) -> tuple[ConfigEntry, str] | None:
    """The llama.cpp server and model to look at a camera with (seeing.py), as (server entry, model): her
    writing agent's, else the agent that ticks Lena (her own, or one you made yourself, like an agent named
    after its model), else the agent her setup made. None when no llama.cpp agent is hers.
    """
    agents = [
        (entry, subentry)
        for entry in hass.config_entries.async_entries(LLAMA_CPP)
        for subentry in entry.subentries.values()
        if subentry.subentry_type == "conversation"
    ]
    picks = (
        lambda s: s.unique_id == WRITER_UNIQUE_ID,
        lambda s: DOMAIN in (s.data.get("llm_hass_api") or []),
        lambda s: s.unique_id == AGENT_UNIQUE_ID,
    )
    for pick in picks:
        for entry, subentry in agents:
            if pick(subentry):
                return entry, str(subentry.data.get("chat_model") or DEFAULT_MODEL)
    return None


def agent_entity(registry: er.EntityRegistry, entry_id: str, subentry_id: str) -> str | None:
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


async def async_set_up(hass: HomeAssistant, server: str, model: str) -> SetupResult:
    """Makes (or puts back) her agent on the llama.cpp server [server] with [model], then her pipeline.
    Raises SetupError when the server isn't a llama.cpp server or the agent doesn't appear.
    """
    entry = hass.config_entries.async_get_entry(server)
    if entry is None or entry.domain != LLAMA_CPP:
        raise SetupError("no_llama_cpp")
    model = model.strip() or DEFAULT_MODEL
    size = await async_context_size(hass, entry, model)
    if size is not None and size < CONTEXT_WINDOW:
        _LOGGER.warning(
            "llama-server gives %s a context of %s tokens; Lena needs at least %s (LLAMA_ARG_CTX_SIZE)",
            model,
            size,
            CONTEXT_WINDOW,
        )
        raise SetupError("small_context")
    existing = next((s for s in entry.subentries.values() if s.unique_id == AGENT_UNIQUE_ID), None)
    data = {**AGENT_SETTINGS, "chat_model": model}
    if existing is not None:
        # Keep any other API someone ticked on her agent; Assist and Lena go back in their places.
        data["llm_hass_api"] = agent_apis(list(existing.data.get("llm_hass_api") or []))
    agent = await _async_agent(hass, entry, AGENT_UNIQUE_ID, NAME, data)
    writer = await _async_agent(hass, entry, WRITER_UNIQUE_ID, WRITER_NAME, {**WRITER_SETTINGS, "chat_model": model})
    return SetupResult(agent, await _async_set_up_pipeline(hass, agent), writer)


async def async_context_size(hass: HomeAssistant, entry: ConfigEntry, model: str) -> int | None:
    """The context window llama-server gives [model] (its /props, n_ctx), through the llama.cpp server
    [entry]'s address and API key. In router mode, asking loads the model if it isn't loaded yet, which can
    take a while. None when the server doesn't say (not a llama-server, an older one, or it can't be
    reached right now): setup then goes on, since there's nothing wrong it can point at.
    """
    base = str(entry.data.get("base_url") or "").rstrip("/").removesuffix("/v1")
    if not base:
        return None
    key = entry.data.get(CONF_API_KEY)
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    try:
        async with async_get_clientsession(hass).get(
            f"{base}/props",
            params={"model": model},
            headers=headers,
            timeout=aiohttp.ClientTimeout(total=PROPS_TIMEOUT),
        ) as response:
            if response.status != 200:
                _LOGGER.debug("llama-server's /props answered %s; its context size is unknown", response.status)
                return None
            props = await response.json(content_type=None)
    except (aiohttp.ClientError, TimeoutError, ValueError) as error:
        _LOGGER.debug("Couldn't ask llama-server for its context size: %s", error)
        return None
    settings = props.get("default_generation_settings") if isinstance(props, dict) else None
    size = settings.get("n_ctx") if isinstance(settings, dict) else None
    return size if isinstance(size, int) and size > 0 else None


async def _async_agent(
    hass: HomeAssistant, entry: ConfigEntry, unique_id: str, title: str, data: dict[str, Any]
) -> str:
    """Makes (or puts back) the agent marked [unique_id] on the llama.cpp server [entry], and returns its
    conversation entity. Raises SetupError when the entity doesn't appear.
    """
    existing = next((s for s in entry.subentries.values() if s.unique_id == unique_id), None)
    if existing is None:
        subentry = ConfigSubentry(
            data=MappingProxyType(data),
            subentry_type="conversation",
            title=title,
            unique_id=unique_id,
        )
        hass.config_entries.async_add_subentry(entry, subentry)
        subentry_id = subentry.subentry_id
    else:
        hass.config_entries.async_update_subentry(entry, existing, data=data, title=title)
        subentry_id = existing.subentry_id

    # llama.cpp reloads itself when its agents change, and the agent's entity appears a moment later.
    registry = er.async_get(hass)
    for _ in range(80):
        if agent := agent_entity(registry, entry.entry_id, subentry_id):
            return agent
        await asyncio.sleep(0.25)
    raise SetupError("no_agent")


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
            # None (no engine) works here, and keeps a text-only preferred pipeline text-only, though Home
            # Assistant's type for it says str.
            preferred.stt_engine,  # type: ignore[arg-type]
            preferred.tts_engine,  # type: ignore[arg-type]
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
