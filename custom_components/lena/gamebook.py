"""What Lena's games are made of (games.py plays them): her questions, riddles, things to think of and animals, from
games.yaml, and hearing what somebody answered.

Plain Python without Home Assistant, so the rules can be read and tested in one place. What decides here is only what's
certain, like the very answer or "skip"; anything less clear is for her model, which games.py asks. A question's answers
come from games.yaml and never from her model, which would sometimes be sure of something wrong.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
import random
import re
from typing import Any

import yaml

BANK = Path(__file__).with_name("games.yaml")

EASY, MEDIUM, HARD = LEVELS = ("easy", "medium", "hard")

ONES = [
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen",
    "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen",
]  # fmt: skip
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}

# What people put around an answer.
BEFORE = re.compile(
    r"^(?:(?:um+|uh+|er+|hmm+|oh|well|so|okay|ok|yes|yeah|lena|hey|maybe|please|and|now|then|like|i know|i got it|got it|"
    r"i think|we think|i guess|i say|we say|id say|im going with|were going with|my guess is|my answer is|our answer is|"
    r"the answer is|is the answer|is it|could it be|might it be|would it be|is that|are you thinking of|are you|are they|"
    r"youre|you are|its|it is|it was|is|thats|that is|they are|theyre|how about|what about|what is|whats|a|an|the|some|"
    r"your|my|his|her)\s+)+"
)
AFTER = re.compile(r"(?:\s+(?:please|lena|i think|i guess|i know it|of course|final answer|right|maybe|then|is it))+$")
# How a game is asked for, by its kind in games.py, when that's all they say: her model now and then plays one by itself.
PLAY = (
    r"hey|hi|ok|okay|lena|yes|yeah|so|now|and|please|how about|what about|lets|let us|can we|could we|can you|could you|"
    r"shall we|will you|do you want to|i want to|id like to|we want to|wed like to|i wanna|we wanna|play|start|do|try|have|"
    r"a|an|another|some|the|game|round|of"
)
WITH = r"(?:\s+(?:please|lena|with|me|us|you|game|now|again|then|together))*"
ABOUT = r"(?:(?!with\b|for\b)\w+)(?: (?!with\b|for\b)\w+){0,2}"
ASKED_FOR = {
    "quiz": re.compile(
        rf"(?:(?:{PLAY}|ask|give|me|us)\s+)*(?:(?P<first>\w+)\s+)??(?:trivia quiz|quiz|trivia)(?: questions?)?(?: me| us)?"
        rf"(?: (?:about|on) (?P<about>{ABOUT}))?{WITH}"
    ),
    "riddles": re.compile(rf"(?:(?:{PLAY}|ask|give|tell|me|us)\s+)*riddles?{WITH}"),
    "twenty_questions": re.compile(rf"(?:(?:{PLAY})\s+)*20 questions{WITH}"),
    "guess_theirs": re.compile(
        rf"(?:(?:{PLAY}|try to|try and)\s+)*"
        r"(?:guess (?:what|which \w+|the \w+|what \w+) (?:im|i am|were|we are) thinking (?:of|about)|"
        r"(?:im|i am|were|we are|ive|i have) (?:thinking|thought) (?:of|about) (?:something|an? \w+)(?:\s+(?:and|so|now|lena|"
        r"can you|could you|you|have to|try to|try and))*\s+guess(?:\s+(?:it|what|what it is|which one|which one it is))?)"
        rf"{WITH}"
    ),
    "animal_chain": re.compile(rf"(?:(?:{PLAY})\s+)*animal (?:word )?(?:chain|game){WITH}"),
    "hide_and_seek": re.compile(
        rf"(?:(?:{PLAY})\s+)*(?:hide (?:and|n) (?:go )?seek|(?:find|finding|search for|searching for|look for|looking for) "
        rf"lena|(?:go|you) hide(?: (?:and|so) (?:we|ill|well|i|we will|i will)(?: can| will)? (?:find|seek|look for) you)?)"
        rf"{WITH}"
    ),
}
# With one of these, the answer being in what they said doesn't mean that they gave it.
UNSURE = {"not", "isnt", "or", "than", "no", "dont", "arent", "never", "wasnt"}
MOST_AROUND = 6  # words; in anything longer, an answer in the middle of it may be part of something else
# What a thing can be without being the thing itself, by the last word of it ("a domestic animal").
SORTS = {
    "animal", "pet", "mammal", "bird", "fish", "insect", "bug", "reptile", "amphibian", "dinosaur", "creature", "rodent",
    "feline", "canine", "predator", "carnivore", "herbivore", "omnivore", "plant", "tree", "flower", "person", "human",
    "food", "fruit", "vegetable", "drink", "beverage", "dessert", "snack", "meal", "dish", "meat", "sweet", "candy", "treat",
    "ingredient", "spice", "thing", "object", "item", "tool", "utensil", "toy", "game", "machine", "vehicle", "device",
    "gadget", "appliance", "furniture", "clothing", "container", "instrument", "building", "place", "material", "product",
}  # fmt: skip
MOST_IN_A_TRY = 3  # words that can only be an answer, when none of them is one of these
CHATTING = {
    "wait", "hang", "hold", "um", "umm", "uh", "hm", "hmm", "hmmm", "shh", "shush", "mom", "mommy", "mum", "mama", "dad",
    "daddy", "papa", "i", "im", "ill", "me", "my", "mine", "we", "us", "you", "your", "yours", "youre", "he", "she", "they",
    "his", "her", "turn", "think", "thinking", "let", "lets", "what", "whats", "who", "whos", "why", "how", "where", "when",
    "huh", "oh", "ah", "wow", "ha", "haha", "yes", "yeah", "no", "nope", "okay", "ok", "so", "well", "hey", "hi", "hello",
    "sorry", "please", "stop", "quiet", "come", "look", "listen", "lena", "really", "seriously", "hurry", "good", "nice",
}  # fmt: skip

STOP = {
    "stop", "stop it", "stop playing", "stop the game", "stop game", "end game", "end the game", "end it", "quit",
    "quit the game", "exit", "exit the game", "cancel", "cancel the game", "finish", "finish the game", "game over",
    "lets stop", "lets stop playing", "lets stop here", "can we stop", "can we stop playing", "i want to stop",
    "we want to stop", "i dont want to play anymore", "i dont want to play any more", "we dont want to play anymore",
    "we dont want to play any more", "no more", "no more questions", "no more riddles", "enough", "thats enough",
    "were done", "im done", "we are done", "i am done", "all done", "done", "done playing", "thats all", "thats it",
    "goodbye", "bye", "bye bye", "goodnight", "good night", "never mind", "nevermind", "go away", "close",
}  # fmt: skip
HINT = {
    "hint", "a hint", "clue", "a clue", "hint please", "clue please", "a hint please", "a clue please", "give me a hint",
    "give us a hint", "give me a clue", "give us a clue", "can i have a hint", "can we have a hint", "can i get a hint",
    "can we get a hint", "can i have a clue", "can we have a clue", "can we get a clue", "can i get a clue",
    "can you give me a hint", "can you give us a hint", "can you give me a clue", "can you give us a clue",
    "i need a hint", "we need a hint", "i need a clue", "we need a clue", "i want a hint", "i want a clue",
    "another hint", "another clue", "one more hint", "one more clue",
}  # fmt: skip
SKIP = {
    "skip", "skip it", "skip this", "skip this one", "skip that one", "skip the question", "pass", "i pass", "we pass",
    "next", "next one", "next question", "next riddle", "another riddle", "the next one", "another one", "a different one",
    "i give up", "we give up", "give up", "i give in", "tell me", "tell us", "just tell me", "just tell us",
    "tell me the answer", "tell us the answer", "whats the answer", "what is the answer", "what was the answer",
}  # fmt: skip
NO_IDEA = {
    "i dont know", "we dont know", "dont know", "i do not know", "no idea", "i have no idea", "we have no idea",
    "ive no idea", "not sure", "im not sure", "were not sure", "no clue", "i have no clue", "dunno", "i dunno",
    "beats me", "i cant think of one", "i cant think of any", "i cant think of anything",
}  # fmt: skip
REPEAT = {
    "repeat", "repeat it", "repeat that", "repeat the question", "repeat the riddle", "can you repeat that",
    "can you repeat the question", "can you repeat it", "say it again", "say that again", "can you say that again",
    "can you say it again", "again", "once more", "one more time", "what", "what was that", "pardon", "sorry",
    "what was the question", "whats the question", "what was the riddle", "what did you say", "i didnt hear that",
    "i didnt hear you", "we didnt hear that", "go on", "continue", "carry on", "keep going", "keep playing", "come on",
    "lets go on", "lets continue", "resume", "im ready", "were ready", "ready", "whose turn is it", "whose turn",
}  # fmt: skip
SCORE = {
    "score", "the score", "whats the score", "what is the score", "tell me the score", "tell us the score", "whos winning",
    "who is winning", "whos ahead", "how are we doing", "how am i doing", "how many points do i have",
    "how many points do we have", "how many left", "how many questions left", "how many are left",
    "how many questions are left", "how many questions do we have left", "how many do we have left",
    "how many questions do i have left",
}  # fmt: skip

# Hide and seek: that they've got her, that they'd like to know where she is, and that they give up, on any display in the
# house. "Stop" alone is for whatever else goes on there, so ending it from another room takes the word.
FOUND = re.compile(
    r"(?:(?:hey|lena|ha|haha|yes|yay|okay|ok|oh|i think|look)\s+)*(?:(?:i|we|ive|weve|i have|we have)\s+)?(?:just\s+)?"
    r"(?:find you|(?:found|got|caught|see|spotted|can see) (?:you|lena|her)|there you are|there she is|here you are|gotcha|"
    r"(?:youre|you are|are you|shes|is she) (?:in )?here)(?:\s+(?:lena|now|here|there|again|in here))*"
)
WHERE_ARE_YOU = {
    "where are you", "where are you hiding", "where is she", "wheres lena", "where is lena", "where are you now", "where r u",
    "are you hiding", "tell me where you are", "tell us where you are", "is it hot or cold", "hot or cold", "am i close",
    "are we close", "am i warm", "are we warm", "am i getting warmer", "are we getting warmer",
}  # fmt: skip
GIVE_UP = {
    "i give up",
    "we give up",
    "give up",
    "i give in",
    "come out",
    "you can come out",
    "come out come out wherever you are",
}
STOP_HIDING = {
    "stop playing", "stop the game", "stop hiding", "end the game", "quit the game", "cancel the game", "game over",
    "lets stop playing", "were done playing", "im done playing", "stop hide and seek", "stop playing hide and seek",
}  # fmt: skip
# What's shouted while she hides, right beside the microphone that's still open: "one, two, three", "ready or not".
COUNTING = re.compile(
    r"(?:(?:\d+|and|ready or not|here (?:i|we) come|here (?:i|we) go|coming|no peeking|go|ready|set)\s*)+"
)
AGAIN = {
    "again", "once more", "one more time", "play again", "lets play again", "another round", "one more round", "yes again",
    "lets go again", "go again", "do it again", "hide again",
}  # fmt: skip

YES = {
    "yes", "yeah", "yep", "yup", "yes it is", "it is", "it does", "yes it does", "it can", "yes it can", "it has",
    "yes it has", "correct", "right", "thats right", "true", "sure", "of course", "definitely", "absolutely", "uh huh",
    "mhm", "indeed", "yes yes", "yes definitely", "yes of course", "yes you got it", "you got it", "bingo",
    "yes thats it", "yes thats right", "yes correct", "oh yes", "yes they do", "they do", "they are", "yes they are",
}  # fmt: skip
NO = {
    "no", "nope", "nah", "no it isnt", "it isnt", "its not", "no its not", "it doesnt", "no it doesnt", "it cant",
    "no it cant", "wrong", "thats wrong", "incorrect", "false", "no way", "not really", "definitely not",
    "of course not", "no no", "uh uh", "nuh uh", "never", "not at all", "no wrong", "no thats wrong", "oh no",
    "no they dont", "they dont", "no they arent", "they arent", "absolutely not",
}  # fmt: skip
READY = {
    "ready", "im ready", "were ready", "all ready", "okay", "ok", "go", "go on", "go ahead", "got it", "got one", "i got one",
    "we got one", "ive got one", "weve got one", "i have", "we have", "i have one", "we have one", "i do", "we do", "start",
}  # fmt: skip
SOMETIMES = {
    "sometimes", "it depends", "that depends", "kind of", "sort of", "maybe", "partly", "a little", "a bit", "a little bit",
    "usually", "often", "not always", "both", "could be", "it can be", "yes and no", "some of them", "mostly",
}  # fmt: skip


@dataclass(frozen=True)
class Question:
    """One question of a quiz, or a riddle."""

    text: str
    answers: tuple[str, ...]  # the one she says first, then what else counts
    level: str
    topic: str = ""
    hint: str = ""  # a riddle's
    why: str = ""  # what's really so, after a true or false

    @property
    def answer(self) -> str:
        """The answer as she says it."""
        return self.answers[0]


@dataclass(frozen=True)
class Thing:
    """Something to think of, for twenty questions."""

    names: tuple[str, ...]
    kind: str  # animals, food, things at home, things out there
    level: str

    @property
    def name(self) -> str:
        """What it's called."""
        return self.names[0]


