"""Why something happened, or didn't: "why did the office lamp come on?", "why didn't the hall light?".

She reads what Home Assistant already keeps, and changes nothing:

- **What made it change**: the cause Home Assistant's own Activity shows (the logbook): an automation, a script, a
  person, her, or a voice satellite someone was talking to.
- **What the automation did that time**: its trace, step by step: what set it off, which conditions held, which way it
  went and what it switched. Home Assistant keeps the last five runs of each, unless one is set to keep more. Runs that
  stopped at a condition are kept too, which is how she knows why something *didn't* happen.
- **How it's meant to work**: the automation or script itself and, when it's made from a blueprint, the blueprint's own
  description and what was filled in.

All of it reaches the model in the names people know: "Office Lamp", not light.office_lamp or a device's ID.

What an automation holds isn't all for saying out loud, so what's private is left out before the model sees it
([_plain]). Of the data an action gets, only settings such as a brightness or a temperature are passed on (HARMLESS),
so no lock code, message, or token in a web request. Everywhere else, what's called a code, password, token, message
and the like, and whatever looks like a web address, an email address, a phone number or a key, is hidden.

It's only in her own tool (house_history), not in the lena.history action: any Home Assistant user may call an action,
and Home Assistant shows automations to administrators only.
"""

from collections.abc import Iterator, Mapping
from datetime import datetime, timedelta
import json
import math
import re
from typing import Any

from homeassistant.components import automation, script
from homeassistant.components.automation.const import DATA_COMPONENT
from homeassistant.components.blueprint import DOMAIN as BLUEPRINT_DOMAIN, Blueprint, BlueprintException
from homeassistant.components.trace.const import DATA_TRACE
from homeassistant.components.trace.models import BaseTrace
from homeassistant.components.trace.util import async_restore_traces
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import area_registry as ar, device_registry as dr, floor_registry as fr, label_registry as lr
from homeassistant.helpers.target import TargetSelection, async_extract_referenced_entity_ids
from homeassistant.util import dt as dt_util

from . import brain, history
from .automations import named_by
from .const import DOMAIN, EVENT_ACTED
from .core import LenaCore
from .history import HistoryError

RUNNERS = {automation.DOMAIN, script.DOMAIN}  # what runs by itself or when called, and leaves traces
LOOK_BACK = (timedelta(days=2), timedelta(days=10))  # the second when nothing happened in the first
SLOW_SECONDS = 60  # a device may report a change this long after the run that asked for it was over
CHANGES = 6  # how many of its latest changes she's told of
OTHERS = 6  # how many other automations that name it
STEPS = 16  # of one run
MOVING = {"opening", "closing", "locking", "unlocking", "arming", "pending"}  # on the way to what it was told
DEPTH = 3  # scripts started by scripts
CONFIG_CHARS = 2400  # of how one is set up: some blueprints run to thousands of lines
SETTINGS = 15  # of a blueprint
VALUE_CHARS = 200

# The settings in an action's data that are fine to pass on. Anything else is left out, whatever it's called.
HARMLESS = {
    "brightness",
    "brightness_pct",
    "brightness_step",
    "brightness_step_pct",
    "color_name",
    "color_temp_kelvin",
    "direction",
    "duration",
    "effect",
    "fan_mode",
    "flash",
    "humidity",
    "hvac_mode",
    "is_volume_muted",
    "option",
    "oscillating",
    "percentage",
    "position",
    "preset_mode",
    "rgb_color",
    "source",
    "swing_mode",
    "target_temp_high",
    "target_temp_low",
    "temperature",
    "tilt_position",
    "transition",
    "value",
    "volume_level",
}
TARGETS = ("entity_id", "device_id", "area_id", "floor_id", "label_id")
STATES = {"state", "to", "from", "not_to", "not_from", "above", "below"}
LEFT_OUT = {
    "id",
    "alias",
    "description",
    "mode",
    "max",
    "max_exceeded",
    "trace",
    "metadata",
    "enabled",
    "use_blueprint",
}
HIDDEN = "(private)"
HER_OWN = "you did it yourself, Lena, on your own (no automation did)"
PRIVATE_KEY = re.compile(
    r"(^|_)(code|pin|pass|password|passcode|token|secret|key|apikey|webhook|auth|authorization|credential|cookie|header"
    r"|url|uri|phone|email|tag_id|payload|recipient|username|message)s?(_|$)"
)
PRIVATE_VALUES = (
    re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s\"']+", re.IGNORECASE),  # a web address, which may hold a token
    re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"),  # an email address
    re.compile(r"\+\d[\d\s().-]{6,}\d|\(?\b\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}\b"),  # a phone number
    # A token, a webhook or an unknown device; not a long name such as mobile_app_pixel_8_of_alex.
    re.compile(r"\b(?![a-z]+(?:_[a-z0-9]+)+\b)(?=[\w-]*\d)(?=[\w-]*[A-Za-z])[A-Za-z0-9_-]{20,}"),
)
SPELLED_OUT = (re.compile(r"'[^']*'|\"[^\"]*\""), re.compile(r"\b\d{3,}\b"))
AN_ID = re.compile(r"\b[a-z][a-z0-9_]*\.[a-z0-9_]+\b")

