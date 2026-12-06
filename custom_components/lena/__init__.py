"""Lena: her feelings, her memory and her tools for Home Assistant's voice assistants.

Sets up one Lena (there's only ever one), her Mood, Energy and Moment dropdowns, her memory
to-do list, the "Lena" choice under Control Home Assistant in a conversation agent, the
lena.feel, lena.add_event, lena.announce, lena.tidy_memory and lena.undo_memory_tidy actions and
the actions behind her newer tools (actions.py: timers, alarms, reminders, volume, correcting a memory,
the house's history), /api/lena/context for the Lena app, /api/lena/media for the app's
photo slideshow, /api/lena/display, where each Lena app registers as a display you can put in a room
(see displays.py), /api/lena/display/sync, where displays collect what they're asked to do and report what
they're doing (hub.py), /api/lena/display/briefing, where they ask whether to speak first (briefing.py), and
/api/lena/display/wake, where displays that heard her name decide which one answers (wake.py). Her Spoke
first and Routines sensors (routines.py) and her Do not disturb switch come with her, and what she knows
around the house (around.py: goodnight, celebrations, the seasons, the shopping list, upkeep, the photo on
the wall, nicknames).
"""

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv, device_registry as dr, entity_registry as er, llm
import probatio

from . import actions, assistant, events, tidy
from .around import AroundTheHouse
from .briefing import Briefings, LenaBriefingView
from .const import DOMAIN
from .core import LenaCore, load_catalog
from .displays import LenaDisplayView, display_id_of, displays
from .hub import Hub, LenaSyncView, TargetError
from .llm_api import LenaAPI, load_character
from .routines import Routines
from .view import LenaContextView, LenaMediaView
from .wake import Arbiter, LenaWakeView

PLATFORMS = [Platform.ASSIST_SATELLITE, Platform.SELECT, Platform.SENSOR, Platform.SWITCH, Platform.TODO]

type LenaConfigEntry = ConfigEntry[LenaCore]


