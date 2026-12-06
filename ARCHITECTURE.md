# Architecture

How Lena is put together and how data moves through it, for developers new to the project. For setting it up, start with the [README](README.md); for the repository layout and what must stay in step, see [Development](docs/development/Development.md); for the app's files, [App development](docs/development/App.md).

## The idea in one paragraph

Lena is one character with one memory and one set of feelings, reached three ways: Home Assistant's voice assistant, Open WebUI, and an Android app. Her **character** is baked into an Ollama model, so every client gets the same Lena without repeating her instructions. Her **state** (feelings and memory) lives in Home Assistant, which already knows the house, the people and the time, and is handed to every client as text. The **app** is a thin native shell around Open WebUI plus the things a web page can't do (being the phone's assistant, a wake word, a wall display), and it talks only to your own servers.

## Components

```mermaid
flowchart LR
    subgraph Phone["Android app (android/)"]
        Shell["MainActivity<br/>Open WebUI in a web view"]
        Ask["AskActivity<br/>talk to Lena"]
        Wall["DashboardActivity<br/>wall display"]
        Work["Workers<br/>scheduled prompts, alerts"]
    end
    subgraph OWUI["Open WebUI"]
        Filter["lena_filter.py"]
        Tool["lena_tools.py"]
    end
    subgraph HA["Home Assistant"]
        Integration["Lena integration<br/>feelings, memory, context"]
        Assist["Assist + Ollama agent"]
    end
    Ollama["Ollama<br/>model 'lena' (Modelfile)"]
    Bridge["Voice bridge<br/>Piper + Whisper"]

    Shell -- "page + cookie session" --> OWUI
    Ask -- "/api/chat/completions" --> OWUI
    Work -- "/api/chat/completions" --> OWUI
    Wall -- "dashboards (external auth)" --> HA
    Ask -. "feelings, weather" .-> Integration
    Filter -- "GET /api/lena/context" --> Integration
    Tool -- "REST actions" --> Integration
    OWUI -- "chat" --> Ollama
    OWUI -- "speech" --> Bridge
    Assist -- "chat + her context" --> Ollama
    Assist --- Integration
```

| Component | Where | Owns |
|---|---|---|
| Her character | `ollama/Modelfile` | Who she is, how she talks, house rules. Put first in every conversation with a `MESSAGE system` line, which apps can't remove (a `SYSTEM` prompt would be replaced by any app's own). |
| Lena integration | `custom_components/lena/` | Her feelings, her memory list, her context text, her tools for Home Assistant's agents (including adding calendar events, which Home Assistant's own tools can't), alerts, and two HTTP views for the other clients. |
| Open WebUI filter and tool | `open-webui/` | Bringing her context into chats, and letting her remember, forget and react there. |
| Android app | `android/` | The phone and tablet experience, and on Android TV the wall display only, driven by the remote (`Tv.kt`). Holds no server state of its own beyond settings. |
| Voice bridge | `voice/bridge/` | Making Home Assistant's Piper and Whisper available to Open WebUI through an OpenAI-shaped API; optionally, her voice follows her mood (from `/api/lena/context`). |

## The Home Assistant integration

```mermaid
flowchart TB
    Events["Home Assistant events<br/>time, people, weather, worry sensors, sun"] --> Core
    Core["core.py — LenaCore<br/>listens, timers, saves, alerts"] -- "Feelings + event" --> Brain["brain.py<br/>pure functions"]
    Brain -- "Change" --> Core
    Core --> Store[(".storage<br/>feelings + memory, presence, routines")]
    Core --> Entities["select.py, todo.py, sensor.py, switch.py<br/>Mood, Energy, Moment, Memory,<br/>Spoke first, Routines, Do not disturb"]
    Core --> Briefing["briefing.py<br/>speaking first, gated by brain.may_speak"]
    Routines["routines.py<br/>habits from the recorder"] --> Core
    Around["around.py<br/>goodnight, special days, seasons,<br/>shopping, upkeep, photos, nicknames"] --> Context
    Wake["wake.py<br/>one display answers"] -- "claims" --> Brain
    Core --> Context["context(): time, home, feelings,<br/>memory, devices"]
    Context --> LLM["llm_api.py<br/>for HA's conversation agents"]
    Context --> View["view.py<br/>GET /api/lena/context"]
    Core --> Notify["notify.mobile_app_* alerts"]
```

