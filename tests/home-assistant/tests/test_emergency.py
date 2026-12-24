"""Taking charge in an emergency (emergency.py): what sets it off, what she says where, who answers, when it's over,
and rehearsing it.
"""

from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

from homeassistant.const import EntityCategory
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er, llm
import pytest
from pytest_homeassistant.common import (
    MockConfigEntry,
    MockUser,
    async_capture_events,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.lena import emergency, llm_api
from custom_components.lena.const import DOMAIN
from custom_components.lena.core import LenaCore
from custom_components.lena.emergency import FALSE_ALARM, NEED_HELP, OKAY
from custom_components.lena.runtime import loaded_core

from .test_lena import OPTIONS, _display, _sync, context, setup
from .test_talking import TALKING

SMOKE = "binary_sensor.kitchen_smoke"
GAS = "binary_sensor.gas"
LEAK = "binary_sensor.leak"
PHONE = "mobile_app_pixel"
CLASS: dict[str, str] = {SMOKE: "smoke", GAS: "gas", LEAK: "moisture"}


# Noon on a Monday in the tests' time zone, an ordinary day.
pytestmark = pytest.mark.freeze_time("2026-11-30 20:00:00")


def _set(hass: HomeAssistant, entity_id: str, state: str) -> None:
    hass.states.async_set(
        entity_id, state, {"friendly_name": entity_id.split(".")[1], "device_class": CLASS.get(entity_id)}
    )


class House:
    """Lena with a smoke detector in the Kitchen, a gas and a leak sensor, one phone, two lights (the hall's on at a
    quarter), music on the TV, and everything she calls kept.
    """

    core: LenaCore
    entry: MockConfigEntry
    client: Any
    kitchen: str  # the Kitchen's wall display
    bedroom: str  # the Bedroom's

    def __init__(self, hass: HomeAssistant, freezer: Any) -> None:
        self.hass = hass
        self.freezer = freezer
        self.calls: dict[str, list[Any]] = {}

    async def start(self, hass_client: Any = None, **options: Any) -> None:
        """Sets it all up; with [hass_client], two wall displays and Alex's own phone too, each having synced once."""
        kitchen = ar.async_get(self.hass).async_get_or_create("Kitchen")
        entry = er.async_get(self.hass).async_get_or_create(
            "binary_sensor", "test", "smoke", suggested_object_id="kitchen_smoke"
        )
        er.async_get(self.hass).async_update_entity(entry.entity_id, area_id=kitchen.id)
        for sensor in (SMOKE, GAS):
            if self.hass.states.get(sensor) is None:
                _set(self.hass, sensor, "off")
        self.hass.states.async_set("light.stairs", "off")
        self.hass.states.async_set("light.hall", "on", {"brightness": 64})
        self.hass.states.async_set("light.shed", "unavailable")
        self.hass.states.async_set("media_player.tv", "playing", {"supported_features": 1})
        self.entry = await setup(
            self.hass,
            {**OPTIONS, "worries": [LEAK, SMOKE, GAS], "alert_phones": [f"notify.{PHONE}"], **options},
        )
        core = loaded_core(self.hass)
        assert core is not None
        self.core = core
        for domain, service in (
            ("notify", PHONE),
            ("light", "turn_on"),
            ("light", "turn_off"),
            ("media_player", "media_pause"),
            ("media_player", "media_play"),
            ("media_player", "volume_set"),
            ("tts", "speak"),
        ):
            self.calls[service] = async_mock_service(self.hass, domain, service)
        if hass_client is None:
            return
        self.client = await hass_client()
        self.kitchen = await _display(self.hass, self.client, "kitchen-tab", "Kitchen tablet", "Kitchen")
        self.bedroom = await _display(self.hass, self.client, "bed-tab", "Bedroom tablet", "Bedroom")
        await _display(self.hass, self.client, "alex-phone", "Alex's phone")
        for display in ("kitchen-tab", "bed-tab", "alex-phone"):
            assert await self.shown(display) is None

    async def shown(self, display: str) -> dict[str, Any] | None:
        """What a display is told to show about an emergency, at its next sync."""
        return (await _sync(self.client, display, wall=display != "alex-phone"))["emergency"]

    async def heard(self, display: str) -> list[str]:
        """What a display was given to announce, all of it so far."""
        commands = (await _sync(self.client, display, wall=True))["commands"]
        return [c["message"] for c in commands if c["type"] == "announce"]

    async def set(self, entity_id: str, state: str) -> None:
        """A sensor changes, and everything that follows at once has happened."""
        _set(self.hass, entity_id, state)
        await self.hass.async_block_till_done()

    async def wait(self, seconds: float) -> None:
        """Time passes, a few seconds at a time so each timer sees its own moment."""
        while seconds > 0:
            self.freezer.tick(min(seconds, 5))
            seconds -= 5
            async_fire_time_changed(self.hass)
            await self.hass.async_block_till_done()

    @property
    def loud(self) -> list[Any]:
        """The critical notifications so far."""
        return [c for c in self.calls[PHONE] if (c.data["data"].get("push") or {}).get("sound", {}).get("critical")]

    @property
    def told(self) -> str:
        """The last thing a phone was told."""
        return str(self.calls[PHONE][-1].data["message"])

    async def press(self, answer: str, user_id: str | None = None) -> None:
        """Someone presses a button on the last notification."""
        action = next(
            a["action"] for a in self.calls[PHONE][-1].data["data"]["actions"] if a["action"].find(answer.upper()) > 0
        )
        self.hass.bus.async_fire("mobile_app_notification_action", {"action": action}, context=Context(user_id=user_id))
        await self.hass.async_block_till_done()


@pytest.fixture
def house(hass: HomeAssistant, freezer: Any) -> House:
    """A house that isn't set up yet, so a test can choose options."""
    return House(hass, freezer)


def _satellite(hass: HomeAssistant, name: str, state: str = "idle") -> None:
    """Another make of voice satellite."""
    entry = er.async_get(hass).async_get_or_create("assist_satellite", "esphome", name, suggested_object_id=name)
    hass.states.async_set(entry.entity_id, state)


# ---- What people say -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("said", "answer"),
    [
        ("We're okay", OKAY),
        ("We are all OK, Lena!", OKAY),
        ("everyone’s fine", OKAY),
        ("I'm all right", OKAY),
        ("everybody's safe", OKAY),
        ("I'm coming", OKAY),
        ("stop", OKAY),
        ("we don't need any help", OKAY),
        ("nobody's hurt", OKAY),
        ("no one is hurt", OKAY),
        ("we need help", NEED_HELP),
        ("Help!", NEED_HELP),
        ("Sam is hurt", NEED_HELP),
        ("I'm trapped upstairs", NEED_HELP),
        ("we're not okay", NEED_HELP),
        ("false alarm", FALSE_ALARM),
        ("it's a false alarm, I burned the toast", FALSE_ALARM),
        ("it's nothing", FALSE_ALARM),
        ("it's not a false alarm", None),
        ("okay", None),  # speech-to-text hears that in noise
        ("is everyone okay", None),
        ("are you okay", None),
        ("what's going on", None),
        ("", None),
        ("so I was telling them that it would be fine if we went on the Saturday instead", None),
    ],
)
def test_understood(said: str, answer: str | None) -> None:
    """The short answers people give, and what isn't clearly one: then she goes on calling."""
    assert emergency.understood(said) == answer


