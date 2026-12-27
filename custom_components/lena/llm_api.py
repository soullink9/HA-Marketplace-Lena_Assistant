"""The "Lena" LLM API: who she is and what only she can do, beside Home Assistant's own Assist.

Her agent ticks two APIs under Control Home Assistant, in this order (her setup does it for you, see
assistant.py): Home Assistant's own **Assist** ("Device control"), which brings the exposed devices and the
tools to control them, and **Lena**, which brings only what's hers. Lena doesn't copy anything Assist
already does, so nothing is sent to the model twice.

Home Assistant joins the two prompts in the order they're ticked, each after a line of its own ('Follow
these instructions for tools from "assist" (...)'), so the model reads: the agent's one-line Instructions,
Assist's part (its rules and the device list), then hers:

1. A line saying that what follows is who she is in every reply, not only how to use her tools.
2. Her character (character.md), word for word.
3. Her context: the time, who's home, how she feels and what she remembers.
4. Her memory rules, and last the short reminder to call a tool before saying something's done. Hers
   comes after Assist's, so the reminder is the last thing the model reads before the conversation.

Her own tools: remember_fact, forget_fact, update_fact, record_feeling, house_history (also why something
happened, or didn't: reasons.py), set_alarm, set_reminder, cancel_alarm_or_reminder, list_alarms_and_reminders,
set_volume, announce, make_promise (tell them, or do something, when something happens: promises.py), household_chores (who did which chore, and whose turn it is: chores.py), emergency
(someone needs help now, or answers her during one: emergency.py; not with that switched off), tell_story (made up for
whoever's listening, and carried on another night: stories.py), play_game (a quiz, riddles, twenty questions, an animal
chain or hide and seek, by voice: games.py), when there's another room to talk with from here,
call_room (a two-way call between two displays: calls.py), when one of the displays can show what they ask for,
show_on_display (a camera, a dashboard, a room, the photos and so on, and closing them again: opening.py), when she takes over the household's daily habits (Configure >
What she does on her own), taken_over_tasks, when there's a calendar she may write to, add_calendar_event, when there
are cameras she may look at (Configure > Privacy and memory), look_at_camera and, on a device with a camera of its own,
look_at_this (what someone's showing her: showing.py) and add_from_paper (what was on a paper they showed her, once
they've said yes: papers.py). None of their names is one of Assist's, so Home Assistant gives them to the model as they
are, without a prefix. Timers are Assist's own tools, there for every Lena display (an Assist satellite with timers).
"""

from collections.abc import Awaitable
from pathlib import Path
from typing import Any

from homeassistant.components.conversation.chat_log import current_chat_log
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv, intent, llm
import probatio

from . import (
    abilities,
    actions,
    brain,
    calls,
    chores,
    emergency,
    events,
    feeling,
    games,
    history,
    opening,
    papers,
    promises,
    reasons,
    seeing,
    stories,
    takeover,
    tts,
)
from .const import DOMAIN, HOUSE_MOMENTS
from .core import LenaCore
from .runtime import require_core

# How each tool behaves, for whoever lists her tools (Home Assistant's MCP server passes these on to MCP
# clients). Home Assistant assumes the worst of a tool that says nothing: that it writes, destroys and reaches
# outside the house.
READS = llm.ToolAnnotations(read_only=True, destructive=False, idempotent=True, open_world=False)
ADDS = llm.ToolAnnotations(destructive=False, open_world=False)
SETS = llm.ToolAnnotations(destructive=False, idempotent=True, open_world=False)
CHANGES = llm.ToolAnnotations(destructive=True, open_world=False)
REMOVES = llm.ToolAnnotations(destructive=True, idempotent=True, open_world=False)


def checked(tool: llm.Tool, tool_input: llm.ToolInput) -> dict[str, Any]:
    """The model's arguments, run through the tool's own parameters, as Home Assistant's own tools do:
    Home Assistant hands a tool what the model wrote without checking it against them, so without this a
    range, a choice or a type in the schema is only advice (a negative or endless number of hours reached
    the recorder). What fails comes back to the model as an error it can fix (probatio.Invalid, which Home
    Assistant's chat log turns into one). Blank values (None, "") are left out, as Home Assistant does for
    intent tools, and a key the tool doesn't have is dropped, so a model filling in an empty optional or
    adding a stray key isn't refused for it.
    """
    given = {key: value for key, value in tool_input.tool_args.items() if not intent.is_blank_slot_value(value)}
    result: dict[str, Any] = tool.parameters.extend({}, extra=probatio.REMOVE_EXTRA)(given)
    return result


CHARACTER = Path(__file__).with_name("character.md")


def load_character() -> str:
    """Her character, word for word from character.md. Reads a file, so it runs in the executor."""
    return CHARACTER.read_text(encoding="utf-8").strip()


# The first line of her part. Home Assistant introduces every API's prompt as "instructions for tools",
# and hers comes after Assist's device list; this says the character that follows is her, always.
WHO_YOU_ARE = (
    "Everything from here on is you: who you are and how you talk in every reply, whether or not you use these tools."
)

SPOKEN = "You're talking through Home Assistant, so your replies are usually spoken aloud through the house's speakers."


def _core(hass: HomeAssistant) -> LenaCore:
    """The running core, looked up when a tool runs rather than passed in, because Home Assistant creates
    the API and its tools itself. An error when Lena isn't loaded (runtime.require_core).
    """
    return require_core(hass)


class RememberTool(llm.Tool):
    """remember_fact: she saves a fact to the shared memory (the Lena Memory to-do list), so every app
    knows it.
    """

    name = "remember_fact"
    title = "Remember a fact"
    annotations = ADDS
    integration = DOMAIN
    description = (
        "Save something to your memory, which is shared with the Lena app and the phone. Use it when someone "
        "asks you to remember something, or tells you a lasting fact that clearly matters. Also when someone says "
        "they're sick, slept badly or are having a hard day (kind rough_day, about: who), so you're gentler with them."
    )
    parameters = probatio.Schema(
        {
            probatio.Required(
                "fact", description="One short third-person statement saying who it's about, under fifteen words"
            ): cv.string,
            probatio.Optional("about", description="Optional. Who it's about: a person's or pet's name"): cv.string,
            probatio.Optional("follow_up", description="Optional. YYYY-MM-DD to ask how it went"): cv.string,
            probatio.Optional(
                "kind",
                description="Optional. hers for your own opinion or running joke; nickname to name a device or room (fact: the nickname, about: its exact name); rough_day while someone's having a bad day, until tomorrow",
            ): probatio.In(list(brain.TOOL_KINDS)),
        }
    )

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        """Saves the fact (with who it's about, a day to come back to it, and who said it, when known)
        and tells her what was saved.
        """
        core = _core(hass)
        args = checked(self, tool_input)
        item = core.remember(
            args["fact"],
            args.get("about"),
            args.get("kind"),
            args.get("follow_up"),
            core.asker(llm_context),
        )
        return llm.ToolResult(
            data={"saved": item["summary"], **{k: item[k] for k in ("about", "follow_up", "kind") if k in item}}
        )


