"""Why she said nothing (kept_quiet.py): what she'd seen, in which room and how long the look took, on the Lena Spoke
first sensor and as a line for Home Assistant's Activity.
"""

from datetime import timedelta
from unittest.mock import patch

from homeassistant.core import Event, HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.common import async_capture_events

from custom_components.lena import kept_quiet, seeing
from custom_components.lena.const import EVENT_KEPT_QUIET
from custom_components.lena.runtime import loaded_core
from custom_components.lena.seeing import DARK, NOBODY, PERSON as A_PERSON, PET, Sight

from .test_briefing import DOG, PERSON, _camera_in_the_hall, _home_with_a_dog, _say, _seen

NOTHING = "People: no. Animals: no."


def _lines(events: list[Event]) -> list[str]:
    """The lines for Activity so far."""
    return [event.data["message"] for event in events]


def test_in_words() -> None:
    """What she saw and how long it took, in plain words."""

    def words(what: str | None, *seconds: float, problem: str | None = None) -> str:
        sight = Sight(problem=problem)
        for each in seconds:
            sight.add(what, each)
        return kept_quiet.saw(sight, "the dog")

    assert words(PET, 2.1) == "she saw the dog, but no person (the look took 2 seconds)"
    assert words(A_PERSON, 1.0) == "she saw a person (the look took 1 second)"
    assert words(NOBODY, 0.2, 0.3) == "she saw nobody (2 looks, less than a second each)"
    assert words(DARK, 3, 5, 4) == "it was too dark or blurry to see who was there (3 looks, about 4 seconds each)"
    assert (
        words(None, 15, problem="Your model didn't answer about the picture in time")
        == "she couldn't look who was there (the look took 15 seconds). Your model didn't answer about the picture in time"
    )
    # The dog counts, though it had walked out of the picture by the next look, which then failed.
    sight = Sight()
    sight.add(PET, 2)
    sight.add(NOBODY, 2)
    assert sight.what == PET
    sight.add(None, 2)
    sight.problem = "It's gone"
    assert kept_quiet.saw(sight, "a pet") == (
        "she saw a pet, but no person, then couldn't look again (3 looks, about 2 seconds each). It's gone"
    )


@pytest.mark.parametrize(
    ("household", "pet"),
    [
        (["Yuki (dog)", "Mia (6)"], "the dog"),
        (["Two cats"], "a pet"),
        (["Yuki (dog)", "Tom (cat)"], "a pet"),
        ([], "a pet"),
    ],
)
async def test_what_she_calls_the_pet(
    hass: HomeAssistant, hass_client, freezer, household: list[str], pet: str
) -> None:
    """The dog, when that's the only pet there is."""
    core, _ = await _camera_in_the_hall(hass, hass_client, freezer, household)
    assert core.seeing.the_pet() == pet


async def test_says_why_she_was_quiet(hass: HomeAssistant, hass_client, freezer) -> None:
    """The dog, an empty room, the dark and a model that's down each say so, with the room and how long the look took.
    The same again within the half hour is counted, not told again.
    """
    core, hall = await _camera_in_the_hall(hass, hass_client, freezer, ["Yuki (dog)"])
    told = async_capture_events(hass, EVENT_KEPT_QUIET)
    with patch.object(seeing, "PERSON_WAITS", (0,)):
        _seen(core, DOG)
        assert await _say(core, hall) == ""
        await hass.async_block_till_done()
        line = "she saw the dog, but no person (the look took less than a second). The morning message waits."
        assert _lines(told) == [f"said nothing in the Hall: {line}"]
        assert told[0].data["device_id"] == hall.id  # so it's on the display's page too
        state = hass.states.get("sensor.lena_spoke_first")
        assert state is not None and state.state == "0"
        [entry] = state.attributes["kept_quiet"]
        assert entry == {
            "at": dt_util.now().isoformat(),
            "room": "Hall",
            "display": hall.name,
            "kind": "morning",
            "why": line,
            "times": 1,
            "looks": 1,
            "seconds": 0.0,
        }

        for answer, words in (
            (NOTHING, "she saw nobody"),
            ("Too dark", "it was too dark"),
            (seeing.LookError("Your model couldn't be reached to look at the picture"), "couldn't be reached"),
            (DOG, ""),  # the dog again: told already
        ):
            freezer.tick(timedelta(minutes=5))
            _seen(core, answer)
            assert await _say(core, hall) == ""
            await hass.async_block_till_done()
            assert not words or words in _lines(told)[-1]
        assert len(told) == 4
        kept = kept_quiet.recent(core)
        assert len(kept) == 4 and kept[0]["times"] == 2 and "the dog" in kept[0]["why"]
        assert dt_util.parse_datetime(kept[0]["at"]) == dt_util.now()

        # Half an hour after it was told, it's told again.
        freezer.tick(timedelta(minutes=15))
        _seen(core, DOG)
        assert await _say(core, hall) == ""
        await hass.async_block_till_done()
        assert len(told) == 5 and kept_quiet.recent(core)[0]["times"] == 1

        # Someone who starts talking to her while she looks isn't somebody she kept quiet for.
        core.briefings._talk_until = dt_util.now() + timedelta(seconds=30)
        assert await _say(core, hall) == ""
        core.briefings._talk_until = None
        await hass.async_block_till_done()
        assert len(told) == 5

        # And when it's a person, what she saw is beside what she said.
        _seen(core, PERSON)
        assert await _say(core, hall) == "Good morning!"
    state = hass.states.get("sensor.lena_spoke_first")
    assert state is not None
    assert state.attributes["recent"][0]["saw"] == "she saw a person (the look took less than a second)"
    for minute in range(20):
        kept_quiet.note(core, hall, "chore", f"reason {minute}")
    assert len(core.presence["kept_quiet"]) == kept_quiet.KEPT
    assert "What she had to say waits." in core.presence["kept_quiet"][0]["why"]


