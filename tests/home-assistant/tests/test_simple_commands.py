"""What's spoken to her while her llama.cpp server is down or busy: Home Assistant does the simple things, nothing is
done twice, and she says what's wrong.
"""

import asyncio
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

from homeassistant.components import conversation
from homeassistant.components.homeassistant.exposed_entities import async_expose_entity
from homeassistant.components.todo import TodoItem, TodoListEntity, TodoListEntityFeature
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.setup import async_setup_component
import httpx2
import openai
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_mock_service

from custom_components.lena import simple_commands
from custom_components.lena.runtime import loaded_core
from custom_components.lena.simple_commands import CANNOT, HALFWAY, HELLO, ONLY_SIMPLE, STILL_CANNOT, WENT_WRONG

from .test_lena import OPTIONS, setup_with_assist
from .test_talking import Model, her_agent, said, say, server

REQUEST = httpx2.Request("POST", "http://llama-server:8080/v1/chat/completions")
LAMP = "light.reading_lamp"


def refused() -> openai.APIConnectionError:
    """Nothing listens at the server's address."""
    return openai.APIConnectionError(request=REQUEST)


def status(code: int, body: object) -> openai.APIStatusError:
    """The server, or a proxy in front of it, answered with an error."""
    return openai.APIStatusError("No", response=httpx2.Response(code, request=REQUEST), body=body)


class Server(Model):
    """llama-server as Model has it, that can also be asked for its models: [up] says whether it answers that."""

    def __init__(self, *answers: Any) -> None:
        super().__init__(*answers)
        self.up = True
        self.signs_of_life = 0
        self.models = SimpleNamespace(list=self._models)

    def with_options(self, **options: Any) -> Server:
        assert options == {"timeout": simple_commands.SIGN_OF_LIFE_SECONDS, "max_retries": 0}
        return self

    async def _models(self) -> list[str]:
        self.signs_of_life += 1
        if not self.up:
            raise refused()
        return ["gemma"]


class Stalled(Server):
    """A server that takes the question and says nothing until it's let go."""

    def __init__(self, *answers: Any) -> None:
        super().__init__(*answers)
        self.go = asyncio.Event()
        self.dropped = 0

    async def create(self, **request: Any) -> Any:
        try:
            await self.go.wait()
        except asyncio.CancelledError:
            self.dropped += 1
            raise
        return await super().create(**request)


@pytest.fixture(name="switched")
async def fixture_switched(hass: HomeAssistant) -> list[ServiceCall]:
    """A reading lamp that Assist may use, and what's switched on it."""
    for component in ("homeassistant", "conversation", "light", "intent"):
        assert await async_setup_component(hass, component, {})
    hass.states.async_set(LAMP, "off", {"friendly_name": "Reading lamp"})
    async_expose_entity(hass, "conversation", LAMP, True)
    calls = async_mock_service(hass, "light", "turn_on")
    return calls


@pytest.fixture(name="impatient")
def fixture_impatient() -> Any:
    """She waits a moment for a busy server instead of seconds."""
    with patch.object(simple_commands, "PATIENCE_SECONDS", 0.05):
        yield


async def test_down(hass: HomeAssistant, switched: list[ServiceCall], caplog: pytest.LogCaptureFixture) -> None:
    """A server that stops answering: commands are done and she says why it's only those, once. Then she asks for a
    sign of life first, and she's herself again with the first question after it's back.
    """
    caplog.set_level("INFO", "custom_components.lena.simple_commands")
    model = Server(refused(), "Back. Miss me?", "Clearly.")
    model.up = False
    server(hass, model, her_agent())
    await setup_with_assist(hass)

    first = await say(hass, "Turn on the reading lamp")
    assert said(first) == f"Turned on the light. {ONLY_SIMPLE}"
    assert len(switched) == 1 and first.response.error_code is None
    talk = first.conversation_id
    assert said(await say(hass, "Turn on the reading lamp", talk)) == "Turned on the light"
    assert said(await say(hass, "Tell me a joke", talk)) == STILL_CANNOT
    assert said(await say(hass, "Hello", talk)) == HELLO
    assert said(await say(hass, "Never mind", talk)) == "Okay."
    assert len(switched) == 2 and len(model.asked) == 1 and model.signs_of_life == 4

    model.up = True
    assert said(await say(hass, "Are you there?", talk)) == "Back. Miss me?"
    # What was done without her is in the conversation, in the words that were said.
    messages = model.asked[1]["messages"]
    assert [m["role"] for m in messages[1:5]] == ["user", "assistant", "tool", "assistant"]
    assert messages[2]["tool_calls"][0]["function"]["name"] == "HassTurnOn"
    assert messages[4]["content"] == f"Turned on the light. {ONLY_SIMPLE}"
    assert said(await say(hass, "Yes", talk)) == "Clearly." and model.signs_of_life == 5
    assert caplog.text.count("doesn't answer") == 1 and caplog.text.count("answers again") == 1


