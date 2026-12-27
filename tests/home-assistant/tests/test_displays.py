"""The displays: which one is meant, timers, alarms and reminders on them (abilities.py), wall displays that stop
syncing (hub.py), and their Assist satellites' announcements and states (assist_satellite.py).
"""

from datetime import timedelta
import logging
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

from homeassistant.components.assist_satellite import AssistSatelliteAnnouncement
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.common import async_fire_time_changed

from custom_components.lena import abilities, assist_satellite, hub as hub_module
from custom_components.lena.abilities import AbilityError
from custom_components.lena.const import DOMAIN
from custom_components.lena.core import LenaCore
from custom_components.lena.runtime import loaded_core

from .test_lena import _display, _sync, setup


async def _lena(hass: HomeAssistant, hass_client) -> tuple[LenaCore, Any, str, str]:
    """Lena with a kitchen tablet and a bedroom tablet."""
    await setup(hass)
    client = await hass_client()
    kitchen = await _display(hass, client, "kitchen-tab", "Kitchen tablet", "Kitchen")
    bedroom = await _display(hass, client, "bed-tab", "Bedroom tablet", "Bedroom")
    await hass.async_block_till_done()
    core = loaded_core(hass)
    assert core is not None
    return core, client, kitchen, bedroom


def _said(message: str) -> AssistSatelliteAnnouncement:
    """An announcement of [message] in words."""
    return AssistSatelliteAnnouncement(
        message=message, media_id="", original_media_id="", tts_token=None, media_id_source="tts"
    )


def _satellite(hass: HomeAssistant, device_id: str) -> str:
    return next(
        e.entity_id
        for e in er.async_entries_for_device(er.async_get(hass), device_id)
        if e.domain == "assist_satellite"
    )


@pytest.mark.freeze_time("2026-11-30 17:00:00")  # 9 AM on a Monday in the tests' time zone
async def test_reminders_alarms_and_volume(hass: HomeAssistant, hass_client) -> None:
    """Reminders at a clock time, a date and time, or in a while, and every way one can't be set; alarms in
    12-hour time; the volume.
    """
    core, _, kitchen, _ = await _lena(hass, hass_client)
    assert abilities.set_reminder(core, "Call Mum", at="7 pm", device_id=kitchen)["set"] == (
        "Reminder at 7:00 PM today: Call Mum"
    )
    assert abilities.set_reminder(core, "Bins", at="2026-12-02T07:30", device_id=kitchen)["set"] == (
        "Reminder at 7:30 AM on Wednesday: Bins"
    )
    assert abilities.set_reminder(core, "Tea", in_seconds=600, device_id=kitchen)["set"] == (
        "Reminder in 10 minutes: Tea"
    )
    for message, kwargs, error in (
        ("", {"in_seconds": 60}, "Say what to remind them of"),
        ("Tea", {"in_seconds": 9_000_000}, "from one second to a week away"),
        ("Tea", {"at": "2026-11-01T07:30"}, "has already passed"),
        ("Tea", {"at": "2027-01-01T07:30"}, "at most a week away"),
        ("Tea", {}, "Say when"),
        ("Tea", {"at": "teatime"}, "Couldn't read the time"),
    ):
        with pytest.raises(AbilityError, match=error):
            abilities.set_reminder(core, message, device_id=kitchen, **kwargs)
    assert abilities.set_alarm(core, "6:15 am", device_id=kitchen)["set"] == "Alarm for 6:15 AM tomorrow"
    assert abilities.set_alarm(core, "12 pm", device_id=kitchen)["set"] == "Alarm for 12:00 PM today"
    for wrong in ("13 pm", "7:75"):
        with pytest.raises(AbilityError, match="isn't a time"):
            abilities.set_alarm(core, wrong, device_id=kitchen)
    assert abilities.set_volume(core, level=150, device_id=kitchen)["volume"] == 100
    # How loud alarms and timers ring is its own command, so an older app doesn't change her voice instead.
    quieter = abilities.set_volume(core, change="quieter", device_id=kitchen, of="alarms")
    assert quieter == {"volume": "quieter", "on": "Kitchen tablet", "of": "alarms"}
    with pytest.raises(AbilityError, match="Give a level"):
        abilities.set_volume(core, change="sideways", device_id=kitchen)
    with pytest.raises(AbilityError, match="Say what to announce"):
        await abilities.announce(core, "  ", device_id=kitchen)
    with pytest.raises(AbilityError, match="Say what the memory should say now"):
        abilities.update_fact(core, "old", " ")


