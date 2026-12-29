"""What she knows around the house (around.py): goodnight, celebrations, the seasons, curiosity, music, the
shopping list, upkeep, the photo on the wall and nicknames.
"""

from datetime import timedelta
import json
from unittest.mock import patch

from aiohttp import ClientConnectionError
from homeassistant.components.homeassistant.exposed_entities import async_expose_entity
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import CoreState, HomeAssistant, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed, async_mock_service
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from custom_components.lena.core import LenaCore
from custom_components.lena.runtime import loaded_core

from .test_lena import OPTIONS, setup

ASSET = "0a1b2c3d-4e5f-6a7b-8c9d-0e1f2a3b4c5d"


async def _core(hass: HomeAssistant, **options: object) -> LenaCore:
    """Lena set up with these options on top of the usual ones."""
    await setup(hass, options=dict(OPTIONS, **options))
    core = loaded_core(hass)
    assert core is not None
    return core


async def test_goodnight_and_lights(hass: HomeAssistant, freezer) -> None:
    """In the evening she knows what's still open and which exposed lights are on, by room."""
    await hass.config.async_set_time_zone("America/New_York")
    freezer.move_to("2026-12-09 02:00:00+00:00")  # 9 PM in New York
    assert await async_setup_component(hass, "homeassistant", {})
    hass.states.async_set("cover.garage", "open", {"friendly_name": "Garage door"})
    hass.states.async_set("lock.front", "unlocked", {"friendly_name": "Front door"})
    core = await _core(hass, goodnight=True, leave_checks=["cover.garage", "lock.front", "lock.gone"])
    kitchen = ar.async_get(hass).async_create("Kitchen")
    entities = er.async_get(hass)
    lamp = entities.async_get_or_create("light", "test", "lamp", suggested_object_id="lamp")
    entities.async_update_entity(lamp.entity_id, area_id=kitchen.id)
    config = MockConfigEntry(domain="test")
    config.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(config_entry_id=config.entry_id, identifiers={("test", "hall")})
    dr.async_get(hass).async_update_device(device.id, area_id=kitchen.id)
    hall = entities.async_get_or_create("light", "test", "hall", device_id=device.id, suggested_object_id="hall")
    hass.states.async_set(lamp.entity_id, "on", {"friendly_name": "Lamp"})
    hass.states.async_set(hall.entity_id, "on", {"friendly_name": "Hall light"})
    hass.states.async_set("light.porch", "on", {"friendly_name": "Porch"})
    hass.states.async_set("light.off", "off", {"friendly_name": "Off"})
    hass.states.async_set("light.hidden", "on", {"friendly_name": "Hidden"})
    for light in (lamp.entity_id, hall.entity_id, "light.porch"):
        async_expose_entity(hass, "conversation", light, True)
    async_expose_entity(hass, "conversation", "light.hidden", False)
    assert core.around.lights_on() == {"Kitchen": ["Lamp", "Hall light"], "": ["Porch"]}
    text = "\n".join(core.around.context("Alex", None, talking=True))
    assert "Garage door is open; Front door is unlocked; lights on: Porch; Kitchen: Lamp, Hall light." in text


async def test_lights_unknown_before_assist_loads(hass: HomeAssistant) -> None:
    """Before Assist's exposure settings load, she doesn't guess which lights count."""
    core = await _core(hass)
    hass.states.async_set("light.porch", "on")
    with patch("custom_components.lena.around.async_should_expose", side_effect=KeyError("exposed_entities")):
        assert core.around.lights_on() == {}


async def test_celebrations_greet_once_and_run_the_scene(hass: HomeAssistant, freezer) -> None:
    """On a special day she mentions it the first time she talks with each person, and runs the celebration."""
    freezer.move_to("2026-12-25 15:00:00+00:00")
    core = await _core(hass, celebrate_with="scene.party")
    turned_on = async_mock_service(hass, "homeassistant", "turn_on")
    await core.around.async_refresh_special()
    first = "\n".join(core.around.context("Alex", None, talking=True))
    assert "Today is special: Christmas Day. This is the first time you're talking today" in first
    again = "\n".join(core.around.context("Alex", None, talking=True))
    assert "Today is special: Christmas Day." in again and "first time you're talking" not in again
    await core.around.celebrate()
    await hass.async_block_till_done()
    assert turned_on[0].data == {"entity_id": "scene.party"}
    assert core.takeover.mine(turned_on[0].context)  # her doing, not a habit of the household's