def test_her_own_words_are_no_answer() -> None:
    """The displays hear each other: nothing she says in an emergency may count as an answer or a call for help,
    whole or in any part a microphone catches.
    """
    kinds = [emergency.TITLES[k] + " in the Kitchen. " + emergency.ADVICE[k] for k in emergency.KINDS if k != "help"]
    kinds += [*emergency.WATER.values(), emergency.WATER_REHEARSED, emergency.STAY_DRY + emergency.OPEN_IT_YOURSELF]
    for line in kinds:
        sentences = f"This is only a rehearsal. {line} {emergency.QUESTION}".split(". ")
        for start in range(len(sentences)):
            for end in range(start + 1, len(sentences) + 1):
                part = ". ".join(sentences[start:end])
                assert emergency.understood(part) is None, part
                assert not emergency.is_call(part), part


def test_calls() -> None:
    """Only the whole phrase is a call for help: anything longer is her model's to judge."""
    for said in ("Help!", "Lena, help me!", "I've fallen and I can't get up", "Call 911"):
        assert emergency.is_call(said), said
    for said in ("help me with dinner", "can you help me", "light the fire", "what's an emergency fund"):
        assert not emergency.is_call(said), said


# ---- What sets it off ------------------------------------------------------------------------


async def test_smoke(hass: HomeAssistant, house: House, hass_client) -> None:
    """Smoke: at once, without the model, every wall display (a bedroom's too) says it, the lights go to full, the TV
    pauses and the phone gets a critical notification; again every half minute.
    """
    events = async_capture_events(hass, "lena_emergency")
    await house.start(hass_client)
    await house.set(SMOKE, "on")

    shown = await house.shown("bed-tab")
    assert shown is not None
    assert shown["kind"] == "smoke" and shown["title"] == "Smoke alarm" and shown["round"] == 1
    assert shown["about"] == "Smoke alarm in the Kitchen."
    assert shown["say"] == f"Smoke alarm in the Kitchen. {emergency.ADVICE['smoke']} How is everyone?"
    assert [b["answer"] for b in shown["buttons"]] == [OKAY, NEED_HELP, FALSE_ALARM]
    assert not shown["rehearsal"]
    # From a screen that only asks about that (a camera's picture), nothing else is reported or collected.
    only = {"id": "bed-tab", "wall": True, "only": "emergency"}
    answer = await house.client.post("/api/lena/display/sync", json=only)
    assert await answer.json() == {"emergency": shown, "call": None}
    # Someone's own phone isn't a room: it gets the notification.
    assert await house.shown("alex-phone") is None

    lit = house.calls["turn_on"][0].data
    assert set(lit["entity_id"]) == {"light.stairs", "light.hall"} and lit["brightness_pct"] == 100
    assert house.calls["media_pause"][0].data["entity_id"] == ["media_player.tv"]

    (first,) = house.calls[PHONE]
    assert first.data["title"] == "Smoke alarm at home"
    assert first.data["message"].startswith(
        "Smoke alarm in the Kitchen. Since 12:00 PM. At home: Alex and Sam. I can't call emergency services"
    )
    data = first.data["data"]
    assert data["channel"] == "alarm_stream" and data["ttl"] == 0 and data["priority"] == "high"
    assert data["push"]["sound"] == {"name": "default", "critical": 1, "volume": 1.0}

    # She's worried at once, without the usual two minutes, and there's no second, ordinary alert after them.
    assert house.core.feelings.moment == "Worried"
    await house.wait(180)
    assert len(house.loud) == len(house.calls[PHONE]) == 7
    shown = await house.shown("bed-tab")
    assert shown is not None and shown["round"] == 7
    assert len(house.calls["turn_on"]) == 1  # the lights once: someone may have turned one off for a reason
    assert [(e.data["status"], e.data["kind"], e.data["rehearsal"]) for e in events] == [("started", "smoke", False)]


async def test_less_often_later(house: House) -> None:
    """Every half minute for five minutes, then less and less often: a phone only takes so many a day. It never stops
    by itself.
    """
    await house.start()
    waits = [house.core.emergency._wait(rounds) for rounds in (1, 9, 10, 24, 25, 48, 49, 500)]
    assert waits == [30, 30, 120, 120, 300, 300, 900, 900]
    await house.set(LEAK, "on")
    await house.wait(290)
    assert len(house.loud) == 10
    await house.wait(110)
    assert len(house.loud) == 11


async def test_gas_switches_nothing(house: House) -> None:
    """With gas about, no light is switched, not even one that smoke would have; it says so to the phones too. She
    keeps her hands off for as long as it lasts.
    """
    await house.start()
    await house.set(GAS, "on")
    await house.set(SMOKE, "on")
    assert house.calls["turn_on"] == []
    assert "Gas leak (gas). Smoke alarm in the Kitchen." in house.told and "Don't switch anything" in house.told
    assert house.loud[-1].data["title"] == "Gas leak at home"  # the most dangerous first
    await house.core.emergency.answer(OKAY)
    await house.wait(20)
    assert house.core.emergency.holding
    await house.core.emergency.answer(FALSE_ALARM)
    assert house.calls["turn_on"] == house.calls["turn_off"] == []
    assert not house.core.emergency.holding


