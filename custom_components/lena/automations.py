"""The household's automations, which come before what she does on her own (takeover.py, duties.py, thinking.py).

An automation is something the household decided. So a light one turned on isn't "left on", however empty the room
is, and what one does every day isn't a habit of somebody's for her to take over. This keeps track of:

- **What an automation set** ([Automations.has]): what one last switched, dimmed, opened or set, until a person (or
  she, when asked) switches it, or a person with an account changes it. She doesn't switch it back.
- **What one set within the hour** ([Automations.busy_with]): she doesn't dim or adjust it either.
- **What one put back** ([Automations.has] too): she did something and an automation changed it within five minutes.
  They'd go on like that for ever, so she leaves that thing alone for two weeks.
- **When automations set things** ([Automations.usual_at]): around the times one does on several days, there's no
  habit to learn for that thing.
- **Which things an automation sees to for the same reason** ([Automations.seen_to]): with one that names both the TV
  and the lamp, she leaves that lamp alone when a film starts.

How she knows: an automation's changes carry the context of its automation_triggered event. That context has a parent
only when something with a context set the automation off: one that runs at a time, or at sunset, has none, and looks
like someone at a wall switch otherwise. The actions an automation calls count as well as the changes they lead to: a
light that was on already doesn't change, and Home Assistant forgets after five seconds why a slow device changed.
"""

from collections.abc import Iterable
from datetime import datetime, timedelta
from typing import Any

from homeassistant.components import automation
from homeassistant.components.homeassistant.scene import entities_in_scene
from homeassistant.const import (
    ATTR_DOMAIN,
    ATTR_ENTITY_ID,
    ATTR_SERVICE,
    ATTR_SERVICE_DATA,
    ENTITY_MATCH_ALL,
    EVENT_CALL_SERVICE,
    EVENT_STATE_CHANGED,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import (
    CALLBACK_TYPE,
    DOMAIN as HOMEASSISTANT_DOMAIN,
    Context,
    Event,
    EventStateChangedData,
    HomeAssistant,
    State,
    callback,
)
from homeassistant.helpers.storage import Store
from homeassistant.helpers.target import TargetSelection, async_extract_referenced_entity_ids
from homeassistant.util import dt as dt_util

from . import brain
from .const import DOMAIN

DOMAINS = brain.TAKE_OVER_DOMAINS | {"media_player"}  # what she does anything to on her own
RUNS_KEPT = 2000  # the contexts of this many runs: one that waits an hour halfway is still an automation then
FOLLOW_SECONDS = 60  # a device may report what an automation asked of it this much later
BUSY_MINUTES = 60
PUT_BACK_MINUTES = 5  # an automation changing what she did this soon after is putting it back
PUT_BACK_DAYS = 14
SLOT_MINUTES = 30  # when automations set things, to the half hour
USUAL_DAYS = 3  # an automation did something around a time on this many days: that's when it usually does
MOVING = {"opening", "closing"}
LEADS_TO = {  # the states an action leads to; any other action may lead anywhere
    "turn_on": {"on"},
    "turn_off": {"off"},
    "open_cover": {"opening", "open"},
    "close_cover": {"closing", "closed"},
}


def _real(state: State | None) -> bool:
    """Whether it's a state something was put in, not a device that's gone or just coming back."""
    return state is not None and state.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN)


def _as_read(state: State) -> dict[str, Any]:
    """A state as brain.adjustment reads it."""
    return {"state": state.state, "attributes": dict(state.attributes)}


def named_by(hass: HomeAssistant, name: str) -> set[str]:
    """Everything an automation names, also by its device, area, floor or label. Templates can't be read, so what's
    only in one isn't here.
    """
    named = TargetSelection(
        {
            "entity_id": automation.entities_in_automation(hass, name),
            "device_id": automation.devices_in_automation(hass, name),
            "area_id": automation.areas_in_automation(hass, name),
            "floor_id": automation.floors_in_automation(hass, name),
            "label_id": automation.labels_in_automation(hass, name),
        }
    )
    selected = async_extract_referenced_entity_ids(hass, named)
    return selected.referenced | selected.indirectly_referenced


