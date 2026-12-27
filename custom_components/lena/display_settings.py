"""The displays' settings: set once for the whole home (Configure > Displays) and sent to every display.

A wall display shouldn't have to be set up by hand, one after the other. So what's the same everywhere (her wake word, her
look, the screensaver, which cameras may be shown, what happens when someone walks in, where updates come from) is kept
here, in the entry's options, and each display gets it with the reply to its sync (hub.LenaSyncView), every few seconds
on a wall display. The app keeps the last ones it got, for when Home Assistant can't be reached.

What isn't a setting anywhere comes along too, worked out for each display: the sensors in its room that say someone
walked in (seeing.arrival_sensors), and the speech-to-text and text-to-speech of Lena's voice assistant.

A display can have its own photos and cameras (Configure > One display). Whether a display listens, uses its camera or
shows the house's cameras at all is never decided here: that's asked on the display itself.

**Choices from before.** Up to v2026.12.23.5 all of this was set on each display. An app that comes from there reports
what it had with its first sync (adopt): the home's settings start from that, a display whose photos or cameras differ
keeps its own, and one that had a motion sensor typed in goes on waking or speaking first as before, while the others
don't start to (the "some" of WALKING_IN). Nothing a person chose on the Displays page is ever changed by it.
"""

from collections.abc import Mapping
from copy import deepcopy
import re
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr, entity_registry as er

from . import assistant
from .const import (
    CONF_DISPLAY_ALBUM,
    CONF_DISPLAY_CAMERAS,
    CONF_DISPLAY_OWN,
    CONF_DISPLAY_SCREENSAVER,
    CONF_DISPLAY_SPEAK_FIRST,
    CONF_DISPLAY_UPDATES,
    CONF_DISPLAY_WAKE_SCREEN,
    CONF_DISPLAY_WAKE_WORD,
)
from .display_defaults import CHOICES, DEFAULTS
from .displays import display_id_of
from .replies import as_dict, as_list, as_str

if TYPE_CHECKING:
    from .core import LenaCore  # core.py loads this module (through hub.py)

CLOCK = "clock"
PHOTOS = "photos"
SCREENSAVERS = (CLOCK, PHOTOS)

# Which displays do something when someone walks in: none, those that had a sensor of their own before this was set for
# the whole home, or every one whose room has a sensor. A home where it was never chosen has "some".
OFF = "off"
SOME = "some"
EVERY = "every"
WALKING_IN = (OFF, SOME, EVERY)

# What a display has of its own, in CONF_DISPLAY_OWN.
OWN_PHOTOS = "photos"  # {"on": bool, "album": {"id", "name"}}
# It had the clock while nobody had chosen the home's screensaver yet. That decides nothing (a TV, or a tablet that
# never had photos), but it keeps the clock when the first display with photos sets the home's.
OWN_CLOCK = "clock"
OWN_CAMERAS = "cameras"  # a list like CONF_DISPLAY_CAMERAS
# The sensor typed in on it before: it's one of the "some", and that sensor counts while its room has none.
OWN_SENSOR = {CONF_DISPLAY_WAKE_SCREEN: "wake_sensor", CONF_DISPLAY_SPEAK_FIRST: "speak_sensor"}

MAX_CAMERAS = 100
MAX_SENSORS = 20
MAX_ALBUM = 1000  # a media source id: a path, sometimes a long one
MAX_TEXT = 200
_ENTITY_ID = re.compile(r"^[a-z0-9_]+\.[a-z0-9_]+$")


def update_address(typed: str) -> str | None:
    """A Gitea address the app can use for updates, tidied, or None when it can't: https, with at least the account in
    it, and no name, password, question or fragment (the app's UpdateSource.gitea takes the same ones).
    """
    text = typed.strip().rstrip("/")
    try:
        parts = urlsplit(text)
        fine = parts.scheme.lower() == "https" and parts.hostname and parts.username is None
    except ValueError:
        return None
    if not fine or parts.query or parts.fragment or not parts.path.strip("/") or len(text) > MAX_TEXT:
        return None
    return text


@callback
def cameras(hass: HomeAssistant) -> dict[str, str]:
    """Every camera in the house by the id the app knows it by, with its name: a camera's device, however many streams
    it has as entities, or the entity itself when it has no device.
    """
    entities, devices = er.async_get(hass), dr.async_get(hass)
    found: dict[str, str] = {}
    for state in sorted(hass.states.async_all("camera"), key=lambda s: s.entity_id):
        entry = entities.async_get(state.entity_id)
        device = devices.async_get(entry.device_id) if entry and entry.device_id else None
        if device is None:
            found[state.entity_id] = state.name
        else:
            found[device.id] = device.name_by_user or device.name or state.name
    return dict(sorted(found.items(), key=lambda camera: camera[1].lower()))


