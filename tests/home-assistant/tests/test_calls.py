"""Calls between rooms (calls.py): who can call whom, that nothing is passed on before someone answers, what each side
may send, and every way a call ends.
"""

import asyncio
from collections.abc import AsyncGenerator, Awaitable, Callable
from datetime import timedelta
import json
from typing import Any
from unittest.mock import patch

from aiohttp import WSMsgType, WSServerHandshakeError
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar, device_registry as dr, llm
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.common import async_fire_time_changed

from custom_components.lena import calls
from custom_components.lena.calls import CHANGE, SOUND, WHOLE
from custom_components.lena.core import LenaCore
from custom_components.lena.runtime import loaded_core

from .test_lena import setup_with_assist

type Client = Callable[..., Awaitable[Any]]
SAID = bytes([SOUND]) + b"hello"


class House:
    """Lena with displays in rooms, and what their apps do."""

    def __init__(self, hass: HomeAssistant, core: LenaCore, client: Any) -> None:
        """No displays yet."""
        self.hass, self.core, self.client = hass, core, client
        self.devices: dict[str, str] = {}

    async def add(self, display: str, room: str | None, wall: bool = True, can: bool = True) -> str:
        """Registers a display, puts it in a room and has it sync once; returns its device id."""
        body = {"id": display, "name": f"{display} tablet", "calls": can}
        device_id: str = (await (await self.client.post("/api/lena/display", json=body)).json())["device_id"]
        if room:
            area = ar.async_get(self.hass).async_get_or_create(room)
            dr.async_get(self.hass).async_update_device(device_id, area_id=area.id)
        self.devices[display] = device_id
        await self.sync(display, wall=wall, calls=can)
        return device_id

    async def sync(self, display: str, **more: Any) -> dict[str, Any]:
        """What a display hears when it syncs."""
        response = await self.client.post("/api/lena/display/sync", json={"id": display, "wall": True, **more})
        assert response.status == 200
        answer: dict[str, Any] = await response.json()
        return answer

    async def ringing(self, display: str) -> dict[str, Any] | None:
        """The call ringing on a display, as it hears from a screen that only asks for that."""
        call: dict[str, Any] | None = (await self.sync(display, only="emergency"))["call"]
        return call

    async def post(self, display: str, **more: Any) -> tuple[int, dict[str, Any]]:
        """The app's menu: listing, calling or declining."""
        response = await self.client.post("/api/lena/call", json={"id": display, **more})
        return response.status, await response.json()

    async def connect(self, call: str, display: str, key: str | None = None) -> Any:
        """A display's side of a call."""
        headers = {"X-Lena-Display": display} | ({"X-Lena-Key": key} if key else {})
        return await self.client.ws_connect(f"/api/lena/call/{call}", headers=headers)

    async def talking(self, video: bool = False) -> tuple[str, Any, Any, str, str]:
        """The kitchen calling the office, answered: the call, both sides and their keys."""
        call = (await self.post("kitchen", to="Office", video=video))[1]["call"]
        kitchen = await self.connect(call, "kitchen")
        assert (await kitchen.receive_json())["type"] == "ringing"
        office = await self.connect(call, "office")
        ours, theirs = await kitchen.receive_json(), await office.receive_json()
        assert ours["type"] == theirs["type"] == "talking"
        assert (ours["place"], theirs["place"]) == ("Office", "Kitchen")
        return call, kitchen, office, ours["key"], theirs["key"]


@pytest.fixture
async def house(hass: HomeAssistant, hass_client: Client) -> AsyncGenerator[House]:
    """A kitchen and an office, each with a display. Neither is a bedroom, so the time of day doesn't matter."""
    await setup_with_assist(hass)
    core = loaded_core(hass)
    assert core is not None
    found = House(hass, core, await hass_client())
    await found.add("kitchen", "Kitchen")
    await found.add("office", "Office")
    yield found
    core.calls.end_all("lost")
    await hass.async_block_till_done()


async def over(side: Any) -> str:
    """Why a side hears that the call is over, before its connection closes."""
    while True:
        message = await side.receive(timeout=5)
        assert message.type is WSMsgType.TEXT, message
        said = json.loads(message.data)
        if said["type"] == "over":
            assert (await side.receive(timeout=5)).type in (WSMsgType.CLOSE, WSMsgType.CLOSED)
            why: str = said["why"]
            return why


