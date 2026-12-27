"""The many ways of asking Lena to put something on a screen, or to take it off again (opening.py does it).

"Bring up the back yard camera", "can you show me the driveway", "back yard camera please", "let me see what's going on out
back", "stop showing the camera": the same few wishes in many words. Plain rules read them, so it takes no model, works
while her AI server is down, and can be checked sentence by sentence (tests/home-assistant/tests/test_opening.py).

They only say yes to a whole sentence. Whatever is left over that isn't the name of something she can show makes it an
ordinary thing to say to her, so "open the garage door" or "show me the weather" never opens a screen. How sure the words
are is kept too (Wish.firm): "show me the back yard" can only be about a screen, while "open the back yard" may be a gate,
so that one needs the word camera, or dashboard, in it.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from difflib import SequenceMatcher
import re

from .gamebook import plain

SHOW, CLOSE, BACK, NEXT, PREVIOUS, OTHER = "show", "close", "back", "next", "previous", "other"

MOST_WORDS = 20  # longer than this, it's a story about a camera rather than a wish

# Said before and after a wish, and no part of it.
_BEFORE = re.compile(
    r"^(?:(?:hey|hi|hello|ok|okay|alright|lena|please|um+|uh+|so|and|then|now|actually|no|yes|yeah|oh|well|just|quickly|maybe|"
    r"instead|go ahead and|would you mind|you can|"
    r"(?:can|could|would|will) you(?: please| just| maybe)?|(?:id|i would|we would|wed) (?:like|love) you to|"
    r"(?:i|we) (?:want|need) you to|"
    r"is it possible to|are you able to|do you think you could)\s+)+"
)
_AFTER = re.compile(
    r"(?:\s+(?:please|lena|for me|for us|now|right now|real quick|real fast|quickly|quick|again|instead|thanks|thank you|then|"
    r"if you can|if you could|would you|will you|could you|can you|for a (?:second|minute|moment|bit)|"
    r"on (?:the|my|your|this) screen|on screen|here|on here|over here|"
    r"on this (?:1|one|tablet|display|screen|tv|television|phone)))+$"
)

# "Would you mind showing me the driveway?"
_DOING = {
    "showing": "show", "bringing": "bring", "pulling": "pull", "putting": "put", "opening": "open", "closing": "close",
    "switching": "switch", "taking": "take", "displaying": "display", "changing": "change", "hiding": "hide", "getting": "get",
}  # fmt: skip

# "Can you see the back yard?", "keep an eye on the driveway": she's to look, not to show it (look_at_camera).
_LOOK = re.compile(
    r"\b(?:(?:can|could|do|did) you see|(?:can|could|would|will) you (?:watch|check|look)|keep an eye)\b"
)
# What can only mean a screen, whatever comes after it: "show me the back yard".
_FIRM = re.compile(
    r"^(?:show(?: me| us| everyone| everybody)?|display|view|"
    r"(?:bring|pull|put|throw|get|pop|call|load)(?: me| us)? up(?: for me)?|"
    r"(?:let me|let us|lets|(?:can|could|may) (?:i|we)|(?:id|i would|wed|we would) (?:like|love) to|(?:i|we) (?:want|need) to|"
    r"(?:i|we) wanna) (?:see|view|watch|look at|(?:take|have|get) a (?:quick )?look at)|"
    r"give me a (?:look at|view of)|take me to|"
    r"(?:switch|change|flip|move|turn) the (?:cameras?|camera view|feed)(?: over| back)? to)\s+"
)
# "Bring the back yard up": the same, with "up" further on.
_FIRM_UP = re.compile(r"^(?:bring|pull|put|throw|get|pop|call|load)(?: me| us)? (?P<rest>.+)$")
# What can as well mean something in the house ("open the garage", "put on the kitchen light"): it takes a word that says
# it's about a screen.
_LOOSE = re.compile(
    r"^(?:open(?: up)?|put on|put|bring me|bring|pull|get me|get|give me|start|play|stream|launch|load|go(?: back)? to|go|"
    r"return to|back to|(?:switch|change|flip|move|turn)(?: it| that| this| over| back| the (?:camera|cameras|view|picture|screen))? to|"
    r"select|pick|choose|try|how about|what about|i want|i need|we want|see|watch|send|move|cast|throw|share|mirror)\s+"
)
# Unless it says onto which screen: "put the driveway on the living room TV".
_ONTO_A_SCREEN = re.compile(
    r"^(?:put|send|move|cast|throw|share|mirror|see|i want|i need|we want)\s.+\s(?:on|onto|to)\s.*"
    r"\b(?:tv|television|telly|tablet|display|screen|shield)\b"
)
# With a camera on the screen, these are about which one: "switch to the front door", "what about the driveway?".
_SWITCH = re.compile(
    r"^(?:go(?: back)? to|(?:switch|change|flip|move|turn)(?: it| that| this| over| back| the (?:camera|cameras|view|picture|screen))? to|"
    r"back to|select|pick|choose|try|how about|what about|i meant|i want)\s+"
)
# "What's going on out back?": shown when it's clearly a camera's name, else her model has the answer.
# "Show me who's at the front door" is one too; without the "show me", she's to tell (look_at_camera).
_LOOK_THERE = re.compile(
    r"^(?:(?:show me|let me see|show us|lets see) )?whats (?:going on|happening)(?: (?:in|at|on|by|over|around))?\s+|"
    r"^(?:show me|let me see|show us|lets see|bring up) (?:whos|who is|whats|what is) (?:(?:in|at|on|by|over|around)\s+|(?=out ))"
)
# "Turn on the slideshow": only for what isn't a thing in the house.
_TURN_ON = re.compile(r"^(?:turn|switch) on\s+")

_OFF = r"(?:down|away|off(?: (?:of )?(?:the|my|this) screen| screen)?)"
_CLOSE = (
    # The words before what's to go, and whether they're only ever about a screen.
    (re.compile(r"^(?:stop|quit) (?:showing|displaying|playing|streaming)(?: me| us)?(?: (?P<x>.+))?$"), True),
    (
        re.compile(
            r"^(?:i|we) (?:dont|do not) (?:want|need) (?:to see )?(?P<x>.+?)(?: up)?(?: any ?more| any longer)$"
        ),
        True,
    ),
    (re.compile(r"^(?:im|we are|were|i am) (?:done|finished) (?:with|looking at|watching) (?P<x>.+)$"), True),
    (re.compile(r"^(?:thats|that is) enough (?:of )?(?P<x>.+)$"), True),
    (
        re.compile(r"^(?:no more|enough of|done with|get out of|exit out of|back out of|minimi[sz]e|exit) (?P<x>.+)$"),
        True,
    ),
    (re.compile(rf"^take (?P<x>.+?) {_OFF}$"), True),
    (re.compile(r"^(?:take|get) (?P<x>.+? (?:off|from) .+)$"), True),
    (
        re.compile(
            r"^(?:get rid of|take down|put away|close out of|close down|hide|dismiss|clear|remove|leave) (?P<x>.+)$"
        ),
        True,
    ),
    (re.compile(r"^(?:close|shut|stop|end|quit) (?P<x>.+?)(?: down)?$"), False),
    (re.compile(r"^(?:turn|switch|shut) off (?P<x>.+)$"), False),
    (re.compile(r"^(?:turn|switch|shut|put) (?P<x>.+?) (?:off|away|down)$"), False),
)
_JUST_CLOSE = {"close", "exit", "stop showing", "hide", "dismiss", "go away", "stop"}
_GO_BACK = {"go back", "back", "back up", "go back 1", "previous screen", "back please", "go back a screen"}
# What's on the screen, without saying what it is.
IT = {
    "it", "this", "that", "them", "these", "those", "this one", "that one", "this 1", "that 1", "everything",
    "the screen", "this screen", "the view", "this view", "that view", "the page", "this page", "that page", "the video",
    "that video", "this video", "whats on the screen", "the picture", "that picture", "this picture",
}  # fmt: skip

_THE = re.compile(r"^(?:(?:the|my|our|your|a|an|that|this|those|these|some|all|every|of|me|us|both)\s+)+")
# Words that make it a camera on their own, and those that only go along with one.
CAMERA_WORDS = {"camera", "cameras", "cam", "cams", "cctv", "feed", "feeds"}
_WITH_CAMERA = CAMERA_WORDS | {
    "live", "view", "views", "stream", "streams", "livestream", "video", "videos", "footage", "picture", "image", "grid",
    "wall", "security", "surveillance", "house", "home", "mode", "viewer", "screen", "page",
}  # fmt: skip
_BETWEEN = {
    "in",
    "at",
    "on",
    "by",
    "from",
    "of",
    "for",
    "near",
    "over",
    "the",
    "my",
    "our",
    "a",
    "sees",
    "what",
    "to",
    "facing",
}
_THEN = {
    "recording",
    "recordings",
    "clip",
    "clips",
    "yesterday",
    "earlier",
    "history",
    "last",
    "ago",
    "night",
    "recorded",
}
# Out back and out front, for a camera called anything with back or front in it.
_OUT = {
    "out back": "back", "out the back": "back", "out in back": "back", "behind the house": "back", "back outside": "back",
    "out front": "front", "out the front": "front", "out in front": "front", "in front of the house": "front",
    "front of the house": "front", "back of the house": "back", "outside in front": "front", "outside in back": "back",
}  # fmt: skip

_ANOTHER = re.compile(
    r"^(?:(?:show|give|bring|pull|put|let|see|try|go|switch|change|flip|move|turn|open|get|to|me|us|up|on|see|back|the|a|an|"
    r"cameras?|over)\s+)*(?P<which>next|previous|other|another|different|something else|1 before|prior|last)"
    r"(?: (?:camera|cameras|1|cam|feed|view|picture|angle|before))?$"
)
_SWITCH_CAMERAS = {"switch cameras", "change cameras", "switch camera", "change camera", "change the camera", "switch the camera",
                   "wrong camera", "not that 1", "not that camera", "thats the wrong camera", "thats the wrong 1"}  # fmt: skip

_ORDER = {"first": 0, "1st": 0, "second": 1, "2nd": 1, "third": 2, "3rd": 2, "fourth": 3, "4th": 3, "last": -1}


@dataclass(frozen=True)
class Wish:
    """What somebody wants of a screen."""

    do: str  # SHOW, CLOSE, BACK, NEXT, PREVIOUS or OTHER (another camera than this one)
    what: str = ""  # what to show or close, in their words, without "the": "back yard camera on the living room tv"
    firm: bool = False  # the words can only be about a screen, so a camera's name is enough
    quiet: bool = False  # a question her model could answer as well: only when it's clear what to show
    bare: bool = False  # nothing but a name, which is an answer to a question as easily as a wish
    over: bool = False  # "switch it to the TV": may as well say where as what
    turn_on: bool = False  # "turn on": never for a camera, which may have a switch of its own


def tidy(said: str) -> str:
    """What was said in small words, without the politeness around it."""
    text = re.sub(r"\bmind (\w+ing)\b", lambda m: f"mind {_DOING.get(m[1], m[1])}", plain(said))
    while True:
        shorter = _AFTER.sub("", _BEFORE.sub("", f"{text} ").strip())
        if shorter == text:
            return text
        text = shorter


def without_the(words: str) -> str:
    """ "the back yard" is "back yard". The "this" in "this on the TV" stays: it's what's to go there."""
    bare = _THE.sub("", f"{words} ").strip()
    return words if not bare or bare.startswith(("on ", "to ", "in ")) else bare


def wish(said: str, cameras_up: bool = False, something_up: bool = False) -> Wish | None:
    """What somebody asks of a screen, or None for anything else. What's on the screen already counts: with a camera up
    ([cameras_up]) "the front door" and "a different one" say enough, and "close it" needs something to close.
    """
    text = tidy(said)
    if not text or len(text.split()) > MOST_WORDS or _LOOK.search(plain(said)):
        return None
    # "On the living room TV, show me the front door."
    if turned := re.match(
        r"^(?P<where>(?:on|in) (?:the |my |our )?.+?) (?P<ask>(?:show|bring|pull|put|open|display)\b.+)$", text
    ):
        text = f"{turned['ask']} {turned['where']}"
    if cameras_up and (other := _another(text)):
        return Wish(other)
    if closing := _closing(text, cameras_up, something_up):
        return closing
    if match := _LOOK_THERE.match(text):
        return Wish(SHOW, without_the(text[match.end() :]), firm=True, quiet=True)
    if match := _FIRM.match(text):
        return Wish(SHOW, without_the(text[match.end() :]), firm=True, over=match[0].endswith(" to "))
    if (match := _FIRM_UP.match(text)) and " up" in f" {match['rest']}":
        rest = re.sub(r"\bup\b\s*", "", match["rest"], count=1).strip()
        return Wish(SHOW, without_the(rest), firm=True)
    if cameras_up and (match := _SWITCH.match(text)):
        return Wish(SHOW, without_the(text[match.end() :]), firm=True, over=match[0].endswith(" to "))
    if match := _TURN_ON.match(text):
        return Wish(SHOW, without_the(text[match.end() :]), turn_on=True)
    if match := _LOOSE.match(text):
        return Wish(SHOW, without_the(text[match.end() :]), firm=bool(_ONTO_A_SCREEN.match(text)))
    # Nothing but the name of it: "back yard camera", and with a camera up "the front door".
    return Wish(SHOW, without_the(text), firm=cameras_up, bare=not something_up)


def _another(text: str) -> str | None:
    """Which camera after this one: the next, the one before, or just another."""
    if text in _SWITCH_CAMERAS:
        return OTHER
    if (match := _ANOTHER.match(text)) is None:
        return None
    which = match["which"]
    if which == "next":
        return NEXT
    return PREVIOUS if which in ("previous", "1 before", "prior", "last") else OTHER


def _closing(text: str, cameras_up: bool, something_up: bool) -> Wish | None:
    """Taking it off the screen. "Close the garage" never is, and "turn off the camera" only while one is on the screen: it
    may have a switch in the house.
    """
    if something_up and text in _GO_BACK:
        return Wish(BACK)
    if something_up and text in _JUST_CLOSE:
        return Wish(CLOSE)
    for pattern, firm in _CLOSE:
        if (match := pattern.match(text)) is None:
            continue
        thing = match["x"]
        if thing is None or thing in IT:
            # "Turn it off" may as well be the light they just talked about: her model knows.
            return Wish(CLOSE) if something_up and not text.startswith(("turn", "switch", "shut")) else None
        if re.match(r"(?:it|this|that) (?:on|in|off|from) ", thing):
            return Wish(CLOSE, thing, firm=firm)
        off = text.startswith(("turn", "switch", "shut", "stop", "end", "quit")) and not firm
        thing = without_the(thing)
        if is_camera(thing) and (cameras_up or not off):
            return Wish(CLOSE, thing, firm=firm)
        if not is_camera(thing) and (firm or something_up):
            return Wish(CLOSE, thing, firm=firm)
        return None
    return None


def is_camera(words: str) -> bool:
    """Whether the words say that it's a camera."""
    return bool(CAMERA_WORDS & set(words.split()))


