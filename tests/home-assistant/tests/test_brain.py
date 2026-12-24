"""Her decisions (brain.py), which need no Home Assistant: words for time, memory lines, routines, the seasons,
upkeep, photos and the rest of what she's told.
"""

from datetime import UTC, date, datetime, time, timedelta
import random
from zoneinfo import ZoneInfo

from custom_components.lena import brain
from custom_components.lena.brain import Catalog, Feelings
from custom_components.lena.core import load_catalog

NOW = datetime(2026, 12, 9, 15, 0)  # a Wednesday afternoon
WAKE, BED = time(6, 30), time(22, 30)
NEW_YORK = ZoneInfo("America/New_York")


def test_when_words() -> None:
    """When something happened, the way a person says it."""
    assert brain.when_words(NOW - timedelta(minutes=20), NOW) == "less than an hour ago"
    assert brain.when_words(NOW.replace(hour=9), NOW) == "this morning"
    assert brain.when_words(NOW.replace(hour=13), NOW) == "earlier this afternoon"
    assert brain.when_words(NOW.replace(hour=2), NOW) == "last night"
    evening = NOW.replace(hour=23, minute=30)
    assert brain.when_words(evening.replace(hour=22), evening) == "earlier tonight"
    yesterday = NOW - timedelta(days=1)
    assert brain.when_words(yesterday.replace(hour=2), NOW) == "the night before last"
    assert brain.when_words(yesterday.replace(hour=23), NOW) == "last night"
    assert brain.when_words(yesterday.replace(hour=10), NOW) == "yesterday morning"
    assert brain.when_words(NOW - timedelta(days=3), NOW) == "on Sunday"
    assert brain.when_words(NOW - timedelta(days=9), NOW) == "last week"
    assert brain.when_words(NOW - timedelta(days=30), NOW) == "4 weeks ago"
    assert brain.when_words(NOW - timedelta(days=90), NOW) == "3 months ago"


def test_talks() -> None:
    """A new conversation keeps the last one as "before"; during one, the time before it is what's said."""
    assert brain.talk_line("Alex", None, NOW) == "You're talking with Alex."
    first = brain.record_talk(None, NOW - timedelta(days=2))
    again = brain.record_talk(first, NOW)
    assert again["before"] == first["last"]
    assert brain.talk_line("Alex", again, NOW + timedelta(minutes=5)).endswith("you last talked on Monday.")
    still = brain.record_talk(again, NOW + timedelta(minutes=5))
    assert still["before"] == first["last"]  # the same conversation
    assert brain.talk_line("Alex", {"last": "not a time"}, NOW) == "You're talking with Alex."
    assert brain.talk_line("Alex", {"last": (NOW - timedelta(hours=3)).isoformat()}, NOW).endswith(
        "you last talked earlier this afternoon."
    )


def test_room_manner() -> None:
    """Softly in a bedroom at night, briefly elsewhere late, nothing during the day or without a room."""
    night = NOW.replace(hour=23, minute=45)
    assert brain.room_manner("Bedroom", True, night, WAKE, BED).startswith("You're in the Bedroom, a bedroom")
    assert brain.room_manner("Kitchen", False, night, WAKE, BED) == (
        "You're in the Kitchen and it's late: keep it short and low-key."
    )
    assert brain.room_manner("Kitchen", False, NOW, WAKE, BED) == ""
    assert brain.room_manner(None, True, night, WAKE, BED) == ""
    assert brain.quiet_now(True, night, WAKE, BED) and not brain.quiet_now(False, night, WAKE, BED)


def test_awake_hours_across_midnight() -> None:
    """A bedtime after midnight still counts the evening as awake."""
    assert brain.awake_hours(NOW.replace(hour=23), time(8), time(1))
    assert not brain.awake_hours(NOW.replace(hour=3), time(8), time(1))