async def test_celebration_problem_is_logged(hass: HomeAssistant, caplog) -> None:
    """A celebration whose scene fails is still a celebration: it's logged, not raised."""
    core = await _core(hass, celebrate_with="scene.party")

    async def broken(call) -> None:
        raise RuntimeError("no such scene")

    hass.services.async_register("homeassistant", "turn_on", broken)
    await core.around.celebrate()
    await hass.async_block_till_done()


async def test_special_days_calendar_problem(hass: HomeAssistant, caplog) -> None:
    """A calendar that fails leaves her own holidays, and a warning."""
    hass.states.async_set("calendar.broken", "off")
    core = await _core(hass, special_days=["calendar.broken"])
    names = await core.around.async_refresh_special()
    assert isinstance(names, list)
    assert "Couldn't read the special days calendars" in caplog.text


async def test_special_days_calendar_comes_later(hass: HomeAssistant, caplog) -> None:
    """A calendar that isn't there yet as Home Assistant starts is read once it is, with nothing in the log."""
    today = dt_util.now().date()
    party = {"start": today.isoformat(), "end": (today + timedelta(days=1)).isoformat(), "summary": "Mia's birthday"}
    asked = async_mock_service(
        hass,
        "calendar",
        "get_events",
        response={"calendar.birthdays": {"events": [party]}},
        supports_response=SupportsResponse.ONLY,
    )
    hass.set_state(CoreState.starting)
    core = await _core(hass, special_days=["calendar.birthdays"])
    await hass.async_block_till_done()
    assert not asked and "Mia's birthday" not in core.around.special_days()
    hass.states.async_set("calendar.birthdays", "unavailable")
    hass.set_state(CoreState.running)
    await core.around.async_refresh_special()  # its service is away: nothing to ask, nothing to report
    assert not asked
    hass.states.async_set("calendar.birthdays", "off")
    await hass.async_block_till_done()
    assert len(asked) == 1 and "Mia's birthday" in core.around.special_days()
    hass.states.async_set("calendar.birthdays", "on")  # an event starting isn't a calendar coming
    await hass.async_block_till_done()
    assert len(asked) == 1 and "special days calendar" not in caplog.text.lower()


async def test_special_days_calendar_gone(hass: HomeAssistant, caplog) -> None:
    """A chosen calendar that doesn't exist any more is named in the log, once."""
    core = await _core(hass, special_days=["calendar.old_name"])
    await hass.async_block_till_done()
    await core.around.async_refresh_special()
    assert caplog.text.count("Special days calendar not found: calendar.old_name") == 1


async def test_first_frost_and_snow(hass: HomeAssistant, freezer) -> None:
    """The winter's first frost (from her own weather station, else the forecast) and first snow, once each."""
    await hass.config.async_set_time_zone("America/New_York")
    freezer.move_to("2026-12-09 17:00:00+00:00")
    hass.states.async_set("sensor.station", "-2", {"unit_of_measurement": "°C"})
    hass.states.async_set("sensor.odd", "5", {"unit_of_measurement": "W"})
    hass.states.async_set("sensor.broken", "n/a", {"unit_of_measurement": "°C"})
    core = await _core(hass, local_weather=["sensor.odd", "sensor.broken", "sensor.station"])
    hass.states.async_set("weather.home", "snowy", {"temperature": 30, "temperature_unit": "°F"})
    core.around._on_hour(dt_util.now())
    today = dt_util.now().date()
    assert core.around.season_today(today) == ["the first frost of the season", "the first snow of the season"]
    assert "Today: The first frost of the season" in "\n".join(core.around.context(None, None, talking=False))
    # From the weather entity when there's no station; not freezing without a temperature.
    hass.states.async_set("sensor.station", "unavailable")
    assert core.around._freezing() is True  # 30°F
    hass.states.async_set("weather.home", "snowy", {})
    assert core.around._freezing() is False


async def test_curiosity(hass: HomeAssistant) -> None:
    """Now and then she may ask one question, about whoever she knows least; once asked, not again for days."""
    core = await _core(hass, curious=True)
    assert "you might ask Alex one short, warm question" in "\n".join(core.around.context("Alex", None, talking=True))
    assert "warm question" not in "\n".join(core.around.context("Alex", None, talking=True))