def _own(options: Mapping[str, Any], display_id: str | None) -> dict[str, Any]:
    """What a display has of its own; empty for most."""
    return as_dict(as_dict(options.get(CONF_DISPLAY_OWN)).get(display_id or ""))


def had_sensor(options: Mapping[str, Any], key: str) -> bool:
    """Whether any display had a sensor typed in for [key] (waking its screen, speaking first) before it was the home's."""
    return any(as_dict(own).get(OWN_SENSOR[key]) for own in as_dict(options.get(CONF_DISPLAY_OWN)).values())


def _photos(options: Mapping[str, Any]) -> dict[str, Any]:
    """The home's screensaver: whether it's a photo album, and which."""
    return {"on": options.get(CONF_DISPLAY_SCREENSAVER) == PHOTOS, "album": as_dict(options.get(CONF_DISPLAY_ALBUM))}


@callback
def walking_in(core: LenaCore, device: dr.BaseDeviceEntry, key: str) -> list[str]:
    """The sensors that make a display do [key] (wake its screen, speak first) when they turn on: none when it isn't
    to.
    """
    typed = _own(core.entry.options, display_id_of(device)).get(OWN_SENSOR[key])
    mode = core.entry.options.get(key, SOME)
    if mode == OFF or (mode == SOME and not typed):
        return []
    return core.seeing.arrival_sensors(device.area_id)[:MAX_SENSORS] or ([typed] if typed else [])


@callback
def cameras_for(core: LenaCore, device: dr.BaseDeviceEntry) -> list[str]:
    """The cameras a display may show, by the ids cameras() has: its own list, else the home's."""
    options = core.entry.options
    return as_list(_own(options, display_id_of(device)).get(OWN_CAMERAS, options.get(CONF_DISPLAY_CAMERAS)))


@callback
def photos_for(core: LenaCore, device: dr.BaseDeviceEntry) -> dict[str, Any]:
    """A display's screensaver, its own or else the home's: whether it's a photo album ("on"), and which ("album")."""
    options = core.entry.options
    photos = as_dict(_own(options, display_id_of(device)).get(OWN_PHOTOS)) or _photos(options)
    return {"on": bool(photos.get("on")), "album": as_dict(photos.get("album"))}


@callback
def for_display(core: LenaCore, device: dr.BaseDeviceEntry) -> dict[str, Any]:
    """The settings one display gets with every sync."""
    options = core.entry.options
    photos = photos_for(core, device)
    album = as_dict(photos.get("album"))
    settings: dict[str, Any] = {
        key.removeprefix("display_"): options.get(key, default) for key, default in DEFAULTS.items()
    }
    settings |= {
        "photos": bool(photos.get("on")),
        "album": as_str(album.get("id")),
        "album_name": as_str(album.get("name")),
        "cameras": cameras_for(core, device),
        # Not in a bedroom at night: someone turning over in bed shouldn't light the room up.
        "wake_screen": [] if core.quiet(device.id) else walking_in(core, device, CONF_DISPLAY_WAKE_SCREEN),
        "speak_first": walking_in(core, device, CONF_DISPLAY_SPEAK_FIRST),
        "speech": _speech(core.hass),
    }
    if CONF_DISPLAY_UPDATES in options:  # else the app keeps to what it has: GitHub, or an address typed there before
        settings["updates"] = as_str(options[CONF_DISPLAY_UPDATES])
    return settings


def _speech(hass: HomeAssistant) -> dict[str, str | None]:
    """The speech-to-text and text-to-speech chosen for Lena's voice assistant in Home Assistant."""
    from .tts import voice_for_app  # tts.py loads core.py, which loads this module

    if (pipeline := assistant.pipeline(hass)) is None:
        return {}
    speech = {
        "stt": pipeline.stt_engine,
        "stt_language": pipeline.stt_language,
        "tts": pipeline.tts_engine,
        "tts_language": pipeline.tts_language,
        "tts_voice": pipeline.tts_voice,
    }
    # Her voice with feeling speaks for the everyday one, so that's the one a display is told of: it uses hers for her
    # answers, and the plain one where words have to be plain (an emergency).
    feeling = voice_for_app(hass)
    if feeling and feeling["for"] and feeling["for"] != pipeline.tts_engine:
        speech |= {"tts": feeling["for"], "tts_language": None, "tts_voice": None}
    return speech


