"""Fixtures every Lena test uses. Home Assistant's harness (pytest-homeassistant) loads itself and enables
custom integrations by default.
"""

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
import pytest

from custom_components.lena import brain


@pytest.fixture(autouse=True)
async def home_assistant_core(hass: HomeAssistant) -> None:
    """Home Assistant's own core integration, always there in a real install: the Assist satellite and
    conversation integrations Lena loads need it (for which entities are exposed to Assist).
    """
    assert await async_setup_component(hass, "homeassistant", {})


@pytest.fixture(autouse=True)
def nothing_left_to_chance(monkeypatch: pytest.MonkeyPatch) -> None:
    """She always reacts when the weather turns, and a mood always moves on once it can."""
    monkeypatch.setattr(brain, "WEATHER_CHANCE", 100)
    monkeypatch.setattr(brain, "MOOD_CHANGE_CHANCE", 100)


@pytest.fixture
def hass_config_dir(hass_tmp_config_dir: str) -> str:
    """A writable configuration folder of its own for each test: Lena's dependencies (text-to-speech's cache)
    write there.
    """
    return hass_tmp_config_dir
