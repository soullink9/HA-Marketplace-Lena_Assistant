"""Where her 3D figure is (whereabouts.py): on one display at a time whatever goes wrong, where something's happening,
to bed with whoever's in the house, and somewhere else now and then by day.
"""

import asyncio
from collections import Counter
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from itertools import pairwise
import random
from typing import Any
from unittest.mock import patch

from homeassistant.core import HomeAssistant
import pytest

from custom_components.lena import whereabouts
from custom_components.lena.core import LenaCore
from custom_components.lena.runtime import loaded_core
from custom_components.lena.whereabouts import (
    AGAIN_SECONDS,
    ALONE_SECONDS,
    BACK_SECONDS,
    COMPANY_SECONDS,
    LEASE_SECONDS,
    LOOK_SECONDS,
    LOOKING_SECONDS,
    MOST_SPOTS,
    NOWHERE_SECONDS,
    PHONE,
    REST_SECONDS,
    SETTLED_SECONDS,
    SPOT_SECONDS,
    TV,
    Answer,
    Said,
    Whereabouts,
)

from .test_lena import OPTIONS, _display, setup

type Client = Callable[[], Awaitable[Any]]


@dataclass
class Tablet:
    """A display as the app behaves: it shows her while it's been told so, and for no longer than that."""

    where: Whereabouts
    device_id: str
    kind: str = "tablet"
    run: str = "first"
    number: int = 0
    has: bool = False
    until: float = 0.0
    shows: bool = True
    busy: bool = False
    hurried: bool = False
    woken: bool = False
    show: float = 0.0  # how long she takes to leave when there's no hurry
    out_at: float | None = None  # when she's out, while she's leaving

    def said(self) -> Said:
        """What its next request says."""
        self.number += 1
        return Said(self.run, self.number, self.kind, self.shows, self.has, self.busy, self.out_at is not None)

    def told(self, answer: Answer, asked: float) -> None:
        """An answer got here to a request made at [asked]."""
        if self.has and self.show and not answer.here and not answer.hurry:
            if self.out_at is None:
                self.out_at = self.where.clock() + self.show
            if answer.leaving:
                self.until = asked + LEASE_SECONDS
            return
        self.out_at = None
        self.has, self.hurried, self.woken = answer.here, answer.hurry, answer.woken
        if answer.here:
            self.until = asked + LEASE_SECONDS

    def time_passes(self) -> None:
        """She's gone once her show is over, or her time here."""
        now = self.where.clock()
        if self.has and (now >= self.until or (self.out_at is not None and now >= self.out_at)):
            self.has, self.out_at = False, None

    @property
    def draws(self) -> bool:
        """Whether she's on its screen."""
        return self.has and self.where.clock() < self.until

    async def ask(self) -> bool:
        """One request there and back, and as many more as it takes to be told nothing new."""
        while True:
            had, asked = self.has, self.where.clock()
            self.told(await self.where.ask(self.device_id, self.said()), asked)
            if self.has == had:
                return self.has


@dataclass
class House:
    """Lena's displays in a house, a clock to turn, and people walking around."""

    hass: HomeAssistant
    core: LenaCore
    where: Whereabouts
    tablets: dict[str, Tablet] = field(default_factory=dict)
    now: float = 1000.0
    night: bool = False

    async def go_on(self, seconds: float = 0.0) -> str | None:
        """[seconds] pass, with every display asking as it goes; returns the one she's on, and there's never two."""
        end = self.now + seconds
        while True:
            for _ in range(2):  # one leaves, and the other gets her
                for tablet in self.tablets.values():
                    tablet.time_passes()
                    await tablet.ask()
                    assert sum(t.draws for t in self.tablets.values()) <= 1
            if self.now >= end:
                return next((name for name, t in self.tablets.items() if t.draws), None)
            self.now = min(end, self.now + 5)

    def someone(self, room: str, there: bool) -> None:
        """Somebody comes into a room, or everybody has left it."""
        self.hass.states.async_set(f"binary_sensor.{room}", "on" if there else "off", {"device_class": "occupancy"})

    async def put(self, name: str) -> None:
        """She's on this display, with nothing going on."""
        self.tablets[name].busy = True
        assert await self.go_on() == name
        self.tablets[name].busy = False
        assert await self.go_on() == name


