"""Thinking for herself (thinking.py): what her model may choose, what plain rules hold back, and the trial, which
only notes her ideas.
"""

import asyncio
from datetime import timedelta
import json
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar, entity_registry as er
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.common import async_fire_time_changed, async_mock_service

from custom_components.lena import thinking
from custom_components.lena.core import LenaCore
from custom_components.lena.runtime import loaded_core

from .test_briefing import _lena, _say
from .test_lena import OPTIONS, ordinary_day, setup

PORCH = {"friendly_name": "Porch light"}


def _idea(**fields: Any) -> str:
    """Her model's answer, the way it comes: with a word around it."""
    return "Here: " + json.dumps({"decision": "do", "device": 1, "action": "turn_off", "why": "it's daylight"} | fields)


def _model(core: LenaCore, *answers: str | None) -> list[str]:
    """Her model gives these answers, one each time; returns the prompts it got."""
    asked: list[str] = []
    left = list(answers)

    async def write(prompt: str, **kwargs: Any) -> str | None:
        asked.append(prompt)
        return left.pop(0)

    core.in_her_words = write  # type: ignore[method-assign]
    return asked


async def _house(hass: HomeAssistant, freezer, **options: Any) -> LenaCore:
    """Noon, with the porch light on since the morning."""
    noon = ordinary_day(hass) + timedelta(hours=12)
    freezer.move_to(noon - timedelta(hours=4))
    hass.states.async_set("sun.sun", "above_horizon")
    hass.states.async_set("light.porch", "on", dict(PORCH, brightness=255))
    await setup(hass, dict(OPTIONS, **options))
    freezer.move_to(noon)
    core = loaded_core(hass)
    assert core is not None
    return core


@pytest.mark.parametrize(
    "answer",
    [
        None,
        "I'd leave it.",
        '{"decision": "do"',
        '{"decision": "unlock", "device": 1}',
        '{"decision": "do", "device": 3, "action": "turn_off"}',
        '{"decision": "do", "device": true, "action": "turn_off"}',
        '{"decision": "do", "device": 1, "action": "unlock"}',
        '{"decision": "say", "words": " "}',
    ],
)
def test_not_one_of_the_choices(answer: str | None) -> None:
    """Anything but a choice she was given is no decision."""
    assert thinking.decided(answer, 2) is None


async def test_trial_only_notes(hass: HomeAssistant, freezer) -> None:
    """The default: the idea is on the sensor with why, and nothing happens. She looks again only when something
    changed, and hears what she thought of before.
    """
    core = await _house(hass, freezer)
    lights = async_mock_service(hass, "light", "turn_off")
    asked = _model(core, _idea(), _idea(), _idea(decision="say", words="Lovely day."), None)
    await core.thinking.think()
    await hass.async_block_till_done()
    assert "1. «Porch light» (light, no room): on at 100% for 4 hours; can't tell whether anyone's there" in asked[0]
    assert "2 of 2 people home. It's light outside." in asked[0]
    state = hass.states.get("sensor.lena_thoughts")
    assert state is not None and state.state == "1"
    assert state.attributes["mode"] == "trial"
    assert state.attributes["recent"][0]["what"] == "turn off Porch light"
    assert state.attributes["recent"][0]["done"] == "trial"
    await core.thinking.think()  # nothing changed
    assert len(asked) == 1
    hass.states.async_set("person.sam", "not_home", {"friendly_name": "Sam"})
    await core.thinking.think()
    assert "- turn off Porch light (it's daylight)" in asked[1]
    assert core.thinking.ideas[0]["done"] == "held back: she did, or thought of it, earlier today"
    hass.states.async_set("person.sam", "home", {"friendly_name": "Sam"})
    await core.thinking.think()
    assert core.thinking.ideas[0]["what"] == "Lovely day." and core.thinking.say is None
    hass.states.async_set("person.sam", "not_home", {"friendly_name": "Sam"})
    await core.thinking.think()  # no answer from the model
    assert core.thinking.describe()["looked_today"] == 3
    assert lights == [] and core.duties.did == []


