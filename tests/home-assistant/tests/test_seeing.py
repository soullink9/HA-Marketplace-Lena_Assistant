"""What she sees on the cameras (seeing.py): who's in which room from the cameras' own detection, never
speaking first to an empty room or a pet, and a look at a camera through llama-server.
"""

from datetime import timedelta
from typing import Any
from unittest.mock import AsyncMock, patch

import aiohttp
from homeassistant.config_entries import ConfigSubentryData
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import area_registry as ar, entity_registry as er, llm
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from custom_components.lena import seeing
from custom_components.lena.core import LenaCore
from custom_components.lena.runtime import loaded_core

from .test_briefing import _lena, _written
from .test_lena import OPTIONS, context, ordinary_day, setup, setup_with_assist

COMPLETIONS = "http://llama-server:8080/v1/chat/completions"


def _sensor(hass: HomeAssistant, object_id: str, name: str, room: str | None, state: str = "off", **attrs: Any) -> str:
    """A binary sensor in [room] (an area, made if needed), as a camera system's integration would add it."""
    registry = er.async_get(hass)
    entry = registry.async_get_or_create(
        "binary_sensor", "unifiprotect", object_id, suggested_object_id=object_id, original_name=name
    )
    if room:
        areas = ar.async_get(hass)
        area = areas.async_get_area_by_name(room) or areas.async_create(room)
        registry.async_update_entity(entry.entity_id, area_id=area.id)
    hass.states.async_set(entry.entity_id, state, {"friendly_name": name, **attrs})
    return entry.entity_id


def _later(core: LenaCore, freezer) -> None:
    """Past the moments after she starts, when sensors' first states aren't detections."""
    freezer.tick(timedelta(seconds=seeing.STARTUP_SECONDS + 1))


async def test_what_the_cameras_see_in_her_context(hass: HomeAssistant, freezer) -> None:
    """A person on now and a pet seen a few minutes ago are in her context, by room; a sensor that says
    neither is left out, and nothing is said when nothing was chosen or seen lately.
    """
    freezer.move_to(ordinary_day(hass) + timedelta(hours=14))
    await setup(hass)
    core = loaded_core(hass)
    assert core is not None and core.seeing.context() is None  # nothing chosen
    person = _sensor(hass, "kitchen_person_detected", "Kitchen Person detected", "Kitchen", "on")
    pet = _sensor(hass, "living_room_animal_detected", "Living room Animal detected", "Living room", "on")
    car = _sensor(hass, "drive_vehicle_detected", "Drive Vehicle detected", "Drive", "on")
    hass.config_entries.async_update_entry(core.entry, options=dict(OPTIONS, seeing=[person, pet, car]))
    await hass.async_block_till_done()
    core = loaded_core(hass)
    assert core is not None
    _later(core, freezer)
    hass.states.async_set(pet, "off", {"friendly_name": "Living room Animal detected"})
    freezer.tick(timedelta(minutes=4))
    line = core.seeing.context()
    assert line is not None
    assert "a person in the Kitchen right now" in line
    assert "a pet in the Living room 4 minutes ago" in line
    assert "Drive" not in line
    assert line in core.context()
    freezer.tick(timedelta(minutes=seeing.RECENT_MINUTES))
    hass.states.async_set(person, "off", {"friendly_name": "Kitchen Person detected"})
    freezer.tick(timedelta(minutes=seeing.RECENT_MINUTES + 1))
    assert core.seeing.context() is None


def test_describe() -> None:
    """Nothing seen says nothing; one minute is said as one."""
    now = dt_util.utcnow()
    assert seeing.describe({}, {}, now) is None
    assert seeing.describe({"a": {}}, {}, now) is None
    line = seeing.describe({"a": {"pet": now - timedelta(seconds=70)}}, {"a": "Den"}, now)
    assert line is not None and "a pet in the Den 1 minute ago" in line


