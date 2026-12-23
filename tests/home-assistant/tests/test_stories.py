"""Stories (stories.py, storywriting.py): written ahead by the agent that thinks, told a paragraph at a time, carried
on another night, and somebody asleep is not an empty room.
"""

import asyncio
from collections.abc import Awaitable, Callable, Iterator
from datetime import date, timedelta
from typing import Any
from unittest.mock import patch

from homeassistant.auth.models import RefreshToken
from homeassistant.components import conversation
from homeassistant.components.homeassistant.exposed_entities import async_expose_entity
from homeassistant.core import Context, HomeAssistant, ServiceCall
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er, llm
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.common import MockConfigEntry, MockUser, async_fire_time_changed, async_mock_service

from custom_components.lena import stories, storywriting as writing
from custom_components.lena.core import LenaCore
from custom_components.lena.runtime import loaded_core
from custom_components.lena.stories import StoryError

from .test_lena import ordinary_day, setup_with_assist

type Client = Callable[[], Awaitable[App]]


class App:
    """The Lena app on a display, signed in as an admin whatever the clock was moved to meanwhile (a token lasts half
    an hour).
    """

    def __init__(self, hass: HomeAssistant, client: Any, user: MockUser) -> None:
        """Signs in on the first request."""
        self._hass, self._client, self._user = hass, client, user
        self._session: RefreshToken | None = None

    async def post(self, path: str, **more: Any) -> Any:
        """One request, with a token made now."""
        if self._session is None:
            self._session = await self._hass.auth.async_create_refresh_token(self._user, "http://localhost/")
        token = self._hass.auth.async_create_access_token(self._session)
        return await self._client.post(path, headers={"Authorization": f"Bearer {token}"}, **more)


@pytest.fixture
def lena_app(hass: HomeAssistant, hass_client_no_auth: Any, hass_admin_user: MockUser) -> Client:
    """Makes the app."""

    async def make() -> App:
        return App(hass, await hass_client_no_auth(), hass_admin_user)

    return make


SENTENCE = "The otter counted {n} spoons and put them back in the wrong drawer on purpose."


def _chapter(number: int, paragraphs: int = 3) -> str:
    """A chapter as the writer gives it: three paragraphs of twenty-eight words."""
    return "\n\n".join(
        f"{SENTENCE.format(n=f'chapter {number}')} {SENTENCE.format(n=f'part {p}')}" for p in range(paragraphs)
    )


class Writer:
    """Stands in for her writing agent: keeps what it was asked and answers in the shape asked for."""

    def __init__(self) -> None:
        """Answers everything, at once."""
        self.asked: list[str] = []
        self.at_once: list[str] = []  # of those, the ones without thinking first
        self.answers: list[str | None] = []  # given first, before its own
        self.go = asyncio.Event()
        self.go.set()

    async def answer(self, prompt: str, seconds: float = 60, limit: int = 600, task_name: str | None = None) -> Any:
        """One answer."""
        self.asked.append(prompt)
        await self.go.wait()
        if self.answers:
            return self.answers.pop(0)
        if "SO FAR: what" in prompt:
            return "CAST: Tilda, an otter who hums\nSO FAR: Tilda lost a spoon and found a drum."
        if "Now write chapter" in prompt:
            return _chapter(int(prompt.split("Now write chapter ")[1].split(" ")[0]))
        beats = "\n".join(f"{n}. beat {n}" for n in range(1, 9))
        return f"TITLE: The Wrong Drawer\nCAST: Tilda, an otter\nPLAN:\n{beats}\nSTORY:\n{_chapter(1)}"

    async def straight(self, prompt: str, seconds: float) -> Any:
        """One answer without thinking first."""
        self.at_once.append(prompt)
        return await self.answer(prompt, seconds)

    def chapters(self) -> list[str]:
        """Which chapters it was asked for after the first."""
        return [p.split("Now write chapter ")[1].split(" ")[0] for p in self.asked if "Now write chapter" in p]