ENDED = {
    "failed_conditions": "It did nothing: its conditions weren't met",
    "failed_single": "It did nothing: it was still busy with an earlier run",
    "failed_max_runs": "It did nothing: too many of its runs were still going",
    "cancelled": "It was stopped before its end: switched off, or set off again",
    "aborted": "It stopped itself before its end",
    "error": "It broke off with an error",
    "disallowed_recursion_detected": "It broke off: it had started itself",
}


# ---- Names instead of IDs, and nothing private ----------------------------------------------------


def _name(hass: HomeAssistant, kind: str, what: str) -> str | None:
    """The name of an entity, device, area, floor or label by its ID, or None when it isn't one's ID."""
    if kind == "area_id":
        area = ar.async_get(hass).async_get_area(what)
        return area.name if area else None
    if kind == "floor_id":
        floor = fr.async_get(hass).async_get_floor(what)
        return floor.name if floor else None
    if kind == "label_id":
        label = lr.async_get(hass).async_get_label(what)
        return label.name if label else None
    if state := hass.states.get(what):
        return state.name
    device = dr.async_get(hass).async_get(what)
    return (device.name_by_user or device.name) if device else None


def _secretive(text: str) -> bool:
    """Whether this is about a code, a password or the like, by its words."""
    return bool(PRIVATE_KEY.search(re.sub(r"[^a-z0-9]+", "_", text.lower())))


def _text(hass: HomeAssistant, text: str) -> str:
    """A text with names for the IDs in it and without what looks private. In one that's about a code or a password,
    such as a template that compares one, what's in quotes and every longer number goes too.
    """
    if name := _name(hass, "device_id", text):
        return name
    spelled_out = SPELLED_OUT if _secretive(text) else ()
    text = AN_ID.sub(lambda found: _name(hass, "entity_id", found[0]) or found[0], text)
    for private in (*PRIVATE_VALUES, *spelled_out):
        text = private.sub(HIDDEN, text)
    text = " ".join(text.split())
    return text if len(text) <= VALUE_CHARS else text[:VALUE_CHARS].rstrip() + "…"


def _is_private(hass: HomeAssistant, key: str, value: Any) -> bool:
    """Whether what's kept under this name isn't for telling. The name of a thing in the home always is."""
    if isinstance(value, bool) or not _secretive(key):
        return False
    return not (isinstance(value, str) and _name(hass, "entity_id", value))


def _plain(hass: HomeAssistant, value: Any, key: str = "") -> Any:
    """Part of an automation, a script or what was filled in on a blueprint, as it's passed on to the model."""
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, Mapping):
        plain: dict[Any, Any] = {}
        # What a keypad's sensor or a code's text box has to be is the code.
        keypad = _secretive(str(value.get("entity_id") or ""))
        notice = "message" in value  # a notification sent by naming the phone, with no action
        for name, inside in value.items():
            if name in LEFT_OUT or inside in (None, "", [], {}):
                continue
            if _is_private(hass, str(name), inside) or (keypad and name in STATES) or (name == "title" and notice):
                plain[name] = HIDDEN
            elif name == "data" and ("action" in value or "service" in value):
                if settings := _settings(hass, inside, value.get("target") or value):
                    plain[name] = settings
            else:
                plain[name] = _plain(hass, inside, str(name))
        return plain
    if isinstance(value, (list, tuple, set)):
        return [_plain(hass, inside, key) for inside in value]
    if key in TARGETS and (named := _name(hass, key, str(value))):
        return named
    return _text(hass, str(value))


