"""The household's automations come first (automations.py), with Home Assistant's own automations running: she leaves
what one set, doesn't fight one that puts things back, and takes nothing for a habit that one does.
"""

from collections.abc import AsyncGenerator
from datetime import datetime, timedelta
from typing import Any

from homeassistant.core import Context, HomeAssistant, ServiceCall
from homeassistant.helpers.target import TargetSelection, async_extract_referenced_entity_ids
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.common import async_fire_time_changed

from custom_components.lena.automations import PUT_BACK_DAYS, RUNS_KEPT, Automations
from custom_components.lena.core import LenaCore

from .test_duties import PERSON, _area, _lena, _phone, _place, _player
from .test_thinking import _idea, _model

LAMP = "light.office_lamp"
ACTIONS = {
    ("light", "turn_on"): "on",
    ("light", "turn_off"): "off",
    ("fan", "turn_off"): "off",
    ("cover", "open_cover"): "open",
    ("cover", "close_cover"): "closed",
    ("media_player", "media_pause"): "paused",
    ("media_player", "media_play"): "playing",
    ("climate", "set_hvac_mode"): None,
}


@pytest.fixture(autouse=True)
async def automations_off(hass: HomeAssistant) -> AsyncGenerator[None]:
    """Switches the automations off after each test: Home Assistant only drops their timers then."""
    yield
    if names := hass.states.async_entity_ids("automation"):
        await hass.services.async_call("automation", "turn_off", {"entity_id": names}, blocking=True)


def _works(hass: HomeAssistant) -> list[tuple[str, str]]:
    """A house where actions do what they say, for the cause they were called for. Returns what was called, as
    (action, entity), her own and the automations'.
    """
    called: list[tuple[str, str]] = []

    async def act(call: ServiceCall) -> None:
        found = async_extract_referenced_entity_ids(hass, TargetSelection(dict(call.data)))
        everything = hass.states.async_entity_ids(call.domain) if call.data.get("entity_id") in ("all", ["all"]) else []
        for entity_id in sorted({*found.referenced, *found.indirectly_referenced, *everything}):
            state = hass.states.get(entity_id)
            if state is None or state.domain != call.domain:
                continue
            called.append((call.service, entity_id))
            attrs = dict(state.attributes)
            if "brightness_pct" in call.data:
                attrs["brightness"] = round(call.data["brightness_pct"] * 2.55)
            elif "brightness" in call.data:
                attrs["brightness"] = call.data["brightness"]
            to = ACTIONS[call.domain, call.service] or call.data["hvac_mode"]
            hass.states.async_set(entity_id, to, attrs, context=call.context)

    for domain, service in ACTIONS:
        hass.services.async_register(domain, service, act)
    return called


async def _automation(hass: HomeAssistant, *automations: dict[str, Any]) -> None:
    """Home Assistant's own automations, set up as in its editor."""
    named = [{"alias": f"Automation {n}", "id": f"a{n}", **a} for n, a in enumerate(automations)]
    assert await async_setup_component(hass, "automation", {"automation": named})
    await hass.async_block_till_done()


def _at(time: str, action: str, target: dict[str, Any], **data: Any) -> dict[str, Any]:
    """An automation that does something at a time, which nothing with a context set off."""
    return {
        "triggers": [{"trigger": "time", "at": time}],
        "actions": [{"action": action, "target": target, "data": data}],
    }


async def _pass(hass: HomeAssistant, freezer, until: datetime) -> None:
    """The clock runs on, in steps of 15 seconds, so everything comes at its own time."""
    while dt_util.now() < until:
        freezer.tick(timedelta(seconds=15))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()


def _today(hour: int, minute: int = 0) -> datetime:
    return dt_util.start_of_local_day() + timedelta(hours=hour, minutes=minute)


def _auto(core: LenaCore) -> Automations:
    return core.takeover.automations