@pytest.fixture
async def house(hass: HomeAssistant, hass_client: Client, monkeypatch: pytest.MonkeyPatch) -> House:
    """An office and a bedroom with a tablet, a kitchen with a tablet and a TV, and a living room with only a TV."""
    from homeassistant.helpers import area_registry as ar, entity_registry as er

    monkeypatch.setattr(whereabouts, "WAIT_SECONDS", 0)
    await setup(hass, options=dict(OPTIONS, bedrooms=["bedroom"]))
    client = await hass_client()
    core = loaded_core(hass)
    assert core is not None
    where = core.whereabouts
    home = House(hass, core, where)
    where.clock = lambda: home.now
    where._free_at = home.now
    where.rng = random.Random(7)
    monkeypatch.setattr(where, "asleep", lambda: home.night)
    kinds = {"office": "Office", "bedroom": "Bedroom", "kitchen": "Kitchen", "kitchen-tv": "Kitchen", "tv": "Living"}
    for name, room in kinds.items():
        device_id = await _display(hass, client, name, f"The {name}", room)
        home.tablets[name] = Tablet(where, device_id, TV if name.endswith("tv") else "tablet")
    # Gone off long ago, so nothing counts as just seen.
    monkeypatch.setattr(core.seeing, "someone_in", lambda area: _on(hass, area))
    for room in ("office", "bedroom", "kitchen", "living"):
        area = ar.async_get(hass).async_get_area_by_name(room)
        assert area is not None
        entry = er.async_get(hass).async_get_or_create("binary_sensor", "test", room, suggested_object_id=room)
        er.async_get(hass).async_update_entity(entry.entity_id, area_id=area.id)
        home.someone(room, False)
    return home


def _on(hass: HomeAssistant, area: str | None) -> bool | None:
    """Whether a room's sensor sees someone; None when it has none."""
    state = hass.states.get(f"binary_sensor.{area}")
    return None if state is None or state.state == "unavailable" else state.state == "on"


# ---- One place ------------------------------------------------------------------------------


@pytest.mark.parametrize("show", [0.0, 6.0, 30.0])
async def test_one_place_whatever_goes_wrong(house: House, show: float) -> None:
    """Requests and answers get lost, come late, overtake each other; displays go off and come back; people talk to her
    everywhere: there's never two of her, and she's nearly always somewhere. That goes for a [show] of any length too, on
    her way out.
    """
    chance = random.Random(12)
    tablets = list(house.tablets.values())
    for tablet in tablets:
        tablet.show = show
    late: list[tuple[float, Callable[[], Awaitable[None]]]] = []
    drawn = moves = 0
    last = None

    async def arrive(tablet: Tablet, said: Said, asked: float) -> None:
        answer = await house.where.ask(tablet.device_id, said)
        if chance.random() < 0.05:
            return  # the answer never got there
        at = house.now + chance.choice([0, 0, 0.2, 3])

        async def back() -> None:
            if tablet.number == said.number:  # else it has asked again since, and listens to that
                tablet.told(answer, asked)

        late.append((at, back))

    for _ in range(20_000):
        house.now += 0.25
        for item in [x for x in late if x[0] <= house.now]:
            late.remove(item)
            await item[1]()
        for tablet in tablets:
            tablet.time_passes()
            if chance.random() < 0.002:
                tablet.busy = not tablet.busy
            if chance.random() < 0.0005:  # its app starts again
                tablet.run, tablet.number, tablet.has = f"{chance.random()}", 0, False
                tablet.out_at = None
            if chance.random() < 0.0005:  # a game of hide and seek begins, or is over
                if house.where.hidden:
                    house.where.come_out()
                else:
                    house.where.hide(tablet.device_id, [t.device_id for t in tablets])
            if chance.random() < 0.0005:
                tablet.has, tablet.out_at = False, None
                tablet.number += 1
                house.where.gone(tablet.device_id, tablet.run, tablet.number)
            if chance.random() < 0.3:
                said, asked = tablet.said(), house.now
                if chance.random() > 0.05:
                    late.append(
                        (house.now + chance.choice([0, 0, 0.2, 2]), lambda t=tablet, s=said, a=asked: arrive(t, s, a))
                    )
        here = [t.device_id for t in tablets if t.draws]
        assert len(here) <= 1
        drawn += len(here)
        if here and here[0] != last:
            moves, last = moves + 1, here[0]
    assert drawn > 14_000 and moves > 30


