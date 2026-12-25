"""Speaking up when something isn't like usual (unusual.py): what she watches, noticing each kind, telling the phones and
whoever comes in, That's normal, and that she keeps quiet when there's a reason for it.
"""

from datetime import datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, patch

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import area_registry as ar, entity_registry as er, llm
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.common import async_fire_time_changed, async_mock_service

from custom_components.lena import asks, normal, unusual
from custom_components.lena.core import LenaCore
from custom_components.lena.runtime import loaded_core

from .test_lena import OPTIONS, context, setup

BACK = "binary_sensor.back_door"
HALL, KITCHEN = "binary_sensor.hall_motion", "binary_sensor.kitchen_motion"
FREEZER, FREEZER_DOOR, FREEZER_POWER = "sensor.freezer", "binary_sensor.freezer_door", "sensor.freezer_power"
DOOR = {"friendly_name": "Back door", "device_class": "door"}
AFTERNOON = "2026-12-01 22:00:00"  # a Tuesday, 2 PM in the tests' time zone (US/Pacific)


def _day(**more: Any) -> normal.Day:
    """An ordinary day in this house."""
    longest = {BACK: 10, HALL: 5, KITCHEN: 5, "binary_sensor.window": 60, FREEZER_DOOR: 2, "switch.iron": 20}
    longest |= {"lock.front": 5, "valve.garden": 30}
    return {"longest": longest, "doors": [420, 1080], "empty": 180, "stirred": [], "first": 420, **more}


def _in_room(hass: HomeAssistant, entity_id: str, name: str, device_class: str, room: str, state: str = "off") -> None:
    """A sensor of a real device in a room."""
    domain, object_id = entity_id.split(".")
    registry = er.async_get(hass)
    registry.async_get_or_create(domain, "test", object_id, suggested_object_id=object_id)
    registry.async_update_entity(entity_id, area_id=ar.async_get(hass).async_get_or_create(room).id)
    hass.states.async_set(entity_id, state, {"friendly_name": name, "device_class": device_class})


async def _lena(
    hass: HomeAssistant, freezer, at: str = AFTERNOON, **options: Any
) -> tuple[LenaCore, list[ServiceCall]]:
    """Lena, who has known this house for four weeks, with a phone for alerts."""
    freezer.move_to(at)
    hass.states.async_set(BACK, "off", DOOR)
    _in_room(hass, HALL, "Hall motion", "motion", "Hall")
    _in_room(hass, KITCHEN, "Kitchen motion", "motion", "Kitchen")
    await setup(hass, dict(OPTIONS, alert_phones=["notify.mobile_app_house"], **options))
    phone = async_mock_service(hass, "notify", "mobile_app_house")
    core = loaded_core(hass)
    assert core is not None
    today = dt_util.now().date()
    core.unusual.days = {(today - timedelta(days=n)).isoformat(): _day() for n in range(1, 29)}
    core.unusual._started -= timedelta(hours=1)
    return core, phone


async def _pass(hass: HomeAssistant, freezer, **time: float) -> None:
    """Time goes by, with everything she does meanwhile."""
    freezer.tick(timedelta(**time))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


async def _leave(hass: HomeAssistant) -> None:
    for person in ("alex", "sam"):
        hass.states.async_set(f"person.{person}", "not_home", {"friendly_name": person.capitalize()})
    await hass.async_block_till_done()


