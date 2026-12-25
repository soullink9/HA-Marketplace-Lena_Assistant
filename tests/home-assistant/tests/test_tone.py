"""How someone sounds (tone.py): learning how people usually do, what stands out, and what she does with it.

The turns here are made up from tone.json itself: a voice, plus the difference that says a feeling most. How often she's
right about real voices is measured apart from this (docs/development/Tone.md).
"""

from datetime import timedelta
from pathlib import Path
import random
from typing import Any

from homeassistant.components import conversation
from homeassistant.core import Context, HomeAssistant
from homeassistant.util import dt as dt_util
import pytest

from custom_components.lena import feeling, tone
from custom_components.lena.const import DOMAIN
from custom_components.lena.core import LenaCore
from custom_components.lena.runtime import loaded_core

from .test_lena import OPTIONS, _display, _sync, setup
from .test_talking import TALKING, Model, her_agent, server

WEIGHTS = tone.load_weights()
MODEL = WEIGHTS.model
SIZE = len(WEIGHTS.weights["SAD"]) - tone.MANNERS - 1  # how many numbers a voiceprint has
SAID = [2.0, 8.0, 0.6, 0.8, 3.5, 9.0, 6.0, 18.0, 20.0]  # nine numbers of someone talking calmly


def voice(person: int, turn: int = 0) -> list[float]:
    """One turn in [person]'s voice: their own direction, and a little that differs by turn."""
    rng = random.Random(person * 1000 + turn)
    numbers = [(1.0 if i == person else 0.0) + rng.gauss(0, 0.002) for i in range(SIZE)]
    length = sum(n * n for n in numbers) ** 0.5
    return [n / length for n in numbers]


def sounding(way: str, how_much: float = 0.3) -> list[float]:
    """A difference in the voice that says [way] ("ANG" and so on) rather than any other."""
    others = [w for w in WEIGHTS.weights if w != way]
    towards = [WEIGHTS.weights[way][i] - sum(WEIGHTS.weights[w][i] for w in others) / len(others) for i in range(SIZE)]
    length = sum(n * n for n in towards) ** 0.5
    return [how_much * n / length for n in towards]


async def _lena(hass: HomeAssistant, hass_client, **options: Any) -> tuple[LenaCore, Any, str]:
    """Lena with a shared kitchen tablet, who knows Alex's and Sam's voices and listens to how they sound."""
    await setup(hass, {**OPTIONS, "know_voices": True, "hear_tone": True, **options})
    client = await hass_client()
    kitchen = await _display(hass, client, "kitchen-tab", "Kitchen tablet", "Kitchen")
    await _sync(client, "kitchen-tab", wall=True)
    core = loaded_core(hass)
    assert core is not None
    if core.voices.on:
        await core.voices.async_learn("Alex", MODEL, [voice(1, n) for n in range(5)])
        await core.voices.async_learn("Sam", MODEL, [voice(2, n) for n in range(5)])
    return core, client, kitchen


def _hear(core: LenaCore, kitchen: str, person: int, way: str | None = None, turn: int = 50, **more: Any) -> str | None:
    """Someone says something in the kitchen, sounding some [way]; returns what she makes of it."""
    heard = voice(person, turn)
    if way is not None:
        heard = [a + b for a, b in zip(heard, sounding(way), strict=True)]
    name = {1: "Alex", 2: "Sam"}.get(person)
    given = {"model": MODEL, "how": SAID, "seconds": 2.5, **more}
    core.tone.hear(kitchen, name, given["model"], heard, given["how"], given["seconds"])
    return core.tone.reading(kitchen)


def _learn(core: LenaCore, kitchen: str, person: int) -> None:
    """She hears someone calmly, often enough to know how they usually sound."""
    for turn in range(tone.READY):
        assert _hear(core, kitchen, person, turn=turn) is None


def test_manner() -> None:
    """What counts as how something was said."""
    assert tone.manner(SAID) == SAID
    assert tone.manner([None, None, 0, None, 1, 2, 3, 4, 5]) == [None, None, 0.0, None, 1, 2, 3, 4, 5]
    for wrong in (None, "abcdefghi", SAID[:-1], [*SAID[:-1], "x"], [*SAID[:-1], float("nan")], [True] * 9, [None] * 9):
        assert tone.manner(wrong) is None


