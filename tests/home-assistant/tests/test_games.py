"""Games by voice (games.py, gamebook.py): the questions are sound, the score is kept by plain rules, her model only
judges what isn't certain, and what has nothing to do with a game goes on to her as always.
"""

import json
import random
import re
from typing import Any
from unittest.mock import patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import Context, HomeAssistant
from homeassistant.helpers import llm
import pytest

from custom_components.lena import emergency, gamebook as book, games
from custom_components.lena.core import LenaCore
from custom_components.lena.games import GameError
from custom_components.lena.runtime import loaded_core

from .test_lena import setup_with_assist
from .test_talking import TALKING, Model, her_agent, said as spoken, say, server

BANK = book.load_bank()
TAB = "tab"


class Referee:
    """Stands in for her model without thinking first: answers with what it's given, and keeps what it was asked."""

    def __init__(self) -> None:
        self.answers: list[Any] = []
        self.asked: list[str] = []

    async def at_once(self, prompt: str, seconds: float) -> str | None:
        self.asked.append(prompt)
        answer = self.answers.pop(0) if self.answers else None
        return json.dumps(answer) if isinstance(answer, dict) else answer

    def will_say(self, what: str, say: str = "") -> None:
        self.answers.append({"what": what, "say": say})


@pytest.fixture
def referee() -> Any:
    model = Referee()
    with patch.object(LenaCore, "at_once", side_effect=model.at_once):
        yield model


async def _games(hass: HomeAssistant, seed: int = 1, **options: Any) -> games.Games:
    """Her games, with a display that shows them."""
    await setup_with_assist(hass, options)
    core = loaded_core(hass)
    assert core is not None
    core.games.rng = random.Random(seed)
    core.games.can = {TAB}
    return core.games


# ---- What's in games.yaml ------------------------------------------------------------------------


def test_the_bank_is_sound() -> None:
    """Every question can be asked aloud and answered: it ends with a question mark, its answer counts as right, no
    hint gives it away, and no answer is a word that means something else (a call for help, "stop", "skip").
    """
    assert len(BANK.quiz) > 200 and len(BANK.riddles) > 30 and len(BANK.things) > 100 and len(BANK.animals) > 200
    texts = [q.text for q in (*BANK.quiz, *BANK.riddles)]
    assert len(texts) == len(set(texts))
    for question in (*BANK.quiz, *BANK.riddles):
        assert question.text.endswith(("?", ".")) and "?" in question.text, question
        assert question.level in book.LEVELS and question.answers
        for answer in question.answers:
            assert isinstance(answer, str) and book.is_right(answer, question.answers), question
            assert not emergency.is_call(answer), question
            assert book.word_for(answer) is None, question
        assert not question.hint or not book.mentions(question.hint, question.answers), question
        assert not book.mentions(book.clue(question.answer), [question.answer]) or question.why, question
        assert not question.why or question.answers in (("true",), ("false",)), question
    for thing in BANK.things:
        assert book.is_named(f"Is it {thing.name}?", thing.names) and not emergency.is_call(thing.name), thing
    for animal in BANK.animals:
        assert re.fullmatch(r"[a-z ]+", animal), animal
    assert set(games.TOPICS_TOO.values()) <= set(BANK.topics)
    for level in book.LEVELS:
        assert all(any(q.topic == topic and q.level == level for q in BANK.quiz) for topic in BANK.topics)
        assert any(q.level == level for q in BANK.riddles) and any(t.level == level for t in BANK.things)


@pytest.mark.parametrize(
    ("said", "answers", "right"),
    [
        ("Um, I think it's a giraffe!", ["a giraffe"], True),
        ("Eight.", ["eight"], True),
        ("8", ["eight"], True),
        ("a hundred and twenty", ["120"], False),
        ("Sixty nine", ["1969", "sixty nine"], True),
        ("one hundred", ["100"], True),
        ("1,969", ["1969"], True),
        ("is it the Pacific Ocean?", ["the Pacific", "pacific ocean"], True),
        ("Mia says Jupiter", ["Jupiter"], True),
        ("it's not Jupiter", ["Jupiter"], False),
        ("Jupiter or Saturn", ["Jupiter"], False),
        ("bigger than Jupiter", ["Jupiter"], False),
        ("I'd really like to know when we are going to see Jupiter", ["Jupiter"], False),
        ("true or false", ["true"], False),
        ("I think that's false", ["false"], True),
        ("my right elbow", ["your right elbow"], True),
        ("London", ["Paris"], False),
        ("", ["Paris"], False),
    ],
)
def test_what_is_certainly_right(said: str, answers: list[str], right: bool) -> None:
    """Only the answer itself is certain; what's left over is for her model."""
    assert book.is_right(said, answers) is right


