"""Speaking first (briefing.py): each reason she speaks up as someone comes in, in her words or plainly when
nothing can write them, and the display's briefing address.
"""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any
from unittest.mock import patch

from homeassistant.core import HomeAssistant, SupportsResponse
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import async_fire_time_changed, async_mock_service

from custom_components.lena import brain, briefing, seeing
from custom_components.lena.core import LenaCore
from custom_components.lena.runtime import loaded_core

from .test_lena import OPTIONS, _display, ordinary_day, setup


async def _lena(
    hass: HomeAssistant, hass_client: Callable[[], Awaitable[Any]], room: str = "Hall", **options: object
) -> tuple[LenaCore, dr.DeviceEntry, Any]:
    """Lena who brings up everything, and one display in [room]."""
    await setup(hass, options=dict(OPTIONS, brings_up="everything", **options))
    client = await hass_client()
    device = dr.async_get(hass).async_get(await _display(hass, client, "hall-tab", "Hall tablet", room))
    core = loaded_core(hass)
    assert core is not None and device is not None
    return core, device, client


def _written(core: LenaCore, words: str | None) -> list[str]:
    """Her writing (in_her_words) answers [words] (None: nothing could write it); returns the prompts asked."""
    asked: list[str] = []

    async def write(prompt: str, **kwargs: Any) -> str | None:
        asked.append(prompt)
        return words

    core.in_her_words = write  # type: ignore[method-assign]
    return asked


async def _say(core: LenaCore, device: dr.DeviceEntry) -> str:
    """What she'd say on [device] as someone comes in, without whether she listens after it."""
    text, _ = await core.briefings.something_to_say(core, device)
    return text


async def test_welcome_home(hass: HomeAssistant, hass_client, freezer) -> None:
    """Someone back after a while is welcomed in the room they walked into, once."""
    core, device, _ = await _lena(hass, hass_client)
    freezer.move_to(ordinary_day(hass) + timedelta(hours=14))
    asked = _written(core, None)
    core.welcomes["Alex"] = dt_util.now()
    assert await _say(core, device) == "Welcome home, Alex."
    assert "walked into the Hall" in asked[0]
    assert core.welcomes == {}
    log = core.presence["spoken"]["log"]
    assert log[0]["kind"] == "welcome" and log[0]["display"] == "Hall tablet"


async def test_heading_out(hass: HomeAssistant, hass_client, freezer) -> None:
    """By the door on a wet morning, after the briefing: what to take, once a day."""
    core, device, _ = await _lena(hass, hass_client)
    area = device.area_id
    hass.config_entries.async_update_entry(core.entry, options=dict(core.entry.options, entrances=[area]))
    await hass.async_block_till_done()
    core = loaded_core(hass)
    assert core is not None
    async_mock_service(
        hass,
        "weather",
        "get_forecasts",
        response={"weather.home": {"forecast": [{"condition": "rainy", "precipitation_probability": 80}]}},
        supports_response=SupportsResponse.ONLY,
    )
    day = ordinary_day(hass)
    freezer.move_to(day + timedelta(hours=7))
    _written(core, None)
    core.briefings._tell("morning", day.date().isoformat())
    assert await _say(core, device) == "Take an umbrella: it's rainy today."
    freezer.move_to(day + timedelta(hours=8))
    assert await _say(core, device) == ""  # once a day
    # A dry day: nothing to take, and nothing said.
    assert await briefing.heading_out(core) != ""
    async_mock_service(
        hass,
        "weather",
        "get_forecasts",
        response={"weather.home": {"forecast": [{"condition": "sunny", "precipitation_probability": 10}]}},
        supports_response=SupportsResponse.ONLY,
    )
    assert await briefing.heading_out(core) == ""


async def test_follow_up_listens(hass: HomeAssistant, hass_client, freezer) -> None:
    """A due follow-up for the one person home is asked through the display's announcement, listening."""
    core, device, _ = await _lena(hass, hass_client, follow_up_listen=True)
    freezer.move_to(ordinary_day(hass) + timedelta(hours=15))
    hass.states.async_set("person.sam", "not_home", {"friendly_name": "Sam"})
    today = dt_util.now().date().isoformat()
    core.memory.append({"uid": "1", "summary": "The vet is today.", "follow_up": today, "by": "Alex"})
    asked = _written(core, None)
    assert await _say(core, device) == ""  # said through the announcement
    assert "«The vet is today.» It's time to ask Alex how it went." in asked[0]
    commands, _ = core.hub.collect(device.id, 0, None)
    assert commands[-1]["message"] == "You told me: The vet is today. How did it go?"
    assert commands[-1]["listen"] is True
    assert core.memory[0]["asked"]
    # The app listens itself: told so in the answer, without a second message that could come late.
    core.memory.append({"uid": "2", "summary": "Sam's test.", "follow_up": today, "by": "Alex"})
    core.briefings._said.clear()
    text, listen = await core.briefings.something_to_say(core, device, listens=True)
    assert "Sam's test." in text and listen
    # Nobody home: no one to ask.
    hass.states.async_set("person.alex", "not_home", {"friendly_name": "Alex"})
    assert briefing.follow_up_for(core, dt_util.now()) is None


