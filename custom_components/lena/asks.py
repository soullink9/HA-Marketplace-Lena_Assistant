"""Asking on your phone: a notification with Yes and Leave it, for things she'd rather check than just do.

She asks when everyone's out and something's still on that she won't switch off by herself (duties.ask_left_on), and
when she thinks of something worth doing that she should ask about (thinking.py). Yes does it, as herself, and says
what she did in the same notification; Leave it, or nobody answering for a while, leaves everything as it is.

It needs the companion app on the phones chosen for alerts, and can be switched off (Configure > Taking over >
Ask on your phone). Only things she may do on her own can be asked about (TakeOver.may_do): never locks, doors or
garages, so an answer tapped by accident, or on someone else's screen, can't open the house. Each ask has an id
nobody can guess, and works once.
"""

from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any
import uuid

from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import brain
from .const import CONF_PHONE_ASKS, DOMAIN

if TYPE_CHECKING:
    from .core import LenaCore  # core.py loads this module


EVENT_ACTION = "mobile_app_notification_action"  # the companion app: someone tapped a notification's button
YES, NO = "LENA_YES_", "LENA_NO_"
MAX_A_DAY = 4
WAIT_HOURS = 2  # no answer in this long: the notification goes away and nothing happens


class Asks:
    """What she's asked on the phones and is waiting to hear about."""

    def __init__(self, hass: HomeAssistant, core: LenaCore) -> None:
        """Loaded from its store by async_start."""
        self.hass = hass
        self.core = core
        # {"id", "kind", "question", "do": [[entity_id, action]], "phones", "at"}
        self.waiting: list[dict[str, Any]] = []
        self.today: dict[str, Any] = {"date": "", "count": 0}
        self._store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.asks")
        self._unsubs: list[CALLBACK_TYPE] = []
        self._timers: dict[str, CALLBACK_TYPE] = {}  # ask id -> when she stops waiting

    async def async_start(self) -> None:
        """Loads what she's still waiting for (an answer can come after a restart), and listens for answers."""
        saved = await self._store.async_load() or {}
        self.waiting = saved.get("waiting") or []
        self.today = saved.get("today") or self.today
        for ask in self.waiting:
            self._give_up_later(ask)
        self._unsubs.append(self.hass.bus.async_listen(EVENT_ACTION, self._on_action))

    @callback
    def async_stop(self) -> None:
        """Stops listening."""
        for cancel in [*self._unsubs, *self._timers.values()]:
            cancel()
        self._unsubs.clear()
        self._timers.clear()

    def _save(self) -> None:
        self._store.async_delay_save(lambda: {"waiting": self.waiting, "today": self.today}, 1)

    @property
    def on(self) -> bool:
        """Whether she may ask on the phones at all: switched on, not with Taking over off, and phones chosen."""
        return bool(self.core.opt(CONF_PHONE_ASKS)) and self.core.takeover.on and bool(self.core.alert_phones())

    async def ask(self, kind: str, question: str, do: list[tuple[str, str]]) -> bool:
        """Asks [question] on the phones; Yes does [do] (things and actions). [kind]: what it's about, so the same
        thing isn't asked twice at once. False when she may not ask, or no phone took it.
        """
        now = dt_util.now()
        if self.today["date"] != now.date().isoformat():
            self.today = {"date": now.date().isoformat(), "count": 0}
        do = [(e, a) for e, a in do if self.core.takeover.may_do(e, a)]
        if not self.on or not do or self.today["count"] >= MAX_A_DAY or any(a["kind"] == kind for a in self.waiting):
            return False
        ask_id = uuid.uuid4().hex
        buttons = [{"action": YES + ask_id, "title": "Yes"}, {"action": NO + ask_id, "title": "Leave it"}]
        phones = await self.core.notify_phones(
            self.core.alert_phones(), question, self._tag(ask_id), {"actions": buttons}
        )
        if not phones:
            return False
        ask = {"id": ask_id, "kind": kind, "question": question, "do": do, "phones": phones, "at": now.isoformat()}
        self.waiting.append(ask)
        self.today["count"] += 1
        self._save()
        self._give_up_later(ask)
        return True

    @staticmethod
    def _tag(ask_id: str) -> str:
        """What ties an ask's notification to the one that replaces it."""
        return f"lena-ask-{ask_id[:8]}"

    @callback
    def _give_up_later(self, ask: dict[str, Any]) -> None:
        """Stops waiting for an answer once WAIT_HOURS are over (at once if they already are)."""
        over = (dt_util.parse_datetime(ask["at"]) or dt_util.now()) + timedelta(hours=WAIT_HOURS)

        async def give_up(now: datetime) -> None:
            await self.withdraw(ask["kind"])

        self._timers[ask["id"]] = async_call_later(self.hass, max((over - dt_util.now()).total_seconds(), 0), give_up)

    def _settle(self, ask: dict[str, Any]) -> None:
        """No longer waiting for this one."""
        self.waiting.remove(ask)
        if cancel := self._timers.pop(ask["id"], None):
            cancel()
        self._save()

    async def withdraw(self, kind: str) -> None:
        """Takes back what she asked about [kind]: nobody answered, or it no longer matters (someone's home)."""
        for ask in [a for a in self.waiting if a["kind"] == kind]:
            self._settle(ask)
            await self._clear(ask)

    async def _clear(self, ask: dict[str, Any]) -> None:
        """The notification goes away (the companion app's own word for it)."""
        await self.core.notify_phones(ask["phones"], "clear_notification", self._tag(ask["id"]))

    async def _on_action(self, event: Event) -> None:
        """Someone tapped a button on one of her notifications (or on anyone else's: those aren't hers)."""
        action = str(event.data.get("action") or "")
        ask = next((a for a in self.waiting if action in (YES + a["id"], NO + a["id"])), None)
        if ask is None:
            return
        self._settle(ask)  # first, so a second tap (on another phone) does nothing
        if action.startswith(NO):
            await self._clear(ask)
            return
        did, failed = await self.core.takeover.do_all([(e, a) for e, a in ask["do"]], "you said yes on your phone")
        said = f"Done: {brain.joined(did)}." if did else ""
        if failed:
            said = f"{said} I couldn't {brain.joined(failed)}.".strip()
        # On every phone she asked, so whoever didn't answer sees it's settled too.
        await self.core.notify_phones(ask["phones"], said, self._tag(ask["id"]))

    def context(self) -> str:
        """Her part of the prompt: what she's waiting to hear about, so "yes, do that" said out loud works too."""
        if not self.waiting:
            return ""
        asked = " ".join(brain.outside(a["question"]) for a in self.waiting)
        return (
            f"You asked on their phones, and nobody has answered yet: {asked} If they say yes to you, do it with your "
            "house tools."
        )