def _settings(hass: HomeAssistant, data: Any, target: Any) -> dict[str, Any]:
    """What of an action's data may be passed on: which things it's for, and harmless settings. What a text is set to
    isn't one of those, only a number is, and nothing that a code or the like is set to.
    """
    if not isinstance(data, Mapping):  # a template for all of it
        return {}
    named = [
        *_listed(data.get("entity_id")),
        *(_listed(target.get("entity_id")) if isinstance(target, Mapping) else ()),
    ]
    secret = any(_secretive(str(name)) for name in named)
    return {
        name: _plain(hass, inside, name)
        for name, inside in data.items()
        if name in TARGETS or (name in HARMLESS and not secret and (name != "value" or _is_number(inside)))
    }


def _is_number(value: Any) -> bool:
    """Whether a value is a number, also one written as text."""
    try:
        return math.isfinite(float(value))
    except TypeError, ValueError:
        return False


def _fitting(parts: list[Any], room: int) -> tuple[list[Any], int]:
    """As many of [parts] as fit in this many characters, saying how many are left out, and the room that's left."""
    fit: list[Any] = []
    for part in parts:
        size = len(json.dumps(part, default=str))
        if size > room:
            fit.append(f"({len(parts) - len(fit)} more left out)")
            return fit, 0
        fit.append(part)
        room -= size
    return fit, room


# ---- How one is set up ----------------------------------------------------------------------------


def _runner(hass: HomeAssistant, entity_id: str) -> Any:
    """The automation or script itself, or None when it's gone."""
    component = hass.data.get(DATA_COMPONENT if entity_id.startswith("automation.") else script.DOMAIN)
    return component.get_entity(entity_id) if component else None


def _parts(config: Mapping[str, Any], *names: str) -> list[Any]:
    """One section of an automation or script as a list: people may write "action" or "actions", one or several."""
    for name in names:
        if (found := config.get(name)) is not None:
            return found if isinstance(found, list) else [found]
    return []


async def _blueprint(hass: HomeAssistant, entity: Any, kind: str) -> dict[str, Any] | None:
    """The blueprint it's made from: its name, what it says about itself, and what was filled in, by the names on its
    page. None when it isn't made from one.
    """
    if not (path := entity.referenced_blueprint) or not (written := entity.raw_blueprint_inputs):
        return None
    filled = dict(written["use_blueprint"].get("input") or {})
    try:
        blueprint: Blueprint = await hass.data[BLUEPRINT_DOMAIN][kind].async_get_blueprint(path)
    except BlueprintException:  # its file is gone or broken; the automation still runs on what it had
        return {"name": path}  # and nothing tells what was filled in, or whether that's private
    about = str(blueprint.metadata.get("description") or "")
    about = re.sub(r"!\[[^\]]*\]\([^)]*\)|<[^>]+>", " ", about)  # pictures
    about = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", about)  # links, down to their words
    return {
        "name": blueprint.name,
        # Whoever wrote the blueprint wrote this, not the household: quoted, as all text from outside is.
        **({"says": brain.outside(_text(hass, about))} if about.strip() else {}),
        "filled_in": _filled_in(hass, filled, blueprint.inputs),
    }


def _filled_in(hass: HomeAssistant, filled: dict[str, Any], inputs: dict[str, Any]) -> dict[str, Any]:
    """What was filled in on a blueprint, then what was left as it comes."""
    defaults = {key: (field or {}).get("default") for key, field in inputs.items() if key not in filled}
    out: dict[str, Any] = {}
    for key, value in [*filled.items(), *defaults.items()]:
        if value in (None, "", [], {}) or len(out) == SETTINGS:
            continue
        name = str((inputs.get(key) or {}).get("name") or key)
        private = _is_private(hass, key, value) or _is_private(hass, name, value)
        plain = HIDDEN if private else _plain(hass, value)
        out[name] = plain if len(json.dumps(plain, default=str)) <= VALUE_CHARS * 2 else "(too long to show)"
    return out


