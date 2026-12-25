"""What's normal, and what clearly isn't (normal.py): each rule at its edges, and made-up months of a lively house, in
which she should hardly ever speak up.
"""

from collections import Counter
from datetime import UTC, datetime, timedelta
import random

from custom_components.lena import normal

START = datetime(2026, 3, 2, tzinfo=UTC)
BACK, HALL = "binary_sensor.back_door", "binary_sensor.hall_motion"


def _at(hours: float) -> datetime:
    return START + timedelta(hours=hours)


def _day(**more) -> normal.Day:
    """An ordinary day: the back door open for up to 10 minutes, three hours with nobody home, up at 7."""
    return {
        "longest": {BACK: 10, HALL: 5},
        "doors": [7 * 60, 18 * 60],
        "empty": 180,
        "stirred": [],
        "first": 7 * 60,
        **more,
    }


def test_empty_times() -> None:
    """Nobody's home when each of them is out, without the minutes of leaving and of coming back."""
    alex = [(_at(-24), _at(8)), (_at(17), None)]
    sam = [(_at(-24), _at(9)), (_at(12), _at(13)), (_at(18), _at(20))]
    assert normal.empty_times([alex, sam], _at(0), _at(24)) == [
        (_at(9) + timedelta(minutes=10), _at(12) - timedelta(minutes=5)),
        (_at(13) + timedelta(minutes=10), _at(17) - timedelta(minutes=5)),
    ]
    assert normal.empty_times([[(_at(-5), _at(30))]], _at(0), _at(24)) == []
    # Away all day: nobody left or came back, so nothing's left out.
    assert normal.empty_times([[(_at(-50), _at(-30))]], _at(0), _at(24)) == [(_at(0), _at(24))]
    # Out for ten minutes isn't out.
    assert normal.empty_times([[(_at(0), _at(8)), (_at(8.2), None)]], _at(0), _at(24)) == []


def test_a_day_in_short() -> None:
    """What was open overnight is seen whole, night-time moving about isn't the morning, and what moved in the empty
    house is noted.
    """
    periods = {
        BACK: [(_at(-3), _at(1)), (_at(9), _at(9.1)), (_at(23), None)],
        HALL: [(_at(2), _at(2.1)), (_at(7.5), _at(7.6)), (_at(12), _at(12.1))],
        "lock.shed": [],
    }
    day = normal.summary(_at(0), _at(24), UTC, periods, [BACK], [(_at(11), _at(13))])
    assert day == {
        "longest": {BACK: 240, HALL: 6, "lock.shed": 0},
        "doors": [9 * 60, 23 * 60],
        "empty": 120,
        "stirred": [HALL],
        "first": 7 * 60 + 30,
    }
    # Nobody was home when the day began, so nobody got up.
    assert normal.summary(_at(0), _at(24), UTC, periods, [BACK], [(_at(0), _at(6))])["first"] is None


def test_open_for_too_long() -> None:
    """Far beyond the longest, once she knows it; never for what's often left open."""
    days = [_day() for _ in range(14)]
    assert normal.too_long(days[:13], BACK) is None
    assert normal.too_long(days, BACK) == 40
    assert normal.too_long([*days, _day(longest={BACK: 60})], BACK) == 150
    assert normal.too_long(days, BACK, cold=True) == 25
    assert normal.too_long([*days, _day(longest={BACK: 13 * 60})], BACK) is None
    assert normal.longest(days, BACK) == 10


def test_odd_hours() -> None:
    """An hour at which no door opens, around midnight too."""
    days = [_day(doors=[7 * 60, 23 * 60 + 40]) for _ in range(14)]
    assert not normal.odd_hour(days[:13], 3 * 60)
    assert normal.odd_hour(days, 3 * 60)
    assert not normal.odd_hour(days, 20)  # 12:20 AM is 40 minutes from 11:40 PM
    assert not normal.odd_hour([*days, _day(doors=[3 * 60 + 30])], 3 * 60)


def test_never_when_empty() -> None:
    """Quiet whenever nobody's home, often enough to say so; a robot vacuum makes it normal."""
    days = [_day() for _ in range(14)]
    assert normal.never_when_empty(days, HALL)
    assert not normal.never_when_empty(days, "binary_sensor.new")
    assert not normal.never_when_empty([_day(empty=0) for _ in range(14)], HALL)
    assert not normal.never_when_empty([*days, _day(stirred=[HALL])], HALL)


def test_nobody_up_yet() -> None:
    """Later than the latest morning, and nothing when mornings can be anything."""
    days = [_day(first=7 * 60 + n) for n in range(14)]
    assert normal.still_by(days) == 7 * 60 + 13 + 90
    assert normal.still_by([_day(first=None), *days[:13]]) is None
    assert normal.still_by([*days, _day(first=14 * 60)]) is None


def test_temperatures() -> None:
    """A freezer has little room, something that moves about more has more."""
    assert normal.band([-18.0] * 100, 3) is None
    assert normal.band([-19.0, -17.0] * 200, 3) == (-22.0, -14.0)
    assert normal.band([10.0, 30.0] * 200, 3) == (0.0, 40.0)


def test_used_too_much() -> None:
    """Far beyond the most by this hour, and only once it's a day's worth."""
    before = [[1.0] * 24 for _ in range(14)]
    assert normal.used_too_much(before[:13], [3.0] * 12) is None
    assert normal.used_too_much(before, [3.0] * 12) == (36.0, 12.0)
    assert normal.used_too_much(before, [1.5] * 24) is None
    assert normal.used_too_much(before, [5.0] * 2) is None  # five times as much, but it's 2 AM
    assert normal.used_too_much([[0.0] * 24] * 14, [1.0] * 3) is None