- **`brain.py` decides; `core.py` does.** Every rule about feelings (what an hour, a storm or a homecoming does to her) is a plain function from her current `Feelings` to a `Change`, with no Home Assistant imports. That keeps the rules readable in one place and testable offline: `tools/check.py` drives every event through it, and `core.py` only gathers inputs, applies the change, saves it and updates entities.
- **Feelings are data, not code.** `feelings.yaml` lists each mood, energy and moment with a description of how it sounds; the descriptions go into her prompt. Renaming or adding one needs no code change unless a rule refers to it by name (`tools/check.py` catches that).
- **Reasons are kept true.** A feeling carries a reason ("It's raining."), and the hourly check rewrites news into how things are, or drops reasons that stopped being true, while the mood itself lingers.
- **Everything is configured in the UI** (a config and options flow). Nothing needs YAML.
- **Context is text.** `context()` renders the time (with part of day and light/dark), who's home, her feelings and her memory as prompt-ready Markdown. Home Assistant's agents get it through the LLM API; Open WebUI and the app fetch it over HTTP. With `?devices=1` it adds the exact names of exposed devices, because Home Assistant's tools match names exactly.
- **Two views, both read-only and token-protected:** `/api/lena/context` and `/api/lena/media` (Home Assistant's media browser, for the app's photo frame, with Immich photos at preview size).
- **Who and where, not voice ID.** She knows who she's talking with from the signed-in user (Assist's user, or the Open WebUI user's name matched to a Home Assistant person) and which room from the display's area; a shared wall display talks to the household. Bedrooms at night get soft, short answers and no speaking first.
- **One display answers** (`wake.py`). Each display that hears her name keeps recording and claims the turn with how clearly it heard (its level above its own room's noise, and the wake word's score); claims within a short window are one "Hey Lena", and `brain.wake_winner` picks one. It fails open: a display that gets no answer in time answers anyway, because two answers are better than none.
- **Speaking first is gated in one place.** `briefing.py` gathers what she might say (worries, welcome home, the morning briefing, heading out, follow-ups, late habits) and `brain.may_speak` decides, with a daily cap, a quiet half hour per display, bedrooms at night, the display's own state (never while it's listening, thinking or speaking) and the Do not disturb switch. Everything beyond worries and the briefing is off until chosen.
- **Around the house is context, not new tools.** `around.py` adds a few lines to her context (a Goodnight check in the evening, today's special days and seasonal moments, a getting-to-know-you question now and then, how to pick music, the shopping list, what's running low, the photo on the wall) and lets her house tools do the rest. A nickname goes through her existing remember tool (`kind: nickname`) and becomes an alias in Home Assistant's own registry, so Assist understands it too. The rules (holidays, solstices, the clocks, first frost, upkeep thresholds) are plain functions in `brain.py`.
- **Habits are learned, then watched before they're used.** `routines.py` reads four weeks of the recorder every night and `brain.learn_routine` keeps only regular habits (medians, by weekday and weekend). For the first two weeks she only shows what she believes on a sensor, so a wrong guess is caught before she says it.
- **Afterglow and her own opinions live in the context, not the Modelfile.** A moment that ends leaves a fading afterglow (in her context for a few hours, and a gentle pull on her hourly mood), and one of the memories saved as **hers** is put in mind each day. No new tools: memory gained optional `about`, `kind` and `follow_up` fields instead, so Open WebUI's tool descriptions stay as they were.

