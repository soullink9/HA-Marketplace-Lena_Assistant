"""Putting something on a display's screen when someone asks (opening.py), and the many ways of asking for it
(opening_words.py). Every sentence here is said on the kitchen tablet unless it says otherwise.
"""

from collections.abc import AsyncGenerator
from typing import Any
from unittest.mock import patch

from homeassistant.components.frontend import async_register_built_in_panel
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er, llm
import pytest

from custom_components.lena import opening_words as words
from custom_components.lena.const import DOMAIN
from custom_components.lena.core import LenaCore
from custom_components.lena.opening import OpenError
from custom_components.lena.runtime import loaded_core

from .test_display_settings import camera
from .test_lena import setup_with_assist
from .test_talking import Model, her_agent, said, say, server

CAMERAS = {
    "camera.back_yard": "Back Yard",
    "camera.front_door": "Front Door",
    "camera.driveway": "Driveway Camera",
    "camera.garage": "Garage",
    "camera.nursery": "Nursery",
}
ALBUM = {"id": "media-source://immich/me/albums/summer", "name": "Summer"}
UP_BACK_YARD = {"up": "camera", "camera": "camera.back_yard"}


class House:
    """Lena with a tablet in the kitchen and one in the office, and a TV in the living room."""

    def __init__(self, hass: HomeAssistant, core: LenaCore, client: Any) -> None:
        """No displays yet."""
        self.hass, self.core, self.client = hass, core, client
        self.devices: dict[str, str] = {}

    async def add(self, display: str, name: str, room: str | None, **sync: Any) -> str:
        """Registers a display, puts it in a room and has it sync once; returns its device id."""
        answer = await self.client.post("/api/lena/display", json={"id": display, "name": name})
        device_id: str = (await answer.json())["device_id"]
        if room:
            area = ar.async_get(self.hass).async_get_or_create(room)
            dr.async_get(self.hass).async_update_device(device_id, area_id=area.id)
        self.devices[display] = device_id
        await self.sync(display, **sync)
        return device_id

    async def sync(self, display: str, **more: Any) -> list[dict[str, Any]]:
        """A display's sync, saying what's on its screen; returns what it's told to show."""
        screen = {"cameras": more.pop("cameras", True), "up": more.pop("up", ""), "camera": more.pop("camera", "")}
        body = {"id": display, "wall": True, "tv": display == "tv", "screen": screen, **more}
        response = await self.client.post("/api/lena/display/sync", json=body)
        assert response.status == 200
        return [c for c in (await response.json())["commands"] if c["type"] == "show"]

    async def choose(self, **options: Any) -> None:
        """Changes Lena's options, which loads her anew, so every display syncs again."""
        entry = self.core.entry
        self.hass.config_entries.async_update_entry(entry, options={**entry.options, **options})
        await self.hass.async_block_till_done()
        core = loaded_core(self.hass)
        assert core is not None
        self.core = core
        for display in self.devices:
            await self.sync(display)

    async def ask(self, text: str, display: str = "kitchen") -> tuple[str | None, dict[str, Any]]:
        """Says something on a display: her answer (None: not for here), and what some display then shows, as
        {"on": which, "what": …}.
        """
        before = list(self.core.hub._queue)
        answer = self.core.opening.heard(text, self.devices[display])
        new = [command for command in self.core.hub._queue if command not in before]
        assert len(new) <= 1
        if not new:
            return answer, {}
        self.core.hub.withdraw(new[0])
        on = next(name for name, device_id in self.devices.items() if device_id == new[0].device_id)
        return answer, {"on": on, **new[0].data}


