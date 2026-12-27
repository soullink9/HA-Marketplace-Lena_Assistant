"""Her abilities on the displays: timers, alarms, reminders, volume, saying something in another room, and
correcting what she remembers.

Timers are Home Assistant's own (its timer intents, for the display as an Assist satellite); alarms,
reminders and the volume are Lena's, since Home Assistant has none of its own.

Shared by her tools in Assist (llm_api.py) and the lena.* actions for automations (actions.py), so they
behave the same. Each returns a small dict for her to read back, or raises
AbilityError with a sentence she can act on (ask which room, say it differently).

Timers, alarms and reminders ring on the display: one in the room named ("remind the kitchen…", rooms.py), else the
one she was asked through. They're queued in the hub for that display to collect (see hub.py). One that's off can't, so
she says so rather than that it's done; a reminder she sees to herself then (reminders.py).
"""

from datetime import date, datetime, timedelta
import logging
import re
from typing import TYPE_CHECKING, Any

from homeassistant.helpers import device_registry as dr, intent
from homeassistant.util import dt as dt_util

from . import brain, rooms
from .displays import displays
from .hub import KINDS, TargetError

if TYPE_CHECKING:
    from .core import LenaCore  # core.py loads this module (directly or through hub.py)


_LOGGER = logging.getLogger(__name__)

MAX_SECONDS = 24 * 60 * 60
MAX_TEXT = 200
MAX_ALARM_DAYS = 366  # how far ahead an alarm for one day may be
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
NIGHT_ENDS = timedelta(hours=4)  # until then "tomorrow" is the morning that's coming, as in the app (AlarmDays.kt)
VOLUMES = ["voice", "alarms"]  # what set_volume can change


TALK = timedelta(minutes=2)  # how long after somebody's words their display counts as on


class AbilityError(ValueError):
    """Couldn't do it; the message says why, in words she can pass on or act on."""


def _targets(core: LenaCore, device_id: str | list[str] | None, room: str | None) -> list[dr.BaseDeviceEntry]:
    """The displays meant: the room named, else the display given (the one she was asked through)."""
    ids = [device_id] if isinstance(device_id, str) else list(device_id or [])
    try:
        if room and room.strip():
            return core.hub.targets(room=room)
        return core.hub.targets(asking=ids[0] if len(ids) == 1 else None, device_ids=ids if len(ids) > 1 else None)
    except TargetError as error:
        raise AbilityError(str(error)) from error


def _talking(core: LenaCore, device: dr.BaseDeviceEntry) -> bool:
    """Whether somebody is talking to her on this display: it's on, even when the talk keeps it from syncing."""
    last = core.talking_on
    return last is not None and last[0] == device.id and dt_util.utcnow() - last[1] < TALK


def _reachable(core: LenaCore, devices: list[dr.BaseDeviceEntry], undone: str) -> list[dr.BaseDeviceEntry]:
    """The ones of [devices] that take something now. When none does, she's told what that means ([undone]) and where else
    there's a display that's on.
    """
    there = [d for d in devices if _talking(core, d) or core.hub.reachable(d.id)]
    if there:
        return there
    elsewhere = [d for d in displays(core.hass, core.entry.entry_id) if core.hub.shared(d.id) and rooms.is_on(core, d)]
    raise AbilityError(
        f"{undone}: {_names(devices)} is off, or isn't showing Lena. "
        + (f"Displays that are on: {_names(elsewhere)}" if elsewhere else "No other display is on either")
    )


def _send(
    core: LenaCore,
    device_id: str | list[str] | None,
    room: str | None,
    kind: str,
    data: dict[str, Any],
    undone: str | None = None,
) -> list[dr.BaseDeviceEntry]:
    """Has the display given do something, or one of the displays in the room named (rooms.py). Returns which. With
    [undone], only ones that are on, and an error when there's none ([_reachable]).
    """
    devices = _targets(core, device_id, room)
    if undone:
        devices = _reachable(core, devices, undone)
    if room and room.strip():
        return rooms.send(core, devices, kind, data)
    core.hub.send(devices, kind, data)
    return devices