## Open WebUI

- **The filter** (`inlet`) runs before every request to the `lena` model: it fetches `/api/lena/context` (cached for a minute) and appends it to the system message. If Home Assistant is down she simply chats without it.
- **Time passing.** A model reads every message as if it came a moment ago. Wherever 30 minutes or more passed between two messages, she gets a system note there, and before the new message one saying how long it's been and that the earlier conversation is over; the Modelfile tells her not to pick an old topic back up. The filter adds them for Open WebUI's own page, from the times in the saved chat; the app adds them itself (`TimePassing.kt`, the same words) and the filter leaves its requests alone. Home Assistant's own Assist conversations need none: Home Assistant forgets one after a few minutes without a message.
- **Tool names.** Open WebUI names an MCP server's tools `<server ID>_<tool>` and answers "Tool not found" to any other spelling. The filter's `stream` step sees each tool call as her answer streams in and, when the name differs from one she was offered only in case or punctuation (a model writes the ID `home-assistant` as `home_assistant`), puts the offered name in its place. Only an offered tool, and only an unambiguous match, is used, so she never gets a tool she wasn't given.
- **Who and where.** The filter sends the Open WebUI user's name (and, from the Lena app, the display) so the context says who she's talking with and which room; the app marks a shared wall display so no one person is assumed.
- **The tool** exposes `remember` (with optional who it's about, a follow-up day and whether it's her own opinion), `forget`, `feel` and `add_calendar_event` to the model; each calls a Home Assistant action over REST (`lena.add_event` for events, sharing `events.py` with her voice tool), so the memory list, feelings and calendar rules stay in one place.
- Open WebUI keeps your chats, memories, notes, tools, knowledge and speech settings. The app reuses all of that through Open WebUI's own API rather than reimplementing it.

## The Android app

```mermaid
flowchart TB
    subgraph UI
        Main["MainActivity<br/>web view + drawer"]
        Chats["ChatsActivity<br/>All chats, folders"]
        Ask["AskActivity<br/>6 looks"]
        Dash["DashboardActivity"]
        Disp["DisplayActivity / LenaDream<br/>screen saver"]
        Settings["SettingsActivity"]
    end
    subgraph Services
        Api["Api.kt<br/>Open WebUI REST"]
        House["HomeAssistant.kt"]
        Voice["Voice.kt<br/>Ear / Mouth"]
        Wake["WakeWord.kt + MicroFrontend.java"]
        SignIn["SignIn.kt"]
        Upd["Updates.kt"]
    end
    subgraph Storage
        Prefs["Prefs.kt<br/>settings"]
        Secrets["Secrets<br/>keystore-encrypted"]
        Cookies["Web view cookies<br/>Open WebUI session"]
        Logs["Logs.kt<br/>rolling file"]
    end
    Main --> Api
    Chats --> Api
    Ask --> Api & Voice & House
    Dash --> House & Wake
    Disp --> Wake & House
    Api --> Cookies
    Api -. "session ended" .-> SignIn --> Secrets
    House --> Secrets
    Upd --> Secrets
```

Design choices worth knowing before changing anything:

