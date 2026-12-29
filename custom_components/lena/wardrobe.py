"""What her 3D figure wears (figure.py has the outfits themselves): one outfit for all displays, since there's one of her.

The first of these that fits, of the outfits there are:

1. While she's asleep, and at night, her pajamas.
2. On a holiday with a dress of its own, that one (holiday).
3. On a day with swimming, the beach or the like on any of the house's calendars, what she swims in (SWIM).
4. Now and then in spring, summer and fall, that season's dress (SEASONS): the same days on every display, and always the
   same ones, so she doesn't change when Home Assistant restarts.
5. Her fairy dress.
"""

import asyncio
from collections.abc import Collection
from datetime import date, datetime, timedelta
import logging
import re
from typing import TYPE_CHECKING
import zlib

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from . import brain
from .replies import as_dict, as_list, as_str

if TYPE_CHECKING:
    from .core import LenaCore  # core.py loads this module

_LOGGER = logging.getLogger(__name__)

EVERY_DAY = "fairy-dress"
PAJAMAS = "pajamas"
SWIMMING = "ocean-swimming"

# The days with a dress of their own that are the same everywhere: (month, day).
HOLIDAYS = {
    (1, 1): "new-years-eve",
    (2, 14): "valentines-day",
    (3, 17): "st-patricks-day",
    (10, 31): "halloween",
    (12, 24): "christmas",
    (12, 25): "christmas",
    (12, 31): "new-years-eve",
}

# The first and the last month of a season north of the equator, and its dress.
SEASONS = ((3, 5, "woodland"), (6, 8, "sunburst"), (9, 11, "forest"))
# In its season she wears it on one day out of so many.
NOW_AND_THEN = 4

# Plans to go swimming, as people write them on a calendar; not a car pool, somebody who cleans the pool, or a town.
SWIM = re.compile(
    r"\b(?:swim(?:s|ming)?|beach(?! (?:street|st|road|rd|avenue|ave|house|boulevard|blvd)\b)|ocean(?!['’]s)|seaside|snorkel\w*|surfing"
    r"|water ?park|splash ?(?:pad|park)|pool(?! (?:table|hall|guy|clean\w*|service|maintenance|repair|inspection|chemicals|install\w*)\b))\b",
    re.IGNORECASE,
)
NOT_SWIM = re.compile(
    r"\b(?:car ?pool\w*|(?:long|palm|virginia|daytona|myrtle|miami|newport|huntington) beach)\b", re.IGNORECASE
)

# How long what the calendars said is good for: somebody adds a day at the beach that same morning.
CALENDARS_AGAIN = timedelta(minutes=15)


def holiday(day: date, country: str | None) -> str | None:
    """The dress for the holiday on this day, or None. Some are on that day only in the United States (and Canada)."""
    if dress := HOLIDAYS.get((day.month, day.day)):
        return dress
    if day == brain.easter(day.year):
        return "easter"
    if "Thanksgiving" in brain.holidays(day, country):
        return "thanksgiving"
    if (country or "").upper() == "US":
        if (day.month, day.day) == (7, 4):
            return "independence-day"
        if day.month == 5 and day.weekday() == 0 and (day + timedelta(days=7)).month == 6:  # the last Monday
            return "memorial-day"
    return None


def for_season(day: date, southern: bool) -> str | None:
    """The season's dress, on the days in it when she feels like it; None on the others, and in winter."""
    if zlib.crc32(day.isoformat().encode()) % NOW_AND_THEN:
        return None
    month = (day.month + 5) % 12 + 1 if southern else day.month
    return next((dress for first, last, dress in SEASONS if first <= month <= last), None)


def swims(plans: Collection[str]) -> bool:
    """Whether one of the day's plans is to go swimming."""
    return any(SWIM.search(NOT_SWIM.sub("", plan)) for plan in plans)


def choose(day: date, *, asleep: bool, plans: Collection[str], country: str | None, southern: bool) -> list[str]:
    """What she'd wear, what she'd like best first: not every outfit has to be there."""
    wishes = [
        PAJAMAS if asleep else None,
        holiday(day, country),
        SWIMMING if swims(plans) else None,
        for_season(day, southern),
        EVERY_DAY,
    ]
    return [wish for wish in wishes if wish]


class Wardrobe:
    """What she wears now, and what the calendars say about today."""

    def __init__(self, hass: HomeAssistant, core: LenaCore) -> None:
        """Nothing is read until a display asks."""
        self.hass = hass
        self.core = core
        self._plans: list[str] = []
        self._read: datetime | None = None
        self._reading = asyncio.Lock()

    async def outfit(self, there: Collection[str]) -> str | None:
        """The one of the outfits [there] are that she wears now; None when there are none."""
        if not there:
            return None
        wishes = choose(
            dt_util.now().date(),
            asleep=self.core.whereabouts.asleep(),
            plans=await self._today(),
            country=self.hass.config.country,
            southern=self.core.around.southern,
        )
        return next((wish for wish in wishes if wish in there), min(there))

    async def _today(self) -> list[str]:
        """What's on any calendar today, the whole day, looked up again after CALENDARS_AGAIN."""
        async with self._reading:  # every display asks in the same minute
            now = dt_util.now()
            if self._read is None or now - self._read >= CALENDARS_AGAIN or now.date() != self._read.date():
                self._read = now
                self._plans = await self._ask(now.date())
        return self._plans

    async def _ask(self, day: date) -> list[str]:
        if not (calendars := self.hass.states.async_entity_ids("calendar")):
            return []
        start = dt_util.start_of_local_day()
        try:
            async with asyncio.timeout(10):
                reply = await self.hass.services.async_call(
                    "calendar",
                    "get_events",
                    {"entity_id": calendars, "start_date_time": start, "end_date_time": start + timedelta(days=1)},
                    blocking=True,
                    return_response=True,
                )
            tz = dt_util.get_default_time_zone()
            return [
                as_str(event.get("summary"))
                for calendar in as_dict(reply).values()
                for event in map(as_dict, as_list(as_dict(calendar).get("events")))
                if brain.on_day(str(event.get("start")), str(event.get("end")), day, tz)
            ]
        except Exception:  # noqa: BLE001 - she wears something else then
            _LOGGER.debug("Couldn't read today's calendars for what she wears", exc_info=True)
            return []
