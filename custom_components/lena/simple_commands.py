"""What's spoken to her still gets done when her AI server doesn't answer: the simple things, like lights, timers and
the shopping list, by Home Assistant's own understanding of commands (its built-in conversation agent), which needs
no model.

Her model always comes first, because only it is her. Home Assistant steps in when:

- **The server is down** (Home Assistant isn't connected to it, or it refuses, breaks or can't be reached). Then
  anything Home Assistant understands is done, and for the rest she says what's wrong and what she can still do.
  Once it's down, she asks the server for a sign of life before each question (is_up), so nobody waits for a
  server that isn't there, and she's back with the first question after it is.
- **The server is busy**: it has said nothing for PATIENCE_SECONDS. Then only a plain command, one Home Assistant
  understands to the word, is done without it, and the question to her model is dropped first, so it can't be done
  twice. Everything else goes on waiting: busy isn't down.

Nothing is ever tried a second time once her model has started to answer, because it may already have done it: when
the server stops halfway through a command, she says so (HALFWAY) and leaves the checking to whoever asked.

What was done stays in the conversation as Home Assistant's own tool calls, so she knows about it afterwards. Used by
conversation.lena_talking (conversation.py); a typed question goes to Home Assistant's llama.cpp agent, which has
nothing like this.
"""

import asyncio
from collections.abc import Callable, Coroutine
from dataclasses import replace
import logging
import re
from typing import TYPE_CHECKING, Any

from homeassistant.components import conversation, media_player
from homeassistant.components.conversation import (
    AssistantContent,
    ChatLog,
    ConversationInput,
    ConversationResult,
    UserContent,
)
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import intent

if TYPE_CHECKING:
    from .core import LenaCore

_LOGGER = logging.getLogger(__name__)

# How long her model may take to start answering before a plain command is done without it. It usually starts within
# a second or two; loading the model, or a long request of somebody else's, takes much longer.
PATIENCE_SECONDS = 8
# How long a server that was down gets to show it's back, while someone waits.
SIGN_OF_LIFE_SECONDS = 2

# Home Assistant's own small talk ("Hello from Home Assistant"): never hers to say.
SMALL_TALK = {intent.INTENT_RESPOND}
# What her model does better when it's only busy: Home Assistant's own voice assistants leave these to a model too.
BETTER_ASKED = SMALL_TALK | {intent.INTENT_GET_STATE, media_player.INTENT_MEDIA_SEARCH_AND_PLAY}

THE_LIST = re.compile(r"\bshopping list\b|(?<=\bthe )list\b|(?<=\bmy )list\b", re.IGNORECASE)

CANNOT = (
    "My AI server isn't answering, so I can only do simple things right now: switch lights and other devices, "
    "set timers, add to your lists, and tell you the time or the weather."
)
# Home Assistant didn't understand it, or knows nothing by that name. Its own words for the second don't help: it takes
# "tell me a joke" for a device called "a joke".
NOT_UNDERSTOOD = {intent.IntentResponseErrorCode.NO_INTENT_MATCH, intent.IntentResponseErrorCode.NO_VALID_TARGETS}

HELLO = "I'm here, but my AI server isn't answering, so I can't really talk."
STILL_CANNOT = "I can't work that one out while my AI server is down."
WENT_WRONG = "That didn't work."  # instead of Home Assistant's own words for an error it didn't expect
ONLY_SIMPLE = "My AI server isn't answering, so it's just simple things for now."
HALFWAY = "My AI server stopped answering halfway through, so check whether that went through."


def is_outage(error: BaseException) -> bool:
    """Whether [error], from Home Assistant's llama.cpp code, means the server can't answer now, rather than that it
    didn't like the question (a prompt too long, a model it doesn't have), which its own message says best.
    """
    # Imported here: only an install with a llama.cpp server has the OpenAI package.
    from openai import APIConnectionError, APIStatusError

    cause = error.__cause__
    if isinstance(cause, APIStatusError):
        # A reverse proxy whose llama-server container is stopped answers 404 itself, in words; llama-server's own
        # errors are JSON.
        gone = cause.status_code == 404 and not isinstance(cause.body, dict)
        return gone or cause.status_code == 429 or cause.status_code >= 500
    return isinstance(cause, APIConnectionError)  # a timeout is one of these too