def _around(core: LenaCore, devices: list[dr.BaseDeviceEntry]) -> list[dr.BaseDeviceEntry]:
    """[devices] and the other displays in their rooms: an alarm for the kitchen may be on either of the two there."""
    return list({d.id: d for device in devices for d in rooms.together(core, device)}.values())


def _names(devices: list[dr.BaseDeviceEntry]) -> str:
    """The displays' names, for her answer."""
    return ", ".join(d.name_by_user or d.name or "a Lena display" for d in devices)


def _spoken(seconds: int) -> str:
    """ "5 minutes", "1 hour 30 minutes", "20 seconds"."""
    h, rest = divmod(int(seconds), 3600)
    m, s = divmod(rest, 60)
    parts = [
        f"{h} hour{'s' if h != 1 else ''}" if h else "",
        f"{m} minute{'s' if m != 1 else ''}" if m else "",
        f"{s} second{'s' if s != 1 else ''}" if s and not h else "",
    ]
    return " ".join(p for p in parts if p) or "0 seconds"


def _label(text: str | None) -> str:
    return (text or "").strip()[:MAX_TEXT]


def _timer_name(text: str | None) -> str:
    """ "pasta timer", or "timer" for one without a name. A name may already end in it ("five second timer")."""
    name = re.sub(r"(^|\s+)timer$", "", _label(text), flags=re.IGNORECASE)
    return f"{name} timer" if name else "timer"


async def _timer_intent(core: LenaCore, device: dr.BaseDeviceEntry, intent_type: str, slots: dict[str, Any]) -> str:
    """Runs one of Home Assistant's timer intents for a display, and returns what Home Assistant says."""
    try:
        response = await intent.async_handle(
            core.hass,
            "lena",
            intent_type,
            {k: {"value": v} for k, v in slots.items() if v not in (None, "")},
            language=core.hass.config.language,
            device_id=device.id,
        )
    except intent.IntentHandleError as error:
        raise AbilityError(str(error) or "Home Assistant couldn't do that with its timers") from error
    # Outside a conversation Home Assistant gives the facts (its "speech slots") rather than a sentence;
    # the timers' status is put into words here.
    timers = (response.speech_slots or {}).get("timers")
    if intent_type == "HassTimerStatus" and timers is not None:
        if not timers:
            return "no timers"
        return "; ".join(
            f"{_timer_name(t.get('name'))}, {_spoken(int(t.get('total_seconds_left', 0)))} left"
            + ("" if t.get("is_active", True) else " (paused)")
            for t in timers
        )
    return response.speech.get("plain", {}).get("speech", "") or "Done."


async def set_timer(
    core: LenaCore,
    seconds: int,
    label: str | None = None,
    device_id: str | list[str] | None = None,
    room: str | None = None,
) -> dict[str, Any]:
    """A Home Assistant timer for [seconds] on the display, with an optional name ("pasta")."""
    seconds = int(seconds)
    if not 1 <= seconds <= MAX_SECONDS:
        raise AbilityError("A timer can be from one second to 24 hours")
    devices = _reachable(core, _targets(core, device_id, room), "The timer isn't set")
    if room and room.strip():  # one of the displays there
        devices = [there[0] for there in rooms.one_each(core, devices)]
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    for device in devices:
        await _timer_intent(
            core,
            device,
            "HassStartTimer",
            {"hours": hours or None, "minutes": minutes or None, "seconds": secs or None, "name": _label(label)},
        )
    return {"set": f"{_timer_name(label)} for {_spoken(seconds)}", "on": _names(devices)}


