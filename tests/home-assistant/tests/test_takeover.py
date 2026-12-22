"""Taking over (takeover.py): what she notices people doing by hand every day, taking it over (or offering
to), doing it, being undone, and handing it back.
"""

from datetime import datetime, timedelta
from typing import Any

from homeassistant.core import Context, HomeAssistant
from homeassistant.helpers import device_registry as dr, llm
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import async_mock_service

from custom_components.lena import brain, briefing, takeover
from custom_components.lena.core import LenaCore
from custom_components.lena.runtime import loaded_core

from .test_lena import OPTIONS, _display, context, ordinary_day, setup

KITCHEN = "light.kitchen"
TASK = f"{KITCHEN}|on:30"
HALF_NINE = 21 * 60 + 30


async def _lena(hass: HomeAssistant, freezer, hass_client: Any = None, **options: Any) -> tuple[LenaCore, datetime]:
    """Lena on a Monday morning (US/Pacific), with the kitchen light off and four weeks of someone turning it
    on at 30% around 9:30 PM on weekdays in her log. Returns her core and the start of today. With
    [hass_client], a display in the Hall too (core.test_display), registered before the clock moves (a
    sign-in can't come before it was made), and the Monday is the next one from an ordinary day on.
    """
    hass.states.async_set(KITCHEN, "off", {"friendly_name": "Kitchen light"})
    if hass_client is None:
        freezer.move_to("2026-11-30 12:00:00")  # a Monday, 4 AM in the tests' time zone
    await setup(hass, dict(OPTIONS, **options))
    core = loaded_core(hass)
    assert core is not None
    if hass_client is not None:
        client = await hass_client()
        core.test_display = dr.async_get(hass).async_get(  # type: ignore[attr-defined]
            await _display(hass, client, "hall-tab", "Hall tablet", "Hall")
        )
        monday = ordinary_day(hass)
        while monday.weekday() != 0:
            monday += timedelta(days=1)
        freezer.move_to(monday.replace(hour=4))
    today = dt_util.start_of_local_day()
    core.takeover.since = (today - timedelta(days=28)).date().isoformat()
    day = today - timedelta(days=28)
    while day < today:
        if day.weekday() < 5:
            minute = HALF_NINE + (day.day % 5) - 2  # a few minutes either way
            core.takeover.log.setdefault(TASK, {})[day.date().isoformat()] = minute
        day += timedelta(days=1)
    return core, today


async def _undo(hass: HomeAssistant, at: datetime) -> None:
    """Someone turns the kitchen light off again at [at], after she turned it on."""
    hass.states.async_set(KITCHEN, "on", {"friendly_name": "Kitchen light", "brightness": 77})
    await hass.async_block_till_done()
    hass.states.async_set(
        KITCHEN, "off", {"friendly_name": "Kitchen light"}, context=Context(user_id="someone"), timestamp=at.timestamp()
    )
    await hass.async_block_till_done()


async def test_takes_over_does_it_and_tells(hass: HomeAssistant, freezer) -> None:
    """Four weeks of the same thing at the same time: she takes it over, tells them once, does it at its time
    (once a day, not when someone already did), and it's on her sensor.
    """
    core, today = await _lena(hass, freezer)
    assert core.takeover.learn() == [TASK]
    await hass.async_block_till_done()
    assert core.takeover.tasks[TASK]["groups"] == {"weekday": HALF_NINE}
    assert hass.states.get("sensor.lena_taken_over").state == "1"
    assert hass.states.get("sensor.lena_taken_over").attributes["turn on Kitchen light at 30%"] == (
        "around 9:30 PM on weekdays"
    )
    # Learned again, nothing new.
    assert core.takeover.learn() == []

    text = core.context()
    assert "## What you take care of in the house" in text
    assert "turn on Kitchen light at 30% around 9:30 PM on weekdays" in text
    assert "haven't told them yet" in text
    core.context(talking=True)  # put to whoever's talking
    assert core.takeover.to_tell() == []

    turned_on = async_mock_service(hass, "light", "turn_on")
    assert await core.takeover.run_due(today.replace(hour=21, minute=29)) == []  # not yet
    assert await core.takeover.run_due(today.replace(hour=21, minute=31)) == [TASK]
    assert turned_on[-1].data == {"entity_id": KITCHEN, "brightness_pct": 30}
    assert await core.takeover.run_due(today.replace(hour=21, minute=40)) == []  # once a day
    freezer.move_to(today.replace(hour=21, minute=45))
    assert "Done today: turn on Kitchen light at 30% at 9:31 PM." in core.context()

    # Tomorrow someone does it by hand first: she leaves it.
    tuesday = today + timedelta(days=1)
    freezer.move_to(tuesday.replace(hour=21, minute=20))
    hass.states.async_set(KITCHEN, "on", {"friendly_name": "Kitchen light", "brightness": 77}, context=Context())
    await hass.async_block_till_done()
    assert await core.takeover.run_due(tuesday.replace(hour=21, minute=31)) == []

    # Wednesday it's already that way: nothing to do. Saturday isn't a weekday.
    wednesday = today + timedelta(days=2)
    assert await core.takeover.run_due(wednesday.replace(hour=21, minute=31)) == []
    assert len(turned_on) == 1
    assert await core.takeover.run_due((today + timedelta(days=5)).replace(hour=21, minute=31)) == []
    await core.takeover._on_minute(today.replace(hour=3))
    await core.takeover._on_night(today.replace(hour=3))


