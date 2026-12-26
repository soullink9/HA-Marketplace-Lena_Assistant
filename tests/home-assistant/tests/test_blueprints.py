"""Her blueprints, made into automations in a real Home Assistant: the light that pulses while she thinks, and the
lamp that shows how she feels.
"""

from datetime import timedelta
from pathlib import Path
import shutil
import time
from typing import Any

from homeassistant.components import light
from homeassistant.components.light import ColorMode, LightEntity
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.common import async_fire_time_changed

from .test_lena import _display, ordinary_day, setup

BLUEPRINTS = Path(__file__).parents[3] / "blueprints" / "automation" / "lena"
RED = (0, 100)
WARM_WHITE = (30, 55)


class Lamp(LightEntity):
    """A color lamp that remembers what it was told."""

    _attr_supported_color_modes = {ColorMode.HS}
    _attr_color_mode = ColorMode.HS
    _attr_should_poll = False

    def __init__(self, name: str, is_on: bool) -> None:
        self._attr_name = name
        self._attr_unique_id = name
        self._attr_is_on = is_on
        self._attr_brightness = 200
        self._attr_hs_color = (120, 50)
        self.told: list[tuple[tuple[float, float] | None, int]] = []  # each color and brightness (%) it was given

    async def async_turn_on(self, **kwargs: Any) -> None:
        self._attr_is_on = True
        self._attr_brightness = kwargs.get(light.ATTR_BRIGHTNESS, self._attr_brightness)
        self._attr_hs_color = kwargs.get(light.ATTR_HS_COLOR, self._attr_hs_color)
        self.told.append((kwargs.get(light.ATTR_HS_COLOR), round((self._attr_brightness or 0) / 2.55)))
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        self._attr_is_on = False
        self.async_write_ha_state()


@pytest.fixture
async def lamps(hass: HomeAssistant, freezer) -> dict[str, Lamp]:
    """Lena, a lamp that's on and one that's off, at 12:10 PM: her feelings can change by themselves at seven minutes
    past each hour, and no test here comes near the next one.
    """
    freezer.move_to(ordinary_day(hass) + timedelta(hours=12, minutes=10))
    await setup(hass)
    assert await async_setup_component(hass, "light", {})
    made = {"on": Lamp("On", True), "off": Lamp("Off", False)}
    await hass.data[light.DATA_COMPONENT].async_add_entities(made.values())
    await feel(hass, "mood", "Content")
    await feel(hass, "energy", "Steady")
    await feel(hass, "moment", "Nothing")
    return made


async def feel(hass: HomeAssistant, kind: str, option: str) -> None:
    await hass.services.async_call(
        "select", "select_option", {"entity_id": f"select.lena_{kind}", "option": option}, blocking=True
    )
    await hass.async_block_till_done()


async def automate(hass: HomeAssistant, blueprint: str, inputs: dict[str, Any]) -> None:
    """An automation made from one of her blueprints, as Home Assistant's UI does it."""
    folder = Path(hass.config.path("blueprints", "automation", "soullink9"))
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copy(BLUEPRINTS / blueprint, folder / blueprint)
    config = {"use_blueprint": {"path": f"soullink9/{blueprint}", "input": inputs}}
    assert await async_setup_component(hass, "automation", {"automation": {"id": "made", "alias": "Made", **config}})
    await hass.async_block_till_done()
    assert hass.states.get("automation.made").state == "on"


async def later(hass: HomeAssistant, seconds: int) -> None:
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=seconds))
    await hass.async_block_till_done()


async def test_feelings_light_follows_her(hass: HomeAssistant, lamps: dict[str, Lamp]) -> None:
    await automate(hass, "feelings_light.yaml", {"lamps": ["light.on", "light.off"], "brightness": 60})
    lamp = lamps["on"]

    await feel(hass, "mood", "Grumpy")
    assert lamp.told == [(RED, 60)]
    # Sleepy is dim, and full of energy a little brighter.
    await feel(hass, "energy", "Drained")
    assert lamp.told[-1] == (RED, 21)
    await feel(hass, "energy", "Wired")
    assert lamp.told[-1] == (RED, 78)
    await feel(hass, "energy", "Steady")
    # What just happened shows while it lasts, then her mood is back.
    await feel(hass, "moment", "Relieved")
    assert lamp.told[-1] == (WARM_WHITE, 60)
    await feel(hass, "moment", "Nothing")
    assert lamp.told[-1] == (RED, 60)
    # The lamp that's off was never turned on. Switched on, it takes her color.
    assert lamps["off"].told == []
    await hass.services.async_call("light", "turn_on", {"entity_id": "light.off"}, blocking=True)
    await hass.async_block_till_done()
    assert lamps["off"].told[-1] == (RED, 60)


