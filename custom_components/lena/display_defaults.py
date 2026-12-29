"""Where the settings on the Displays page start, and what each can be.

Written by tools/defaults.py from adjustments/defaults.env, like the app's Defaults.kt. Don't edit it by hand: type
the new value after the setting's = sign there and run `python3 tools/defaults.py apply`.
"""

DEFAULTS: dict[str, str | int] = {
    "display_wake_word": "lena",
    "display_wake_sensitivity": "strict",
    "display_keep_listening": "always",
    "display_cutting_in": "name",
    "display_look": "orb",
    "display_screensaver_after": 120,
}

CHOICES: dict[str, tuple[str | int, ...]] = {
    "display_wake_word": (
        "hey_lena",
        "lena",
        "hey_lena_new",
        "lena_new",
        "jarvis",
        "okay_nabu",
        "hey_mycroft",
        "alexa",
        "hey_home_assistant",
    ),
    "display_wake_sensitivity": (
        "strict",
        "balanced",
        "relaxed",
    ),
    "display_keep_listening": (
        "always",
        "questions",
        "off",
    ),
    "display_cutting_in": (
        "name",
        "talking",
        "off",
    ),
    "display_look": (
        "orb",
        "sheet",
        "glow",
        "bar",
        "island",
        "subtitles",
    ),
    "display_screensaver_after": (
        30,
        60,
        120,
        300,
        600,
        900,
        1800,
        3600,
        0,
    ),
}
