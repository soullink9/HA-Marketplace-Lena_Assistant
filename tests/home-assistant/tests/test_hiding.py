"""Hide and seek (hiding.py, and Hiding in games.py): where she hides, that every hint is true and none names the room,
how she's found, and that she stays hidden whatever else goes on in the house.
"""

from collections.abc import Awaitable, Callable
from datetime import timedelta
import random
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar, entity_registry as er, floor_registry as fr, llm
from homeassistant.util import dt as dt_util
import pytest

from custom_components.lena import gamebook as book, games, hiding, rooms
from custom_components.lena.core import LenaCore
from custom_components.lena.games import GameError, Hiding, NowhereToHideError
from custom_components.lena.runtime import loaded_core
from custom_components.lena.whereabouts import NOWHERE_SECONDS, PHONE, Screen

from .test_chatting import signed_in
from .test_games import Referee, referee  # noqa: F401  (a fixture)
from .test_lena import OPTIONS, _display, ordinary_day, setup_with_assist

type Client = Callable[[], Awaitable[Any]]

ROOMS = {"office": "Office", "kitchen": "Kitchen", "bedroom": "Bedroom", "den": "Den"}
FLOORS = {"Office": "First floor", "Kitchen": "First floor", "Bedroom": "Upstairs", "Den": "First floor"}


class Home:
    """Four rooms on two floors with a wall display each, at three in the afternoon."""

    def __init__(self, hass: HomeAssistant, core: LenaCore, client: Any, freezer: FrozenDateTimeFactory) -> None:
        self.hass, self.core, self.client, self.freezer = hass, core, client, freezer
        self.ids: dict[str, str] = {}
        self.said: list[str] = []

    @property
    def game(self) -> Hiding:
        """The one that's on."""
        game = self.core.games.hiding
        assert game is not None
        return game

    @property
    def hid(self) -> str:
        """The display she's hiding on, by its name."""
        return next(name for name, device_id in self.ids.items() if device_id == self.game.spot.device_id)

    def heard_from(self, *names: str, **says: Any) -> None:
        """These displays sync, as they do every few seconds."""
        for name in names:
            self.core.hub.report(self.ids[name], [], 40, "HEY_LENA", "idle", **{"wall": True, "used_ago": None, **says})

    def figure(self, *names: str, shows: bool = True, kind: str = "tablet") -> None:
        """Her figure is switched on for these."""
        for name in names:
            seen = self.core.whereabouts.clock()
            self.core.whereabouts.screens[self.ids[name]] = Screen(self.ids[name], kind, shows, seen=seen)

    def sensor(self, name: str, state: str, **attributes: Any) -> str:
        """Something in a room: "kitchen.light.Ceiling" is a light called that."""
        room, domain, called = name.split(".")
        area = ar.async_get(self.hass).async_get_area_by_name(ROOMS[room])
        assert area is not None
        entry = er.async_get(self.hass).async_get_or_create(
            domain, "test", name, suggested_object_id=f"{room}_{called}"
        )
        er.async_get(self.hass).async_update_entity(entry.entity_id, area_id=area.id)
        self.hass.states.async_set(entry.entity_id, state, {"friendly_name": called, **attributes})
        return entry.entity_id

    async def say(self, said: str, at: str = "office") -> str | None:
        """Somebody says something on a display."""
        return await self.core.games.heard(said, self.ids.get(at))

    async def pass_seconds(self, seconds: int, *on: str, **says: Any) -> None:
        """Time goes by, with these displays on, and she looks around as always."""
        for _ in range(seconds // games.LOOK_SECONDS):
            self.freezer.tick(games.LOOK_SECONDS)
            self.heard_from(*on, **says)
            for screen in self.core.whereabouts.screens.values():
                screen.seen = self.core.whereabouts.clock()
            if game := self.core.games.hiding:
                game.look()

    def called_out(self) -> list[tuple[str, str]]:
        """What she said without being asked, and where, since the last time."""
        names = {device_id: name for name, device_id in self.ids.items()}
        queue = self.core.hub._queue
        said = [(names[c.device_id], str(c.data["message"])) for c in queue if c.type == "announce"]
        queue.clear()
        return said


@pytest.fixture
async def home(hass: HomeAssistant, hass_client: Client, freezer: FrozenDateTimeFactory) -> Home:
    """[Home]."""
    # Before she's set up: how much energy she has is up to the hour then, and at night she'd hide in no bedroom.
    freezer.move_to(ordinary_day(hass) + timedelta(hours=15))
    await setup_with_assist(hass, dict(OPTIONS, bedrooms=["bedroom"]))
    client = await hass_client((await signed_in(hass))["Authorization"].removeprefix("Bearer "))
    core = loaded_core(hass)
    assert core is not None
    house = Home(hass, core, client, freezer)
    for name, room in ROOMS.items():
        house.ids[name] = await _display(hass, client, name, f"The {name}", room)
    for room, floor in FLOORS.items():
        floors = fr.async_get(hass)
        area = ar.async_get(hass).async_get_area_by_name(room)
        assert area is not None
        there = floors.async_get_floor_by_name(floor) or floors.async_create(floor)
        ar.async_get(hass).async_update(area.id, floor_id=there.floor_id)
    house.ids["phone"] = await _display(hass, client, "phone", "Alex's phone")
    core.games.rng = random.Random(3)
    core.games.can = {house.ids["office"]}
    house.heard_from(*ROOMS)
    return house


# ---- What's said --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "said",
    [
        "Hey Lena, let's play hide and seek",
        "hide and go seek",
        "Can we play hide-and-seek with you?",
        "Find Lena!",
        "let's look for Lena",
        "Lena, go hide",
        "go hide and we'll find you",
    ],
)
def test_asking_for_it(said: str) -> None:
    """However it's asked, and nothing else said about hiding."""
    assert book.asked_for(said) == ("hide_and_seek", None)
    assert book.asked_for("hide the vacuum") is None and book.asked_for("find my phone") is None