class Automations:
    """What the household's automations did, and what of it still stands."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Loaded from its store by async_start."""
        self.hass = hass
        self.set_at: dict[str, str] = {}  # entity -> when an automation last set it, while it's as that left it
        self.put_back: dict[str, str] = {}  # entity -> when an automation put back what she did
        self.times: dict[str, dict[str, list[str]]] = {}  # entity -> {half hour of the day: the latest days}
        self._runs: dict[str, None] = {}  # the contexts of automations that ran, oldest first
        self._hers: dict[str, tuple[datetime, str]] = {}  # entity -> when she last did something to it, and its context
        self._asked: dict[str, tuple[datetime, set[str] | None]] = {}  # entity -> when, and the states it leads to
        self._store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.automations")
        self._unsubs: list[CALLBACK_TYPE] = []

    async def async_load(self) -> None:
        """Loads what automations did before."""
        saved = await self._store.async_load() or {}
        self.set_at = saved.get("set_at") or {}
        self.put_back = saved.get("put_back") or {}
        self.times = saved.get("times") or {}

    @callback
    def async_start(self) -> None:
        """Starts watching. Before anything else of hers does, so they can go by it."""
        self._unsubs += [
            self.hass.bus.async_listen(automation.EVENT_AUTOMATION_TRIGGERED, self._on_run),
            self.hass.bus.async_listen(EVENT_CALL_SERVICE, self._on_action),
            self.hass.bus.async_listen(EVENT_STATE_CHANGED, self._on_change),
        ]

    @callback
    def async_stop(self) -> None:
        """Stops watching."""
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()

    def _save(self) -> None:
        self._store.async_delay_save(lambda: {"set_at": self.set_at, "put_back": self.put_back, "times": self.times}, 2)

    # ---- Watching ----------------------------------------------------------------------------------

    def did(self, context: Context) -> bool:
        """Whether an automation, or a script or scene it started, did what has this context."""
        return context.parent_id is not None or context.id in self._runs

    def follows(self, new: State) -> bool:
        """Whether this change, which doesn't say why, is a device doing what an automation asked of it just before."""
        if new.context.user_id is not None or (asked := self._asked.get(new.entity_id)) is None:
            return False
        at, states = asked
        in_time = dt_util.utcnow() - at <= timedelta(seconds=FOLLOW_SECONDS)
        return in_time and (states is None or new.state in states)

    def she_does(self, entity_ids: str | list[str], context: Context) -> None:
        """She's doing something to these on her own: an automation that changes them now is putting them back."""
        for entity_id in [entity_ids] if isinstance(entity_ids, str) else entity_ids:
            self._hers[entity_id] = (dt_util.utcnow(), context.id)
            self._asked.pop(entity_id, None)

    @callback
    def _on_run(self, event: Event) -> None:
        self._runs[event.context.id] = None
        while len(self._runs) > RUNS_KEPT:
            del self._runs[next(iter(self._runs))]

    @callback
    def _on_action(self, event: Event) -> None:
        """An automation called an action on something she might do something to."""
        domain, service = event.data[ATTR_DOMAIN], event.data[ATTR_SERVICE]
        if not self.did(event.context) or domain not in DOMAINS | {HOMEASSISTANT_DOMAIN}:
            return
        domains = DOMAINS if domain == HOMEASSISTANT_DOMAIN else {domain}
        now = dt_util.utcnow()
        for entity_id in self._targets(event.data[ATTR_SERVICE_DATA], domains):
            self._asked[entity_id] = (now, LEADS_TO.get(service))
            self._set(entity_id, now)

    def _targets(self, data: dict[str, Any], domains: Iterable[str]) -> set[str]:
        """The things of these domains that an action is for: named, or by their device, area, floor or label."""
        if data.get(ATTR_ENTITY_ID) in (ENTITY_MATCH_ALL, [ENTITY_MATCH_ALL]):
            return {state.entity_id for state in self.hass.states.async_all(tuple(domains))}
        found = async_extract_referenced_entity_ids(self.hass, TargetSelection(data))
        return {
            entity_id
            for entity_id in found.referenced | found.indirectly_referenced
            if entity_id.split(".", 1)[0] in domains and self.hass.states.get(entity_id) is not None
        }

    @callback
    def _on_change(self, event: Event[EventStateChangedData]) -> None:
        """Something changed: an automation's doing, or no longer as one left it."""
        old, new = event.data["old_state"], event.data["new_state"]
        if old is None or new is None or new.domain not in DOMAINS or not _real(old) or not _real(new):
            return
        switched, now = old.state != new.state, dt_util.utcnow()
        if self.did(new.context) or self.follows(new):
            if switched or brain.adjustment(new.domain, _as_read(old), _as_read(new)):
                hers = self._hers.pop(new.entity_id, None)
                if hers is not None and now - hers[0] <= timedelta(minutes=PUT_BACK_MINUTES):
                    self.put_back[new.entity_id] = now.isoformat()
                self._set(new.entity_id, now)
        elif (switched and old.state not in MOVING) or new.context.user_id is not None:
            # Switched by someone, or by her. A light that only reports another brightness is still the automation's:
            # one that fades reports a few on its way. So is a blind that gets where it was going.
            if self._hers.get(new.entity_id, (now, ""))[1] != new.context.id:
                self._hers.pop(new.entity_id, None)  # what an automation does now follows on that, not on her
            if self.set_at.pop(new.entity_id, None):
                self._save()

    def _set(self, entity_id: str, now: datetime) -> None:
        """An automation set this now."""
        self.set_at[entity_id] = now.isoformat()
        local = dt_util.as_local(now)
        days = self.times.setdefault(entity_id, {}).setdefault(str(self._slot(local.hour * 60 + local.minute)), [])
        if (day := local.date().isoformat()) not in days:
            days.append(day)
            del days[:-USUAL_DAYS]
        self._save()

    @staticmethod
    def _slot(minute: int) -> int:
        """The half hour of the day that a minute of it is in."""
        return minute % (24 * 60) // SLOT_MINUTES

    # ---- What she leaves to them -------------------------------------------------------------------

    @staticmethod
    def _within(at: str | None, long: timedelta) -> bool:
        """Whether that was less than [long] ago."""
        when = dt_util.parse_datetime(at or "")
        return when is not None and dt_util.utcnow() - when < long

    def has(self, entity_id: str) -> bool:
        """Whether it's as an automation set it, or one put it back after her lately: not hers to switch."""
        return entity_id in self.set_at or self.was_put_back(entity_id)

    def was_put_back(self, entity_id: str) -> bool:
        """Whether an automation put back what she did to it, in the last two weeks."""
        return self._within(self.put_back.get(entity_id), timedelta(days=PUT_BACK_DAYS))

    def busy_with(self, entity_id: str) -> bool:
        """Whether an automation set it within the hour, or put it back after her lately: not hers to adjust."""
        return self.was_put_back(entity_id) or self._within(self.set_at.get(entity_id), timedelta(minutes=BUSY_MINUTES))

    def usual_at(self, entity_id: str, minute: int) -> bool:
        """Whether an automation usually sets it around this minute of the day: in its half hour, the one after, or
        the hour before.
        """
        slots = self.times.get(entity_id, {})
        around = {str(self._slot(minute + n * SLOT_MINUTES)) for n in (-2, -1, 0, 1)}
        return any(len(slots.get(slot, [])) >= USUAL_DAYS for slot in around)

    def seen_to(self, cause: str) -> set[str]:
        """Everything named by the automations (those switched on) that name [cause] too, with what's in the scenes
        they name.
        """
        found: set[str] = set()
        for name in self.hass.states.async_entity_ids(automation.DOMAIN):
            if not automation.is_on(self.hass, name):
                continue
            things = named_by(self.hass, name)
            if cause in things:
                found |= things
                for scene in things:
                    found.update(entities_in_scene(self.hass, scene))
        return found

    @callback
    def forget_old(self, now: datetime) -> None:
        """Forgets what no longer counts, and things that are gone."""
        self.put_back = {e: at for e, at in self.put_back.items() if self.was_put_back(e)}
        self.set_at = {e: at for e, at in self.set_at.items() if self.hass.states.get(e) is not None}
        first = (now.date() - timedelta(days=brain.TAKE_OVER_LEARN_DAYS)).isoformat()
        times = {
            entity_id: {slot: kept for slot, days in slots.items() if (kept := [d for d in days if d >= first])}
            for entity_id, slots in self.times.items()
        }
        self.times = {entity_id: slots for entity_id, slots in times.items() if slots}
        self._save()