def is_past(words: str) -> bool:
    """Whether it's about what a camera saw before, which isn't what she can show."""
    return bool(_THEN & set(words.split()))


def camera_name(words: str) -> str:
    """The name in "live feed from the back yard camera": "back yard". Empty when it's just the cameras."""
    if out := _OUT.get(words):
        return out
    kept = [w for w in words.split() if w not in _WITH_CAMERA]
    text = " ".join(kept)
    for said, means in _OUT.items():
        text = re.sub(rf"\b{said}\b", means, text)
    return " ".join(w for w in text.split() if w not in _BETWEEN)


def is_out(words: str) -> bool:
    """ "out back", which is as good as a camera's name when only one has back in it."""
    return words in _OUT


def _runs(words: list[str]) -> set[str]:
    """Every stretch of a name, written as one word: "back yard left" has "backyard" and "yardleft" in it."""
    return {"".join(words[a:b]) for a in range(len(words)) for b in range(a + 1, len(words) + 1)}


def _simple(words: str) -> list[str]:
    """A name to compare: without camera words (unless there's nothing else), and one or many alike."""
    kept = [w for w in plain(words).split() if w not in _WITH_CAMERA and w not in _BETWEEN]
    return [w.removesuffix("s") or w for w in kept or plain(words).split()]