@pytest.mark.parametrize(
    ("said", "wants"),
    [
        ("Found you!", "found"),
        ("Lena, I found you", "found"),
        ("there you are", "found"),
        ("I see you, Lena!", "found"),
        ("are you in here?", "found"),
        ("Hey Lena, give us a hint", "hint"),
        ("Where are you?", "hint"),
        ("am I getting warmer", "hint"),
        ("We give up", "give up"),
        ("stop playing", "stop"),
        ("stop", None),  # the music, say
        ("next", None),
        ("turn on the light", None),
        ("where are my keys", None),
        ("I found your keys", None),
    ],
)
def test_words_for_any_display(said: str, wants: str | None) -> None:
    """What belongs to the game anywhere in the house, and what somebody else there may mean otherwise."""
    assert book.seeking(said) == wants


def test_counting() -> None:
    """Counting to twenty isn't something said to her."""
    assert all(book.is_counting(s) for s in ("one, two, three", "nineteen twenty", "ready or not, here we come!"))
    assert not any(book.is_counting(s) for s in ("two lights please", "are you in the den", ""))


def test_floors_and_minutes() -> None:
    """They're said the way people say them."""
    assert [hiding.on_floor(name) for name in ("First floor", "the Basement", "Upstairs", "Level 2", "DG")] == [
        "I'm on the first floor.",
        "I'm in the basement.",
        "I'm upstairs.",
        "I'm on the level 2.",
        "I'm in the DG.",
    ]
    spoken = [games.spoken_minutes(timedelta(seconds=seconds)) for seconds in (20, 70, 300)]
    assert spoken == ["less than a minute", "one minute", "5 minutes"]


# ---- Where she hides ----------------------------------------------------------------------------------


async def test_where_she_hides(home: Home) -> None:
    """In another room than she's asked in, on a display that's on, never twice in a row in the same one, and by night in
    no bedroom.
    """
    been = []
    for _ in range(12):
        assert "count to twenty" in (await home.say("let's play hide and seek") or "")
        been.append(home.hid)
        assert "I'm coming out" in (await home.say("stop playing") or "")
    assert set(been) == {"kitchen", "bedroom", "den"}
    assert all(a != b for a, b in zip(been, been[1:], strict=False))

    home.freezer.tick(rooms.ON_SECONDS + 5)
    home.heard_from("office", "den")
    await home.say("find Lena")
    assert home.hid == "den"

    home.freezer.move_to(ordinary_day(home.hass) + timedelta(hours=23, minutes=30))
    home.heard_from(*ROOMS)
    assert {s.area_id for s in hiding.spots(home.core, home.ids["office"])} == {"kitchen", "den"}