async def test_the_office_lamp(hass: HomeAssistant, freezer) -> None:
    """The lamp comes on at 6:00 in an office nobody's been in all night, by an automation: it stays on. She used to
    dim it at 6:00:15 and switch it off at 6:02:15. One that somebody left on in the same room still goes off.
    """
    core = await _lena(hass, freezer)
    called = _works(hass)
    _place(hass, "binary_sensor.office_motion", "Office", "off", device_class="motion")
    _place(hass, LAMP, "Office", "off", friendly_name="Office Lamp", brightness=255)
    _place(hass, "light.desk", "Office", "on", friendly_name="Desk light", brightness=255)
    await _automation(hass, _at("06:00:00", "light.turn_on", {"entity_id": LAMP}))
    await _pass(hass, freezer, _today(7))
    lamp = hass.states.get(LAMP)
    assert lamp is not None and lamp.state == "on" and lamp.attributes["brightness"] == 255
    assert [c for c in called if c[1] == LAMP] == [("turn_on", LAMP)]
    assert called.count(("turn_off", "light.desk")) == 1
    # Nor is it anybody's habit: nobody but the automation touched it.
    assert not [key for key in core.takeover.log if key.startswith(LAMP)]
    # Everyone goes out: closing up leaves it on too.
    hass.states.async_set("person.alex", "not_home")
    hass.states.async_set("person.sam", "not_home")
    assert await core.duties.close_up() == []
    # Someone switches it off and on again: now it's one somebody left on.
    hass.states.async_set(LAMP, "off", context=PERSON)
    hass.states.async_set(LAMP, "on", {"friendly_name": "Office Lamp"}, context=PERSON)
    await hass.async_block_till_done()
    assert await core.duties.close_up() == ["Office Lamp"]


async def test_a_light_just_switched_on(hass: HomeAssistant, freezer) -> None:
    """Somebody switches a light on in a room whose sensor hasn't seen anyone for hours: they're there, so the half
    hour starts then.
    """
    core = await _lena(hass, freezer)
    called = _works(hass)
    _place(hass, "binary_sensor.den_motion", "Den", "off", device_class="motion")
    _place(hass, "light.den", "Den", "off", friendly_name="Den lamp", brightness=200)
    freezer.move_to(_today(14))
    hass.states.async_set("light.den", "on", {"friendly_name": "Den lamp", "brightness": 200}, context=PERSON)
    freezer.tick(timedelta(minutes=29))
    assert await core.duties.tidy_rooms(dt_util.now()) == []
    freezer.tick(timedelta(minutes=2))
    assert await core.duties.tidy_rooms(dt_util.now()) == [_area(hass, "Den")]
    assert called == [("turn_on", "light.den")]


async def test_during_the_warning(hass: HomeAssistant, freezer) -> None:
    """Two minutes dimmed: what an automation changes or turns on again meanwhile is its own, and someone switching
    a light there brings the others back.
    """
    core = await _lena(hass, freezer)
    called = _works(hass)
    _place(hass, "binary_sensor.den_motion", "Den", "off", device_class="motion")
    for name in ("one", "two", "three"):
        _place(hass, f"light.{name}", "Den", "on", friendly_name=name, brightness=200)
    await _automation(
        hass,
        _at("14:01:00", "light.turn_on", {"entity_id": "light.one"}, brightness_pct=80),
        _at("14:01:00", "light.turn_on", {"entity_id": "light.two"}),  # on already: nothing changes
    )
    freezer.move_to(_today(14))
    assert await core.duties.tidy_rooms(dt_util.now()) == [_area(hass, "Den")]
    # The lights say themselves how far they've dimmed: that isn't somebody at the switch.
    hass.states.async_set("light.three", "on", {"friendly_name": "three", "brightness": 52}, context=Context())
    await _pass(hass, freezer, _today(14, 3))
    levels = {n: s.attributes["brightness"] for n in ("one", "two") if (s := hass.states.get(f"light.{n}"))}
    assert levels == {"one": 204, "two": 200}
    assert [c for c in called if c[0] == "turn_off"] == [("turn_off", "light.three")]

    # Another room, another time: somebody switches one of its lights off themselves.
    _place(hass, "binary_sensor.attic_motion", "Attic", "off", device_class="motion")
    _place(hass, "light.attic", "Attic", "on", friendly_name="Attic", brightness=200)
    _place(hass, "light.stairs", "Attic", "on", friendly_name="Stairs", brightness=200)
    freezer.tick(timedelta(minutes=31))
    assert await core.duties.tidy_rooms(dt_util.now()) == [_area(hass, "Attic")]
    hass.states.async_set("light.stairs", "off", context=Context())
    await hass.async_block_till_done()
    attic = hass.states.get("light.attic")
    assert attic is not None and attic.attributes["brightness"] == 200
    assert core.duties.dimmed == {}