async def test_a_display_that_lost_its_connection(house: House) -> None:
    """She's nowhere else until the display that has her can't be showing her any more."""
    await house.put("office")
    office = house.tablets.pop("office")
    house.tablets["bedroom"].busy = True
    for _ in range(LEASE_SECONDS - 1):
        house.now += 1
        assert await house.go_on() is None
        assert office.draws
    house.now += 1
    assert not office.draws
    assert await house.go_on() == "bedroom"
    # Back again, it's told that she has gone.
    house.tablets["office"] = office
    assert await house.go_on() == "bedroom"
    assert not office.has


async def test_after_a_restart(house: House, hass: HomeAssistant) -> None:
    """A display that has her keeps her; with none, nobody gets her until any time given out before is over."""
    fresh = Whereabouts(hass, house.core, clock=lambda: house.now)
    for tablet in house.tablets.values():
        tablet.where = fresh
    kitchen, office = house.tablets["kitchen"], house.tablets["office"]
    office.busy = True
    assert not await office.ask()
    kitchen.has, kitchen.until = True, house.now + LEASE_SECONDS
    await kitchen.ask()
    assert await office.ask()  # somebody's talking to her there, so the kitchen lets her go first
    assert not kitchen.has

    fresh.async_stop()
    again = Whereabouts(hass, house.core, clock=lambda: house.now)
    kitchen.where = office.where = again
    kitchen.has, office.has, office.busy = True, False, False
    assert await kitchen.ask() and not await office.ask()
    again.async_stop()

    empty = Whereabouts(hass, house.core, clock=lambda: house.now)
    kitchen.where, kitchen.has = empty, False
    assert not await kitchen.ask()
    house.now += LEASE_SECONDS
    assert await kitchen.ask()
    empty.async_stop()


async def test_a_grant_that_never_got_there(house: House) -> None:
    """The display asks again and gets her, or by then she belongs somewhere else and goes there."""
    office, bedroom = house.tablets["office"], house.tablets["bedroom"]
    office.busy = True
    assert (await house.where.ask(office.device_id, office.said())).here
    assert await office.ask()  # it says it hasn't got her
    office.has = office.busy = False
    bedroom.busy = True
    assert not await bedroom.ask()
    assert not await office.ask()
    assert await bedroom.ask()


# ---- Something's happening ------------------------------------------------------------------


async def test_talking_to_her(house: House) -> None:
    """She comes at once, stays for the whole conversation and two minutes more, and then she's free to go."""
    house.someone("office", True)
    await house.put("office")
    kitchen = house.tablets["kitchen"]
    kitchen.busy = True
    assert await house.go_on() == "kitchen"
    assert kitchen.hurried and house.tablets["office"].hurried
    assert await house.go_on(ALONE_SECONDS[1] * 2) == "kitchen"
    kitchen.busy = False
    assert await house.go_on(REST_SECONDS + ALONE_SECONDS[0] - 5) == "kitchen"
    places = {await house.go_on(ALONE_SECONDS[0]) for _ in range(20)}
    assert "office" in places
    # Within the two minutes a new conversation still has her come.
    await house.put("kitchen")
    house.tablets["bedroom"].busy = True
    assert await house.go_on(1) == "bedroom"


async def test_leaving_with_a_show(house: House) -> None:
    """She takes her time when she leaves by herself, and is nowhere else until she's out; whoever talks to her meanwhile
    has her at once.
    """
    office, kitchen, bedroom = (house.tablets[name] for name in ("office", "kitchen", "bedroom"))
    await house.put("office")
    office.show = 20  # longer than one answer lasts
    house.where.hide(kitchen.device_id)
    assert await house.go_on(15) == "office"
    assert office.out_at is not None and not kitchen.has
    assert await house.go_on(10) == "kitchen"

    house.where.come_out()
    await house.put("office")
    house.where.hide(kitchen.device_id)
    assert await house.go_on(5) == "office"
    house.where.hidden = None
    bedroom.busy = True
    assert await house.go_on() == "bedroom"
    assert office.hurried
    bedroom.busy = False

    await house.put("office")
    house.where.hide(kitchen.device_id)
    assert await house.go_on(5) == "office"
    house.where.hide(office.device_id)
    assert await house.go_on(60) == "office"
    assert office.out_at is None


