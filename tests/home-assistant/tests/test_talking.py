"""What's spoken to her (conversation.lena_talking): answered by her agent's own settings without thinking first,
and put right when someone talks over her.
"""

import json
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

from homeassistant.components import conversation
from homeassistant.config_entries import ConfigEntryState, ConfigSubentry
from homeassistant.core import Context, HomeAssistant, SupportsResponse
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_mock_service

from custom_components.lena import assistant
from custom_components.lena.runtime import loaded_core

from .test_lena import setup_with_assist

TALKING = "conversation.lena_talking"


class Model:
    """Stands in for llama-server behind Home Assistant's OpenAI client: streams the answers it's given, one per
    request, and keeps what it was asked. An answer is text, or a tool call as (name, arguments).
    """

    def __init__(self, *answers: str | tuple[str, dict[str, Any]]) -> None:
        self.answers = list(answers)
        self.asked: list[dict[str, Any]] = []
        self.chat = SimpleNamespace(completions=self)

    async def create(self, **request: Any) -> Any:
        self.asked.append({**request, "messages": [dict(m) for m in request["messages"]]})
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        if not request.get("stream"):
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=answer))])
        return self._stream(answer)

    async def _stream(self, answer: str | tuple[str, dict[str, Any]]) -> Any:
        def chunk(finish: str | None = None, **delta: Any) -> Any:
            delta = {"role": "assistant", "content": None, "tool_calls": None, **delta}
            return SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(**delta), finish_reason=finish)])

        if isinstance(answer, tuple):
            function = SimpleNamespace(name=answer[0], arguments=json.dumps(answer[1]))
            yield chunk(tool_calls=[SimpleNamespace(index=0, id="call-1", function=function)])
            yield chunk("tool_calls")
            return
        for word in answer.split(" "):
            yield chunk(content=word + " ")
        yield chunk("stop")


def her_agent(unique_id: str | None = assistant.AGENT_UNIQUE_ID, **data: Any) -> ConfigSubentry:
    """Her llama.cpp agent, as her setup makes it."""
    return ConfigSubentry(
        data={**assistant.AGENT_SETTINGS, "chat_model": "gemma-4-12b-it-qat-q4_0", **data},
        subentry_type="conversation",
        title="Lena",
        unique_id=unique_id,
    )


def server(hass: HomeAssistant, model: Model, *agents: ConfigSubentry) -> MockConfigEntry:
    """A connected llama.cpp server with [agents], answering as [model]."""
    entry = MockConfigEntry(
        domain="llama_cpp",
        title="llama.cpp",
        data={"base_url": "http://llama-server:8080/v1", "api_key": "secret"},
        subentries_data=[a.as_dict() for a in agents],
    )
    entry.add_to_hass(hass)
    entry.mock_state(hass, ConfigEntryState.LOADED)
    entry.runtime_data = model
    return entry


async def say(hass: HomeAssistant, text: str, conversation_id: str | None = None) -> conversation.ConversationResult:
    """Speaks to her, as the pipeline does with what a display heard."""
    return await conversation.async_converse(hass, text, conversation_id, Context(), agent_id=TALKING)


def said(result: conversation.ConversationResult) -> str:
    return result.response.speech["plain"]["speech"].strip()


async def test_answers_without_thinking(hass: HomeAssistant) -> None:
    """A spoken question goes to her agent's model with thinking off for that request, her agent's own prompt
    and tools, and streaming even when the server was added without it. Her tools still run.
    """
    model = Model(("remember_fact", {"fact": "Alex's sister is called Mia"}), "Noted. Mia, then.")
    server(hass, model, her_agent())
    await setup_with_assist(hass)
    assert hass.states.get(TALKING).state == "unknown"  # there, and never spoken to yet
    result = await say(hass, "Remember my sister is called Mia")
    assert said(result) == "Noted. Mia, then."
    assert "Alex's sister is called Mia" in loaded_core(hass).memories()
    first, second = model.asked
    for request in (first, second):
        assert request["reasoning_effort"] == "none" and request["stream"] is True
        assert request["model"] == "gemma-4-12b-it-qat-q4_0"
    prompt = first["messages"][0]["content"]
    assert prompt.startswith(assistant.INSTRUCTIONS) and "## How you feel right now" in prompt
    assert "remember_fact" in {t["function"]["name"] for t in first["tools"]}
    assert [m["role"] for m in second["messages"]] == ["system", "user", "assistant", "tool"]