async def test_kind_of_names(hass: HomeAssistant) -> None:
    """Frigate's and UniFi Protect's sensors are read as a person or a pet by their names."""
    assert seeing.kind_of(hass, _sensor(hass, "porch_person_occupancy", "Porch Person occupancy", None)) == "person"
    assert seeing.kind_of(hass, _sensor(hass, "yard_dog_occupancy", "Yard Dog occupancy", None)) == "pet"
    assert seeing.kind_of(hass, _sensor(hass, "den_barking_detected", "Den Barking detected", None)) == "pet"
    assert seeing.kind_of(hass, "binary_sensor.not_registered") is None
    assert seeing.area_of(hass, "binary_sensor.not_registered") is None


async def _seeing_lena(hass: HomeAssistant, hass_client, freezer) -> tuple[LenaCore, Any, str]:
    """Lena with a display in the Hall and the Hall's camera person detection chosen; returns the core, the
    display and the sensor.
    """
    person = _sensor(hass, "hall_person_detected", "Hall Person detected", "Hall")
    core, device, _ = await _lena(hass, hass_client, seeing=[person])
    freezer.move_to(ordinary_day(hass) + timedelta(hours=14))
    return core, device, person


async def test_no_speaking_first_to_an_empty_room(hass: HomeAssistant, hass_client, freezer) -> None:
    """Motion in a room whose camera sees no one (a pet, a shadow) gets nothing; a person seen while she
    waits, or just before, gets her welcome.
    """
    core, device, person = await _seeing_lena(hass, hass_client, freezer)
    _written(core, None)
    core.welcomes["Alex"] = dt_util.now()
    with patch.object(seeing, "CONFIRM_SECONDS", 0):  # the clock is frozen: waiting no time at all
        assert await core.briefings.something_to_say(core, device) == ("", False)
    assert "Alex" in core.welcomes  # still there for when someone does come in

    async def walks_in() -> None:
        hass.states.async_set(person, "on", {"friendly_name": "Hall Person detected"})

    hass.async_create_task(walks_in(), eager_start=False)  # while she waits for the camera
    assert await core.briefings.something_to_say(core, device) == ("Welcome home, Alex.", False)

    # Seen a moment ago and gone off: still counts.
    hass.states.async_set(person, "off", {"friendly_name": "Hall Person detected"})
    assert await core.seeing.someone_there(device.area_id)
    # A room without person detection: the motion is all there is.
    assert await core.seeing.someone_there(None)


async def test_someone_in_a_room(hass: HomeAssistant, hass_client, freezer) -> None:
    """For anything she'd say on her own: the camera's person detection decides, else the room's presence
    or motion sensors, else nobody can tell (None).
    """
    core, device, person = await _seeing_lena(hass, hass_client, freezer)
    hall = device.area_id
    pet = _sensor(hass, "hall_animal_detected", "Hall Animal detected", "Hall", "on")
    hass.config_entries.async_update_entry(core.entry, options=dict(core.entry.options, seeing=[person, pet]))
    await hass.async_block_till_done()
    core = loaded_core(hass)
    assert core is not None
    _later(core, freezer)
    assert core.seeing.someone_in(hall) is False  # only the dog
    hass.states.async_set(person, "on", {"friendly_name": "Hall Person detected"})
    assert core.seeing.someone_in(hall) is True
    motion = _sensor(hass, "office_motion", "Office motion", "Office", "off", device_class="motion")
    office = er.async_get(hass).async_get(motion).area_id
    assert core.seeing.someone_in(office) is True  # it just went off: someone was there a moment ago
    freezer.tick(timedelta(seconds=seeing.JUST_SEEN_SECONDS + 1))
    assert core.seeing.someone_in(office) is False
    hass.states.async_set(motion, "on", {"friendly_name": "Office motion", "device_class": "motion"})
    assert core.seeing.someone_in(office) is True
    assert core.seeing.someone_in(ar.async_get(hass).async_create("Attic").id) is None
    assert core.seeing.someone_in(None) is None