async def test_says_where_it_waits(hass: HomeAssistant, hass_client, freezer) -> None:
    """A room without a camera says which room gets it, a camera with its own person detection what that saw, and with
    everyone out it's the pet.
    """
    core, hall, kitchen, person = await _home_with_a_dog(hass, hass_client, freezer, ["Yuki (dog)"])
    told = async_capture_events(hass, EVENT_KEPT_QUIET)
    assert await _say(core, hall) == ""
    with patch.object(seeing, "CONFIRM_SECONDS", 0):
        assert await _say(core, kitchen) == ""
        dog = er.async_get(hass).async_get_or_create(
            "binary_sensor", "unifiprotect", "kitchen_animal", suggested_object_id="kitchen_animal_detected"
        )
        er.async_get(hass).async_update_entity(dog.entity_id, area_id=kitchen.area_id)
        hass.states.async_set(dog.entity_id, "on", {"friendly_name": "Kitchen Animal detected"})
        with patch.object(type(core.seeing), "sensors", [person, dog.entity_id]):
            assert await _say(core, kitchen) == ""
        core.hub.report(kitchen.id, [], 40, wall=True)
    for who in ("person.alex", "person.sam"):
        hass.states.async_set(who, "not_home")
    assert await _say(core, hall) == ""
    await hass.async_block_till_done()
    assert _lines(told) == [
        "said nothing in the Hall: no camera there tells her who it is. The morning message is saved for the Kitchen.",
        "said nothing in the Kitchen: she saw nobody. The morning message waits.",
        "said nothing in the Kitchen: she saw the dog, but no person. The morning message waits.",
        "said nothing in the Hall: everyone's out, so it was only the pet. The morning message waits.",
    ]


async def test_says_they_had_left(hass: HomeAssistant, hass_client, freezer) -> None:
    """She saw a person, who had gone by the time she had her words."""
    core, hall = await _camera_in_the_hall(hass, hass_client, freezer, ["Yuki (dog)"])
    told = async_capture_events(hass, EVENT_KEPT_QUIET)
    _seen(core, PERSON)
    with patch("custom_components.lena.briefing.MOTION_TRUSTED_SECONDS", -1):
        assert await _say(core, hall) == ""
    await hass.async_block_till_done()
    assert _lines(told) == [
        "said nothing in the Hall: she saw a person (the look took less than a second), but they'd left before she could "
        "start. The morning message waits."
    ]


async def test_kept_over_a_restart(hass: HomeAssistant, hass_client, freezer) -> None:
    """The last few are still there after Home Assistant restarts."""
    core, hall = await _camera_in_the_hall(hass, hass_client, freezer, ["Yuki (dog)"])
    kept_quiet.note(core, hall, "morning", "she saw nobody")
    await core._presence_store.async_save(core.presence)
    assert await hass.config_entries.async_reload(core.entry.entry_id)
    await hass.async_block_till_done()
    again = loaded_core(hass)
    assert again is not None and again is not core
    assert [entry["why"] for entry in kept_quiet.recent(again)] == ["she saw nobody. The morning message waits."]
