"""Conversations she starts (chatting.py): with whom, when, about what, and how they go on and end."""

from datetime import datetime, timedelta
from typing import Any

from homeassistant.components import conversation
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.common import MockUser

from custom_components.lena import chatting
from custom_components.lena.chatting import Started, Subject, told_to_stop, turned_down
from custom_components.lena.const import DOMAIN
from custom_components.lena.core import LenaCore
from custom_components.lena.runtime import loaded_core

from .test_display_settings import sensor
from .test_lena import OPTIONS, _display, ordinary_day, setup_with_assist
from .test_talking import TALKING, Model, her_agent, server

CHATS = dict(OPTIONS, brings_up="everything", follow_up_listen=True, display_speak_first="every")


class Den:
    """A den with a tablet and a motion sensor, on an ordinary afternoon, with Alex home alone."""

    def __init__(self, hass: HomeAssistant, core: LenaCore, client: Any, device: dr.DeviceEntry, freezer: Any) -> None:
        self.hass, self.core, self.client, self.device, self.freezer = hass, core, client, device, freezer
        self.chat = core.chatting
        self.motion = ""
        self.asked: list[str] = []  # what her writing agent was asked
        self.words: list[str | None] = []  # what it answers, the last one again and again

    async def sync(self, **says: Any) -> list[dict[str, Any]]:
        """The tablet syncs as its app does, and returns what it was asked to do."""
        body = {"id": "den", "wall": True, "wake_word": "HEY_LENA", "phase": "idle", **says}
        response = await self.client.post("/api/lena/display/sync", json=body, headers=await signed_in(self.hass))
        assert response.status == 200
        commands: list[dict[str, Any]] = (await response.json())["commands"]
        return commands

    def someone(self, there: bool = True) -> None:
        """Somebody comes into the den, or leaves."""
        self.hass.states.async_set(self.motion, "on" if there else "off", {"device_class": "motion"})

    async def pass_minutes(self, minutes: int) -> None:
        """Time goes by, with her looking every minute."""
        for _ in range(minutes):
            self.freezer.tick(60)
            if reported := self.core.hub.reported.get(self.device.id):
                reported.seen += 60  # it goes on syncing
            self.chat._on_time(dt_util.utcnow())
            if self.chat._task:
                await self.chat._task

    def openers(self) -> list[str]:
        """What she's opened with, on the display's way to be said."""
        return [c.data["message"] for c in self.core.hub._queue if c.type == "announce" and c.data["listen"]]


async def signed_in(hass: HomeAssistant) -> dict[str, str]:
    """The admin's access, given out at the time the frozen clock says: the test client's own has run out by then."""
    admins = [user for user in await hass.auth.async_get_users() if user.is_admin and not user.system_generated]
    token = next(token for user in admins for token in user.refresh_tokens.values())
    return {"Authorization": f"Bearer {hass.auth.async_create_access_token(token)}"}


async def den(hass: HomeAssistant, hass_client: Any, freezer: Any, model: Model | None = None, **options: Any) -> Den:
    """[Den], with her next conversation due."""
    if model:
        server(hass, model, her_agent())
    freezer.move_to(ordinary_day(hass) + timedelta(hours=15))
    await setup_with_assist(hass, options={**CHATS, **options})
    hass.states.async_set("person.sam", "not_home", {"friendly_name": "Sam"})
    client = await hass_client((await signed_in(hass))["Authorization"].removeprefix("Bearer "))
    device = dr.async_get(hass).async_get(await _display(hass, client, "den", "Den tablet", "Den"))
    core = loaded_core(hass)
    assert core is not None and device is not None
    there = Den(hass, core, client, device, freezer)
    there.motion = sensor(hass, "den_motion", "Den")
    there.words = ["I've decided autumn is the best season. Which one's yours?"]

    async def write(prompt: str, **kwargs: Any) -> str | None:
        there.asked.append(prompt)
        return there.words.pop(0) if len(there.words) > 1 else there.words[0]

    async def not_at_once(prompt: str, seconds: float) -> str | None:
        return None

    core.in_her_words = write  # type: ignore[method-assign]
    core.at_once = not_at_once  # type: ignore[method-assign]
    core.writing_agent = lambda: "conversation.lena_writing"  # type: ignore[method-assign]
    await there.sync()
    there.chat.next = dt_util.now()
    return there