async def _set_up(hass: HomeAssistant, entity_id: str) -> dict[str, Any]:
    """How an automation or script is meant to work, with its blueprint."""
    entity = _runner(hass, entity_id)
    if entity is None or not entity.raw_config:
        return {"note": "It isn't there any more, or it can't be read"}
    config, room = entity.raw_config, CONFIG_CHARS
    out: dict[str, Any] = {}
    if config.get("description"):
        out["description"] = _text(hass, str(config["description"]))
    if made_from := await _blueprint(hass, entity, entity_id.split(".", 1)[0]):
        out["blueprint"] = made_from
    for title, names in (
        ("set_off_by", ("triggers", "trigger")),
        ("only_if", ("conditions", "condition")),
        ("does", ("actions", "action", "sequence")),
    ):
        if parts := _plain(hass, _parts(config, *names)):
            out[title], room = _fitting(parts, room)
    return out


# ---- What one run did -----------------------------------------------------------------------------


def _moment(value: Any) -> datetime | None:
    """A time in a trace, which is text once Home Assistant has restarted since."""
    return value if isinstance(value, datetime) else dt_util.parse_datetime(str(value))


def _clock(moment: datetime) -> str:
    """ "6:35:00 AM": to the second, since steps follow each other quickly."""
    return dt_util.as_local(moment).strftime("%I:%M:%S %p").lstrip("0")


async def _runs(hass: HomeAssistant, entity_id: str) -> list[BaseTrace]:
    """The runs of an automation or script that Home Assistant kept, latest first."""
    entity = _runner(hass, entity_id)
    if entity is None or DATA_TRACE not in hass.data:
        return []
    await async_restore_traces(hass)
    kept = hass.data[DATA_TRACE].get(f"{entity_id.split('.', 1)[0]}.{entity.unique_id}")
    return sorted(kept.runs.values(), key=_started, reverse=True) if kept else []


def _started(run: BaseTrace) -> datetime:
    """When a run started."""
    return _moment(run.as_short_dict()["timestamp"]["start"]) or dt_util.utc_from_timestamp(0)


def _covers(run: BaseTrace, moment: datetime) -> bool:
    """Whether something that changed at [moment] can be this run's doing: it was going, or had just ended."""
    ended = run.as_short_dict()["timestamp"]["finish"]
    end = _moment(ended) if ended else None
    # A second either way: the change can be noted just before the run is.
    return _started(run) <= moment + timedelta(seconds=1) and (
        end is None or moment <= end + timedelta(seconds=SLOW_SECONDS)
    )


def _set_off(hass: HomeAssistant, run: BaseTrace) -> str:
    """What set a run off: "Office Motion went from off to on"."""
    for path, steps in run.as_extended_dict()["trace"].items():
        if path.split("/")[0] != "trigger":
            continue
        trigger = (steps[0].get("changed_variables") or {}).get("trigger") or {}
        was, now = (_state_in(trigger.get(key)) for key in ("from_state", "to_state"))
        if (entity_id := trigger.get("entity_id")) and now is not None:
            name = _name(hass, "entity_id", entity_id) or entity_id
            if _secretive(entity_id):
                return f"{name} changed"
            unit = (hass.states.get(entity_id) or State("a.b", "")).attributes.get("unit_of_measurement")
            unit = f" {unit}" if unit else ""
            held = f", and stayed so for {trigger['for']}" if trigger.get("for") else ""
            if was == now:
                return f"{name} reported something new"
            return f"{name} went {f'from {was}{unit} ' if was is not None else ''}to {now}{unit}{held}"
        if described := trigger.get("description"):
            written = _at_path(run.as_extended_dict()["config"], path)
            how = f": {json.dumps(_plain(hass, written), default=str)}" if isinstance(written, Mapping) else ""
            return f"{_text(hass, str(described))}{how}"
    return "nothing in particular: it was started by hand, or by something else that runs it"


def _state_in(value: Any) -> str | None:
    """The state in a trace, where it's a State, or a dictionary once Home Assistant has restarted since."""
    if isinstance(value, State):
        return value.state
    return value.get("state") if isinstance(value, Mapping) else None


