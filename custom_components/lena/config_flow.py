"""Adding Lena (one step: whether to set up her voice assistant) and her settings (Configure), which opens as a menu:

- **Lena**: who she misses, what she notices, her day, and, in sections, her rooms and household, speaking first, the
  wake word, routines, her own opinions and her voice assistant.
- **Displays**: what's the same on every display (display_settings.py).
- **One display**: photos and cameras of its own.

Every page saves beside the others' settings, in the entry's options.
"""

from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlowWithReload
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers.selector import (
    AreaSelector,
    AreaSelectorConfig,
    BooleanSelector,
    ConversationAgentSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
    TimeSelector,
)
import probatio

from . import albums, assistant, brain, display_settings, duties, stories, takeover, thinking
from .const import (
    CONF_ACCESS_USERS,
    CONF_ALERT_AGENT,
    CONF_ALERT_ALL_CLEAR,
    CONF_ALERT_PHONES,
    CONF_ASSISTANT_MODEL,
    CONF_ASSISTANT_SERVER,
    CONF_ASSISTANT_SET_UP,
    CONF_AWAY_HOURS,
    CONF_BEDROOMS,
    CONF_BEDTIME,
    CONF_CALENDARS,
    CONF_CELEBRATE,
    CONF_COMFORT_COVERS,
    CONF_CURIOUS,
    CONF_DISPLAY_ALBUM,
    CONF_DISPLAY_CAMERAS,
    CONF_DISPLAY_CUTTING_IN,
    CONF_DISPLAY_KEEP_LISTENING,
    CONF_DISPLAY_LOOK,
    CONF_DISPLAY_OWN,
    CONF_DISPLAY_SCREENSAVER,
    CONF_DISPLAY_SCREENSAVER_AFTER,
    CONF_DISPLAY_SENSITIVITY,
    CONF_DISPLAY_SPEAK_FIRST,
    CONF_DISPLAY_UPDATES,
    CONF_DISPLAY_WAKE_SCREEN,
    CONF_DISPLAY_WAKE_WORD,
    CONF_DUTIES,
    CONF_EMERGENCIES,
    CONF_EMERGENCY_LIGHTS,
    CONF_EMERGENCY_SENSORS,
    CONF_EMERGENCY_SPEAKERS,
    CONF_EMERGENCY_VALVES,
    CONF_EMPTY_HOURS,
    CONF_ENTRANCES,
    CONF_EVERYDAY_VOICE,
    CONF_FEELING_VOICE,
    CONF_FOLLOW_UP_LISTEN,
    CONF_GOODNIGHT,
    CONF_HERS_DAYS,
    CONF_HOUSEHOLD,
    CONF_LEAVE_CHECKS,
    CONF_LOCAL_WEATHER,
    CONF_LOOK_CAMERAS,
    CONF_MOMENT_MINUTES,
    CONF_MOOD_CHANGE_CHANCE,
    CONF_MOOD_HOLD_HOURS,
    CONF_MORNING,
    CONF_NEVER_TOUCH,
    CONF_PEOPLE,
    CONF_PET_LAMP,
    CONF_PHONE_ASKS,
    CONF_QUICK_ANSWERS,
    CONF_ROUTINE_WATCH_DAYS,
    CONF_ROUTINES,
    CONF_SEEING,
    CONF_SHOPPING_LIST,
    CONF_SHOPS,
    CONF_SPEAK,
    CONF_SPEAK_DAILY,
    CONF_STORY_LIGHTS,
    CONF_STORY_MINUTES,
    CONF_TAKE_OVER,
    CONF_THINKING,
    CONF_TIDY_DAYS,
    CONF_TIDY_TASK,
    CONF_UPKEEP,
    CONF_VOICES,
    CONF_WAKE_ONE,
    CONF_WAKE_WINDOW,
    CONF_WEATHER,
    CONF_WEATHER_CHANCE,
    CONF_WORRIES,
    DISPLAY_PREFIX,
    DOMAIN,
    NAME,
    SECTIONS,
)
from .display_defaults import CHOICES, DEFAULTS
from .display_settings import CLOCK, OFF, OWN_CAMERAS, OWN_PHOTOS, PHOTOS, SCREENSAVERS, SOME, WALKING_IN
from .displays import display_id_of, displays
from .replies import as_dict
from .tts import her_voice