@pytest.mark.parametrize(
    ("said", "word"),
    [
        ("Hey Lena, stop the game please", "stop"),
        ("we don't want to play anymore", "stop"),
        ("Can we have a hint?", "hint"),
        ("stop please Lena", "stop"),
        ("one more clue", "hint"),
        ("Next one!", "skip"),
        ("I give up", "skip"),
        ("I don't know...", "no idea"),
        ("What was the question?", "repeat"),
        ("who's winning?", "score"),
        ("thank you", None),  # polite, and no reason to end the game
        ("stop sign", None),
        ("elephant", None),
    ],
)
def test_words_of_the_game(said: str, word: str | None) -> None:
    """The words that steer a game, however they're said."""
    assert book.word_for(said) == word


def test_yes_and_no() -> None:
    """Short answers to her own questions."""
    assert [book.yes_or_no(s) for s in ("Yes!", "nope", "well, kind of", "I don't know", "a cat")] == [
        "yes",
        "no",
        "sometimes",
        "unsure",
        None,
    ]


def test_a_short_answer_is_a_try() -> None:
    """A thing on its own is an answer, however wrong; what people say to each other isn't."""
    assert all(book.is_a_try(s) for s in ("a ghost", "London!", "the Eiffel Tower"))
    assert not any(book.is_a_try(s) for s in ("wait", "your turn", "mom, stop", "hmm", "", "it was in that book"))


@pytest.mark.parametrize(
    ("said", "asked"),
    [
        ("Let's play twenty questions", ("twenty_questions", None)),
        ("Hey Lena, can we play a game of 20 questions?", ("twenty_questions", None)),
        ("How about another round of twenty questions?", ("twenty_questions", None)),
        ("Guess what I'm thinking of", ("guess_theirs", None)),
        ("Lena, can you guess what animal I'm thinking of?", ("guess_theirs", None)),
        ("I'm thinking of an animal, guess what it is", ("guess_theirs", None)),
        ("I'm thinking of something. Can you guess what?", ("guess_theirs", None)),
        ("Let's play a quiz", ("quiz", None)),
        ("quiz us, please", ("quiz", None)),
        ("Ask me some trivia about space", ("quiz", "space")),
        ("Can we have an animal quiz?", ("quiz", "animal")),
        ("Tell us a riddle", ("riddles", None)),
        ("Riddles, please", ("riddles", None)),
        ("Play the animal game with me", ("animal_chain", None)),
        # Her model's: there's more to it, or it's something else.
        ("Let's play twenty questions with Mia and Sam", None),
        ("Let's play a quiz with Mia and Sam", None),
        ("Do a quiz about space for the kids", None),
        ("I don't want to play twenty questions", None),
        ("Ask me twenty questions", None),
        ("How did the quiz go?", None),
        ("Guess what I did today", None),
        ("I'm thinking of a trip to Rome", None),
        ("Can we play a game?", None),
    ],
)
def test_asking_for_a_game(said: str, asked: tuple[str, str | None] | None) -> None:
    """In plain words, with nothing else to it."""
    assert set(book.ASKED_FOR) == set(games.KINDS)
    assert book.asked_for(said) == asked


async def test_a_game_starts_without_her_model(hass: HomeAssistant) -> None:
    """As soon as it's asked for, also instead of another one; but not a quiz she has no questions for."""
    playing = await _games(hass)
    assert (await playing.heard("let's play twenty questions", TAB) or "").endswith("What's your first question?")
    assert isinstance(playing.playing[TAB], games.SheThinks)
    assert await playing.heard("ask us some trivia about space", TAB)
    quiz = playing.playing[TAB]
    assert isinstance(quiz, games.Quiz) and {q.topic for q in quiz.questions} == {"nature and space"}
    assert playing.game_on("kitchen") is None and await playing.heard("a quiz about tax law", "kitchen") is None