async def test_put_back(hass: HomeAssistant, freezer) -> None:
    """An automation puts back what she did within a few minutes: she leaves that light alone for two weeks, instead
    of the two taking turns.
    """
    core = await _lena(hass, freezer)
    called = _works(hass)
    _place(hass, "light.hall", "Hall", "on", friendly_name="Hall", brightness=255)
    keeps_it_on = {
        "triggers": [{"trigger": "state", "entity_id": "light.hall", "to": "off", "for": "00:01:00"}],
        "actions": [{"action": "light.turn_on", "target": {"area_id": _area(hass, "Hall")}}],
    }
    await _automation(hass, keeps_it_on)
    freezer.move_to(_today(13))
    hass.states.async_set("person.alex", "not_home")
    hass.states.async_set("person.sam", "not_home")
    assert await core.duties.close_up() == ["Hall"]
    await _pass(hass, freezer, _today(13, 3))
    assert called == [("turn_off", "light.hall"), ("turn_on", "light.hall")]
    assert _auto(core).was_put_back("light.hall")
    # Also once somebody has switched it themselves.
    hass.states.async_set("light.hall", "off", context=PERSON)
    hass.states.async_set("light.hall", "on", {"friendly_name": "Hall", "brightness": 255}, context=PERSON)
    await hass.async_block_till_done()
    assert await core.duties.close_up() == []
    assert core.duties.lights_on(_area(hass, "Hall")) == []
    freezer.tick(timedelta(days=PUT_BACK_DAYS))
    _auto(core).forget_old(dt_util.now())
    assert _auto(core).put_back == {}
    assert await core.duties.close_up() == ["Hall"]


async def test_not_put_back(hass: HomeAssistant, freezer) -> None:
    """Somebody comes back and switches the light on, and an automation follows on that: it isn't fighting her."""
    core = await _lena(hass, freezer)
    _works(hass)
    _place(hass, "light.hall", "Hall", "on", friendly_name="Hall", brightness=255)
    when_on = {
        "triggers": [{"trigger": "state", "entity_id": "light.hall", "to": "on"}],
        "actions": [{"action": "light.turn_on", "target": {"entity_id": "light.hall"}, "data": {"brightness_pct": 40}}],
    }
    await _automation(hass, when_on)
    hass.states.async_set("person.alex", "not_home")
    hass.states.async_set("person.sam", "not_home")
    assert await core.duties.close_up() == ["Hall"]
    hass.states.async_set("light.hall", "on", {"friendly_name": "Hall", "brightness": 255}, context=PERSON)
    await hass.async_block_till_done()
    hall = hass.states.get("light.hall")
    assert hall is not None and hall.attributes["brightness"] == 102
    assert _auto(core).put_back == {} and _auto(core).has("light.hall")


async def test_dimming_and_blinds(hass: HomeAssistant, freezer) -> None:
    """She doesn't dim before bed what an automation set within the hour, and leaves the blinds one just opened."""
    core = await _lena(hass, freezer, comfort_covers=["cover.blinds"])
    called = _works(hass)
    _place(hass, "light.porch", "Porch", "off", friendly_name="Porch", brightness=255)
    _place(hass, "light.lounge", "Lounge", "off", friendly_name="Lounge", brightness=255)
    _place(hass, "cover.blinds", "Lounge", "closed", friendly_name="Blinds")
    await _automation(
        hass,
        _at("17:00:00", "light.turn_on", {"entity_id": "light.lounge"}),
        _at("21:45:00", "light.turn_on", {"entity_id": "all"}),
        _at("21:45:00", "cover.open_cover", {"entity_id": "cover.blinds"}),
    )
    await _pass_to(hass, freezer, _today(17))
    await _pass_to(hass, freezer, _today(21, 45))
    core.duties.wound_down = ""
    assert await core.duties.wind_down(_today(22)) == []

    async def freezing() -> tuple[dict[str, Any], str]:
        return {"templow": 20}, "°F"

    core.duties._forecast = freezing  # type: ignore[method-assign]
    assert await core.duties.comfort(hot=False) == []
    freezer.tick(timedelta(minutes=61))
    assert await core.duties.comfort(hot=False) == ["Blinds"]
    core.duties.wound_down = ""
    assert set(await core.duties.wind_down(_today(22))) == {"Lounge", "Porch"}
    assert _auto(core).has("light.lounge")  # dimmed, but still the automation's: she won't switch it off
    assert ("turn_off", "light.lounge") not in called


