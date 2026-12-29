# Development

[← Back to the README](../../README.md)

How the repository is organized and how to change it without breaking things. The app has its own page with the code map and build details: [App development](App.md).

## Layout

```
.
├── README.md                      short front page, disclosure first
├── ARCHITECTURE.md                how the parts fit together and why
├── CHANGELOG.md                   what changed in each release
├── CONTRIBUTING.md
├── LICENSE                        GPL-3.0
├── THIRD_PARTY_NOTICES.md         included models and code, and their licences
├── .env.example                   the environment variables the project reads
├── adjustments/defaults.env       every default setting: type a new one after its =
├── llama-cpp/
│   └── docker-compose.example.yml an example llama-server with her context window
├── custom_components/lena/        the Lena integration (where the Marketplace looks), copied into Home Assistant as it is
│   ├── character.md               her character: who she is and how she talks (the owner's; see CLAUDE.md)
│   ├── feelings.yaml              every feeling and how it sounds
│   ├── brain.py                   what moves her feelings: plain Python, no Home Assistant
│   ├── core.py                    runs the brain in Home Assistant, saves feelings and memory
│   ├── llm_api.py                 the "Lena" API for her agent: her character, Assist, her context and her tools
│   ├── assistant.py               setup's agent on the llama.cpp integration and the Assist pipeline that uses it
│   ├── talking.py, conversation.py   Lena Talking: spoken answers without thinking first, and where she was cut off
│   ├── simple_commands.py         lights, timers and lists by voice while her AI server is down or busy
│   ├── tts.py, feeling.py         Lena Voice: her voice with feeling in front of the everyday one, and how she sounds when
│   ├── events.py                  adding calendar events (her tool and lena.add_event)
│   ├── papers.py                  a flyer or appointment card someone shows her: sorting it, checking it, adding it after a yes (add_from_paper)
│   ├── abilities.py, actions.py   her timers, alarms, reminders, volume, intercom, memory corrections (and their lena.* actions)
│   ├── history.py                 the house's history from the recorder (house_history, lena.history)
│   ├── reasons.py                 why something happened or didn't, from Activity, the automations' traces and their blueprints (house_history)
│   ├── displays.py, hub.py        displays registering and syncing: what's asked of each, what each reports
│   ├── calls.py                   calls between rooms: who can call whom, ringing, and passing the sound and pictures on (call_room)
│   ├── assist_satellite.py        each display as an Assist satellite: announcements, conversations, timers, wake word
│   ├── briefing.py                speaking first: worries, welcome home, the morning briefing, heading out, follow-ups, late habits
│   ├── chatting.py                conversations she starts herself: when, with whom, about what, and how they end (lena.start_conversation)
│   ├── routines.py                the household's habits, learned each night from the recorder
│   ├── unusual.py                 what isn't like usual in the house: learning it each night, looking, telling, "that's normal" (thats_normal)
│   ├── normal.py                  the rules behind it, as plain functions: what's normal over four weeks, and what's far from it
│   ├── takeover.py                taking over: what people do by hand every day, done by her (taken_over_tasks)
│   ├── duties.py                  what she looks after: closing up, comfort, winding down, empty rooms, the pet's lamp, gentle mornings, the heat, lights for a film, pausing for a call
│   ├── automations.py             what the household's automations set, which comes before what she does on her own
│   ├── asks.py                    asking on the phones, with Yes and Leave it
│   ├── thinking.py                her own ideas about the house: a trial that only notes them, until switched on
│   ├── promises.py                promises: "tell me when...", "if it rains, close the blinds" (make_promise)
│   ├── reminders.py               reminders that find you: said where someone is, else on a phone, else to whoever comes in next
│   ├── rough_days.py              someone's having a bad day: gentler until the next morning, and asking how they are
│   ├── chores.py                  whose turn is it: who did which chore, turns, and a nudge when one's late (household_chores)
│   ├── stories.py                 telling stories: who's listening, a chapter ahead, dimming the lights, going on the next night (tell_story)
│   ├── storywriting.py            what her writing agent is asked for a story, for each age, and reading its answer
│   ├── games.py                   games by voice: a quiz, riddles, twenty questions and an animal chain, with the turns and the score, and hide and seek (play_game)
│   ├── opening.py                 putting a camera, a dashboard or another screen on a display when asked, and closing it (show_on_display)
│   ├── opening_words.py           the many ways of asking for that, as plain rules
│   ├── hiding.py                  hide and seek: where she can hide, and the hints that are true about it
│   ├── gamebook.py, games.yaml    what the games need to know: the questions, things and animals, and whether an answer is right
│   ├── emergency.py               taking charge in an emergency: every room and phone, the way out, answers, and rehearsing it (emergency)
│   ├── kept_quiet.py              why she said nothing: what she saw when something moved, for Activity and the Lena Spoke first sensor
│   ├── logbook.py                 what she does on her own, and why she said nothing, as hers in Home Assistant's Activity
│   ├── around.py                  goodnight, special days, the seasons, curiosity, music, the shopping list, upkeep, the photo on the wall, nicknames
│   ├── together.py                talking with several people at once: who's in it, who said what, and staying out of it
│   ├── wake.py                    one display answers: the wake word claims and who heard best
│   ├── whereabouts.py             which display her 3D figure is on: one at a time, by day, at night, in a conversation and while she's hiding
│   ├── looks.py                   what she knows of her own looks: what her 3D figure looks like and wears, and where it can be seen
│   ├── rooms.py                   several displays in one room: which one does the talking
│   ├── sensor.py, switch.py       Lena Spoke first, Lena Routines, Lena Taken over, Lena Thoughts, Lena Unusual, and Do not disturb
│   ├── tidy.py                    her memory tidy: the request, checking the answer, the changes
│   ├── immich.py                  asking Immich what a photo shows, and why one can't be shown
│   ├── saying.py                  POST /api/lena/say: her answer on a speaker while she's still writing it
│   ├── view.py                    GET /api/lena/context and /api/lena/media, for the app
│   ├── access.py                  who may use /api/lena/...: admins and the users chosen under Who may use Lena
│   ├── select.py, todo.py         her dropdowns, and her memory and ideas lists
│   ├── config_flow.py             adding and configuring her in the UI
│   ├── choices.py                 what fits each option, so its list shows only that
│   ├── migration.py               moving what an older version saved to the options there are now
│   ├── diagnostics.py             Download diagnostics, with everything personal left out
│   ├── translations/en.json, strings.json   every name, form text and error message (the two are the same file)
│   ├── icons.json                 her entities' and actions' icons
│   └── brand/                     her icon and logo in Home Assistant (made by make_images.py)
├── blueprints/automation/lena/     Home Assistant blueprints (a light that pulses while she's thinking, a lamp that shows how she feels), each with its picture
├── hacs.json                      for Home Assistant's Marketplace: her name and the Home Assistant she needs
├── pyproject.toml                 ruff's, mypy's and coverage's settings (nothing needed to run Lena)
├── requirements-ci.txt            ruff for CI, pinned by version and hashes
├── SECURITY.md, CODE_OF_CONDUCT.md   reporting a vulnerability privately; how everyone taking part behaves
├── android/                       the Lena app (Gradle project)
│   └── app/src/main/kotlin/io/github/soullink9/lena/
├── voice/
│   ├── piper/docker-compose.example.yml text-to-speech example
│   └── chatterbox/                her voice server: server.py, its Dockerfile and packages, her recordings, and an example that pulls the image
├── tools/
│   ├── check.py                   offline checks (also runs tests/release/test_release.py)
│   ├── defaults.py                applies adjustments/defaults.env to the app's Defaults.kt
│   ├── personality_check.py       asks her the same questions every time and saves her answers, to compare two versions of her
│   ├── make_images.py             app icon, notification icon, avatars and the TV banner from the logo
│   ├── voice_model.py             makes the app's voice model and measures how well it tells people apart (Voices.md)
│   ├── tone_model.py              learns what tone of voice says, and measures how often she'd be right (Tone.md)
│   ├── settings_text.py           lists every title and detail in Settings, for a read-through
│   ├── figure/                    a 3D model of her: checking and previewing one, a stand-in to test with, and making the 3D engine
│   ├── git-hooks/                 the Conventional Commits check (git config core.hooksPath tools/git-hooks)
│   └── devices/                   scripts you run from a computer with adb, for a wall display tablet or TV
│       ├── wall-display-debloat.sh   strips a tablet or TV down to the wall display
│       ├── debloat_lists.py          updates that script's package lists from the UAD project's list
│       └── android-tv-home.sh        makes Lena an Android TV's home screen (docs/app/Android-TV.md)
├── scripts/                       what the workflows run, on Gitea and GitHub alike
│   ├── release_notes.py           checks the tag against every part's version; writes the release notes
│   ├── check_apk.py               checks the APK before it's published (signed, Lena's version, SHA256SUMS)
│   ├── publish_gitea_release.py   publishes the release on Gitea through its API
│   ├── publish_voice_image.sh     builds the voice server's image when it changed, and publishes it under the release's version
│   ├── missing_releases.py        which versions GitHub has a tag but no release for (catch-up-releases.yml)
│   ├── build_apk.sh               builds and names the APK, writes SHA256SUMS
│   ├── build_package.py, check_package.py   builds and checks lena.zip, the integration for installing by hand
│   ├── check_python.sh            ruff (pinned in requirements-ci.txt): lint and format check
│   ├── android_sdk.sh             the Android SDK from Google, for the Gitea runner
│   └── test_home_assistant.sh, start_home_assistant.sh   the integration's tests, from PyPI
├── tests/                         every test (see tests/README.md)
│   ├── home-assistant/
│   │   ├── tests/                 runs the integration in a real Home Assistant
│   │   ├── startup_check.py       starts the newest Home Assistant with Lena
│   │   ├── requirements-tools.txt mypy and coverage for the tests, pinned by version and hashes
│   │   ├── requirements.py        the packages Home Assistant pins for what Lena loads, for CI
│   │   └── pytest.ini
│   ├── app/                       the app's checks, plain Kotlin and Java run without a device
│   │   ├── frontend_check/        the wake word front end against the original C
│   │   ├── camera_check/          camera mode: the cameras and sensors it finds, and what it shows as motion comes and goes
│   │   ├── call_check/            a call's connection against a pretend Home Assistant, the other side's voice on a bad network, "answer" and "not now"
│   │   ├── home_check/            the TV's Home page: its favorites and rooms, what the cards say, and what OK does
│   │   ├── connection_check/      which failed requests are tried again, how an answer being written is followed, and listening on with several people
│   │   ├── onthego_check/         whole conversations in the car and on a watch, with a pretend microphone and voice
│   │   ├── presence_check/        how loud the wake word was above the room, and what each display says it's doing
│   │   ├── story_check/           telling a story: stopping in the middle, going on, and what someone says in between
│   │   ├── games_check/           a game on the display: the question, what she says around it, who's ahead, and people talking among themselves
│   │   ├── echo_check/            hearing someone while she speaks: her own voice taken out, theirs left alone; an alarm's pauses
│   │   ├── room_check/            tuning her to a room: what's best comes out, and nothing that lets her stop herself
│   │   ├── figure_check/          her 3D figure: where on the screen she is and flies, that she leaves in time, and which expression goes with a feeling (in Node)
│   │   ├── voice_check/           what the voice model hears, against Kaldi's own numbers, and that a question's sound stays whole
│   │   ├── tone_check/            how something was said, against the tool its weights were learned with
│   │   ├── commands_check/        what she understands on her own, on example sentences
│   │   └── pairing_check/         Set up from your phone: QR codes, the page used as a phone would, its cipher (in Node) against Java's
│   └── release/test_release.py    the release scripts in scripts/, against a fake Gitea
├── docs/                          everything in detail
│   ├── images/                    the logo, avatar and GitHub social preview; blueprints/ holds the drawings of the blueprints' pictures
│   ├── Getting-Started.md, Overview.md
│   ├── development/               for contributors: the repository (Development.md), the app (App.md), Settings text (Settings-Text.md), her 3D figure (Figure.md)
│   └── personality/, home-assistant/, app/, voice/   for people setting Lena up
├── .gitea/workflows/              the project's own CI, on the Gitea runner (no GitHub needed)
│   ├── test.yml                   every test, on every push and pull request
│   └── release.yml                every test, then the signed APK published as a Gitea release (and the voice server's image)
└── .github/                       GitHub, the public mirror
    ├── workflows/release.yml      the same release on GitHub, from the tag Gitea's mirror pushes, and the voice server's image on ghcr.io
    ├── workflows/build.yml        a test build of the app for each change to it
    ├── workflows/ci.yml           ruff, the zip, the integration on Home Assistant 2026.12 and the latest, a start-up check, hassfest, and that the voice server's image builds
    ├── workflows/validate.yml     the Marketplace's own check
    └── ISSUE_TEMPLATE/
```

