"""Why something happened (reasons.py), with Home Assistant's own automations, blueprints, traces, recorder and
Activity running: what she's told of the cause, what ran, how it's set up, and what's kept from her.
"""

import asyncio
from collections.abc import AsyncGenerator, Mapping
from datetime import timedelta
import json
import pathlib
from typing import Any
from unittest.mock import patch

from homeassistant.components.homeassistant.exposed_entities import async_expose_entity
from homeassistant.components.recorder import Recorder
from homeassistant.components.trace.const import DATA_TRACE
from homeassistant.components.trace.models import RestoredTrace
from homeassistant.core import Context, HomeAssistant, ServiceCall
from homeassistant.helpers import area_registry as ar, device_registry as dr, floor_registry as fr, label_registry as lr
from homeassistant.helpers.json import ExtendedJSONEncoder
from homeassistant.helpers.target import TargetSelection, async_extract_referenced_entity_ids
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
import probatio
import pytest
from pytest_homeassistant.common import MockConfigEntry, mock_component
from pytest_homeassistant.components.recorder.common import async_wait_recording_done

from custom_components.lena import reasons
from custom_components.lena.core import LenaCore
from custom_components.lena.history import HistoryError
from custom_components.lena.llm_api import HistoryTool
from custom_components.lena.runtime import loaded_core

from .test_lena import context, setup

LAMP = "light.office_lamp"
MOTION = "binary_sensor.office_motion"
DARK = "input_boolean.dark"

BLUEPRINT = """
blueprint:
  name: Motion light
  description: >-
    Turns a light on when someone moves. ![picture](https://example.com/a.png)
    See [the guide](https://example.com/guide).
  domain: automation
  input:
    motion:
      name: Motion sensor
    lamp:
      name: Light
    level:
      name: Brightness
      default: 40
    access:
      name: Access code
      default: ""
    unused:
triggers:
  - trigger: state
    entity_id: !input motion
    to: "on"
conditions:
  - condition: state
    entity_id: input_boolean.dark
    state: "on"
actions:
  - action: light.turn_on
    target: !input lamp
    data:
      brightness_pct: !input level
"""


@pytest.fixture(autouse=True)
async def home_assistant_core(recorder_mock: Recorder, hass: HomeAssistant) -> None:
    """Home Assistant's recorder, on a test database (it has to start before Home Assistant does), then its
    core integration and its logbook (without the frontend, which only gives it a page).
    """
    assert await async_setup_component(hass, "homeassistant", {})
    mock_component(hass, "frontend")
    assert await async_setup_component(hass, "logbook", {})


@pytest.fixture(autouse=True)
async def automations_off(hass: HomeAssistant) -> AsyncGenerator[None]:
    """Switches the automations off after each test: Home Assistant only drops their timers then."""
    yield
    if names := hass.states.async_entity_ids("automation"):
        await hass.services.async_call("automation", "turn_off", {"entity_id": names}, blocking=True)


async def _home(hass: HomeAssistant) -> LenaCore:
    """Lena, and an office with a lamp that does what it's told, for the cause it's told for."""
    await setup(hass)
    core = loaded_core(hass)
    assert core is not None
    hass.states.async_set(LAMP, "off", {"friendly_name": "Office Lamp"})
    hass.states.async_set(MOTION, "off", {"friendly_name": "Office Motion", "device_class": "motion"})
    hass.states.async_set(DARK, "on", {"friendly_name": "It's dark"})

    async def switch(call: ServiceCall) -> None:
        found = async_extract_referenced_entity_ids(hass, TargetSelection(dict(call.data)))
        for entity_id in found.referenced | found.indirectly_referenced:
            state = hass.states.get(entity_id)
            assert state is not None
            attrs = {**state.attributes, **{k: v for k, v in call.data.items() if k == "brightness_pct"}}
            hass.states.async_set(entity_id, call.service.removeprefix("turn_"), attrs, context=call.context)

    for service in ("turn_on", "turn_off"):
        hass.services.async_register("light", service, switch)
    return core