async def test_another_riddle_goes_on(hass: HomeAssistant) -> None:
    """Asking for a riddle in the middle of the riddles doesn't start them again."""
    playing = await _games(hass)
    playing.start("riddles", TAB)
    game = playing.playing[TAB]
    await playing.heard("another riddle", TAB)
    assert playing.playing[TAB] is game


def test_her_questions() -> None:
    """A yes only wins the game when she named the thing itself."""
    assert book.read_question("GUESS: Is it a cat?") == ("Is it a cat?", True)
    assert book.read_question("**ASK:** Does it have  fur?\nGUESS: Is it a cat?") == ("Does it have fur?", False)
    assert book.read_question("GUESS: Is it a mammal?") == ("Is it a mammal?", False)
    assert book.read_question("ASK: Is it a dog?") == ("Is it a dog?", True)
    assert book.read_question("GUESS: Is it pizza?") == ("Is it pizza?", True)
    for sort in (
        "Is it a domestic animal?",
        "Is it a common pet like a dog or a cat?",
        "Is it round?",
        "Is it a cat or a dog?",
    ):
        assert book.read_question(f"ASK: {sort}") == (sort, False)
    assert book.read_question("GUESS: Does it bark?") == ("Does it bark?", False)
    assert book.read_question("Is it alive?") == ("Is it alive?", False)
    assert book.read_question(None) is None and book.read_question("I'm lost.") is None


def test_being_ready() -> None:
    """Whoever was to think of something says so in many ways."""
    assert all(book.is_ready(s) for s in ("Yes!", "okay", "yep, got one", "I've got one", "uh huh", "we're ready"))
    assert not any(book.is_ready(s) for s in ("no", "wait", "a cat"))


def test_a_guess_is_of_the_thing_itself() -> None:
    """A cat in a question about something else isn't a guess."""
    assert book.is_named("Is it a cat?", ["cat"]) and book.is_named("cats", ["cat"])
    assert not book.is_named("Is it bigger than a cat?", ["cat"]) and not book.is_named("Does it chase cats?", ["cat"])


def test_hints_made_from_an_answer() -> None:
    """How it starts, roughly how many, and nothing for a letter or true and false."""
    assert book.clue("the blue whale") == "It's two words. It starts with the letter B."
    assert book.clue("your heart") == "It starts with the letter H."
    assert book.clue("1969") == "It's between 1954 and 1985."
    low, high = map(int, re.findall(r"\d+", book.clue("eight")))
    assert low < 8 < high
    assert "single letter" in book.clue("E") and "one or the other" in book.clue("true")


def test_the_animals_she_knows() -> None:
    """An animal in what somebody said, the letter that follows it, and an answer of her own."""
    animals = book.Animals(BANK)
    assert animals.known("Um, rabbits!") == "rabbit" and animals.known("butterflies") == "butterfly"
    assert animals.known("a big polar bear") == "polar bear"
    assert animals.known("table") is None and animals.known("a bear or a cat") is None
    assert animals.known("we saw one at the zoo with a bear last week") is None
    assert animals.letter_after("tiger", []) == "r" and animals.letter_after("fox", []) == "o"
    every = [a for a in BANK.animals if a[0] in "tiger"]
    assert animals.letter_after("tiger", every) is None
    hers = animals.answer("r", ["rabbit"], True, random.Random(1))
    assert hers in BANK.easy_animals and hers[0] == "r" and hers != "rabbit"
    assert animals.answer("n", [], True, random.Random(1)) is None  # none that's easy
    assert animals.answer("n", [], False, random.Random(1)) is not None


# ---- What her model says --------------------------------------------------------------------------


def test_reading_her_model() -> None:
    """Its JSON, with or without something around it; anything else is no answer."""
    allowed = {"right", "wrong"}
    assert games.read_answer('```json\n{"what": "Right", "say": "Yes!"}\n```', allowed) == {
        "what": "right",
        "say": "Yes!",
    }
    for text in (None, "", "right", '{"what": "maybe"}', '{"what": ', '{"say": "x"}'):
        assert games.read_answer(text, allowed) is None