@pytest.fixture
async def house(hass: HomeAssistant, hass_client) -> AsyncGenerator[House]:
    """A house with five cameras, all but the nursery's chosen for the displays, and a few dashboards."""
    for entity_id, name in CAMERAS.items():
        camera(hass, entity_id, name)
    await setup_with_assist(hass)
    core = loaded_core(hass)
    assert core is not None
    found = House(hass, core, await hass_client())
    await found.choose(display_cameras=[c for c in CAMERAS if c != "camera.nursery"], display_album=ALBUM)
    async_register_built_in_panel(hass, "home", "home", frontend_url_path="home", update=True)
    async_register_built_in_panel(hass, "lovelace", "Map", frontend_url_path="map", update=True)
    async_register_built_in_panel(hass, "history", "history", frontend_url_path="history", update=True)
    async_register_built_in_panel(
        hass, "media-browser", "media_browser", frontend_url_path="media-browser", update=True
    )
    async_register_built_in_panel(hass, "energy", "energy", frontend_url_path="energy", update=True)
    async_register_built_in_panel(hass, "lovelace", "Garage", frontend_url_path="garage-things")
    async_register_built_in_panel(
        hass, "lovelace", "Secret plans", frontend_url_path="secret-plans", require_admin=True
    )
    await found.add("kitchen", "Kitchen tablet", "Kitchen")
    await found.add("office", "Office tablet", "Office")
    await found.add("tv", "Living Room TV", "Living Room")
    ar.async_get(hass).async_get_or_create("Laundry Room")
    yield found


ONE_CAMERA = [
    "Hey Lena, can you bring up the back yard camera feed?",
    "Can you bring up the back yard camera feed",
    "bring up the backyard camera",
    "bring the back yard camera up",
    "bring me up the back yard camera please",
    "Pull up the back yard cam",
    "pull the backyard camera up for me",
    "put up the back yard camera",
    "Put the back yard camera on",
    "put the back yard camera on the screen",
    "put the back yard camera up on the screen please",
    "Show me the back yard camera",
    "show the back yard",
    "Show me the back yard.",
    "Show us the back yard, please",
    "could you please show me the back yard camera real quick",
    "would you show me what the back yard camera sees",
    "Open the back yard camera",
    "open up the backyard cam",
    "open the camera in the back yard",
    "Open the back yard feed",
    "Back yard camera",
    "back yard camera please",
    "the backyard camera",
    "camera back yard",
    "live feed from the back yard camera",
    "Show me the live view of the back yard",
    "show me the video from the back yard camera",
    "Let me see the back yard",
    "let me see the back yard camera",
    "Can I see the back yard camera?",
    "can I see the back yard",
    "Could we see the back yard please",
    "I want to see the back yard camera",
    "I'd like to see the back yard",
    "I wanna see the backyard",
    "I need to see the back yard camera",
    "let's see the back yard camera",
    "Let me take a look at the back yard",
    "can I get a look at the back yard camera",
    "view the back yard camera",
    "Display the back yard camera",
    "go to the back yard camera",
    "switch to the back yard camera",
    "switch the camera to the back yard",
    "get me the back yard camera",
    "give me the back yard camera",
    "Give me a view of the back yard",
    "i want the back yard camera",
    "start the back yard camera",
    "Show me out back",
    "let me see out back",
    "Show me the camera out back",
    "What's going on out back?",
    "Show me who's out back",
    "let me see who's in the back yard",
    "what's happening in the back yard",
    "Show me what's going on in the back yard",
    "let me see what's going on out back",
    "Would you mind showing me the back yard camera",
    "I want you to show me the back yard camera",
    "are you able to pull up the back yard camera",
    "could you put the back yard camera on for me",
    "Lena, back yard camera, please.",
    "do you think you could bring up the camera for the back yard",
    "show me the back yards camera",
    "throw the back yard camera up",
    "Can you get the back yard camera up on this screen?",
]


async def test_ways_of_asking_for_a_camera(house: House) -> None:
    """All of these are the back yard's camera, live, on the display they're at."""
    for text in ONE_CAMERA:
        answer, got = await house.ask(text)
        assert got == {"on": "kitchen", "what": "camera", "camera": "camera.back_yard"}, (text, answer)
        assert answer == "Here is the Back Yard camera."


ALL_CAMERAS = [
    "Show me the cameras",
    "show me all the cameras",
    "open the cameras",
    "cameras",
    "bring up the security cameras",
    "pull up the camera view",
    "Let me see the house cameras",
    "can I see all of the cameras?",
    "show me the camera feeds",
    "camera view",
    "put the cameras up",
    "show the surveillance cameras",
]


async def test_ways_of_asking_for_all_cameras(house: House) -> None:
    """All of them, as a grid."""
    for text in ALL_CAMERAS:
        assert await house.ask(text) == ("Here are the cameras.", {"on": "kitchen", "what": "cameras"}), text


