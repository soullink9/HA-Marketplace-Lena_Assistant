"""Promises (promises.py): what she can watch for, doing it and telling them once it happens, wherever they are."""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any
from unittest.mock import AsyncMock, patch

from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er, llm
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_mock_service

from custom_components.lena import history, promises
from custom_components.lena.core import LenaCore
from custom_components.lena.promises import PromiseError
from custom_components.lena.runtime import loaded_core

from .test_lena import OPTIONS, _display, context, ordinary_day, setup


async def _lena(
    hass: HomeAssistant, hass_client: Callable[[], Awaitable[Any]], freezer, **options: Any
) -> tuple[LenaCore, dr.DeviceEntry]:
    """Lena one afternoon, with a wall display in the Hall that watches a presence sensor there, nobody in the
    room yet, a phone for alerts, and blinds in the Living room.
    """
    hass.states.async_set("cover.blinds", "open", {"friendly_name": "Living room blinds", "device_class": "blind"})
    hass.states.async_set("binary_sensor.door", "off", {"friendly_name": "Back door", "device_class": "door"})
    hass.states.async_set("binary_sensor.hall", "off", {"friendly_name": "Hall presence", "device_class": "occupancy"})
    await setup(hass, dict(OPTIONS, alert_phones=["notify.mobile_app_house"], **options))
    client = await hass_client()
    device = dr.async_get(hass).async_get(await _display(hass, client, "hall-tab", "Hall tablet", "Hall"))
    freezer.move_to(ordinary_day(hass) + timedelta(hours=14))
    core = loaded_core(hass)
    assert core is not None and device is not None
    core.briefings._said[device.id] = {"sensor": "binary_sensor.hall"}
    core.hub.report(device.id, [], 40, phase="idle", wall=True)
    return core, device


def _set(hass: HomeAssistant, entity_id: str, state: str) -> None:
    """Changes a state, keeping its attributes."""
    old = hass.states.get(entity_id)
    hass.states.async_set(entity_id, state, dict(old.attributes) if old else {})


async def _call(hass: HomeAssistant, **args: Any) -> llm.ToolResult:
    """Calls make_promise through her API, as her agent would."""
    api = await llm.async_get_api(hass, "lena", context())
    result = await api.async_call_tool(llm.ToolInput(tool_name="make_promise", tool_args=args))
    assert isinstance(result, llm.ToolResult)
    return result


async def test_tells_them_in_the_room_they_are_in(hass: HomeAssistant, hass_client, freezer) -> None:
    """ "Tell me when Sam gets home": said on the display where someone is, once, and never on the phone too."""
    core, device = await _lena(hass, hass_client, freezer)
    phone = async_mock_service(hass, "notify", "mobile_app_house")
    _set(hass, "person.sam", "not_home")
    made = await _call(hass, action="make", watch="Sam", becomes="gets home", message="Sam just got home.")
    assert made.data == {"promised": True, "when": "Sam gets home", "until": "2:00 PM tomorrow"}
    assert "when Sam gets home, tell them «Sam just got home.» (until 2:00 PM tomorrow)" in core.context()
    _set(hass, "binary_sensor.hall", "on")
    _set(hass, "person.sam", "home")
    await asyncio.sleep(0)
    commands, _ = core.hub.collect(device.id, 0, None)
    await hass.async_block_till_done()
    assert [c["message"] for c in commands] == ["Sam just got home."] and commands[0]["chime"] is True
    assert phone == [] and core.promises.open() == []
    assert "Kept less than an hour ago: Sam gets home; told them: «Sam just got home.»" in core.context()
    # Only once: Sam going out and coming back isn't told again.
    _set(hass, "person.sam", "not_home")
    _set(hass, "person.sam", "home")
    await hass.async_block_till_done()
    assert core.hub.collect(device.id, 1, core.hub.boot)[0] == []