@dataclass(frozen=True)
class Bank:
    """Everything in games.yaml."""

    quiz: tuple[Question, ...]
    riddles: tuple[Question, ...]
    things: tuple[Thing, ...]
    animals: tuple[str, ...]
    easy_animals: frozenset[str]

    @property
    def topics(self) -> list[str]:
        """What a quiz can be about."""
        return list(dict.fromkeys(q.topic for q in self.quiz if q.topic))


def load_bank() -> Bank:
    """Reads games.yaml (call it in the executor; it's file I/O)."""
    data: dict[str, Any] = yaml.safe_load(BANK.read_text(encoding="utf-8"))
    quiz = [
        Question(text, tuple(answers), level, topic)
        for topic, levels in data["quiz"].items()
        for level, questions in levels.items()
        for text, *answers in questions
    ]
    quiz += [
        Question(f"True or false: {statement}?", (answer,), level, why=why)
        for level, statements in data["true or false"].items()
        for statement, answer, why in statements
    ]
    riddles = [
        Question(text, tuple(answers), level, hint=hint)
        for level, all_of_them in data["riddles"].items()
        for text, hint, *answers in all_of_them
    ]
    things = [
        Thing(tuple(names), kind, level)
        for kind, levels in data["things"].items()
        for level, all_of_them in levels.items()
        for names in all_of_them
    ]
    easy, more = ([name.strip() for name in data["animals"][part].split(",")] for part in ("easy", "more"))
    return Bank(tuple(quiz), tuple(riddles), tuple(things), tuple(easy + more), frozenset(easy))


