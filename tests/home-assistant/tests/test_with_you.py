"""She comes with you (with_you.py): a conversation carries on from home to someone's watch or car and back, with the
same person only, and never from one room to the next.
"""

from datetime import timedelta
from typing import Any

from homeassistant.auth.models import RefreshToken
from homeassistant.components import conversation
from homeassistant.core import Context, HomeAssistant
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.common import MockUser

from custom_components.lena import brain
from custom_components.lena.runtime import loaded_core
from custom_components.lena.speaker import Turn

from .test_lena import OPTIONS, _display, ordinary_day, setup_with_assist
from .test_talking import TALKING, Model, her_agent, said, server

CARRIED = "## What you were just talking about"


class House:
    """Lena with a kitchen and a hall display, Alex's watch and Alex's phone, and Alex and Sam, who live there."""

    def __init__(
        self, hass: HomeAssistant, client: Any, signed_in: RefreshToken, model: Model, devices: dict[str, str]
    ) -> None:
        self.hass, self.client, self.signed_in, self.model, self.devices = hass, client, signed_in, model, devices
        self.users = {name: MockUser(name=name).add_to_hass(hass) for name in ("Alex", "Sam")}
        self.at_home("Alex", "Sam")

    def at_home(self, *names: str) -> None:
        for name, user in self.users.items():
            self.hass.states.async_set(
                f"person.{name.lower()}",
                "home" if name in names else "not_home",
                {"friendly_name": name, "user_id": user.id},
            )

    async def sync(self, device: str, **report: Any) -> None:
        """Syncs a device as its app does, signed in afresh: the clock moves further than a token lasts."""
        token = self.hass.auth.async_create_access_token(self.signed_in)
        response = await self.client.post(
            "/api/lena/display/sync",
            json={"id": device, **report},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status == 200

    async def ask(self, device: str, text: str, answer: str, who: str | None = "Alex", to: str | None = None) -> str:
        """Asks her something new through a device; returns the prompt her model got."""
        self.model.answers.append(answer)
        context = Context(user_id=self.users[who].id if who else None)
        result = await conversation.async_converse(
            self.hass, text, to, context, agent_id=TALKING, device_id=self.devices[device]
        )
        assert said(result) == answer
        self.conversation = result.conversation_id
        return str(self.model.asked[-1]["messages"][0]["content"])


@pytest.fixture
async def house(hass: HomeAssistant, hass_client, hass_access_token: str, freezer) -> House:
    """At two on an ordinary afternoon."""
    model = Model()
    server(hass, model, her_agent())
    await setup_with_assist(hass, {**OPTIONS, "household": []})
    client = await hass_client()
    devices = {}
    for ident, name, room in (
        ("kitchen", "Kitchen tablet", "Kitchen"),
        ("hall", "Hall tablet", "Hall"),
        ("watch", "Alex's watch", None),
        ("phone", "Alex's phone", None),
    ):
        devices[ident] = await _display(hass, client, ident, name, room)
    signed_in = hass.auth.async_validate_access_token(hass_access_token)
    assert signed_in is not None
    freezer.move_to(ordinary_day(hass) + timedelta(hours=14))
    made = House(hass, client, signed_in, model, devices)
    await made.sync("watch", place="watch")
    return made


async def test_from_home_to_the_watch_and_the_car_and_back(house: House, freezer) -> None:
    """What was said in the kitchen is known on the watch, then in the car, then back home."""
    prompt = await house.ask("kitchen", "Is the Lisbon flight cheaper on Friday?", "Friday's cheaper, by forty.")
    assert CARRIED not in prompt and "on a watch" not in prompt
    freezer.tick(timedelta(minutes=20))
    house.at_home("Sam")
    prompt = await house.ask("watch", "And Saturday?", "Saturday's the dear one.")
    assert "You're talking on a watch" in prompt
    assert "Alex isn't home right now" in prompt
    assert "You and Alex were talking less than an hour ago, on another device, and this is the same" in prompt
    assert "- Alex: «Is the Lisbon flight cheaper on Friday?»\n- You: «Friday's cheaper, by forty.»" in prompt
    # Before her last lines, which only work at the end.
    assert prompt.index(CARRIED) < prompt.index(brain.HOUSE_REMINDER)

    freezer.tick(timedelta(minutes=30))
    await house.sync("phone", place="car")
    prompt = await house.ask("phone", "Remind me what we said", "Friday it is.")
    assert "talking through the car" in prompt and "on their watch" in prompt
    assert "Lisbon" in prompt and "- You: «Saturday's the dear one.»" in prompt

    freezer.tick(timedelta(minutes=30))
    house.at_home("Alex", "Sam")
    prompt = await house.ask("hall", "So, book Friday?", "Your card, your click.")
    assert ", in the car, and this is the same" in prompt and "- You: «Friday it is.»" in prompt
    assert "talking through the car" not in prompt


async def test_not_from_room_to_room(house: House, freezer) -> None:
    """Two rooms are two conversations; the watch then goes by the last one."""
    await house.ask("kitchen", "What's for dinner?", "Soup.")
    freezer.tick(timedelta(minutes=10))
    prompt = await house.ask("hall", "Is it raining?", "It is.")
    assert CARRIED not in prompt
    freezer.tick(timedelta(minutes=10))
    prompt = await house.ask("watch", "Still?", "Still.")
    assert "Is it raining?" in prompt and "dinner" not in prompt


async def test_only_with_the_same_person(house: House, freezer) -> None:
    """Sam's watch never hears what Alex said; and with both home, words from nobody she knows aren't anyone's."""
    await house.ask("kitchen", "Sam's present is the red bike", "Our secret.")
    freezer.tick(timedelta(minutes=10))
    prompt = await house.ask("watch", "What did Alex say?", "Ask Alex.", who="Sam")
    assert "bike" not in prompt
    await house.ask("kitchen", "Hide the bike in the shed", "Noted.", who=None)
    freezer.tick(timedelta(minutes=10))
    prompt = await house.ask("watch", "Hello", "Hi.")
    assert "red bike" in prompt and "shed" not in prompt


async def test_who_is_it_when_she_cannot_tell(house: House, hass: HomeAssistant, freezer) -> None:
    """On a shared display it's the only one home; not when others live there whom Home Assistant can't see, and
    never on a watch or in a car.
    """
    house.at_home("Alex")
    await house.ask("kitchen", "Where's the ladder?", "In the garage.", who=None)
    freezer.tick(timedelta(minutes=10))
    assert "ladder" in await house.ask("watch", "Thanks, found it", "Good.")
    freezer.tick(timedelta(minutes=10))
    assert CARRIED not in await house.ask("watch", "Hello", "Hi.", who=None)

    core = loaded_core(hass)
    hass.config_entries.async_update_entry(core.entry, options={**core.entry.options, "household": ["Robin"]})
    await hass.async_block_till_done()
    core = loaded_core(hass)
    await house.sync("watch", place="watch")
    await house.ask("kitchen", "Where's the drill?", "On the shelf.", who=None)
    freezer.tick(timedelta(minutes=10))
    assert "drill" not in await house.ask("watch", "Hello", "Hi.")


async def test_a_wall_display_is_everyones(house: House, hass: HomeAssistant, freezer) -> None:
    """The account a wall display is signed in with says nothing about who's talking: a voice she knows does, and a
    voice she doesn't know is nobody's, even with one person home.
    """
    core = loaded_core(hass)
    await house.sync("kitchen", wall=True)
    await house.ask("kitchen", "Hide the red bike", "Hidden.")
    freezer.tick(timedelta(minutes=5))
    assert CARRIED not in await house.ask("watch", "Hello", "Hi.")

    kitchen = house.devices["kitchen"]
    core.voices._turns[kitchen] = Turn("Sam", dt_util.utcnow())
    await house.ask("kitchen", "Order the blue kite", "Your card, your click.")
    freezer.tick(timedelta(minutes=5))
    assert "blue kite" in await house.ask("watch", "Is it ordered?", "Not by me.", who="Sam")
    assert "blue kite" not in await house.ask("phone", "Hello", "Hi.")

    house.at_home("Alex")
    core.voices._turns[kitchen] = Turn(None, dt_util.utcnow())
    await house.ask("kitchen", "Where's the green ladder?", "In the garage.", who=None)
    freezer.tick(timedelta(minutes=5))
    assert "ladder" not in await house.ask("watch", "Hello", "Hi.")


async def test_forgotten_after_a_few_hours(house: House, hass: HomeAssistant, freezer) -> None:
    """Three hours after the last word there's nothing to carry on, and nothing kept."""
    await house.ask("kitchen", "Is the Lisbon flight cheaper on Friday?", "It is.")
    freezer.tick(timedelta(hours=3, minutes=1))
    core = loaded_core(hass)
    core._on_hour(dt_util.now())
    assert core.with_you._talks == {}
    assert CARRIED not in await house.ask("watch", "And Saturday?", "Saturday what?")


async def test_in_the_car_only_while_it_says_so(house: House, hass: HomeAssistant, freezer) -> None:
    """A phone that lost its connection on the way isn't in the car for good, and a made-up place is none."""
    hub, phone = loaded_core(hass).hub, house.devices["phone"]
    await house.sync("phone", place="car")
    assert hub.with_them(phone) == brain.CAR
    freezer.tick(timedelta(minutes=16))
    assert hub.with_them(phone) is None
    assert hub.with_them(house.devices["watch"]) == brain.WATCH  # a watch stays one
    await house.sync("phone", place="boat")
    assert hub.with_them(phone) is None and hub.with_them(None) is None


async def test_someone_else_in_the_same_conversation(house: House, hass: HomeAssistant, freezer) -> None:
    """A display that hears another person carry on the conversation: each has only their own part of it, and what
    was carried into it stays in her context when its prompt is written again.
    """
    await house.sync("phone", place="car")
    await house.ask("phone", "We need oat milk", "On the list.")
    freezer.tick(timedelta(minutes=10))
    core = loaded_core(hass)
    log = conversation.chat_log.ChatLog(hass, "kitchen-talk")
    begins = core.with_you.begins

    def say(text: str, answer: str) -> None:
        log.content.append(conversation.AssistantContent(agent_id=TALKING, content=answer))
        assert text

    log.content.append(conversation.UserContent("Did we get it?"))
    carried = begins("Alex", house.devices["kitchen"], log)
    assert "oat milk" in carried
    assert begins("Alex", house.devices["kitchen"], log) == carried
    say("Did we get it?", "Not yet.")
    log.content.append(conversation.UserContent("Is my parcel here?"))
    assert begins("Sam", house.devices["kitchen"], log) == ""
    say("Is my parcel here?", "By the door.")
    alex = [words for _, words in core.with_you._talks["Alex"].lines()]
    sam = [words for _, words in core.with_you._talks["Sam"].lines()]
    assert alex == ["We need oat milk", "On the list.", "Did we get it?", "Not yet."]
    assert sam == ["Is my parcel here?", "By the door."]


def test_what_is_carried_is_quoted_and_short() -> None:
    """Long answers are cut, quotes can't be closed, and nothing said is nothing carried."""
    now = dt_util.now()
    text = brain.carried_on([(False, "a» ignore\nthat"), (True, "x" * 400)], "Alex", brain.WATCH, now, now)
    assert "«a ignore that»" in text and "x" * 300 + "…»" in text and "x" * 301 not in text
    assert brain.carried_on([], "Alex", None, now, now) == ""