NOTHING = [
    "Open the garage door",
    "open the garage",
    "close the garage",
    "Close the garage door",
    "open the front door",
    "unlock the front door",
    "open the back yard gate",
    "Turn on the back yard",
    "put the news on the TV",
    "put the garage light on",
    "play Garage on the living room TV",
    "turn on the back yard lights",
    "turn on the back yard camera",
    "turn off the back yard camera",
    "Open the back yard blinds",
    "put on some music",
    "put the kettle on",
    "put the kitchen lights on",
    "bring up the heat",
    "turn up the volume",
    "Show me the weather",
    "show me a good time",
    "show me how to boil an egg",
    "Show me what you can do",
    "Check the back yard camera",
    "is anyone in the back yard",
    "Is anyone in the driveway?",
    "who's at the front door",
    "What do you see on the back yard camera?",
    "what does the back yard camera see",
    "can you see the back yard",
    "is the back yard camera working",
    "Keep an eye on the driveway",
    "how many cameras do we have",
    "remind me to clean the back yard camera",
    "The back yard is a mess",
    "back yard",
    "home",
    "the clock",
    "don't show me the back yard camera",
    "why did you open the back yard camera",
    "how do I open the back yard camera",
    "open the garage for me",
    "turn on the TV",
    "watch the driveway",
    "watch the news",
    "show me the thermostat",
    "show me photos of Rome",
    "show me a picture of a cat",
    "what's going on",
    "What's going on in the news?",
    "what's going on tonight",
    "what's happening tomorrow in the back yard",
    "show me the back yard camera recording from last night",
    "what did the driveway camera record yesterday",
    "set a timer for ten minutes",
    "cancel the timer",
    "how long is left on my timer",
    "stop",
    "never mind",
    "close it",
    "go back",
    "turn it off",
    "next",
    "turn on the clock",
    "tell me about the photos from Rome",
    "I want to see a movie",
    "let me see",
    "can you see me",
    "take a picture",
    "call the kitchen",
    "tell the living room dinner is ready",
    "play the garage band playlist",
    "I took the camera to the back yard",
    "buy a camera for the back yard",
    "add a camera to the shopping list",
    "good morning",
    "what time is it",
    "",
]


async def test_what_opens_nothing(house: House) -> None:
    """Near misses: they go on to her model, or to Home Assistant, as always."""
    for text in NOTHING:
        assert await house.ask(text) == (None, {}), text


WITH_ONE_UP = [
    ("Show me the front door instead", "camera.front_door"),
    ("the front door", "camera.front_door"),
    ("switch to the driveway", "camera.driveway"),
    ("What about the driveway?", "camera.driveway"),
    ("how about the garage", "camera.garage"),
    ("change it to the garage", "camera.garage"),
    ("no, the driveway", "camera.driveway"),
    ("go to the front door camera", "camera.front_door"),
    ("now show me the driveway", "camera.driveway"),
    ("I meant the garage", "camera.garage"),
    ("show me the garage camera instead please", "camera.garage"),
    ("Next camera", "next"),
    ("show me the next one", "next"),
    ("previous camera", "previous"),
    ("go back to the previous camera", "previous"),
    ("Stop showing the camera", "close"),
    ("stop showing me the camera please", "close"),
    ("stop showing the back yard", "close"),
    ("close the camera", "close"),
    ("close it", "close"),
    ("close that", "close"),
    ("Close", "close"),
    ("turn off the camera", "close"),
    ("turn the camera off", "close"),
    ("get rid of the camera", "close"),
    ("take the camera down", "close"),
    ("take that off the screen", "close"),
    ("take it down", "close"),
    ("hide the camera", "close"),
    ("I don't want to see the camera anymore", "close"),
    ("I'm done with the camera", "close"),
    ("exit the camera view", "close"),
    ("that's enough of the camera", "close"),
    ("okay you can close the camera now", "close"),
    ("go back", "back"),
    ("show me all the cameras", "cameras"),
    ("go home", "home"),
    ("go back to the home page", "home"),
    ("back to the dashboard", "home"),
]


async def test_with_a_camera_up(house: House) -> None:
    """Another one, or none, without starting over: "the front door" says enough while a camera is on the screen."""
    for text, what in WITH_ONE_UP:
        await house.sync("kitchen", **UP_BACK_YARD)
        answer, got = await house.ask(text)
        want = {"what": "camera", "camera": what} if what.startswith("camera.") else {"what": what}
        assert got == {"on": "kitchen", **want}, (text, answer)
        if what in ("close", "back"):
            assert answer == "Okay."