@pytest.fixture
def writer() -> Iterator[Writer]:
    """Her writing agent, there and answering."""
    writes = Writer()
    with (
        patch.object(LenaCore, "in_her_words", side_effect=writes.answer),
        patch.object(LenaCore, "at_once", side_effect=writes.straight),
        patch.object(LenaCore, "writes", return_value=True),
    ):
        yield writes


async def _settle(hass: HomeAssistant) -> None:
    """Lets what runs in the background get as far as it can."""
    for _ in range(5):
        await hass.async_block_till_done()
        await asyncio.sleep(0)


async def _bedroom(
    hass: HomeAssistant, client: Client, options: dict[str, Any] | None = None, **said: Any
) -> tuple[LenaCore, App, str]:
    """Lena with a display in Mia's room, a bedroom; returns her core, a client and the display's device."""
    room = ar.async_get(hass).async_create("Mia's room")
    chosen = {"bedrooms": [room.id], "household": ["Mia (6)", "Yuki (dog)"], "story_minutes": 5, **(options or {})}
    await setup_with_assist(hass, chosen)
    app = await client()
    device_id = await _display(hass, app, "tab", "Mia's tablet", room.id, **said)
    core = loaded_core(hass)
    assert core is not None
    return core, app, device_id


async def _display(hass: HomeAssistant, app: App, display_id: str, name: str, area: str | None, **said: Any) -> str:
    """Registers a wall display that can tell stories, and has it sync once."""
    body = {"id": display_id, "stories": True, "wall": True, **said}
    response = await app.post("/api/lena/display", json={**body, "name": name})
    device_id: str = (await response.json())["device_id"]
    dr.async_get(hass).async_update_device(device_id, area_id=area)
    assert (await app.post("/api/lena/display/sync", json=body)).status == 200
    return device_id


async def _ask(hass: HomeAssistant, device_id: str | None, **args: Any) -> llm.ToolResult:
    """Her model calling tell_story on that device."""
    asking = llm.LLMContext(
        platform="lena", context=Context(), language="en", assistant="conversation", device_id=device_id
    )
    api = await llm.async_get_api(hass, "lena", asking)
    return await api.async_call_tool(llm.ToolInput(tool_name="tell_story", tool_args={"action": "tell", **args}))


async def _next(app: App, story: str, want: int, said: int | None = None, **more: Any) -> Any:
    """The app asking for a paragraph, having told [said]."""
    body = {"id": "tab", "story": story, "want": want, "said": want if said is None else said, **more}
    response = await app.post("/api/lena/story", json=body)
    assert response.status == 200
    return await response.json()


async def _tell_all(hass: HomeAssistant, app: App, story: str, upto: int = 99) -> list[Any]:
    """The app telling a story to its end (or [upto] paragraphs of it); returns what it was given."""
    told = []
    for n in range(upto + 1):
        given = await _next(app, story, n)
        told.append(given)
        await _settle(hass)
        if given.get("over"):
            break
    return told


# ---- On paper ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "age"),
    [
        ("Mia is 6", 6),
        ("Mia is six years old", 6),
        ("Mia's 6 now", 6),
        ("Mia turned 7 today.", 7),
        ("Mia is a 6-year-old who loves otters", 6),
        ("Mia was born in 2020", 6),
        ("Mia, aged 12, plays the drums", 12),
        ("Mia is 120 cm tall", None),
        ("Mia is 6 feet tall", None),
        ("Mia's soccer practice is 6 pm", None),
        ("Mia's brother is 9", None),
        ("Tom is 9", None),
        ("Mia likes 7 kinds of cheese", None),
    ],
)
def test_ages(text: str, age: int | None) -> None:
    """An age is read from what she remembers only when it's that person's age."""
    assert writing.age_in(text, "Mia", date(2026, 6, 1)) == age


def test_ages_grow() -> None:
    """What was noted two years ago is two years more now; the household's list says it in brackets."""
    assert writing.age_in("Mia is 6", "Mia", date(2026, 6, 1), date(2024, 5, 1)) == 8
    assert writing.age_beside_name("Mia (daughter, 6 years)") == 6
    assert writing.age_beside_name("Yuki (dog)") is None