async def _automations(hass: HomeAssistant, *automations: dict[str, Any]) -> None:
    """Home Assistant's own automations, set up as in its editor."""
    named = [{"alias": f"Automation {n}", "id": f"a{n}", **a} for n, a in enumerate(automations)]
    assert await async_setup_component(hass, "automation", {"automation": named})
    await hass.async_block_till_done()


def _set(hass: HomeAssistant, entity_id: str, to: str, cause: Context | None = None) -> None:
    """Something in the home changes, and stays what it's called."""
    state = hass.states.get(entity_id)
    hass.states.async_set(entity_id, to, state.attributes if state else None, context=cause)


async def _move(hass: HomeAssistant) -> None:
    """Someone moves in the office."""
    _set(hass, MOTION, "off")
    _set(hass, MOTION, "on")
    await hass.async_block_till_done()


async def _why(hass: HomeAssistant, core: LenaCore, name: str, **asked: Any) -> dict[str, Any]:
    """What she's told, as the model gets it: it has to be something JSON can hold."""
    await async_wait_recording_done(hass)
    told: dict[str, Any] = json.loads(json.dumps(await reasons.why(core, name, **asked)))
    return told


BY_MOTION = {
    "alias": "Office by motion",
    "triggers": [{"trigger": "state", "entity_id": MOTION, "to": "on"}],
    "conditions": [{"condition": "state", "entity_id": DARK, "state": "on"}],
    "actions": [{"action": "light.turn_on", "target": {"entity_id": LAMP}, "data": {"brightness_pct": 40}}],
}


async def test_the_automation_behind_it(hass: HomeAssistant) -> None:
    """The lamp came on by an automation: which one, what set it off, what it checked and did, and how it's set up, all
    in the names people know.
    """
    core = await _home(hass)
    await _automations(hass, BY_MOTION)
    await _move(hass)
    told = await _why(hass, core, "the office lamp", state="on")
    assert told["thing"] == "Office Lamp" and told["now"] == "on"
    assert told["change"]["because"] == "the automation Office by motion, set off by state of Office Motion"
    ran = told["what_it_did_then"]
    assert ran["set_off_by"] == "Office Motion went from off to on"
    assert "ended" not in ran
    checked, did = ran["steps"]
    assert checked.endswith(
        """checked {"condition": "state", "entity_id": "It's dark", "state": "on"}: yes (state on, wanted state on)"""
    )
    assert did.endswith('did light.turn_on on Office Lamp with {"brightness_pct": 40}')
    assert told["how_it_works"] == {
        "set_off_by": [{"trigger": "state", "entity_id": "Office Motion", "to": "on"}],
        "only_if": [{"condition": "state", "entity_id": "It's dark", "state": "on"}],
        "does": [
            {"action": "light.turn_on", "target": {"entity_id": "Office Lamp"}, "data": {"brightness_pct": 40}},
        ],
    }
    assert told["automations_that_name_it"][0]["name"] == "Office by motion"
    assert LAMP not in json.dumps(told) and MOTION not in json.dumps(told)


async def test_why_it_did_not(hass: HomeAssistant) -> None:
    """The lamp stayed off: the automation that should have seen to it was set off, but it wasn't dark. Another is
    switched off, and a third never ran.
    """
    core = await _home(hass)
    never = {
        "alias": "At night",
        "triggers": [{"trigger": "event", "event_type": "never"}],
        "actions": [{"action": "light.turn_on", "target": {"entity_id": LAMP}}],
    }
    await _automations(hass, BY_MOTION, never, {**never, "alias": "Old one"})
    await hass.services.async_call("automation", "turn_off", {"entity_id": "automation.old_one"}, blocking=True)
    _set(hass, DARK, "off")
    await _move(hass)
    told = await _why(hass, core, "office lamp", state="on")
    assert "change" not in told
    assert told["answer"].startswith("It hasn't gone to on")
    by_name = {one["name"]: one for one in told["automations_that_name_it"]}
    tried = by_name["Office by motion"]["latest_try"]
    assert tried["ended"] == "It did nothing: its conditions weren't met"
    assert tried["set_off_by"] == "Office Motion went from off to on"
    assert tried["steps"][-1].endswith(": no (state off, wanted state on)")
    assert by_name["At night"] == {"name": "At night", "last_ran": "never"}
    assert by_name["Old one"]["switched_off"] is True