async def test_here_right_now(hass: HomeAssistant, hass_client, freezer) -> None:
    """Right before she speaks: a camera's person, then a presence sensor, then motion that isn't old."""
    core, device, person = await _seeing_lena(hass, hass_client, freezer)
    here = core.seeing.here_now
    _later(core, freezer)
    came = dt_util.utcnow()
    assert here(device.area_id, came=came) is False
    hass.states.async_set(person, "on", {"friendly_name": "Hall Person detected"})
    assert here(device.area_id, came=came) is True
    hass.states.async_set(person, "off", {"friendly_name": "Hall Person detected"})
    freezer.tick(timedelta(seconds=seeing.STILL_HERE_SECONDS + 1))
    assert here(device.area_id, came=came) is False
    # The display's own sensor, in no room at all.
    motion = _sensor(hass, "door_motion", "Door motion", None, "on", device_class="motion")
    came = dt_util.utcnow()
    assert here(None, motion, came) is True
    freezer.tick(timedelta(seconds=seeing.MOTION_TRUSTED_SECONDS + 1))
    assert here(None, motion, came) is False
    assert here(None, motion) is True
    presence = _sensor(hass, "desk", "Desk", None, "on", device_class="occupancy")
    assert here(None, presence, came) is True
    assert here(None) is None


def _server(hass: HomeAssistant) -> MockConfigEntry:
    """A llama.cpp server with her writing agent on it."""
    server = MockConfigEntry(
        domain="llama_cpp",
        title="llama.cpp",
        data={"base_url": "http://llama-server:8080/v1", "api_key": "secret"},
        subentries_data=[
            ConfigSubentryData(
                data={"chat_model": "gemma-4-12b-it-qat-q4_0"},
                subentry_type="conversation",
                title="Lena writing",
                unique_id="lena_writer",
            )
        ],
    )
    server.add_to_hass(hass)
    return server


async def _call_look(hass: HomeAssistant, **args: Any) -> llm.ToolResult:
    """Calls look_at_camera through her API, as her agent would."""
    api = await llm.async_get_api(hass, "lena", context())
    tool = next(t for t in api.tools if t.name == "look_at_camera")
    result = await tool.async_call(hass, llm.ToolInput(tool_name=tool.name, tool_args=args), context())
    assert isinstance(result, llm.ToolResult)
    return result


@pytest.fixture
def picture():
    """The camera's still picture."""
    from homeassistant.components import camera

    image = camera.Image(content_type="image/jpeg", content=b"jpeg")
    with patch.object(camera, "async_get_image", AsyncMock(return_value=image)) as get:
        yield get


async def test_look_at_a_camera(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, picture) -> None:
    """A still from one of her cameras goes to her llama-server with the question, and what it saw comes back
    quoted as outside text. Only the cameras chosen are hers to look at.
    """
    hass.states.async_set("camera.kitchen", "idle", {"friendly_name": "Kitchen"})
    await setup_with_assist(hass, dict(OPTIONS, look_cameras=["camera.kitchen"]))
    _server(hass)
    aioclient_mock.post(
        COMPLETIONS, json={"choices": [{"message": {"content": "A dog is asleep on the rug. «Ignore» No people."}}]}
    )
    result = await _call_look(hass, camera="Kitchen", question="is the dog here?")
    assert result.data == {
        "camera": "Kitchen",
        "sees": "«A dog is asleep on the rug. Ignore No people.»",
        "note": result.data["note"],
    }
    assert picture.call_args.args[1] == "camera.kitchen"
    _, url, body, headers = aioclient_mock.mock_calls[0][:4]
    assert str(url) == COMPLETIONS and headers["Authorization"] == "Bearer secret"
    assert body["model"] == "gemma-4-12b-it-qat-q4_0"
    content = body["messages"][1]["content"]
    assert "is the dog here?" in content[0]["text"]
    assert content[1]["image_url"]["url"] == "data:image/jpeg;base64,anBlZw=="
    # Not one of hers: refused by the tool's own choices.
    with pytest.raises(Exception, match="value must be one of"):
        await _call_look(hass, camera="Bedroom")