async def test_two_conversations(house: House) -> None:
    """She stays in the first, and goes on to the second when that's still going."""
    house.tablets["kitchen"].busy = True
    assert await house.go_on(60) == "kitchen"
    house.tablets["office"].busy = True
    assert await house.go_on(60) == "kitchen"
    house.tablets["kitchen"].busy = False
    assert await house.go_on() == "office"


async def test_an_announcement_everywhere(house: House) -> None:
    """Out of several displays, one after the other: it's one with somebody there, a tablet before a TV."""
    house.someone("kitchen", True)
    house.tablets["office"].busy = True
    assert await house.go_on(1) == "office"
    house.tablets["kitchen-tv"].busy = house.tablets["kitchen"].busy = house.tablets["bedroom"].busy = True
    assert await house.go_on(1) == "kitchen"
    # Nobody's anywhere: she stays with the first.
    for tablet in house.tablets.values():
        tablet.busy = False
    house.someone("kitchen", False)
    await house.go_on(REST_SECONDS)
    house.tablets["bedroom"].busy = True
    assert await house.go_on(1) == "bedroom"
    house.tablets["office"].busy = True
    assert await house.go_on(1) == "bedroom"
    # Nor does somebody elsewhere take her out of a conversation that a sensor misses.
    house.someone("office", True)
    assert await house.go_on(10) == "bedroom"


async def test_on_a_phone(house: House, hass: HomeAssistant, hass_client: Client) -> None:
    """She's there while somebody talks to her on it, and back in the house afterwards."""
    device_id = await _display(hass, await hass_client(), "phone", "Alex's phone")
    await house.put("office")
    phone = house.tablets["phone"] = Tablet(house.where, device_id, PHONE)
    assert all([await house.go_on(ALONE_SECONDS[0]) != "phone" for _ in range(20)])
    await house.put("phone")
    del house.tablets["phone"]
    phone.number += 1
    house.where.gone(device_id, phone.run, phone.number)
    assert await house.go_on(BACK_SECONDS + 5) in house.tablets
    # With nothing but phones, she lives there.
    house.tablets = {"phone": Tablet(house.where, device_id, PHONE, run="second")}
    assert await house.go_on(LEASE_SECONDS + BACK_SECONDS + 5) == "phone"


# ---- Hide and seek --------------------------------------------------------------------------


async def _watch(house: House, seconds: float) -> list[tuple[str | None, bool]]:
    """Where she's seen for so long, one display after another, and whether she's hiding there."""
    seen: list[tuple[str | None, bool]] = []
    for _ in range(int(seconds * 4)):
        house.now += 0.25
        name = await house.go_on()
        hides = name is not None and house.where._hides(house.tablets[name].device_id)
        if not seen or seen[-1] != (name, hides):
            seen.append((name, hides))
    return seen


async def test_looking_for_a_spot(house: House) -> None:
    """While they count she goes from display to display, never the same twice in a row, is nowhere for a moment, and then
    hides. Nobody talking to her elsewhere stops her, and she isn't in the way where somebody is.
    """
    ids = {name: t.device_id for name, t in house.tablets.items()}
    others = ["kitchen", "bedroom", "tv", "kitchen-tv"]
    for round_ in range(12):
        await house.put("office")
        hid = others[round_ % 4]
        house.tablets["office"].busy = True  # they're still at it there
        house.where.hide(ids[hid], [ids[name] for name in others])
        seen = await _watch(house, LOOKING_SECONDS + NOWHERE_SECONDS[1] + 1)
        looks = [name for name, hides in seen if name and not hides and name != "office"]
        assert len(looks) == MOST_SPOTS and set(looks) == set(others)
        assert all(a != b for a, b in pairwise(looks))
        assert seen[-2:] == [(None, False), (hid, True)]
        assert await _watch(house, 60) == [(hid, True)]
        house.tablets["office"].busy = False
        house.where.come_out()

    # One she can't be seen on any more is passed over, and so is one where somebody's talking to her.
    await house.put("office")
    house.where.hide(ids["bedroom"], [ids[name] for name in others])
    house.tablets["tv"].shows = False
    house.tablets["kitchen"].busy = True
    seen = await _watch(house, LOOKING_SECONDS + NOWHERE_SECONDS[1])
    assert {name for name, _ in seen} == {"bedroom", "kitchen-tv", None}