async def test_her_lines_without_thinking(hass: HomeAssistant, caplog: pytest.LogCaptureFixture) -> None:
    """What she says or writes by herself is asked of Lena writing without thinking first. What's worth thinking about
    goes to the agent as it is, and so does a line its server didn't answer; that it failed is logged once.
    """
    await setup_with_assist(hass)
    core = loaded_core(hass)
    assert core is not None
    model = Model('"Morning, you."', OSError("gone"), OSError("gone"), "Back again.")
    server(hass, model, her_agent(assistant.WRITER_UNIQUE_ID))
    hass.states.async_set("conversation.lena_writing", "unknown")
    asked = async_mock_service(
        hass,
        "conversation",
        "process",
        response={"response": {"response_type": "error", "speech": {"plain": {"speech": "Unable to get response"}}}},
        supports_response=SupportsResponse.ONLY,
    )
    with patch.object(assistant, "lena_writer", return_value="conversation.lena_writing"):
        assert await core.in_her_words("Greet them") == "Morning, you."
        assert model.asked[0]["reasoning_effort"] == "none" and not asked and not core.wordless
        for _ in range(2):
            assert await core.in_her_words("Greet them") is None
        assert len(asked) == 2 and core.wordless
        assert caplog.text.count("in her own words, so she says it plainly: Unable to get response") == 1
        assert await core.in_her_words("Greet them") == "Back again." and not core.wordless
        assert await core.in_her_words("Have a think", think=True) is None
        assert len(asked) == 3 and len(model.asked) == 4 and not core.wordless  # nothing of hers to say was lost


async def test_writes_at_once(hass: HomeAssistant) -> None:
    """Something someone's waiting to hear is asked of her model without thinking first, with who she is in front of
    it and no tools; without a server there's nothing, and whoever asks does it the slow way.
    """
    await setup_with_assist(hass)
    core = loaded_core(hass)
    assert core is not None and await core.at_once("Think of a story", 5) is None
    model = Model("An otter.", OSError("gone"))
    server(hass, model, her_agent())
    assert await core.at_once("Think of a story", 5) == "An otter."
    assert await core.at_once("Think of another", 5) is None
    request = model.asked[0]
    assert request["reasoning_effort"] == "none" and "tools" not in request and not request.get("stream")
    prompt = request["messages"][0]["content"]
    assert prompt.startswith(core.character) and prompt.endswith("Think of a story")


async def test_context_names_who_answers(hass: HomeAssistant, hass_client: Any) -> None:
    """The app learns which agent answers what's spoken and which one it stands for; without a llama.cpp agent of
    hers, there's none and the app uses her usual agent.
    """
    await setup_with_assist(hass)
    client = await hass_client()

    async def named() -> Any:
        return (await (await client.get("/api/lena/context")).json())["talking"]

    assert await named() is None
    assert hass.states.get(TALKING).state == "unavailable"
    # Home Assistant turns the problem into her answer, so whoever asked hears why.
    assert "There's no Lena agent" in said(await say(hass, "Hello"))

    llama = server(hass, Model(), her_agent(None, llm_hass_api=[]), her_agent(None))  # one you made, ticking Lena
    mine = list(llama.subentries.values())[1]
    er.async_get(hass).async_get_or_create(
        "conversation", "llama_cpp", mine.subentry_id, config_entry=llama, config_subentry_id=mine.subentry_id
    )
    found = await named()
    assert found["agent"] == TALKING and found["for"].startswith("conversation.llama_cpp")