async def test_a_blueprint(hass: HomeAssistant) -> None:
    """An automation made from a blueprint: the blueprint's name and own words, without pictures and links, and what
    was filled in and what was left as it comes, by the names on its page. A code that was filled in stays private.
    """
    folder = pathlib.Path(hass.config.path("blueprints/automation/me"))
    folder.mkdir(parents=True)
    (folder / "motion.yaml").write_text(BLUEPRINT)
    core = await _home(hass)
    filled = {"motion": MOTION, "lamp": {"entity_id": LAMP}, "access": "4711", "unused": "x" * 500}
    await _automations(
        hass, {"alias": "Office by motion", "use_blueprint": {"path": "me/motion.yaml", "input": filled}}
    )
    await _move(hass)
    told = await _why(hass, core, "office lamp")
    made_from = told["how_it_works"]["blueprint"]
    assert made_from["name"] == "Motion light"
    assert made_from["says"] == "«Turns a light on when someone moves. See the guide.»"
    assert made_from["filled_in"] == {
        "Motion sensor": "Office Motion",
        "Light": {"entity_id": "Office Lamp"},
        "Access code": "(private)",
        "unused": "x" * 200 + "…",
        "Brightness": 40,
    }
    assert "4711" not in json.dumps(told)
    # Its file is gone since: what was filled in is still there.
    with patch.object(
        hass.data["blueprint"]["automation"],
        "async_get_blueprint",
        side_effect=reasons.BlueprintException("automation", "gone"),
    ):
        told = await _why(hass, core, "the office by motion automation")
    assert told["how_it_works"]["blueprint"] == {"name": "me/motion.yaml"}


async def test_nothing_private(hass: HomeAssistant) -> None:
    """Codes, messages, tokens, addresses and numbers in an automation never reach the model: not from how it's set up,
    not from what ran, and not from what set it off.
    """
    core = await _home(hass)
    for domain, service in (("lock", "unlock"), ("notify", "phone"), ("rest_command", "call")):
        hass.services.async_register(domain, service, lambda call: None)
    hass.states.async_set("lock.front", "locked", {"friendly_name": "Front Door"})
    private = {
        "alias": "Let them in",
        "description": "Ask at house@example.com or 555-123-4567, see https://example.com/secret-page",
        "triggers": [
            {"trigger": "state", "entity_id": MOTION, "to": "on"},
            {"trigger": "webhook", "webhook_id": "front-door-hook", "local_only": True},
        ],
        "actions": [
            {"action": "lock.unlock", "target": {"entity_id": "lock.front"}, "data": {"code": "4711"}},
            {"action": "notify.phone", "data": {"message": "The spare key is under the pot", "target": "+15551234567"}},
            {"action": "rest_command.call", "data": {"token": "abc"}},
            {"variables": {"auth_token": "s3cr3t", "found": "aB3dE5fG7hI9jK1lM3nO5pQ7", "at": "sensor.not_there"}},
            {"action": "light.turn_on", "target": {"entity_id": LAMP}, "data": "{{ {'brightness_pct': 40} }}"},
        ],
    }
    await _automations(hass, private)
    await _move(hass)
    told = json.dumps(await _why(hass, core, "office lamp")) + json.dumps(await _why(hass, core, "let them in"))
    for hidden in (
        "4711",
        "spare key",
        "5551234567",
        "555-123",
        "abc",
        "s3cr3t",
        "aB3dE5",
        "front-door-hook",
        "house@",
        "secret-page",
    ):
        assert hidden not in told, hidden
    assert "Front Door" in told and "(private)" in told and "sensor.not_there" in told


