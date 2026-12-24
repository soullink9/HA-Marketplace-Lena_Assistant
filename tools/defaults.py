#!/usr/bin/env python3
"""Lena's default settings, kept in adjustments/defaults.env.

The file has one block per setting: a few comment lines, then the setting's line.

    # Displays › Wake word
    # Possible values: Hey Lena | Lena | Hey Jarvis
    # Current default: Hey Lena
    WAKE_PHRASE=

The first comment is where the setting is: "Settings" is the app's, on each device; "Displays" is Lena's
Displays page in Home Assistant, for the whole home; "Fixed" has no setting anywhere. To ask for a new default, type one of the
possible values after the = sign (no quotes needed) and commit. An empty value means "no change".

The app reads its defaults from android/.../Defaults.kt, and the integration those of the Displays page from
custom_components/lena/display_defaults.py. This script writes both from the file, so they never disagree. Before every build:

    python3 tools/defaults.py waiting   lists the changes asked for (exit 1 if there are any)
    python3 tools/defaults.py apply     applies them
    python3 tools/defaults.py           checks the file and Defaults.kt match (what tools/check.py runs)

apply checks every value asked for, writes the new defaults into Defaults.kt, moves each one to
"Current default" and empties it again (the whole file is rewritten from SETTINGS, so the comments and
possible values always match the app). tools/check.py fails while a change is waiting or Defaults.kt
doesn't match the file, and the release workflow won't publish.

A default is only where a setting starts: changing one doesn't change what someone has already picked
on their phone (Return to defaults does).

Standard library only.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = ROOT / "adjustments/defaults.env"
KOTLIN_PATH = ROOT / "android/app/src/main/kotlin/io/github/soullink9/lena/Defaults.kt"
PYTHON_PATH = ROOT / "custom_components/lena/display_defaults.py"

ON_OFF = {"On": "true", "Off": "false"}

# The comment line that holds a setting's current default, and a setting's own line.
CURRENT_LINE = re.compile(r"^#\s*Current default:\s*(.*)$")
SETTING_LINE = re.compile(r"^([A-Z][A-Z0-9_]*)\s*=(.*)$")

HEADER = """\
# Lena's default settings
#
# Where each setting starts on a new install. The first line of each says where it is:
#   Settings: the app's Settings, on each device. Settings → Development → Return to defaults goes back to these.
#   Displays: Lena's Displays page in Home Assistant (Configure → Displays), for every display in the home.
#   Fixed: there's no setting for it; every display does this.
#
# To change one: type one of its possible values after its = sign, exactly as listed (no quotes needed),
# and commit. Leave every other setting empty. Before the next build the change is applied: it becomes
# the "Current default" and the value after = is emptied again. See README.md in this folder.
"""


@dataclass
class Setting:
    """One default: its name in Settings, its name in Defaults.kt (also its name in defaults.env), its
    Kotlin type, and its possible values (as shown in the app) with the Kotlin each one becomes. A number
    setting has no list, only a range. reset=False marks one that Return to defaults leaves as it is (see
    Prefs.defaultsKeeping): its default is only where a new install starts. shared= is its option in the
    integration, for one that's set once for the whole home there."""

    name: str
    const: str
    kotlin_type: str
    values: dict[str, str] | None = None
    number_range: tuple[int, int] | None = None
    reset: bool = True
    shared: str | None = None

    def possible(self) -> str:
        """The Possible values comment."""
        if self.number_range:
            low, high = self.number_range
            return f"a whole number from {low} to {high}"
        return " | ".join(self.values)

    def kotlin(self, label: str) -> str:
        """The Kotlin for one of its values."""
        if self.number_range:
            return f"{int(label):_}"
        return self.values[label]

    def python(self, label: str) -> str | int:
        """One of its values as the integration keeps it: a number, or the app's name for it in small letters."""
        value = self.kotlin(label)
        return int(value) if self.kotlin_type == "Int" else value.split(".")[-1].lower()

    def canonical(self, label: str) -> str | None:
        """The value as the app spells it, ignoring capitals, spaces and a stray plural s, or None if this
        setting can't have it."""
        label = label.strip()
        if self.number_range:
            low, high = self.number_range
            digits = label.replace(",", "").replace("_", "")
            if digits.isdigit() and low <= int(digits) <= high:
                return str(int(digits))
            return None
        for known in self.values:
            if known.lower() == label.lower():
                return known
        # A slip like "1 minutes" for "1 minute" still means one value, so it's read as that one.
        for known in self.values:
            if loosely(known) == loosely(label):
                return known
        return None