def test_what_she_says_fits_before_the_next_question() -> None:
    """Two sentences at most, no question of its own, and nothing given away."""
    assert games.one_line('"Ooh, *close*. Not that. And more. Want another?"') == "Ooh, close. Not that."
    assert games.one_line("Nice one") == "Nice one."
    assert games.one_line("It's Paris, silly.", ["Paris"]) == ""
    assert games.one_line("x" * 300) == "" and games.one_line(None) == ""


# ---- A quiz -----------------------------------------------------------------------------------------


async def test_a_quiz_for_the_family(hass: HomeAssistant, referee: Referee) -> None:
    """Certain answers count whatever her model says, a wrong one gets a hint and a second try, and the end tells the
    score.
    """
    playing = await _games(hass)
    first = playing.start("quiz", TAB, how_many=3, about="geography")
    game = playing.playing[TAB]
    assert isinstance(game, games.Quiz) and game.now.topic == "around the world"
    assert first.startswith("3 questions") and first.endswith(game.now.text)
    # Right for certain: her model only says something to it.
    referee.will_say("wrong", "Lucky.")
    answer = game.now.answer
    said = await playing.heard(f"is it {answer}?", TAB)
    assert said is not None and said.endswith(game.now.text) and game.points == 1 and game.at == 1
    assert game.log == [f"✓ {answer}"]
    # Wrong, with the answer in what her model says: that's left out.
    referee.will_say("wrong", f"No, it's {game.now.answer}.")
    said = await playing.heard("Narnia", TAB)
    assert said is not None and not book.mentions(said, [game.now.answer]) and said.endswith("One more try?")
    assert "It starts with" in said and game.at == 1
    # Wrong again: she says what it was.
    answer = game.now.answer
    referee.will_say("wrong", "Not this time.")
    said = await playing.heard("Mordor", TAB)
    assert said is not None and said.startswith(f"Not this time. It's {answer}.") and game.at == 2
    # In other words, which only her model can tell.
    referee.will_say("right", "That counts.")
    said = await playing.heard("the one with the thing", TAB)
    assert said == "That counts. That was the last one. That's 2 out of 3."
    assert playing.game_on(TAB) is None and await playing.heard("another one", TAB) is None
    screen = playing.for_display(TAB)
    assert screen is not None and screen["over"] and screen["scores"] == [{"name": "Together", "points": 2}]


async def test_players_take_turns(hass: HomeAssistant, referee: Referee) -> None:
    """With names everyone gets as many questions, for their age when she knows it, and whose turn it is gets the
    point.
    """
    playing = await _games(hass, household=["Mia (6)", "Yuki (dog)"])
    first = playing.start("quiz", TAB, ["mia", "Sam", ""], how_many=6)
    game = playing.playing[TAB]
    assert isinstance(game, games.Quiz) and [p.name for p in game.players] == ["Mia", "Sam"]
    assert len(game.questions) == 6 and [q.level for q in game.questions][::2] == ["easy"] * 3
    assert "Mia goes first" in first and f"Mia: {game.now.text}" in first
    said: str | None = ""
    for number in range(6):
        said = await playing.heard(game.now.answer if number in (0, 1, 5) else "skip", TAB)
        assert said is not None
        if number == 3:
            assert "It's a tie, with 1 each." in said and f"Mia: {game.now.text}" in said
    assert said is not None and said.endswith("Mia 1, Sam 2. Sam wins.")
    assert game.scores() == [{"name": "Mia", "points": 1}, {"name": "Sam", "points": 2}]


async def test_the_words_of_a_quiz(hass: HomeAssistant, referee: Referee) -> None:
    """Hint, no idea, repeat, the score and stop need no model."""
    playing = await _games(hass)
    playing.start("riddles", TAB, level="easy")
    game = playing.playing[TAB]
    assert isinstance(game, games.Riddles) and len(game.questions) == 5 and game.screen()["patience"] == 25
    riddle = game.now
    assert await playing.heard("give us a hint", TAB) == f"{riddle.hint} Any ideas?"
    assert await playing.heard("another hint", TAB) == f"{riddle.hint} {riddle.text}"
    assert await playing.heard("say that again", TAB) == riddle.text
    said = await playing.heard("no idea", TAB)
    assert said == f"It's {riddle.answer}. {game.now.text}"
    assert await playing.heard("no idea", TAB) == f"{game.now.hint} Any ideas?"  # a hint first
    assert await playing.heard("what's the score", TAB) == f"That's 0 out of 1. {game.now.text}"
    assert await playing.heard("stop", TAB) == "Okay, that's enough for now. That's 0 out of 1."
    assert not referee.asked