async def test_music(hass: HomeAssistant) -> None:
    """With a Music Assistant speaker, she knows how to pick music: by the room's speaker, or any."""
    core = await _core(hass)
    assert core.around.music(None) == ""
    entities = er.async_get(hass)
    speaker = entities.async_get_or_create("media_player", "music_assistant", "kitchen", suggested_object_id="kitchen")
    hass.states.async_set(speaker.entity_id, "idle", {"friendly_name": "Kitchen speaker"})
    assert "on the speaker in the room they're in" in core.around.music(None)
    kitchen = ar.async_get(hass).async_create("Kitchen")
    entities.async_update_entity(speaker.entity_id, area_id=kitchen.id)
    config = MockConfigEntry(domain="test")
    config.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(config_entry_id=config.entry_id, identifiers={("test", "t")})
    dr.async_get(hass).async_update_device(device.id, area_id=kitchen.id)
    assert "on the Kitchen's speaker" in core.around.music(device.id)


async def test_whats_on(hass: HomeAssistant) -> None:
    """She knows what's playing in the room she's talking in, on players exposed to Assist, with outside titles
    quoted, each thing once; nothing for another room or a player that's off.
    """
    assert await async_setup_component(hass, "homeassistant", {})
    core = await _core(hass)
    entities, areas = er.async_get(hass), ar.async_get(hass)
    lounge = areas.async_create("Lounge")
    players = {
        "tv": (
            "playing",
            {
                "friendly_name": "Lounge TV",
                "media_series_title": "The Bear",
                "media_season": 2,
                "media_episode": 3,
                "media_title": "Sundae",
                "app_name": "Netflix",
            },
        ),
        "speaker": (
            "paused",
            {"friendly_name": "Lounge speaker", "media_title": "So What", "media_artist": "Miles Davis"},
        ),
        "speaker_ma": (
            "playing",
            {"friendly_name": "Lounge (Music Assistant)", "media_title": "So What", "media_artist": "Miles Davis"},
        ),
        "radio": ("playing", {"friendly_name": "Radio", "app_name": "TuneIn"}),
        "hidden": ("playing", {"friendly_name": "Hidden", "media_title": "Secret"}),
        "off": ("off", {"friendly_name": "Old TV", "media_title": "Nothing"}),
    }
    for key, (state, attributes) in players.items():
        entry = entities.async_get_or_create("media_player", "test", key, suggested_object_id=key)
        entities.async_update_entity(entry.entity_id, area_id=lounge.id)
        hass.states.async_set(entry.entity_id, state, attributes)
        async_expose_entity(hass, "conversation", entry.entity_id, key != "hidden")
    config = MockConfigEntry(domain="test")
    config.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(config_entry_id=config.entry_id, identifiers={("test", "t")})
    dr.async_get(hass).async_update_device(device.id, area_id=lounge.id)
    text = "\n".join(core.around.context(None, device.id, talking=False))
    assert "«Lounge TV» (playing): «The Bear» season «2» episode «3», «Sundae» on «Netflix»" in text
    assert "«So What» by «Miles Davis»" in text and text.count("Miles Davis") == 1  # once, from either player
    assert "«Radio» (playing): «TuneIn» open" in text
    assert "Secret" not in text and "Old TV" not in text
    assert "On in this room" not in "\n".join(core.around.context(None, None, talking=False))
    # A show playing there: she doesn't speak first over it; music alone doesn't stop her.
    assert core.around.watching(device.id)
    hass.states.async_set("media_player.tv", "paused", players["tv"][1])
    assert not core.around.watching(device.id)