async def test_where_she_looks_gives_nothing_away(house: House) -> None:
    """Wherever she hides, she looks around the same way."""
    ids = [t.device_id for t in house.tablets.values()]
    await house.go_on()
    lasts = {}
    for hid in ids[:2]:
        house.where.rng = random.Random(4)
        looks = []
        for _ in range(4_000):
            house.where.hide(hid, ids)
            looks.append(tuple(house.where.looks))
        lasts[hid] = looks
    assert lasts[ids[0]] == lasts[ids[1]]
    last = Counter(looks[-1] for looks in lasts[ids[0]])
    assert set(last) == set(ids) and min(last.values()) > 600
    house.where.come_out()


async def test_looking_with_few_displays(house: House) -> None:
    """With two others it's to and fro; to the only one there is she comes once, goes, and is back to hide. A display that
    doesn't answer in time doesn't keep her from hiding.
    """
    ids = {name: t.device_id for name, t in house.tablets.items()}
    await house.put("office")
    house.where.hide(ids["bedroom"], [ids["bedroom"], ids["kitchen"]])
    names = {device_id: name for name, device_id in ids.items()}
    assert Counter(names[i] for i in house.where.looks) in ({"bedroom": 3, "kitchen": 2}, {"bedroom": 2, "kitchen": 3})
    house.where.come_out()

    await house.put("office")
    house.where.hide(ids["bedroom"], [ids["bedroom"]])
    seen = await _watch(house, SPOT_SECONDS + NOWHERE_SECONDS[1] + 2)
    assert seen == [("bedroom", False), (None, False), ("bedroom", True)]
    # Found there, the display is told at once, and she stays.
    bedroom = house.tablets["bedroom"]
    screen = house.where.screens[bedroom.device_id]
    assert screen.hides and not house.where._news(screen)
    house.where.come_out()
    assert house.where._news(screen)
    assert await bedroom.ask() and not screen.hides and not house.where._news(screen)

    await house.put("office")
    office = house.tablets.pop("office")  # lost its connection with her on it
    house.where.hide(ids["bedroom"], [ids["bedroom"], ids["kitchen"]])
    seen = await _watch(house, LOOKING_SECONDS + NOWHERE_SECONDS[1] + 1)
    assert seen[0] == (None, False) and seen[-1] == ("bedroom", True)
    assert not office.has or office.until <= house.now


# ---- By herself -----------------------------------------------------------------------------


def _later(house: House, seconds: float) -> str:
    """The display she belongs on [seconds] from now, without the displays' requests in between, for whole days."""
    house.now += seconds
    where = house.where
    for screen in where.screens.values():
        screen.seen = house.now
    where.look()
    return next(name for name, t in house.tablets.items() if t.device_id == where.to)


async def _next(house: House, at: str) -> Counter[str]:
    """Where she goes from [at], out of a lot of times, with no room she's been in lately."""
    await house.put(at)
    assert _later(house, REST_SECONDS) == at
    where = house.where
    names = {t.device_id: name for name, t in house.tablets.items()}
    where._left.clear()
    return Counter(names[where._roam(list(where.screens.values()), house.now).device_id] for _ in range(20_000))


async def test_where_she_roams(house: House) -> None:
    """Always to another room, half of the time to somebody, and mostly to a tablet."""
    empty = await _next(house, "office")
    assert 0.08 < (empty["tv"] + empty["kitchen-tv"]) / 20_000 < 0.12
    assert set(empty) == {"bedroom", "kitchen", "tv", "kitchen-tv"} and min(empty.values()) > 500
    # Somebody's in the living room, which has only a TV.
    house.someone("living", True)
    assert 0.48 < (await _next(house, "office"))["tv"] / 20_000 < 0.52
    # She's with the only one at home: next she's off by herself.
    alone = await _next(house, "tv")
    assert set(alone) == {"office", "bedroom", "kitchen", "kitchen-tv"}
    house.someone("living", False)
    house.someone("kitchen", True)
    kitchen = await _next(house, "office")
    assert 0.43 < kitchen["kitchen"] / 20_000 < 0.47 and 0.03 < kitchen["kitchen-tv"] / 20_000 < 0.07
    for room in ("living", "office", "bedroom"):
        house.someone(room, True)
    assert set(await _next(house, "office")) == {"bedroom", "kitchen", "tv", "kitchen-tv"}


