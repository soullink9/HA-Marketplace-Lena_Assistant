"""Several displays in one room (rooms.py): one of them does the talking, a tablet before a TV, then the one used
last.
"""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import async_fire_time_changed

from custom_components.lena import rooms
from custom_components.lena.const import DOMAIN
from custom_components.lena.core import LenaCore
from custom_components.lena.runtime import loaded_core

from .test_display_settings import sensor
from .test_lena import OPTIONS, _display, ordinary_day, setup


class Kitchen:
    """A kitchen with two tablets and a TV, and a tablet in the hall."""

    def __init__(self, hass: HomeAssistant, core: LenaCore, client: Any, devices: dict[str, dr.DeviceEntry]) -> None:
        self.hass, self.core, self.client, self.devices = hass, core, client, devices

    async def sync(self, name: str, **says: Any) -> list[dict[str, Any]]:
        """A display syncs, as the app does; returns what it was asked to do."""
        body = {"id": name, "wall": True, "tv": name == "tv", **says}
        response = await self.client.post("/api/lena/display/sync", json=body)
        assert response.status == 200
        commands: list[dict[str, Any]] = (await response.json())["commands"]
        return commands

    def gone(self, *names: str) -> None:
        """These haven't been heard from for a while."""
        for name in names:
            self.core.hub.reported[self.devices[name].id].seen -= rooms.ON_SECONDS + 1

    def waiting(self) -> list[tuple[str, str]]:
        """What's queued, and for which display."""
        names = {device.id: name for name, device in self.devices.items()}
        return [(names[c.device_id], c.type) for c in self.core.hub._queue if not c.collected.is_set()]

    async def do(self, action: str, answer: bool = True, **data: Any) -> Any:
        """One of her actions."""
        return await self.hass.services.async_call(DOMAIN, action, data, blocking=True, return_response=answer)


async def _kitchen(hass: HomeAssistant, hass_client: Callable[[], Awaitable[Any]], **options: Any) -> Kitchen:
    await setup(hass, options=dict(OPTIONS, **options))
    client = await hass_client()
    core = loaded_core(hass)
    assert core is not None
    devices = {}
    for name, room in {"tv": "Kitchen", "one": "Kitchen", "two": "Kitchen", "hall": "Hall"}.items():
        device = dr.async_get(hass).async_get(await _display(hass, client, name, f"The {name}", room))
        assert device is not None
        devices[name] = device
    there = Kitchen(hass, core, client, devices)
    # The TV was used last, and the second tablet after the first.
    for name, used in {"tv": 1, "one": 500, "two": 60, "hall": None}.items():
        await there.sync(name, used=used)
    return there


async def test_who_does_the_talking(hass: HomeAssistant, hass_client) -> None:
    """A tablet before a TV however lately that was used, then the one used last, and only one that's on."""
    there = await _kitchen(hass, hass_client)

    def first() -> str:
        order = rooms.in_turn(there.core, rooms.together(there.core, there.devices["tv"]))
        return next(name for name, device in there.devices.items() if device.id == order[0].id)

    assert first() == "two"
    await there.sync("one", used=2)
    assert first() == "one"
    await there.sync("one")  # its app started again, and nobody has touched it since
    assert first() == "one"
    there.gone("one")
    assert first() == "two"
    there.gone("two")
    assert first() == "tv"
    # A phone is with someone, not in a room.
    await there.sync("one", wall=False)
    assert rooms.together(there.core, there.devices["one"]) == [there.devices["one"]]


async def test_an_announcement_for_a_room(hass: HomeAssistant, hass_client) -> None:
    """Said on one display in each room, and on all of the ones chosen by name."""
    there = await _kitchen(hass, hass_client)
    await there.do("announce", answer=False, message="Dinner", room="kitchen")
    assert there.waiting() == [("two", "announce")]
    assert [c["message"] for c in await there.sync("two")] == ["Dinner"]
    await there.do("announce", answer=False, message="Dinner")
    assert sorted(there.waiting()) == [("hall", "announce"), ("two", "announce")]
    there.core.hub._queue.clear()
    both = [there.devices["one"].id, there.devices["tv"].id]
    await there.do("announce", answer=False, message="Dinner", device_id=both)
    assert sorted(there.waiting()) == [("one", "announce"), ("tv", "announce")]