async def test_shopping_list_at_the_shop(hass: HomeAssistant, freezer) -> None:
    """Arriving at a shop sends the open items to that person's phones, once in two hours."""
    hass.states.async_set("todo.groceries", "2", {"friendly_name": "Groceries"})
    hass.states.async_set("zone.aldi", "0", {"friendly_name": "Aldi"})
    entities = er.async_get(hass)
    config = MockConfigEntry(domain="mobile_app")
    config.add_to_hass(hass)
    phone = dr.async_get(hass).async_get_or_create(
        config_entry_id=config.entry_id, identifiers={("mobile_app", "p")}, name="Alex's Pixel"
    )
    tracker = entities.async_get_or_create("device_tracker", "mobile_app", "p", device_id=phone.id)
    other = entities.async_get_or_create("device_tracker", "other", "q")
    sent = async_mock_service(hass, "notify", "mobile_app_alex_s_pixel")
    core = await _core(hass, shopping_list="todo.groceries", shops=["zone.aldi", "zone.gone"])
    # In place of Home Assistant's own (its to-do integration came with her memory list).
    async_mock_service(
        hass,
        "todo",
        "get_items",
        response={"todo.groceries": {"items": [{"summary": "Milk"}, {"summary": ""}, {"summary": "Eggs"}, "junk"]}},
        supports_response=SupportsResponse.ONLY,
    )
    hass.states.async_set(
        "person.alex", "home", {"friendly_name": "Alex", "device_trackers": [tracker.entity_id, other.entity_id, "x.y"]}
    )
    await hass.async_block_till_done()
    assert "Shopping list: Groceries." in "\n".join(core.around.context(None, None, talking=False))
    hass.states.async_set("person.alex", "Aldi", {"friendly_name": "Alex", "device_trackers": [tracker.entity_id]})
    await hass.async_block_till_done()
    assert sent[0].data["message"] == "You're at Aldi. On the list: Milk and Eggs."
    # Back home and out again within two hours: no second list. Somewhere that isn't a shop: nothing.
    hass.states.async_set("person.alex", "home", {"device_trackers": [tracker.entity_id]})
    hass.states.async_set("person.alex", "Aldi", {"device_trackers": [tracker.entity_id]})
    hass.states.async_set("person.alex", "work", {"device_trackers": [tracker.entity_id]})
    await hass.async_block_till_done()
    assert len(sent) == 1
    # Nobody to send it to: nothing sent.
    assert await core.around.send_list("person.sam", "Aldi") is False


async def test_shopping_list_problem(hass: HomeAssistant, caplog) -> None:
    """A shopping list that can't be read sends nothing."""
    core = await _core(hass, shopping_list="todo.gone")
    assert await core.around.send_list("person.alex", "Aldi") is False  # nor one that isn't there
    hass.states.async_set("todo.gone", "2")
    assert await core.around.send_list("person.alex", "Aldi") is False
    assert "Couldn't read the shopping list" in caplog.text


async def test_upkeep(hass: HomeAssistant, freezer) -> None:
    """Batteries and filters running low, leaving out phones and her own; mentioned once a week."""
    entities = er.async_get(hass)
    phone = entities.async_get_or_create("sensor", "mobile_app", "battery", suggested_object_id="phone_battery")
    hass.states.async_set(phone.entity_id, "3", {"device_class": "battery", "unit_of_measurement": "%"})
    hass.states.async_set(
        "sensor.alarm_battery",
        "4",
        {"device_class": "battery", "unit_of_measurement": "%", "friendly_name": "Hall alarm Battery"},
    )
    hass.states.async_set(
        "sensor.purifier_filter_life", "40", {"unit_of_measurement": "%", "friendly_name": "Purifier filter life"}
    )
    hass.states.async_set("sensor.humidity", "40", {"unit_of_measurement": "%", "friendly_name": "Humidity"})
    hass.states.async_set("sensor.odd_battery", "n/a", {"device_class": "battery", "unit_of_measurement": "%"})
    hass.states.async_set("sensor.gone_battery", "unavailable", {"device_class": "battery"})
    hass.states.async_set("sensor.watts", "4", {"device_class": "battery", "unit_of_measurement": "W"})
    hass.states.async_set(
        "binary_sensor.door_battery", "on", {"device_class": "battery", "friendly_name": "Door Battery low"}
    )
    hass.states.async_set("binary_sensor.ok_battery", "off", {"device_class": "battery"})
    core = await _core(hass, upkeep=True)
    low = core.around.low()
    assert [r["name"] for r in low] == ["Hall alarm", "Door"]
    assert "Running low around the house: Hall alarm battery 4%, Door battery low." in "\n".join(
        core.around.context(None, None, talking=False)
    )
    today = dt_util.now().date()
    assert core.around.upkeep_to_mention(today) == low
    core.around.upkeep_mentioned(low, today)
    assert core.around.upkeep_to_mention(today) == []
    assert core.around.said("upkeep") is None
    core.around.note_said("upkeep", today)
    assert core.around.said("upkeep") == today.isoformat()


