"""Whose turn is it (chores.py): noting who did a chore, turns, when one is due, and the light nudge."""

from datetime import datetime, time, timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import llm
from homeassistant.util import dt as dt_util
import pytest

from custom_components.lena import chores
from custom_components.lena.chores import ChoreError
from custom_components.lena.core import LenaCore
from custom_components.lena.runtime import loaded_core

from .test_briefing import _lena as lena_with_display, _say, _written
from .test_lena import context, ordinary_day, setup


async def _lena(hass: HomeAssistant, freezer) -> tuple[LenaCore, datetime]:
    """Lena at noon on an ordinary day; returns her core and the start of that day."""
    await setup(hass)
    day = ordinary_day(hass)
    freezer.move_to(day + timedelta(hours=12))
    core = loaded_core(hass)
    assert core is not None
    return core, day


async def _call(hass: HomeAssistant, **args: Any) -> llm.ToolResult:
    """Calls household_chores through her API, as her agent would."""
    api = await llm.async_get_api(hass, "lena", context())
    result = await api.async_call_tool(llm.ToolInput(tool_name="household_chores", tool_args=args))
    assert isinstance(result, llm.ToolResult)
    return result


async def test_who_did_it(hass: HomeAssistant, freezer) -> None:
    """ "I fed Yuki" is noted, asked about later, and said when someone just did it already."""
    core, day = await _lena(hass, freezer)
    noted = await _call(hass, action="done", chore="feed Yuki", who="sam")
    assert noted.data == {"noted": "feed Yuki", "by": "Sam"}
    freezer.move_to(day + timedelta(hours=13))
    assert "«feed Yuki» last done: 12:00 PM today by Sam" in core.context()
    again = core.chores.done("fed Yuki", None, "Alex")
    assert again["time_before"] == "12:00 PM today by Sam" and "already been done" in again["note"]
    core.chores.done("fed Yuki", "me", "Alex")  # said twice: once
    assert [e["who"] for e in core.chores.items[0]["log"]] == ["Alex", "Sam"]
    freezer.move_to(day + timedelta(days=1, hours=18))
    assert "last done: yesterday afternoon at 1:00 PM by Alex" in core.context()
    # Nobody known is talking: noted without a name.
    unknown = await _call(hass, action="done", chore="feed Yuki")
    assert unknown.data["by"] == "someone (you don't know who)" and "note" not in unknown.data
    assert "«feed Yuki» last done: 6:00 PM today" in core.context()
    undone = await _call(hass, action="undo", chore="feeding Yuki")
    assert undone.data["last_done"] == "yesterday afternoon at 1:00 PM by Alex"
    assert (await _call(hass, action="remove", chore="feed Yuki")).data == {"removed": "feed Yuki"}
    assert "chores" not in core.context()
    assert (await _call(hass, action="remove", chore="feed Yuki")).error
    assert (await _call(hass, action="undo", chore="feed Yuki")).error


async def test_turns(hass: HomeAssistant, freezer) -> None:
    """The turn goes to whoever comes after the one who did it, in turn or not; someone else doing it uses up a
    turn; taking it back gives the turn back.
    """
    core, _ = await _lena(hass, freezer)
    made = await _call(hass, action="set_up", chore="the dishes", turns=["alex", "Sam"])
    assert made.data["is"] == "last done: not yet that you know; turns: Alex and Sam, Alex is next"
    done = core.chores.done
    assert done("did the dishes", None, "Alex")["next_turn"] == "Sam"
    assert done("dishes", "Grandma", None)["next_turn"] == "Alex"
    assert done("dishes", "Sam", None)["next_turn"] == "Alex"  # out of turn
    core.chores.undo("dishes")
    assert core.chores.items[0]["next"] == "Alex"
    core.chores.undo("dishes")
    assert core.chores.items[0]["next"] == "Sam"
    core.chores.set_up("dishes", ["Alex"], None, None, None, None)
    assert core.chores.items[0]["next"] == "Alex" and len(core.chores.items) == 1


async def test_which_chore(hass: HomeAssistant, freezer) -> None:
    """The same chore in other words is that one; a different one is new; several are asked about."""
    core, _ = await _lena(hass, freezer)
    for name in ("Feed Yuki", "Take out the trash", "Take out the recycling", "Empty the dishwasher", "Mop the floor"):
        core.chores.done(name, "Sam", None)

    def found(said: str) -> str | None:
        chore = core.chores.find(said)
        return chore["name"] if chore else None

    assert found("fed yuki dinner") == "Feed Yuki"
    assert found("took the trash out") == "Take out the trash"
    assert found("emptied the dishwasher") == "Empty the dishwasher"
    assert found("mopped the floors") == "Mop the floor"
    assert found("walk Yuki") is None
    with pytest.raises(ChoreError, match="Which one: Take out the trash, Take out the recycling"):
        core.chores.find("take out")
    with pytest.raises(ChoreError, match="Say which chore"):
        core.chores.find("the")
    core.chores.items = [dict(core.chores.items[0], name=f"chore {n}") for n in range(chores.MAX_CHORES)]
    with pytest.raises(ChoreError, match="already keep 20"):
        core.chores.done("something else", None, None)