async def test_passed_on(hass: HomeAssistant, hass_client) -> None:
    """A display that doesn't take it in time has it passed on, down to the TV; with none on, it stays put."""
    there = await _kitchen(hass, hass_client)

    async def wait() -> None:
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=rooms.PASS_ON_SECONDS + 1))
        await hass.async_block_till_done()

    await there.do("announce", answer=False, message="Dinner", room="kitchen")
    there.gone("two")
    await wait()
    assert there.waiting() == [("one", "announce")]
    there.gone("one")
    await wait()
    assert there.waiting() == [("tv", "announce")]
    assert len(await there.sync("tv")) == 1
    await wait()
    assert there.waiting() == []

    there.gone("tv")
    await there.do("set_alarm", time="07:30", room="kitchen")
    before = there.waiting()
    assert [kind for _, kind in before] == ["alarm"]
    await wait()
    assert there.waiting() == before
    # Taken in time: nothing to pass on.
    there.core.hub._queue.clear()
    await there.sync("one")
    await there.do("announce", answer=False, message="Dinner", room="kitchen")
    assert len(await there.sync("one")) == 1
    await wait()
    assert there.waiting() == []
    # Nor after Lena is unloaded.
    await there.do("announce", answer=False, message="Dinner", room="kitchen")
    assert await hass.config_entries.async_unload(there.core.entry.entry_id)
    assert not there.core.hub._later


async def test_alarms_and_timers_for_a_room(hass: HomeAssistant, hass_client) -> None:
    """They ring on one display, and can be heard about and cancelled from the other one."""
    there = await _kitchen(hass, hass_client)
    assert (await there.do("set_alarm", time="07:30", room="kitchen"))["on"] == "The two"
    assert (await there.do("set_reminder", message="Flip it", in_seconds=600, room="kitchen"))["on"] == "The two"
    assert (await there.do("set_timer", seconds=60, room="kitchen"))["on"] == "The two"
    await hass.async_block_till_done()
    assert {name for name, _ in there.waiting()} == {"two"}
    # Asked on a display itself: there.
    tv = there.devices["tv"].id
    assert (await there.do("set_alarm", time="08:00", device_id=tv))["on"] == "The tv"
    assert "every weekday" in (await there.do("set_alarm", time="08:00", repeat="weekdays", device_id=tv))["set"]

    soon = int((dt_util.utcnow() + timedelta(hours=2)).timestamp() * 1000)
    await there.sync("two", countdowns=[{"kind": "alarm", "label": "school", "at": soon}])
    there.core.hub._queue.clear()
    assert "school" in " ".join((await there.do("list_timers", device_id=tv))["set"])
    assert (await there.do("cancel_timer", kind="alarm", device_id=tv))["cancelled"]
    assert ("two", "cancel") in there.waiting()
    assert "hall" not in {name for name, _ in there.waiting()}


async def test_her_name(hass: HomeAssistant, hass_client) -> None:
    """The TV hears it best, and a tablet beside it answers."""
    there = await _kitchen(hass, hass_client)

    async def heard(name: str, level: float) -> bool:
        body = {"id": name, "level": level, "score": 0.9}
        reply = await there.client.post("/api/lena/display/wake", json=body)
        answers: bool = (await reply.json())["answer"]
        return answers

    assert await asyncio.gather(heard("tv", 25), heard("one", 12), heard("two", 9)) == [False, True, False]


async def test_speaking_first(hass: HomeAssistant, hass_client, freezer) -> None:
    """Every display in the room sees someone walk in: one speaks, and what it said isn't said again on another."""
    there = await _kitchen(hass, hass_client, display_speak_first="every")
    core = there.core
    motion = sensor(hass, "kitchen_motion", "Kitchen")
    day = ordinary_day(hass)

    async def walks_in() -> dict[str, str]:
        for state in ("off", "on"):
            hass.states.async_set(motion, state, {"device_class": "motion"})
        asked = [core.briefings.something_to_say(core, there.devices[n], motion, True) for n in ("tv", "one", "two")]
        said = zip(("tv", "one", "two"), await asyncio.gather(*asked), strict=True)
        return {name: text for name, (text, _) in said if text}

    def later(**time: float) -> None:
        freezer.move_to(day + timedelta(**time))
        for name in ("tv", "one", "two"):
            core.hub.reported[there.devices[name].id].seen = dt_util.utcnow().timestamp()

    later(hours=7)
    assert list(await walks_in()) == ["two"]
    # Within the half hour nobody else in the room starts about something else.
    core.feelings.moment, core.feelings.moment_reason = "Worried", "the fridge is open"
    core.feelings.moment_since = dt_util.now()
    later(hours=7, minutes=5)
    assert await walks_in() == {}
    # After it, the worry is said once, on the TV when the tablets are off, and that counts for the tablets too.
    later(hours=7, minutes=40)
    there.gone("one", "two")
    assert list(await walks_in()) == ["tv"]
    later(hours=8, minutes=20)
    assert await walks_in() == {}


