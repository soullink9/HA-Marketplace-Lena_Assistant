"""Show her a paper and it's handled (papers.py): what's on it is sorted and checked, she reads it out, and only after
someone has answered does any of it go on the calendar and the shopping list.
"""

from collections.abc import AsyncGenerator, Awaitable, Callable
from datetime import date, datetime, timedelta
import json
from typing import Any
from unittest.mock import patch

from homeassistant.components.conversation.chat_log import ChatLog, UserContent, current_chat_log
from homeassistant.components.homeassistant.exposed_entities import async_expose_entity
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import llm
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.common import async_mock_service

from custom_components.lena import papers, seeing
from custom_components.lena.core import LenaCore
from custom_components.lena.runtime import loaded_core
from custom_components.lena.showing import Showing

from .test_lena import OPTIONS, setup_with_assist

type Client = Callable[[], Awaitable[Any]]

TODAY = date(2026, 11, 10)  # a Tuesday
FLYER = (
    "Field trip to the zoo\nFriday, November 20, 9:00 AM - 2:30 PM\nBring: a packed lunch, a raincoat\n"
    "Return the permission slip by Tuesday, November 17"
)
TRIP = {
    "title": "Field trip to the zoo",
    "weekday": "Friday",
    "day": 20,
    "month": 11,
    "start": "09:00",
    "end": "14:30",
    "place": "City «Zoo»",
    "details": "Costs $12",
}
SLIP = {"title": "Return the permission slip", "weekday": "Tuesday", "day": 17, "month": 11}
SORTED = {"dates": [TRIP, SLIP], "things": ["packed lunch", "raincoat", "Raincoat", " "]}


# ---- Working it out ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "day", "ask"),
    [
        # No year: the weekday settles it, else the nearest that's coming.
        ({"day": 20, "month": 11, "weekday": "Friday"}, date(2026, 11, 20), ""),
        ({"day": 15, "month": 1, "weekday": "Friday"}, date(2027, 1, 15), ""),
        ({"day": 1, "month": 6}, date(2027, 6, 1), ""),
        ({"day": 10, "month": 11}, TODAY, ""),
        # Just been: an old paper, not next year's.
        ({"day": 2, "month": 11}, date(2026, 11, 2), ""),
        ({"day": 2, "month": 11, "weekday": "Monday"}, date(2026, 11, 2), ""),
        # A weekday that doesn't fit, also when it would have fitted long ago (January 15, 2026 was a Thursday).
        ({"day": 15, "month": 1, "weekday": "Thursday"}, date(2027, 1, 15), "January 15, 2027 is a Friday"),
        ({"day": 20, "month": 11, "year": 2026, "weekday": "Monday"}, date(2026, 11, 20), "is a Friday"),
        ({"day": 20, "month": 11, "year": 26, "weekday": "Friday"}, date(2026, 11, 20), ""),
        # Only a weekday: the coming one, and a question. The same weekday as today is next week's.
        ({"weekday": "Friday"}, date(2026, 11, 13), "only says Friday"),
        ({"weekday": "Tuesday"}, date(2026, 11, 17), "only says Tuesday"),
        # No such day, no day at all, and a model that answers something else.
        ({"day": 30, "month": 2}, None, "doesn't exist"),
        ({"day": 31, "month": 11, "year": 2026}, None, "doesn't exist"),
        ({}, None, "no day on it"),
        ({"day": "20", "month": True, "weekday": "Freitag"}, None, "no day on it"),
    ],
)
def test_which_day(raw: dict[str, Any], day: date | None, ask: str) -> None:
    """The year nobody prints, and weekdays that don't fit."""
    found, check = papers.which_day(raw, TODAY)
    assert found == day
    assert (ask in check[0]) if ask else not check