async def _pass(house: House, seconds: float) -> None:
    """Time goes by for the timers."""
    async_fire_time_changed(house.hass, dt_util.utcnow() + timedelta(seconds=seconds))
    await house.hass.async_block_till_done()


async def _ask(house: House, display: str, **args: Any) -> llm.ToolResult:
    """Her model calling call_room on a display."""
    api = await llm.async_get_api(house.hass, "lena", _context(house.devices[display]))
    return await api.async_call_tool(llm.ToolInput(tool_name="call_room", tool_args=args))


def _context(device_id: str | None) -> llm.LLMContext:
    """A question asked on a device."""
    return llm.LLMContext(platform="test", context=None, language="en", assistant="conversation", device_id=device_id)


async def _offered(house: House, device_id: str | None) -> bool:
    """Whether her agent gets call_room for a question asked there."""
    api = await llm.async_get_api(house.hass, "lena", _context(device_id))
    return any(t.name == "call_room" for t in api.tools)


async def test_asking_her_for_a_call(house: House) -> None:
    """She's asked, their display opens the call, it rings there, they answer, talk and hang up."""
    result = await _ask(house, "kitchen", room="Office")
    assert not result.error and result.data["calling"] == "Office"
    assert await house.ringing("office") is None  # not before the kitchen's call screen is up
    (command,) = (await house.sync("kitchen", calls=True))["commands"]
    assert command["type"] == "call" and command["place"] == "Office" and command["video"] is False

    kitchen = await house.connect(command["call"], "kitchen")
    hello = await kitchen.receive_json()
    assert hello["type"] == "ringing" and hello["place"] == "Office"
    ringing = await house.ringing("office")
    assert ringing == {"id": command["call"], "title": "The Kitchen is calling", "video": False, "softly": False}
    assert await house.ringing("kitchen") is None

    await kitchen.send_bytes(SAID)  # nobody has answered: it goes nowhere
    office = await house.connect(command["call"], "office")
    assert (await office.receive_json())["type"] == "talking"
    assert (await kitchen.receive_json())["type"] == "talking"
    assert await house.ringing("office") is None
    await office.send_bytes(SAID + b" there")
    assert await kitchen.receive_bytes() == SAID + b" there"
    await kitchen.send_bytes(SAID)
    assert await office.receive_bytes() == SAID
    await office.send_json({"type": "hang_up"})
    assert await over(kitchen) == await over(office) == "hung_up"
    assert not house.core.calls.calls


async def test_who_can_be_called(house: House) -> None:
    """Not a phone, not a display with calls switched off, not the same room; one in no room goes by its name."""
    await house.add("phone", None, wall=False)
    await house.add("hall", "Hall", can=False)
    await house.add("counter", "Kitchen")
    await house.add("loose", None)
    assert (await house.post("kitchen"))[1] == {
        "places": [{"name": "Office", "state": ""}, {"name": "loose tablet", "state": ""}]
    }
    # A phone can call every room, by name when someone's signed in; it's not in one.
    assert [p["name"] for p in (await house.post("phone"))[1]["places"]] == ["Kitchen", "Office", "loose tablet"]
    house.hass.states.async_set("person.alex", "home", {"friendly_name": "Alex", "user_id": "someone"})
    with patch.object(house.core, "person_for", return_value="Alex"):
        call = (await house.post("phone", to="Kitchen", video=True))[1]["call"]
    await house.connect(call, "phone")
    for display in ("kitchen", "counter"):  # the whole room rings
        ringing = await house.ringing(display)
        assert ringing is not None and ringing["title"] == "Alex is calling" and ringing["video"] is True

    assert await _offered(house, house.devices["kitchen"])
    assert not await _offered(house, house.devices["hall"])  # switched off there
    assert not await _offered(house, None)  # an automation, or Assist in a browser
    status, why = await house.post("hall", to="Office")
    assert status == 409 and "can't make a call" in why["message"]
    status, why = await house.post("kitchen", to="Cellar")
    assert status == 409 and "no display to call in the Cellar" in why["message"]