async def test_once_for_the_home(hass: HomeAssistant, hass_client, freezer) -> None:
    """The briefing and a worry are said in the first room someone walks into, and not again in the next one. Someone who
    was out then, and is home alone now, still hears them.
    """
    there = await _kitchen(hass, hass_client, display_speak_first="every")
    core = there.core
    day = ordinary_day(hass)

    async def home(**people: bool) -> None:
        for name, is_home in people.items():
            hass.states.async_set(f"person.{name}", "home" if is_home else "not_home", {"friendly_name": name.title()})
        await hass.async_block_till_done()
        core.welcomes.clear()

    async def walks_into(name: str, room: str, worried: bool = True, **time: float) -> str:
        freezer.move_to(day + timedelta(**time))
        core.hub.reported[there.devices[name].id].seen = dt_util.utcnow().timestamp()
        motion = sensor(hass, f"{room.lower()}_motion", room)
        for state in ("off", "on"):
            hass.states.async_set(motion, state, {"device_class": "motion"})
        await hass.async_block_till_done()
        # The same worry all along (no sensor here is behind it, so her feelings would drop it), or none.
        core.feelings.moment, core.feelings.moment_reason = ("Worried", "the fridge is open") if worried else (None, "")
        core.feelings.moment_since = dt_util.as_local(day + timedelta(hours=7, minutes=2)) if worried else None
        return (await core.briefings.something_to_say(core, there.devices[name], motion, True))[0]

    await home(alex=True, sam=False)
    assert "Good morning" in await walks_into("two", "Kitchen", worried=False, hours=7)
    assert await walks_into("hall", "Hall", worried=False, hours=7, minutes=2) == ""
    assert "the fridge is open" in await walks_into("hall", "Hall", hours=7, minutes=3)
    assert await walks_into("two", "Kitchen", hours=7, minutes=40) == ""
    # Sam's home too: nobody can tell which of them walks in, so nothing is said again.
    await home(sam=True)
    assert await walks_into("two", "Kitchen", hours=8, minutes=20) == ""
    # Alex has left. Sam, who was out for both, hears each once.
    await home(alex=False)
    assert "the fridge is open" in await walks_into("two", "Kitchen", hours=9)
    assert "Good morning" in await walks_into("hall", "Hall", hours=9, minutes=1)
    assert await walks_into("two", "Kitchen", hours=9, minutes=40) == ""
    # And that doesn't start it over for Alex, also after a restart.
    await home(alex=True, sam=False)
    assert await walks_into("hall", "Hall", hours=10, minutes=20) == ""
    await core.briefings._store.async_save({"displays": core.briefings._said, "home": core.briefings._told})
    core.briefings._told = {}
    await core.briefings.async_load()
    assert await walks_into("hall", "Hall", hours=11) == ""
    # The next morning is a new one.
    assert "Good morning" in await walks_into("hall", "Hall", worried=False, days=1, hours=7)


async def test_no_speaking_first_over_someone_talking(hass: HomeAssistant, hass_client, freezer) -> None:
    """While somebody talks to her on one display, or is in a call there, the other one stays quiet."""
    there = await _kitchen(hass, hass_client, display_speak_first="every")
    core, tv = there.core, there.devices["tv"]
    sensor(hass, "kitchen_motion", "Kitchen")
    assert not core.briefings.busy(core, tv)
    await there.sync("one", phase="listening")
    assert core.briefings.busy(core, tv)
    assert not core.briefings.busy(core, there.devices["hall"])
    core.hub.reported[there.devices["one"].id].seen -= 61  # it's gone, and never said it was done
    assert not core.briefings.busy(core, tv)


async def test_a_display_that_does_not_speak_first(hass: HomeAssistant, hass_client) -> None:
    """Only displays that speak first count for it: where it's just the TV, as before, the TV speaks."""
    there = await _kitchen(hass, hass_client, display_own={"tv": {"speak_sensor": "binary_sensor.kitchen"}})
    assert there.core.briefings._talks_here(there.core, there.devices["tv"])