def _at_path(config: Any, path: str) -> Any:
    """The part of an automation or script that a step of its trace is about: "action/1/choose/0/conditions/0" is the
    first condition of the first choice of its second action. None when it can't be followed.
    """
    for part in path.split("/"):
        if isinstance(config, list):
            if part.isdigit():  # else a word the trace adds, as in "if/condition/0"
                config = config[int(part)] if int(part) < len(config) else None
        elif part.isdigit():
            config = config if part == "0" else None  # one written without a list is number 0 of itself
        elif isinstance(config, Mapping):
            # Named in the plural in most automations, and always in the singular in a trace.
            config = config.get(part, config.get(f"{part}s"))
        else:
            return None
    return config


def _steps(hass: HomeAssistant, run: BaseTrace, depth: int = 0) -> Iterator[str]:
    """What a run did, in order: which conditions held, which way it went, and what it switched."""
    trace = run.as_extended_dict()
    config = trace["config"] or {}
    told = sorted(
        ((_moment(step["timestamp"]), path, step) for path, steps in trace["trace"].items() for step in steps),
        key=lambda one: one[0] or dt_util.utc_from_timestamp(0),
    )
    for at, path, step in told:
        result = step.get("result") or {}
        line = _step(hass, path, result, trace["trace"], _at_path(config, path))
        error = f" (it failed: {_text(hass, str(step['error']))})" if step.get("error") else ""
        if line or error:
            yield f"{_clock(at) if at else ''}: {line or 'a step'}{error}"
        if (child := step.get("child_id")) and depth < DEPTH:
            bucket = hass.data[DATA_TRACE].get(f"{child['domain']}.{child['item_id']}")
            if bucket and (started := bucket.runs.get(child["run_id"])):
                yield from _steps(hass, started, depth + 1)


def _step(hass: HomeAssistant, path: str, result: dict[str, Any], trace: dict[str, Any], part: Any) -> str:
    """One step of a run in words, or nothing when it says nothing by itself."""
    if params := result.get("params"):
        action = f"{params.get('domain')}.{params.get('service')}"
        data = {**(params.get("service_data") or {}), **(params.get("target") or {})}
        found = _settings(hass, data, None)
        on = [name for key in TARGETS for name in _listed(found.pop(key, None))]
        what = f"did {action}" + (f" on {', '.join(map(str, on))}" if on else "")
        return what + (f" with {json.dumps(found, default=str)}" if found else "")
    if "choice" in result:
        choice = result["choice"]
        if isinstance(choice, int):
            return f"went with option {choice + 1}"
        return {"then": "its if held", "else": "its if didn't hold"}.get(choice, "none of its options held")
    # What each of a condition's things was is told with the condition, not as a step of its own.
    if isinstance(result.get("result"), bool) and isinstance(part, (Mapping, str)) and "/entity_id/" not in path:
        if isinstance(part, Mapping) and "sequence" in part:
            return ""  # an option of several, whose own conditions say why
        about = str(part.get("entity_id") or "") if isinstance(part, Mapping) else part
        was = [
            f"{key.replace('_', ' ')} {_plain(hass, value)}"
            for name, steps in trace.items()
            if name == path or name.startswith(f"{path}/entity_id/")
            for key, value in (steps[-1].get("result") or {}).items()
            if key not in ("result", "entities") and value is not None and not _secretive(about)
        ]
        held = "yes" if result["result"] else "no"
        seen = f" ({', '.join(was)})" if was else ""
        return f"checked {json.dumps(_plain(hass, part), default=str)}: {held}{seen}"
    if "delay" in result:
        return f"waited {result['delay']} seconds" if result.get("done") else f"was to wait {result['delay']} seconds"
    if "wait" in result:
        done = (result["wait"] or {}).get("completed", True) and not result.get("timeout")
        return "waited for something to happen" if done else "waited for something that hadn't happened"
    if "stop" in result:
        return f"stopped: {_text(hass, str(result['stop']))}"
    return ""


def _listed(value: Any) -> list[Any]:
    """What a target names, one or several."""
    return value if isinstance(value, list) else [value] if value else []


def _outcome(hass: HomeAssistant, run: BaseTrace) -> str:
    """How a run ended, or nothing when it did all it should."""
    short = run.as_short_dict()
    if short["state"] == "running":
        return "It's still going"
    if ended := ENDED.get(short["script_execution"] or ""):
        return ended + (f": {_text(hass, short['error'])}" if short.get("error") else "")
    return f"It broke off with an error: {_text(hass, short['error'])}" if short.get("error") else ""