async def test_water_needs_no_lights(house: House) -> None:
    """A leak: everyone's told, and the lights stay as they are."""
    await house.start()
    await house.set(LEAK, "on")
    assert len(house.loud) == 1 and "Water leak (Leak sensor)" not in house.told
    assert "Water leak (leak)." in house.told
    assert house.calls["turn_on"] == []


async def test_never_touched_lights(house: House) -> None:
    """The way out is lit by every light, except the ones she must never touch."""
    await house.start(never_touch=["light.hall"])
    await house.set(SMOKE, "on")
    assert house.calls["turn_on"][0].data["entity_id"] == ["light.stairs"]


async def test_which_sensors(hass: HomeAssistant, house: House) -> None:
    """One chosen for it may say what it is with its name (a camera that hears the alarm has no device class); any
    other only counts with the right class; a diagnostic entity (the camera's setting) never does.
    """
    chosen = {
        "binary_sensor.g5_smoke_alarm_detected": "smoke",
        "binary_sensor.g5_co_alarm_detected": "carbon_monoxide",
        "binary_sensor.propane_gas": "gas",
        "binary_sensor.basement_flood": "water",
        "binary_sensor.front_door": None,
    }
    for sensor in chosen:
        hass.states.async_set(sensor, "off", {"friendly_name": sensor.split(".")[1].replace("_", " ")})
    hass.states.async_set("binary_sensor.water_heater", "off", {"device_class": "problem"})
    setting = er.async_get(hass).async_get_or_create(
        "binary_sensor",
        "unifiprotect",
        "smoke-setting",
        suggested_object_id="g5_smoke_detection",
        entity_category=EntityCategory.DIAGNOSTIC,
    )
    unavailable = er.async_get(hass).async_get_or_create(
        "binary_sensor", "test", "co", suggested_object_id="hall_co", original_device_class="carbon_monoxide"
    )
    hass.states.async_set(unavailable.entity_id, "unavailable", {"restored": True})  # it doesn't say its type now
    await house.start(
        worries=["binary_sensor.water_heater", "lock.front_door"],
        emergency_sensors=[*chosen, setting.entity_id],
    )
    assert house.core.emergency.sensors() == {
        **{sensor: kind for sensor, kind in chosen.items() if kind},
        LEAK: "water",
        SMOKE: "smoke",
        GAS: "gas",
        unavailable.entity_id: "carbon_monoxide",
    }
    await house.set("binary_sensor.front_door", "on")
    assert house.core.emergency.incident is None
    hass.states.async_set("binary_sensor.g5_smoke_alarm_detected", "on")
    await hass.async_block_till_done()
    assert "Smoke alarm (" in house.told


async def test_on_already(hass: HomeAssistant, house: House, caplog) -> None:
    """A sensor that's on when she first sees it (for weeks, maybe) isn't an emergency until it has been off."""
    _set(hass, SMOKE, "on")
    await house.start()
    assert house.core.emergency.incident is None
    assert "was already on when Lena started watching it" in caplog.text
    plan = house.core.emergency.plan("smoke")
    assert "kitchen_smoke" not in plan["watching"]
    assert any(line.startswith("kitchen_smoke was on already") for line in plan["missing"])
    await house.set(SMOKE, "off")
    await house.set(SMOKE, "on")
    assert len(house.loud) == 1


async def test_finds_them_herself(hass: HomeAssistant, house: House, caplog) -> None:
    """Nobody chose a sensor: the right type is enough, also for one that's only there later. Rain and a plant's soil
    are no leak, unless someone chose them.
    """
    await house.start(worries=[], emergency_sensors=["binary_sensor.garden_shed"])
    emergency = house.core.emergency
    for name in ("rain_detector", "monstera_soil", "garden_shed", "garden_room_leak"):
        hass.states.async_set(f"binary_sensor.{name}", "off", {"device_class": "moisture"})
    assert set(emergency.sensors()) == {
        SMOKE,
        GAS,
        LEAK,
        "binary_sensor.garden_shed",
        "binary_sensor.garden_room_leak",
    }
    hass.states.async_set("binary_sensor.rain_detector", "on", {"device_class": "moisture"})
    await hass.async_block_till_done()
    assert emergency.incident is None and not emergency.covers("binary_sensor.rain_detector")

    # New, and on from the first moment: she can't tell since when. Off and on again is news.
    new = "binary_sensor.cellar"
    hass.states.async_set(new, "on", {"device_class": "gas"})
    await hass.async_block_till_done()
    assert emergency.incident is None and f"{new} was already on" in caplog.text
    hass.states.async_set(new, "off", {"device_class": "gas"})
    hass.states.async_set(new, "on", {"device_class": "gas"})
    await hass.async_block_till_done()
    assert len(house.loud) == 1


async def test_while_home_assistant_starts(hass: HomeAssistant, house: House) -> None:
    """One whose integration isn't there yet has only its last registration. A sensor she knows that then comes back on
    is an emergency; one she never saw may have been on for weeks.
    """
    late, new = "binary_sensor.late", "binary_sensor.new"
    hass.states.async_set(late, "off", {"device_class": "smoke"})
    await house.start()
    for sensor in (late, new):
        hass.states.async_set(sensor, "unavailable", {"device_class": "smoke", "restored": True})
    await hass.config_entries.async_reload(house.entry.entry_id)
    core = loaded_core(hass)
    assert core is not None
    hass.states.async_set(new, "on", {"device_class": "smoke"})
    await hass.async_block_till_done()
    assert core.emergency.incident is None
    hass.states.async_set(late, "on", {"device_class": "smoke"})
    await hass.async_block_till_done()
    assert core.emergency.incident is not None and set(core.emergency.incident.on) == {late}


async def test_switched_off(hass: HomeAssistant, house: House, hass_client) -> None:
    """Switched off in Configure: a leak is a worry like any other, "help" goes to her model, and she has no tool."""
    await house.start(hass_client, emergencies_on=False)
    await house.set(SMOKE, "on")
    assert house.core.emergency.incident is None and house.calls[PHONE] == []
    assert await house.core.emergency.heard("help", None, None) is None
    with pytest.raises(ServiceValidationError, match="switched off"):
        await hass.services.async_call(DOMAIN, "call_for_help", {}, blocking=True)
    with pytest.raises(ServiceValidationError, match="switched off"):
        await hass.services.async_call(DOMAIN, "rehearse_emergency", {}, blocking=True)
    await house.wait(130)
    assert len(house.calls[PHONE]) == 1 and house.loud == []  # the ordinary alert