# ---- Hearing it ---------------------------------------------------------------------------------


def plain(text: str) -> str:
    """What was said, to compare: small letters, no punctuation, and numbers as figures ("Sixty-nine!" is "69")."""
    small = text.lower().replace("’", "").replace("'", "").replace("‘", "")
    small = re.sub(r"(?<=\d),(?=\d{3})", "", small)
    words = re.sub(r"[^a-z0-9à-ÿ]+", " ", small).split()
    out: list[str] = []
    at = 0
    while at < len(words):
        word = words[at]
        after = words[at + 1] if at + 1 < len(words) else ""
        if word in TENS:
            one = ONES.index(after) if after in ONES[1:10] else 0
            out.append(str(TENS[word] + one))
            at += 2 if one else 1
        elif word in ONES or (word in ("a", "one") and after == "hundred"):
            hundred = after == "hundred"
            out.append(str((ONES.index(word) if word in ONES else 1) * (100 if hundred else 1)))
            at += 2 if hundred else 1
        else:
            out.append(word)
            at += 1
    return " ".join(out)


def _ways(**ways: set[str]) -> dict[str, set[str]]:
    """Ways of saying something, to compare with what was said ("next one" is "next 1")."""
    return {means.replace("_", " "): {plain(way) for way in said} for means, said in ways.items()}


