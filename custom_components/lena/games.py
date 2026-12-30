"""Games with Lena, played by voice: a quiz, riddles, twenty questions (she thinks of something, or they do), a chain of
animals, and hide and seek.

A model on its own is a poor quizmaster: it forgets the score, asks the same thing twice, tells the answer too soon and
is sometimes sure of something wrong. So the game is kept here, and her model only does what it's good at. The questions
and answers come from games.yaml, the turns and the score are plain rules, and what's certain (the very answer, "skip",
"give us a hint") is decided by gamebook.py. Her model is asked, once each turn and without thinking first, whether
something less clear counts, and for what she says to it, as herself. When it doesn't answer in time, the game goes on
with plain words.

She starts one with play_game (llm_api.py). From then on what's said on that device goes to the game first (heard, which
conversation.py asks), so a turn takes one short request. What has nothing to do with the game ("turn the light on")
goes on to her as always, and the game waits. With another agent than Lena Talking, or when it's typed, it
doesn't come by here: there her agent passes on what was said with play_game (turn).

Players are whoever they say they are: with names, she says whose turn it is, and the turn decides who gets the point.
She never goes by voices for it, so a wrong guess about who's talking can't cost anybody a point. Somebody she knows the
age of gets questions for that age.

The Lena app shows the question and the score, and gives them longer to think (for_display, sent with each sync). When
nobody says anything the display goes back to what it showed; the game waits a while for its next answer, and she can
still go on with it afterwards. An emergency goes before any game, so "help" is never a word in one.

Hide and seek (Hiding) is the one game that's all over the house: she hides on another display (hiding.py), and what
belongs to it is heard on every one of them. Everything else said there goes on to her as always.
"""

import asyncio
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import json
import logging
import random
import re
from typing import TYPE_CHECKING, Any, ClassVar
import uuid

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import brain, gamebook as book, hiding, rooms
from .const import DOMAIN
from .displays import displays
from .stories import first_name

if TYPE_CHECKING:
    from .core import LenaCore  # core.py loads this module

_LOGGER = logging.getLogger(__name__)

QUIZ, RIDDLES, SHE_THINKS, THEY_THINK, CHAIN, HIDE = KINDS = (
    "quiz",
    "riddles",
    "twenty_questions",
    "guess_theirs",
    "animal_chain",
    "hide_and_seek",
)
FAMILY = "family"
LEVELS = (book.EASY, FAMILY, book.HARD)

MOST_PLAYERS = 8
USUAL_QUESTIONS = {QUIZ: 10, RIDDLES: 5}
MOST_QUESTIONS = 30
TRIES = 2  # at one question
TWENTY = 20
YOUNG = 9  # up to this age, questions are the easy ones
MISSES = 3  # in the animal chain, before it's over

WAITS_MINUTES = 5  # how long what's said on a device still goes to its game first
KEPT_MINUTES = 60  # how long she can go on with one after that
OVER_SECONDS = 60  # how long a display still shows how it ended
MODEL_SECONDS = 8  # how long her model gets for a turn
# Hide and seek: how often she looks whether everything's still fine where she hides, how long it may be otherwise before she
# hides somewhere else, how long after the last word she calls out a hint herself, to whom (somebody who used a display so
# lately is still there), and when she's won.
LOOK_SECONDS = 10
MOVE_SECONDS = 40
CALLS_SECONDS = 90
JUST_USED_SECONDS = 60
WON_MINUTES = 10
AGAIN_SECONDS = 2 * 60  # how long "yes" after a game of it starts the next
KEPT_ASKED = 400  # of what was asked lately, so it isn't asked again soon

# Nobody was talking to her: the app goes on listening without a word (Game.LISTENING_ON there).
LISTENING_ON = "…"

RIGHT = ("Yes!", "That's it.", "Right.", "Exactly.", "Correct.")
WRONG = ("Not quite.", "No, not that.", "Good try, but no.", "Nope.")
TAKE_YOUR_TIME = "Take your time."
FIRST_QUESTIONS = (
    "Is it alive?",
    "Could you find it inside a house?",
    "Is it bigger than a person?",
    "Can you hold it in your hand?",
    "Is it something you can eat?",
    "Is it an animal?",
    "Does it have legs?",
    "Is it made by people?",
    "Is it mostly one color?",
    "Can it move by itself?",
    "Would you find it outdoors?",
    "Does it make a sound?",
    "Is it soft?",
    "Do children like it?",
    "Is it used every day?",
    "Is it heavy?",
    "Does it have fur or feathers?",
    "Is it found near water?",
    "Does it use electricity?",
    "Is it round?",
)
NOT_THE_GAME = (
    "something_else: they want something from you that isn't about the game, like a light, a timer or the weather"
)
CHATTER = "not_an_answer: they're talking to each other, thinking aloud, or it's only noise"


class GameError(ValueError):
    """She can't play that here; the message says why, for her to pass on."""


class NowhereToHideError(GameError):
    """Hide and seek, with no display to hide on."""

    said = "I've got nowhere to hide. I need another display that's on, in another room."

    def __init__(self) -> None:
        """For her model, which may say it in its own way."""
        super().__init__(
            "You have nowhere to hide: that takes another Lena display that's on, in another room (at night no bedroom "
            "counts). Say so, and offer a quiz or riddles instead"
        )


@dataclass
class Player:
    """Somebody playing, or a team."""

    name: str
    level: str
    points: int = 0


@dataclass
class Verdict:
    """What her model made of something somebody said: what it is, and what she says to it."""

    what: str
    say: str = ""


def one_line(text: object, giving_away: Iterable[str] = ()) -> str:
    """What her model has her say, fit to go before the next question: at most two sentences and none of them a
    question of its own. Empty when it gives something away that it shouldn't.
    """
    words = " ".join(str(text or "").replace("*", "").replace('"', "").split())
    sentences: list[str] = []
    start = 0
    for at, letter in enumerate(words):
        if letter in ".!?…" and (at + 1 == len(words) or words[at + 1] == " "):
            sentences.append(words[start : at + 1].strip())
            start = at + 1
    if rest := words[start:].strip():
        sentences.append(f"{rest}.")
    said = " ".join([s for s in sentences if not s.endswith("?")][:2])
    return "" if len(said) > 220 or book.mentions(said, giving_away) else said


def read_answer(text: str | None, allowed: Iterable[str]) -> dict[str, Any] | None:
    """The JSON object in her model's answer, when it has one of the [allowed] things as "what"."""
    if not text or (start := text.find("{")) < 0:
        return None
    try:
        found, _ = json.JSONDecoder().raw_decode(text[start:])
    except ValueError:
        return None
    if isinstance(found, dict) and str(found.get("what") or "").strip().lower() in allowed:
        return {**found, "what": str(found["what"]).strip().lower()}
    return None