def test_sorting_is_checked() -> None:
    """Dates in order and once each, days that go on, times past midnight, and numbers that aren't on the paper."""
    dates, things = papers.sort_out(
        {"dates": [TRIP, SLIP, SLIP, {"title": " "}, "x"], "things": SORTED["things"]}, FLYER, TODAY
    )
    assert [d.title for d in dates] == ["Return the permission slip", "Field trip to the zoo"]
    assert [t.name for t in things] == ["packed lunch", "raincoat"]
    trip = dates[1]
    assert (trip.begins, trip.ends, trip.place) == ("2026-11-20T09:00", "2026-11-20T14:30", "City Zoo")
    assert trip.when() == "Friday, November 20, 2026, 9:00 AM to 2:30 PM" and not trip.check and not trip.over
    assert (dates[0].begins, dates[0].ends) == ("2026-11-17", None)

    def one(text: str, **raw: Any) -> papers.Dated:
        found = papers.dated({"title": "Party", "day": 20, "month": 11, **raw}, text, TODAY)
        assert found is not None
        return found

    assert one("20 Nov 8 PM till 1 AM", start="20:00", end="01:00").ends == "2026-11-21T01:00"
    camp = one("20 - 22 Nov", last_day=22)
    assert (camp.begins, camp.ends) == ("2026-11-20", "2026-11-22")
    assert camp.when() == "Friday, November 20, 2026 to Sunday, November 22, 2026"
    assert one("20 Nov 5 PM to 22 Nov 10 AM", last_day=22, start="17:00", end="10:00").ends == "2026-11-22T10:00"
    assert one("20 to 22 Nov, from 5 PM", last_day=22, start="17:00").begins == "2026-11-20"  # the days say more
    holidays = papers.dated(
        {"title": "Holidays", "day": 19, "month": 12, "last_day": 3, "last_month": 1}, "19 3", TODAY
    )
    assert holidays is not None and holidays.ends == "2027-01-03"
    assert "last day doesn't add up" in one("20 5", last_day=5).check[0]
    assert one("20 Nov", last_day=20).check == []
    assert one("20 Nov, 3:40 PM", start="15:40", end="15:40").ends is None  # no end printed
    assert one("20 Nov", start="00:00", end="00:00").begins == "2026-11-20"  # nor a start
    assert one("20 Nov, 7 PM", start="19:00", end="00:00").ends is None
    assert one("20 Nov, midnight", start="00:00").begins == "2026-11-20T00:00"
    # Misread, or made up.
    assert "read the day right" in one("November the twentieth").check[0]
    assert "read the time right: is it 6:00 PM" in one("20 Nov, 7 PM", start="18:00").check[0]
    assert not one("20 Nov, 6 PM", start="18:00").check and not one("20 Nov, noon", start="12:00").check
    for nonsense in ("6 PM", "25:00", None):
        assert one("20 Nov", start=nonsense, end="19:00").start is None
    assert one("2 Nov", day=2).over and papers.dated({"title": "x"}, "", TODAY).when() == "no day you could read"
    assert papers.sort_out(["dates"], "", TODAY) == ([], [])


@pytest.mark.parametrize(
    ("text", "worth_it"),
    [
        ("Your next visit: Tuesday, Jan. 12th", True),
        ("Elternabend am 12.01.2027", True),
        ("Sommerfest 15.6. ab 14 Uhr", True),
        ("Practice Fri 1/15", True),
        ("Invoice due 2027-01-15", True),
        ("on the 3rd of March", True),
        ("Milk. BEST BEFORE 12 JAN", False),
        ("1/2 + 3/4 = ", False),
        ("3.5 kg of flour, version 1.2.3", False),
        ("A basil plant with yellow leaves.", False),
    ],
)
def test_looks_dated(text: str, worth_it: bool) -> None:
    """What's sorted without her model saying it's a paper: a day of the year, not food, sums or weights."""
    assert papers.looks_dated(text) is worth_it


# ---- In the house ------------------------------------------------------------------------------------


@pytest.fixture
def paper_text() -> AsyncGenerator[Any]:
    """A picture of the flyer, and the model sorting it; yields the mock of the sorting."""
    with (
        patch.object(seeing.assistant, "vision_server"),
        patch.object(Showing, "_picture", return_value=b""),
        patch.object(seeing, "describe_picture", return_value=FLYER),
        patch.object(seeing, "ask_model", return_value=json.dumps(SORTED)) as sort,
    ):
        yield sort


