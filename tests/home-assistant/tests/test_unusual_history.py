"""Learning what's normal from Home Assistant's real recorder, its statistics and the energy dashboard (unusual.py)."""

from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

from homeassistant.components.energy.data import EnergyPreferencesUpdate, async_get_manager
from homeassistant.components.recorder import Recorder
from homeassistant.components.recorder.models import StatisticMeanType
from homeassistant.components.recorder.statistics import async_import_statistics
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.common import async_mock_service
from pytest_homeassistant.components.recorder.common import async_wait_recording_done

from custom_components.lena.core import LenaCore
from custom_components.lena.runtime import loaded_core

from .test_lena import OPTIONS, setup
from .test_unusual import BACK, DOOR, FREEZER, FREEZER_POWER, HALL, _in_room

GRID, SOLAR, WATER = "sensor.grid", "sensor.solar", "sensor.water"
# What the energy dashboard's older kinds of source became in Home Assistant 2027.1.
RESOURCES = {
    "grid": {"resource": "electricity", "type": "meter"},
    "solar": {"resource": "electricity", "type": "production"},
    "battery": {"resource": "electricity", "type": "storage"},
    "home": {"resource": "electricity", "type": "home"},
    "gas": {"resource": "gas", "type": "meter"},
    "water": {"resource": "water", "type": "meter"},
    "heat": {"resource": "heat", "type": "meter"},
}


@pytest.fixture(autouse=True)
async def home_assistant_core(recorder_mock: Recorder, hass: HomeAssistant) -> None:
    """The recorder first, then Home Assistant's core integration (as in test_history.py)."""
    assert await async_setup_component(hass, "homeassistant", {})


async def test_reads_whole_days(hass: HomeAssistant, freezer) -> None:
    """Two days of living there, read back as two short summaries; the day it all began isn't a whole one."""
    midnight = datetime(2026, 12, 1, 8, tzinfo=dt_util.UTC)  # in the tests' time zone
    freezer.move_to(midnight - timedelta(hours=6))
    _in_room(hass, HALL, "Hall motion", "motion", "Hall")
    hass.states.async_set(BACK, "off", DOOR)
    await setup(hass)
    await async_wait_recording_done(hass)

    async def at(hours: float, entity_id: str, state: str) -> None:
        freezer.move_to(midnight + timedelta(hours=hours))
        hass.states.async_set(entity_id, state, dict(hass.states.get(entity_id).attributes))
        await async_wait_recording_done(hass)

    for hours, entity_id, state in (
        (7.5, HALL, "on"),
        (7.6, HALL, "off"),
        (9, "person.alex", "not_home"),
        (9, "person.sam", "not_home"),
        (11, HALL, "on"),
        (11.1, HALL, "off"),
        (13, BACK, "on"),
        (13, "person.sam", "home"),
        (13.5, BACK, "off"),
        (23, BACK, "on"),
        (26, BACK, "off"),
    ):
        await at(hours, entity_id, state)
    core = loaded_core(hass)
    assert core is not None
    freezer.move_to(midnight + timedelta(hours=49))
    await core.unusual.async_learn()
    assert core.unusual.days == {
        "2026-12-01": {
            "longest": {BACK: 60, HALL: 6},
            "doors": [13 * 60, 23 * 60],
            "empty": 225,
            "stirred": [HALL],
            "first": 7 * 60 + 30,
        },
        "2026-12-02": {"longest": {BACK: 180, HALL: 0}, "doors": [], "empty": 0, "stirred": [], "first": None},
    }
    assert core.unusual.describe()["learning"] == "day 2 of 14"


def _statistics(hass: HomeAssistant, entity_id: str, start: datetime, hours: list[float], unit: str) -> None:
    """Hourly statistics as Home Assistant keeps them: averages, or for a meter how much was used each hour."""
    total = 0.0
    rows: list[Any] = []
    meter = unit in ("kWh", "L")
    for n, value in enumerate(hours):
        total += value
        row = {"state": total, "sum": total} if meter else {"mean": value, "min": value, "max": value}
        rows.append({"start": start + timedelta(hours=n), **row})
    async_import_statistics(
        hass,
        {
            "mean_type": StatisticMeanType.NONE if meter else StatisticMeanType.ARITHMETIC,
            "has_sum": meter,
            "name": None,
            "source": "recorder",
            "statistic_id": entity_id,
            "unit_class": {"kWh": "energy", "L": "volume", "kW": "power", "°C": "temperature"}[unit],
            "unit_of_measurement": unit,
        },
        rows,
    )