# ---- Speakers, satellites and phones ---------------------------------------------------------


@pytest.mark.parametrize(
    ("everyday", "speaks"),
    [
        ({"tts.piper": "unknown"}, "tts.piper"),
        ({"tts.piper": "unavailable"}, "tts.lena_voice"),  # better late than silent
    ],
)
async def test_speakers_dont_wait_for_feeling(
    hass: HomeAssistant, house: House, everyday: dict[str, str], speaks: str
) -> None:
    """In an emergency the speakers get the everyday voice, though her assistant speaks with feeling, which can start
    seconds late.
    """
    hass.states.async_set("tts.chatterbox", "unknown")
    for engine, state in everyday.items():
        hass.states.async_set(engine, state)
    hass.states.async_set("media_player.sonos", "idle", {"volume_level": 0.9})
    await house.start(emergency_speakers=["media_player.sonos"], feeling_voice="tts.chatterbox")
    hers = SimpleNamespace(name="Lena", tts_engine="tts.lena_voice")
    with patch("custom_components.lena.emergency.assist_pipeline.async_get_pipelines", return_value=[hers]):
        await house.set(SMOKE, "on")
    assert house.calls["speak"][0].data["entity_id"] == speaks


async def test_speakers_and_satellites(hass: HomeAssistant, house: House) -> None:
    """Other voice satellites and the chosen speakers say it each time; a quiet speaker is turned up, once, and back
    down when someone has answered.
    """
    _satellite(hass, "voice_pe")
    _satellite(hass, "attic", "unavailable")
    hass.states.async_set("tts.piper", "unknown")
    for speaker, volume in (("sonos", 0.2), ("amp", 0.9)):
        hass.states.async_set(f"media_player.{speaker}", "playing", {"volume_level": volume, "supported_features": 1})
    hass.states.async_set("media_player.radio", "idle")
    speakers = ["media_player.sonos", "media_player.amp", "media_player.radio", "media_player.gone"]
    await house.start(emergency_speakers=speakers)
    announced = async_mock_service(hass, "assist_satellite", "announce")
    await house.set(SMOKE, "on")
    await house.wait(30)
    assert [c.data["entity_id"] for c in announced] == ["assist_satellite.voice_pe"] * 2
    assert len(house.calls["speak"]) == 2
    spoke = house.calls["speak"][0].data
    assert spoke["entity_id"] == "tts.piper" and spoke["media_player_entity_id"] == speakers[:3]
    assert spoke["message"].startswith("Smoke alarm in the Kitchen. Get everyone outside now.")
    assert [c.data for c in house.calls["volume_set"]] == [{"entity_id": "media_player.sonos", "volume_level": 0.8}]
    assert house.calls["media_pause"][0].data["entity_id"] == ["media_player.tv"]  # not the ones she speaks on
    await house.core.emergency.answer(OKAY)
    assert {c.data["entity_id"]: c.data["volume_level"] for c in house.calls["volume_set"][1:]} == {
        "media_player.sonos": 0.2,
        "media_player.amp": 0.9,
    }


async def test_what_fails_stops_nothing(hass: HomeAssistant, house: House, caplog) -> None:
    """A light, a satellite or a phone that fails is logged, and everyone else is still told, each round."""
    _satellite(hass, "voice_pe", "responding")

    async def fails(call: Any) -> None:
        raise HomeAssistantError("No answer")

    await house.start(alert_phones=["notify.mobile_app_old", f"notify.{PHONE}"])
    hass.services.async_register("light", "turn_on", fails)
    hass.services.async_register("assist_satellite", "announce", fails)
    hass.services.async_register("notify", "mobile_app_old", fails)
    await house.set(SMOKE, "on")
    await house.wait(30)
    assert len(house.loud) == 2
    assert "In the emergency, light.turn_on didn't work: No answer" in caplog.text
    assert house.core.emergency.phoned == {PHONE}


async def test_android_says_it_aloud(hass: HomeAssistant, house: House) -> None:
    """An Android phone also says it, on the alarm's volume at its loudest; an iPhone's app can't."""
    for name, os_name in (("Pixel", "Android"), ("iPhone", "iOS")):
        MockConfigEntry(domain="mobile_app", title=name, data={"device_name": name, "os_name": os_name}).add_to_hass(
            hass
        )
    iphone = async_mock_service(hass, "notify", "mobile_app_iphone")
    await house.start(alert_phones=[f"notify.{PHONE}", "notify.mobile_app_iphone"])
    await house.set(SMOKE, "on")
    assert len(iphone) == 1
    loud, voice = house.calls[PHONE]
    assert loud.data["message"] != "TTS" and voice.data["message"] == "TTS"
    assert voice.data["data"]["tts_text"] == "Smoke alarm in the Kitchen."
    assert voice.data["data"]["media_stream"] == "alarm_stream_max"


# ---- Answers ---------------------------------------------------------------------------------


async def test_okay_on_a_display(hass: HomeAssistant, house: House, hass_client) -> None:
    """Someone answers on a wall display: rooms and phones stop, and the phones hear who. For an hour she leaves the
    house alone and starts about nothing else. When the smoke has been gone for a minute, she says it's clear; the
    lights stay on, since people are up.
    """
    events = async_capture_events(hass, "lena_emergency")
    await house.start(hass_client)
    await house.set(SMOKE, "on")
    await house.shown("bed-tab")
    reply = await hass.services.async_call(
        DOMAIN,
        "answer_emergency",
        {"answer": "okay", "device_id": house.bedroom},
        blocking=True,
        return_response=True,
    )
    assert reply == {"understood": True, "reply": "Good. I'll stop calling. It's still going, so please be careful."}
    assert await house.shown("bed-tab") is None
    assert house.told == "Someone in the Bedroom answered. It's still going: Smoke alarm in the Kitchen."
    assert "push" not in house.calls[PHONE][-1].data["data"]  # that one isn't loud
    count = len(house.calls[PHONE])
    await house.wait(120)
    assert len(house.calls[PHONE]) == count

    with pytest.raises(HomeAssistantError) as held:
        await house.core.takeover.deed("dimming the hall").act("light", "turn_on", {"entity_id": "light.hall"})
    assert held.value.translation_key == "hands_off_in_emergency"
    kitchen = dr.async_get(hass).async_get(house.kitchen)
    assert kitchen is not None
    assert await house.core.briefings.something_to_say(house.core, kitchen) == ("", False)
    assert "Someone in the Bedroom has answered" in house.core.emergency.context()

    await house.set(SMOKE, "off")
    await house.wait(65)
    assert house.core.emergency.incident is None
    assert house.told == "It's clear again: Smoke alarm in the Kitchen."
    assert (await house.heard("bed-tab"))[-1] == "It's clear again."
    assert house.calls["turn_off"] == []
    assert [e.data["status"] for e in events] == ["started", "answered", "over"]