@dataclass
class Game:
    """One game on one device: what's the same in all of them."""

    games: Games
    device_id: str
    players: list[Player]  # none: whoever's there plays together
    level: str
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    question: str = ""  # what she's waiting for an answer to, as she says it
    turn: int = 0  # whose turn it is, among the players
    log: list[str] = field(default_factory=list)  # what the display shows of how it went, the latest last
    over: str = ""  # how it ended, once it has
    last: datetime = field(default_factory=dt_util.utcnow)  # when somebody last played
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)  # one turn at a time
    asker: str = ""  # the device this turn is played on, which in hide and seek can be any

    kind: ClassVar[str] = ""
    title: ClassVar[str] = ""
    patience: ClassVar[int] = 15  # seconds the display listens for somebody to begin
    helps: ClassVar[tuple[str, ...]] = ("Hint", "Skip")  # the buttons, which are also what one would say
    waits: ClassVar[int] = WAITS_MINUTES  # how long what's said goes to it, and its display shows it

    # ---- What each game does ----------------------------------------------------------------

    def begin(self) -> str:
        """Her first words, with the first question."""
        raise NotImplementedError

    async def answer(self, said: str, sure: bool) -> str | None:
        """What she says to something said in the game that isn't one of its words (gamebook.word_for). None when it has
        nothing to do with the game, which can't be when it's [sure] to be meant for it.
        """
        raise NotImplementedError

    async def hint(self) -> str:
        """Somebody would like a hint."""
        raise NotImplementedError

    async def skip(self) -> str:
        """They give up on this one."""
        raise NotImplementedError

    async def no_idea(self) -> str:
        """Somebody says they don't know."""
        return await self.hint()

    def where(self) -> str:
        """How far it is, for the display: "Question 3 of 10"."""
        raise NotImplementedError

    def standing(self) -> str:
        """How it stands, as she says it."""
        raise NotImplementedError

    def secret(self) -> str:
        """For her own context: what she mustn't say yet. Empty when there's nothing."""
        return ""

    # ---- What they share --------------------------------------------------------------------

    @property
    def rng(self) -> random.Random:
        """Chance."""
        return self.games.rng

    @property
    def whose(self) -> Player | None:
        """Whose turn it is, when there are players."""
        return self.players[self.turn % len(self.players)] if self.players else None

    @property
    def young(self) -> bool:
        """Whether whoever's turn it is is a young child."""
        return (self.whose.level if self.whose else self.level) == book.EASY

    def named(self, question: str) -> str:
        """A question for whoever's turn it is, with their name when there are more of them."""
        return f"{self.whose.name}: {question}" if self.whose and len(self.players) > 1 else question

    def line(self, *parts: str) -> str:
        """What she says, in one go."""
        return " ".join(part for part in parts if part)

    async def play(self, said: str, sure: bool) -> str | None:
        """One thing said in the game, and what she says to it ([answer])."""
        word = book.word_for(said)
        if word == "stop":
            return self.stop()
        if word == "repeat":
            return self.question
        if word == "score":
            return self.line(self.standing(), self.question)
        if word == "hint":
            return await self.hint()
        if word == "skip":
            return await self.skip()
        if word == "no idea":
            return await self.no_idea()
        return await self.answer(said, sure)

    def stop(self) -> str:
        """They've had enough."""
        self.over = "stopped"
        return self.end("stopped", "Okay, that's enough for now.", self.standing())

    def end(self, why: str, *said: str) -> str:
        """The game's over; returns her last words in it."""
        self.over = why
        self.question = ""
        return self.line(*said)

    def waiting(self) -> str:
        """Nobody was talking to her: a display goes on listening without a word, anything else needs something said."""
        if self.device_id in self.games.can:
            return LISTENING_ON
        return self.line(TAKE_YOUR_TIME, self.question)

    @property
    def playing(self) -> str:
        """What her model is told first: that it's in a game, with whom."""
        together = brain.joined([brain.outside(p.name) for p in self.players]) if self.players else "the family"
        children = " Young children are playing: easy words, and be kind when something's wrong." if self.young else ""
        return f"You're playing a game out loud with {together}: {self.title}.{children}"

    async def ask(self, situation: str, kinds: dict[str, str], say: str, sure: bool = True) -> Verdict | None:
        """Asks her model about something in the game. [kinds]: what it can be, with what each means. [say]: what she
        should say to it, "" for nothing. Not [sure]: it can also have nothing to do with the game. None when her model
        doesn't answer in time.
        """
        whats = {**kinds} if sure else {**kinds, "something_else": NOT_THE_GAME.split(": ", 1)[1]}
        prompt = "\n".join(
            [
                self.playing,
                situation,
                "Answer with one JSON object and nothing else: "
                + ('{"what": "…", "say": "…"}' if say else '{"what": "…"}'),
                "what is one of these:",
                *(f"- {what}: {means}" for what, means in whats.items()),
                *([f"say: {say}"] if say else []),
            ]
        )
        found = read_answer(await self.games.core.at_once(prompt, MODEL_SECONDS), whats)
        return Verdict(found["what"], str(found.get("say") or "")) if found else None

    def screen(self) -> dict[str, Any]:
        """What the display shows."""
        return {
            "id": self.id,
            "title": self.title,
            "question": self.question,
            "where": "" if self.over else self.where(),
            "turn": self.whose.name if self.whose and not self.over else "",
            "scores": self.scores(),
            "log": self.log[-4:],
            "patience": self.patience,
            "helps": [] if self.over else list(self.helps),
            "over": bool(self.over),
        }

    def scores(self) -> list[dict[str, Any]]:
        """Who has how many points; empty in a game without them."""
        return []


SAID = "Somebody just said this, and speech recognition may have misheard it: {said}."