async def test_tells_them_on_the_phone(hass: HomeAssistant, hass_client, freezer) -> None:
    """Whoever asked is out: their own phone, not the house's; with an empty house and no phone it waits for the
    next time someone comes in, or talks to her.
    """
    core, device = await _lena(hass, hass_client, freezer)
    phone = MockConfigEntry(domain="mobile_app", title="Alex's phone")
    phone.add_to_hass(hass)
    pixel = dr.async_get(hass).async_get_or_create(
        config_entry_id=phone.entry_id, identifiers={("mobile_app", "x")}, name="Pixel"
    )
    er.async_get(hass).async_get_or_create(
        "device_tracker", "mobile_app", "x", suggested_object_id="pixel", config_entry=phone, device_id=pixel.id
    )
    hass.states.async_set("person.alex", "work", {"friendly_name": "Alex", "device_trackers": ["device_tracker.pixel"]})
    pixels = async_mock_service(hass, "notify", "mobile_app_pixel")
    house = async_mock_service(hass, "notify", "mobile_app_house")
    _set(hass, "binary_sensor.hall", "on")  # someone else is in the hall: it isn't for them
    core.promises.make("back door", "opens", "The back door just opened.", who="Alex")
    _set(hass, "binary_sensor.door", "on")
    await hass.async_block_till_done()
    assert [c.data["message"] for c in pixels] == ["The back door just opened."] and house == []

    # Nobody known asked and nobody's in the hall: the phones for alerts.
    _set(hass, "binary_sensor.hall", "off")
    freezer.tick(timedelta(seconds=11))  # a moment ago would still count as here
    core.promises.make("back door", "is closed")
    _set(hass, "binary_sensor.door", "off")
    await hass.async_block_till_done()
    assert [c.data["message"] for c in house] == ["Back door is closed."]

    # No phone takes it: she keeps it, for whoever comes in.
    hass.services.async_remove("notify", "mobile_app_house")
    core.promises.make("back door", "opens", "The back door just opened.")
    _set(hass, "binary_sensor.door", "on")
    await hass.async_block_till_done()
    assert "you haven't told anyone yet" in core.context()
    core.presence["spoken"]["count"] = 99  # someone asked for it, so the day's number doesn't matter
    freezer.tick(timedelta(hours=1))
    _set(hass, "binary_sensor.hall", "on")
    assert await core.briefings.something_to_say(core, device, "binary_sensor.hall") == (
        "I said I'd tell you: The back door just opened. That was at 2:00 PM.",
        False,
    )
    assert core.promises.to_tell() is None


async def test_someone_else_is_told_later(hass: HomeAssistant, hass_client, freezer) -> None:
    """A promise nobody could be told about waits for the one who asked; talking to her tells them too."""
    core, _ = await _lena(hass, hass_client, freezer)
    hass.services.async_remove("notify", "mobile_app_house")
    core.promises.make("back door", "opens", "It's open.", who="Alex")
    _set(hass, "person.alex", "not_home")
    _set(hass, "binary_sensor.door", "on")
    await hass.async_block_till_done()
    assert core.promises.to_tell() is None
    _set(hass, "person.alex", "home")
    assert core.promises.to_tell() is not None
    assert "so tell them now: «It's open.»" in core.context(talking=True)
    assert core.promises.to_tell() is None
    freezer.tick(timedelta(hours=25))
    assert core.promises.context(False) == ""  # forgotten after a day


async def test_does_it_when_it_happens(hass: HomeAssistant, hass_client, freezer) -> None:
    """ "If it rains, close the blinds": closed as herself, then told; and honestly when it didn't work."""
    core, _ = await _lena(hass, hass_client, freezer)
    house = async_mock_service(hass, "notify", "mobile_app_house")
    closed = async_mock_service(hass, "cover", "close_cover")
    acted: list[str] = []
    hass.bus.async_listen("lena_acted", lambda event: acted.append(event.data["message"]))
    made = await _call(
        hass, action="make", watch="weather", becomes="rain", do="close", things="living room blinds", days=3
    )
    assert made.data["when"] == "it rains" and made.data["then"] == "close Living room blinds"
    assert "when it rains, close Living room blinds, and tell them" in core.context()
    _set(hass, "weather.home", "pouring")
    await hass.async_block_till_done()
    assert [c.data["entity_id"] for c in closed] == ["cover.blinds"]
    assert acted == ["keeping a promise: it rains"]
    assert house[-1].data["message"] == "It rains. You asked me to close Living room blinds: done."

    # On the never-touch list since: not done, and she doesn't say it was.
    _set(hass, "weather.home", "sunny")
    core.promises.make("weather", "rain", "It's raining, so I closed the blinds.", "close", ["blinds"])
    hass.config_entries.async_update_entry(core.entry, options=dict(core.entry.options, never_touch=["cover.blinds"]))
    await hass.async_block_till_done()
    core = loaded_core(hass)
    assert core is not None and len(core.promises.open()) == 1  # kept through the reload
    _set(hass, "weather.home", "rainy")
    await hass.async_block_till_done()
    assert len(closed) == 1
    assert house[-1].data["message"] == "It rains, but I couldn't close Living room blinds."