async def test_feelings_light_leaves_the_lamp_alone_in_between(hass: HomeAssistant, lamps: dict[str, Lamp]) -> None:
    """Another color from someone or something else stays until she changes: no tug-of-war."""
    await automate(hass, "feelings_light.yaml", {"lamps": ["light.on"]})
    await feel(hass, "mood", "Grumpy")
    await hass.services.async_call("light", "turn_on", {"entity_id": "light.on", "hs_color": [200, 90]}, blocking=True)
    await later(hass, 600)
    assert lamps["on"].told[-1][0] == (200, 90)
    await hass.services.async_call("light", "turn_off", {"entity_id": "light.on"}, blocking=True)
    told = len(lamps["on"].told)
    await feel(hass, "mood", "Fond")
    assert len(lamps["on"].told) == told
    assert hass.states.get("light.on").state == "off"


async def test_every_feeling_has_a_color_of_its_own(hass: HomeAssistant, lamps: dict[str, Lamp]) -> None:
    await automate(hass, "feelings_light.yaml", {"lamps": ["light.on"]})
    colors = {}
    # Content last: it's the mood the test starts with, so nothing would change.
    for mood in reversed(hass.states.get("select.lena_mood").attributes["options"]):
        await feel(hass, "mood", mood)
        colors[mood] = lamps["on"].told[-1][0]
    assert colors["Content"] == WARM_WHITE
    assert len(set(colors.values())) == len(colors) == 11, colors
    # Each moment shows as one of the moods; one that isn't in the list would keep the mood's own color.
    await feel(hass, "mood", "Curious")
    for moment in hass.states.get("select.lena_moment").attributes["options"]:
        await feel(hass, "moment", moment)
        assert (lamps["on"].told[-1][0] == colors["Curious"]) == (moment == "Nothing"), moment


async def settle(hass: HomeAssistant, seconds: int = 0) -> None:
    """Lets everything that can happen now happen, [seconds] later. An automation that's still waiting for something
    keeps async_block_till_done from returning. The short waits are in another thread, as the clock is stopped here: they
    let work outside the event loop finish too, also on a busy computer.
    """
    if seconds:
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=seconds))
    for _ in range(100):
        await hass.async_add_executor_job(time.sleep, 0.001)


async def test_feelings_light_waits_while_she_thinks(hass: HomeAssistant, lamps: dict[str, Lamp], hass_client) -> None:
    """The thinking light puts the lamp back as it was, so the new color comes after that."""
    await _display(hass, await hass_client(), "kitchen-tab", "Kitchen tablet", "Kitchen")
    await hass.async_block_till_done()
    [kitchen] = hass.states.async_entity_ids("assist_satellite")
    await automate(hass, "feelings_light.yaml", {"lamps": ["light.on"]})
    hass.states.async_set(kitchen, "processing")
    await hass.services.async_call("select", "select_option", {"entity_id": "select.lena_mood", "option": "Grumpy"})
    await settle(hass)
    assert lamps["on"].told == []
    hass.states.async_set(kitchen, "responding")
    await settle(hass)
    assert lamps["on"].told == []
    await settle(hass, 5)
    assert lamps["on"].told == [(RED, 60)]


async def test_thinking_light_pulses_and_goes_back(hass: HomeAssistant, lamps: dict[str, Lamp]) -> None:
    assert await async_setup_component(hass, "scene", {})
    hass.states.async_set("assist_satellite.kitchen", "idle")
    await automate(hass, "thinking_light.yaml", {"satellite": "assist_satellite.kitchen", "light": "light.on"})
    hass.states.async_set("assist_satellite.kitchen", "processing")
    await settle(hass)
    assert lamps["on"].told[-1][1] == 45
    await settle(hass, 2)
    assert lamps["on"].told[-1][1] == 10
    hass.states.async_set("assist_satellite.kitchen", "responding")
    await settle(hass, 2)
    assert (lamps["on"].hs_color, lamps["on"].brightness) == ((120, 50), 200)