def _assistant_fields(hass: HomeAssistant, server: str | None, model: str | None, set_up: bool) -> dict[Any, Any]:
    """The voice assistant's fields: the tick, which llama.cpp server and which model. Empty when Home
    Assistant has no llama.cpp server yet (add the llama.cpp integration first, then run it from Configure).
    A saved server that isn't a llama.cpp server any more (an Ollama one, from before 2026.12.6) is
    forgotten, and its model name with it, since llama-server names its models differently.
    """
    servers = assistant.llama_cpp_servers(hass)
    if not servers:
        return {}
    if server not in {entry_id for entry_id, _ in servers}:
        server, model = None, None
    return {
        probatio.Required(CONF_ASSISTANT_SET_UP, default=set_up): BooleanSelector(),
        probatio.Required(CONF_ASSISTANT_SERVER, default=server or servers[0][0]): SelectSelector(
            SelectSelectorConfig(
                options=[SelectOptionDict(value=entry_id, label=title) for entry_id, title in servers],
                mode=SelectSelectorMode.DROPDOWN,
            )
        ),
        probatio.Required(CONF_ASSISTANT_MODEL, default=model or assistant.DEFAULT_MODEL): TextSelector(),
    }


async def _async_assistant(hass: HomeAssistant, settings: dict[str, Any]) -> dict[str, str]:
    """Sets up her voice assistant when the tick is on (assistant.py), and takes the tick out of
    [settings] either way, so it's never saved. With no agent chosen for alerts, her writing agent becomes
    it, so tidying her memory and her alerts have room to think. The form's errors, empty when it worked
    or wasn't asked.
    """
    if not settings.pop(CONF_ASSISTANT_SET_UP, False):
        return {}
    try:
        result = await assistant.async_set_up(
            hass, settings.get(CONF_ASSISTANT_SERVER, ""), settings.get(CONF_ASSISTANT_MODEL, "")
        )
    except assistant.SetupError as error:
        return {"base": str(error)}
    if not settings.get(CONF_ALERT_AGENT):
        settings[CONF_ALERT_AGENT] = result.writer
    return {}


class LenaConfigFlow(ConfigFlow, domain=DOMAIN):
    """Adding Lena: one step. She's a single entry per Home Assistant (single_config_entry in the
    manifest); everything else is set later under Configure.

    VERSION and MINOR_VERSION describe what the entry stores; a change to its data or options raises one of them
    and adds a step to async_migrate_entry (__init__.py), so existing installs move over without being re-added.
    """

    VERSION = 1
    MINOR_VERSION = 2

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The only step: with a llama.cpp server in Home Assistant, whether to set up her voice assistant on
        it (ticked to start with). Creates the entry with only the assistant's server and model as options,
        so every other setting starts at its default.
        """
        errors: dict[str, str] = {}
        if user_input is not None:
            options = dict(user_input)
            errors = await _async_assistant(self.hass, options)
            if not errors:
                return self.async_create_entry(title=NAME, data={}, options=options)
        values = user_input or {}
        return self.async_show_form(
            step_id="user",
            data_schema=probatio.Schema(
                _assistant_fields(
                    self.hass,
                    values.get(CONF_ASSISTANT_SERVER),
                    values.get(CONF_ASSISTANT_MODEL),
                    True,
                )
            ),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> LenaOptionsFlow:
        """Her settings (Configure), in an options flow so they can change without removing her."""
        return LenaOptionsFlow()


def _number(low: float, high: float, unit: str, step: float = 1) -> NumberSelector:
    """A number box (not a slider) with a unit, for settings where an exact value matters more than
    dragging.
    """
    return NumberSelector(
        NumberSelectorConfig(min=low, max=high, step=step, unit_of_measurement=unit, mode=NumberSelectorMode.BOX)
    )


def _choice(key: str, options: tuple[str, ...] | list[str]) -> SelectSelector:
    """One of a few, listed under the field, in the words strings.json has for [key]."""
    return SelectSelector(
        SelectSelectorConfig(options=list(options), mode=SelectSelectorMode.LIST, translation_key=key)
    )


def _cameras(cameras: dict[str, str]) -> SelectSelector:
    """Any of the house's cameras, by name."""
    return SelectSelector(
        SelectSelectorConfig(
            options=[SelectOptionDict(value=k, label=v) for k, v in cameras.items()],
            multiple=True,
            mode=SelectSelectorMode.LIST,
        )
    )


# The tick to choose another album (never saved).
CHANGE_ALBUM = "change_album"
# In One display: keep to what the home has.
SAME = "same"
# Choosing an album: this folder is the one, or start again from the top (the other choices are folders' ids).
USE_THIS = "use_this"
START_OVER = "start_over"