class ForgetTool(llm.Tool):
    """forget_fact: removes the saved fact she was asked to forget, when it's clear which one."""

    name = "forget_fact"
    title = "Forget a fact"
    annotations = CHANGES
    integration = DOMAIN
    description = "Remove something from your memory when someone asks you to forget it."
    parameters = probatio.Schema(
        {
            probatio.Required(
                "fact",
                description=(
                    "What to forget, in a few words, or the memory's exact words. It's removed only when it's clear "
                    "which saved memory is meant; otherwise you get the closest ones back to ask which"
                ),
            ): cv.string,
        }
    )

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        """Forgets the memory meant when that's clear; otherwise removes nothing and gives back the
        closest few, so she asks which one instead of deleting the wrong memory for good. With nothing
        like it saved she says so, rather than claim to have forgotten something she never knew.
        """
        removed, choices = _core(hass).forget(checked(self, tool_input)["fact"])
        if removed:
            return llm.ToolResult(data={"forgot": removed})
        if choices:
            return llm.ToolResult(
                data={
                    "forgot": None,
                    "closest": list(choices),
                    "note": (
                        "Nothing was removed: it isn't clear which memory they mean. Ask them which one, "
                        "then call forget_fact again with that memory's exact words."
                    ),
                }
            )
        return llm.ToolResult(data={"forgot": None, "note": "Nothing like that was saved."})


class FeelTool(llm.Tool):
    """record_feeling: she sets a short-lived moment when something said to her genuinely lands
    (thanks, an insult, good news).
    """

    name = "record_feeling"
    title = "Record a feeling"
    annotations = SETS
    integration = DOMAIN
    description = (
        "Record how something the person just said or did made you feel. Use it only when it genuinely affects "
        "you: real thanks or praise, a kind or personal word, something funny, rudeness, or the same request yet "
        "again. Never for ordinary requests, at most once per reply, and don't mention using it."
    )

    def __init__(self, moments: list[str]) -> None:
        """Built per request with the moments she may set herself; the ones the house sets (Worried,
        Relieved, Delighted) are left out, so she can't fake or clear a worry.
        """
        self.parameters = probatio.Schema(
            {
                probatio.Required("moment", description="How it made you feel"): probatio.In(moments),
                probatio.Required(
                    "reason", description="What happened, in a few words, written to yourself"
                ): cv.string,
            }
        )

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        """Sets the moment and reason; false if the moment isn't one of hers."""
        args = checked(self, tool_input)
        ok = _core(hass).feel(args["moment"], args.get("reason", ""))
        return llm.ToolResult(data={"recorded": ok}, error=not ok)


class AddEventTool(llm.Tool):
    """add_calendar_event: puts an event on one of the house's calendars through calendar.create_event
    (Home Assistant's own tools can only read calendars). The work is in events.py, shared with the
    lena.add_event action for automations.
    """

    name = "add_calendar_event"
    title = "Add a calendar event"
    annotations = llm.ToolAnnotations(destructive=False)
    integration = DOMAIN
    description = (
        "Add an event to a calendar when someone asks you to put something on it, book it or remind them on a "
        "day. Times are the house's local time. For an all-day event give only dates; for anything at a time "
        "give the date and time. Say what you added only after this succeeds."
    )

    def __init__(self, calendars: list[str]) -> None:
        """Built per request with the calendars she may add to, so she can only name real ones."""
        self.parameters = probatio.Schema(
            {
                probatio.Required("calendar", description="The calendar's exact name"): probatio.In(calendars),
                probatio.Required("title", description="What it is, in a few words, e.g. Dentist"): cv.string,
                probatio.Required(
                    "start", description="2026-11-14 for all day, or 2026-11-14T15:30 at a time"
                ): cv.string,
                probatio.Optional(
                    "end",
                    description="Optional. For all day, the last day (2026-11-16); at a time, when it ends (2026-11-14T16:30). Without it: one day, or one hour",
                ): cv.string,
                probatio.Optional("location", description="Optional. Where it is"): cv.string,
                probatio.Optional("description", description="Optional. Any details worth keeping"): cv.string,
            }
        )

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        """Adds the event, or tells her what to fix (the error says how) so she can try once more. Its
        arguments aren't run through checked(): events.add_event checks them itself, more kindly (a calendar's
        name in any case, times it can read, an error saying what to change).
        """
        args = tool_input.tool_args
        if _core(hass).papers.unanswered(llm_context.device_id, current_chat_log.get()):
            return llm.ToolResult(data={"added": None, "error": papers.NOT_YET}, error=True)
        try:
            added = await events.add_event(
                hass,
                llm_context.context,
                args.get("calendar"),
                args.get("title", ""),
                args.get("start", ""),
                args.get("end"),
                args.get("location"),
                args.get("description"),
            )
        except events.EventError as error:
            return llm.ToolResult(data={"added": None, "error": str(error)}, error=True)
        return llm.ToolResult(data=added)


ROOM = 'Optional. The room, when they name one ("tell the kitchen", "remind the bedroom"); leave out to use the display you\'re talking through'


class _DisplayTool(llm.Tool):
    """A tool that acts on a display: the one in the room named, else the one she's talking through
    (Assist knows which device a question came from).
    """

    integration = DOMAIN

    def run(self, core: LenaCore, args: dict[str, Any], device_id: str | None) -> Any:
        """Does it on the display; what it returns is what the tool answers (or something to await)."""
        raise NotImplementedError

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        """Runs it, or tells her what's missing (which room, a time she can't read) so she can ask or fix it.
        A miss is marked as an error, which Home Assistant hands the model along with the words.
        """
        try:
            core = _core(hass)
            # Who's asking is worked out here, never taken from the model.
            args = {**checked(self, tool_input), "asked_by": core.asker(llm_context)}
            result = self.run(core, args, llm_context.device_id)
            if isinstance(result, Awaitable):
                result = await result
            return llm.ToolResult(data=result)
        except (abilities.AbilityError, history.HistoryError) as error:
            return llm.ToolResult(data={"done": False, "error": str(error)}, error=True)