async def test_hands_off_ends(house: House) -> None:
    """An hour after someone answered she goes on as usual, even when a sensor stays on."""
    await house.start()
    await house.set(LEAK, "on")
    await house.core.emergency.answer(OKAY)
    assert house.core.emergency.holding
    house.freezer.tick(61 * 60)
    assert not house.core.emergency.holding


async def test_nobody_answered(house: House, hass_client) -> None:
    """It clears by itself before anyone answered: she says so. Unavailable isn't clear: a detector may have burned."""
    await house.start(hass_client)
    await house.set(SMOKE, "on")
    await house.shown("kitchen-tab")
    await house.set(SMOKE, "unavailable")
    await house.wait(90)
    assert house.core.emergency.incident is not None and len(house.loud) == 4
    await house.set(SMOKE, "off")
    await house.wait(30)
    await house.set(SMOKE, "on")  # it comes back within the minute: the same emergency
    await house.wait(40)
    assert house.core.emergency.incident is not None
    await house.set(SMOKE, "off")
    await house.wait(65)
    assert house.told == "It's clear again: Smoke alarm in the Kitchen. Nobody answered me, so please check."
    assert (await house.heard("kitchen-tab"))[-1] == "It's clear again. Nobody answered me, so please check."


async def test_answer_from_out(hass: HomeAssistant, house: House, hass_client, hass_admin_user: MockUser) -> None:
    """Someone who's out answers on their phone: the phones stop, the rooms go on until someone at home answers, or
    until they press Quiet the rooms.
    """
    await house.start(hass_client)
    hass.states.async_set("person.alex", "not_home", {"friendly_name": "Alex", "user_id": hass_admin_user.id})
    await house.set(SMOKE, "on")
    assert "At home: Sam." in house.told
    await house.press(OKAY, hass_admin_user.id)
    assert house.told.startswith("Alex answered. I'm still telling every room, until someone at home answers.")
    assert (await house.shown("kitchen-tab"))["round"] == 1
    count = len(house.calls[PHONE])
    await house.wait(35)
    assert len(house.calls[PHONE]) == count
    assert (await house.shown("kitchen-tab"))["round"] == 2
    await house.press("quiet_rooms", hass_admin_user.id)
    assert await house.shown("kitchen-tab") is None
    assert not house.core.emergency.incident.calling


async def test_answer_on_the_phone_at_home(
    hass: HomeAssistant, house: House, hass_client, hass_admin_user: MockUser
) -> None:
    """The same button by someone who's home stops both. A button of another emergency does nothing."""
    await house.start(hass_client)
    hass.states.async_set("person.alex", "home", {"friendly_name": "Alex", "user_id": hass_admin_user.id})
    await house.set(SMOKE, "on")
    hass.bus.async_fire("mobile_app_notification_action", {"action": "LENA_EMERGENCY_OKAY_another"})
    await hass.async_block_till_done()
    assert house.core.emergency.incident.calling
    await house.press(OKAY, hass_admin_user.id)
    assert await house.shown("kitchen-tab") is None
    assert house.told.startswith("Alex answered.")


async def test_spreading(house: House, hass_client) -> None:
    """Something else starts after someone answered: she calls everyone again, about both."""
    await house.start(hass_client)
    await house.set(LEAK, "on")
    await house.core.emergency.answer(OKAY)
    assert await house.shown("kitchen-tab") is None
    await house.set(SMOKE, "on")
    shown = await house.shown("kitchen-tab")
    assert shown is not None and shown["about"] == "Smoke alarm in the Kitchen. Water leak (leak)."
    assert house.calls["turn_on"]


async def test_false_alarm(house: House, hass_client) -> None:
    """Burnt toast: everything goes back as it was, everyone hears it, and it doesn't start again while the same
    sensor stays on, nor when it flickers; once it has been clear for a minute, it counts again.
    """
    await house.start(hass_client)
    await house.set(SMOKE, "on")
    await house.shown("kitchen-tab")
    house.hass.states.async_set("media_player.tv", "paused")
    assert await house.core.emergency.heard("false alarm", "Sam", house.kitchen) == (
        "Okay, a false alarm. I've told everyone."
    )
    await house.hass.async_block_till_done()
    assert house.told == "False alarm, said Sam."
    assert await house.shown("kitchen-tab") is None
    assert (await house.heard("kitchen-tab"))[-1] == "It was a false alarm."
    assert house.calls["turn_off"][0].data["entity_id"] == ["light.stairs"]
    assert dict(house.calls["turn_on"][-1].data) == {"entity_id": "light.hall", "brightness": 64}
    assert house.calls["media_play"][0].data["entity_id"] == ["media_player.tv"]
    assert house.core.emergency.context() == "" and not house.core.emergency.holding
    with pytest.raises(ValueError, match="still on after a false alarm"):
        house.core.emergency.rehearse("smoke")
    assert await house.core.emergency.answer(OKAY) == "There's no emergency right now."

    loud = len(house.loud)
    await house.wait(60)
    await house.set(SMOKE, "off")
    await house.wait(20)
    await house.set(SMOKE, "on")
    await house.wait(60)
    assert len(house.loud) == loud
    await house.set(SMOKE, "off")
    await house.wait(65)
    await house.set(SMOKE, "on")
    assert len(house.loud) == loud + 1


# ---- Shutting the water off ------------------------------------------------------------------

VALVE = "valve.main_water"


def _valves(hass: HomeAssistant, valve: str = "open") -> dict[str, list[Any]]:
    """A water valve and a switch that runs another one, and what they're asked to do."""
    hass.states.async_set(VALVE, valve, {"friendly_name": "Main water"})
    hass.states.async_set("switch.garden_water", "on", {"friendly_name": "Garden water"})
    return {
        "close_valve": async_mock_service(hass, "valve", "close_valve"),
        "open_valve": async_mock_service(hass, "valve", "open_valve"),
        "turn_off": async_mock_service(hass, "switch", "turn_off"),
        "turn_on": async_mock_service(hass, "switch", "turn_on"),
    }