async def test_undone_twice_pauses(hass: HomeAssistant, freezer) -> None:
    """Turned off again soon after she did it, two days running: she pauses it and asks; a yes starts it again."""
    core, today = await _lena(hass, freezer)
    core.takeover.learn()
    async_mock_service(hass, "light", "turn_on")
    for day in (today, today + timedelta(days=1)):
        assert await core.takeover.run_due(day.replace(hour=21, minute=31)) == [TASK]
        await _undo(hass, day.replace(hour=21, minute=50))
    assert core.takeover.tasks[TASK]["paused"] is True
    assert not core.takeover.active(TASK)
    assert "two days running, so you've paused it: turn on Kitchen light at 30%" in core.context()
    assert core.takeover.describe() == {
        "turn on Kitchen light at 30%": "around 9:30 PM on weekdays (paused: undone twice)"
    }
    assert await core.takeover.run_due((today + timedelta(days=2)).replace(hour=21, minute=31)) == []

    api = await llm.async_get_api(hass, "lena", context())
    result = await api.async_call_tool(
        llm.ToolInput(tool_name="taken_over_tasks", tool_args={"action": "start", "name": "kitchen"})
    )
    assert result.data == {"done": True, "started": ["turn on Kitchen light at 30%"]}
    assert core.takeover.active(TASK)


async def test_stopped_and_listed(hass: HomeAssistant, freezer) -> None:
    """Her tool lists what she does, stops one for good, and says when a name matches nothing."""
    core, _ = await _lena(hass, freezer)
    core.takeover.learn()
    assert takeover.tool(core, "list", None)["tasks"] == {
        "turn on Kitchen light at 30%": "around 9:30 PM on weekdays",
        "closing up when everyone leaves (turning off lights and fans left on)": "on",
        "dimming bright lights before bedtime": "on",
        "turning off lights in empty rooms": "on",
        "pausing the heating while a window or door is left open": "on",
        "lights for a film (dimming the room's lights when one starts, and putting them back after)": "on",
    }
    assert takeover.tool(core, "stop", None)["done"] is False
    missing = takeover.tool(core, "stop", "garage")
    assert missing["done"] is False and "garage" in missing["error"]
    assert takeover.tool(core, "stop", "Kitchen Light") == {"done": True, "stopped": ["turn on Kitchen light at 30%"]}
    assert core.takeover.tasks == {} and TASK in core.takeover.stopped
    assert core.context().find("What you take care of") == -1
    # The same habit isn't taken over again.
    core.takeover.log[TASK] = {(dt_util.now().date() - timedelta(days=1)).isoformat(): HALF_NINE}
    assert core.takeover.learn() == []


async def test_asks_first(hass: HomeAssistant, hass_client, freezer) -> None:
    """Asking first: she offers (listening for the answer), doesn't do it until someone says yes."""
    core, today = await _lena(hass, freezer, hass_client, take_over="ask")
    assert core.takeover.learn() == [TASK]
    assert core.takeover.waiting(TASK)
    assert core.takeover.describe() == {
        "turn on Kitchen light at 30%": "around 9:30 PM on weekdays (offered, waiting for a yes)"
    }
    turned_on = async_mock_service(hass, "light", "turn_on")
    assert await core.takeover.run_due(today.replace(hour=21, minute=31)) == []
    assert "could do them for them: turn on Kitchen light at 30%" in core.context()

    device = core.test_display  # type: ignore[attr-defined]
    plan = core.briefings._plan(core, device, dt_util.now(), busy=False, ahead=True)
    assert plan is not None and plan.kind == "took_over" and plan.listen

    async def unwritten(prompt: str, **kwargs: Any) -> None:
        return None

    core.in_her_words = unwritten  # type: ignore[method-assign]
    assert (await plan.write()).endswith("Want me to just do that for you from now on?")
    plan.mark()
    assert core.takeover.to_offer() == []

    assert takeover.tool(core, "start", "kitchen")["done"] is True
    assert await core.takeover.run_due(today.replace(hour=21, minute=31)) == [TASK]
    assert len(turned_on) == 1