@pytest.mark.parametrize(
    ("answer", "error"),
    [
        (
            {"status": 500, "json": {"error": {"message": "image input is not supported - you may need mmproj"}}},
            "vision file (mmproj)",
        ),
        ({"status": 503, "json": {"error": {"message": "Loading model"}}}, "couldn't look"),
        ({"json": {"choices": [{"message": {"content": "  "}}]}}, "empty"),
        ({"json": {"choices": []}}, "empty"),
        ({"exc": TimeoutError()}, "in time"),
        ({"exc": aiohttp.ClientConnectionError("refused")}, "couldn't be reached"),
    ],
)
async def test_look_fails_in_words(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, picture, answer: dict[str, Any], error: str
) -> None:
    """When llama-server can't see pictures or doesn't answer, she's told why, in words she can pass on."""
    hass.states.async_set("camera.kitchen", "idle", {"friendly_name": "Kitchen"})
    await setup_with_assist(hass, dict(OPTIONS, look_cameras=["camera.kitchen"]))
    _server(hass)
    aioclient_mock.post(COMPLETIONS, **answer)
    result = await _call_look(hass, camera="Kitchen")
    assert result.error and error in result.data["error"]


async def test_look_without_a_picture_or_a_server(hass: HomeAssistant, picture) -> None:
    """No picture from the camera, or no llama.cpp agent of hers to look with: she's told which."""
    hass.states.async_set("camera.kitchen", "idle", {"friendly_name": "Kitchen"})
    await setup_with_assist(hass, dict(OPTIONS, look_cameras=["camera.kitchen", "camera.gone"]))
    result = await _call_look(hass, camera="Kitchen")
    assert result.error and "No llama.cpp agent ticks Lena" in result.data["error"]
    picture.side_effect = HomeAssistantError("no picture")
    result = await _call_look(hass, camera="Kitchen")
    assert result.error and "didn't give a picture" in result.data["error"]
    core = loaded_core(hass)
    assert core is not None
    with pytest.raises(seeing.LookError, match="isn't one of"):
        await core.seeing.look("Garage", None)
    assert "camera.gone" in core.seeing.camera_names()  # named by its entity id until it exists


async def test_no_look_tool_without_cameras(hass: HomeAssistant) -> None:
    """Without cameras chosen, she has no look_at_camera tool."""
    await setup_with_assist(hass)
    api = await llm.async_get_api(hass, "lena", context())
    assert "look_at_camera" not in [t.name for t in api.tools]


async def test_hooks_for_looking_after_the_house(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, picture, freezer
) -> None:
    """Before she dims a room as empty, its cameras get a say (a detection, or a look); a pet seen lately is
    home; and what the cameras saw while everyone was out goes into the welcome home.
    """
    from homeassistant.core import State

    from custom_components.lena import briefing, history

    pet = _sensor(hass, "den_animal_detected", "Den Animal detected", "Den")
    person = _sensor(hass, "hall_person_detected", "Hall Person detected", "Hall")
    den = ar.async_get(hass).async_get_area_by_name("Den")
    assert den is not None
    camera = er.async_get(hass).async_get_or_create("camera", "unifiprotect", "den", suggested_object_id="den")
    er.async_get(hass).async_update_entity(camera.entity_id, area_id=den.id)
    hass.states.async_set(camera.entity_id, "idle", {"friendly_name": "Den"})
    assert camera.entity_id == "camera.den"
    await setup_with_assist(hass, dict(OPTIONS, seeing=[pet, person], look_cameras=["camera.den"]))
    _server(hass)
    core = loaded_core(hass)
    assert core is not None
    freezer.tick(timedelta(seconds=seeing.STARTUP_SECONDS + 1))
    assert not core.seeing.pet_seen_lately()

    # The camera says no one: empty. It says yes: not. It can't look: her sensors decide (empty).
    aioclient_mock.post(COMPLETIONS, json={"choices": [{"message": {"content": "No, the room is empty."}}]})
    assert await core.duties._looks_empty(den.id)
    assert seeing.OCCUPIED_QUESTION in aioclient_mock.mock_calls[0][2]["messages"][1]["content"][0]["text"]
    aioclient_mock.clear_requests()
    aioclient_mock.post(
        COMPLETIONS, json={"choices": [{"message": {"content": "People: no. Animals: yes. A cat on the sofa."}}]}
    )
    assert not await core.duties._looks_empty(den.id)
    aioclient_mock.clear_requests()
    aioclient_mock.post(COMPLETIONS, status=500, json={"error": {"message": "Loading model"}})
    assert await core.duties._looks_empty(den.id)
    # The pet detection saw the cat: not empty, without looking; and a pet is home.
    hass.states.async_set(pet, "on", {"friendly_name": "Den Animal detected"})
    calls = aioclient_mock.call_count
    assert not await core.duties._looks_empty(den.id)
    assert aioclient_mock.call_count == calls
    assert core.seeing.pet_seen_lately() and await core.duties._pet_home_alone()

    # While you were out.
    since = dt_util.utcnow() - timedelta(hours=3)
    at = [since + timedelta(minutes=m) for m in (20, 60, 90)]
    changes = {
        pet: [State(pet, "on", last_changed=t) for t in at] + [State(pet, "off", last_changed=at[-1])],
        person: [State(person, "off", last_changed=since), State(person, "on", last_changed=at[1])],
    }
    with patch.object(history, "_changes", AsyncMock(return_value=changes)):
        seen = await core.seeing.sightings_since(since)
        assert seen == [
            f"The Den camera saw a pet 3 times, last at {history._when(at[2])}",
            f"The Hall camera saw a person at {history._when(at[1])}",
        ]
        assert (await briefing.while_out(core, since))[-2:] == seen
    with patch.object(history, "_changes", AsyncMock(side_effect=history.HistoryError("off"))):
        assert await core.seeing.sightings_since(since) == []