async def test_nowhere_to_hide(home: Home) -> None:
    """With no other display on she says so at once, and her model gets to know it when it asks."""
    home.freezer.tick(60)
    home.heard_from("office")
    assert await home.say("let's play hide and seek") == NowhereToHideError.said
    with pytest.raises(GameError, match="nowhere to hide"):
        home.core.games.start(games.HIDE, home.ids["office"])
    assert home.core.games.hiding is None and home.core.whereabouts.hidden is None
    # A TV that doesn't listen couldn't be told that she's found.
    home.heard_from("den", tv=True)
    assert await home.say("let's play hide and seek")
    home.game.drop()
    home.core.hub.report(home.ids["den"], [], 40, None, "idle", wall=True, tv=True)
    assert await home.say("let's play hide and seek") == NowhereToHideError.said


async def test_displays_she_can_be_seen_on(home: Home) -> None:
    """Two rooms with her figure are enough to hide in just those. With one, she'd always be there: then it's any display,
    and she's only seen on that one. What she says first is the same wherever she is.
    """
    home.figure("office", "kitchen", "den")
    for _ in range(6):
        assert "touch me" in (await home.say("find Lena") or "")
        assert home.hid in ("kitchen", "den") and home.game.spot.seen
        assert home.core.whereabouts.hidden == home.game.spot.device_id
        await home.say("stop playing")

    home.core.whereabouts.screens.clear()
    home.figure("office", "kitchen")
    places = set()
    for _ in range(12):
        assert "touch me" in (await home.say("find Lena") or "")
        places.add(home.hid)
        assert home.game.spot.seen == (home.hid == "kitchen")
        assert home.core.whereabouts.looks == [home.ids["kitchen"]]
        await home.say("stop playing")
    assert len(places) == 3

    # A phone is with someone, and a display that shows something else hides nobody.
    home.core.whereabouts.screens.clear()
    home.figure("kitchen", kind=PHONE)
    home.figure("den", shows=False)
    assert home.core.whereabouts.on_screen() == {}


async def test_she_stays_hidden(home: Home) -> None:
    """Somebody talking to her elsewhere doesn't bring her there until the game is over."""
    where = home.core.whereabouts
    home.figure(*ROOMS)
    await home.say("find Lena")
    hid = home.ids[home.hid]
    assert set(where.looks) == {home.ids[name] for name in ROOMS if name != "office"}
    for screen in where.screens.values():
        screen.busy = where.clock()
    where.look()
    later = where.clock() + NOWHERE_SECONDS[1]
    where.clock = lambda: later
    where.look()
    assert where.to == hid and not where.hurry
    where.come_out()
    assert where.hidden is None
    where.screens[hid].busy = None
    where.look()
    assert where.to != hid and where.hurry


async def test_she_moves_when_her_display_goes(home: Home) -> None:
    """She hides somewhere else, says so with the next hint, and starts over with those. With nowhere left she comes out."""
    await home.say("find Lena")
    first = home.hid
    await home.say("hint", first)
    await home.say("hint", "office")
    assert home.game.told
    home.core.hub._offline.add(home.ids[first])
    others = [name for name in ROOMS if name != first]
    await home.pass_seconds(games.MOVE_SECONDS + 30, *others)
    assert home.hid not in (first, "office") and not home.game.told
    home.called_out()
    assert (await home.say("hint") or "").startswith("I had to move, so forget the old hints.")
    assert "had to move" not in (await home.say("hint") or "")

    home.core.hub._offline.update(home.ids[name] for name in others if name != "office")
    await home.pass_seconds(games.MOVE_SECONDS + 30, "office", used_ago=5)
    assert home.core.games.hiding is None
    (said,) = home.called_out()
    assert said[0] == "office" and "so I've come out" in said[1]


# ---- Hints --------------------------------------------------------------------------------------------