def test_what_suits_whom() -> None:
    """The youngest listener decides; an unknown age gets what anyone may hear, unless a small one's there too."""
    small, grown = writing.suits([2, 40]), writing.suits([40])
    assert small == writing.suits([3]) and "grown-up" in grown
    assert "romance" in writing.suits([11]) and "teenager" in writing.suits([15])
    assert writing.suits([]) == writing.suits([None]) == writing.suits([None, 15]) == writing.ANYONE
    assert writing.suits([None, 4]) == writing.suits([4])


def test_reading_what_was_written() -> None:
    """The writer's reply is read whatever markup it uses, and what's said aloud has none of it."""
    brief = writing.Brief([], 5, True)
    reply = (
        "Sure!\n**TITLE:** *The Wrong Drawer*\n**CAST:**\nTilda, an otter — who hums\n**PLAN:**\n1. She loses it\n"
        "2) She finds it\n**STORY:**\n## Chapter 1: Spoons\n\n(softly) Tilda *never* counted — not once. [chuckle] "
        '[door creaks] "Plan: none," she said.\n\nShe hummed.\n\n---\n\n' + _chapter(1)
    )
    story = writing.read_opening(reply, brief, None)
    assert story is not None and (story.title, story.cast) == ("The Wrong Drawer", "Tilda, an otter — who hums")
    assert story.plan == ["She loses it", "She finds it"]
    assert story.paragraphs[0] == 'Tilda never counted, not once. [chuckle] "Plan: none," she said.'
    assert story.paragraphs[1].startswith("She hummed. The otter counted")  # too short to stand alone
    assert writing.read_opening("I can't think of one.", brief, None) is None
    # No plan in it: a plain one, so it still has an end. The next night keeps its title.
    before = writing.Before("Old", "Tilda", "x", 1, "yesterday")
    plain = writing.read_opening(f"TITLE: New\nSTORY: {_chapter(1)}", brief, before)
    assert plain is not None and len(plain.plan) == brief.chapters and (plain.title, plain.cast) == ("Old", "Tilda")
    assert writing.read_chapter("Hm.") == [] and len(writing.read_chapter(_chapter(2))) == 3
    assert writing.read_so_far("nothing") is None
    assert writing.read_so_far("SO FAR: " + "word " * 900)[1].endswith("…")  # type: ignore[index]


def test_a_breath_at_a_time() -> None:
    """A very long paragraph is told in pieces, cut between sentences and never leaving a crumb."""
    pieces = writing.paragraphs_of(" ".join(SENTENCE.format(n=n) for n in range(11)) + " So there.")
    assert all(
        writing.SHORT_PARAGRAPH < writing.words_in([p]) <= writing.PARAGRAPH_WORDS + 5 and p.endswith(".")
        for p in pieces
    )
    assert pieces[-1].endswith("So there.")


# ---- Telling it --------------------------------------------------------------------------------


async def test_a_bedtime_story(hass: HomeAssistant, lena_app: Client, writer: Writer, freezer) -> None:
    """Asked for in a bedroom in the evening: it's for Mia, who's 6, a chapter is written ahead, it winds down, and
    then Mia's asleep: nobody speaks there and it isn't an empty room, until the morning.
    """
    freezer.move_to(ordinary_day(hass).replace(hour=19, minute=30))
    core, app, device_id = await _bedroom(hass, lena_app)
    area = dr.async_get(hass).async_get(device_id).area_id  # type: ignore[union-attr]
    assert not core.quiet(device_id) and not core.stories.asleep_in(area) and not core.stories.asleep_in(None)
    result = await _ask(hass, device_id, for_whom=["mia"], about="a drum")
    assert result.data["telling"] and "who is 6" in result.data["for"] and result.data["where"] == "here"
    [command] = [c for c in core.hub._queue if c.type == "story"]
    story = command.data["story"]
    await _settle(hass)
    # The first chapter, and one more: the third waits until the first is told.
    assert "«a drum»" in writer.asked[0] and "Silly details" in writer.asked[0] and "lying down" in writer.asked[0]
    assert writer.chapters() == ["2"]
    assert core.stories.asleep_in(area) and core.quiet(device_id) and await core.seeing.looks_occupied(area)
    told = await _tell_all(hass, app, story)
    assert told[-1] == {"over": True, "why": "done"} and len(told) == 10
    assert writer.chapters() == ["2", "3"]
    first, last = told[0], told[-2]
    assert (first["feeling"], last["feeling"]) == ("usual", "night") and first["title"] == "The Wrong Drawer"
    assert first["speed"] > last["speed"] and first["volume"] > last["volume"] and first["pause"] < last["pause"]
    # Over: written down for tomorrow, whose beginning is there already.
    kept = core.stories.kept["mia"]
    assert kept["so_far"] == "Tilda lost a spoon and found a drum." and kept["to_the_end"] and kept["next"]
    assert core.stories.asleep_in(area) and core.quiet(device_id)
    assert "«The Wrong Drawer»" in core.context(device_id=device_id, talking=True)
    assert "The Wrong Drawer" not in core.context(device_id=device_id)
    # Up in the morning.
    freezer.move_to(dt_util.now() + timedelta(hours=11, minutes=30))
    assert not core.stories.asleep_in(area) and not core.quiet(device_id) and area not in core.stories.asleep