`custom_components/lena` is laid out the way Home Assistant expects, so it can be copied into a Home Assistant configuration as it is. `character.md` and `feelings.yaml` hold nothing but text, so anyone can change how she sounds without reading code.

On Gitea every push runs every test (`.gitea/workflows/test.yml`). On GitHub, the app build only runs when something in `android/` or its checks change; `ci.yml` and `validate.yml` run on every push and pull request, and weekly and daily, so a new Home Assistant or Marketplace rule shows up without a change here.

## Things that must stay in step

| If you change... | ...also update |
|---|---|
| Her character | Only `custom_components/lena/character.md`. Nothing else repeats it. Test with `tools/personality_check.py --runs 3` before and after. |
| The APIs her agent ticks, or their order (Device control, then Lena) | `AGENT_APIS` in `assistant.py` (and `async_fix_agent_apis` there, which puts them right on an agent an older setup made), the first line of her part (`WHO_YOU_ARE` in `llm_api.py`, copied in `tools/personality_check.py`; `tools/check.py` keeps them the same), and [What she's told](../home-assistant/Integration.md#what-shes-told). Test a change with `tools/personality_check.py --runs 3` before releasing it. |
| The reminder sent last (**Before you answer**) | `HOUSE_REMINDER` in `custom_components/lena/brain.py` and the copy in `tools/personality_check.py` (`tools/check.py` keeps them the same). Test a change with that script before releasing it. |
| A feeling's name (adding, renaming) | `feelings.yaml`; the tables in `brain.py` if her drift uses it; moments she sets herself are offered from it by `llm_api.py`, except the ones the house sets (`HOUSE_MOMENTS`). `assets/figure/faces.json` in the app, for the face that goes with it (`tools/check.py` compares them). See [Her feelings](../personality/Moods.md#adding-or-removing-one). |
| An entity ID the integration creates | The [integration](../home-assistant/Integration.md) and [installation](../home-assistant/Installation.md) pages |
| What `/api/lena/context` returns | `view.py`, `HomeAssistant.kt` in the app, and the [integration](../home-assistant/Integration.md) page |
| How `forget_fact` and `update_fact` pick a memory (only when it's clear) | `find_memory` in `brain.py` |
| How calendar events are added | `events.py` (shared by `add_calendar_event`, `lena.add_event` and `papers.py`), `services.yaml` and `strings.json`, and [Calendars](../home-assistant/Integration.md#calendars) |
| Her agent's context window (`CONTEXT_WINDOW` in `assistant.py`) | `LLAMA_ARG_CTX_SIZE` in `llama-cpp/docker-compose.example.yml` (`tools/check.py` checks it's at least as big), the setup text in `strings.json` and `translations/en.json`, and [Personality](../personality/Personality.md) and [Performance tuning](../home-assistant/Performance-Tuning.md) |
| The version | One version for the whole project: `versionName` in `android/app/build.gradle.kts` (and a higher `versionCode`), `version` in the integration's `manifest.json`, and a section in `CHANGELOG.md`. `tools/check.py` checks they match (the list is `project_versions` in `scripts/release_notes.py`), and the release workflows check the tag against them. |
| A setting in the app | `Settings` and `Prefs` in `Prefs.kt` (its default comes from `Defaults.kt`, written from `adjustments/defaults.env` by `tools/defaults.py`; add an entry to its `SETTINGS` for a new one), its row in `SettingsActivity.kt`, a line in that file's `findable` list (so **Search settings** finds it), and the [app guide](../app/How-It-Works.md#settings). Only for what one device needs for itself; anything else is the next row. |
| A setting for every display | `SETTINGS` in `tools/defaults.py` (then `apply`, which writes `Defaults.kt` and `display_defaults.py`), `CONF_DISPLAY_*` in `const.py`, the Displays page in `config_flow.py` with its text in `strings.json` and `translations/en.json`, `display_settings.py` (what a display is sent, and what an older one had), `SharedSettings.kt` in the app, and [the integration](../home-assistant/Integration.md#the-same-on-every-display) |
| An option of hers in Home Assistant | First whether it has to be one: a constant in `brain.py` will do when homes don't differ in it. Then its key in `const.py`, a default in `brain.DEFAULTS`, its page in `config_flow.py`, what its list may show in `choices.py`, its text in `strings.json` and `translations/en.json`, and [the integration](../home-assistant/Integration.md). When one goes or changes, a step in `migration.py` and a higher `MINOR_VERSION` |
| What a display shows of a game (`Game.screen` in `games.py`) | `Game.kt` and `GameScreen.kt` in the app, and `LISTENING_ON`, which is the same in both (`tests/app/games_check` compares them) |
| What stands in a room, for the hints in hide and seek | `THINGS` in `hiding.py`, and `GIVES_AWAY` for what's as good as the room's name; [the guide](../home-assistant/Integration.md#hide-and-seek) |
| The questions in the games | Only `games.yaml`, by the rules at its top; `tests/home-assistant/tests/test_games.py` checks each one |
| The wake words | `WakePhrase` in `Prefs.kt` with the model and its `.json` in `assets/wakeword/`, `WAKE_WORDS` in `assist_satellite.py` (`tools/check.py` keeps these in step), the choices in `tools/defaults.py` (then `apply`) and their names in `strings.json` and `translations/en.json`, `THIRD_PARTY_NOTICES.md` and `About.kt`, and [the names](../app/How-It-Works.md#wake-word). How well a model does: [Wake words](Wake-Words.md) |
| A Home Assistant call the app makes | `HomeAssistant.kt`, and the call list in [App development](App.md) |
| A new screen (activity) in the app | `WallDisplay.watch(this)` in its `onCreate` and `WallDisplay.touched()` in `onUserInteraction`, so the wall display keeps the screen on and its screen saver comes on there too. A `HerName` started and stopped with it, or nobody can say her name there. If Lena is to open or close it, `ShowScreen` and `Shows.here`, and its name in `opening.py` |
| Another way of asking for something on the screen | A sentence in `tests/home-assistant/tests/test_opening.py` first, and one that's close but means something else; then the rule in `opening_words.py` |

## The voice server

`voice/chatterbox/` is the one part that runs neither in Home Assistant nor in the app: a Docker image with its own Python (3.12, which `pyproject.toml` tells ruff). To try a change, build and measure it on a machine with an NVIDIA card:

```
cd voice/chatterbox
docker build --tag lena-voice:try .
docker run --rm --gpus all --volume lena-voice-models:/models lena-voice:try --measure
```

Without a card, add `--device cpu` and leave out `--gpus all`: slow, but it speaks. `requirements.txt` is made from `requirements.in` with `uv pip compile --python-version 3.12 --python-platform x86_64-unknown-linux-gnu --generate-hashes requirements.in -o requirements.txt`. GitHub's CI builds the image whenever the folder isn't what's published; nothing tests how it sounds, so listen to it.

## Running the checks

```
pip install pyyaml
python3 tools/check.py
```

The script checks that:

- the YAML and JSON files parse, and `strings.json` matches `translations/en.json`;
- `feelings.yaml` has its three sections, every description is text, and every feeling `brain.py` uses is defined;
- each of the brain's events (morning, bedtime, every hour, arrivals, an empty house, weather, worries, fading) chooses only defined feelings, over many random runs;
- her description includes only her current feelings, and forgetting picks the right memory;
- her character (`character.md`) is there whole, with nothing of the old Modelfile around it, and the llama.cpp example's context size is at least her agent's;
- the reminder sent last, and the line about her laughs and sighs, are the same in the integration and in `tools/personality_check.py`;
- the voice server's image, packages and Chatterbox are pinned, and its example pulls the published image;
- the Python files compile, and no obvious private data (home IP addresses, tokens, passwords) has crept in;
- the release scripts work: `tests/release/test_release.py` (see [tests/README.md](../../tests/README.md)).

It can't run Home Assistant, llama.cpp or the app. The integration's own tests do run Home Assistant: they start it with the integration on the Gitea runner for every push (and on GitHub for every change to `home-assistant/`), on 2026.12 (the release Lena targets) and the newest release. To run them yourself, in a virtualenv: `scripts/test_home_assistant.sh latest` (or `2026.12`).

## Testing a change for real

- **Her character:** `python3 tools/personality_check.py --runs 3 --out before.md` before the change and `--out after.md` after, then compare (see [Personality](../personality/Personality.md#comparing-two-versions-of-her)). Then copy the integration into a test Home Assistant and try a command, a question, a joke and a serious question.
- **Feelings descriptions:** edit `feelings.yaml` in Home Assistant and reload the integration, then set her dropdowns by hand and talk to her. The voice assistant's debug view shows exactly what she was told.
- **The integration:** add a test to `tests/home-assistant/tests`, push, and read the **Home Assistant integration** run. Then copy the folder into a test Home Assistant and restart.
- **App:** push, and Gitea's **Test** run builds it; on GitHub, **Build APK** keeps the APK as the run's artifact to install. See [App development](App.md).

## Releasing

Everything shares one version and one changelog.

- **Releasing:** set the new version everywhere (see the table above; `tools/check.py` catches a mismatch), turn `## [Unreleased]` in `CHANGELOG.md` into the version's section, then on Gitea **Actions → Release → Run workflow** with the version (`2026.12.5`). That runs every test, builds and signs the app, and publishes the release and its tag on Gitea; the push mirror takes the tag to GitHub, where the same release is published. Details in [CONTRIBUTING](../../CONTRIBUTING.md#releasing).
- **The integration** ships in the same release as the app. People update it from Home Assistant's Marketplace (or by copying the new folder in) and restarting; the changelog's **What to update** says whether a release needs it, the app, or both.
- **The voice server's image** gets every release's version, but is built only when `voice/chatterbox/` changed, so nobody downloads it again for nothing.

- **Google Play:** Lena isn't there yet; what's left and the answers for Play Console are in [Publishing on Google Play](Google-Play.md).

## The logo

`docs/images/logo.png` is the source for every image. `python3 tools/make_images.py` (needs `pillow`, `numpy` and `scipy`) rebuilds from it:

| Image | Used for |
|---|---|
| `mipmap-*/ic_launcher_foreground.png` | The app icon and the launch screen, on the logo's dark background (`icon_bg`) |
| `mipmap-*/ic_launcher_monochrome.png` | Android's themed icons: the logo's main shapes as a silhouette |
| `drawable-*/ic_stat_logo.png` | The notification icon |
| `drawable-nodpi/lena_avatar.png` | Her round avatar in the sheet, settings, widget and notifications |
| `docs/images/lena-avatar.png` | Her avatar, for anywhere outside the app that wants a picture of her |
| `docs/images/social-preview.png` | GitHub's social preview: Settings → General → Social preview |
| `custom_components/lena/brand/` | The integration's icon and logo in Home Assistant and its Marketplace: `icon.png` and `@2x` (the logo on its rounded dark tile), `logo.png` with her name in dark text, `dark_logo.png` in white for dark themes |

To change the logo, run it with the new file (`python3 tools/make_images.py new-logo.png`), then check the icon in a circle and a rounded square, the notification icon at small size, and the integration's logo on a light and a dark Home Assistant theme.

## The blueprints' pictures

Each blueprint in `blueprints/automation/lena/` has a picture beside it with the same name (`thinking_light.png` for `thinking_light.yaml`), 256×256 with see-through corners. An installer such as [Gitea Marketplace](https://github.com/soullink9/HA-Marketplace-Gitea_Marketplace) shows it; Home Assistant's own blueprint page has no pictures. It's drawn from the SVG of the same name in `docs/images/blueprints/`, on the same blueprint paper as [HA-Marketplace-Blueprints](https://github.com/soullink9/HA-Marketplace-Blueprints)' pictures. After changing an SVG, export it again. `tools/check.py` fails when a blueprint lacks its picture or its drawing, or the picture has another size.

## Conventions

- Every file should make sense to someone seeing it for the first time. Write comments that explain why.
- Nothing in Home Assistant is set up in YAML: the integration creates its own entities and is configured in the UI.
- The app targets Android 16 (`targetSdk` 36), compiles against Android 17 (`compileSdk` 37, for the newest Jetpack libraries; it doesn't change how the app behaves) and installs on Android 11 and later (`minSdk` 30), for Android TV boxes like the Nvidia Shield ([Android TV](../app/Android-TV.md)). Calls newer than Android 11 go behind a version check (`Compat.kt`, or a plain `Build.VERSION` check where it's used once); lint's NewApi check fails the build otherwise.
- Keep personal details out: names, addresses, IP addresses, tokens, and the contents of a real memory list. Use `Alex` and `Sam` in examples.
- Docs live in `docs/` and are reviewed with the code. The README stays short and links here.
