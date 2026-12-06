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
├── ollama/
│   ├── Modelfile                  her character (MESSAGE system) and model settings
│   └── docker-compose.example.yml Ollama + keep-alive watchdog
├── custom_components/lena/        the Lena integration (where the Marketplace looks), copied into Home Assistant as it is
│   ├── feelings.yaml              every feeling and how it sounds (the only file people edit)
│   ├── brain.py                   what moves her feelings: plain Python, no Home Assistant
│   ├── core.py                    runs the brain in Home Assistant, saves feelings and memory
│   ├── llm_api.py                 the "Lena" choice for conversation agents, and her tools
│   ├── events.py                  adding calendar events (her tool and lena.add_event)
│   ├── abilities.py, actions.py   her timers, alarms, reminders, volume, intercom, memory corrections (and their lena.* actions)
│   ├── history.py                 the house's history from the recorder (house_history, lena.history)
│   ├── displays.py, hub.py        displays registering and syncing: what's asked of each, what each reports
│   ├── assist_satellite.py        each display as an Assist satellite: announcements, conversations, timers, wake word
│   ├── briefing.py                speaking first: worries, welcome home, the morning briefing, heading out, follow-ups, late habits
│   ├── routines.py                the household's habits, learned each night from the recorder
│   ├── around.py                  goodnight, special days, the seasons, curiosity, music, the shopping list, upkeep, the photo on the wall, nicknames
│   ├── wake.py                    one display answers: the wake word claims and who heard best
│   ├── sensor.py, switch.py       Lena Spoke first, Lena Routines, and Do not disturb
│   ├── tidy.py                    her memory tidy: the request, checking the answer, the changes
│   ├── view.py                    GET /api/lena/context for Open WebUI and the app
│   ├── access.py                  who may use /api/lena/...: admins and the users chosen under Who may use Lena
│   ├── select.py, todo.py         her dropdowns and her memory list
│   ├── config_flow.py             adding and configuring her in the UI
│   └── brand/                     her icon and logo in Home Assistant (made by make_images.py)
├── blueprints/automation/lena/     Home Assistant blueprints (a light that pulses while she's thinking)
├── hacs.json                      for Home Assistant's Marketplace: her name and the Home Assistant she needs
├── open-webui/
│   ├── lena_filter.py             feelings and memory into chats
│   └── lena_tools.py              memory, feelings, calendar events, timers, intercom, volume, history
├── android/                       the Lena app (Gradle project)
│   └── app/src/main/kotlin/io/github/soullink9/lena/
├── voice/
│   ├── piper/docker-compose.example.yml text-to-speech example
│   └── bridge/                    Wyoming bridge for Open WebUI
├── tools/
│   ├── check.py                   offline checks (also runs tests/release/test_release.py)
│   ├── defaults.py                applies adjustments/defaults.env to the app's Defaults.kt
│   ├── personality_check.py       asks her the same questions every time and saves her answers, to compare two versions of her
│   ├── make_images.py             app icon, notification icon, avatars and the TV banner from the logo
│   ├── settings_text.py           lists every title and detail in Settings, for a read-through
│   ├── git-hooks/                 the Conventional Commits check (git config core.hooksPath tools/git-hooks)
│   └── devices/                   scripts you run from a computer with adb, for a wall display tablet or TV
│       ├── wall-display-debloat.sh   strips a tablet or TV down to the wall display
│       ├── debloat_lists.py          updates that script's package lists from the UAD project's list
│       └── android-tv-home.sh        makes Lena an Android TV's home screen (docs/app/Android-TV.md)
├── scripts/                       what the workflows run, on Gitea and GitHub alike
│   ├── release_notes.py           checks the tag against every part's version; writes the release notes
│   ├── check_apk.py               checks the APK before it's published (signed, Lena's version, SHA256SUMS)
│   ├── publish_gitea_release.py   publishes the release on Gitea through its API
│   ├── missing_releases.py        which versions GitHub has a tag but no release for (catch-up-releases.yml)
│   ├── build_apk.sh               builds and names the APK, writes SHA256SUMS
│   ├── android_sdk.sh             the Android SDK from Google, for the Gitea runner
│   └── test_home_assistant.sh, start_home_assistant.sh   the integration's tests, from PyPI
├── tests/                         every test (see tests/README.md)
│   ├── home-assistant/
│   │   ├── tests/                 runs the integration in a real Home Assistant
│   │   ├── startup_check.py       starts the newest Home Assistant with Lena, before its test harness is out
│   │   ├── requirements.py        the packages Home Assistant pins for what Lena loads, for CI
│   │   └── pytest.ini
│   ├── app/                       the app's checks, plain Kotlin and Java run without a device
│   │   ├── frontend_check/        the wake word front end against the original C
│   │   ├── camera_check/          camera mode: the cameras and sensors it finds, and what it shows as motion comes and goes
│   │   ├── connection_check/      which failed requests are tried again, and how an answer being written is followed
│   │   ├── presence_check/        how loud the wake word was above the room, and what each display says it's doing
│   │   ├── compaction_check/      requests stay under Open WebUI's compaction threshold, and when a quiet chat is compacted
│   │   ├── commands_check/        what she understands on her own, on example sentences
│   │   └── pairing_check/         Set up from your phone: QR codes, the page used as a phone would, its cipher (in Node) against Java's
│   └── release/test_release.py    the release scripts in scripts/, against a fake Gitea
├── docs/                          everything in detail
│   ├── assets/                    the logo, avatar and GitHub social preview
│   ├── Getting-Started.md, Overview.md
│   ├── development/               for contributors: the repository (Development.md), the app (App.md), Settings text (Settings-Text.md)
│   └── personality/, open-webui/, home-assistant/, app/, voice/   for people setting Lena up
├── .gitea/workflows/              the project's own CI, on the Gitea runner (no GitHub needed)
│   ├── test.yml                   every test, on every push and pull request
│   └── release.yml                every test, then the signed APK published as a Gitea release
└── .github/                       GitHub, the public mirror
    ├── workflows/release.yml      the same release on GitHub, from the tag Gitea's mirror pushes
    ├── workflows/build.yml        a test build of the app for each change to it
    ├── workflows/home-assistant.yml tests the integration on Home Assistant 2026.12 and the latest, plus hassfest and the Marketplace's checks
    └── ISSUE_TEMPLATE/
