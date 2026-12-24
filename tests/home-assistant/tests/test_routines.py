"""The habits she learns from the house's history (routines.py): learning, being late, just watching, and what
she keeps over a restart. The recorder's answer is stood in for, so these check her reading of it.
"""

from datetime import datetime, timedelta
from typing import Any
from unittest.mock import patch

from homeassistant.core import HomeAssistant, State
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.common import async_fire_time_changed

from custom_components.lena import brain, routines
from custom_components.lena.history import HistoryError
from custom_components.lena.runtime import loaded_core

from .test_lena import OPTIONS, setup

COFFEE = "switch.coffee"


def _weekday_mornings(start: datetime, today: datetime, minute: int = 5) -> list[State]:
    """The coffee machine on at 7:[minute] and off at 7:30 on every weekday from [start] until [today]."""
    states = [State(COFFEE, "off", last_changed=start, last_updated=start)]
    day = start
    while day.date() < today.date():
        if day.weekday() < 5:
            on = day.replace(hour=7, minute=minute)
            off = day.replace(hour=7, minute=30)
            states += [State(COFFEE, "on", last_changed=on, last_updated=on)]
            states += [State(COFFEE, "off", last_changed=off, last_updated=off)]
        day += timedelta(days=1)
    return states


@pytest.fixture(autouse=True)
def watched_long_enough(monkeypatch: pytest.MonkeyPatch) -> None:
    """She has been watching for long enough to say that something's late."""
    monkeypatch.setattr(brain, "ROUTINE_WATCH_DAYS", 0)


async def _lena(hass: HomeAssistant, recorded: list[State], **options: Any):
    """Lena watching the coffee machine, with [recorded] as its history."""
    hass.states.async_set(COFFEE, "off", {"friendly_name": "Coffee machine"})

    async def changes(hass_, entity_ids, start):
        return {COFFEE: [s for s in recorded if s.last_changed >= start - timedelta(days=1)]}

    with patch("custom_components.lena.history._changes", changes):
        entry = await setup(hass, {**OPTIONS, "routines": [COFFEE], **options})
        await hass.async_block_till_done()
    core = loaded_core(hass)
    assert core is not None
    return entry, core


async def test_learns_and_notices_late(hass: HomeAssistant, freezer) -> None:
    """Weekday coffee around 7:05 is learned; at 8:00 with no coffee yet it's late, once mentioned it's not
    mentioned again, and once the machine goes on it isn't late at all.
    """
    freezer.move_to("2026-11-30 14:00:00")  # a Monday, 6 AM in the tests' time zone (US/Pacific)
    today = dt_util.start_of_local_day()
    _, core = await _lena(hass, _weekday_mornings(today - timedelta(days=28), today))
    assert core.routines.describe() == {"Coffee machine": "around 7:05 AM on weekdays"}
    assert hass.states.get("sensor.lena_routines").state == "1"

    eight = today.replace(hour=8)
    late = core.routines.late(eight)
    assert [(e, n) for e, n, _ in late] == [(COFFEE, "Coffee machine")]
    assert core.routines.late_lines(eight) == [
        "Not like most weekdays: Coffee machine usually happens around 7:05 AM, and it hasn't yet today."
    ]
    assert core.routines.to_mention(eight) is not None
    core.routines.mention(COFFEE)
    assert core.routines.to_mention(eight) is None

    hass.states.async_set(COFFEE, "on", {"friendly_name": "Coffee machine"})
    await hass.async_block_till_done()
    assert core.routines.late(eight) == []


async def test_just_watching_first(hass: HomeAssistant, freezer, monkeypatch) -> None:
    """For its first days she only learns: shown on the sensor, never late."""
    monkeypatch.setattr(brain, "ROUTINE_WATCH_DAYS", 14)
    freezer.move_to("2026-11-30 14:00:00")
    today = dt_util.start_of_local_day()
    _, core = await _lena(hass, _weekday_mornings(today - timedelta(days=28), today))
    assert core.routines.describe() == {"Coffee machine": "around 7:05 AM on weekdays (still just watching)"}
    assert core.routines.watching_only(COFFEE, today.date())
    assert core.routines.late(today.replace(hour=8)) == []