async def test_shuts_the_water_off(hass: HomeAssistant, house: House, hass_client) -> None:
    """A leak closes the chosen valve and switch at once, and nothing else; she says how that goes, and at the end
    that the water is still off. She never opens it.
    """
    await house.start(hass_client, emergency_valves=[VALVE, "switch.garden_water"])
    asked = _valves(hass)
    await house.set(LEAK, "on")
    assert [c.data["entity_id"] for c in asked["close_valve"]] == [[VALVE]]
    assert [c.data["entity_id"] for c in asked["turn_off"]] == [["switch.garden_water"]]
    shown = await house.shown("kitchen-tab")
    assert shown is not None
    assert shown["advice"] == "I'm shutting the water off. Keep away from anything electric that's wet."
    assert shown["advice"] in shown["say"] and "I'm shutting the water off." in house.told

    hass.states.async_set(VALVE, "closed", {"friendly_name": "Main water"})
    hass.states.async_set("switch.garden_water", "off")
    await house.wait(35)
    shown = await house.shown("kitchen-tab")
    assert shown is not None and shown["advice"].startswith("The water is off. Keep away")
    assert len(asked["close_valve"]) == 1

    # Someone opens it again to look for the leak: she leaves it, and doesn't claim that it's off.
    hass.states.async_set(VALVE, "open", {"friendly_name": "Main water"})
    await house.wait(60)
    assert len(asked["close_valve"]) == 1 and "The water is off" not in house.told
    await house.core.emergency.answer(OKAY)
    await house.set(LEAK, "off")
    await house.wait(65)
    assert (
        house.told
        == "It's clear again: Water leak (leak). The water is still off. Open it again when you know it's dry."
    )
    assert asked["open_valve"] == asked["turn_on"] == []


async def test_the_valve_does_not_close(hass: HomeAssistant, house: House, hass_client, caplog) -> None:
    """A valve that doesn't close: tried again each round, and everyone hears that the water may still be on, also
    after someone answered.
    """
    await house.start(hass_client, emergency_valves=[VALVE])
    asked = _valves(hass)
    await house.set(LEAK, "on")
    await house.shown("kitchen-tab")
    await house.wait(65)
    assert len(asked["close_valve"]) == 3
    assert "The water may still be on: Main water didn't close" in caplog.text
    shown = await house.shown("kitchen-tab")
    assert shown is not None
    assert shown["advice"] == f"{emergency.WATER[emergency.FAILED]} {emergency.ADVICE['water']}"
    hass.states.async_set(VALVE, "closed")  # slowly, but it did
    await house.wait(30)
    assert "The water is off." in house.told
    await house.core.emergency.answer(FALSE_ALARM, "Sam")
    assert house.told.startswith("False alarm, said Sam. The water is still off.")


async def test_answered_before_the_valve_closed(hass: HomeAssistant, house: House, hass_client) -> None:
    """Whoever answered at once still hears how the valve did; from outside, with the button to quiet the rooms."""
    await house.start(hass_client, emergency_valves=[VALVE])
    _valves(hass)
    await house.set(LEAK, "on")
    await house.shown("kitchen-tab")
    await house.core.emergency.answer(OKAY, "Alex", at_home=False)
    await house.wait(50)
    assert house.told == f"{emergency.WATER[emergency.FAILED]} {emergency.ADVICE['water']}"
    assert house.calls[PHONE][-1].data["data"]["actions"][0]["title"] == "Quiet the rooms"
    await house.core.emergency.answer(FALSE_ALARM)
    await house.set(LEAK, "off")
    await house.wait(65)

    await house.set(LEAK, "on")
    await house.core.emergency.answer(OKAY, "Sam")
    assert house.told.endswith("Water leak (leak). I'm shutting the water off.")
    # Even a restart in between doesn't lose it.
    assert await hass.config_entries.async_reload(house.entry.entry_id)
    await hass.async_block_till_done()
    hass.states.async_set(VALVE, "closed")
    await house.wait(50)
    assert house.told == "The water is off."


@pytest.mark.parametrize("first", [SMOKE, GAS])
async def test_no_water_off_in_a_fire(hass: HomeAssistant, house: House, first: str) -> None:
    """With smoke or gas about she leaves the water on: it may be the sprinklers'."""
    await house.start(emergency_valves=[VALVE, "switch.garden_water"])
    asked = _valves(hass)
    await house.set(first, "on")
    await house.set(LEAK, "on")
    assert asked["close_valve"] == asked["turn_off"] == []
    assert "shutting" not in house.told


async def test_water_off_already(hass: HomeAssistant, house: House) -> None:
    """A valve that was closed before stays someone else's: she says the water is off, and nothing about opening."""
    await house.start(emergency_valves=[VALVE])
    asked = _valves(hass, "closed")
    await house.set(LEAK, "on")
    assert asked["close_valve"] == [] and "The water is off." in house.told
    await house.core.emergency.answer(FALSE_ALARM, "Sam")
    assert house.told == "False alarm, said Sam."


async def test_rehearsing_a_leak(hass: HomeAssistant, house: House, hass_client) -> None:
    """A rehearsal closes nothing; it says what she would do, and which valve can't be reached."""
    await house.start(hass_client, emergency_valves=[VALVE, "valve.gone"])
    asked = _valves(hass)
    plan = house.core.emergency.rehearse("water")
    await hass.async_block_till_done()
    assert plan["water_valves"] == ["Main water", "valve.gone"]
    assert "valve.gone can't be reached, so she can't shut the water off with it" in plan["missing"]
    shown = await house.shown("kitchen-tab")
    assert shown is not None and "In a real leak I'd shut the water off now." in shown["say"]
    await house.wait(80)
    assert asked["close_valve"] == []
    assert "**Water valve she'd close in a leak:** Main water, valve.gone" in _report(hass)


# ---- Calling for help ------------------------------------------------------------------------


