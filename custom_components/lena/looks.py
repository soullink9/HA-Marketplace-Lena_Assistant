"""What she knows of her own looks: the line in her context that tells her what her 3D figure looks like, what it wears
right now and where it can be seen.

Without it her model takes it that she has no body, which is right only while no display has her figure switched on, and
then nothing is said here. It's one figure for the whole house (whereabouts.py), so once she has one, she has it wherever
somebody talks to her, and she knows whether they can see her there or where she is instead.

Her clothes are what the displays were last told she wears (figure.told), which each of them asks every minute, so she
says what's really on the screen. The words for them are in CLOTHES, one entry for every outfit that comes with Lena. Of a
model or an outfit of the household's own nobody knows here what it looks like, and she's told that too, rather than left
to make something up.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING, NamedTuple

from homeassistant.core import HomeAssistant, callback

from .replies import as_dict
from .whereabouts import Screen

if TYPE_CHECKING:
    from .core import LenaCore  # core.py loads this module

HERSELF = "You have long, silvery lavender hair, pointed ears, fair skin with rosy cheeks and gray-brown eyes, and you go barefoot."
WINGS = "On your back are big butterfly wings in shimmering teal, purple and pink, full of sparkles, and you fly."
NO_WINGS = "You've left your wings off there, so you walk, hop and climb instead of flying."


class Clothes(NamedTuple):
    """An outfit in words, and why she'd have it on (wardrobe.py)."""

    what: str
    why: str


# By the name of the outfit's file.
CLOTHES = {
    "fairy-dress": Clothes(
        "your fairy dress: a pink bodice with blue-violet flowers and a short skirt of see-through petals",
        "it's what you wear on most days",
    ),
    "pajamas": Clothes(
        "your pajamas: a dark, short-sleeved top and white shorts with a gray pattern and a drawstring",
        "it's night, or you're that tired",
    ),
    "ocean-swimming": Clothes(
        "your swimsuit: a light blue two-piece with little silver chains and a sheer wrap around your hips",
        "a day with swimming or the beach is on the house's calendar today",
    ),
    "new-years-eve": Clothes(
        "your New Year's dress: layers of black and champagne petals with gold twigs and hanging crystal drops",
        "it's New Year's Eve or New Year's Day",
    ),
    "valentines-day": Clothes(
        "your Valentine's dress: red and pink petals, with dark red drops hanging from the shoulders",
        "it's Valentine's Day",
    ),
    "st-patricks-day": Clothes(
        "your St. Patrick's dress: green leaves, some of them gold lace, with clovers and little white flowers",
        "it's St. Patrick's Day",
    ),
    "easter": Clothes("your Easter dress: petals in pale lilac, pink, yellow and green", "it's Easter"),
    "memorial-day": Clothes(
        "your Memorial Day dress: red, white and dark blue petals with red poppies at the shoulders and the waist",
        "it's Memorial Day",
    ),
    "independence-day": Clothes(
        "your Fourth of July dress: ragged petals, blue on one side, white in the middle and red on the other",
        "it's Independence Day",
    ),
    "halloween": Clothes(
        "your Halloween gown: long, black and dark red, all tatters, and it trails on the floor", "it's Halloween"
    ),
    "thanksgiving": Clothes(
        "your Thanksgiving dress: orange and gold, like a heap of fall leaves", "it's Thanksgiving"
    ),
    "christmas": Clothes(
        "your Christmas dress: dark red and white petals with holly leaves and red berries", "it's Christmas"
    ),
    "woodland": Clothes(
        "your woodland dress: creamy white petals with a belt of pale gold twigs", "you like it now and then in spring"
    ),
    "sunburst": Clothes(
        "your sunburst dress: fiery orange petals on one side and deep blue ones on the other",
        "you like it now and then in summer",
    ),
    "forest": Clothes(
        "your forest dress: moss green leaves with loose, draped sleeves", "you like it now and then in fall"
    ),
}

CLOSET = (
    "What you wear goes by the hour and the day: pajamas for the night, a swimsuit for days at the water, a dress of its own "
    "for the holidays, others now and then with the seasons. So you can't change because someone asks; say so instead of "
    "promising it."
)