async def test_happened_while_home_assistant_was_off(hass: HomeAssistant, hass_client, freezer) -> None:
    """A promise is looked at again when she starts."""
    core, _ = await _lena(hass, hass_client, freezer)
    house = async_mock_service(hass, "notify", "mobile_app_house")
    core.promises.make("back door", "opens", "It's open.")
    with patch.object(promises.Promises, "_on_change"):
        core.promises._watch()
        _set(hass, "binary_sensor.door", "on")
        await hass.async_block_till_done()
    assert house == []
    core.promises._look(hass)
    await hass.async_block_till_done()
    assert [c.data["message"] for c in house] == ["It's open."]


async def test_what_she_will_not_promise(hass: HomeAssistant, hass_client, freezer) -> None:
    """Locks and garage doors stay with the household, what's already so isn't promised, and what isn't clear
    comes back as something to ask.
    """
    core, _ = await _lena(hass, hass_client, freezer)
    hass.states.async_set("lock.front", "locked", {"friendly_name": "Front door lock"})
    hass.states.async_set("cover.garage", "closed", {"friendly_name": "Garage", "device_class": "garage"})
    make = core.promises.make
    for action, thing in (("turn_on", "front door lock"), ("open", "garage"), ("turn_off", "blinds")):
        with pytest.raises(PromiseError, match="on your own you only do lights"):
            make("Sam", "leaves", action=action, things=[thing])
    with pytest.raises(PromiseError, match="Nothing called boat"):
        make("Sam", "leaves", action="open", things=["boat"])
    with pytest.raises(PromiseError, match="what to do it to"):
        make("Sam", "leaves", action="open")
    with pytest.raises(PromiseError, match="who's asking"):
        make("me", "home")
    with pytest.raises(history.HistoryError, match="Nothing called boat"):
        make("boat", "open")
    already = await _call(hass, action="make", watch="Sam", becomes="home")
    assert already.data["already"] == "It's already so: Sam gets home." and core.promises.open() == []
    missing = await _call(hass, action="make", watch="Sam")
    assert missing.error and "what it must become" in missing.data["error"]
    with patch.object(promises, "MAX_THINGS", 0), pytest.raises(PromiseError, match="That's 1 things"):
        make("Sam", "leaves", action="close", things=["blinds"])
    make("Sam", "leaves")
    make("Sam", "leaves")  # asked twice: one promise
    assert len(core.promises.open()) == 1
    with patch.object(promises, "MAX_OPEN", 1), pytest.raises(PromiseError, match="already made 1"):
        make("Alex", "leaves")


async def test_list_and_cancel(hass: HomeAssistant, hass_client, freezer) -> None:
    """She says what she's promised, and drops the ones they don't need any more."""
    core, _ = await _lena(hass, hass_client, freezer)
    core.promises.make("Sam", "leaves", who="Alex")
    core.promises.make("everyone", "away")
    listed = await _call(hass, action="list")
    assert listed.data["promises"] == ["when Sam leaves, tell Alex", "when everyone's out, tell them"]
    assert (await _call(hass, action="cancel", which="the boat")).error
    assert (await _call(hass, action="cancel", which="Sam")).data == {"cancelled": ["when Sam leaves, tell Alex"]}
    assert (await _call(hass, action="cancel", which="all of them")).error  # "them" is no word of theirs
    assert (await _call(hass, action="cancel", which="all")).data["cancelled"] == ["when everyone's out, tell them"]
    core.promises.make("Sam", "leaves", days=0.1)
    freezer.tick(timedelta(hours=3))
    assert core.promises.open() == []  # its time was up