def fits(asked: str, name: str) -> float:
    """How well a name fits what was asked, from 0 (not at all) to 3 (the very name). Written apart or as one word is the
    same ("back yard" is Backyard), part of the name will do, and a word heard slightly wrong counts a little.
    """
    want, has = _simple(asked), _simple(name)
    if not want or not has:
        return 0
    one, other = "".join(want), "".join(has)
    if one == other:
        return 3
    if one in _runs(has) or set(want) <= set(has):
        return 2
    if len(one) >= 5 and SequenceMatcher(None, one, other).ratio() >= 0.88:
        return 1
    return 0


def best(asked: str, names: Iterable[tuple[str, str]]) -> tuple[float, list[str]]:
    """What fits [asked] best among (its id, one of its names), and how well: more than one id when it's a tie."""
    scores: dict[str, float] = {}
    for key, name in names:
        scores[key] = max(scores.get(key, 0), fits(asked, name))
    top = max(scores.values(), default=0)
    return top, [key for key, score in scores.items() if score == top and top > 0]


def picked(said: str, names: list[str]) -> int | None:
    """Which of the names she just offered was meant: by name, or "the second one". None when it's neither."""
    text = without_the(tidy(said))
    for opener in (_FIRM, _SWITCH, _LOOSE):
        text = without_the(opener.sub("", f"{text} ").strip())
    text = re.sub(r"\s+(?:1|one)$", "", text)
    if text in _ORDER and _ORDER[text] < len(names):
        return _ORDER[text] % len(names)
    top, found = best(camera_name(text) or text, [(str(i), name) for i, name in enumerate(names)])
    return int(found[0]) if top and len(found) == 1 else None