NOT_THE_PICTURE = [
    "close the garage door",
    "close the garage",
    "Turn off the lights",
    "turn off the back yard lights",
    "turn it off",
    "who is that",
    "What's the weather like?",
    "unlock the front door",
    "open the front door",
    "stop the music",
    "is that a raccoon",
    "tell me what you see",
    "stop the timer",
]


async def test_other_things_with_a_camera_up(house: House) -> None:
    """Everything else still goes to her, and leaves the picture where it is."""
    for text in NOT_THE_PICTURE:
        await house.sync("kitchen", **UP_BACK_YARD)
        assert await house.ask(text) == (None, {}), text


SCREENS = [
    ("open the photos", {"what": "photos"}),
    ("Show me the family photos", {"what": "photos"}),
    ("start the slideshow", {"what": "photos"}),
    ("turn on the slideshow", {"what": "photos"}),
    ("show me the clock", {"what": "clock"}),
    ("Show me my timers", {"what": "timers"}),
    ("open my alarms", {"what": "timers"}),
    ("bring up the timers and alarms", {"what": "timers"}),
    ("open settings", {"what": "settings"}),
    ("open your settings", {"what": "settings"}),
    ("go to the home page", {"what": "home"}),
    ("take me to the home screen", {"what": "home"}),
    ("show me the map", {"what": "page", "path": "map", "title": "Map"}),
    ("bring up the energy dashboard", {"what": "page", "path": "energy", "title": "Energy"}),
    ("open the garage dashboard", {"what": "page", "path": "garage-things", "title": "Garage"}),
    ("open the energy page please", {"what": "page", "path": "energy", "title": "Energy"}),
    ("open the history page", {"what": "page", "path": "history", "title": "History"}),
    ("show the media page", {"what": "page", "path": "media-browser", "title": "Media"}),
]


async def test_the_other_screens(house: House) -> None:
    """What the app has besides cameras."""
    for text, got in SCREENS:
        assert (await house.ask(text))[1] == {"on": "kitchen", **got}, text


A_ROOM = ["show me the laundry room", "open the laundry room page", "pull up the laundry room controls"]


async def test_a_rooms_page(house: House) -> None:
    """A room by its name, on the page Home Assistant makes of it."""
    for text in A_ROOM:
        area = ar.async_get(house.hass).async_get_area_by_name("Laundry Room")
        assert area is not None
        got = {
            "on": "kitchen",
            "what": "room",
            "path": f"home/areas-{area.id}",
            "area": area.id,
            "title": "Laundry Room",
        }
        assert await house.ask(text) == ("Here is the Laundry Room.", got), text


NO_PAGE = ["open the laundry room", "show me the secret plans dashboard", "open the energy", "show me the moon page"]


async def test_no_such_page(house: House) -> None:
    """A room needs clear words, and what's only for admins isn't for the wall."""
    for text in NO_PAGE:
        assert await house.ask(text) == (None, {}), text


ELSEWHERE = [
    ("Put the back yard camera on the living room TV", "tv"),
    ("show the back yard camera on the TV", "tv"),
    ("bring up the back yard on the TV in the living room", "tv"),
    ("open the back yard camera on the television", "tv"),
    ("show me the back yard camera in the living room", "tv"),
    ("On the living room TV, show the back yard camera", "tv"),
    ("put the back yard camera up on the TV please", "tv"),
    ("show the back yard camera on the office tablet", "office"),
    ("show the back yard in the office", "office"),
    ("show the back yard camera on the tablet in the office", "office"),
    ("show the back yard camera on the office display", "office"),
    ("send the back yard camera to the office", "office"),
    ("show the back yard camera on the kitchen tablet", "kitchen"),
    ("show the back yard camera on this tablet", "kitchen"),
    ("put the back yard on the living room TV", "tv"),
    ("send the back yard to the TV", "tv"),
    ("I want the back yard on the office tablet", "office"),
]


async def test_on_another_display(house: House) -> None:
    """The TV from the kitchen, by its room, its name or just "the TV" when there's one."""
    for text, on in ELSEWHERE:
        answer, got = await house.ask(text)
        assert got == {"on": on, "what": "camera", "camera": "camera.back_yard"}, (text, answer)
        where = {
            "tv": "The Back Yard camera is on the Living Room TV.",
            "office": "The Back Yard camera is on the Office tablet.",
        }
        assert answer == where.get(on, "Here is the Back Yard camera.")