async def test_problems_are_said(hass: HomeAssistant) -> None:
    """An agent that ticks something Home Assistant doesn't have any more."""
    llama = server(hass, Model(), her_agent())
    await setup_with_assist(hass)
    subentry = next(iter(llama.subentries.values()))
    hass.config_entries.async_update_subentry(llama, subentry, data={**subentry.data, "llm_hass_api": ["lena", "gone"]})
    result = await say(hass, "Hello")
    assert result.response.error_code is not None


async def test_cut_in(hass: HomeAssistant, hass_client: Any) -> None:
    """Talked over, her last answer becomes what was heard of it, once, whether she'd finished writing it or was
    stopped before a word; and her tools' work on the way stays in the conversation.
    """
    model = Model(
        "The kitchen light is on, and the oven has been on since four.",
        "Off it goes.",
        ("remember_fact", {"fact": "Alex takes tea"}),
        RuntimeError("stopped"),
        "Tea it is.",
        "Good.",
    )
    server(hass, model, her_agent())
    await setup_with_assist(hass)
    client = await hass_client()

    async def cut_in(conversation_id: str, heard: str) -> None:
        body = {"conversation_id": conversation_id, "heard": heard}
        assert (await client.post("/api/lena/cut_in", json=body)).status == 200

    def her_lines(request: dict[str, Any]) -> list[str]:
        return [m["content"].strip() for m in request["messages"] if m["role"] == "assistant" and m.get("content")]

    talk = (await say(hass, "What's on?")).conversation_id
    await cut_in(talk, "The kitchen light is on, and the oven")
    await say(hass, "Turn the oven off", talk)
    assert her_lines(model.asked[1]) == ["The kitchen light is on, and the oven—"]

    with pytest.raises(Exception, match="stopped"):
        await say(hass, "I take tea, by the way", talk)
    await cut_in(talk, "")
    await say(hass, "Did you get that?", talk)
    messages = model.asked[4]["messages"]
    assert her_lines(model.asked[4]) == ["The kitchen light is on, and the oven—", "Off it goes.", "…"]
    assert [m["role"] for m in messages[-4:]] == ["assistant", "tool", "assistant", "user"]
    await say(hass, "Good", talk)  # said once: nothing more is changed
    assert her_lines(model.asked[5])[-1] == "Tea it is."


async def test_cut_in_view(hass: HomeAssistant, hass_client: Any, hass_read_only_access_token: str) -> None:
    """What a display may send, and who may send it."""
    from custom_components.lena.talking import KEPT, MOST_HEARD

    entry = await setup_with_assist(hass)
    client = await hass_client()
    url = "/api/lena/cut_in"
    assert (await client.post(url, data="not json")).status == 400
    for body in ([], {}, {"conversation_id": 3}, {"conversation_id": ""}):
        assert (await client.post(url, json=body)).status == 400
    stranger = await hass_client(hass_read_only_access_token)
    assert (await stranger.post(url, json={"conversation_id": "a", "heard": "x"})).status == 403

    talking = loaded_core(hass).talking
    for number in range(KEPT + 5):
        await client.post(url, json={"conversation_id": f"talk-{number}", "heard": "x" * (MOST_HEARD + 1)})
    assert len(talking._cut) == KEPT and "talk-0" not in talking._cut
    assert len(talking._cut["talk-9"]) == MOST_HEARD

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert (await client.post(url, json={"conversation_id": "a"})).status == 404


async def test_nothing_to_put_right(hass: HomeAssistant) -> None:
    """A cut-in whose turn left no answer in the conversation changes nothing."""
    from custom_components.lena.talking import Talking

    log = conversation.ChatLog(hass, "talk")
    log.content += [conversation.UserContent("One"), conversation.UserContent("Two")]
    before = list(log.content)
    talking = Talking()
    talking.put_right(log)
    talking.cut_in("talk", "Well")
    talking.put_right(log)
    assert log.content == before
    log = conversation.ChatLog(hass, "new")
    log.content.append(conversation.UserContent("One"))
    talking.cut_in("new", "Well")
    talking.put_right(log)
    assert len(log.content) == 2