async def test_routine_late(hass: HomeAssistant, hass_client, freezer) -> None:
    """A habit that hasn't happened yet today is mentioned lightly."""
    core, device, _ = await _lena(hass, hass_client)
    freezer.move_to(ordinary_day(hass) + timedelta(hours=15))
    groups = {
        "weekday": {"usual": 14 * 60, "spread": 5, "days": 10},
        "weekend": {"usual": 14 * 60, "spread": 5, "days": 4},
    }
    mentioned: list[str] = []
    core.routines.to_mention = lambda now: ("sensor.coffee", "Coffee", groups)  # type: ignore[method-assign]
    core.routines.mention = mentioned.append  # type: ignore[method-assign]
    _written(core, "Coffee's late today, isn't it?")
    assert await _say(core, device) == "Coffee's late today, isn't it?"
    assert mentioned == ["sensor.coffee"]


async def test_celebration_season_and_upkeep(hass: HomeAssistant, hass_client, freezer) -> None:
    """On Christmas afternoon she greets the day; on the solstice remarks on it; then the batteries."""
    await hass.config.async_set_time_zone("America/New_York")
    core, device, _ = await _lena(hass, hass_client, celebrate_with="scene.party")
    turned_on = async_mock_service(hass, "homeassistant", "turn_on")
    _written(core, None)
    freezer.move_to("2026-12-25 19:00:00+00:00")  # 2 PM in New York
    await core.around.async_refresh_special()
    assert await _say(core, device) == "Happy Christmas Day!"
    await hass.async_block_till_done()
    assert turned_on
    freezer.move_to("2026-12-21 19:00:00+00:00")
    await core.around.async_refresh_special()
    core.briefings._said.clear()
    assert await _say(core, device) == ("Today: The shortest day of the year (the winter solstice).")
    freezer.move_to("2026-12-22 19:00:00+00:00")
    core.briefings._said.clear()
    hass.states.async_set(
        "sensor.alarm_battery", "4", {"device_class": "battery", "unit_of_measurement": "%", "friendly_name": "Alarm"}
    )
    assert await _say(core, device) == "Running low: Alarm battery 4%."
    core.briefings._said.clear()
    assert await _say(core, device) == ""  # mentioned this week


async def test_morning_briefing_facts(hass: HomeAssistant, hass_client, freezer) -> None:
    """The morning briefing's facts: the room, the forecast service, today's forecast, the calendar (timed and
    all day), trash, special days and a worry.
    """
    core, device, _ = await _lena(hass, hass_client)
    freezer.move_to(ordinary_day(hass) + timedelta(hours=7))
    hass.states.async_set("weather.home", "partlycloudy", {"temperature": 41, "temperature_unit": "°F"})
    hass.states.async_set("calendar.family", "off")
    hass.states.async_set("sensor.recycling", "Tonight", {"friendly_name": "Recycling", "unit_of_measurement": "bins"})
    async_mock_service(
        hass,
        "weather",
        "get_forecasts",
        response={
            "weather.home": {
                "forecast": [
                    {"temperature": 50, "templow": 38, "precipitation_probability": 20, "condition": "partlycloudy"}
                ]
            }
        },
        supports_response=SupportsResponse.ONLY,
    )
    at_six = (dt_util.start_of_local_day() + timedelta(hours=6)).isoformat()
    at_three = (dt_util.start_of_local_day() + timedelta(hours=15)).isoformat()
    async_mock_service(
        hass,
        "calendar",
        "get_events",
        response={
            "calendar.family": {
                "events": [
                    {"start": at_three, "summary": "Dentist"},
                    {"start": at_six, "summary": "Night shift"},
                    {"start": dt_util.now().date().isoformat(), "summary": "Bin day"},
                    "junk",
                ]
            }
        },
        supports_response=SupportsResponse.ONLY,
    )
    core.feelings.moment, core.feelings.moment_reason = "Worried", "The garage is open."
    lines = await briefing.facts(core, device)
    text = "\n".join(lines)
    assert "They just came into the Hall." in text
    assert "Forecast service says: partlycloudy, 41°F." in text
    assert "Today's forecast: high 50, low 38, 20% chance of rain, partlycloudy." in text
    assert "On the calendar today: «all day: Bin day»; «since 6:00 AM Night shift»; «3:00 PM Dentist»." in text
    assert "«Recycling: Tonight bins»." in text
    assert "Needs attention: «The garage is open.»." in text
    written = _written(core, "Morning! Dentist at three.")
    assert await briefing.morning_briefing(core, device) == "Morning! Dentist at three."
    assert "Greet them and give a short spoken briefing" in written[0]
    assert "trash or recycling only if it's due" in written[0]
    # Said plainly when her model doesn't answer.
    _written(core, None)
    assert await briefing.morning_briefing(core, device) == (
        "Good morning. It's 41 degrees outside. The forecast for today is partly cloudy, with a high of 50 and a low "
        "of 38. On the calendar today: Bin day, Night shift since 6:00 AM and Dentist at 3:00 PM. Recycling is tonight. Something needs "
        "attention: The garage is open."
    )