def _told(hass: HomeAssistant, run: BaseTrace) -> dict[str, Any]:
    """One run: when, what set it off, what it did and how it ended."""
    steps = list(_steps(hass, run))
    if len(steps) > STEPS:
        steps = [*steps[:STEPS], f"({len(steps) - STEPS} more steps)"]
    return {
        "ran_at": history._when(_started(run)),
        "set_off_by": _set_off(hass, run),
        **({"steps": steps} if steps else {}),
        **({"ended": ended} if (ended := _outcome(hass, run)) else {}),
    }


# ---- What made something change --------------------------------------------------------------------


async def _activity(
    hass: HomeAssistant, start: datetime, entity_ids: list[str] | None, context_id: str | None = None
) -> list[dict[str, Any]]:
    """What Home Assistant's Activity shows for these since [start], or for one cause by its context. Oldest first."""
    if "recorder" not in hass.config.components or "logbook" not in hass.config.components:
        raise HistoryError("Home Assistant isn't recording what happens (the recorder or Activity is off)")
    from homeassistant.components.logbook.helpers import async_determine_event_types
    from homeassistant.components.logbook.processor import EventProcessor
    from homeassistant.components.recorder import get_instance

    types = async_determine_event_types(hass, entity_ids, None)
    processor = EventProcessor(hass, types, entity_ids, context_id=context_id)
    end = dt_util.utcnow() + timedelta(seconds=1)  # with what happened just now
    return await get_instance(hass).async_add_executor_job(processor.get_events, start, end)


async def _cause(hass: HomeAssistant, core: LenaCore, entry: dict[str, Any]) -> str:
    """What made a change, in words, from its line in Activity. Nothing when that doesn't say."""
    kind = entry.get("context_domain")
    name = entry.get("context_entity_id_name") or entry.get("context_name") or ""
    cause = str(entry.get("context_entity_id") or "")
    if entry.get("context_event_type") == EVENT_ACTED:
        return f"{HER_OWN}: {entry.get('context_message')}"
    if kind == automation.DOMAIN:
        by = entry.get("context_source")
        return f"the automation {name}" + (f", set off by {_text(hass, str(by))}" if by else "")
    if kind == script.DOMAIN and cause:
        return f"the script {name}"
    if cause.startswith("assist_satellite."):
        return f"someone asked for it by voice, through {name}"
    if user_id := entry.get("context_user_id"):
        user = await hass.auth.async_get_user(user_id)
        who = core.person_for(user_id=user_id) or (user.name if user else None) or "someone"
        return f"{who}, or someone on a device signed in as them: in an app, on a dashboard or by asking for it"
    if entry.get("context_message"):  # another integration that says what it did: a remote, a button, Alexa
        return _text(hass, f"{name} {entry['context_message']}")
    if cause and cause != entry.get("entity_id"):
        return f"it went along with {name}, which went to {entry.get('context_state')}"
    return ""


def _switched(entries: list[dict[str, Any]], entity_id: str) -> list[dict[str, Any]]:
    """The times it really changed: not a device that was gone for a moment and came back as it was. A garage door
    that gets where it was going does so for what set it moving, which Home Assistant only notes for the first.
    """
    changes: list[dict[str, Any]] = []
    for entry in entries:
        if entry.get("entity_id") != entity_id or (state := entry.get("state")) is None or state in history.QUIET:
            continue
        if not changes or changes[-1]["state"] != state:
            if changes and changes[-1]["state"] in MOVING and not any(key.startswith("context_") for key in entry):
                entry = {**{key: said for key, said in changes[-1].items() if key.startswith("context_")}, **entry}
            changes.append(entry)
    return changes


def _asked_about(changes: list[dict[str, Any]], state: str | None, at: str | None) -> dict[str, Any] | None:
    """The change that's asked about: the latest to that state, or the nearest to that time. None when there's none."""
    found = [c for c in changes if state is None or c["state"].lower() == state]
    if not found:
        return None
    if not at:
        return found[-1]
    clock = dt_util.parse_time(at)
    if clock is None:
        raise HistoryError(f"{at} isn't a time; write it as HH:MM, 24-hour")
    now = dt_util.now()
    asked = now.replace(hour=clock.hour, minute=clock.minute, second=0, microsecond=0)
    if asked > now:
        asked -= timedelta(days=1)
    return min(found, key=lambda c: abs(_at(c) - asked))