WORDS = _ways(stop=STOP, hint=HINT, skip=SKIP, no_idea=NO_IDEA, repeat=REPEAT, score=SCORE)
HIDING = _ways(hint=HINT | WHERE_ARE_YOU, give_up=GIVE_UP, stop=STOP_HIDING)
ONCE_MORE = {plain(way) for way in AGAIN}
ANSWERS = _ways(yes=YES, no=NO, sometimes=SOMETIMES, unsure=NO_IDEA)


def answer_in(said: str) -> str:
    """What's left of what was said once the words around the answer are gone: "um, is it a giraffe?" is "giraffe"."""
    text = plain(said)
    text = AFTER.sub("", BEFORE.sub("", f"{text} ").strip())
    return text or plain(said)


def without_article(text: str) -> str:
    """An answer without "a", "the" or "your" in front of it, to compare."""
    return re.sub(r"^(a|an|the|your|my)\s+(?=\S)", "", plain(text))


def is_right(said: str, answers: Iterable[str]) -> bool:
    """Whether what someone said is certainly one of the [answers]: the whole of it, or a few words with it in them and
    nothing that takes it back. False means that it isn't certain, not that it's wrong.
    """
    wanted = {without_article(answer) for answer in answers}
    answer = answer_in(said)
    if answer in wanted or without_article(said) in wanted:
        return True
    heard = plain(said).split()
    if len(heard) > MOST_AROUND or UNSURE & set(heard):
        return False
    # Not a letter or a short number by itself in the middle of something: "D" is in "vitamin D or so".
    return any(len(want) > 2 and f" {want} " in f" {' '.join(heard)} " for want in wanted)