def test_energy_pool() -> None:
    """Her energy follows her day: groggy after waking, drained near bedtime and at night."""
    assert brain.energy_pool(NOW.replace(hour=3), WAKE, BED) == ["Drained", "Drained", "Groggy"]
    assert brain.energy_pool(NOW.replace(hour=7), WAKE, BED) == ["Steady", "Groggy", "Groggy"]
    assert brain.energy_pool(NOW.replace(hour=21), WAKE, BED) == ["Steady", "Drained", "Drained"]
    assert brain.energy_pool(NOW.replace(hour=14), WAKE, BED) == ["Steady", "Steady", "Steady", "Wired"]
    assert brain.energy_pool(NOW.replace(hour=10), WAKE, BED) == ["Steady", "Steady", "Wired"]


def test_groggy_only_from_10_pm_to_9_am() -> None:
    """No hour in between can make her groggy, whatever her wake-up time and bedtime."""
    midnight = NOW.replace(hour=0)
    for wake, bed in ((WAKE, BED), (time(11), time(2)), (time(5), time(20))):
        for minute in range(24 * 60):
            at = midnight + timedelta(minutes=minute)
            assert ("Groggy" in brain.energy_pool(at, wake, bed)) == (at.hour >= 22 or at.hour < 9), (at, wake)
    # Sleeping in past nine, she wakes up steady.
    catalog = load_catalog()
    rng = random.Random(1)
    assert brain.morning(Feelings(), catalog, NOW.replace(hour=8, minute=59), [], None, rng).energy == "Groggy"
    assert brain.morning(Feelings(), catalog, NOW.replace(hour=9), [], None, rng).energy == "Steady"
    # At nine it's over, also as the reason for her mood; another reason and another energy stay.
    f = Feelings(energy="Groggy", mood_reason=brain.ENERGY_WHY["Groggy"])
    assert brain.properly_awake(f, catalog, NOW.replace(hour=8, minute=59)) == brain.Change()
    assert brain.properly_awake(f, catalog, NOW.replace(hour=9)) == brain.Change(energy="Steady", reason="")
    f.mood_reason = "It's raining."
    assert brain.properly_awake(f, catalog, NOW.replace(hour=9)) == brain.Change(energy="Steady")
    f.energy = "Wired"
    assert brain.properly_awake(f, catalog, NOW.replace(hour=9)) == brain.Change()


def test_energy_through_the_day() -> None:
    """By day she's mostly steady and sometimes wired."""
    catalog = load_catalog()
    rng = random.Random(1)
    seen: list[str] = []
    for _ in range(300):
        f = Feelings(energy="Steady", mood_since=NOW)
        for hour in range(9, 20):
            at = NOW.replace(hour=hour, minute=7)
            f.energy = brain.hourly(f, catalog, at, WAKE, BED, None, 1, 2, 3, 0, rng).energy or f.energy
            seen.append(f.energy)
    assert set(seen) == {"Steady", "Wired"}
    assert seen.count("Steady") > 1.5 * seen.count("Wired")


def test_wake_winner() -> None:
    """A phone in a hand wins, then the clearest voice, the surest wake word, the first claim."""
    assert brain.wake_winner([]) is None
    claims = [
        {"id": "kitchen", "level": 12.0, "score": 0.9, "order": 1},
        {"id": "hall", "level": 15.0, "score": 0.5, "order": 2},
    ]
    assert brain.wake_winner(claims) == "hall"
    assert brain.wake_winner([*claims, {"id": "phone", "level": 1, "handheld": True, "order": 3}]) == "phone"
    tie = [{"id": "a", "level": 10, "score": 0.5, "order": 2}, {"id": "b", "level": 10, "score": 0.5, "order": 1}]
    assert brain.wake_winner(tie) == "b"
    # A TV leaves it to a tablet in its own room, but not to one in another, nor to none.
    tv = {"id": "tv", "level": 30.0, "order": 0, "tv": True, "area": "kitchen"}
    assert brain.wake_winner([tv, *({**c, "area": c["id"]} for c in claims)]) == "kitchen"
    assert brain.wake_winner([tv, {**claims[1], "area": "hall"}]) == "tv"
    assert brain.wake_winner([{**tv, "area": None}, {**claims[0], "area": None}]) == "tv"


