"""Looking after the house (duties.py): closing up, comfort, winding down, tidying empty rooms, the pet's
lamp, gentle mornings and minding the heat; asking first; and telling about it after.
"""

from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

from homeassistant.core import Context, HomeAssistant, SupportsResponse
from homeassistant.helpers import area_registry as ar, entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import async_fire_time_changed, async_mock_service

from custom_components.lena import briefing, duties, takeover
from custom_components.lena.core import LenaCore
from custom_components.lena.runtime import loaded_core

from .test_lena import OPTIONS, setup

PERSON = Context(user_id="someone")


def _place(hass: HomeAssistant, entity_id: str, area: str | None, state: str, **attrs: Any) -> None:
    """An entity in an area (by name), with its state."""
    domain, object_id = entity_id.split(".", 1)
    registry = er.async_get(hass)
    entry = registry.async_get_or_create(domain, "test", object_id, suggested_object_id=object_id)
    assert entry.entity_id == entity_id
    if area:
        area_id = ar.async_get(hass).async_get_or_create(area).id
        registry.async_update_entity(entity_id, area_id=area_id)
    hass.states.async_set(entity_id, state, attrs)


def _area(hass: HomeAssistant, name: str) -> str:
    return ar.async_get(hass).async_get_or_create(name).id


async def _lena(hass: HomeAssistant, freezer, **options: Any) -> LenaCore:
    """Lena on a Monday (2026-11-30, US/Pacific) at 4 AM."""
    freezer.move_to("2026-11-30 12:00:00")
    await setup(hass, dict(OPTIONS, **options))
    core = loaded_core(hass)
    assert core is not None
    return core


async def test_close_up(hass: HomeAssistant, freezer) -> None:
    """Everyone out for ten minutes: lights and fans left on go off, and she says so after."""
    core = await _lena(hass, freezer)
    _place(hass, "light.hall", "Hall", "on", friendly_name="Hall light")
    _place(hass, "fan.office", "Office", "on", friendly_name="Office fan")
    _place(hass, "light.porch", None, "off", friendly_name="Porch light")
    lights_off = async_mock_service(hass, "light", "turn_off")
    fans_off = async_mock_service(hass, "fan", "turn_off")
    hass.states.async_set("person.alex", "not_home")
    hass.states.async_set("person.sam", "not_home")
    await hass.async_block_till_done()
    hass.states.async_set("person.sam", "home")  # back: nothing
    await hass.async_block_till_done()
    hass.states.async_set("person.sam", "not_home")
    await hass.async_block_till_done()
    freezer.tick(timedelta(minutes=11))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert [c.data["entity_id"] for c in lights_off] == ["light.hall"]
    assert [c.data["entity_id"] for c in fans_off] == ["fan.office"]
    assert core.duties.to_tell()[0]["what"] == "everyone was out, so you turned off Hall light and Office fan"
    assert "everyone was out, so you turned off Hall light and Office fan" in core.context(talking=True)
    assert core.duties.to_tell() == []
    hass.states.async_set("person.alex", "home")
    assert await core.duties.close_up() == []


async def test_comfort(hass: HomeAssistant, freezer) -> None:
    """The chosen blinds close on a hot day and before a freezing night, and stay open otherwise."""
    core = await _lena(hass, freezer, comfort_covers=["cover.blinds", "cover.gone"])
    hass.states.async_set("weather.home", "sunny", {"temperature_unit": "°F"})
    _place(hass, "cover.blinds", "Living room", "open", friendly_name="Blinds")
    forecast: dict[str, Any] = {"temperature": 90, "templow": 70}

    async def forecasts(call):
        return {"weather.home": {"forecast": [forecast]}}

    hass.services.async_register("weather", "get_forecasts", forecasts, supports_response=SupportsResponse.ONLY)
    closed = async_mock_service(hass, "cover", "close_cover")
    assert await core.duties.comfort(hot=False) == []  # not freezing tonight
    assert await core.duties.comfort(hot=True) == ["Blinds"]
    assert closed[-1].data == {"entity_id": "cover.blinds"}
    forecast.update(temperature=60, templow=28)
    assert await core.duties.comfort(hot=True) == []
    await core.duties._on_late_morning(dt_util.now())
    assert await core.duties.comfort(hot=False) == ["Blinds"]
    assert "it's going down to 28°F tonight, so you closed Blinds" in core.context()
    await core.duties.at_sunset()
    core.duties._on_sunset()
    await hass.async_block_till_done()


