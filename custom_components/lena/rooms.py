"""One display does the talking in each room.

A kitchen can have two tablets, or a tablet and a TV. What's for the room rather than for one of them (what she says
first, an announcement, an alarm or a reminder for "the kitchen") would come out of both, a few seconds apart, so one of
them takes it: a tablet before a TV, then the one someone touched or talked to last. A display that's off, or isn't
showing Lena, is passed over, and one that turns out not to take what it was sent within a few seconds has it passed on
to the next. After she has spoken first on one of them, the others keep quiet for half an hour too (briefing.py).

What someone asks a display itself (a timer, an alarm for no room in particular) stays on that display, and an
emergency is said on every one of them.

Only wall displays count here: a phone is with someone, not in a room.
"""

import time
from typing import TYPE_CHECKING, Any

from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr

from .displays import displays
from .hub import Command, Reported

if TYPE_CHECKING:
    from .core import LenaCore  # core.py loads this module (through briefing.py)

# A wall display syncs every 3 seconds while it can do what it's asked (hub.py): not heard from for this long, it's
# off, showing another app, or on a screen of Lena's that has to finish first.
ON_SECONDS = 20
# How long a display has to take something before the room's next one gets it.
PASS_ON_SECONDS = 10


@callback
def together(core: LenaCore, device: dr.BaseDeviceEntry) -> list[dr.BaseDeviceEntry]:
    """The wall displays in the same room as [device], and [device] itself, whatever it is."""
    if device.area_id is None or not core.hub.shared(device.id):
        return [device]
    return [
        d
        for d in displays(core.hass, core.entry.entry_id)
        if d.id == device.id or (d.area_id == device.area_id and core.hub.shared(d.id))
    ]


@callback
def is_on(core: LenaCore, device: dr.BaseDeviceEntry) -> bool:
    """Whether a wall display was just heard from, so it would do at once what it's asked."""
    reported = core.hub.reported.get(device.id)
    return reported is not None and reported.seen >= time.time() - ON_SECONDS


@callback
def in_turn(core: LenaCore, devices: list[dr.BaseDeviceEntry]) -> list[dr.BaseDeviceEntry]:
    """Displays of one room in the order they do the talking: the ones that are on, a tablet before a TV, then the one
    used last.
    """

    def turn(device: dr.BaseDeviceEntry) -> tuple[bool, bool, float]:
        reported = core.hub.reported.get(device.id) or Reported()
        return (not is_on(core, device), reported.tv, -reported.used)

    return sorted(devices, key=turn)


@callback
def one_each(core: LenaCore, devices: list[dr.BaseDeviceEntry]) -> list[list[dr.BaseDeviceEntry]]:
    """[devices] by room: the wall displays of a room together, in the order they do the talking; a phone, and a
    display in no room, by itself.
    """
    rooms: dict[str, list[dr.BaseDeviceEntry]] = {}
    for device in devices:
        shared = device.area_id is not None and core.hub.shared(device.id)
        rooms.setdefault(f"area {device.area_id}" if shared else device.id, []).append(device)
    return [in_turn(core, there) for there in rooms.values()]


@callback
def send(
    core: LenaCore, devices: list[dr.BaseDeviceEntry], kind: str, data: dict[str, Any]
) -> list[dr.BaseDeviceEntry]:
    """Queues a command once for each room in [devices], and returns the displays that got it. One that doesn't take it
    within PASS_ON_SECONDS has it passed on to another in its room that's on.
    """
    chosen = []
    for first, *others in one_each(core, devices):
        (command,) = core.hub.send([first], kind, data)
        if others:
            _pass_on_later(core, command, others)
        chosen.append(first)
    return chosen


@callback
def _pass_on_later(core: LenaCore, command: Command, others: list[dr.BaseDeviceEntry]) -> None:
    """Looks once more after PASS_ON_SECONDS. With no other display on by then, it stays where it is."""

    @callback
    def look() -> None:
        if command.collected.is_set():
            return
        first, *rest = in_turn(core, others)
        if not is_on(core, first):
            return
        core.hub.withdraw(command)
        (again,) = core.hub.send([first], command.type, command.data)
        if rest:
            _pass_on_later(core, again, rest)

    core.hub.later(PASS_ON_SECONDS, look)
