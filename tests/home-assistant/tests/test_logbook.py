"""What she does on her own in Home Assistant's Activity (logbook.py), read back through Home Assistant's own
logbook and recorder.
"""

from typing import Any

from homeassistant.components.logbook.helpers import async_determine_event_types
from homeassistant.components.logbook.models import async_event_to_row
from homeassistant.components.logbook.processor import EventProcessor
from homeassistant.components.recorder import Recorder
from homeassistant.core import Context, Event, HomeAssistant, ServiceCall, callback
from homeassistant.helpers import area_registry as ar, device_registry as dr
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.common import mock_component
from pytest_homeassistant.components.recorder.common import async_wait_recording_done

from custom_components.lena import kept_quiet
from custom_components.lena.const import EVENT_ACTED
from custom_components.lena.core import LenaCore
from custom_components.lena.runtime import loaded_core
from custom_components.lena.seeing import PET, Sight

from .test_lena import setup

CURTAINS = "cover.living_room_curtains"
LEFT = "cover.curtain_left"
WHY = "closing the blinds: it's going down to 20°F tonight"


@pytest.fixture(autouse=True)
async def home_assistant_core(recorder_mock: Recorder, hass: HomeAssistant) -> None:
    """Home Assistant's recorder, on a test database (it has to start before Home Assistant does), then its
    core integration and its logbook (without the frontend, which only gives it a page).
    """
    assert await async_setup_component(hass, "homeassistant", {})
    mock_component(hass, "frontend")
    assert await async_setup_component(hass, "logbook", {})


async def _lena(hass: HomeAssistant) -> LenaCore:
    """Lena, and curtains that are a group of two: closing them moves the left one, then the group."""
    await setup(hass)
    core = loaded_core(hass)
    assert core is not None
    for entity_id in (LEFT, CURTAINS):
        hass.states.async_set(entity_id, "open")

    @callback
    def close(call: ServiceCall) -> None:
        for entity_id in (LEFT, CURTAINS):
            hass.states.async_set(entity_id, "closed", context=call.context)

    hass.services.async_register("cover", "close_cover", close)
    return core


async def _activity(hass: HomeAssistant, start: Any, entity_ids: list[str] | None = None) -> list[dict[str, Any]]:
    """Activity since [start], as Home Assistant's page (or, with [entity_ids], a card) gets it."""
    await async_wait_recording_done(hass)
    processor = EventProcessor(hass, async_determine_event_types(hass, entity_ids, None), entity_ids)
    return await hass.async_add_executor_job(processor.get_events, start, dt_util.utcnow())


async def test_activity_names_her(hass: HomeAssistant) -> None:
    """Curtains she closed are hers in Activity, on the whole page and on the curtains' own card, and she has
    one line there with why, however many things she moved.
    """
    core = await _lena(hass)
    start = dt_util.utcnow()
    deed = core.takeover.deed(WHY)
    await deed.act("cover", "close_cover", {"entity_id": CURTAINS})
    await deed.act("cover", "close_cover", {"entity_id": CURTAINS})
    everything = await _activity(hass, start)
    hers = [e for e in everything if e.get("domain") == "lena"]
    assert [(e["name"], e["message"]) for e in hers] == [("Lena", WHY)]
    for entries in (everything, await _activity(hass, start, [CURTAINS])):
        closed = next(e for e in entries if e.get("entity_id") == CURTAINS and e["state"] == "closed")
        assert closed["context_event_type"] == EVENT_ACTED
        assert (closed["context_domain"], closed["context_name"]) == ("lena", "Lena")
        assert closed["context_message"] == WHY


async def test_activity_names_her_live(hass: HomeAssistant) -> None:
    """The same while Activity is open: each change comes in as it happens, before the recorder has it."""
    core = await _lena(hass)
    changes: list[Event[Any]] = []
    hass.bus.async_listen("state_changed", callback(lambda event: changes.append(event)))
    await core.takeover.deed(WHY).act("cover", "close_cover", {"entity_id": CURTAINS})
    await hass.async_block_till_done()
    processor = EventProcessor(hass, async_determine_event_types(hass, None, None))
    processor.switch_to_live()
    entries = processor.humanify([async_event_to_row(e) for e in changes if e.data["entity_id"] == CURTAINS])
    assert [(e["state"], e["context_name"]) for e in entries] == [("closed", "Lena")]


async def test_what_someone_else_does_isnt_hers(hass: HomeAssistant) -> None:
    """The same curtains closed by anyone else aren't put down to her, and a deed that did nothing isn't
    shown.
    """
    core = await _lena(hass)
    start = dt_util.utcnow()
    core.takeover.deed(WHY)
    await hass.services.async_call("cover", "close_cover", {"entity_id": CURTAINS}, blocking=True, context=Context())
    entries = await _activity(hass, start)
    assert any(e.get("entity_id") == CURTAINS for e in entries)
    assert not any("lena" in (e.get("domain"), e.get("context_domain")) for e in entries)


async def test_activity_says_why_she_was_quiet(hass: HomeAssistant) -> None:
    """What she kept to herself is a line of hers, on the whole page and on the display's own."""
    core = await _lena(hass)
    display = dr.async_get(hass).async_get_or_create(
        config_entry_id=core.entry.entry_id, identifiers={("lena", "hall-tab")}, name="Hall tablet"
    )
    dr.async_get(hass).async_update_device(display.id, area_id=ar.async_get(hass).async_create("Hall").id)
    start = dt_util.utcnow()
    sight = Sight()
    sight.add(PET, 2)
    kept_quiet.note(core, display, "morning", kept_quiet.saw(sight, "the dog"), sight)
    await async_wait_recording_done(hass)
    for devices in (None, [display.id]):
        processor = EventProcessor(hass, async_determine_event_types(hass, None, devices), None, devices)
        entries = await hass.async_add_executor_job(processor.get_events, start, dt_util.utcnow())
        [line] = [e for e in entries if e.get("domain") == "lena"]
        assert f"{line['name']} {line['message']}" == (
            "Lena said nothing in the Hall: she saw the dog, but no person (the look took 2 seconds). "
            "The morning message waits."
        )