async def async_setup_entry(hass: HomeAssistant, entry: LenaConfigEntry) -> None:
    """Starts Lena for this config entry: loads her feelings from feelings.yaml (in the executor, since
    it reads a file), starts the core that runs her day, then the entities, the views and the feel
    and add_event actions.
    """
    catalog = await hass.async_add_executor_job(load_catalog)
    core = LenaCore(hass, entry, catalog)
    core.character = await hass.async_add_executor_job(load_character)
    core.hub = Hub(hass, entry.entry_id)
    core.briefings = Briefings(hass)
    await core.briefings.async_load()
    core.arbiter = Arbiter(hass, core)
    core.routines = Routines(hass, core)
    core.around = AroundTheHouse(hass, core)
    await core.around.async_start()
    await core.async_start()
    await core.routines.async_start()
    # Up to 0.6.9 each display had an Announcement event entity; its Assist satellite does that now.
    entities = er.async_get(hass)
    for old in er.async_entries_for_config_entry(entities, entry.entry_id):
        if old.domain == "event":
            entities.async_remove(old.entity_id)
    entry.runtime_data = core
    hass.data[DOMAIN] = core

    entry.async_on_unload(core.async_stop)
    entry.async_on_unload(core.routines.async_stop)
    entry.async_on_unload(core.around.async_stop)
    entry.async_on_unload(llm.async_register_api(hass, LenaAPI(hass=hass, id="lena", name="Lena")))
    # Her API no longer carries Assist inside it: an agent an older setup made with only "Lena" ticked gets
    # Assist ticked beside her again (assistant.py).
    assistant.async_fix_agent_apis(hass)

    if not hass.data.get(f"{DOMAIN}_view"):
        hass.http.register_view(LenaContextView())
        hass.http.register_view(LenaMediaView())
        hass.http.register_view(LenaDisplayView())
        hass.http.register_view(LenaSyncView())
        hass.http.register_view(LenaBriefingView())
        hass.http.register_view(LenaWakeView())
        hass.data[f"{DOMAIN}_view"] = True

    async def feel(call: ServiceCall) -> None:
        """The lena.feel action: sets one of her moments by hand or from an automation. A name that
        isn't in feelings.yaml is an error the user sees, rather than a silent no-op.
        """
        current = hass.data.get(DOMAIN)
        moment = call.data["moment"]
        if current is None or not current.feel(moment, call.data.get("reason", "")):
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
    entry.async_on_unload(lambda: hass.services.async_remove(DOMAIN, "feel"))

    async def add_event(call: ServiceCall) -> dict:
        """The lena.add_event action: puts an event on a calendar from an automation or script,
        the same way her add_calendar_event tool does in Home Assistant. Returns what was added; a
        problem (an unknown calendar, a badly written time, the calendar refusing) is an error with
        a message she can act on.
        """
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
    entry.async_on_unload(lambda: hass.services.async_remove(DOMAIN, "add_event"))

    async def announce(call: ServiceCall) -> None:
        """The lena.announce action: says a message on the chosen displays, or the room's, or all of them
        when neither is chosen, after the announcement chime, optionally listening for an answer. Like
        assist_satellite.announce (which works on the displays too), but by room name and with no
        text-to-speech engine needed: she says it in her own voice.
        """
        try:
            if call.data.get("device_id") or call.data.get("room"):
                devices = core.hub.targets(device_ids=call.data.get("device_id"), room=call.data.get("room"))
            else:
                devices = core.hub.targets(device_ids=[d.id for d in displays(hass, entry.entry_id)] or None)
        except TargetError as error:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="no_such_display",
                translation_placeholders={"reason": str(error)},
            ) from error
        core.hub.send(
            devices, "announce", {"message": call.data["message"], "listen": call.data["listen"], "chime": True}
        )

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
    entry.async_on_unload(lambda: hass.services.async_remove(DOMAIN, "announce"))
    actions.register(hass, entry)

    async def tidy_memory(call: ServiceCall) -> dict:
        """The lena.tidy_memory action: she tidies her memory now (combining, clarifying, retiring) and
        says what changed. A problem (no AI Task, an answer that can't be used safely) is an error, and
        nothing changes.
        """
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
    entry.async_on_unload(lambda: hass.services.async_remove(DOMAIN, "tidy_memory"))

    async def undo_memory_tidy(call: ServiceCall) -> None:
        """The lena.undo_memory_tidy action: her memory as it was before her last tidy."""
        if not core.undo_memory_tidy():
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_tidy_to_undo")

    hass.services.async_register(DOMAIN, "undo_memory_tidy", undo_memory_tidy, supports_response=SupportsResponse.NONE)
    entry.async_on_unload(lambda: hass.services.async_remove(DOMAIN, "undo_memory_tidy"))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)


async def async_migrate_entry(hass: HomeAssistant, entry: LenaConfigEntry) -> bool:
    """Moves an entry saved by an older Lena to what this one stores (config_flow.LenaConfigFlow's VERSION and
    MINOR_VERSION). Nothing has changed since version 1.1, so there are no steps yet; an entry from a newer Lena
    (after a downgrade) can't be read, and Home Assistant says so instead of setting her up.
    """
    return entry.version == 1


async def async_remove_config_entry_device(hass: HomeAssistant, entry: LenaConfigEntry, device: dr.DeviceEntry) -> bool:
    """A display can be deleted in Home Assistant (a tablet you no longer use); it registers again if
    its app is still set up. Lena herself can't be.
    """
    return display_id_of(device) is not None


async def async_unload_entry(hass: HomeAssistant, entry: LenaConfigEntry) -> None:
    """Unloads the entities and forgets the core; the core's own timers and listeners stop through the
    entry's unload callbacks. Raises (and keeps the core) if Home Assistant couldn't unload an entity.
    """
    await hass.config_entries.async_unload_platforms_or_raise(entry, PLATFORMS)
    hass.data.pop(DOMAIN, None)