async def test_hints_are_true_and_name_no_room(home: Home) -> None:
    """What fits more rooms comes first, what's only in one comes last, and in the end it's a letter. Never the room, never
    something that isn't there, and never the same twice.
    """
    home.sensor("kitchen.light.Ceiling", "on")
    home.sensor("den.light.Ceiling", "on")
    home.sensor("bedroom.light.Ceiling", "off")
    home.sensor("kitchen.sensor.Fridge temperature", "4")
    home.sensor("kitchen.switch.Kitchen Lamp", "off")
    home.sensor("den.light.Reading lamp", "on")
    home.sensor("kitchen.switch.Dishwasher", "unavailable")
    home.sensor("bedroom.light.Bedroom fan light", "off")
    kitchen = hiding.Spot(home.ids["kitchen"], "kitchen", False, False)
    among = [kitchen, *(hiding.Spot(home.ids[name], name, False, False) for name in ("bedroom", "den"))]
    told: list[str] = []
    hints = []
    for _ in range(6):
        about, hint = hiding.next_hint(home.core, kitchen, among, told, random.Random(1))
        told.append(about)
        hints.append(hint)
    assert sorted(hints[:3]) == ["I'm on the first floor.", "There is a lamp in here.", "There's a light on in here."]
    assert hints[3:] == ["There is a fridge in here.", *["The room I'm in starts with the letter K."] * 2]
    assert not any("kitchen" in hint.lower() or "dishwasher" in hint for hint in hints)
    assert "thing a bed" not in hiding.facts(home.core, "bedroom", False)


async def test_who_is_in_there(home: Home) -> None:
    """Whether she's alone, and on a TV, as far as anything can tell."""
    entity_id = home.sensor("den.binary_sensor.Motion", "on", device_class="occupancy")
    assert hiding.facts(home.core, "den", True) == {
        "floor": "I'm on the first floor.",
        "company": "Somebody's in here with me.",
        "screen": "I'm on a TV.",
    }
    home.hass.states.async_set(entity_id, "off", {"device_class": "occupancy"})
    home.freezer.tick(600)
    assert hiding.facts(home.core, "den", False)["company"] == "I'm all by myself in here."


async def _hide_in(home: Home, name: str) -> None:
    """A game with her in this room."""
    for _ in range(100):
        await home.say("find Lena")
        if home.hid == name:
            return
        home.game.drop()
    pytest.fail(f"She never hides in the {name}")


async def test_warm_and_cold(home: Home) -> None:
    """How close they are goes by the room and the floor of the display they ask on."""
    await _hide_in(home, "bedroom")
    assert (await home.say("hint", "den") or "").startswith("You're cold.")
    assert await home.say("where are you?", "bedroom") == "You're boiling hot! Have a good look around."
    home.game.drop()
    await _hide_in(home, "den")
    assert (await home.say("hint", "kitchen") or "").startswith("You're warm.")
    # Where the game's on the screen she asks on, and listens; elsewhere she doesn't.
    assert (await home.say("hint") or "").endswith("Where am I?")
    assert not (await home.say("hint", "kitchen") or "").endswith("?")
    area = ar.async_get(home.hass).async_get_area_by_name("Kitchen")
    assert area is not None
    ar.async_get(home.hass).async_update(area.id, floor_id=None)
    assert (await home.say("hint", "kitchen") or "").startswith("Not in this room.")


async def test_calling_out_a_hint(home: Home) -> None:
    """After a while she calls one out by herself, only where somebody is: not into an empty room, a film, a bedroom at
    night or a room where only the dog may be, and not with Do not disturb on.
    """
    motion = home.sensor("kitchen.binary_sensor.Motion", "off", device_class="occupancy")
    home.freezer.tick(600)
    home.heard_from(*ROOMS)
    await _hide_in(home, "den")
    await home.pass_seconds(200, *ROOMS)
    assert home.called_out() == []

    home.hass.states.async_set(motion, "on", {"device_class": "occupancy"})
    home.core.presence["do_not_disturb"] = True
    await home.pass_seconds(20, *ROOMS)
    assert home.called_out() == []
    home.core.presence["do_not_disturb"] = False
    await home.pass_seconds(20, *ROOMS)
    (said,) = home.called_out()
    assert said[0] == "kitchen" and said[1].startswith("You're warm.") and home.game.hints == 1
    # Not again right away.
    await home.pass_seconds(60, *ROOMS)
    assert home.called_out() == []

    looks_first = home.core.briefings.looks_first
    home.core.briefings.looks_first = lambda core, device: True  # type: ignore[method-assign]
    await home.pass_seconds(100, *ROOMS)
    assert home.called_out() == []
    home.core.briefings.looks_first = looks_first  # type: ignore[method-assign]
    await home.pass_seconds(20, *ROOMS)
    assert len(home.called_out()) == 1