@pytest.mark.freeze_time("2026-11-30 17:00:00")  # 9 AM on a Monday in the tests' time zone
async def test_alarms_on_their_days(hass: HomeAssistant, hass_client, freezer) -> None:
    """An alarm for one day or for the same days every week: what the display gets, what she says back, how it's
    listed, and the days that can't be.
    """
    core, client, kitchen, _ = await _lena(hass, hass_client)
    before = await _sync(client, "kitchen-tab")
    for given, said, sent in (
        ({"day": "Saturday"}, "7:00 AM on Saturday", {"date": "2026-12-05"}),
        ({"day": "monday"}, "7:00 AM on Monday, December 7", {"date": "2026-12-07"}),
        ({"day": "tomorrow"}, "7:00 AM tomorrow", {"date": "2026-12-01"}),
        ({"day": "2027-01-02"}, "7:00 AM on Saturday, January 2", {"date": "2027-01-02"}),
        ({"repeat": ["weekdays"]}, "7:00 AM every weekday, starting tomorrow", {"repeat": [1, 2, 3, 4, 5]}),
        ({"repeat": ["every day"]}, "7:00 AM every day, starting tomorrow", {"repeat": [1, 2, 3, 4, 5, 6, 7]}),
        ({"repeat": ["Sunday"]}, "7:00 AM every Sunday, starting on Sunday", {"repeat": [7]}),
        (
            {"repeat": ["friday", "Monday", "wednesday"]},
            "7:00 AM every Monday, Wednesday and Friday, starting on Wednesday",
            {"repeat": [1, 3, 5]},
        ),
    ):
        assert abilities.set_alarm(core, "07:00", device_id=kitchen, **given)["set"] == f"Alarm for {said}"
        before = await _sync(client, "kitchen-tab", after=before["seq"], boot=before["boot"])
        [command] = before["commands"]
        assert {k: command[k] for k in ("hour", "minute", "date", "repeat") if k in command} == {
            "hour": 7,
            "minute": 0,
            **sent,
        }
    today = abilities.set_alarm(core, "19:00", device_id=kitchen, day="today")
    assert today["set"] == "Alarm for 7:00 PM today"
    for given, error in (
        ({"day": "today"}, "already passed"),
        ({"day": "2026-11-01"}, "already passed"),
        ({"day": "2028-01-01"}, "at most a year away"),
        ({"day": "someday"}, "Couldn't read the day"),
        ({"repeat": ["someday"]}, "isn't a day of the week"),
        ({"day": "friday", "repeat": ["monday"]}, "either day"),
    ):
        with pytest.raises(AbilityError, match=error):
            abilities.set_alarm(core, "07:00", device_id=kitchen, **given)

    # Listed with its days, as the display reports them; what isn't a day is left out.
    at = int(dt_util.parse_datetime("2026-12-01T07:00:00-08:00").timestamp() * 1000)
    await _sync(
        client,
        "kitchen-tab",
        countdowns=[
            {"kind": "alarm", "label": "", "at": at, "repeat": [1, 2, 3, 4, 5]},
            {"kind": "alarm", "label": "bins", "at": at, "repeat": "daily"},
            {"kind": "alarm", "label": "gym", "at": at, "repeat": [6, 9, "x"]},
        ],
    )
    assert (await abilities.list_countdowns(core, device_id=kitchen, timers=False))["set"] == [
        "alarm at 7:00 AM every weekday, next tomorrow (on Kitchen tablet)",
        "alarm at 7:00 AM tomorrow (bins) (on Kitchen tablet)",
        "alarm at 7:00 AM every Saturday, next tomorrow (gym) (on Kitchen tablet)",
    ]

    # At one in the morning, tomorrow is the morning that's coming.
    freezer.move_to("2026-12-01 09:00:00")
    assert abilities.set_alarm(core, "07:00", device_id=kitchen, day="tomorrow")["set"] == "Alarm for 7:00 AM today"


async def test_which_display(hass: HomeAssistant, hass_client) -> None:
    """Several displays chosen at once; a display that isn't hers; a room without one; none at all."""
    from homeassistant.helpers import area_registry as ar

    await setup(hass)
    core = loaded_core(hass)
    assert core is not None
    with pytest.raises(AbilityError, match="There are no Lena displays yet"):
        abilities.set_volume(core, level=10)
    client = await hass_client()
    kitchen = await _display(hass, client, "kitchen-tab", "Kitchen tablet", "Kitchen")
    bedroom = await _display(hass, client, "bed-tab", "Bedroom tablet", "Bedroom")
    both = abilities.set_volume(core, level=10, device_id=[kitchen, bedroom])
    assert both["on"] in ("Kitchen tablet, Bedroom tablet", "Bedroom tablet, Kitchen tablet")
    with pytest.raises(AbilityError, match="Choose Lena displays"):
        abilities.set_volume(core, level=10, device_id=[kitchen, "not-a-display"])
    ar.async_get(hass).async_create("Garage")
    with pytest.raises(AbilityError, match="There's no Lena display in the Garage; there are in: Bedroom, Kitchen"):
        abilities.set_volume(core, level=10, room="garage")


