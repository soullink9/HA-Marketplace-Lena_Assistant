"""Talking with several people at once (together.py): who's in the conversation, who said what, and staying out of it."""

from collections.abc import AsyncGenerator
from datetime import timedelta
from types import SimpleNamespace
from typing import Any

from homeassistant.components import conversation
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import Context, HomeAssistant
from homeassistant.util import dt as dt_util
import pytest

from custom_components.lena import speaker, together
from custom_components.lena.core import LenaCore
from custom_components.lena.simple_commands import CANNOT

from .test_speaker import MODEL, SIZE, _asking, _lena, llm_tool, sentences, voice
from .test_talking import TALKING, Model, her_agent, said, server

ALEX, SAM, KIM, STRANGER = 1, 2, 3, 5


class Kitchen:
    """The kitchen tablet, with people around it whose voices she knows."""

    def __init__(self, hass: HomeAssistant, core: LenaCore, client: Any, device_id: str) -> None:
        self.hass = hass
        self.core = core
        self.client = client
        self.device_id = device_id
        self.conversation_id: str | None = None

    async def hear(self, *people: int, seconds: float = 3, **body: Any) -> dict[str, Any]:
        """Hears one person, or several right after each other, whose mixed voiceprint is the middle of theirs."""
        prints = [voice(p, 9) for p in people]
        mixed = [sum(column) for column in zip(*prints, strict=True)]
        stretches = [p for p in prints for _ in range(2)]
        sent = {
            "model": MODEL,
            "print": mixed,
            "seconds": seconds,
            "stretches": stretches,
            "spoken": True,
            "quiet": True,
        }
        response = await self.client.post("/api/lena/display/voice", json={"id": "kitchen-tab", **sent, **body})
        assert response.status == 200
        return await response.json()

    async def ask(self, text: str) -> str:
        """What she answers to that, in the same conversation."""
        result = await conversation.async_converse(
            self.hass, text, self.conversation_id, Context(), agent_id=TALKING, device_id=self.device_id
        )
        self.conversation_id = result.conversation_id
        return said(result)

    async def say(self, person: int, text: str, **body: Any) -> str:
        """[person] says something to her there."""
        await self.hear(person, **body)
        return await self.ask(text)


async def _kitchen(hass: HomeAssistant, hass_client: Any, model: Model) -> Kitchen:
    """The kitchen tablet, with Alex's, Sam's and Kim's voices learned and [model] answering."""
    server(hass, model, her_agent())
    core, client, device_id = await _lena(hass, hass_client)
    for name, person in (("Alex", ALEX), ("Sam", SAM), ("Kim", KIM)):
        await core.voices.async_learn(name, MODEL, sentences(person))
    return Kitchen(hass, core, client, device_id)


def _who(answer: dict[str, Any]) -> tuple[str | None, list[str], list[str]]:
    """Who it was, everyone in that turn when it's more than one, and everyone in the conversation."""
    return answer["person"], answer["several"], answer["together"]


def _faint(person: int, alike: float) -> dict[str, Any]:
    """A voice only this much like [person]'s, and otherwise like nobody's."""
    heard = [0.0] * SIZE
    heard[person], heard[-1] = alike, (1 - alike**2) ** 0.5
    return {"print": heard, "stretches": []}


def _read(request: dict[str, Any], role: str = "user") -> list[str]:
    """What the model read of what [role] said."""
    said = (m["content"] for m in request["messages"] if m["role"] == role)
    return [words.removesuffix(together.STILL_AMONG_THEM).strip() for words in said]


def test_several_voices() -> None:
    """Two people in one turn, in the order they spoke; one person, or one and a voice she doesn't know, isn't."""
    known = {name: v for name, p in (("Alex", ALEX), ("Sam", SAM)) if (v := speaker.unit(voice(p))) is not None}
    a, s, stranger = voice(ALEX, 2), voice(SAM, 2), voice(STRANGER, 2)
    assert speaker.several([s, s, a], known) == ("Sam", "Alex")
    assert speaker.several([a, a], known) == ()
    assert speaker.several([a, stranger, "noise", None], known) == ()
    between = [x + y for x, y in zip(a, s, strict=True)]
    assert speaker.several([a, between, a], known) == ()
    assert speaker.several([s, a[:-1]], known) == ()  # from two different models
    assert speaker.several("no", known) == speaker.several(None, known) == speaker.several([a, s], {}) == ()


