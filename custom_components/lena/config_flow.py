"""Adding Lena, in two short steps (her voice assistant, then who lives here), and her settings (Configure), which opens
as a menu of short pages. Each page saves by itself, beside the others' settings, in the entry's options.

A page only has a field when there's something to choose: its list has what fits (choices.py) and what was chosen
before, and what she can work out for herself (the only weather service, the only shopping list) isn't asked. A setting
that was cleared isn't saved, so it stands for its default again (brain.DEFAULTS).
"""

import logging
from typing import Any

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers.selector import (
    AreaSelector,
    AreaSelectorConfig,
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    SelectOptionDict,
    Selector,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
    TimeSelector,
)
import probatio

from . import albums, assistant, brain, choices, display_settings, takeover, thinking
from .const import (
    CONF_ACCESS_USERS,
    CONF_ALERT_AGENT,
    CONF_ALERT_PHONES,
    CONF_ASSISTANT_MODEL,
    CONF_ASSISTANT_SERVER,
    CONF_BEDROOMS,
    CONF_BEDTIME,
    CONF_BRINGS_UP,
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
    CONF_EMERGENCIES,
    CONF_EMERGENCY_SENSORS,
    CONF_EMERGENCY_SPEAKERS,
    CONF_EMERGENCY_VALVES,
    CONF_ENTRANCES,
    CONF_EVERYDAY_VOICE,
    CONF_FEELING_VOICE,
    CONF_FOLLOW_UP_LISTEN,
    CONF_HOUSEHOLD,
    CONF_LEAVE_CHECKS,
    CONF_LOCAL_WEATHER,
    CONF_LOOK_CAMERAS,
    CONF_MORNING,
    CONF_NEVER_ASK,
    CONF_NEVER_TOUCH,
    CONF_PEOPLE,
    CONF_PET_LAMP,
    CONF_ROUTINES,
    CONF_SEEING,
    CONF_SHOPPING_LIST,
    CONF_SHOPS,
    CONF_TAKE_OVER,
    CONF_THINKING,
    CONF_TIDY,
    CONF_TIDY_TASK,
    CONF_TONE,
    CONF_UNUSUAL,
    CONF_VOICES,
    CONF_WEATHER,
    CONF_WORRIES,
    DOMAIN,
    NAME,
)
from .core import LenaCore
from .display_defaults import CHOICES, DEFAULTS
from .display_settings import CLOCK, OFF, OWN_CAMERAS, OWN_PHOTOS, PHOTOS, SCREENSAVERS, SOME, WALKING_IN
from .displays import display_id_of, displays
from .replies import as_dict

_LOGGER = logging.getLogger(__name__)

# A page's fields, in the order it shows them.
type Fields = dict[probatio.Marker, Selector[Any]]

# When adding her: whether to set up her voice assistant (never saved).
SET_UP = "set_up_assistant"


async def _async_assistant_fields(hass: HomeAssistant, server: str | None, model: str | None) -> Fields:
    """Her voice assistant's fields: the model, from the ones the server has, and which llama.cpp server when there's
    more than one. A saved server that isn't there any more is forgotten, and its model with it.
    """
    servers = assistant.llama_cpp_servers(hass)
    if server not in {entry_id for entry_id, _ in servers}:
        server, model = servers[0][0], None
    fields: Fields = {}
    if len(servers) > 1:
        fields[probatio.Required(CONF_ASSISTANT_SERVER, default=server)] = SelectSelector(
            SelectSelectorConfig(
                options=[SelectOptionDict(value=entry_id, label=title) for entry_id, title in servers],
                mode=SelectSelectorMode.DROPDOWN,
            )
        )
    models = sorted({name for entry_id, _ in servers for name in await _async_models(hass, entry_id)})
    if model is None and (not models or assistant.DEFAULT_MODEL in models):
        model = assistant.DEFAULT_MODEL
    elif model is None and len(models) == 1:
        model = models[0]
    # A name can be typed too: the server may be off right now, or load a model it doesn't list.
    fields[probatio.Required(CONF_ASSISTANT_MODEL, description={"suggested_value": model})] = SelectSelector(
        SelectSelectorConfig(options=models, custom_value=True, mode=SelectSelectorMode.DROPDOWN)
    )
    return fields