class SetAlarmTool(_DisplayTool):
    """set_alarm: an alarm at a time of day."""

    name = "set_alarm"
    title = "Set an alarm"
    annotations = ADDS
    description = (
        "Set an alarm that rings on the display at the next time the clock shows that time, or on the day or the "
        "weekdays they name."
    )
    parameters = probatio.Schema(
        {
            probatio.Required("time", description="24-hour HH:MM, e.g. 06:45 or 19:00"): cv.string,
            probatio.Optional(
                "day", description="Optional. For one day they name: a weekday, tomorrow, or a date (YYYY-MM-DD)"
            ): cv.string,
            probatio.Optional(
                "repeat",
                description='Optional. For one that repeats: its weekdays, e.g. ["monday", "friday"]; ["every day"] '
                'and ["weekdays"] work too',
            ): probatio.All(cv.ensure_list, [cv.string]),
            probatio.Optional("label", description="Optional. What it's for"): cv.string,
            probatio.Optional("room", description=ROOM): cv.string,
        }
    )

    def run(self, core: LenaCore, args: dict[str, Any], device_id: str | None) -> Any:
        """Sets the alarm on the display she was asked on, or the room's."""
        return abilities.set_alarm(
            core, args["time"], args.get("label"), device_id, args.get("room"), args.get("day"), args.get("repeat")
        )


class SetReminderTool(_DisplayTool):
    """set_reminder: she says something on the display at a time, or after a while."""

    name = "set_reminder"
    title = "Set a reminder"
    annotations = ADDS
    description = (
        'Remind them of something: at a time ("at 7") or after a while ("in 20 seconds"). She says the '
        "message out loud on the display when it's time. Give either at or in_seconds. For something on a "
        "later day than next week, add a calendar event instead."
    )
    parameters = probatio.Schema(
        {
            probatio.Required(
                "message", description="What to remind them of, said to them, e.g. Time to flip the chicken"
            ): cv.string,
            probatio.Optional(
                "at",
                description="When: 24-hour HH:MM for the next time the clock shows it (19:00), or a date and time (2026-11-08T07:30)",
            ): cv.string,
            probatio.Optional("in_seconds", description="Or: how many seconds from now"): probatio.Coerce(int),
            probatio.Optional("room", description=ROOM): cv.string,
        }
    )

    def run(self, core: LenaCore, args: dict[str, Any], device_id: str | None) -> Any:
        """Sets the reminder on the display she was asked on, or the room's."""
        return abilities.set_reminder(
            core,
            args["message"],
            args.get("at"),
            args.get("in_seconds"),
            device_id,
            args.get("room"),
            args.get("asked_by"),
        )


class CancelReminderTool(_DisplayTool):
    """cancel_alarm_or_reminder: cancels her alarms or reminders (timers are Home Assistant's own tools)."""

    name = "cancel_alarm_or_reminder"
    title = "Cancel an alarm or reminder"
    annotations = REMOVES
    description = "Cancel an alarm or a reminder: the one named, or all of a kind. (For timers, use the timer tools.)"
    parameters = probatio.Schema(
        {
            probatio.Required("kind", description="alarm or reminder"): probatio.In(["alarm", "reminder"]),
            probatio.Optional("label", description="Optional. What it's for"): cv.string,
            probatio.Optional("all", description="True to cancel all of that kind"): cv.boolean,
            probatio.Optional("room", description=ROOM): cv.string,
        }
    )

    def run(self, core: LenaCore, args: dict[str, Any], device_id: str | None) -> Any:
        """Cancels a timer, an alarm or a reminder."""
        return abilities.cancel(
            core, args["kind"], args.get("label"), bool(args.get("all")), device_id, args.get("room")
        )


class ListRemindersTool(_DisplayTool):
    """list_alarms_and_reminders: what's set (timers are Home Assistant's own tools)."""

    name = "list_alarms_and_reminders"
    title = "List alarms and reminders"
    annotations = READS
    description = "What alarms and reminders are set, on this display or everywhere. (For timers, use the timer tools.)"
    parameters = probatio.Schema(
        {
            probatio.Optional("everywhere", description="True for every display in the house"): cv.boolean,
            probatio.Optional("room", description=ROOM): cv.string,
        }
    )

    def run(self, core: LenaCore, args: dict[str, Any], device_id: str | None) -> Any:
        """Lists the alarms and reminders that are set."""
        return abilities.list_countdowns(core, device_id, args.get("room"), bool(args.get("everywhere")), timers=False)


class SetVolumeTool(_DisplayTool):
    """set_volume: how loudly she speaks, or how loud alarms and timers ring."""

    name = "set_volume"
    title = "Set her volume"
    annotations = ADDS
    description = (
        "Change how loudly you speak on the display, or how loud its alarms and timers ring: a level, or quieter "
        "or louder."
    )
    parameters = probatio.Schema(
        {
            probatio.Optional("level", description="0 to 100"): probatio.Coerce(int),
            probatio.Optional("change", description="quieter or louder"): probatio.In(["quieter", "louder"]),
            probatio.Optional(
                "of", description="alarms for how loud alarms and timers ring; voice (the default) for how you speak"
            ): probatio.In(abilities.VOLUMES),
            probatio.Optional("room", description=ROOM): cv.string,
        }
    )

    def run(self, core: LenaCore, args: dict[str, Any], device_id: str | None) -> Any:
        """Sets the volume of the display she was asked on, or the room's."""
        return abilities.set_volume(
            core, args.get("level"), args.get("change"), device_id, args.get("room"), args.get("of", "voice")
        )


class AnnounceTool(_DisplayTool):
    """announce: the intercom."""

    name = "announce"
    title = "Announce in a room"
    annotations = ADDS
    description = (
        "Say something out loud on the display in another room, like an intercom (\"tell the kitchen dinner's "
        'ready"). With listen, she listens there for an answer and answers it herself.'
    )
    parameters = probatio.Schema(
        {
            probatio.Required("message", description="What to say there, as you'd say it to them"): cv.string,
            probatio.Required("room", description="The room to say it in"): cv.string,
            probatio.Optional("listen", description="True to listen for an answer after saying it"): cv.boolean,
        }
    )

    def run(self, core: LenaCore, args: dict[str, Any], device_id: str | None) -> Any:
        """Says a message on the room's displays."""
        return abilities.announce(core, args["message"], bool(args.get("listen")), None, args["room"])