@dataclass
class Quiz(Game):
    """Questions with an answer: a quiz, or riddles."""

    questions: list[book.Question] = field(default_factory=list)
    at: int = 0
    tries: int = 0
    hinted: bool = False
    points: int = 0  # when they play together

    kind: ClassVar[str] = QUIZ
    title: ClassVar[str] = "Quiz"
    one: ClassVar[str] = "question"

    @property
    def now(self) -> book.Question:
        """The one she's asking."""
        return self.questions[self.at]

    def begin(self) -> str:
        """What's coming, and the first one."""
        count = len(self.questions)
        turns = f"You take turns, and {self.players[0].name} goes first." if len(self.players) > 1 else ""
        return self.line(
            f"{count} {self.one}{'s' if count > 1 else ''}, two tries at each.",
            turns,
            "Say hint if you're stuck, or skip.",
            self._ask(),
        )

    def _ask(self) -> str:
        """Asks the one it's at."""
        self.tries = 0
        self.hinted = False
        self.question = self.named(self.now.text)
        return self.question

    def _clue(self) -> str:
        """The hint to this one."""
        self.hinted = True
        return self.now.hint or book.clue(self.now.answer)

    async def hint(self) -> str:
        """The hint, and the question again if it was given before."""
        again = self.hinted
        return self.line(self._clue(), self.question if again else "Any ideas?")

    async def no_idea(self) -> str:
        """A hint first; the second time, on to the next."""
        return await self.skip() if self.hinted else await self.hint()

    async def skip(self) -> str:
        """The answer, and the next one."""
        return self._next(f"It's {self.now.answer}." if not self.now.why else f"It's {self.now.answer}. {self.now.why}")

    async def answer(self, said: str, sure: bool) -> str | None:
        """Right or wrong, with a second try after the first."""
        question = self.now
        right = book.is_right(said, question.answers)
        last_try = self.tries + 1 >= TRIES or bool(question.why)
        verdict = await self._judge(said, question, right, last_try, sure)
        if not right:
            if verdict is None:
                return None if not sure else self.line("I didn't catch that.", self.question)
            if verdict.what == "something_else":
                return None
            if verdict.what == "not_an_answer" and not book.is_a_try(said):
                return self.waiting()
            right = verdict.what == "right"
        say = verdict.say if verdict else ""
        if right:
            if self.whose:
                self.whose.points += 1
            else:
                self.points += 1
            self.log.append(f"✓ {question.answer}")
            return self._next(one_line(say) or self.rng.choice(RIGHT), question.why)
        if not last_try:
            self.tries += 1
            wrong = one_line(say, question.answers) or self.rng.choice(WRONG)
            return self.line(wrong, "" if self.hinted else self._clue(), "One more try?")
        self.log.append(f"✗ {question.answer}")
        wrong = one_line(say) or self.rng.choice(WRONG)
        told = "" if not question.why and book.mentions(wrong, question.answers) else f"It's {question.answer}."
        return self._next(wrong, told, question.why)

    async def _judge(
        self, said: str, question: book.Question, right: bool, last_try: bool, sure: bool
    ) -> Verdict | None:
        """Whether it's the answer, unless that's certain ([right]), and what she says to it."""
        accepted = " or ".join(question.answers[:5])
        asked = (
            f"You asked{f' {self.whose.name}' if self.whose else ''}: {question.text} The answer is: {accepted}. "
            + SAID.format(said=brain.outside(said))
        )
        if right:
            return await self.ask(
                f"{asked} That's right.",
                {"right": "always"},
                "one short sentence in your own voice, glad for them. No question, and nothing about what comes next.",
            )
        after_wrong = (
            f"say what it was, {question.answer}, and nothing more about it"
            if last_try
            else "don't say the answer and don't hint at it: they get another try"
        )
        return await self.ask(
            asked,
            {
                "right": "it's the answer in other words, close enough, or it sounds like the answer misheard",
                "wrong": "it's a try at the question, and not the answer",
                "not_an_answer": CHATTER.split(": ", 1)[1],
            },
            f"one short sentence in your own voice. When it's right, be glad for them; when it's wrong, {after_wrong}. No "
            "question, and nothing about what comes next.",
            sure,
        )

    def _next(self, *said: str) -> str:
        """The next question after what she has [said], or how it ended."""
        self.at += 1
        self.turn += 1
        if self.at >= len(self.questions):
            self.over = "done"
            return self.end("done", *said, "That was the last one.", self.standing())
        rounds = len(self.players) > 1 and self.at % (2 * len(self.players)) == 0
        return self.line(*said, self.standing() if rounds else "", self._ask())

    def where(self) -> str:
        """Which question it is."""
        return f"{self.one.capitalize()} {self.at + 1} of {len(self.questions)}"

    def scores(self) -> list[dict[str, Any]]:
        """Each player's points, or everyone's together."""
        if self.players:
            return [{"name": p.name, "points": p.points} for p in self.players]
        return [{"name": "Together", "points": self.points}]

    def standing(self) -> str:
        """The score."""
        done = self.at
        if len(self.players) < 2:
            points = self.players[0].points if self.players else self.points
            if not done:
                return ""
            return f"That's {points} out of {done}." if points < done else f"That's all {done} of them right!"
        best = max(p.points for p in self.players)
        ahead = [p.name for p in self.players if p.points == best]
        each = ", ".join(f"{p.name} {p.points}" for p in self.players)
        if len(ahead) == len(self.players):
            return f"It's a tie, with {best} each." if best else "Nobody has a point."
        verb = "win" if self.over else "are ahead"
        return f"{each}. " + (
            f"{brain.joined(ahead)} {verb}." if len(ahead) > 1 else f"{ahead[0]} {'wins' if self.over else 'is ahead'}."
        )

    def secret(self) -> str:
        """The answer."""
        return self.now.answer


@dataclass
class Riddles(Quiz):
    """The same with riddles."""

    kind: ClassVar[str] = RIDDLES
    title: ClassVar[str] = "Riddles"
    one: ClassVar[str] = "riddle"
    patience: ClassVar[int] = 25


@dataclass
class SheThinks(Game):
    """Twenty questions: she's thinking of something, and they find out what."""

    thing: book.Thing | None = None
    asked: int = 0
    hints: int = 0

    kind: ClassVar[str] = SHE_THINKS
    title: ClassVar[str] = "Twenty questions"
    patience: ClassVar[int] = 25
    helps: ClassVar[tuple[str, ...]] = ("Hint", "I give up")

    @property
    def it(self) -> book.Thing:
        """What she's thinking of."""
        assert self.thing is not None
        return self.thing

    def begin(self) -> str:
        """That she's got something."""
        return self.line(
            "I'm thinking of something. You get twenty questions I can answer with yes or no, and you can guess any time.",
            self._first_clue() if self.level == book.EASY else "",
            self._ask("What's your first question?"),
        )

    def _first_clue(self) -> str:
        """What sort of thing it is, for young children."""
        return {
            "animals": "It's an animal.",
            "food": "It's something to eat.",
            "things at home": "You'd find it in a house.",
        }.get(self.it.kind, "You wouldn't find it inside a house.")

    def _ask(self, question: str = "") -> str:
        """Waits for the next question."""
        self.question = self.named(question or self.rng.choice(("What's next?", "Next question?", "What else?")))
        return self.question

    async def hint(self) -> str:
        """What sort of thing it is, then something about it, then how it starts."""
        self.hints += 1
        clue = book.clue(self.it.name)
        if self.hints == 1 and self.level != book.EASY:
            clue = self._first_clue()
        elif self.hints < 3:
            verdict = await self.ask(
                f"You're thinking of: {self.it.name}. They'd like a hint. They already know: "
                + ("; ".join(self.log[-20:]) or "nothing yet")
                + ".",
                {"hint": "always"},
                "a hint in one short sentence, true, something new that helps, without the word itself or a rhyme on it",
            )
            clue = one_line(verdict.say, self.it.names) if verdict and one_line(verdict.say, self.it.names) else clue
        return self.line(clue, self._ask())

    async def skip(self) -> str:
        """They give up."""
        return self.end("lost", f"It was {self._it()}.", "You'll get the next one.")

    async def no_idea(self) -> str:
        """Which isn't giving up yet."""
        return await self.hint()

    def _it(self) -> str:
        """What it was, in a sentence."""
        name = self.it.name
        if name[0].isupper():
            return f"the {name}"
        if name.endswith("s") or name in (
            "popcorn",
            "cheese",
            "honey",
            "garlic",
            "mustard",
            "spaghetti",
            "peanut butter",
            "ice cream",
            "pizza",
        ):
            return name
        return f"{'an' if name[0] in 'aeiou' else 'a'} {name}"

    async def answer(self, said: str, sure: bool) -> str | None:
        """Yes, no, or that they've got it."""
        if book.is_named(said, self.it.names):
            verdict: Verdict | None = await self.ask(
                f"You were thinking of: {self.it.name}. They guessed it after {self.asked + 1} questions.",
                {"right": "always"},
                "one short sentence in your own voice, glad for them",
            )
            return self._found(verdict.say if verdict else "")
        verdict = await self.ask(
            f"You're thinking of: {self.it.name} ({self.it.kind}). They ask yes-or-no questions to find out what it is. "
            + SAID.format(said=brain.outside(said))
            + " Answer it truthfully for an ordinary one.",
            {
                "yes": f"the true answer to their question about {self.it.name} is yes",
                "no": "the true answer is no, or they guessed something else",
                "sometimes": "it's true of some and not of others, or it depends",
                "guessed": f"they named the very thing: {', '.join(self.it.names)}",
                "not_yes_or_no": "it's a question about it that yes or no can't answer, like what color it is",
                "not_an_answer": CHATTER.split(": ", 1)[1],
            },
            "",
            sure,
        )
        if verdict is None:
            return None if not sure else self.line("I didn't catch that.", self.question)
        if verdict.what == "something_else":
            return None
        if verdict.what == "not_an_answer":
            return self.waiting()
        if verdict.what == "guessed":
            return self._found("")
        if verdict.what == "not_yes_or_no":
            return self.line("I can only say yes or no to that.", self._ask("Can you ask it another way?"))
        self.asked += 1
        self.turn += 1
        short = {"yes": "Yes.", "no": "No.", "sometimes": "Sometimes."}[verdict.what]
        self.log.append(f"{brain.outside(said).strip('«»').rstrip('?.')}? {short.rstrip('.')}")
        left = TWENTY - self.asked
        if left <= 0:
            return self.end(
                "lost", short, f"And that was number twenty. It was {self._it()}.", "I'd like to say it was close."
            )
        count = f"{left} left." if left in (15, 10, 5, 3, 2) else "Last one, so make it a guess." if left == 1 else ""
        return self.line(short, count, self._ask())

    def _found(self, say: str) -> str:
        """They've got it."""
        self.asked += 1
        count = f"{self.asked} questions" if self.asked > 1 else "one question"
        self.log.append(f"✓ {self.it.name}")
        who = f" for {self.whose.name}" if self.whose and len(self.players) > 1 else ""
        return self.end("won", f"Yes, it's {self._it()}!", one_line(say), f"That took {count}{who}.")

    def where(self) -> str:
        """How many are left."""
        left = TWENTY - self.asked
        return f"{left} question{'' if left == 1 else 's'} left"

    def standing(self) -> str:
        """The same, said."""
        if self.over:
            return f"It was {self._it()}."
        left = TWENTY - self.asked
        return f"You've got {left} question{'' if left == 1 else 's'} left."

    def stop(self) -> str:
        """She tells what it was."""
        return self.end("stopped", f"Okay, that's enough for now. It was {self._it()}, by the way.")

    def secret(self) -> str:
        """What it is."""
        return self.it.name