async def test_with_someone_whos_settled(hass: HomeAssistant, hass_client, freezer) -> None:
    """Not as they come in: once they've been there for a few minutes, she opens one and the display listens. It counts
    as speaking first, and the next one is days off.
    """
    there = await den(hass, hass_client, freezer)
    await there.pass_minutes(3)
    assert there.openers() == []  # nobody's there
    there.someone()
    await there.pass_minutes(chatting.SETTLED_MINUTES)
    assert there.openers() == [] and there.asked == []
    await there.pass_minutes(1)
    assert there.openers() == ["I've decided autumn is the best season. Which one's yours?"]
    assert "Someone's settled in the Den." in there.asked[0]
    (command,) = await there.sync()
    assert command["listen"] is True and command["chime"] is False and command["conversation_id"]
    log = there.core.presence["spoken"]["log"]
    assert log[0]["kind"] == "chat" and log[0]["display"] == "Den tablet"
    assert there.chat.next is not None and there.chat.next.date() - dt_util.now().date() == timedelta(days=3)
    await there.pass_minutes(60)
    assert len(there.asked) == 1


async def test_sitting_still_isnt_leaving(hass: HomeAssistant, hass_client, freezer) -> None:
    """A motion sensor that sees nobody for a few minutes doesn't start it over, but she waits until it sees them;
    after a longer while they've left.
    """
    there = await den(hass, hass_client, freezer)
    there.someone()
    await there.pass_minutes(3)
    there.someone(False)
    await there.pass_minutes(4)
    assert there.openers() == []
    area = there.device.area_id
    assert area in there.chat._since
    await there.pass_minutes(6)
    assert area not in there.chat._since
    there.someone()
    await there.pass_minutes(2)
    assert there.openers() == []


@pytest.mark.parametrize(
    "why",
    [
        "not due",
        "options",
        "off everywhere",
        "nothing writes",
        "worried",
        "nobody home",
        "just talked",
        "on the phone",
        "bedroom",
        "doesn't listen",
        "tv",
        "phone",
        "display off",
        "do not disturb",
        "bad day",
        "emergency",
        "film",
        "too early",
        "too late",
        "in a call",
        "unwanted",
    ],
)
async def test_when_she_leaves_them_alone(hass: HomeAssistant, hass_client, freezer, why: str) -> None:
    """Everything that keeps her from starting one."""
    there = await den(hass, hass_client, freezer)
    core, chat, device = there.core, there.chat, there.device
    there.someone()
    await there.sync()
    chat.next = None  # nothing while they settle down
    chat.plan_next(1)
    await there.pass_minutes(5)
    now = dt_util.now()
    assert chat.on and chat.somebody(now) == device
    options = dict(core.entry.options)
    match why:
        case "options":
            for key, value in (("follow_up_listen", False), ("brings_up", "essentials")):
                hass.config_entries.async_update_entry(core.entry, options={**options, key: value})
                assert not chat.on
            return
        case "off everywhere":
            hass.config_entries.async_update_entry(core.entry, options={**options, "display_speak_first": "off"})
            assert not chat.on
        case "nothing writes":
            core.writes = lambda: False  # type: ignore[method-assign]
        case "worried":
            core.feelings.moment = "Worried"
        case "nobody home":
            hass.states.async_set("person.alex", "not_home", {"friendly_name": "Alex"})
        case "just talked":
            core.talking_on = (None, dt_util.utcnow())
        case "on the phone":
            hass.states.async_set("sensor.alexs_phone_state", "offhook")
        case "bedroom":
            hass.config_entries.async_update_entry(core.entry, options={**options, "bedrooms": [device.area_id]})
        case "doesn't listen":
            await there.sync(wake_word=None)
        case "tv":
            await there.sync(tv=True)
        case "phone":
            await there.sync(wall=False)
        case "display off":
            core.hub.reported[device.id].seen -= 100
        case "do not disturb":
            core.presence["do_not_disturb"] = True
        case "bad day":
            core.rough_days.note("a cold", "Alex", None)
        case "emergency":
            core.emergency.call_for_help(None)
        case "film":
            core.around.watching = lambda device_id: True  # type: ignore[method-assign]
        case "too early":
            freezer.move_to(ordinary_day(hass) + timedelta(hours=8))
        case "too late":
            freezer.move_to(ordinary_day(hass) + timedelta(hours=21, minutes=30))
        case "unwanted":
            core.memory.append(
                {"uid": "1", "summary": "Alex doesn’t want Lena to start conversations.", "about": "Alex"}
            )
        case "in a call":
            core.calls.busy = lambda device_id: True  # type: ignore[method-assign]
    if why in ("off everywhere", "bedroom"):
        await hass.async_block_till_done()
        core = loaded_core(hass)
        assert core is not None
        assert not core.chatting.may(device, dt_util.now())
        return
    if why not in ("not due", "nothing writes"):
        assert not chat.may(device, dt_util.now())
    chat.next = now + timedelta(hours=1 if why == "not due" else 0)
    await there.pass_minutes(2)
    assert there.asked == []


