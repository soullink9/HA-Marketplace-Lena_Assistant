"""The displays' settings, set once for the home: what each display gets, what it takes over from the time each was set
on its own, and the pages of Configure (display_settings.py, albums.py, config_flow.py).
"""

from typing import Any
from unittest.mock import patch

from homeassistant.components import assist_pipeline
from homeassistant.components.assist_satellite import AssistSatelliteConfiguration
from homeassistant.components.media_player import BrowseError, BrowseMedia
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.lena import async_remove_config_entry_device, display_settings
from custom_components.lena.display_defaults import CHOICES, DEFAULTS
from custom_components.lena.displays import display_id_of, displays
from custom_components.lena.runtime import loaded_core

from .test_lena import OPTIONS, _display, open_page, setup

# What an app from before reports, when nothing was ever changed on it.
UNTOUCHED = {
    **{key.removeprefix("display_"): value for key, value in DEFAULTS.items()},
    "photos": False,
    "album": "",
    "album_name": "",
}
SUMMER = {"photos": True, "album": "media-source://immich/me/albums/summer", "album_name": "Summer"}
WINTER = {"photos": True, "album": "media-source://immich/me/albums/winter", "album_name": "Winter"}


class Home:
    """Lena with a kitchen and a hall display, and what each gets with its sync."""

    def __init__(self, hass: HomeAssistant, entry: MockConfigEntry, client: Any) -> None:
        self.hass, self.entry, self.client = hass, entry, client

    async def sync(self, display: str, had: dict[str, Any] | None = None, wall: bool = True) -> dict[str, Any]:
        body = {"id": display, "wall": wall} | ({"had": had} if had is not None else {})
        response = await self.client.post("/api/lena/display/sync", json=body)
        assert response.status == 200
        settings: dict[str, Any] = (await response.json())["settings"]
        return settings


async def home(hass: HomeAssistant, hass_client, options: dict[str, Any] | None = None) -> Home:
    """A home with two displays that haven't said anything yet."""
    entry = await setup(hass, options=dict(OPTIONS, **(options or {})))
    client = await hass_client()
    await _display(hass, client, "kitchen", "Kitchen tablet", "Kitchen")
    await _display(hass, client, "hall", "Hall tablet", "Hall")
    await hass.async_block_till_done()
    return Home(hass, entry, client)


def camera(hass: HomeAssistant, entity_id: str, name: str, device: str | None = None) -> str:
    """A camera in the house, on a device of its own when [device] names it; returns the id the app knows it by."""
    if device is None:
        hass.states.async_set(entity_id, "idle", {"friendly_name": name})
        return entity_id
    source = next(iter(hass.config_entries.async_entries("unifiprotect")), None)
    if source is None:
        source = MockConfigEntry(domain="unifiprotect")
        source.add_to_hass(hass)
    found = dr.async_get(hass).async_get_or_create(
        config_entry_id=source.entry_id, identifiers={("unifiprotect", device)}, name=device
    )
    er.async_get(hass).async_get_or_create(
        "camera", "unifiprotect", entity_id, suggested_object_id=entity_id.split(".")[1], device_id=found.id
    )
    hass.states.async_set(entity_id, "idle", {"friendly_name": name})
    return found.id


def sensor(hass: HomeAssistant, name: str, room: str, device_class: str = "motion") -> str:
    """A motion sensor in a room."""
    area = ar.async_get(hass).async_get_area_by_name(room)
    assert area is not None
    entry = er.async_get(hass).async_get_or_create("binary_sensor", "test", name, suggested_object_id=name)
    er.async_get(hass).async_update_entity(entry.entity_id, area_id=area.id)
    hass.states.async_set(entry.entity_id, "off", {"device_class": device_class})
    return entry.entity_id