@callback
def _speech(response: intent.IntentResponse) -> str:
    """What Home Assistant answers; "Okay." where it says nothing ("never mind")."""
    return str(response.speech.get("plain", {}).get("speech") or "Okay.")


@callback
def _sentence(text: str) -> str:
    """Home Assistant's answer as a sentence, to put another after it ("Turned off the light" has no full stop)."""
    return text if text[-1] in ".!?…" else f"{text}."


class SimpleCommands:
    """Whether her server answers, and what she does without it."""

    def __init__(self, hass: HomeAssistant, core: LenaCore) -> None:
        """It answers until it doesn't."""
        self.hass = hass
        self.core = core
        self.down = False  # her server didn't answer when she last asked it
        self._said_so = False  # she's told someone since it went down

    # ---- Is her server there? ------------------------------------------------------------------

    async def is_up(self, server: ConfigEntry) -> bool:
        """Whether to ask her model at all. Costs nothing while the server answers; one that was down is first asked
        for its models, which llama-server answers at once whatever else it's doing.
        """
        if server.state is not ConfigEntryState.LOADED:
            self._went_down("Home Assistant isn't connected to it")
            return False
        if not self.down:
            return True
        from openai import OpenAIError

        try:
            await server.runtime_data.with_options(timeout=SIGN_OF_LIFE_SECONDS, max_retries=0).models.list()
        except OpenAIError:
            return False
        return True  # it's there; whether it answers shows when it's asked

    @callback
    def _went_down(self, why: object) -> None:
        """Her server doesn't answer: logged once, until it answers again."""
        if not self.down:
            self.down = True
            self._said_so = False
            _LOGGER.info("Her llama.cpp server doesn't answer (%s); she does simple commands without it", why)

    @callback
    def _came_back(self) -> None:
        """Her model started an answer."""
        if self.down:
            self.down = False
            _LOGGER.info("Her llama.cpp server answers again")

    # ---- Asking her model, with this behind it ----------------------------------------------------

    async def ask(
        self,
        her_model: Callable[[Callable[[], None]], Coroutine[Any, Any, None]],
        user_input: ConversationInput,
        chat_log: ChatLog,
    ) -> ConversationResult | None:
        """Has [her_model] answer the last message in [chat_log]; it's given what to call when the first of the
        answer arrives. None once it has answered, or the answer when this did the asking instead. Raises what
        the model's code raises when the server isn't what's wrong.
        """
        before = len(chat_log.content)
        begun = False
        news = asyncio.Event()  # her model began, or gave up

        @callback
        def first_word() -> None:
            nonlocal begun
            begun = True
            self._came_back()
            news.set()

        # A background task, so Home Assistant can stop without waiting for an answer.
        answer = self.hass.async_create_background_task(her_model(first_word), "Lena's spoken answer")
        answer.add_done_callback(lambda _: news.set())
        try:
            try:
                async with asyncio.timeout(PATIENCE_SECONDS):
                    await news.wait()
            except TimeoutError:
                if await self._understands(user_input, chat_log) and not news.is_set():
                    answer.cancel()
                    await asyncio.wait({answer})
                    if done := await self._do_to_the_word(user_input, chat_log):
                        _LOGGER.debug("Her model was busy, so Home Assistant did a plain command")
                        return done
                    # Understood, but there was nothing to do it to: her model may see what was meant.
                    answer = self.hass.async_create_background_task(her_model(first_word), "Lena's spoken answer")
            await answer
        except HomeAssistantError as error:
            outage = is_outage(error)
            if outage:
                self._went_down(error)
            if begun:
                did_something = any(content.role == "tool_result" for content in chat_log.content[before:])
                if outage and did_something:
                    return self._say(HALFWAY, user_input, chat_log)
                raise
            if outage:
                return await self.without_her_model(user_input, chat_log)
            if done := await self._do_to_the_word(user_input, chat_log):
                return done
            raise
        finally:
            answer.cancel()  # someone cut in or gave up; an answer that's finished doesn't notice
        return None

    # ---- Without her model ---------------------------------------------------------------------

    async def without_her_model(self, user_input: ConversationInput, chat_log: ChatLog) -> ConversationResult:
        """Her server is down: does what was asked if Home Assistant understands it, and says so; else says what's
        wrong and what she can still do.
        """
        heard = self._with_her_list(user_input)
        if await self._is_small_talk(heard, chat_log):
            return self._say(HELLO, user_input, chat_log)
        cannot = STILL_CANNOT if self._said_so else CANNOT  # the whole story once, then short
        # In this same conversation, so what's done is in it, and "turn it off again" is understood. Home Assistant
        # adds a question that isn't the last one there, and two in a row are an error to some models, so its last one
        # is what's asked for as long as this takes.
        asked = len(chat_log.content) - 1
        question = chat_log.content[asked]
        chat_log.content[asked] = UserContent(heard.text)
        result = await conversation.async_converse(
            self.hass,
            heard.text,
            chat_log.conversation_id,
            heard.context,
            language=heard.language,
            agent_id=conversation.HOME_ASSISTANT_AGENT,
            device_id=heard.device_id,
            satellite_id=heard.satellite_id,
        )
        chat_log.content[asked] = question
        said = _speech(result.response)
        if result.response.error_code in NOT_UNDERSTOOD:
            # People talking with each other don't need to hear it after everything they say (together.py).
            said = "" if self._said_so and self.core.together.may_be_quiet(user_input.device_id) else cannot
        else:
            if result.response.error_code is intent.IntentResponseErrorCode.UNKNOWN:
                said = WENT_WRONG
            if not self._said_so:
                said = f"{_sentence(said)} {ONLY_SIMPLE}"  # once: after that, she just does it
        self._said_so = True
        last = chat_log.content[-1]
        if isinstance(last, AssistantContent):
            chat_log.content[-1] = replace(last, content=said)  # what she said is what the conversation has
        return self._said(result.response, said, chat_log)

    async def _do_to_the_word(self, user_input: ConversationInput, chat_log: ChatLog) -> ConversationResult | None:
        """Does what was asked when it's word for word a command Home Assistant knows, for a device it can see, and
        not one that's BETTER_ASKED; None when it isn't, with nothing done.
        """
        response = await conversation.async_handle_intents(
            self.hass,
            self._with_her_list(user_input),
            chat_log,
            intent_filter=lambda match: match.intent.name in BETTER_ASKED,
        )
        if response is None:
            return None
        said = _speech(response)
        chat_log.async_add_assistant_content_without_tools(AssistantContent(user_input.agent_id, said))
        return self._said(response, said, chat_log)

    async def _matches(self, user_input: ConversationInput, chat_log: ChatLog) -> set[str]:
        """The commands Home Assistant hears in this, word for word, without doing any of them."""
        found: set[str] = set()

        def only_look(match: Any) -> bool:
            found.add(match.intent.name)
            return True  # filtered out, so it isn't done

        await conversation.async_handle_intents(self.hass, user_input, chat_log, intent_filter=only_look)
        return found

    async def _understands(self, user_input: ConversationInput, chat_log: ChatLog) -> bool:
        """Whether this is a plain command, to do without her model when that's busy."""
        return bool(await self._matches(self._with_her_list(user_input), chat_log) - BETTER_ASKED)

    async def _is_small_talk(self, user_input: ConversationInput, chat_log: ChatLog) -> bool:
        """Whether Home Assistant would answer this with small talk of its own."""
        found = await self._matches(user_input, chat_log)
        return bool(found) and found <= SMALL_TALK

    @callback
    def _with_her_list(self, user_input: ConversationInput) -> ConversationInput:
        """What was said, with "the shopping list" and "the list" by the name of her shopping list
        ("Groceries"): her model is told which one it is (around.py), Home Assistant isn't.
        """
        if (shopping := self.core.papers.shopping_list()) is None:
            return user_input
        return replace(user_input, text=THE_LIST.sub(lambda _: shopping[0], user_input.text))

    # ---- Saying it ------------------------------------------------------------------------------

    @callback
    def _say(self, said: str, user_input: ConversationInput, chat_log: ChatLog) -> ConversationResult:
        """Her own words, instead of something Home Assistant did."""
        chat_log.async_add_assistant_content_without_tools(AssistantContent(user_input.agent_id, said))
        return self._said(intent.IntentResponse(language=user_input.language), said, chat_log)

    @callback
    def _said(self, response: intent.IntentResponse, said: str, chat_log: ChatLog) -> ConversationResult:
        """[said] as the answer to this turn."""
        response.async_set_speech(said)
        return ConversationResult(response=response, conversation_id=chat_log.conversation_id)