class LenaOptionsFlow(OptionsFlowWithReload):
    """Configure: a menu of pages, one for herself and two for the displays."""

    def __init__(self) -> None:
        """Nothing chosen yet."""
        self._display: str | None = None  # the display whose own settings these are, None for the home's
        self._changes: dict[str, Any] = {}  # what's saved once the album is chosen too
        self._folder: str | None = None  # the folder of photos that's open, None at the top
        self._title = ""  # and its name

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The menu. One display is in it once there's a display."""
        pages = ["lena", "displays"]
        if displays(self.hass, self.config_entry.entry_id):
            pages.append("display")
        return self.async_show_menu(step_id="init", menu_options=pages)

    # ---- The displays ------------------------------------------------------------------------

    async def async_step_displays(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """What's the same on every display in the home (display_settings.py)."""
        options = self.config_entry.options
        errors: dict[str, str] = {}
        if user_input is not None:
            typed = str(user_input.get(CONF_DISPLAY_UPDATES) or "").strip()
            address = display_settings.update_address(typed) if typed else ""
            if address is None:
                errors[CONF_DISPLAY_UPDATES] = "bad_update_address"
            errors |= self._no_media(user_input[CONF_DISPLAY_SCREENSAVER], CONF_DISPLAY_SCREENSAVER)
            if not errors:
                changes = {key: value for key, value in user_input.items() if key != CHANGE_ALBUM}
                changes[CONF_DISPLAY_SCREENSAVER_AFTER] = int(changes[CONF_DISPLAY_SCREENSAVER_AFTER])
                changes[CONF_DISPLAY_CAMERAS] = changes.get(CONF_DISPLAY_CAMERAS, [])
                changes[CONF_DISPLAY_UPDATES] = address
                self._changes, self._display = changes, None
                if changes[CONF_DISPLAY_SCREENSAVER] == PHOTOS and (
                    user_input.get(CHANGE_ALBUM) or not options.get(CONF_DISPLAY_ALBUM)
                ):
                    return await self.async_step_album()
                return self._save(changes)

        shown = user_input or options

        def saved(key: str, default: Any = None) -> Any:
            return shown.get(key, DEFAULTS.get(key, default))

        def one_of(key: str) -> tuple[probatio.Required, SelectSelector]:
            """One of a few settled choices, showing the one there is now."""
            return probatio.Required(key, default=str(saved(key))), _choice(key, [str(c) for c in CHOICES[key]])

        def walking_in(key: str) -> tuple[probatio.Required, SelectSelector]:
            """Which displays do something when someone walks in: "only where they did" is there while any did."""
            some = display_settings.had_sensor(options, key)
            modes = [mode for mode in WALKING_IN if mode != SOME or some]
            now = saved(key, SOME)
            return probatio.Required(key, default=now if now in modes else OFF), _choice(key, modes)

        cameras = display_settings.cameras(self.hass)
        schema = probatio.Schema(
            dict(
                [
                    one_of(CONF_DISPLAY_WAKE_WORD),
                    one_of(CONF_DISPLAY_SENSITIVITY),
                    one_of(CONF_DISPLAY_KEEP_LISTENING),
                    one_of(CONF_DISPLAY_CUTTING_IN),
                    one_of(CONF_DISPLAY_LOOK),
                    (
                        probatio.Required(CONF_DISPLAY_SCREENSAVER, default=saved(CONF_DISPLAY_SCREENSAVER, CLOCK)),
                        _choice(CONF_DISPLAY_SCREENSAVER, SCREENSAVERS),
                    ),
                    *self._change_album(as_dict(options.get(CONF_DISPLAY_ALBUM))),
                    one_of(CONF_DISPLAY_SCREENSAVER_AFTER),
                    (
                        probatio.Optional(
                            CONF_DISPLAY_CAMERAS,
                            default=[c for c in saved(CONF_DISPLAY_CAMERAS, []) if c in cameras],
                        ),
                        _cameras(cameras),
                    ),
                    walking_in(CONF_DISPLAY_WAKE_SCREEN),
                    walking_in(CONF_DISPLAY_SPEAK_FIRST),
                    (
                        probatio.Optional(
                            CONF_DISPLAY_UPDATES, description={"suggested_value": saved(CONF_DISPLAY_UPDATES, "")}
                        ),
                        TextSelector(TextSelectorConfig(type=TextSelectorType.URL)),
                    ),
                ]
            )
        )
        return self.async_show_form(
            step_id="displays",
            data_schema=schema,
            errors=errors,
            description_placeholders={"album": self._album_name(as_dict(options.get(CONF_DISPLAY_ALBUM)))},
        )

    async def async_step_display(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Which display gets photos or cameras of its own."""
        there = {
            display_id: device.name_by_user or device.name or display_id
            for device in displays(self.hass, self.config_entry.entry_id)
            if (display_id := display_id_of(device))
        }
        if user_input is not None:
            self._display = user_input["display"]
            return await self.async_step_own()
        options = [SelectOptionDict(value=k, label=v) for k, v in sorted(there.items(), key=lambda d: d[1].lower())]
        return self.async_show_form(
            step_id="display",
            data_schema=probatio.Schema(
                {
                    probatio.Required("display"): SelectSelector(
                        SelectSelectorConfig(options=options, mode=SelectSelectorMode.LIST)
                    )
                }
            ),
        )

    async def async_step_own(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """One display's own photos and cameras, or the home's."""
        everyone = as_dict(self.config_entry.options.get(CONF_DISPLAY_OWN))
        own = as_dict(everyone.get(self._display or ""))
        photos = as_dict(own.get(OWN_PHOTOS))
        album = as_dict(photos.get("album"))
        errors: dict[str, str] = {}
        if user_input is not None:
            screensaver = user_input["own_screensaver"]
            errors = self._no_media(screensaver, "own_screensaver")
            if not errors:
                # What isn't on this page (a motion sensor it had) stays.
                changed = {k: v for k, v in own.items() if k not in (OWN_PHOTOS, OWN_CAMERAS)}
                if screensaver != SAME:
                    changed[OWN_PHOTOS] = {"on": screensaver == PHOTOS, "album": album}
                if user_input["own_cameras"]:
                    changed[OWN_CAMERAS] = user_input.get(CONF_DISPLAY_CAMERAS, [])
                self._changes = {CONF_DISPLAY_OWN: {**everyone, str(self._display): changed}}
                if screensaver == PHOTOS and (user_input.get(CHANGE_ALBUM) or not album):
                    return await self.async_step_album()
                return self._save(self._changes)

        now = SAME if not photos else PHOTOS if photos.get("on") else CLOCK
        cameras = display_settings.cameras(self.hass)
        chosen = own.get(OWN_CAMERAS, self.config_entry.options.get(CONF_DISPLAY_CAMERAS, []))
        schema = probatio.Schema(
            dict(
                [
                    (
                        probatio.Required("own_screensaver", default=now),
                        _choice("own_screensaver", [SAME, *SCREENSAVERS]),
                    ),
                    *self._change_album(album),
                    (probatio.Required("own_cameras", default=OWN_CAMERAS in own), BooleanSelector()),
                    (
                        probatio.Optional(CONF_DISPLAY_CAMERAS, default=[c for c in chosen if c in cameras]),
                        _cameras(cameras),
                    ),
                ]
            )
        )
        name = next(
            (
                device.name_by_user or device.name
                for device in displays(self.hass, self.config_entry.entry_id)
                if display_id_of(device) == self._display
            ),
            None,
        )
        return self.async_show_form(
            step_id="own",
            data_schema=schema,
            errors=errors,
            description_placeholders={"display": name or "", "album": self._album_name(album)},
        )

    async def async_step_album(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The photo album: a folder of Home Assistant's media at a time (Immich, My media), until one is chosen."""
        errors: dict[str, str] = {}
        if user_input is not None:
            chosen = user_input["folder"]
            if chosen == USE_THIS:
                return self._save(self._with_album({"id": self._folder, "name": self._title}))
            self._folder = None if chosen == START_OVER else chosen
        try:
            folder = await albums.browse(self.hass, self._folder)
        except albums.AlbumError:
            errors["base"] = "cannot_open_folder"
            self._folder = None
            folder = albums.Folder("", {}, 0)
        self._title = folder.title
        choices = [SelectOptionDict(value=k, label=v) for k, v in folder.folders.items()]
        if folder.photos:
            choices.insert(0, SelectOptionDict(value=USE_THIS, label="Use this one"))
        if self._folder is not None or errors:
            choices.append(SelectOptionDict(value=START_OVER, label="Back to the start"))
        if not choices:
            return self.async_abort(reason="no_folders")
        return self.async_show_form(
            step_id="album",
            data_schema=probatio.Schema(
                {
                    probatio.Required("folder", default=choices[0]["value"]): SelectSelector(
                        SelectSelectorConfig(
                            options=choices, mode=SelectSelectorMode.DROPDOWN, translation_key="album_folder"
                        )
                    )
                }
            ),
            errors=errors,
            description_placeholders={"folder": folder.title, "photos": str(folder.photos)},
        )

    def _with_album(self, album: dict[str, Any]) -> dict[str, Any]:
        """What's being saved, with the album that was chosen: the home's, or one display's own."""
        if self._display is None:
            return {**self._changes, CONF_DISPLAY_ALBUM: album}
        everyone = self._changes[CONF_DISPLAY_OWN]
        own = {**everyone[self._display], OWN_PHOTOS: {"on": True, "album": album}}
        return {CONF_DISPLAY_OWN: {**everyone, self._display: own}}

    def _change_album(self, album: dict[str, Any]) -> list[tuple[probatio.Optional, BooleanSelector]]:
        """The tick to choose another album, once there is one."""
        return [(probatio.Optional(CHANGE_ALBUM, default=False), BooleanSelector())] if album else []

    def _album_name(self, album: dict[str, Any]) -> str:
        """The album's name for the page's text."""
        return str(album.get("name") or "-")

    def _no_media(self, screensaver: str, field: str) -> dict[str, str]:
        """The error for photos in a Home Assistant without its media browser."""
        if screensaver == PHOTOS and "media_source" not in self.hass.config.components:
            return {field: "no_media"}
        return {}

    def _save(self, changes: dict[str, Any]) -> ConfigFlowResult:
        """Saves a displays page beside everything else, as that is by now (a display may have reported meanwhile)."""
        return self.async_create_entry(data={**self.config_entry.options, **changes})

    # ---- Lena herself ------------------------------------------------------------------------

    async def async_step_lena(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Lena: the people, sensors and calendars she watches, her day, how moody she is, alerts
        and her voice assistant. Saving sets up the voice assistant when it's ticked (and shows why when it
        can't), then reloads her with the new settings.
        """
        if user_input is not None:
            # The sections' settings are saved flat, beside the others, so they're all read the same way.
            flat: dict[str, Any] = {}
            for key, value in user_input.items():
                if key in SECTIONS and isinstance(value, dict):
                    flat.update(value)
                else:
                    flat[key] = value
            errors = await _async_assistant(self.hass, flat)
            if not errors:
                # A field that was cleared isn't in what's sent, so this page replaces its own settings and keeps the
                # displays' pages'.
                kept = {k: v for k, v in self.config_entry.options.items() if k.startswith(DISPLAY_PREFIX)}
                return self.async_create_entry(data=kept | flat)
        else:
            errors = {}
        o = self.config_entry.options

        def default(key: str) -> dict[str, Any]:
            """Shows the saved value, or the default from brain.DEFAULTS, as the field's suggestion. A
            suggestion rather than a default lets a field be cleared.
            """
            value = o.get(key, brain.DEFAULTS.get(key))
            return {"suggested_value": value} if value is not None else {}

        def switch(key: str) -> probatio.Optional:
            """A yes/no setting, showing its saved value or its default."""
            return probatio.Optional(key, default=o.get(key, brain.DEFAULTS.get(key, False)))

        # Who may use her web addresses besides admins (access.py): the other people with an account.
        users = [
            SelectOptionDict(value=user.id, label=user.name or user.id)
            for user in await self.hass.auth.async_get_users()
            if user.is_active and not user.system_generated and not user.is_admin
        ]
        phones = sorted(
            f"notify.{name}"
            for name in self.hass.services.async_services().get("notify", {})
            if name.startswith("mobile_app_")
        )
        fields_schema: dict[Any, Any] = {
            probatio.Optional(CONF_PEOPLE, description=default(CONF_PEOPLE)): EntitySelector(
                EntitySelectorConfig(domain="person", multiple=True)
            ),
            probatio.Optional(CONF_WEATHER, description=default(CONF_WEATHER)): EntitySelector(
                EntitySelectorConfig(domain="weather")
            ),
            # Your own weather station (an Ecowitt in the backyard): what it's like outside right now.
            probatio.Optional(CONF_LOCAL_WEATHER, description=default(CONF_LOCAL_WEATHER)): EntitySelector(
                EntitySelectorConfig(domain="sensor", multiple=True)
            ),
            probatio.Optional(CONF_CALENDARS, description=default(CONF_CALENDARS)): EntitySelector(
                EntitySelectorConfig(domain="calendar", multiple=True)
            ),
            probatio.Optional(CONF_WORRIES, description=default(CONF_WORRIES)): EntitySelector(
                EntitySelectorConfig(domain=brain.WORRY_DOMAINS, multiple=True)
            ),
            probatio.Required(CONF_MORNING, description=default(CONF_MORNING)): TimeSelector(),
            probatio.Required(CONF_BEDTIME, description=default(CONF_BEDTIME)): TimeSelector(),
            probatio.Required(CONF_AWAY_HOURS, description=default(CONF_AWAY_HOURS)): _number(1, 72, "h"),
            probatio.Required(CONF_EMPTY_HOURS, description=default(CONF_EMPTY_HOURS)): _number(1, 24, "h"),
            probatio.Required(CONF_WEATHER_CHANCE, description=default(CONF_WEATHER_CHANCE)): _number(0, 100, "%"),
            probatio.Required(CONF_MOOD_HOLD_HOURS, description=default(CONF_MOOD_HOLD_HOURS)): _number(1, 12, "h"),
            probatio.Required(CONF_MOOD_CHANGE_CHANCE, description=default(CONF_MOOD_CHANGE_CHANCE)): _number(
                0, 100, "%"
            ),
            probatio.Required(CONF_MOMENT_MINUTES, description=default(CONF_MOMENT_MINUTES)): _number(2, 240, "min"),
            # Alerts: the companion app's notify actions on this Home Assistant (notify.mobile_app_...).
            probatio.Optional(CONF_ALERT_PHONES, description=default(CONF_ALERT_PHONES)): SelectSelector(
                SelectSelectorConfig(
                    options=phones,
                    multiple=True,
                    custom_value=True,
                    mode=SelectSelectorMode.DROPDOWN,
                )
            ),
            probatio.Optional(CONF_ALERT_AGENT, description=default(CONF_ALERT_AGENT)): ConversationAgentSelector(),
            probatio.Optional(
                CONF_ALERT_ALL_CLEAR, default=o.get(CONF_ALERT_ALL_CLEAR, brain.DEFAULTS[CONF_ALERT_ALL_CLEAR])
            ): BooleanSelector(),
            # Her memory: how often she tidies it, and with which AI Task (empty: Home Assistant's default).
            probatio.Optional(CONF_TIDY_DAYS, description=default(CONF_TIDY_DAYS)): _number(0, 90, "days"),
            probatio.Optional(CONF_TIDY_TASK, description=default(CONF_TIDY_TASK)): EntitySelector(
                EntitySelectorConfig(domain="ai_task")
            ),
            # Which rooms are bedrooms (quiet at night) and by the door, and the household beyond its people.
            probatio.Required("rooms"): section(
                probatio.Schema(
                    {
                        probatio.Optional(CONF_BEDROOMS, description=default(CONF_BEDROOMS)): AreaSelector(
                            AreaSelectorConfig(multiple=True)
                        ),
                        probatio.Optional(CONF_ENTRANCES, description=default(CONF_ENTRANCES)): AreaSelector(
                            AreaSelectorConfig(multiple=True)
                        ),
                        probatio.Optional(CONF_HOUSEHOLD, description=default(CONF_HOUSEHOLD)): TextSelector(
                            TextSelectorConfig(multiple=True)
                        ),
                    }
                ),
                {"collapsed": True},
            ),
            # Telling people apart by their voice (speaker.py): off until it's turned on, since voices are personal.
            probatio.Required("whos_talking"): section(
                probatio.Schema({switch(CONF_VOICES): BooleanSelector()}),
                {"collapsed": True},
            ),
            # The newer ways of speaking first (each off until chosen), how often, and what to check on leaving.
            probatio.Required("speaking_first"): section(
                probatio.Schema(
                    {
                        probatio.Optional(CONF_SPEAK, description=default(CONF_SPEAK)): SelectSelector(
                            SelectSelectorConfig(
                                options=list(brain.SPEAK_OPTIONAL),
                                multiple=True,
                                mode=SelectSelectorMode.LIST,
                                translation_key=CONF_SPEAK,
                            )
                        ),
                        probatio.Required(CONF_SPEAK_DAILY, description=default(CONF_SPEAK_DAILY)): _number(
                            0, 30, "times"
                        ),
                        switch(CONF_FOLLOW_UP_LISTEN): BooleanSelector(),
                        probatio.Optional(CONF_LEAVE_CHECKS, description=default(CONF_LEAVE_CHECKS)): EntitySelector(
                            EntitySelectorConfig(domain=["binary_sensor", "cover", "lock"], multiple=True)
                        ),
                    }
                ),
                {"collapsed": True},
            ),
            # Several displays hearing her name: only the one that heard best answers.
            probatio.Required("wake_word"): section(
                probatio.Schema(
                    {
                        switch(CONF_WAKE_ONE): BooleanSelector(),
                        probatio.Required(CONF_WAKE_WINDOW, description=default(CONF_WAKE_WINDOW)): _number(
                            150, 1000, "ms", 50
                        ),
                    }
                ),
                {"collapsed": True},
            ),
            # The habits she learns from Home Assistant's history.
            probatio.Required("routines"): section(
                probatio.Schema(
                    {
                        probatio.Optional(CONF_ROUTINES, description=default(CONF_ROUTINES)): EntitySelector(
                            EntitySelectorConfig(multiple=True)
                        ),
                        probatio.Required(
                            CONF_ROUTINE_WATCH_DAYS, description=default(CONF_ROUTINE_WATCH_DAYS)
                        ): _number(0, 60, "days"),
                    }
                ),
                {"collapsed": True},
            ),
            # Taking over the household's daily adjustments: how (just do it, ask first, off) and what never.
            probatio.Required("taking_over"): section(
                probatio.Schema(
                    {
                        probatio.Required(CONF_TAKE_OVER, description=default(CONF_TAKE_OVER)): SelectSelector(
                            SelectSelectorConfig(
                                options=list(takeover.MODES),
                                mode=SelectSelectorMode.LIST,
                                translation_key=CONF_TAKE_OVER,
                            )
                        ),
                        probatio.Optional(CONF_DUTIES, description=default(CONF_DUTIES)): SelectSelector(
                            SelectSelectorConfig(
                                options=list(duties.DUTIES),
                                multiple=True,
                                mode=SelectSelectorMode.LIST,
                                translation_key=CONF_DUTIES,
                            )
                        ),
                        probatio.Optional(
                            CONF_COMFORT_COVERS, description=default(CONF_COMFORT_COVERS)
                        ): EntitySelector(EntitySelectorConfig(domain="cover", multiple=True)),
                        probatio.Optional(CONF_PET_LAMP, description=default(CONF_PET_LAMP)): EntitySelector(
                            EntitySelectorConfig(domain=["light", "switch"])
                        ),
                        probatio.Required(CONF_THINKING, description=default(CONF_THINKING)): SelectSelector(
                            SelectSelectorConfig(
                                options=list(thinking.MODES),
                                mode=SelectSelectorMode.LIST,
                                translation_key=CONF_THINKING,
                            )
                        ),
                        switch(CONF_PHONE_ASKS): BooleanSelector(),
                        probatio.Optional(CONF_NEVER_TOUCH, description=default(CONF_NEVER_TOUCH)): EntitySelector(
                            EntitySelectorConfig(domain=sorted(brain.TAKE_OVER_DOMAINS), multiple=True)
                        ),
                    }
                ),
                {"collapsed": True},
            ),
            # Smoke, gas, a leak, someone calling for help: what she does then.
            probatio.Required("emergencies"): section(
                probatio.Schema(
                    {
                        switch(CONF_EMERGENCIES): BooleanSelector(),
                        probatio.Optional(
                            CONF_EMERGENCY_SENSORS, description=default(CONF_EMERGENCY_SENSORS)
                        ): EntitySelector(EntitySelectorConfig(domain="binary_sensor", multiple=True)),
                        probatio.Optional(
                            CONF_EMERGENCY_LIGHTS, description=default(CONF_EMERGENCY_LIGHTS)
                        ): EntitySelector(EntitySelectorConfig(domain="light", multiple=True)),
                        probatio.Optional(
                            CONF_EMERGENCY_SPEAKERS, description=default(CONF_EMERGENCY_SPEAKERS)
                        ): EntitySelector(EntitySelectorConfig(domain="media_player", multiple=True)),
                        probatio.Optional(
                            CONF_EMERGENCY_VALVES, description=default(CONF_EMERGENCY_VALVES)
                        ): EntitySelector(EntitySelectorConfig(domain=["valve", "switch"], multiple=True)),
                    }
                ),
                {"collapsed": True},
            ),
            # Her own opinions and running jokes.
            probatio.Required("personality"): section(
                probatio.Schema(
                    {
                        probatio.Required(CONF_HERS_DAYS, description=default(CONF_HERS_DAYS)): _number(1, 30, "days"),
                        switch(CONF_CURIOUS): BooleanSelector(),
                    }
                ),
                {"collapsed": True},
            ),
            # Goodnight, the shopping list, the house's upkeep and celebrations.
            probatio.Required("around_the_house"): section(
                probatio.Schema(
                    {
                        switch(CONF_GOODNIGHT): BooleanSelector(),
                        probatio.Optional(CONF_SHOPPING_LIST, description=default(CONF_SHOPPING_LIST)): EntitySelector(
                            EntitySelectorConfig(domain="todo")
                        ),
                        probatio.Optional(CONF_SHOPS, description=default(CONF_SHOPS)): EntitySelector(
                            EntitySelectorConfig(domain="zone", multiple=True)
                        ),
                        switch(CONF_UPKEEP): BooleanSelector(),
                        probatio.Optional(CONF_CELEBRATE, description=default(CONF_CELEBRATE)): EntitySelector(
                            EntitySelectorConfig(domain=["script", "scene"])
                        ),
                    }
                ),
                {"collapsed": True},
            ),
            # Bedtime stories: what the room's lights do meanwhile, and how long a story is.
            probatio.Required("stories"): section(
                probatio.Schema(
                    {
                        probatio.Required(CONF_STORY_LIGHTS, description=default(CONF_STORY_LIGHTS)): SelectSelector(
                            SelectSelectorConfig(
                                options=list(stories.LIGHTS),
                                mode=SelectSelectorMode.LIST,
                                translation_key=CONF_STORY_LIGHTS,
                            )
                        ),
                        probatio.Required(CONF_STORY_MINUTES, description=default(CONF_STORY_MINUTES)): _number(
                            stories.LEAST_MINUTES, stories.MOST_MINUTES, "min"
                        ),
                    }
                ),
                {"collapsed": True},
            ),
            # What she sees on the cameras (seeing.py): detection sensors by room, and cameras she may look at.
            probatio.Required("cameras"): section(
                probatio.Schema(
                    {
                        probatio.Optional(CONF_SEEING, description=default(CONF_SEEING)): EntitySelector(
                            EntitySelectorConfig(domain="binary_sensor", multiple=True)
                        ),
                        probatio.Optional(CONF_LOOK_CAMERAS, description=default(CONF_LOOK_CAMERAS)): EntitySelector(
                            EntitySelectorConfig(domain="camera", multiple=True)
                        ),
                    }
                ),
                {"collapsed": True},
            ),
            # Who may use her web addresses (the Lena app): admins always.
            probatio.Required("access"): section(
                probatio.Schema(
                    {
                        probatio.Optional(CONF_ACCESS_USERS, description=default(CONF_ACCESS_USERS)): SelectSelector(
                            SelectSelectorConfig(
                                options=users,
                                multiple=True,
                                mode=SelectSelectorMode.DROPDOWN,
                            )
                        ),
                    }
                ),
                {"collapsed": True},
            ),
        }
        # Her voice with feeling (tts.py): off while no expressive engine is chosen. Her own voice, which stands for
        # both of them, can't be one of the two.
        hers = her_voice(self.hass)
        engine = EntitySelector(EntitySelectorConfig(domain="tts", exclude_entities=[hers] if hers else []))
        fields_schema[probatio.Required("her_voice")] = section(
            probatio.Schema(
                {
                    probatio.Optional(CONF_FEELING_VOICE, description=default(CONF_FEELING_VOICE)): engine,
                    probatio.Optional(CONF_EVERYDAY_VOICE, description=default(CONF_EVERYDAY_VOICE)): engine,
                }
            ),
            {"collapsed": True},
        )
        # Her voice assistant: the llama.cpp agent and pipeline (assistant.py), only made or put back when ticked.
        if fields := _assistant_fields(self.hass, o.get(CONF_ASSISTANT_SERVER), o.get(CONF_ASSISTANT_MODEL), False):
            fields[switch(CONF_QUICK_ANSWERS)] = BooleanSelector()  # not asked when adding her: on to start with
            fields_schema["voice_assistant"] = section(probatio.Schema(fields), {"collapsed": not errors})
        return self.async_show_form(step_id="lena", data_schema=probatio.Schema(fields_schema), errors=errors)
