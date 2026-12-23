"""Snoozing worries (lena.snooze_worries, the Snooze button on a display's banner): a door left unlocked doesn't
worry her for a while, as when people working on the house come and go, and does again when the time is up.
"""

from datetime import timedelta
from typing import Any

from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import ServiceValidationError
import pytest
from pytest_homeassistant.common import MockUser, async_fire_time_changed, async_mock_service

from custom_components.lena.const import DOMAIN
from custom_components.lena.core import LenaCore
from custom_components.lena.runtime import loaded_core

from .test_lena import OPTIONS, ordinary_day, setup

LEAK = {"friendly_name": "Leak sensor", "device_class": "moisture"}
DOOR = {"friendly_name": "Front door"}


async def _lena(hass: HomeAssistant, freezer, **options: Any) -> tuple[LenaCore, list[Any]]:
    """Lena with the leak sensor and the front door lock as worries, phones told, at noon on an ordinary day."""
    freezer.move_to(ordinary_day(hass) + timedelta(hours=12))
    hass.states.async_set("lock.front_door", "locked", DOOR)
    phones = async_mock_service(hass, "notify", "mobile_app_pixel")
    await setup(
        hass,
        {
            **OPTIONS,
            "worries": ["binary_sensor.leak", "lock.front_door"],
            "alert_phones": ["notify.mobile_app_pixel"],
            # A leak would be an emergency, which starts at once; here it's a worry like any other.
            "emergencies_on": False,
            **options,
        },
    )
    core = loaded_core(hass)
    assert core is not None
    return core, phones


async def _set(
    hass: HomeAssistant, freezer, entity_id: str, state: str, attrs: dict[str, Any], minutes: float = 0
) -> None:
    """Sets a state, then lets [minutes] pass."""
    hass.states.async_set(entity_id, state, attrs)
    await hass.async_block_till_done()
    if minutes:
        await _wait(hass, freezer, minutes)


async def _wait(hass: HomeAssistant, freezer, minutes: float) -> None:
    freezer.tick(timedelta(minutes=minutes))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def _snooze(hass: HomeAssistant, context: Context | None = None, **data: Any) -> dict[str, Any]:
    reply = await hass.services.async_call(
        DOMAIN, "snooze_worries", data, blocking=True, return_response=True, context=context
    )
    assert isinstance(reply, dict)
    return reply


def _moment(hass: HomeAssistant) -> tuple[str, str]:
    state = hass.states.get("select.lena_moment")
    assert state is not None
    return state.state, state.attributes.get("reason", "")


async def test_snooze_the_door(hass: HomeAssistant, freezer) -> None:
    """The banner's Snooze: the unlocked door stops worrying her (no all-clear: nothing was fixed), coming and
    going doesn't bring it back, she knows it's snoozed, and when the time is up a door still unlocked worries
    her again and the phones are told.
    """
    core, phones = await _lena(hass, freezer)
    await _set(hass, freezer, "lock.front_door", "unlocked", DOOR, minutes=3)
    assert _moment(hass) == ("Worried", "Front door is unlocked.")
    assert len(phones) == 1

    reply = await _snooze(hass, minutes=120)
    assert reply["changed"] == ["lock.front_door"]
    assert [s["name"] for s in reply["snoozed"]] == ["Front door"]
    assert _moment(hass)[0] == "Nothing"
    assert len(phones) == 1  # no all-clear
    assert "Snoozed worries" in core.context() and "Front door until 2:03 PM" in core.context()

    # The builders come and go.
    await _set(hass, freezer, "lock.front_door", "locked", DOOR, minutes=10)
    await _set(hass, freezer, "lock.front_door", "unlocked", DOOR, minutes=30)
    assert _moment(hass)[0] == "Nothing"
    assert len(phones) == 1

    await _wait(hass, freezer, 81)
    assert _moment(hass) == ("Worried", "Front door is unlocked.")
    assert len(phones) == 2
    assert core.snoozes() == []
    assert "Snoozed worries" not in core.context()


async def test_snooze_over_and_all_is_well(hass: HomeAssistant, freezer) -> None:
    """Locked again by the time the snooze is up: nothing to worry about."""
    _core, phones = await _lena(hass, freezer)
    await _set(hass, freezer, "lock.front_door", "unlocked", DOOR, minutes=3)
    await _snooze(hass, minutes=30)
    await _set(hass, freezer, "lock.front_door", "locked", DOOR, minutes=31)
    assert _moment(hass)[0] == "Nothing"
    assert len(phones) == 1