async def _measured(hass: HomeAssistant, freezer, today: dict[str, list[float]]) -> tuple[LenaCore, list[Any]]:
    """Four weeks of a freezer, the sun, the grid and water, then [today]: each thing's hours so far."""
    assert await async_setup_component(hass, "energy", {})
    start = datetime(2026, 11, 2, 8, tzinfo=dt_util.UTC)
    days = 29
    usual = {
        FREEZER: ([-18.0, -19.0] * 12, "°C"),
        FREEZER_POWER: ([0.09, 0.0, 0.08] * 8, "kW"),
        GRID: ([1.0] * 24, "kWh"),
        SOLAR: ([0.0] * 8 + [1.0] * 8 + [0.0] * 8, "kWh"),
        WATER: ([0.0] * 7 + [40.0] * 3 + [0.0] * 14, "L"),
    }
    freezer.move_to(start + timedelta(days=days, hours=len(next(iter(today.values()))), minutes=25))
    for entity_id, kind, value in (
        (FREEZER, "temperature", "-18"),
        (FREEZER_POWER, "power", "0"),
        (GRID, "energy", "700"),
        (SOLAR, "energy", "200"),
        (WATER, "water", "3000"),
    ):
        unit = usual[entity_id][1]
        name = {FREEZER_POWER: "Freezer Power"}.get(entity_id, entity_id)
        attributes = {"friendly_name": name, "device_class": kind, "unit_of_measurement": unit}
        hass.states.async_set(entity_id, value, attributes)
    for entity_id, (hours, unit) in usual.items():
        _statistics(hass, entity_id, start, hours * days + today.get(entity_id, []), unit)
    manager = await async_get_manager(hass)
    sources = [
        {"type": "solar", "stat_energy_from": SOLAR, "config_entry_solar_forecast": None},
        {"type": "water", "stat_energy_from": WATER, "stat_cost": None},
        {"type": "home", "stat_energy_to": "sensor.other"},
        {"type": "grid", "stat_energy_from": GRID, "stat_energy_to": None, "cost_adjustment_day": 0.0},
    ]
    if "sources" in EnergyPreferencesUpdate.__annotations__:  # Home Assistant 2027.1 and later
        await manager.async_update({"sources": [{**s, **RESOURCES[s["type"]]} for s in sources]})
    else:
        await manager.async_update({"energy_sources": sources})
    await setup(hass, dict(OPTIONS, alert_phones=["notify.mobile_app_house"]))
    phone = async_mock_service(hass, "notify", "mobile_app_house")
    await async_wait_recording_done(hass)
    core = loaded_core(hass)
    assert core is not None
    core.unusual._started -= timedelta(hours=1)
    await core.unusual.async_learn()
    return core, phone


@pytest.mark.parametrize("new", [False, True])
async def test_meters_before_and_after_2027(hass: HomeAssistant, new: bool) -> None:
    """The energy dashboard's settings as Home Assistant 2026.12 keeps them and as 2027.1 does: the same meters."""
    sources: list[dict[str, Any]] = [
        {"type": "grid", "stat_energy_from": GRID, "stat_energy_to": "sensor.sold"},
        {"type": "solar", "stat_energy_from": SOLAR},
        {"type": "battery", "stat_energy_from": "sensor.out", "stat_energy_to": "sensor.in"},
        {"type": "home", "stat_energy_to": "sensor.other"},
        {"type": "gas", "stat_energy_from": "sensor.gas"},
        {"type": "water", "stat_energy_from": WATER},
        {"type": "heat", "stat_energy_from": "sensor.heat"},
    ]
    data = {"sources": [{**s, **RESOURCES[s["type"]]} for s in sources]} if new else {"energy_sources": sources}
    await setup(hass)
    core = loaded_core(hass)
    assert core is not None
    hass.config.components.add("energy")
    with patch("homeassistant.components.energy.data.async_get_manager", return_value=SimpleNamespace(data=data)):
        assert await core.unusual._meters() == {
            "electricity": {GRID: 1, "sensor.sold": -1, SOLAR: 1, "sensor.out": 1, "sensor.in": -1},
            "gas": {"sensor.gas": 1},
            "water": {WATER: 1},
        }


