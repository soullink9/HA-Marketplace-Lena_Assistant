"""Each Lena display as an Assist satellite: Home Assistant's own voice-assistant device, like a Home
Assistant Voice Preview Edition.

So Home Assistant's own voice features reach the tablets, rather than Lena copying them:

- Announcements: assist_satellite.announce (and Home Assistant's "broadcast" intent) say a message, or play
  a sound, on the display. Lena says the message in her own voice, after the pre-announcement chime.
- Start a conversation: assist_satellite.start_conversation says something and then listens; the answer
  continues that conversation in Assist.
- Timers: Home Assistant's timers ("set a 10 minute timer" in Assist) are kept by Home Assistant for the
  display it was asked through; the display shows them and rings when they're done.
- Wake word: the display's wake word can be chosen on the satellite's page, like any satellite's.

The display does its own listening (wake word and speech), so Home Assistant's own voice pipeline isn't
run for it; the app asks Assist through the conversation API with this device, which makes it room-aware.
The display reports what it's doing (hub.py), and the satellite's state follows it, as a Voice Preview
Edition's does: idle, listening, processing (she's thinking) and responding (she's speaking). So a light can
pulse while she thinks with an ordinary automation (blueprints/automation/lena/thinking_light.yaml).
"""

import asyncio
from typing import Any

from homeassistant.components.assist_pipeline import PipelineEvent
from homeassistant.components.assist_satellite import (
    AssistSatelliteAnnouncement,
    AssistSatelliteConfiguration,
    AssistSatelliteEntity,
    AssistSatelliteEntityFeature,
    AssistSatelliteWakeWord,
)
from homeassistant.components.assist_satellite.entity import AssistSatelliteState
from homeassistant.components.intent import TimerEventType, TimerInfo, async_register_timer_handler
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import display_settings
from .const import DOMAIN, SIGNAL_AVAILABLE, SIGNAL_PHASE
from .core import LenaCore
from .displays import SIGNAL_NEW_DISPLAY, display_id_of, display_info, displays
from .runtime import LenaConfigEntry

# The app's wake words (its WakePhrase names), as a satellite's wake word choices.
WAKE_WORDS = {
    "HEY_LENA": "Hey Lena",
    "LENA": "Lena",
    "HEY_LENA_NEW": "Hey Lena (new)",
    "LENA_NEW": "Lena (new)",
    "JARVIS": "Hey Jarvis",
    "OKAY_NABU": "Okay Nabu",
    "HEY_MYCROFT": "Hey Mycroft",
    "ALEXA": "Alexa",
    "HEY_HOME_ASSISTANT": "Hey Home Assistant",
}

COLLECT_SECONDS = 20  # how long an announcement waits for the display to pick it up
WORDS_PER_SECOND = 2.5  # roughly how fast she speaks, to wait until she's done

# Each display's announcements wait for that display alone, so they may run side by side.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: LenaConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """A satellite for every display registered so far, and for each new one as it registers."""
    core = entry.runtime_data
    async_add_entities([LenaSatellite(core, d) for d in displays(hass, entry.entry_id)])

    @callback
    def added(device_id: str) -> None:
        """A new display registered (displays.py): its satellite."""
        if device := dr.async_get(hass).async_get(device_id):
            async_add_entities([LenaSatellite(core, device)])

    entry.async_on_unload(async_dispatcher_connect(hass, SIGNAL_NEW_DISPLAY, added))