class UpdateFactTool(_DisplayTool):
    """update_fact: corrects a memory in place."""

    name = "update_fact"
    title = "Correct a fact"
    annotations = CHANGES
    description = (
        'Correct something you remember when it\'s changed or was wrong ("<name> moved to the night shift"), '
        "instead of saving a second, conflicting memory."
    )
    parameters = probatio.Schema(
        {
            probatio.Required("old", description="The memory to change, in a few words"): cv.string,
            probatio.Required("new", description="What it should say now: one short third-person statement"): cv.string,
        }
    )

    def run(self, core: LenaCore, args: dict[str, Any], device_id: str | None) -> Any:
        """Changes one of her memories (only on a clear match)."""
        return abilities.update_fact(core, args["old"], args["new"])


class HistoryTool(_DisplayTool):
    """house_history: what happened in the house (history.py), and why (reasons.py)."""

    name = "house_history"
    title = "Look up the house's history"
    annotations = READS
    description = (
        "Look back at the house's history: when something last happened (\"when did the garage door last "
        'open?"), how long something lasted ("how long was the back door open?"), or what happened today '
        '("what did I miss?": people coming and going, doors, locks, alarms). And why something happened or didn\'t: '
        '"why did the lamp turn on?", "why didn\'t the hall light come on?", "what does the night automation do?". why '
        "reads the household's automations and their blueprints and what they really did, so always use it for that "
        "instead of guessing, and tell them the reason in a sentence or two, in everyday words."
    )
    parameters = probatio.Schema(
        {
            probatio.Required("question", description="last_change, how_long, what_happened or why"): probatio.In(
                [*actions.HISTORY_QUESTIONS, "why"]
            ),
            probatio.Optional(
                "name",
                description="What to look up, by its name in the home. Always give it, except for what_happened. For why: the thing that changed or didn't, or the automation they ask about, such as bedtime automation",
            ): cv.string,
            probatio.Optional(
                "state", description="Optional. The state asked about: open, on, home, locked"
            ): cv.string,
            probatio.Optional(
                "at", description="Optional, for why. Around when it happened, if they said: 24-hour HH:MM"
            ): cv.string,
            # The same range as the lena.history action (checked() applies it).
            probatio.Optional(
                "hours", description="Optional. How far back, in hours (up to 720); today by default"
            ): probatio.All(probatio.Coerce(float), probatio.Range(min=0.1, max=history.MAX_HOURS)),
        }
    )

    def run(self, core: LenaCore, args: dict[str, Any], device_id: str | None) -> Any:
        """Answers from the house's history, and for why, from its automations too."""
        if args["question"] == "why":
            return reasons.why(core, args.get("name"), args.get("state"), args.get("at"), args.get("hours"))
        return actions.ask_history(core.hass, args)


class PromiseTool(llm.Tool):
    """make_promise: telling them, or doing something, once, when something happens (promises.py)."""

    name = "make_promise"
    title = "Make a promise"
    annotations = CHANGES
    integration = DOMAIN
    description = (
        'Promise to tell them, or to do something, once, when something happens: "tell me when Sam gets home", "let '
        'me know when the washer is done", "if it rains, close the blinds", "tell me if the freezer goes above -10". '
        "You watch for it by yourself, even hours later, do it, and tell them. Only for something that happens in the "
        "house or outside: for a time or after a while, use set_reminder or a timer. cancel: they don't need it any "
        "more. list: what you've promised."
    )
    parameters = probatio.Schema(
        {
            probatio.Required("action", description="make, cancel or list"): probatio.In(["make", "cancel", "list"]),
            probatio.Optional(
                "watch",
                description="What to watch: a person's name, everyone, weather, or the exact name of a thing in the home",
            ): cv.string,
            probatio.Optional(
                "becomes",
                description="What it must become: home, away, open, closed, on, off, finished, rain, snow, above 25, below 10",
            ): cv.string,
            probatio.Optional(
                "message", description="What you'll say to them when it happens, e.g. Sam just got home"
            ): cv.string,
            probatio.Optional(
                "do", description="Optional. What to do when it happens: turn_on, turn_off, open or close"
            ): probatio.In(promises.SERVICES),
            probatio.Optional(
                "things", description="With do: what to do it to, by name (Living room blinds)"
            ): probatio.All(cv.ensure_list, [cv.string]),
            probatio.Optional(
                "days", description="Optional. How many days to keep it; 1 if left out, up to 30"
            ): probatio.Coerce(float),
            probatio.Optional("which", description="For cancel: which one, in a few words, or all"): cv.string,
        }
    )

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        """Makes, cancels or lists; what can't be promised comes back as an error saying why."""
        args = checked(self, tool_input)
        core = _core(hass)
        mine = core.promises
        if args["action"] == "cancel" and (dropped := mine.cancel(args.get("which") or args.get("watch") or "")):
            return llm.ToolResult(data={"cancelled": list(dropped)})
        if args["action"] != "make":  # listing, or cancelling one that isn't there: these are
            listed = [mine.describe(p) for p in mine.open()]
            return llm.ToolResult(data={"promises": list(listed)}, error=args["action"] == "cancel")
        try:
            if not args.get("watch") or not args.get("becomes"):
                raise promises.PromiseError("Say what to watch, and what it must become")
            made = mine.make(
                args["watch"],
                args["becomes"],
                args.get("message"),
                args.get("do"),
                args.get("things"),
                args.get("days", 1),
                core.asker(llm_context),
                llm_context.device_id,
            )
        except (promises.PromiseError, history.HistoryError) as error:
            return llm.ToolResult(data={"promised": False, "error": str(error)}, error=True)
        return llm.ToolResult(data=made)


