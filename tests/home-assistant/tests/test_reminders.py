"""Reminders that find whoever they're for (reminders.py), and what's sent to a display that's off (abilities.py)."""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any
import uuid

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed, async_mock_service

from custom_components.lena import abilities, reminders
from custom_components.lena.abilities import AbilityError
from custom_components.lena.core import LenaCore
from custom_components.lena.runtime import loaded_core

from .test_lena import OPTIONS, _display, ordinary_day, setup

HOUR = 3600


class House:
    """Lena one afternoon, with a tablet in the Kitchen and one in the Office, each with a presence sensor that sees
    nobody, and a phone for alerts.
    """

    def __init__(self, hass: HomeAssistant, client: Any, freezer: Any, core: LenaCore) -> None:
        """Set up by [_house]."""
        self.hass, self.client, self.freezer, self.core = hass, client, freezer, core
        self.kitchen, self.office = "", ""

    def see(self, room: str, someone: bool) -> None:
        """Whether a room's sensor sees someone."""
        self.hass.states.async_set(f"binary_sensor.{room}", "on" if someone else "off", {"device_class": "occupancy"})

    def on(self, *devices: str, countdowns: list[dict[str, Any]] | None = None) -> None:
        """These displays report in, with what they have."""
        for device_id in devices:
            self.core.hub.report(device_id, countdowns or [], 40, phase="idle", wall=True)
            self.core.reminders.report(device_id, countdowns or [])

    def remind(self, message: str, who: str | None = None) -> dict[str, Any]:
        """Sets a reminder in an hour on the kitchen's tablet, which takes it, and returns it as the tablet has it."""
        abilities.set_reminder(self.core, message, in_seconds=HOUR, device_id=self.kitchen, person=who)
        (sent,) = self.said(self.kitchen)
        return {"kind": "reminder", "label": sent["message"], "at": sent["at"]}

    def said(self, device_id: str) -> list[dict[str, Any]]:
        """What a display collects now."""
        commands, last = self.core.hub.collect(device_id, self.taken.get(device_id, 0), self.core.hub.boot)
        self.taken[device_id] = last
        return commands

    taken: dict[str, int]

    async def ask(self, body: dict[str, Any], what: str = "reminder") -> Any:
        """Posts to one of the displays' views, signed in as of now (the clock was moved)."""
        admin = next(u for u in await self.hass.auth.async_get_users() if u.is_admin and not u.system_generated)
        session = await self.hass.auth.async_create_refresh_token(admin, f"http://localhost/{uuid.uuid4().hex}")
        headers = {"Authorization": f"Bearer {self.hass.auth.async_create_access_token(session)}"}
        return await self.client.post(f"/api/lena/display/{what}", json=body, headers=headers)

    async def due(self, reminder: dict[str, Any], display: str = "kitchen-tab") -> bool:
        """The hour's over, and the display asks where to say it."""
        self.freezer.move_to(dt_util.utc_from_timestamp(reminder["at"] / 1000))
        body = {"id": display, "at": reminder["at"], "message": reminder["label"]}
        answer = await self.ask(body)
        assert answer.status == 200
        here: bool = (await answer.json())["here"]
        return here

    async def settle(self) -> None:
        """Lets her look for them, without waiting for a display to collect."""
        for _ in range(5):
            await asyncio.sleep(0)

    async def later(self, **time: float) -> None:
        """Time passes."""
        self.freezer.tick(timedelta(**time))
        async_fire_time_changed(self.hass, dt_util.utcnow())
        await self.settle()


async def _house(hass: HomeAssistant, hass_client: Callable[[], Awaitable[Any]], freezer: Any) -> House:
    await setup(hass, dict(OPTIONS, alert_phones=["notify.mobile_app_house"]))
    client = await hass_client()
    core = loaded_core(hass)
    assert core is not None
    house = House(hass, client, freezer, core)
    house.taken = {}
    house.see("kitchen", False)
    house.see("office", False)
    house.kitchen = await _display(hass, client, "kitchen-tab", "Kitchen tablet", "Kitchen")
    house.office = await _display(hass, client, "office-tab", "Office tablet", "Office")
    core.briefings._said[house.kitchen] = {"sensor": "binary_sensor.kitchen"}
    core.briefings._said[house.office] = {"sensor": "binary_sensor.office"}
    freezer.move_to(ordinary_day(hass) + timedelta(hours=14))
    core.hub._started = 0  # Home Assistant has been on for a while
    house.on(house.kitchen, house.office)
    return house


