"""What's normal in this house, and when something clearly isn't: the rules behind unusual.py, as plain functions with no
Home Assistant in them, so they can be read in one place and tried on made-up weeks (tests/home-assistant/tests/
test_normal.py).

She compares with the most extreme of the last four weeks, not with an average, and leaves room beyond that. A house has
dozens of things she could remark on, so a rule that's wrong once a month for each of them would have her speaking up
every day. Whatever happened once in those four weeks is normal here, which is also how she learns from a false alarm.

A day is kept as a small summary ([summary]), because Home Assistant's recorder keeps ten days unless told otherwise:

    longest   {entity: minutes} the longest it was open or on, for everything the recorder knew that day (0: never)
    doors     [minutes past midnight] when a door to outside opened
    empty     minutes nobody was home
    stirred   [entity] what moved or opened while nobody was home
    first     minutes past midnight when somebody first stirred after EARLIEST, None when nobody did or was home
"""

from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime, timedelta, tzinfo
from typing import Any

LEARN_DAYS = 28  # how far back normal goes
WATCH_DAYS = 14  # known for at least this long before she says anything about it

type Period = tuple[datetime, datetime | None]  # from, until (None: still)
type Day = dict[str, Any]

# Being out: phones say so late, and someone leaving still sets off the sensors behind them.
LEFT_MINUTES = 10  # this long after the last one left, nobody's home
BACK_MINUTES = 5  # a door this shortly before someone's phone says they're home was them

EARLIEST = 4 * 60  # a day begins at 4 AM: moving about before that is a short night, not a morning
DAY_MINUTES = 24 * 60