class ChoresTool(llm.Tool):
    """household_chores: who did which chore, and whose turn is next (chores.py)."""

    name = "household_chores"
    title = "Household chores"
    annotations = CHANGES
    integration = DOMAIN
    description = (
        "The household's chores: who did what when, and whose turn it is. done: someone says they did one (\"I fed "
        'Yuki", "Sam took the trash out"), also one you don\'t know yet. set_up: they want you to keep track of one, '
        'say who takes turns, or when it\'s due ("Alex and Sam take turns with the dishes", "the plants need water '
        'every three days"). undo: the last time noted was a mistake. remove: stop keeping track of it. For telling '
        "whether something was done or whose turn it is, you already have the list."
    )
    parameters = probatio.Schema(
        {
            probatio.Required("action", description="done, set_up, undo or remove"): probatio.In(
                ["done", "set_up", "undo", "remove"]
            ),
            probatio.Required(
                "chore", description="The chore's name from your list, or a few words for a new one: feed Yuki"
            ): cv.string,
            probatio.Optional(
                "who", description="For done: who did it, by name; leave out when it's the person talking to you"
            ): cv.string,
            probatio.Optional("turns", description="For set_up: the people who take turns, in order"): probatio.All(
                cv.ensure_list, [cv.string]
            ),
            probatio.Optional("times", description="For set_up: when it's due, 24-hour HH:MM"): probatio.All(
                cv.ensure_list, [cv.string]
            ),
            probatio.Optional(
                "days", description="For set_up: on which weekdays, by name; leave out for every day"
            ): probatio.All(cv.ensure_list, [cv.string]),
            probatio.Optional("every_days", description="For set_up: or, due every so many days"): probatio.All(
                probatio.Coerce(int), probatio.Range(min=1, max=365)
            ),
        }
    )

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        """Notes, sets up, undoes or removes; what's unclear comes back as an error saying what to ask."""
        args = checked(self, tool_input)
        core = _core(hass)
        kept, name, asker = core.chores, args["chore"], core.asker(llm_context)
        try:
            if args["action"] == "done":
                return llm.ToolResult(data=kept.done(name, args.get("who"), asker))
            if args["action"] == "undo":
                return llm.ToolResult(data=kept.undo(name))
            if args["action"] == "remove":
                return llm.ToolResult(data={"removed": kept.remove(name)})
            return llm.ToolResult(
                data=kept.set_up(
                    name, args.get("turns"), args.get("times"), args.get("days"), args.get("every_days"), asker
                )
            )
        except chores.ChoreError as error:
            return llm.ToolResult(data={"done": False, "error": str(error)}, error=True)


class EmergencyTool(llm.Tool):
    """emergency: calling for help, answering her during an emergency, and rehearsing (emergency.py). The short ways
    of saying it ("help", "we're okay") don't come this far: they're understood without the model.
    """

    name = "emergency"
    title = "Emergency"
    annotations = CHANGES
    integration = DOMAIN
    description = (
        "For real danger to people, right now. call_for_help: someone says that they or somebody else is hurt, has "
        "fallen, is trapped, or needs people to come at once; you then sound the alarm in every room and on every "
        "phone. Do it straight away, without asking first; but never for help with a task, a question or a story. "
        "okay, need_help and false_alarm: their answer while there's an emergency going on. rehearse: they ask you to "
        "practise or test it, like a fire drill. You can't call emergency services: say so, they have to."
    )
    parameters = probatio.Schema(
        {
            probatio.Required(
                "action", description="call_for_help, okay, need_help, false_alarm or rehearse"
            ): probatio.In(["call_for_help", *emergency.ANSWERS, "rehearse"]),
            probatio.Optional(
                "kind", description="For rehearse: gas, smoke, carbon_monoxide, help or water; smoke if left out"
            ): probatio.In(emergency.KINDS),
        }
    )

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        """Calls, answers or rehearses, and says what she did."""
        args = checked(self, tool_input)
        core = _core(hass)
        who, device_id = core.asker(llm_context), llm_context.device_id
        if args["action"] == "call_for_help":
            core.emergency.call_for_help(who, device_id)
            return llm.ToolResult(data={"calling": "every room and every phone", "say": emergency.CANNOT_CALL})
        if args["action"] == "rehearse":
            try:
                return llm.ToolResult(data=core.emergency.rehearse(args.get("kind", "smoke")))
            except ValueError as error:
                return llm.ToolResult(data={"error": str(error)}, error=True)
        return llm.ToolResult(data={"told": await core.emergency.answer(args["action"], who, device_id)})


class ShowTool(llm.Tool):
    """show_on_display: puts one of the app's own screens on a display, or takes it off again (opening.py). Only there
    for someone talking to her through a device, so an automation never opens anything.
    """

    name = "show_on_display"
    title = "Show something on a display"
    annotations = SETS
    integration = DOMAIN
    description = (
        "Put something on the screen of the display they're talking to you on, or of another display in the house, when "
        'they ask to see it, in whatever words: a camera\'s live picture ("bring up the back yard camera", "let me see '
        "who's out front\"), all the cameras, a dashboard, a room's page with its lights and devices, the photos, the big "
        'clock, their timers and alarms, or your settings. Also to change it ("a different one", "the driveway instead") '
        'or to take it off again ("stop showing that"). Only when they ask, never on your own. It only shows it to them: '
        "you don't see the picture yourself, so to find out or tell them what a camera sees, use look_at_camera instead. "
        "It never opens doors, garages, gates, blinds or curtains, plays music or switches anything: that's Home "
        "Assistant's tools. If it's refused, tell them why; you can't switch the cameras on for a display yourself."
    )
    parameters = probatio.Schema(
        {
            probatio.Required(
                "what",
                description="camera (one of them, by name), cameras (all of them), page (a dashboard, by name), room (a "
                "room's page, by name), photos, clock, timers, settings, home (the normal home page), or close (take what's "
                "showing off the screen)",
            ): probatio.In([*opening.KINDS, opening.CLOSE]),
            probatio.Optional(
                "name", description="Which camera, dashboard or room, as they called it. Leave out for the others"
            ): cv.string,
            probatio.Optional(
                "display",
                description='Only when they ask for another display than this one: its room or name ("living room TV")',
            ): cv.string,
        }
    )

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        """Sends it to the display, or tells her why it can't be shown."""
        args = checked(self, tool_input)
        if not llm_context.device_id:
            return llm.ToolResult(data={"showing": False, "error": "Nobody is at a display"}, error=True)
        try:
            done = _core(hass).opening.for_model(
                llm_context.device_id, args["what"], args.get("name"), args.get("display")
            )
        except opening.OpenError as error:
            return llm.ToolResult(data={"showing": False, "error": str(error)}, error=True)
        return llm.ToolResult(data=done)