async def test_said_where_it_was_set(hass: HomeAssistant, hass_client, freezer) -> None:
    """Someone's in the room, or was a few minutes ago: the display says it itself."""
    house = await _house(hass, hass_client, freezer)
    phone = async_mock_service(hass, "notify", "mobile_app_house")
    reminder = house.remind("Oven")
    house.see("kitchen", True)
    assert await house.due(reminder) and house.core.reminders.items == []
    house.see("kitchen", False)
    reminder = house.remind("Oven")
    freezer.tick(HOUR - 60)
    house.core.talking_on = (house.kitchen, dt_util.utcnow())  # no sensor saw whoever's talking to her there
    assert await house.due(reminder)
    house.core.talking_on = None
    await house.later(minutes=1)
    reminder = house.remind("Oven")
    freezer.tick(HOUR - 5 * 60)
    house.see("kitchen", True)
    house.see("kitchen", False)
    assert await house.due(reminder)
    await house.later(minutes=1)
    assert phone == [] and house.said(house.kitchen) == house.said(house.office) == []


async def test_said_where_someone_is(hass: HomeAssistant, hass_client, freezer) -> None:
    """The kitchen's empty and someone's in the office: it's said there, with whose it is."""
    house = await _house(hass, hass_client, freezer)
    phone = async_mock_service(hass, "notify", "mobile_app_house")
    reminder = house.remind("Call the vet", "Alex")
    freezer.tick(HOUR)
    house.on(house.kitchen, house.office)
    house.see("office", True)
    assert not await house.due(reminder)
    await house.settle()
    (said,) = house.said(house.office)
    assert (said["type"], said["message"], said["chime"]) == ("announce", "Reminder for Alex: Call the vet", True)
    await hass.async_block_till_done()
    assert phone == [] and house.said(house.kitchen) == [] and house.core.reminders.items == []


async def test_on_a_phone(hass: HomeAssistant, hass_client, freezer) -> None:
    """Nobody's in any room with a display: the phones for alerts. Whoever asked is out: their own phone, even with
    someone else in the kitchen.
    """
    house = await _house(hass, hass_client, freezer)
    phone = async_mock_service(hass, "notify", "mobile_app_house")
    reminder = house.remind("Trash")
    assert not await house.due(reminder)
    await house.settle()
    assert [c.data["message"] for c in phone] == ["Reminder: Trash"]
    entry = MockConfigEntry(domain="mobile_app", title="Alex's phone")
    entry.add_to_hass(hass)
    hass.states.async_set("person.alex", "work", {"friendly_name": "Alex"})
    house.core.around.phones_of = lambda person: ["mobile_app_pixel"] if person == "person.alex" else []
    pixel = async_mock_service(hass, "notify", "mobile_app_pixel")
    house.see("kitchen", True)
    house.on(house.kitchen, house.office)
    assert not await house.due(house.remind("Milk", "Alex"))
    await house.settle()
    assert [c.data["message"] for c in pixel] == ["Reminder: Milk"] and len(phone) == 1
    assert house.said(house.kitchen) == []


async def test_nobody_anywhere(hass: HomeAssistant, hass_client, freezer) -> None:
    """No phone either: it's kept for whoever comes in, or talks to her, and not said to an empty room. Where she never
    speaks first, it's said there after all.
    """
    house = await _house(hass, hass_client, freezer)
    core = house.core
    assert not await house.due(house.remind("Trash"))
    await house.settle()
    assert house.said(house.kitchen) == []
    assert core.reminders.to_tell()["message"] == "Trash"
    core.presence["spoken"]["count"] = 99  # someone asked for it, so the day's number doesn't matter
    await house.later(minutes=30)
    house.on(house.kitchen, house.office)
    house.see("kitchen", True)
    kitchen = dr.async_get(hass).async_get(house.kitchen)
    assert await core.briefings.something_to_say(core, kitchen, "binary_sensor.kitchen") == (
        "There was a reminder at 3:00 PM, when I didn't see anybody: Trash",
        False,
    )
    assert core.reminders.items == []

    house.see("kitchen", False)
    await house.later(minutes=30)
    house.on(house.kitchen, house.office)
    assert not await house.due(house.remind("Bins"))
    await house.settle()
    assert "when I didn't see anybody: Bins" in core.reminders.context(True)
    assert core.reminders.context(True) == ""

    core.briefings._said.clear()
    core.seeing.here_now = lambda area_id, sensor=None: False
    house.on(house.kitchen, house.office)
    reminder = house.remind("Windows")
    freezer.tick(HOUR)
    house.on(house.kitchen, house.office, countdowns=[reminder])
    assert not await house.due(reminder)
    await house.settle()
    assert [c["message"] for c in house.said(house.kitchen)] == ["Reminder: Windows"]
    await hass.async_block_till_done()
    assert core.reminders.items == []