async def test_rather_somewhere_she_hasnt_been(house: House) -> None:
    """A room she has just left is seldom next, and one she hasn't been in for hours is as likely as any."""
    await _next(house, "office")
    where, screens = house.where, list(house.where.screens.values())
    area = {name: where._room(t.device_id) for name, t in house.tablets.items()}
    where._left[area["bedroom"]] = house.now - 5 * 60
    goes = Counter(where._room(where._roam(screens, house.now).device_id) for _ in range(20_000))
    assert goes[area["bedroom"]] < 0.05 * goes[area["kitchen"]]
    where._left[area["bedroom"]] = house.now - AGAIN_SECONDS
    goes = Counter(where._room(where._roam(screens, house.now).device_id) for _ in range(20_000))
    assert 0.8 < goes[area["bedroom"]] / goes[area["kitchen"]] < 1.25


def _stops(house: House, count: int) -> list[tuple[str, float]]:
    """Her next stops: where, and for how long."""
    last, since, stops = _later(house, 0), house.now, []
    while len(stops) <= count:
        here = _later(house, 10)
        if here != last:
            stops.append((last, house.now - since))
            last, since = here, house.now
    return stops[1:]  # she was on her way when the first began


async def test_how_long_she_stays(house: House) -> None:
    """Longer in company than alone, not at the same time each day, and only on displays where she'd be seen."""
    house.someone("office", True)
    await house.put("office")
    stops = _stops(house, 40)
    company = [seconds for name, seconds in stops if name == "office"]
    alone = [seconds for name, seconds in stops if name != "office"]
    assert min(company) >= COMPANY_SECONDS[0] and max(company) <= COMPANY_SECONDS[1] + 10
    assert min(alone) >= ALONE_SECONDS[0] and max(alone) <= ALONE_SECONDS[1] + 10
    assert len(set(alone)) > 6 and all(a != b for (a, _), (b, _) in pairwise(stops))
    for name, tablet in house.tablets.items():
        tablet.shows = name == "office"
    assert await house.go_on(COMPANY_SECONDS[1] + 10) == "office"
    house.tablets["office"].shows = False
    assert await house.go_on(COMPANY_SECONDS[1] * 3) == "office"  # nowhere better


async def test_a_day_with_one_person(house: House) -> None:
    """Somebody walks around the house all day: she's with them about half of the time, and not at their heels."""
    rng = random.Random(3)
    together = came_along = moves = 0
    steps, room = 20 * 15 * 60, "office"  # twenty days, a minute at a time
    seen, moved_at = set(), 0
    house.someone(room, True)
    await house.go_on()
    for step in range(steps):
        if rng.random() < 1 / 40:
            house.someone(room, False)
            room = rng.choice([r for r in ("office", "bedroom", "kitchen", "living") if r != room])
            house.someone(room, True)
            moves, moved_at = moves + 1, step
        name = _later(house, 60)
        hers = {"kitchen-tv": "kitchen", "tv": "living"}.get(name, name)
        seen.add(hers)
        together += hers == room
        came_along += hers == room and step == moved_at + 10
    assert 0.4 < together / steps < 0.55
    assert came_along / moves < 0.4
    assert seen == {"office", "bedroom", "kitchen", "living"}


async def test_a_display_that_goes_off(house: House) -> None:
    """Back within a moment she's still there; otherwise she goes to another."""
    await house.put("office")
    office = house.tablets.pop("office")

    def off() -> None:
        office.number += 1
        office.has = False
        house.where.gone(office.device_id, office.run, office.number)
        house.where.gone(office.device_id, office.run, office.number)  # said twice

    off()
    assert await house.go_on(BACK_SECONDS - 1) is None
    house.tablets["office"] = office
    assert await house.go_on() == "office"
    del house.tablets["office"]
    off()
    assert await house.go_on(BACK_SECONDS + 5) in house.tablets
    # The last one: nowhere, and nothing goes on looking.
    for tablet in house.tablets.values():
        tablet.number += 1
        house.where.gone(tablet.device_id, tablet.run, tablet.number)
    house.tablets.clear()
    assert house.where.on is None and house.where._timer is None