def _at(entry: dict[str, Any]) -> datetime:
    """When a line of Activity is from."""
    return _moment(entry["when"]) or dt_util.utcnow()


async def _behind(hass: HomeAssistant, target: State, entry: dict[str, Any]) -> tuple[str, BaseTrace | None, bool]:
    """The automation or script behind a change, the run of it that did it, and whether that's sure. When Home
    Assistant noted no cause (a slow device), one that switched the thing just before most likely did it.
    """
    moment, cause = _at(entry), str(entry.get("context_entity_id") or "")
    if entry.get("context_domain") in RUNNERS and cause:
        runs = await _runs(hass, cause)
        # The very run, when it's what the thing's state still comes from; else the one that was going then.
        exact = [r for r in runs if r.context.id == target.context.id and target.last_changed == moment]
        return cause, next(iter([*exact, *(r for r in runs if _covers(r, moment))]), None), True
    # A script started from a dashboard is only noted as an action somebody called.
    called = entry.get("context_domain") == script.DOMAIN
    if called or not any(key.startswith("context_") for key in entry):
        for state in hass.states.async_all(script.DOMAIN if called else tuple(RUNNERS)):
            for run in await _runs(hass, state.entity_id):
                if _covers(run, moment) and _switches(hass, run, target.entity_id):
                    return state.entity_id, run, called
    return "", None, False


def _switches(hass: HomeAssistant, run: BaseTrace, entity_id: str) -> bool:
    """Whether a run did something to this thing: named, or by its device, area, floor or label."""
    for steps in run.as_extended_dict()["trace"].values():
        for step in steps:
            params = (step.get("result") or {}).get("params") or {}
            named = {**(params.get("service_data") or {}), **(params.get("target") or {})}
            found = async_extract_referenced_entity_ids(hass, TargetSelection(named))
            if entity_id in found.referenced | found.indirectly_referenced:
                return True
    return False


def _naming(hass: HomeAssistant, entity_id: str) -> list[str]:
    """The automations that name a thing, the last to run first."""
    found = [s for s in hass.states.async_all(automation.DOMAIN) if entity_id in named_by(hass, s.entity_id)]
    long_ago = dt_util.utc_from_timestamp(0)
    return [s.entity_id for s in sorted(found, key=lambda s: _last_ran(s) or long_ago, reverse=True)]


def _last_ran(state: State) -> datetime | None:
    """When an automation or script last ran past its conditions."""
    last = state.attributes.get("last_triggered")
    return _moment(last) if last else None


async def _in_short(hass: HomeAssistant, entity_id: str) -> dict[str, Any]:
    """One of the other automations that name the thing: whether it's on, when it last did something, and what stopped
    it since.
    """
    state = hass.states.get(entity_id)
    if state is None:
        return {}
    last, runs = _last_ran(state), await _runs(hass, entity_id)
    out: dict[str, Any] = {"name": state.name, "last_ran": history._when(last) if last else "never"}
    if state.state == "off":
        out["switched_off"] = True
    elif state.state != "on":
        out["broken"] = "Home Assistant can't run it as it's written"
    if runs and _outcome(hass, runs[0]):
        out["latest_try"] = _told(hass, runs[0])
    return out


