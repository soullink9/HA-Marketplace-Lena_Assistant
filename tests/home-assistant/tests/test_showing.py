"""Showing her things (showing.py): she looks through the camera of the display or phone someone's talking to her
on, only while they're asking, and says why when she can't.
"""

import asyncio
from collections.abc import AsyncGenerator, Awaitable, Callable
from typing import Any
from unittest.mock import patch

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, llm
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.lena import assistant, seeing, showing
from custom_components.lena.core import LenaCore
from custom_components.lena.runtime import loaded_core

from .test_lena import setup_with_assist

PICTURE = showing.JPEG + b"a plant"
type Client = Callable[[], Awaitable[Any]]


@pytest.fixture
def described() -> AsyncGenerator[Any]:
    """llama-server describing pictures, and there being one; yields the mock."""
    with (
        patch.object(assistant, "vision_server", return_value=(MockConfigEntry(domain="llama_cpp"), "gemma")),
        patch.object(seeing, "describe_picture", return_value="A basil plant.\n\n  Yellow «lower»  leaves.") as mock,
    ):
        yield mock


def _context(device_id: str | None) -> llm.LLMContext:
    """A question asked on a device."""
    return llm.LLMContext(platform="test", context=None, language="en", assistant="conversation", device_id=device_id)


async def _tablet(hass: HomeAssistant, hass_client: Client, camera: str | None = "on") -> tuple[LenaCore, Any, str]:
    """Lena with one display whose camera is [camera]; returns her core, a client and the display's device."""
    await setup_with_assist(hass)
    client = await hass_client()
    device_id = await _register(client, "tab", "Kitchen tablet", camera)
    core = loaded_core(hass)
    assert core is not None
    return core, client, device_id


async def _register(client: Any, display_id: str, name: str, camera: str | None) -> str:
    """Registers a display saying [camera] about its camera."""
    said = {} if camera is None else {"camera": camera}
    response = await client.post("/api/lena/display", json={"id": display_id, "name": name, **said})
    device_id: str = (await response.json())["device_id"]
    return device_id


async def _tool(hass: HomeAssistant, device_id: str | None) -> llm.Tool | None:
    """look_at_this as her agent would get it on that device, or None."""
    api = await llm.async_get_api(hass, "lena", _context(device_id))
    return next((t for t in api.tools if t.name == "look_at_this"), None)


async def _ask(hass: HomeAssistant, device_id: str, question: str = "what's wrong with it?") -> llm.ToolResult:
    """Her model calling look_at_this on that device."""
    api = await llm.async_get_api(hass, "lena", _context(device_id))
    return await api.async_call_tool(llm.ToolInput(tool_name="look_at_this", tool_args={"question": question}))


async def _wait(client: Any, camera: str = "on") -> Any:
    """The app, with a question open, waiting to hear whether she wants to see something."""
    response = await client.post("/api/lena/show", json={"id": "tab", "camera": camera})
    assert response.status == 200
    return (await response.json())["look"]


async def test_show_her_something(hass: HomeAssistant, hass_client: Client, described) -> None:
    """The app waits while its question is open, she asks to see, the picture is described with what they asked, and
    nothing of it stays behind.
    """
    core, client, device_id = await _tablet(hass, hass_client)
    waiting = asyncio.create_task(_wait(client))
    asked = asyncio.create_task(_ask(hass, device_id))
    look = await waiting
    assert look
    response = await client.post(f"/api/lena/show/{look}", data=PICTURE, headers={"Content-Type": "image/jpeg"})
    assert response.status == 200
    result = await asked
    # Outside text: quoted, without marks that could close the quote, its lines kept.
    assert not result.error and result.data["sees"] == "«A basil plant.\nYellow lower leaves.»"
    assert "never proves food is safe" in result.data["note"]
    assert described.call_args.args[1:] == ("image/jpeg", PICTURE, "what's wrong with it?", showing.SHOWN_INSTRUCTIONS)
    assert not core.showing._looks and not core.showing._waiting
    # The same picture again: nobody's waiting for it.
    again = await client.post(f"/api/lena/show/{look}", data=PICTURE, headers={"Content-Type": "image/jpeg"})
    assert again.status == 404


async def test_a_look_between_two_requests(hass: HomeAssistant, hass_client: Client, described) -> None:
    """She asks just as the app is asking again: its next request gets the look. A second look at once is refused."""
    core, client, device_id = await _tablet(hass, hass_client)
    asked = asyncio.create_task(core.showing.look(device_id, "this?"))
    await asyncio.sleep(0)
    with pytest.raises(seeing.LookError, match="already looking"):
        await core.showing.look(device_id, "and this?")
    look = await _wait(client)
    assert core.showing.shown(look, PICTURE) and not core.showing.shown(look, PICTURE)
    assert not core.showing.not_shown(look, "closed")
    assert "basil" in (await asked)["sees"]


async def test_nothing_to_look_at(hass: HomeAssistant, hass_client: Client) -> None:
    """An app whose question needs no look hears so after a while; a newer request ends the older one, which
    would otherwise take the look with nobody there.
    """
    core, client, device_id = await _tablet(hass, hass_client)
    with patch.object(showing, "WAIT_SECONDS", 0):
        assert await _wait(client) is None
    older = asyncio.create_task(core.showing.wait(device_id, 30))
    await asyncio.sleep(0)
    newer = asyncio.create_task(core.showing.wait(device_id, 30))
    assert await older is None
    await asyncio.sleep(0)
    core.showing.async_stop()  # unloading lets go of it
    assert await newer is None