async def test_true_or_false(hass: HomeAssistant, referee: Referee) -> None:
    """One try, and what's really so afterwards."""
    playing = await _games(hass)
    playing.start("quiz", TAB, how_many=2)
    game = playing.playing[TAB]
    assert isinstance(game, games.Quiz)
    game.questions[0] = next(q for q in BANK.quiz if q.answer == "false")
    fact = game.questions[0].why
    referee.will_say("wrong", "Sorry.")
    said = await playing.heard("true", TAB)
    assert said == f"Sorry. It's false. {fact} {game.now.text}"
    game.questions[1] = game.questions[0]
    assert await playing.heard("skip", TAB) == f"It's false. {fact} That was the last one. That's 0 out of 2."


async def test_not_for_the_game(hass: HomeAssistant, referee: Referee, freezer: FrozenDateTimeFactory) -> None:
    """What has nothing to do with it goes on to her, talk among themselves is let go by, and with her model away
    she's asked the usual way.
    """
    playing = await _games(hass)
    playing.start("quiz", TAB)
    referee.will_say("something_else")
    assert await playing.heard("turn on the kitchen light", TAB) is None
    referee.will_say("not_an_answer")
    assert await playing.heard("no wait, mom, I wanted to say it", TAB) == games.LISTENING_ON
    referee.answers = [None]
    assert await playing.heard("Timbuktu", TAB) is None
    referee.will_say("not_an_answer", "That's a bit dramatic.")  # a wrong answer all the same
    assert (await playing.heard("a ghost", TAB) or "").startswith("That's a bit dramatic. ")
    # The same through a tool call can't be about something else, and is never silent.
    game = playing.playing[TAB]
    referee.will_say("something_else")  # not offered then, so no answer
    assert await playing.turn("Timbuktu", TAB) == f"I didn't catch that. {game.question}"
    assert "something_else" not in referee.asked[-1]
    playing.can.clear()  # a voice satellite has to be told something
    referee.will_say("not_an_answer")
    assert await playing.heard("hmm, wait", TAB) == f"Take your time. {game.question}"
    # Somebody else's room, and later on.
    assert await playing.heard("skip", "other") is None and playing.for_display("other") is None
    freezer.tick(games.WAITS_MINUTES * 60 + 1)
    assert await playing.heard("skip", TAB) is None and playing.for_display(TAB) is None
    assert "The game you're playing" in (playing.context(TAB) or "")
    assert await playing.turn("go on", TAB) == game.question and playing.for_display(TAB) is not None
    freezer.tick(games.KEPT_MINUTES * 60 + 1)
    assert playing.context(TAB) is None
    with pytest.raises(GameError):
        await playing.turn("go on", TAB)
    with pytest.raises(GameError):
        playing.stop(TAB)


async def test_nothing_is_asked_twice(hass: HomeAssistant, referee: Referee) -> None:
    """Until everything was, and then it starts again; a topic she has nothing about is said, not made up."""
    playing = await _games(hass)
    hard = [q.text for q in BANK.riddles if q.level == "hard"]
    asked: list[str] = []
    for _ in range(2):
        playing.start("riddles", TAB, level="hard", how_many=5)
        game = playing.playing[TAB]
        assert isinstance(game, games.Quiz)
        asked += [q.text for q in game.questions]
    assert sorted(asked) == sorted(hard)
    playing.start("riddles", TAB, level="hard", how_many=5)
    assert len([a for a in playing.asked if a in hard]) == 5
    with pytest.raises(GameError, match="animals, nature and space"):
        playing.start("quiz", TAB, about="stamp collecting")
    playing.start("quiz", TAB, about="space")
    playing.start("quiz", TAB, about="anything")
    await playing.async_stop()
    saved = await playing._store.async_load()
    assert saved is not None and saved["asked"] == playing.asked[-games.KEPT_ASKED :]


# ---- Twenty questions ---------------------------------------------------------------------------------