async def test_knows_the_meters_at_once(hass: HomeAssistant, freezer) -> None:
    """Statistics go back for good, so these are known from the first day, and an ordinary day is nothing to tell."""
    core, phone = await _measured(
        hass, freezer, {GRID: [1.0] * 12, SOLAR: [0.0] * 12, WATER: [0.0] * 12, FREEZER_POWER: [0.09, 0.0] * 6}
    )
    learned = core.unusual.learned
    assert learned["bands"] == {FREEZER: [-22.0, -15.0]}
    assert learned["rests"] == {FREEZER_POWER: 1}
    assert learned["flow"] == 3
    assert {meter: len(days) for meter, days in learned["used"].items()} == {"electricity": 28, "water": 28}
    assert sum(learned["used"]["electricity"][0]) == 32
    await core.unusual.look_at_meters()
    assert phone == []
    assert core.unusual.describe()["watching"]["meters"] == ["electricity", "water"]


async def test_freezer_without_power(hass: HomeAssistant, freezer) -> None:
    """Its plug has been dead for hours: told, kept as unusual overnight, and a word when it's back."""
    core, phone = await _measured(hass, freezer, {FREEZER_POWER: [0.09] * 8 + [0.0] * 4})
    await core.unusual.look_at_meters()
    assert phone[0].data["message"] == "Freezer has had no power for 4 hours. It never rests longer than 1 hour."
    freezer.tick(timedelta(days=1))
    await core.unusual.async_learn()
    await core.unusual.look()
    assert core.unusual.learned["rests"] == {FREEZER_POWER: 1}
    assert len(core.unusual.now()) == 1
    hass.states.async_set(FREEZER_POWER, "0.09", dict(hass.states.get(FREEZER_POWER).attributes))
    await core.unusual.look()
    assert phone[1].data["message"] == "Freezer has power again."


async def test_several_without_power(hass: HomeAssistant, freezer) -> None:
    """A tripped breaker is one thing to tell."""
    core, phone = await _measured(hass, freezer, {FREEZER_POWER: [0.09] * 6 + [0.0] * 6})
    fridge = {"friendly_name": "Fridge power", "device_class": "power", "unit_of_measurement": "kW"}
    hass.states.async_set("sensor.fridge_power", "0", fridge)
    _statistics(hass, "sensor.fridge_power", dt_util.start_of_local_day(), [0.09] * 7 + [0.0] * 5, "kW")
    await async_wait_recording_done(hass)
    core.unusual.learned["rests"]["sensor.fridge_power"] = 0
    await core.unusual.look_at_meters()
    assert phone[0].data["message"] == ("Freezer and Fridge have had no power for 6 hours. They're usually always on.")


async def test_water_that_never_stops(hass: HomeAssistant, freezer) -> None:
    """A toilet that keeps running, until it doesn't."""
    core, phone = await _measured(hass, freezer, {WATER: [0.0] * 2 + [2.0] * 7})
    await core.unusual.look_at_meters()
    assert phone[0].data["message"] == (
        "Water has been running for 7 hours without a break. In the last four weeks it never ran longer than 3 hours. "
        "A toilet or a tap, maybe?"
    )
    await core.unusual.look()
    assert len(core.unusual.now()) == 1
    start = datetime(2026, 11, 2, 8, tzinfo=dt_util.UTC)
    _statistics(hass, WATER, start, ([0.0] * 7 + [40.0] * 3 + [0.0] * 14) * 29 + [0.0] * 2 + [2.0] * 7 + [0.0], "L")
    await async_wait_recording_done(hass)
    freezer.tick(timedelta(hours=1))
    await core.unusual.look()
    assert phone[1].data["message"] == "The water has stopped running."


async def test_far_more_electricity(hass: HomeAssistant, freezer) -> None:
    """From the grid and the roof together: a cloudy day isn't news, three times the most is."""
    core, phone = await _measured(hass, freezer, {GRID: [4.0] * 12, SOLAR: [0.0] * 12})
    await core.unusual.look_at_meters()
    assert phone[0].data["message"] == (
        "The house has used 3 times as much electricity today as it ever had by this time in the last four weeks."
    )
    assert phone[0].data["data"]["importance"] == "default"