async def _async_models(hass: HomeAssistant, entry_id: str) -> list[str]:
    """The models a llama.cpp server has, or none when it can't say right now."""
    from homeassistant.components.llama_cpp.api import async_list_models  # only there with a server of its own

    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None or entry.state is not ConfigEntryState.LOADED:
        return []
    try:
        return list(await async_list_models(entry.runtime_data))
    except Exception:  # noqa: BLE001 - whatever is wrong with the server, a name can still be typed
        _LOGGER.debug("Couldn't ask the llama.cpp server for its models", exc_info=True)
        return []


async def _async_set_up(hass: HomeAssistant, chosen: dict[str, Any]) -> dict[str, str]:
    """Sets up her voice assistant (assistant.py) with the server and model in [chosen], filling in the only server
    there is. The form's errors, empty when it worked.
    """
    if servers := assistant.llama_cpp_servers(hass):
        chosen.setdefault(CONF_ASSISTANT_SERVER, servers[0][0])
    try:
        await assistant.async_set_up(hass, chosen.get(CONF_ASSISTANT_SERVER, ""), chosen[CONF_ASSISTANT_MODEL])
    except assistant.SetupError as error:
        return {"base": str(error)}
    return {}


def _filled(hass: HomeAssistant, user_input: dict[str, Any]) -> dict[str, Any]:
    """What was chosen on a page, without what was left empty. Everyone chosen is the same as nobody chosen, so whoever
    is added to Home Assistant later counts too.
    """
    chosen = {key: value for key, value in user_input.items() if value not in (None, "", [])}
    if set(chosen.get(CONF_PEOPLE, [])) >= set(choices.people(hass)):
        chosen.pop(CONF_PEOPLE, None)
    return chosen


def _phones(hass: HomeAssistant, saved: list[str]) -> Fields:
    """The phones with the Home Assistant app. Another notify action (a group of phones) can be typed."""
    phones = choices.phones(hass)
    if not phones and not saved:
        return {}
    return {
        probatio.Optional(CONF_ALERT_PHONES, description={"suggested_value": saved}): SelectSelector(
            SelectSelectorConfig(
                options=[SelectOptionDict(value=k, label=v) for k, v in phones.items()],
                multiple=True,
                custom_value=True,
                mode=SelectSelectorMode.DROPDOWN,
            )
        )
    }


def _entities(key: str, fits: list[str], shown: Any, multiple: bool = True) -> Fields:
    """One or more of the entities that fit, with what's chosen now ([shown]) always among them. No field when there's
    nothing to choose.
    """
    chosen = shown if isinstance(shown, list) else [shown] if shown else []
    if not (listed := list(dict.fromkeys([*fits, *chosen]))):
        return {}
    return {
        probatio.Optional(key, description={"suggested_value": shown}): EntitySelector(
            EntitySelectorConfig(include_entities=listed, multiple=multiple)
        )
    }


def _rooms(key: str, shown: list[str]) -> Fields:
    """Any of the home's rooms (areas)."""
    return {
        probatio.Optional(key, description={"suggested_value": shown}): AreaSelector(AreaSelectorConfig(multiple=True))
    }