async def test_the_next_night(hass: HomeAssistant, lena_app: Client, writer: Writer, freezer) -> None:
    """It goes on from what was heard: at once with what was written ahead, or written new with what they say."""
    freezer.move_to(ordinary_day(hass).replace(hour=19, minute=30))
    core, app, device_id = await _bedroom(hass, lena_app)
    await _ask(hass, device_id, for_whom=["Mia"])
    await _settle(hass)
    await _tell_all(hass, app, core.stories.tellings[device_id].id)
    freezer.tick(timedelta(days=1))
    writer.asked.clear()
    # Nobody says who it is: on this display it was Mia's last time.
    result = await _ask(hass, device_id)
    assert result.data["begins"] == "in a moment" and "goes on with" in result.data["story"]
    telling = core.stories.tellings[device_id]
    assert telling.key == "mia" and telling.before is not None and telling.before.when == "yesterday"
    await _settle(hass)
    assert writer.chapters() == ["2"]  # its first chapter was there
    # Something about it in words: that one's no use, and the writer hears how it was left.
    core.stories.finish(telling, "closed", afterwards=False)
    core.stories._broken_off.clear()
    writer.asked.clear()
    await _ask(hass, device_id, about="I fell asleep at the drum")
    await _settle(hass)
    assert "I fell asleep at the drum" in writer.asked[0] and "found a drum" in writer.asked[0]
    assert "this is night 3" in writer.asked[0] and "last words they heard" in writer.asked[0]
    # A new one instead starts from nothing.
    writer.asked.clear()
    await _ask(hass, device_id, new=True)
    await _settle(hass)
    assert "Plan a new story" in writer.asked[0]


async def test_talking_in_the_middle(hass: HomeAssistant, lena_app: Client, writer: Writer, freezer) -> None:
    """She knows where she is in it. A wish rewrites what's still to come, "go on" changes nothing, "stop" ends it and
    keeps what was heard; asked again soon it goes on word for word.
    """
    freezer.move_to(ordinary_day(hass).replace(hour=19, minute=30))
    core, app, device_id = await _bedroom(hass, lena_app)
    await _ask(hass, device_id, for_whom=["Mia"])
    await _settle(hass)
    telling = core.stories.tellings[device_id]
    await _tell_all(hass, app, telling.id, upto=1)
    assert core.stories.telling_on(device_id) and not core.stories.telling_on(None)
    said = core.stories.context(device_id)
    assert said is not None and "in the middle of telling" in said and "part 1" in said and "beat 3" in said
    assert (await _ask(hass, device_id)).data["say"] == stories.ALREADY
    # An app that was closed meanwhile is asked again, from where it was.
    sync = await (await app.post("/api/lena/display/sync", json={"id": "tab", "stories": True, "wall": True})).json()
    assert {"story": telling.id, "said": telling.said}.items() <= sync["commands"][-1].items() and telling.said == 1
    # Two of the first chapter's three paragraphs are out: that one stays, the second chapter is written again.
    result = await _ask(hass, device_id, action="change", about="a dragon")
    assert result.data["changed"]
    await _settle(hass)
    assert "«a dragon»" in writer.asked[-1] and writer.chapters()[-1] == "2" and len(telling.paragraphs) == 5
    # Asked for the way a story is: the same thing.
    assert (await _ask(hass, device_id, about="a boat")).data["changed"]
    await _settle(hass)
    assert (await _ask(hass, device_id, action="stop")).data["stopped"]
    assert await _next(app, telling.id, 2) == {"over": True, "why": "gone"}
    await _settle(hass)
    kept = core.stories.kept["mia"]
    assert not kept["to_the_end"] and kept["next"] is None and kept["nights"] == 1
    again = await _ask(hass, device_id)
    assert again.data["begins"] == "in a moment"
    resumed = core.stories.tellings[device_id]
    assert resumed.said == 1 and resumed.paragraphs[:2] == telling.paragraphs[:2]
    # It's still the first night of it.
    await _tell_all(hass, app, resumed.id)
    assert core.stories.kept["mia"]["nights"] == 1
    for action in ("change", "stop"):
        error = await _ask(hass, device_id, action=action)
        assert error.error and "aren't telling a story" in error.data["error"]