@dataclass
class TheyThink(Game):
    """Twenty questions the other way around: they think of something, and she finds out what."""

    asked: int = 0
    guess: bool = False  # what she asked last is a guess at the thing itself
    telling: bool = False  # she gave up, and they're telling her what it was
    before: list[tuple[str, str]] = field(default_factory=list)  # what she asked, and what it was

    kind: ClassVar[str] = THEY_THINK
    title: ClassVar[str] = "I guess yours"
    patience: ClassVar[int] = 20
    helps: ClassVar[tuple[str, ...]] = ("Yes", "No", "Sometimes")

    def begin(self) -> str:
        """That they should think of something."""
        self.question = "Have you got one?"
        return self.line(
            "Think of an animal, a food or a thing, and don't tell me. I get twenty questions, and you say yes, no or "
            "sometimes.",
            self.question,
        )

    async def play(self, said: str, sure: bool) -> str | None:
        """Their answers are short, and some of them mean something else in the other games ("I don't know")."""
        word = book.word_for(said)
        if word == "stop":
            return self.stop()
        if word == "score":
            return self.line(self.standing(), self.question)
        if word == "hint":
            return await self.hint()
        if not self.asked and not self.telling:
            if book.yes_or_no(said) == "no" or word == "no idea":
                return self.line(TAKE_YOUR_TIME, self.question)
            if word == "repeat" or book.is_ready(said) or sure:
                return await self._next("")
        elif word == "repeat":
            return self.question
        elif word == "skip" and not self.telling:
            return await self.skip()
        return await self.answer(said, sure)

    async def answer(self, said: str, sure: bool) -> str | None:
        """Yes, no or something like it, and what she asks after that."""
        if self.telling:
            return await self._told(said)
        what = book.yes_or_no(said) if self.asked else None
        if what is None:
            verdict = await self.ask(
                f"They're thinking of something and you're guessing. You asked them: {self.question} "
                + SAID.format(said=brain.outside(said)),
                {
                    "yes": "it means yes, or that they're ready",
                    "no": "it means no",
                    "sometimes": "it means sometimes, or it depends",
                    "unsure": "they don't know",
                    "not_an_answer": CHATTER.split(": ", 1)[1],
                },
                "",
                sure,
            )
            if verdict is None:
                return None if not sure else self.line("I didn't catch that.", self.question)
            if verdict.what == "something_else":
                return None
            if verdict.what == "not_an_answer":
                return self.waiting()
            what = verdict.what
        if not self.asked:
            return await self._next("") if what == "yes" else self.line(TAKE_YOUR_TIME, self.question)
        plain = self.before[-1][0]
        if self.guess and what == "yes":
            self.log.append(f"✓ {plain}")
            count = f"{self.asked} questions" if self.asked > 1 else "one question"
            return self.end("won", f"Ha! Got it, with {count}.", "Good one, though.")
        return await self._next(what)

    async def _next(self, answered: str) -> str:
        """Her next question, after what they [answered] to the last one."""
        before = list(self.before)
        if answered:
            before[-1] = (before[-1][0], answered)
        if self.asked >= TWENTY:
            self.before = before
            self.telling = True
            self.question = "What was it?"
            return self.line("That was my twentieth, so you win. I give up.", self.question)
        question, guess = await self._think(before)
        # Only now, so a turn that was dropped while she was thinking never happened.
        if answered:
            self.log.append(f"{before[-1][0].rstrip('?')}? {answered.capitalize()}")
        self.asked += 1
        self.guess = guess
        self.before = [*before, (question, "")]
        self.question = question
        return question

    async def _think(self, before: list[tuple[str, str]]) -> tuple[str, bool]:
        """What to ask next, and whether it's a guess at the thing. One of hers in reserve when her model has nothing,
        or only something she asked already.
        """
        asked = {book.plain(question) for question, _ in before}
        if before:
            known = "\n".join(f"- {question} {answer}" for question, answer in before)
            text = await self.games.core.at_once(
                f"{self.playing}\nThey're thinking of an animal, a food or a thing, and you find out what with yes-or-no "
                f"questions. You know this much:\n{known}\nYou have {TWENTY - self.asked} left. Write only your next "
                "question on one line, in one of these two forms:\n"
                "ASK: a short question about one thing, that about half of what still fits would say yes to\n"
                "GUESS: Is it a violin?\n"
                "Guess, naming the thing itself, as soon as one thing is likely, and always when you have 3 or fewer left. "
                "Never ask what you know already.",
                MODEL_SECONDS,
            )
            if (found := book.read_question(text)) and book.plain(found[0]) not in asked:
                return found
        return next(question for question in FIRST_QUESTIONS if book.plain(question) not in asked), False

    async def _told(self, said: str) -> str:
        """What it was: she gave up on it."""
        verdict = await self.ask(
            "You had twenty questions to guess what they were thinking of, and you didn't. You asked what it was. "
            + SAID.format(said=brain.outside(said)),
            {"told": "always"},
            "one short sentence in your own voice, a good loser with some humor. No question",
        )
        return self.end("lost", (one_line(verdict.say) if verdict else "") or "I'd never have got that. Well played.")

    async def hint(self) -> str:
        """There's none to give: it's theirs."""
        return self.line("I'm the one guessing.", self.question)

    async def skip(self) -> str:
        """They'd rather not answer this one."""
        return await self._next("unsure") if self.asked else self.question

    def where(self) -> str:
        """Which question it is."""
        return f"Question {self.asked} of {TWENTY}" if self.asked else "Think of something"

    def standing(self) -> str:
        """The same, said."""
        if self.over or not self.asked:
            return "You win that one." if self.asked else ""
        return f"I've asked {self.asked} of my twenty."