def _condition(state: str, becomes: str, entity_id: str = "sensor.thing", **attributes: Any) -> promises.Watched:
    return promises.condition(State(entity_id, state, {"friendly_name": "Thing", **attributes}), becomes)


@pytest.mark.parametrize(
    ("entity_id", "attributes", "now", "becomes", "words", "then"),
    [
        ("binary_sensor.x", {"device_class": "window"}, "off", "opened", "Thing is open", "on"),
        ("binary_sensor.x", {}, "on", "stops", "Thing is off", "off"),
        ("light.x", {}, "off", "turned on", "Thing is on", "on"),
        ("lock.x", {}, "locked", "unlocks", "Thing is unlocked", "unlocked"),
        ("lock.x", {}, "unlocked", "locked", "Thing is locked", "locked"),
        ("cover.x", {}, "open", "shut", "Thing is closed", "closed"),
        ("cover.x", {}, "closed", "is open", "Thing is open", "open"),
        ("sensor.x", {}, "run", "finished", "Thing is finished", "End"),
        ("sensor.x", {}, "run", "Drying", "Thing is drying", "drying"),
        ("sensor.x", {"options": ["pre_wash", "spin"]}, "pre_wash", "pre wash", "Thing is pre wash", "pre_wash"),
        ("sensor.x", {"unit_of_measurement": "°F"}, "20", "above 25.5", "Thing goes above 25.5°F", "26"),
        ("sensor.x", {"unit_of_measurement": "%"}, "50", "drops below 20%", "Thing goes below 20%", "19"),
        ("media_player.x", {}, "off", "starts", "Thing is on", "idle"),
        ("media_player.x", {}, "off", "playing", "Thing is playing", "playing"),
        ("media_player.x", {}, "playing", "stops", "Thing is finished", "idle"),
        ("climate.x", {}, "off", "on", "Thing is on", "heat"),
        ("vacuum.x", {}, "cleaning", "docked", "Thing is docked", "docked"),
    ],
)
def test_conditions(entity_id: str, attributes: dict, now: str, becomes: str, words: str, then: str) -> None:
    """What people say a thing becomes, as the states it has."""
    watched = _condition(now, becomes, entity_id, **attributes)
    assert watched.words == words
    assert watched.matches(State(entity_id, then, attributes)) is True
    assert watched.matches(State(entity_id, "unavailable")) is None
    assert promises.Watched(**watched.as_dict()) == watched


@pytest.mark.parametrize(
    ("entity_id", "attributes", "now", "becomes", "problem"),
    [
        ("sensor.x", {}, "run", "above 3", "isn't a number"),
        ("sensor.x", {}, "20", "warm", "say above or below what"),
        ("sensor.x", {"options": ["wash", "spin"]}, "wash", "blue", "can become: wash, spin"),
        ("cover.x", {}, "open", "blue", "open or closed"),
        ("light.x", {}, "on", "blue", "on or off"),
        ("lock.x", {}, "locked", "blue", "can become: locked, unlocked, jammed"),
    ],
)
def test_unclear_conditions(entity_id: str, attributes: dict, now: str, becomes: str, problem: str) -> None:
    """What it can become, when what they said isn't it."""
    with pytest.raises(PromiseError, match=problem):
        _condition(now, becomes, entity_id, **attributes)