async def test_what_is_written_down(hass: HomeAssistant) -> None:
    """What an automation writes in a text, or sends to a phone it names itself, stays out of it, and so does a number
    that's a code. How high something is set doesn't.
    """
    core = await _home(hass)
    for domain in ("input_text", "input_number"):
        hass.services.async_register(domain, "set_value", lambda call: None)
    hass.services.async_register("input_select", "select_option", lambda call: None)
    writes = {
        "alias": "Write it down",
        "triggers": [{"trigger": "state", "entity_id": MOTION, "to": "on"}],
        "actions": [
            {"action": "light.turn_on", "target": {"entity_id": LAMP}},
            {
                "action": "input_text.set_value",
                "target": {"entity_id": "input_text.door_code"},
                "data": {"value": 4711},
            },
            {"action": "input_text.set_value", "data": {"entity_id": "input_text.note", "value": "At the doctor"}},
            {
                "action": "input_number.set_value",
                "target": {"entity_id": "input_number.level"},
                "data": {"value": "21"},
            },
            {
                "action": "input_select.select_option",
                "target": {"entity_id": ["input_select.gate_pin"]},
                "data": {"option": "Blue"},
            },
        ],
    }
    await _automations(hass, writes)
    await _move(hass)
    told = json.dumps(await _why(hass, core, "office lamp"))
    assert not [hidden for hidden in ("4711", "At the doctor", "Blue") if hidden in told]
    assert """on input_number.level with {\\"value\\": \\"21\\"}""" in told
    notify = {
        "device_id": "gone",
        "domain": "mobile_app",
        "type": "notify",
        "title": "Alex",
        "message": "At the doctor",
    }
    assert reasons._plain(hass, notify) == {**notify, "title": "(private)", "message": "(private)"}


async def test_a_code_in_an_automation(hass: HomeAssistant) -> None:
    """A code that a condition or a trigger compares isn't told either, nor what a keypad's sensor said."""
    core = await _home(hass)
    hass.states.async_set("sensor.keypad_code", "0", {"friendly_name": "Keypad"})
    keypad = {
        "alias": "Keypad",
        "triggers": [{"trigger": "state", "entity_id": "sensor.keypad_code", "to": "4711"}],
        "conditions": [
            {"condition": "state", "entity_id": "sensor.keypad_code", "state": "4711"},
            "{{ states('sensor.keypad_code') == '4711' }}",
        ],
        "actions": [{"action": "light.turn_on", "target": {"entity_id": LAMP}}],
    }
    await _automations(hass, keypad)
    _set(hass, "sensor.keypad_code", "4711")
    await hass.async_block_till_done()
    told = await _why(hass, core, "office lamp")
    assert "4711" not in json.dumps(told)
    assert told["what_it_did_then"]["set_off_by"] == "Keypad changed"
    assert told["what_it_did_then"]["steps"][0].endswith(""""entity_id": "Keypad", "state": "(private)"}: yes""")