async def test_the_defaults_reach_every_display(hass: HomeAssistant, hass_client) -> None:
    """With nothing chosen, a display gets the defaults, no camera, and nothing that starts when someone walks in."""
    house = await home(hass, hass_client)
    sensor(hass, "kitchen_motion", "Kitchen")
    got = await house.sync("kitchen")
    assert {key: got[key.removeprefix("display_")] for key in DEFAULTS} == DEFAULTS
    assert (got["photos"], got["cameras"], got["wake_screen"], got["speak_first"]) == (False, [], [], [])
    assert "updates" not in got  # nobody chose: an address typed on the display stays


async def test_what_displays_had_is_where_the_home_starts(hass: HomeAssistant, hass_client) -> None:
    """The first display to report a changed setting decides it; one that was never changed decides nothing."""
    house = await home(hass, hass_client)
    assert (await house.sync("kitchen", UNTOUCHED))["look"] == "orb"
    changed = {**UNTOUCHED, "look": "bar", "wake_word": "jarvis", "screensaver_after": 600, "cutting_in": "nonsense"}
    got = await house.sync("hall", changed)
    assert (got["look"], got["wake_word"], got["screensaver_after"], got["cutting_in"]) == (
        "bar",
        "jarvis",
        600,
        "name",
    )
    # Another display that had something else follows the home.
    assert (await house.sync("kitchen", {**UNTOUCHED, "look": "glow"}))["look"] == "bar"


async def test_nothing_chosen_in_home_assistant_is_changed(hass: HomeAssistant, hass_client) -> None:
    """What's on the Displays page already stays, even where it's the default."""
    house = await home(hass, hass_client, {"display_look": "orb", "display_updates": ""})
    got = await house.sync("kitchen", {**UNTOUCHED, "look": "bar", "updates": "https://gitea.example.com/me"})
    assert got["look"] == "orb" and got["updates"] == ""


async def test_a_phone_does_not_decide_for_the_displays(hass: HomeAssistant, hass_client) -> None:
    """A phone's choices don't become the home's while there's a wall display; without one they do."""
    house = await home(hass, hass_client)
    assert (await house.sync("hall", {**UNTOUCHED, "look": "sheet"}, wall=False))["look"] == "sheet"
    house = Home(hass, house.entry, house.client)
    await house.sync("kitchen")
    got = await house.sync("hall", {**UNTOUCHED, "keep_listening": "off", **SUMMER}, wall=False)
    assert got["keep_listening"] == "always"


async def test_photos_that_differ_stay_a_displays_own(hass: HomeAssistant, hass_client) -> None:
    """The first display's screensaver is the home's; one with another album, or with the clock, keeps that."""
    house = await home(hass, hass_client)
    first = await house.sync("kitchen", {**UNTOUCHED, **SUMMER})
    assert (first["photos"], first["album"], first["album_name"]) == (True, SUMMER["album"], "Summer")
    assert (await house.sync("hall", {**UNTOUCHED, **WINTER}))["album"] == WINTER["album"]
    assert (await house.sync("kitchen"))["album"] == SUMMER["album"]
    assert "kitchen" not in house.entry.options["display_own"]
    # Reported again (the answer got lost): nothing changes, and one that has the home's follows it afterwards.
    before = house.entry.options
    await house.sync("kitchen", {**UNTOUCHED, **SUMMER})
    assert house.entry.options == before


async def test_a_display_without_photos_decides_nothing(hass: HomeAssistant, hass_client) -> None:
    """A TV that reports first doesn't make the clock everyone's: the first display with photos sets the home's, and the
    TV keeps its clock. With no photos anywhere, what's chosen on the Displays page is for all of them.
    """
    house = await home(hass, hass_client)
    assert not (await house.sync("hall", UNTOUCHED))["photos"]
    assert "display_screensaver" not in house.entry.options
    chosen = {**house.entry.options, "display_screensaver": "photos", "display_album": {"id": "x", "name": "X"}}
    before = house.entry.options
    hass.config_entries.async_update_entry(house.entry, options=chosen)
    assert (await house.sync("hall"))["album"] == "x"
    hass.config_entries.async_update_entry(house.entry, options=before)

    assert (await house.sync("kitchen", {**UNTOUCHED, **SUMMER}))["album"] == SUMMER["album"]
    assert house.entry.options["display_album"]["name"] == "Summer"
    assert not (await house.sync("hall"))["photos"]
    assert house.entry.options["display_own"] == {"hall": {"photos": {"on": False, "album": {}}}}