def test_water_that_never_stops() -> None:
    """Hours on end when it always had a dry hour."""
    before = ([0.0] * 20 + [5.0] * 4) * 20
    assert normal.usual_flow(before[:100]) is None
    assert normal.usual_flow(before) == 4
    assert normal.usual_flow(([0.0] * 4 + [5.0] * 20) * 20) is None
    assert normal.never_stops(4, [0.0] + [0.1] * 6) is None
    assert normal.never_stops(4, [0.0] + [0.1] * 7) == 7
    assert normal.never_stops(4, [0.1] * 7 + [0.0]) is None


def test_always_on_that_stopped() -> None:
    """A freezer that rests for an hour at most; a lamp isn't always on."""
    freezer = [90.0, 0.0, 85.0, 88.0] * 100
    assert normal.usual_rest(freezer) == 1
    assert normal.usual_rest(freezer[:200]) is None
    assert normal.usual_rest(([0.0] * 18 + [60.0] * 6) * 20) is None
    assert normal.stopped(1, [90.0, 0.0, 0.0, 0.0]) is None
    assert normal.stopped(1, [90.0, 0.0, 0.0, 0.0, 0.0]) == 4


# ---- A lively house ------------------------------------------------------------------------------


def _house(seed: int, days: int) -> tuple[dict[str, list], list[list]]:
    """Two people who come and go, sleep in, stay up late and leave doors open, with phones that say so late."""
    rng = random.Random(seed)
    things: dict[str, list] = {k: [] for k in ("front", "back", "garage", "hall", "kitchen")}
    home: list[list] = [[], []]
    since = [START, START]
    for n in range(days):
        day = START + timedelta(days=n)
        weekend = day.weekday() >= 5
        up = day + timedelta(hours=7 + (rng.expovariate(0.8) if weekend else rng.gauss(0, 0.4)))
        bed = day + timedelta(hours=min(26, rng.gauss(23, 0.6)))
        for door, minutes, spread in (("front", 1, 0.8), ("back", 5, 1.3), ("garage", 5, 1)):
            for _ in range(rng.randint(1, 6)):
                at = up + (bed - up) * rng.random()
                things[door].append((at, at + timedelta(minutes=min(600, minutes * 2.718 ** rng.gauss(0, spread)))))
        for person in (0, 1):
            if rng.random() < 0.8:
                out = up + timedelta(hours=rng.uniform(0.8, 3))
                back = min(out + timedelta(hours=rng.uniform(1, 9)), bed)
                things["front"] += [(at, at + timedelta(minutes=1)) for at in (out, back)]
                home[person].append((since[person], out))
                since[person] = back + timedelta(minutes=rng.choice([0, 1, 2, 4]))
        at = up
        while at < bed:
            things[rng.choice(["hall", "kitchen"])].append((at, at + timedelta(minutes=1)))
            at += timedelta(minutes=1 + rng.expovariate(1 / 15))
    for person in (0, 1):
        home[person].append((since[person], None))
    gone = normal.empty_times(home, START, START + timedelta(days=days))
    return {k: sorted(p for p in v if not any(a <= p[0] < b for a, b in gone)) for k, v in things.items()}, home


def _alarms(things: dict[str, list], home: list[list], days: int) -> Counter[str]:
    """What the rules find on each day, knowing only the four weeks before it."""
    found: Counter[str] = Counter()
    known: list[normal.Day] = []
    doors = ["front", "back", "garage"]
    for n in range(days):
        start, end = START + timedelta(days=n), START + timedelta(days=n + 1)
        before = known[-normal.LEARN_DAYS :]
        today = {k: [p for p in v if p[0] < end and p[1] > start - timedelta(days=1)] for k, v in things.items()}
        empty = normal.empty_times(home, start, end)
        for door in doors:
            limit = normal.too_long(before, door)
            found["open"] += limit is not None and any(
                b >= start and e - b >= timedelta(minutes=limit) for b, e in today[door]
            )
        for thing, times in today.items():
            moved = any(b >= start and any(a <= b < z for a, z in empty) for b, _ in times)
            found["empty"] += moved and normal.never_when_empty(before, thing)
        day = normal.summary(start, end, UTC, today, doors, empty)
        by = normal.still_by(before)
        found["still"] += by is not None and day["first"] is not None and day["first"] >= by
        known.append(day)
    return found


def test_quiet_in_a_lively_house() -> None:
    """Six houses for four months each: about once a month at the most, over all of it."""
    found: Counter[str] = Counter()
    for seed in range(6):
        found += _alarms(*_house(seed, 120), 120)
    assert sum(found.values()) <= 6 * 4, found


def test_notices_in_a_lively_house() -> None:
    """In those same houses: a garage left open for the evening, movement while they're out, and a morning on which
    nobody gets up.
    """
    for seed in range(6):
        things, home = _house(seed, 41)
        known = [
            normal.summary(
                START + timedelta(days=n),
                START + timedelta(days=n + 1),
                UTC,
                {k: [p for p in v if p[1] > START + timedelta(days=n - 1)] for k, v in things.items()},
                ["front", "back", "garage"],
                normal.empty_times(home, START + timedelta(days=n), START + timedelta(days=n + 1)),
            )
            for n in range(12, 40)
        ]
        garage = normal.too_long(known, "garage")
        assert garage is not None and garage < 6 * 60
        assert normal.never_when_empty(known, "hall")
        by = normal.still_by(known)
        assert by is not None
        assert normal.odd_hour(known, 4 * 60)