async def test_photo_on_the_wall(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """The photo a display shows is looked up in Immich once (with its API key, no redirects), and she knows
    when, where and who it is.
    """
    immich = MockConfigEntry(
        domain="immich",
        unique_id="acct",
        data={"host": "immich.lan", "port": 2283, "ssl": False, "api_key": "key", "verify_ssl": True},
    )
    immich.add_to_hass(hass)
    aioclient_mock.get(
        f"http://immich.lan:2283/api/assets/{ASSET}",
        text=json.dumps(
            {
                "localDateTime": "2021-12-09T10:00:00",
                "exifInfo": {"city": "Lisbon", "country": "Portugal", "description": " Tram "},
                "people": [{"name": "Alex"}, {"name": ""}, "junk"],
            }
        ),
        headers={"content-type": "application/json"},
    )
    core = await _core(hass)
    photo = f"/immich/acct/{ASSET}/thumbnail"
    core.around.photo_shown("display-1", photo)
    await hass.async_block_till_done()
    assert core.around.photos["display-1"] == {
        "taken": "2021-12-09",
        "place": "Lisbon, Portugal",
        "people": ["Alex"],
        "description": "Tram",
    }
    assert aioclient_mock.mock_calls[0][3]["x-api-key"] == "key"
    assert "a photo from December 9, 2021, in Lisbon, Portugal, with Alex" in "\n".join(
        core.around.context(None, "display-1", talking=False)
    )
    # The same photo again, or on another display: no second request.
    core.around.photo_shown("display-1", photo)
    core.around.photo_shown("display-2", photo)
    await hass.async_block_till_done()
    assert aioclient_mock.call_count == 1 and core.around.photos["display-2"]["place"] == "Lisbon, Portugal"
    core.around.photo_shown("display-1", None)
    assert "display-1" not in core.around.photos


@pytest.mark.parametrize(
    ("photo", "reply"),
    [
        ("/local/cat.jpg", None),  # not Immich
        ("/immich/acct/not-an-id/thumbnail", None),  # not an asset id: never put in a request
        (f"/immich/other/{ASSET}/thumbnail", None),  # an Immich account Home Assistant doesn't have
        (f"/immich/acct/{ASSET}/thumbnail", {"status": 500}),
        (f"/immich/acct/{ASSET}/thumbnail", {"text": "<html>", "headers": {"content-type": "text/html"}}),
        (f"/immich/acct/{ASSET}/thumbnail", {"text": "[1]", "headers": {"content-type": "application/json"}}),
        (
            f"/immich/acct/{ASSET}/thumbnail",
            {"text": " " * (1024 * 1024 + 1), "headers": {"content-type": "application/json"}},
        ),
    ],
)
async def test_photo_details_refused(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, photo: str, reply: dict | None
) -> None:
    """Anything but a plain Immich asset answer leaves the photo unexplained."""
    MockConfigEntry(domain="immich", unique_id="acct", data={"host": "immich.lan", "port": 2283}).add_to_hass(hass)
    if reply is not None:
        aioclient_mock.get(f"http://immich.lan:2283/api/assets/{ASSET}", **reply)
    core = await _core(hass)
    assert await core.around.photo_details(photo) is None


@pytest.mark.parametrize(
    ("reply", "why"),
    [
        ({"status": 400, "json": {"message": "Not found or no asset.view access"}}, "trash"),
        ({"status": 401, "json": {"message": "Invalid API key"}}, 'it says "Invalid API key"'),
        ({"status": 403, "json": {"message": "Missing required permission: asset.view"}}, "asset.view permission"),
        ({"status": 404, "json": {"message": "Asset media not found"}}, "Generate Thumbnails"),
        ({"status": 502, "text": "<html>Bad gateway"}, "Immich failed with HTTP 502. "),
        ({"status": 302, "text": "[]"}, "Immich answered HTTP 302."),
        ({"content": b"jpeg", "headers": {"content-type": "image/jpeg"}}, "gives them when asked directly"),
        ({"exc": TimeoutError()}, "didn't answer Home Assistant in time"),
        ({"exc": ClientConnectionError("api_key=key")}, "can't reach Immich (ClientConnectionError)"),
        ({"status": 500, "text": " " * (1024 * 1024 + 1)}, "Immich's answer is too big."),
    ],
)
async def test_why_a_photo_is_missing(
    hass: HomeAssistant, hass_client, aioclient_mock: AiohttpClientMocker, reply: dict, why: str
) -> None:
    """The app is told Immich's own reason for a photo Home Assistant only answers 404 for."""
    immich = MockConfigEntry(
        domain="immich", unique_id="acct", data={"host": "immich.lan", "port": 2283, "api_key": "key"}
    )
    immich.add_to_hass(hass)
    immich.mock_state(hass, ConfigEntryState.LOADED)
    aioclient_mock.get(f"http://immich.lan:2283/api/assets/{ASSET}/thumbnail?edited=true&size=preview", **reply)
    await _core(hass)
    client = await hass_client()
    photo = f"/immich/acct/{ASSET}/preview/image/jpeg"
    answer = await (await client.get("/api/lena/media", params={"missing": photo})).json()
    assert why in answer["why"]
    # Photos with the same reason are one entry in the app's log, so it can't name the photo.
    assert ASSET not in answer["why"]
    immich.mock_state(hass, ConfigEntryState.NOT_LOADED)  # it was never really set up, so there's nothing to unload


async def test_why_a_photo_is_missing_without_asking(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """Immich isn't asked when Home Assistant's Immich integration is the reason, or the photo isn't Immich's."""
    from custom_components.lena.immich import why_not_shown

    MockConfigEntry(domain="immich", unique_id="acct", data={}).add_to_hass(hass)
    assert await why_not_shown(hass, "/media/local/cat.jpg") is None
    assert await why_not_shown(hass, "/immich/acct/not-an-id/preview/image/jpeg") is None
    assert "isn't running" in str(await why_not_shown(hass, f"/immich/acct/{ASSET}/preview/image/jpeg"))
    assert "no longer has this account" in str(await why_not_shown(hass, f"/immich/gone/{ASSET}/preview/image/jpeg"))
    assert aioclient_mock.call_count == 0


JPEG = {"content": b"whole", "headers": {"content-type": "image/jpeg"}}
PREVIEW = {"content": b"preview", "headers": {"content-type": "image/jpeg"}}


@pytest.mark.parametrize(
    ("about", "asked", "reply", "shown"),
    [
        ({"json": {"originalMimeType": "image/jpeg"}}, "original?edited=true", JPEG, b"whole"),
        ({"json": {"originalMimeType": "image/heic"}}, "thumbnail?edited=true&size=fullsize", JPEG, b"whole"),
        ({"json": {"originalMimeType": "image/heic", "isEdited": True}}, "original?edited=true", JPEG, b"whole"),
        # Immich makes no full-size JPEGs of a HEIC unless it's set to, and sends to the preview.
        (
            {"json": {"originalMimeType": "image/heic"}},
            "thumbnail?edited=true&size=fullsize",
            {"status": 302},
            b"preview",
        ),
        ({"json": {"originalMimeType": "image/jpeg"}}, "original?edited=true", {"status": 403}, b"preview"),
        ({"json": {"originalMimeType": "image/jpeg"}}, "original?edited=true", {"exc": TimeoutError()}, b"preview"),
        (
            {"json": {"originalMimeType": "image/jpeg"}},
            "original?edited=true",
            {"content": b"x" * 2000, "headers": {"content-type": "image/jpeg"}},
            b"preview",
        ),
        (
            {"json": {"originalMimeType": "image/jpeg"}},
            "original?edited=true",
            {"content": b"<svg>", "headers": {"content-type": "image/svg+xml"}},
            b"preview",
        ),
        ({"exc": TimeoutError()}, "original?edited=true", JPEG, None),
    ],
)
async def test_sharpest_photo(
    hass: HomeAssistant,
    hass_client,
    aioclient_mock: AiohttpClientMocker,
    monkeypatch,
    about: dict,
    asked: str,
    reply: dict,
    shown: bytes | None,
) -> None:
    """A 4K TV gets the photo itself, or the best that Immich gives instead."""
    monkeypatch.setattr("custom_components.lena.immich.PICTURE_MAX", 1000)
    immich = MockConfigEntry(
        domain="immich", unique_id="acct", data={"host": "immich.lan", "port": 2283, "api_key": "key"}
    )
    immich.add_to_hass(hass)
    immich.mock_state(hass, ConfigEntryState.LOADED)
    here = f"http://immich.lan:2283/api/assets/{ASSET}"
    aioclient_mock.get(here, headers={"content-type": "application/json"}, **about)
    aioclient_mock.get(f"{here}/{asked}", **reply)
    aioclient_mock.get(f"{here}/thumbnail?edited=true&size=preview", **PREVIEW)
    await _core(hass)
    client = await hass_client()
    answer = await client.get(f"/api/lena/photo/acct/{ASSET}")
    assert answer.status == (404 if shown is None else 200)
    if shown is not None:
        assert await answer.read() == shown and answer.content_type == "image/jpeg"
    assert (await client.get("/api/lena/photo/acct/not-an-id")).status == 404
    assert (await client.get(f"/api/lena/photo/gone/{ASSET}")).status == 404
    immich.mock_state(hass, ConfigEntryState.NOT_LOADED)


async def test_sharp_photo_is_known(hass: HomeAssistant) -> None:
    """A photo from the sharper address is still known as Immich's, for what it shows and why it's missing."""
    from custom_components.lena.immich import find

    assert find(f"/api/lena/photo/acct/{ASSET}") == find(f"/immich/acct/{ASSET}/preview/image/jpeg") == ("acct", ASSET)


async def test_photo_cache_is_bounded(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """Only the newest photos' details are kept."""
    from custom_components.lena import around

    core = await _core(hass)
    for n in range(around.PHOTO_CACHE + 2):
        core.around.photo_shown("display-1", f"/local/{n}.jpg")
        await hass.async_block_till_done()
    assert len(core.around._photo_info) == around.PHOTO_CACHE


async def test_nicknames(hass: HomeAssistant) -> None:
    """A nickname is saved as an alias of the device or room meant, and refused when it can't be."""
    assert await async_setup_component(hass, "homeassistant", {})
    core = await _core(hass)
    entities, areas = er.async_get(hass), ar.async_get(hass)
    big = entities.async_get_or_create("light", "test", "big", suggested_object_id="living_room_ceiling")
    hass.states.async_set(big.entity_id, "off", {"friendly_name": "Living room ceiling"})
    lamp_one = entities.async_get_or_create("light", "test", "l1", suggested_object_id="desk_lamp_left")
    hass.states.async_set(lamp_one.entity_id, "off", {"friendly_name": "Desk lamp left"})
    lamp_two = entities.async_get_or_create("light", "test", "l2", suggested_object_id="desk_lamp_right")
    hass.states.async_set(lamp_two.entity_id, "off", {"friendly_name": "Desk lamp right"})
    hass.states.async_set("light.no_id", "off", {"friendly_name": "Garden spot"})
    for light in (big.entity_id, lamp_one.entity_id, lamp_two.entity_id, "light.no_id"):
        async_expose_entity(hass, "conversation", light, True)
    den = areas.async_create("Den")

    assert core.around.add_nickname("the living room ceiling", '"the big light"') == "Living room ceiling"
    assert "the big light" in entities.async_get(big.entity_id).aliases
    assert core.around.add_nickname("Living room ceiling", "the big light") == "Living room ceiling"  # once only
    assert core.around.add_nickname("den", "the snug") == "Den"
    assert "the snug" in areas.async_get_area(den.id).aliases
    assert core.around.add_nickname("den", "the snug") == "Den"

    for thing, nickname, key in [
        ("den", " ", "nickname_missing"),
        ("den", "x" * 61, "nickname_missing"),
        ("  ", "cosy", "nickname_for_what"),
        ("den", "Desk lamp left", "nickname_taken"),
        ("garden spot", "the spot", "nickname_not_renamable"),
        ("desk lamp", "the lamps", "nickname_several"),
        ("attic", "up there", "nickname_not_found"),
    ]:
        with pytest.raises(ServiceValidationError) as raised:
            core.around.add_nickname(thing, nickname)
        assert raised.value.translation_key == key


async def test_nicknames_before_assist_loads(hass: HomeAssistant) -> None:
    """Without Assist's exposure settings, she says to try again rather than guessing."""
    core = await _core(hass)
    hass.states.async_set("light.porch", "off", {"friendly_name": "Porch"})
    with (
        patch("custom_components.lena.around.async_should_expose", side_effect=KeyError("exposed_entities")),
        pytest.raises(ServiceValidationError) as raised,
    ):
        core.around.add_nickname("porch", "the porch light")
    assert raised.value.translation_key == "assist_not_loaded"


async def test_midnight_and_hourly_timers(hass: HomeAssistant, freezer) -> None:
    """Her special days are read again at midnight, and the frost check runs on the hour."""
    core = await _core(hass)
    freezer.move_to("2026-12-25 05:00:15+00:00")
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(days=1))
    await hass.async_block_till_done()
    assert core.around.special[0] != ""
