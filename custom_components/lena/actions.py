"""The lena.* actions behind her newer tools, for automations and scripts: timers (Home Assistant's own, through its timer intents),
alarms, reminders, volume, the intercom, remembering (with who it's about and a day to come back to it),
correcting a memory, the house's history, starting a conversation, and emergencies (calling for help, answering,
rehearsing). Her tools in Assist call the same code directly (llm_api.py), except timers, which Assist has as its own
tools.

device_id is the display to act on; room, when given, picks the room's display instead.
"""

from collections.abc import Awaitable, Callable
from typing import Any

from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
import probatio

from . import abilities, access, brain, emergency, history, rooms
from .const import DOMAIN
from .core import LenaCore
from .hub import TargetError
from .runtime import require_core

TARGET = {
    probatio.Optional("device_id"): probatio.All(cv.ensure_list, [cv.string]),
    probatio.Optional("room"): cv.string,
}

# What the lena.history action answers. Her house_history tool has one more, why (reasons.py): it tells what's in the
# household's automations, which Home Assistant shows to administrators only, and any user may call an action.
HISTORY_QUESTIONS = ["last_change", "how_long", "what_happened"]

type Run = Callable[[LenaCore, dict[str, Any]], Any]


def register(hass: HomeAssistant) -> None:
    """Registers the actions once, when Home Assistant loads Lena (__init__.async_setup). Each finds the
    running core when it's called, and says so when Lena isn't loaded.
    """

    def add(name: str, schema: dict[Any, Any], run: Run, response: SupportsResponse) -> None:
        """One action: [run] gets the core and the action's data; what it can't do is an error the user sees."""

        async def handle(call: ServiceCall) -> dict[str, Any] | None:
            """Runs the action on the running core."""
            core = require_core(hass)
            try:
                result = run(core, dict(call.data))
                if isinstance(result, Awaitable):
                    result = await result
            except (abilities.AbilityError, history.HistoryError) as error:
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="action_failed",
                    translation_placeholders={"reason": str(error)},
                ) from error
            return result if response != SupportsResponse.NONE else None

        hass.services.async_register(DOMAIN, name, handle, schema=probatio.Schema(schema), supports_response=response)

    def where(d: dict[str, Any]) -> dict[str, Any]:
        return {"device_id": d.get("device_id"), "room": d.get("room")}

    optional = SupportsResponse.OPTIONAL
    add(
        "set_timer",
        {
            probatio.Required("seconds"): probatio.All(probatio.Coerce(int), probatio.Range(min=1)),
            probatio.Optional("label"): cv.string,
            **TARGET,
        },
        lambda core, d: abilities.set_timer(core, d["seconds"], d.get("label"), **where(d)),
        optional,
    )
    add(
        "set_alarm",
        {
            probatio.Required("time"): cv.string,
            probatio.Optional("day"): cv.string,
            probatio.Optional("repeat"): probatio.All(cv.ensure_list, [cv.string]),
            probatio.Optional("label"): cv.string,
            **TARGET,
        },
        lambda core, d: abilities.set_alarm(
            core, d["time"], d.get("label"), day=d.get("day"), repeat=d.get("repeat"), **where(d)
        ),
        optional,
    )
    add(
        "set_reminder",
        {
            probatio.Required("message"): cv.string,
            probatio.Optional("at"): cv.string,
            probatio.Optional("in_seconds"): probatio.All(probatio.Coerce(int), probatio.Range(min=1)),
            **TARGET,
        },
        lambda core, d: abilities.set_reminder(core, d["message"], d.get("at"), d.get("in_seconds"), **where(d)),
        optional,
    )
    add(
        "cancel_timer",
        {
            probatio.Optional("kind"): cv.string,
            probatio.Optional("label"): cv.string,
            probatio.Optional("all", default=False): cv.boolean,
            probatio.Optional("timer_id"): cv.string,
            **TARGET,
        },
        lambda core, d: abilities.cancel(
            core, d.get("kind"), d.get("label"), d["all"], timer_id=d.get("timer_id"), **where(d)
        ),
        optional,
    )
    add(
        "pause_timer",
        {probatio.Required("timer_id"): cv.string},
        lambda core, d: abilities.pause_timer(core, d["timer_id"], paused=True),
        optional,
    )
    add(
        "resume_timer",
        {probatio.Required("timer_id"): cv.string},
        lambda core, d: abilities.pause_timer(core, d["timer_id"], paused=False),
        optional,
    )
    add(
        "list_timers",
        {probatio.Optional("everywhere", default=False): cv.boolean, **TARGET},
        lambda core, d: abilities.list_countdowns(core, everywhere=d["everywhere"], **where(d)),
        SupportsResponse.ONLY,
    )
    add(
        "set_volume",
        {
            probatio.Optional("level"): probatio.All(probatio.Coerce(int), probatio.Range(min=0, max=100)),
            probatio.Optional("change"): probatio.In(["quieter", "louder"]),
            probatio.Optional("of", default="voice"): probatio.In(abilities.VOLUMES),
            **TARGET,
        },
        lambda core, d: abilities.set_volume(core, d.get("level"), d.get("change"), of=d["of"], **where(d)),
        optional,
    )
    add(
        "remember",
        {
            probatio.Required("fact"): cv.string,
            probatio.Optional("about"): cv.string,
            probatio.Optional("follow_up"): cv.string,
            probatio.Optional("kind"): probatio.In(list(brain.TOOL_KINDS)),
            probatio.Optional("by"): cv.string,
        },
        lambda core, d: remembered(core, d),
        optional,
    )
    add(
        "update_fact",
        {probatio.Required("old"): cv.string, probatio.Required("new"): cv.string},
        lambda core, d: abilities.update_fact(core, d["old"], d["new"]),
        optional,
    )
    add(
        "history",
        {
            probatio.Required("question"): probatio.In(HISTORY_QUESTIONS),
            probatio.Optional("name"): cv.string,
            probatio.Optional("state"): cv.string,
            probatio.Optional("hours"): probatio.All(
                probatio.Coerce(float), probatio.Range(min=0.1, max=history.MAX_HOURS)
            ),
        },
        lambda core, d: ask_history(hass, d),
        SupportsResponse.ONLY,
    )

    async def may(call: ServiceCall, refusal: str = "may_not_in_emergency") -> LenaCore:
        """The running core, for whoever may use Lena (an admin, or a user chosen in Who may use Lena; automations
        and scripts may): raising an alarm in every room, silencing one, or having a display listen isn't for every
        account. [refusal] is what the others are told.
        """
        core = require_core(hass)
        if call.context.user_id and not access.allowed(core, await hass.auth.async_get_user(call.context.user_id)):
            # Not Unauthorized: its 401 would read to the Lena app as a token Home Assistant refused.
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key=refusal)
        return core

    async def call_for_help(call: ServiceCall) -> None:
        """lena.call_for_help: for a panic button, a watch that noticed a fall, or your own automation."""
        core = await may(call)
        if not core.emergency.on:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="emergencies_off")
        core.emergency.call_for_help(call.data.get("person"), where=call.data.get("room"))

    async def answer_emergency(call: ServiceCall) -> dict[str, Any]:
        """lena.answer_emergency: the buttons on a display's emergency screen, and what's said to it ([text], which
        may be no answer at all: then nothing changes).
        """
        core = await may(call)
        answer = call.data.get("answer") or emergency.understood(call.data.get("text", ""))
        if answer is None:
            return {"understood": False, "reply": ""}
        user, device = call.context.user_id, call.data.get("device_id")
        # On a wall display, whoever's app is signed in isn't who's talking.
        who = None if device else core.person_for(user_id=user) if user else None
        return {"understood": True, "reply": await core.emergency.answer(answer, who, device)}

    async def rehearse_emergency(call: ServiceCall) -> dict[str, Any]:
        """lena.rehearse_emergency: all of it, saying that it's a rehearsal, and what's missing."""
        core = await may(call)
        try:
            return core.emergency.rehearse(call.data["kind"], call.data.get("room"))
        except ValueError as error:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="action_failed",
                translation_placeholders={"reason": str(error)},
            ) from error

    async def start_conversation(call: ServiceCall) -> dict[str, Any]:
        """lena.start_conversation: she starts one now, on the display chosen or in the room, and it listens."""
        core = await may(call, "may_not_start_conversation")
        try:
            devices = core.hub.targets(device_ids=call.data.get("device_id"), room=call.data.get("room"))
        except TargetError as error:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="no_such_display",
                translation_placeholders={"reason": str(error)},
            ) from error
        said = await core.chatting.start_now(rooms.in_turn(core, devices)[0])
        if said is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_conversation_now")
        return {"said": said}

    hass.services.async_register(
        DOMAIN,
        "start_conversation",
        start_conversation,
        schema=probatio.Schema(TARGET),
        supports_response=optional,
    )
    hass.services.async_register(
        DOMAIN,
        "call_for_help",
        call_for_help,
        schema=probatio.Schema({probatio.Optional("person"): cv.string, probatio.Optional("room"): cv.string}),
        supports_response=SupportsResponse.NONE,
    )
    hass.services.async_register(
        DOMAIN,
        "answer_emergency",
        answer_emergency,
        schema=probatio.Schema(
            {
                probatio.Optional("answer"): probatio.In(emergency.ANSWERS),
                probatio.Optional("text"): cv.string,
                probatio.Optional("device_id"): cv.string,
            }
        ),
        supports_response=optional,
    )
    hass.services.async_register(
        DOMAIN,
        "rehearse_emergency",
        rehearse_emergency,
        schema=probatio.Schema(
            {
                probatio.Optional("kind", default="smoke"): probatio.In(emergency.KINDS),
                probatio.Optional("room"): cv.string,
            }
        ),
        supports_response=optional,
    )


def remembered(core: LenaCore, d: dict[str, Any]) -> dict[str, Any]:
    """Saves a memory with its details (who it's about, a day to come back to it, its kind, who said it;
    by name, for "by") and says what was saved.
    """
    if not str(d.get("fact") or "").strip():
        raise abilities.AbilityError("Say what to remember")
    by = core.person_for(name=d["by"]) if d.get("by") else None
    item = core.remember(d["fact"], d.get("about"), d.get("kind"), d.get("follow_up"), by)
    return {"saved": item["summary"], **{k: item[k] for k in ("about", "follow_up", "kind", "by") if k in item}}


async def ask_history(hass: HomeAssistant, d: dict[str, Any]) -> dict[str, Any]:
    """One question about the house's history, by kind."""
    question = d["question"]
    if question == "what_happened":
        return await history.what_happened(hass, d.get("hours"))
    if not d.get("name"):
        raise history.HistoryError("Say what to look up (a door, a lock, a person)")
    if question == "last_change":
        days = int(d["hours"] // 24) if d.get("hours") else 7
        return await history.last_change(hass, d["name"], d.get("state"), max(1, days))
    return await history.how_long(hass, d["name"], d.get("state"), d.get("hours"))