# ---- Finding her --------------------------------------------------------------------------------------


async def test_finding_her(home: Home) -> None:
    """In her room she's found; in another she isn't, and naming the right one from there doesn't do it either."""
    await _hide_in(home, "den")
    assert await home.say("found you!", "kitchen") == "Nope, I'm not in here. You're warm."
    assert await home.say("are you in the bedroom?", "kitchen") == "No, not there."
    assert await home.say("are you upstairs", "kitchen") == "No, not there."
    assert await home.say("are you on the first floor", "kitchen") == "Yes, I am. But where?"
    assert await home.say("you're in the den!", "kitchen") == "Maybe. You'd better come and look."
    home.freezer.tick(150)
    home.heard_from(*ROOMS)
    said = await home.say("Found you!", "den") or ""
    assert "That took 2 minutes, without a single hint. Want to go again?" in said
    assert home.core.games.hiding is None and home.core.whereabouts.hidden is None
    shown = home.core.games.for_display(home.ids["office"])
    assert shown is not None and shown["over"] and shown["log"] == ["✓ The Den"]
    assert home.core.games.for_display(home.ids["den"]) is None

    # "Yes" there starts another round, and nowhere else, nor long after.
    assert await home.say("yes", "kitchen") is None
    assert "count to twenty" in (await home.say("yes!", "den") or "")
    assert home.hid != "den"
    assert "I was in" in (await home.say("we give up", "office") or "")
    home.freezer.tick(games.AGAIN_SECONDS + 1)
    assert await home.say("again", "office") is None


async def test_from_a_phone(home: Home) -> None:
    """A phone is in no room, so whoever's walking around with it says which one."""
    await _hide_in(home, "kitchen")
    assert await home.say("found you", "phone") == "Have you? Which room am I in, then?"
    assert "That took" in (await home.say("the kitchen", "phone") or "")


async def test_on_a_tv(home: Home) -> None:
    """Nobody can touch a TV, so its room is enough, from anywhere."""
    home.heard_from("den", tv=True)
    await _hide_in(home, "den")
    assert "That took" in (await home.say("is she in the den?", "kitchen") or "")


async def test_touching_her(home: Home) -> None:
    """The app says that somebody did: on the display she's hiding on she cheers, and on another nothing happens."""
    url = "/api/lena/figure/where"
    home.freezer.move_to(dt_util.utcnow())

    async def touch(name: str) -> tuple[int, Any]:
        headers = await _signed_in(home.hass)
        response = await home.client.post(url, json={"id": name, "found": True}, headers=headers)
        return response.status, await response.json()

    assert await touch("den") == (200, {"found": False})
    await _hide_in(home, "den")
    assert await touch("kitchen") == (200, {"found": False})
    assert (await touch("nobody"))[0] == 404
    assert await touch("den") == (200, {"found": True})
    (command,) = [c for c in home.core.hub._queue if c.type == "announce"]
    assert command.device_id == home.ids["den"] and command.data["listen"]
    assert await touch("den") == (200, {"found": False})
    assert "count to twenty" in (await home.say("yes please", "den") or "")


async def _signed_in(hass: HomeAssistant) -> dict[str, str]:
    from .test_chatting import signed_in

    return await signed_in(hass)


# ---- Everything else that goes on ---------------------------------------------------------------------