async def test_when_it_is_due(hass: HomeAssistant, freezer) -> None:
    """Twice a day, on weekdays, every so many days: late only once it's due and not done for that time."""
    core, day = await _lena(hass, freezer)
    await _call(hass, action="set_up", chore="feed Yuki", times=["8 am", "18:00"])
    chore = core.chores.items[0]
    assert "due every day at 8:00 AM and 6:00 PM" in core.chores.describe(chore, dt_util.now())

    def late(hours: float) -> datetime | None:
        freezer.move_to(day + timedelta(hours=hours))
        return chores.latest_due(chore, dt_util.now())

    assert late(12) is None  # this morning was before she kept it
    assert late(18.5) == day + timedelta(hours=18)
    assert "not ticked off since it was due (6:00 PM today)" in core.context()
    freezer.move_to(day + timedelta(hours=17))
    core.chores.done("feed Yuki", "Sam", None)  # an hour early is still dinner
    assert late(20) is None
    assert late(24 + 9) == day + timedelta(hours=24 + 8)
    assert "(8:00 AM today)" in core.context()

    # Every three days counts from the last time.
    core.chores.set_up("water the plants", None, None, None, 3, None)
    chore = core.chores.items[1]
    assert chore["times"] == ["18:00"] and "every 3 days at 6:00 PM" in core.chores.describe(chore, dt_util.now())
    assert late(24 + 19) == day + timedelta(hours=24 + 18)
    core.chores.done("watered the plants", None, "Alex")
    assert late(4 * 24 + 17) is None
    assert late(4 * 24 + 19) == day + timedelta(days=4, hours=18)

    # On one weekday.
    name = chores.WEEKDAYS[day.weekday()]
    core.chores.set_up("trash", None, ["19:00"], [name], None, None)
    chore = core.chores.items[2]
    assert f"on {name.capitalize()} at 7:00 PM" in core.chores.describe(chore, dt_util.now())
    assert late(6 * 24) is None
    assert late(7 * 24 + 20) == day + timedelta(days=7, hours=19)
    assert late(9 * 24) == day + timedelta(days=7, hours=19)
    assert f"{name.capitalize()} at 7:00 PM)" in core.chores.describe(chore, dt_util.now())
    core.chores.set_up("trash", None, None, None, 1, None)
    assert "every day at 7:00 PM" in core.chores.describe(chore, dt_util.now())


async def test_a_light_nudge(hass: HomeAssistant, hass_client, freezer) -> None:
    """Half an hour after it was due, whoever comes in hears it once; told in a conversation counts too."""
    core, device, _ = await lena_with_display(hass, hass_client)
    day = ordinary_day(hass)
    freezer.move_to(day + timedelta(hours=14))
    core.chores.set_up("feed Yuki", ["Alex", "Sam"], ["18:00"], None, None, None)
    asked = _written(core, None)
    freezer.move_to(day + timedelta(hours=18, minutes=20))
    assert await _say(core, device) == ""
    freezer.move_to(day + timedelta(hours=18, minutes=35))
    assert await _say(core, device) == (
        "Nobody's told me yet whether this was done: feed Yuki, due 6:00 PM today. It's Alex's turn."
    )
    assert "maybe it was" in asked[0]
    freezer.move_to(day + timedelta(hours=20))
    assert await _say(core, device) == ""  # once
    freezer.move_to(day + timedelta(days=1, hours=19))
    core.context(talking=True)
    assert core.chores.to_nudge(dt_util.now()) is None
    freezer.move_to(day + timedelta(days=3, hours=1))
    assert core.chores.to_nudge(dt_util.now()) is None  # let go


async def test_what_cannot_be_read(hass: HomeAssistant, freezer) -> None:
    """A time or day that isn't one comes back as an error, and nothing is kept."""
    core, _ = await _lena(hass, freezer)
    assert "24-hour HH:MM" in (await _call(hass, action="set_up", chore="dishes", times=["noonish"])).data["error"]
    assert "weekday names" in (await _call(hass, action="set_up", chore="dishes", days=["someday"])).data["error"]
    assert core.chores.items == []
    assert chores.clock("12 am") == time(0) and chores.clock("6:30 PM") == time(18, 30)
    assert chores.weekdays(["Mon and Thu", "weekends"]) == [0, 3, 5, 6]
    assert chores.weekdays(["every weekday"]) == [0, 1, 2, 3, 4]