async def test_she_thinks_of_something(hass: HomeAssistant, referee: Referee) -> None:
    """Her model answers, the count and the end are the game's, and what it is never slips out."""
    playing = await _games(hass)
    said = playing.start("twenty_questions", TAB)
    game = playing.playing[TAB]
    assert isinstance(game, games.SheThinks) and said.endswith("What's your first question?")
    game.thing = next(t for t in BANK.things if t.name == "elephant")
    assert "elephant" in (playing.context(TAB) or "") and "elephant" not in json.dumps(playing.for_display(TAB))
    referee.will_say("yes")
    said = await playing.heard("Is it an animal?", TAB)
    assert said is not None and said.startswith("Yes. ") and said.endswith("?")
    assert game.log == ["Is it an animal? Yes"] and game.where() == "19 questions left"
    referee.will_say("not_yes_or_no")
    said = await playing.heard("what color is it", TAB)
    assert said is not None and said.startswith("I can only say yes or no") and game.asked == 1
    assert (await playing.heard("hint", TAB) or "").startswith("It's an animal.")
    referee.will_say("hint", "It never forgets an elephant.")
    assert (await playing.heard("hint", TAB) or "").startswith("It starts with the letter E.")
    referee.will_say("hint", "It's no good at hide and seek.")
    game.hints = 1
    assert (await playing.heard("no idea", TAB) or "").startswith("It's no good at hide and seek.")
    referee.will_say("right", "Took you long enough.")
    said = await playing.heard("is it an elephant", TAB)
    assert said == "Yes, it's an elephant! Took you long enough. That took 2 questions."
    # By another name, which her model hears.
    playing.start("twenty_questions", TAB)
    referee.will_say("guessed")
    assert "That took one question." in (await playing.heard("the thingy with the thing", TAB) or "")


async def test_twenty_is_twenty(hass: HomeAssistant, referee: Referee) -> None:
    """After the twentieth she says what it was; giving up and stopping do too."""
    playing = await _games(hass)
    playing.start("twenty_questions", TAB, ["Sam", "Alex"], level="easy")
    game = playing.playing[TAB]
    assert isinstance(game, games.SheThinks) and game.question.startswith("Sam: ")
    game.thing = book.Thing(("popcorn",), "food", "easy")
    said = ""
    for number in range(20):
        referee.will_say("no")
        said = await playing.heard(f"is it number {number}", TAB) or ""
        if number == 14:
            assert "5 left." in said and "Alex: " in said
        if number == 18:
            assert "make it a guess" in said
    assert "It was popcorn." in said and game.over == "lost"
    for name, ending in ((("Eiffel Tower",), "the Eiffel Tower"), (("dog",), "a dog"), (("owl",), "an owl")):
        playing.start("twenty_questions", TAB, level="hard")
        game = playing.playing[TAB]
        assert isinstance(game, games.SheThinks)
        game.thing = book.Thing(name, "things out there", "hard")
        assert (await playing.heard("we give up", TAB) or "").startswith(f"It was {ending}.")
    playing.start("twenty_questions", TAB)
    assert "20 questions left" in (await playing.heard("score", TAB) or "")
    assert "by the way" in playing.stop(TAB)


async def test_she_guesses_theirs(hass: HomeAssistant, referee: Referee) -> None:
    """She asks one thing at a time, never the same twice, and wins when a guess is right."""
    playing = await _games(hass)
    said = playing.start("guess_theirs", TAB)
    game = playing.playing[TAB]
    assert isinstance(game, games.TheyThink) and said.endswith("Have you got one?")
    assert await playing.heard("no", TAB) == "Take your time. Have you got one?"
    assert game.where() == "Think of something"
    assert await playing.heard("yes", TAB) == "Is it alive?" and game.asked == 1
    referee.answers.append("Hmm, let me see. ASK: Does it have four legs?")
    assert await playing.heard("yes it is", TAB) == "Does it have four legs?"
    referee.answers.append("ASK: Is it alive?")  # asked before: one of her own instead
    assert await playing.heard("nope", TAB) == "Could you find it inside a house?"
    assert await playing.heard("what was the question", TAB) == "Could you find it inside a house?"
    assert await playing.heard("hint", TAB) == "I'm the one guessing. Could you find it inside a house?"
    referee.answers.append("ASK: Is it bigger than a shoebox?")
    assert await playing.heard("skip", TAB) == "Is it bigger than a shoebox?" and game.before[-2][1] == "unsure"
    referee.will_say("yes")
    referee.answers.append("GUESS: Is it a parrot?")
    assert await playing.heard("well we have one in the kitchen", TAB) == "Is it a parrot?" and game.guess
    assert (await playing.heard("score", TAB) or "").startswith("I've asked")
    said = await playing.heard("yes!", TAB)
    assert said is not None and said.startswith("Ha! Got it") and game.over == "won"
    assert game.log[-1] == "✓ Is it a parrot?"


