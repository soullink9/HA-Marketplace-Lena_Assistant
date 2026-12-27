"""conversation.lena_talking: the agent that answers when someone speaks to her, without thinking first
(talking.py says how and why).

The Lena app sends what it hears here (/api/lena/context names it) and what's typed to her usual agent. It can
also be picked as the conversation agent of an Assist pipeline, for a voice satellite. When her model can't answer,
simple things are still done (simple_commands.py). It's available while there's a llama.cpp agent of hers to take its
settings from.
"""

from functools import partial
from typing import Literal

from homeassistant.components import conversation
from homeassistant.components.conversation import AssistantContent, ChatLog, ConversationInput, ConversationResult
from homeassistant.const import CONF_LLM_HASS_API, CONF_PROMPT, MATCH_ALL
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import assistant, talking
from .const import DOMAIN
from .core import LenaCore
from .entity import LenaEntity
from .runtime import LenaConfigEntry
from .together import listed

PARALLEL_UPDATES = 0  # nothing is polled, and two rooms may talk to her at once

UNIQUE_ID = "lena_talking"


async def async_setup_entry(
    hass: HomeAssistant, entry: LenaConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Adds it. It's unavailable while there's no agent of hers to take its settings from."""
    async_add_entities([LenaTalking(entry.runtime_data)])


@callback
def talking_entity(hass: HomeAssistant) -> dict[str, str | None] | None:
    """For the Lena app: the entity that answers spoken questions ("agent"), and the agent of hers it answers
    for ("for"), so an app where someone chose another agent keeps to that one. None while it
    isn't there yet or has no agent of hers to take its settings from.
    """
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id("conversation", DOMAIN, UNIQUE_ID)
    behind = talking.agent_behind(hass)
    if entity_id is None or behind is None:
        return None
    entry, subentry = behind
    return {"agent": entity_id, "for": assistant.agent_entity(registry, entry.entry_id, subentry.subentry_id)}


class LenaTalking(LenaEntity, conversation.ConversationEntity):
    """Lena, spoken to."""

    _attr_unique_id = UNIQUE_ID
    _attr_translation_key = "talking"
    _attr_supports_streaming = True
    _attr_supported_features = conversation.ConversationEntityFeature.CONTROL

    def __init__(self, core: LenaCore) -> None:
        """On her device, beside her feelings and memory."""
        super().__init__(core)

    @property
    def available(self) -> bool:
        """While there's an agent of hers on a llama.cpp server to answer as."""
        return talking.agent_behind(self.hass) is not None

    @property
    def supported_languages(self) -> list[str] | Literal["*"]:
        """Whatever her model speaks, as her usual agent says."""
        return MATCH_ALL

    async def _async_handle_message(self, user_input: ConversationInput, chat_log: ChatLog) -> ConversationResult:
        """Answers one thing said to her: her prompt and tools as her agent ticks them, then her answer. A call for
        help, or an answer during an emergency, doesn't wait for her model, nor need it (emergency.py). What belongs to a
        game that's on goes to the game (games.py), and a wish for something on the screen is done at once (opening.py).
        With her server down or busy, Home Assistant does what it understands itself (simple_commands.py).
        """
        asking = user_input.as_llm_context(DOMAIN)
        who = self._core.asker(asking)
        together = self._core.together
        together.note(chat_log, user_input.device_id)
        if said := await self._core.emergency.heard(user_input.text, who, user_input.device_id):
            chat_log.async_add_assistant_content_without_tools(AssistantContent(agent_id=self.entity_id, content=said))
            return conversation.async_get_result_from_chat_log(user_input, chat_log)
        to_end = self._core.chatting.answered(user_input.device_id, user_input.text)
        self._core.talking.put_right(chat_log)
        if said := (
            await self._core.games.heard(user_input.text, user_input.device_id)
            or self._core.opening.heard(user_input.text, user_input.device_id)
        ):
            self._core.talked(who, user_input.device_id)  # as her prompt would (llm_api.py)
            self._core.briefings.hold(self._core)
            chat_log.async_add_assistant_content_without_tools(AssistantContent(agent_id=self.entity_id, content=said))
            return conversation.async_get_result_from_chat_log(user_input, chat_log)
        behind = talking.agent_behind(self.hass)
        if behind is None:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="no_agent_to_talk_with")
        entry, subentry = behind
        simple = self._core.simple_commands
        if not await simple.is_up(entry):
            self._core.talked(who, user_input.device_id)  # as her prompt would (llm_api.py)
            return await simple.without_her_model(user_input, chat_log)
        # Home Assistant keeps a conversation's prompt. It's written again for someone else, for someone who sounds
        # different than before (tone.py), in the middle of a story or a game, whose place in it isn't in the prompt it
        # started from (stories.py, games.py), and when it's time to bring a conversation she started to an end
        # (chatting.py). With several people it's about all of them, and written again only when somebody joins
        # (together.py). The voices and the tone keep note of what the prompt says, so both are always asked.
        people = together.people(user_input.device_id)
        everyone = listed(people) or who
        someone_new = self._core.voices.someone_new(chat_log.conversation_id, everyone, user_input.device_id)
        sounds_different = self._core.tone.changed(chat_log.conversation_id, user_input.device_id, bool(people))
        if (
            to_end
            or someone_new
            or sounds_different
            or self._core.stories.telling_on(user_input.device_id)
            or self._core.games.game_on(user_input.device_id)
        ):
            chat_log.llm_api = None
        elif everyone != who:
            self._core.talked(who, user_input.device_id)  # nobody's prompt is written for it, which would note it
        try:
            await chat_log.async_provide_llm_data(
                asking,
                subentry.data.get(CONF_LLM_HASS_API),
                subentry.data.get(CONF_PROMPT),
                user_input.extra_system_prompt,
            )
        except conversation.ConverseError as error:
            return error.as_conversation_result()
        script = together.script(chat_log, user_input.device_id)
        her_model = partial(talking.async_answer, self.hass, entry, subentry, self.entity_id, chat_log, script=script)
        if done := await simple.ask(her_model, user_input, chat_log):
            return done
        last = chat_log.content[-1]
        if isinstance(last, AssistantContent) and last.content:
            self._core.stories.told_in_answer(user_input.device_id, last.content)
        return conversation.async_get_result_from_chat_log(user_input, chat_log)
