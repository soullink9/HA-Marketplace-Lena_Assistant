"""Who's talking (speaker.py): learning and forgetting voices, telling them apart, and what she does with it.

The voiceprints here are made up: each person is a direction of their own, and each sentence a little off it. How
well the app's real model tells people apart is measured apart from this (docs/development/Voices.md).
"""

from datetime import timedelta
import random
from types import SimpleNamespace
from typing import Any

from homeassistant.components import conversation
from homeassistant.core import Context, HomeAssistant
from homeassistant.helpers import llm
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.common import async_fire_time_changed

from custom_components.lena import speaker
from custom_components.lena.const import DOMAIN
from custom_components.lena.core import LenaCore
from custom_components.lena.runtime import loaded_core

from .test_lena import OPTIONS, _display, _sync, setup
from .test_talking import TALKING, Model, her_agent, server

MODEL = "test-1"
SIZE = 64


def voice(person: int, sentence: int = 0, off: float = 0.3) -> list[float]:
    """One sentence in [person]'s voice: their own direction, and a little noise that differs by sentence."""
    rng = random.Random(person * 1000 + sentence)
    return [(1.0 if i == person else 0.0) + rng.gauss(0, off / SIZE**0.5) for i in range(SIZE)]


def sentences(person: int, count: int = 5) -> list[list[float]]:
    """What someone teaching her their voice sends."""
    return [voice(person, n) for n in range(1, count + 1)]


async def _lena(hass: HomeAssistant, hass_client, on: bool = True) -> tuple[LenaCore, Any, str]:
    """Lena with a shared kitchen tablet, voices turned on unless [on] is False."""
    await setup(hass, {**OPTIONS, "know_voices": on, "household": ["Kim"]})
    client = await hass_client()
    kitchen = await _display(hass, client, "kitchen-tab", "Kitchen tablet", "Kitchen")
    await _sync(client, "kitchen-tab", wall=True)
    core = loaded_core(hass)
    assert core is not None
    return core, client, kitchen


def _asking(device_id: str | None, user_id: str | None = None) -> llm.LLMContext:
    """A question from a display, signed in as [user_id]."""
    return llm.LLMContext(
        platform="test", context=Context(user_id=user_id), language="en", assistant="conversation", device_id=device_id
    )


def test_voiceprints() -> None:
    """What counts as a voiceprint, and how alike two are."""
    for wrong in (None, "abc", [1.0] * 3, [0.0] * SIZE, ["1"] * SIZE, [True] * SIZE, [float("nan")] * SIZE, {"a": 1}):
        assert speaker.unit(wrong) is None
    a, b = speaker.unit(voice(1)), speaker.unit(voice(2))
    assert a is not None and b is not None
    assert speaker.alike(a, a) == pytest.approx(1)
    assert speaker.alike(a, b) < 0.3
    assert speaker.alike(a, a[:-1]) == 0.0
    assert speaker.middle([]) is None


def _like(alex: float, sam: float, own: int = 2) -> list[float]:
    """A voiceprint this like Alex's (voice 0) and this like Sam's (voice 1); the rest of it is [own]."""
    print_ = [0.0] * SIZE
    print_[0], print_[1], print_[own] = alex, sam, (1 - alex**2 - sam**2) ** 0.5
    return print_


async def _two(hass: HomeAssistant) -> speaker.Voices:
    """Her voices, off any display's web address: she knows Alex and Sam, each exactly one direction."""
    hub = SimpleNamespace(shared=lambda device_id: True)
    voices = speaker.Voices(hass, SimpleNamespace(opt=lambda key: True, hub=hub, names=lambda: ["Alex", "Sam", "Kim"]))
    await voices.async_learn("Alex", MODEL, [_like(1, 0)] * 3)
    await voices.async_learn("Sam", MODEL, [_like(0, 1)] * 3)
    return voices


def test_closest_voice() -> None:
    """Sure, probably or neither: how like someone a voice is, and how much more than like anyone else."""
    known = {"Alex": _like(1, 0), "Sam": _like(0, 1)}
    for alex, sam, name, sure, maybe in (
        (0.7, 0.1, "Alex", True, True),
        (0.1, 0.45, "Sam", True, True),
        (0.6, 0.55, "Alex", False, False),  # it could be either
        (0.36, 0.1, "Alex", False, True),
        (0.25, 0.1, "Alex", False, False),
    ):
        match = speaker.closest(_like(alex, sam), known)
        assert match is not None and (match.name, match.sure, match.maybe) == (name, sure, maybe), (alex, sam)
    assert speaker.closest(_like(1, 0), {}) is None