async def test_who_else_did_it(hass: HomeAssistant, hass_admin_user) -> None:
    """Lena herself, someone signed in, someone asking by voice, a script, another thing it goes along with, and a
    change nobody noted a cause for.
    """
    core = await _home(hass)
    scripts = {"cosy": {"alias": "Cosy", "sequence": [{"action": "light.turn_on", "target": {"entity_id": LAMP}}]}}
    assert await async_setup_component(hass, "script", {"script": scripts})

    async def because() -> str:
        cause: str = (await _why(hass, core, "office lamp"))["change"]["because"]
        return cause

    _set(hass, LAMP, "on")
    assert (await because()).startswith("Home Assistant didn't note why")
    await core.takeover.deed("dimming the lights in Office: it's been empty").act(
        "light", "turn_off", {"entity_id": LAMP}
    )
    assert await because() == f"{reasons.HER_OWN}: dimming the lights in Office: it's been empty"
    await hass.services.async_call("script", "turn_on", {"entity_id": "script.cosy"}, blocking=True)
    told = await _why(hass, core, "office lamp")
    assert told["change"]["because"] == "the script Cosy"
    assert told["what_it_did_then"]["set_off_by"].startswith("nothing in particular")
    assert told["what_it_did_then"]["steps"][0].endswith("did light.turn_on on Office Lamp")
    assert told["how_it_works"]["does"][0]["action"] == "light.turn_on"
    # Started from a dashboard, Home Assistant only notes that somebody called an action.
    tap = Context(user_id=hass_admin_user.id)
    _set(hass, LAMP, "off")
    await hass.services.async_call("script", "cosy", blocking=True, context=tap)
    assert (await because()).startswith(f"the script Cosy, started by {hass_admin_user.name}, or")
    # The person of the account, or the account's own name.
    _set(hass, LAMP, "off", Context(user_id=hass_admin_user.id))
    assert (await because()).startswith(f"{hass_admin_user.name}, or someone on a device signed in as them")
    hass.states.async_set("person.alex", "home", {"friendly_name": "Alex", "user_id": hass_admin_user.id})
    assert (await because()).startswith("Alex, or someone")
    heard = Context()
    hass.states.async_set("assist_satellite.kitchen", "processing", {"friendly_name": "Kitchen"}, context=heard)
    _set(hass, LAMP, "on", heard)
    assert await because() == "someone asked for it by voice, through Kitchen"
    along = Context()
    hass.states.async_set("light.all", "off", {"friendly_name": "All lights"}, context=along)
    _set(hass, LAMP, "off", along)
    assert await because() == "it went along with All lights, which went to off"
    assert len((await _why(hass, core, "office lamp"))["its_latest_changes"]) == reasons.CHANGES


async def test_other_integrations(hass: HomeAssistant) -> None:
    """A cause that another integration describes, such as a remote, is told in its words; one nobody describes isn't."""
    core = await _home(hass)
    entry = {"context_domain": "zha", "context_name": "Remote", "context_message": "button pressed"}
    assert await reasons._cause(hass, core, entry) == "Remote button pressed"
    assert await reasons._cause(hass, core, {"context_domain": "light", "context_service": "turn_on"}) == ""


async def test_a_slow_device(hass: HomeAssistant, freezer) -> None:
    """A lamp that reports itself on ten seconds after it was asked to, so Home Assistant notes no cause: the automation
    that ran then and names it most likely did it. Not one that stopped at its conditions.
    """
    core = await _home(hass)
    hass.services.async_register("light", "turn_on", lambda call: None)  # it takes its time
    stopped = {**BY_MOTION, "alias": "Stopped", "conditions": "{{ false }}"}
    await _automations(hass, BY_MOTION, stopped)
    await _move(hass)
    freezer.tick(timedelta(seconds=10))
    _set(hass, LAMP, "on")
    told = await _why(hass, core, "office lamp")
    assert told["change"]["because"].startswith("most likely the automation Office by motion")
    assert told["what_it_did_then"]["set_off_by"] == "Office Motion went from off to on"
    # Minutes later it's no longer that.
    freezer.tick(timedelta(minutes=5))
    _set(hass, LAMP, "off")
    told = await _why(hass, core, "office lamp")
    assert told["change"]["because"].startswith("Home Assistant didn't note why") and "how_it_works" not in told


async def test_which_change(hass: HomeAssistant, freezer) -> None:
    """The latest change to the state they said, the one nearest to the time they said, one from days ago when there's
    nothing newer, and a lamp that was only gone for a moment.
    """
    freezer.move_to(dt_util.start_of_local_day() + timedelta(hours=6))
    core = await _home(hass)
    _set(hass, LAMP, "on")
    freezer.tick(timedelta(hours=2))
    _set(hass, LAMP, "off")
    freezer.tick(timedelta(hours=2))
    _set(hass, LAMP, "on")
    _set(hass, LAMP, "unavailable")
    freezer.tick(timedelta(hours=1))
    _set(hass, LAMP, "on")
    assert (await _why(hass, core, "office lamp"))["change"]["when"] == "10:00 AM today"
    assert (await _why(hass, core, "office lamp", state="Off"))["change"]["when"] == "8:00 AM today"
    assert (await _why(hass, core, "office lamp", state="on", at="06:10"))["change"]["when"] == "6:00 AM today"
    # Later than now: that time yesterday, and the nearest to it is this morning's.
    assert (await _why(hass, core, "office lamp", at="23:00"))["change"]["when"] == "6:00 AM today"
    with pytest.raises(HistoryError, match="HH:MM"):
        await reasons.why(core, "office lamp", at="six")
    freezer.tick(timedelta(days=4))
    assert (await _why(hass, core, "office lamp"))["change"]["to"] == "on"
    assert "change" not in await _why(hass, core, "office lamp", hours=1)


