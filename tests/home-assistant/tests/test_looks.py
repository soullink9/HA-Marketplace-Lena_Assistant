"""What she knows of her own looks (looks.py): nothing while her figure is off, and what's really shown while it's on."""

from pathlib import Path
from typing import Any

from homeassistant.core import Context, HomeAssistant
from homeassistant.helpers import llm
import pytest

from custom_components.lena import figure, looks, wardrobe
from custom_components.lena.whereabouts import Said

from .test_figure import BARE, hang, model
from .test_lena import _display, setup

HEADING = "## What you look like"


@pytest.fixture
def shipped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A small model in the place of the one that comes with Lena, with two outfits; she wears the first of them."""
    path = tmp_path / "shipped" / "lena.glb"
    path.parent.mkdir()
    path.write_bytes(model(BARE))
    monkeypatch.setattr(figure, "SHIPPED", path)
    hang(path, "christmas", model(b"red"))
    hang(path, "fairy-dress", model(b"petals"))
    monkeypatch.setattr(wardrobe, "choose", lambda *args, **kwargs: ["christmas", "fairy-dress"])
    return path


class Home:
    """Two displays in two rooms, and what she's told when somebody talks to her."""

    def __init__(self, hass: HomeAssistant, client: Any, core: Any) -> None:
        self.hass, self.client, self.core = hass, client, core
        self.kitchen = self.office = ""

    async def told(self, device_id: str | None) -> str:
        """The part of her prompt on her looks, or ""."""
        asking = llm.LLMContext(
            platform="test", context=Context(), language="en", assistant="conversation", device_id=device_id
        )
        prompt = (await llm.async_get_api(self.hass, "lena", asking)).api_prompt
        return next((part for part in prompt.split("\n\n") if part.startswith(HEADING)), "")

    async def sync(self, display_id: str, says: Any) -> None:
        """A display syncs, and asks how she is, as the app does every minute."""
        body = {"id": display_id, "countdowns": [], "wall": True, "figure": says}
        assert (await self.client.post("/api/lena/display/sync", json=body)).status == 200
        assert (await self.client.get("/api/lena/context")).status == 200

    def is_on(self, device_id: str, *, shows: bool = True) -> None:
        """She belongs on this display."""
        where = self.core.whereabouts
        where._hear(device_id, Said("run", 1, "tablet", shows=shows, has=True, busy=False))
        where.to = device_id


@pytest.fixture
async def home(hass: HomeAssistant, hass_client: Any, shipped: Path) -> Home:
    """Lena, with a display in the kitchen and one in the office."""
    entry = await setup(hass)
    client = await hass_client()
    it = Home(hass, client, entry.runtime_data)
    it.kitchen = await _display(hass, client, "kitchen-tab", "Kitchen tablet", "Kitchen")
    it.office = await _display(hass, client, "office-tab", "Office tablet", "Office")
    return it


async def test_off(home: Home) -> None:
    """While no display has her switched on nothing is said, so she has no body, whatever there is to show."""
    await home.sync("kitchen-tab", None)
    assert home.core.looks.shown is not None
    assert await home.told(home.kitchen) == ""
    await home.sync("kitchen-tab", {"wings": True, "stays": False})
    assert await home.told(home.kitchen)
    await home.sync("kitchen-tab", None)  # switched off again
    assert await home.told(home.kitchen) == ""


async def test_where_they_can_see_her(home: Home) -> None:
    """She knows what she looks like wherever she's talked to, and whether they can see her there."""
    await home.sync("kitchen-tab", {"wings": True, "stays": False})
    home.is_on(home.kitchen)
    here = await home.told(home.kitchen)
    assert "lavender hair" in here
    assert "your Christmas dress" in here and "it's Christmas" in here
    assert looks.WINGS in here
    assert "They can see you on the display they're talking to you on." in here
    elsewhere = await home.told(home.office)
    assert "on the display in the Kitchen" in elsewhere and "your Christmas dress" in elsewhere
    assert "on the display in the Kitchen" in await home.told(None)
    other = await _display(home.hass, home.client, "speaker", "Kitchen speaker", "Kitchen")
    assert "on the display in the room they're talking to you in" in await home.told(other)
    home.is_on(home.office, shows=False)
    assert "out of sight" in await home.told(home.office)


async def test_wings(home: Home) -> None:
    """With them or without, as on the display she's on; nothing about them while that isn't known."""
    await home.sync("kitchen-tab", {"wings": False, "stays": False})
    await home.sync("office-tab", {"wings": True, "stays": False})
    home.is_on(home.kitchen)
    assert looks.NO_WINGS in await home.told(home.kitchen)
    assert looks.NO_WINGS in await home.told(home.office)  # she's in the kitchen
    home.is_on(home.office)
    assert looks.WINGS in await home.told(home.kitchen)
    home.core.looks.displays.clear()  # Home Assistant has just started, and a phone hasn't reported yet
    told = await home.told(home.office)
    assert "your Christmas dress" in told and "wings" not in told


async def test_a_second_one(home: Home) -> None:
    """A display that always has one of her says so only here: whereabouts.py never hears of it."""
    await home.sync("office-tab", {"wings": False, "stays": True})
    assert not home.core.whereabouts.screens
    told = await home.told(home.office)
    assert "They can see you on the display they're talking to you on." in told and looks.NO_WINGS in told


async def test_hide_and_seek(home: Home) -> None:
    """While she's hiding, nothing says where she is."""
    await home.sync("kitchen-tab", {"wings": True, "stays": False})
    home.is_on(home.kitchen)
    home.core.whereabouts.hide(home.kitchen)
    for device in (home.kitchen, home.office):
        told = await home.told(device)
        assert "lavender hair" in told
        assert "Kitchen" not in told and "see you" not in told and "out of sight" not in told


async def test_looks_of_the_households_own(home: Home, shipped: Path) -> None:
    """What didn't come with Lena isn't made up: an outfit is known by its name, a model not at all."""
    await home.sync("kitchen-tab", {"wings": True, "stays": False})
    home.is_on(home.kitchen)
    own = Path(home.hass.config.path("lena", figure.NAME))
    own.parent.mkdir(exist_ok=True)
    hang(own, "christmas", model(b"our own"))
    await home.sync("kitchen-tab", {"wings": True, "stays": False})
    told = await home.told(home.kitchen)
    assert "lavender hair" in told and 'called "christmas"' in told and "holly" not in told
    own.write_bytes(model(b"somebody else"))
    await home.sync("kitchen-tab", {"wings": True, "stays": False})
    told = await home.told(home.kitchen)
    assert "don't know them in detail" in told
    assert "lavender" not in told and "wearing" not in told and "fairy" not in told
    own.unlink()
    shipped.unlink()
    await home.sync("kitchen-tab", {"wings": True, "stays": False})
    assert await home.told(home.kitchen) == ""  # there's no model any more


def test_words_for_every_outfit() -> None:
    """Every outfit that comes with Lena, and every one she'd choose, is described."""
    there = {path.stem for path in (Path(looks.__file__).parent / figure.OUTFITS).glob("*.glb")}
    assert there == set(looks.CLOTHES)