def _clock(text: str) -> tuple[int, int]:
    """ "07:30", "7:30", "19:00" (24-hour), or "7:30 pm" / "7 am"."""
    match = re.fullmatch(r"\s*(\d{1,2})(?::(\d{2}))?\s*([ap]\.?m\.?)?\s*", text.lower())
    if not match:
        raise AbilityError(f"Couldn't read the time {text!r}: give it as HH:MM, like 07:30 or 19:00")
    hour, minute = int(match.group(1)), int(match.group(2) or 0)
    if match.group(3):
        if not 1 <= hour <= 12:
            raise AbilityError(f"{text} isn't a time")
        hour = hour % 12 + (12 if match.group(3).startswith("p") else 0)
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise AbilityError(f"{text} isn't a time")
    return hour, minute


def set_alarm(
    core: LenaCore,
    at: str,
    label: str | None = None,
    device_id: str | list[str] | None = None,
    room: str | None = None,
    day: str | None = None,
    repeat: list[str] | None = None,
) -> dict[str, Any]:
    """An alarm at [at] (a time of day) on the display: the next time the clock shows it, on [day] ("saturday",
    "tomorrow" or a date), or on every weekday in [repeat].
    """
    hour, minute = _clock(at)
    days = _weekdays(repeat)
    if days and day and day.strip():
        raise AbilityError("Give either day, for once, or repeat")
    data: dict[str, Any] = {"hour": hour, "minute": minute, "label": _label(label)}
    if days:
        when = _next(hour, minute, days)
        data["repeat"] = [d + 1 for d in days]  # as the app counts them: 1 for Monday
    elif day and day.strip():
        when = _on_day(day, hour, minute)
        data["date"] = when.date().isoformat()
    else:
        when = _next(hour, minute)
    devices = _send(core, device_id, room, "alarm", data, undone="The alarm isn't set")
    said = f"{_every(days)}, starting {_day(when)}" if days else _day(when)
    return {"set": f"Alarm for {when.strftime('%I:%M %p').lstrip('0')} {said}", "on": _names(devices)}


def _weekdays(names: list[str] | None) -> list[int]:
    """The weekdays named, 0 for Monday, in the week's order. "Every day", "weekdays" and "weekends" are several."""
    several = {"day": range(7), "weekday": range(5), "weekend": range(5, 7)}
    days: set[int] = set()
    for name in names or []:
        plain = name.strip().lower().removeprefix("every ").removesuffix("s")
        if plain in several:
            days.update(several[plain])
        elif plain in WEEKDAYS:
            days.add(WEEKDAYS.index(plain))
        else:
            raise AbilityError(f"{name!r} isn't a day of the week")
    return sorted(days)


def _every(days: list[int]) -> str:
    """ "every day", "every weekday", "every Saturday and Sunday"."""
    if len(days) == 7:
        return "every day"
    if days == [0, 1, 2, 3, 4]:
        return "every weekday"
    names = [WEEKDAYS[d].capitalize() for d in days]
    return "every " + (f"{', '.join(names[:-1])} and {names[-1]}" if len(names) > 1 else names[0])


def _on_day(day: str, hour: int, minute: int) -> datetime:
    """hour:minute on the [day] named: a weekday (the next one), "today", "tomorrow" or a date like 2026-11-08."""
    now = dt_util.now()
    name = day.strip().lower()
    if name in WEEKDAYS:
        return _next(hour, minute, [WEEKDAYS.index(name)])
    if name == "today":
        meant = now.date()
    elif name == "tomorrow":
        meant = (now - NIGHT_ENDS).date() + timedelta(days=1)
    else:
        parsed = dt_util.parse_date(name)
        if parsed is None:
            raise AbilityError(f"Couldn't read the day {day!r}: give a weekday, tomorrow, or a date like 2026-11-08")
        meant = parsed
    when = _at(meant, hour, minute)
    if when <= now:
        raise AbilityError(f"{when.strftime('%I:%M %p').lstrip('0')} on that day has already passed")
    if when - now > timedelta(days=MAX_ALARM_DAYS):
        raise AbilityError("An alarm can be at most a year away")
    return when