@pytest.mark.parametrize(
    ("label", "name"),
    [
        ("pasta", "pasta timer"),
        ("Five second timer", "Five second timer"),
        ("timer", "timer"),
        ("", "timer"),
        (None, "timer"),
    ],
)
def test_timer_name(label: str | None, name: str) -> None:
    """A timer's name says it's one, once: Assist and the model name some "five second timer" themselves."""
    assert abilities._timer_name(label) == name


async def test_pause_and_resume_a_timer(hass: HomeAssistant, hass_client) -> None:
    """A timer paused and resumed by its id: its display is told each time, with the name, to keep its copy."""
    from homeassistant.components.intent.const import TIMER_DATA

    core, client, kitchen, _ = await _lena(hass, hass_client)
    await abilities.set_timer(core, 90, "eggs", device_id=kitchen)
    (timer_id,) = hass.data[TIMER_DATA].timers
    for action, active in (("pause_timer", False), ("resume_timer", True)):
        seen = await _sync(client, "kitchen-tab")
        await hass.services.async_call(DOMAIN, action, {"timer_id": timer_id}, blocking=True)
        (told,) = (await _sync(client, "kitchen-tab", after=seen["seq"], boot=seen["boot"]))["commands"]
        assert {k: told[k] for k in ("type", "ha_id", "active", "label")} == {
            "type": "timer_update",
            "ha_id": timer_id,
            "active": active,
            "label": "eggs",
        }
        assert 85 <= told["seconds"] <= 90
    with pytest.raises(AbilityError, match="That timer isn't running"):
        await abilities.pause_timer(core, "nope", paused=True)


@pytest.mark.freeze_time("2026-11-30 17:00:00")  # 9 AM on a Monday in the tests' time zone
async def test_cancel_and_list(hass: HomeAssistant, hass_client) -> None:
    """Cancelling the display's own alarm by name, or all of them, nothing like that set, and a timer by its
    id; listing what's set everywhere, with Home Assistant's timers in words.
    """
    core, client, kitchen, _ = await _lena(hass, hass_client)
    soon = int((dt_util.utcnow() + timedelta(hours=1)).timestamp() * 1000)
    await _sync(
        client,
        "kitchen-tab",
        countdowns=[
            {"kind": "alarm", "label": "gym", "at": soon},
            {"kind": "alarm", "label": "work", "at": soon},
            {"kind": "timer", "label": "", "at": soon},
        ],
    )
    with pytest.raises(AbilityError, match="Cancel a timer, an alarm or a reminder"):
        await abilities.cancel(core, kind="boat", device_id=kitchen)
    assert (await abilities.cancel(core, kind="alarm", label="gym", device_id=kitchen))["cancelled"] == [
        "alarm at 10:00 AM today (gym)"
    ]
    assert (await abilities.cancel(core, kind="alarms", everything=True, device_id=kitchen))["cancelled"] == [
        "alarm at 10:00 AM today (gym)",
        "alarm at 10:00 AM today (work)",
    ]
    nothing = await abilities.cancel(core, kind="reminder", device_id=kitchen)
    assert nothing == {"cancelled": [], "note": "Nothing like that is set"}
    nothing = await abilities.cancel(core, kind="alarm", label="swim", device_id=kitchen)
    assert nothing["note"].startswith("Nothing like that is set (set: alarm at 10:00 AM today (gym)")
    assert abilities._describe({"kind": "timer", "at": soon}) == "timer, 1 hour left"
    with pytest.raises(AbilityError, match="That timer isn't running"):
        await abilities.cancel(core, timer_id="nope")
    await abilities.set_timer(core, 90, "eggs", device_id=kitchen)
    listed = await abilities.list_countdowns(core, everywhere=True)
    assert "Timers on Kitchen tablet: eggs timer, 1 minute 30 seconds left" in listed["set"]
    assert "alarm at 10:00 AM today (work) (on Kitchen tablet)" in listed["set"]
    from homeassistant.components.intent.const import TIMER_DATA

    (timer_id,) = hass.data[TIMER_DATA].timers
    assert await abilities.cancel(core, timer_id=timer_id) == {"cancelled": ["timer"]}
    assert "Timers on Kitchen tablet: no timers" in (await abilities.list_countdowns(core, device_id=kitchen))["set"]
    assert (await abilities.list_countdowns(core, device_id=kitchen, timers=False))["set"] == [
        "alarm at 10:00 AM today (gym) (on Kitchen tablet)",
        "alarm at 10:00 AM today (work) (on Kitchen tablet)",
    ]
    assert (await abilities.cancel(core, kind="timer", everything=True, device_id=kitchen))["cancelled"]