async def test_tells_when_speaking_first(hass: HomeAssistant, hass_client, freezer) -> None:
    """Just doing it: the next display to see someone tells them, once."""
    core, _ = await _lena(hass, freezer, hass_client)
    core.takeover.learn()
    device = core.test_display  # type: ignore[attr-defined]

    async def unwritten(prompt: str, **kwargs: Any) -> None:
        return None

    core.in_her_words = unwritten  # type: ignore[method-assign]
    said, _ = await core.briefings.something_to_say(core, device)
    assert said == (
        "I noticed you always turn on Kitchen light at 30% around 9:30 PM on weekdays, so I've started doing it for "
        "you. Tell me if you'd rather I didn't."
    )
    assert core.takeover.to_tell() == []


async def test_what_she_watches(hass: HomeAssistant, freezer) -> None:
    """Only what people do counts: not automations, not her, not locks, doors or the never-touch list, and not
    coming back from unavailable.
    """
    hass.states.async_set("lock.front", "locked", {"friendly_name": "Front door"})
    hass.states.async_set("cover.garage", "closed", {"device_class": "garage"})
    hass.states.async_set("switch.heater", "off")
    hass.states.async_set("fan.bedroom", "unavailable")
    core, _ = await _lena(hass, freezer, never_touch=["switch.heater"])
    core.takeover.log.clear()
    automation = Context(parent_id="automation")
    hass.states.async_set(KITCHEN, "on", {"brightness": 128}, context=automation)
    hass.states.async_set("lock.front", "unlocked", context=Context())
    hass.states.async_set("cover.garage", "open", {"device_class": "garage"}, context=Context())
    hass.states.async_set("switch.heater", "on", context=Context())
    hass.states.async_set("fan.bedroom", "on", context=Context())
    hass.states.async_set("switch.new", "on", context=Context())  # no old state
    await hass.async_block_till_done()
    assert core.takeover.log == {}

    hass.states.async_set(KITCHEN, "off", context=Context())
    hass.states.async_set(KITCHEN, "on", {"brightness": 26}, context=Context())
    hass.states.async_set(KITCHEN, "on", {"brightness": 28, "color_temp_kelvin": 3000}, context=Context())  # same step
    await hass.async_block_till_done()
    assert set(core.takeover.log) == {f"{KITCHEN}|off", f"{KITCHEN}|on:10"}


async def test_not_watching_long_enough_or_nobody_home(hass: HomeAssistant, freezer) -> None:
    """Under three weeks of watching, nothing's taken over; with nobody home she leaves it; something that
    refuses is tried again tomorrow.
    """
    core, today = await _lena(hass, freezer)
    core.takeover.since = (today - timedelta(days=10)).date().isoformat()
    assert core.takeover.learn() == []
    core.takeover.since = (today - timedelta(days=28)).date().isoformat()
    assert core.takeover.learn() == [TASK]
    # A clashing habit (the same light at 40%) isn't a second task.
    core.takeover.log[f"{KITCHEN}|on:40"] = dict(core.takeover.log[TASK])
    assert core.takeover.learn() == []

    hass.states.async_set("person.alex", "not_home")
    hass.states.async_set("person.sam", "not_home")
    assert await core.takeover.run_due(today.replace(hour=21, minute=31)) == []
    hass.states.async_set("person.alex", "home")
    # No light service: it fails, and she'll try again another day.
    assert await core.takeover.run_due(today.replace(hour=21, minute=32)) == []
    assert TASK in core.takeover.tasks


async def test_off(hass: HomeAssistant, freezer) -> None:
    """Switched off: she watches nothing, offers nothing and has no tool for it."""
    core, _ = await _lena(hass, freezer, take_over="off")
    core.takeover.learn()
    assert core.takeover.context(True, dt_util.now()) == ""
    api = await llm.async_get_api(hass, "lena", context())
    assert "taken_over_tasks" not in {t.name for t in api.tools}