def test_the_room() -> None:
    """Rooms named after someone take no "the"."""
    assert [calls.with_the(r) for r in ("Kitchen", "Mia's room", "The den")] == ["the Kitchen", "Mia's room", "The den"]


async def test_one_answers_for_the_room(house: House) -> None:
    """The first display to answer has the call: the other stops ringing and can't join, nor can any other display."""
    await house.add("desk", "Office")
    call = (await house.post("kitchen", to="Office"))[1]["call"]
    with pytest.raises(WSServerHandshakeError):  # it doesn't ring yet
        await house.connect(call, "office")
    kitchen = await house.connect(call, "kitchen")
    await kitchen.receive_json()
    await house.add("hall", "Hall")
    with pytest.raises(WSServerHandshakeError):  # it isn't called
        await house.connect(call, "hall")
    answers = await asyncio.gather(*(house.connect(call, d) for d in ("office", "desk")), return_exceptions=True)
    assert sorted(isinstance(a, WSServerHandshakeError) for a in answers) == [False, True]
    assert await house.ringing("desk") is None and await house.ringing("office") is None
    for display, key in (("desk", None), ("office", None), ("office", "guess"), ("kitchen", None), ("nobody", None)):
        with pytest.raises(WSServerHandshakeError):
            await house.connect(call, display, key)


async def test_declined_and_no_answer(house: House) -> None:
    """Someone declines, nobody answers, whoever calls gives up, or their call screen never opens."""
    call = (await house.post("kitchen", to="Office"))[1]["call"]
    kitchen = await house.connect(call, "kitchen")
    await house.post("kitchen", decline=call)  # not theirs to decline
    assert await house.ringing("office")
    await house.post("office", decline=call)
    assert await over(kitchen) == "declined"

    call = (await house.post("kitchen", to="Office"))[1]["call"]
    kitchen = await house.connect(call, "kitchen")
    await kitchen.receive_json()
    await _pass(house, calls.RING_SECONDS + 1)
    assert await over(kitchen) == "no_answer"

    call = (await house.post("kitchen", to="Office"))[1]["call"]
    kitchen = await house.connect(call, "kitchen")
    await kitchen.receive_json()
    await kitchen.close()
    await house.hass.async_block_till_done()
    assert await house.ringing("office") is None

    await house.post("kitchen", to="Office")
    await _pass(house, calls.CALL_SECONDS + 1)
    assert not house.core.calls.calls


async def test_a_quiet_room(house: House) -> None:
    """Do not disturb: it isn't rung unless they say so after hearing it, then softly. Her model can't skip that."""
    house.core.presence["do_not_disturb"] = True
    assert (await house.post("kitchen"))[1]["places"] == [{"name": "Office", "state": "quiet"}]
    status, why = await house.post("kitchen", to="Office")
    assert status == 409 and why["quiet"] is True
    for anyway in (True, False):
        result = await _ask(house, "kitchen", room="Office", anyway=anyway)
        assert result.error and "should be quiet" in result.data["error"]
    result = await _ask(house, "kitchen", room="Office", anyway=True)
    assert not result.error
    (command,) = (await house.sync("kitchen", calls=True))["commands"]
    await house.connect(command["call"], "kitchen")
    ringing = await house.ringing("office")
    assert ringing is not None and ringing["softly"] is True


async def test_away_and_busy(house: House) -> None:
    """A display that hasn't asked for a while wouldn't ring; one in a call is busy, and its room isn't empty."""
    await house.add("hall", "Hall")
    await house.talking()
    assert (await house.post("hall"))[1]["places"] == [
        {"name": "Kitchen", "state": "busy"},
        {"name": "Office", "state": "busy"},
    ]
    status, why = await house.post("hall", to="Office")
    assert status == 409 and "another call" in why["message"]
    status, why = await house.post("kitchen", to="Hall")
    assert status == 409 and "already in a call" in why["message"]
    device = dr.async_get(house.hass).async_get(house.devices["office"])
    assert device is not None and device.area_id is not None
    assert house.core.briefings._busy(house.core, device)
    assert await house.core.seeing.looks_occupied(device.area_id)
    assert not house.core.calls.talking_in(None)
    house.core.calls._heard[house.devices["hall"]] -= calls.REACH_SECONDS + 1
    assert {"name": "Hall", "state": "away"} in (await house.post("office"))[1]["places"]
    status, why = await house.post("hall", to="Hall")
    assert status == 409
    house.core.calls.end_all("lost")
    status, why = await house.post("office", to="Hall")
    assert status == 409 and "wouldn't ring" in why["message"]