async def test_doors(hass: HomeAssistant, freezer) -> None:
    """A garage door that was told to open is open for the same reason; a door sensor is asked about in people's words;
    a number has no reason to look up.
    """
    core = await _home(hass)
    garage = {"friendly_name": "Garage", "device_class": "shutter"}
    told = Context()
    hass.states.async_set("cover.garage", "closed", garage)
    hass.states.async_set("assist_satellite.kitchen", "processing", {"friendly_name": "Kitchen"}, context=told)
    freezer.tick(timedelta(seconds=1))
    hass.states.async_set("cover.garage", "opening", garage, context=told)
    freezer.tick(timedelta(seconds=12))
    hass.states.async_set("cover.garage", "open", garage)
    opened = (await _why(hass, core, "garage", state="open"))["change"]
    assert opened["to"] == "open" and opened["because"].startswith("someone asked for it by voice")
    hass.states.async_set("binary_sensor.back", "off", {"friendly_name": "Back Door", "device_class": "door"})
    _set(hass, "binary_sensor.back", "on")
    assert (await _why(hass, core, "back door", state="open"))["change"]["to"] == "on"
    hass.states.async_set("sensor.lux", "10", {"friendly_name": "Lux", "unit_of_measurement": "lx"})
    async_expose_entity(hass, "conversation", "sensor.lux", True)
    with pytest.raises(HistoryError, match="goes up and down"):
        await reasons.why(core, "lux")


async def test_adjusted_since(hass: HomeAssistant, freezer) -> None:
    """Dimmed without being switched, which Activity doesn't list: by an automation, by her, and by nobody noted."""
    core = await _home(hass)
    dim = {"action": "light.turn_on", "target": {"entity_id": LAMP}, "data": {"brightness_pct": 5}}
    await _automations(hass, {**BY_MOTION, "alias": "Dimmer", "actions": [dim]})
    _set(hass, LAMP, "on")
    assert "adjusted_since" not in await _why(hass, core, "office lamp")
    freezer.tick(timedelta(minutes=5))
    await _move(hass)
    assert (await _why(hass, core, "office lamp"))["adjusted_since"].endswith(": the automation Dimmer")
    freezer.tick(timedelta(minutes=5))
    act = {"entity_id": LAMP, "brightness_pct": 20}
    await core.takeover.deed("dimming the lights: it's nearly bedtime").act("light", "turn_on", act)
    told = await _why(hass, core, "office lamp")
    assert told["adjusted_since"].endswith(f": {reasons.HER_OWN}: dimming the lights: it's nearly bedtime")
    freezer.tick(timedelta(minutes=5))
    hass.states.async_set(LAMP, "on", {"friendly_name": "Office Lamp", "brightness_pct": 30})
    assert "adjusted_since" not in await _why(hass, core, "office lamp")