def test_match_name() -> None:
    """Exact (ignoring case and a note in brackets), then a unique first name; no guesses."""
    names = ["Alex Smith", "Yuki (dog)", "Sam Lee", "Sam Park"]
    assert brain.match_name("alex smith", names) == "Alex Smith"
    assert brain.match_name("yuki", names) == "Yuki (dog)"
    assert brain.match_name("Alex", names) == "Alex Smith"
    assert brain.match_name("Sam", names) is None  # two Sams
    assert brain.match_name("Jo", names) is None
    assert brain.match_name("  ", names) is None
    assert brain.match_name("Sam", ["", "Sam"]) == "Sam"


def test_follow_ups_and_memory_order() -> None:
    """Lines about the people here come first, then the household's, then the rest; a due follow-up for someone
    here is listed once, at the end.
    """
    today = date(2026, 12, 9)
    items = [
        {"summary": "Sam's sister lives in Ohio.", "about": "Sam"},
        {"summary": "The vet is on Friday.", "follow_up": "2026-12-08", "by": "Alex"},
        {"summary": "Alex likes it warm.", "about": "Alex"},
        {"summary": "Bins go out on Tuesday."},
        {"summary": "Old news.", "status": "completed"},
        {"summary": "Pineapple on pizza is fine.", "kind": "hers"},
    ]
    text = brain.remembered_items(items, ["Alex"], today)
    assert text.index("Alex likes it warm.") < text.index("Bins go out") < text.index("Sam's sister")
    assert "Old news." not in text and "Pineapple" not in text
    assert text.endswith(
        "Due to come back to, once and naturally if the moment fits (ask how it went):\n- The vet is on Friday."
    )
    assert text.count("The vet is on Friday.") == 1
    # Not due when it's long past, already asked, finished, or has no readable day.
    assert not brain.follow_up_due({"follow_up": "2026-12-01"}, today)
    assert not brain.follow_up_due({"follow_up": "2026-12-09", "asked": "yes"}, today)
    assert not brain.follow_up_due({"follow_up": "2026-12-09", "status": "completed"}, today)
    assert not brain.follow_up_due({"follow_up": "Friday"}, today)


def test_pick_hers() -> None:
    """Her own opinion offered longest ago, never one offered in the last few days; today's stays today's."""
    today = date(2026, 12, 9)
    old = {"summary": "Old joke.", "kind": "hers", "offered": "2026-11-01"}
    recent = {"summary": "Recent joke.", "kind": "hers", "offered": "2026-12-07"}
    never = {"summary": "New joke.", "kind": "hers"}
    assert brain.pick_hers([old, recent], today) is old
    assert brain.pick_hers([old, never], today) is never
    assert brain.pick_hers([recent], today) is None
    assert brain.pick_hers([{**recent, "offered": "2026-12-09"}, old], today)["summary"] == "Recent joke."
    assert brain.pick_hers([{**old, "status": "completed"}, {"summary": "fact"}], today) is None
    assert brain.pick_hers([{**old, "offered": "garbled"}], today)["summary"] == "Old joke."
    assert brain.hers_line(None) == ""
    assert brain.hers_line(old).endswith("Old joke.")