@dataclass
class Chain(Game):
    """Animals, each starting with the last letter of the one before, between them and her."""

    said: list[str] = field(default_factory=list)
    letter: str = ""
    misses: int = 0

    kind: ClassVar[str] = CHAIN
    title: ClassVar[str] = "Animal chain"
    patience: ClassVar[int] = 25

    def begin(self) -> str:
        """The rules and the first animal."""
        easy = sorted(self.games.bank.easy_animals)
        first = self.rng.choice([a for a in easy if (after := self._after(a)) and len(self._left(after, [a])) > 3])
        self.said = [first]
        return self.line(
            "We take turns naming an animal that starts with the last letter of the one before, and nothing twice. "
            f"I'll start: {first}.",
            self._ask(),
        )

    def _after(self, animal: str) -> str | None:
        """The letter that follows."""
        return self.games.animals.letter_after(animal, self.said)

    def _left(self, letter: str, used: list[str]) -> list[str]:
        """What could be said, among what's easy when it has to be."""
        left = self.games.animals.left(letter, used)
        return [a for a in left if a in self.games.bank.easy_animals] if self.level == book.EASY else left

    def _ask(self) -> str:
        """Asks for the next one."""
        self.letter = self._after(self.said[-1]) or ""
        self.question = self.named(f"An animal that starts with {self.letter.upper()}?")
        return self.question

    def _skipped_letter(self, animal: str, letter: str) -> str:
        """Why it isn't the last letter, when it isn't."""
        last = [c for c in animal.lower() if c.isalpha()][-1]
        return "" if last == letter else f"Nothing much starts with {last.upper()}, so it's {letter.upper()}."

    async def answer(self, said: str, sure: bool) -> str | None:
        """An animal that fits, hopefully."""
        animal = self.games.animals.known(said)
        if animal is None:
            verdict = await self.ask(
                f"Everyone names an animal in turn, and the next one has to start with the letter {self.letter.upper()}. "
                + SAID.format(said=brain.outside(said)),
                {
                    "animal": "they named a real animal, or it sounds like one starting with that letter, misheard",
                    "not_an_animal": "they named something that isn't an animal",
                    "not_an_answer": CHATTER.split(": ", 1)[1],
                },
                "when it's an animal, only its name, one of them and in small letters; else nothing",
                sure,
            )
            if verdict is None:
                return None if not sure else self.line("I didn't catch that.", self.question)
            if verdict.what == "something_else":
                return None
            if verdict.what == "not_an_answer":
                return self.waiting()
            animal = book.without_article(verdict.say) if verdict.what == "animal" else None
            if not animal or len(animal) > 40:
                return self._missed("I don't think that's an animal.")
            animal = self.games.animals.known(animal) or animal
        if animal in self.said:
            return self._missed(f"We've had {animal} already.")
        if animal[0] != self.letter:
            return self._missed(f"{animal.capitalize()} starts with {animal[0].upper()}.")
        return self._goes_on(animal)

    def _missed(self, why: str) -> str:
        """One that doesn't count, and after a few of those it's over."""
        self.misses += 1
        if self.misses >= MISSES:
            return self._ends("lost", why, "That's three misses, so the chain stops here.")
        return self.line(why, self.question)

    def _goes_on(self, animal: str) -> str:
        """Theirs counts, and here's hers."""
        self.said.append(animal)
        self.misses = 0
        self.log.append(animal)
        letter = self._after(animal)
        hers = self.games.animals.answer(letter, self.said, self.level == book.EASY, self.rng) if letter else None
        if letter is None or hers is None:
            why = (
                f"An animal with {letter.upper()}… no. I've got nothing."
                if letter
                else "And nothing's left after that."
            )
            return self._ends("won", f"{animal.capitalize()}!", why, "You beat me.")
        aside = self._skipped_letter(animal, letter)
        self.said.append(hers)
        self.log.append(hers)
        self.turn += 1
        if self._after(hers) is None:
            return self._ends(
                "done", f"{animal.capitalize()}. {hers.capitalize()}.", "And there's nothing left after that."
            )
        question = self._ask()
        return self.line(
            f"{animal.capitalize()}, good.",
            aside,
            f"{hers.capitalize()}.",
            self._skipped_letter(hers, self.letter),
            question,
        )

    def _ends(self, why: str, *said: str) -> str:
        """How long the chain got, and whether that's the longest yet."""
        long, best = len(self.said), self.games.best_chain
        record = ""
        if long > best:
            self.games.best_chain = long
            record = f"That's your longest yet; it was {best}." if best else ""
        return self.end(why, *said, f"{long} animals.", record)

    def stop(self) -> str:
        """The chain as it is."""
        return self._ends("stopped", "Okay, that's enough for now.")

    async def hint(self) -> str:
        """How one of them starts."""
        left = self._left(self.letter, self.said) or self.games.animals.left(self.letter, self.said)
        animal = self.rng.choice(left)
        return self.line(
            f"There's one that starts with {animal[:2].upper()}, with {len(animal)} letters.", self.question
        )

    async def skip(self) -> str:
        """She names one for them, which costs a miss."""
        self.misses += 1
        if self.misses >= MISSES:
            return self._ends("lost", "That's three misses, so the chain stops here.")
        misses = self.misses
        left = self._left(self.letter, self.said) or self.games.animals.left(self.letter, self.said)
        said = self._goes_on(self.rng.choice(left))
        self.misses = misses
        return self.line("I'll do that one for you.", said)

    def where(self) -> str:
        """How long it is."""
        return f"{len(self.said)} animal{'' if len(self.said) == 1 else 's'}"

    def standing(self) -> str:
        """The same, said."""
        best = self.games.best_chain
        return f"The chain has {self.where()}." + (f" Your longest was {best}." if best else "")


def spoken_minutes(time: timedelta) -> str:
    """How long something took, as she says it."""
    minutes = round(time.total_seconds() / 60)
    return "less than a minute" if minutes < 1 else "one minute" if minutes == 1 else f"{minutes} minutes"