async def test_an_automation_itself(hass: HomeAssistant) -> None:
    """Asked about an automation by its name: what it does and how its latest runs went, with every way a run can go."""
    core = await _home(hass)
    assert await async_setup_component(
        hass, "script", {"script": {"also": {"alias": "Also", "sequence": [{"stop": "enough for today"}]}}}
    )
    hass.states.async_set("sensor.lux", "10", {"friendly_name": "Lux", "unit_of_measurement": "lx"})
    busy = {
        "alias": "Busy one",
        "description": "Does a lot",
        "triggers": {"trigger": "numeric_state", "entity_id": "sensor.lux", "above": 50},
        "conditions": {"condition": "numeric_state", "entity_id": "sensor.lux", "below": 90},
        "actions": [
            {"choose": [{"conditions": "{{ false }}", "sequence": []}, {"conditions": "{{ true }}", "sequence": []}]},
            {"choose": [{"conditions": "{{ false }}", "sequence": []}], "default": []},
            {
                "if": [{"condition": "state", "entity_id": DARK, "state": "on"}],
                "then": [{"delay": 0}],
                "else": [{"delay": 0}],
            },
            {"if": "{{ false }}", "then": [], "else": []},
            {"wait_template": "{{ true }}"},
            {"wait_template": "{{ false }}", "timeout": 0},
            {"action": "script.also"},
            {"event": "something"},
            {"action": "light.gone", "target": {"entity_id": LAMP}},
        ],
    }
    await _automations(hass, busy)
    _set(hass, "sensor.lux", "60")
    await hass.async_block_till_done()
    told = await _why(hass, core, "busy one")
    assert told["automation"] == "Busy one" and told["last_ran"].endswith("today")
    assert told["how_it_works"]["description"] == "Does a lot"
    ran = told["latest_runs"][0]
    assert ran["set_off_by"] == "Lux went from 10 lx to 60 lx"
    assert ran["ended"].startswith("It broke off with an error")
    steps = " | ".join(ran["steps"])
    for part in (
        "went with option 2",
        "none of its options held",
        """checked {"condition": "state", "entity_id": "It's dark", "state": "on"}: yes""",
        "its if held",
        "its if didn't hold",
        "waited",
        "waited for something to happen",
        "waited for something that hadn't happened",
        "stopped: enough for today",
    ):
        assert part in steps, part


async def test_runs_in_words(hass: HomeAssistant) -> None:
    """What set a run off when it's no state, after a restart (traces are dictionaries then), and one still going."""
    core = await _home(hass)
    wait = {"wait_for_trigger": [{"trigger": "event", "event_type": "go_on"}]}
    await _automations(
        hass,
        {"alias": "By event", "triggers": [{"trigger": "event", "event_type": "ring"}], "actions": [wait]},
        {**BY_MOTION, "triggers": [{"trigger": "state", "entity_id": MOTION}]},
    )
    hass.bus.async_fire("ring")
    for _ in range(5):
        await asyncio.sleep(0)
    # Not through _why, which waits until nothing's going any more.
    ran = (await reasons.why(core, "by event"))["latest_runs"][0]
    assert ran["set_off_by"] == 'event \'ring\': {"trigger": "event", "event_type": "ring"}'
    assert ran["ended"] == "It's still going"
    hass.bus.async_fire("go_on")
    await hass.async_block_till_done()
    # The same after a restart, when Home Assistant has read its traces back.
    hass.states.async_set(MOTION, "off", {"friendly_name": "Office Motion", "battery": 90})
    await hass.async_block_till_done()
    before = await _why(hass, core, "office by motion")
    assert before["latest_runs"][0]["set_off_by"] == "Office Motion reported something new"
    for kept in hass.data[DATA_TRACE].values():
        for run_id, run in list(kept.runs.items()):
            kept.runs[run_id] = RestoredTrace(json.loads(json.dumps(run.as_dict(), cls=ExtendedJSONEncoder)))
    assert await _why(hass, core, "office by motion") == before


async def test_long_ones_are_cut(hass: HomeAssistant) -> None:
    """An automation and a run of any length fit in a prompt."""
    core = await _home(hass)
    many = [
        {"action": "light.turn_on", "target": {"entity_id": LAMP}, "data": {"brightness_pct": n}} for n in range(80)
    ]
    await _automations(hass, {**BY_MOTION, "actions": many})
    await _move(hass)
    told = await _why(hass, core, "office lamp")
    assert told["how_it_works"]["does"][-1].endswith("more left out)")
    assert told["what_it_did_then"]["steps"][-1] == "(65 more steps)"
    assert len(json.dumps(told)) < 8000