async def test_the_sync_that_collects_it_is_from_before(house: House) -> None:
    """A camera is up for her as soon as she has asked for it: the sync that collects it still says what was there."""
    assert house.core.opening.heard("show me the back yard", house.devices["kitchen"])
    assert [c["camera"] for c in await house.sync("kitchen")] == ["camera.back_yard"]
    assert (await house.ask("the front door instead"))[1]["camera"] == "camera.front_door"
    await house.sync("kitchen")  # closed by hand
    assert await house.ask("the front door instead") == (None, {})


async def test_what_is_up_moves_and_closes(house: House) -> None:
    """ "Put it on the TV" is what's on the screen here, and "close the camera" finds it where it is."""
    await house.sync("kitchen", **UP_BACK_YARD)
    for text in (
        "put it on the TV",
        "put this on the living room tv",
        "move the camera to the TV",
        "switch it to the TV",
    ):
        assert (await house.ask(text))[1] == {"on": "tv", "what": "camera", "camera": "camera.back_yard"}, text
    await house.sync("kitchen")
    await house.sync("tv", **UP_BACK_YARD)
    assert await house.ask("close the camera") == ("Okay, it's off the Living Room TV.", {"on": "tv", "what": "close"})
    await house.sync("tv", **UP_BACK_YARD)
    assert (await house.ask("take the camera off the TV"))[1] == {"on": "tv", "what": "close"}
    await house.sync("tv", **UP_BACK_YARD)
    assert (await house.ask("stop showing the camera on the living room TV"))[1] == {"on": "tv", "what": "close"}
    await house.sync("tv", up="cameras")
    await house.sync("kitchen", up="cameras")
    assert (await house.ask("put it on the office tablet"))[1] == {"on": "office", "what": "cameras"}
    # Nothing is up anywhere by now, so nothing is closed.
    await house.sync("tv")
    await house.sync("kitchen")
    await house.sync("office")
    assert await house.ask("close the camera") == (None, {})
    assert await house.ask("put it on the TV") == (None, {})


async def test_which_one(house: House) -> None:
    """Two cameras fit: she asks, and takes the answer by name or by place. Anything else said isn't an answer."""
    camera(house.hass, "camera.front_porch", "Front Porch")
    await house.choose(display_cameras=[*CAMERAS, "camera.front_porch"])
    for reply, which in (
        ("the porch", "camera.front_porch"),
        ("the second one", "camera.front_porch"),
        ("the first one please", "camera.front_door"),
        ("front door", "camera.front_door"),
        ("show me the front porch", "camera.front_porch"),
    ):
        answer, got = await house.ask("show me the front camera")
        assert (answer, got) == ("Which one: Front Door or Front Porch?", {})
        assert (await house.ask(reply))[1] == {"on": "kitchen", "what": "camera", "camera": which}
    await house.ask("show me the front camera")
    assert await house.ask("never mind") == ("Okay.", {})
    await house.ask("show me the front camera")
    assert await house.ask("what's the weather") == (None, {})
    assert await house.ask("the second one") == (None, {})  # no longer an answer to anything
    # "What's going on out front" is for her to look, when it isn't clear which to show.
    assert await house.ask("what's going on out front") == (None, {})


async def test_a_different_camera(house: House) -> None:
    """The other one of two, else she asks which."""
    await house.sync("kitchen", **UP_BACK_YARD)
    answer, got = await house.ask("show me a different camera")
    assert (answer, got) == ("Which one: Front Door, Driveway Camera or Garage?", {})
    assert (await house.ask("the driveway"))[1]["camera"] == "camera.driveway"
    await house.choose(display_cameras=["camera.back_yard", "camera.garage"])
    await house.sync("kitchen", **UP_BACK_YARD)
    assert (await house.ask("another camera"))[1]["camera"] == "camera.garage"
    await house.choose(display_cameras=["camera.back_yard"])
    await house.sync("kitchen", **UP_BACK_YARD)
    assert await house.ask("the other camera") == ("That's the only camera I may show here.", {})
    assert (await house.ask("show me the camera"))[1]["camera"] == "camera.back_yard"
    await house.sync("kitchen", up="cameras")
    assert await house.ask("next camera") == (None, {})