async def test_call_for_help(hass: HomeAssistant, house: House, hass_client) -> None:
    """Someone on the floor calls for help: their own display tells them it's working, the others say who and where.
    Whoever answers is on their way, which everyone hears; half an hour later it's over.
    """
    await house.start(hass_client)
    said = await house.core.emergency.heard("Help!", "Sam", house.bedroom)
    assert said == f"I'm calling everyone's phones, and every room. {emergency.CANNOT_CALL}"
    await hass.async_block_till_done()
    assert house.loud[0].data["message"].startswith("Sam is calling for help in the Bedroom.")
    here, there = await house.shown("bed-tab"), await house.shown("kitchen-tab")
    assert here is not None and there is not None
    assert there["sound"] and not here["sound"]
    assert here["say"].startswith("I'm calling everyone's phones") and here["buttons"][0]["title"] == "I'm okay now"
    assert there["say"] == "Sam is calling for help in the Bedroom. If you can hear this, go to them now."
    assert there["buttons"][0]["title"] == "I'm coming"
    assert house.calls["turn_on"]  # light for whoever comes
    await house.wait(35)
    here = await house.shown("bed-tab")
    assert here is not None and here["say"] == "I'm still calling everyone. Hang on."

    assert await house.core.emergency.heard("I'm coming", None, house.kitchen) == "Good. I've told them you're coming."
    assert house.told.startswith("Someone in the Kitchen is coming.")
    assert (await house.heard("bed-tab"))[-1] == "Someone in the Kitchen is coming."
    count = len(house.calls[PHONE])
    await house.wait(29 * 60)
    assert house.core.emergency.incident is not None
    await house.wait(70)
    assert house.core.emergency.incident is None and len(house.calls[PHONE]) == count


async def test_okay_after_all(house: House, hass_client) -> None:
    """Whoever called says they're okay now: it's over, and everyone hears it. With smoke still there, it isn't."""
    await house.start(hass_client)
    house.core.emergency.call_for_help("Sam", house.bedroom)
    await house.hass.async_block_till_done()
    assert await house.core.emergency.heard("I'm okay now", None, house.bedroom) == "I'm glad. I've told everyone."
    assert house.core.emergency.incident is None and house.told == "They say they're okay now."

    await house.set(SMOKE, "on")
    house.core.emergency.call_for_help("Sam", house.bedroom)
    await house.core.emergency.answer(OKAY, "Sam", house.bedroom)
    assert house.core.emergency.incident is not None


async def test_need_help_in_a_fire(house: House, hass_client) -> None:
    """ "We need help" during the smoke alarm: everyone's called again, with where. Clearing doesn't end a call for
    help, and an answered one ends with the sensors still going.
    """
    await house.start(hass_client)
    await house.set(SMOKE, "on")
    reply = await house.core.emergency.heard("we need help", None, house.bedroom)
    assert reply == f"I'm calling everyone for help. {emergency.CANNOT_CALL}"
    await house.hass.async_block_till_done()
    assert "Smoke alarm in the Kitchen. Someone is calling for help in the Bedroom." in house.told
    await house.set(SMOKE, "off")
    await house.wait(65)
    assert house.core.emergency.incident is not None and house.core.emergency.incident.help
    await house.set(SMOKE, "on")
    await house.core.emergency.answer(OKAY, "Alex")
    await house.wait(31 * 60)
    assert house.core.emergency.incident is not None and house.core.emergency.incident.help is None


async def test_without_the_model(hass: HomeAssistant, house: House, hass_client) -> None:
    """ "Help" and the answers to it are heard with the llama.cpp server down: her agent answers them itself."""
    from homeassistant.components import conversation

    await house.start(hass_client)
    result = await conversation.async_converse(hass, "help me", None, Context(), agent_id=TALKING)
    assert result.response.speech["plain"]["speech"].startswith("I'm calling everyone's phones")
    await hass.async_block_till_done()
    assert len(house.loud) == 1


async def test_her_tool(hass: HomeAssistant, house: House) -> None:
    """What her model does with it: call for help, pass on an answer, start a rehearsal."""
    await house.start()

    async def use(**args: str) -> llm.ToolResult:
        tool = llm_api.EmergencyTool()
        return await tool.async_call(hass, llm.ToolInput(tool.name, args), context())

    assert (await use(action="call_for_help")).data["say"] == emergency.CANNOT_CALL
    assert "## Emergency right now" in house.core.context()
    assert (await use(action="rehearse")).error
    assert (await use(action="false_alarm")).data["told"] == "Okay, a false alarm. I've told everyone."
    assert (await use(action="rehearse", kind="water")).data["phones"] == [PHONE]
    assert "## Rehearsal" in house.core.emergency.context()


async def test_actions(hass: HomeAssistant, house: House, hass_read_only_user: MockUser) -> None:
    """A panic button's automation calls for help; what was said at a display may be no answer; an account that may
    not use Lena can't raise an alarm, or silence one.
    """
    await house.start()
    await hass.services.async_call(DOMAIN, "call_for_help", {"person": "Grandma", "room": "Bathroom"}, blocking=True)
    await hass.async_block_till_done()
    assert "Grandma is calling for help in the Bathroom." in house.told

    async def answer(data: dict[str, str], user_id: str | None = None) -> Any:
        return await hass.services.async_call(
            DOMAIN, "answer_emergency", data, blocking=True, return_response=True, context=Context(user_id=user_id)
        )

    assert await answer({"text": "what is that noise"}) == {"understood": False, "reply": ""}
    for service in ("call_for_help", "answer_emergency", "rehearse_emergency"):
        with pytest.raises(ServiceValidationError) as refused:
            await hass.services.async_call(
                DOMAIN, service, {}, blocking=True, context=Context(user_id=hass_read_only_user.id)
            )
        assert refused.value.translation_key == "may_not_in_emergency"
    assert (await answer({"text": "I'm on my way"}))["understood"]


# ---- Restarts --------------------------------------------------------------------------------


async def test_a_restart_in_the_middle(hass: HomeAssistant, house: House) -> None:
    """Home Assistant restarts in the middle of one: she goes on calling, and still knows how the lights were."""
    await house.start()
    await house.set(SMOKE, "on")
    count = len(house.loud)
    assert await hass.config_entries.async_reload(house.entry.entry_id)
    await hass.async_block_till_done()
    core = loaded_core(hass)
    assert core is not None and core is not house.core
    assert core.emergency.incident is not None and len(house.loud) == count + 1
    assert core.emergency.incident.lights == {"light.stairs": None, "light.hall": 64.0}

    # An answered call for help still ends by itself after a restart; a sensor of another type now isn't waited for.
    core.emergency.call_for_help("Sam")
    await core.emergency.answer(OKAY)
    hass.states.async_set(SMOKE, "on", {"device_class": "occupancy"})
    await hass.config_entries.async_reload(house.entry.entry_id)
    await hass.async_block_till_done()
    core = loaded_core(hass)
    assert core is not None and core.emergency.incident is not None and core.emergency.incident.on == {}
    await house.wait(31 * 60)
    assert core.emergency.incident is None