async def test_names_for_ids(hass: HomeAssistant) -> None:
    """Devices, areas, floors and labels are told by name, and an automation aimed at an area names what's in it."""
    core = await _home(hass)
    entry = MockConfigEntry()
    entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={("test", "1")}, name="Remote"
    )
    floor = fr.async_get(hass).async_create("Upstairs")
    area = ar.async_get(hass).async_create("Office", floor_id=floor.floor_id)
    label = lr.async_get(hass).async_create("Cosy")
    ids = {"device_id": device.id, "area_id": [area.id], "floor_id": floor.floor_id, "label_id": label.label_id}
    assert reasons._plain(hass, ids) == {
        "device_id": "Remote",
        "area_id": ["Office"],
        "floor_id": "Upstairs",
        "label_id": "Cosy",
    }
    assert reasons._plain(hass, {"area_id": "gone", "key_light": LAMP}) == {
        "area_id": "gone",
        "key_light": "Office Lamp",
    }
    assert core is loaded_core(hass)


def test_following_a_path() -> None:
    """A step's place in the automation, written in the plural or the singular, as a list or not, or not there."""
    config: Mapping[str, Any] = {"conditions": {"condition": "x"}, "action": [{"if": ["a", "b"]}]}
    assert reasons._at_path(config, "condition/0") == {"condition": "x"}
    assert reasons._at_path(config, "action/0/if/condition/1") == "b"
    assert reasons._at_path(config, "action/4") is None
    assert reasons._at_path(config, "condition/1") is None
    assert reasons._at_path(config, "action/0/if/0/more") is None


async def test_what_cannot_be_answered(hass: HomeAssistant) -> None:
    """No name, nothing by that name, several automations by it, something that isn't shared with her, one that's
    broken, one with no ID to keep its runs under, and no Activity to read.
    """
    core = await _home(hass)
    await _automations(hass, {"alias": "Night one"}, {**BY_MOTION, "alias": "Night two"})
    with pytest.raises(HistoryError, match="Say in name what"):
        await reasons.why(core, None, "on")
    with pytest.raises(HistoryError, match="Nothing called"):
        await reasons.why(core, "the piano")
    with pytest.raises(HistoryError, match="Which one: Night one, Night two"):
        await reasons.why(core, "the night automation")
    async_expose_entity(hass, "conversation", LAMP, False)
    with pytest.raises(HistoryError, match="Nothing called"):
        await reasons.why(core, "office lamp")
    async_expose_entity(hass, "conversation", LAMP, True)
    broken = await _why(hass, core, "night one")
    assert broken["latest_runs"] == [] and broken["last_ran"] == "never"
    hass.states.async_set("automation.gone", "unavailable", {"friendly_name": "Gone one"})
    assert (await _why(hass, core, "gone one"))["how_it_works"]["note"].startswith("It isn't there")
    assert "broken" in await reasons._in_short(hass, "automation.gone")
    assert await reasons._in_short(hass, "automation.never_was") == {}
    hass.config.components.remove("logbook")
    with pytest.raises(HistoryError, match="isn't recording"):
        await reasons.why(core, "office lamp")


async def test_her_tool(hass: HomeAssistant) -> None:
    """She asks through house_history. The lena.history action, which any user may call, doesn't answer it."""
    from homeassistant.helpers import llm

    core = await _home(hass)
    await _automations(hass, BY_MOTION)
    await _move(hass)
    await async_wait_recording_done(hass)
    asked = llm.ToolInput(tool_name="house_history", tool_args={"question": "why", "name": "office lamp", "at": ""})
    result = await HistoryTool().async_call(hass, asked, context())
    assert result.data["change"]["because"].startswith("the automation Office by motion")
    # What it's about, written where the state goes.
    asked = llm.ToolInput(
        tool_name="house_history", tool_args={"question": "why", "state": "office by motion automation"}
    )
    assert (await HistoryTool().async_call(hass, asked, context())).data["automation"] == "Office by motion"
    asked = llm.ToolInput(tool_name="house_history", tool_args={"question": "why"})
    assert (await HistoryTool().async_call(hass, asked, context())).error
    with pytest.raises(probatio.Invalid):
        await hass.services.async_call(
            "lena", "history", {"question": "why", "name": "office lamp"}, blocking=True, return_response=True
        )
    assert core is loaded_core(hass)