async def test_they_leave_while_she_thinks(hass: HomeAssistant, hass_client, freezer) -> None:
    """A line whose listener is gone when it's written isn't said to an empty room. Back soon, they get it; later it's
    another one.
    """
    there = await den(hass, hass_client, freezer)
    written = there.core.in_her_words

    async def slowly(prompt: str, **kwargs: Any) -> str | None:
        there.someone(False)
        there.freezer.tick(30)
        there.core.hub.reported[there.device.id].seen += 30  # it goes on syncing
        return await written(prompt, **kwargs)

    there.core.in_her_words = slowly  # type: ignore[method-assign]
    there.someone()
    await there.pass_minutes(5)
    assert len(there.asked) == 1 and there.openers() == []
    there.someone()
    await there.pass_minutes(1)
    assert len(there.asked) == 1 and len(there.openers()) == 1
    # Too long ago now: something else.
    there.chat._line = chatting.Line(there.device.id, Subject("thought", "x", "x"), "Old.", dt_util.now())
    freezer.tick(timedelta(minutes=chatting.KEEP_MINUTES + 1))
    there.core.in_her_words = written  # type: ignore[method-assign]
    await there.chat.start(there.device)
    assert len(there.asked) == 2


async def test_better_left_alone(hass: HomeAssistant, hass_client, freezer) -> None:
    """Her writing agent may say so: nothing's said, that subject is done with, and she thinks of another a while
    later. The same when it wrote nothing at all, only that then the subject is still good.
    """
    there = await den(hass, hass_client, freezer)
    there.words = ["NOTHING.", None, "Snow, then. Were you ever snowed in?"]
    there.someone()
    await there.pass_minutes(5)
    assert there.openers() == [] and len(there.chat.recent) == 1
    first = there.chat.recent[0]
    assert first["text"] == ""
    await there.pass_minutes(chatting.TRY_AGAIN_MINUTES)
    assert len(there.asked) == 2 and there.chat.recent == [first]
    await there.pass_minutes(chatting.TRY_AGAIN_MINUTES)
    assert there.openers() == ["Snow, then. Were you ever snowed in?"]


async def test_without_thinking_first(hass: HomeAssistant, hass_client, freezer) -> None:
    """Her llama.cpp server writes it straight away when it can; the agent that thinks is for when it can't."""
    there = await den(hass, hass_client, freezer)

    async def at_once(prompt: str, seconds: float) -> str | None:
        return '"Fog again.\n\nDo you like it?"'

    there.core.at_once = at_once  # type: ignore[method-assign]
    there.someone()
    await there.pass_minutes(5)
    assert there.openers() == ["Fog again. Do you like it?"] and there.asked == []


async def test_someone_talking_stops_it(hass: HomeAssistant, hass_client, freezer) -> None:
    """A line being written gives way to somebody talking to her."""
    import asyncio

    there = await den(hass, hass_client, freezer)
    never = asyncio.Event()

    async def thinking(prompt: str, **kwargs: Any) -> str | None:
        await never.wait()
        return "Too late."

    there.core.in_her_words = thinking  # type: ignore[method-assign]
    there.chat._task = hass.async_create_background_task(there.chat.start(there.device), "chat")
    await asyncio.sleep(0)
    there.core.briefings.hold(there.core)
    with pytest.raises(asyncio.CancelledError):
        await there.chat._task
    assert there.openers() == []