async def test_someone_joins_in(hass: HomeAssistant, hass_client: Any) -> None:
    """Alone it's a conversation like any other. Once a second person speaks, her model reads who said what, from the
    start, and her prompt is about both; it's written again only when somebody joins.
    """
    model = Model("Noted.", "Hi Sam.", "I know, Alex.", "Still here, Sam.", "Kim too.")
    kitchen = await _kitchen(hass, hass_client, model)
    assert _who(await kitchen.hear(ALEX)) == ("Alex", [], [])
    await kitchen.ask("I moved the bins")
    assert _who(await kitchen.hear(SAM)) == ("Sam", [], ["Alex", "Sam"])
    await kitchen.ask("Hello")
    await kitchen.say(ALEX, "That's Sam")
    await kitchen.say(SAM, "Still there?")
    await kitchen.say(KIM, "Me too")

    alone, both, third, fourth, all_three = model.asked
    assert "You know it's Alex by their voice" in alone["messages"][0]["content"]
    assert _read(alone) == ["I moved the bins"]
    prompt = both["messages"][0]["content"]
    assert "You're talking with several people at once: Alex and Sam." in prompt and together.QUIET in prompt
    assert "“Alex?” is probably Alex" in prompt and "“Alex, then Sam” is both of them" in prompt
    assert "by their voice. That can be wrong" not in prompt and "You're talking with Sam" not in prompt
    assert _read(both) == ["Alex: I moved the bins", "Sam: Hello"]
    assert _read(fourth) == ["Alex: I moved the bins", "Sam: Hello", "Alex: That's Sam", "Sam: Still there?"]
    # Whoever speaks, the prompt stays as it was, so the server needn't read it again, until someone new does.
    assert both["messages"][0] == third["messages"][0] == fourth["messages"][0]
    assert "Alex, Sam and Kim" in all_three["messages"][0]["content"]
    # Each of them has talked with her now, though the prompt wasn't written for them.
    assert set(kitchen.core.presence["talks"]) == {"Alex", "Sam", "Kim"}


async def test_whose_words_they_are(hass: HomeAssistant, hass_client: Any) -> None:
    """ "Me" is whoever is talking now, and nobody when it was two people at once, or a voice she can't tell."""
    model = Model("Hi.", "Hi both.", "Noted.", "Who?", "Hm?")
    kitchen = await _kitchen(hass, hass_client, model)
    core, asking = kitchen.core, _asking(kitchen.device_id)
    await kitchen.say(ALEX, "Hi")
    await kitchen.say(SAM, "Hi from me")
    await kitchen.hear(ALEX)
    saved = await llm_tool(hass, asking, "remember_fact", {"fact": "Alex hates olives.", "about": "Alex"})
    assert saved["about"] == "Alex" and core.memory[-1]["by"] == "Alex"
    await kitchen.ask("I hate olives")

    assert (await kitchen.hear(SAM, ALEX))["person"] is None
    assert core.asker(asking) is None
    await kitchen.ask("Pizza! No, tacos")
    # "Yes" is too short to tell. With one person it'd be theirs; here it could be anyone's.
    assert (await kitchen.hear(SAM, seconds=0.4))["person"] is None
    await kitchen.ask("Yes")
    assert _read(model.asked[-1])[-3:] == ["Alex: I hate olives", "Sam, then Alex: Pizza! No, tacos", "Someone: Yes"]


async def test_two_at_once_from_the_start(hass: HomeAssistant, hass_client: Any) -> None:
    """Two people answering together are a conversation with both at once."""
    model = Model("Both, then.")
    kitchen = await _kitchen(hass, hass_client, model)
    assert _who(await kitchen.hear(ALEX, KIM)) == (None, ["Alex", "Kim"], ["Alex", "Kim"])
    await kitchen.ask("Tea please. And one for me")
    assert _read(model.asked[0]) == ["Alex, then Kim: Tea please. And one for me"]