def is_named(said: str, names: Iterable[str]) -> bool:
    """Whether what someone said is a guess of just this thing. "Is it bigger than a cat?" isn't one of a cat."""
    answer = answer_in(said)
    wanted = {without_article(name) for name in names}
    return answer in wanted or answer in {f"{want}s" for want in wanted}


def word_for(said: str) -> str | None:
    """What someone wants from the game in so many words: stop, hint, skip, no idea, repeat or score. None when it's
    something else, an answer most likely.
    """
    text = re.sub(r"^((hey|lena|okay|ok|um+|uh+|oh|please|and|just)\s+)+(?=\S)", "", plain(said))
    text = re.sub(r"(\s+(please|lena|now))+$", "", text)
    return next((word for word, ways in WORDS.items() if text in ways or plain(said) in ways), None)


def read_question(text: str | None) -> tuple[str, bool] | None:
    """The question in her model's answer ("ASK: Does it have fur?", "GUESS: Is it a cat?"), and whether it's a guess at
    the thing itself. A yes to that ends the game, so one that only names a kind of thing isn't, whatever she calls it;
    and she forgets to call "Is it a dog?" one.
    """
    found = re.search(
        r"(?:\b(ask|guess)\s*:)?\s*([^\n:?.!]{4,150}\?)", re.sub(r"[*\"`]", "", text or ""), re.IGNORECASE
    )
    if found is None:
        return None
    question = " ".join(found.group(2).split())
    thing = re.fullmatch(r"is it (a |an |the )?(\w+(?: \w+){0,2})", plain(question))
    if (
        thing is None
        or thing.group(2).split()[-1] in SORTS
        or {"or", "like", "of"}.intersection(thing.group(2).split())
    ):
        return question, False
    return question, thing.group(1) is not None or (found.group(1) or "").lower() == "guess"


def asked_for(said: str) -> tuple[str, str | None] | None:
    """The kind of game they ask for, and what a quiz is to be about, when they say nothing else with it: "Hey Lena, let's
    play twenty questions", "ask us some trivia about space". With more to it, like who's playing, it's for her model.
    """
    words = plain(said)
    for kind, asking in ASKED_FOR.items():
        if found := asking.fullmatch(words):
            about = found.groupdict()
            return kind, about.get("about") or about.get("first")
    return None


def seeking(said: str) -> str | None:
    """What somebody looking for her wants, on any display: found, hint, give up or stop. None when it's anything else."""
    text = re.sub(r"^((hey|lena|okay|ok|um+|uh+|oh|please|and|so)\s+)+(?=\S)", "", plain(said))
    text = re.sub(r"(\s+(please|lena|now))+$", "", text)
    if FOUND.fullmatch(plain(said)) or FOUND.fullmatch(text):
        return "found"
    return next((word for word, ways in HIDING.items() if text in ways or plain(said) in ways), None)


def is_counting(said: str) -> bool:
    """Whether it's somebody counting while she hides, or coming to look for her."""
    return COUNTING.fullmatch(plain(said)) is not None


def once_more(said: str) -> bool:
    """Whether somebody would like the same game again, asked or not."""
    text = re.sub(r"(\s+(please|lena))+$", "", re.sub(r"^((hey|lena|okay|ok|oh|please)\s+)+(?=\S)", "", plain(said)))
    return yes_or_no(said) == "yes" or text in ONCE_MORE


def is_a_try(said: str) -> bool:
    """Whether something short can only be meant as an answer ("a ghost", "London"), however wild. Her model takes such
    a one for talk among themselves now and then, and then she'd say nothing to it.
    """
    words = plain(said).split()
    return 0 < len(words) <= MOST_IN_A_TRY and not CHATTING.intersection(words)