async def test_not_regular_and_history_problems(hass: HomeAssistant, freezer) -> None:
    """A habit without enough days isn't one; a recorder problem keeps what she knew; the nightly learning
    reads again.
    """
    freezer.move_to("2026-11-30 14:00:00")
    today = dt_util.start_of_local_day()
    _, core = await _lena(hass, _weekday_mornings(today - timedelta(days=3), today))
    assert core.routines.describe() == {"Coffee machine": "not regular yet"}

    async def broken(hass_, entity_ids, start):
        raise HistoryError("Home Assistant isn't recording history (the recorder is off)")

    core.routines.learned[COFFEE]["groups"] = {"weekday": {"usual": 425, "spread": 5, "days": 20}}
    with patch("custom_components.lena.history._changes", broken):
        await core.routines.async_learn()
    assert core.routines.learned[COFFEE]["groups"]["weekday"]["usual"] == 425

    learned = _weekday_mornings(today - timedelta(days=28), today, minute=20)

    async def changes(hass_, entity_ids, start):
        return {COFFEE: learned}

    with patch("custom_components.lena.history._changes", changes):
        async_fire_time_changed(hass, today.replace(hour=3, minute=17) + timedelta(days=1))
        await hass.async_block_till_done()
    assert core.routines.describe() == {"Coffee machine": "around 7:20 AM on weekdays"}


async def test_kept_over_a_restart_and_forgotten_when_unchosen(hass: HomeAssistant, freezer) -> None:
    """What she learned comes back after a restart without reading the history again; a habit no longer
    chosen is forgotten.
    """
    freezer.move_to("2026-11-30 14:00:00")
    today = dt_util.start_of_local_day()
    entry, core = await _lena(hass, _weekday_mornings(today - timedelta(days=28), today))
    core.routines.mention(COFFEE)
    await hass.config_entries.async_unload(entry.entry_id)
    freezer.tick(timedelta(seconds=5))
    async_fire_time_changed(hass)  # her delayed save
    await hass.async_block_till_done()

    async def unused(hass_, entity_ids, start):
        raise AssertionError("already learned")

    with patch("custom_components.lena.history._changes", unused):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    core = loaded_core(hass)
    assert core is not None
    assert core.routines.describe() == {"Coffee machine": "around 7:05 AM on weekdays"}
    assert core.routines.mentioned == {COFFEE: today.date().isoformat()}

    hass.config_entries.async_update_entry(entry, options=dict(entry.options, routines=[]))
    await hass.config_entries.async_reload(entry.entry_id)  # as Configure does
    await hass.async_block_till_done()
    core = loaded_core(hass)
    assert core is not None
    assert core.routines.describe() == {}
    assert core.routines.learned == {} and core.routines.mentioned == {}


def test_firsts_leave_out_days_before_the_recorder() -> None:
    """Days before the recorder's first change aren't counted as skipped; days it was on count once."""
    start = datetime(2026, 11, 20, tzinfo=dt_util.get_default_time_zone())
    on = start + timedelta(days=2, hours=7)
    later = on + timedelta(hours=5)
    first = start + timedelta(days=1, hours=9)
    changes = [
        State(COFFEE, "off", last_changed=start, last_updated=start),  # at the start: not a recorded change
        State(COFFEE, "off", last_changed=first, last_updated=first),
        State(COFFEE, "on", last_changed=on, last_updated=on),
        State(COFFEE, "on", last_changed=later, last_updated=later),
    ]
    firsts = routines._firsts(changes, start, (start + timedelta(days=4)).date())
    assert firsts == {
        (start + timedelta(days=1)).date(): None,
        (start + timedelta(days=2)).date(): 7 * 60,
        (start + timedelta(days=3)).date(): None,
    }
    assert routines._firsts(changes[:1], start, start.date()) == {}
