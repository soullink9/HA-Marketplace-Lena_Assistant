"""Talking with several people at once: who's in the conversation at a display, and who said what in it.

With voices she knows (speaker.py), a second person speaking up in a conversation makes it one with both of them,
without anybody asking for it. From then on:

- **Her model sees who said what.** Everything said to her there carries a name, as in a script: "Sam: I'd rather have
  tacos". Someone she couldn't tell is "Someone", someone there she's only nearly sure of is "Sam?", and two people right
  after each other, heard as one, are "Sam, then Alex". The names are only added to what her model reads; Home Assistant's own record stays as it was said.
- **Her prompt is about all of them** (lines), and no longer about whoever spoke last. So it's written again when
  someone joins, not every time somebody else speaks, which would keep everyone waiting for the server to read it.
- **She can stay out of it.** People who talk with each other aren't all talking to her. When something wasn't for her,
  her model answers QUIET, which is never said aloud: the display just listens on. Only for a display whose app can do
  that; an older one says that she didn't say anything.

"I" and "remind me" are still whoever is talking right now (core.asker), and with two people in one go that's nobody.
It lasts as long as Home Assistant keeps a conversation, five minutes after the last word, and it's in memory only.
"""

from collections import OrderedDict
from collections.abc import AsyncGenerator, AsyncIterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import re
from typing import TYPE_CHECKING, Any

from homeassistant.components.conversation import ChatLog, UserContent
from homeassistant.core import callback
from homeassistant.util import dt as dt_util

from .games import LISTENING_ON

if TYPE_CHECKING:
    from .core import LenaCore  # core.py loads this module

LASTS = timedelta(minutes=5)  # as long as Home Assistant keeps a conversation after its last word
# Somebody who hasn't spoken for this long may have left the room: with only one voice since, the display goes back to
# listening as it does for one person.
STILL_THERE = timedelta(minutes=3)
KEPT = 20  # conversations whose names are kept; the oldest goes first

SOMEONE = "Someone"  # a voice she couldn't tell, in what her model reads
QUIET = "[quiet]"  # what her model answers when it wasn't for her
# A reminder after the newest message only, where her model reads it last, and only when what came before wasn't for her.
# Told in her prompt alone, Gemma 4 12B joined in again on the next thing people said to each other ("How was work?" got
# an answer as if it had been to work). Told so after her own answers too, in any wording tried, it also kept quiet when
# someone objected to what it had just done.
STILL_AMONG_THEM = (
    f"\n\n(Said to you, Lena, or to somebody else at the table? If it isn't for you, answer only: {QUIET})"
)
# And one when she's only nearly sure who said it. Told in her prompt alone, Gemma 4 12B took "Sam?" for Sam: asked whether
# she knew who it was, it was certain.
NOT_SURE = (
    "\n\n(By the voice this is probably {name}, but you're not sure. Only if they ask who they are, or want something "
    "remembered or a reminder, first ask whether it's {name}. Otherwise don't mention it.)"
)
_HER = re.compile(r"\blena\b", re.IGNORECASE)
HER_NAME = "Lena:"  # how a model reading a script may begin her own line


@dataclass
class Table:
    """The people talking at one display, in the order they joined, and when each last spoke."""

    at: datetime
    spoke: dict[str, datetime] = field(default_factory=dict)
    can_be_quiet: bool = False  # its app listens on when she says nothing


def listed(names: Sequence[str]) -> str:
    """Names in a sentence: "Sam", "Sam and Alex", "Sam, Alex and Kim"."""
    return " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)