async def test_wall_display_stops_syncing(hass: HomeAssistant, hass_client, freezer, caplog) -> None:
    """A wall display that doesn't sync for a minute makes its satellite unavailable, logged once, and it's
    back (logged once) when it syncs again. A phone, which only syncs after an answer, stays available.
    """
    caplog.set_level(logging.INFO, logger="custom_components.lena.hub")
    core, client, kitchen, bedroom = await _lena(hass, hass_client)
    await client.post("/api/lena/display/sync", json={"id": "kitchen-tab", "wall": True})
    await client.post("/api/lena/display/sync", json={"id": "bed-tab"})  # a phone
    freezer.tick(timedelta(seconds=30))
    await client.post("/api/lena/display/sync", json={"id": "kitchen-tab", "wall": True})  # in time
    freezer.tick(timedelta(seconds=45))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(_satellite(hass, kitchen)).state != STATE_UNAVAILABLE
    freezer.tick(timedelta(seconds=hub_module.OFFLINE_SECONDS))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(_satellite(hass, kitchen)).state == STATE_UNAVAILABLE
    assert hass.states.get(_satellite(hass, bedroom)).state != STATE_UNAVAILABLE
    assert caplog.text.count("The Lena display Kitchen tablet stopped syncing") == 1
    await client.post("/api/lena/display/sync", json={"id": "kitchen-tab", "wall": True})
    await hass.async_block_till_done()
    assert hass.states.get(_satellite(hass, kitchen)).state != STATE_UNAVAILABLE
    assert caplog.text.count("The Lena display Kitchen tablet is syncing again") == 1
    assert core.hub._name("gone") == "gone"


async def test_sync_requests(hass: HomeAssistant, hass_client) -> None:
    """Not JSON, a display that never registered, and a phase change the satellite's state follows."""
    core, client, kitchen, _ = await _lena(hass, hass_client)
    assert (await client.post("/api/lena/display/sync", data="not json")).status == 400
    assert (await client.post("/api/lena/display/sync", json={"id": "nobody"})).status == 404
    response = await client.post(
        "/api/lena/display/sync", json={"id": "kitchen-tab", "after": "x", "phase": "listening"}
    )
    assert response.status == 200
    await hass.async_block_till_done()
    assert hass.states.get(_satellite(hass, kitchen)).state == "listening"


async def test_satellite_announcements(hass: HomeAssistant, hass_client, monkeypatch) -> None:
    """Home Assistant's announce and start conversation go to the display, and wait for it to collect them;
    a display that doesn't collect in time, or was deleted on the way, is an error.
    """
    core, client, kitchen, _ = await _lena(hass, hass_client)
    monkeypatch.setattr(assist_satellite, "asyncio", SimpleNamespace(sleep=AsyncMock()))
    entity = hass.data["entity_components"]["assist_satellite"].get_entity(_satellite(hass, kitchen))

    async def collect_soon() -> None:
        await hass.async_block_till_done()
        await _sync(client, "kitchen-tab")

    hass.async_create_task(collect_soon())
    await entity.async_announce(_said("Dinner's ready"))
    hass.async_create_task(collect_soon())
    await entity.async_start_conversation(
        AssistSatelliteAnnouncement(
            message="",
            media_id="/sounds/doorbell.mp3",
            original_media_id="/sounds/doorbell.mp3",
            tts_token=None,
            media_id_source="url",
            preannounce_media_id="/chime.mp3",
        )
    )

    monkeypatch.setattr(assist_satellite, "COLLECT_SECONDS", 0.01)
    with pytest.raises(HomeAssistantError) as error:
        await entity.async_announce(_said("Anyone?"))
    assert error.value.translation_key == "announcement_not_collected"
    from homeassistant.helpers import device_registry as dr

    entity._device_id = "deleted"
    with pytest.raises(HomeAssistantError) as error:
        await entity.async_announce(_said("Anyone?"))
    assert error.value.translation_key == "display_removed"
    assert dr.async_get(hass).async_get(kitchen) is not None