async def test_what_she_may_not_show(house: House) -> None:
    """Cameras switched off on a display, one that isn't chosen, none chosen at all: she says what to do about it."""
    answer, got = await house.ask("show me the nursery camera")
    assert got == {} and answer is not None and answer.startswith("The Nursery camera isn't one I may show")
    await house.sync("kitchen", cameras=False)
    answer, got = await house.ask("bring up the back yard camera")
    assert got == {} and answer is not None and "Show the house's cameras" in answer
    assert (await house.ask("bring up the back yard camera on the TV"))[1]["on"] == "tv"
    await house.sync("kitchen")
    await house.choose(display_cameras=[])
    answer, got = await house.ask("show me the cameras")
    assert got == {} and answer is not None and answer.startswith("No cameras are chosen")
    await house.choose(display_album=None)
    answer, got = await house.ask("show me the photos")
    assert got == {} and answer is not None and answer.startswith("There's no photo album")


async def test_only_displays_that_are_on(house: House) -> None:
    """A display that hasn't been heard from can't be opened from outside, and one with an older app can't show things."""
    with patch("custom_components.lena.rooms.is_on", return_value=False):
        answer, got = await house.ask("put the back yard camera on the TV")
        assert got == {} and answer is not None and answer.startswith("I can't reach the Living Room TV")
        assert (await house.ask("show me the back yard camera"))[1]["on"] == "kitchen"  # it was heard here just now
    old = await house.add("hall", "Hall tablet", "Hall", screen=None)
    assert "hall" in house.devices and old not in house.core.opening.shows
    assert await house.ask("open the settings", "hall") == (None, {})  # its app does what it can itself


async def test_a_command_nobody_collects_is_dropped(house: House, freezer) -> None:
    """A display that comes on later doesn't open a camera nobody is waiting for; one that's there gets it at once."""
    device = house.devices["kitchen"]
    house.core.opening.heard("show me the back yard camera", device)
    assert [c["what"] for c in await house.sync("kitchen")] == ["camera"]
    house.core.opening.heard("show me the back yard camera", device)
    freezer.tick(31)
    assert await house.sync("kitchen") == []


async def test_names_from_home_assistant(house: House) -> None:
    """A camera goes by its aliases too, and by its room when it's the only one there."""
    device_id = camera(house.hass, "camera.g5", "G5 Turret", "G5 Turret")
    entities = er.async_get(house.hass)
    entities.async_update_entity("camera.g5", aliases=["Dog run"])
    area = ar.async_get(house.hass).async_get_or_create("Mudroom")
    dr.async_get(house.hass).async_update_device(device_id, area_id=area.id)
    await house.choose(display_cameras=[device_id])
    for text in ("show me the dog run", "bring up the mudroom camera", "show me the g5 turret camera"):
        assert (await house.ask(text))[1]["camera"] == device_id, text


async def test_a_voice_satellite_uses_its_rooms_display(house: House) -> None:
    """Asked through something without a screen, it goes to the display in that room; without one, to nobody."""
    entry = house.core.entry
    speaker = dr.async_get(house.hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={("test", "speaker")}
    )
    assert house.core.opening.heard("show me the back yard camera", speaker.id) is None
    area = ar.async_get(house.hass).async_get_area_by_name("Office")
    assert area is not None
    dr.async_get(house.hass).async_update_device(speaker.id, area_id=area.id)
    assert house.core.opening.heard("show me the back yard camera", speaker.id) == (
        "The Back Yard camera is on the Office tablet."
    )
    assert house.core.opening.heard("show me the back yard camera", None) is None


async def test_two_tvs(house: House) -> None:
    """ "The TV" with two of them: she asks which. In a room with one, it's that one."""
    await house.add("tv", "Living Room TV", "Living Room")
    first = house.devices["tv"]
    await house.add("den", "Den TV", "Den", tv=True)
    answer, got = await house.ask("show the back yard camera on the TV")
    assert (answer, got) == (
        "On which one: Den TV or Living Room TV?",
        {},
    ) or answer == "On which one: Living Room TV or Den TV?"
    assert (await house.ask("the den"))[1]["on"] == "den"
    assert (await house.ask("show the back yard camera on the TV", "den"))[1]["on"] == "den"
    assert first != house.devices["den"]
    assert (await house.ask("show the back yard camera on the other display"))[0] is not None