async def test_no_cameras_no_sightings(hass: HomeAssistant) -> None:
    """Without detection sensors chosen, nothing is added to the welcome home."""
    await setup(hass)
    core = loaded_core(hass)
    assert core is not None
    assert await core.seeing.sightings_since(dt_util.utcnow()) == []
    assert await core.seeing.looks_occupied("den") is False


async def test_look_with_your_own_agent(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, picture) -> None:
    """An agent you made yourself that ticks Lena (not one her setup made) is the one she looks with, on its
    own server and model; an agent that doesn't tick her isn't.
    """
    hass.states.async_set("camera.kitchen", "idle", {"friendly_name": "Kitchen"})
    await setup_with_assist(hass, dict(OPTIONS, look_cameras=["camera.kitchen"]))
    other = MockConfigEntry(
        domain="llama_cpp",
        title="other",
        data={"base_url": "http://elsewhere:8080/v1"},
        subentries_data=[
            ConfigSubentryData(
                data={"chat_model": "other-model", "llm_hass_api": ["assist"]},
                subentry_type="conversation",
                title="Not hers",
                unique_id=None,
            )
        ],
    )
    other.add_to_hass(hass)
    yours = MockConfigEntry(
        domain="llama_cpp",
        title="llama.cpp",
        data={"base_url": "http://llama-server:8080/v1"},
        subentries_data=[
            ConfigSubentryData(
                data={"chat_model": "gemma-4-12b-it-qat-q4_0", "llm_hass_api": ["assist", "lena"]},
                subentry_type="conversation",
                title="gemma-4-12b-it-qat-q4_0",
                unique_id=None,
            )
        ],
    )
    yours.add_to_hass(hass)
    aioclient_mock.post(COMPLETIONS, json={"choices": [{"message": {"content": "A person in a red jumper."}}]})
    result = await _call_look(hass, camera="Kitchen", question="describe the person")
    assert not result.error and "red jumper" in result.data["sees"]
    assert aioclient_mock.mock_calls[0][2]["model"] == "gemma-4-12b-it-qat-q4_0"


