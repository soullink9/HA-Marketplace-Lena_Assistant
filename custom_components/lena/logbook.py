"""What she does on her own, in Home Assistant's Activity.

Home Assistant names what caused a change by the first event with that change's context. For an automation
that's automation_triggered; for Lena it's EVENT_ACTED, fired by takeover.Deed just before she acts. So
curtains she closed say "Via Lena", and she has a line of her own there with what she did and why.
"""

from collections.abc import Callable
from typing import Any

from homeassistant.components.logbook import LOGBOOK_ENTRY_MESSAGE, LOGBOOK_ENTRY_NAME, LazyEventPartialState
from homeassistant.core import HomeAssistant, callback

from .const import DOMAIN, EVENT_ACTED, NAME


@callback
def async_describe_events(
    hass: HomeAssistant,
    async_describe_event: Callable[[str, str, Callable[[LazyEventPartialState], dict[str, Any]]], None],
) -> None:
    """Tells Home Assistant's logbook how to show her event."""

    @callback
    def describe(event: LazyEventPartialState) -> dict[str, Any]:
        """Her name, then what she did and why."""
        return {LOGBOOK_ENTRY_NAME: NAME, LOGBOOK_ENTRY_MESSAGE: event.data.get("message")}

    async_describe_event(DOMAIN, EVENT_ACTED, describe)