def test_usual() -> None:
    """Someone's usual is the average of their turns, follows them slowly, and doesn't mind what couldn't be told."""
    usual = tone.Usual("m")
    usual.add([1.0, None])
    usual.add([3.0, 4.0])
    usual.add([2.0, None])
    assert usual.numbers == [pytest.approx(2.0), 4.0]
    assert usual.different([5.0, None]) == [pytest.approx(3.0), 0.0]
    for _ in range(200):
        usual.add([10.0, 4.0])
    assert usual.numbers[0] is not None and 9.5 < usual.numbers[0] < 10


def test_weights_fit_the_app() -> None:
    """The weights only mean something for the voice model the app uses: after a change of it they're learned again."""
    app = Path(__file__).parents[3] / "android/app/src/main/kotlin/io/github/soullink9/lena/SpeakerModel.kt"
    assert f'NAME = "{MODEL}"' in app.read_text(encoding="utf-8")
    assert {len(numbers) for numbers in WEIGHTS.weights.values()} == {SIZE + tone.MANNERS + 1}


def test_reading() -> None:
    """What a difference says, and that no difference says nothing. Upset and happy at once is only "stirred"."""
    calm = [0.0] * (SIZE + tone.MANNERS)

    def sounds(way: str, how_much: float = 0.3) -> list[float]:
        return [*sounding(way, how_much), *([0.0] * tone.MANNERS)]

    assert WEIGHTS.reading(calm, 1) is None and WEIGHTS.reading(calm, 9) is None
    assert WEIGHTS.reading(sounds("SAD"), 1) == tone.LOW
    assert WEIGHTS.reading(sounds("ANG"), 1) == tone.UPSET
    assert WEIGHTS.reading(sounds("HAP"), 1) == tone.HAPPY
    assert WEIGHTS.reading(sounds("SAD", 0.001), 1) is None

    either = tone.Weights(
        "m",
        ["C"],
        {"low": ["L"], "upset": ["U"], "happy": ["H"]},
        [[0.5] * 3],
        {"C": [0, 0], "L": [-1, 0], "U": [2, 0], "H": [1.9, 0]},
    )
    assert either.reading([1.0], 1) == tone.STIRRED
    assert either.reading([0.1], 1) is None


async def test_learning_someones_usual(hass: HomeAssistant, hass_client, hass_storage, freezer) -> None:
    """She makes nothing of the first few turns; then what's different stands out. Only of someone whose voice she's
    sure of, and only while it's fresh.
    """
    core, _client, kitchen = await _lena(hass, hass_client)
    assert _hear(core, kitchen, 1, "SAD") is None
    assert "still learning how they sound" in core.tone.lines(kitchen)
    core.tone.usual.clear()
    _learn(core, kitchen, 1)
    assert _hear(core, kitchen, 1) is None
    assert "they sound the way they always do" in core.tone.lines(kitchen)
    freezer.tick(timedelta(minutes=3))
    assert _hear(core, kitchen, 1, "SAD") == tone.LOW
    freezer.tick(timedelta(minutes=6))
    assert core.tone.reading(kitchen) is None

    for way, reading in (("ANG", tone.UPSET), ("HAP", tone.HAPPY)):
        assert _hear(core, kitchen, 1, way) == reading
        freezer.tick(timedelta(minutes=6))
    turns = core.tone.usual["Alex"].turns
    assert _hear(core, kitchen, 9, "SAD") is None  # not sure whose voice it is
    assert "You can't tell from their voice" in core.tone.lines(kitchen)
    assert _hear(core, kitchen, 2, "SAD") is None  # she doesn't know Sam's usual yet
    assert _hear(core, kitchen, 1, "SAD", seconds=0.6) is None
    assert _hear(core, kitchen, 1, "SAD", how=None) is None
    assert _hear(core, kitchen, 1, "SAD", model="another") is None
    assert core.tone.usual["Alex"].turns == turns

    # Kept over a restart, and nothing of what she made of it.
    await hass.async_block_till_done()
    kept = hass_storage[f"{DOMAIN}.tone"]["data"]
    assert kept["usual"]["Alex"]["turns"] == turns and list(kept) == ["usual"]
    await hass.config_entries.async_reload(core.entry.entry_id)
    core = loaded_core(hass)
    assert core is not None
    assert _hear(core, kitchen, 1, "SAD") == tone.LOW