async def test_she_gives_up(hass: HomeAssistant, referee: Referee) -> None:
    """After twenty she asks what it was, and takes it well."""
    playing = await _games(hass)
    playing.start("guess_theirs", TAB)
    game = playing.playing[TAB]
    said = ""
    for _ in range(21):
        said = await playing.heard("yes", TAB) or ""
    assert said.endswith("I give up. What was it?") and "What was it?" in game.question
    referee.will_say("told", "A spatula. Of course it was.")
    assert await playing.heard("it was a spatula", TAB) == "A spatula. Of course it was."
    playing.start("guess_theirs", TAB)
    referee.will_say("something_else")
    assert await playing.heard("turn the light on", TAB) is None
    referee.will_say("not_an_answer")
    assert await playing.heard("what should we take", TAB) == games.LISTENING_ON
    assert await playing.heard("banana bread", TAB) is None  # her model is away
    referee.will_say("no")
    assert await playing.heard("hold on a second", TAB) == "Take your time. Have you got one?"
    assert (await playing.heard("stop", TAB) or "").startswith("Okay")


# ---- The animal chain ----------------------------------------------------------------------------------


async def test_the_animal_chain(hass: HomeAssistant, referee: Referee) -> None:
    """The last letter goes on, nothing comes twice, three misses in a row end it, and the longest is kept."""
    playing = await _games(hass)
    said = playing.start("animal_chain", TAB)
    game = playing.playing[TAB]
    assert isinstance(game, games.Chain) and len(game.said) == 1 and game.said[0].capitalize()[1:] in said
    game.said, game.letter, game.question = ["tiger"], "r", "An animal that starts with R?"
    said = await playing.heard("um, a rabbit", TAB) or ""
    assert said.startswith("Rabbit, good. ") and game.said[:2] == ["tiger", "rabbit"]
    assert game.said[2][0] == "t" and said.endswith(f"An animal that starts with {game.letter.upper()}?")
    assert game.log == game.said[1:] and game.where() == "3 animals"
    # One she doesn't know, but her model does.
    game.letter = "q"
    referee.will_say("animal", "a quetzal")
    said = await playing.heard("ketsal", TAB) or ""
    assert "Quetzal, good." in said and "quetzal" in game.said
    game.letter = "b"
    assert (await playing.heard("rabbit", TAB) or "").startswith("We've had rabbit already.")
    assert (await playing.heard("cat", TAB) or "").startswith("Cat starts with C.")
    referee.will_say("not_an_animal")
    said = await playing.heard("bicycle", TAB) or ""
    assert "three misses" in said and f"{len(game.said)} animals." in said
    assert playing.best_chain == len(game.said) and game.over == "lost"
    # Their next one says how it compares.
    playing.start("animal_chain", TAB)
    game = playing.playing[TAB]
    assert isinstance(game, games.Chain)
    assert f"Your longest was {playing.best_chain}." in (await playing.heard("score", TAB) or "")
    assert (await playing.heard("hint", TAB) or "").startswith("There's one that starts with")
    for _ in range(2):
        assert (await playing.heard("pass", TAB) or "").startswith("I'll do that one for you.")
    assert "three misses" in (await playing.heard("pass", TAB) or "")