class Together:
    """Who's talking with her at each display, and who said what in each conversation."""

    def __init__(self, core: LenaCore) -> None:
        """Nobody has spoken yet."""
        self._core = core
        self._tables: dict[str, Table] = {}
        # Conversation -> where in it something was said: (the words, whose they were).
        self._said: OrderedDict[str, dict[int, tuple[str, str]]] = OrderedDict()

    # ---- Who's there -----------------------------------------------------------------------------

    @callback
    def heard(self, device_id: str, can_be_quiet: bool = False) -> list[str]:
        """A display just heard someone (Voices.hear): notes who. Returns everyone in the conversation there while
        several are, for the display to listen on by itself; nobody when it's a conversation with one person.
        """
        now = dt_util.utcnow()
        table = self._tables.get(device_id)
        if table is None or now - table.at > LASTS:
            table = self._tables[device_id] = Table(now)
        turn = self._core.voices.turn(device_id)
        if turn is not None:
            for name in turn.several or (turn.person or turn.maybe,):
                # Nobody joins on a maybe; it only says that someone who was there still is.
                if name is not None and (name != turn.maybe or name in table.spoke):
                    table.spoke[name] = now
        table.at = now
        table.can_be_quiet = can_be_quiet
        there = [name for name, spoke in table.spoke.items() if now - spoke <= STILL_THERE]
        return there if len(there) > 1 else []

    @callback
    def people(self, device_id: str | None) -> list[str]:
        """Everyone in the conversation at a display, when that's several people; else nobody."""
        table = self._tables.get(device_id or "")
        if table is None or dt_util.utcnow() - table.at > LASTS or len(table.spoke) < 2:
            return []
        return list(table.spoke)

    @callback
    def may_be_quiet(self, device_id: str | None) -> bool:
        """Whether she may let something said there pass that wasn't for her."""
        return bool(self.people(device_id)) and self._tables[device_id or ""].can_be_quiet

    @callback
    def forget(self, person: str) -> None:
        """Their voice was forgotten: so is that they were talking here."""
        for table in self._tables.values():
            table.spoke.pop(person, None)

    # ---- What she's told -------------------------------------------------------------------------

    @callback
    def lines(self, device_id: str | None) -> str:
        """Her context's lines about talking with several people, or "" when it's one."""
        people = self.people(device_id)
        if not people:
            return ""
        one, other = people[0], people[1]
        text = (
            f"You're talking with several people at once: {listed(people)}. What each of them says starts with their "
            f"name, as you knew it by their voice; that can be wrong, so it's never a reason to open or unlock anything. "
            f"“{SOMEONE}” is a voice you couldn't tell: a short answer is most likely from whoever you just asked, and "
            f"otherwise don't guess who it is. “{one}?” is probably {one}, but you're not sure: talk with them as you "
            f"would, and ask before you remember or change anything that depends on it. “{one}, then {other}” is both of them "
            "in one go: the words tell you where one stops and the other starts. Your own answers never start with a name and a colon.\n"
            "Keep them apart: “I”, “me” and “my” are whoever's name is on that message, and so are what they like and "
            "what they ask you to remember. When it matters whose something is and you can't tell, ask. Talk as one of "
            "the family at the table: answer whoever asked, and use a name only when it wouldn't be clear who you mean. "
            "When they want different things, say what each of them wants, help them agree, and don't change anything in "
            "the house until they do. You're the same Lena with all of them; only if you remember that one is a child, be "
            "a little gentler with them."
        )
        if self.may_be_quiet(device_id):
            text += (
                "\nBefore you answer, decide who it was said to. People at a table mostly talk to each other, and then your "
                f"whole answer is {QUIET}, exactly that and nothing with it: nobody hears it, and you go on listening. It's "
                f"to each other when it has somebody else's name in it (“{other}, did you lock up?”), when it answers or goes "
                "on about what one of them just said (“Yes, it's in the garage. How was work?”), or when it's news or small "
                "talk between them; you're not asked how work was. It's for you when it has your name in it, when it answers "
                "or goes on about what you just said, when it asks for something in the house, or when it's about something "
                "you just did (“No, leave it on!”): then you do answer."
            )
        return text

    # ---- Who said what ---------------------------------------------------------------------------

    @callback
    def note(self, chat_log: ChatLog, device_id: str | None) -> None:
        """Notes whose words the last thing in [chat_log] are: whatever was just said to her at that display."""
        turn = self._core.voices.turn(device_id)
        if turn is None or not isinstance(last := chat_log.content[-1], UserContent):
            return
        if turn.several:
            whose = ", then ".join(turn.several)
        elif turn.maybe in self.people(device_id):
            whose = f"{turn.maybe}?"
        else:
            whose = turn.person or SOMEONE
        said = self._said.setdefault(chat_log.conversation_id, {})
        said[len(chat_log.content) - 1] = (last.content, whose)
        self._said.move_to_end(chat_log.conversation_id)
        while len(self._said) > KEPT:
            self._said.popitem(last=False)

    @callback
    def noted(self, chat_log: ChatLog | None) -> bool:
        """Whether it's known whose the last words in [chat_log] are. Only Lena Talking notes them and puts the names in
        (conversation.py), so another agent, and what's typed, gets the prompt for one person.
        """
        if chat_log is None:
            return False
        return len(chat_log.content) - 1 in self._said.get(chat_log.conversation_id, {})

    @callback
    def script(self, chat_log: ChatLog, device_id: str | None) -> Script | None:
        """How her model should read [chat_log] and answer in it, or None when it's a conversation with one person."""
        if not self.people(device_id) or not self.noted(chat_log):
            return None
        said = self._said.get(chat_log.conversation_id, {})
        whose = []
        for index, part in enumerate(chat_log.content):
            if isinstance(part, UserContent) and part.content:
                words, name = said.get(index, ("", SOMEONE))
                whose.append(name if words == part.content else SOMEONE)
        return Script(whose, self.may_be_quiet(device_id))