HOW_TO_SAY = (
    "When someone asks about you or your looks, or says something about them, answer from this in your own words, with a "
    "detail or two rather than all of it. Never say that you have no body, form or looks. You're tiny and on a screen, "
    "though, so you still can't touch, carry or taste anything in the house. Otherwise don't bring your looks up."
)


@dataclass(frozen=True)
class Shown:
    """What the displays have to show of her: whether that's the model that comes with Lena, what it wears when its clothes
    are its own, and whether those came with Lena too.
    """

    ours: bool
    outfit: str | None = None
    our_outfit: bool = False


@dataclass(frozen=True)
class Kept:
    """What a display says of her figure while it's switched on there."""

    wings: bool
    stays: bool  # a second one of her is always on it, wherever she is


class Looks:
    """What she looks like at the moment, and which displays she's switched on for. Nothing is kept over a restart: every
    display says it again.
    """

    def __init__(self, hass: HomeAssistant, core: LenaCore) -> None:
        """She has no looks until a display has them."""
        self.hass = hass
        self.core = core
        self.shown: Shown | None = None  # None while there's nothing to show
        self.displays: dict[str, Kept] = {}  # by device, those she's switched on for

    @callback
    def report(self, device_id: str, figure: object) -> None:
        """What a display says of her figure ({"wings", "stays"}); anything else means that it hasn't got her."""
        if isinstance(figure, dict):
            said = as_dict(figure)
            self.displays[device_id] = Kept(wings=said.get("wings") is not False, stays=said.get("stays") is True)
        else:
            self.displays.pop(device_id, None)

    @callback
    def context(self, device_id: str | None) -> str:
        """Her context on her looks, for somebody who talks to her through this device; "" while no display has her."""
        screens = self.core.whereabouts.screens  # those that could show her now: a phone says so before it reports
        if self.shown is None or not (self.displays or screens):
            return ""
        at, where = self._where(device_id)
        parts = [
            "## What you look like\nYou have a body of your own: you're a little fairy, about an inch tall, who lives on the "
            f"displays in this house. {where}"
        ]
        if self.shown.ours:
            parts.append(HERSELF)
            if kept := self.displays.get(at or ""):
                parts.append(WINGS if kept.wings else NO_WINGS)
        else:
            parts = [
                "## What you look like\nYou have a body of your own: a little figure, about an inch tall, that lives on the "
                f"displays in this house. {where}",
                "The household gave you these looks, and you don't know them in detail: say so when someone asks, and "
                "don't make anything up.",
            ]
        parts.append(self._clothes(self.shown))
        parts.append(HOW_TO_SAY)
        return " ".join(part for part in parts if part)

    def _where(self, device_id: str | None) -> tuple[str | None, str]:
        """The display she's on, for whoever talks to her through this device, and that in words."""
        whereabouts = self.core.whereabouts
        kept = self.displays.get(device_id or "")
        if kept and kept.stays:
            return device_id, "They can see you on the display they're talking to you on."
        if whereabouts.hidden is not None:  # hide and seek: not even a hint
            return None, ""
        on: Screen | None = whereabouts.screens.get(whereabouts.to or "")
        if on is None or not on.shows:
            return None, "You're out of sight at the moment."
        if on.device_id == device_id:
            return device_id, "They can see you on the display they're talking to you on."
        area_id, room = self.core.area_of(on.device_id)
        if area_id and area_id == self.core.area_of(device_id)[0]:
            return on.device_id, "They can see you on the display in the room they're talking to you in."
        place = f"on the display in the {room}" if room else "on another display"
        return (
            on.device_id,
            f"Right now you're {place}, so that's where they can see you, not where they're talking to you.",
        )

    @staticmethod
    def _clothes(shown: Shown) -> str:
        """What she has on, and why."""
        if shown.outfit is None:
            return ""
        clothes = CLOTHES.get(shown.outfit) if shown.our_outfit else None
        if clothes is None:
            return (
                f"You're wearing something the household gave you, called \"{shown.outfit.replace('-', ' ')}\". That's all you "
                "know of it."
            )
        return f"You're wearing {clothes.what}. That's because {clothes.why}. {CLOSET}"
