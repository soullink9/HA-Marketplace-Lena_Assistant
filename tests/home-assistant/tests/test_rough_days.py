"""A bad day (rough_days.py): gentler with that person until the next morning, small things wait, and she asks once
how they're doing.
"""

from datetime import timedelta

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import llm
from homeassistant.util import dt as dt_util
import pytest

from custom_components.lena.runtime import loaded_core

from .test_briefing import _lena, _say, _written
from .test_lena import context, ordinary_day


async def test_gentler_until_the_next_morning(hass: HomeAssistant, hass_client, freezer) -> None:
    """ "I'm sick today": her context says so to that person, or when she can't tell who it is, never to others;
    it's no memory, and it's over the next morning.
    """
    core, _, _ = await _lena(hass, hass_client)
    day = ordinary_day(hass)
    freezer.move_to(day + timedelta(hours=9))
    api = await llm.async_get_api(hass, "lena", context())
    saved = await api.async_call_tool(
        llm.ToolInput(
            tool_name="remember_fact", tool_args={"fact": "Alex is sick today", "about": "Alex", "kind": "rough_day"}
        )
    )
    assert saved.data["saved"] == "Alex: «Alex is sick today», until 6:30 AM tomorrow"
    assert core.memory == []
    theirs = core.context(person="Alex")
    assert "Alex is having a rough day (said less than an hour ago: «Alex is sick today»)" in theirs
    assert "still entirely yourself" in theirs
    assert "If this is Alex you're talking with: they're having a rough day" in core.context()
    assert "rough day" not in core.context(person="Sam")
    freezer.move_to(day + timedelta(days=1, hours=6, minutes=31))
    assert "rough day" not in core.context(person="Alex")


async def test_small_things_wait(hass: HomeAssistant, hass_client, freezer) -> None:
    """While they're home she skips a late habit, writes softly, and a few hours on asks how they are, once."""
    core, device, _ = await _lena(hass, hass_client, follow_up_listen=True)
    day = ordinary_day(hass)
    freezer.move_to(day + timedelta(hours=13))
    groups = {
        "weekday": {"usual": 13 * 60, "spread": 5, "days": 10},
        "weekend": {"usual": 13 * 60, "spread": 5, "days": 4},
    }
    core.routines.to_mention = lambda now: ("sensor.coffee", "Coffee", groups)  # type: ignore[method-assign]
    core.routines.mention = lambda entity_id: None  # type: ignore[method-assign]
    core.remember("Slept terribly", "Alex", "rough_day")
    softened = core.in_her_words
    asked = _written(core, None)
    assert await _say(core, device) == ""
    freezer.move_to(day + timedelta(hours=16, minutes=1))
    assert await core.briefings.something_to_say(core, device, listens=True) == ("How are you doing, Alex?", True)
    assert "Don't say what was wrong" in asked[0]
    freezer.move_to(day + timedelta(hours=17))
    assert await _say(core, device) == ""  # once
    # They go out: the others get the small things again.
    hass.states.async_set("person.alex", "not_home", {"friendly_name": "Alex"})
    assert "Coffee" in await _say(core, device)

    # What she writes meanwhile is softer.
    hass.states.async_set("person.alex", "home", {"friendly_name": "Alex"})
    prompts: list[str] = []

    async def process(call) -> dict:
        prompts.append(call.data["text"])
        return {"response": {"speech": {"plain": {"speech": "Hi."}}}}

    from homeassistant.core import SupportsResponse

    hass.services.async_register("conversation", "process", process, supports_response=SupportsResponse.ONLY)
    core.writing_agent = lambda: "conversation.writer"  # type: ignore[method-assign]
    assert await softened("Say hi.") == "Hi."
    assert "you're entirely yourself, only softer" in prompts[0]


async def test_whose_and_better(hass: HomeAssistant, hass_client, freezer) -> None:
    """Who said it, else the only one home, else she asks; "I'm better" ends it."""
    core, _, _ = await _lena(hass, hass_client, household=["Robin"])
    freezer.move_to(ordinary_day(hass) + timedelta(hours=22))
    with pytest.raises(ServiceValidationError):
        core.remember("Slept badly", None, "rough_day")
    core.remember("Slept badly", None, "rough_day", by="Sam")
    assert core.rough_days.now()["Sam"]["until"].startswith(
        (dt_util.now() + timedelta(days=2)).date().isoformat()
    )  # said in the evening: tomorrow counts too
    core.remember("Has a cold", "Robin", "rough_day")
    assert core.rough_days._home("Robin")
    assert core.rough_days.to_ask(dt_util.now() + timedelta(hours=4)) is None  # the middle of the night
    assert core.forget("rough day") == (None, [])  # whose?
    assert core.forget("rough day Sam") == ("Sam's rough day", [])
    assert core.forget("Robin's rough day is over")[0] == "Robin's rough day"
    core.rough_days.asked("Sam")  # no longer there: nothing to note
    hass.states.async_set("person.sam", "not_home", {"friendly_name": "Sam"})
    core.remember("Slept badly", None, "rough_day")
    assert list(core.rough_days.now()) == ["Alex"]
    await hass.async_block_till_done()
    assert loaded_core(hass) is core
