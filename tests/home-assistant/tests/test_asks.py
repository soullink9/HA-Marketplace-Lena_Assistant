"""Asking on the phone (asks.py): Yes does it, Leave it doesn't, and an unanswered one goes away."""

from datetime import timedelta
from typing import Any

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import async_fire_time_changed, async_mock_service

from custom_components.lena import asks
from custom_components.lena.core import LenaCore
from custom_components.lena.runtime import loaded_core

from .test_lena import OPTIONS, setup

TURN_OFF = 256  # MediaPlayerEntityFeature.TURN_OFF


async def _everyone_out(hass: HomeAssistant, **options: Any) -> tuple[LenaCore, list[ServiceCall]]:
    """Everyone's just left, with a light and the TV still on, and a phone for alerts."""
    hass.states.async_set("light.kitchen", "on", {"friendly_name": "Kitchen light"})
    hass.states.async_set("media_player.tv", "playing", {"friendly_name": "TV", "supported_features": TURN_OFF})
    await setup(hass, dict(OPTIONS, alert_phones=["notify.mobile_app_house"], **options))
    phone = async_mock_service(hass, "notify", "mobile_app_house")
    core = loaded_core(hass)
    assert core is not None
    for person in ("alex", "sam"):
        hass.states.async_set(f"person.{person}", "not_home", {"friendly_name": person.capitalize()})
    await hass.async_block_till_done()
    return core, phone


async def _ten_minutes_on(core: LenaCore) -> None:
    """They've been out for ten minutes: closing up, and asking about the rest."""
    assert core.duties._close_up is not None
    core.duties._close_up()
    await core.duties._on_everyone_out(dt_util.now())


def _tap(hass: HomeAssistant, call: ServiceCall, button: int) -> None:
    """Someone taps a button of that notification: 0 for Yes, 1 for Leave it, 2 for Stop asking."""
    hass.bus.async_fire(asks.EVENT_ACTION, {"action": call.data["data"]["actions"][button]["action"]})


async def test_yes(hass: HomeAssistant) -> None:
    """The TV's still on when everyone's out: she asks, and Yes switches it off, once, and says so."""
    core, phone = await _everyone_out(hass)
    lights = async_mock_service(hass, "light", "turn_off")
    players = async_mock_service(hass, "media_player", "turn_off")
    acted: list[str] = []
    hass.bus.async_listen("lena_acted", lambda event: acted.append(event.data["message"]))
    await _ten_minutes_on(core)
    assert len(lights) == 1  # closing up does the light by itself
    (question,) = phone
    assert question.data["message"] == "Everyone's out, and TV is still on. Turn it off?"
    assert [b["title"] for b in question.data["data"]["actions"]] == ["Yes", "Leave it", "Stop asking"]
    assert "nobody has answered yet: «Everyone's out, and TV is still on. Turn it off?»" in core.context()
    assert not await core.duties.ask_left_on()  # already asked
    hass.bus.async_fire(asks.EVENT_ACTION, {"action": "SOMEONE_ELSES"})
    await hass.async_block_till_done()
    assert players == []
    _tap(hass, question, 0)
    _tap(hass, question, 0)
    await hass.async_block_till_done()
    assert [c.data["entity_id"] for c in players] == ["media_player.tv"]
    assert acted[-1] == "you said yes on your phone"
    assert phone[-1].data["message"] == "Done: turn off TV."
    assert phone[-1].data["data"]["tag"] == question.data["data"]["tag"]  # in the question's place
    assert len(phone) == 2 and core.asks.context() == ""


async def test_leave_it(hass: HomeAssistant) -> None:
    """Leave it does nothing and takes the question away; asking first, the lights are asked about too."""
    core, phone = await _everyone_out(hass, take_over="ask")
    lights = async_mock_service(hass, "light", "turn_off")
    await _ten_minutes_on(core)
    assert phone[0].data["message"] == "Everyone's out, and Kitchen light and TV are still on. Turn them off?"
    _tap(hass, phone[0], 1)
    await hass.async_block_till_done()
    assert lights == [] and phone[1].data["message"] == "clear_notification"
    assert core.asks.waiting == []