def test_afterglow() -> None:
    """A good or bad moment lingers for hours, fading; a moment without a reason, or that doesn't linger, leaves
    nothing.
    """
    assert brain.afterglow_of("Delighted", "  ", None, NOW) is None
    assert brain.afterglow_of("Worried", "A leak.", None, NOW) is None
    glow = brain.afterglow_of("Delighted", "Alex just got home after 3 days away.", NOW - timedelta(hours=2), NOW)
    assert glow is not None and glow["hours"] == 24
    assert brain.afterglow_strength(glow, NOW) > 0.9
    assert brain.afterglow_strength({"since": None, "hours": 5}, NOW) == 0.0
    faded = {**glow, "since": (NOW - timedelta(days=2)).isoformat()}
    assert brain.lingering([faded, glow], NOW) == [glow]
    line = brain.afterglow_line([glow], NOW)
    assert line == "Still with you from earlier this afternoon: you were delighted. (Alex got home after 3 days away.)"
    assert brain.afterglow_line([faded], NOW) == ""
    assert brain.afterglow_pull([glow, faded], NOW) == ["Fond", "Cheerful"]


def test_may_speak() -> None:
    """Never while busy or twice in half an hour; a worry always may; the rest wait out the night, Do not
    disturb and the day's budget.
    """
    args = {"spoken_today": 0, "daily": 6, "quiet": False, "busy": False, "do_not_disturb": False}
    assert brain.may_speak("welcome", NOW, None, **args)
    assert not brain.may_speak("welcome", NOW, None, **{**args, "busy": True})
    assert not brain.may_speak("worry", NOW, NOW - timedelta(minutes=10), **args)
    assert brain.may_speak("worry", NOW, None, **{**args, "quiet": True, "do_not_disturb": True})
    assert not brain.may_speak("welcome", NOW, None, **{**args, "do_not_disturb": True})
    assert not brain.may_speak("welcome", NOW, None, **{**args, "spoken_today": 6})


def test_routines() -> None:
    """A habit counts when it's on most days at about the same time; then it's late once past its margin."""
    start = date(2026, 11, 2)  # a Monday
    firsts: dict[date, int | None] = {}
    for n in range(14):
        day = start + timedelta(days=n)
        firsts[day] = (7 * 60 + n % 3) if day.weekday() < 5 else None
    learned = brain.learn_routine(firsts)
    assert learned["weekday"]["usual"] == 7 * 60 + 1 and "weekend" not in learned
    monday = datetime(2026, 11, 16, 7, 0)
    assert not brain.routine_late(learned, monday.replace(hour=7, minute=20), False)
    assert brain.routine_late(learned, monday.replace(hour=8), False)
    assert not brain.routine_late(learned, monday.replace(hour=8), True)  # seen today
    assert not brain.routine_late(learned, monday.replace(hour=13), False)  # too long ago to mention
    assert not brain.routine_late(learned, datetime(2026, 11, 15, 9), False)  # a Sunday: no weekend habit
    assert brain.routine_line("Coffee", learned, monday) == (
        "Not like most weekdays: Coffee usually happens around 7:01 AM, and it hasn't yet today."
    )
    scattered = {start + timedelta(days=n): (6 * 60 + 90 * (n % 4)) for n in range(14) if n % 7 < 5}
    assert brain.learn_routine(scattered) == {}
    assert brain.clock_words(0) == "12:00 AM" and brain.clock_words(13 * 60 + 5) == "1:05 PM"


def test_holidays_and_special_days() -> None:
    """Fixed holidays, Easter, Thanksgiving where it's kept; a calendar's name for a day wins over hers."""
    assert brain.holidays(date(2026, 12, 25)) == ["Christmas Day"]
    assert brain.holidays(date(2026, 4, 5)) == ["Easter Sunday"]
    assert brain.holidays(date(2026, 11, 26), "us") == ["Thanksgiving"]
    assert brain.holidays(date(2026, 10, 12), "CA") == ["Thanksgiving"]
    assert brain.holidays(date(2026, 11, 26), "GB") == []
    assert brain.merge_special(["Christmas", "Mum's birthday"], ["Christmas Day"]) == ["Christmas", "Mum's birthday"]
    assert brain.celebration_line([], True) == ""
    assert brain.celebration_line(["Christmas"], False) == "Today is special: Christmas."
    assert "first time you're talking today" in brain.celebration_line(["Christmas"], True)