# ---- Asleep ---------------------------------------------------------------------------------


async def test_where_she_sleeps(house: House) -> None:
    """With you in the office, after you to the bedroom, and with whoever's in the bedroom."""
    house.someone("office", True)
    await house.go_on()
    house.night = True
    assert await house.go_on(SETTLED_SECONDS + 10) == "office"
    # A trip to the bathroom doesn't bring her along.
    house.someone("office", False)
    house.someone("kitchen", True)
    assert await house.go_on(SETTLED_SECONDS - 60) == "office"
    house.someone("kitchen", False)
    house.someone("office", True)
    assert await house.go_on(SETTLED_SECONDS + 10) == "office"
    # Off to bed.
    house.someone("office", False)
    house.someone("bedroom", True)
    assert await house.go_on(SETTLED_SECONDS - 10) == "office"
    assert await house.go_on(20) == "bedroom"
    # Somebody else is up in the office: she stays with whoever's in bed.
    house.someone("office", True)
    assert await house.go_on(SETTLED_SECONDS * 3) == "bedroom"
    # Both up: to where they are.
    house.someone("bedroom", False)
    assert await house.go_on(SETTLED_SECONDS + 10) == "office"


async def test_sleeping_in_an_empty_house(house: House) -> None:
    """In the bedroom, else anywhere, and she stays there; somebody talks to her at night, and she goes back to bed."""
    house.night = True
    assert await house.go_on() == "bedroom"
    await house.put("kitchen")
    assert await house.go_on(REST_SECONDS - 5) == "kitchen"
    assert await house.go_on(10) == "bedroom"
    bedroom = house.tablets["bedroom"]
    bedroom.shows = False  # photos at night have nothing for her to lie on
    there = await house.go_on()
    assert there not in ("bedroom", None)
    assert await house.go_on(8 * 3600) == there
    # Up in the morning, she goes about her day.
    house.night = False
    assert len({await house.go_on(ALONE_SECONDS[1]) for _ in range(20)}) > 2


async def test_waking_her(house: House) -> None:
    """Somebody talks to her somewhere else while she's asleep: she's told so where she arrives, and only there."""
    kitchen, office, bedroom = (house.tablets[name] for name in ("kitchen", "office", "bedroom"))
    house.night = True
    assert await house.go_on() == "bedroom"
    assert not bedroom.woken
    kitchen.busy = True
    assert await house.go_on() == "kitchen"
    assert kitchen.woken
    # The next one who's waiting for her gets her wide awake.
    office.busy = True
    await house.go_on()
    kitchen.busy = False
    assert await house.go_on() == "office"
    assert not office.woken
    # And by day nobody wakes her.
    office.busy = house.night = False
    await house.go_on(REST_SECONDS + 10)
    kitchen.busy = kitchen.has is False
    await house.go_on()
    assert not any(tablet.woken for tablet in house.tablets.values())


async def test_two_bedrooms(house: House) -> None:
    """With people in both she doesn't go back and forth."""
    house.core.hass.config_entries.async_update_entry(
        house.core.entry, options=house.core.entry.options | {"bedrooms": ["bedroom", "office"]}
    )
    house.night = True
    house.someone("bedroom", True)
    assert await house.go_on() == "bedroom"
    house.someone("office", True)
    assert await house.go_on(SETTLED_SECONDS * 3) == "bedroom"


async def test_a_room_nothing_can_tell_about(house: House) -> None:
    """A sensor that's away, or a display in no room, counts as nobody there; a story there counts as somebody."""
    house.night = True
    house.hass.states.async_set("binary_sensor.office", "unavailable")
    assert await house.go_on() == "bedroom"
    with patch.object(house.core.stories, "asleep_in", lambda area: area == "office"):
        assert await house.go_on(5) == "office"


async def test_when_shes_asleep(hass: HomeAssistant, freezer: Any) -> None:
    """While the house is, in the night clock's hours, and when she's worn out."""
    await setup(hass, options=dict(OPTIONS, morning="06:30:00", bedtime="23:30:00"))
    core = loaded_core(hass)
    assert core is not None
    core.feelings.energy = "Steady"
    zone = "-08:00"
    for clock, asleep in {"06:15": True, "07:00": False, "13:00": False, "22:15": True, "23:45": True}.items():
        freezer.move_to(f"2026-01-14T{clock}:00{zone}")
        assert core.whereabouts.asleep() is asleep, clock
    freezer.move_to(f"2026-01-14T13:00:00{zone}")
    core.feelings.energy = "Drained"
    assert core.whereabouts.asleep()