- **One sign-in, the page's own.** You sign in to Open WebUI inside the web view (password, LDAP or single sign-on, even behind a proxy like Authentik). The native features read the resulting `token` cookie and send it only to your server's origin, so there's no API key to manage. If the session ends, `SignIn.kt` can sign in again with details you chose to save, encrypted with an Android keystore key.
- **Open WebUI's page is restyled, not rebuilt.** `assets/css/open_webui.css` (top frame only) recolors Open WebUI through its Tailwind color variables for a warm look and hides its call button; the drawer, All chats and the Chat | Home switch are native. If Open WebUI's markup changes, the page falls back to its own look.
- **Answers are written server-side and followed by polling.** `Api.ask` saves your message and an empty reply into the chat, then asks Open WebUI's `/api/chat/completions` to answer it with the model's tools, exactly as the web page does. The app then polls the chat until the reply is marked done. That way an answer finishes even if you close the screen, and "Lena finished" notifications can pick it up.
- **One chat for talking to Lena.** The Ask screen always continues the pinned "Assistant Lena" chat, found by id and, failing that, by name, so it's the same conversation on every device. Half the model's context is given to it, newest first, and never so much that Open WebUI's Context Compaction would make her answer wait: with compaction on, a request carries only as much conversation as fits under its threshold beside the rest of her prompt (measured from the size the model reported last time) and her tool results, starts from the chat's latest summary, and the app has Open WebUI compact the chat a few minutes after the conversation stops (`Compaction.kt`).
- **Notes for one request only.** The phone's time, "this will be read aloud", the lock-screen caution and a scheduled prompt's real text go in a system message with that request and are never saved into the chat. So do the notes on how much time passed (see Time passing above), each placed between the messages it's about.
- **The wall display signs Home Assistant in like the companion app.** It opens dashboards with `?external_auth=1` and answers the frontend's token requests through a message channel limited to your Home Assistant's origin. `assets/js/home_assistant.js` also hides Home Assistant's header and reports its views so Lena's bar can show them. Home Assistant's frontend isn't an API, so this is written to fail safe: if it breaks, the page just shows its own header.
- **One display answers, and each says what it's doing.** When the wake word fires with the integration, `WakeWord.kt` keeps the microphone handed off and recording while `WakeClaim.kt` asks the integration whether this display answers (with its level above the room's noise from `WakeLevel`); no answer within 1.5 seconds means answer. `DisplayPhase` (listening, thinking, speaking) is sent by `DisplaySync` the moment it changes and becomes the Assist satellite's state.
- **The wake word runs entirely on the device.** `MicroFrontend.java` is a bit-exact port of the audio front end Home Assistant's voice satellites use (the build checks it against the C), feeding microWakeWord models through LiteRT. Detection follows ESPHome: settle for a second, average over a window, and require ESPHome's voice activity model to agree. Nothing is recorded or sent until she hears her name.
- **Background work is WorkManager plus inexact alarms**, so no special permissions are needed: scheduled prompts, following unfinished replies, the alert check and the widget refresh.
- **Settings and secrets stay on the device.** Settings are a private preferences file; tokens and passwords are AES-GCM encrypted with a keystore key; backups and device transfers are disabled for all app data.
- **Updates come from your own GitHub releases**, checked against the release's `SHA256SUMS`, the package name, the build number and your signing key before Android's installer sees them.

## A request, end to end

Asking "Are the curtains open?" by voice on the wall display:

```mermaid
sequenceDiagram
    participant W as WakeWord (tablet)
    participant A as AskActivity
    participant O as Open WebUI
    participant F as Lena filter
    participant H as Home Assistant
    participant M as Ollama (lena)
    W->>A: heard "Hey Lena"
    A->>A: listen (phone or server speech-to-text)
    A->>O: save message, POST /api/chat/completions (+ time note)
    O->>F: inlet
    F->>H: GET /api/lena/context?devices=1
    H-->>F: time, home, feelings, memory, device names
    F-->>O: system message + context
    O->>M: chat with tools
    M->>O: tool call GetLiveContext(domain=cover, area=Living Room)
    O->>H: Home Assistant tool
    H-->>O: states
    O->>M: tool result
    M-->>O: "They're closed."
    loop until done
        A->>O: GET /api/v1/chats/{id}
    end
    A->>A: speak, then listen again or go back to the dashboard
```

## Trust boundaries

