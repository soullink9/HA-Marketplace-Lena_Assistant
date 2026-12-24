"""Constants for the Lena integration."""

DOMAIN = "lena"
NAME = "Lena"

# Options (Settings > Devices & services > Lena > Configure).
CONF_PEOPLE = "people"
CONF_WEATHER = "weather"
CONF_CALENDARS = "special_days"
CONF_WORRIES = "worries"
CONF_MORNING = "morning"
CONF_BEDTIME = "bedtime"
CONF_AWAY_HOURS = "away_hours"
CONF_EMPTY_HOURS = "empty_hours"
CONF_WEATHER_CHANCE = "weather_chance"
CONF_MOOD_HOLD_HOURS = "mood_hold_hours"
CONF_MOOD_CHANGE_CHANCE = "mood_change_chance"
CONF_MOMENT_MINUTES = "moment_minutes"
CONF_ALERT_PHONES = "alert_phones"
CONF_ALERT_AGENT = "alert_agent"
CONF_ACCESS_USERS = "access_users"  # non-admin users who may use her web addresses (access.py)
CONF_ALERT_ALL_CLEAR = "alert_all_clear"
CONF_TIDY_DAYS = "memory_tidy_days"
CONF_LOCAL_WEATHER = "local_weather"
CONF_TIDY_TASK = "memory_tidy_task"
# Recognizing people by their voice (Configure > Who's talking; speaker.py). Off until it's turned on.
CONF_VOICES = "know_voices"
# Her voice with feeling (Configure > Her voice with feeling; tts.py): an expressive text-to-speech engine, off until
# one is chosen, and the ordinary one that speaks when it can't.
CONF_FEELING_VOICE = "feeling_voice"
CONF_EVERYDAY_VOICE = "everyday_voice"
# Rooms and household (Configure > Rooms and household).
CONF_BEDROOMS = "bedrooms"
CONF_ENTRANCES = "entrances"
CONF_HOUSEHOLD = "household"
# Speaking first (Configure > Speaking first).
CONF_SPEAK = "speak_first"
CONF_SPEAK_DAILY = "speak_daily"
CONF_FOLLOW_UP_LISTEN = "follow_up_listen"
CONF_LEAVE_CHECKS = "leave_checks"
# The wake word (Configure > Wake word).
CONF_WAKE_ONE = "wake_one_answers"
CONF_WAKE_WINDOW = "wake_window"
# Routines (Configure > Routines).
CONF_ROUTINES = "routines"
CONF_ROUTINE_WATCH_DAYS = "routine_watch_days"
# Taking over the household's daily adjustments (Configure > Taking over).
CONF_TAKE_OVER = "take_over"
CONF_NEVER_TOUCH = "never_touch"
CONF_DUTIES = "duties"
CONF_COMFORT_COVERS = "comfort_covers"
CONF_PET_LAMP = "pet_lamp"
CONF_THINKING = "thinking"  # she looks at the house by herself now and then: trial, on or off (thinking.py)
CONF_PHONE_ASKS = "phone_asks"  # she may ask on the alert phones, with Yes and Leave it (asks.py)
# Smoke, gas, carbon monoxide, a leak, someone calling for help (Configure > Emergencies).
CONF_EMERGENCIES = "emergencies_on"
CONF_EMERGENCY_SENSORS = "emergency_sensors"
CONF_EMERGENCY_LIGHTS = "emergency_lights"
CONF_EMERGENCY_VALVES = "emergency_valves"
CONF_EMERGENCY_SPEAKERS = "emergency_speakers"
# Her own opinions, and her curiosity (Configure > Personality).
CONF_HERS_DAYS = "hers_days"
CONF_CURIOUS = "curious"
# Around the house (Configure > Around the house).
CONF_GOODNIGHT = "goodnight"
CONF_SHOPPING_LIST = "shopping_list"
CONF_SHOPS = "shops"
CONF_UPKEEP = "upkeep"
CONF_CELEBRATE = "celebrate_with"

# Her voice assistant (assistant.py): the llama.cpp server and model her agent uses, and the tick that makes
# (or puts back) the agent and pipeline. The tick is never saved.
CONF_ASSISTANT_SERVER = "assistant_server"
CONF_ASSISTANT_MODEL = "assistant_model"
CONF_ASSISTANT_SET_UP = "set_up_assistant"
# Whether what's spoken to her is answered without thinking first (talking.py).
CONF_QUICK_ANSWERS = "quick_answers"

# Bedtime stories (Configure > Stories; stories.py): what the room's lights do as one winds down, and how long one is.
CONF_STORY_LIGHTS = "story_lights"
CONF_STORY_MINUTES = "story_minutes"

# Cameras (seeing.py): the camera systems' person and pet detection sensors she reads by room, and the cameras
# she may look at when asked. Both empty (off) until chosen.
CONF_SEEING = "seeing"
CONF_LOOK_CAMERAS = "look_cameras"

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

# The sections of Configure that group the newer settings. Each section's values are saved flat with
# the rest (config_flow.py), so every setting is read the same way (LenaCore.opt).
SECTIONS = {
    "rooms": (CONF_BEDROOMS, CONF_ENTRANCES, CONF_HOUSEHOLD),
    "whos_talking": (CONF_VOICES,),
    "speaking_first": (CONF_SPEAK, CONF_SPEAK_DAILY, CONF_FOLLOW_UP_LISTEN, CONF_LEAVE_CHECKS),
    "wake_word": (CONF_WAKE_ONE, CONF_WAKE_WINDOW),
    "routines": (CONF_ROUTINES, CONF_ROUTINE_WATCH_DAYS),
    "taking_over": (
        CONF_TAKE_OVER,
        CONF_DUTIES,
        CONF_COMFORT_COVERS,
        CONF_PET_LAMP,
        CONF_THINKING,
        CONF_PHONE_ASKS,
        CONF_NEVER_TOUCH,
    ),
    "emergencies": (
        CONF_EMERGENCIES,
        CONF_EMERGENCY_SENSORS,
        CONF_EMERGENCY_LIGHTS,
        CONF_EMERGENCY_SPEAKERS,
        CONF_EMERGENCY_VALVES,
    ),
    "personality": (CONF_HERS_DAYS, CONF_CURIOUS),
    "around_the_house": (CONF_GOODNIGHT, CONF_SHOPPING_LIST, CONF_SHOPS, CONF_UPKEEP, CONF_CELEBRATE),
    "stories": (CONF_STORY_LIGHTS, CONF_STORY_MINUTES),
    "cameras": (CONF_SEEING, CONF_LOOK_CAMERAS),
    "access": (CONF_ACCESS_USERS,),
    "her_voice": (CONF_FEELING_VOICE, CONF_EVERYDAY_VOICE),
    "voice_assistant": (CONF_ASSISTANT_SET_UP, CONF_ASSISTANT_SERVER, CONF_ASSISTANT_MODEL, CONF_QUICK_ANSWERS),
}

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

# Moments she can set herself with the feel tool; the rest come from the house.
HOUSE_MOMENTS = {"Worried", "Relieved"}