async def test_other_worries_still_count(hass: HomeAssistant, freezer) -> None:
    """Snoozing the door doesn't hide a leak: she stays worried, about the leak; and a leak that starts while
    the door is snoozed still worries her.
    """
    _core, _phones = await _lena(hass, freezer)
    await _set(hass, freezer, "binary_sensor.leak", "on", LEAK, minutes=3)
    await _set(hass, freezer, "lock.front_door", "unlocked", DOOR, minutes=3)
    assert _moment(hass) == ("Worried", "Front door is unlocked.")
    await _snooze(hass, minutes=60, entity_id="lock.front_door")
    assert _moment(hass) == ("Worried", "Leak sensor is detecting water.")
    await _set(hass, freezer, "binary_sensor.leak", "off", LEAK)
    assert _moment(hass)[0] == "Relieved"
    await _set(hass, freezer, "binary_sensor.leak", "on", LEAK, minutes=3)
    assert _moment(hass) == ("Worried", "Leak sensor is detecting water.")


async def test_snooze_ahead_and_in_the_first_minutes(hass: HomeAssistant, freezer) -> None:
    """A worry can be snoozed by name before anything's wrong, and one in its first two minutes (the banner
    isn't up yet) is snoozed with the ones worrying her.
    """
    _core, phones = await _lena(hass, freezer)
    await _snooze(hass, minutes=60, entity_id=["binary_sensor.leak"])
    await _set(hass, freezer, "binary_sensor.leak", "on", LEAK, minutes=3)
    assert _moment(hass)[0] == "Nothing"

    await _set(hass, freezer, "lock.front_door", "unlocked", DOOR, minutes=1)
    reply = await _snooze(hass, minutes=60)
    assert set(reply["changed"]) == {"binary_sensor.leak", "lock.front_door"}
    await _wait(hass, freezer, 3)
    assert _moment(hass)[0] == "Nothing"
    assert phones == []


async def test_end_a_snooze_now(hass: HomeAssistant, freezer) -> None:
    """0 minutes ends the snooze: the builders left, and the door still unlocked worries her at once."""
    core, phones = await _lena(hass, freezer)
    await _set(hass, freezer, "lock.front_door", "unlocked", DOOR, minutes=3)
    await _snooze(hass, minutes=240)
    reply = await _snooze(hass, minutes=0)
    assert reply["changed"] == ["lock.front_door"] and reply["snoozed"] == []
    assert _moment(hass) == ("Worried", "Front door is unlocked.")
    assert len(phones) == 2
    assert (await _snooze(hass, minutes=0))["changed"] == []  # nothing snoozed: nothing to do
    assert core.snoozes() == []


async def test_snooze_survives_a_restart(hass: HomeAssistant, freezer) -> None:
    """A snooze is kept over a restart, and one that ran out while Home Assistant was off ends when it starts."""
    core, _phones = await _lena(hass, freezer)
    entry = core.entry
    await _set(hass, freezer, "lock.front_door", "unlocked", DOOR, minutes=3)
    await _snooze(hass, minutes=60)
    await _wait(hass, freezer, 0.1)  # saved
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    core = loaded_core(hass)
    assert core is not None
    assert [s["entity_id"] for s in core.snoozes()] == ["lock.front_door"]
    assert _moment(hass)[0] == "Nothing"

    assert await hass.config_entries.async_unload(entry.entry_id)
    freezer.tick(timedelta(hours=2))
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert _moment(hass) == ("Worried", "Front door is unlocked.")


async def test_who_may_snooze(
    hass: HomeAssistant, freezer, hass_admin_user: MockUser, hass_read_only_user: MockUser
) -> None:
    """A user who may not use Lena can't snooze a door (it's the house's safety); an admin and automations can.
    Something that isn't one of her worries is an error.
    """
    await _lena(hass, freezer)
    with pytest.raises(ServiceValidationError) as refused:
        await _snooze(hass, Context(user_id=hass_read_only_user.id), minutes=60)
    assert refused.value.translation_key == "may_not_snooze"
    await _snooze(hass, Context(user_id=hass_admin_user.id), minutes=60)
    with pytest.raises(ServiceValidationError):
        await _snooze(hass, minutes=60, entity_id="lock.back_door")
