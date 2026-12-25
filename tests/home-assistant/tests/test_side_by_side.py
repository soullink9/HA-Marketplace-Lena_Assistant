"""Voices, tone, several people at once, games and conversations she starts, on one display at the same time."""

from datetime import timedelta
from typing import Any

from homeassistant.components import conversation
from homeassistant.core import Context, HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.lena import chatting, games, together, tone

from .test_chatting import den
from .test_talking import TALKING, Model, her_agent, server
from .test_tone import MODEL, SAID, _hear, _learn, _lena, sounding, voice

ALEX, SAM = 1, 2


async def test_how_one_of_several_sounds(hass: HomeAssistant, hass_client: Any) -> None:
    """With several people her prompt is for all of them, so it doesn't say how the last one sounded and isn't written
    again for it; her voice still goes along with whoever just spoke.
    """
    model = Model(*["Mhm."] * 5)
    server(hass, model, her_agent())
    core, client, kitchen = await _lena(hass, hass_client)
    for person in (ALEX, SAM):
        _learn(core, kitchen, person)
    talk = None

    async def say(person: int, text: str, way: str | None = None) -> str:
        nonlocal talk
        heard = voice(person, 60)
        if way is not None:
            heard = [a + b for a, b in zip(heard, sounding(way), strict=True)]
        body = {"model": MODEL, "print": heard, "seconds": 2.5, "spoken": True, "quiet": True, "manner": SAID}
        response = await client.post("/api/lena/display/voice", json={"id": "kitchen-tab", **body})
        assert response.status == 200
        result = await conversation.async_converse(hass, text, talk, Context(), agent_id=TALKING, device_id=kitchen)
        talk = result.conversation_id
        prompt: str = model.asked[-1]["messages"][0]["content"]
        return prompt

    assert "They sound flatter" in await say(ALEX, "What a day", "SAD")
    prompt = await say(SAM, "Mine too")
    assert "several people at once" in prompt and "how each of them feels" in prompt and "They sound" not in prompt
    assert await say(ALEX, "I'm going to lie down", "SAD") == prompt
    assert core.tone.softly(kitchen)
    assert await say(SAM, "Shall I cook?") == prompt
    assert not core.tone.softly(kitchen)


async def test_a_game_isnt_how_they_talk(hass: HomeAssistant, hass_client: Any) -> None:
    """What's called out in a game doesn't become how somebody usually sounds."""
    core, _, kitchen = await _lena(hass, hass_client)
    _learn(core, kitchen, ALEX)
    core.games.start(games.QUIZ, kitchen)
    _hear(core, kitchen, ALEX, "HAP")
    assert core.tone.usual["Alex"].turns == tone.READY
    core.games.stop(kitchen)
    _hear(core, kitchen, ALEX)
    assert core.tone.usual["Alex"].turns == tone.READY + 1


async def test_not_in_the_middle_of_a_game(hass: HomeAssistant, hass_client: Any, freezer: Any) -> None:
    """Somebody thinking about a question is no gap to speak up in; once the display has gone back, it's over."""
    there = await den(hass, hass_client, freezer)
    there.core.games.start(games.QUIZ, there.device.id)
    there.someone()
    assert there.core.briefings.busy(there.core, there.device)
    assert await there.chat.start_now(there.device) is None
    freezer.tick(timedelta(minutes=3))
    assert not there.core.briefings.busy(there.core, there.device)


async def test_a_conversation_becomes_a_game(hass: HomeAssistant, hass_client: Any, freezer: Any) -> None:
    """Asking for a game is an answer to the conversation she started, which is over then."""
    there = await den(hass, hass_client, freezer, Model())
    assert await there.chat.start_now(there.device)
    (command,) = await there.sync()
    await conversation.async_converse(
        hass, "Let's play a quiz", command["conversation_id"], Context(), agent_id=TALKING, device_id=there.device.id
    )
    assert there.core.games.game_on(there.device.id) is not None
    assert there.chat.unanswered == 0 and there.chat.going_on(there.device.id) is None


async def test_the_family_takes_her_up_on_it(hass: HomeAssistant, hass_client: Any, freezer: Any) -> None:
    """Several people going on about what she started aren't a TV: she doesn't bring that to an end by herself."""
    there = await den(hass, hass_client, freezer)
    assert await there.chat.start_now(there.device)
    now = dt_util.utcnow()
    there.core.together._tables[there.device.id] = together.Table(now, {"Alex": now, "Sam": now})
    for _ in range(chatting.WIND_DOWN_TURNS + 2):
        assert there.chat.answered(there.device.id, "Autumn is wet") is False
    assert "Talk like family" in there.chat.context(there.device.id)


def test_listening_on_reads_as_quiet() -> None:
    """In a game she let something pass with an answer only the app reads: to her model it's the same as elsewhere."""
    said = [{"role": "user", "content": "Your turn"}, {"role": "assistant", "content": games.LISTENING_ON}]
    read = together.Script(["Alex", "Sam"]).read([*said, {"role": "user", "content": "Mine?"}])
    assert [m["content"] for m in read] == ["Alex: Your turn", together.QUIET, "Sam: Mine?"]