async def test_a_wish_before_and_late(hass: HomeAssistant, lena_app: Client, writer: Writer, freezer) -> None:
    """A wish while it's still being thought up is thought up with it; one in the last chapter still gets in."""
    freezer.move_to(ordinary_day(hass).replace(hour=14))  # by day: at night the room is quiet anyway
    core, app, device_id = await _bedroom(hass, lena_app)
    writer.go.clear()
    await _ask(hass, device_id, bedtime=False, minutes=3)
    telling = core.stories.tellings[device_id]
    with patch.object(stories, "WAIT_SECONDS", 0):
        assert await _next(app, telling.id, 0) == {"wait": True}
    core.stories.change(device_id, "a dragon")
    writer.go.set()
    await _settle(hass)
    assert "«a dragon»" in writer.asked[-2]
    told = await _tell_all(hass, app, telling.id, upto=4)
    assert told[0]["feeling"] == "bright" and not core.quiet(device_id)
    core.stories.change(device_id, "a boat")
    await _settle(hass)
    assert writer.chapters()[-1] == "2" and "«a boat»" in writer.asked[-1]


async def test_who_has_no_story_ready(hass: HomeAssistant, lena_app: Client, writer: Writer) -> None:
    """The writer gives nothing: no story, said so. A later chapter that fails is an early, gentle end."""
    core, app, device_id = await _bedroom(hass, lena_app)
    writer.answers = [None, "No.", "No."]
    writer.go.clear()
    await _ask(hass, device_id)
    story = core.stories.tellings[device_id].id
    waiting = asyncio.create_task(_next(app, story, 0))
    await _settle(hass)
    writer.go.set()
    assert (await waiting)["over"] and not core.stories.kept
    assert len(writer.at_once) == 1  # someone was waiting for it; then she asked the one that thinks
    writer.asked.clear()
    writer.answers = [None]
    await _ask(hass, device_id)
    await _settle(hass)
    assert len(writer.asked) == 3  # a second try gave one
    telling = core.stories.tellings[device_id]
    writer.answers = [None, None, None]
    told = await _tell_all(hass, app, telling.id)
    assert told[-2]["text"] == stories.ENDING and told[-1]["why"] == "done"
    assert telling.key == "everyone"


async def test_the_app_goes_quiet(hass: HomeAssistant, lena_app: Client, writer: Writer, freezer) -> None:
    """A display that isn't heard from has stopped telling it; a paused one gets longer. Meanwhile it counts as there."""
    core, app, device_id = await _bedroom(hass, lena_app)
    await _ask(hass, device_id)
    await _settle(hass)
    telling = core.stories.tellings[device_id]
    for n in range(3):
        freezer.tick(50)
        async_fire_time_changed(hass)
        await _next(app, telling.id, n)
    assert core.hub.available(device_id)  # it doesn't sync, but it was heard from
    assert await _next(app, telling.id, 2, paused=True) == {}
    freezer.tick(stories.GONE_SECONDS + 1)
    async_fire_time_changed(hass)
    await _settle(hass)
    assert telling.over is None
    freezer.tick(stories.PAUSED_SECONDS)
    async_fire_time_changed(hass)
    await _settle(hass)
    assert telling.over == "gone" and "everyone" in core.stories.kept
    # And one ended on the display itself.
    await _ask(hass, device_id)
    telling = core.stories.tellings[device_id]
    assert await _next(app, telling.id, 0, over="stopped") == {} and telling.over == "stopped"