async def test_wind_down_learns_bedtime(hass: HomeAssistant, freezer) -> None:
    """Bedtime is Configure's until she's seen enough evenings, then the last light someone switches off; half
    an hour before, bright lights go to half.
    """
    core = await _lena(hass, freezer)
    assert core.duties.bedtime() == 10 * 60 + 30  # 10:30 PM, from Configure
    _place(hass, "light.lounge", "Lounge", "on", friendly_name="Lounge", brightness=255)
    _place(hass, "light.dim", "Lounge", "on", friendly_name="Dim", brightness=60)
    today = dt_util.start_of_local_day()
    for days in range(1, 9):
        at = today - timedelta(days=days) + timedelta(hours=23, minutes=10)
        hass.states.async_set("light.lounge", "on", {"brightness": 255})
        hass.states.async_set("light.lounge", "off", context=PERSON, timestamp=at.timestamp())
        await hass.async_block_till_done()
    hass.states.async_set("light.lounge", "on", {"friendly_name": "Lounge", "brightness": 255})
    assert core.duties.bedtime() == 11 * 60 + 10
    dimmed = async_mock_service(hass, "light", "turn_on")
    assert await core.duties.wind_down(today.replace(hour=22, minute=30)) == []  # not yet
    assert await core.duties.wind_down(today.replace(hour=22, minute=41)) == ["Lounge"]
    assert dimmed[-1].data == {"entity_id": "light.lounge", "brightness_pct": 50}
    assert await core.duties.wind_down(today.replace(hour=22, minute=45)) == []  # once an evening


async def test_tidy_rooms(hass: HomeAssistant, freezer) -> None:
    """Empty for half an hour and nothing playing: dimmed, then off two minutes later; motion puts it back;
    a bedroom at night, a TV on or a recent movement leave it alone.
    """
    core = await _lena(hass, freezer, bedrooms=[_area(hass, "Bedroom")])
    now = dt_util.now()
    _place(hass, "binary_sensor.den_motion", "Den", "off", device_class="motion")
    _place(hass, "light.den", "Den", "on", friendly_name="Den lamp", brightness=200)
    _place(hass, "light.den_strip", "Den", "on", friendly_name="Den strip")
    _place(hass, "binary_sensor.tv_room_motion", "TV room", "off", device_class="occupancy")
    _place(hass, "light.tv_room", "TV room", "on", brightness=200)
    _place(hass, "media_player.tv", "TV room", "on")
    _place(hass, "binary_sensor.bed_motion", "Bedroom", "off", device_class="presence")
    _place(hass, "light.bed", "Bedroom", "on", brightness=200)
    _place(hass, "light.nowhere", None, "on")
    turned_on = async_mock_service(hass, "light", "turn_on")
    turned_off = async_mock_service(hass, "light", "turn_off")

    assert await core.duties.tidy_rooms(now + timedelta(minutes=10)) == []  # not long enough
    freezer.tick(timedelta(minutes=31))
    later = dt_util.now().replace(hour=14)  # the afternoon: the bedroom isn't quiet
    assert set(await core.duties.tidy_rooms(later)) == {_area(hass, "Den"), _area(hass, "Bedroom")}
    assert {"entity_id": "light.den", "brightness_pct": 20} in [c.data for c in turned_on]
    # Motion in the bedroom: its light goes back.
    hass.states.async_set("binary_sensor.bed_motion", "on", {"device_class": "presence"})
    await hass.async_block_till_done()
    assert {"entity_id": "light.bed", "brightness": 200} in [c.data for c in turned_on]
    # Nothing moved in the den: off.
    freezer.tick(timedelta(minutes=3))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert {c.data["entity_id"] for c in turned_off} == {"light.den", "light.den_strip"}
    assert "the Den had been empty for half an hour, so you turned off" in core.context()
    assert await core.duties._switch_off("nowhere") == []
    await core.duties._restore("nowhere")
    # At night the bedroom is left alone.
    hass.states.async_set("binary_sensor.bed_motion", "off", {"device_class": "presence"})
    freezer.tick(timedelta(minutes=31))
    assert await core.duties.tidy_rooms(dt_util.now().replace(hour=23)) == []