async def test_stop_asking(hass: HomeAssistant) -> None:
    """Stop asking leaves it as it is, says so, and she never asks about those things again, only about others."""
    core, phone = await _everyone_out(hass)
    players = async_mock_service(hass, "media_player", "turn_off")
    await core.duties.ask_left_on()
    _tap(hass, phone[0], 2)
    await hass.async_block_till_done()
    assert players == [] and phone[1].data["message"].startswith("Okay, I won't ask about TV again. To change that:")
    assert phone[1].data["data"]["tag"] == phone[0].data["data"]["tag"]  # in the question's place
    core = loaded_core(hass)  # the new option loaded her again
    assert core is not None and core.entry.options["never_ask"] == ["media_player.tv"]
    assert core.asks.waiting == [] and core.asks.today["count"] == 1  # settled, also in what was kept
    assert not await core.duties.ask_left_on() and len(phone) == 2
    assert not await core.asks.ask("tv", "Off?", [("media_player.tv", "turn_off")])
    hass.states.async_set("media_player.den", "playing", {"friendly_name": "Den", "supported_features": TURN_OFF})
    assert await core.duties.ask_left_on()
    assert phone[-1].data["message"] == "Everyone's out, and Den is still on. Turn it off?"


async def test_what_did_not_work(hass: HomeAssistant) -> None:
    """One she may not touch any more, or that refuses, is said as it is."""
    core, phone = await _everyone_out(hass, take_over="ask")
    lights = async_mock_service(hass, "light", "turn_off", raise_exception=ValueError("no"))
    players = async_mock_service(hass, "media_player", "turn_off")
    await core.duties.ask_left_on()
    _tap(hass, phone[0], 0)
    await hass.async_block_till_done()
    assert len(lights) == 1 and len(players) == 1
    assert phone[-1].data["message"] == "Done: turn off TV. I couldn't turn off Kitchen light."
    await core.duties.ask_left_on()
    hass.states.async_remove("light.kitchen")
    hass.states.async_remove("media_player.tv")
    _tap(hass, phone[-1], 0)
    await hass.async_block_till_done()
    assert phone[-1].data["message"].startswith("I couldn't turn off")


async def test_no_answer(hass: HomeAssistant, freezer) -> None:
    """Nobody answers, or someone comes home: the question goes away. It's still waiting after a restart."""
    core, phone = await _everyone_out(hass)
    await core.duties.ask_left_on()
    freezer.tick(timedelta(seconds=2))  # saved
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_reload(core.entry.entry_id)
    core = loaded_core(hass)
    assert core is not None and len(core.asks.waiting) == 1
    freezer.tick(timedelta(hours=2, seconds=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert core.asks.waiting == [] and phone[-1].data["message"] == "clear_notification"
    await core.duties.ask_left_on()
    assert len(core.asks.waiting) == 1
    hass.states.async_set("person.sam", "home", {"friendly_name": "Sam"})
    await hass.async_block_till_done()
    assert core.asks.waiting == [] and phone[-1].data["message"] == "clear_notification"


async def test_when_she_does_not_ask(hass: HomeAssistant) -> None:
    """Not when she does nothing on her own, more than four times a day, about what's not hers to touch, or with no
    phone there; and not about closing up when that was handed back.
    """
    core, phone = await _everyone_out(hass)
    ask = core.asks.ask
    tv = [("media_player.tv", "turn_off")]
    assert not await ask("lock", "Unlock?", [("lock.front", "open")])
    assert not await ask("tv", "On?", [("media_player.tv", "turn_on")])
    core.asks.today["count"] = asks.MAX_A_DAY
    core.asks.today["date"] = dt_util.now().date().isoformat()
    assert not await ask("tv", "Off?", tv)
    core.asks.today["date"] = "2020-01-01"
    hass.services.async_remove("notify", "mobile_app_house")
    assert not await ask("tv", "Off?", tv)
    async_mock_service(hass, "notify", "mobile_app_house", raise_exception=ValueError("gone"))
    assert not await ask("tv", "Off?", tv)
    core.duties.stop(["close_up"])
    assert not await core.duties.ask_left_on()
    hass.config_entries.async_update_entry(core.entry, options=dict(core.entry.options, take_over="off"))
    await hass.async_block_till_done()
    core = loaded_core(hass)
    assert core is not None and not core.asks.on and phone == []