async def test_an_emergency_ends_it(hass: HomeAssistant, lena_app: Client, writer: Writer, freezer) -> None:
    """Smoke: the story is over at once, and the room isn't taken for one to keep quiet in."""
    freezer.move_to(ordinary_day(hass).replace(hour=14))  # by day: at night the room is quiet anyway
    core, app, device_id = await _bedroom(hass, lena_app)
    await _ask(hass, device_id, bedtime=True)
    await _settle(hass)
    telling = core.stories.tellings[device_id]
    await _tell_all(hass, app, telling.id, upto=2)
    core.emergency.call_for_help(None, device_id)
    await _settle(hass)
    assert telling.over == "emergency" and not core.quiet(device_id)
    assert (await _next(app, telling.id, 3))["over"]


async def test_another_room(hass: HomeAssistant, lena_app: Client, writer: Writer) -> None:
    """A parent in the kitchen has it told in Mia's room; a room that can't says why."""
    core, app, bedroom = await _bedroom(hass, lena_app)
    kitchen = ar.async_get(hass).async_create("Kitchen")
    ar.async_get(hass).async_create("Attic")
    asking = await _display(hass, app, "kitchen", "Kitchen tablet", kitchen.id)
    result = await _ask(hass, asking, for_whom=["Mia"], room="Mia's room")
    assert result.data["where"] == "in the Mia's room" and "starting there" in result.data["say"]
    assert list(core.stories.tellings) == [bedroom]
    assert (await _ask(hass, asking, action="stop")).data["stopped"]  # the only one there is
    assert (await _ask(hass, asking, room="kitchen")).data["where"] == "here"
    assert "no Lena display in the Attic" in (await _ask(hass, asking, room="attic")).data["error"]
    core.stories.report(bedroom, False)
    assert "can't tell a story now" in (await _ask(hass, asking, room="Mia's room")).data["error"]


async def test_whose_age(hass: HomeAssistant, lena_app: Client, writer: Writer, freezer) -> None:
    """The latest she was told counts: what they just said, then what she remembers, then the household's list."""
    freezer.move_to(ordinary_day(hass))
    core, _, device_id = await _bedroom(hass, lena_app)
    assert core.stories.age_of("Mia", "Mia (6)") == 6 and core.stories.age_of("Tom") is None
    core.remember("Mia is 7", "Mia", None, None, None)
    core.remember("Mia loves otters", "Mia", None, None, None)
    assert core.stories.age_of("Mia", "Mia (6)") == 7
    freezer.tick(timedelta(days=2))
    await _ask(hass, device_id, for_whom=["Mia", "Tom"], age=8)
    await _settle(hass)
    assert core.stories.age_of("Tom") == 8 and "«Mia loves otters»" in writer.asked[0]
    assert core.stories.tellings[device_id].key == "mia, tom"
    freezer.tick(timedelta(days=800))
    assert core.stories.age_of("Tom") == 10


async def test_forgetting(hass: HomeAssistant, lena_app: Client, writer: Writer) -> None:
    """A story can be forgotten, but never everyone's because it wasn't clear whose."""
    core, app, device_id = await _bedroom(hass, lena_app)
    assert "aren't telling anyone" in (await _ask(hass, device_id, action="forget")).data["error"]
    for who in ("Mia", "Tom"):
        await _ask(hass, device_id, for_whom=[who])
        await _settle(hass)
        await _tell_all(hass, app, core.stories.tellings[device_id].id)
    assert "mia; tom" in (await _ask(hass, device_id, action="forget")).data["error"]
    assert (await _ask(hass, device_id, action="forget", for_whom=["Tom"])).data["forgot"] == ["The Wrong Drawer"]
    assert list(core.stories.kept) == ["mia"]
    assert (await _ask(hass, device_id, action="forget")).data["forgot"] and not core.stories.kept
    assert core.stories.context(device_id) is None


