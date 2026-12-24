"""Adding Lena and her settings (config_flow.py): each page saves beside the others, its lists have only what fits
(choices.py), and an entry from an older Lena keeps what someone chose (migration.py).
"""

from typing import Any
from unittest.mock import AsyncMock, patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, SupportsResponse
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er
from homeassistant.helpers.storage import Store
import pytest
from pytest_homeassistant.common import MockConfigEntry, MockUser, async_mock_service

from custom_components.lena import assistant, async_migrate_entry, brain, choices, config_flow, duties, migration
from custom_components.lena.const import DOMAIN
from custom_components.lena.runtime import loaded_core

from .test_lena import OPTIONS, open_page, setup

MODELS = "homeassistant.components.llama_cpp.api.async_list_models"
MADE = assistant.SetupResult("conversation.lena", "Lena", "conversation.lena_writing")


def there(hass: HomeAssistant, entity_id: str, device_class: str | None = None, **attributes: Any) -> str:
    """Something in the house."""
    if device_class:
        attributes["device_class"] = device_class
    hass.states.async_set(entity_id, "off", attributes)
    return entity_id


def registered(hass: HomeAssistant, entity_id: str, device_class: str, platform: str = "hue", **about: Any) -> str:
    """The same, from an integration."""
    domain, name = entity_id.split(".")
    er.async_get(hass).async_get_or_create(domain, platform, name, suggested_object_id=name, **about)
    return there(hass, entity_id, device_class)


def llama(hass: HomeAssistant, title: str = "llama.cpp", *writer: str) -> MockConfigEntry:
    """A connected llama.cpp server, with Lena writing on it when [writer] names its entity."""
    agents = [
        {"data": {}, "subentry_type": "conversation", "title": "Lena writing", "unique_id": assistant.WRITER_UNIQUE_ID}
        for _ in writer
    ]
    entry = MockConfigEntry(
        domain="llama_cpp", title=title, data={"base_url": "http://llama:8080/v1"}, subentries_data=agents
    )
    entry.add_to_hass(hass)
    entry.mock_state(hass, ConfigEntryState.LOADED)
    entry.runtime_data = title
    for entity_id, subentry in zip(writer, entry.subentries.values(), strict=True):
        er.async_get(hass).async_get_or_create(
            "conversation",
            "llama_cpp",
            subentry.subentry_id,
            suggested_object_id=entity_id.split(".")[1],
            config_entry=entry,
            config_subentry_id=subentry.subentry_id,
        )
    return entry


def fields_of(form: Any) -> dict[str, Any]:
    """A form's fields, by name."""
    return {str(key): selector for key, selector in form["data_schema"].schema.items()}


def suggested(form: Any, name: str) -> Any:
    """What a field shows to start with."""
    marker = next(key for key in form["data_schema"].schema if key == name)
    return marker.description["suggested_value"] if marker.description else marker.default()


async def send(hass: HomeAssistant, form: Any, **sent: Any) -> Any:
    """Submits a page of Configure."""
    done = await hass.config_entries.options.async_configure(form["flow_id"], sent)
    await hass.async_block_till_done()
    return done


# ---- Adding her ------------------------------------------------------------------------------