class LenaSatellite(AssistSatelliteEntity):
    """One Lena display as an Assist satellite (assist_satellite.<display>)."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_supported_features = AssistSatelliteEntityFeature.ANNOUNCE | AssistSatelliteEntityFeature.START_CONVERSATION

    def __init__(self, core: LenaCore, device: dr.BaseDeviceEntry) -> None:
        """The Assist satellite of one display (a Lena app), on that display's device."""
        display_id = display_id_of(device) or device.id
        self._core = core
        self._device_id = device.id
        self._attr_unique_id = f"{display_id}_satellite"
        self._attr_device_info = display_info(display_id, device.name or "Lena display")

    @property
    def available(self) -> bool:
        """Unavailable while a wall display isn't syncing (hub.Hub.available): it couldn't take an
        announcement. A phone, which syncs only after an answer, is always available.
        """
        return self._core.hub.available(self._device_id)

    def _device(self) -> dr.BaseDeviceEntry:
        """This display's device; an error if it was deleted while something was on its way to it."""
        device = dr.async_get(self.hass).async_get(self._device_id)
        if device is None:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="display_removed")
        return device

    async def async_added_to_hass(self) -> None:
        """Home Assistant's timers asked through this display are shown and rung on it, and its state follows
        what the display reports it's doing.
        """
        await super().async_added_to_hass()
        self.async_on_remove(async_register_timer_handler(self.hass, self._device_id, self._on_timer))
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_PHASE, self._on_phase))
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_AVAILABLE, self._on_available))

    @callback
    def _on_available(self, device_id: str) -> None:
        """A wall display stopped syncing or is back: show it."""
        if device_id == self._device_id:
            self.async_write_ha_state()

    @callback
    def _on_phase(self, device_id: str, phase: str) -> None:
        """The display started listening, thinking, speaking, or went back to idle. While Home Assistant
        is announcing through it, the announcement keeps the state (responding) until it's done.
        """
        if device_id != self._device_id or self._is_announcing:
            return
        self._set_state(AssistSatelliteState(phase))

    @callback
    def async_entity_id_changed(self, old_entity_id: str) -> None:
        """Renaming the entity ID changes it in place: nothing here is keyed on it."""
        super().async_entity_id_changed(old_entity_id)

    # ---- Timers ------------------------------------------------------------------------------

    @callback
    def _on_timer(self, event: TimerEventType, timer: TimerInfo) -> None:
        """A Home Assistant timer for this display started, changed or was cancelled: the display keeps a
        copy that rings on time even if it loses its connection. (Finishing needs nothing: the copy rings.)
        """
        hub = self._core.hub
        device = [self._device()]
        if event == TimerEventType.STARTED:
            hub.send(device, "timer", {"duration": timer.seconds_left, "label": timer.name or "", "ha_id": timer.id})
        elif event == TimerEventType.UPDATED:
            hub.send(
                device,
                "timer_update",
                {
                    "ha_id": timer.id,
                    "seconds": timer.seconds_left,
                    "active": timer.is_active,
                    "label": timer.name or "",
                },
            )
        elif event == TimerEventType.CANCELLED:
            hub.send(device, "cancel", {"ha_id": timer.id, "kind": "timer", "label": "", "all": False})

    # ---- Announcements and conversations -----------------------------------------------------

    async def async_announce(self, announcement: AssistSatelliteAnnouncement) -> None:
        """Says the message (or plays the sound) on the display, and returns once it's likely done."""
        await self._say(announcement, listen=False)

    async def async_start_conversation(self, start_announcement: AssistSatelliteAnnouncement) -> None:
        """Says the message, then the display listens; the answer continues this conversation."""
        await self._say(start_announcement, listen=True)

    async def _say(self, announcement: AssistSatelliteAnnouncement, listen: bool) -> None:
        """Queues it for the display, waits for the display to pick it up, then for about as long as it
        takes to say (Home Assistant waits for an announcement to finish before the next).
        """
        data: dict[str, Any] = {
            "message": announcement.message,
            "listen": listen,
            "chime": bool(announcement.preannounce_media_id),
            # A sound to play rather than words (a doorbell, music): Home Assistant's own address for it.
            "media": announcement.media_id if announcement.media_id_source != "tts" or not announcement.message else "",
        }
        if listen and getattr(self, "_conversation_id", None):
            data["conversation_id"] = self._conversation_id
        (command,) = self._core.hub.send([self._device()], "announce", data)
        if not await self._core.hub.collected(command, COLLECT_SECONDS):
            self._core.hub.withdraw(command)  # reported as failed, so it mustn't be said after all
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="announcement_not_collected",
                translation_placeholders={"seconds": str(COLLECT_SECONDS)},
            )
        words = len(announcement.message.split())
        await asyncio.sleep(min(60.0, 1.5 + words / WORDS_PER_SECOND))

    @callback
    def on_pipeline_event(self, event: PipelineEvent) -> None:
        """The display runs its own listening, so Home Assistant's voice pipeline never runs here."""

    # ---- Wake word ---------------------------------------------------------------------------

    @callback
    def async_get_configuration(self) -> AssistSatelliteConfiguration:
        """The app's wake words, and the one it listens for (as it last reported)."""
        reported = self._core.hub.reported.get(self._device_id)
        active = reported.wake_word if reported else None
        return AssistSatelliteConfiguration(
            available_wake_words=[
                AssistSatelliteWakeWord(id=k, wake_word=v, trained_languages=["en"]) for k, v in WAKE_WORDS.items()
            ],
            active_wake_words=[active] if active in WAKE_WORDS else [],
            max_active_wake_words=1,
        )

    async def async_set_configuration(self, config: AssistSatelliteConfiguration) -> None:
        """A wake word chosen on the satellite's page: the display listens for it (or for none). Which word it is
        is the whole home's (Configure > Displays), so the others that listen change with it.
        """
        chosen = next((w for w in config.active_wake_words if w in WAKE_WORDS), None)
        if chosen:
            display_settings.choose_wake_word(self._core, chosen.lower())
        self._core.hub.send([self._device()], "wake_word", {"phrase": chosen or ""})