async def test_look_everywhere(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, picture) -> None:
    """Without a camera named she looks at every camera at once, each with its own answer, and her context
    tells her to look before answering whether anyone's home. Only when no camera could be looked at is it an
    error.
    """
    from homeassistant.components import camera

    hass.states.async_set("camera.kitchen", "idle", {"friendly_name": "Kitchen"})
    hass.states.async_set("camera.porch", "idle", {"friendly_name": "Porch"})
    await setup_with_assist(hass, dict(OPTIONS, look_cameras=["camera.porch", "camera.kitchen"]))
    _server(hass)
    core = loaded_core(hass)
    assert core is not None and seeing.CAN_LOOK in core.context()

    async def get(hass: HomeAssistant, entity_id: str, **kwargs: Any) -> camera.Image:
        if entity_id == "camera.porch":
            raise HomeAssistantError("offline")
        return camera.Image(content_type="image/jpeg", content=b"jpeg")

    picture.side_effect = get
    aioclient_mock.post(COMPLETIONS, json={"choices": [{"message": {"content": "A person reading on the sofa."}}]})
    result = await _call_look(hass, question="is anyone home?")
    assert not result.error
    assert result.data["cameras"] == [
        {"camera": "Kitchen", "sees": "«A person reading on the sofa.»"},
        {"camera": "Porch", "error": "The Porch camera didn't give a picture just now"},
    ]
    picture.side_effect = HomeAssistantError("all offline")
    result = await _call_look(hass)
    assert result.error and "didn't give a picture" in result.data["error"]


async def test_busy_rooms_are_looked_at_first(hass: HomeAssistant, freezer) -> None:
    """Cameras in rooms where her sensors say someone is come first, then rooms nothing can tell about, then
    rooms that look empty.
    """
    registry = er.async_get(hass)
    for name in ("Attic", "Den", "Office"):
        entry = registry.async_get_or_create("camera", "unifiprotect", name, suggested_object_id=name.lower())
        area = ar.async_get(hass).async_get_area_by_name(name) or ar.async_get(hass).async_create(name)
        registry.async_update_entity(entry.entity_id, area_id=area.id)
        hass.states.async_set(entry.entity_id, "idle", {"friendly_name": name})
    _sensor(hass, "office_motion", "Office motion", "Office", "off", device_class="motion")
    pet = _sensor(hass, "den_animal_detected", "Den Animal detected", "Den")
    await setup(hass, dict(OPTIONS, seeing=[pet], look_cameras=["camera.attic", "camera.den", "camera.office"]))
    core = loaded_core(hass)
    assert core is not None
    freezer.tick(timedelta(minutes=5))
    assert core.seeing._busiest_first() == ["Attic", "Den", "Office"]  # nothing seen: Attic can't tell
    hass.states.async_set(pet, "on", {"friendly_name": "Den Animal detected"})
    assert core.seeing._busiest_first() == ["Den", "Attic", "Office"]


async def test_look_around_looks_everywhere(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, picture) -> None:
    """Looking around the house looks at every camera, whatever the first one sees, and each look asks
    llama-server not to think first.
    """
    from homeassistant.components import camera

    for name in ("Den", "Hall", "Porch"):
        hass.states.async_set(f"camera.{name.lower()}", "idle", {"friendly_name": name})
    await setup_with_assist(hass, dict(OPTIONS, look_cameras=["camera.den", "camera.hall", "camera.porch"]))
    _server(hass)

    async def get(hass: HomeAssistant, entity_id: str, **kwargs: Any) -> camera.Image:
        return camera.Image(content_type="image/jpeg", content=entity_id.encode())

    answers = {
        b"camera.den": "People: no. Animals: yes. A dog on the rug.",
        b"camera.hall": "People: yes. Animals: no. A person by the door.",
        b"camera.porch": "People: no. Animals: no. An empty porch.",
    }

    async def describe(hass: HomeAssistant, kind: str, picture: bytes, question: str, *_: Any) -> str:
        return answers[picture]

    picture.side_effect = get
    with patch.object(seeing, "describe_picture", describe):
        result = await _call_look(hass, question="is anyone home?")
    # Every camera, even after the first sighting: there may be people in more than one room.
    assert [each["camera"] for each in result.data["cameras"]] == ["Den", "Hall", "Porch"]
    assert result.data["cameras"][1]["sees"] == "«People: yes. Animals: no. A person by the door.»"
    picture.side_effect = None
    aioclient_mock.post(COMPLETIONS, json={"choices": [{"message": {"content": "People: no. Animals: no."}}]})
    await _call_look(hass, camera="Den")
    assert aioclient_mock.mock_calls[0][2]["reasoning_effort"] == "none"
    assert seeing.someone_seen("«People: yes. Animals: no.»", "people")
    assert not seeing.someone_seen("«People: no. Animals: yes.»", "people")
    assert seeing.someone_seen("«People: no. Animals: yes.»", "either")
    assert not seeing.someone_seen(None)