async def test_adding_her(hass: HomeAssistant) -> None:
    """Without a llama.cpp server there's one step, filled in already: everyone, and the rooms that are bedrooms. She
    can only be added once.
    """
    areas = ar.async_get(hass)
    bedroom, den = areas.async_create("Mia's bedroom"), areas.async_create("Den", icon="mdi:bed-king")
    areas.async_create("Kitchen")
    hass.states.async_set("person.alex", "home")
    async_mock_service(hass, "notify", "mobile_app_pixel")
    form = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert form["type"] == "form" and form["step_id"] == "home"
    assert list(fields_of(form)) == ["people", "bedrooms", "alert_phones"]
    assert suggested(form, "people") == ["person.alex"]
    assert set(suggested(form, "bedrooms")) == {bedroom.id, den.id}
    sent = {"people": ["person.alex"], "bedrooms": [bedroom.id], "alert_phones": ["notify.mobile_app_pixel"]}
    done = await hass.config_entries.flow.async_configure(form["flow_id"], sent)
    assert done["type"] == "create_entry" and done["title"] == "Lena"
    # Everyone isn't saved as a list, so whoever is added to Home Assistant later counts too.
    assert done["options"] == {"bedrooms": [bedroom.id], "alert_phones": ["notify.mobile_app_pixel"]}
    await hass.async_block_till_done()
    hass.states.async_set("person.sam", "home")
    core = loaded_core(hass)
    assert core is not None and core.people == ["person.alex", "person.sam"]
    assert (await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"}))["type"] == "abort"


async def test_adding_her_to_an_empty_home(hass: HomeAssistant) -> None:
    """Nobody, no rooms and no phones: there's nothing to ask."""
    done = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert done["type"] == "create_entry" and done["options"] == {}


async def test_adding_her_with_her_voice_assistant(hass: HomeAssistant) -> None:
    """With a llama.cpp server that's the first step, with the models it has; it stays there when it doesn't work."""
    server = llama(hass)
    hass.states.async_set("person.alex", "home")
    with patch(MODELS, AsyncMock(return_value=["tiny", assistant.DEFAULT_MODEL])):
        form = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
        assert form["step_id"] == "user" and list(fields_of(form)) == ["set_up_assistant", "assistant_model"]
        assert suggested(form, "assistant_model") == assistant.DEFAULT_MODEL
        assert fields_of(form)["assistant_model"].config["options"] == [assistant.DEFAULT_MODEL, "tiny"]
        sent = {"set_up_assistant": True, "assistant_model": "tiny"}
        with patch.object(assistant, "async_set_up", AsyncMock(side_effect=assistant.SetupError("small_context"))):
            form = await hass.config_entries.flow.async_configure(form["flow_id"], sent)
        assert form["errors"] == {"base": "small_context"} and suggested(form, "assistant_model") == "tiny"
        with patch.object(assistant, "async_set_up", AsyncMock(return_value=MADE)) as made:
            form = await hass.config_entries.flow.async_configure(form["flow_id"], sent)
        made.assert_awaited_once_with(hass, server.entry_id, "tiny")
        assert form["step_id"] == "home"
        done = await hass.config_entries.flow.async_configure(form["flow_id"], {})
    assert done["options"] == {"assistant_model": "tiny", "assistant_server": server.entry_id}


async def test_adding_her_without_setting_it_up(hass: HomeAssistant) -> None:
    """Not ticked: nothing is made."""
    llama(hass)
    with patch(MODELS, AsyncMock(return_value=[])), patch.object(assistant, "async_set_up", AsyncMock()) as made:
        form = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
        sent = {"set_up_assistant": False, "assistant_model": "tiny"}
        done = await hass.config_entries.flow.async_configure(form["flow_id"], sent)
    assert done["type"] == "create_entry" and not made.called


# ---- The pages -------------------------------------------------------------------------------


async def test_the_menu(hass: HomeAssistant) -> None:
    """A page with nothing on it isn't in the menu."""
    entry = await setup(hass, {})
    menu = await hass.config_entries.options.async_init(entry.entry_id)
    always = ["home", "displays", "worries", "emergencies", "by_herself", "privacy"]
    assert menu["menu_options"] == always
    there(hass, "calendar.birthdays")
    there(hass, "tts.piper")
    llama(hass)
    menu = await hass.config_entries.options.async_init(entry.entry_id)
    assert menu["menu_options"] == [
        "home",
        "displays",
        "worries",
        "emergencies",
        "by_herself",
        "special_days",
        "privacy",
        "voice",
        "voice_assistant",
    ]


async def test_a_page_saves_by_itself(hass: HomeAssistant) -> None:
    """A page replaces what it shows, so a cleared field goes back to its default, and leaves every other page's
    settings as they are, also one that isn't on any page.
    """
    kept = {"worries": ["binary_sensor.leak"], "display_look": "sheet", "alert_agent": "conversation.mine"}
    entry = await setup(hass, {**kept, "household": ["Yuki (dog)"], "people": ["person.alex"], "morning": "07:15:00"})
    form = await open_page(hass, entry, "home")
    assert suggested(form, "morning") == "07:15:00" and suggested(form, "bedtime") == brain.DEFAULTS["bedtime"]
    assert suggested(form, "people") == ["person.alex"] and "weather" not in fields_of(form)  # there's only one
    done = await send(hass, form, people=["person.alex", "person.sam"], morning="06:00:00", bedtime="22:00:00")
    assert done["type"] == "create_entry"
    assert entry.options == {**kept, "morning": "06:00:00", "bedtime": "22:00:00"}
    assert hass.states.get("select.lena_mood") is not None  # loaded again fine


async def test_every_page_opens_and_saves(hass: HomeAssistant) -> None:
    """Sent back as it's shown, each page changes nothing she goes by."""
    entry = await setup(hass, OPTIONS)
    there(hass, "calendar.birthdays")
    there(hass, "tts.piper")
    core = loaded_core(hass)
    assert core is not None
    before = {key: core.opt(key) for key in brain.DEFAULTS}
    for page in ("home", "worries", "emergencies", "by_herself", "special_days", "privacy", "voice"):
        form = await open_page(hass, entry, page)
        shown = {name: value for name in fields_of(form) if (value := suggested(form, name)) not in (None, [])}
        assert (await send(hass, form, **shown))["type"] == "create_entry", page
    core = loaded_core(hass)
    assert core is not None and {key: core.opt(key) for key in brain.DEFAULTS} == before
    assert core.people == OPTIONS["people"] and core.worries == OPTIONS["worries"]


async def test_only_asked_with_a_choice(hass: HomeAssistant) -> None:
    """The only weather service is hers without asking; with two there's a choice, and with the chosen one gone too."""
    entry = await setup(hass, {})
    core = loaded_core(hass)
    assert core is not None and core.weather_entity == "weather.home"
    there(hass, "weather.cabin")
    assert core.weather_entity is None
    form = await open_page(hass, entry, "home")
    assert fields_of(form)["weather"].config["include_entities"] == ["weather.cabin", "weather.home"]
    await send(hass, form, morning="06:30:00", bedtime="22:30:00", weather="weather.cabin")
    hass.states.async_remove("weather.cabin")
    core = loaded_core(hass)
    assert core is not None and core.weather_entity == "weather.cabin"
    assert "weather" in fields_of(await open_page(hass, entry, "home"))


async def test_what_was_chosen_stays_in_the_list(hass: HomeAssistant) -> None:
    """Something that doesn't fit, or isn't there right now, but was chosen before can still be saved."""
    entry = await setup(hass, {"worries": ["binary_sensor.motion", "binary_sensor.gone"]})
    there(hass, "binary_sensor.motion", "motion")
    form = await open_page(hass, entry, "worries")
    listed = fields_of(form)["worries"].config["include_entities"]
    assert listed == ["binary_sensor.leak", "binary_sensor.motion", "binary_sensor.gone"]
    assert (await send(hass, form, worries=["binary_sensor.gone"]))["type"] == "create_entry"
    assert entry.options["worries"] == ["binary_sensor.gone"]


async def test_who_may_use_her(hass: HomeAssistant) -> None:
    """The other people with an account, and one chosen before who's gone; no question in a home of admins."""
    entry = await setup(hass, {})
    assert "access_users" not in fields_of(await open_page(hass, entry, "privacy"))
    kid = MockUser(name="Kid").add_to_hass(hass)
    MockUser(name="Boss", is_owner=True).add_to_hass(hass)
    hass.config_entries.async_update_entry(entry, options={"access_users": ["gone"]})
    selector = fields_of(await open_page(hass, entry, "privacy"))["access_users"]
    assert [option["value"] for option in selector.config["options"]] == [kid.id, "gone"]


async def test_phones_by_name(hass: HomeAssistant) -> None:
    """Phones are listed by their own names, and only phones."""
    MockConfigEntry(domain="mobile_app", data={"device_name": "Alex's Pixel"}).add_to_hass(hass)
    for service in ("mobile_app_alex_s_pixel", "mobile_app_old_phone", "persistent_notification"):
        async_mock_service(hass, "notify", service)
    assert choices.phones(hass) == {
        "notify.mobile_app_alex_s_pixel": "Alex's Pixel",
        "notify.mobile_app_old_phone": "Old phone",
    }


async def test_her_voice_assistant_page(hass: HomeAssistant) -> None:
    """The button sets it up; Lena writing is there after that, so an agent chosen for it before is let go."""
    entry = await setup(
        hass, {"alert_agent": "conversation.mine", "memory_tidy_task": "ai_task.mine", "curious": False}
    )
    first, second = llama(hass, "Attic"), llama(hass, "Cellar")

    async def models(client: str) -> list[str]:
        if client == "Cellar":
            raise OSError("off")
        return ["only-one"]

    with patch(MODELS, models):
        form = await open_page(hass, entry, "voice_assistant")
        assert suggested(form, "assistant_model") == "only-one"
        assert suggested(form, "assistant_server") == first.entry_id
        sent = {"assistant_server": second.entry_id, "assistant_model": "typed"}
        with patch.object(assistant, "async_set_up", AsyncMock(side_effect=assistant.SetupError("no_agent"))):
            form = await send(hass, form, **sent)
        assert form["errors"] == {"base": "no_agent"} and suggested(form, "assistant_model") == "typed"
        with patch.object(assistant, "async_set_up", AsyncMock(return_value=MADE)):
            assert (await send(hass, form, **sent))["type"] == "create_entry"
        assert entry.options == {**sent, "curious": False}
        # A server that isn't connected has nothing to list, and one that's gone is forgotten with its model.
        first.mock_state(hass, ConfigEntryState.SETUP_RETRY)
        assert await config_flow._async_models(hass, first.entry_id) == []
        hass.config_entries.async_update_entry(entry, options={"assistant_server": "gone", "assistant_model": "old"})
        form = await open_page(hass, entry, "voice_assistant")
        assert suggested(form, "assistant_model") == assistant.DEFAULT_MODEL


# ---- What fits -------------------------------------------------------------------------------


async def test_worries_and_habits(hass: HomeAssistant) -> None:
    """Problems, doors and helpers of your own; no motion, blinds, setup switches or what's hidden."""
    door = registered(hass, "binary_sensor.back_door", "door")
    leak = there(hass, "binary_sensor.sink", "moisture")
    mine = there(hass, "binary_sensor.freezer_warm")
    garage, blind = there(hass, "cover.garage", "garage"), there(hass, "cover.den", "blind")
    lock, light = there(hass, "lock.front"), there(hass, "light.hall")
    there(hass, "binary_sensor.hall", "motion")
    registered(hass, "binary_sensor.update_ready", "")  # no type, and not of the household's making
    for name, about in (
        ("binary_sensor.battery_problem", {"entity_category": EntityCategory.DIAGNOSTIC}),
        ("switch.status_led", {"entity_category": EntityCategory.CONFIG}),
        ("binary_sensor.old_door", {"hidden_by": er.RegistryEntryHider.USER}),
    ):
        registered(hass, name, "door", **about)
    assert choices.worries(hass) == sorted([door, leak, mine, garage, lock])
    assert choices.leave_checks(hass) == sorted([door, mine, garage, lock])
    assert choices.routines(hass) == sorted([door, mine, garage, blind, lock, light])
    assert choices.comfort_covers(hass) == [blind]


async def test_weather_stations(hass: HomeAssistant) -> None:
    """Everything a device with wind or rain measures, and what says it's outside; else any temperature."""
    entry = MockConfigEntry(domain="ecowitt")
    entry.add_to_hass(hass)
    fridge = there(hass, "sensor.fridge", "temperature")
    there(hass, "sensor.power", "power")
    assert choices.local_weather(hass) == [fridge]
    porch = there(hass, "sensor.porch_humidity", "humidity")
    assert choices.local_weather(hass) == [porch]
    device = dr.async_get(hass).async_get_or_create(config_entry_id=entry.entry_id, identifiers={("ecowitt", "1")})
    for name, kind in (("wind", "wind_speed"), ("air", "temperature")):
        registered(hass, f"sensor.{name}", kind, "ecowitt", device_id=device.id, config_entry=entry)
    assert choices.local_weather(hass) == ["sensor.air", porch, "sensor.wind"]


async def test_what_is_hers_to_use(hass: HomeAssistant) -> None:
    """Never touch these has only what she could touch, also what's on it already; asking is about players too."""
    lamp, plug = there(hass, "light.lamp"), there(hass, "switch.plug")
    tv = there(hass, "media_player.tv", "tv", supported_features=256)
    there(hass, "media_player.radio")  # can't be switched off
    there(hass, "cover.gate", "gate")
    there(hass, "lock.front")
    await setup(hass, {"never_touch": [lamp]})
    core = loaded_core(hass)
    assert core is not None
    assert choices.may_touch(core) == [lamp, plug] and choices.may_touch(core, "light") == [lamp]
    assert choices.never_ask(core) == [lamp, tv, plug]


async def test_emergencies(hass: HomeAssistant) -> None:
    """Only sensors she can't find by their type, speakers that can play something and aren't a TV, and valves."""
    named = there(hass, "binary_sensor.g5_smoke_alarm_detected")
    rain = there(hass, "binary_sensor.rain", "moisture")
    there(hass, "binary_sensor.hall", "smoke")
    there(hass, "binary_sensor.window", "window")
    speaker = there(hass, "media_player.sonos", "speaker", supported_features=512)
    there(hass, "media_player.tv", "tv", supported_features=512)
    there(hass, "media_player.old", supported_features=1)
    valve, switch = there(hass, "valve.main"), there(hass, "switch.water_main")
    there(hass, "switch.coffee")
    await setup(hass, {})
    core = loaded_core(hass)
    assert core is not None
    assert choices.emergency_sensors(core) == [named, rain]
    assert choices.emergency_speakers(hass) == [speaker]
    assert choices.emergency_valves(hass) == [switch, valve]


async def test_cameras_and_shopping(hass: HomeAssistant) -> None:
    """Detections of people and pets (a notification has no cat in it), zones but home, and lists she can add to."""
    person, dog = there(hass, "binary_sensor.door_person_detected"), there(hass, "binary_sensor.yard_dog_occupancy")
    there(hass, "binary_sensor.notification_waiting")
    there(hass, "binary_sensor.yard_car_detected")
    shop, script = there(hass, "zone.aldi"), there(hass, "script.party")
    there(hass, "zone.home")
    groceries = there(hass, "todo.groceries", supported_features=1)
    there(hass, "todo.read_only")
    await setup(hass, {})
    assert choices.detections(hass) == [person, dog]
    assert choices.shops(hass) == [shop] and choices.celebrate(hass) == [script]
    assert choices.shopping_lists(hass) == [groceries]


# ---- What writes for her ---------------------------------------------------------------------


async def test_lena_writing_comes_first(hass: HomeAssistant) -> None:
    """Once Lena writing is there it writes and tidies, whatever else was chosen, and what she remembers never goes to
    the AI Task; one that isn't loaded, or can control the house, isn't used and isn't replaced by it either.
    """
    writer = "conversation.lena_writing"
    entry = await setup(hass, {"alert_agent": "conversation.mine"})
    hass.states.async_set("conversation.mine", "on", {"supported_features": 0})
    hass.states.async_set("ai_task.cloud", "unknown")
    core = entry.runtime_data
    assert core.writing_agent() == "conversation.mine" and core.ai_task_writes()
    llama(hass, "llama.cpp", writer)
    assert assistant.lena_writer(hass) == writer
    assert core.writing_agent() is None and not core.ai_task_writes() and not core.writes()  # not loaded yet
    hass.states.async_set(writer, "on", {"supported_features": 1})
    assert core.writing_agent() is None
    hass.states.async_set(writer, "on", {"supported_features": 0})
    assert core.writing_agent() == writer
    cloud = async_mock_service(hass, "ai_task", "generate_data", supports_response=SupportsResponse.ONLY)
    reply = {"response": {"speech": {"plain": {"speech": "[1] Tidy."}}}}
    asked = async_mock_service(hass, "conversation", "process", response=reply, supports_response=SupportsResponse.ONLY)
    assert await core._tidy_answer("Tidy this") == "[1] Tidy."
    assert asked[0].data["agent_id"] == writer and cloud == []


# ---- From an older Lena ----------------------------------------------------------------------


def older(hass: HomeAssistant, minor_version: int = 2, **options: Any) -> MockConfigEntry:
    """Lena's entry as an older version saved it."""
    entry = MockConfigEntry(domain=DOMAIN, title="Lena", options=options, version=1, minor_version=minor_version)
    entry.add_to_hass(hass)
    return entry


async def test_choices_are_kept(hass: HomeAssistant, hass_storage: dict[str, Any]) -> None:
    """Every setting there still is keeps what was chosen, off included; the ones that are gone are dropped, and what
    she was told not to look after stays with the household.
    """
    hass_storage["lena.duties"] = {"version": 1, "data": {"stopped": ["comfort"], "bed": {"2026-11-01": 640}}}
    kept = {
        "people": ["person.alex"],
        "emergencies_on": False,
        "know_voices": True,
        "curious": False,
        "look_cameras": ["camera.door"],
        "take_over": "ask",
        "never_touch": ["light.hall"],
        "alert_agent": "conversation.mine",
        "display_look": "sheet",
    }
    gone = dict.fromkeys(migration.GONE, 5) | {
        "duties": ["close_up", "wind_down", "pet_lamp", "gentle_mornings", "mind_heat", "movie_lights"],
        "speak_first": [],
        "memory_tidy_days": 30,
    }
    entry = older(hass, **kept, **gone)
    assert await async_migrate_entry(hass, entry)
    assert entry.options == kept and entry.minor_version == 3
    data = await Store(hass, 1, "lena.duties").async_load()
    assert data == {"stopped": ["comfort", "tidy_rooms", "pause_for_calls"], "bed": {"2026-11-01": 640}}
    assert set(migration.TICKS) == set(duties.DUTIES)
    assert not migration.GONE & set(brain.DEFAULTS)


@pytest.mark.parametrize(
    ("options", "became"),
    [
        ({}, {}),
        ({"speak_first": ["season"], "speak_daily": 6}, {"brings_up": "everything"}),
        ({"speak_first": ["season"], "speak_daily": 0}, {"brings_up": "worries"}),
        ({"speak_first": [], "speak_daily": 3}, {}),
        ({"memory_tidy_days": 0}, {"tidy_memory": False}),
        ({"memory_tidy_days": 7}, {}),
    ],
)
async def test_what_choices_became(hass: HomeAssistant, options: dict[str, Any], became: dict[str, Any]) -> None:
    """How much she brings up follows the ticks there were, and never tidying stays never."""
    entry = older(hass, **options)
    assert await async_migrate_entry(hass, entry)
    assert entry.options == became


async def test_from_the_first_version(hass: HomeAssistant) -> None:
    """Lights for a film and pausing for a call came after a list was saved, so they count as ticked. With Lena writing
    there, another agent chosen to write is let go. One from a newer Lena isn't loaded.
    """
    llama(hass, "llama.cpp", "conversation.lena_writing")
    entry = older(hass, 1, duties=["close_up"], alert_agent="conversation.mine", memory_tidy_task="ai_task.cloud")
    assert await async_migrate_entry(hass, entry)
    assert entry.options == {} and entry.minor_version == 3
    data = await Store(hass, 1, "lena.duties").async_load()
    assert "movie_lights" not in data["stopped"] and "comfort" in data["stopped"]
    newer = MockConfigEntry(domain=DOMAIN, version=2)
    newer.add_to_hass(hass)
    assert not await async_migrate_entry(hass, newer)


async def test_how_much_she_brings_up(hass: HomeAssistant) -> None:
    """Something that isn't one of the choices is the usual."""
    for saved, expected in ((None, "essentials"), ("everything", "everything"), ("nonsense", "essentials")):
        for entry in hass.config_entries.async_entries(DOMAIN):
            await hass.config_entries.async_remove(entry.entry_id)
        await setup(hass, {"brings_up": saved} if saved else {})
        core = loaded_core(hass)
        assert core is not None and core.brings_up == expected