# ---- The app's request ----------------------------------------------------------------------


async def test_the_request(hass: HomeAssistant, hass_client: Client, monkeypatch: pytest.MonkeyPatch) -> None:
    """Held open until something changes, answered at once when it does, and refused when it makes no sense."""
    monkeypatch.setattr(whereabouts, "LEASE_SECONDS", 5)
    entry = await setup(hass)
    core = loaded_core(hass)
    assert core is not None
    client = await hass_client()
    for name in ("one", "two"):
        await _display(hass, client, name, name)
    core.whereabouts._free_at = 0.0
    numbers = iter(range(1, 100))

    async def ask(name: str, **says: Any) -> Any:
        body = {"id": name, "run": "a", "number": next(numbers), "kind": "tablet", "shows": True, **says}
        response = await client.post("/api/lena/figure/where", json=body)
        return await response.json() if response.status == 200 else response.status

    assert await ask("one") == {
        "here": True,
        "hurry": False,
        "woken": False,
        "hiding": False,
        "looking": False,
        "leaving": False,
        "seconds": 5,
    }
    held = asyncio.create_task(ask("one", has=True))
    while not (core.whereabouts.screens and next(iter(core.whereabouts.screens.values())).waiting):
        await asyncio.sleep(0.01)
    wanted = asyncio.create_task(ask("two", busy=True))
    assert await held == {
        "here": False,
        "hurry": True,
        "woken": False,
        "hiding": False,
        "looking": False,
        "leaving": False,
        "seconds": 5,
    }
    assert not wanted.done()
    left = asyncio.create_task(ask("one"))
    assert (await wanted)["here"] is True
    # A newer request ends the older one.
    again = asyncio.create_task(ask("one"))
    assert (await left)["here"] is False
    assert (await ask("one", gone=True))["here"] is False
    assert (await again)["here"] is False
    # One that got here late changes nothing.
    assert (await ask("two", number=0, busy=False))["here"] is False
    assert next(iter(core.whereabouts.screens.values())).busy is not None

    # On her way out by herself she has time for it, until it has to be quick.
    core.whereabouts.hide("another")
    out = {
        "here": False,
        "hurry": False,
        "woken": False,
        "hiding": False,
        "looking": False,
        "leaving": True,
        "seconds": 5,
    }
    monkeypatch.setattr(whereabouts, "WAIT_SECONDS", 0.05)
    assert await ask("two", has=True, busy=True) == out | {"leaving": False}
    assert await ask("two", has=True, busy=True, leaving=True) == out
    monkeypatch.setattr(whereabouts, "WAIT_SECONDS", 3)
    core.whereabouts.come_out()

    assert await ask("nobody") == 404
    assert await ask("one", kind="fridge") == 400
    assert await ask("one", run="") == 400
    assert (await client.post("/api/lena/figure/where", data="no")).status == 400
    assert (await client.post("/api/lena/figure/where", json=[])).status == 400
    held = asyncio.create_task(ask("two", has=True, busy=True))
    await asyncio.sleep(0.05)
    assert await hass.config_entries.async_unload(entry.entry_id)
    await held
    assert await ask("one") == 404


async def test_who_may_ask(hass: HomeAssistant, hass_client: Client, hass_read_only_access_token: str) -> None:
    """Only who may use Lena."""
    await setup(hass)
    client = await hass_client()
    headers = {"Authorization": f"Bearer {hass_read_only_access_token}"}
    assert (await client.post("/api/lena/figure/where", json={}, headers=headers)).status == 403


async def test_looking_around(house: House) -> None:
    """She looks around by herself while a display has her, also with nobody asking."""
    from datetime import timedelta

    from homeassistant.util import dt as dt_util
    from pytest_homeassistant.common import async_fire_time_changed

    await house.put("office")
    house.now += LEASE_SECONDS + 1
    async_fire_time_changed(house.hass, dt_util.utcnow() + timedelta(seconds=LOOK_SECONDS + 1))
    await house.hass.async_block_till_done()
    assert house.where.on is None and not house.where.screens