async def test_microphone_and_camera(house: House) -> None:
    """A side with its microphone or camera off sends none of it, whatever its app does; the other side is told, and
    pictures begin with a whole one.
    """
    _, kitchen, office, _, _ = await house.talking(video=True)
    await kitchen.send_bytes(bytes([WHOLE]) + b"picture")  # its camera isn't on
    await kitchen.send_json({"type": "camera", "on": True, "width": 640, "height": 480, "turn": 90, "extra": "x"})
    assert await office.receive_json() == {"type": "camera", "camera": {"width": 640, "height": 480, "turn": 90}}
    for _ in range(3):
        await kitchen.send_bytes(bytes([CHANGE]) + b"change")  # nothing to change yet
    assert await kitchen.receive_json() == {"type": "whole_picture"}  # asked for once, not for each
    await kitchen.send_bytes(bytes([WHOLE]) + b"picture")
    await kitchen.send_bytes(bytes([CHANGE]) + b"change")
    assert await office.receive_bytes() == bytes([WHOLE]) + b"picture"
    assert await office.receive_bytes() == bytes([CHANGE]) + b"change"
    await office.send_json({"type": "got", "bytes": 15})
    await office.send_json({"type": "whole_picture"})
    assert await kitchen.receive_json() == {"type": "whole_picture"}
    await office.send_json({"type": "microphone", "on": True})
    assert await kitchen.receive_json() == {"type": "microphone", "on": True}

    await kitchen.send_json({"type": "microphone", "on": False})
    assert await office.receive_json() == {"type": "microphone", "on": False}
    await kitchen.send_bytes(SAID)
    await kitchen.send_bytes(bytes([99]) + b"no such thing")
    await kitchen.send_bytes(b"")
    await kitchen.send_str("not JSON")
    await kitchen.send_str("[]")
    await kitchen.send_json({"type": "no such thing"})
    await kitchen.send_json({"type": "camera", "on": True, "width": -1, "height": True, "turn": "up"})
    assert await office.receive_json() == {"type": "camera", "camera": None}
    await kitchen.send_json({"type": "microphone", "on": True})
    assert await office.receive_json() == {"type": "microphone", "on": True}
    await kitchen.send_bytes(SAID)
    assert await office.receive_bytes() == SAID


async def test_losing_the_connection(house: House) -> None:
    """A side that's gone can come back with its key, also while its old connection only looks alive; otherwise the
    call ends.
    """
    call, kitchen, office, key, _ = await house.talking()
    await kitchen.close()
    assert (await office.receive_json())["type"] == "waiting"
    await office.send_bytes(SAID)  # nobody's there to hear it
    kitchen = await house.connect(call, "kitchen", key)
    assert (await kitchen.receive_json())["type"] == (await office.receive_json())["type"] == "talking"
    newer = await house.connect(call, "kitchen", key)
    assert (await newer.receive_json())["type"] == (await office.receive_json())["type"] == "talking"
    await house.hass.async_block_till_done()
    await office.send_bytes(SAID)
    assert await newer.receive_bytes() == SAID
    await newer.close()
    assert (await office.receive_json())["type"] == "waiting"
    await _pass(house, calls.BACK_SECONDS + 1)
    assert await over(office) == "lost"


async def test_an_emergency_ends_it(house: House) -> None:
    """Every display is needed: the call ends, and nobody can start one while she's calling everyone."""
    _, kitchen, office, _, _ = await house.talking()
    house.core.emergency.rehearse("smoke")
    assert await over(kitchen) == await over(office) == "emergency"
    status, why = await house.post("kitchen", to="Office")
    assert status == 409 and "emergency" in why["message"]