async def _about_a_thing(
    hass: HomeAssistant, core: LenaCore, target: State, state: str | None, at: str | None, hours: float | None
) -> dict[str, Any]:
    """Why a thing in the home changed, or didn't."""
    if "unit_of_measurement" in target.attributes or "state_class" in target.attributes:
        raise HistoryError(f"{target.name} is a number that goes up and down; nothing notes why")
    state = history.as_kept(target, state)
    changes: list[dict[str, Any]] = []
    for back in (timedelta(hours=hours),) if hours else LOOK_BACK:
        entries = await _activity(hass, dt_util.utcnow() - back, [target.entity_id])
        changes = _switched(entries, target.entity_id)
        if _asked_about(changes, state, at):
            break
    out: dict[str, Any] = {"thing": target.name, "now": history._said(target)}
    asked, behind = _asked_about(changes, state, at), ""
    if asked is None:
        what = f"gone to {state}" if state else "changed"
        out["answer"] = f"It hasn't {what} in that time. See what its automations did or why they stopped"
    else:
        behind, run, sure = await _behind(hass, target, asked)
        cause = await _cause(hass, core, asked)
        ran = f"the {behind.split('.', 1)[0]} {_name(hass, 'entity_id', behind)}" if behind else ""
        if behind and not sure:
            cause = f"most likely {ran}: it switched it just before, but Home Assistant didn't note why it changed"
        elif behind and not cause.startswith(ran):
            cause = f"{ran}, started by {cause}" if cause else ran
        out["change"] = {
            "to": asked["state"],
            "when": history._when(_at(asked)),
            "because": cause
            or "Home Assistant didn't note why. That's usual for a wall switch, the device's own app or remote",
        }
        if behind:
            out["what_it_did_then"] = _told(hass, run) if run else "Home Assistant no longer has the steps of that run"
            out["how_it_works"] = await _set_up(hass, behind)
        out["its_latest_changes"] = [
            f"{history._when(_at(c))}: {c['state']}" + (f" ({why})" if (why := await _cause(hass, core, c)) else "")
            for c in changes[-CHANGES:]
        ]
    if adjusted := await _adjusted(hass, core, target):
        out["adjusted_since"] = adjusted
    others = [await _in_short(hass, name) for name in _naming(hass, target.entity_id)[:OTHERS]]
    if others:
        out["automations_that_name_it"] = others
    return out


async def _adjusted(hass: HomeAssistant, core: LenaCore, target: State) -> str:
    """What last dimmed, warmed or otherwise adjusted it without switching it, which Activity doesn't list. Nothing
    when it's as it was switched, or nobody noted why.
    """
    if target.last_updated - target.last_changed < timedelta(seconds=2):
        return ""
    start = target.last_updated - timedelta(days=1)
    for entry in await _activity(hass, start, None, target.context.id):
        domain, entity_id = entry.get("domain"), str(entry.get("entity_id") or "")
        when = history._when(target.last_updated)
        if domain in RUNNERS:
            return f"{when}: the {domain} {_name(hass, 'entity_id', entity_id) or entry.get('name')}"
        if domain == DOMAIN:
            return f"{when}: {HER_OWN}: {entry.get('message')}"
    return ""


async def _about_a_runner(hass: HomeAssistant, target: State) -> dict[str, Any]:
    """What an automation or script does, and how its latest runs went."""
    last, runs = _last_ran(target), await _runs(hass, target.entity_id)
    return {
        target.domain: target.name,
        **({"switched_off": True} if target.domain == automation.DOMAIN and target.state == "off" else {}),
        "last_ran": history._when(last) if last else "never",
        "how_it_works": await _set_up(hass, target.entity_id),
        "latest_runs": [_told(hass, run) for run in runs[:3]],
    }


def _find(hass: HomeAssistant, name: str) -> State:
    """The thing that's asked about, or an automation or script by its name: first when they call it one."""
    words = re.sub(r"\b(automation|script|blueprint)\b", " ", name, flags=re.IGNORECASE)
    runners = history.matching(hass.states.async_all(tuple(RUNNERS)), " ".join(words.split())) if words.strip() else []
    if words == name or not runners:
        try:
            return history.find(hass, name)
        except HistoryError:
            if not runners:
                raise
    if len(runners) > 1:
        raise history.which(runners)
    return runners[0]


async def why(
    core: LenaCore, name: str | None, state: str | None = None, at: str | None = None, hours: float | None = None
) -> dict[str, Any]:
    """Why [name] changed (to [state], around [at], a time of day, in the last [hours], if given), or why it didn't. Of
    an automation or script: what it does and how its latest runs went. Raises HistoryError for what she can't answer.
    """
    # Her model sometimes writes what it's about where the state goes: "bedtime automation".
    if not name and state and state.strip().lower() not in {*history.SENSOR_WORDS, *history.ACTIVE, "off"}:
        name, state = state, None
    if not name:
        raise HistoryError("Say in name what it's about: a light, a door, an automation")
    hass = core.hass
    target = _find(hass, name)
    if target.domain in RUNNERS:
        return await _about_a_runner(hass, target)
    return await _about_a_thing(hass, core, target, state, at, hours)