@dataclass
class Hiding(Game):
    """Hide and seek: she's on one of the displays in the house, and they go and look for her.

    Nothing here needs her model, apart from telling talk among themselves from something they want from her on the
    display they began on. She never tells it where she is, so it can't give that away.
    """

    spot: hiding.Spot = field(kw_only=True)
    among: list[hiding.Spot] = field(default_factory=list)  # where she could have hidden
    told: list[str] = field(default_factory=list)  # what the hints were about, where she is now
    hints: int = 0
    since: datetime = field(default_factory=dt_util.utcnow)
    called: datetime = field(default_factory=dt_util.utcnow)  # when she last called out a hint
    away: datetime | None = None  # since when she can't be found where she is
    moved: bool = False  # and has hidden somewhere else, which they don't know yet

    kind: ClassVar[str] = HIDE
    title: ClassVar[str] = "Hide and seek"
    patience: ClassVar[int] = 5  # they're off to look for her
    helps: ClassVar[tuple[str, ...]] = ("Hint", "I give up")
    waits: ClassVar[int] = WON_MINUTES

    @property
    def core(self) -> LenaCore:
        """Hers."""
        return self.games.core

    @property
    def room(self) -> str:
        """The room she's in, as she says it."""
        name = self.core.area_of(self.spot.device_id)[1] or "house"
        return name if re.match(r"(?:the|my|our|\w+['’]s)\s", name, re.IGNORECASE) else f"the {name}"

    def begin(self) -> str:
        """What to do. She's off to look for a spot before she has said it, and has one before they've counted."""
        self.question = "Where am I?"
        # Not going by where she is, or it would be the first hint.
        how = "touch me or say" if any(spot.seen and not spot.tv for spot in self.among) else "say"
        return self.line(
            "Close your eyes and count to twenty. No peeking!",
            f"When you've found me, {how} found you, right there in the room.",
            "If you're stuck, ask any display for a hint.",
            self.question,
        )

    def _here(self, *said: str) -> str:
        """Her words, with the question after them where the game's on the screen: anywhere else it would have the display
        listen to a room full of children.
        """
        moved, self.moved = "I had to move, so forget the old hints." if self.moved else "", False
        return self.line(moved, *said, self.question if self.asker == self.device_id else "")

    async def play(self, said: str, sure: bool) -> str | None:
        """What's said on any display. On the one they began on, that's also the words every game knows."""
        word = book.seeking(said)
        if word is None and self.asker == self.device_id and book.is_counting(said):
            return self.waiting()
        if word is None and (sure or self.asker == self.device_id):
            word = book.word_for(said)
        if word is None and (book.asked_for(said) or ("",))[0] == HIDE:
            return self._here("I'm hiding already. Come and find me!")
        if word == "found":
            return self._found_here()
        if word in ("hint", "no idea"):
            return await self.hint()
        if word in ("give up", "skip"):
            return await self.skip()
        if word == "stop":
            return self.stop()
        if word in ("repeat", "score"):
            return self._here(self.standing())
        if place := hiding.named(self.core, said):
            return self._guessed(place)
        return await self.answer(said, sure)

    async def answer(self, said: str, sure: bool) -> str | None:
        """Something else. Where they began, the microphone is still open while they count and run off."""
        if sure:
            return self._here("I'm not telling. You'll have to come and look.")
        if self.asker != self.device_id:
            return None
        verdict = await self.ask(
            "It's hide and seek: you're hiding somewhere in the house, and they're looking for you. "
            + SAID.format(said=brain.outside(said)),
            {
                "about_you": "they're asking you something about where you are",
                "not_an_answer": CHATTER.split(": ", 1)[1],
            },
            "",
            sure,
        )
        if verdict is None or verdict.what == "something_else":
            return None
        return self._here("I'm not telling.") if verdict.what == "about_you" else self.waiting()

    def _found_here(self) -> str:
        """Somebody says that they've found her, on the display they're at."""
        area_id, _ = self.core.area_of(self.asker)
        if area_id == self.spot.area_id:
            return self.found()
        if area_id is None:
            return self.line("Have you? Which room am I in, then?")
        return self._here("Nope, I'm not in here.", self._warmth())

    def _guessed(self, place: tuple[str, bool]) -> str:
        """Somebody names a room or a floor. The right room finds her only from a device that's in no room, or when nobody
        can tell her where she is; otherwise they have to come and look.
        """
        if not hiding.is_there(self.core, self.spot, place):
            return self._here("No, not there.")
        if not place[1]:
            return self._here("Yes, I am. But where?")
        area_id, _ = self.core.area_of(self.asker)
        if area_id in (None, self.spot.area_id) or self.spot.tv:
            return self.found()
        return self._here("Maybe. You'd better come and look.")

    def found(self) -> str:
        """They've got her."""
        hints = {0: "without a single hint", 1: "with one hint"}.get(self.hints, f"with {self.hints} hints")
        self.log.append(f"✓ {self.room[0].upper()}{self.room[1:]}")
        cheer = self.rng.choice(
            ("You found me!", "Aah, you got me!", "Found! Well done!", "Oh no, there you are! You win!")
        )
        took = spoken_minutes(dt_util.utcnow() - self.since)
        return self._out("won", cheer, f"That took {took}, {hints}.", "Want to go again?")

    def _out(self, why: str, *said: str) -> str:
        """She comes out. When she asks for another round, the answer comes from the device she asked on."""
        self.core.whereabouts.come_out()
        self.games.hid_last = self.spot.area_id
        self.games.again = (self.asker, dt_util.utcnow()) if said[-1].endswith("again?") else None
        return self.end(why, *said)

    def _warmth(self) -> str:
        """How close whoever's asking is."""
        return hiding.warmth(self.core, self.spot, self.asker)

    async def hint(self) -> str:
        """How close they are, and something that's true about where she is."""
        close = self._warmth()
        if self.core.area_of(self.asker)[0] == self.spot.area_id:
            return self._here(close, "Have a good look around.")
        return self._here(close, self._next_hint())

    def _next_hint(self) -> str:
        """The next one."""
        about, hint = hiding.next_hint(self.core, self.spot, self.among, self.told, self.rng)
        self.told.append(about)
        self.hints += 1
        self.called = dt_util.utcnow()
        return hint

    async def skip(self) -> str:
        """They give up."""
        return self._out(
            "lost",
            f"I was in {self.room} the whole time!" if not self.hints else f"I was in {self.room}!",
            "I win this one. Want to go again?",
        )

    def stop(self) -> str:
        """They've had enough."""
        return self._out("stopped", f"Okay, I'm coming out. I was in {self.room}.")

    def drop(self) -> None:
        """Something else goes on, so it's over without a word."""
        if not self.over:
            self._out("stopped", "")

    def where(self) -> str:
        """How many hints there were."""
        return f"{self.hints} hint{'' if self.hints == 1 else 's'} so far" if self.hints else "Hiding"

    def standing(self) -> str:
        """The same, said."""
        if self.over:
            return ""
        return f"I've been hiding for {spoken_minutes(dt_util.utcnow() - self.since)}."

    # ---- What she does by herself -----------------------------------------------------------

    @callback
    def look(self) -> None:
        """Whether she can stay where she is, whether she's won, and whether it's time to call out a hint."""
        if self.over or self.games.hiding is not self:
            return
        self.core.hub.later(LOOK_SECONDS, self.look)
        now = dt_util.utcnow()
        if hiding.can_stay(self.core, self.spot):
            self.away = None
        elif self.away is None:
            self.away = now
        elif now - self.away > timedelta(seconds=MOVE_SECONDS) and not self._move():
            self._call_out(self._out("stopped", f"I can't hide in {self.room} any more, so I've come out."))
            return
        if now - self.last > timedelta(minutes=WON_MINUTES):
            self._call_out(self._out("lost", f"I win! I was in {self.room}."))
            return
        waited = now - max(self.last, self.called) > timedelta(seconds=CALLS_SECONDS) and not self.lock.locked()
        if waited and "letter" not in self.told and (device_id := self._seeker()):
            self.asker = device_id
            self._say_on(device_id, self._here(self._warmth(), self._next_hint()))

    def _move(self) -> bool:
        """Hides somewhere else, because her display is off or shows something else. False when there's nowhere."""
        others = [s for s in hiding.spots(self.core, self.device_id) if s.area_id != self.spot.area_id]
        if not others:
            return False
        self.among = others
        self.spot = hiding.pick(others, self.spot.area_id, self.rng)
        self.told.clear()
        self.away = None
        self.moved = True
        self.core.whereabouts.hide(self.spot.device_id)
        return True

    def _call_out(self, said: str) -> None:
        """Says something where they're looking for her, if she knows where that is."""
        if device_id := self._seeker():
            self._say_on(device_id, said)

    def _say_on(self, device_id: str, said: str) -> None:
        """Says something on a display that nobody's asked."""
        self.core.hub.send(self.games.device(device_id), "announce", {"message": said, "listen": False, "chime": False})

    def _seeker(self) -> str | None:
        """A display to call out on: the one used last in a room where someone is right now, other than hers. She never
        talks to an empty room, a sleeping one or a pet, nor into a film, a call or a conversation.
        """
        core, now = self.core, dt_util.utcnow().timestamp()
        if core.presence.get("do_not_disturb"):
            return None
        fit: list[tuple[float, str]] = []
        for device in displays(core.hass, core.entry.entry_id):
            used = core.hub.reported[device.id].used if device.id in core.hub.reported else 0.0
            if (
                device.area_id in (None, self.spot.area_id)
                or not core.hub.shared(device.id)
                or not rooms.is_on(core, device)
            ):
                continue
            if core.quiet(device.id) or core.around.watching(device.id) or core.briefings.occupied(core, device):
                continue
            someone = core.seeing.someone_in(device.area_id)
            sure = someone and not core.briefings.looks_first(core, device)  # else it may be the pet
            if sure or (someone is not False and now - used < JUST_USED_SECONDS):
                fit.append((used, device.id))
        return max(fit)[1] if fit else None


