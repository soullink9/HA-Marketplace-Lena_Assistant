"""Her stories, the part on paper: what she's asked to write, for whom, and what comes back.

stories.py tells them. Here is what makes one good: it's written as a plan and then a chapter at a time, so there's an
end she's working towards from the first line and the next chapter is there before this one is told. What suits the
listener goes by their age, and an age she doesn't know means a story anyone can hear. Who she is stays the same in all
of them (character.md is in front of every prompt): the storyteller has her humor, only gentler with a small child.

Nothing in here needs Home Assistant running.
"""

from dataclasses import dataclass, field
from datetime import date
import random
import re

from . import brain, feeling

WORDS_A_MINUTE = 120  # told unhurriedly, pauses and all
CHAPTER_WORDS = 210
MOST_CHAPTERS = 8
PARAGRAPH_WORDS = 75  # a longer one is told in two goes, so she's never more than a breath from a pause
WRITTEN_PARAGRAPH = 28  # words the writer puts in one, talk and all
SMALL, SMALL_PARAGRAPH = 4, 14  # and in one for somebody this young
SHORT_PARAGRAPH = 10  # a shorter one goes with the next
SO_FAR_WORDS = 130
KEPT_TITLE = 80
KEPT_CAST = 600
KEPT_SO_FAR = 1200
KEPT_BEAT = 400

_NUMBERS = {
    word: number
    for number, word in enumerate(
        [
            "one",
            "two",
            "three",
            "four",
            "five",
            "six",
            "seven",
            "eight",
            "nine",
            "ten",
            "eleven",
            "twelve",
            "thirteen",
            "fourteen",
            "fifteen",
            "sixteen",
            "seventeen",
        ],
        start=1,
    )
}
_AGE = rf"(\d{{1,2}}|{'|'.join(_NUMBERS)})"
# "Mia is 6", "turned six", "a 6-year-old", "aged 6"; not "is 6 feet tall" or "practice is 6 pm".
_AGES = (
    re.compile(rf"\b{_AGE}[- ]years?[- ]old\b", re.IGNORECASE),
    re.compile(rf"\bage[ds]?:?\s+{_AGE}\b", re.IGNORECASE),
    re.compile(
        rf"(?:\b(?:is|turned|turns|turning|is now)|['’]s(?: now)?)\s+{_AGE}"
        r"(?=\s*(?:$|[.,;!)]|now\b|today\b|and\b|years?\b))",
        re.IGNORECASE,
    ),
)
_BORN = re.compile(r"\bborn\b[^.;]*?\b((?:19|20)\d\d)\b", re.IGNORECASE)
_IN_BRACKETS = re.compile(rf"\([^)]*?\b{_AGE}\b[^)]*\)", re.IGNORECASE)


def _number(text: str) -> int:
    """An age as a number, whether it's written "six" or "6"."""
    return _NUMBERS.get(text.lower()) or int(text)