async def test_forgotten_and_unloaded(house: House) -> None:
    """A call ends by itself after hours, and when Lena is unloaded; without her there's nothing to call with."""
    _, kitchen, _, _, _ = await house.talking()
    await _pass(house, calls.LONGEST_SECONDS + 1)
    assert await over(kitchen) == "too_long"
    for display in ("kitchen", "office"):
        await house.sync(display, calls=True)
    _, kitchen, _, _, _ = await house.talking()
    house.hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
    assert await over(kitchen) == "lost"
    call, kitchen, _, _, _ = await house.talking()
    assert await house.hass.config_entries.async_unload(house.core.entry.entry_id)
    assert await over(kitchen) == "lost"
    assert (await house.client.post("/api/lena/call", json={"id": "kitchen"})).status == 404
    with pytest.raises(WSServerHandshakeError):
        await house.connect(call, "kitchen")


async def test_who_may_use_it(house: House, hass_client: Client, hass_read_only_access_token: str) -> None:
    """Only the users who may use Lena, only registered displays, and only JSON."""
    assert (await house.client.post("/api/lena/call", data="nonsense")).status == 400
    assert (await house.client.post("/api/lena/call", json=[])).status == 404
    assert (await house.client.post("/api/lena/call", json={"id": "nobody"})).status == 404
    other = await hass_client(hass_read_only_access_token)
    assert (await other.post("/api/lena/call", json={"id": "kitchen"})).status == 403
    assert (await other.get("/api/lena/call/any", headers={"X-Lena-Display": "kitchen"})).status == 403


class Slow:
    """What a display would get."""

    def __init__(self, sent: list[Any]) -> None:
        """Keeps it in [sent]."""
        self.sent = sent

    async def send_bytes(self, message: bytes) -> None:
        """Sound or a picture."""
        self.sent.append(message)

    async def send_str(self, text: str) -> None:
        """What it's told."""
        self.sent.append(json.loads(text))


async def test_a_slow_display() -> None:
    """Too much for a display to take: old sound is dropped, and pictures until the next whole one."""
    outbox = calls.Outbox()
    for n in range(calls.MOST_SOUND + 3):
        assert outbox.pass_on(bytes([SOUND, n]))
    assert outbox.pass_on(bytes([WHOLE, 0]))
    for n in range(1, calls.MOST_PICTURES):
        assert outbox.pass_on(bytes([CHANGE, n]))
    assert not outbox.pass_on(bytes([CHANGE, 99]))  # they've piled up: it needs a whole one to go on from
    assert not outbox.pass_on(bytes([CHANGE, 100]))
    assert outbox.pass_on(bytes([WHOLE, 101]))
    sent: list[Any] = []

    sending = asyncio.create_task(outbox.send(Slow(sent)))  # type: ignore[arg-type]
    await asyncio.sleep(0)
    outbox.tell(type="over")
    outbox.close()
    await asyncio.wait_for(sending, 5)
    assert sent[0] == bytes([SOUND, 3]) and len(sent) == calls.MOST_SOUND + 2
    assert sent[-2:] == [bytes([WHOLE, 101]), {"type": "over"}]

    # Nor are more pictures sent than it says it can take.
    outbox = calls.Outbox()
    sent.clear()
    big = bytes([WHOLE]) + bytes(calls.MOST_FLYING)
    outbox.pass_on(big)
    outbox.pass_on(bytes([CHANGE, 1]))
    outbox.pass_on(SAID)
    sending = asyncio.create_task(outbox.send(Slow(sent)))  # type: ignore[arg-type]
    await asyncio.sleep(0)
    assert sent == [SAID, big]
    outbox.pass_on(SAID)
    await asyncio.sleep(0)
    assert sent == [SAID, big, SAID]
    outbox.got(len(big))
    outbox.tell(type="over")
    await asyncio.sleep(0)
    assert sent[3:] == [{"type": "over"}, bytes([CHANGE, 1])]
    outbox.close()
    await asyncio.wait_for(sending, 5)

    class Gone:
        """A display that left."""

        async def send_str(self, text: str) -> None:
            raise ConnectionResetError("gone")

    gone = calls.Outbox()
    gone.tell(type="ringing")
    await calls._send(gone, Gone())  # type: ignore[arg-type]