class House:
    """A house with a kitchen tablet, calendars and lists, and the conversation someone's having there."""

    def __init__(self, hass: HomeAssistant, core: LenaCore, device_id: str) -> None:
        """Nothing said yet."""
        self.hass = hass
        self.core = core
        self.device_id = device_id
        self.log = ChatLog(hass, "one")
        self.created = async_mock_service(hass, "calendar", "create_event")
        self.items = async_mock_service(hass, "todo", "add_item")

    def say(self, text: str) -> None:
        """Someone says something."""
        self.log.content.append(UserContent(content=text))

    async def tools(self) -> llm.APIInstance:
        """Her tools on the tablet."""
        return await llm.async_get_api(
            self.hass,
            "lena",
            llm.LLMContext(
                platform="test", context=None, language="en", assistant="conversation", device_id=self.device_id
            ),
        )

    async def call(self, name: str, **args: Any) -> llm.ToolResult:
        """Her model calling one, in this conversation."""
        before = current_chat_log.set(self.log)
        try:
            return await (await self.tools()).async_call_tool(llm.ToolInput(tool_name=name, tool_args=args))
        finally:
            current_chat_log.reset(before)

    async def show(self, **args: Any) -> dict[str, Any]:
        """Someone holds the paper up."""
        self.say("can you take care of this?")
        result = await self.call("look_at_this", question="take care of this", **args)
        assert not result.error
        data: dict[str, Any] = result.data
        return data


def _answers(hass: HomeAssistant, domain: str, service: str, answer: Any) -> list[ServiceCall]:
    """An action that answers [answer], or raises it."""
    asked: list[ServiceCall] = []

    async def handle(call: ServiceCall) -> Any:
        asked.append(call)
        if isinstance(answer, Exception):
            raise answer
        return answer

    hass.services.async_register(domain, service, handle, supports_response=SupportsResponse.ONLY)
    return asked


async def _house(
    hass: HomeAssistant,
    hass_client: Client,
    freezer,
    calendars: tuple[str, ...] = ("Family",),
    lists: tuple[str, ...] = ("Groceries",),
    chosen: str | None = None,
) -> House:
    """Lena on a kitchen tablet with a camera, on TODAY, with those calendars and lists exposed."""
    assert await async_setup_component(hass, "homeassistant", {})
    for domain, names, features in (("calendar", calendars, 1), ("todo", lists, 15)):
        for name in names:
            entity_id = f"{domain}.{name.lower()}"
            hass.states.async_set(entity_id, "0", {"friendly_name": name, "supported_features": features})
            async_expose_entity(hass, "conversation", entity_id, True)
    await setup_with_assist(hass, dict(OPTIONS, shopping_list=chosen) if chosen else None)
    client = await hass_client()
    response = await client.post("/api/lena/display", json={"id": "tab", "name": "Kitchen tablet", "camera": "on"})
    core = loaded_core(hass)
    assert core is not None
    device_id = (await response.json())["device_id"]
    # Only now: the client's token was made on the real day, and isn't valid before it.
    freezer.move_to(datetime(2026, 11, 10, 18, 0, tzinfo=dt_util.get_default_time_zone()))
    return House(hass, core, device_id)


async def test_a_flyer_after_a_yes(hass: HomeAssistant, hass_client: Client, freezer, paper_text) -> None:
    """She reads it out, can't add anything before they've answered, and then adds all of it, once."""
    house = await _house(hass, hass_client, freezer)
    _answers(hass, "calendar", "get_events", {})
    _answers(hass, "todo", "get_items", {"todo.groceries": {"items": [{"summary": "Raincoat"}, "junk"]}})
    paper = await house.show()  # sorted because there's a day on it
    assert paper["dates"] == [
        {
            "number": 1,
            "what": "Return the permission slip",
            "when": "Tuesday, November 17, 2026",
        },
        {
            "number": 2,
            "what": "Field trip to the zoo",
            "when": "Friday, November 20, 2026, 9:00 AM to 2:30 PM",
            "place": "City Zoo",
            "details": "Costs $12",
        },
    ]
    assert paper["things"] == [
        {"number": 1, "thing": "packed lunch"},
        {"number": 2, "thing": "raincoat", "already_on_the_list": True},
    ]
    assert (paper["calendars"], paper["list"], paper["note"]) == (["Family"], "Groceries", papers.NOTE)
    messages = paper_text.call_args.args[1]
    assert messages[1]["content"] == f"«{FLYER}»" and "April 3" in messages[0]["content"]
    assert paper_text.call_args.kwargs["response_format"]["json_schema"]["schema"] is papers.SHAPE

    # Too early, with either tool: they've said nothing since.
    for name, args in (
        ("add_from_paper", {}),
        ("add_calendar_event", {"calendar": "Family", "title": "Zoo", "start": "2026-11-20"}),
    ):
        early = await house.call(name, **args)
        assert early.error and early.data["error"] == papers.NOT_YET
    assert not house.created and not house.items
    assert "«Field trip to the zoo»" in house.core.context(device_id=house.device_id, talking=True)

    house.say("yes please")
    result = await house.call("add_from_paper")
    assert result.data == {
        "on_the_calendar": [
            "Return the permission slip: Tuesday, November 17, 2026 (Family)",
            "Field trip to the zoo: Friday, November 20, 2026, 9:00 AM to 2:30 PM (Family)",
        ],
        "on_the_list": ["packed lunch"],
    }
    slip, trip = (call.data for call in house.created)
    assert (slip["start_date"], slip["end_date"]) == ("2026-11-17", "2026-11-18")
    assert trip["start_date_time"].startswith("2026-11-20T09:00") and trip["location"] == "City Zoo"
    assert trip["description"] == "Costs $12"
    assert [call.data for call in house.items] == [{"entity_id": "todo.groceries", "item": "packed lunch"}]

    again = await house.call("add_from_paper")
    assert again.error and "nothing was left" in again.data["error"] and len(house.created) == 2
    assert "add_from_paper" not in house.core.context(device_id=house.device_id, talking=True)
    # The raincoat after all.
    assert (await house.call("add_from_paper", things=[2])).data == {"on_the_list": ["raincoat"]}