async def test_one_conversation(hass: HomeAssistant, freezer) -> None:
    """Turns of one conversation add up; too short to tell carries on with who was talking, someone else doesn't."""
    voices = await _two(hass)

    def hear(voice: list[float], seconds: float = 3) -> tuple[str | None, str | None]:
        person = voices.hear("kitchen", MODEL, voice, seconds)
        turn = voices.turn("kitchen")
        assert turn is not None and turn.person == person
        return person, turn.maybe

    # Nearly sure twice, with different noise each time: together that's Alex.
    assert hear(_like(0.4, 0, own=2)) == (None, "Alex")
    assert hear([0.4, 0, 0.4, 0.825] + [0.0] * (SIZE - 4)) == ("Alex", None)
    assert hear(_like(0.31, 0.1, own=4)) == ("Alex", None)  # still Alex
    assert hear(_like(0.1, 0.9), 0.4) == ("Alex", None)  # "yes"
    assert hear(_like(0.1, 0.36, own=5)) == (None, "Sam")  # somebody else, probably Sam: Alex's turns don't count
    turn = voices.turn("kitchen")
    assert turn is not None and turn.before == "Alex"
    assert hear(_like(0.31, 0.1, own=4)) == (None, None)  # and now that isn't enough for Alex
    assert hear(_like(0.9, 0.1)) == ("Alex", None)
    freezer.tick(timedelta(minutes=2))  # another conversation
    assert hear(_like(0.1, 0.9), 0.4) == (None, None)
    assert hear(_like(0.31, 0.1, own=4)) == (None, None)