async def test_no_display_shows_a_camera_it_did_not(hass: HomeAssistant, hass_client) -> None:
    """Cameras: the first display's become the home's, another keeps exactly its own, also when it had none."""
    house = await home(hass, hass_client)
    assert (await house.sync("hall", {**UNTOUCHED, "cameras": []}))["cameras"] == []
    assert (await house.sync("kitchen", {**UNTOUCHED, "cameras": ["door", "yard", 7]}))["cameras"] == ["door", "yard"]
    assert (await house.sync("hall"))["cameras"] == []
    assert (await house.sync("hall", {**UNTOUCHED, "cameras": ["yard", "door"]}))["cameras"] == []


async def test_walking_in(hass: HomeAssistant, hass_client) -> None:
    """A display that had a sensor goes on with its room's; the others start only once it's every display."""
    house = await home(hass, hass_client)
    typed = {**UNTOUCHED, "wake_sensor": "binary_sensor.typed", "speak_sensor": "not an entity"}
    got = await house.sync("kitchen", typed)
    assert got["wake_screen"] == ["binary_sensor.typed"]  # its room has none
    assert got["speak_first"] == []
    motion = sensor(hass, "kitchen_motion", "Kitchen")
    hall = sensor(hass, "hall_presence", "Hall", "occupancy")
    sensor(hass, "hall_door", "Hall", "door")
    assert (await house.sync("kitchen"))["wake_screen"] == [motion]
    assert (await house.sync("hall"))["wake_screen"] == []

    options = dict(house.entry.options)
    hass.config_entries.async_update_entry(house.entry, options={**options, "display_wake_screen": "every"})
    assert (await house.sync("hall"))["wake_screen"] == [hall]
    hass.config_entries.async_update_entry(house.entry, options={**options, "display_wake_screen": "off"})
    assert (await house.sync("kitchen"))["wake_screen"] == []


async def test_a_bedroom_is_not_lit_at_night(hass: HomeAssistant, hass_client) -> None:
    """Motion in a bedroom at night doesn't wake the screen."""
    house = await home(hass, hass_client, {"display_wake_screen": "every"})
    motion = sensor(hass, "kitchen_motion", "Kitchen")
    core = loaded_core(hass)
    assert (await house.sync("kitchen"))["wake_screen"] == [motion]
    with patch.object(type(core), "quiet", return_value=True):
        assert (await house.sync("kitchen"))["wake_screen"] == []


async def test_speaking_first_switched_off(hass: HomeAssistant, hass_client) -> None:
    """Off for the home is off on an app from before too, which goes on asking."""
    house = await home(hass, hass_client, {"display_speak_first": "off"})
    core = loaded_core(hass)
    assert core is not None
    kitchen = next(d for d in displays(hass, house.entry.entry_id) if display_id_of(d) == "kitchen")
    with patch.object(core.briefings, "_plan") as plan:
        assert await core.briefings.something_to_say(core, kitchen, "binary_sensor.x", True) == ("", False)
        plan.assert_not_called()


async def test_only_an_admins_app_says_where_updates_come_from(
    hass: HomeAssistant, hass_client, hass_read_only_user, hass_read_only_access_token
) -> None:
    """The address every display installs from is only taken over from an admin."""
    house = await home(hass, hass_client, {"access_users": [hass_read_only_user.id]})
    typed = {**UNTOUCHED, "updates": "https://gitea.example.com/me/"}
    guest = Home(hass, house.entry, await hass_client(hass_read_only_access_token))
    assert "updates" not in await guest.sync("kitchen", typed)
    assert "updates" not in await house.sync("kitchen", {**UNTOUCHED, "updates": "http://gitea.example.com/me"})
    assert (await house.sync("kitchen", typed))["updates"] == "https://gitea.example.com/me"