def _minutes(delta: timedelta) -> int:
    return int(delta.total_seconds() // 60)


def _clock(moment: datetime, tz: tzinfo) -> int:
    """Minutes past midnight on the wall."""
    local = moment.astimezone(tz)
    return local.hour * 60 + local.minute


def empty_times(home: Iterable[Sequence[Period]], start: datetime, end: datetime) -> list[tuple[datetime, datetime]]:
    """When nobody was home between [start] and [end], from when each person was. The first LEFT_MINUTES and the last
    BACK_MINUTES of each time are left out: that's people leaving and coming in.
    """
    spans = sorted((max(b, start), min(e or end, end)) for person in home for b, e in person)
    out = []
    since = start
    for began, ended in [*spans, (end, end)]:
        if began > since:
            # At the edges of what's looked at nobody left or came in.
            first = since if since == start else since + timedelta(minutes=LEFT_MINUTES)
            last = began if began == end else began - timedelta(minutes=BACK_MINUTES)
            if last > first:
                out.append((first, last))
        since = max(since, ended)
    return out


def summary(
    start: datetime,
    end: datetime,
    tz: tzinfo,
    periods: Mapping[str, Sequence[Period]],
    doors: Iterable[str],
    empty: Sequence[tuple[datetime, datetime]],
) -> Day:
    """One day in short, from [start] to [end]. [periods]: when each thing was open, on or moving, for everything the
    recorder knew, with the day before in it, so what was open overnight is seen whole. [doors]: which of them are doors
    to outside. [empty]: when nobody was home.
    """
    doors = set(doors)
    longest, opened, stirred = {}, set(), set()
    first: datetime | None = None
    morning = start + timedelta(minutes=EARLIEST)
    for entity_id, times in periods.items():
        today = [(b, e) for b, e in times if b < end and (e is None or e > start)]
        longest[entity_id] = max((_minutes(min(e or end, end) - b) for b, e in today), default=0)
        for began, _ in today:
            if began < start:
                continue
            if entity_id in doors:
                opened.add(_clock(began, tz))
            if any(gone <= began < back for gone, back in empty):
                stirred.add(entity_id)
            if began >= morning and (first is None or began < first):
                first = began
    if any(gone <= morning < back for gone, back in empty):
        first = None  # nobody was there to get up
    return {
        "longest": longest,
        "doors": sorted(opened),
        "empty": sum(_minutes(back - gone) for gone, back in empty),
        "stirred": sorted(stirred),
        "first": None if first is None else _clock(first, tz),
    }


def known(days: Iterable[Day], entity_id: str) -> int:
    """How many days the recorder knew this thing."""
    return sum(1 for day in days if entity_id in day["longest"])


# ---- Open, or on, for far longer than it ever is ---------------------------------------------------

OPEN_AT_LEAST = 30  # minutes: whatever the habit, this long isn't remarkable
COLD_AT_LEAST = 10  # except for a fridge's or freezer's own door
OFTEN_LEFT = 12 * 60  # something that's sometimes left like that for half a day may be


def too_long(days: Sequence[Day], entity_id: str, cold: bool = False) -> int | None:
    """After how many minutes open or on it's clearly unusual: two and a half times the longest in four weeks, and at
    least half an hour more. None when she doesn't know it long enough, or it's often left that way.
    """
    if known(days, entity_id) < WATCH_DAYS:
        return None
    longest = max(int(day["longest"].get(entity_id, 0)) for day in days)
    if longest >= OFTEN_LEFT:
        return None
    least = COLD_AT_LEAST if cold else OPEN_AT_LEAST
    return max(int(2.5 * longest), longest + least)


def longest(days: Iterable[Day], entity_id: str) -> int:
    """The longest it was open or on, in minutes."""
    return max((int(day["longest"].get(entity_id, 0)) for day in days), default=0)


# ---- A door at an hour when none ever opens --------------------------------------------------------

ODD_HOUR = 60  # minutes on either side that count as the same hour


def odd_hour(days: Sequence[Day], minute: int) -> bool:
    """Whether no door to outside has opened within an hour of this time of day in four weeks."""
    if len(days) < WATCH_DAYS:
        return False

    def apart(other: int) -> int:
        gap = abs(minute - other)
        return min(gap, DAY_MINUTES - gap)  # 11:40 PM and 12:20 AM are 40 minutes apart

    return all(apart(other) > ODD_HOUR for day in days for other in day["doors"])


# ---- Something moving while nobody's home ----------------------------------------------------------

EMPTY_DAYS = 4  # nobody home on at least this many days
EMPTY_MINUTES = 10 * 60  # and this long in all, before she knows what an empty house is like


def never_when_empty(days: Sequence[Day], entity_id: str) -> bool:
    """Whether this sensor has stayed quiet every time nobody was home. Anything that moves about then (a pet, a robot
    vacuum, someone without a phone, a cleaner once a week) makes it normal.
    """
    if known(days, entity_id) < WATCH_DAYS:
        return False
    out = [int(day["empty"]) for day in days if day["empty"] and entity_id in day["longest"]]
    if len(out) < EMPTY_DAYS or sum(out) < EMPTY_MINUTES:
        return False
    return not any(entity_id in day["stirred"] for day in days)


# ---- Nobody up yet ---------------------------------------------------------------------------------

STILL_MARGIN = 90  # minutes past the latest morning in four weeks
STILL_UNTIL = 15 * 60  # by mid-afternoon it's no longer about getting up


def still_by(days: Sequence[Day]) -> int | None:
    """The time of day (in minutes) by which somebody has always stirred, with room beyond it, weekends and holidays
    included. None when she doesn't know enough mornings, or they're sometimes so late that it says nothing.
    """
    firsts = [int(day["first"]) for day in days if day["first"] is not None]
    if len(firsts) < WATCH_DAYS:
        return None
    by = max(firsts) + STILL_MARGIN
    return by if by < STILL_UNTIL else None


# ---- A temperature that it never is ----------------------------------------------------------------

BAND_ROWS = WATCH_DAYS * 20  # hours of it she needs
MARGIN_C = 3.0
MARGIN_F = 5.4


def band(means: Sequence[float], margin: float) -> tuple[float, float] | None:
    """Below and above which a temperature is clearly unusual, from its hourly averages: outside everything in four
    weeks by [margin], or by half of how much it moves about anyway.
    """
    if len(means) < BAND_ROWS:
        return None
    low, high = min(means), max(means)
    room = max(margin, (high - low) / 2)
    return low - room, high + room


# ---- What the meters say ---------------------------------------------------------------------------

type Hours = Sequence[float]  # what was used in each hour of a day, from midnight

USED_FACTOR = 1.6  # times the most by this time of day in four weeks
USED_SHARE = 0.75  # and at least this much of an ordinary whole day


def used_too_much(before: Sequence[Hours], today: Hours) -> tuple[float, float] | None:
    """(used so far today, the most by this time in four weeks) when today is far beyond it, else None. Early in the
    day a little is a lot, so it also has to be most of an ordinary day's use already.
    """
    if len(before) < WATCH_DAYS:
        return None
    now = sum(today)
    most = max(sum(day[: len(today)]) for day in before)
    ordinary = sorted(sum(day) for day in before)[len(before) // 2]
    return (now, most) if ordinary > 0 and now > USED_FACTOR * most and now >= USED_SHARE * ordinary else None


def runs(hours: Sequence[bool]) -> list[int]:
    """How long each run of True is."""
    out, run = [], 0
    for on in [*hours, False]:
        if on:
            run += 1
        elif run:
            out.append(run)
            run = 0
    return out


def last_run(hours: Sequence[bool]) -> int:
    """How long it has been True until now."""
    run = 0
    for on in reversed(hours):
        if not on:
            break
        run += 1
    return run


FLOWS_ALWAYS = 16  # hours: water that sometimes runs this long without a break (a leaky meter, a pool) says nothing
FLOWS_AT_LEAST = 6


def usual_flow(before: Sequence[float]) -> int | None:
    """The longest water ran without one dry hour, in hours, from what was used each hour. None when she doesn't know
    enough, or it sometimes hardly stops anyway.
    """
    if len(before) < BAND_ROWS:
        return None
    most = max(runs([used > 0 for used in before]), default=0)
    return most if most < FLOWS_ALWAYS else None


def never_stops(most: int, now: Sequence[float]) -> int | None:
    """For how many hours water has been running without a dry one, when that's far longer than ever: a toilet or a
    pipe. [now] is what was used each hour, up to the last whole one.
    """
    run = last_run([used > 0 for used in now])
    return run if run >= max(FLOWS_AT_LEAST, most + 3, most * 1.5) else None


IDLE_WATTS = 1.0  # a plug with nothing running still says a little
IDLE_USUAL = 3  # hours: a freezer rests between runs, but never longer than this


def usual_rest(peaks: Sequence[float]) -> int | None:
    """The longest something that's always on rested, in whole hours, from its highest power in each hour. None when it
    isn't something that's always on.
    """
    if len(peaks) < BAND_ROWS:
        return None
    rest = max(runs([peak <= IDLE_WATTS for peak in peaks]), default=0)
    return rest if rest <= IDLE_USUAL else None


def stopped(rest: int, peaks: Sequence[float]) -> int | None:
    """For how many hours something that's always on has had no power, when that's far longer than it ever rests."""
    run = last_run([peak <= IDLE_WATTS for peak in peaks])
    return run if run >= 2 * rest + 2 else None