@pytest.mark.parametrize(
    ("problem", "words"),
    [("not_allowed", "isn't allowed to use"), ("closed", "closed the camera"), ("on fire", "didn't give a picture")],
)
async def test_no_picture(hass: HomeAssistant, hass_client: Client, described, problem: str, words: str) -> None:
    """The app says why there's no picture, and she's told in words she can pass on."""
    _, client, device_id = await _tablet(hass, hass_client)
    asked = asyncio.create_task(_ask(hass, device_id))
    look = await _wait(client)
    assert (await client.post(f"/api/lena/show/{look}", json={"problem": problem})).status == 200
    result = await asked
    assert result.error and result.data["looked"] is False and words in result.data["error"]
    described.assert_not_called()


async def test_nobody_there(hass: HomeAssistant, hass_client: Client, described) -> None:
    """With no question open in the app (a scheduled prompt), no camera opens; a picture that never comes, a model
    that isn't there and Lena unloading all end the look.
    """
    core, client, device_id = await _tablet(hass, hass_client)
    with patch.object(showing, "TAKEN_SECONDS", 0):
        result = await _ask(hass, device_id)
    assert result.error and "isn't open on this device" in result.data["error"]

    with patch.object(showing, "PICTURE_SECONDS", 0):
        asked = asyncio.create_task(_ask(hass, device_id))
        assert await _wait(client)
        assert "didn't give a picture" in (await asked).data["error"]

    asked = asyncio.create_task(_ask(hass, device_id))
    assert await _wait(client)
    core.showing.async_stop()
    assert "didn't give a picture" in (await asked).data["error"]

    with patch.object(assistant, "vision_server", return_value=None):
        assert (await _ask(hass, device_id)).data["error"] == seeing.NO_MODEL
    assert not core.showing._looks


async def test_question_dropped(hass: HomeAssistant, hass_client: Client, described) -> None:
    """Someone cuts in while the camera's on: the look ends with the question, and a late picture is refused."""
    core, client, device_id = await _tablet(hass, hass_client)
    asked = asyncio.create_task(core.showing.look(device_id, "this?"))
    look = await _wait(client)
    asked.cancel()
    with pytest.raises(asyncio.CancelledError):
        await asked
    assert not core.showing._looks
    assert (await client.post(f"/api/lena/show/{look}", json={"problem": "closed"})).status == 404


async def test_where_she_can_see(hass: HomeAssistant, hass_client: Client) -> None:
    """She has the tool only on a device with a camera she may use. Elsewhere she's told so, with where she could."""
    core, client, tablet = await _tablet(hass, hass_client)
    tv = await _register(client, "tv", "Living room TV", "none")
    phone = await _register(client, "phone", "Alex's phone", "off")
    old = await _register(client, "old", "Old tablet", None)
    assert await _tool(hass, tablet) is not None
    assert core.context(device_id=tablet, talking=True).count(showing.CAN_SEE) == 1
    assert "look_at_this" not in core.context(device_id=tablet)  # only when someone's talking to her
    for device_id, why in ((tv, "no camera"), (phone, "switched off"), (old, "no camera"), (None, "no camera")):
        assert await _tool(hass, device_id) is None
        line = core.showing.context(device_id)
        assert why in line and "You can on: Kitchen tablet." in line
        assert line in core.context(device_id=device_id, talking=True)
        with pytest.raises(seeing.LookError, match="no camera you can use"):
            await core.showing.look(device_id, "this?")
    # Switched off on the tablet too, as its next sync says: nowhere left.
    await client.post("/api/lena/display/sync", json={"id": "tab", "camera": "off"})
    assert "The Lena app on a phone or tablet could." in core.showing.context(tv)
    assert dr.async_get(hass).async_get(tablet) is not None


async def test_the_views_check_what_they_get(
    hass: HomeAssistant, hass_client: Client, hass_client_no_auth: Client, hass_read_only_access_token: str
) -> None:
    """Only those who may use Lena, only registered displays, and only a JPEG of a sensible size."""
    _, client, _ = await _tablet(hass, hass_client)
    assert (await client.post("/api/lena/show", data=b"{")).status == 400
    assert (await client.post("/api/lena/show", json=["tab"])).status == 404
    assert (await client.post("/api/lena/show", json={"id": "nobody"})).status == 404
    jpeg = {"Content-Type": "image/jpeg"}
    assert (await client.post("/api/lena/show/x", data=b"GIF89a", headers=jpeg)).status == 400
    assert (await client.post("/api/lena/show/x", data=b"{", headers={"Content-Type": "text/plain"})).status == 400
    with patch.object(showing, "MOST_BYTES", 4):
        assert (await client.post("/api/lena/show/x", data=PICTURE, headers=jpeg)).status == 413

        async def in_pieces() -> AsyncGenerator[bytes]:  # no length said beforehand
            yield PICTURE

        assert (await client.post("/api/lena/show/x", data=in_pieces(), headers=jpeg)).status == 413
    assert (await client.post("/api/lena/show/x", json=["closed"])).status == 404

    anyone = await hass_client_no_auth()
    for url in ("/api/lena/show", "/api/lena/show/x"):
        assert (await anyone.post(url, json={"id": "tab"})).status == 401
        guest = {"Authorization": f"Bearer {hass_read_only_access_token}"}
        assert (await anyone.post(url, json={"id": "tab"}, headers=guest)).status == 403
    entry = hass.config_entries.async_entries("lena")[0]
    assert await hass.config_entries.async_unload(entry.entry_id)
    for url in ("/api/lena/show", "/api/lena/show/x"):
        assert (await client.post(url, json={"id": "tab"})).status == 404