async def test_what_she_watches(hass: HomeAssistant, freezer) -> None:
    """Doors to outside by name, by type or because someone chose them; movement in the rooms, not outside and not the
    pets; no worries; fridges and rooms' temperatures.
    """
    core, _ = await _lena(hass, freezer, leave_checks=["binary_sensor.den"], worries=["binary_sensor.cellar_gate"])

    def sensor(name: str, kind: str, domain: str = "binary_sensor") -> None:
        hass.states.async_set(f"{domain}.{name}", "off", {"friendly_name": name, "device_class": kind})

    for name, kind in (
        ("bathroom_door", "door"),
        ("back_bedroom_door", "door"),
        ("den", "door"),
        ("cellar_gate", "door"),
        ("window", "window"),
        ("fridge_door", "door"),
        ("front_leak", "moisture"),
    ):
        sensor(name, kind)
    sensor("roller", "garage", "cover")
    sensor("shade", "shade", "cover")
    hass.states.async_set("lock.front", "locked", {"friendly_name": "Front"})
    hass.states.async_set("switch.iron", "off", {"friendly_name": "Iron"})
    hass.states.async_set("switch.lamp", "off", {"friendly_name": "Lamp"})
    hass.states.async_set("valve.garden", "closed", {"friendly_name": "Garden"})
    _in_room(hass, "binary_sensor.porch_motion", "Porch motion", "motion", "Porch")
    _in_room(hass, "binary_sensor.hall_dog", "Hall dog occupancy", "occupancy", "Hall")
    sensor("nowhere_motion", "motion")
    odd = core.unusual
    odd._find()
    assert odd._doors == {
        BACK: False,
        "binary_sensor.den": False,
        "binary_sensor.cellar_gate": False,
        "binary_sensor.window": True,
        "cover.roller": False,
        "lock.front": False,
    }
    assert sorted(odd._movement) == [HALL, KITCHEN]
    assert odd._left_open() == {
        BACK: False,
        "binary_sensor.den": False,
        "cover.roller": False,
        "lock.front": False,
        "valve.garden": False,
        "switch.iron": True,
        "binary_sensor.fridge_door": True,
    }
    _in_room(hass, "sensor.hall", "Hall temperature", "temperature", "Hall", "20")
    _in_room(hass, "sensor.oven", "Oven probe temperature", "temperature", "Kitchen", "20")
    sensor("freezer_temperature", "temperature", "sensor")
    sensor("somewhere", "temperature", "sensor")
    sensor("freezer_power", "power", "sensor")
    assert sorted(odd._temperatures()) == ["sensor.freezer_temperature", "sensor.hall"]
    assert odd._powers() == [FREEZER_POWER]


async def test_door_open_far_too_long(hass: HomeAssistant, freezer) -> None:
    """Longer than ever by far: the phones are told once, and the same notification says when it's shut."""
    core, phone = await _lena(hass, freezer)
    assert hass.states.get("sensor.lena_unusual").state == "0"
    hass.states.async_set(BACK, "on", DOOR)
    await _pass(hass, freezer, minutes=39)
    assert phone == []
    await _pass(hass, freezer, minutes=6)
    (told,) = phone
    assert told.data["message"] == (
        "Back door has been open for 45 minutes. The longest in the last four weeks was 10 minutes."
    )
    assert told.data["data"]["importance"] == "default"
    assert hass.states.get("sensor.lena_unusual").state == "1"
    assert "## Not like usual" in core.context()
    await _pass(hass, freezer, minutes=30)
    assert len(phone) == 1
    hass.states.async_set(BACK, "off", DOOR)
    await _pass(hass, freezer, minutes=5)
    assert phone[1].data["message"] == "Back door is closed again."
    assert phone[1].data["data"]["tag"] == told.data["data"]["tag"] and phone[1].data["data"]["alert_once"]
    assert hass.states.get("sensor.lena_unusual").state == "0"
    assert "## Not like usual" not in core.context()


async def test_not_while_learning_nor_switched_off(hass: HomeAssistant, freezer) -> None:
    """She says nothing before she has known the house for two weeks, says how far she is, and can be switched off."""
    core, phone = await _lena(hass, freezer)
    core.unusual.days = dict(list(core.unusual.days.items())[:9])
    hass.states.async_set(BACK, "on", DOOR)
    await _pass(hass, freezer, hours=5)
    assert phone == []
    assert core.unusual.describe()["learning"] == "day 9 of 14"

    entry = core.entry
    hass.config_entries.async_update_entry(entry, options=dict(entry.options, unusual=False))
    await hass.config_entries.async_reload(entry.entry_id)
    core = loaded_core(hass)
    assert core is not None
    assert core.unusual.describe() == {"learning": "off"}
    assert core.unusual._unsubs == [] and core.unusual.context() == ""