@callback
def choose_wake_word(core: LenaCore, phrase: str) -> None:
    """The wake word picked on a display's Assist satellite: it's the home's, so every display listens for it."""
    if phrase in CHOICES[CONF_DISPLAY_WAKE_WORD]:
        _save(core, {**core.entry.options, CONF_DISPLAY_WAKE_WORD: phrase})


@callback
def forget(core: LenaCore, display_id: str | None) -> None:
    """A display was deleted in Home Assistant: what it had of its own goes with it."""
    own = as_dict(core.entry.options.get(CONF_DISPLAY_OWN))
    if display_id in own:
        _save(core, {**core.entry.options, CONF_DISPLAY_OWN: {k: v for k, v in own.items() if k != display_id}})


@callback
def adopt(core: LenaCore, device: dr.BaseDeviceEntry, had: dict[str, Any], *, wall: bool, admin: bool) -> None:
    """Takes over what an app had set on its own display before these were the home's ([had], as it reports it once).

    Only wall displays decide where the home starts, or any app in a home that has none; a phone's photos and cameras
    stay its own when they differ. Where updates come from is taken from an admin's app only: it's what every display
    installs. Whatever has been chosen for the home already stays.
    """
    display_id = display_id_of(device)
    if display_id is None:
        return
    options = deepcopy(dict(core.entry.options))
    own = _own(options, display_id)
    first = wall or not any(reported.wall for reported in core.hub.reported.values())

    for key, choices in CHOICES.items():
        value = had.get(key.removeprefix("display_"))
        if first and key not in options and value in choices and value != DEFAULTS[key]:
            options[key] = value

    if isinstance(had.get("photos"), bool):
        album = {"id": as_str(had.get("album"))[:MAX_ALBUM], "name": as_str(had.get("album_name"))[:MAX_TEXT]}
        photos = {"on": had["photos"] and bool(album["id"]), "album": album if album["id"] else {}}
        if CONF_DISPLAY_SCREENSAVER not in options and not photos["on"]:
            own[OWN_CLOCK] = True
        elif first and CONF_DISPLAY_SCREENSAVER not in options:
            options[CONF_DISPLAY_SCREENSAVER] = PHOTOS
            options[CONF_DISPLAY_ALBUM] = photos["album"]
            for other in as_dict(options.get(CONF_DISPLAY_OWN)).values():
                if other.pop(OWN_CLOCK, None):
                    other[OWN_PHOTOS] = {"on": False, "album": {}}
        elif not _same_photos(photos, _photos(options)):
            own[OWN_PHOTOS] = photos

    if isinstance(had.get("cameras"), list):  # only from a display that shows cameras
        shown = [camera for camera in had["cameras"] if isinstance(camera, str) and 0 < len(camera) <= MAX_TEXT]
        shown = shown[:MAX_CAMERAS]
        if first and shown and CONF_DISPLAY_CAMERAS not in options:
            options[CONF_DISPLAY_CAMERAS] = shown
        elif not shown or set(shown) != set(as_list(options.get(CONF_DISPLAY_CAMERAS))):
            own[OWN_CAMERAS] = shown

    for sensor in OWN_SENSOR.values():
        typed = as_str(had.get(sensor))
        if len(typed) <= MAX_TEXT and _ENTITY_ID.match(typed):
            own[sensor] = typed

    address = update_address(as_str(had.get("updates")))
    if admin and address and CONF_DISPLAY_UPDATES not in options:
        options[CONF_DISPLAY_UPDATES] = address

    if own:
        options[CONF_DISPLAY_OWN] = {**as_dict(options.get(CONF_DISPLAY_OWN)), display_id: own}
    _save(core, options)


def _same_photos(one: dict[str, Any], other: dict[str, Any]) -> bool:
    """Whether two screensavers look the same: both the clock, or both the same album."""
    if not one["on"] and not other["on"]:
        return True
    return bool(one["on"] == other["on"] and one["album"].get("id") == other["album"].get("id"))


def _save(core: LenaCore, options: dict[str, Any]) -> None:
    """Keeps [options] without reloading her: displays read them with their next sync."""
    core.hass.config_entries.async_update_entry(core.entry, options=options)