async def test_display_that_does_not_ask(hass: HomeAssistant, hass_client, freezer) -> None:
    """A display that went off: she sees to it a moment later. One that had it and is on said it itself. A phone keeps
    its own.
    """
    house = await _house(hass, hass_client, freezer)
    phone = async_mock_service(hass, "notify", "mobile_app_house")
    reminder = house.remind("Oven")
    house.on(house.kitchen, countdowns=[reminder])
    assert house.core.reminders.items[0]["had"]
    await house.later(seconds=HOUR + reminders.GRACE_SECONDS + 1)
    assert [c.data["message"] for c in phone] == ["Reminder: Oven"] and house.core.reminders.items == []
    house.see("kitchen", True)  # it's back, and brings up what it missed
    assert not await house.due(dict(reminder, at=reminder["at"] + 90_000))
    house.see("kitchen", False)
    await house.later(minutes=11)

    house.on(house.kitchen)
    reminder = house.remind("Oven")
    await house.later(seconds=HOUR)
    house.on(house.kitchen, countdowns=[reminder])
    freezer.tick(10)
    house.on(house.kitchen)
    await house.later(seconds=reminders.GRACE_SECONDS - 9)
    assert len(phone) == 1 and house.core.reminders.items == []

    house.core.hub.report(house.kitchen, [], 40, phase="idle", wall=False)
    house.remind("Oven")
    await house.later(seconds=HOUR + reminders.GRACE_SECONDS + 1)
    assert len(phone) == 1 and house.core.reminders.items == []


async def test_after_a_restart(hass: HomeAssistant, hass_client, freezer) -> None:
    """Due while Home Assistant was off: told late, unless the display had it, or it's been half a day."""
    house = await _house(hass, hass_client, freezer)
    phone = async_mock_service(hass, "notify", "mobile_app_house")
    ago = {hours: int((dt_util.utcnow() - timedelta(hours=hours)).timestamp() * 1000) for hours in (1, 2, 13)}
    kept = {"person": None, "device": house.kitchen, "wall": True}
    house.core.presence["reminders"] = [
        {"at": ago[1], "message": "Oven", **kept},
        {"at": ago[2], "message": "Said", "had": True, **kept},
        {"at": ago[13], "message": "Old", **kept},
        {"at": ago[1], "message": "From before", "person": "Alex"},
    ]
    house.core.reminders.async_start()
    await house.later(seconds=reminders.GRACE_SECONDS + 1)
    assert [c.data["message"] for c in phone] == ["Reminder: Oven"]
    house.remind("Later")
    assert [r["message"] for r in house.core.reminders.items] == ["Later"]
    house.core.reminders.async_stop()
    await house.later(hours=2)
    assert len(phone) == 1