async def test_pet_lamp(hass: HomeAssistant, freezer) -> None:
    """At dusk with everyone out and the dog home, the chosen lamp goes on."""
    core = await _lena(hass, freezer, pet_lamp="light.lamp", household=["Yuki (dog)"])
    _place(hass, "light.lamp", "Living room", "off", friendly_name="Lamp")
    on = async_mock_service(hass, "light", "turn_on")
    assert await core.duties.pet_lamp() == []  # people home
    hass.states.async_set("person.alex", "not_home")
    hass.states.async_set("person.sam", "not_home")
    assert await core.duties.pet_lamp() == ["Lamp"]
    assert on[-1].data == {"entity_id": "light.lamp"}
    assert "only Yuki (dog) home, so you turned on Lamp" in core.context()


async def test_gentle_mornings_ask_first(hass: HomeAssistant, freezer) -> None:
    """She learns when a bedroom wakes up, offers (always, even when she just does the rest), and once
    someone says yes brightens its lights over the fifteen minutes before; someone switching a light stops her.
    """
    bedroom = _area(hass, "Bedroom")
    core = await _lena(hass, freezer, bedrooms=[bedroom])
    _place(hass, "light.bedside", "Bedroom", "off", friendly_name="Bedside")
    core.takeover.since = "2026-11-01"
    day = datetime(2026, 11, 2, 6, 45, tzinfo=dt_util.get_default_time_zone())
    while day.date() < dt_util.now().date():
        if day.weekday() < 5:
            hass.states.async_set("light.bedside", "off")
            hass.states.async_set("light.bedside", "on", context=PERSON, timestamp=day.timestamp())
            await hass.async_block_till_done()
        day += timedelta(days=1)
    hass.states.async_set("light.bedside", "off", {"friendly_name": "Bedside"})
    await core.duties._on_night(dt_util.now())
    assert core.duties.wake_times == {bedroom: {"weekday": 6 * 60 + 45}}
    assert core.duties.to_offer() == ["gentle_mornings"]
    assert "brightening bedroom lights slowly" in core.context(talking=True)
    assert core.duties.to_offer() == []

    today = dt_util.start_of_local_day()
    brighter = async_mock_service(hass, "light", "turn_on")
    assert await core.duties.gentle_mornings(today.replace(hour=6, minute=30)) == []  # nobody said yes
    assert takeover.tool(core, "start", "gentle")["done"] is True
    assert await core.duties.gentle_mornings(today.replace(hour=6, minute=29)) == []  # not yet
    assert await core.duties.gentle_mornings(today.replace(hour=6, minute=30)) == [bedroom]
    assert await core.duties.gentle_mornings(today.replace(hour=6, minute=40)) == [bedroom]
    assert [c.data["brightness_pct"] for c in brighter] == [5, 55]
    hass.states.async_set("light.bedside", "on", {"brightness": 40}, context=PERSON)
    await hass.async_block_till_done()
    assert await core.duties.gentle_mornings(today.replace(hour=6, minute=41)) == []
    await core.duties._on_minute(today.replace(hour=12))


async def test_mind_the_heat(hass: HomeAssistant, freezer) -> None:
    """A window open five minutes with the heating on pauses the room's heating; closed, it goes back."""
    core = await _lena(hass, freezer)
    _place(hass, "binary_sensor.window", "Kitchen", "off", device_class="window", friendly_name="Kitchen window")
    _place(hass, "climate.kitchen", "Kitchen", "heat", friendly_name="Kitchen heat")
    _place(hass, "climate.hall", "Hall", "heat")
    modes = async_mock_service(hass, "climate", "set_hvac_mode")
    hass.states.async_set("binary_sensor.window", "on", {"device_class": "window", "friendly_name": "Kitchen window"})
    await hass.async_block_till_done()
    freezer.tick(timedelta(minutes=6))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert modes[-1].data == {"entity_id": "climate.kitchen", "hvac_mode": "off"}
    assert core.duties.paused_heat == {"climate.kitchen": "heat"}
    assert "Kitchen window was left open with the heating on, so you paused Kitchen heat" in core.context()
    hass.states.async_set("binary_sensor.window", "off", {"device_class": "window"})
    await hass.async_block_till_done()
    assert modes[-1].data == {"entity_id": "climate.kitchen", "hvac_mode": "heat"}
    assert core.duties.paused_heat == {}
    # Opened and closed again quickly: nothing.
    hass.states.async_set("binary_sensor.window", "on", {"device_class": "window"})
    hass.states.async_set("binary_sensor.window", "off", {"device_class": "window"})
    await hass.async_block_till_done()
    assert await core.duties.pause_heat("binary_sensor.window") == []
    assert await core.duties.resume_heat(None) == []