# ---- Rehearsing ------------------------------------------------------------------------------


async def test_rehearsal(hass: HomeAssistant, house: House, hass_client) -> None:
    """A rehearsal does all of it, says that it is one everywhere, puts everything back, and reports whom it reached
    and what's missing.
    """
    await house.start(hass_client, alert_phones=[f"notify.{PHONE}", "notify.mobile_app_gone"])
    house.freezer.tick(70)  # the bedroom's screen is off: it doesn't sync any more
    await house.shown("kitchen-tab")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    plan = await hass.services.async_call(
        DOMAIN, "rehearse_emergency", {"room": "kitchen"}, blocking=True, return_response=True
    )
    await hass.async_block_till_done()
    assert plan["displays"] == ["Kitchen tablet"] and plan["phones"] == [PHONE] and plan["lights"] == 2
    assert "Bedroom tablet isn't showing Lena right now, so it can't say it" in plan["missing"]
    shown = await house.shown("kitchen-tab")
    assert shown is not None and shown["rehearsal"]
    assert shown["say"].startswith("This is only a rehearsal. Smoke alarm in the Kitchen.")
    assert house.loud[0].data["title"] == "Rehearsal: Smoke alarm at home"
    assert house.loud[0].data["message"].startswith("This is only a rehearsal.")
    with pytest.raises(ValueError, match="going on already"):
        house.core.emergency.rehearse("smoke")

    said = await house.core.emergency.heard("we need help", None, house.kitchen)
    assert said == "That's how you'd ask for help. If you really need it, say it again."
    await house.wait(35)
    assert len(house.loud) == 2  # and no more than that
    await house.wait(45)
    assert house.core.emergency.incident is None and len(house.loud) == 2
    assert house.told == "This is only a rehearsal. It's over."
    assert house.calls["turn_off"][0].data["entity_id"] == ["light.stairs"]
    report = _report(hass)
    assert "**Displays that said it:** Kitchen tablet\n**Displays that didn't:** Bedroom tablet" in report
    assert f"**Phones that took it:** {PHONE}\n**Phones that didn't:** mobile_app_gone" in report
    assert "**Answered by:** nobody" in report


def _report(hass: HomeAssistant) -> str:
    """The notification with how the rehearsal went."""
    from homeassistant.components.persistent_notification import _async_get_or_create_notifications

    return _async_get_or_create_notifications(hass)["lena_rehearsal"]["message"]


async def test_rehearsal_answered(hass: HomeAssistant, house: House) -> None:
    """Answering a rehearsal ends it a few seconds later; "false alarm" at once."""
    await house.start()
    house.core.emergency.rehearse("help")
    await hass.async_block_till_done()
    assert "calling for help in the Kitchen" in house.told
    await house.wait(80)
    assert house.core.emergency.incident is None
    house.core.emergency.rehearse("smoke", "Attic")
    await hass.async_block_till_done()
    assert await house.core.emergency.answer(OKAY, "Sam") == "Good. That's how you'd answer me."
    await house.wait(10)
    assert house.core.emergency.incident is None and "**Answered by:** Sam" in _report(hass)
    house.core.emergency.rehearse("gas")
    await hass.async_block_till_done()
    await house.core.emergency.answer(FALSE_ALARM, "Alex")
    assert house.core.emergency.incident is None and "**Answered by:** Alex" in _report(hass)


async def test_a_real_one_in_a_rehearsal(hass: HomeAssistant, house: House, hass_client) -> None:
    """Smoke in the middle of a rehearsal: it's real now, and she says so. So does asking for help twice."""
    await house.start(hass_client)
    house.core.emergency.rehearse("water")
    await hass.async_block_till_done()
    await house.set(SMOKE, "on")
    shown = await house.shown("kitchen-tab")
    assert shown is not None and not shown["rehearsal"]
    assert shown["say"].startswith("This is real, not the rehearsal. Smoke alarm in the Kitchen.")
    await house.wait(90)
    assert house.core.emergency.incident is not None  # the rehearsal's end doesn't end it
    await house.core.emergency.answer(FALSE_ALARM)
    await house.set(SMOKE, "off")
    await house.wait(65)

    house.core.emergency.rehearse("smoke")
    await house.core.emergency.heard("help", None, house.kitchen)
    await house.core.emergency.heard("help", None, house.kitchen)
    incident = house.core.emergency.incident
    assert incident is not None and incident.help and not incident.rehearsal


async def test_nothing_to_reach(hass: HomeAssistant, house: House) -> None:
    """The plan says what's missing in a house with no sensors, phones or displays, and a speaker without a voice."""
    await house.start(worries=[], alert_phones=[])
    for sensor in CLASS:
        hass.states.async_remove(sensor)
    missing = house.core.emergency.plan("smoke")["missing"]
    assert [line.split(":")[0] for line in missing] == [
        "No smoke, gas, carbon monoxide or water sensor to watch",
        "No phone to call",
        "No room that can say it",
    ]
    hass.states.async_set("media_player.sonos", "idle")
    hass.config_entries.async_update_entry(
        house.entry, options={**house.entry.options, "emergency_speakers": ["media_player.sonos"]}
    )
    await hass.config_entries.async_reload(house.entry.entry_id)
    core = loaded_core(hass)
    assert core is not None
    assert "No text-to-speech for the speakers" in core.emergency.plan("smoke")["missing"]


def test_activity_lines(hass: HomeAssistant) -> None:
    """Home Assistant's Activity says when it started, was answered and was over."""

    from custom_components.lena import logbook

    described: dict[str, Any] = {}
    logbook.async_describe_events(hass, lambda domain, event, how: described.update({event: how}))
    data = {"status": "false_alarm", "kind": "smoke", "what": "Smoke alarm in the Kitchen.", "rehearsal": False}
    line = described["lena_emergency"](SimpleNamespace(data=data))
    assert line == {"name": "Lena", "message": "Emergency false alarm: Smoke alarm in the Kitchen."}
    line = described["lena_emergency"](SimpleNamespace(data={**data, "status": "started", "rehearsal": True}))
    assert line["message"].startswith("Emergency rehearsal started")