- The app talks only to the addresses you entered (Open WebUI, optional sign-in pages, optional Home Assistant) over HTTPS, plus GitHub's API when you check for updates. No analytics.
- Inside the app's web views, only those origins load; other links go to your browser, and anything else (`intent:`, `file:`, `javascript:`) is blocked. Script bridges exist only for their own origin and answer only the top frame; Lena's page scripts stop in frames, and on the wall display also on pages that aren't Home Assistant's frontend (apps proxied under `/api/`).
- Home Assistant's long-lived token and the Open WebUI filter's token are the main credentials; use a non-admin Home Assistant user for them.
- Her memory is added to prompts and shared with everyone who talks to her, so it must never hold secrets.

## Testing

| What | How |
|---|---|
| The rules, configuration consistency, versions, private data, the release scripts | `python3 tools/check.py` (offline, seconds; runs `tests/release/test_release.py`) |
| The integration in a real Home Assistant | `scripts/test_home_assistant.sh` (pytest-homeassistant-custom-component, oldest supported and latest) and `scripts/start_home_assistant.sh` (the newest release) |
| The app compiles, the wake word front end matches the C, she understands timers and alarms, Set up from your phone works, camera mode chooses right, failed requests are tried again only when safe, wake word loudness and display state, requests stay under Open WebUI's compaction threshold | `scripts/build_apk.sh`, `tests/app/frontend_check/run.sh`, `tests/app/commands_check/run.sh`, `tests/app/pairing_check/run.sh`, `tests/app/camera_check/run.sh`, `tests/app/connection_check/run.sh`, `tests/app/presence_check/run.sh`, `tests/app/compaction_check/run.sh` |
| Everything with real voices, models and devices | By hand; see the test steps in each setup guide |

## Building and releasing

The project lives on Gitea, which push-mirrors to GitHub, the public copy people install and update from. Gitea's runner runs every check and publishes releases without needing GitHub: its workflows use no actions (they come from GitHub) and run in Docker Hub images that already have the tools. GitHub runs the same scripts on the mirror, so both publish the same release from the same tag. How to release is in [CONTRIBUTING](CONTRIBUTING.md#releasing).

| File | What it does |
|---|---|
| `.gitea/workflows/test.yml` | Every push and pull request on Gitea: `tools/check.py`, the Open WebUI files on Python 3.11, the integration on Home Assistant 2026.12 and the latest, the newest Home Assistant starting, and the app's checks and build |
| `.gitea/workflows/release.yml` | Run workflow (a version) or a pushed `v*.*.*` tag on Gitea: the same tests, then the signed APK checked and published as the Gitea release |
| `.github/workflows/release.yml` | The same release on GitHub, started by the tag Gitea's mirror pushes (or its own Run workflow) |
| `.github/workflows/catch-up-releases.yml` | After each mirror push and every 6 hours: starts `release.yml` on each version's tag that has no GitHub release yet (GitHub starts nothing for a push of more than three tags) |
| `.github/workflows/build.yml` | A test build of the app on GitHub for each change to it, kept as the run's artifact |
| `.github/workflows/home-assistant.yml` | The integration's tests on GitHub, plus Home Assistant's hassfest and the Marketplace's checks, which only exist as GitHub actions |
| `scripts/release_notes.py` | Checks the tag against every part's version and the changelog; writes the notes (install steps, then the changelog section, linking to GitHub) |
| `scripts/check_apk.py` | Checks the APK as Lena's updater and Android will: signed with the release key, Lena's package and version, listed in `SHA256SUMS` |
| `scripts/publish_gitea_release.py` | Creates or updates the Gitea release and replaces its files, through Gitea's API |
| `scripts/missing_releases.py` | Which of Lena's versions GitHub has a tag but no release for, and whether a release is the newest (Latest) |
| `scripts/build_apk.sh` | Builds and names the APK and writes `SHA256SUMS` |
| `scripts/android_sdk.sh` | The Android SDK from Google, for the Gitea runner's Gradle image |
| `scripts/test_home_assistant.sh`, `scripts/start_home_assistant.sh` | The Home Assistant tests, from PyPI |
| `tests/release/test_release.py` | Tests for the release scripts, including publishing to a fake Gitea |