def yes_or_no(said: str) -> str | None:
    """yes, no, sometimes or unsure, when someone said just that; None when they said something else."""
    text = re.sub(r"\s+(lena|please)$", "", plain(said))
    text = re.sub(r"^((um+|uh+|hmm+|well|oh|lena|hey|i think|i guess|id say)\s+)+(?=\S)", "", text)
    return next((answer for answer, ways in ANSWERS.items() if text in ways or plain(said) in ways), None)


def is_ready(said: str) -> bool:
    """Whether someone who was to think of something has got one."""
    text = re.sub(r"^((um+|uh+|okay|ok|yes|yeah|yep|lena)\s+)+(?=\S)", "", plain(said))
    return yes_or_no(said) == "yes" or text in map(plain, READY)


def mentions(text: str, names: Iterable[str]) -> bool:
    """Whether [text] gives any of the [names] away."""
    heard = f" {plain(text)} "
    return any(
        f" {want}{end} " in heard for name in names for want in (without_article(name),) for end in ("", "s", "es")
    )


def clue(answer: str) -> str:
    """A hint to an answer that has none of its own: how it starts, or how many words it is."""
    bare = re.sub(r"^(a|an|the|your|about)\s+", "", answer, flags=re.IGNORECASE)
    if bare in ("true", "false"):
        return "It's one or the other. I believe in you."
    if (number := re.match(r"\d+", plain(bare))) is not None:
        value = int(number.group())
        near = 15 if value > 1000 else max(1, round(value * 0.2))  # a year, or a number of something
        return f"It's between {value - near} and {value + near + (value % 3)}."
    words = bare.split()
    if len(words) == 1 and len(words[0]) == 1:
        return "It's a single letter."
    start = f"It starts with the letter {words[0][0].upper()}."
    return f"It's {ONES[len(words)]} words. {start}" if len(words) > 1 else start


# ---- The animal chain ------------------------------------------------------------------------------


class Animals:
    """Which animals she knows, and which can follow which."""

    def __init__(self, bank: Bank) -> None:
        """By the letter they start with."""
        self.bank = bank
        self._known = {plain(animal): animal for animal in bank.animals}

    def known(self, said: str) -> str | None:
        """The animal someone said, as she writes it: "um, rabbits" is "rabbit". None for one she doesn't know."""
        answer = answer_in(said)
        for name in (answer, answer.removesuffix("s"), answer.removesuffix("es"), re.sub(r"ies$", "y", answer)):
            if name in self._known:
                return self._known[name]
        if len(answer.split()) > MOST_AROUND or UNSURE & set(answer.split()):
            return None
        # The longest one in a few words: "a big polar bear" is a polar bear, not a bear.
        found = [name for name in self._known if f" {name} " in f" {answer} "]
        return self._known[max(found, key=len)] if found else None

    def left(self, letter: str, used: Iterable[str]) -> list[str]:
        """The ones starting with [letter] that nobody has said yet."""
        said = set(used)
        return [animal for animal in self.bank.animals if animal[0] == letter and animal not in said]

    def letter_after(self, animal: str, used: Iterable[str]) -> str | None:
        """The letter the next one starts with: the last of [animal], or the one before it when nothing she knows is
        left for that ("fox"). None when there's nothing left at all.
        """
        said = {*used, animal}
        for letter in reversed(re.sub(r"[^a-z]", "", animal.lower())):
            if self.left(letter, said):
                return str(letter)
        return None

    def answer(self, letter: str, used: Iterable[str], easy: bool, rng: random.Random) -> str | None:
        """Her own next one: of a few she could say, the one that leaves them the most to choose from. None when she
        can't think of one, which with young children ([easy]) happens sooner.
        """
        used = list(used)
        choices = self.left(letter, used)
        if easy:
            choices = [animal for animal in choices if animal in self.bank.easy_animals]
        if not choices:
            return None

        def room(animal: str) -> int:
            """How many could follow it."""
            follow = self.letter_after(animal, used)
            left = self.left(follow, [*used, animal]) if follow else []
            return len([a for a in left if not easy or a in self.bank.easy_animals])

        return max(rng.sample(choices, min(4, len(choices))), key=room)