async def test_kept_over_a_restart(hass: HomeAssistant, lena_app: Client, writer: Writer, freezer) -> None:
    """Home Assistant restarts in the middle: the story ends, and what was heard is still there."""
    freezer.move_to(ordinary_day(hass).replace(hour=19, minute=30))
    core, app, device_id = await _bedroom(hass, lena_app)
    await _ask(hass, device_id, for_whom=["Mia"], age=7)
    await _settle(hass)
    await _tell_all(hass, app, core.stories.tellings[device_id].id, upto=2)
    await hass.config_entries.async_reload(core.entry.entry_id)
    await _settle(hass)
    after = loaded_core(hass)
    assert after is not None and after is not core and not after.stories.tellings
    assert after.stories.kept["mia"]["title"] == "The Wrong Drawer" and after.stories.age_of("Mia") == 7
    assert after.quiet(device_id)
    old = dt_util.utcnow() - timedelta(days=60)
    after.stories.kept["mia"]["last"] = old.isoformat()
    assert after.stories.context(device_id) is None and after.stories._when(old) == "a while ago"
    assert after.stories._when(dt_util.utcnow()) == "earlier today"
    assert after.stories._when(dt_util.utcnow() - timedelta(days=5)) == "5 days ago"


# ---- The lights --------------------------------------------------------------------------------


def _light(hass: HomeAssistant, name: str, area: str, brightness: int | None, state: str = "on") -> str:
    """A light in a room, exposed to Assist."""
    entry = er.async_get(hass).async_get_or_create("light", "test", name, suggested_object_id=name)
    er.async_get(hass).async_update_entity(entry.entity_id, area_id=area)
    hass.states.async_set(entry.entity_id, state, {} if brightness is None else {"brightness": brightness})
    async_expose_entity(hass, "conversation", entry.entity_id, True)
    return entry.entity_id


@pytest.mark.parametrize("lights", ["dim", "off", "leave"])
async def test_the_lights_go_down(hass: HomeAssistant, lena_app: Client, writer: Writer, freezer, lights: str) -> None:
    """The lights that are on in that room go down with the story from its middle, as hers; one somebody changes is
    theirs again, one that's off stays off, and one that can't be dimmed is left alone.
    """
    freezer.move_to(ordinary_day(hass).replace(hour=19, minute=30))
    core, app, device_id = await _bedroom(hass, lena_app, {"story_lights": lights})
    area = dr.async_get(hass).async_get(device_id).area_id  # type: ignore[union-attr]
    assert area is not None
    lamp, reading = _light(hass, "lamp", area, 204), _light(hass, "reading", area, 255)
    _light(hass, "string", area, None)
    _light(hass, "shelf", area, None, "off")
    off = async_mock_service(hass, "light", "turn_off")
    await _ask(hass, device_id, for_whom=["Mia"])
    await _settle(hass)
    story = core.stories.tellings[device_id].id
    seen: list[tuple[str, int]] = []

    async def dims(call: ServiceCall) -> None:
        """The light does as it's told."""
        assert core.takeover.mine(call.context)
        entity_id, percent = call.data["entity_id"], call.data["brightness_pct"]
        seen.append((entity_id, percent))
        hass.states.async_set(entity_id, "on", {"brightness": round(percent * 2.55)}, context=call.context)

    hass.services.async_register("light", "turn_on", dims)
    with patch.object(stories, "FADE_SECONDS", 0):
        for n in range(10):
            assert await _next(app, story, n)
            await _settle(hass)
            if n == 5:
                hass.states.async_set(reading, "on", {"brightness": 255})  # Mia wants to look at a picture
    if lights == "leave":
        assert not seen and not off
        return
    steps = [percent for entity_id, percent in seen if entity_id == lamp]
    assert steps == sorted(steps, reverse=True) and steps[0] < 80 and steps[-1] == stories.GLOW_PERCENT
    assert {entity_id for entity_id, _ in seen} == {lamp, reading}
    assert min(percent for entity_id, percent in seen if entity_id == reading) > 40
    assert [call.data["entity_id"] for call in off] == ([lamp] if lights == "off" else [])