class StoryTool(llm.Tool):
    """tell_story: a story made up for whoever's listening, told on a display a part at a time and carried on another
    night (stories.py).
    """

    name = "tell_story"
    title = "Tell a story"
    annotations = CHANGES
    integration = DOMAIN
    description = (
        "Tell a story you make up for them, aloud: whenever someone asks for a story or a bedtime story, wants the one "
        "from last night to go on, or can't sleep and would like one. Don't write the story yourself: this thinks it "
        "up, tells it after your answer, and remembers where it got to, for every listener. tell: starts one, or goes "
        "on with theirs. change: while you're telling one, they'd like something in it or a different turn (\"can there "
        'be a dragon?", "make it funnier"). stop: they\'ve had enough of it. forget: they never want that one again.'
    )
    parameters = probatio.Schema(
        {
            probatio.Required("action", description="tell, change, stop or forget"): probatio.In(
                ["tell", "change", "stop", "forget"]
            ),
            probatio.Optional(
                "for_whom",
                description="Optional. The names of who's listening, when they say it. Leave it out for the one asking",
            ): probatio.All(cv.ensure_list, [cv.string]),
            probatio.Optional(
                "age", description="Optional. Their age in years, when someone just said it"
            ): probatio.All(probatio.Coerce(int), probatio.Range(min=1, max=120)),
            probatio.Optional(
                "about",
                description="Optional. What they'd like in it, in their words, or where they fell asleep last time",
            ): cv.string,
            probatio.Optional(
                "new", description="Optional. true for a new story instead of going on with theirs"
            ): cv.boolean,
            probatio.Optional(
                "minutes", description="Optional. How long, when they say: 3 for a short one, 12 for a long one"
            ): probatio.All(
                probatio.Coerce(float), probatio.Range(min=stories.LEAST_MINUTES, max=stories.MOST_MINUTES)
            ),
            probatio.Optional(
                "bedtime",
                description="Optional. true when it's to fall asleep to (she then winds down with the lights), false when it isn't",
            ): cv.boolean,
            probatio.Optional(
                "room", description="Optional. The room to tell it in, when it isn't this one (Mia's room)"
            ): cv.string,
        }
    )

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        """Starts, changes, ends or forgets one, and tells her what to say to that."""
        args = checked(self, tool_input)
        core = _core(hass)
        device_id, about = llm_context.device_id, args.get("about", "")
        try:
            if args["action"] == "stop":
                return llm.ToolResult(data=core.stories.stop(device_id))
            if args["action"] == "forget":
                titles = core.stories.forget(args.get("for_whom", []), core.asker(llm_context))
                return llm.ToolResult(data={"forgot": [*titles]})
            if args["action"] == "change":
                return llm.ToolResult(data=core.stories.change(device_id, about))
            return llm.ToolResult(
                data=core.stories.begin(
                    device_id,
                    core.asker(llm_context),
                    room=args.get("room"),
                    listeners=args.get("for_whom"),
                    age=args.get("age"),
                    about=about,
                    new=args.get("new", False),
                    minutes=args.get("minutes"),
                    bedtime=args.get("bedtime"),
                )
            )
        except stories.StoryError as error:
            return llm.ToolResult(data={"told": False, "error": str(error)}, error=True)


class GameTool(llm.Tool):
    """play_game: a game by voice, whose questions, turns and score are kept for her (games.py)."""

    name = "play_game"
    title = "Play a game"
    annotations = ADDS
    integration = DOMAIN
    description = (
        "Play a game with them out loud, whenever someone wants to play, a quiz, trivia or a riddle. Never run one "
        "yourself, not even twenty questions or guessing what they're thinking of: only this has the questions and the "
        "answers, keeps the turns and the score, and shows it on the display, so nothing's in a game until you've called "
        "it. start: begins a game, as soon as you know which. When they only say they'd like to play, ask which one "
        "first, naming a few. turn: someone said something that belongs to the game that's on: an answer, a guess, hint, "
        "skip, or that they'd like to go on with it. stop: they've had enough. Games: quiz; riddles; twenty_questions "
        '("let\'s play twenty questions": you think of something and they find out what); guess_theirs ("I\'m thinking of '
        'an animal", "guess what I\'m thinking of": they think of something and you find out what); animal_chain (you '
        "and they take turns naming animals, each starting with the last letter of the one before); hide_and_seek "
        '("find Lena": you hide on one of the displays in the house, and they go and look for you).'
    )
    parameters = probatio.Schema(
        {
            probatio.Required("action", description="start, turn or stop"): probatio.In(["start", "turn", "stop"]),
            probatio.Optional("game", description="For start: which one"): probatio.In(games.KINDS),
            probatio.Optional(
                "players",
                description="For start, optional. The names of who's playing, or of the teams, when they say them: you "
                "then go around, and each has a score",
            ): probatio.All(cv.ensure_list, [cv.string]),
            probatio.Optional(
                "level",
                description="For start, optional. easy for young children, hard when they ask for it; leave it out for the "
                "family together",
            ): probatio.In(games.LEVELS),
            probatio.Optional(
                "about", description="For a quiz, optional. What it's about, when they say: animals, space, food"
            ): cv.string,
            probatio.Optional(
                "how_many", description="For a quiz or riddles, optional. How many, when they say"
            ): probatio.All(probatio.Coerce(int), probatio.Range(min=1, max=games.MOST_QUESTIONS)),
            probatio.Optional("said", description="For turn: exactly what they said"): cv.string,
        }
    )

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        """Starts one, passes on what was said in it, or ends it; and tells her what to say, word for word."""
        args = checked(self, tool_input)
        playing, device_id = _core(hass).games, llm_context.device_id
        try:
            if args["action"] == "start":
                say = playing.start(
                    args.get("game", games.QUIZ),
                    device_id,
                    args.get("players"),
                    args.get("level"),
                    args.get("about"),
                    args.get("how_many"),
                )
            elif args["action"] == "turn":
                say = await playing.turn(args.get("said", ""), device_id)
            else:
                say = playing.stop(device_id)
        except games.GameError as error:
            return llm.ToolResult(data={"playing": False, "error": str(error)}, error=True)
        return llm.ToolResult(
            data={"say": say, "how": "Say exactly this, word for word and all of it, and add nothing: it's all there."}
        )


class TakenOverTool(llm.Tool):
    """taken_over_tasks: what she does herself from the household's daily habits (takeover.py)."""

    name = "taken_over_tasks"
    title = "The tasks you've taken over"
    annotations = CHANGES
    integration = DOMAIN
    description = (
        "The things you do yourself: habits the household did by hand every day (dimming a light, the heating at "
        "night), and what you look after on your own (closing up when everyone leaves, the blinds on hot days, "
        "dimming before bedtime, empty rooms, a lamp for the pet, gentle mornings, the heating while a window's "
        "open). list: what you take care of. start: someone said yes to your offer, or wants one back on. stop: "
        'someone wants to do it themselves ("stop doing the kitchen light", "stop closing up", or "no thanks" to '
        "your offer)."
    )
    parameters = probatio.Schema(
        {
            probatio.Required("action", description="list, start or stop"): probatio.In(["list", "start", "stop"]),
            probatio.Optional(
                "name",
                description="Which one (for start and stop): the thing's name (kitchen light) or what it is (closing up)",
            ): cv.string,
        }
    )

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        """Lists, starts or stops; a name that matches nothing comes back as an error with the list."""
        args = checked(self, tool_input)
        result = takeover.tool(_core(hass), args["action"], args.get("name"))
        return llm.ToolResult(data=result, error=result.get("done") is False)