async def test_what_about(hass: HomeAssistant, hass_client, freezer) -> None:
    """The house gives her things to talk about; what she remembers about someone only while they're home alone."""
    there = await den(hass, hass_client, freezer)
    core, chat = there.core, there.chat
    now = dt_util.now()
    core.memory[:] = [
        {"uid": "1", "summary": "Alex is learning the cello.", "about": "Alex", "added": now.isoformat()},
        {"uid": "2", "summary": "Sam hates olives.", "about": "Sam"},
        {"uid": "3", "summary": "Pizza is on Fridays."},
        {"uid": "4", "summary": "Pineapple belongs on pizza.", "kind": "hers"},
        {"uid": "5", "summary": "Alex sees the vet.", "by": "Alex", "follow_up": "2027-01-04"},
        {"uid": "6", "summary": "Done with.", "status": "completed"},
    ]
    core.around.photos[there.device.id] = {"taken": "2019-05-03", "place": "Lisbon", "people": ["Sam"]}
    hass.states.async_set("weather.home", "lightning-rainy")

    def about(kind: str) -> list[str]:
        return [s.about for s in chat.subjects(there.device, dt_util.now()) if s.kind == kind]

    assert about("photo") == ["a photo that just came by on this display, «from May 3, 2019, in Lisbon, with Sam.»"]
    assert about("weather") == ["the weather outside right now: a thunderstorm"]
    assert about("memory") == [
        "something you remember about Alex, who's probably the one in the room (you've known since less than an hour "
        "ago): «Alex is learning the cello.»",
        "something you remember: «Pizza is on Fridays.»",
    ]
    assert about("hers") == ["an opinion or a running joke of yours: «Pineapple belongs on pizza.»"]
    (person,) = about("person")
    assert "whom you'd like to know better" in person
    # With Sam home too she can't tell which of them it is.
    hass.states.async_set("person.sam", "home", {"friendly_name": "Sam"})
    assert about("memory") == ["something you remember: «Pizza is on Fridays.»"] and about("person") == []
    # A holiday in a few days.
    freezer.move_to(datetime(2027, 12, 22, 15, tzinfo=dt_util.get_default_time_zone()))
    assert about("holiday") == [
        "Christmas Eve, which is in 2 days, on Friday",
        "Christmas Day, which is in 3 days, on Saturday",
    ]


async def test_getting_to_know_someone(hass: HomeAssistant, hass_client, freezer) -> None:
    """Asking about someone counts as her getting-to-know-you question, so the next one waits (around.py)."""
    there = await den(hass, hass_client, freezer)
    there.core.memory[:] = [
        {"uid": "1", "summary": "Alex is learning the cello.", "about": "Alex"},
        {"uid": "2", "summary": "Sam hates olives.", "about": "Sam"},
        {"uid": "3", "summary": "Sam runs.", "about": "Sam"},
    ]
    subject = there.chat._to_know("Alex")
    assert "probably who's in the room" in subject.about and "«Alex is learning the cello.»" in subject.about
    there.chat.pick = lambda subjects: subject  # type: ignore[method-assign]
    there.someone()
    await there.pass_minutes(5)
    assert there.core.around.data["curious"]["Alex"] == dt_util.now().date().isoformat()
    assert "person" not in {s.kind for s in there.chat.subjects(there.device, dt_util.now())}