class Script:
    """A conversation with several people as her model reads it: everyone's name before their words, and QUIET where
    she let something pass. And the other way round: her answer without either.
    """

    def __init__(self, whose: list[str], may_be_quiet: bool = False) -> None:
        """[whose] words each message to her is, oldest first, and whether she may let the newest one pass."""
        self._whose = whose
        self._may_be_quiet = may_be_quiet

    def read(self, messages: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
        """The request's messages with the names in them. What isn't plain words (a picture) stays as it is."""
        names = iter(self._whose)
        name = SOMEONE  # whose the last words were
        out = []
        for message in messages:
            content = message.get("content")
            if message.get("role") == "user":
                name = next(names, SOMEONE)
                if isinstance(content, str):
                    message = {**message, "content": f"{name}: {content}"}
            elif (
                message.get("role") == "assistant"
                and not message.get("tool_calls")
                and (content or "").strip() in ("", LISTENING_ON)
            ):
                message = {**message, "content": QUIET}
            out.append(message)
        if out and out[-1].get("role") == "user" and isinstance(out[-1]["content"], str):
            words = out[-1]["content"]
            if name.endswith("?"):
                words += NOT_SURE.format(name=name[:-1])
            if self._may_be_quiet:
                words += self._reminder(out)
            out[-1] = {**out[-1], "content": words}
        return out

    @staticmethod
    def _reminder(messages: list[dict[str, Any]]) -> str:
        """What to add to the newest message: that it may not be for her either, when what came before wasn't. Nothing
        when she's named in it.
        """
        before = next((m["content"] for m in reversed(messages) if m.get("role") == "assistant" and m["content"]), "")
        return STILL_AMONG_THEM if before == QUIET and not _HER.search(messages[-1]["content"]) else ""

    async def answer(self, chunks: AsyncIterable[Any]) -> AsyncGenerator[Any]:
        """Her streamed answer, with nothing in it when it's QUIET, and without the "Lena:" a model reading a script
        may start with. Only what could still become one of those is held back, so she starts speaking as soon as ever.
        """
        held = ""  # her answer so far, while it isn't clear yet
        clear = quiet = False
        async for chunk in chunks:
            if not chunk.choices:
                yield chunk
                continue
            delta = chunk.choices[0].delta
            words = delta.content or ""
            if clear:
                if quiet and words:
                    delta.content = ""
            elif words or held:
                held += words
                over = bool(delta.tool_calls or chunk.choices[0].finish_reason)
                if (opening := _opening(held, over)) is not None:
                    clear = True
                    quiet, delta.content = opening
                elif words:
                    delta.content = ""
            yield chunk


def _opening(text: str, over: bool) -> tuple[bool, str] | None:
    """What her answer so far is: whether it's QUIET, and what can be said of it. None while that isn't clear yet, which
    it always is when the answer is [over].
    """
    words = text.lstrip()
    if words.startswith(HER_NAME):
        words = words[len(HER_NAME) :].lstrip()
    if words.lower().startswith(QUIET):
        return True, ""
    if not over and (QUIET.startswith(words.lower()) or HER_NAME.startswith(words)):
        return None
    return False, words