@pytest.mark.parametrize(
    ("typed", "address"),
    [
        (" https://gitea.example.com/me/ ", "https://gitea.example.com/me"),
        ("https://example.com:3000/gitea/me/repo", "https://example.com:3000/gitea/me/repo"),
        ("http://gitea.example.com/me", None),
        ("https://gitea.example.com", None),
        ("https://name:word@gitea.example.com/me", None),
        ("https://gitea.example.com/me?x=1", None),
        ("https://[broken/me", None),
        ("gitea", None),
    ],
)
def test_update_address(typed: str, address: str | None) -> None:
    """Only an https address with an account, as the app takes."""
    assert display_settings.update_address(typed) == address


async def test_the_voice_assistants_speech(hass: HomeAssistant, hass_client) -> None:
    """Displays hear and speak with what's chosen for the Lena assistant, else for the preferred one."""
    house = await home(hass, hass_client)
    assert (await house.sync("kitchen"))["speech"]["stt"] is None
    lena = await assist_pipeline.async_create_default_pipeline(hass, "stt.whisper", "tts.piper", "Lena")
    if lena is None:  # neither engine is really there, so Home Assistant makes none: put them in one it has
        pipeline = assist_pipeline.async_get_pipeline(hass)
        await assist_pipeline.async_update_pipeline(
            hass,
            pipeline,
            name="Lena",
            stt_engine="stt.whisper",
            stt_language="en",
            tts_engine="tts.piper",
            tts_language="en_US",
            tts_voice="amy",
        )
    speech = (await house.sync("kitchen"))["speech"]
    assert (speech["stt"], speech["tts"], speech["tts_voice"]) == ("stt.whisper", "tts.piper", "amy")
    with (
        patch.object(assist_pipeline, "async_get_pipelines", return_value=[]),
        patch.object(assist_pipeline, "async_get_pipeline", side_effect=assist_pipeline.PipelineNotFound("x", "y")),
    ):
        assert (await house.sync("kitchen"))["speech"] == {}
    # While her voice with feeling is on, displays are told of the everyday voice it speaks for: that's how they know to
    # use hers.
    with patch("custom_components.lena.tts.voice_for_app", return_value={"engine": "tts.lena", "for": "tts.other"}):
        speech = (await house.sync("kitchen"))["speech"]
    assert (speech["tts"], speech["tts_language"], speech["tts_voice"]) == ("tts.other", None, None)


async def test_a_wake_word_picked_on_a_satellite(hass: HomeAssistant, hass_client) -> None:
    """The word is the home's; none switches only that display's listening off."""
    house = await home(hass, hass_client)
    satellite = hass.data["entity_components"]["assist_satellite"].get_entity("assist_satellite.kitchen_tablet")
    pick = lambda *words: AssistSatelliteConfiguration([], list(words), 1)  # noqa: E731
    await satellite.async_set_configuration(pick("ALEXA"))
    assert (await house.sync("hall"))["wake_word"] == "alexa"
    await satellite.async_set_configuration(pick())
    assert (await house.sync("hall"))["wake_word"] == "alexa"


async def test_a_deleted_displays_own_settings_go(hass: HomeAssistant, hass_client) -> None:
    """Deleting a display in Home Assistant forgets what it had of its own; Lena herself can't be deleted."""
    house = await home(hass, hass_client)
    await house.sync("kitchen", {**UNTOUCHED, **SUMMER})
    await house.sync("hall", {**UNTOUCHED, **WINTER})
    assert "hall" in house.entry.options["display_own"]
    devices = {display_id_of(d): d for d in dr.async_entries_for_config_entry(dr.async_get(hass), house.entry.entry_id)}
    assert await async_remove_config_entry_device(hass, house.entry, devices["hall"])
    assert "hall" not in house.entry.options["display_own"]
    assert await async_remove_config_entry_device(hass, house.entry, devices["kitchen"])
    assert not await async_remove_config_entry_device(hass, house.entry, devices[None])
    # A device that isn't a display has nothing to take over.
    core = loaded_core(hass)
    assert core is not None
    before = house.entry.options
    display_settings.adopt(core, devices[None], UNTOUCHED, wall=True, admin=True)
    assert house.entry.options == before