async def test_the_chain_ends(hass: HomeAssistant, referee: Referee) -> None:
    """When she's out of animals they win; a letter with nothing left gives way to the one before."""
    playing = await _games(hass)
    playing.start("animal_chain", TAB, level="easy")
    game = playing.playing[TAB]
    assert isinstance(game, games.Chain)
    game.said, game.letter = ["elf"], "f"
    said = await playing.heard("fox", TAB) or ""
    assert "Nothing much starts with X, so it's O." in said
    game.said, game.letter = ["penguin"], "h"
    said = await playing.heard("hen", TAB) or ""  # nothing easy with an N
    assert "I've got nothing. You beat me." in said and game.over == "won"
    playing.start("animal_chain", TAB)
    game = playing.playing[TAB]
    assert isinstance(game, games.Chain)
    game.said, game.letter = [a for a in BANK.animals if a != "ant"], "a"
    assert "nothing's left after that" in (await playing.heard("ant", TAB) or "")
    playing.start("animal_chain", TAB)
    game = playing.playing[TAB]
    assert isinstance(game, games.Chain)
    letters = [a for a in BANK.animals if a not in ("cat", "tiger")]
    game.said, game.letter = letters, "c"
    assert "there's nothing left after that" in (await playing.heard("cat", TAB) or "") and game.over == "done"
    playing.start("animal_chain", TAB)
    referee.will_say("something_else")
    assert await playing.heard("what time is it", TAB) is None
    referee.will_say("not_an_answer")
    assert await playing.heard("mom, what starts with that", TAB) == games.LISTENING_ON
    referee.will_say("animal", "")
    assert (await playing.heard("blub", TAB) or "").startswith("I don't think that's an animal.")
    assert (await playing.turn("blub", TAB)).startswith("I didn't catch that.")
    assert playing.stop(TAB).startswith("Okay, that's enough for now.")


# ---- Spoken to her --------------------------------------------------------------------------------------


async def _tool(hass: HomeAssistant, device_id: str | None, **args: Any) -> Any:
    """Her model calling play_game on that device."""
    api = await llm.async_get_api(hass, "lena", llm.LLMContext("test", Context(), "en", "conversation", device_id))
    return await api.async_call_tool(llm.ToolInput(tool_name="play_game", tool_args=args))


async def test_her_tool(hass: HomeAssistant, referee: Referee) -> None:
    """Starts one, passes on a turn for an agent that has no other way, and ends it; the rest is an error she can
    pass on.
    """
    playing = await _games(hass)
    result = await _tool(hass, None, action="start", game="quiz", how_many=2)
    game = playing.playing[""]
    assert isinstance(game, games.Quiz) and result.data["say"].endswith(game.now.text)
    second = game.questions[1].text
    result = await _tool(hass, None, action="turn", said=game.now.answer)
    assert result.data["say"].endswith(second)
    assert "enough for now" in (await _tool(hass, None, action="stop")).data["say"]
    result = await _tool(hass, None, action="stop")
    assert result.error and "no game" in result.data["error"]


async def test_spoken_turns_skip_her_agent(hass: HomeAssistant) -> None:
    """With a game on, what's said goes to it and her agent isn't asked; something else gets her whole self, who knows
    about the game; and the conversation has all of it.
    """
    model = Model(
        ("play_game", {"action": "start", "game": "quiz", "how_many": 2}),
        "Here we go. The question?",
        '{"what": "right", "say": "Nicely done."}',
        '{"what": "something_else", "say": ""}',
        "The light's on.",
        '{"what": "right", "say": "And that too."}',
    )
    server(hass, model, her_agent())
    await setup_with_assist(hass)
    core = loaded_core(hass)
    assert core is not None
    result = await say(hass, "let's play a quiz with two questions")
    talk = result.conversation_id
    game = core.games.playing[""]
    assert isinstance(game, games.Quiz)
    result = await say(hass, game.now.answer, talk)
    first, second = game.questions
    assert spoken(result) == " ".join(filter(None, ("Nicely done.", first.why, second.text)))
    assert result.continue_conversation  # a voice satellite listens again
    assert "tools" not in model.asked[2]
    result = await say(hass, "turn the light on", talk)
    assert spoken(result) == "The light's on."
    asked = model.asked[4]
    assert "The game you're playing" in asked["messages"][0]["content"] and "tools" in asked
    assert [m["content"] for m in asked["messages"] if m["role"] == "user"][-1] == "turn the light on"
    result = await say(hass, game.now.answer, talk)
    assert "That's all 2 of them right!" in spoken(result) and hass.states.get(TALKING) is not None


async def test_a_call_for_help_is_no_answer(hass: HomeAssistant, referee: Referee) -> None:
    """An emergency goes before any game."""
    server(hass, Model(), her_agent())
    playing = await _games(hass)
    playing.start("quiz", None)
    result = await say(hass, "help me")
    assert "I'm calling everyone's phones" in spoken(result)
    assert loaded_core(hass).emergency.incident is not None  # type: ignore[union-attr]