async def test_her_other_habits_leave_the_room_alone(
    hass: HomeAssistant, lena_app: Client, writer: Writer, freezer
) -> None:
    """While Mia's asleep there: no closing up of that room, and no dimming it for everyone's bedtime."""
    freezer.move_to(ordinary_day(hass).replace(hour=19, minute=30))
    core, app, device_id = await _bedroom(hass, lena_app, {"story_lights": "leave"})
    area = dr.async_get(hass).async_get(device_id).area_id  # type: ignore[union-attr]
    assert area is not None
    kitchen = ar.async_get(hass).async_create("Kitchen")
    _light(hass, "night_light", area, 255)
    counter = _light(hass, "counter", kitchen.id, 255)
    await _ask(hass, device_id, for_whom=["Mia"])
    await _settle(hass)
    await _tell_all(hass, app, core.stories.tellings[device_id].id)
    on, off = async_mock_service(hass, "light", "turn_on"), async_mock_service(hass, "light", "turn_off")
    hass.states.async_set("person.alex", "home")
    freezer.move_to(dt_util.now().replace(hour=22, minute=2))
    await core.duties.wind_down(dt_util.now())
    assert [call.data["entity_id"] for call in on] == [counter]
    hass.states.async_set("person.alex", "not_home")
    await core.duties.close_up()
    assert [call.data["entity_id"] for call in off] == [counter]


# ---- Without a display that can ----------------------------------------------------------------


async def test_in_her_answer(hass: HomeAssistant, lena_app: Client, writer: Writer) -> None:
    """A device that can't tell one a part at a time: she tells a short one herself, and it's kept all the same."""
    core, _, device_id = await _bedroom(hass, lena_app, stories=False)
    result = await _ask(hass, device_id, for_whom=["Mia"], about="a drum", bedtime=True)
    assert result.data["telling"] is False and "your whole answer" in result.data["say"]
    assert "«a drum»" in result.data["how"] and "drowsy" in result.data["how"] and not core.stories.tellings
    core.stories.told_in_answer(device_id, _chapter(1))
    core.stories.told_in_answer(device_id, "And something else.")
    await _settle(hass)
    assert core.stories.kept["mia"]["so_far"] == "Tilda lost a spoon and found a drum."
    assert core.quiet(device_id)
    result = await _ask(hass, device_id, for_whom=["Mia"])
    assert "found a drum" in result.data["how"]
    # Typed somewhere that's no device at all: in the answer too.
    assert (await _ask(hass, None, for_whom=["Mia"])).data["telling"] is False
    # Nobody to write one for another room.
    kitchen = ar.async_get(hass).async_create("Kitchen")
    asking = await _display(hass, await lena_app(), "kitchen", "Kitchen tablet", kitchen.id)
    core.stories.report(device_id, True)
    with patch.object(LenaCore, "writes", return_value=False), pytest.raises(StoryError, match="nothing set up"):
        core.stories.begin(asking, None, room="Mia's room")


async def test_the_view_checks(hass: HomeAssistant, lena_app: Client, writer: Writer) -> None:
    """What the app's address answers to what it shouldn't be sent."""
    core, app, _ = await _bedroom(hass, lena_app)
    for body, status in (([], 400), ({"id": "tab"}, 400), ({"id": "nobody", "story": "x"}, 404)):
        assert (await app.post("/api/lena/story", json=body)).status == status
    assert (await app.post("/api/lena/story", data="{")).status == 400
    core.hub.still_there("nothing")
    await hass.config_entries.async_unload(core.entry.entry_id)
    assert (await app.post("/api/lena/story", json={"id": "tab", "story": "x"})).status == 404
    assert conversation.DOMAIN in hass.config.components
    assert isinstance(core.entry, MockConfigEntry)
