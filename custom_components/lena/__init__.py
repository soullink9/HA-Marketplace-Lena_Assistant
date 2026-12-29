"""Lena: her feelings, her memory and her tools for Home Assistant's voice assistants.

Sets up one Lena (there's only ever one), her Mood, Energy and Moment dropdowns, her memory
to-do list, the "Lena" choice under Control Home Assistant in a conversation agent, the
lena.feel, lena.add_event, lena.announce, lena.tidy_memory and lena.undo_memory_tidy actions and
the actions behind her newer tools (actions.py: timers, alarms, reminders, volume, correcting a memory,
the house's history), /api/lena/context for the Lena app, /api/lena/media for the app's
photo slideshow, /api/lena/display, where each Lena app registers as a display you can put in a room
(see displays.py), /api/lena/display/sync, where displays collect what they're asked to do and report what
they're doing (hub.py), /api/lena/display/briefing, where they ask whether to speak first (briefing.py),
/api/lena/display/reminder, where they ask whether a reminder that's due is for their room (reminders.py), and
/api/lena/display/wake, where displays that heard her name decide which one answers (wake.py), and
/api/lena/figure/where, where they ask whether her 3D figure is on them (whereabouts.py). What's spoken
to her is answered by conversation.lena_talking, without thinking first (conversation.py, talking.py), and
/api/lena/cut_in is where a display says she was talked over. Her Spoke
first, Routines (routines.py) and Taken over (takeover.py: what she does herself now) sensors and her Do not
disturb switch come with her, and so do the promises she keeps (promises.py), whose turn the chores are
(chores.py), taking charge in an emergency (emergency.py), what she asks on your phone (asks.py), her own ideas about
the house, the Ideas to-do list they're on and the Thoughts sensor that counts them (thinking.py), noticing what isn't
like usual and the Unusual sensor it's on (unusual.py), being gentler on a bad day (rough_days.py), and what she knows
around the house (around.py: goodnight, celebrations, the seasons, the shopping list, upkeep, the photo on the wall,
nicknames).
"""

from typing import Any

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv, device_registry as dr, entity_registry as er, llm
from homeassistant.helpers.typing import ConfigType
import probatio

from . import access, actions, display_settings, events, rooms, tidy, tone
from .briefing import LenaBriefingView
from .calls import LenaCallSoundView, LenaCallView
from .const import DOMAIN
from .core import LenaCore, load_catalog
from .displays import LenaDisplayView, display_id_of, displays
from .figure import LenaFigureView, LenaOutfitView
from .hub import LenaSyncView, TargetError
from .llm_api import LenaAPI, load_character
from .migration import async_migrate
from .reminders import LenaReminderView
from .runtime import LenaConfigEntry, require_core
from .saying import LenaSayView
from .showing import LenaShownView, LenaShowView
from .speaker import LenaHeardView, LenaVoicesView, async_forget_all
from .stories import LenaStoryView
from .talking import LenaCutInView
from .view import LenaContextView, LenaMediaView, LenaPhotoView
from .wake import LenaWakeView
from .whereabouts import LenaWhereView

PLATFORMS = [
    Platform.ASSIST_SATELLITE,
    Platform.CONVERSATION,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.TODO,
    Platform.TTS,
]