# ---- Configure ------------------------------------------------------------------------------


def page(**changed: Any) -> dict[str, Any]:
    """The Displays page as it's sent, with some of it changed."""
    return {
        **{key: str(value) for key, value in DEFAULTS.items()},
        "display_screensaver": "clock",
        "display_cameras": [],
        "display_wake_screen": "off",
        "display_speak_first": "off",
        "brings_up": "worries",
        "follow_up_listen": True,
        **changed,
    }


async def test_the_displays_page(hass: HomeAssistant, hass_client) -> None:
    """It saves beside what's on Lena's own page, by camera and not by stream, and that page leaves it alone."""
    house = await home(hass, hass_client)
    door = camera(hass, "camera.door_high", "Door High", "Front door")
    assert camera(hass, "camera.door_low", "Door Low", "Front door") == door
    shed = camera(hass, "camera.shed", "Shed")
    form = await open_page(hass, house.entry, "displays")
    fields = {str(key): field for key, field in form["data_schema"].schema.items()}
    assert [o["label"] for o in fields["display_cameras"].config["options"]] == ["Front door", "Shed"]
    assert fields["display_wake_screen"].config["options"] == ["off", "every"]  # no display had a sensor
    assert set(CHOICES) <= set(fields) and "change_album" not in fields

    sent = page(
        display_look="sheet", display_screensaver_after="0", display_updates="http://no", display_cameras=[door]
    )
    again = await hass.config_entries.options.async_configure(form["flow_id"], sent)
    assert again["errors"] == {"display_updates": "bad_update_address"}
    done = await hass.config_entries.options.async_configure(form["flow_id"], sent | {"display_updates": ""})
    assert done["type"] == "create_entry"
    await hass.async_block_till_done()
    assert house.entry.options["people"] == OPTIONS["people"]
    got = await house.sync("kitchen")
    assert (got["look"], got["screensaver_after"], got["cameras"], got["updates"]) == ("sheet", 0, [door], "")
    assert shed not in got["cameras"]

    # Lena's own pages leave the displays' settings alone.
    assert house.entry.options["brings_up"] == "worries" and house.entry.options["follow_up_listen"] is True
    form = await open_page(hass, house.entry, "worries")
    done = await hass.config_entries.options.async_configure(form["flow_id"], {"worries": ["binary_sensor.leak"]})
    assert done["type"] == "create_entry"
    await hass.async_block_till_done()
    assert house.entry.options["display_look"] == "sheet" and house.entry.options["brings_up"] == "worries"


def folder(title: str, media_id: str, *children: BrowseMedia, photo: bool = False) -> BrowseMedia:
    """A folder of Home Assistant's media, or a photo in one."""
    return BrowseMedia(
        media_class="image" if photo else "directory",
        media_content_id=media_id,
        media_content_type="image/jpeg" if photo else "",
        title=title,
        can_play=photo,
        can_expand=not photo,
        children=list(children),
    )


