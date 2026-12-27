"""Why she said nothing: she had something to say, something moved in a display's room, and she kept it to herself.

Without this nobody could tell whether she saw the dog, couldn't look, or never noticed anyone. Each time is a line in
Home Assistant's Activity (logbook.py), on the whole page and on the display's own: "Lena said nothing in the Kitchen:
she saw the dog, but no person (the look took 2 seconds). The morning message waits." The last few are on the Lena Spoke
first sensor too.

A dog walks past more often than anybody wants to read about. So the same reason in the same room is one line for
AGAIN_MINUTES, and the sensor counts how often it was. Only words are kept, never the picture.
"""

from datetime import timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util

from .const import EVENT_KEPT_QUIET
from .seeing import DARK, NOBODY, PERSON, PET, Sight

if TYPE_CHECKING:
    from .core import LenaCore

KEPT = 10  # the last ones, on the sensor
AGAIN_MINUTES = 30

UNSAID = {"morning": "The morning message"}  # what she kept, by Plan.kind; anything else is "What she had to say"


def _took(sight: Sight) -> str:
    """How long her looks took: "the look took 2 seconds"."""
    seconds = round(sight.seconds)
    long = "less than a second" if seconds < 1 else f"{seconds} second{'s' if seconds != 1 else ''}"
    if sight.looks == 1:
        return f"the look took {long}"
    return f"{sight.looks} looks, {'about ' if seconds else ''}{long} each"


def saw(sight: Sight, pet: str) -> str:
    """What she saw, with [pet] as what to call the pet, and how long looking took."""
    what = {
        PERSON: "she saw a person",
        PET: f"she saw {pet}, but no person",
        NOBODY: "she saw nobody",
        DARK: "it was too dark or blurry to see who was there",
        None: "she couldn't look who was there",
    }[sight.what]
    if sight.what and sight.problem:
        what += ", then couldn't look again"
    looked = f" ({_took(sight)})" if sight.looks else ""
    return f"{what}{looked}" + (f". {sight.problem}" if sight.problem else "")


@callback
def note(
    core: LenaCore,
    device: dr.BaseDeviceEntry,
    kind: str,
    why: str,
    sight: Sight | None = None,
    then: str = "waits",
) -> None:
    """Notes that she kept something of [kind] (Plan.kind) to herself on [device]: [why], what she'd seen when she
    looked, and what becomes of it [then]. "Lena said nothing in the Kitchen: [why]. The morning message [then]."
    """
    now = dt_util.now()
    display = device.name_by_user or device.name or ""
    room = core.area_of(device.id)[1]
    words = f"{why}. {UNSAID.get(kind, 'What she had to say')} {then}."
    # The same reason is the same line, whatever the look took this time.
    reason = f"{sight.what}|{sight.problem}" if sight else why
    entry: dict[str, Any] = {
        "at": now.isoformat(),
        "room": room or display,
        "display": display,
        "kind": kind,
        "why": words,
        "reason": reason,
        "times": 1,
    }
    if sight and sight.looks:
        entry |= {"looks": sight.looks, "seconds": round(sight.seconds, 1)}
    before = core.presence["kept_quiet"]
    same = next((e for e in before if all(e.get(k) == entry[k] for k in ("room", "kind", "reason"))), None)
    since = dt_util.parse_datetime(str(same.get("since") or same.get("at"))) if same else None
    again = since is not None and now - since < timedelta(minutes=AGAIN_MINUTES)
    if same and since and again:
        entry |= {"times": int(same.get("times") or 1) + 1, "since": since.isoformat()}
        before = [e for e in before if e is not same]
    core.presence["kept_quiet"] = [entry, *before][:KEPT]
    core.presence_changed()
    if again:
        return
    where = f"in the {room}" if room else f"on {display}"
    core.hass.bus.async_fire(EVENT_KEPT_QUIET, {"message": f"said nothing {where}: {words}", "device_id": device.id})


def recent(core: LenaCore) -> list[dict[str, Any]]:
    """The last few, newest first, for the Lena Spoke first sensor."""
    return [{k: v for k, v in entry.items() if k != "reason"} for entry in core.presence["kept_quiet"]]