async def test_turns_together(hass: HomeAssistant, hass_client, freezer) -> None:
    """A few turns of one conversation are weighed together, so one odd turn doesn't tip it; somebody else's aren't."""
    core, _client, kitchen = await _lena(hass, hass_client)
    _learn(core, kitchen, 1)
    _learn(core, kitchen, 2)
    freezer.tick(timedelta(minutes=3))
    assert _hear(core, kitchen, 1, "SAD") == tone.LOW
    assert _hear(core, kitchen, 1, "SAD") == tone.LOW
    for _ in range(tone.TURNS):
        _hear(core, kitchen, 1)
    assert core.tone.reading(kitchen) is None
    assert _hear(core, kitchen, 2, "SAD") == tone.LOW
    assert _hear(core, kitchen, 1) is None


def test_whispered() -> None:
    """Little voice alone is no whisper: a normal voice from across a room has as little that's clear."""
    assert tone.whispered([None, None, 0.02, None, 3.0, 9.0, -2.0, 5.0, 20.0])
    for normal in (
        SAID,
        [None, None, 0.02, None, 3.0, 9.0, 6.0, 5.0, 20.0],  # dark, as a voice is
        [None, None, 0.02, None, 1.0, 9.0, -2.0, 5.0, 20.0],  # no syllables: a hum in the room
        [None, None, 0.02, None, 3.0, 2.0, -2.0, 5.0, 20.0],
        [None, None, 0.02, None, None, 9.0, -2.0, 5.0, 20.0],
    ):
        assert not tone.whispered(normal)


async def test_whisper(hass: HomeAssistant, hass_client) -> None:
    """A whisper needs no usual and nobody's name, gets a quiet answer, and isn't learned from."""
    core, _client, kitchen = await _lena(hass, hass_client)
    breath = [None, None, 0.02, None, 3.0, 9.0, -2.0, 5.0, 20.0]
    assert _hear(core, kitchen, 9, how=breath) == tone.WHISPER
    assert "They whispered" in core.tone.lines(kitchen)
    assert core.tone.hushed(kitchen) and not core.tone.softly(kitchen)
    assert _hear(core, kitchen, 1, how=breath) == tone.WHISPER
    assert not core.tone.usual


async def test_what_shes_told(hass: HomeAssistant, hass_client, freezer) -> None:
    """Her prompt has it as a hint, she may ask how someone is once in a while, and nobody else gets to know."""
    core, client, kitchen = await _lena(hass, hass_client)
    _learn(core, kitchen, 1)
    freezer.tick(timedelta(minutes=3))
    _hear(core, kitchen, 1, "SAD")
    text = core.context(person="Alex", device_id=kitchen, talking=True)
    assert "They sound flatter and quieter than they usually do" in text and "only a hint" in text
    assert "you may ask once" in text
    assert "you may ask once" in core.tone.lines(kitchen)  # the same moment, written again
    assert "flatter" not in core.context(person="Alex", device_id=kitchen)  # what the app shows isn't a conversation
    assert "flatter" not in str(await (await client.get("/api/lena/context")).json())
    # On someone's own phone she doesn't listen for it.
    await _sync(client, "kitchen-tab", wall=False)
    assert core.tone.lines(kitchen) == ""
    await _sync(client, "kitchen-tab", wall=True)
    freezer.tick(timedelta(minutes=20))
    _hear(core, kitchen, 1, "SAD")
    assert "Don't ask how they are" in core.tone.lines(kitchen)
    freezer.tick(timedelta(hours=4))
    _hear(core, kitchen, 1, "SAD")
    assert "you may ask once" in core.tone.lines(kitchen)
    freezer.tick(timedelta(minutes=3))
    _hear(core, kitchen, 1, "HAP")
    assert "They sound brighter" in core.tone.lines(kitchen) and "ask once" not in core.tone.lines(kitchen)