async def test_choosing_an_album(hass: HomeAssistant, hass_client) -> None:
    """Photos lead on to the album, a folder at a time; the home's first, then one display's own."""
    house = await home(hass, hass_client)
    form = await open_page(hass, house.entry, "displays")
    refused = await hass.config_entries.options.async_configure(form["flow_id"], page(display_screensaver="photos"))
    assert refused["errors"] == {"display_screensaver": "no_media"}
    hass.config.components.add("media_source")

    beach = folder("Beach", "beach", folder("one.jpg", "one", photo=True), folder("two.jpg", "two", photo=True))
    # What can't hold a photo isn't offered: Home Assistant's own voices, and a folder of videos.
    voices, videos = folder("Text-to-speech", "media-source://tts"), folder("Videos", "videos")
    videos.children_media_class = "video"
    tree = {
        None: folder("Media", "", folder("Immich", "immich"), voices),
        "immich": folder("Immich", "immich", beach, videos),
        "beach": beach,
    }

    async def browse(_hass: HomeAssistant, media_id: str | None, content_filter: Any = None) -> BrowseMedia:
        if media_id not in tree:
            raise BrowseError("gone")
        return tree[media_id]

    with patch("homeassistant.components.media_source.async_browse_media", browse):
        step = await hass.config_entries.options.async_configure(form["flow_id"], page(display_screensaver="photos"))
        assert step["step_id"] == "album"

        async def choose(what: str) -> dict[str, Any]:
            return await hass.config_entries.options.async_configure(step["flow_id"], {"folder": what})

        def offered(result: dict[str, Any]) -> list[str]:
            (field,) = result["data_schema"].schema.values()
            return [option["value"] for option in field.config["options"]]

        assert offered(step) == ["immich"]
        assert offered(await choose("immich")) == ["beach", "start_over"]
        opened = await choose("beach")
        assert offered(opened) == ["use_this", "start_over"] and opened["description_placeholders"]["photos"] == "2"
        assert offered(await choose("start_over")) == ["immich"]
        await choose("immich")
        beach_tree = tree.pop("beach")
        lost = await choose("beach")
        assert lost["errors"] == {"base": "cannot_open_folder"} and offered(lost) == ["start_over"]
        tree["beach"] = beach_tree
        await choose("start_over")
        await choose("immich")
        await choose("beach")
        assert (await choose("use_this"))["type"] == "create_entry"
        await hass.async_block_till_done()
        hass.config.components.add("media_source")
        got = await house.sync("kitchen")
        assert (got["photos"], got["album"], got["album_name"]) == (True, "beach", "Beach")

        # Kept while it isn't asked to change, and one display can have its own.
        form = await open_page(hass, house.entry, "displays")
        kept = await hass.config_entries.options.async_configure(form["flow_id"], page(display_screensaver="photos"))
        assert kept["type"] == "create_entry"
        await hass.async_block_till_done()
        form = await open_page(hass, house.entry, "display")
        own = await hass.config_entries.options.async_configure(form["flow_id"], {"display": "hall"})
        assert own["step_id"] == "own" and own["description_placeholders"]["display"] == "Hall tablet"
        step = await hass.config_entries.options.async_configure(
            own["flow_id"], {"own_screensaver": "photos", "own_cameras": True}
        )
        tree["immich"].children.append(folder("Snow", "snow", folder("three.jpg", "three", photo=True)))
        tree["snow"] = tree["immich"].children[-1]
        await choose("immich")
        await choose("snow")
        assert (await choose("use_this"))["type"] == "create_entry"
        await hass.async_block_till_done()
    assert (await house.sync("hall"))["album"] == "snow"
    assert (await house.sync("kitchen"))["album"] == "beach"

    # Back to the home's.
    form = await open_page(hass, house.entry, "display")
    own = await hass.config_entries.options.async_configure(form["flow_id"], {"display": "hall"})
    same = {"own_screensaver": "same", "own_cameras": False}
    assert (await hass.config_entries.options.async_configure(own["flow_id"], same))["type"] == "create_entry"
    await hass.async_block_till_done()
    assert (await house.sync("hall"))["album"] == "beach"


async def test_no_media_to_choose_from(hass: HomeAssistant, hass_client) -> None:
    """A media browser with nothing in it says so instead of showing an empty list."""
    house = await home(hass, hass_client)
    hass.config.components.add("media_source")
    form = await open_page(hass, house.entry, "displays")
    with patch("homeassistant.components.media_source.async_browse_media", return_value=folder("Media", "")):
        ended = await hass.config_entries.options.async_configure(form["flow_id"], page(display_screensaver="photos"))
    assert (ended["type"], ended["reason"]) == ("abort", "no_folders")


async def test_the_menu_without_displays(hass: HomeAssistant) -> None:
    """One display is only there once there is one."""
    entry = await setup(hass)
    menu = await hass.config_entries.options.async_init(entry.entry_id)
    assert "displays" in menu["menu_options"] and "display" not in menu["menu_options"]
