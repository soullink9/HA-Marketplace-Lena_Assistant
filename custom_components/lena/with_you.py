"""She comes with you: one conversation, from home to your watch or your car, and back.

Home Assistant keeps a conversation for one device and forgets it a few minutes after the last word, so what you
were talking about in the kitchen is gone by the time you're in the car. This keeps the last conversation each person
had with her and, when they start the next one from somewhere that comes along with them (their watch, or the car),
puts what was said last in her context, so "and what about the other one?" still makes sense. Coming home works the
same way: what you started in the car carries on at a display. From one room to the next it doesn't: that's a
conversation of its own, on purpose.

Which device is a watch, or a phone answering its car, the app says as it syncs (hub.py). What was said is kept in
memory only, never on disk, for a few hours (KEEP), and only the last conversation of each person. It's only ever
carried on with the same person: when she can't tell who's talking, only if a single person is home and nobody else
lives there (_whose), and otherwise not at all.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from homeassistant.components.conversation import AssistantContent, ChatLog, UserContent
from homeassistant.const import STATE_HOME
from homeassistant.core import callback
from homeassistant.util import dt as dt_util

from . import brain

if TYPE_CHECKING:
    from .core import LenaCore  # core.py loads this module

KEEP = timedelta(hours=3)  # how long after its last word a conversation can still be carried on elsewhere
NO_RESPONSE = "(no response)"  # what Home Assistant writes in a conversation when an agent said nothing


@dataclass
class Talk:
    """One person's conversation with her: Home Assistant's own record of it, from [start] to [end] (None: still
    theirs), where they had it, and what was carried into it from the one before.
    """

    log: ChatLog
    start: int
    where: str | None  # brain.WATCH, brain.CAR, or None for a display, a phone or a voice satellite
    begun: datetime
    earlier: list[brain.Line] = field(default_factory=list)
    carried: str = ""  # the part of her context saying so, for as long as this conversation lasts
    end: int | None = None

    def last(self) -> datetime:
        """When something was last said in it."""
        said = self.log.content[self.start : self.end]
        return max((content.created for content in said), default=self.begun)

    def lines(self) -> list[brain.Line]:
        """What was said, oldest first, the part it was carried on from included: (whether it was her, the words).
        Her tool calls and what they answered are left out.
        """
        lines = list(self.earlier)
        for content in self.log.content[self.start : self.end]:
            if isinstance(content, UserContent):
                lines.append((False, content.content.strip()))
            elif (
                isinstance(content, AssistantContent)
                and not content.tool_calls
                and content.content
                and content.content != NO_RESPONSE
            ):
                lines.append((True, content.content.strip()))
        return lines[-brain.CARRIED_LINES :]


class WithYou:
    """The last conversation each person had with her."""

    def __init__(self, core: LenaCore) -> None:
        """Nobody has talked with her since Home Assistant started."""
        self._core = core
        self._talks: dict[str, Talk] = {}

    @callback
    def forget_old(self) -> None:
        """Forgets the conversations too long ago to carry on (each hour, and before one is looked up)."""
        oldest = dt_util.utcnow() - KEEP
        self._talks = {who: talk for who, talk in self._talks.items() if talk.last() >= oldest}

    @callback
    def begins(self, person: str | None, device_id: str | None, log: ChatLog) -> str:
        """[person] (None: she can't tell) starts talking to her on a device, in the conversation [log]: noted as
        their last one. Returns the part of her context with what they were talking about just before, or "" when
        there's nothing to carry on.
        """
        self.forget_old()
        where = self._core.hub.with_them(device_id)
        who = self._whose(person, device_id, where)
        # Someone else in the same conversation (a display that knows voices): what was said until now stays theirs.
        for other, theirs in self._talks.items():
            if theirs.log is log and other != who and theirs.end is None:
                theirs.end = len(log.content) - 1
        if who is None:
            return ""
        before = self._talks.get(who)
        if before is not None and before.log is log and before.end is None:
            return before.carried  # the same conversation, with its prompt written again
        talk = self._talks[who] = Talk(log, len(log.content) - 1, where, dt_util.utcnow())
        # Only along with someone: from one room to the next is a new conversation.
        if before is not None and before.log is not log and (where or before.where):
            talk.earlier = before.lines()
            talk.carried = brain.carried_on(
                talk.earlier, who, before.where, dt_util.as_local(before.last()), dt_util.now()
            )
        return talk.carried

    def _whose(self, person: str | None, device_id: str | None, where: str | None) -> str | None:
        """Whose conversation it is. A wall display is everyone's, so the account its app is signed in with says
        nothing about who's talking: only a voice she knows does. When no voice came with it, it's the one person
        home, unless others live there whom Home Assistant can't see come and go. A voice she doesn't know is nobody's.
        """
        heard = self._core.voices.turn(device_id) is not None
        if self._core.hub.shared(device_id) and not heard:
            person = None
        if person is not None or where is not None or heard or self._core.household:
            return person
        home = [s.name for s in self._core.hass.states.async_all("person") if s.state == STATE_HOME]
        return home[0] if len(home) == 1 else None
