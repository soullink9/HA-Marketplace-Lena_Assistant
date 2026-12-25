"""Her spoken answers: the same Lena, on the same llama.cpp server and model, without the thinking first.

A model that can think (Gemma 4) does so before every reply when llama-server is started with thinking on, and
someone who just spoke to her waits in silence meanwhile. That server may serve more than Lena, so its setting
stays as it is, and Home Assistant's llama.cpp agent has no setting of its own for it. llama-server does take one
with each request (reasoning_effort "none", which seeing.py already uses for a look at a camera), so a spoken
question goes to her own conversation entity (conversation.py) and is answered here: with Home Assistant's own
llama.cpp code and her agent's own settings (its Instructions, what it ticks, its model), and that one thing
added. Typed questions, scheduled prompts and her writing agent think as before.

Cutting in: when someone talks over her, the display says how much of her answer she got to say aloud
(POST /api/lena/cut_in, LenaCutInView), and the conversation is put right before her next answer (Talking.
put_right): in it she said that much and no more. Without this she'd take for granted that they heard it all.
"""

from collections import OrderedDict
from collections.abc import AsyncGenerator, AsyncIterable, Callable
from dataclasses import replace
from typing import TYPE_CHECKING, Any, cast

from aiohttp import web
from homeassistant.components.conversation import AssistantContent, ChatLog, UserContent
from homeassistant.config_entries import ConfigEntry, ConfigEntryState, ConfigSubentry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.http import KEY_HASS, HomeAssistantView

from . import access, assistant
from .const import DOMAIN
from .runtime import loaded_core
from .together import Script

if TYPE_CHECKING:
    from homeassistant.components.llama_cpp import LlamaCppConfigEntry

# What stands for an answer nobody heard a word of: she'd begun, and they were already talking.
NOTHING_HEARD = "…"
# How many conversations' cut-ins are kept until the next question in each; the oldest goes first.
KEPT = 20
# The most of an answer a display can say was heard, in characters: far more than she says in one go.
MOST_HEARD = 8000


def agent_behind(hass: HomeAssistant) -> tuple[ConfigEntry, ConfigSubentry] | None:
    """The llama.cpp agent whose settings her spoken answers use, with its server: the one her setup made,
    else one you made yourself that ticks Lena. None when there's neither.
    """
    agents = [
        (entry, subentry)
        for entry in hass.config_entries.async_entries(assistant.LLAMA_CPP)
        for subentry in entry.subentries.values()
        if subentry.subentry_type == "conversation"
    ]
    for entry, subentry in agents:
        if subentry.unique_id == assistant.AGENT_UNIQUE_ID:
            return entry, subentry
    for entry, subentry in agents:
        if DOMAIN in (subentry.data.get("llm_hass_api") or []):
            return entry, subentry
    return None


class _StraightAnswers:
    """Stands in for the OpenAI client Home Assistant's llama.cpp code asks through (client.chat.completions.
    create), and asks the real one the same thing with thinking turned off for that request.
    """

    def __init__(self, client: Any, first_word: Callable[[], None] | None = None, script: Script | None = None) -> None:
        """Asks through [client], the llama.cpp server's own. [first_word] is called as something of a streamed
        answer arrives: until then the model hasn't begun (simple_commands.py). [script] puts the names in a
        conversation with several people (together.py).
        """
        self._client = client
        self._first_word = first_word
        self._script = script
        self.chat = self
        self.completions = self

    async def create(self, **request: Any) -> Any:
        """The same request, answered without thinking first."""
        if self._script is not None:
            request["messages"] = self._script.read(request["messages"])
        answer = await self._client.chat.completions.create(**{**request, "reasoning_effort": "none"})
        if self._first_word is None or not request.get("stream"):
            return answer
        noticed = self._noticed(answer, self._first_word)
        return noticed if self._script is None else self._script.answer(noticed)

    async def _noticed(self, answer: AsyncIterable[Any], first_word: Callable[[], None]) -> AsyncGenerator[Any]:
        """The streamed [answer], unchanged, saying when it arrives."""
        async for chunk in answer:
            first_word()
            yield chunk


class _Server:
    """Stands in for the llama.cpp server's config entry, in the two things Home Assistant's llama.cpp code reads
    from it: its settings, always streaming (so she can start speaking after her first sentence), and its client.
    """

    def __init__(self, entry: ConfigEntry, first_word: Callable[[], None] | None, script: Script | None) -> None:
        """The server [entry], which has to be loaded."""
        self.data = {**entry.data, "streaming": True}
        self.runtime_data = _StraightAnswers(entry.runtime_data, first_word, script)