async def test_on_does_it_and_learns(hass: HomeAssistant, freezer) -> None:
    """On: she does it as herself and tells someone after. Changed back, she leaves it be for two weeks."""
    core = await _house(hass, freezer, thinking="on")
    lights = async_mock_service(hass, "light", "turn_off")
    acted: list[str] = []
    hass.bus.async_listen("lena_acted", lambda event: acted.append(event.data["message"]))
    _model(core, _idea(), _idea(), "nothing much")
    await core.thinking.think()
    await hass.async_block_till_done()
    assert [c.data["entity_id"] for c in lights] == ["light.porch"]
    assert acted == ["her own idea: it's daylight"]
    assert "it was your own idea to turn off Porch light (it's daylight)" in core.context()
    hass.states.async_set("light.porch", "off", PORCH)
    freezer.tick(timedelta(minutes=5))
    hass.states.async_set("light.porch", "on", PORCH)
    freezer.tick(timedelta(hours=2))
    await core.thinking.think()
    assert core.thinking.ideas[0]["done"] == "held back: somebody changed it back last time"
    freezer.tick(timedelta(days=15))
    await core.thinking.think()
    assert core.thinking.undone == {} and core.thinking.did == {}
    assert core.thinking.ideas_today() == 0


async def test_held_back(hass: HomeAssistant, freezer) -> None:
    """The plain rules, whatever her model says."""
    core = await _house(hass, freezer, thinking="on", never_touch=["light.shelf"])
    hass.states.async_set("light.shelf", "on")
    hass.states.async_set("cover.blinds", "closed", {"friendly_name": "Blinds", "supported_features": 3})
    held, now = core.thinking.held, dt_util.now()
    assert held("light.shelf", None, "turn_off", now) == "held back: she can't, or may not"
    assert held("light.gone", None, "turn_off", now) == "held back: she can't, or may not"
    assert held("light.porch", None, "open", now) == "held back: she can't, or may not"
    assert held("light.porch", None, "turn_on", now) == "held back: it already is"
    assert held("cover.blinds", None, "open", now) == "held back: it changed within the last hour"
    assert held("light.porch", None, "turn_off", now) is None
    freezer.tick(timedelta(hours=2))
    core.seeing.someone_in = lambda area: True  # type: ignore[method-assign]
    assert held("light.porch", None, "turn_off", now) == "held back: someone's in the room"
    core.seeing.someone_in = lambda area: False  # type: ignore[method-assign]
    hass.states.async_set("sun.sun", "below_horizon")
    assert held("light.porch", None, "turn_off", now) == "held back: it's dark and someone's home"
    assert held("cover.blinds", None, "open", now) == "held back: it's dark out and someone's home"
    core.thinking.today["deeds"] = thinking.MAX_DEEDS
    assert held("light.porch", None, "turn_off", now) == "held back: at most 4 a day"


async def test_what_she_may_decide_about(hass: HomeAssistant, freezer) -> None:
    """No bedrooms, switches, garage doors, or what she was told to stop doing."""
    core = await _house(hass, freezer)
    room = ar.async_get(hass).async_create("Quiet room")
    lamp = er.async_get(hass).async_get_or_create("light", "test", "lamp", suggested_object_id="lamp")
    er.async_get(hass).async_update_entity(lamp.entity_id, area_id=room.id)
    core.duties._bedrooms = lambda: [room.id]  # type: ignore[method-assign]
    for entity_id, state, attributes in (
        ("light.lamp", "on", {}),
        ("switch.freezer", "on", {}),
        ("cover.garage", "open", {"device_class": "garage"}),
        ("fan.attic", "on", {}),
        ("light.hall", "unavailable", {}),
    ):
        hass.states.async_set(entity_id, state, attributes)
    core.takeover.stopped = ["fan.attic|off"]
    assert [s.entity_id for s, _ in core.thinking._things()] == ["light.porch"]