@pytest.mark.parametrize(
    ("entity_id", "name", "attributes", "on", "off", "words", "again"),
    [
        ("switch.iron", "Iron", {}, "on", "off", "Iron has been on for 1 hour 40 minutes.", "Iron is off again."),
        ("lock.front", "Front", {}, "unlocked", "locked", "Front has been unlocked for", "Front is locked again."),
        (
            FREEZER_DOOR,
            "Freezer door",
            DOOR,
            "on",
            "off",
            "Freezer door has been open",
            "Freezer door is closed again.",
        ),
    ],
)
async def test_left_on_and_unlocked(
    hass: HomeAssistant, freezer, entity_id, name, attributes, on, off, words, again
) -> None:
    """An iron, a lock and the freezer's door, in their own words."""
    core, phone = await _lena(hass, freezer)
    attributes = {**attributes, "friendly_name": name}
    hass.states.async_set(entity_id, on, attributes)
    freezer.tick(timedelta(minutes=100))
    await core.unusual.look()
    assert phone[0].data["message"].startswith(words)
    assert phone[0].data["data"]["importance"] == ("default" if name == "Front" else "high")
    hass.states.async_set(entity_id, "unavailable", attributes)
    await core.unusual.look()
    assert len(phone) == 1  # nobody can tell
    hass.states.async_set(entity_id, off, attributes)
    await core.unusual.look()
    assert phone[1].data["message"] == again


async def test_one_door_told_once_and_gone(hass: HomeAssistant, freezer) -> None:
    """A door and its lock are one door; something that's gone from Home Assistant is over without a word."""
    core, phone = await _lena(hass, freezer)
    _in_room(hass, "lock.front", "Front lock", "", "Entry", "unlocked")
    _in_room(hass, "binary_sensor.front_door", "Front door", "door", "Entry", "on")
    for day in core.unusual.days.values():
        day["longest"]["binary_sensor.front_door"] = 5
    freezer.tick(timedelta(hours=2))
    await core.unusual.look()
    assert len(phone) == 1
    hass.states.async_remove("lock.front")
    hass.states.async_set("binary_sensor.front_door", "off", {"friendly_name": "Front door", "device_class": "door"})
    await core.unusual.look()
    assert core.unusual.now() == []


async def test_what_can_wait(hass: HomeAssistant, freezer) -> None:
    """At night and after two in a day it waits, and what's over by then is never told."""
    core, phone = await _lena(hass, freezer)
    odd = core.unusual
    for n in range(4):
        await odd._notice("used", f"meter{n}", f"Meter {n}.", False)
    assert [c.data["message"] for c in phone] == ["Meter 0.", "Meter 1."]
    assert len(odd.now()) == 4
    freezer.move_to("2026-12-03 09:00:00")  # 1 AM, two days on
    core.unusual._started = dt_util.utcnow() - timedelta(hours=1)
    assert odd.now() == []  # "today" was another day
    await odd._notice("temperature", "sensor.den", "Den is cold.", False)
    hass.states.async_set("sensor.den", "14", {"friendly_name": "Den"})
    odd.learned = {"bands": {"sensor.den": [16.0, 26.0]}}
    await odd.look()
    assert len(phone) == 2
    freezer.move_to("2026-12-03 16:00:00")
    await odd.look()
    assert phone[2].data["message"] == "Den is cold."