async def test_not_connected(hass: HomeAssistant, switched: list[ServiceCall]) -> None:
    """Home Assistant started while the server was down: the same, without asking it anything. She still notes who
    she talked with, and what she can't do is said in full once.
    """
    model = Server()
    llama = server(hass, model, her_agent())
    await setup_with_assist(hass)
    llama.mock_state(hass, ConfigEntryState.SETUP_RETRY)
    core = loaded_core(hass)
    assert core is not None
    core.talking_on = None
    assert said(await say(hass, "What's the capital of France?")) == CANNOT
    assert said(await say(hass, "Turn on the reading lamp")) == "Turned on the light"
    assert core.talking_on is not None and not model.asked and not model.signs_of_life and len(switched) == 1


async def test_what_home_assistant_cannot_do(hass: HomeAssistant, switched: list[ServiceCall]) -> None:
    """Something it knows nothing by the name of, a timer on a device without them, and an error it didn't expect."""
    llama = server(hass, Server(), her_agent())
    await setup_with_assist(hass)
    llama.mock_state(hass, ConfigEntryState.SETUP_RETRY)
    assert said(await say(hass, "Turn on the garage light")) == CANNOT
    assert said(await say(hass, "Turn on the garage light")) == STILL_CANNOT
    assert said(await say(hass, "Set a timer for ten minutes")) == "Sorry, timers are not supported on this device"
    # Without Home Assistant's shopping list or one chosen in her options, its answer is "Unknown intent ...".
    assert said(await say(hass, "Add milk to the shopping list")) == WENT_WRONG
    assert not switched


@pytest.mark.parametrize(
    ("problem", "outage"),
    [
        (refused(), True),
        (openai.APITimeoutError(request=REQUEST), True),
        (status(503, {"message": "Loading model"}), True),
        (status(502, "Bad Gateway"), True),
        (status(429, {"message": "Too many"}), True),
        (status(404, "404 page not found"), True),  # a proxy whose llama-server is stopped
        (status(404, {"message": "model not found"}), False),
        (status(400, {"message": "the request exceeds the available context size"}), False),
    ],
)
async def test_what_counts_as_down(
    hass: HomeAssistant, switched: list[ServiceCall], problem: Exception, outage: bool
) -> None:
    """A server that can't answer is down; one that didn't like the question isn't, and says so itself. A plain
    command is done either way.
    """
    server(hass, Server(problem, problem), her_agent())
    await setup_with_assist(hass)
    answer = said(await say(hass, "Tell me a joke"))
    core = loaded_core(hass)
    assert core is not None and core.simple_commands.down is outage
    assert (answer == CANNOT) is outage and answer
    assert said(await say(hass, "Turn on the reading lamp")) == "Turned on the light"
    assert len(switched) == 1


async def test_busy(hass: HomeAssistant, switched: list[ServiceCall], impatient: None) -> None:
    """A server that takes long to start: a plain command is done without it, once, and the question to it is dropped.
    Anything else waits for her, and so does what Home Assistant would answer in its own way.
    """
    model = Stalled("Hello yourself.", "It's on.")
    server(hass, model, her_agent())
    await setup_with_assist(hass)
    assert said(await say(hass, "Turn on the reading lamp")) == "Turned on the light"
    assert len(switched) == 1 and model.dropped == 1 and not model.asked

    for question, answer in (("Hello", "Hello yourself."), ("Is the reading lamp on?", "It's on.")):
        model.go.clear()
        asking = hass.async_create_task(say(hass, question))
        await asyncio.sleep(0.2)
        assert not asking.done()
        model.go.set()
        assert said(await asking) == answer
    core = loaded_core(hass)
    assert core is not None and not core.simple_commands.down and model.dropped == 1


async def test_busy_and_nothing_to_do_it_to(hass: HomeAssistant, switched: list[ServiceCall], impatient: None) -> None:
    """Understood, but there's nothing it fits: her model is asked again, and answers."""
    model = Stalled("There's no blind in here.")
    server(hass, model, her_agent())
    await setup_with_assist(hass)
    real = conversation.async_handle_intents

    async def finds_nothing(*args: Any, intent_filter: Any, **kwargs: Any) -> Any:
        if intent_filter.__name__ == "only_look":
            return await real(*args, intent_filter=intent_filter, **kwargs)
        model.go.set()
        return None

    with patch.object(conversation, "async_handle_intents", finds_nothing):
        assert said(await say(hass, "Turn on the reading lamp")) == "There's no blind in here."
    assert model.dropped == 1 and len(model.asked) == 1 and not switched