async def test_ask_first_and_hand_back(hass: HomeAssistant, freezer) -> None:
    """Asking first, nothing happens until someone says yes; "stop closing up" hands it back; switched off,
    she looks after nothing.
    """
    core = await _lena(hass, freezer, take_over="ask")
    _place(hass, "light.hall", "Hall", "on")
    async_mock_service(hass, "light", "turn_off")
    hass.states.async_set("person.alex", "not_home")
    hass.states.async_set("person.sam", "not_home")
    assert await core.duties.close_up() == []
    assert "close_up" in core.duties.to_offer()
    assert core.duties.describe()["closing up when everyone leaves (turning off lights and fans left on)"] == (
        "not offered yet"
    )
    core.duties.offer_made(["close_up"])
    assert core.duties.describe()["closing up when everyone leaves (turning off lights and fans left on)"] == (
        "offered, waiting for a yes"
    )
    assert takeover.tool(core, "start", "closing up") == {
        "done": True,
        "started": ["closing up when everyone leaves (turning off lights and fans left on)"],
    }
    assert await core.duties.close_up() != []
    assert takeover.tool(core, "stop", "closing up")["done"] is True
    assert core.duties.describe()["closing up when everyone leaves (turning off lights and fans left on)"] == (
        "handed back"
    )
    assert await core.duties.close_up() == []
    assert duties.DUTIES["close_up"] in str(takeover.tool(core, "start", "closing up"))


async def test_off(hass: HomeAssistant, freezer) -> None:
    """Taking over Off: nothing in her context, nothing done."""
    core = await _lena(hass, freezer, take_over="off")
    assert core.duties.context(True) == "" and core.duties.to_tell() == []


async def test_said_first(hass: HomeAssistant, freezer) -> None:
    """What she says first about it: what she did, an offer, a week of a habit; in her words or plainly."""
    core = await _lena(hass, freezer, take_over="ask")
    now = dt_util.now()

    async def unwritten(prompt: str, **kwargs: Any) -> None:
        return None

    core.in_her_words = unwritten  # type: ignore[method-assign]
    plan = briefing.taking_over(core, now)
    assert plan is not None and plan.listen and plan.key.startswith("offer:")
    assert (await plan.write()).startswith("Would you like me to take care of closing up")
    plan.mark()
    assert briefing.taking_over(core, now) is None

    core.duties._did("everyone was out, so you turned off Hall light")
    plan = briefing.taking_over(core, now)
    assert plan is not None and plan.key.startswith("did:")
    assert await plan.write() == "Just so you know: everyone was out, so you turned off Hall light."
    plan.mark()

    key = "light.kitchen|on:30"
    hass.states.async_set("light.kitchen", "off", {"friendly_name": "Kitchen light"})
    core.takeover.tasks[key] = {
        "entity_id": "light.kitchen",
        "action": "on:30",
        "groups": {"weekday": 1290},
        "since": (now.date() - timedelta(days=8)).isoformat(),
        "told": True,
        "accepted": True,
    }
    plan = briefing.taking_over(core, now)
    assert plan is not None and plan.key == f"week:{key}"
    assert (await plan.write()).startswith("I've been taking care of that for a week now")
    assert "for a week now: turn on Kitchen light at 30%" in core.context(talking=True)
    assert core.takeover.to_notice(now) == []


async def test_welcome_says_what_happened(hass: HomeAssistant, freezer) -> None:
    """Welcome home mentions what happened while they were out."""
    core = await _lena(hass, freezer)
    asked: list[str] = []

    async def write(prompt: str, **kwargs: Any) -> str:
        asked.append(prompt)
        return "Welcome back!"

    core.in_her_words = write  # type: ignore[method-assign]

    async def happened(hass_, hours=None):
        return {"since": "the last 5 hours", "happened": ["2:00 PM: Front door opened"]}

    core.away_since["Alex"] = dt_util.utcnow() - timedelta(hours=5)
    with patch("custom_components.lena.history.what_happened", happened):
        device = SimpleNamespace(area_id=None)  # a display in no room
        assert await briefing.welcome_home(core, device, ["Alex"]) == "Welcome back!"  # type: ignore[arg-type]
    assert "While they were out, at home: «2:00 PM: Front door opened»" in asked[0]

    async def broken(hass_, hours=None):
        raise ValueError("no recorder")

    with patch("custom_components.lena.history.what_happened", broken):
        assert await briefing.while_out(core, dt_util.utcnow()) == []