def test_on_day() -> None:
    """All-day events count on each of their days; timed ones when they overlap the day."""
    day = date(2026, 11, 26)
    assert brain.on_day("2026-11-26", "2026-11-27", day, NEW_YORK)
    assert not brain.on_day("2026-11-27", "2026-11-27", day, NEW_YORK)
    assert brain.on_day("2026-11-25T23:00:00-05:00", "2026-11-26T01:00:00-05:00", day, NEW_YORK)
    assert not brain.on_day("2026-11-27T00:00:00", "2026-11-27T01:00:00", day, NEW_YORK)
    assert brain.on_day("2026-11-26T09:00:00", "2026-11-26T09:00:00", day, NEW_YORK)


def test_seasons() -> None:
    """Solstices and equinoxes by hemisphere, the clocks changing, the first frost's winter."""
    assert brain.season_days(date(2026, 12, 21), NEW_YORK) == ["the shortest day of the year (the winter solstice)"]
    assert brain.season_days(date(2026, 12, 21), NEW_YORK, southern=True) == [
        "the longest day of the year (the summer solstice)"
    ]
    assert brain.season_days(date(2026, 3, 7), NEW_YORK) == ["the clocks go forward an hour tonight"]
    assert brain.season_days(date(2026, 11, 1), NEW_YORK) == ["the clocks went back an hour last night"]
    assert brain.season_days(date(2026, 7, 1), UTC) == []
    assert brain.winter_of(date(2026, 12, 1)) == "2026-27" and brain.winter_of(date(2027, 2, 1)) == "2026-27"
    assert brain.winter_of(date(2026, 7, 1), southern=True) == "2026"
    assert brain.freezing(31, "°F") and not brain.freezing(33, "°F") and brain.freezing(0, "°C")
    assert brain.seasonal_line([]) == ""
    assert brain.seasonal_line(["the clocks go back an hour tonight"]).startswith("Today: The clocks go back")


def test_curiosity_music_shopping() -> None:
    """Who she'd ask about, how to pick music, the shopping list."""
    assert brain.curious_due(None, date(2026, 12, 9))
    assert not brain.curious_due("2026-12-08", date(2026, 12, 9))
    items = [{"about": "Alex", "summary": "x"}, {"about": "Alex", "summary": "y"}, {"about": "Sam", "summary": "z"}]
    assert brain.curious_subject("Alex", ["Alex", "Sam", "Yuki (dog)"], items) == "Yuki (dog)"
    assert "to get to know them better" in brain.curious_line("Alex", "Alex")
    assert "to get to know Sam better" in brain.curious_line("Alex", "Sam")
    assert "on the Kitchen's speaker" in brain.music_line("Kitchen")
    assert "on the speaker in the room they're in" in brain.music_line(None)
    assert brain.shopping_line("Groceries").startswith("Shopping list: Groceries.")
    assert brain.shopping_message("Aldi", ["milk"]) == "You're at Aldi. On the list: milk."
    many = [f"item {n}" for n in range(17)]
    assert brain.shopping_message("Aldi", many).endswith("item 13 and item 14, and 2 more.")