# Lena is set up in the UI only; nothing in configuration.yaml.
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Registers her actions and her web addresses once, when Home Assistant loads Lena, so they're there
    (and can say she isn't set up, rather than being unknown) whether or not her entry is loaded. Each one
    finds the running core when it's used (runtime.require_core and runtime.loaded_core).
    """
    _register_actions(hass)
    actions.register(hass)
    for view in (
        LenaContextView(),
        LenaMediaView(),
        LenaPhotoView(),
        LenaDisplayView(),
        LenaSyncView(),
        LenaReminderView(),
        LenaBriefingView(),
        LenaWakeView(),
        LenaCutInView(),
        LenaSayView(),
        LenaVoicesView(),
        LenaHeardView(),
        LenaShowView(),
        LenaShownView(),
        LenaStoryView(),
        LenaFigureView(),
        LenaOutfitView(),
        LenaWhereView(),
        LenaCallView(),
        LenaCallSoundView(),
    ):
        hass.http.register_view(view)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: LenaConfigEntry) -> None:
    """Starts Lena for this config entry: loads her feelings from feelings.yaml (in the executor, since
    it reads a file), starts the core that runs her day, then her tools in Assist and the entities.
    """
    catalog = await hass.async_add_executor_job(load_catalog)
    core = LenaCore(hass, entry, catalog)
    core.character = await hass.async_add_executor_job(load_character)
    await core.briefings.async_load()
    await core.around.async_start()
    await core.async_start()
    await core.voices.async_start()
    await core.tone.async_start()
    await core.routines.async_start()
    await core.takeover.async_start()
    await core.duties.async_start()
    await core.emergency.async_start()
    await core.asks.async_start()
    await core.promises.async_start()
    await core.chores.async_start()
    await core.thinking.async_start()
    await core.unusual.async_start()
    await core.chatting.async_start()
    await core.stories.async_start()
    await core.games.async_start()
    core.calls.async_start()
    # Up to 0.6.9 each display had an Announcement event entity; its Assist satellite does that now.
    entities = er.async_get(hass)
    for old in er.async_entries_for_config_entry(entities, entry.entry_id):
        if old.domain == "event":
            entities.async_remove(old.entity_id)
    entry.runtime_data = core

    entry.async_on_unload(core.async_stop)
    entry.async_on_unload(core.voices.async_stop)
    entry.async_on_unload(core.routines.async_stop)
    entry.async_on_unload(core.takeover.async_stop)
    entry.async_on_unload(core.duties.async_stop)
    entry.async_on_unload(core.emergency.async_stop)
    entry.async_on_unload(core.asks.async_stop)
    entry.async_on_unload(core.thinking.async_stop)
    entry.async_on_unload(core.unusual.async_stop)
    entry.async_on_unload(core.chatting.async_stop)
    entry.async_on_unload(core.promises.async_stop)
    entry.async_on_unload(core.around.async_stop)
    entry.async_on_unload(core.hub.async_stop)
    entry.async_on_unload(core.showing.async_stop)
    entry.async_on_unload(core.stories.async_stop)
    entry.async_on_unload(core.games.async_stop)
    entry.async_on_unload(core.calls.async_stop)
    entry.async_on_unload(core.whereabouts.async_stop)
    entry.async_on_unload(llm.async_register_api(hass, LenaAPI(hass=hass, id="lena", name="Lena")))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)


def _register_actions(hass: HomeAssistant) -> None:
    """lena.feel, lena.add_event, lena.announce, lena.tidy_memory, lena.undo_memory_tidy and lena.snooze_worries.
    The actions behind
    her newer tools are in actions.py.
    """

    async def feel(call: ServiceCall) -> None:
        """The lena.feel action: sets one of her moments by hand or from an automation. A name that
        isn't in feelings.yaml is an error the user sees, rather than a silent no-op.
        """
        core = require_core(hass)
        moment = call.data["moment"]
        if not core.feel(moment, call.data.get("reason", "")):
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unknown_moment",
                translation_placeholders={"moment": moment},
            )

    hass.services.async_register(
        DOMAIN,
        "feel",
        feel,
        schema=probatio.Schema(
            {probatio.Required("moment"): cv.string, probatio.Optional("reason", default=""): cv.string}
        ),
        supports_response=SupportsResponse.NONE,
    )

    async def add_event(call: ServiceCall) -> dict[str, Any]:
        """The lena.add_event action: puts an event on a calendar from an automation or script,
        the same way her add_calendar_event tool does in Home Assistant. Returns what was added; a
        problem (an unknown calendar, a badly written time, the calendar refusing) is an error with
        a message she can act on.
        """
        require_core(hass)
        try:
            return await events.add_event(
                hass,
                call.context,
                call.data.get("calendar"),
                call.data["title"],
                call.data["start"],
                call.data.get("end"),
                call.data.get("location"),
                call.data.get("description"),
            )
        except events.EventError as error:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="calendar_problem",
                translation_placeholders={"reason": str(error)},
            ) from error

    hass.services.async_register(
        DOMAIN,
        "add_event",
        add_event,
        schema=probatio.Schema(
            {
                probatio.Optional("calendar"): cv.string,
                probatio.Required("title"): cv.string,
                probatio.Required("start"): cv.string,
                probatio.Optional("end"): cv.string,
                probatio.Optional("location"): cv.string,
                probatio.Optional("description"): cv.string,
            }
        ),
        supports_response=SupportsResponse.OPTIONAL,
    )

    async def announce(call: ServiceCall) -> None:
        """The lena.announce action: says a message on the chosen displays, or in the room, or in every room when
        neither is chosen (on one display in each: rooms.py), after the announcement chime, optionally listening for an
        answer. Like assist_satellite.announce (which works on the displays too), but by room name and with no
        text-to-speech engine needed: she says it in her own voice.
        """
        core = require_core(hass)
        try:
            if call.data.get("device_id") or call.data.get("room"):
                devices = core.hub.targets(device_ids=call.data.get("device_id"), room=call.data.get("room"))
            else:
                devices = core.hub.targets(device_ids=[d.id for d in displays(hass, core.entry.entry_id)] or None)
        except TargetError as error:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="no_such_display",
                translation_placeholders={"reason": str(error)},
            ) from error
        data = {"message": call.data["message"], "listen": call.data["listen"], "chime": True}
        if call.data.get("device_id"):
            core.hub.send(devices, "announce", data)
        else:
            rooms.send(core, devices, "announce", data)

    hass.services.async_register(
        DOMAIN,
        "announce",
        announce,
        schema=probatio.Schema(
            {
                probatio.Optional("device_id"): probatio.All(cv.ensure_list, [cv.string]),
                probatio.Optional("room"): cv.string,
                probatio.Required("message"): cv.string,
                probatio.Optional("listen", default=False): cv.boolean,
            }
        ),
        supports_response=SupportsResponse.NONE,
    )

    async def tidy_memory(call: ServiceCall) -> dict[str, Any]:
        """The lena.tidy_memory action: she tidies her memory now (combining, clarifying, retiring) and
        says what changed. A problem (no AI Task, an answer that can't be used safely) is an error, and
        nothing changes.
        """
        core = require_core(hass)
        try:
            result = await core.async_tidy_memory()
        except tidy.TidyError as error:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="tidy_failed",
                translation_placeholders={"reason": str(error)},
            ) from error
        if result is None:
            return {"changed": False, "summary": "There's too little in her memory to tidy."}
        return {"changed": result.changed, "summary": result.summary() or "Nothing needed changing."}

    hass.services.async_register(DOMAIN, "tidy_memory", tidy_memory, supports_response=SupportsResponse.OPTIONAL)

    async def undo_memory_tidy(call: ServiceCall) -> None:
        """The lena.undo_memory_tidy action: her memory as it was before her last tidy."""
        if not require_core(hass).undo_memory_tidy():
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_tidy_to_undo")

    hass.services.async_register(DOMAIN, "undo_memory_tidy", undo_memory_tidy, supports_response=SupportsResponse.NONE)

    async def snooze_worries(call: ServiceCall) -> dict[str, Any]:
        """The lena.snooze_worries action (the Snooze button on a display's worried banner): the chosen worries,
        or the ones worrying her now, don't worry her for a while. 0 minutes ends a snooze. Snoozing a door
        or a lock is about the house's safety, so a person may do it only if they may use Lena (an admin, or
        a user chosen in Who may use Lena); automations and scripts may.
        """
        core = require_core(hass)
        if call.context.user_id:
            user = await hass.auth.async_get_user(call.context.user_id)
            if not access.allowed(core, user):
                # Not Unauthorized: its 401 would read to the Lena app as a token Home Assistant refused.
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key="may_not_snooze")
        chosen = call.data.get("entity_id")
        if chosen and (unknown := [e for e in chosen if e not in core.worries]):
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="not_a_worry",
                translation_placeholders={"entities": ", ".join(unknown)},
            )
        done = core.snooze_worries(call.data["minutes"], chosen or None)
        return {"snoozed": core.snoozes(), "changed": done}

    hass.services.async_register(
        DOMAIN,
        "snooze_worries",
        snooze_worries,
        schema=probatio.Schema(
            {
                probatio.Required("minutes"): probatio.All(probatio.Coerce(float), probatio.Range(min=0, max=1440)),
                probatio.Optional("entity_id"): cv.entity_ids,
            }
        ),
        supports_response=SupportsResponse.OPTIONAL,
    )


async def async_migrate_entry(hass: HomeAssistant, entry: LenaConfigEntry) -> bool:
    """Moves an entry saved by an older Lena to what this one stores (migration.py)."""
    return await async_migrate(hass, entry)


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: LenaConfigEntry, device: dr.BaseDeviceEntry
) -> bool:
    """A display can be deleted in Home Assistant (a tablet you no longer use); it registers again if
    its app is still set up. Lena herself can't be.
    """
    if (display_id := display_id_of(device)) is None:
        return False
    if entry.state is ConfigEntryState.LOADED:
        display_settings.forget(entry.runtime_data, display_id)
    return True


async def async_remove_entry(hass: HomeAssistant, entry: LenaConfigEntry) -> None:
    """Lena is being removed: the voiceprints people taught her go with her, and how they usually sound."""
    await async_forget_all(hass)
    await tone.async_forget_all(hass)


async def async_unload_entry(hass: HomeAssistant, entry: LenaConfigEntry) -> None:
    """Unloads the entities; the core's own timers and listeners stop through the entry's unload callbacks.
    Raises if Home Assistant couldn't unload an entity. Her actions and web addresses stay, and say she isn't
    loaded until she is again.
    """
    await hass.config_entries.async_unload_platforms_or_raise(entry, PLATFORMS)