async def test_asks_first(hass: HomeAssistant, freezer) -> None:
    """Taking over asks first: her idea is a question on the phone too, and only a yes does it."""
    core = await _house(hass, freezer, thinking="on", take_over="ask", alert_phones=["notify.mobile_app_house"])
    phone = async_mock_service(hass, "notify", "mobile_app_house")
    lights = async_mock_service(hass, "light", "turn_off")
    _model(core, _idea(), _idea(decision="ask", words="Porch light off?"))
    await core.thinking.think()
    assert phone[0].data["message"] == "Shall I turn off Porch light? It's daylight."
    assert core.thinking.ideas[0]["done"] == "asked" and lights == []
    core.thinking.did.clear()
    hass.states.async_set("person.sam", "not_home", {"friendly_name": "Sam"})
    await core.thinking.think()  # one question at a time
    assert core.thinking.ideas[0]["done"] == "held back: she couldn't ask on a phone"


async def test_says_it_to_whoever_comes_in(hass: HomeAssistant, hass_client, freezer) -> None:
    """Something to say waits for someone to come in, for an hour, and at most twice a day."""
    core, device, _ = await _lena(hass, hass_client, thinking="on")
    freezer.move_to(ordinary_day(hass) + timedelta(hours=13))
    hass.states.async_set("light.porch", "on", PORCH)
    say = _idea(decision="say", words="The porch light's been on all day.")
    _model(core, say, say, say)
    await core.thinking.think()
    assert await _say(core, device) == "The porch light's been on all day."
    assert core.thinking.ideas[0]["done"] == "said" and await _say(core, device) == ""
    for brightness in (10, 20):
        hass.states.async_set("light.porch", "on", dict(PORCH, brightness=brightness))
        await core.thinking.think()
    assert core.thinking.ideas[0]["done"] == "held back: she says at most 2 a day"
    assert core.thinking.to_say(dt_util.now()) is not None
    assert core.thinking.to_say(dt_util.now() + timedelta(minutes=61)) is None


async def test_gives_way_to_people(hass: HomeAssistant, freezer) -> None:
    """She thinks on her own time: half an hour apart, not at night, and stops when someone talks to her."""
    core = await _house(hass, freezer)
    started = 0

    async def slowly() -> None:
        nonlocal started
        started += 1
        await asyncio.Event().wait()

    core.thinking.think = slowly  # type: ignore[method-assign]

    async def later(**after: int) -> None:
        freezer.tick(timedelta(**after))
        async_fire_time_changed(hass, dt_util.utcnow())
        await asyncio.sleep(0)
        await asyncio.sleep(0)

    await later(minutes=5)
    assert started == 0  # nothing writes for her
    core.writes = lambda: True  # type: ignore[method-assign]
    await later(minutes=5)
    await later(minutes=5)
    assert started == 1  # still at it
    core.briefings.hold(core)
    await asyncio.sleep(0)
    assert core.thinking._task is not None and core.thinking._task.cancelled()
    core.briefings._talk_until = None
    await later(minutes=5)
    assert started == 2
    core.thinking.hold()
    freezer.move_to(ordinary_day(hass) + timedelta(hours=26))
    await later(minutes=5)
    assert started == 2
    core.briefings.async_stop()


async def test_off_with_taking_over(hass: HomeAssistant, freezer) -> None:
    """She doesn't think about the house when she takes nothing over."""
    core = await _house(hass, freezer, take_over="off", thinking="on")
    assert core.thinking.mode == "off" and core.thinking._unsub is None


async def test_not_to_be_asked_about(hass: HomeAssistant, freezer) -> None:
    """What someone doesn't want to be asked about is held back when she'd ask, and still hers when she just does it."""
    phones = ["notify.mobile_app_house"]
    core = await _house(hass, freezer, thinking="on", never_ask=["light.porch"], alert_phones=phones)
    phone = async_mock_service(hass, "notify", "mobile_app_house")
    lights = async_mock_service(hass, "light", "turn_off")
    _model(core, _idea(decision="ask", words="Porch light off?"), _idea())
    await core.thinking.think()
    assert core.thinking.ideas[0]["done"] == "held back: you'd rather not be asked about it" and phone == []
    core.thinking._seen = ""
    await core.thinking.think()
    assert core.thinking.ideas[0]["done"] == "done" and len(lights) == 1