class LookTool(llm.Tool):
    """look_at_camera: a still picture from one of the cameras she may look at (Configure > Privacy and memory),
    described by llama-server (seeing.py). The picture goes only to the llama-server her agent already uses.
    """

    name = "look_at_camera"
    title = "Look at a camera"
    annotations = llm.ToolAnnotations(read_only=True, destructive=False, idempotent=False, open_world=False)
    integration = DOMAIN
    description = (
        "Look at the house's cameras right now and find out what they show: whether anyone or any pet is there "
        "and what's happening. Leave out camera to look at every camera at once: do that straight away, without "
        "asking first, whenever someone asks whether anyone's in the house, where someone or a pet is, or what's "
        'going on at home. Name one camera to check one room ("is the dog in the kitchen?", "who\'s at the front '
        'door?"). Presence and motion sensors only say something moved; this shows who or what is there. You get '
        "a description of a still picture taken just now; you can't tell who a person is from it."
    )

    def __init__(self, cameras: list[str]) -> None:
        """Built per request with the cameras she may look at, so she can only name those."""
        self.parameters = probatio.Schema(
            {
                probatio.Optional(
                    "camera", description="Optional. One camera's exact name; leave out to look at every camera"
                ): probatio.In(cameras),
                probatio.Optional(
                    "question", description="Optional. What they want to know, in a few words"
                ): cv.string,
            }
        )

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        """Looks at one camera, or every camera, or tells her why she couldn't (no picture, a model that can't
        see pictures).
        """
        args = checked(self, tool_input)
        found = _core(hass).seeing
        try:
            if camera := args.get("camera"):
                return llm.ToolResult(data=await found.look(camera, args.get("question")))
            return llm.ToolResult(data=await found.look_everywhere(args.get("question")))
        except seeing.LookError as error:
            return llm.ToolResult(data={"looked": False, "error": str(error)}, error=True)


class ShownTool(llm.Tool):
    """look_at_this: a picture of what someone's showing her, from the camera of the device they're talking to her
    on (showing.py). Only there when that device has one she may use.
    """

    name = "look_at_this"
    title = "Look at what you're shown"
    annotations = llm.ToolAnnotations(read_only=True, destructive=False, idempotent=False, open_world=False)
    integration = DOMAIN
    description = (
        "Look through the camera of the display or phone they're talking to you on, at what they're holding up or "
        'pointing it at: "what\'s wrong with this plant?", "is this milk still good?", "what does this letter '
        'say?", "help me with this homework", "can you take care of this?". Use it straight away when they ask about something you\'d have to see: '
        "the screen shows them the camera, counts down and takes one picture. Only when they ask you to look at "
        "something, never on your own and never to find out who's there. You get a description of the picture. It "
        "isn't one of the house's cameras. A paper with dates or a list on it comes back sorted as well, to add once "
        "they've said yes."
    )
    parameters = probatio.Schema(
        {
            probatio.Required(
                "question", description="What they want to know, with anything they said about what they're showing"
            ): cv.string,
            probatio.Optional(
                "paper",
                description="Optional. True for a flyer, invitation, appointment card, letter or list, or when they want what's on it taken care of",
            ): cv.boolean,
        }
    )

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        """Looks, or tells her why there's no picture (closed, not allowed, a model that can't see pictures)."""
        args = checked(self, tool_input)
        try:
            return llm.ToolResult(
                data=await _core(hass).showing.look(
                    llm_context.device_id, args["question"], args.get("paper", False), current_chat_log.get()
                )
            )
        except seeing.LookError as error:
            return llm.ToolResult(data={"looked": False, "error": str(error)}, error=True)


class CallTool(llm.Tool):
    """call_room: a two-way call from the display or phone they're talking to her on to a display in another room
    (calls.py). Only there when there's a room to call from that device, so it's never offered to an automation.
    """

    name = "call_room"
    title = "Call another room"
    annotations = ADDS
    integration = DOMAIN
    description = (
        "Call another room of the house, so whoever's here and whoever's there can talk with each other through the "
        'two displays, like a phone call: "call the kitchen", "can I talk to Mia in her room?", "video call the '
        'office". The display there rings and someone has to answer it. Only when they ask to call or talk with '
        "someone, never on your own, and never to listen in or see what's going on somewhere. To only pass something "
        "on (\"tell the kids dinner's ready\") use announce instead. It can't call phone numbers or people outside the "
        "house."
    )

    def __init__(self, rooms: list[str]) -> None:
        """Built per request with the rooms that can be called from here, so she can only name those."""
        self.parameters = probatio.Schema(
            {
                probatio.Required("room", description="The room to call, by its exact name"): probatio.In(rooms),
                probatio.Optional(
                    "video", description="true only when they ask for a video call or want to see each other"
                ): cv.boolean,
                probatio.Optional(
                    "anyway",
                    description="true only after you told them it should be quiet there now and they said to ring anyway",
                ): cv.boolean,
            }
        )

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        """Has their display open its call screen, which makes the room ring, or tells her why it can't."""
        args = checked(self, tool_input)
        core = _core(hass)
        try:
            core.calls.ask(
                llm_context.device_id,
                args["room"],
                args.get("video", False),
                args.get("anyway", False),
                core.asker(llm_context),
            )
        except calls.CallError as error:
            return llm.ToolResult(data={"calling": False, "error": str(error)}, error=True)
        return llm.ToolResult(
            data={
                "calling": args["room"],
                "note": "It rings there as soon as you've finished speaking. Say only that you're calling, in a few "
                "words, and ask nothing. You don't know yet whether anyone will answer.",
            }
        )