async def test_the_rest_of_the_house(home: Home, referee: Referee) -> None:  # noqa: F811
    """What isn't about the game goes on to her as always, without asking her model first, and doesn't keep it going."""
    await _hide_in(home, "den")
    last = home.game.last
    home.freezer.tick(30)
    for said in ("turn on the light", "stop", "one two three", "set a timer for the oven"):
        assert await home.say(said, "kitchen") is None
    assert home.game.last == last and not referee.asked
    # Her prompt doesn't say where she is: she doesn't know.
    prompt = home.core.games.context(home.ids["kitchen"]) or ""
    assert "hide and seek" in prompt and "den" not in prompt.lower().split()
    # Her model may pass something on: she isn't telling.
    assert "not telling" in await home.core.games.turn("is she behind the couch", home.ids["kitchen"])
    assert "I'm coming out" in home.core.games.stop(home.ids["kitchen"])


async def test_where_they_began(home: Home, referee: Referee) -> None:  # noqa: F811
    """There the microphone is still open: counting and chatter get no answer, and the words of every game work."""
    await _hide_in(home, "den")
    assert await home.say("one two three four") == games.LISTENING_ON and not referee.asked
    referee.will_say("not_an_answer")
    assert await home.say("Mia, you go upstairs") == games.LISTENING_ON
    referee.will_say("about_you")
    assert await home.say("is it dark where you are") == "I'm not telling. Where am I?"
    referee.will_say("something_else")
    assert await home.say("turn on the light") is None
    assert await home.say("turn on the light") is None  # nor when her model doesn't answer
    assert await home.say("what's the score") == "I've been hiding for less than a minute. Where am I?"
    shown = home.core.games.for_display(home.ids["office"])
    assert shown is not None and shown["question"] == "Where am I?" and shown["where"] == "Hiding"
    await home.say("hint")
    assert home.game.where() == "1 hint so far"
    assert "I was in the Den!" in (await home.say("I give up") or "")


async def test_other_games(home: Home) -> None:
    """A quiz where it began ends it, and one elsewhere doesn't. Asked for it again she's hiding already, until her model
    starts another.
    """
    await home.say("find Lena")
    first = home.game
    assert await home.say("let's play a quiz", "kitchen")
    assert home.core.games.hiding is first
    assert await home.say("find Lena", "den") == "I'm hiding already. Come and find me!"
    assert "count to twenty" in home.core.games.start(games.HIDE, home.ids["den"])
    assert first.over and home.game is not first
    assert await home.say("let's play a quiz", "den")
    assert home.core.games.hiding is None and home.core.whereabouts.hidden is None


async def test_an_emergency_ends_it(home: Home, monkeypatch: pytest.MonkeyPatch) -> None:
    """She's out at once, without a word about the game."""
    await home.say("find Lena")
    game = home.game
    monkeypatch.setattr(type(home.core.emergency), "holding", property(lambda _: True))
    game.look()
    assert game.over and home.core.whereabouts.hidden is None and home.called_out() == []


async def test_nobody_looks_for_her(home: Home) -> None:
    """After ten minutes without a word she's won, and says where she was if somebody's there to hear it."""
    home.sensor("kitchen.binary_sensor.Motion", "on", device_class="occupancy")
    await _hide_in(home, "bedroom")
    await home.pass_seconds(games.WON_MINUTES * 60 + 20, *ROOMS)
    assert home.core.games.hiding is None
    assert home.called_out()[-1] == ("kitchen", "I win! I was in the Bedroom.")


async def test_somebody_goes_to_sleep(home: Home) -> None:
    """A bedroom that's gone quiet is no place to hide any more."""
    await _hide_in(home, "bedroom")
    home.freezer.move_to(ordinary_day(home.hass) + timedelta(hours=23, minutes=30))
    home.game.last = home.game.since = dt_util.utcnow()
    await home.pass_seconds(games.MOVE_SECONDS + 30, *ROOMS)
    assert home.hid != "bedroom"


async def test_her_model_starts_it(home: Home) -> None:
    """Asked in other words, through play_game."""
    from custom_components.lena.llm_api import GameTool

    context = llm.LLMContext("test", None, "en", "conversation", home.ids["office"])
    args = {"action": "start", "game": "hide_and_seek"}
    result = await GameTool().async_call(home.hass, llm.ToolInput("play_game", args), context)
    assert "count to twenty" in str(result.data["say"]) and home.game