async def test_movement_while_everyone_is_out(hass: HomeAssistant, freezer) -> None:
    """Twice within a quarter of an hour, with nobody coming home: told once for the whole outing, and said to whoever
    comes home.
    """
    core, phone = await _lena(hass, freezer)
    await _leave(hass)

    def move(entity_id: str) -> None:
        state = hass.states.get(entity_id)
        hass.states.async_set(entity_id, "on", state.attributes)
        hass.states.async_set(entity_id, "off", state.attributes)

    move(HALL)  # the last one out
    await _pass(hass, freezer, minutes=30)
    move(HALL)
    await _pass(hass, freezer, minutes=20)
    assert phone == []  # one flicker
    move(HALL)
    await _pass(hass, freezer, minutes=2)
    move(KITCHEN)
    await _pass(hass, freezer, minutes=4)  # five minutes and a bit after the hall, not yet after the kitchen
    (told,) = phone
    assert told.data["message"] == (
        "Something moved in the Hall at 2:50 PM, and nobody's home. It's always been still there when everyone was out."
    )
    await _pass(hass, freezer, minutes=2)
    assert len(phone) == 1  # the kitchen is the same outing
    assert told.data["data"]["importance"] == "high"
    move(HALL)
    move(HALL)
    await _pass(hass, freezer, minutes=6)
    assert len(phone) == 1
    assert core.unusual.to_say(dt_util.now()) is None  # whoever is in the house, it isn't one of them
    hass.states.async_set("person.sam", "home", {"friendly_name": "Sam"})
    finding = core.unusual.to_say(dt_util.now())
    assert finding is not None
    assert await core.unusual.line(finding) == told.data["message"]
    core.unusual.said(finding)
    assert core.unusual.to_say(dt_util.now()) is None


async def test_door_while_everyone_is_out(hass: HomeAssistant, freezer) -> None:
    """A door counts by itself, unless someone turns out to be coming home, it's normal here, or it's a worry that she
    tells by herself.
    """
    core, phone = await _lena(hass, freezer)
    await _leave(hass)
    await _pass(hass, freezer, minutes=30)
    hass.states.async_set(BACK, "on", DOOR)
    await _pass(hass, freezer, minutes=2)
    hass.states.async_set("person.sam", "home", {"friendly_name": "Sam"})
    hass.states.async_set(BACK, "off", DOOR)
    await _pass(hass, freezer, minutes=5)
    assert phone == []

    await _leave(hass)
    await _pass(hass, freezer, minutes=30)
    core.unusual.days["2026-11-20"]["stirred"] = [BACK]
    hass.states.async_set(BACK, "on", DOOR)
    await _pass(hass, freezer, minutes=6)
    assert phone == []
    core.unusual.days["2026-11-20"]["stirred"] = []
    with patch.object(type(core), "worries", [BACK]):
        await core.unusual._check_empty(BACK, dt_util.utcnow())
        assert phone == []
    hass.states.async_set(BACK, "off", DOOR)
    hass.states.async_set(BACK, "on", DOOR)
    await _pass(hass, freezer, minutes=6)
    assert phone[0].data["message"] == (
        "Back door opened at 3:13 PM, and nobody's home. That never happened in the last four weeks."
    )


async def test_door_in_the_night(hass: HomeAssistant, freezer) -> None:
    """At 3 AM, with nobody up, coming or going; not in the evening, and not while somebody's up."""
    core, phone = await _lena(hass, freezer, at="2026-12-02 07:00:00")  # 11 PM
    for person in ("alex", "sam"):
        assert hass.states.get(f"person.{person}").state == "home"

    async def open_door() -> None:
        hass.states.async_set(BACK, "on", DOOR)
        await _pass(hass, freezer, minutes=4)
        hass.states.async_set(BACK, "off", DOOR)

    await open_door()
    freezer.move_to("2026-12-02 11:00:00")  # 3 AM
    now = dt_util.utcnow()
    core.unusual._moves.extend((now - timedelta(minutes=m), HALL) for m in (50, 40, 30))
    await open_door()
    assert phone == []
    freezer.move_to("2026-12-02 12:10:00")
    hass.states.async_set("person.sam", "away", {"friendly_name": "Sam"})  # off to an early flight
    await open_door()
    assert phone == []
    freezer.move_to("2026-12-02 12:40:00")
    core.unusual.days["2026-11-20"]["doors"] = [4 * 60 + 30]
    await open_door()
    assert phone == []
    core.unusual.days["2026-11-20"]["doors"] = []
    await open_door()
    assert phone[0].data["message"] == (
        "Back door opened at 4:44 AM. It's still open. No door to outside opened at that hour in the last four weeks."
    )
    assert phone[0].data["data"]["importance"] == "high"