async def test_plain_briefing_weather_station(hass: HomeAssistant, hass_client, freezer) -> None:
    """A weather station's sensors, as an Ecowitt WS90 gives them: said plainly it's the temperature alone, and her
    model gets them rounded, without all the rain there ever was. A full calendar is counted, not cut off.
    """
    station = {
        "apparent_temperature": ("Apparent temperature", "30.44", "°F", None, "measurement"),
        "dew_point": ("Dew point", "20.3", "°F", None, "measurement"),
        "precipitation": ("Precipitation", "20.8976377952756", "in", "precipitation", "total_increasing"),
        "pressure": ("Atmospheric pressure", "30.0615230004283", "inHg", "atmospheric_pressure", "measurement"),
        "temperature": ("Temperature", "33.44", "°F", "temperature", "measurement"),
    }
    core, device, _ = await _lena(hass, hass_client, local_weather=[f"sensor.ws90_{key}" for key in station])
    freezer.move_to(ordinary_day(hass) + timedelta(hours=7))
    for key, (name, value, unit, kind, counts) in station.items():
        about = {"unit_of_measurement": unit, "state_class": counts} | ({"device_class": kind} if kind else {})
        hass.states.async_set(f"sensor.ws90_{key}", value, {"friendly_name": f"Ecowitt WS90 {name}", **about})
    hass.states.async_set("calendar.family", "off")
    events = [{"start": dt_util.now().date().isoformat(), "summary": f"Errand {n}"} for n in range(1, 6)]
    async_mock_service(
        hass,
        "calendar",
        "get_events",
        response={"calendar.family": {"events": events}},
        supports_response=SupportsResponse.ONLY,
    )
    asked = _written(core, None)
    assert await briefing.morning_briefing(core, device) == (
        "Good morning. It's 33 degrees outside. On the calendar today: Errand 1, Errand 2, Errand 3 and 2 more."
    )
    assert "Ecowitt WS90 Atmospheric pressure 30.06 inHg" in asked[0]
    assert "Ecowitt WS90 Temperature 33.44 °F" in asked[0] and "20.89" not in asked[0]
    # What there's nothing about isn't mentioned, so her model doesn't make it up.
    assert "recycling" not in asked[0] and "special" not in asked[0]


def test_forecast_said_plainly() -> None:
    """Whatever a weather service leaves out, what's said is still a sentence."""
    assert brain.forecast_words({}) == ""
    assert brain.forecast_words({"condition": "sunny"}) == "The forecast for today is sunny."
    assert brain.forecast_words({"temperature": 42.4}) == "Today has a high of 42."
    snow = {"condition": "snowy", "templow": 20, "precipitation_probability": 70}
    assert brain.forecast_words(snow) == (
        "The forecast for today is snow, with a low of 20. There's a 70% chance of snow."
    )


async def test_plain_line_is_written_again(hass: HomeAssistant, hass_client, freezer) -> None:
    """A line written ahead while her model didn't answer is there to be said, and written again on the next look."""
    core, device, _ = await _lena(hass, hass_client)
    freezer.move_to(ordinary_day(hass) + timedelta(hours=7))
    core.writing_agent = lambda: "conversation.lena_writing"  # type: ignore[method-assign]
    core.briefings._said[device.id] = {"asked": dt_util.now().isoformat()}
    _written(core, None)
    core.wordless = True
    await core.briefings._prepare(core)
    plain = core.briefings._ready[device.id]
    assert plain.plain and plain.task.result().startswith("Good morning.")
    asked = _written(core, "Morning, you.")
    core.wordless = False
    await core.briefings._prepare(core)
    await core.briefings._prepare(core)  # hers now: left as it is
    assert core.briefings._ready[device.id].task.result() == "Morning, you." and len(asked) == 1


async def test_briefing_without_calendars_or_forecast(hass: HomeAssistant, hass_client) -> None:
    """No calendars, a weather service without forecasts, a calendar that fails: the briefing goes on."""
    core, device, _ = await _lena(hass, hass_client)
    assert await briefing.todays_events(hass) == []
    assert await briefing.todays_forecast(core) == {}  # no forecast action at all
    hass.states.async_set("calendar.broken", "off")
    assert await briefing.todays_events(hass) == []
    lines = await briefing.facts(core, device)
    assert "Nothing on the calendar today." in lines


async def test_briefing_address(hass: HomeAssistant, hass_client) -> None:
    """The display's briefing address answers registered displays, and refuses anything else."""
    _, _, client = await _lena(hass, hass_client)
    assert (await client.post("/api/lena/display/briefing", json={"id": "nope"})).status == 404
    assert (await client.post("/api/lena/display/briefing", data="not json")).status == 400
    reply = await client.post("/api/lena/display/briefing", json={"id": "hall-tab"})
    assert reply.status == 200 and "text" in await reply.json()