async def test_what_she_watches(hass: HomeAssistant, hass_client, freezer) -> None:
    """People, the house, the weather and the sun, however they're said."""
    core, _ = await _lena(hass, hass_client, freezer)
    hass.states.async_set("zone.work", "0", {"friendly_name": "Work"})
    hass.states.async_set("sun.sun", "above_horizon")

    def watched(watch: str, becomes: str, who: str | None = None) -> dict[str, Any]:
        return {k: v for k, v in core.promises.watched(watch, becomes, who).as_dict().items() if k != "entity_id"}

    assert watched("I", "leave", "Alex") == {"words": "Alex leaves", "other_than": ["home"]}
    assert watched("Sam", "not home")["words"] == "Sam leaves"
    assert watched("sam", "arrives at work") == {"words": "Sam gets to Work", "states": ["Work"]}
    assert watched("the house", "is empty") == {"words": "everyone's out", "below": 1}
    assert watched("everyone", "is home") == {"words": "everyone's home", "above": 1}
    assert watched("someone", "gets home") == {"words": "someone gets home", "above": 0}
    assert watched("it", "starts raining")["words"] == "it rains"
    assert watched("the weather", "stops raining")["words"] == "it stops raining"
    assert watched("outside", "below 32") == {
        "words": "it goes below 32°F outside",
        "below": 32,
        "attribute": "temperature",
    }
    assert watched("it", "gets dark") == {"words": "it's dark", "states": ["below_horizon"]}
    with pytest.raises(PromiseError, match="home, away, Work"):
        watched("Sam", "purple")
    with pytest.raises(PromiseError, match="home, or away"):
        watched("everyone", "purple")
    hass.config_entries.async_update_entry(core.entry, options={**core.entry.options, "weather": None})
    assert core.promises.watched("weather", "rain", None)  # the only one there is
    hass.states.async_set("weather.cabin", "sunny")
    with pytest.raises(PromiseError, match="none is chosen"):
        core.promises.watched("weather", "rain", None)


async def test_doorbell_and_rooms(hass: HomeAssistant, hass_client, freezer) -> None:
    """A doorbell's event counts when it happens, not for having happened; and things are found by their room."""
    core, device = await _lena(hass, hass_client, freezer)
    house = async_mock_service(hass, "notify", "mobile_app_house")
    hass.states.async_set("event.bell", "2026-01-01T00:00:00+00:00", {"friendly_name": "Doorbell"})
    with patch.object(history, "_exposed", return_value=True):  # events aren't shared until someone does
        core.promises.make("doorbell", "rings", "Someone's at the door.")
    _set(hass, "event.bell", "2026-01-01T00:01:00+00:00")
    await hass.async_block_till_done()
    assert len(house) == 1
    lamp = er.async_get(hass).async_get_or_create("light", "test", "lamp", original_name="Lamp")
    er.async_get(hass).async_update_entity(lamp.entity_id, area_id=ar.async_get(hass).async_create("Den").id)
    hass.states.async_set(lamp.entity_id, "on", {"friendly_name": "Lamp"})
    assert core.promises.things(["the den lights"], "turn_off") == [lamp.entity_id]
    # A display that's listening, or with Do not disturb on, isn't spoken over.
    _set(hass, "binary_sensor.hall", "on")
    assert core.promises.rooms_with_someone(None) == [device]
    core.hub.reported[device.id].phase = "listening"
    assert core.promises.rooms_with_someone(None) == []
    core.presence["do_not_disturb"] = True
    assert core.promises.rooms_with_someone(None) == []


async def test_display_that_does_not_answer(hass: HomeAssistant, hass_client, freezer) -> None:
    """The display doesn't take it in time: taken back, and the phone gets it."""
    core, device = await _lena(hass, hass_client, freezer)
    house = async_mock_service(hass, "notify", "mobile_app_house")
    _set(hass, "binary_sensor.hall", "on")
    core.promises.make("back door", "opens", "It's open.")
    with patch.object(core.hub, "collected", AsyncMock(return_value=False)):
        _set(hass, "binary_sensor.door", "on")
        await hass.async_block_till_done()
    assert len(house) == 1 and core.hub.collect(device.id, 0, None)[0] == []


async def test_when_ahead() -> None:
    """How she says until when."""
    from custom_components.lena import brain

    now = dt_util.now().replace(year=2026, month=11, day=16, hour=15, minute=5)
    assert brain.when_ahead(now, now) == "3:05 PM today"
    assert brain.when_ahead(now + timedelta(days=1), now) == "3:05 PM tomorrow"
    assert brain.when_ahead(now + timedelta(days=3), now) == "3:05 PM on Thursday"
    assert brain.when_ahead(now + timedelta(days=20), now) == "3:05 PM on December 6"