def loosely(label: str) -> str:
    """A value with capitals, extra spaces and each word's final s ignored ("1 Minutes" reads as "1 minute")."""
    return " ".join(word.removesuffix("s") for word in label.lower().split())


def percents(*options: int) -> dict[str, str]:
    """Volumes as the app words them ("40%"), and their numbers."""
    return {f"{value}%": str(value) for value in options}


def seconds(*options: tuple[str, int]) -> dict[str, str]:
    """Durations as the app words them, and their seconds."""
    return {label: str(value) for label, value in options}


# Every default, in the order the app and Home Assistant show them. The labels are the app's own, so the file reads
# like the screen. Three kinds:
#
# - A setting of one device ("Settings › ..."), in the app. Keep in step with Prefs.kt and the Settings pages.
# - A setting of the whole home ("Displays › ..."), on Lena's Displays page in Home Assistant. Its default goes into the
#   integration too (shared= is its option there), and the app keeps the last ones it got.
# - No setting at all ("Fixed › ..."): the same on every display, and only changed here.
SETTINGS = [
    Setting(
        "Displays › Wake word",
        "WAKE_PHRASE",
        "WakePhrase",
        {
            "Hey Lena": "WakePhrase.HEY_LENA",
            "Lena": "WakePhrase.LENA",
            "Hey Jarvis": "WakePhrase.JARVIS",
            "Okay Nabu": "WakePhrase.OKAY_NABU",
            "Hey Mycroft": "WakePhrase.HEY_MYCROFT",
            "Alexa": "WakePhrase.ALEXA",
            "Hey Home Assistant": "WakePhrase.HEY_HOME_ASSISTANT",
        },
        shared="display_wake_word",
    ),
    Setting(
        "Displays › How sure she must be",
        "WAKE_SENSITIVITY",
        "WakeSensitivity",
        {
            "Fewer false starts": "WakeSensitivity.STRICT",
            "Balanced": "WakeSensitivity.BALANCED",
            "Easier to wake": "WakeSensitivity.RELAXED",
        },
        shared="display_wake_sensitivity",
    ),
    Setting(
        "Displays › Keep listening",
        "FOLLOW_UP",
        "FollowUp",
        {
            "After every reply": "FollowUp.ALWAYS",
            "When she asks a question": "FollowUp.QUESTIONS",
            "Off": "FollowUp.OFF",
        },
        shared="display_keep_listening",
    ),
    Setting(
        "Displays › Cutting in",
        "CUTTING_IN",
        "CuttingIn",
        {
            "By saying her name": "CuttingIn.NAME",
            "By just talking": "CuttingIn.TALKING",
            "Off": "CuttingIn.OFF",
        },
        shared="display_cutting_in",
    ),
    Setting(
        "Displays › Her look",
        "ASK_STYLE",
        "AskStyle",
        {
            "Orb": "AskStyle.ORB",
            "Sheet": "AskStyle.SHEET",
            "Glow": "AskStyle.GLOW",
            "Bar": "AskStyle.BAR",
            "Island": "AskStyle.ISLAND",
            "Subtitles": "AskStyle.SUBTITLES",
        },
        shared="display_look",
    ),
    Setting(
        "Displays › Screensaver after",
        "DIM_SECONDS",
        "Int",
        seconds(
            ("30 seconds", 30),
            ("1 minute", 60),
            ("2 minutes", 120),
            ("5 minutes", 300),
            ("10 minutes", 600),
            ("15 minutes", 900),
            ("30 minutes", 1800),
            ("1 hour", 3600),
            ("Never", 0),
        ),
        shared="display_screensaver_after",
    ),
    Setting("Settings › Listen for her name", "WAKE_WORD", "Boolean", ON_OFF, reset=False),
    Setting("Settings › Show her things", "SHOW_THINGS", "Boolean", ON_OFF),
    Setting("Settings › Calls between rooms", "ROOM_CALLS", "Boolean", ON_OFF),
    Setting("Settings › Show the house's cameras", "CAMERA_MODE", "Boolean", ON_OFF, reset=False),
    Setting(
        "Settings › Where she speaks",
        "SPEAKING",
        "Speaking",
        {"This device": "Speaking.HOME_ASSISTANT", "Silent": "Speaking.OFF"},
    ),
    Setting(
        "Settings › Hearing you (phones and TVs)",
        "HEARING",
        "Hearing",
        {"Home Assistant": "Hearing.HOME_ASSISTANT", "On this phone": "Hearing.PHONE"},
    ),
    Setting("Settings › On the lock screen (phones)", "LOCK_SCREEN", "Boolean", ON_OFF),
    Setting("Settings › Alerts on this phone", "ALERTS", "Boolean", ON_OFF),
    Setting("Settings › Her mood on the widget (phones)", "WIDGET_MOOD", "Boolean", ON_OFF),
    Setting(
        "Fixed › Photo album › Each photo for",
        "SLIDE_SECONDS",
        "Int",
        seconds(
            ("5 seconds", 5),
            ("10 seconds", 10),
            ("15 seconds", 15),
            ("30 seconds", 30),
            ("1 minute", 60),
            ("5 minutes", 300),
        ),
    ),
    Setting(
        "Fixed › Photo album › Transition",
        "SLIDE_TRANSITION",
        "SlideTransition",
        {
            "Fade": "SlideTransition.FADE",
            "Slide": "SlideTransition.SLIDE",
            "Slow zoom and fade": "SlideTransition.ZOOM",
            "None": "SlideTransition.NONE",
        },
    ),
    Setting("Fixed › Photo album › Shuffle", "SLIDE_SHUFFLE", "Boolean", ON_OFF),
    Setting(
        "Fixed › Photo album › Fit",
        "SLIDE_FRAMING",
        "Framing",
        {"Smart": "Framing.SMART", "Fill the screen": "Framing.FILL", "Whole photo": "Framing.WHOLE"},
    ),
    Setting("Fixed › Photo album › Time and her mood on top", "SLIDE_OVERLAY", "Boolean", ON_OFF),
    Setting("Fixed › Photo album › Her dim clock at night", "SLIDE_CLOCK_AT_NIGHT", "Boolean", ON_OFF),
    Setting(
        "Fixed › Cameras › Show at first (afterwards, the view used last)",
        "CAMERA_VIEW",
        "CameraView",
        {
            "Show all": "CameraView.SHOW_ALL",
            "Selected only": "CameraView.SELECTED",
            "Spotlight select": "CameraView.SPOTLIGHT",
            "Spotlight on motion": "CameraView.MOTION",
            "Rotate": "CameraView.ROTATE",
        },
    ),
    Setting(
        "Fixed › Cameras › What counts as motion",
        "CAMERA_MOTION",
        "MotionKind",
        {
            "People, vehicles and the doorbell": "MotionKind.PEOPLE_VEHICLES_DOORBELL",
            "Any motion": "MotionKind.ANY",
            "The doorbell only": "MotionKind.DOORBELL",
        },
    ),
    Setting(
        "Fixed › Cameras › Take turns every",
        "CAMERA_ROTATE_SECONDS",
        "Int",
        seconds(("5 seconds", 5), ("10 seconds", 10), ("20 seconds", 20), ("30 seconds", 30)),
    ),
    Setting(
        "Fixed › Cameras › Stay on motion for",
        "CAMERA_HOLD_SECONDS",
        "Int",
        seconds(("15 seconds", 15), ("30 seconds", 30), ("1 minute", 60)),
    ),
    # Her volume's limits ([Loudness]): what she keeps her own volume changes within. Each kind of device
    # has its own, since a TV box's volume is the volume of everything on the TV (Prefs.quietestVolume).
    Setting(
        "Fixed › Her volume › Her quietest (phones and tablets)",
        "QUIETEST_VOLUME",
        "Int",
        percents(0, 10, 20, 30, 40, 50, 60),
    ),
    Setting(
        "Fixed › Her volume › Her loudest (phones and tablets)",
        "LOUDEST_VOLUME",
        "Int",
        percents(50, 60, 70, 80, 90, 100),
    ),
    Setting(
        "Fixed › Her volume › Her quietest (TVs)", "TV_QUIETEST_VOLUME", "Int", percents(0, 10, 20, 30, 40, 50, 60)
    ),
    Setting("Fixed › Her volume › Her loudest (TVs)", "TV_LOUDEST_VOLUME", "Int", percents(50, 60, 70, 80, 90, 100)),
]