class PaperTool(llm.Tool):
    """add_from_paper: what was on a paper someone showed her, onto the calendar and the shopping list, once they've
    said yes (papers.py). There beside look_at_this, when there's a calendar or a list to add to.
    """

    name = "add_from_paper"
    title = "Add what was on a paper"
    annotations = llm.ToolAnnotations(destructive=False)
    integration = DOMAIN
    description = (
        "Put what was on the paper they showed you on the calendar and the shopping list. Only after you've told them "
        "what's on it and they've said yes. Leave out dates and things to add all of it; when they want only part of "
        "it, give the numbers they want. Say what you added only after this succeeds."
    )

    def __init__(self, calendars: list[str]) -> None:
        """Built per request with the calendars she may add to, as for add_calendar_event."""
        numbers = probatio.All(cv.ensure_list, [probatio.Coerce(int)])
        self.parameters = probatio.Schema(
            {
                probatio.Optional("dates", description="Optional. The numbers of the dates they want"): numbers,
                probatio.Optional("things", description="Optional. The numbers of the things they want"): numbers,
                **(
                    {
                        probatio.Optional(
                            "calendar",
                            description="The calendar's exact name; ask them which when there's more than one and it isn't clear",
                        ): probatio.In(calendars)
                    }
                    if calendars
                    else {}
                ),
            }
        )

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        """Adds it, or tells her why not (nobody has said yes yet, no paper, which calendar)."""
        args = checked(self, tool_input)
        try:
            return llm.ToolResult(
                data=await _core(hass).papers.add(
                    llm_context.device_id,
                    current_chat_log.get(),
                    llm_context.context,
                    args.get("dates"),
                    args.get("things"),
                    args.get("calendar"),
                )
            )
        except papers.PaperError as error:
            return llm.ToolResult(data={"added": None, "error": str(error)}, error=True)


class NormalTool(llm.Tool):
    """thats_normal: what she noticed as unusual is normal here, or someone wants to hear about it after all
    (unusual.py). There only while there's something to say it about.
    """

    name = "thats_normal"
    title = "That's normal here"
    annotations = SETS
    integration = DOMAIN
    description = (
        "Stop mentioning something you noticed as not like usual, when they say that it's normal, that it's fine or "
        "not to mention it. With again, start mentioning it again when they ask for that. Say so only after this "
        "succeeds."
    )

    def __init__(self, about: list[str]) -> None:
        """Built per request with what she noticed and what she keeps quiet about."""
        self.parameters = probatio.Schema(
            {
                probatio.Required("about", description="Which one, exactly as listed"): probatio.In(about),
                probatio.Optional("again", description="true to start mentioning it again"): cv.boolean,
            }
        )

    async def async_call(
        self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext
    ) -> llm.ToolResult:
        """Keeps quiet about it from now on, or no longer."""
        args = checked(self, tool_input)
        unusual = _core(hass).unusual
        about = args["about"]
        if args.get("again"):
            if key := unusual.left_alone().get(about):
                unusual.watch_again(key)
            return llm.ToolResult(data={"mentioning_again": about})
        if finding := unusual.about_now().get(about):
            unusual.thats_normal(finding)
        return llm.ToolResult(data={"not_mentioning": about})


class LenaAPI(llm.API):
    """Who she is and what only she can do, for a conversation agent that also has Assist ticked: her
    character, her context and her own tools (see the top of this file for how the two fit together).
    """

    async def async_get_api_instance(self, llm_context: llm.LLMContext) -> llm.APIInstance:
        """Her character, then her context (time, home, feelings, memory), ending with the reminder to call
        a tool before saying something's done; and her own tools, for one conversation.
        """
        core = _core(self.hass)
        moments = [m for m in core.catalog.moments if m not in HOUSE_MOMENTS]
        tools: list[llm.Tool] = [
            RememberTool(),
            ForgetTool(),
            UpdateFactTool(),
            HistoryTool(),
            SetAlarmTool(),
            SetReminderTool(),
            CancelReminderTool(),
            ListRemindersTool(),
            SetVolumeTool(),
            AnnounceTool(),
            PromiseTool(),
            ChoresTool(),
            StoryTool(),
            GameTool(),
        ]
        if rooms := core.calls.rooms(llm_context.device_id):
            tools.append(CallTool(rooms))
        if core.opening.can(llm_context.device_id):
            tools.append(ShowTool())
        if core.emergency.on:
            tools.append(EmergencyTool())
        if core.takeover.on:
            tools.append(TakenOverTool())
        if about := sorted({*core.unusual.about_now(), *core.unusual.left_alone()}):
            tools.append(NormalTool(about))
        if moments:
            tools.append(FeelTool(moments))
        if cameras := sorted(core.seeing.camera_names()):
            tools.append(LookTool(cameras))
        if core.showing.can_look(llm_context.device_id):
            tools.append(ShownTool())
            if core.papers.can_add():
                tools.append(PaperTool(sorted(events.writable_calendars(self.hass))))
        calendars = sorted(events.writable_calendars(self.hass))
        if calendars:
            tools.append(AddEventTool(calendars))
        # Who's talking (by their voice or the signed-in Home Assistant user, core.asker) and through which device
        # (a display or any voice satellite), for who and where in her context.
        person = core.asker(llm_context)
        core.talked(person, llm_context.device_id)
        log = current_chat_log.get()
        # With several people it's for all of them, whoever spoke last (together.py).
        together = core.together.people(llm_context.device_id) if core.together.noted(log) else []
        if together:
            person = None
        # Someone's talking to her: her model answers them before writing anything ahead (briefing.py).
        core.briefings.hold(core)
        context = core.context(person=person, device_id=llm_context.device_id, talking=True, together=together)
        # What they were just talking about with her somewhere else, when they've come along with it (with_you.py).
        # Only here: her context over HTTP (view.py) never has what was said.
        carried = core.with_you.begins(person, llm_context.device_id, log) if log is not None else ""
        # Her character right after the line saying it's her; the reminder last: it only works there (see
        # HOUSE_REMINDER in brain.py).
        sounds = feeling.SOUNDS_LINE if tts.may_use_sounds(self.hass, core, llm_context) else ""
        parts = [
            WHO_YOU_ARE,
            core.character,
            SPOKEN,
            sounds,
            context,
            carried,
            brain.MEMORY_RULES,
            brain.HOUSE_REMINDER,
        ]
        prompt = "\n\n".join(part for part in parts if part)
        return llm.APIInstance(
            api=self,
            api_prompt=prompt,
            llm_context=llm_context,
            tools=tools,
            # Her tools' arguments use Home Assistant's validators (cv.string, cv.boolean); this turns them
            # into what the model reads, as Assist does for its own.
            custom_serializer=llm.selector_serializer,
        )