def _at(day: date, hour: int, minute: int) -> datetime:
    """hour:minute on [day], in the house's time zone."""
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=dt_util.get_default_time_zone())


def _next(hour: int, minute: int, days: list[int] | None = None) -> datetime:
    """The next time the clock shows hour:minute, in the house's time zone, on one of [days] when they're given."""
    now = dt_util.now()
    coming = (_at(now.date() + timedelta(days=ahead), hour, minute) for ahead in range(8))
    return next(when for when in coming if when > now and (not days or when.weekday() in days))


def _day(when: datetime) -> str:
    """ "today", "tomorrow", "on Saturday", or for a day further away "on Saturday, January 2"."""
    days = (when.date() - dt_util.now().date()).days
    if days <= 1:
        return "today" if days == 0 else "tomorrow"
    return when.strftime("on %A") if days < 7 else f"{when.strftime('on %A, %B')} {when.day}"


def set_reminder(
    core: LenaCore,
    message: str,
    at: str | None = None,
    in_seconds: int | None = None,
    device_id: str | list[str] | None = None,
    room: str | None = None,
    person: str | None = None,
) -> dict[str, Any]:
    """A reminder: [message] said on the display at a time ([at]: "19:00" for the next 7 PM, or a date and
    time like 2026-11-08T07:30) or after [in_seconds]. [person] is who asked for it, when she knows.
    """
    message = _label(message)
    if not message:
        raise AbilityError("Say what to remind them of")
    now = dt_util.now()
    if in_seconds:
        seconds = int(in_seconds)
        if not 1 <= seconds <= 7 * MAX_SECONDS:
            raise AbilityError("A reminder can be from one second to a week away")
        when = now + timedelta(seconds=seconds)
    elif at and at.strip():
        parsed = dt_util.parse_datetime(at.strip())
        if parsed is not None:
            when = parsed if parsed.tzinfo else parsed.replace(tzinfo=dt_util.get_default_time_zone())
            if when <= now:
                raise AbilityError(f"{at} has already passed")
        else:
            when = _next(*_clock(at))
    else:
        raise AbilityError("Say when: a time (at) or how long from now (in_seconds)")
    if when - now > timedelta(days=7):
        raise AbilityError("A reminder can be at most a week away; put it on the calendar instead")
    moment = int(when.timestamp() * 1000)
    devices = _send(core, device_id, room, "reminder", {"at": moment, "message": message})
    core.reminders.set(devices, moment, message, person)
    off = [d for d in devices if not _talking(core, d) and not core.hub.reachable(d.id)]
    soon = when - now < timedelta(hours=1)
    said = (
        f"in {_spoken(int((when - now).total_seconds()))}"
        if soon
        else f"at {when.strftime('%I:%M %p').lstrip('0')} {_day(when)}"
    )
    result = {"set": f"Reminder {said}: {message}", "on": _names(devices)}
    if off:
        result["note"] = f"{_names(off)} is off now. If it still is then, it's said where someone is, or on the phone"
    return result