def test_upkeep() -> None:
    """Low batteries and filters, lowest first; brought up weekly, or at once when one's about to run out."""
    readings = [
        {"id": "a", "name": "Hall smoke alarm", "kind": "battery", "level": 15},
        {"id": "b", "name": "Door sensor battery", "kind": "battery", "level": None},
        {"id": "c", "name": "Purifier", "kind": "filter", "level": 2},
        {"id": "d", "name": "Remote", "kind": "battery", "level": 80},
    ]
    low = brain.upkeep_low(readings)
    assert [r["id"] for r in low] == ["c", "a", "b"]
    assert [brain.upkeep_words(r) for r in low] == [
        "Purifier filter 2%",
        "Hall smoke alarm battery 15%",
        "Door sensor battery low",
    ]
    assert brain.upkeep_critical(low[0]) and not brain.upkeep_critical(low[1]) and not brain.upkeep_critical(low[2])
    assert brain.upkeep_line([]) == ""
    lots = [{"id": str(n), "name": f"Sensor {n}", "kind": "battery", "level": 10} for n in range(8)]
    assert "(and 2 more)" in brain.upkeep_line(lots)
    today = date(2026, 12, 9)
    assert brain.upkeep_due(None, today, [], []) == []
    assert brain.upkeep_due("2026-12-08", today, low, []) == low  # about to run out, not yet told
    assert brain.upkeep_due("2026-12-08", today, low, ["c"]) == []  # told, and said this week
    assert brain.upkeep_due("2026-11-30", today, low, ["c"]) == low
    assert brain.upkeep_due("never", today, low[1:], []) == low[1:]


def test_photo_line() -> None:
    """What the photo shows, and that it's from this day years ago."""
    today = date(2026, 12, 9)
    assert brain.photo_line(None, today) == ""
    assert brain.photo_line({"taken": "garbled"}, today) == ""
    line = brain.photo_line(
        {"taken": "2021-12-09T10:00", "place": "Lisbon", "people": ["Alex", "Sam"], "description": "Tram"}, today
    )
    assert line.startswith(
        "On this display's screen right now: a photo from December 9, 2021, in Lisbon, with Alex and Sam."
    )
    assert "Its caption: Tram." in line and "taken on this day 5 years ago" in line
    assert "a year ago" in brain.photo_line({"taken": "2025-12-09", "people": ["Alex"]}, today)


def test_still_true_and_moods() -> None:
    """A mood's reason is kept true: weather news becomes how it is, then goes when the weather does; an empty
    house, everyone home and her energy only while they're so.
    """
    catalog = load_catalog()
    f = Feelings(mood="Gloomy", mood_reason=brain.WEATHER_STARTS["rain"], mood_since=NOW - timedelta(hours=2))
    assert brain.still_true(f, NOW, "rainy", True, 1, 2, "Steady") == brain.WEATHER_WHY["rain"]
    assert brain.still_true(f, NOW, "sunny", True, 1, 2, "Steady") == ""
    f.mood_reason = brain.HOUSE_EMPTY_WHY
    assert brain.still_true(f, NOW, None, True, 1, 2, "Steady") == ""
    f.mood_reason = brain.EVERYONE_HOME_WHY
    assert brain.still_true(f, NOW, None, True, 1, 2, "Steady") == ""
    f.mood_reason = brain.ENERGY_WHY["Groggy"]
    assert brain.still_true(f, NOW, None, True, 1, 2, "Steady") == ""
    assert brain.still_true(f, NOW, None, True, 1, 2, "Groggy") == brain.ENERGY_WHY["Groggy"]
    # The house pulls her mood one way or the other only when it's empty or full.
    assert brain._house_pull(0, 0) == ([], "")
    assert brain._house_pull(0, 2)[1] == brain.HOUSE_EMPTY_WHY
    assert brain._house_pull(2, 2)[1] == brain.EVERYONE_HOME_WHY
    assert brain._house_pull(1, 2) == ([], "")
    # An empty house makes her restless (unless she already is).
    assert brain.house_empty(Feelings(mood="Restless"), catalog, random.Random(1)) == brain.Change()
    assert brain.house_empty(Feelings(), catalog, random.Random(1)).mood_reason == brain.HOUSE_EMPTY_LONG_WHY
    # A worry that clears leaves her relieved only when it was the last one.
    worried = Feelings(moment="Worried")
    assert brain.worry_cleared(worried, catalog, "Leak sensor", 1) == brain.Change()
    assert brain.worry_cleared(worried, Catalog(), "Leak sensor", 0).moment == brain.NOTHING
    assert brain.worried(Catalog(), "Leak sensor", "moisture") == brain.Change()
    assert brain.worried(catalog, "Front door", None, "lock.front", "jammed").moment_reason == "Front door is jammed."
    assert brain.worried(catalog, "Garage", None, "cover.garage", "open").moment_reason == "Garage is open."
    assert brain.arrived(catalog, "Alex", 40, 4).moment_reason == "Alex just got home after 2 days away."