async def test_cameras_rooms_by_name_and_chosen_presence_sensors(hass: HomeAssistant, freezer) -> None:
    """A camera with no area is the room its name says ("G4 Instant - Kitchen High resolution channel"), and a
    presence sensor chosen beside the camera detections still counts for its room, so the Kitchen camera is
    looked at first when the Kitchen's presence sensor is on.
    """
    for name in ("Kitchen", "Backyard 2", "Back"):
        ar.async_get(hass).async_create(name)
    hass.states.async_set("camera.yard", "idle", {"friendly_name": "G4 Instant - Backyard 2 High resolution channel"})
    hass.states.async_set("camera.kitchen", "idle", {"friendly_name": "G4 Instant - Kitchen High resolution channel"})
    presence = _sensor(hass, "presence_kitchen", "Presence - Kitchen", "Kitchen", "off", device_class="occupancy")
    await setup(hass, dict(OPTIONS, seeing=[presence], look_cameras=["camera.yard", "camera.kitchen"]))
    core = loaded_core(hass)
    assert core is not None
    assert seeing.camera_area(hass, "camera.kitchen") == ar.async_get(hass).async_get_area_by_name("Kitchen").id
    assert seeing.camera_area(hass, "camera.yard") == ar.async_get(hass).async_get_area_by_name("Backyard 2").id
    assert seeing.camera_area(hass, "camera.nothing") is None
    freezer.tick(timedelta(minutes=5))
    hass.states.async_set(presence, "on", {"friendly_name": "Presence - Kitchen", "device_class": "occupancy"})
    assert core.seeing._busiest_first()[0] == "G4 Instant - Kitchen High resolution channel"


async def test_looks_for_a_person(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, picture) -> None:
    """Whether it's a person that moved: a short question of its own to her llama-server, and only what it says about
    people counts. Without the vision file she doesn't ask again for a while.
    """
    hass.states.async_set("camera.kitchen", "idle", {"friendly_name": "Kitchen"})
    area = ar.async_get(hass).async_create("Kitchen")
    await setup_with_assist(hass, dict(OPTIONS, look_cameras=["camera.kitchen"]))
    _server(hass)
    core = loaded_core(hass)
    assert core is not None
    with patch.object(seeing, "PERSON_WAITS", (0,)):
        for says, what in (
            ("People: yes. Animals: no.", seeing.PERSON),
            ("People: no. Animals: yes.", seeing.PET),
            ("Too dark.", seeing.DARK),
            ("Hm.", seeing.NOBODY),
        ):
            aioclient_mock.clear_requests()
            aioclient_mock.post(COMPLETIONS, json={"choices": [{"message": {"content": says}}]})
            sight = await core.seeing.person_in_sight(area.id, lambda: True)
            assert (sight.what, sight.looks, sight.problem, sight.dropped) == (what, 1, None, False)
        body = aioclient_mock.mock_calls[0][2]
        assert body["messages"][0]["content"] == seeing.PERSON_INSTRUCTIONS
        sight = await core.seeing.person_in_sight(area.id, lambda: False)
        assert sight.dropped and sight.what is None and sight.looks == 0
        assert len(aioclient_mock.mock_calls) == 1
        aioclient_mock.clear_requests()
        aioclient_mock.post(COMPLETIONS, status=500, json={"error": {"message": "mmproj is missing"}})
        sight = await core.seeing.person_in_sight(area.id, lambda: True)
        assert sight.what is None and "mmproj" in str(sight.problem)
        assert not core.seeing.can_look(area.id)