async def cancel(
    core: LenaCore,
    kind: str | None = None,
    label: str | None = None,
    everything: bool = False,
    device_id: str | list[str] | None = None,
    room: str | None = None,
    timer_id: str | None = None,
) -> dict[str, Any]:
    """Cancels timers, alarms or reminders on the display: the one named ([label]), all of a [kind], or the
    only one there is. Timers are Home Assistant's (one can be named by its [timer_id]); alarms and
    reminders are the display's own, cancelled from what it reported.
    """
    kind = (kind or "").lower().rstrip("s") or None
    if kind not in (None, *KINDS):
        raise AbilityError("Cancel a timer, an alarm or a reminder")
    if timer_id:
        from homeassistant.components.intent.const import TIMER_DATA
        from homeassistant.components.intent.timers import TimerNotFoundError

        try:
            await core.hass.data[TIMER_DATA].async_cancel_timer(timer_id)
        except TimerNotFoundError as error:  # an unknown or finished timer
            raise AbilityError("That timer isn't running") from error
        return {"cancelled": ["timer"]}
    devices = _targets(core, device_id, room)
    nearby = _around(core, devices)
    own = [
        c
        for c in core.hub.countdowns(nearby) + core.reminders.without_display(nearby)
        if c["kind"] in ("alarm", "reminder") and (kind is None or c["kind"] == kind)
    ]
    label_l = _label(label).lower()
    named_own = [
        c for c in own if label_l and (label_l in c.get("label", "").lower() or c.get("label", "").lower() in label_l)
    ]
    if kind == "timer" or (kind is None and not named_own):
        said = []
        for device in devices:
            if everything:
                said.append(await _timer_intent(core, device, "HassCancelAllTimers", {}))
            else:
                said.append(await _timer_intent(core, device, "HassCancelTimer", {"name": _label(label)}))
        return {"cancelled": said}
    have = own
    label = _label(label).lower()
    if label:
        meant = [c for c in have if label in c.get("label", "").lower() or c.get("label", "").lower() in label]
    else:
        meant = have
    if not meant:
        return {
            "cancelled": [],
            "note": "Nothing like that is set" + (f" (set: {', '.join(_describe(c) for c in have)})" if have else ""),
        }
    if len(meant) > 1 and not everything:
        raise AbilityError(
            "Several are set: " + "; ".join(_describe(c) for c in meant) + ". Say which, or cancel all of them"
        )
    core.reminders.cancel(meant)
    core.hub.send(nearby, "cancel", {"kind": kind or meant[0]["kind"], "label": label, "all": bool(everything)})
    return {"cancelled": [_describe(c) for c in meant]}


async def pause_timer(core: LenaCore, timer_id: str, paused: bool) -> dict[str, Any]:
    """Pauses one of Home Assistant's timers, or lets it run again; its display is told (assist_satellite.py)."""
    from homeassistant.components.intent.const import TIMER_DATA
    from homeassistant.components.intent.timers import TimerNotFoundError

    timers = core.hass.data[TIMER_DATA]
    try:
        await (timers.async_pause_timer(timer_id) if paused else timers.async_unpause_timer(timer_id))
    except TimerNotFoundError as error:  # an unknown or finished timer
        raise AbilityError("That timer isn't running") from error
    return {"paused" if paused else "resumed": ["timer"]}


def _describe(item: dict[str, Any]) -> str:
    """ "pasta timer, 3 minutes left", "alarm at 7:30 AM", "reminder at 7:00 PM: take the trash out"."""
    at = dt_util.as_local(dt_util.utc_from_timestamp(item.get("at", 0) / 1000))
    left = max(0, int((at - dt_util.now()).total_seconds()))
    label = item.get("label") or ""
    if item["kind"] == "timer":
        return f"{_timer_name(label)}, {_spoken(left)} left"
    clock = at.strftime("%I:%M %p").lstrip("0")
    if item["kind"] == "alarm":
        if item.get("snoozed"):
            return f"alarm snoozed until {clock}" + (f" ({label})" if label else "")
        days = [d - 1 for d in item.get("repeat") or []]
        when = f"{_every(days)}, next {_day(at)}" if days else _day(at)
        return f"alarm at {clock} {when}" + (f" ({label})" if label else "")
    return f"reminder at {clock} {_day(at)}: {label}"


def _asked_by(core: LenaCore, item: dict[str, Any]) -> str:
    """ ", asked for by Mia" for a reminder she knows someone asked for, so "what are my reminders?" is theirs."""
    person = core.reminders.whose(item.get("at", 0), item.get("label") or "") if item["kind"] == "reminder" else None
    return f", asked for by {person}" if person else ""