async def test_briefing_address_before_setup(hass: HomeAssistant, hass_client) -> None:
    """Before Lena is loaded, her addresses say so."""
    entry = await setup(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
    client = await hass_client()
    for path in ("/api/lena/display/briefing", "/api/lena/display/sync", "/api/lena/display/wake", "/api/lena/display"):
        assert (await client.post(path, json={"id": "x"})).status == 404
    assert (await client.get("/api/lena/context")).status == 404
    assert (await client.get("/api/lena/media")).status == 404


async def test_written_ahead(hass: HomeAssistant, hass_client, freezer) -> None:
    """What she'd say first is written before anyone comes in, for displays that watch a sensor, and said at
    once; a line about something else, or a stale one, is written again.
    """
    core, device, _ = await _lena(hass, hass_client)
    day = ordinary_day(hass)
    freezer.move_to(day + timedelta(hours=14))
    asked = _written(core, "Welcome back, Alex!")
    core.writes = lambda: True  # type: ignore[method-assign]
    core.welcomes["Alex"] = dt_util.now()
    core.briefings.prepare_soon(core)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert asked == []  # this display never asked: nothing written ahead for it
    core.briefings._said[device.id] = {"asked": dt_util.now().isoformat()}
    core._write_ahead()
    core.briefings.prepare_soon(core)  # while writing: looks again when done
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(asked) == 1 and "walked into the Hall" in asked[0]
    assert await _say(core, device) == "Welcome back, Alex!"
    assert len(asked) == 1  # said the line written ahead
    # A routine running late, written ahead, but it goes stale with the clock: written again.
    groups = {
        "weekday": {"usual": 14 * 60, "spread": 5, "days": 10},
        "weekend": {"usual": 14 * 60, "spread": 5, "days": 4},
    }
    core.routines.to_mention = lambda now: ("sensor.coffee", "Coffee", groups)  # type: ignore[method-assign]
    core.routines.mention = lambda entity_id: None  # type: ignore[method-assign]
    core.briefings.prepare_soon(core)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(asked) == 2
    core.briefings.prepare_soon(core)  # still fresh: not written again
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(asked) == 2
    freezer.move_to(day + timedelta(hours=15))
    core.briefings._said[device.id]["last"] = None
    assert await _say(core, device) == "Welcome back, Alex!"
    assert len(asked) == 4  # written again, and the next thing written ahead right after
    # Nothing left to say: what was written ahead is dropped.
    await hass.async_block_till_done(wait_background_tasks=True)
    assert device.id in core.briefings._ready  # the next thing, written ahead right after
    core.routines.to_mention = lambda now: None  # type: ignore[method-assign]
    core.briefings.prepare_soon(core)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert device.id not in core.briefings._ready
    # Nothing can write in her words: plain lines need no writing ahead.
    core.writes = lambda: False  # type: ignore[method-assign]
    core.briefings._ready[device.id] = briefing.Ready(
        "x", "y", dt_util.now(), hass.async_create_task(asyncio.sleep(0, ""))
    )
    assert core.briefings._ready
    core.briefings.prepare_soon(core)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert core.briefings._ready == {}


async def test_said_while_still_writing(hass: HomeAssistant, hass_client, freezer) -> None:
    """Someone comes in while the line is still being written ahead: she waits for it rather than starting
    over; one that failed is written again; unloading stops the writing.
    """
    core, device, _ = await _lena(hass, hass_client)
    freezer.move_to(ordinary_day(hass) + timedelta(hours=14))
    core.writes = lambda: True  # type: ignore[method-assign]
    core.briefings._said[device.id] = {"asked": dt_util.now().isoformat()}
    go = asyncio.Event()
    asked: list[str] = []

    async def write(prompt: str, **kwargs: Any) -> str | None:
        asked.append(prompt)
        await go.wait()
        return "Hi, Alex."

    core.in_her_words = write  # type: ignore[method-assign]
    core.welcomes["Alex"] = dt_util.now()
    core.briefings.prepare_soon(core)
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    assert len(asked) == 1
    saying = hass.async_create_task(_say(core, device))
    await asyncio.sleep(0)
    go.set()
    assert await saying == "Hi, Alex."
    assert len(asked) == 1
    await hass.async_block_till_done(wait_background_tasks=True)

    async def broken() -> str:
        raise RuntimeError

    failed = hass.async_create_task(broken())
    await asyncio.wait([failed])
    plan = briefing.Plan("welcome", "Alex", broken, lambda: None)
    assert not briefing.Ready("welcome", "Alex", dt_util.now(), failed).usable(plan, dt_util.now())
    go.clear()
    core.welcomes["Sam"] = dt_util.now()
    core.briefings.prepare_soon(core)
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    writing = core.briefings._ready[device.id].task
    assert await hass.config_entries.async_unload(core.entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert writing.cancelled()


async def test_says_what_she_said(hass: HomeAssistant, hass_client, freezer) -> None:
    """What she said on a display on her own (speaking first, an announcement) is in her context there for
    a while, so she can say it again.
    """
    core, device, _ = await _lena(hass, hass_client)
    freezer.move_to(ordinary_day(hass) + timedelta(hours=14))
    _written(core, "Welcome home, Alex. The «heating» is on.")
    core.welcomes["Alex"] = dt_util.now()
    assert await _say(core, device) == "Welcome home, Alex. The «heating» is on."
    core.hub.send([device], "announce", {"message": "Dinner's ready", "listen": False, "chime": True})
    core.hub.send([device], "announce", {"message": "", "media": "/doorbell.mp3"})  # a sound: nothing said
    assert "Dinner's ready" not in core.context(device_id=device.id)  # the display hasn't taken it yet
    core.hub.collect(device.id, 0, None)
    core.hub.collect(device.id, 0, None)  # asked again after a lost reply: still said once
    context = core.context(device_id=device.id)
    assert context.count("Dinner's ready") == 1
    assert "## What you just said here on your own" in context
    assert "«Welcome home, Alex. The heating is on.»" in context
    assert "«Dinner's ready»" in context
    assert "What you just said" not in core.context(device_id="another")
    freezer.move_to(dt_util.now() + timedelta(minutes=31))
    assert "What you just said" not in core.context(device_id=device.id)


async def test_one_line_for_displays_that_say_the_same(hass: HomeAssistant, hass_client, freezer) -> None:
    """Displays that would say the same thing share one line written ahead; a line that names the room is
    written for each room.
    """
    core, hall, client = await _lena(hass, hass_client)
    kitchen = dr.async_get(hass).async_get(await _display(hass, client, "kitchen-tab", "Kitchen tablet", "Kitchen"))
    hall_too = dr.async_get(hass).async_get(await _display(hass, client, "hall-tv", "Hall TV", "Hall"))
    assert kitchen is not None and hall_too is not None
    freezer.move_to(ordinary_day(hass) + timedelta(hours=14))
    asked = _written(core, "Welcome back, Alex!")
    core.writes = lambda: True  # type: ignore[method-assign]
    for device in (hall, kitchen, hall_too):
        core.briefings._said[device.id] = {"asked": dt_util.now().isoformat()}
    core.welcomes["Alex"] = dt_util.now()
    core.briefings.prepare_soon(core)
    await hass.async_block_till_done(wait_background_tasks=True)
    # A welcome names the room: one for the hall (both its displays), one for the kitchen.
    assert len(asked) == 2
    ready = core.briefings._ready
    assert ready[hall.id].task is ready[hall_too.id].task is not ready[kitchen.id].task
    assert await _say(core, hall_too) == "Welcome back, Alex!"
    assert len(asked) == 2
    # A line that doesn't name the room is one for every display.
    core.briefings._ready.clear()
    core.presence["spoken"]["count"] = 0  # within the day's number
    groups = {
        "weekday": {"usual": 14 * 60, "spread": 5, "days": 10},
        "weekend": {"usual": 14 * 60, "spread": 5, "days": 4},
    }
    core.routines.to_mention = lambda now: ("sensor.coffee", "Coffee", groups)  # type: ignore[method-assign]
    core.briefings.prepare_soon(core)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(asked) == 3
    assert len({id(r.task) for r in core.briefings._ready.values()}) == 1


async def test_holds_off_while_someone_talks(hass: HomeAssistant, hass_client, freezer) -> None:
    """Someone talking to her stops a line being written ahead, so her model answers them first; nothing is
    written ahead until they're done, then it's written again. A line a display is already waiting for is
    kept.
    """
    core, device, _ = await _lena(hass, hass_client)
    freezer.move_to(ordinary_day(hass) + timedelta(hours=14))
    core.writes = lambda: True  # type: ignore[method-assign]
    core.briefings._said[device.id] = {"asked": dt_util.now().isoformat()}
    go = asyncio.Event()
    asked: list[str] = []

    async def write(prompt: str, **kwargs: Any) -> str | None:
        asked.append(prompt)
        await go.wait()
        return "Hi, Alex."

    core.in_her_words = write  # type: ignore[method-assign]
    core.welcomes["Alex"] = dt_util.now()
    core.briefings.prepare_soon(core)
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    writing = core.briefings._ready[device.id].task
    # A display starts listening (it says so in its sync): the line being written is stopped.
    core.hub.report(device.id, [], 40, phase="listening")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert writing.cancelled() and device.id not in core.briefings._ready
    # While it's listening, or within half a minute of a turn, nothing is written ahead.
    core.briefings.prepare_soon(core)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(asked) == 1
    core.hub.reported[device.id].phase = "idle"
    core.briefings.hold(core)  # a turn of her agent
    core.briefings.prepare_soon(core)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(asked) == 1
    # Once they're done, it's written again.
    go.set()
    freezer.tick(timedelta(seconds=briefing.TALK_SECONDS + 1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(asked) == 2 and core.briefings._ready[device.id].task.result() == "Hi, Alex."
    # A line a display is waiting for isn't stopped by someone talking elsewhere.
    go.clear()
    core.briefings._ready.clear()
    core.welcomes["Sam"] = dt_util.now()
    freezer.tick(timedelta(seconds=briefing.TALK_SECONDS + 1))
    core.briefings.prepare_soon(core)
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    saying = hass.async_create_task(_say(core, device))
    await asyncio.sleep(0)
    core.briefings.hold(core)
    go.set()
    assert await saying == "Hi, Alex."
    assert await hass.config_entries.async_unload(core.entry.entry_id)  # stops the look after the talk too


async def test_kept_when_they_have_left(hass: HomeAssistant, hass_client, freezer) -> None:
    """Her line took a while to write and they walked on meanwhile: it isn't said, doesn't count as said, and is
    ready for the next time someone comes in.
    """
    core, device, _ = await _lena(hass, hass_client)
    hass.states.async_set("binary_sensor.hall_motion", "on", {"device_class": "motion"})
    freezer.move_to(ordinary_day(hass) + timedelta(hours=14))
    asked: list[str] = []

    async def slow(prompt: str, **kwargs: Any) -> str | None:
        asked.append(prompt)
        freezer.tick(timedelta(seconds=40))
        return "Welcome home, Alex."

    core.in_her_words = slow  # type: ignore[method-assign]
    core.writes = lambda: True  # type: ignore[method-assign]
    core.welcomes["Alex"] = dt_util.now()
    # The motion sensor still says on, as they do for a minute, but that's too long ago to mean anything.
    assert await core.briefings.something_to_say(core, device, "binary_sensor.hall_motion") == ("", False)
    assert "Alex" in core.welcomes and core.presence["spoken"]["count"] == 0
    assert await core.briefings.something_to_say(core, device, "binary_sensor.hall_motion") == (
        "Welcome home, Alex.",
        False,
    )
    assert len(asked) == 1  # the same line, not written twice
    assert core.welcomes == {}
    # A presence sensor that still sees them: they stayed, so they hear it however long it took.
    hass.states.async_set("binary_sensor.hall_presence", "on", {"device_class": "occupancy"})
    core.briefings._said.clear()
    core.briefings._ready.clear()
    core.welcomes["Sam"] = dt_util.now()
    assert (await core.briefings.something_to_say(core, device, "binary_sensor.hall_presence"))[0]
    # Someone starts talking to her while it's written: not now.
    core.briefings._said.clear()
    core.briefings._ready.clear()
    core.welcomes["Sam"] = dt_util.now()

    async def interrupted(prompt: str, **kwargs: Any) -> str | None:
        core.hub.report(device.id, [], 40, phase="listening")
        return "Hi, Sam."

    core.in_her_words = interrupted  # type: ignore[method-assign]
    assert await _say(core, device) == ""
    assert "Sam" in core.welcomes


async def test_announcements_do_not_wait_for_an_empty_room(hass: HomeAssistant, hass_client) -> None:
    """A wall display that's off gets its timers later, but not an announcement from minutes ago; one that was
    taken back isn't said either.
    """
    core, device, _ = await _lena(hass, hass_client)
    core.hub.report(device.id, [], 40, wall=True)
    (old,) = core.hub.send([device], "announce", {"message": "Dinner's ready"})
    (timer,) = core.hub.send([device], "timer", {"seconds": 60})
    (taken_back,) = core.hub.send([device], "announce", {"message": "Never mind"})
    core.hub.withdraw(taken_back)
    old.at -= 61
    timer.at -= 61
    commands, _ = core.hub.collect(device.id, 0, None)
    assert [c["type"] for c in commands] == ["timer"]


async def _home_with_a_dog(
    hass: HomeAssistant, hass_client, freezer, household: list[str]
) -> tuple[LenaCore, dr.DeviceEntry, dr.DeviceEntry, str]:
    """Morning in a home with a display in the Hall (motion only) and one in the Kitchen, whose camera tells people
    apart. Returns the core, both displays and the camera's person detection.
    """
    registry = er.async_get(hass)
    entry = registry.async_get_or_create(
        "binary_sensor", "unifiprotect", "kitchen_person", suggested_object_id="kitchen_person_detected"
    )
    person = entry.entity_id
    core, hall, client = await _lena(
        hass, hass_client, display_speak_first="every", seeing=[person], household=household
    )
    kitchen = dr.async_get(hass).async_get(await _display(hass, client, "kitchen-tab", "Kitchen tablet", "Kitchen"))
    assert kitchen is not None
    registry.async_update_entity(person, area_id=kitchen.area_id)
    hass.states.async_set(person, "off", {"friendly_name": "Kitchen Person detected"})
    freezer.move_to(ordinary_day(hass) + timedelta(hours=8))
    core.hub.report(kitchen.id, [], 40, wall=True)
    core.briefings._said[kitchen.id] = {"asked": (dt_util.now() - timedelta(days=1)).isoformat()}
    _written(core, "Good morning!")
    return core, hall, kitchen, person


async def test_the_dog_does_not_get_the_morning(hass: HomeAssistant, hass_client, freezer) -> None:
    """Movement in a room that can't tell the dog from a person gets no morning briefing, nor what comes after it: it's
    kept for the display whose camera sees a person. After that, motion is enough there again.
    """
    core, hall, kitchen, person = await _home_with_a_dog(hass, hass_client, freezer, ["Yuki (dog)"])
    core.routines.to_mention = lambda now: ("sensor.coffee", "Coffee", {})  # type: ignore[method-assign]
    assert await _say(core, hall) == ""
    with patch.object(seeing, "CONFIRM_SECONDS", 0):
        assert await _say(core, kitchen) == ""  # the dog in the kitchen
    assert not core.briefings._heard("morning", dt_util.now().date().isoformat())
    # It's written ahead there all the same.
    plan = core.briefings._plan(core, hall, dt_util.now(), busy=False, ahead=True)
    assert plan is not None and plan.kind == "morning"
    # A worry doesn't wait for a camera.
    core.feelings.moment, core.feelings.moment_reason = "Worried", "the leak sensor is on"
    plan = core.briefings._plan(core, hall, dt_util.now(), busy=False)
    assert plan is not None and plan.kind == "worry"
    core.feelings.moment = None

    hass.states.async_set(person, "on", {"friendly_name": "Kitchen Person detected"})
    assert await _say(core, kitchen) == "Good morning!"
    plan = core.briefings._plan(core, hall, dt_util.now(), busy=False)
    assert plan is not None and plan.kind == "routine"


async def test_the_morning_goes_by_motion_without_a_pet_or_a_camera(hass: HomeAssistant, hass_client, freezer) -> None:
    """Without a pet, or without a display that would say it in a room whose camera works, motion is enough."""
    core, hall, kitchen, person = await _home_with_a_dog(hass, hass_client, freezer, ["Yuki (dog)"])

    def kept() -> bool:
        return core.briefings._kept_for_a_camera(core, hall, dt_util.now()) is not None

    assert kept()
    hass.states.async_set(person, "unavailable")
    assert not kept()
    hass.states.async_set(person, "off", {"friendly_name": "Kitchen Person detected"})
    asked = core.briefings._said.pop(kitchen.id)  # never asked: nothing says that it would say it
    assert not kept()
    core.briefings._said[kitchen.id] = asked
    core.hub.reported[kitchen.id].seen -= 3600  # off
    assert not kept()
    # With everyone out it's the dog, whatever the displays do.
    for who in ("person.alex", "person.sam"):
        hass.states.async_set(who, "not_home")
    assert kept()
    assert await _say(core, hall) == ""
    # Unless a child who isn't a person in Home Assistant may be home.
    for household, waits in ((["Yuki (dog)", "Mia (6)"], False), (["Mia (6)"], False), (["Two cats"], True)):
        with patch.object(type(core), "household", household):
            assert kept() is waits


async def test_no_pet_no_waiting(hass: HomeAssistant, hass_client, freezer) -> None:
    """In a home without a pet the hall's motion gets the briefing, as it always did."""
    core, hall, _, _ = await _home_with_a_dog(hass, hass_client, freezer, ["Mia (6)"])
    assert await _say(core, hall) == "Good morning!"


async def _camera_in_the_hall(
    hass: HomeAssistant, hass_client, freezer, household: list[str]
) -> tuple[LenaCore, dr.DeviceEntry]:
    """Morning in a home with a display in the Hall and a camera there that only shows a picture."""
    hass.states.async_set("camera.hall", "idle", {"friendly_name": "Hall"})  # its room by its name
    core, hall, _ = await _lena(
        hass, hass_client, display_speak_first="every", look_cameras=["camera.hall"], household=household
    )
    freezer.move_to(ordinary_day(hass) + timedelta(hours=8))
    _written(core, "Good morning!")
    return core, hall


def _seen(core: LenaCore, *answers: str | Exception) -> list[str]:
    """What her looks see, one after the other; returns the cameras she looked at."""
    looks: list[str] = []
    left = list(answers)

    async def look(name: str, *args: Any) -> dict[str, Any]:
        looks.append(name)
        answer = left.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return {"camera": name, "sees": f"«{answer}»"}

    core.seeing.look = look  # type: ignore[method-assign]
    return looks


DOG = "People: no. Animals: yes."
PERSON = "People: yes. Animals: yes."


async def test_looks_whether_it_is_the_dog(hass: HomeAssistant, hass_client, freezer) -> None:
    """With a camera that can't tell people apart itself she looks, a few times: the dog gets nothing, and someone who
    comes in after it gets the morning.
    """
    core, hall = await _camera_in_the_hall(hass, hass_client, freezer, ["Yuki (dog)"])
    with patch.object(seeing, "PERSON_WAITS", (0, 0, 0, 0, 0)):
        looks = _seen(core, DOG, DOG, DOG, DOG)
        assert await _say(core, hall) == ""
        assert looks == ["Hall"] * 3  # nothing moves there any more, so that's enough
        looks = _seen(core, DOG, DOG, DOG, DOG, DOG)
        area = hall.area_id
        entry = er.async_get(hass).async_get_or_create("binary_sensor", "test", "hall_motion")
        er.async_get(hass).async_update_entity(entry.entity_id, area_id=area)
        hass.states.async_set(entry.entity_id, "on", {"device_class": "motion"})
        assert await _say(core, hall) == ""
        assert len(looks) == 5
        assert not core.briefings._heard("morning", dt_util.now().date().isoformat())
        # Someone comes in after the dog; that the motion sensor is off by then doesn't matter, she just saw them.
        _seen(core, DOG, PERSON)
        hass.states.async_set(entry.entity_id, "off", {"device_class": "motion"})
        freezer.tick(timedelta(minutes=1))
        assert await _say(core, hall) == "Good morning!"


async def test_what_does_not_wait_for_a_look(hass: HomeAssistant, hass_client, freezer) -> None:
    """A welcome home goes by motion, nothing to say means no look, and in a home without a pet she never looks."""
    core, hall = await _camera_in_the_hall(hass, hass_client, freezer, ["Yuki (dog)"])
    looks = _seen(core)
    core.welcomes["Alex"] = dt_util.now()
    assert await _say(core, hall) == "Good morning!"  # what her model wrote for the welcome
    assert core.welcomes == {} and looks == []
    assert await _say(core, hall) == ""  # within the half hour
    assert looks == []
    # Everyone's out: it's the dog, she needn't look.
    freezer.tick(timedelta(hours=1))
    for who in ("person.alex", "person.sam"):
        hass.states.async_set(who, "not_home")
    assert await _say(core, hall) == ""
    assert looks == []
    hass.states.async_set("person.alex", "home")
    core.welcomes.clear()
    with patch.object(type(core), "household", []):
        assert await _say(core, hall) == "Good morning!"
    assert looks == []


async def test_a_look_that_fails(hass: HomeAssistant, hass_client, freezer) -> None:
    """Her model down, or someone talking to her: she says nothing, and it's kept. A server that can't look at pictures
    at all doesn't silence the room: it's one without a camera then.
    """
    core, hall = await _camera_in_the_hall(hass, hass_client, freezer, ["Yuki (dog)"])
    with patch.object(seeing, "PERSON_WAITS", (0, 0)):
        looks = _seen(core, seeing.LookError("down"))
        assert await _say(core, hall) == ""
        assert len(looks) == 1 and core.seeing.can_look(hall.area_id)
        core.briefings._talk_until = dt_util.now() + timedelta(seconds=30)
        looks = _seen(core)
        assert await _say(core, hall) == "" and looks == []
        core.briefings._talk_until = None
        with patch.object(seeing, "PERSON_TOTAL", -1):  # a server that took too long
            assert await _say(core, hall) == "" and looks == []
        _seen(core, seeing.NoEyesError("no vision file"))
        assert await _say(core, hall) == ""
        assert not core.seeing.can_look(hall.area_id)
        assert await _say(core, hall) == "Good morning!"
    # A camera that's gone, or isn't there: nothing to look with.
    core.seeing._blind_until = 0
    assert core.seeing.can_look(hall.area_id)
    hass.states.async_set("camera.hall", "unavailable", {"friendly_name": "Hall"})
    assert not core.seeing.can_look(hall.area_id) and not core.seeing.can_look(None)


async def test_kept_for_a_room_she_can_look_in(hass: HomeAssistant, hass_client, freezer) -> None:
    """A room without a camera keeps the morning for a display where she can look who it is."""
    hass.states.async_set("camera.kitchen", "idle", {"friendly_name": "Kitchen"})
    core, hall, client = await _lena(
        hass,
        hass_client,
        display_speak_first="every",
        look_cameras=["camera.kitchen"],
        household=["Yuki (dog)"],
    )
    kitchen = dr.async_get(hass).async_get(await _display(hass, client, "kitchen-tab", "Kitchen tablet", "Kitchen"))
    assert kitchen is not None
    motion = er.async_get(hass).async_get_or_create("binary_sensor", "test", "kitchen_motion").entity_id
    er.async_get(hass).async_update_entity(motion, area_id=kitchen.area_id)
    hass.states.async_set(motion, "on", {"device_class": "motion"})
    freezer.move_to(ordinary_day(hass) + timedelta(hours=8))
    _written(core, "Good morning!")
    core.hub.report(kitchen.id, [], 40, wall=True)
    core.briefings._said[kitchen.id] = {"asked": dt_util.now().isoformat()}
    looks = _seen(core, PERSON)
    assert await _say(core, hall) == "" and looks == []
    assert await _say(core, kitchen) == "Good morning!"
    assert looks == ["Kitchen"]