async def _pass_to(hass: HomeAssistant, freezer, at: datetime) -> None:
    """Straight to a time, and what's due then."""
    freezer.move_to(at)
    async_fire_time_changed(hass, at)
    await hass.async_block_till_done()


async def test_slow_devices(hass: HomeAssistant, freezer) -> None:
    """A device that says a while later what it did, with no cause any more: still the automation's doing. The other
    way round, or by somebody with an account, is somebody's.
    """
    core = await _lena(hass, freezer)
    _place(hass, LAMP, "Office", "off", friendly_name="Office Lamp")
    _place(hass, "cover.blinds", "Office", "closed", friendly_name="Blinds")

    async def nothing_yet(call: ServiceCall) -> None:
        return

    hass.services.async_register("light", "turn_on", nothing_yet)
    hass.services.async_register("cover", "open_cover", nothing_yet)
    await _automation(
        hass,
        _at("06:00:00", "light.turn_on", {"entity_id": LAMP}),
        _at("06:00:00", "cover.open_cover", {"entity_id": "cover.blinds"}),
    )
    await _pass_to(hass, freezer, _today(6))
    freezer.tick(timedelta(seconds=20))
    hass.states.async_set(LAMP, "on", context=Context())
    hass.states.async_set("cover.blinds", "opening", context=Context())
    await hass.async_block_till_done()
    freezer.tick(timedelta(seconds=50))
    hass.states.async_set("cover.blinds", "open", context=Context())  # and later than she'd still tie to it
    await hass.async_block_till_done()
    assert _auto(core).has(LAMP) and _auto(core).has("cover.blinds")
    assert not [key for key in core.takeover.log if key.startswith(LAMP)]
    # Gone and back again changes nothing about whose it is.
    hass.states.async_set(LAMP, "unavailable")
    hass.states.async_set(LAMP, "on")
    await hass.async_block_till_done()
    assert _auto(core).has(LAMP)
    hass.states.async_set(LAMP, "off", context=Context())  # at the wall switch
    await hass.async_block_till_done()
    assert not _auto(core).has(LAMP)
    assert f"{LAMP}|off" in core.takeover.log