async def test_picking(hass: HomeAssistant, hass_client, freezer) -> None:
    """Never what she's had, nor the same kind twice running; her own thoughts when there's nothing else."""
    there = await den(hass, hass_client, freezer)
    chat = there.chat
    storm, olives, pizza = (
        Subject("weather", "storm", "s"),
        Subject("memory", "olives", "o"),
        Subject("memory", "p", "p"),
    )
    thought = Subject("thought", "coffee", "c")
    everything = [storm, olives, pizza, thought]
    chat.recent = [{"kind": "memory", "key": "olives", "text": "x"}]
    assert {s.key for _ in range(80) if (s := chat.pick(everything))} == {"storm", "coffee"}
    chat.recent = [{"kind": "thought", "key": "coffee", "text": "x"}]
    assert {s.key for _ in range(80) if (s := chat.pick(everything))} == {"storm", "olives", "p"}
    assert chat.pick([thought]) is None
    chat.recent = [{"kind": "memory", "key": "olives", "text": "x"}]
    assert chat.pick([olives, pizza]) == pizza  # there's nothing else


async def test_the_conversation(hass: HomeAssistant, hass_client, freezer) -> None:
    """Somebody answers: it goes on from her opener, with her part saying that she started it, and the next one is a
    day or a few off. After a good while she brings it to an end.
    """
    model = Model(*["Winter, really? Explain yourself."] * (chatting.WIND_DOWN_TURNS + 1))
    there = await den(hass, hass_client, freezer, model)
    there.chat.unanswered = 1
    there.someone()
    await there.pass_minutes(5)
    (command,) = await there.sync()
    there.freezer.tick(10)

    async def say(text: str) -> None:
        await conversation.async_converse(
            hass, text, command["conversation_id"], Context(), agent_id=TALKING, device_id=there.device.id
        )

    await say("Winter, actually")
    assert there.chat.unanswered == 0 and there.chat.next is not None
    assert timedelta(days=1) <= there.chat.next.date() - dt_util.now().date() <= timedelta(days=3)
    messages = model.asked[0]["messages"]
    assert [m["role"] for m in messages] == ["system", "assistant", "user"]
    assert messages[1]["content"] == command["message"]
    prompt = messages[0]["content"]
    assert "## The conversation you started" in prompt and f"You opened with: «{command['message']}»" in prompt
    assert "What you just said here on your own" not in prompt
    for _ in range(chatting.WIND_DOWN_TURNS - 1):
        await say("The quiet.")
    assert "Bring it to an end now" in model.asked[-1]["messages"][0]["content"]
    assert "Bring it to an end now" not in model.asked[-2]["messages"][0]["content"]
    # Later it's over, and what she said is no longer her subject.
    there.freezer.tick(timedelta(minutes=chatting.OPEN_MINUTES + 1))
    assert there.chat.context(there.device.id) == ""


async def test_nobody_joins(hass: HomeAssistant, hass_client, freezer) -> None:
    """Each one nobody joins makes the next one wait longer; one that's turned down makes it a week."""
    there = await den(hass, hass_client, freezer)
    chat, device = there.chat, there.device
    line = chatting.Line(device.id, Subject("thought", "coffee", "coffee"), "Coffee?", dt_util.now())

    def days() -> int:
        assert chat.next is not None
        return (chat.next.date() - dt_util.now().date()).days

    waits = []
    for _ in range(4):
        chat.say(device, line)
        waits.append(days())
    assert waits == [3, 5, 7, 7]
    chat.answered(device.id, "Not now, Lena.")
    assert days() == chatting.TURNED_DOWN_DAYS and chat.unanswered == 4
    chat.answered(device.id, "I said not now")  # only the first answer counts
    assert chat.started[device.id].turns == 2
    assert chat.answered("another", "Hello") is False


async def test_told_to_stop(hass: HomeAssistant, hass_client, freezer) -> None:
    """Asked to stop starting them, at any time, she doesn't for a month, and says so."""
    there = await den(hass, hass_client, freezer)
    assert there.chat.answered(there.device.id, "Lena, please stop starting conversations with me.") is True
    assert there.chat.next is not None
    assert (there.chat.next.date() - dt_util.now().date()).days == chatting.STOPPED_DAYS
    assert "You won't for a month" in there.core.context(device_id=there.device.id, talking=True)
    there.freezer.tick(timedelta(hours=1))
    assert "You won't for a month" not in there.core.context(device_id=there.device.id, talking=True)