BY_CONST = {s.const: s for s in SETTINGS}


@dataclass
class Entry:
    """One setting as found in defaults.env: the value asked for after = (empty for none) and the
    Current default comment above it."""

    asked: str
    current: str


def unquote(value: str) -> str:
    """A value with spaces around it and one pair of matching quotes removed (env files often quote)."""
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1].strip()
    return value


def read_env() -> tuple[dict[str, Entry], list[str]]:
    """The file's settings by name, and lines it couldn't make sense of. A Current default comment
    belongs to the next setting line below it."""
    entries: dict[str, Entry] = {}
    odd: list[str] = []
    if not ENV_PATH.exists():
        # Say so plainly (a missing file would otherwise just be every setting missing).
        return entries, ["adjustments/defaults.env is missing (is it committed? .gitignore must keep it)"]
    current = ""
    for number, raw in enumerate(ENV_PATH.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#"):
            found = CURRENT_LINE.match(line)
            if found:
                current = found.group(1).strip()
            continue
        found = SETTING_LINE.match(line)
        if found is None:
            odd.append(f'Line {number} isn\'t a setting (NAME=value) or a comment (# ...): "{line}"')
            continue
        name = found.group(1)
        if name in entries:
            odd.append(f"Line {number}: {name} is in the file twice")
        entries[name] = Entry(asked=unquote(found.group(2)), current=current)
        current = ""
    return entries, odd


def write_env(current: dict[str, str]) -> None:
    """Writes the whole file from SETTINGS: every setting with its comments and an empty value."""
    blocks = [HEADER]
    for setting in SETTINGS:
        kept = "" if setting.reset else "# Only for new installs: Return to defaults leaves it as it is.\n"
        blocks.append(
            f"# {setting.name}\n"
            f"{kept}"
            f"# Possible values: {setting.possible()}\n"
            f"# Current default: {current[setting.const]}\n"
            f"{setting.const}=\n"
        )
    ENV_PATH.write_text("\n".join(blocks), encoding="utf-8")


def kotlin(current: dict[str, str]) -> str:
    """Defaults.kt for these current defaults."""
    lines = [
        "// Written by tools/defaults.py from adjustments/defaults.env. Don't edit it by hand: type the new",
        "// value after the setting's = sign there and run `python3 tools/defaults.py apply`.",
        "",
        "package io.github.soullink9.lena",
        "",
        "/**",
        " * Where every setting starts on a new install, and what Return to defaults goes back to. Prefs.kt",
        " * reads these; adjustments/defaults.env is where they're changed.",
        " */",
        "object Defaults {",
    ]
    for setting in SETTINGS:
        label = current[setting.const]
        keyword = "const val" if setting.kotlin_type in ("Int", "Boolean") else "val"
        lines.append(f"    /** {setting.name}: {label} */")
        lines.append(f"    {keyword} {setting.const}: {setting.kotlin_type} = {setting.kotlin(label)}")
    lines.append("}")
    return "\n".join(lines) + "\n"


def python(current: dict[str, str]) -> str:
    """The integration's display_defaults.py for these current defaults."""
    shared = [s for s in SETTINGS if s.shared]
    lines = [
        '"""Where the settings on the Displays page start, and what each can be.',
        "",
        "Written by tools/defaults.py from adjustments/defaults.env, like the app's Defaults.kt. Don't edit it by hand: type",
        "the new value after the setting's = sign there and run `python3 tools/defaults.py apply`.",
        '"""',
        "",
        "DEFAULTS: dict[str, str | int] = {",
        *(f"    {literal(s.shared)}: {literal(s.python(current[s.const]))}," for s in shared),
        "}",
        "",
        "CHOICES: dict[str, tuple[str | int, ...]] = {",
    ]
    for setting in shared:
        lines.append(f"    {literal(setting.shared)}: (")
        lines.extend(f"        {literal(setting.python(label))}," for label in setting.values)
        lines.append("    ),")
    lines.append("}")
    return "\n".join(lines) + "\n"


def literal(value: str | int) -> str:
    """A name or a number as Python writes it, in the double quotes the formatter wants."""
    return str(value) if isinstance(value, int) else f'"{value}"'


def problems(entries: dict[str, Entry], odd: list[str]) -> list[str]:
    """What's wrong with the file: lines it can't read, unknown or missing settings, and values a setting
    can't have."""
    found = list(odd)
    if not ENV_PATH.exists():
        return found  # one line says it; listing every setting as missing too would bury it
    for name in entries:
        if name not in BY_CONST:
            found.append(f"Unknown setting: {name}")
    for setting in SETTINGS:
        entry = entries.get(setting.const)
        if entry is None:
            found.append(f"Missing setting: {setting.const} ({setting.name})")
            continue
        if not entry.current:
            found.append(f'{setting.const} has no "# Current default:" line above it')
        elif setting.canonical(entry.current) is None:
            found.append(f'{setting.const}: Current default "{entry.current}" isn\'t one of: {setting.possible()}')
        if entry.asked and setting.canonical(entry.asked) is None:
            found.append(f'{setting.const}: "{entry.asked}" isn\'t one of: {setting.possible()}')
    return found


def current_defaults(entries: dict[str, Entry]) -> dict[str, str]:
    """Every setting's current default, spelled as the app spells it."""
    return {s.const: s.canonical(entries[s.const].current) for s in SETTINGS}


def asked_for(entries: dict[str, Entry]) -> list[tuple[Setting, str, str]]:
    """The changes asked for: (setting, current default, new value), skipping a value that's already the
    default."""
    changes = []
    for setting in SETTINGS:
        entry = entries[setting.const]
        if not entry.asked:
            continue
        old = setting.canonical(entry.current)
        new = setting.canonical(entry.asked)
        if new is not None and new != old:
            changes.append((setting, old, new))
    return changes


def apply() -> int:
    """Makes every value asked for the current default, writes Defaults.kt, and empties the values."""
    entries, odd = read_env()
    wrong = problems(entries, odd)
    if wrong:
        print("Nothing changed. Fix these in adjustments/defaults.env first:")
        for line in wrong:
            print(f"  - {line}")
        return 1
    current = current_defaults(entries)
    changes = asked_for(entries)
    for setting, _old, new in changes:
        current[setting.const] = new
    write_env(current)
    KOTLIN_PATH.write_text(kotlin(current), encoding="utf-8")
    PYTHON_PATH.write_text(python(current), encoding="utf-8")
    if changes:
        print("New defaults:")
        for setting, old, new in changes:
            print(f"  - {setting.name}: {old} → {new}")
    else:
        print("No changes asked for. Defaults.kt and display_defaults.py match defaults.env.")
    return 0


def check() -> list[str]:
    """For tools/check.py: what stops a build. Problems in the file, changes not applied yet, or a
    Defaults.kt that doesn't match it."""
    entries, odd = read_env()
    found = problems(entries, odd)
    if found:
        return found
    for setting in SETTINGS:
        if entries[setting.const].asked:
            found.append(
                f'{setting.const} asks for "{entries[setting.const].asked}": run python3 tools/defaults.py apply'
            )
    if KOTLIN_PATH.read_text(encoding="utf-8") != kotlin(current_defaults(entries)):
        found.append("Defaults.kt doesn't match adjustments/defaults.env: run python3 tools/defaults.py apply")
    if PYTHON_PATH.read_text(encoding="utf-8") != python(current_defaults(entries)):
        found.append("display_defaults.py doesn't match adjustments/defaults.env: run python3 tools/defaults.py apply")
    return found


def waiting() -> list[str]:
    """The changes asked for and not applied yet, as "setting: current → new", for the build's summary.
    A file with problems lists those instead, so nothing is silently skipped."""
    entries, odd = read_env()
    wrong = problems(entries, odd)
    if wrong:
        return wrong
    return [f"{setting.name}: {old} → {new}" for setting, old, new in asked_for(entries)]


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else "check"
    if command == "apply":
        sys.exit(apply())
    if command == "waiting":
        # Prints each waiting change on its own line; exits 1 if there are any.
        changes = waiting()
        for line in changes:
            print(f"- {line}")
        sys.exit(1 if changes else 0)
    issues = check()
    for line in issues:
        print(line)
    sys.exit(1 if issues else 0)