async def list_countdowns(
    core: LenaCore,
    device_id: str | list[str] | None = None,
    room: str | None = None,
    everywhere: bool = False,
    timers: bool = True,
) -> dict[str, Any]:
    """What's set: Home Assistant's timers (as it says them) and the display's alarms and reminders, on
    the display (or the room's), or on every display.
    """
    devices = displays(core.hass, core.entry.entry_id) if everywhere else _targets(core, device_id, room)
    lines = []
    for device in devices if timers else []:
        try:
            said = await _timer_intent(core, device, "HassTimerStatus", {})
            lines.append(f"Timers on {device.name_by_user or device.name}: {said}")
        except AbilityError:
            pass
    nearby = _around(core, devices)
    items = [c for c in core.hub.countdowns(nearby) if c["kind"] in ("alarm", "reminder")]
    items = sorted(items + core.reminders.without_display(nearby), key=lambda c: c.get("at") or 0)
    lines += [f"{_describe(c)} (on {c['display']}{_asked_by(core, c)})" for c in items]
    return {"set": lines or ["Nothing is set."]}


def set_volume(
    core: LenaCore,
    level: int | None = None,
    change: str | None = None,
    device_id: str | list[str] | None = None,
    room: str | None = None,
    of: str = "voice",
) -> dict[str, Any]:
    """Her speaking volume on the display, or with of="alarms" how loud its alarms and timers ring: a level
    (0-100) or "quieter"/"louder".
    """
    if level is None and change not in ("quieter", "louder"):
        raise AbilityError("Give a level from 0 to 100, or say quieter or louder")
    devices = _targets(core, device_id, room)
    data: dict[str, Any] = {"level": max(0, min(100, int(level)))} if level is not None else {"change": change}
    # Its own kind of command, so an app from before it leaves her voice alone.
    core.hub.send(devices, "alarm_volume" if of == "alarms" else "volume", data)
    said = {"volume": data.get("level", change), "on": _names(devices)}
    return {**said, "of": of} if of == "alarms" else said


async def announce(
    core: LenaCore,
    message: str,
    listen: bool = False,
    device_id: str | list[str] | None = None,
    room: str | None = None,
) -> dict[str, Any]:
    """Says [message] on a display in [room] (the intercom), after the announcement chime, and with
    [listen] listens there for an answer. Sent straight to the displays, so unlike Home Assistant's
    assist_satellite.announce (which also works on them) it needs no text-to-speech engine: she says it in
    her own voice.
    """
    message = (message or "").strip()
    if not message:
        raise AbilityError("Say what to announce")
    devices = _send(
        core,
        device_id,
        room,
        "announce",
        {"message": message[:1000], "listen": bool(listen), "chime": True},
        undone="Nobody was told",
    )
    result = {"announced": message, "on": _names(devices), "listening": bool(listen)}
    if quiet := [d for d in devices if core.hub.shared(d.id) and not rooms.is_on(core, d) and not _talking(core, d)]:
        result["note"] = f"{_names(quiet)} is busy, or just went off, so it may be said a little later or not at all"
    return result


def update_fact(core: LenaCore, old: str, new: str) -> dict[str, Any]:
    """Corrects a memory: the saved line [old] means becomes [new], in its place. Only when it's clear
    which line is meant (brain.find_memory); otherwise the closest few are named, to ask which one.
    """
    new = (new or "").strip()
    if not new:
        raise AbilityError("Say what the memory should say now")
    match, choices = brain.find_memory(old or "", core.memories())
    if match is None and choices:
        raise AbilityError(
            "Nothing was changed: it isn't clear which memory is meant. The closest: "
            + "; ".join(f'"{c}"' for c in choices)
            + ". Ask which one, then try again with its exact words"
        )
    if match is None:
        raise AbilityError("Nothing like that is saved; save it as a new memory instead")
    new = core.memory_text(new)  # too long is refused rather than cut off (brain.MEMORY_MAX)
    for item in core.memory:
        if item.get("status") != "completed" and item["summary"] == match:
            item["summary"] = new
            break
    core.memory_changed()
    return {"was": match, "now": new}
