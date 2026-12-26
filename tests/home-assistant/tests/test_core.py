"""Her day and her words (core.py): the house emptying, what was left open, feelings picked by hand, the
details of a memory, what she's told about right now, and writing in her words.
"""

from datetime import timedelta
import logging
from typing import Any

from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.helpers import area_registry as ar, device_registry as dr, issue_registry as ir
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed, async_mock_service

from custom_components.lena import core as core_module, tidy
from custom_components.lena.const import DOMAIN
from custom_components.lena.core import LenaCore
from custom_components.lena.diagnostics import async_get_config_entry_diagnostics
from custom_components.lena.runtime import loaded_core

from .test_lena import OPTIONS, ordinary_day, setup


async def _core(hass: HomeAssistant, **options: Any) -> tuple[MockConfigEntry, LenaCore]:
    entry = await setup(hass, {**OPTIONS, **options})
    core = loaded_core(hass)
    assert core is not None
    return entry, core


async def test_everyone_out(hass: HomeAssistant, freezer) -> None:
    """Everyone out: after a few minutes the phones hear what was left open or unlocked; after the set hours
    she misses them. Someone back stops both.
    """
    # Midday, so the hours that pass don't reach her morning or her bedtime (each sets her mood its own way).
    freezer.move_to(ordinary_day(hass) + timedelta(hours=12))
    hass.states.async_set("binary_sensor.back_door", "on", {"friendly_name": "Back door", "device_class": "door"})
    hass.states.async_set("lock.front", "unlocked", {"friendly_name": "Front lock"})
    hass.states.async_set("cover.garage", "closed", {"friendly_name": "Garage"})
    sent = async_mock_service(hass, "notify", "mobile_app_alex")
    _, core = await _core(
        hass,
        leave_checks=["binary_sensor.back_door", "lock.front", "cover.garage", "lock.gone"],
        alert_phones=["notify.mobile_app_alex"],
    )
    core.feelings.mood = "Cheerful"
    hass.states.async_set("person.alex", "not_home", {"friendly_name": "Alex"})
    hass.states.async_set("person.sam", "not_home", {"friendly_name": "Sam"})
    await hass.async_block_till_done()
    assert core.left_open() == ["Back door is open", "Front lock is unlocked"]
    freezer.tick(timedelta(minutes=core_module.LEFT_OPEN_MINUTES, seconds=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert sent[-1].data["message"] == "Everyone's out and Back door is open and Front lock is unlocked."
    freezer.tick(timedelta(hours=3))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert core.feelings.mood in ("Restless", "Wistful")
    # Still out, somewhere else: the phones have heard it for this time out.
    hass.states.async_set("person.alex", "not_home", {"friendly_name": "Alex", "latitude": 1.5})
    hass.states.async_set("person.sam", "Work", {"friendly_name": "Sam"})
    await hass.async_block_till_done()
    freezer.tick(timedelta(minutes=core_module.LEFT_OPEN_MINUTES, seconds=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert len(sent) == 1

    # Back, out again, and back before the timers: nothing more is said.
    hass.states.async_set("person.alex", "home", {"friendly_name": "Alex"})
    hass.states.async_set("person.alex", "not_home", {"friendly_name": "Alex"})
    hass.states.async_set("person.alex", "home", {"friendly_name": "Alex"})
    await hass.async_block_till_done()
    freezer.tick(timedelta(hours=4))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert len(sent) == 1
    core._on_left(dt_util.now())  # someone's home: nothing to say
    core._on_empty(dt_util.now())
    await hass.async_block_till_done()
    assert len(sent) == 1


async def test_feelings_by_hand_and_feel(hass: HomeAssistant) -> None:
    """Energy and the moment picked in their dropdowns; a moment she doesn't have isn't felt."""
    _, core = await _core(hass)
    for kind, option in (("energy", "Drained"), ("moment", "Worried")):
        await hass.services.async_call(
            "select", "select_option", {"entity_id": f"select.lena_{kind}", "option": option}, blocking=True
        )
    assert core.feelings.energy == "Drained" and core.feelings.moment == "Worried"
    assert core.feel("Bewildered beyond words", "no such moment") is False


async def test_not_groggy_after_nine(hass: HomeAssistant, freezer) -> None:
    """Groggy ends at 9 AM on the dot, and also when Home Assistant was off at nine."""
    day = ordinary_day(hass)
    freezer.move_to(day + timedelta(hours=8, minutes=58))
    entry, core = await _core(hass)
    core.feelings.energy = "Groggy"
    freezer.move_to(day + timedelta(hours=8, minutes=59, seconds=30))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert core.feelings.energy == "Groggy"
    freezer.move_to(day + timedelta(hours=9, seconds=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get("select.lena_energy").state == "Steady"

    # Saved as groggy, and started again at one.
    core.feelings.energy = "Groggy"
    core._changed()
    freezer.move_to(day + timedelta(hours=13))
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("select.lena_energy").state == "Steady"


async def test_memory_details(hass: HomeAssistant, freezer) -> None:
    """About and by whom only when they're people she knows, a kind she has, a follow-up on a real day within
    a year (which makes it a plan).
    """
    freezer.move_to("2026-11-30 17:00:00")
    _, core = await _core(hass, household=["Biscuit"])
    assert core.memory_details("alex", "hers", "2026-12-04", "sam") == {
        "about": "Alex",
        "by": "Sam",
        "kind": "hers",
        "follow_up": "2026-12-04",
    }
    assert core.memory_details("Biscuit", "fact", "tomorrow-ish", "a stranger") == {"about": "Biscuit"}
    assert core.memory_details(None, None, "2026-11-29", None) == {}  # already past
    assert core.memory_details(None, None, "2028-01-01", None) == {}  # too far
    assert core.memory_details(None, None, "2026-12-01", None) == {"follow_up": "2026-12-01", "kind": "plan"}


async def test_right_now(hass: HomeAssistant, freezer) -> None:
    """What she's told about now: light or dark with the sun's times, your own weather station, the rest of
    the household, who she's talking with, and a bedroom at night.
    """
    freezer.move_to("2026-11-30 17:00:00")  # 9 AM
    hass.states.async_set(
        "sensor.yard_temp", "41.2", {"friendly_name": "Yard temperature", "unit_of_measurement": "°F"}
    )
    hass.states.async_set("sensor.yard_wind", "unavailable", {"friendly_name": "Yard wind"})
    hass.states.async_set("sensor.yard_rain", "3", {"friendly_name": "Yard rain"})
    _, core = await _core(
        hass,
        local_weather=["sensor.yard_temp", "sensor.yard_wind", "sensor.yard_rain", "sensor.gone"],
        household=["Biscuit"],
    )
    sets = (dt_util.utcnow() + timedelta(hours=7)).isoformat()
    rises = (dt_util.utcnow() + timedelta(hours=22)).isoformat()
    hass.states.async_set("sun.sun", "above_horizon", {"next_setting": sets, "next_rising": rises})
    assert core.time_of_day().endswith("and light out (the sun sets at 4:00 PM).")
    hass.states.async_set("sun.sun", "below_horizon", {"next_setting": sets, "next_rising": rises})
    assert core.time_of_day().endswith("and dark out (the sun rises at 7:00 AM).")
    hass.states.async_set("sun.sun", "below_horizon", {})
    assert core.time_of_day().endswith(", and dark out.")
    hass.states.async_set("sun.sun", "unknown", {})
    assert core.time_of_day().endswith(".")
    assert core.local_weather() == ["Yard temperature 41.2 °F", "Yard rain 3"]

    hass.states.async_set("person.alex", "home", {"friendly_name": "Alex", "user_id": "u-alex"})
    assert core.person_for(user_id="u-alex") == "Alex"
    assert core.person_for(name="sam") == "Sam"
    assert core.person_for(name="nobody") is None
    core.talked("Alex")
    core.talked(None)
    text = core.context(person="Alex")
    assert "Also part of the household: Biscuit." in text
    assert "house's own weather station" in text and "Yard temperature 41.2 °F" in text
    area = ar.async_get(hass).async_create("Bedroom")
    hass.config_entries.async_update_entry(core.entry, options={**core.entry.options, "bedrooms": [area.id]})
    other = MockConfigEntry(domain="test")
    other.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(config_entry_id=other.entry_id, identifiers={("test", "sat")})
    assert core.area_of(device.id) == (None, None)
    dr.async_get(hass).async_update_device(device.id, area_id=area.id)
    assert core.area_of(device.id) == (area.id, "Bedroom")
    assert core.area_of("gone") == (None, None)
    assert not core.quiet(device.id)  # 9 AM
    freezer.move_to("2026-12-01 07:30:00")  # 11:30 PM
    assert core.quiet(device.id)


async def test_saved_feelings_she_no_longer_has(hass: HomeAssistant, hass_storage: dict[str, Any]) -> None:
    """Feelings saved before a restart that her feelings no longer list fall back to ones she has; an
    unreadable time setting uses its default.
    """
    hass_storage[f"{DOMAIN}.state"] = {
        "version": 1,
        "key": f"{DOMAIN}.state",
        "data": {"mood": "Gone mood", "energy": "Gone energy", "moment": "Gone moment"},
    }
    _, core = await _core(hass, morning="not a time")
    assert core.feelings.mood in core.catalog.moods
    assert core.feelings.energy == "Steady"
    assert core.feelings.moment == "Nothing"
    assert core_module._parse_time("not a time", "06:30:00").hour == 6
    assert core_module._joined(["a"]) == "a"


async def test_in_her_words(hass: HomeAssistant) -> None:
    """Written by the writing agent (an error answer counts as none), or by the AI Task (its own entity
    when one is chosen); nothing to write with, or a failure, gives None.
    """
    hass.states.async_set("conversation.writer", "on", {"supported_features": 0})
    replies = [
        {"response": {"response_type": "error"}},
        {"response": {"speech": {"plain": {"speech": '"All good."'}}}},
    ]

    async def process(call: ServiceCall) -> dict[str, Any]:
        return replies.pop(0)

    _, core = await _core(hass, alert_agent="conversation.writer")
    hass.services.async_register("conversation", "process", process, supports_response=SupportsResponse.ONLY)
    assert await core.in_her_words("Say it") is None
    assert await core.in_her_words("Say it") == "All good."
    assert await core.in_her_words("Say it") is None  # it failed (no replies left)

    hass.config_entries.async_update_entry(
        core.entry, options={**core.entry.options, "alert_agent": "", "memory_tidy_task": "ai_task.writer"}
    )
    assert await core.in_her_words("Say it", task_name="Lena") is None  # no AI Task entity
    hass.states.async_set("ai_task.writer", "unknown")
    asked = async_mock_service(
        hass,
        "ai_task",
        "generate_data",
        response={"data": "Written."},
        supports_response=SupportsResponse.ONLY,
    )
    assert await core.in_her_words("Say it", task_name="Lena") == "Written."
    assert asked[0].data["entity_id"] == "ai_task.writer"
    assert await core.in_her_words("Say it") is None  # not a task, and no agent


async def test_tidy_problems(hass: HomeAssistant, caplog) -> None:
    """Tidying her memory: every way of asking fails, or all answer empty; at bedtime that's only logged."""
    hass.states.async_set("conversation.writer", "on", {"supported_features": 0})
    hass.states.async_set("ai_task.writer", "unknown")

    async def broken(call: ServiceCall) -> dict[str, Any]:
        raise ValueError("model offline")

    _, core = await _core(hass, alert_agent="conversation.writer", tidy_memory=True)
    hass.services.async_register("conversation", "process", broken, supports_response=SupportsResponse.ONLY)
    hass.services.async_register("ai_task", "generate_data", broken, supports_response=SupportsResponse.ONLY)
    for n in range(tidy.MIN_ITEMS):
        core.remember(f"Fact number {n}.")
    with pytest.raises(tidy.TidyError, match="Her model didn't answer: .*conversation agent: model offline"):
        await core.async_tidy_memory()

    async def empty(call: ServiceCall) -> dict[str, Any]:
        return {}

    hass.services.async_register("conversation", "process", empty, supports_response=SupportsResponse.ONLY)
    hass.services.async_register("ai_task", "generate_data", empty, supports_response=SupportsResponse.ONLY)
    with pytest.raises(tidy.TidyError, match="empty answer"):
        await core.async_tidy_memory()
    caplog.set_level(logging.WARNING)
    assert core.tidy_due
    await core._tidy_if_due()
    assert "Lena didn't tidy her memory" in caplog.text
    hass.config_entries.async_update_entry(core.entry, options={**core.entry.options, "tidy_memory": False})
    assert not core.tidy_due
    await core._tidy_if_due()


async def test_tidy_agent_error(hass: HomeAssistant) -> None:
    """On llama.cpp alone (no AI Task) the writing agent tidies. When its model writes nothing, Home Assistant
    answers with an error whose speech is "Unable to get response.": that's reported as the agent failing,
    never read as her new memory.
    """
    hass.states.async_set("conversation.writer", "on", {"supported_features": 0})

    async def failed(call: ServiceCall) -> dict[str, Any]:
        return {
            "response": {
                "response_type": "error",
                "speech": {"plain": {"speech": "Unable to get response."}},
                "data": {"code": "unknown"},
            }
        }

    _, core = await _core(hass, alert_agent="conversation.writer")
    hass.services.async_register("conversation", "process", failed, supports_response=SupportsResponse.ONLY)
    for n in range(tidy.MIN_ITEMS):
        core.remember(f"Fact number {n}.")
    before = core.memories()
    with pytest.raises(
        tidy.TidyError,
        match=r"Her model didn't answer: conversation agent \(conversation.writer\) failed: Unable to get response\. "
        r"Usually its model spent all its maximum tokens thinking",
    ):
        await core.async_tidy_memory()
    assert core.memories() == before


async def test_phone_alerts_and_repairs(hass: HomeAssistant) -> None:
    """A chosen phone that's gone from the companion app is a repair, cleared once it's back."""
    _, core = await _core(hass, alert_phones=["notify.mobile_app_gone"])
    await core.alert("Worried", "The leak sensor is wet.")
    assert ir.async_get(hass).async_get_issue(DOMAIN, "alert_phone_mobile_app_gone")
    async_mock_service(hass, "notify", "mobile_app_gone")
    await core.alert("Worried", "The leak sensor is wet.")
    assert ir.async_get(hass).async_get_issue(DOMAIN, "alert_phone_mobile_app_gone") is None


async def test_diagnostics_hold_nothing_personal(hass: HomeAssistant) -> None:
    """A bug report gets counts of what she's keeping track of, never what it says or whom it's about."""
    entry = await setup(hass)
    core = loaded_core(hass)
    assert core is not None
    core.remember("Alex has a cold", "Alex", "rough_day")
    core.remember("Alex likes the office at seventy degrees.", "Alex")
    found = await async_get_config_entry_diagnostics(hass, entry)
    assert found["state"]["memories"] == 1 and found["state"]["promises_waiting"] == 0
    assert found["state"]["thinking"] == "trial" and found["state"]["ideas_today"] == 0
    assert "Alex" not in str(found) and "cold" not in str(found)