async def test_nobody_up_yet(hass: HomeAssistant, freezer) -> None:
    """Long after the latest morning with someone home; the TV or talking to her says that someone's up."""
    core, phone = await _lena(hass, freezer, at="2026-12-02 06:00:00")  # 10 PM
    freezer.move_to("2026-12-02 16:20:00")  # 8:20 AM
    await core.unusual.look()
    assert phone == []
    freezer.move_to("2026-12-02 16:40:00")
    core.talking_on = (None, dt_util.utcnow())
    await core.unusual.look()
    assert phone == []
    core.talking_on = None
    await core.unusual.look()
    assert phone[0].data["message"] == (
        "Nobody has stirred yet today, and Alex and Sam are home. In the last four weeks someone was always up by "
        "7:00 AM. Is everything all right?"
    )
    hass.states.async_set("media_player.tv", "playing", {"friendly_name": "TV"})
    await core.unusual.look()
    assert phone[1].data["message"] == "Someone's up."


async def test_freezer_warming_up(hass: HomeAssistant, freezer) -> None:
    """For an hour beyond anything it's been; a word when it's cold again."""
    core, phone = await _lena(hass, freezer)
    celsius = {"friendly_name": "Freezer temperature", "device_class": "temperature", "unit_of_measurement": "°C"}
    core.unusual.learned = {"bands": {FREEZER: [-22.0, -14.0], "sensor.gone": [0.0, 1.0]}}
    hass.states.async_set(FREEZER, "-9", celsius)
    await core.unusual.look()
    hass.states.async_set(FREEZER, "-15", celsius)  # only the door
    freezer.tick(timedelta(minutes=50))
    await core.unusual.look()
    hass.states.async_set(FREEZER, "-9", celsius)
    await core.unusual.look()
    freezer.tick(timedelta(minutes=50))
    await core.unusual.look()
    assert phone == []
    freezer.tick(timedelta(minutes=15))
    await core.unusual.look()
    assert phone[0].data["message"] == (
        "Freezer is at -9°C. That's far warmer than it has been in the last four weeks."
    )
    assert phone[0].data["data"]["importance"] == "high"
    hass.states.async_set(FREEZER, "unknown", celsius)
    await core.unusual.look()
    assert len(core.unusual.now()) == 1
    hass.states.async_set(FREEZER, "-16", celsius)
    await core.unusual.look()
    assert phone[1].data["message"] == "Freezer is back to normal, at -16 °C."


async def test_rooms_explained_by_the_weather(hass: HomeAssistant, freezer) -> None:
    """A hot day makes a room hot and an empty house is left cold; a cold room with someone home isn't explained."""
    core, _ = await _lena(hass, freezer)
    den = {"friendly_name": "Den", "device_class": "temperature", "unit_of_measurement": "°C"}
    hass.states.async_set("sensor.den", "30", den)
    state = hass.states.get("sensor.den")
    usual = [16.0, 26.0]

    def weather(degrees: float | None) -> None:
        hass.states.async_set("weather.home", "sunny", {"temperature": degrees, "temperature_unit": "°F"})

    weather(None)
    assert core.unusual._explained(state, 30, usual)
    weather(95)
    assert core.unusual._explained(state, 30, usual)
    weather(40)
    assert not core.unusual._explained(state, 30, usual)
    assert not core.unusual._explained(state, 14, usual)
    await _leave(hass)
    freezer.tick(timedelta(hours=25))
    assert core.unusual._explained(state, 14, usual)
    assert not core.unusual._explained(state, 5, usual)  # the pipes