def age_in(text: str, name: str, today: date, written: date | None = None) -> int | None:
    """The age a sentence gives [name] ("Mia is 6", "Mia was born in 2020"), as it would be [today] when it was
    [written] down a while ago. None when it doesn't say, or says it about something of theirs ("Mia's brother is 9").
    """
    whose = re.escape(name)
    if not re.search(rf"\b{whose}\b", text, re.IGNORECASE):
        return None
    if re.search(rf"\b{whose}['’]s\s+(?!(?:now\s+)?{_AGE}\b)", text, re.IGNORECASE):
        return None
    if born := _BORN.search(text):
        years = today.year - int(born[1])
        return years if 0 <= years < 120 else None
    for pattern in _AGES:
        if found := pattern.search(text):
            return _number(found[1]) + ((today - written).days // 365 if written and written < today else 0)
    return None


def age_beside_name(member: str) -> int | None:
    """The age written beside a name in Configure's household: "Mia (6)", "Mia (daughter, 6 years)"."""
    found = _IN_BRACKETS.search(member)
    return _number(found[1]) if found else None


@dataclass
class Listener:
    """Someone a story is for."""

    name: str
    age: int | None = None

    def words(self) -> str:
        """As the prompts say it: "Mia, who is 6"."""
        return f"{brain.outside(self.name)}, who is {self.age}" if self.age is not None else brain.outside(self.name)


def together(listeners: list[Listener], nobody: str) -> str:
    """All of them in words, or [nobody] when she can't tell who it's for."""
    return brain.joined([listener.words() for listener in listeners] or [nobody])


# What suits whom: up to which age, and what the writer is told.
_SMALL = (
    "Very short, simple sentences and words a small child knows. One small, everyday adventure with an animal or a "
    "toy in it, only two or three characters, and things that make a noise. A line that comes back again and again, so "
    "it can be said along. Nothing scary, nobody lost or left alone for long, nobody mean."
)
AGES = (
    (3, _SMALL),
    (
        6,
        "Simple sentences and a clear story: someone wants something, it goes wrong in a funny way, and they work it "
        "out. Silly details, animals and things that talk if you like, a line that comes back. A little suspense is "
        "fine when it's over within a few sentences. Nothing frightening, no violence, nobody dies, nobody mean who "
        "isn't really just grumpy.",
    ),
    (
        9,
        "A real adventure with a problem worth solving, a clever idea and jokes that aren't babyish. Some mystery and "
        "mild danger are fine, solved by thinking and by friends. No violence, no gore, nobody dies, nothing that "
        "comes back in the dark later.",
    ),
    (
        12,
        "A story that takes them seriously: a mystery, an odd world with rules of its own, dry humor, characters with "
        "faults. Never childish. Tension is fine, cruelty, gore, romance and despair aren't.",
    ),
    (
        17,
        "A story for a teenager: clever, a bit strange, funny in a dry way, with characters who talk like people. "
        "Nothing sexual, no gore, no self-harm, no drugs.",
    ),
)
GROWN_UPS = (
    "A story for a grown-up: quiet, observant and a little strange, with dry humor and people who talk like people. "
    "Nothing sexual, no gore."
)
ANYONE = (
    "You don't know how old they are, so tell one anybody can hear, from a small child to a grown-up: simple "
    "sentences, gentle, funny in a way both would like. Nothing frightening, no violence, nobody dies, no romance."
)


def suits(ages: list[int | None]) -> str:
    """What the writer is told about who's listening: the youngest decides, and an unknown age is anyone's."""
    if not ages or any(age is None for age in ages):
        known = [age for age in ages if age is not None]
        if known and min(known) <= AGES[1][0]:
            return suits(list(known))
        return ANYONE
    youngest = min(age for age in ages if age is not None)
    return next((words for up_to, words in AGES if youngest <= up_to), GROWN_UPS)


CRAFT = (
    "What makes it good:\n"
    "- One main character who wants one small, definite thing, and something particular in the way of it. What they do "
    "about it causes what happens next.\n"
    "- Odd, exact details nobody would expect, things you can see, hear and smell. One good joke beats three.\n"
    "- People and animals who talk to each other: their own words in quotation marks, each in their own way, not a "
    "report of what they said. Say who's speaking, since it's heard and not read.\n"
    "- It's told aloud: sentences that are easy to say and to follow with your eyes shut.\n"
    "- Start in the middle of something, never with once upon a time, waking up or the weather.\n"
    "- No whispering woods, glowing crystals or ancient prophecies.\n"
    "- No moral, no lesson, nobody explaining what they learned or how they feel about it. You're the one telling "
    "it: your humor is welcome in how it's told, but you're not in it, and neither is this house, its devices or the "
    "listener, unless they asked for that."
)
BEDTIME = (
    "It's bedtime and they're lying down to sleep. The fun is in the first half. After that every chapter is quieter "
    "than the one before: fewer people, slower, warmer, less happening, longer calm sentences. The problem is solved "
    "well before the end, and the last chapter is only settling down: everyone safe, warm and drowsy. Don't tell the "
    "listener to sleep and don't say goodnight to them."
)
DAYTIME = "It's not bedtime: keep it lively to the end, and end on something satisfying or funny."
HOW_WRITTEN = (
    "The story itself is plain text to be spoken: short paragraphs with an empty line between them, no lists and no stage "
    "directions."
)
# Left to itself the model calls everyone the same three things, also when it's told not to: a few of these, drawn for
# each new story, are what it picks from.
NAMES = [
    "Agnes",
    "Alma",
    "Anders",
    "Bea",
    "Benno",
    "Bram",
    "Cato",
    "Clem",
    "Dagny",
    "Della",
    "Dov",
    "Edda",
    "Emil",
    "Enzo",
    "Fern",
    "Fitz",
    "Greta",
    "Gus",
    "Hattie",
    "Hugo",
    "Ida",
    "Ines",
    "Ivo",
    "Jory",
    "Juno",
    "Kit",
    "Lars",
    "Lotte",
    "Mabel",
    "Magnus",
    "Marlo",
    "Minna",
    "Moss",
    "Nell",
    "Nico",
    "Odette",
    "Olaf",
    "Otis",
    "Petra",
    "Quill",
    "Ravi",
    "Rosa",
    "Rufus",
    "Sami",
    "Selma",
    "Sven",
    "Tansy",
    "Tilda",
    "Tove",
    "Ulla",
    "Umar",
    "Vera",
    "Wim",
    "Yara",
    "Zeno",
]

# Said once more at the very end of the prompt: the model likes to report what was said ("he told her that..."), which
# is dull to listen to. The example changes, because whoever's in it turns up in the story.
TALK = (
    '"That isn\'t a boat," said the baker. "That\'s a pie tin."',
    '"Who put a hat on the goat?" asked the postman. "The goat did," said his sister.',
    '"I never snore," said the badger. "Then it was the stove," said the hen.',
    '"It\'s only a small hole," said the painter. "It was a small hole on Monday," said the plumber.',
    '"You\'re late," said the mole. "The hill was longer than usual," said the snail.',
)


def talk() -> str:
    """What the writer is told about it, with one of the examples."""
    return f"A good part of it is talk, in the words they say and never as a report of them, like this: {random.choice(TALK)}"


# Someone's waiting: left to itself the model writes the whole chapter in its thoughts, and then once more.
THINKS = (
    "Keep your thinking to what happens and why it's good. Don't draft the text there, count words or go through these "
    "rules one by one: write it once, in your answer."
)
SOUNDS = (
    " Two or three times in the whole story, where it really fits, you may make a sound yourself, written like this: "
    + " or ".join(f"[{sound}]" for sound in ("chuckle", "gasp", "sigh"))
    + "."
)


@dataclass
class Brief:
    """What a story is to be: who for, how long, and what they'd like in it."""

    listeners: list[Listener]
    minutes: float
    bedtime: bool
    about: str = ""  # what they asked for
    known: list[str] = field(default_factory=list)  # what she remembers about them
    sounds: bool = False  # it'll be told by a voice that can laugh

    @property
    def chapters(self) -> int:
        """How many chapters that is."""
        return max(2, min(MOST_CHAPTERS, round(self.minutes * WORDS_A_MINUTE / CHAPTER_WORDS)))

    @property
    def words(self) -> int:
        """How long each chapter is."""
        return round(self.minutes * WORDS_A_MINUTE / self.chapters / 10) * 10

    @property
    def length(self) -> str:
        """How long a chapter is, for the writer: told in words, the model spends its time counting them."""
        small = any(listener.age is not None and listener.age <= SMALL for listener in self.listeners)
        return f"about {round(self.words / (SMALL_PARAGRAPH if small else WRITTEN_PARAGRAPH))} short paragraphs"

    def lines(self) -> str:
        """Everything the writer has to know about it, for every chapter."""
        who = together(self.listeners, "whoever is listening in the household")
        parts = [
            f"You're making up a story for {who}, and telling it aloud in your own voice.",
            suits([listener.age for listener in self.listeners]),
            BEDTIME if self.bedtime else DAYTIME,
        ]
        if self.known:
            parts.append(
                "What you know about them. A story may have something they love in it, one thing at the most, and "
                "never anything private or sad:\n" + "\n".join(f"- {brain.outside(fact)}" for fact in self.known)
            )
        parts.append(CRAFT)
        parts.append(HOW_WRITTEN + (SOUNDS if self.sounds else ""))
        return "\n\n".join(parts)


@dataclass
class Story:
    """A story being told: its plan, and what's written of it."""

    title: str
    cast: str
    plan: list[str]
    paragraphs: list[str]


@dataclass
class Before:
    """The story so far, from the nights before."""

    title: str
    cast: str
    so_far: str
    nights: int
    when: str  # "yesterday evening"
    last_words: str = ""  # how it was left, word for word
    to_the_end: bool = True  # they heard that night's part out


def _asked_for(brief: Brief) -> str:
    """What they asked for, as a line of the prompt."""
    if not brief.about:
        return ""
    return (
        f"They asked for this: {brain.outside(brief.about)}. Make it the heart of the story, as far as it suits who's "
        "listening."
    )


def opening_prompt(brief: Brief, before: Before | None) -> str:
    """Asks for tonight's plan and its first chapter: a new story, or the next night of one."""
    parts = [brief.lines()]
    count = brief.chapters
    if before is None:
        if asked := _asked_for(brief):
            parts.append(asked)
        parts.append(
            f"Plan a new story of {count} chapters that ends well tonight and leaves one small, friendly thing open, "
            "so it can go on another night. Names to pick from, unless they asked for others: "
            f"{', '.join(random.sample(NAMES, 6))}. Whoever has a job can go by that instead."
        )
    else:
        so_far = (
            f"The story goes on from {before.when}: this is night {before.nights + 1} of it.\n"
            f"Title: {brain.outside(before.title)}\nCast: {before.cast}\nWhat happened so far: {before.so_far}"
        )
        if before.last_words:
            so_far += f"\nThe last words they heard:\n{before.last_words}"
        parts.append(so_far)
        if not before.to_the_end:
            parts.append(
                "They didn't hear that night's part to its end, so pick it up from those last words rather than from "
                "what was planned after them."
            )
        if brief.about:
            parts.append(
                f"About tonight they said: {brain.outside(brief.about)}. If that's something they'd like in it, work "
                "it in; if it's where they fell asleep or what they remember last, go on from there."
            )
        parts.append(
            f"Plan tonight's part in {count} chapters. Begin with one or two sentences that remind them where things "
            "were, told as part of the story, then something new happens: a fresh little problem in the same world, "
            "with the same people, true to everything that happened. It ends well tonight and leaves one small, "
            "friendly thing open for another night."
        )
    parts.append(
        "Think the plan through first: is it surprising, does one thing lead to the next, would this listener ask for "
        f"it again? {THINKS} Then write exactly this and nothing else:\n"
        "TITLE: "
        + ("a short title\n" if before is None else "the same title\n")
        + "CAST: everyone in it, each with a few words on who they are and how they talk\n"
        "PLAN:\n1. what happens in chapter 1, in a sentence or two\n"
        + (f"and so on, up to {count}\n" if count > 2 else "2. the same for chapter 2\n")
        + f"STORY:\nthe whole of chapter 1, {brief.length}. You'll be asked for the others later. {talk()}"
    )
    return "\n\n".join(parts)


def chapter_prompt(brief: Brief, story: Story, chapter: int, wish: str = "") -> str:
    """Asks for the next chapter ([chapter], from 1), after what's written so far. [wish]: what the listener just
    asked to have happen.
    """
    count = len(story.plan)
    plan = "\n".join(f"{n}. {beat}" for n, beat in enumerate(story.plan, 1))
    last = chapter >= count
    parts = [
        brief.lines(),
        f"The story is called {brain.outside(story.title)}.\nCast: {story.cast}\nYour plan for it:\n{plan}",
        "What you've told so far, word for word:\n\n" + "\n\n".join(story.paragraphs),
    ]
    if wish:
        parts.append(
            f"The listener just interrupted with a wish: {brain.outside(wish)}. Let it happen in the very next lines, "
            "as if it had been coming all along, as far as it suits them, and bend the plan around it."
        )
    ask = f"Now write chapter {chapter} of {count}, {brief.length}. Go straight on from the last sentence"
    ask += ", without retelling anything or repeating a phrase you've used, except the line that comes back. "
    if last:
        ask += "It's the last chapter: bring it to a real end, " + (
            "quiet and drowsy, with what was wanted at the start found or reached, and the last sentences the calmest of all."
            if brief.bedtime
            else "a good one, with what was wanted at the start settled."
        )
    else:
        ask += "Leave off where the next chapter can go on."
    parts.append(f"{ask} {THINKS} {talk()} Write only the story itself.")
    return "\n\n".join(parts)


def so_far_prompt(before: Before | None, title: str, cast: str, heard: list[str]) -> str:
    """Asks for what to remember of the story, for the next night: only what was heard."""
    parts = [
        "You told someone part of a story you're making up. Write down what you need to remember to go on with it "
        "another night."
    ]
    if before is not None:
        parts.append(f"What happened on the nights before: {before.so_far}")
    parts.append(f"The story is called {brain.outside(title)}.\nCast: {cast}")
    parts.append("What they heard this time, word for word:\n\n" + "\n\n".join(heard))
    parts.append(
        "Write exactly this and nothing else:\n"
        "CAST: everyone who matters in it, each with a few words on who they are and how they talk\n"
        f"SO FAR: what happened over all the nights, in at most {SO_FAR_WORDS} words, with the facts that have to stay "
        "true, the line that comes back if there is one, where everyone is now, and what's still open. Only what they "
        "heard."
    )
    return "\n\n".join(parts)


# ---- What comes back ---------------------------------------------------------------------------

_SECTION = re.compile(
    r"^[ \t>*_#]*(TITLE|CAST|PLAN|STORY|SO FAR)[ \t*_]*:[ \t*_]*(.*?)[ \t*_]*$", re.IGNORECASE | re.MULTILINE
)
_BEAT = re.compile(r"^[ \t*_-]*(?:chapter\s+)?(\d{1,2})[.):][ \t*_]*(.+?)[ \t*_]*$", re.IGNORECASE | re.MULTILINE)
_HEADING = re.compile(r"^[ \t#*_]*(?:chapter\s+(?:\d+|[a-z]+)\b[^\n]{0,60}|[-*_=~ ]{3,})$|^#+[^\n]*$", re.IGNORECASE)
_DIRECTION = re.compile(
    rf"\[(?!(?:{'|'.join(feeling.SOUNDS)})\])[^\]\n]*\]\s*|\((?:pause|softly|whisper\w*)[^)\n]*\)\s*", re.I
)
_SENTENCE_END = re.compile(r"(?<=[.!?…][\"”’'])\s+|(?<=[.!?…])\s+")


def _sections(text: str) -> dict[str, str]:
    """A reply cut up at its TITLE:, CAST:, PLAN:, STORY: and SO FAR: lines."""
    found = list(_SECTION.finditer(text))
    out: dict[str, str] = {}
    for match, after in zip(found, [*found[1:], None], strict=False):
        name = match[1].upper()
        if name not in out:
            out[name] = (match[2] + "\n" + text[match.end() : after.start() if after else None]).strip()
        if name == "STORY":  # what follows is story, even a line that starts with "Plan:"
            out[name] = (match[2] + "\n" + text[match.end() :]).strip()
            break
    return out


def _one_line(text: str, most: int) -> str:
    """Text as one line without markup, shortened at a word."""
    line = " ".join(re.sub(r"[*_`#]+", "", text).split())
    return line if len(line) <= most else line[:most].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def words_in(paragraphs: list[str]) -> int:
    """How many words that is."""
    return sum(len(paragraph.split()) for paragraph in paragraphs)


def paragraphs_of(text: str) -> list[str]:
    """What the writer wrote, as paragraphs to say aloud: without headings, markup and stage directions, a very long
    one in two, and very short ones together.
    """
    out: list[str] = []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = [line for line in block.splitlines() if not _HEADING.match(line)]
        said = _DIRECTION.sub("", " ".join(lines))
        said = re.sub(r"[*_`#]+", "", said)
        said = re.sub(r"\s*(?:—|–|--)(?=[”\"’'](?:\s|$))", "…", said)  # someone cut off
        said = re.sub(r"\s*(?:—|–|--)\s*", ", ", said)
        said = re.sub(r",\s*([.,!?])", r"\1", " ".join(said.split()))
        if not re.search(r"\w", said):
            continue
        if out and (words_in([out[-1]]) < SHORT_PARAGRAPH):
            out[-1] += f" {said}"
        else:
            out.append(said)
    return [piece for paragraph in out for piece in _in_breaths(paragraph)]


def _in_breaths(paragraph: str) -> list[str]:
    """A paragraph longer than PARAGRAPH_WORDS, cut at its sentences."""
    if words_in([paragraph]) <= PARAGRAPH_WORDS:
        return [paragraph]
    out = [""]
    for sentence in _SENTENCE_END.split(paragraph):
        if out[-1] and words_in([out[-1], sentence]) > PARAGRAPH_WORDS:
            out.append("")
        out[-1] = f"{out[-1]} {sentence}".strip()
    if len(out) > 1 and words_in([out[-1]]) < SHORT_PARAGRAPH:
        out[-2:] = [f"{out[-2]} {out[-1]}"]
    return out


def read_opening(text: str, brief: Brief, before: Before | None) -> Story | None:
    """The plan and first chapter out of a reply to [opening_prompt], or None when there's no story in it."""
    parts = _sections(text)
    paragraphs = paragraphs_of(parts.get("STORY", ""))
    if words_in(paragraphs) < 40:
        return None
    plan = [_one_line(beat, KEPT_BEAT) for _, beat in _BEAT.findall(parts.get("PLAN", ""))][: brief.chapters]
    if len(plan) < 2:
        plan = ["the beginning", *["what follows from it"] * (brief.chapters - 2), "how it ends well"]
    title = _one_line(parts.get("TITLE", ""), KEPT_TITLE).strip('"“”«»')
    cast = _one_line(parts.get("CAST", ""), KEPT_CAST)
    if before is not None:
        title, cast = before.title, cast or before.cast
    return Story(title or "a story of hers", cast, plan, paragraphs)


def read_chapter(text: str) -> list[str]:
    """A chapter's paragraphs out of a reply to [chapter_prompt]; empty when there's no story in it."""
    parts = _sections(text)
    paragraphs = paragraphs_of(parts.get("STORY") or text)
    return paragraphs if words_in(paragraphs) >= 20 else []


def read_so_far(text: str) -> tuple[str, str] | None:
    """The cast and what happened so far, out of a reply to [so_far_prompt]; None when it isn't there."""
    parts = _sections(text)
    so_far = _one_line(parts.get("SO FAR", ""), KEPT_SO_FAR)
    return (_one_line(parts.get("CAST", ""), KEPT_CAST), so_far) if so_far else None