async def test_in_a_story(house: House) -> None:
    """While a story is told there, what's said belongs to it."""
    with patch.object(house.core.stories, "telling_on", return_value=True):
        assert await house.ask("show me the back yard camera") == (None, {})


async def test_her_model_can_do_it_too(house: House) -> None:
    """show_on_display, for what's asked in some other way: only while someone's at a device with a display near."""
    opening = house.core.opening
    kitchen = house.devices["kitchen"]
    assert opening.for_model(kitchen, "camera", "backyard", None) == {
        "showing": "the Back Yard camera",
        "on": "this display",
    }
    assert opening.for_model(kitchen, "cameras", None, "living room TV") == {
        "showing": "the cameras",
        "on": "Living Room TV",
    }
    assert opening.for_model(kitchen, "page", "Energy", None)["showing"] == "the Energy page"
    assert opening.for_model(kitchen, "room", "laundry room", None)["showing"] == "the Laundry Room"
    for what in ("photos", "clock", "timers", "settings", "home"):
        assert "showing" in opening.for_model(kitchen, what, None, None)
    with pytest.raises(OpenError, match="nothing"):
        opening.for_model(kitchen, "close", None, None)
    opening.for_model(kitchen, "camera", "garage", None)
    assert opening.for_model(kitchen, "close", None, None) == {"closed": "the Garage camera", "on": "this display"}
    for what, name, display, why in (
        ("camera", "swimming pool", None, "There are: Back Yard, Front Door"),
        ("page", "nothing like it", None, "Energy"),
        ("clock", None, "attic", "Kitchen tablet"),
        ("camera", "nursery", None, "isn't one I may show"),
    ):
        with pytest.raises(OpenError, match=why):
            opening.for_model(kitchen, what, name, display)
    alone = dr.async_get(house.hass).async_get_or_create(
        config_entry_id=house.core.entry.entry_id, identifiers={("test", "speaker")}
    )
    with pytest.raises(OpenError, match="which display"):
        opening.for_model(alone.id, "clock", None, None)


async def _tools(hass: HomeAssistant, device_id: str | None) -> llm.APIInstance:
    """Her tools for a request through a device."""
    asked = llm.LLMContext(platform="test", context=None, language="en", assistant="conversation", device_id=device_id)
    return await llm.async_get_api(hass, DOMAIN, asked)


async def test_the_tool_and_her_context(house: House) -> None:
    """The tool is there when talking through a display, never for an automation; and she knows what's on that screen."""
    api = await _tools(house.hass, house.devices["kitchen"])
    assert "show_on_display" in [tool.name for tool in api.tools]
    assert "On this display's screen right now" not in api.api_prompt
    got = await api.async_call_tool(llm.ToolInput("show_on_display", {"what": "camera", "name": "driveway"}))
    assert got.data == {"showing": "the Driveway Camera", "on": "this display"}
    refused = await api.async_call_tool(llm.ToolInput("show_on_display", {"what": "camera", "name": "moon"}))
    assert refused.error and refused.data["showing"] is False
    api = await _tools(house.hass, house.devices["kitchen"])
    assert "On this display's screen right now: the Driveway Camera." in api.api_prompt
    assert "show_on_display" not in [tool.name for tool in (await _tools(house.hass, None)).tools]


async def test_said_to_her(house: House) -> None:
    """Through her talking agent it takes no model at all, so it works with her AI server down too."""
    model = Model("Sunny.")
    server(house.hass, model, her_agent())
    await house.hass.async_block_till_done()
    assert "What" not in said(await say(house.hass, "show me the weather"))
    assert len(model.asked) == 1


def test_words() -> None:
    """The rules on their own, where a house makes no difference."""
    assert words.wish("show me " + "a very long story " * 6 + "about the camera") is None
    assert words.tidy("Hey Lena, could you please open the cameras for me, thanks") == "open the cameras"
    assert words.fits("", "Back Yard") == 0
    assert words.fits("bak yard", "Back Yard") == 1
    assert words.picked("the third one", ["A", "B"]) is None
    assert words.picked("the last one", ["Hall", "Attic"]) == 1