async def test_part_of_it(hass: HomeAssistant, hass_client: Client, freezer, paper_text) -> None:
    """Yes to some of it, with two calendars to choose from, and numbers that aren't there."""
    house = await _house(hass, hass_client, freezer, calendars=("Family", "Work"))
    paper_text.return_value = json.dumps({"dates": [TRIP], "things": ["raincoat"]})
    hass.config.country = "US"
    await house.show(paper=True)
    assert "March 4" in paper_text.call_args.args[1][0]["content"]
    house.say("just the trip")
    assert "Ask them which calendar: Family, Work" in (await house.call("add_from_paper", dates=[1])).data["error"]
    assert "from 1 to 1" in (await house.call("add_from_paper", dates=[2])).data["error"]
    result = await house.call("add_from_paper", dates=[1, 1], calendar="Work")
    assert result.data == {
        "on_the_calendar": ["Field trip to the zoo: Friday, November 20, 2026, 9:00 AM to 2:30 PM (Work)"]
    }
    # The only thing on the paper, so what to bring goes with it.
    assert house.created[0].data["description"] == "Costs $12\nBring: raincoat" and not house.items
    # Her other tool works again too, for what they correct.
    fixed = await house.call("add_calendar_event", calendar="Work", title="Zoo", start="2026-11-21")
    assert fixed.data["added"] == "Zoo"


async def test_what_is_there_already(hass: HomeAssistant, hass_client: Client, freezer, paper_text) -> None:
    """What's on the calendar isn't added twice, what's over isn't added, and what clashes is said."""
    house = await _house(hass, hass_client, freezer)
    asked = _answers(
        hass,
        "calendar",
        "get_events",
        {
            "calendar.family": {
                "events": [
                    {"start": "2026-11-17", "end": "2026-11-18", "summary": "The permission slip: return"},
                    {"start": "2026-11-17", "end": "2026-11-18", "summary": "Return permission slip"},
                    {
                        "start": "2026-11-20T10:00:00-08:00",
                        "end": "2026-11-20T11:00:00-08:00",
                        "summary": "Vet",
                    },
                    {
                        "start": "2026-11-20T19:00:00-08:00",
                        "end": "2026-11-20T20:00:00-08:00",
                        "summary": "Dinner",
                    },
                    {"start": "junk"},
                ]
            }
        },
    )
    fair = {"title": "Book fair", "day": 2, "month": 11}
    paper_text.return_value = json.dumps({"dates": [TRIP, SLIP, fair], "things": []})
    paper = await house.show()
    assert asked[0].data["entity_id"] == ["calendar.family"]
    over, slip, trip = paper["dates"]
    assert over["over"] and slip["already_on"] == "Family" and trip["same_time"] == ["Vet, 10:00 AM"]
    house.say("yes")
    result = await house.call("add_from_paper")
    assert len(result.data["on_the_calendar"]) == 1 and "zoo" in result.data["on_the_calendar"][0]