async def test_does_covers_thermostats_and_switches(hass: HomeAssistant, freezer) -> None:
    """Each kind of thing is done the way it should be, and left alone when it's already that way."""
    core, today = await _lena(hass, freezer)
    hass.states.async_set("climate.hall", "heat", {"temperature": 21.0, "friendly_name": "Hall"})
    hass.states.async_set("cover.blinds", "open", {"friendly_name": "Blinds"})
    hass.states.async_set("switch.kettle", "off", {"friendly_name": "Kettle"})
    hass.states.async_set("climate.attic", "unavailable")
    groups = {"weekday": HALF_NINE}
    for key in ("climate.hall|temp:19", "climate.hall|mode:off", "cover.blinds|closed", "switch.kettle|on"):
        entity_id, action = key.split("|")
        core.takeover.tasks[key] = {"entity_id": entity_id, "action": action, "groups": groups, "told": True}
    core.takeover.tasks["climate.attic|mode:heat"] = {
        "entity_id": "climate.attic",
        "action": "mode:heat",
        "groups": groups,
        "told": True,
    }
    calls = {
        name: async_mock_service(hass, domain, name)
        for domain, name in (
            ("climate", "set_temperature"),
            ("climate", "set_hvac_mode"),
            ("cover", "close_cover"),
            ("switch", "turn_on"),
        )
    }
    done = await core.takeover.run_due(today.replace(hour=21, minute=31))
    assert set(done) == {"climate.hall|temp:19", "climate.hall|mode:off", "cover.blinds|closed", "switch.kettle|on"}
    assert calls["set_temperature"][0].data == {"entity_id": "climate.hall", "temperature": 19.0}
    assert calls["set_hvac_mode"][0].data == {"entity_id": "climate.hall", "hvac_mode": "off"}
    assert core.takeover.words("climate.hall|temp:19") == "set Hall to 19°C"

    # Already that way: nothing to do.
    for key in list(core.takeover.looked):
        core.takeover.looked.pop(key)
    elsewhere = Context(parent_id="automation")  # not logged as someone doing it
    hass.states.async_set("climate.hall", "off", {"temperature": 19.0}, context=elsewhere)
    hass.states.async_set("cover.blinds", "closed", context=elsewhere)
    hass.states.async_set("switch.kettle", "on", context=elsewhere)
    assert await core.takeover.run_due(today.replace(hour=21, minute=33)) == []


def test_adjustments() -> None:
    """What counts as an adjustment she could repeat, and how she says it."""
    on = {"state": "on", "attributes": {}}
    off = {"state": "off", "attributes": {}}
    assert brain.adjustment("switch", off, on) == ["on"]
    assert brain.adjustment("switch", on, on) == []
    assert brain.adjustment("light", off, {"state": "on", "attributes": {"brightness": 255}}) == ["on:100"]
    assert brain.adjustment("light", off, on) == ["on"]
    assert brain.adjustment("cover", {"state": "open"}, {"state": "closing"}) == []
    assert brain.adjustment("cover", {"state": "closing"}, {"state": "closed"}) == ["closed"]
    assert brain.adjustment(
        "climate",
        {"state": "heat", "attributes": {"temperature": 21}},
        {"state": "heat", "attributes": {"temperature": 19.4}},
    ) == ["temp:19.5"]
    assert brain.adjustment("climate", {"state": "heat"}, {"state": "off", "attributes": {"temperature": 19}}) == [
        "mode:off"
    ]
    assert brain.task_words("Blinds", "cover", "open") == "open Blinds"
    assert brain.task_words("Blinds", "cover", "closed") == "close Blinds"
    assert brain.task_words("Hall", "climate", "mode:heat") == "set Hall to heat"
    assert brain.task_words("Fan", "fan", "off") == "turn off Fan"
    assert brain.task_when({"weekday": 600, "weekend": 600}) == "around 10:00 AM every day"
    assert brain.task_when({"weekday": 600, "weekend": 660}) == (
        "around 10:00 AM on weekdays; around 11:00 AM on weekends"
    )
    assert brain.taken_over_text([], [], [], []) == ""


def test_learn_habit() -> None:
    """Steady means most days at nearly the same time; scattered times or too few days aren't."""
    start = datetime(2026, 11, 2).date()  # a Monday
    days = [start + timedelta(days=i) for i in range(28)]
    steady = {d: HALF_NINE if d.weekday() < 5 else None for d in days}
    assert brain.learn_habit(steady) == {"weekday": HALF_NINE}
    scattered = {d: HALF_NINE + (i * 37) % 180 if d.weekday() < 5 else None for i, d in enumerate(days)}
    assert brain.learn_habit(scattered) == {}
    some = {d: HALF_NINE if d.weekday() < 5 and i % 2 else None for i, d in enumerate(days)}
    assert brain.learn_habit(some) == {}
    assert not brain.task_due({"weekend": HALF_NINE}, datetime(2026, 11, 30, 21, 31))


async def test_writes_in_her_words(hass: HomeAssistant, freezer) -> None:
    """Her lines for it are hers when something can write them."""
    core, _ = await _lena(hass, freezer)
    core.takeover.learn()

    async def written(prompt: str, **kwargs: Any) -> str:
        return "I've got the kitchen light now."

    core.in_her_words = written  # type: ignore[method-assign]
    assert await briefing.took_over(core, [TASK]) == "I've got the kitchen light now."
    assert await briefing.took_over(core, [TASK], offer=True) == "I've got the kitchen light now."