@pytest.mark.parametrize(
    ("said", "down"),
    [
        ("Not now", True),
        ("Maybe later.", True),
        ("No thanks, Lena", True),
        ("I’m busy", True),
        ("Leave me alone!", True),
        ("I don't feel like talking", True),
        ("Winter", False),
        ("I'm not sure, spring maybe", False),
        ("I'm reading a book about storms", False),
        ("Sooner or later everyone does", False),
        ("Well the best one was when we were on the coast and not now but years ago", False),
    ],
)
def test_turned_down(said: str, down: bool) -> None:
    """A brush-off, and answers that only sound like one."""
    assert turned_down(said) is down


@pytest.mark.parametrize(
    ("said", "stop"),
    [
        ("Stop starting conversations", True),
        ("Lena, don't start conversations with me", True),
        ("I'd rather you not start a conversation while I'm working", True),
        ("Can you stop starting chats with me, please", True),
        ("People don't start conversations any more", False),
        ("Why don't you ever start a conversation?", False),
        ("Start a conversation", False),
        ("Stop the music and start the movie", False),
    ],
)
def test_told_to_stop_words(said: str, stop: bool) -> None:
    """Asking her to stop, and saying something about conversations."""
    assert told_to_stop(said) is stop


async def test_bedtime_after_midnight(hass: HomeAssistant, hass_client, freezer) -> None:
    """A house that goes to bed after midnight has its evening on the day it began."""
    there = await den(hass, hass_client, freezer, bedtime="00:30:00")
    begins, ends = there.chat._hours(dt_util.now().date())
    assert begins.hour == 8 and ends.hour == 23 and begins.date() == ends.date()


async def test_kept_over_a_restart(hass: HomeAssistant, hass_client, freezer, hass_storage) -> None:
    """When the next one may be and what she's had come back after a restart."""
    there = await den(hass, hass_client, freezer)
    there.someone()
    await there.pass_minutes(5)
    before = there.chat
    data = {"next": before.next.isoformat(), "stopped": None, "unanswered": 1, "recent": before.recent}
    hass_storage[f"{DOMAIN}.chatting"] = {"version": 1, "key": f"{DOMAIN}.chatting", "data": data}
    after = chatting.Chatting(hass, there.core)
    await after.async_start()
    assert (after.next, after.unanswered, after.recent) == (before.next, 1, before.recent)
    after.async_stop()
    # Never started one: she picks a time, today.
    after.next = None
    after._on_time(dt_util.utcnow())
    assert after.next is not None and after.next.date() == dt_util.now().date()


async def test_action(hass: HomeAssistant, hass_client, freezer) -> None:
    """lena.start_conversation: right away, whatever the hour; an error when it can't."""
    there = await den(hass, hass_client, freezer, brings_up="essentials")
    freezer.move_to(ordinary_day(hass) + timedelta(hours=22))

    async def start(context: Context | None = None, **data: Any) -> Any:
        return await hass.services.async_call(
            DOMAIN, "start_conversation", data, blocking=True, return_response=True, context=context
        )

    there.words = ["NOTHING", "Autumn. Yours?"]
    assert await start(room="den") == {"said": "Autumn. Yours?"}
    assert there.openers() == ["Autumn. Yours?"]
    with pytest.raises(ServiceValidationError, match="no room called"):
        await start(room="attic")
    there.words = [None]
    with pytest.raises(ServiceValidationError) as refused:
        await start(room="den")
    assert refused.value.translation_key == "no_conversation_now"
    await there.sync(phase="listening")
    with pytest.raises(ServiceValidationError):
        await start(room="den")
    guest = MockUser(groups=[]).add_to_hass(hass)
    with pytest.raises(ServiceValidationError) as refused:
        await start(Context(user_id=guest.id), room="den")
    assert refused.value.translation_key == "may_not_start_conversation"


async def test_over_by_itself(hass: HomeAssistant, hass_client, freezer) -> None:
    """A conversation nobody goes on with ends, on its own display only."""
    there = await den(hass, hass_client, freezer)
    there.chat.started["x"] = Started("Hm?", "nothing much", dt_util.now())
    assert there.chat.going_on("x") and there.chat.going_on(None) is None
    there.freezer.tick(timedelta(minutes=chatting.OPEN_MINUTES + 1))
    assert there.chat.going_on("x") is None and there.chat.started == {}