async def test_getting_to_know_a_voice(hass: HomeAssistant, hass_storage, freezer) -> None:
    """A turn that is very clearly someone's adds to what she knows of their voice, so she knows them from across
    the room too; what isn't clear doesn't, and it's kept, and deleted, with the rest.
    """
    voices = await _two(hass)
    far = _like(0.35, 0, own=9)
    assert voices.hear("hall", MODEL, far, 3) is None
    assert voices.hear("kitchen", MODEL, _like(0.49, 0, own=9), 3) == "Alex"  # sure, but not that clear
    assert voices.hear("kitchen", MODEL, _like(0.6, 0.55, own=9), 3) == "Alex"  # nor this: it's a lot like Sam
    assert voices.hear("kitchen", MODEL, _like(0.6, 0, own=9), 1) == "Alex"  # and this is short
    assert "everyday" not in voices.known["Alex"]
    for _ in range(3):
        assert voices.hear("kitchen", MODEL, _like(0.6, 0, own=9), 3) == "Alex"
    assert voices.known["Alex"]["everyday"]["turns"] == 3
    freezer.tick(timedelta(minutes=2))
    assert voices.hear("hall", MODEL, far, 3) == "Alex"
    # Not saved at once, but always before she stops.
    assert "everyday" not in hass_storage[f"{DOMAIN}.voices"]["data"]["known"]["Alex"]
    await voices.async_stop()
    assert hass_storage[f"{DOMAIN}.voices"]["data"]["known"]["Alex"]["everyday"]["turns"] == 3
    # Saved after a while too, and back after a restart.
    voices.hear("kitchen", MODEL, _like(0.6, 0, own=9), 3)
    freezer.tick(timedelta(seconds=speaker.SAVE_AFTER + 1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass_storage[f"{DOMAIN}.voices"]["data"]["known"]["Alex"]["everyday"]["turns"] == 4
    again = speaker.Voices(hass, voices.core)
    await again.async_start()
    assert again.hear("hall", MODEL, far, 3) == "Alex"
    # Teaching her again starts over.
    await voices.async_learn("Alex", MODEL, [_like(1, 0)] * 3)
    assert "everyday" not in voices.known["Alex"]


async def test_learning_and_forgetting(hass: HomeAssistant, hass_client, hass_storage) -> None:
    """Teaching her a voice in the app, what she won't learn, and forgetting it for good. The voiceprints never
    come back out.
    """
    core, client, _ = await _lena(hass, hass_client)
    assert (await _sync(client, "kitchen-tab", wall=True))["voices"] is False  # nobody to recognize yet
    answer = await (await client.get("/api/lena/voices")).json()
    assert answer == {
        "on": True,
        "people": [{"name": n, "learned": None, "model": None} for n in ("Alex", "Sam", "Kim")],
        "me": None,
    }

    async def teach(**body: Any) -> tuple[int, dict[str, Any]]:
        response = await client.post("/api/lena/voices", json={"model": MODEL, **body})
        return response.status, await response.json()

    status, answer = await teach(person="Alex", prints=sentences(1))
    assert status == 200 and answer["people"][0]["learned"]
    assert "prints" not in str(answer)
    assert hass_storage[f"{DOMAIN}.voices"]["data"]["known"]["Alex"]["model"] == MODEL
    assert (await _sync(client, "kitchen-tab", wall=True))["voices"] is True
    assert (await _sync(client, "kitchen-tab"))["voices"] is False  # someone's own phone knows who's signed in
    for body, why in (
        ({"person": "Nobody", "prints": sentences(2)}, "isn't someone in the household"),
        ({"person": "Sam", "prints": sentences(2, 2)}, "needs between 3 and 12 sentences"),
        ({"person": "Sam", "prints": sentences(2, 13)}, "needs between 3 and 12 sentences"),
        ({"person": "Sam", "prints": "abc"}, "needs between 3 and 12 sentences"),
        ({"person": "Sam", "prints": [*sentences(2, 3), [1, 2]]}, "aren't voiceprints"),
        ({"person": "Sam", "prints": sentences(2), "model": ""}, "aren't voiceprints"),
        ({"person": "Sam", "prints": [*sentences(2, 3), voice(3)]}, "didn't all sound like the same person"),
        ({"person": "Sam", "prints": [voice(1, n) for n in range(6, 10)]}, "sounds like Alex"),
    ):
        status, answer = await teach(**body)
        assert status == 400 and why in answer["message"], body
    assert list(core.voices.known) == ["Alex"]
    for body in ("[]", "nonsense"):
        assert (await client.post("/api/lena/voices", data=body)).status == 400
        assert (await client.post("/api/lena/display/voice", data=body)).status == 400

    # Someone who left the household can still be forgotten.
    hass.config_entries.async_update_entry(core.entry, options={**core.entry.options, "people": ["person.sam"]})
    assert [p["name"] for p in core.voices.people()] == ["Sam", "Kim", "Alex"]
    await teach(person="Sam", prints=sentences(2))
    answer = await (await client.delete("/api/lena/voices", params={"person": "Alex"})).json()
    assert [p["name"] for p in answer["people"]] == ["Sam", "Kim"]
    assert list(hass_storage[f"{DOMAIN}.voices"]["data"]["known"]) == ["Sam"]
    assert not await core.voices.async_forget("Alex")
    assert await core.voices.async_forget("Sam")
    assert f"{DOMAIN}.voices" not in hass_storage


async def test_who_may_teach(hass: HomeAssistant, hass_client, hass_read_only_access_token) -> None:
    """Only those who may use Lena reach her voices."""
    await setup(hass, {**OPTIONS, "know_voices": True})
    client = await hass_client(hass_read_only_access_token)
    assert (await client.get("/api/lena/voices")).status == 403
    assert (await client.post("/api/lena/voices", json={})).status == 403
    assert (await client.delete("/api/lena/voices")).status == 403
    assert (await client.post("/api/lena/display/voice", json={})).status == 403


async def test_off(hass: HomeAssistant, hass_client, hass_storage) -> None:
    """Off (the default) she learns and recognizes nobody; turning it off deletes the voices she knew, and so
    does removing her.
    """
    kept = {"known": {"Alex": {"model": MODEL, "prints": sentences(1), "learned": "2026-12-01T10:00:00+00:00"}}}
    hass_storage[f"{DOMAIN}.voices"] = {"version": 1, "key": f"{DOMAIN}.voices", "data": kept}
    core, client, kitchen = await _lena(hass, hass_client, on=False)
    assert f"{DOMAIN}.voices" not in hass_storage
    assert not core.voices.known
    response = await client.post("/api/lena/voices", json={"person": "Alex", "model": MODEL, "prints": sentences(1)})
    assert response.status == 400 and "is off" in (await response.json())["message"]
    assert core.voices.hear(kitchen, MODEL, voice(1), 3) is None
    assert core.voices.turn(kitchen) is None

    hass.config_entries.async_update_entry(core.entry, options={**core.entry.options, "know_voices": True})
    await hass.config_entries.async_reload(core.entry.entry_id)
    core = loaded_core(hass)
    assert core is not None
    await core.voices.async_learn("Alex", MODEL, sentences(1))
    await hass.config_entries.async_reload(core.entry.entry_id)
    core = loaded_core(hass)
    assert core is not None and list(core.voices.known) == ["Alex"]  # kept over a restart
    assert core.voices.hear(kitchen, MODEL, voice(1), 3) == "Alex"
    await hass.config_entries.async_remove(core.entry.entry_id)
    assert f"{DOMAIN}.voices" not in hass_storage
    assert (await client.get("/api/lena/voices")).status == 404
    assert (await client.post("/api/lena/display/voice", json={})).status == 404


async def test_whos_talking(hass: HomeAssistant, hass_client, freezer) -> None:
    """The display says whose voice it heard; her context and her tools go by it, and a voice she doesn't know on
    a shared display is nobody, whoever its app is signed in as.
    """
    core, client, kitchen = await _lena(hass, hass_client)
    hass.states.async_set("person.alex", "home", {"friendly_name": "Alex", "user_id": "u-alex"})
    await core.voices.async_learn("Alex", MODEL, sentences(1))
    await core.voices.async_learn("Sam", MODEL, sentences(2))
    core.remember("Sam takes tea with milk.", about="Sam")
    core.remember("Alex takes coffee black.", about="Alex")

    async def hear(person: int | None, seconds: float = 3, **body: Any) -> str | None:
        heard = {"print": voice(person, 9), "model": MODEL, "seconds": seconds} if person is not None else {}
        response = await client.post("/api/lena/display/voice", json={"id": "kitchen-tab", **heard, **body})
        assert response.status == 200
        return (await response.json())["person"]

    # The tablet is signed in as Alex; until a voice says otherwise, that's who she takes it to be.
    asking = _asking(kitchen, "u-alex")
    assert core.asker(asking) == "Alex"
    assert await hear(2) == "Sam"
    assert core.asker(asking) == "Sam"
    text = core.context(person="Sam", device_id=kitchen)
    assert "You're talking with Sam." in text and "You know it's Sam by their voice." in text
    assert "About Sam, who you're talking with:\n- Sam takes tea with milk.\nAbout the house and everyone else:" in text
    saved = await llm_tool(hass, asking, "remember_fact", {"fact": "Sam is learning the cello.", "about": "Sam"})
    assert saved["about"] == "Sam" and core.memory[-1]["by"] == "Sam"

    # A stranger, in the same conversation.
    assert await hear(5) is None
    assert core.asker(asking) is None
    text = core.context(person=None, device_id=kitchen)
    assert "this time you couldn't tell whose it is" in text and "you were talking with Sam here" in text
    assert "You're talking with" not in text
    # On Alex's own phone the same voice is still Alex: who's signed in says it.
    await _sync(client, "kitchen-tab", wall=False)
    assert core.asker(asking) == "Alex"
    assert core.voices.lines(kitchen, "Alex") == ""
    await _sync(client, "kitchen-tab", wall=True)

    # "Yes" is too short to tell: it's whoever was talking, but not minutes later.
    assert await hear(1) == "Alex"
    assert await hear(2, 0.4) == "Alex"
    freezer.tick(timedelta(minutes=2))
    assert await hear(2, 0.4) is None
    # A voiceprint from another model can't be compared; one nobody can read isn't one.
    assert await hear(1, model="other") is None
    assert await hear(1, seconds="long") is None
    # A typed question comes with no voice: an earlier one isn't taken for whoever's typing.
    assert await hear(2) == "Sam"
    assert await hear(None) is None
    assert core.asker(asking) == "Alex"
    # And a turn's voice counts only for that turn.
    assert await hear(2) == "Sam"
    freezer.tick(timedelta(minutes=6))
    assert core.asker(asking) == "Alex"
    assert (await client.post("/api/lena/display/voice", json={"id": "gone"})).status == 404


async def test_does_she_know_your_voice(hass: HomeAssistant, hass_client) -> None:
    """What she's told when there's no voice to go by, so she never says she can't when it's only switched off, when
    nobody has taught her theirs, or when she couldn't tell this time.
    """
    core, client, kitchen = await _lena(hass, hass_client, on=False)
    hass.states.async_set("person.alex", "home", {"friendly_name": "Alex", "user_id": "u-alex"})
    asking = _asking(kitchen, "u-alex")

    async def prompt() -> str:
        return (await llm.async_get_api(hass, "lena", asking)).api_prompt

    off = await prompt()
    assert "You take it to be Alex only because this display is signed in as Alex" in off
    assert "you can learn to, but it's switched off" in off
    assert "know them by their voice" not in core.context(person="Alex", device_id=kitchen)  # nobody's asking

    hass.config_entries.async_update_entry(core.entry, options={**core.entry.options, "know_voices": True})
    await hass.config_entries.async_reload(core.entry.entry_id)
    core = loaded_core(hass)
    assert core is not None
    await _sync(client, "kitchen-tab", wall=True)
    assert "nobody has taught you their voice yet; they can teach you theirs in the Lena app" in await prompt()

    await core.voices.async_learn("Alex", MODEL, sentences(1))
    assert "you know the voice of Alex, but no voice came with this message" in await prompt()
    await core.voices.async_learn("Sam", MODEL, sentences(2))
    assert core.voices.hear(kitchen, MODEL, voice(1), 3) == "Alex"
    known = await prompt()
    assert "You know it's Alex by their voice." in known and "signed in as" not in known

    # Spoken, but the display had no voiceprint in time: she couldn't tell, so it isn't whoever is signed in.
    response = await client.post("/api/lena/display/voice", json={"id": "kitchen-tab", "spoken": True})
    assert (await response.json())["person"] is None
    assert core.asker(asking) is None
    unsure = await prompt()
    assert "know the voices of Alex and Sam, but this time you couldn't tell whose it is" in unsure
    assert "you were talking with Alex here" in unsure and "You're talking with" not in unsure

    # Nearly sure: she may say who she thinks it is, as a question, and it counts as nobody.
    nearly = [0.38 * a + 0.92 * b for a, b in zip(voice(1, off=0), voice(7, off=0), strict=True)]
    response = await client.post(
        "/api/lena/display/voice", json={"id": "kitchen-tab", "model": MODEL, "print": nearly, "seconds": 3}
    )
    answer = await response.json()
    assert answer["person"] is None and answer["maybe"] == answer["closest"] == "Alex"
    assert 32 <= answer["alike"] < answer["needed"] == 42 and answer["again"] == []
    assert core.asker(asking) is None
    guess = await prompt()
    assert "this is probably Alex, but you're not sure" in guess and "You're talking with" not in guess

    # The display's app hears voices with a new model: who hasn't taught her again has to.
    await core.voices.async_learn("Sam", "test-2", sentences(2))
    core.voices.hear(kitchen, "test-2", voice(1), 3)
    assert "Since an update you don't know the voice of Alex until they teach you again" in await prompt()
    response = await client.post(
        "/api/lena/display/voice", json={"id": "kitchen-tab", "model": "test-3", "print": voice(1), "seconds": 3}
    )
    answer = await response.json()
    assert answer["closest"] is None and answer["again"] == ["Alex", "Sam"]
    assert "don't recognize the voices of Alex and Sam until they teach you again" in await prompt()

    # On someone's own phone she goes by who's signed in, and says so.
    await _sync(client, "kitchen-tab", wall=False)
    own = await prompt()
    assert "On this device you don't go by the voice" in own and "You're talking with Alex." in own
    assert "signed in as" not in own


async def llm_tool(hass: HomeAssistant, asking: llm.LLMContext, name: str, args: dict[str, Any]) -> dict[str, Any]:
    """Runs one of her tools as her model would."""
    api = await llm.async_get_api(hass, "lena", asking)
    result = await api.async_call_tool(llm.ToolInput(tool_name=name, tool_args=args))
    data: dict[str, Any] = result.data
    return data


async def test_whose_reminder(hass: HomeAssistant, hass_client, freezer) -> None:
    """She knows who asked for a reminder, by what the display reports; nobody's is said to be nobody's."""
    core, client, kitchen = await _lena(hass, hass_client)
    await core.voices.async_learn("Sam", MODEL, sentences(2))
    core.voices.hear(kitchen, MODEL, voice(2), 3)
    await llm_tool(hass, _asking(kitchen), "set_reminder", {"message": "Call the vet", "in_seconds": 3600})
    core.voices.hear(kitchen, MODEL, None, 0)
    await llm_tool(hass, _asking(kitchen), "set_reminder", {"message": "Tea", "in_seconds": 600})
    commands = (await _sync(client, "kitchen-tab", wall=True))["commands"]
    countdowns = [{"kind": "reminder", "label": c["message"], "at": c["at"]} for c in commands]
    await _sync(client, "kitchen-tab", wall=True, countdowns=countdowns)
    listed = (await llm_tool(hass, _asking(kitchen), "list_alarms_and_reminders", {}))["set"]
    assert listed[0].endswith("Tea (on Kitchen tablet)")
    assert listed[1].endswith("Call the vet (on Kitchen tablet, asked for by Sam)")
    freezer.tick(timedelta(hours=2))
    core.reminder_set(int(dt_util.utcnow().timestamp() * 1000) + 60_000, "Bins", None)
    assert core.presence["reminders"] == []  # it has rung


async def test_someone_new_in_a_conversation(hass: HomeAssistant) -> None:
    """Whether her prompt has to be written again: only when somebody else is talking than last time."""
    hub = SimpleNamespace(shared=lambda device_id: True)
    voices = speaker.Voices(hass, SimpleNamespace(opt=lambda key: True, hub=hub, names=lambda: ["Alex"]))
    assert voices.someone_new("c1", "Alex")  # nothing noted yet: she may have started again in the middle of it
    assert not voices.someone_new("c1", "Alex")
    assert voices.someone_new("c1", "Sam")
    assert voices.someone_new("c1", None)
    assert voices.someone_new("c2", None)
    assert not voices.someone_new("c2", None)
    # The same person, known another way: she has just learned their voice, and then she hears it.
    assert voices.someone_new("c3", "Alex", "kitchen")
    await voices.async_learn("Alex", MODEL, sentences(1))
    assert voices.someone_new("c3", "Alex", "kitchen")
    assert not voices.someone_new("c3", "Alex", "kitchen")
    voices.hear("kitchen", MODEL, voice(1), 3)
    assert voices.someone_new("c3", "Alex", "kitchen")
    assert not voices.someone_new("c3", "Alex", "kitchen")
    for n in range(60):
        voices.someone_new(f"more-{n}", None)
    assert len(voices._asked) == 50


async def test_someone_joins_in(hass: HomeAssistant, hass_client) -> None:
    """Two people in one spoken conversation: her prompt says who's talking now, and she still has what was said."""
    model = Model("Noted.", "Hi Sam.", "Still here, Sam.")
    server(hass, model, her_agent())
    core, _client, kitchen = await _lena(hass, hass_client)
    await core.voices.async_learn("Alex", MODEL, sentences(1))
    await core.voices.async_learn("Sam", MODEL, sentences(2))

    async def say(person: int, text: str, conversation_id: str | None) -> str | None:
        core.voices.hear(kitchen, MODEL, voice(person), 3)
        result = await conversation.async_converse(
            hass, text, conversation_id, Context(), agent_id=TALKING, device_id=kitchen
        )
        return result.conversation_id

    ongoing = await say(1, "I moved the bins", None)
    await say(2, "Hello", ongoing)
    await say(2, "Still there?", ongoing)
    alex, sam, again = (request["messages"] for request in model.asked)
    assert "You know it's Alex by their voice" in alex[0]["content"]
    assert "You know it's Sam by their voice" in sam[0]["content"]
    assert "A moment ago you were talking with Alex here" in sam[0]["content"]
    assert [m["role"] for m in sam] == ["system", "user", "assistant", "user"]
    assert again[0] == sam[0]  # the same person: the prompt is kept, so the server needn't read it again