async def test_begun_is_never_repeated(hass: HomeAssistant, switched: list[ServiceCall]) -> None:
    """The server stops after her model has done something: it isn't done again, and she says to check. When it had
    only begun to speak, that's an error as before.
    """
    model = Server(("remember_fact", {"fact": "Alex likes the reading lamp on"}), refused())
    server(hass, model, her_agent())
    await setup_with_assist(hass)
    assert said(await say(hass, "Turn on the reading lamp")) == HALFWAY
    assert not switched and len(model.asked) == 2

    async def breaks_off(answer: Any) -> Any:
        delta = SimpleNamespace(role="assistant", content="Well, ", tool_calls=None)
        yield SimpleNamespace(choices=[SimpleNamespace(delta=delta, finish_reason=None)])
        raise refused()

    model.answers.append("Well, it's on.")
    model._stream = breaks_off  # type: ignore[method-assign]
    assert "cannot_connect" in said(await say(hass, "Turn on the reading lamp"))
    assert not switched


async def test_cut_in_while_waiting(hass: HomeAssistant, switched: list[ServiceCall]) -> None:
    """Whoever asked gives up: the question to her model is dropped too."""
    model = Stalled("Too late.")
    server(hass, model, her_agent())
    await setup_with_assist(hass)
    asking = asyncio.create_task(say(hass, "Tell me a story"))
    await asyncio.sleep(0.05)
    asking.cancel()
    with pytest.raises(asyncio.CancelledError):
        await asking
    await asyncio.sleep(0)
    assert model.dropped == 1


class Groceries(TodoListEntity):
    """The household's shopping list, under a name of its own."""

    _attr_name = "Groceries"
    _attr_unique_id = "groceries"
    _attr_supported_features = TodoListEntityFeature.CREATE_TODO_ITEM

    def __init__(self) -> None:
        self._attr_todo_items: list[TodoItem] = []

    async def async_create_todo_item(self, item: TodoItem) -> None:
        self._attr_todo_items = [*(self._attr_todo_items or []), item]


async def test_the_shopping_list(hass: HomeAssistant, switched: list[ServiceCall]) -> None:
    """ "The shopping list" and "the list" are the list chosen in her options, whatever it's called."""
    assert await async_setup_component(hass, "todo", {})
    groceries = Groceries()
    await hass.data["todo"].async_add_entities([groceries])
    async_expose_entity(hass, "conversation", groceries.entity_id, True)
    model = Server("Milk and eggs.")
    llama = server(hass, model, her_agent())
    await setup_with_assist(hass, {**OPTIONS, "shopping_list": groceries.entity_id})
    llama.mock_state(hass, ConfigEntryState.SETUP_RETRY)
    first = await say(hass, "Add milk to the shopping list")
    assert said(first) == f"Added milk. {ONLY_SIMPLE}"
    assert said(await say(hass, "Put eggs on my list", first.conversation_id)) == "Added eggs"
    assert [item.summary for item in groceries.todo_items or []] == ["Milk", "Eggs"]
    # In the conversation it's what was said, once: some models refuse two questions in a row.
    llama.mock_state(hass, ConfigEntryState.LOADED)
    await say(hass, "What did I add?", first.conversation_id)
    questions = [m["content"] for m in model.asked[0]["messages"] if m["role"] == "user"]
    assert questions == ["Add milk to the shopping list", "Put eggs on my list", "What did I add?"]


async def test_a_timer_on_her_display(hass: HomeAssistant, switched: list[ServiceCall]) -> None:
    """A timer asked for on one of her displays is set there, by Home Assistant's own timers."""
    llama = server(hass, Server(), her_agent())
    await setup_with_assist(hass)
    llama.mock_state(hass, ConfigEntryState.SETUP_RETRY)
    display = MockConfigEntry(domain="test")
    display.add_to_hass(hass)
    from homeassistant.components.intent import async_register_timer_handler
    from homeassistant.helpers import device_registry as dr

    device = dr.async_get(hass).async_get_or_create(config_entry_id=display.entry_id, identifiers={("test", "wall")})
    started: list[Any] = []
    async_register_timer_handler(hass, device.id, lambda event, timer: started.append(timer.seconds))
    result = await conversation.async_converse(
        hass, "Set a timer for ten minutes", None, _context(), agent_id="conversation.lena_talking", device_id=device.id
    )
    assert started == [600] and said(result).startswith("Timer")


def _context() -> Any:
    from homeassistant.core import Context

    return Context()