async def test_no_habit_of_an_automation(hass: HomeAssistant, freezer) -> None:
    """What an automation sees to around that time isn't learned as somebody's habit, and one she took over before
    she knew goes back to the automation. Within the hour after an automation she leaves a habit for the day.
    """
    core = await _lena(hass, freezer)
    called = _works(hass)
    _place(hass, LAMP, "Office", "off", friendly_name="Office Lamp")
    _place(hass, "light.desk", "Office", "off", friendly_name="Desk light")
    takeover = core.takeover
    monday = dt_util.start_of_local_day()
    days = [monday - timedelta(days=n) for n in range(1, 29) if (monday - timedelta(days=n)).weekday() < 5]
    takeover.since = (monday - timedelta(days=28)).date().isoformat()
    for light in (LAMP, "light.desk"):
        takeover.log[f"{light}|on"] = {d.date().isoformat(): 6 * 60 for d in days}
    six = str(6 * 60 // 30)
    _auto(core).times = {LAMP: {six: [d.date().isoformat() for d in days[:3]], "40": ["2026-01-01"]}, "light.x": {}}
    takeover.tasks[f"{LAMP}|on"] = {"entity_id": LAMP, "action": "on", "groups": {"weekday": 360}, "since": "x"}
    assert takeover.learn() == ["light.desk|on"]
    assert list(takeover.tasks) == ["light.desk|on"]
    assert list(_auto(core).times[LAMP]) == [six] and "light.x" not in _auto(core).times

    # An automation switches the desk light off at 5:50, for once: she doesn't switch it on at 6.
    hass.states.async_set("light.desk", "on", {"friendly_name": "Desk light"}, context=PERSON)
    takeover.log["light.desk|on"].pop(monday.date().isoformat(), None)
    await _automation(hass, _at("05:50:00", "light.turn_off", {"entity_id": "light.desk"}))
    await _pass_to(hass, freezer, _today(5, 50))
    await _pass_to(hass, freezer, _today(6, 1))
    assert called == [("turn_off", "light.desk")]
    freezer.tick(timedelta(days=1))
    assert await takeover.run_due(dt_util.now()) == ["light.desk|on"]


async def test_film_lights_of_an_automation(hass: HomeAssistant, freezer) -> None:
    """An automation that names the TV and a light, or a scene with it, sees to that light for a film. One that's
    switched off, or only names the TV, doesn't.
    """
    await _lena(hass, freezer)
    called = _works(hass)
    _place(hass, "media_player.tv", "Lounge", "idle", friendly_name="Lounge TV")
    for name in ("ceiling", "lamp", "strip", "shelf"):
        _place(hass, f"light.{name}", "Lounge", "on", friendly_name=name, brightness=255)
    scene = {"name": "Film", "entities": {"light.lamp": {"state": "on", "brightness": 10}}}
    assert await async_setup_component(hass, "scene", {"scene": [scene]})
    await hass.async_block_till_done()
    on_play = [{"trigger": "state", "entity_id": "media_player.tv", "to": "never"}]
    await _automation(
        hass,
        {"triggers": on_play, "actions": [{"action": "light.turn_off", "target": {"entity_id": "light.ceiling"}}]},
        {"triggers": on_play, "actions": [{"action": "scene.turn_on", "target": {"entity_id": "scene.film"}}]},
        {
            "triggers": on_play,
            "actions": [{"action": "light.turn_off", "target": {"entity_id": "light.strip"}}],
            "initial_state": False,
        },
        _at("23:00:00", "light.turn_off", {"entity_id": "light.shelf"}),
    )
    film = {"friendly_name": "Lounge TV", "media_content_type": "movie", "media_title": "Heat"}
    hass.states.async_set("media_player.tv", "playing", film)
    await hass.async_block_till_done()
    assert sorted(called) == [("turn_on", "light.shelf"), ("turn_on", "light.strip")]
    # An automation changes one of the two she dimmed: it isn't put back after the film.
    freezer.tick(timedelta(minutes=20))
    hass.states.async_set("light.strip", "on", {"brightness": 100}, context=Context(parent_id="automation"))
    await hass.async_block_till_done()
    hass.states.async_set("media_player.tv", "idle", {"friendly_name": "Lounge TV"})
    await hass.async_block_till_done()
    assert called[2:] == [("turn_on", "light.shelf")]


async def test_heating_and_players(hass: HomeAssistant, freezer) -> None:
    """The heating she paused stays off when an automation turned it off as well, or as somebody set it meanwhile;
    a player that an automation paused too isn't played again.
    """
    core = await _lena(hass, freezer)
    called = _works(hass)
    _place(hass, "binary_sensor.window", "Kitchen", "on", device_class="window", friendly_name="Kitchen window")
    for name in ("one", "two", "three"):
        _place(hass, f"climate.{name}", "Kitchen", "heat", friendly_name=name)
    await _automation(hass, _at("12:00:00", "climate.set_hvac_mode", {"entity_id": "climate.one"}, hvac_mode="off"))
    assert len(await core.duties.pause_heat("binary_sensor.window")) == 3
    await _pass_to(hass, freezer, _today(12))
    hass.states.async_set("climate.two", "cool", context=PERSON)
    hass.states.async_set("binary_sensor.window", "off", {"device_class": "window"})
    await hass.async_block_till_done()
    modes = {n: s.state for n in ("one", "two", "three") if (s := hass.states.get(f"climate.{n}"))}
    assert modes == {"one": "off", "two": "cool", "three": "heat"}
    assert core.duties.paused_heat == {}

    await _phone(hass)
    _player(hass, "media_player.tv", "Lounge", "playing", friendly_name="TV")
    _player(hass, "media_player.radio", "Kitchen", "playing", friendly_name="Radio")
    hass.states.async_set("sensor.pixel_phone_state", "offhook")
    await hass.async_block_till_done()
    await hass.services.async_call(
        "media_player", "media_pause", {"entity_id": "media_player.radio"}, context=Context(parent_id="automation")
    )
    hass.states.async_set("sensor.pixel_phone_state", "idle")
    await hass.async_block_till_done()
    assert [e for a, e in called if a == "media_play"] == ["media_player.tv"]


async def test_wakes_up_by_automation(hass: HomeAssistant, freezer) -> None:
    """An automation changes a bedroom's light while she's slowly brightening it: she stops for the morning."""
    bedroom = _area(hass, "Bedroom")
    core = await _lena(hass, freezer, bedrooms=[bedroom])
    called = _works(hass)
    _place(hass, "light.bedside", "Bedroom", "off", friendly_name="Bedside")
    core.duties.wake_times = {bedroom: {"weekday": 6 * 60 + 45}}
    core.duties.start(["gentle_mornings"])
    assert await core.duties.gentle_mornings(_today(6, 30)) == [bedroom]
    assert await core.duties.gentle_mornings(_today(6, 31)) == [bedroom]
    hass.states.async_set("light.bedside", "on", {"brightness": 255}, context=Context(parent_id="automation"))
    await hass.async_block_till_done()
    assert await core.duties.gentle_mornings(_today(6, 32)) == []
    assert len(called) == 2


async def test_put_back_elsewhere(hass: HomeAssistant, freezer) -> None:
    """What an automation put back she leaves alone in everything she looks after."""
    core = await _lena(hass, freezer, pet_lamp="light.lamp", household=["Yuki (dog)"])
    called = _works(hass)
    _place(hass, "light.lamp", "Lounge", "off", friendly_name="Lamp", brightness=255)
    _place(hass, "binary_sensor.window", "Lounge", "on", device_class="window")
    _place(hass, "climate.lounge", "Lounge", "heat")
    await _phone(hass)
    _player(hass, "media_player.tv", "Lounge", "playing", friendly_name="TV")
    now = dt_util.utcnow().isoformat()
    _auto(core).put_back = dict.fromkeys(("light.lamp", "climate.lounge", "media_player.tv"), now)
    assert await core.duties.pause_heat("binary_sensor.window") == []
    assert await core.duties.call_started("sensor.pixel_phone_state") == []
    hass.states.async_set("light.lamp", "on", {"brightness": 255}, context=PERSON)
    await hass.async_block_till_done()
    assert await core.duties.movie_started("media_player.tv") == []
    hass.states.async_set("light.lamp", "off", context=PERSON)
    hass.states.async_set("person.alex", "not_home")
    hass.states.async_set("person.sam", "not_home")
    assert await core.duties.pet_lamp() == []
    assert called == []


async def test_thinking_leaves_them(hass: HomeAssistant, freezer) -> None:
    """Thinking for herself, she isn't shown what an automation set, nor does it if one did while she was thinking."""
    core = await _lena(hass, freezer, thinking="on")
    _works(hass)
    _place(hass, "light.porch", "Porch", "on", friendly_name="Porch light")
    _place(hass, "light.shed", "Garden", "on", friendly_name="Shed light")
    freezer.tick(timedelta(hours=8))
    _auto(core).set_at["light.porch"] = dt_util.utcnow().isoformat()
    asked = _model(core, _idea())
    await core.thinking.think()
    assert "Shed light" in asked[0] and "Porch light" not in asked[0]
    held = core.thinking.held("light.porch", None, "turn_off", dt_util.now())
    assert held == "held back: an automation set it that way"


async def test_kept_and_bounded(hass: HomeAssistant, freezer) -> None:
    """What automations did is kept over a restart, and she doesn't remember every run for ever."""
    core = await _lena(hass, freezer)
    _place(hass, LAMP, "Office", "off")
    hass.states.async_set(LAMP, "on", context=Context(parent_id="automation"))
    hass.states.async_set("light.gone", "off")
    hass.states.async_set("light.gone", "on", context=Context(parent_id="automation"))
    await hass.async_block_till_done()
    hass.states.async_remove("light.gone")
    _auto(core).forget_old(dt_util.now())
    assert list(_auto(core).set_at) == [LAMP]
    await _auto(core)._store.async_save({"set_at": _auto(core).set_at, "put_back": {}, "times": _auto(core).times})
    again = Automations(hass)
    await again.async_load()
    assert again.has(LAMP) and again.times == _auto(core).times
    first = Context()
    hass.bus.async_fire("automation_triggered", {}, context=first)
    assert _auto(core).did(first)
    for _ in range(RUNS_KEPT):
        hass.bus.async_fire("automation_triggered", {}, context=Context())
    assert not _auto(core).did(first) and len(_auto(core)._runs) == RUNS_KEPT
