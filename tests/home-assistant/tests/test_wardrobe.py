"""What her 3D figure wears (wardrobe.py): the right thing on the right day, and always something."""

from datetime import date, datetime, timedelta
from unittest.mock import patch

from homeassistant.core import HomeAssistant, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
import pytest

from custom_components.lena import wardrobe

from .test_lena import ordinary_day, setup

ALL = {
    *wardrobe.HOLIDAYS.values(),
    *(dress for _, _, dress in wardrobe.SEASONS),
    *("easter", "memorial-day", "independence-day", "thanksgiving"),
    *(wardrobe.EVERY_DAY, wardrobe.PAJAMAS, wardrobe.SWIMMING),
}


@pytest.mark.parametrize(
    ("day", "country", "dress"),
    [
        (date(2026, 12, 31), "US", "new-years-eve"),
        (date(2027, 1, 1), "DE", "new-years-eve"),
        (date(2027, 1, 2), "US", None),
        (date(2027, 2, 14), "US", "valentines-day"),
        (date(2027, 3, 17), "US", "st-patricks-day"),
        (date(2027, 3, 28), "US", "easter"),
        (date(2028, 4, 16), "GB", "easter"),
        (date(2027, 5, 31), "US", "memorial-day"),
        (date(2027, 5, 24), "US", None),
        (date(2027, 5, 31), "GB", None),
        (date(2027, 7, 4), "US", "independence-day"),
        (date(2027, 7, 4), "FR", None),
        (date(2027, 7, 4), None, None),
        (date(2027, 10, 31), "US", "halloween"),
        (date(2027, 11, 25), "US", "thanksgiving"),
        (date(2027, 11, 18), "US", None),
        (date(2027, 12, 23), "US", None),
        (date(2027, 12, 24), "US", "christmas"),
        (date(2027, 12, 25), "US", "christmas"),
        (date(2027, 12, 26), "US", None),
    ],
)
def test_holidays(day: date, country: str | None, dress: str | None) -> None:
    """Each has its dress on the day itself, and only where it's a holiday."""
    assert wardrobe.holiday(day, country) == dress


@pytest.mark.parametrize(
    "plan",
    [
        "Pool day!",
        "Swim lessons",
        "Swimming with Sam",
        "Beach",
        "day at the ocean",
        "Water park",
        "Pool party at Kim's",
        "snorkeling",
    ],
)
def test_swimming(plan: str) -> None:
    """How people write it."""
    assert wardrobe.swims(["Dentist", plan])


@pytest.mark.parametrize(
    "plan",
    [
        "Carpool",
        "car pool with Kim",
        "Pool guy",
        "pool cleaning",
        "Pool table delivery",
        "Long Beach office",
        "12 Beach Street",
        "Dentist",
        "Whirlpool repair",
    ],
)
def test_not_swimming(plan: str) -> None:
    """What only sounds like it."""
    assert not wardrobe.swims([plan])


def test_seasons() -> None:
    """Now and then in its season, the other way around south of the equator, and never in winter."""
    days = [date(2027, 1, 1) + timedelta(days=n) for n in range(365)]
    worn = {day: dress for day in days if (dress := wardrobe.for_season(day, southern=False))}
    assert {day.month for day, dress in worn.items() if dress == "woodland"} == {3, 4, 5}
    assert {day.month for day, dress in worn.items() if dress == "sunburst"} == {6, 7, 8}
    assert {day.month for day, dress in worn.items() if dress == "forest"} == {9, 10, 11}
    assert 45 < len(worn) < 92  # of 275
    south = {day.month for day in days if wardrobe.for_season(day, southern=True) == "sunburst"}
    assert south == {12, 1, 2}


def test_what_comes_first() -> None:
    """Asleep before a holiday, a holiday before the beach, and her fairy dress when there's nothing else."""

    def first(day: date, *, asleep: bool = False, plans: tuple[str, ...] = ()) -> str:
        return wardrobe.choose(day, asleep=asleep, plans=plans, country="US", southern=False)[0]

    fourth = date(2027, 7, 4)
    assert first(fourth, asleep=True, plans=("Beach",)) == "pajamas"
    assert first(fourth, plans=("Beach",)) == "independence-day"
    assert first(date(2027, 1, 20), plans=("Beach",)) == "ocean-swimming"
    assert first(date(2027, 1, 20)) == "fairy-dress"


def calendar(hass: HomeAssistant, day: datetime, *plans: str) -> list[int]:
    """A calendar with these on that day and "Beach" the day after; returns a list with one entry for every time it's read."""
    asked: list[int] = []
    hass.states.async_set("calendar.family", "off")

    async def events(call) -> dict:
        asked.append(1)
        here = [
            {
                "start": (day + timedelta(hours=10)).isoformat(),
                "end": (day + timedelta(hours=12)).isoformat(),
                "summary": p,
            }
            for p in plans
        ]
        after = (day + timedelta(days=1)).date()
        beach = {"start": after.isoformat(), "end": (after + timedelta(days=1)).isoformat(), "summary": "Beach"}
        return {"calendar.family": {"events": [*here, beach]}}

    hass.services.async_register("calendar", "get_events", events, supports_response=SupportsResponse.ONLY)
    return asked


@pytest.fixture
def plain_day(hass: HomeAssistant, freezer, monkeypatch: pytest.MonkeyPatch) -> datetime:
    """Eleven in the morning on a day with no holiday and no season's dress, whatever day it really is; returns its
    start.
    """
    monkeypatch.setattr(wardrobe, "SEASONS", ())
    day = ordinary_day(hass)
    while wardrobe.holiday(day.date(), "US"):
        day += timedelta(days=1)
    freezer.move_to(day + timedelta(hours=11))
    return day


async def test_from_the_calendar(hass: HomeAssistant, plain_day: datetime, freezer) -> None:
    """Today's plans count and tomorrow's don't, and the calendars aren't asked for every display."""
    entry = await setup(hass)
    hers = entry.runtime_data.wardrobe
    with patch.object(entry.runtime_data.whereabouts, "asleep", return_value=False):
        assert await hers.outfit(ALL) == "fairy-dress"  # there's no calendar
        asked = calendar(hass, plain_day, "Dentist")
        freezer.tick(wardrobe.CALENDARS_AGAIN)
        assert await hers.outfit(ALL) == "fairy-dress"
        assert await hers.outfit(ALL) == "fairy-dress"
        assert len(asked) == 1
        calendar(hass, plain_day, "Dentist", "Pool with the kids")
        freezer.tick(wardrobe.CALENDARS_AGAIN)
        assert await hers.outfit(ALL) == "ocean-swimming"
        assert await hers.outfit(ALL - {"ocean-swimming"}) == "fairy-dress"
    with patch.object(entry.runtime_data.whereabouts, "asleep", return_value=True):
        assert await hers.outfit(ALL) == "pajamas"


async def test_always_something(hass: HomeAssistant, plain_day: datetime, freezer) -> None:
    """A calendar that fails, or a wardrobe without her usual ones."""
    entry = await setup(hass)
    hers = entry.runtime_data.wardrobe
    hass.states.async_set("calendar.family", "off")

    async def broken(call) -> None:
        raise HomeAssistantError("no")

    hass.services.async_register("calendar", "get_events", broken, supports_response=SupportsResponse.ONLY)
    with patch.object(entry.runtime_data.whereabouts, "asleep", return_value=False):
        assert await hers.outfit(ALL) == "fairy-dress"
        assert await hers.outfit({"tutu", "cape"}) == "cape"
        assert await hers.outfit(()) is None
    assert dt_util.now().date() == plain_day.date()