async def test_things_going_wrong(hass: HomeAssistant, hass_client: Client, freezer, paper_text, caplog) -> None:
    """Calendars and lists that don't answer or don't accept it: the rest goes on, and she's told what didn't."""
    house = await _house(hass, hass_client, freezer)
    _answers(hass, "calendar", "get_events", HomeAssistantError("offline"))
    _answers(hass, "todo", "get_items", HomeAssistantError("offline"))
    nowhen = {"title": "Bake sale"}
    paper_text.return_value = json.dumps({"dates": [TRIP, nowhen], "things": ["raincoat"]})
    paper = await house.show()
    assert "no day on it" in paper["dates"][1]["check"][0]
    assert "already on the calendars" in caplog.text and "Couldn't read the list" in caplog.text
    house.say("yes")
    hass.services.async_remove("todo", "add_item")
    _refuses(hass, "todo", "add_item")
    result = await house.call("add_from_paper", dates=[1, 2], things=[1])
    assert len(result.data["on_the_calendar"]) == 1 and "on_the_list" not in result.data
    assert '"Bake sale" has no day' in result.data["not_added"][0]
    assert "Groceries didn't take raincoat: full" in result.data["not_added"][1]
    # Nothing at all: an error.
    hass.services.async_remove("calendar", "create_event")
    _refuses(hass, "calendar", "create_event")
    await house.show()
    house.say("yes")
    failed = await house.call("add_from_paper")
    assert failed.error and "Family didn't accept it: full" in failed.data["error"]


def _refuses(hass: HomeAssistant, domain: str, service: str) -> None:
    """An action that says no."""

    async def handle(call: ServiceCall) -> None:
        raise HomeAssistantError("full")

    hass.services.async_register(domain, service, handle)


async def test_nothing_to_keep(hass: HomeAssistant, hass_client: Client, freezer, paper_text, caplog) -> None:
    """A model that can't sort it, a paper with nothing for a calendar, and one that waited too long: she still has
    the text, and nothing's waiting.
    """
    house = await _house(hass, hass_client, freezer)
    paper_text.return_value = "I'm sorry"
    seen = await house.show()
    assert "zoo" in seen["sees"] and "dates" not in seen and "Couldn't sort" in caplog.text
    paper_text.side_effect = seeing.LookError("too slow")
    assert "dates" not in await house.show()
    paper_text.side_effect = None
    paper_text.return_value = json.dumps({"dates": [], "things": []})
    assert "dates" not in await house.show()
    house.say("yes")
    assert "no paper waiting" in (await house.call("add_from_paper")).data["error"]
    # Without a day on it, or her model saying it's a paper, it isn't sorted.
    with patch.object(seeing, "describe_picture", return_value="A basil plant."):
        paper_text.reset_mock()
        await house.show()
        paper_text.assert_not_called()

    paper_text.return_value = json.dumps(SORTED)
    await house.show()
    house.say("hold on")
    freezer.tick(timedelta(minutes=papers.KEEP_MINUTES, seconds=1))
    assert "no paper waiting" in (await house.call("add_from_paper")).data["error"]
    assert house.core.papers.context(house.device_id) == ""


async def test_where_things_go(hass: HomeAssistant, hass_client: Client, freezer, paper_text) -> None:
    """The list chosen in Configure, else the only one that's exposed; with nowhere to put anything there's no tool."""
    house = await _house(hass, hass_client, freezer, lists=("Groceries", "Work"), chosen="todo.work")
    assert house.core.papers.shopping_list() == ("Work", "todo.work")
    with patch.object(house.core, "opt", return_value=None):  # two to choose from: she doesn't
        assert house.core.papers.shopping_list() is None
        await house.show()
        house.say("yes, the lunch")
        assert "no shopping list" in (await house.call("add_from_paper", things=[1])).data["error"]
        async_expose_entity(hass, "conversation", "todo.groceries", False)
        assert house.core.papers.shopping_list() == ("Work", "todo.work")
        async_expose_entity(hass, "conversation", "todo.work", False)
        assert house.core.papers.can_add()
        async_expose_entity(hass, "conversation", "calendar.family", False)
        assert not house.core.papers.can_add()
        assert (await house.show())["note"] == papers.NOWHERE
        assert "add_from_paper" not in {t.name for t in (await house.tools()).tools}
    names = {t.name for t in (await house.tools()).tools}
    assert "add_from_paper" in names and "add_calendar_event" not in names