```

`custom_components/lena` is laid out the way Home Assistant expects, so it can be copied into a Home Assistant configuration as it is. `feelings.yaml` holds nothing but names and descriptions, so anyone can change how she sounds without reading code.

On Gitea every push runs every test (`.gitea/workflows/test.yml`). On GitHub, the app build only runs when something in `android/` or its checks change, and the integration tests only when something in `custom_components/` or `tests/home-assistant/` does; editing docs runs neither there.

## Things that must stay in step

| If you change... | ...also update |
|---|---|
| Her character | Only `ollama/Modelfile`. Nothing else repeats it. Rebuild the model. |
| The reminder sent last (**Before you answer**) | `HOUSE_REMINDER` in `custom_components/lena/brain.py` and the copy in `tools/personality_check.py` (`tools/check.py` keeps them the same). Test a change with that script before releasing it. |
| A feeling's name (adding, renaming) | `feelings.yaml`; the tables in `brain.py` if her drift uses it; for moments she sets herself, the `Literal` in `open-webui/lena_tools.py`. See [Her feelings](../personality/Moods.md#adding-or-removing-one). |
| An entity ID the integration creates | The [integration](../home-assistant/Integration.md) and [installation](../home-assistant/Installation.md) pages, the `memory_list` setting of the Open WebUI tool, and `DEFAULT_MEMORY_LIST` in the app's `Prefs.kt` |
| What `/api/lena/context` returns | `view.py`, `open-webui/lena_filter.py`, `HomeAssistant.kt` in the app, and the [integration](../home-assistant/Integration.md) page |
| How `forget_fact` and `update_fact` pick a memory (only when it's clear) | `find_memory` in `brain.py` and `_find_memory` in `open-webui/lena_tools.py` |
| How calendar events are added | `events.py` (shared by `add_calendar_event` and `lena.add_event`), the `add_calendar_event` method's description in `open-webui/lena_tools.py`, `services.yaml` and `strings.json`, and [Calendars](../home-assistant/Integration.md#calendars) |
| Lena's look for Open WebUI (`assets/css/open_webui.css`) | The [app guide](../app/How-It-Works.md). It relies on Open WebUI's Tailwind color variables and a few ids (`message-input-container`, `send-message-button`, `response-content-container`); check them against a new Open WebUI release. |
| `num_ctx` in the Modelfile | Home Assistant's context window advice in [Installation](../home-assistant/Installation.md) and [Performance tuning](../home-assistant/Performance-Tuning.md), and the default of **Her context size** (Settings → Model) in `adjustments/defaults.env` |
| The Docker network name | `ollama/docker-compose.example.yml`, `voice/bridge/compose.yaml` and the [Voice bridge](../voice/Voice-Bridge.md) page |
| The version | One version for the whole project: `versionName` in `android/app/build.gradle.kts` (and a higher `versionCode`), `version` in the integration's `manifest.json`, the `version:` line of both Open WebUI files, the voice bridge's `LenaVoiceBridge/` version in `voice/bridge/bridge.py`, and a section in `CHANGELOG.md`. `tools/check.py` checks they match (the list is `project_versions` in `scripts/release_notes.py`), and the release workflows check the tag against them. |
| A setting in the app | `Settings` and `Prefs` in `Prefs.kt` (its default comes from `Defaults.kt`, written from `adjustments/defaults.env` by `tools/defaults.py`; add an entry to its `SETTINGS` for a new one), its page in `SettingsActivity.kt`, a line in that file's `findable` list (so **Search settings** finds it), and the [app guide](../app/How-It-Works.md#settings) |
| An Open WebUI endpoint the app uses | `Api.kt`, and the endpoint list in [App development](App.md) |
| A new screen (activity) in the app | `WallDisplay.watch(this)` in its `onCreate` and `WallDisplay.touched()` in `onUserInteraction`, so the wall display keeps the screen on and its screen saver comes on there too |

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
- the Open WebUI tool offers exactly the moments she can set herself;
- the Modelfile carries her character in `MESSAGE system`, and its context size matches the app's;
- the Python files compile, the compose watchdog escapes its dollar signs, and no obvious private data (home IP addresses, tokens, passwords) has crept in;
- the release scripts work: `tests/release/test_release.py` (see [tests/README.md](../../tests/README.md)).

It can't run Home Assistant, Ollama, Open WebUI or the app. The integration's own tests do run Home Assistant: they start it with the integration on the Gitea runner for every push (and on GitHub for every change to `home-assistant/`), on 2026.12 (the release Lena targets) and the newest release. To run them yourself, in a virtualenv: `scripts/test_home_assistant.sh latest` (or `2026.12`).

## Testing a change for real

- **Modelfile:** `ollama create lena -f ollama/Modelfile`, then the test in [Getting started](../Getting-Started.md#1-her-model), then a command, a question, a joke and a serious question.
- **Feelings descriptions:** edit `feelings.yaml` in Home Assistant and reload the integration, then set her dropdowns by hand and talk to her. The voice assistant's debug view shows exactly what she was told.
- **The integration:** add a test to `tests/home-assistant/tests`, push, and read the **Home Assistant integration** run. Then copy the folder into a test Home Assistant and restart.
- **Open WebUI filter and tool:** paste the new version over the old one in Open WebUI, then try the test in [Lena in Open WebUI](../open-webui/Setup.md#7-test-it).
- **App:** push, and Gitea's **Test** run builds it; on GitHub, **Build APK** keeps the APK as the run's artifact to install. See [App development](App.md).
- **Voice bridge:** rebuild the container, then try call mode in Open WebUI and check the bridge's log.

## Releasing

Everything shares one version and one changelog.

- **Releasing:** set the new version everywhere (see the table above; `tools/check.py` catches a mismatch), turn `## [Unreleased]` in `CHANGELOG.md` into the version's section, then on Gitea **Actions → Release → Run workflow** with the version (`0.6.12`). That runs every test, builds and signs the app, and publishes the release and its tag on Gitea; the push mirror takes the tag to GitHub, where the same release is published. Details in [CONTRIBUTING](../../CONTRIBUTING.md#releasing).
- **The parts without a build** (Modelfile, Home Assistant integration, Open WebUI files) ship in the same release. People update them by rebuilding the model, copying the new integration folder in and restarting, and pasting the Open WebUI files over the old ones; the changelog says which of these a release needs.