async def test_thats_normal(hass: HomeAssistant, freezer) -> None:
    """The button and her tool keep her quiet about that one thing, longer the second time, until someone wants to hear
    about it again.
    """
    core, phone = await _lena(hass, freezer)
    odd = core.unusual
    api = await llm.async_get_api(hass, "lena", context())
    assert "thats_normal" not in {t.name for t in api.tools}
    hass.states.async_set(BACK, "on", DOOR)
    freezer.tick(timedelta(hours=1))
    await odd.look()
    (button,) = phone[0].data["data"]["actions"]
    assert button["title"] == "That's normal"
    hass.bus.async_fire(asks.EVENT_ACTION, {"action": "SOMEONE_ELSES"})
    for _ in range(2):  # on both phones
        hass.bus.async_fire(asks.EVENT_ACTION, {"action": button["action"]})
        await hass.async_block_till_done()
    assert phone[1].data["message"] == "Okay, I won't mention that again for a while."
    assert odd.now() == []
    key = f"open|{BACK}"
    assert odd.fine[key]["times"] == 1
    assert odd.left_alone() == {"Back door (open or on for long)": key}
    freezer.tick(timedelta(days=27))
    odd._started = dt_util.utcnow() - timedelta(hours=1)
    await odd.look()
    assert odd.now() == []
    freezer.tick(timedelta(days=2))
    await odd.look()
    assert len(odd.now()) == 1

    api = await llm.async_get_api(hass, "lena", context())
    assert "thats_normal" in {t.name for t in api.tools}
    about = {"about": "Back door (open or on for long)"}
    done = await api.async_call_tool(llm.ToolInput(tool_name="thats_normal", tool_args=about))
    assert done.data == {"not_mentioning": about["about"]}
    assert odd.fine[key]["times"] == 2
    assert datetime.fromisoformat(odd.fine[key]["until"]) - dt_util.now() > timedelta(days=364)
    again = await api.async_call_tool(llm.ToolInput(tool_name="thats_normal", tool_args={**about, "again": True}))
    assert again.data == {"mentioning_again": about["about"]}
    assert odd.left_alone() == {}


async def test_quiet_when_there_is_a_reason(hass: HomeAssistant, freezer) -> None:
    """Not just after a restart, not in an emergency, and not while worries are snoozed for people working there."""
    core, phone = await _lena(hass, freezer)
    hass.states.async_set(BACK, "on", DOOR)
    freezer.tick(timedelta(hours=2))
    core.unusual._started = dt_util.utcnow()
    await core.unusual.look()
    await core.unusual.look_at_meters()
    core.unusual._started -= timedelta(hours=1)
    with patch.object(type(core.emergency), "holding", True):
        await core.unusual.look()
    with patch.object(core, "snoozed", return_value=dt_util.now()):
        await core.unusual.look()
    assert phone == []
    await core.unusual.look()
    assert len(phone) == 1


async def test_spoken_first(hass: HomeAssistant, freezer) -> None:
    """Even when she only brings up what worries her."""
    core, _ = await _lena(hass, freezer, brings_up="worries")
    device = AsyncMock(id="display", area_id=None)
    assert core.briefings._plan(core, device, dt_util.now(), False) is None
    await core.unusual._notice("stopped", FREEZER_POWER, "Freezer has had no power for 4 hours.", True)
    plan = core.briefings._plan(core, device, dt_util.now(), False)
    assert plan is not None and plan.kind == "unusual"
    assert await plan.write() == "Freezer has had no power for 4 hours."
    plan.mark()
    assert core.briefings._plan(core, device, dt_util.now(), False) is None


async def test_kept_over_a_restart(hass: HomeAssistant, freezer) -> None:
    """What she knows, what she noticed and what's fine."""
    core, _ = await _lena(hass, freezer)
    await core.unusual._notice("stopped", FREEZER_POWER, "Freezer has had no power for 4 hours.", True)
    core.unusual.thats_normal(core.unusual.noticed[0])
    before = (core.unusual.days, core.unusual.noticed, core.unusual.fine)
    await _pass(hass, freezer, seconds=5)
    assert await hass.config_entries.async_reload(core.entry.entry_id)
    core = loaded_core(hass)
    assert core is not None
    assert (core.unusual.days, core.unusual.noticed, core.unusual.fine) == before


async def test_no_recorder(hass: HomeAssistant, freezer) -> None:
    """Without history she keeps what she knew."""
    core, _ = await _lena(hass, freezer)
    known = dict(core.unusual.days)
    await core.unusual.async_learn()
    assert core.unusual.days == known
    assert unusual.Unusual._watts(hass.states.get(BACK)) == 0