class Games:
    """The games being played, and what's kept of them: what was asked lately and the longest chain."""

    def __init__(self, hass: HomeAssistant, core: LenaCore) -> None:
        """Loaded by async_start."""
        self.hass = hass
        self.core = core
        self.rng = random.Random()
        self.bank: book.Bank
        self.animals: book.Animals
        self.asked: list[str] = []  # what was asked lately, the latest last
        self.best_chain = 0
        self.can: set[str] = set()  # the devices whose app shows a game
        self.playing: dict[str, Game] = {}  # by the device it's played on; "" for no device
        self.hid_last: str | None = None  # the room she hid in last
        self.again: tuple[str, datetime] | None = None  # where she asked whether they'd like to go again, and when
        self._store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.games")

    async def async_start(self) -> None:
        """Loads the questions, and what was asked before."""
        self.bank = await self.hass.async_add_executor_job(book.load_bank)
        self.animals = book.Animals(self.bank)
        saved = await self._store.async_load() or {}
        self.asked = list(saved.get("asked") or [])
        self.best_chain = int(saved.get("best_chain") or 0)

    async def async_stop(self) -> None:
        """Lena is unloading: a game doesn't outlast that, what was asked does."""
        if found := self.hiding:
            found.drop()
        await self._store.async_save(self._data())

    def _data(self) -> dict[str, Any]:
        """What's kept between restarts."""
        return {"asked": self.asked[-KEPT_ASKED:], "best_chain": self.best_chain}

    @callback
    def report(self, device_id: str, can: object) -> None:
        """Whether a device's app shows a game, as it says when it registers and syncs."""
        if can is True:
            self.can.add(device_id)
        else:
            self.can.discard(device_id)

    # ---- Starting ----------------------------------------------------------------------------

    def _players(self, names: list[str], level: str | None) -> list[Player]:
        """Who's playing, with questions for their age when she knows it and nobody asked for a level."""
        household = self.core.names()
        players: dict[str, Player] = {}
        for name in names[:MOST_PLAYERS]:
            known = brain.match_name(name, household)
            said = " ".join((first_name(known) if known else name).replace(":", " ").split())[:40]
            if not said:
                continue
            if known is not None and known not in self.core.household:
                said = said.split()[0]  # "Alex" for a person called "Alex Smith"
            age = self.core.stories.age_of(said, known)
            fits = FAMILY if age is None or age > YOUNG else book.EASY
            players.setdefault(said.lower(), Player(said, level or fits))
        return list(players.values())

    def pick[T](self, choices: list[T], text: dict[int, str]) -> T:
        """One of [choices] at random that wasn't asked lately ([text]: what each is remembered as, by its place). When
        all of them were, they start again.
        """
        fresh = [n for n in range(len(choices)) if text[n] not in self.asked]
        if not fresh:
            these = set(text.values())
            self.asked = [asked for asked in self.asked if asked not in these]
            fresh = list(range(len(choices)))
        chosen = self.rng.choice(fresh)
        self.asked.append(text[chosen])
        return choices[chosen]

    def _question(self, riddles: bool, level: str, topic: str | None, number: int) -> book.Question:
        """The question for somebody at this [level]; for the whole family, an easy one in between."""
        wanted = (book.EASY if number % 3 == 0 else book.MEDIUM) if level == FAMILY else level
        every = self.bank.riddles if riddles else self.bank.quiz
        choices = [q for q in every if q.level == wanted and (topic is None or q.topic == topic)]
        return self.pick(choices, {n: q.text for n, q in enumerate(choices)})

    def _topic(self, about: str | None) -> str | None:
        """The topic of a quiz about something, None for a bit of everything. Raises GameError, naming what she has, when
        there's nothing about it.
        """
        said = book.plain(about or "")
        if not said or said in ("anything", "everything", "general", "general knowledge", "mixed", "trivia"):
            return None
        for topic in self.bank.topics:
            words = [word.removesuffix("s") for word in topic.split() if word not in ("and", "the", "around", "body")]
            if any(word in said for word in words):
                return topic
        for others, topic in TOPICS_TOO.items():
            if topic in self.bank.topics and any(word in said.split() for word in others.split()):
                return topic
        raise GameError(
            "You have no questions about that, and don't make any up. A quiz can be about: "
            + ", ".join(self.bank.topics)
            + ", or a bit of everything. Ask which they'd like"
        )

    def start(
        self,
        kind: str,
        device_id: str | None,
        players: list[str] | None = None,
        level: str | None = None,
        about: str | None = None,
        how_many: int | None = None,
    ) -> str:
        """Starts a game there instead of the one that's on, and returns her first words in it. Raises GameError."""
        device_id = device_id or ""
        spots = hiding.spots(self.core, device_id) if kind == HIDE else []
        if kind == HIDE and not spots:
            raise NowhereToHideError
        before = self.hiding
        if before and (kind == HIDE or before.device_id == device_id):
            before.drop()
        self.again = None
        them = self._players(players or [], level)
        easiest = level or (book.EASY if them and all(p.level == book.EASY for p in them) else FAMILY)
        game: Game
        if kind in (QUIZ, RIDDLES):
            topic = self._topic(about) if kind == QUIZ else None
            count = min(MOST_QUESTIONS, max(1, how_many or USUAL_QUESTIONS[kind]))
            if len(them) > 1:  # everyone gets as many
                count = max(1, round(count / len(them))) * len(them)
            made = Quiz if kind == QUIZ else Riddles
            levels = [them[n % len(them)].level if them else easiest for n in range(count)]
            questions = [self._question(kind == RIDDLES, level, topic, n) for n, level in enumerate(levels)]
            game = made(self, device_id, them, easiest, questions=questions)
        elif kind == SHE_THINKS:
            wanted = {book.EASY: (book.EASY,), FAMILY: (book.EASY, book.MEDIUM), book.HARD: (book.MEDIUM, book.HARD)}[
                easiest
            ]
            things = [t for t in self.bank.things if t.level in wanted]
            game = SheThinks(
                self, device_id, them, easiest, thing=self.pick(things, {n: t.name for n, t in enumerate(things)})
            )
        elif kind == THEY_THINK:
            game = TheyThink(self, device_id, them, easiest)
        elif kind == HIDE:
            spot = hiding.pick(spots, self.hid_last, self.rng)
            game = Hiding(self, device_id, them, easiest, spot=spot, among=spots)
            self.core.whereabouts.hide(spot.device_id, [spot.device_id for spot in spots])
            self.hass.loop.call_soon(game.look)
        else:
            game = Chain(self, device_id, them, easiest)
        self.playing[device_id] = game
        self.core.chatting.over(device_id)
        self._store.async_delay_save(self._data, 2)
        return game.begin()

    # ---- Playing -----------------------------------------------------------------------------

    @callback
    def game_on(self, device_id: str | None, minutes: float | None = None) -> Game | None:
        """The game on a device that somebody played in the last [minutes], or for as long as such a game waits."""
        game = self.playing.get(device_id or "")
        if game is None or game.over or dt_util.utcnow() - game.last > timedelta(minutes=minutes or game.waits):
            return None
        return game

    @property
    def hiding(self) -> Hiding | None:
        """The hide and seek that's on, wherever it began. An emergency ends it."""
        for game in self.playing.values():
            if isinstance(game, Hiding) and not game.over:
                if not self.core.emergency.holding:
                    return game
                game.drop()
        return None

    def device(self, device_id: str) -> list[dr.BaseDeviceEntry]:
        """A display by its device, to send something to."""
        return [d for d in displays(self.hass, self.core.entry.entry_id) if d.id == device_id]

    @callback
    def touched(self, device_id: str) -> bool:
        """Somebody touched her on a display: when she's hiding there, they've found her, and she says so."""
        game = self.hiding
        if game is None or game.spot.device_id != device_id:
            return False
        game.asker = device_id
        said = game.found()
        game.last = dt_util.utcnow()
        self.core.hub.send(self.device(device_id), "announce", {"message": said, "listen": True, "chime": False})
        return True

    def _once_more(self, said: str, device_id: str | None) -> bool:
        """Whether that's a yes to another round of hide and seek, where she just asked."""
        if self.again is None or self.again[0] != (device_id or ""):
            return False
        return dt_util.utcnow() - self.again[1] < timedelta(seconds=AGAIN_SECONDS) and book.once_more(said)

    async def heard(self, said: str, device_id: str | None) -> str | None:
        """What she says to something said on a device with a game on. None when there's none, or when it has nothing to
        do with the game: then it's an ordinary thing to say to her. In the middle of a story, what's said is for that.
        Asking for a game starts it right here, when that's all they say: her model may play one by itself instead of
        calling play_game, and then there's no score, no screen and nobody to check the answers.
        """
        if self.core.stories.telling_on(device_id):
            return None
        game = self.game_on(device_id) or self.hiding
        asked = (HIDE, None) if game is None and self._once_more(said, device_id) else book.asked_for(said)
        if asked and (game is None or game.kind != asked[0]):
            try:
                return self.start(asked[0], device_id, about=asked[1])
            except NowhereToHideError as error:
                return error.said
            except GameError:
                pass  # a quiz about something she has no questions on: her model says so
        return await self._turn(game, said, device_id, sure=False) if game else None

    async def turn(self, said: str, device_id: str | None) -> str:
        """The same for something her model says belongs to the game, also a game that was left a while ago. Raises
        GameError when there's none.
        """
        game = self.game_on(device_id, KEPT_MINUTES) or self.hiding
        if game is None:
            raise GameError("There's no game going on here. Start one if they'd like to play")
        return await self._turn(game, said, device_id, sure=True) or game.question

    async def _turn(self, game: Game, said: str, device_id: str | None, sure: bool) -> str | None:
        """One turn. The time counts from when it's answered."""
        async with game.lock:
            if game.over:
                return None
            game.asker = device_id or ""
            answer = await game.play(said, sure)
            if answer is not None or game.kind != HIDE:  # a light switched on somewhere is no sign of anyone looking
                game.last = dt_util.utcnow()
        self._store.async_delay_save(self._data, 2)
        return answer

    def stop(self, device_id: str | None) -> str:
        """Ends the game on a device; returns her last words in it. Raises GameError when there's none."""
        game = self.game_on(device_id, KEPT_MINUTES) or self.hiding
        if game is None:
            raise GameError("There's no game going on here")
        self._store.async_delay_save(self._data, 2)
        game.last = dt_util.utcnow()
        return game.stop()

    # ---- What she and the display know of it ---------------------------------------------------

    def context(self, device_id: str | None) -> str | None:
        """For her context: the game that's on here, when somebody says something else in the middle of it, or when her
        agent has to pass on what's said in it.
        """
        game = self.game_on(device_id, KEPT_MINUTES) or self.hiding
        if game is None:
            return None
        if game.kind == HIDE:
            return (
                "## The game you're playing\nYou're playing hide and seek with them: you're hiding on one of the displays in "
                "the house, and they're looking for you. You don't know which one yourself, so never say or guess where you "
                "are. When what they say belongs to the game (they've found you, they ask where you are, name a room, want a "
                "hint or give up), call play_game with action turn and exactly what they said. When it's something else, do "
                "that or answer it as always, and don't bring the game up."
            )
        secret = (
            f" The answer is {game.secret()}: that's a secret, so never say it or hint at it." if game.secret() else ""
        )
        return (
            f"## The game you're playing\nYou're in the middle of a game with them here: {game.title}. You just said: "
            f"{game.question}{secret} When what they say belongs to the game (an answer, a guess, hint, skip, go on), call "
            "play_game with action turn and exactly what they said, and never judge it, keep score or ask the next "
            "question yourself. When it's something else, do that or answer it in a sentence, and leave the game where it "
            "is: the display still shows it."
        )

    @callback
    def for_display(self, device_id: str) -> dict[str, Any] | None:
        """What a display shows of its game, and for a moment how it ended; None without one."""
        game = self.playing.get(device_id)
        if game is None:
            return None
        ago = dt_util.utcnow() - game.last
        if ago > (timedelta(seconds=OVER_SECONDS) if game.over else timedelta(minutes=game.waits)):
            return None
        return game.screen()


# Other words for what a quiz can be about.
TOPICS_TOO = {
    "geography country countries capital capitals cities flags travel": "around the world",
    "planet planets star stars astronomy weather plants": "nature and space",
    "cooking eating fruit vegetables": "food",
    "biology chemistry physics human": "science and the body",
    "film films book books disney cartoon cartoons fairy tales tale movies movie": "stories and movies",
    "invention past": "history and inventions",
    "song songs football soccer olympics sport": "music and sports",
    "math maths language spelling": "numbers and words",
    "dogs cats birds dinosaurs pets zoo": "animals",
}
