"""The house's history from Home Assistant's real recorder (history.py): last change, how long, what happened,
finding things by name.
"""

from datetime import timedelta

from homeassistant.components.homeassistant.exposed_entities import async_expose_entity
from homeassistant.components.recorder import Recorder
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.components.recorder.common import async_wait_recording_done

from custom_components.lena import history
from custom_components.lena.history import HistoryError

from .test_lena import setup

DOOR = {"friendly_name": "Back Door", "device_class": "door"}


@pytest.fixture(autouse=True)
async def home_assistant_core(recorder_mock: Recorder, hass: HomeAssistant) -> None:
    """Home Assistant's recorder, on a test database (it has to start before Home Assistant does), then its
    core integration, as for every test.
    """
    assert await async_setup_component(hass, "homeassistant", {})


async def test_real_recorder(hass: HomeAssistant, freezer) -> None:
    """Changes recorded over the morning are read back: when the door was last open and for how long, how
    long in all, what happened today, and something that's never on.
    """
    freezer.move_to("2026-11-30 16:00:00")  # 8 AM in the tests' time zone
    await setup(hass)
    hass.states.async_set("binary_sensor.back_door", "off", DOOR)
    hass.states.async_set("sensor.power", "10", {"friendly_name": "Power", "unit_of_measurement": "W"})
    async_expose_entity(hass, "conversation", "sensor.power", True)
    await async_wait_recording_done(hass)
    for minutes, state in ((10, "on"), (15, "off"), (60, "on"), (90, "off")):
        freezer.move_to(dt_util.parse_datetime("2026-11-30 16:00:00+00:00") + timedelta(minutes=minutes))
        hass.states.async_set("binary_sensor.back_door", state, DOOR)
        await async_wait_recording_done(hass)
    hass.states.async_set("sensor.power", "25", {"friendly_name": "Power", "unit_of_measurement": "W"})
    await async_wait_recording_done(hass)

    last = await history.last_change(hass, "back door")
    assert last["answer"] == "Back Door was last on at 9:00 AM today, for 30 minutes (until 9:30 AM today)"
    assert (await history.last_change(hass, "power"))["answer"] == "Power last changed at 9:30 AM today, to 25 W"
    # A door's sensor is kept as on and off, and asked about as open and closed.
    assert (await history.last_change(hass, "back door", state="open"))["answer"] == (
        "Back Door was last open at 9:00 AM today, for 30 minutes (until 9:30 AM today)"
    )
    assert (await history.how_long(hass, "back door", state="open"))["answer"].startswith(
        "Back Door: the last time, from 9:00 AM today for 30 minutes"
    )
    assert (await history.last_change(hass, "back door", state="jammed"))["answer"] == (
        "Back Door hasn't been jammed in the last 7 days; it's off"
    )
    long = await history.how_long(hass, "back door", hours=2)
    assert long["answer"] == (
        "Back Door: the last time, from 9:00 AM today for 30 minutes. In the last 2 hours: 2 times, 35 minutes in all"
    )
    happened = await history.what_happened(hass)
    assert happened["since"] == "today"
    assert "9:00 AM today: Back Door on" in happened["happened"]


async def test_last_change_and_how_long_words(hass: HomeAssistant, freezer) -> None:
    """Still open (so far), nothing in a week, long lengths, and days further back."""
    freezer.move_to("2026-11-30 16:00:00")
    await setup(hass)
    hass.states.async_set("binary_sensor.back_door", "on", DOOR)
    hass.states.async_set("binary_sensor.window", "off", {"friendly_name": "Window", "device_class": "window"})
    await async_wait_recording_done(hass)
    freezer.tick(timedelta(hours=2, minutes=1))
    assert (await history.last_change(hass, "back door"))["answer"] == (
        "Back Door has been on since 8:00 AM today (2 hours 1 minute so far)"
    )
    assert "(and still is)" in (await history.how_long(hass, "back door"))["answer"]
    assert (await history.how_long(hass, "window"))["answer"] == "Window hasn't been open or on in the last week"
    freezer.tick(timedelta(days=1))
    assert "yesterday" in (await history.last_change(hass, "back door"))["answer"]
    freezer.tick(timedelta(days=2))
    assert "Monday at 8:00 AM" in (await history.last_change(hass, "back door"))["answer"]
    assert history._length(timedelta(hours=1)) == "1 hour"
    assert history._length(timedelta(seconds=5)) == "5 seconds"


async def test_finding_things(hass: HomeAssistant) -> None:
    """By ID, name, part of a name or words in any order; doors over their batteries; which one; nothing."""
    await setup(hass)
    hass.states.async_set("binary_sensor.back_door", "off", DOOR)
    hass.states.async_set("sensor.back_door_battery", "90", {"friendly_name": "Back Door Battery"})
    hass.states.async_set("light.kitchen_main", "off", {"friendly_name": "Kitchen Main Light"})
    hass.states.async_set("light.kitchen_spot", "off", {"friendly_name": "Kitchen Spot Light"})
    assert history.find(hass, "binary_sensor.back_door").entity_id == "binary_sensor.back_door"
    assert history.find(hass, "the back door").entity_id == "binary_sensor.back_door"
    assert history.find(hass, "light main").entity_id == "light.kitchen_main"
    with pytest.raises(HistoryError, match="Which one: Kitchen Main Light, Kitchen Spot Light"):
        history.find(hass, "kitchen")
    with pytest.raises(HistoryError, match="Say what to look up"):
        history.find(hass, "  ")


async def test_nothing_to_look_back_on(hass: HomeAssistant) -> None:
    """Without doors, locks or people shared, and with nothing changed."""
    await setup(hass)
    for person in ("person.alex", "person.sam"):
        async_expose_entity(hass, "conversation", person, False)
    assert "nothing to look back on" in (await history.what_happened(hass))["answer"]
    async_expose_entity(hass, "conversation", "person.alex", True)
    await async_wait_recording_done(hass)
    assert (await history.what_happened(hass, hours=1))["answer"].startswith("Nothing happened the last 1 hours")
