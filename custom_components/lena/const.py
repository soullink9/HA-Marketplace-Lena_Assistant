"""Constants for the Lena integration."""

DOMAIN = "lena"
NAME = "Lena"

# Options (Settings > Devices & services > Lena > Configure), page by page. A key that's missing was never set, or
# was cleared, and stands for its default (brain.DEFAULTS).
# Your home.
CONF_PEOPLE = "people"  # missing: everyone in Home Assistant
CONF_HOUSEHOLD = "household"
CONF_BEDROOMS = "bedrooms"
CONF_ENTRANCES = "entrances"
CONF_MORNING = "morning"
CONF_BEDTIME = "bedtime"
CONF_LOCAL_WEATHER = "local_weather"
CONF_WEATHER = "weather"  # missing: the only one there is
# Displays, beside the display_ ones below.
CONF_BRINGS_UP = "brings_up"  # what she says without being asked (brain.BRINGS_UP)
CONF_FOLLOW_UP_LISTEN = "follow_up_listen"
# Worries and alerts.
CONF_ALERT_PHONES = "alert_phones"
CONF_WORRIES = "worries"
CONF_LEAVE_CHECKS = "leave_checks"
CONF_ROUTINES = "routines"
CONF_UNUSUAL = "unusual"  # she learns what's normal in the house and speaks up when something isn't (unusual.py)
# Emergencies (emergency.py).
CONF_EMERGENCIES = "emergencies_on"
CONF_EMERGENCY_SENSORS = "emergency_sensors"  # beside the ones she finds herself
CONF_EMERGENCY_SPEAKERS = "emergency_speakers"
CONF_EMERGENCY_VALVES = "emergency_valves"
# What she does on her own.
CONF_TAKE_OVER = "take_over"
CONF_THINKING = "thinking"  # she looks at the house by herself now and then: trial, on or off (thinking.py)
CONF_NEVER_TOUCH = "never_touch"
CONF_NEVER_ASK = "never_ask"  # what she doesn't ask about on the phones (asks.py)
CONF_COMFORT_COVERS = "comfort_covers"
CONF_PET_LAMP = "pet_lamp"
# Special days and shopping.
CONF_CALENDARS = "special_days"
CONF_CELEBRATE = "celebrate_with"
CONF_SHOPS = "shops"
CONF_SHOPPING_LIST = "shopping_list"  # missing: the only one she may add to
# Privacy and memory.
CONF_ACCESS_USERS = "access_users"  # non-admin users who may use her web addresses (access.py)
CONF_VOICES = "know_voices"  # recognizing people by their voice (speaker.py), off until it's turned on
CONF_TONE = "hear_tone"  # how someone sounds, and not only the words (tone.py); it needs CONF_VOICES
CONF_SEEING = "seeing"  # the cameras' person and pet detection sensors, read by room (seeing.py)
CONF_LOOK_CAMERAS = "look_cameras"  # the cameras she may look at when asked
CONF_CURIOUS = "curious"
CONF_TIDY = "tidy_memory"
# Her voice (tts.py): an expressive text-to-speech engine, off until one is chosen, and the ordinary one that speaks
# when it can't.
CONF_FEELING_VOICE = "feeling_voice"
CONF_EVERYDAY_VOICE = "everyday_voice"
# Set up her voice assistant (assistant.py): the llama.cpp server and model her agents use.
CONF_ASSISTANT_SERVER = "assistant_server"
CONF_ASSISTANT_MODEL = "assistant_model"
# No longer on a page: what writes for her in a home whose setup hasn't made Lena writing yet (core.writing_agent).
CONF_ALERT_AGENT = "alert_agent"
CONF_TIDY_TASK = "memory_tidy_task"

# The displays (Configure > Displays; display_settings.py): set once for the whole home and sent to every display. A key
# that's missing was never chosen, and stands for its default (display_defaults.py). All of them start with "display_",
# which is how each page of Configure tells its own settings from the others'.
DISPLAY_PREFIX = "display_"
CONF_DISPLAY_WAKE_WORD = "display_wake_word"
CONF_DISPLAY_SENSITIVITY = "display_wake_sensitivity"
CONF_DISPLAY_KEEP_LISTENING = "display_keep_listening"
CONF_DISPLAY_CUTTING_IN = "display_cutting_in"
CONF_DISPLAY_LOOK = "display_look"
CONF_DISPLAY_SCREENSAVER = "display_screensaver"  # clock or photos
CONF_DISPLAY_SCREENSAVER_AFTER = "display_screensaver_after"  # seconds without a touch, 0 never
CONF_DISPLAY_ALBUM = "display_album"  # {"id": media source id, "name": its title}
CONF_DISPLAY_CAMERAS = "display_cameras"  # device ids of the cameras displays may show (an entity id without one)
CONF_DISPLAY_WAKE_SCREEN = "display_wake_screen"  # off, some or every (display_settings.WALKING_IN)
CONF_DISPLAY_SPEAK_FIRST = "display_speak_first"  # the same
CONF_DISPLAY_UPDATES = "display_updates"  # a Gitea address, or blank for GitHub
CONF_DISPLAY_OWN = "display_own"  # what single displays have of their own, by their app's id

# Tapping an alert on a phone opens the Lena app, listening (through the Home Assistant companion app).
OPEN_LENA = "intent:#Intent;action=io.github.soullink9.lena.TALK;launchFlags=0x10000000;component=io.github.soullink9.lena/.AskActivity;end"

# Sent whenever her feelings or memory change, so her entities update.
SIGNAL_UPDATED = "lena_updated"
# Sent with a display's device id when a wall display stops syncing or starts again, so its Assist satellite
# shows it as unavailable or available (hub.py).
SIGNAL_AVAILABLE = "lena_available"
# Sent with a display's device id and what it's doing (idle, listening, processing, responding), so its
# Assist satellite shows it.
SIGNAL_PHASE = "lena_phase"

# Fired just before she does something in the house on her own (takeover.Deed), with why, and with the context
# of everything she then calls, so Home Assistant's Activity shows it as hers (logbook.py).
EVENT_ACTED = "lena_acted"

# Fired when an emergency starts, is answered, turns out a false alarm and is over (emergency.py), for automations.
EVENT_EMERGENCY = "lena_emergency"

# Fired when something moved in a display's room and she kept what she had to say to herself, with why, so Home
# Assistant's Activity shows it (kept_quiet.py, logbook.py).
EVENT_KEPT_QUIET = "lena_kept_quiet"

# Moments she can set herself with the feel tool; the rest come from the house.
HOUSE_MOMENTS = {"Worried", "Relieved"}