class LenaConfigFlow(ConfigFlow, domain=DOMAIN):
    """Adding Lena: her voice assistant, when there's a llama.cpp server for it, then who lives here. She's a single
    entry per Home Assistant (single_config_entry in the manifest); everything else is set later under Configure.

    VERSION and MINOR_VERSION describe what the entry stores; a change to its data or options raises one of them
    and adds a step to migration.py, so existing installs move over without being re-added.
    """

    VERSION = 1
    MINOR_VERSION = 3

    def __init__(self) -> None:
        """Nothing chosen yet."""
        self._options: dict[str, Any] = {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Her voice assistant: whether to set it up (ticked to start with) and with which model. Skipped without a
        llama.cpp server; it can be set up from Configure once there is one.
        """
        if not assistant.llama_cpp_servers(self.hass):
            return await self.async_step_home()
        errors: dict[str, str] = {}
        shown = user_input or {}
        if user_input is not None:
            chosen = {key: value for key, value in user_input.items() if key != SET_UP}
            if user_input[SET_UP]:
                errors = await _async_set_up(self.hass, chosen)
            if not errors:
                self._options = chosen
                return await self.async_step_home()
        fields: Fields = {probatio.Required(SET_UP, default=shown.get(SET_UP, True)): BooleanSelector()}
        fields |= await _async_assistant_fields(
            self.hass,
            shown.get(CONF_ASSISTANT_SERVER) or assistant.llama_cpp_servers(self.hass)[0][0],
            shown.get(CONF_ASSISTANT_MODEL),
        )
        return self.async_show_form(step_id="user", data_schema=probatio.Schema(fields), errors=errors)

    async def async_step_home(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Who lives here, which rooms they sleep in and which phones she may tell: what she can't do well without. As
        good as filled in already.
        """
        fields = _entities(CONF_PEOPLE, choices.people(self.hass), choices.people(self.hass))
        if ar.async_get(self.hass).areas:
            fields |= _rooms(CONF_BEDROOMS, choices.likely_bedrooms(self.hass))
        fields |= _phones(self.hass, [])
        if user_input is not None or not fields:
            return self.async_create_entry(
                title=NAME, data={}, options=self._options | _filled(self.hass, user_input or {})
            )
        return self.async_show_form(step_id="home", data_schema=probatio.Schema(fields))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> LenaOptionsFlow:
        """Her settings (Configure), in an options flow so they can change without removing her."""
        return LenaOptionsFlow()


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
    """Configure: a menu of short pages."""

    def __init__(self) -> None:
        """Nothing chosen yet."""
        self._display: str | None = None  # the display whose own settings these are, None for the home's
        self._changes: dict[str, Any] = {}  # what's saved once the album is chosen too
        self._folder: str | None = None  # the folder of photos that's open, None at the top
        self._title = ""  # and its name

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The menu. A page is only in it when there's something on it: one display once there is one, her voice with a
        text-to-speech engine, her voice assistant with a llama.cpp server.
        """
        pages = {
            "home": True,
            "displays": True,
            "display": bool(displays(self.hass, self.config_entry.entry_id)),
            "worries": True,
            "emergencies": True,
            "by_herself": True,
            "special_days": bool(self._special_days()),
            "privacy": True,
            "voice": bool(self._voice()),
            "voice_assistant": bool(assistant.llama_cpp_servers(self.hass)),
        }
        return self.async_show_menu(step_id="init", menu_options=[page for page, there in pages.items() if there])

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
                        probatio.Required(
                            CONF_BRINGS_UP, default=saved(CONF_BRINGS_UP, brain.DEFAULTS[CONF_BRINGS_UP])
                        ),
                        _choice(CONF_BRINGS_UP, brain.BRINGS_UP),
                    ),
                    (
                        probatio.Required(
                            CONF_FOLLOW_UP_LISTEN,
                            default=saved(CONF_FOLLOW_UP_LISTEN, brain.DEFAULTS[CONF_FOLLOW_UP_LISTEN]),
                        ),
                        BooleanSelector(),
                    ),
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

    # ---- Her own pages -----------------------------------------------------------------------

    @property
    def _core(self) -> LenaCore:
        """Her running core: Configure is only there while she's loaded."""
        core: LenaCore = self.config_entry.runtime_data
        return core

    def _saved(self, key: str) -> Any:
        """What's chosen now, or its default."""
        return self.config_entry.options.get(key, brain.DEFAULTS.get(key))

    def _switch(self, key: str) -> Fields:
        """A yes or no."""
        return {probatio.Required(key, default=bool(self._saved(key))): BooleanSelector()}

    def _one_of(self, key: str, options: tuple[str, ...]) -> Fields:
        """One of a few."""
        return {probatio.Required(key, default=self._saved(key)): _choice(key, options)}

    def _some(self, key: str, fits: list[str]) -> Fields:
        """Any of the entities that fit."""
        return _entities(key, fits, self._saved(key) or [])

    def _only_with_a_choice(self, key: str, fits: list[str]) -> Fields:
        """One of the entities that fit, asked only when there are several (or the chosen one is gone): she uses the
        only one by herself.
        """
        saved = self._saved(key)
        if len(fits) < 2 and (not saved or saved in fits):
            return {}
        return _entities(key, fits, saved, multiple=False)

    def _page(self, step: str, fields: Fields, user_input: dict[str, Any] | None) -> ConfigFlowResult:
        """Shows a page, and saves it. It replaces the settings it showed, since one that was cleared isn't in what's
        sent, and keeps every other.
        """
        if user_input is None:
            return self.async_show_form(step_id=step, data_schema=probatio.Schema(fields))
        shown = {str(field.schema) for field in fields}
        kept = {key: value for key, value in self.config_entry.options.items() if key not in shown}
        return self.async_create_entry(data=kept | _filled(self.hass, user_input))

    async def async_step_home(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Who lives here, their rooms and hours, and the weather."""
        everyone = choices.people(self.hass)
        fields: Fields = {
            **_entities(CONF_PEOPLE, everyone, self._saved(CONF_PEOPLE) or everyone),
            probatio.Optional(
                CONF_HOUSEHOLD, description={"suggested_value": self._saved(CONF_HOUSEHOLD) or []}
            ): TextSelector(TextSelectorConfig(multiple=True)),
            **_rooms(CONF_BEDROOMS, self._saved(CONF_BEDROOMS) or []),
            **_rooms(CONF_ENTRANCES, self._saved(CONF_ENTRANCES) or []),
            probatio.Required(CONF_MORNING, default=self._saved(CONF_MORNING)): TimeSelector(),
            probatio.Required(CONF_BEDTIME, default=self._saved(CONF_BEDTIME)): TimeSelector(),
            **self._some(CONF_LOCAL_WEATHER, choices.local_weather(self.hass)),
            **self._only_with_a_choice(CONF_WEATHER, choices.weather(self.hass)),
        }
        return self._page("home", fields, user_input)

    async def async_step_worries(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """What she keeps an eye on, and whom she tells."""
        fields = {
            **_phones(self.hass, self._saved(CONF_ALERT_PHONES) or []),
            **self._some(CONF_WORRIES, choices.worries(self.hass)),
            **self._some(CONF_LEAVE_CHECKS, choices.leave_checks(self.hass)),
            **self._some(CONF_ROUTINES, choices.routines(self.hass)),
            **self._switch(CONF_UNUSUAL),
        }
        return self._page("worries", fields, user_input)

    async def async_step_emergencies(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Smoke, gas, a leak, someone calling for help (emergency.py)."""
        fields = {
            **self._switch(CONF_EMERGENCIES),
            **self._some(CONF_EMERGENCY_SENSORS, choices.emergency_sensors(self._core)),
            **self._some(CONF_EMERGENCY_SPEAKERS, choices.emergency_speakers(self.hass)),
            **self._some(CONF_EMERGENCY_VALVES, choices.emergency_valves(self.hass)),
        }
        return self._page("emergencies", fields, user_input)

    async def async_step_by_herself(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """What she does on her own (takeover.py, duties.py, thinking.py), and what she leaves alone."""
        lamp = self._saved(CONF_PET_LAMP)
        fields = {
            **self._one_of(CONF_TAKE_OVER, takeover.MODES),
            **self._one_of(CONF_THINKING, thinking.MODES),
            **self._some(CONF_NEVER_TOUCH, choices.may_touch(self._core)),
            **self._some(CONF_NEVER_ASK, choices.never_ask(self._core)),
            **self._some(CONF_COMFORT_COVERS, choices.comfort_covers(self.hass)),
            **_entities(CONF_PET_LAMP, choices.may_touch(self._core, "light", "switch"), lamp, multiple=False),
        }
        return self._page("by_herself", fields, user_input)

    def _special_days(self) -> Fields:
        """Calendars, celebrating and shopping."""
        celebrate = self._saved(CONF_CELEBRATE)
        return {
            **self._some(CONF_CALENDARS, choices.calendars(self.hass)),
            **_entities(CONF_CELEBRATE, choices.celebrate(self.hass), celebrate, multiple=False),
            **self._some(CONF_SHOPS, choices.shops(self.hass)),
            **self._only_with_a_choice(CONF_SHOPPING_LIST, choices.shopping_lists(self.hass)),
        }

    async def async_step_special_days(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Calendars, celebrating and shopping."""
        return self._page("special_days", self._special_days(), user_input)

    async def async_step_privacy(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """What the household has to allow: who may use her, voices, cameras, and what she remembers."""
        fields = {
            **await self._users(),
            **self._switch(CONF_VOICES),
            **self._switch(CONF_TONE),
            **self._some(CONF_SEEING, choices.detections(self.hass)),
            **self._some(CONF_LOOK_CAMERAS, choices.look_cameras(self.hass)),
            **self._switch(CONF_CURIOUS),
            **self._switch(CONF_TIDY),
        }
        return self._page("privacy", fields, user_input)

    async def _users(self) -> Fields:
        """Who may use her web addresses besides admins (access.py): the other people with an account."""
        saved = self._saved(CONF_ACCESS_USERS) or []
        users = {
            user.id: user.name or user.id
            for user in await self.hass.auth.async_get_users()
            if user.id in saved or (user.is_active and not user.system_generated and not user.is_admin)
        }
        if not users and not saved:
            return {}
        users |= {gone: gone for gone in saved if gone not in users}
        return {
            probatio.Optional(CONF_ACCESS_USERS, description={"suggested_value": saved}): SelectSelector(
                SelectSelectorConfig(
                    options=[SelectOptionDict(value=k, label=v) for k, v in users.items()],
                    multiple=True,
                    mode=SelectSelectorMode.DROPDOWN,
                )
            )
        }

    def _voice(self) -> Fields:
        """Her voice with feeling (tts.py): off while no expressive engine is chosen. The ordinary one that speaks when
        it can't is asked only when there are several it could be.
        """
        engines = choices.voices(self.hass)
        feeling, everyday = self._saved(CONF_FEELING_VOICE), self._saved(CONF_EVERYDAY_VOICE)
        fields = _entities(CONF_FEELING_VOICE, engines, feeling, multiple=False)
        if len(engines) > 2 or everyday:
            fields |= _entities(CONF_EVERYDAY_VOICE, engines, everyday, multiple=False)
        return fields

    async def async_step_voice(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Her voice with feeling."""
        return self._page("voice", self._voice(), user_input)

    async def async_step_voice_assistant(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Her voice assistant: the button makes the llama.cpp agents and the pipeline, or puts them back
        (assistant.py), and shows why when it can't.
        """
        options = self.config_entry.options
        errors: dict[str, str] = {}
        if user_input is not None:
            chosen = dict(user_input)
            errors = await _async_set_up(self.hass, chosen)
            if not errors:
                # Lena writing is there now, and writes instead of whatever was chosen for it before.
                kept = {k: v for k, v in options.items() if k not in (CONF_ALERT_AGENT, CONF_TIDY_TASK)}
                return self.async_create_entry(data=kept | chosen)
        shown = user_input or options
        fields = await _async_assistant_fields(
            self.hass,
            shown.get(CONF_ASSISTANT_SERVER) or options.get(CONF_ASSISTANT_SERVER),
            shown.get(CONF_ASSISTANT_MODEL),
        )
        return self.async_show_form(step_id="voice_assistant", data_schema=probatio.Schema(fields), errors=errors)