async def async_answer(
    hass: HomeAssistant,
    entry: ConfigEntry,
    subentry: ConfigSubentry,
    entity_id: str,
    chat_log: ChatLog,
    first_word: Callable[[], None] | None = None,
    script: Script | None = None,
) -> None:
    """Answers the last message in [chat_log] as the agent [subentry] on the server [entry], which has to be
    connected (SimpleCommands.is_up), would, tools included, without thinking first. What she says is added to the
    chat log as it's written, as [entity_id]'s. [first_word] is called as the model's answers arrive. [script]
    is how it reads a conversation with several people. Raises HomeAssistantError when the server doesn't answer.
    """
    # Imported here: it needs the OpenAI package, which only an install with a llama.cpp server has.
    from homeassistant.components.llama_cpp.entity import LlamaCppBaseLLMEntity

    agent = LlamaCppBaseLLMEntity(cast("LlamaCppConfigEntry", _Server(entry, first_word, script)), subentry)
    agent.hass = hass
    agent.entity_id = entity_id
    await agent._async_handle_chat_log(chat_log)


async def async_write(hass: HomeAssistant, prompt: str, most_tokens: int = 1500) -> str | None:
    """What the model answers to [prompt] without thinking first, for something someone's waiting to hear. It has no
    tools. None when no llama.cpp server is hers or connected; raises what its client raises.
    """
    found = assistant.vision_server(hass)
    if found is None or found[0].state is not ConfigEntryState.LOADED:
        return None
    entry, model = found
    answer = await _StraightAnswers(entry.runtime_data).create(
        model=model, max_tokens=most_tokens, messages=[{"role": "user", "content": prompt}]
    )
    return answer.choices[0].message.content if answer.choices else None


class Talking:
    """What she needs to remember between two spoken turns: where she was cut off."""

    def __init__(self) -> None:
        """Nothing cut off yet."""
        self._cut: OrderedDict[str, str] = OrderedDict()

    @callback
    def cut_in(self, conversation_id: str, heard: str) -> None:
        """Someone talked over her in this conversation, having heard [heard] of her answer."""
        self._cut[conversation_id] = heard.strip()[:MOST_HEARD]
        self._cut.move_to_end(conversation_id)
        while len(self._cut) > KEPT:
            self._cut.popitem(last=False)

    @callback
    def put_right(self, chat_log: ChatLog) -> None:
        """Before her next answer in a conversation she was cut off in: her last answer becomes what was heard
        of it. The answer may be whole in the log (she'd finished writing it and was still speaking), or be
        Home Assistant's note that the turn was stopped (it was cut off while she was writing); the tools she
        used on the way stay, since those things happened. The last message in the log is the new question.
        """
        heard = self._cut.pop(chat_log.conversation_id, None)
        if heard is None:
            return
        said = f"{heard}—" if heard else NOTHING_HEARD
        for index in range(len(chat_log.content) - 2, 0, -1):
            content = chat_log.content[index]
            if isinstance(content, UserContent):
                return  # the question she was cut off on, with no answer after it
            if isinstance(content, AssistantContent) and not content.tool_calls:
                chat_log.content[index] = replace(content, content=said, thinking_content=None, native=None)
                return


class LenaCutInView(HomeAssistantView):
    """POST /api/lena/cut_in {"conversation_id", "heard"}: someone talked over her on a display, having heard
    that much of her answer ("" when she hadn't said anything yet). For admins and the users chosen in her options.
    """

    url = "/api/lena/cut_in"
    name = "api:lena:cut_in"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        """Keeps it until the next question in that conversation."""
        hass = request.app[KEY_HASS]
        if denied := access.refused(self, request):  # admins and the users chosen in her options
            return denied
        core = loaded_core(hass)
        if core is None:
            return self.json_message("Lena isn't set up", status_code=404)
        try:
            body = await request.json()
        except ValueError:
            return self.json_message("Expected JSON", status_code=400)
        conversation_id = body.get("conversation_id") if isinstance(body, dict) else None
        if not isinstance(conversation_id, str) or not conversation_id:
            return self.json_message("conversation_id is missing", status_code=400)
        core.talking.cut_in(conversation_id, str(body.get("heard") or ""))
        return self.json({"noted": True})