def test_describe() -> None:
    """Only her feelings now, with why when asked; an unknown mood falls back to the first one she has."""
    catalog = load_catalog()
    f = Feelings(mood="Nope", energy="Nope", moment="Delighted", moment_reason="Good news.")
    text = brain.describe(f, catalog, with_reasons=True, still="Still with you: something.")
    first = next(iter(catalog.moods))
    assert f"Mood: {first}." in text and "Energy:" not in text
    assert "Just now: Delighted." in text and "Why: Good news." in text and "Still with you: something." in text
    assert "Why:" not in brain.describe(f, catalog, with_reasons=False)
    assert brain._parse_iso(None) is None and brain._parse_iso("garbled") is None


def test_said_aloud() -> None:
    """What she said on her own lately, last three, quoted whole; nothing older than half an hour."""
    now = datetime(2026, 12, 19, 8, 0)
    said = [(now - timedelta(minutes=40), "old"), *((now - timedelta(minutes=m), f"line {m}") for m in (9, 5, 3, 1))]
    text = brain.said_aloud(said, now)
    assert "old" not in text and "line 9" not in text
    assert "- At 7:55 AM: «line 5»" in text and "«line 1»" in text
    assert brain.said_aloud([(now, "x" * 1200 + " «y»")], now).count("x") == brain.SAID_MAX
    assert brain.said_aloud([(now - timedelta(minutes=31), "gone")], now) == ""


def test_whats_on_films_and_time_left() -> None:
    """A film is told from a show, a channel is named, and how long is left counts the time since the player
    last said where it was.
    """
    now = datetime(2026, 12, 20, 20, 0, tzinfo=UTC)
    film = {
        "media_content_type": "movie",
        "media_title": "Heat",
        "media_duration": 10200,
        "media_position": 3600,
        "media_position_updated_at": (now - timedelta(minutes=10)).isoformat(),
    }
    line = brain.playing_line([{"name": "Lounge TV", "state": "playing", "attributes": film}], now)
    assert "«Lounge TV» (playing): the film «Heat» (1 h 40 min left)" in line
    assert "never spoil" in line
    paused = brain.playing_line([{"name": "TV", "state": "paused", "attributes": film}], now)
    assert "(1 h 50 min left)" in paused  # a paused player's position doesn't move
    news = {"media_channel": "BBC One", "media_content_type": "channel"}
    assert brain.playing_line([{"name": "TV", "state": "playing", "attributes": news}]).count("«BBC One» on") == 1
    assert brain.time_left({"media_duration": 600, "media_position": 590}, False, now) == ""
    assert brain.time_left({"media_duration": 600, "media_position": 0}, True, now) == "10 min"
    assert brain.time_left({"media_duration": 600, "media_position": 0, "media_position_updated_at": "x"}, True, now)
    assert brain.time_left({"media_title": "Heat"}, True, now) == ""
    assert brain.is_movie({"media_content_type": "video", "media_duration": 7200})
    assert not brain.is_movie({"media_duration": 7200, "media_series_title": "The Bear"})
    assert not brain.is_movie({"media_content_type": "music", "media_duration": 7200})
    assert not brain.is_movie({"media_content_type": "video", "media_duration": 600})
    assert brain.is_watching({"media_series_title": "The Bear"}) and brain.is_watching(news)
    assert not brain.is_watching({"media_content_type": "music", "media_title": "So What"})