async def test_nearly_sure(hass: HomeAssistant, hass_client: Any) -> None:
    """Someone at the table she's nearly sure of keeps their name, with a question mark; nobody joins on that, nothing is
    in their name, and her prompt isn't written again for it.
    """
    model = Model("Hi.", "Hi Sam.", "Tacos?", "Who's that?", "Pizza it is.", "Hm?")
    kitchen = await _kitchen(hass, hass_client, model)
    await kitchen.say(ALEX, "Hello")
    await kitchen.say(SAM, "Hello")
    assert (await kitchen.hear(SAM, **_faint(SAM, 0.38)))["maybe"] == "Sam"
    assert kitchen.core.asker(_asking(kitchen.device_id)) is None
    await kitchen.ask("Tacos")
    assert model.asked[-1]["messages"][-1]["content"] == "Sam?: Tacos" + together.NOT_SURE.format(name="Sam")
    assert _who(await kitchen.hear(KIM, **_faint(KIM, 0.38))) == (None, [], ["Alex", "Sam"])
    await kitchen.ask("Me too")
    # Alone it'd still be Sam, who just spoke. Among several it could be anyone.
    await kitchen.say(SAM, "Pizza, then")
    await kitchen.say(SAM, "Or not", **_faint(SAM, 0.31))
    assert _read(model.asked[-1])[2:] == ["Sam?: Tacos", "Someone: Me too", "Sam: Pizza, then", "Someone: Or not"]
    assert model.asked[1]["messages"][0] == model.asked[-1]["messages"][0]


async def test_learns_nothing_from_two_at_once(hass: HomeAssistant, hass_client: Any) -> None:
    """A turn that's mostly Sam's, with Alex at the end of it, isn't how Sam sounds, nor added to what comes next."""
    kitchen = await _kitchen(hass, hass_client, Model())
    voices = kitchen.core.voices
    await kitchen.hear(SAM, ALEX, print=voice(SAM, 9))
    turn = voices.turn(kitchen.device_id)
    assert turn is not None and turn.several == ("Sam", "Alex") and turn.voice is None
    assert "everyday" not in voices.known["Sam"]
    await kitchen.hear(SAM)
    assert voices.known["Sam"]["everyday"]["turns"] == 1


async def test_stays_out_of_it(hass: HomeAssistant, hass_client: Any) -> None:
    """What wasn't for her gets no answer at all, and she remembers that she let it pass."""
    model = Model("Hi.", "Hi Sam.", "[quiet]", "Lena: Six o'clock.", "[Quiet] Not for me.")
    kitchen = await _kitchen(hass, hass_client, model)
    await kitchen.say(ALEX, "Hello")
    await kitchen.say(SAM, "Hello")
    assert await kitchen.say(ALEX, "Sam, pass me the salt") == ""
    assert await kitchen.say(SAM, "Lena, when's dinner?") == "Six o'clock."  # without the name she began with
    assert _read(model.asked[3], "assistant") == ["Hi.", "Hi Sam.", "[quiet]"]
    assert await kitchen.say(ALEX, "Told you") == ""


async def test_an_older_app(hass: HomeAssistant, hass_client: Any) -> None:
    """One that would say that she said nothing: she isn't told that she can stay out of it."""
    model = Model("Hi.", "Hi Sam.")
    kitchen = await _kitchen(hass, hass_client, model)
    await kitchen.say(ALEX, "Hello", quiet=False)
    await kitchen.say(SAM, "Hello", quiet=False)
    prompt = model.asked[1]["messages"][0]["content"]
    assert "several people at once" in prompt and together.QUIET not in prompt
    assert model.asked[1]["messages"][-1]["content"] == "Sam: Hello"


async def test_typed_in_between(hass: HomeAssistant, hass_client: Any) -> None:
    """What's typed at that display has no voice with it: it's asked and answered as with one person."""
    model = Model("Hi.", "Hi Sam.", "Six.")
    kitchen = await _kitchen(hass, hass_client, model)
    await kitchen.say(ALEX, "Hello")
    await kitchen.say(SAM, "Hello")
    response = await kitchen.client.post("/api/lena/display/voice", json={"id": "kitchen-tab"})
    assert (await response.json())["person"] is None
    await kitchen.ask("When's dinner?")
    assert _read(model.asked[2]) == ["Hello", "Hello", "When's dinner?"]
    assert "several people" not in model.asked[2]["messages"][0]["content"]


async def test_it_ends(hass: HomeAssistant, hass_client: Any, freezer: Any) -> None:
    """With only one voice left the display stops listening on, and after a while it's a conversation with one again."""
    model = Model()
    kitchen = await _kitchen(hass, hass_client, model)
    core, device_id = kitchen.core, kitchen.device_id
    await kitchen.hear(ALEX)
    assert (await kitchen.hear(SAM))["together"] == ["Alex", "Sam"]
    for _ in range(2):
        freezer.tick(timedelta(minutes=2))
        heard = await kitchen.hear(SAM)
    assert heard["together"] == [] and core.together.people(device_id) == ["Alex", "Sam"]
    assert core.context(person=None, device_id=device_id).count("several people") == 0  # only while they talk to her
    freezer.tick(timedelta(minutes=6))
    assert core.together.people(device_id) == [] and core.together.lines(device_id) == ""
    assert (await kitchen.hear(SAM))["together"] == []
    # A voice that's forgotten isn't there any more either.
    await kitchen.hear(ALEX)
    assert core.together.people(device_id) == ["Sam", "Alex"]
    await core.voices.async_forget("Alex")
    assert core.together.people(device_id) == []