async def test_how_she_answers(hass: HomeAssistant, hass_client, freezer) -> None:
    """Her prompt is written again when someone sounds different than before, and not otherwise; her voice is soft."""
    model = Model("Sure.", "Of course.", "Still here.")
    server(hass, model, her_agent())
    core, _client, kitchen = await _lena(hass, hass_client)
    _learn(core, kitchen, 1)
    freezer.tick(timedelta(minutes=3))

    async def say(way: str | None, conversation_id: str | None) -> str | None:
        core.voices.hear(kitchen, MODEL, voice(1, 50), 2.5)
        _hear(core, kitchen, 1, way)
        result = await conversation.async_converse(
            hass, "The lights", conversation_id, Context(), agent_id=TALKING, device_id=kitchen
        )
        return result.conversation_id

    ongoing = await say(None, None)
    freezer.tick(timedelta(minutes=2))  # not weighed together with the calm turn before it
    await say("SAD", ongoing)
    await say("SAD", ongoing)
    calm, low, again = (request["messages"][0]["content"] for request in model.asked)
    assert "They sound flatter" not in calm and "They sound flatter" in low and again == low
    assert core.tone.softly(kitchen) and not core.tone.softly(None)
    assert feeling.sounds_like(core.feelings, quiet=False, softly=core.tone.softly(kitchen)) == feeling.SOFT
    for n in range(60):
        assert core.tone.changed(f"more-{n}", kitchen)
    assert len(core.tone._told) == 50
    freezer.tick(timedelta(minutes=6))
    assert core.tone.changed("more-59", kitchen) and not core.tone.changed("more-59", kitchen)


async def test_from_a_display(hass: HomeAssistant, hass_client, hass_storage) -> None:
    """A display is asked for it only while it's of use, and sends it with the voiceprint. Forgetting someone's voice
    forgets how they sound.
    """
    core, client, kitchen = await _lena(hass, hass_client)
    assert (await _sync(client, "kitchen-tab", wall=True))["tone"] is True
    assert (await _sync(client, "kitchen-tab"))["tone"] is False  # someone's own phone
    await _sync(client, "kitchen-tab", wall=True)
    for person in (1, 2):
        turn = {"id": "kitchen-tab", "model": MODEL, "seconds": 2.5, "spoken": True, "manner": SAID}
        response = await client.post("/api/lena/display/voice", json={**turn, "print": voice(person, 70)})
        assert response.status == 200
    await hass.async_block_till_done()
    assert {p: u.turns for p, u in core.tone.usual.items()} == {"Alex": 1, "Sam": 1}
    await client.delete("/api/lena/voices", params={"person": "Sam"})
    assert core.tone.reading(kitchen) is None
    assert list(hass_storage[f"{DOMAIN}.tone"]["data"]["usual"]) == ["Alex"]
    await client.delete("/api/lena/voices", params={"person": "Alex"})
    assert f"{DOMAIN}.tone" not in hass_storage
    assert (await _sync(client, "kitchen-tab", wall=True))["tone"] is False


@pytest.mark.parametrize("options", [{"hear_tone": False}, {"know_voices": False}])
async def test_off(hass: HomeAssistant, hass_client, hass_storage, options: dict[str, bool]) -> None:
    """Off (the default), or without knowing voices, she hears nothing in it, and what she'd learned is deleted."""
    kept = {"usual": {"Alex": {"model": MODEL, "turns": 9, "numbers": [*voice(1), *SAID]}}}
    hass_storage[f"{DOMAIN}.tone"] = {"version": 1, "key": f"{DOMAIN}.tone", "data": kept}
    core, client, kitchen = await _lena(hass, hass_client, **options)
    assert f"{DOMAIN}.tone" not in hass_storage
    assert not core.tone.usual
    assert _hear(core, kitchen, 1, "SAD") is None
    assert core.tone.lines(kitchen) == ""
    assert (await _sync(client, "kitchen-tab", wall=True))["tone"] is False


async def test_removing_her(hass: HomeAssistant, hass_client, hass_storage) -> None:
    """Removing Lena takes how people usually sound with her; someone whose voice she no longer knows is dropped."""
    core, _client, kitchen = await _lena(hass, hass_client)
    _learn(core, kitchen, 1)
    await hass.async_block_till_done()
    hass_storage[f"{DOMAIN}.tone"]["data"]["usual"]["Gone"] = {"model": MODEL, "turns": 9, "numbers": [0.0]}
    await hass.config_entries.async_reload(core.entry.entry_id)
    core = loaded_core(hass)
    assert core is not None and list(core.tone.usual) == ["Alex"]
    assert core.tone.usual["Alex"].turns == tone.READY
    await hass.config_entries.async_remove(core.entry.entry_id)
    assert f"{DOMAIN}.tone" not in hass_storage
    assert dt_util.utcnow()