## The logo

`docs/assets/lena-logo.png` is the source for every image. `python3 tools/make_images.py` (needs `pillow`, `numpy` and `scipy`) rebuilds from it:

| Image | Used for |
|---|---|
| `mipmap-*/ic_launcher_foreground.png` | The app icon and the launch screen, on the logo's dark background (`icon_bg`) |
| `mipmap-*/ic_launcher_monochrome.png` | Android's themed icons: the logo's main shapes as a silhouette |
| `drawable-*/ic_stat_logo.png` | The notification icon |
| `drawable-nodpi/lena_avatar.png` | Her round avatar in the sheet, drawer, settings, widget and notifications |
| `docs/assets/lena-avatar.png` | The `lena` model's profile image in Open WebUI |
| `docs/assets/social-preview.png` | GitHub's social preview: Settings → General → Social preview |
| `custom_components/lena/brand/` | The integration's icon and logo in Home Assistant and its Marketplace: `icon.png` and `@2x` (the logo on its rounded dark tile), `logo.png` with her name in dark text, `dark_logo.png` in white for dark themes |

To change the logo, run it with the new file (`python3 tools/make_images.py new-logo.png`), then check the icon in a circle and a rounded square, the notification icon at small size, and the integration's logo on a light and a dark Home Assistant theme.

## Conventions

- Every file should make sense to someone seeing it for the first time. Write comments that explain why.
- Nothing in Home Assistant is set up in YAML: the integration creates its own entities and is configured in the UI.
- The app targets Android 16 (`targetSdk` 36), compiles against Android 17 (`compileSdk` 37, for the newest Jetpack libraries; it doesn't change how the app behaves) and installs on Android 15 and later (`minSdk` 35), phones, tablets and [Android TV](../app/Android-TV.md) alike. There's no code for older Android. Calls newer than Android 15 go behind a version check; lint's NewApi check fails the build otherwise.
- Keep personal details out: names, addresses, IP addresses, tokens, and the contents of a real memory list. Use `Alex` and `Sam` in examples.
- Docs live in `docs/` and are reviewed with the code. The README stays short and links here.