async def test_server_down(hass: HomeAssistant, hass_client: Any) -> None:
    """With her server gone she says so once, not after everything they say to each other."""
    kitchen = await _kitchen(hass, hass_client, Model())
    for entry in hass.config_entries.async_entries("llama_cpp"):
        entry.mock_state(hass, ConfigEntryState.SETUP_RETRY)
    assert await kitchen.say(ALEX, "How was your day, Sam?") == CANNOT
    assert await kitchen.say(SAM, "Long, and yours?") == ""


@pytest.mark.parametrize(
    ("before", "words", "reminder"),
    [
        ("Done.", "Hey, I was reading!", ""),
        ("", "Long. And yours?", together.STILL_AMONG_THEM),
        ("", "Lena, when's dinner?", ""),
    ],
)
def test_reminded_that_it_may_not_be_for_her(before: str, words: str, reminder: str) -> None:
    """After the newest message only, when the one before wasn't for her and she isn't named in this one."""
    messages = [
        {"role": "user", "content": "Hello"},
        {"role": "assistant", "content": before},
        {"role": "user", "content": words},
    ]
    read = together.Script(["Alex", "Sam"], True).read(messages)
    assert [m["content"] for m in read] == ["Alex: Hello", before or together.QUIET, f"Sam: {words}{reminder}"]
    assert together.Script(["Alex", "Sam"]).read(messages)[-1]["content"] == f"Sam: {words}"
    # While she's using a tool, the newest message is what it answered.
    tool = {"role": "tool", "tool_call_id": "1", "content": "{}"}
    assert together.Script(["Alex", "Sam"], True).read([*messages, tool])[-1] == tool


async def test_names_and_pictures() -> None:
    """A picture's message stays as it is, and one nobody noted is Someone's."""
    script = together.Script(["Alex"])
    picture = {"role": "user", "content": [{"type": "text", "text": "Look"}]}
    tool = {"role": "assistant", "content": None, "tool_calls": [{"id": "1"}]}
    read = script.read([picture, tool, {"role": "user", "content": "And this?"}])
    assert read == [picture, tool, {"role": "user", "content": "Someone: And this?"}]


@pytest.mark.parametrize(
    ("pieces", "expected"),
    [
        (["It's six."], "It's six."),
        (["Le", "t me see."], "Let me see."),
        (["Le", "na", ": ", "Six."], "Six."),
        (["Lena: ", "[qui", "et]"], ""),
        (["[", "quiet", "]", " Sam knows."], ""),
        (["[", "sigh] Fine."], "[sigh] Fine."),
        (["[qui"], "[qui"),
    ],
)
async def test_her_first_words(pieces: list[str], expected: str) -> None:
    """Only what may still be a label or her staying out of it is held back; the rest is hers, whole."""

    async def written() -> AsyncGenerator[Any]:
        yield SimpleNamespace(choices=[])
        for i, piece in enumerate(pieces):
            delta = SimpleNamespace(content=piece, tool_calls=None)
            finish = "stop" if i == len(pieces) - 1 else None
            yield SimpleNamespace(choices=[SimpleNamespace(delta=delta, finish_reason=finish)])

    answer = [c.choices[0].delta.content async for c in together.Script([]).answer(written()) if c.choices]
    assert "".join(answer) == expected


async def test_only_so_many(hass: HomeAssistant) -> None:
    """Conversations Home Assistant has long forgotten are forgotten here too."""
    voices = SimpleNamespace(turn=lambda device_id: speaker.Turn("Alex", dt_util.utcnow()))
    kept = together.Together(SimpleNamespace(voices=voices))
    for n in range(together.KEPT + 5):
        log = conversation.ChatLog(hass, f"talk-{n}")
        kept.note(log, "kitchen")  # nothing said in it yet
        log.async_add_user_content(conversation.UserContent("Hello"))
        kept.note(log, "kitchen")
    assert len(kept._said) == together.KEPT and "talk-0" not in kept._said