async def test_display_that_is_off(hass: HomeAssistant, hass_client, freezer) -> None:
    """She doesn't say it's done when nobody hears it: a message, an alarm or a timer for a display that's off fails,
    with where a display is on. A reminder is kept, listed and cancelled like any other.
    """
    house = await _house(hass, hass_client, freezer)
    core = house.core
    freezer.tick(61)
    house.on(house.kitchen)
    core.hub._offline.add(house.office)
    nobody = "Nobody was told: Office tablet is off, or isn't showing Lena. Displays that are on: Kitchen tablet"
    with pytest.raises(AbilityError) as failed:
        await abilities.announce(core, "Lunch is ready", device_id=house.kitchen, room="Office")
    assert str(failed.value) == nobody
    with pytest.raises(AbilityError, match="The alarm isn't set"):
        abilities.set_alarm(core, "7:00", device_id=house.kitchen, room="Office")
    with pytest.raises(AbilityError, match="The timer isn't set"):
        await abilities.set_timer(core, 60, device_id=house.kitchen, room="Office")
    assert house.said(house.office) == []

    made = abilities.set_reminder(core, "Meeting", in_seconds=HOUR, device_id=house.kitchen, room="Office")
    assert made["note"].startswith("Office tablet is off now.")
    listed = (await abilities.list_countdowns(core, house.office, timers=False))["set"]
    assert len(listed) == 1 and "Meeting (on Office tablet" in listed[0]
    await abilities.cancel(core, "reminder", device_id=house.office)
    assert core.reminders.items == []

    # The one somebody is talking to her on is on, whatever it last reported.
    core.talking_on = (house.office, dt_util.utcnow())
    assert "note" not in await abilities.announce(core, "Lunch is ready", device_id=house.office)
    freezer.tick(121)
    house.on(house.kitchen)
    with pytest.raises(AbilityError, match="Nobody was told"):
        await abilities.announce(core, "Lunch is ready", device_id=house.office)
    core.hub._offline.clear()
    late = await abilities.announce(core, "Lunch is ready", device_id=house.kitchen, room="Office")
    assert late["note"].startswith("Office tablet is busy, or just went off")
    core.hub.reported.clear()
    with pytest.raises(AbilityError, match="No other display is on either"):
        await abilities.announce(core, "Lunch is ready", device_id=house.kitchen, room="Office")


async def test_cancelled_on_the_display(hass: HomeAssistant, hass_client, freezer) -> None:
    """Gone from the display before its time: somebody cancelled it there, so it isn't told anywhere."""
    house = await _house(hass, hass_client, freezer)
    phone = async_mock_service(hass, "notify", "mobile_app_house")
    reminder = house.remind("Oven")
    house.on(house.kitchen, countdowns=[reminder])
    assert (await abilities.list_countdowns(house.core, house.kitchen))["set"]
    house.on(house.kitchen)
    assert house.core.reminders.items == []

    # Set on both, and taken over by the other display of a room: each goes with the display that has it.
    abilities.set_reminder(house.core, "Bins", in_seconds=HOUR, device_id=[house.kitchen, house.office])
    (sent,) = house.said(house.kitchen)
    both = {"kind": "reminder", "label": "Bins", "at": sent["at"]}
    house.on(house.kitchen, house.office, countdowns=[both])
    assert {r["device"] for r in house.core.reminders.items} == {house.kitchen, house.office}
    house.on(house.kitchen)
    assert [r["device"] for r in house.core.reminders.items] == [house.office]
    house.on(house.office)
    reminder = house.remind("Oven")
    house.on(house.office, countdowns=[reminder])
    house.on(house.kitchen)
    assert [r["device"] for r in house.core.reminders.items] == [house.office]
    house.on(house.office)
    assert house.core.reminders.items == []
    await house.later(hours=2)
    assert phone == []


async def test_asking(hass: HomeAssistant, hass_client, freezer) -> None:
    """What the view refuses, and one she doesn't know (set by the display itself)."""
    house = await _house(hass, hass_client, freezer)
    assert (await house.ask({"id": "kitchen-tab"})).status == 400
    assert (await house.ask({"id": "nowhere", "at": 1, "message": "x"})).status == 404
    house.see("kitchen", True)
    at = int(dt_util.utcnow().timestamp() * 1000)
    assert await house.due({"at": at, "label": "Set by hand"})
    await hass.config_entries.async_unload(house.core.entry.entry_id)
    assert (await house.ask({"id": "kitchen-tab", "at": 1, "message": "x"})).status == 404


async def test_snoozed_alarm(hass: HomeAssistant, hass_client, freezer) -> None:
    """A snoozed alarm is listed as one."""
    house = await _house(hass, hass_client, freezer)
    at = int((ordinary_day(hass) + timedelta(hours=15)).timestamp() * 1000)
    body = {"id": "kitchen-tab", "wall": True, "after": 0}
    body["countdowns"] = [{"kind": "alarm", "label": "", "at": at, "snoozed": True}]
    assert (await house.ask(body, "sync")).status == 200
    assert (await abilities.list_countdowns(house.core, house.kitchen, timers=False))["set"] == [
        "alarm snoozed until 3:00 PM (on Kitchen tablet)"
    ]
