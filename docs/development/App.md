# Development

[← Back to README](../../README.md)

Lena is Kotlin with Jetpack Compose. The only libraries are Google's Android Jetpack libraries and JetBrains' coroutines library; network calls use Android's built-in HTTP client and JSON parser.

## Files

The app is the Gradle project in `android/`. All app code is in `android/app/src/main/kotlin/io/github/soullink9/lena/`, and resources are in `android/app/src/main/res/`.

| File | What it does |
|---|---|
| `MainActivity.kt` | The app icon: opens Home (the wall display), or Settings until Home Assistant is set up, and closes. Lena has no chat screen. |
| `AskActivity.kt` | Talking to Lena: the six looks, listening, asking her agent through `AssistChat`, speaking, follow-ups, being cut in on, New conversation, the lock-screen mode, closing by itself on a wall screen, Share to Lena. |
| `Voice.kt` | Listening (Home Assistant's speech-to-text, `HaEar`, or the on-device recognizer, one per sheet, with a pause between sessions and a watchdog so it can't hang) and speaking (Home Assistant's voice, `HaMouth`, or the phone's), and her tone of voice. |
| `SettingsActivity.kt` | The settings screen and all its pages, in sections (Connections, Wall display, Talking to Lena, Device customization, About), with **Search settings**. Its `findable` list is what search finds: a new setting needs a line there too. |
| `Ui.kt` | The shared rows and groups the settings and lists are built from. |
| `Prefs.kt` | Stored settings and address checks. |
| `HomeAssistant.kt` | Everything the app asks Home Assistant: Assist (`/api/conversation/process`, its agents, and her agent from the Lena integration), speech-to-text and text-to-speech, her feelings, weather, shared memory, media, and the encrypted secret store (`Secrets`). |
| `Dashboard.kt` | The wall display: Home Assistant in a web view signed in through "external auth", Lena's single bar, the screen saver. |
| `AssistChat.kt` | Asking her agent, or for what's spoken the one that answers without thinking first: the ongoing conversation's id, the room's device, and the last thing she said (for the display). |
| `Apps.kt` | The apps list for the wall display, and choosing which apps it shows. |
| `DashboardWeb.kt` | Keeps the dashboards' web view when its screen closes and hands it to the next one, so Home Assistant isn't loaded again. Page messages go to the screen showing it. |
| `assets/js/home_assistant.js` | The wall display's script inside Home Assistant's page (top frame of the frontend only, not frames or proxied apps): sign-in bridge, hiding its header (and the Ingress Proxy integration's toolbar; on Settings and Profile, all but the tabs and buttons only that row has), Lena's Apps and Settings at the bottom of its menu, reporting its views. |
| `Display.kt` | Her clock and the screen saver (`DisplayActivity` and `LenaDream`). |
| `Finest.kt`, `Dots.kt` | Drawing something with every dot of a 4K or 8K TV, which an app's window doesn't have: the screen saver. |
| `Slideshow.kt` | The photo frame: loading albums, face-aware framing, transitions, the album picker. |
| `SlideProblems.kt` | The photos the slideshow couldn't show: one log entry for each reason, and how long to wait before the next photo. Plain Kotlin, checked by `tests/app/connection_check`. |
| `WakeWord.kt` | The wake word engines (microWakeWord and openWakeWord with LiteRT), the voice check, the listening loop, and the "stop" word (`StopWord`). |
| `CutIn.kt`, `CutInListener.kt` | Cutting in on her: listening for her name, a voice or "stop" while she thinks and speaks, in what the microphone hears without her own voice (`CutInListener`); and what it goes by, in plain Kotlin checked by `tests/app/presence_check`: when your turn is over (`EndOfTurn`), when she lowers her voice for someone and when they've cut in (`Interrupted`, checked by `tests/app/echo_check`), the same for a voice that can't be taken out (`TalkedOver`), how much of her answer was heard and where to go on (`Speech`), and telling her words from yours (`Words`). |
| `OwnVoice.kt`, `VoicePlayer.kt` | Hearing you while she speaks: playing her voice so that it's known what comes out of the speaker when (`VoicePlayer`, with Android's decoders, and Media3's Sonic for her tone), and taking that out of the microphone (`OwnVoice`, plain Kotlin, checked by `tests/app/echo_check`). A ringing alarm goes through both too. See [Cutting in](Cutting-In.md). |
| `SpeakerElsewhere.kt` | The same when a speaker elsewhere in the room says it: what it's playing, which may still be growing, how far it is, and whether she's an announcement there or ordinary sound (plain Kotlin, checked by `tests/app/echo_check`). `HaSpeakerMouth` in `Voice.kt` does the asking. See [Cutting in](Cutting-In.md#on-a-speaker-elsewhere). |
| `RoomActivity.kt`, `RoomTuning.kt`, `KnownRoom.kt` | Tuning her to a room: the screen, which records her name and a few of her sentences at different volumes (`RoomActivity`), trying which way of listening finds the name in them (`RoomTuning`, plain Kotlin, checked by `tests/app/room_check`), and what the device knows about its room for each speaker she speaks on, kept from one start to the next, with how loud she speaks on one elsewhere (`KnownRoom`). See [Cutting in](Cutting-In.md#tuning-her-to-a-room). |
| `Timers.kt`, `Ringing.kt`, `RingQueue.kt` | Lena's own timers and alarms: kept on the device and set on Android's alarm clock (`Timers`), ringing as a foreground service (`systemExempted`, Android's kind for apps that set exact alarms) with a full-screen Stop and Snooze screen (`Ringing`, `RingService`, `RingActivity`), and the next one for the dashboards and screensaver (`NextCountdown`). When several ring at once, `RingQueue` says whose turn it is. |
| `RingSound.kt` | An alarm sound rung with pauses (`RingSound`), and what the microphone hears in them (`RingPauses`), so "stop" can be heard; plain Kotlin, checked by `tests/app/echo_check`. See ["Stop" while an alarm rings](Cutting-In.md#stop-while-an-alarm-rings). |
| `Emergency.kt` | An emergency on a wall display: what the integration says with each sync (`Emergencies`, which also asks from the screens that don't sync), and the full-screen alarm that says it at full volume, listens and has the answers (`EmergencyActivity`). |
| `Room.kt`, `DisplaySync.kt` | This display in Home Assistant: registering with the Lena integration, its room, the room's speakers, its speech-to-text and voice, the speaker she speaks through and the sensors by which she speaks first (`Room`, also the device sent to Assist), and keeping in step with the integration (`DisplaySync`): collecting what her tools asked of this display (timers, alarms, reminders, volume, announcements), reporting what's set, taking over what's the same on every display (`SharedSettings`), and noticing someone walking in (`WalkIn` in `Presence.kt`), which wakes the screen and asks for a briefing. |
| `WakeClaim.kt`, `Presence.kt` | One display answers: when the wake word is heard, the display keeps recording and asks the integration whether it answers (`WakeClaim`), with how loud her name was above the room's own noise (`WakeLevel`); a display that gets no answer in time answers anyway. What this display is doing now, listening, thinking or speaking (`DisplayPhase`), sent to Home Assistant by `DisplaySync` as its Assist satellite's state, with the photo the slideshow is showing (`OnScreen`). `Presence.kt` is plain Kotlin, checked by `tests/app/presence_check`. |
| `Figure.kt`, `FigureActs.kt`, `FigureTravel.kt`, `FigureNooks.kt`, `FigureShow.kt`, `FigureWhere.kt`, `FigureCaption.kt`, `assets/figure/` | Her 3D figure, off until it's switched on for a device, and on one display at a time (`FigureWhere` asks Home Assistant whether it's this one). Where on the screen she is, sits and flies (`FigureStage`), what she does with her words (`FigureActs`), how she comes in and goes out (`FigureTravel`), where she hides (`FigureNooks`) and when a device gives up on a model (`FigureTries`), in plain Kotlin checked by `tests/app/figure_check`; and downloading and showing her over the wall display and the sheet (`FigureShow`), in a see-through page drawn with three.js, with a caption while she's being tested (`FigureCaption`). See [Her 3D figure](Figure.md). |
| `MicRelay.kt`, `QuestionSound.kt` | The wake word's microphone handed straight to the sheet (through a pipe to the recognizer's `EXTRA_AUDIO_SOURCE`, or to Home Assistant's speech-to-text), so it never closes between her name and your question. The question's sound is kept in memory until it's been turned into words (`QuestionSound`, plain Kotlin, checked by `tests/app/voice_check`): a recognizer that has to start again, or Home Assistant's taking over from it, gets it from the first word. `MicFeed`: Lena's own microphone piped to the phone's recognizer for every question, so the recognizer never opens the microphone itself (a Galaxy Z Fold6's got only silence that way). |
| `VoiceId.kt`, `SpeakerModel.kt`, `VoiceFeatures.kt`, `VoicesActivity.kt` | Who's talking: a copy of each turn's sound while she listens, turned into a voiceprint on the device and told to the integration just before the question (`VoiceId`), the voice model with LiteRT (`SpeakerModel`), the sound features it was trained on and the speech without the silence around it (`VoiceFeatures`, plain Kotlin, checked by `tests/app/voice_check`), and the screen where people teach her their voice or have it forgotten (`VoicesActivity`). Off unless the integration says so. See [Voices](Voices.md). |
| `HowSaid.kt` | How something was said, as nine numbers sent along with the voiceprint, while the integration wants them. Plain Kotlin, checked by `tests/app/tone_check` against the tool its weights were learned with. See [Tone of voice](Tone.md). |
| `Goodbye.kt` | What ends a conversation when it's said on its own ("thanks", "stop"), in the sheet, in the car and on a watch. "Goodnight" is answered the first time. Plain Kotlin, checked by `tests/app/onthego_check`. |
| `OnTheGo.kt`, `GoParts.kt` | A conversation without the sheet, for the car and a watch: listening, asking, speaking as it's written, listening again, and what's said when something fails. `OnTheGo` is plain Kotlin with everything else behind an interface, so `tests/app/onthego_check` runs whole conversations; `GoParts` is that interface on a real device. |
| `Watch.kt`, `WatchActivity.kt` | Lena on a Wear OS watch, in the same APK: whether this is a watch, its Wi-Fi while it's being set up, and her one round screen (`RoundPage`, `RoundButton` for anything else that shows there: `PhoneSetupActivity` and `RingActivity` have a small layout of their own). `MainActivity`, `AskActivity` and `SettingsActivity` go there on a watch. It uses plain Compose, no Wear library, and the manifest doesn't declare the watch feature, since Google Play would then take the phone app for a watch app. Watches run 32-bit Android, so `armeabi-v7a` has to stay in `abiFilters`. |
| `Car.kt`, `CarActivity.kt` | Your car's voice button over Bluetooth: the chosen car, whether Android may offer Lena for the button (`Car`), the car's microphone and speakers for one conversation (`CarLink`, through `BluetoothHeadset.startVoiceRecognition`), and the screen that answers the button, over the lock screen only for the chosen car. |
| `Loudness.kt` | Her speaking volume: set by her tool, quieter in quiet hours and louder in a noisy room (`RoomNoise`, measured by the wake word), always within her quietest and loudest (each kind of device has its own), and put back once the last overlapping reply is spoken (kept on disk in case she's closed mid-sentence). `AlarmVolume`: how loud alarms and timers ring, Android's own alarm volume. |
| `Commands.kt`, `AlarmDays.kt` | What she understands on her own before asking anyone: setting, asking about and cancelling timers and alarms, the answer when she had to ask back, and "stop" or "snooze" while one rings. The days an alarm is for are in `AlarmDays.kt`. `tests/app/commands_check/run.sh` checks it against example sentences on every build. |
| `java/…/MicroFrontend.java` | A line-for-line port of TensorFlow Lite Micro's audio front end, checked bit for bit against the C on every build. |
| `SharedSettings.kt` | What's the same on every display, set in Home Assistant (Configure → Displays): takes it over from each sync, and tells Home Assistant once what an older version had set here. |
| `Defaults.kt` | Every setting's default, written from `adjustments/defaults.env` by `tools/defaults.py`. Don't edit it by hand. |
| `Refresh.kt` | The refresh button in Settings: open screens reload their page when next shown. |
| `Connections.kt` | Keeping Home Assistant ready: tries a dropped connection again once the network is back (`retrying`, used by `HomeAssistant.kt`), checks it before asking (`ensure`), and checks it every few minutes on the wall display, and at once when the network comes back (`keepAlive`, `watchNetwork`). What each check found (`state`) is shown in Settings and the wall display's bar. |
| `Retry.kt` | Which failed requests are tried again and how long to wait (never a POST that may have reached the server), whether a question that got no reply may still be answered, and how often to look at an answer being written; the exceptions for refusals (a 403 says how to lift a Home Assistant ban). Plain Kotlin, checked by `tests/app/connection_check`. |
| `WallDisplay.kt` | The wall display on every screen: in dashboard mode each screen keeps the display on and, after **Screensaver after** without a touch (one clock for all screens), brings up the dashboard's screen saver. Every screen calls `WallDisplay.watch` in `onCreate` and `WallDisplay.touched` from `onUserInteraction`; a new screen needs both. `touched` also says that someone used this display, which Home Assistant goes by when a room has two (`rooms.py`); `waitAgain` only starts the wait again. |
| `Background.kt` | What happens after a restart or an update: timers and alarms are set again, and what removed features left behind is cleared. |
| `Alerts.kt` | This phone's own 15-minute check for her worries. |
| `Updates.kt` | Updating from GitHub releases (or your Gitea's): checking, downloading, verifying and installing. |
| `UpdateSource.kt` | Where updates come from: GitHub, or the Gitea address typed on the Updates page. |
| `PhoneSetupActivity.kt`, `Pairing.kt`, `Qr.kt` | Set up from your phone (every address and sign-in, encrypted on the phone, saved after OK here): the screen with its address and QR code, the page it serves on the home network (signing in, or a pasted token; a long-lived token made over Home Assistant's WebSocket API), and the QR code itself, written here rather than added as a library. |
| `CameraActivity.kt` | Camera mode's screen: the grid of still pictures, the spotlight, the views, the remote and touch, and the motion it watches while it's open. |
| `CameraDirector.kt` | What camera mode shows from moment to moment in each of its five views (plain Kotlin, checked by `tests/app/camera_check`). |
| `CameraFinder.kt` | Finds the cameras in Home Assistant's entities (one per device, UniFi Protect's streams) and their motion sensors and events (plain Kotlin, checked by `tests/app/camera_check`). |
| `CameraLook.kt` | Camera mode's look, after UniFi Protect's live view (its colors, the labels on the pictures), shared with its card on the TV home. How the grid fills the screen is `CameraGrid`, in `CameraDirector.kt`. |
| `CameraLive.kt`, `assets/camera/live.html` | The spotlight's live picture, all of it through Home Assistant: its WebRTC in a small page (not on a TV), signalled by the app so the page never holds the token, then its HLS (`CameraVideo.kt`), then its picture stream, then still pictures. Live only counts once a frame is drawn. |
| `CameraVideo.kt` | Plays a camera's HLS stream with Media3's ExoPlayer on a surface of its own, and looks at the surface so a black picture never counts as live. The player's reports to Android's media metrics are turned off (no telemetry). |
| `Showing.kt`, `ShowCamera.kt`, `ShowPicture.kt` | Showing her something: waiting, only while a question is open, for her to want to look, and the screen with the live picture, the red light and the countdown (`Showing`, `Viewfinder`); this device's camera, opened for one picture and closed (or for your side of a call), with Android's own camera calls (`ShowCamera`); and which size to take and which way is up, in plain Kotlin checked by `tests/app/camera_check` (`ShowPicture`). |
| `Calls.kt`, `CallActivity.kt` | Calls between rooms: what rings here or was asked for, and which device can have calls (`Calls`); the call's screen from choosing a room to hanging up, answering it by a button or by her name, and this side's camera (`CallActivity`). |
| `CallLink.kt`, `JitterBuffer.kt`, `CallWords.kt` | A call's connection to [calls.py](../home-assistant/Integration.md#calls-between-rooms), what's sent first and what's left out when it's slow, and coming back after losing it; the other side's voice waiting just long enough to be heard whole; and "answer" or "not now". Plain Kotlin, checked by `tests/app/call_check`. |
| `CallSound.kt`, `CallPicture.kt` | A call's microphone and speaker, with the other side's voice taken out of the microphone by `OwnVoice`; and making and showing its video with Android's own H.264 (`PictureSender`, `TheirPicture`). |
| `Teller.kt`, `Storytime.kt` | Telling a story ([stories.py](../home-assistant/Integration.md#stories) writes it): paragraph after paragraph with the next one's sound made ahead, stopping and going on in the middle of one, and what someone says in between that she needn't think about, in plain Kotlin checked by `tests/app/story_check` (`Teller`, `StoryWord`); starting one when the integration asks, and its dark screen (`Storytime`, `StoryScreen`). The sheet runs it. |
| `Game.kt`, `GameScreen.kt` | A game on this display ([games.py](../home-assistant/Integration.md#games) runs it): what the screen makes of the question, the score and what she says, how long to wait for an answer, and when people were only talking among themselves, in plain Kotlin checked by `tests/app/games_check` (`Game`); the game as each sync says it is, and its screen over any look (`Games`, `GameScreen`). The sheet goes on listening while one is on. |
| `PictureStream.kt` | Reads Home Assistant's camera picture stream (MJPEG) one picture at a time, for the live picture's last way. |
| `Shows.kt` | What's on this display's screen, for Lena to show, change and close by voice: what Home Assistant asked for, opened behind the sheet she's talking on (`Shows`), what such a screen can do (`ShowScreen`), and listening for her name on every screen that isn't the dashboards (`HerName`). |
| `Cameras.kt` | Which cameras are included and selected on this device, sensors picked by hand, opening camera mode, and listing Home Assistant's cameras. |
| `Together.kt` | Several people talking with her ([together.py](../home-assistant/Integration.md#talking-with-the-whole-family)): listening on after each answer, and staying silent for what wasn't for her (plain Kotlin, checked by `tests/app/connection_check`). |
| `HaSocket.kt` | A Home Assistant WebSocket connection that stays open (camera mode): calls, subscriptions and pings, on `MiniWebSocket`. |
| `TvHome.kt`, `TalkActivity.kt` | The TV home's rows (and the Apps row's order and Choose apps), and the Talk to Lena entry for a remote button. |
| `HomePage.kt` | What the TV's Home page shows of Home Assistant's floors, areas and entities (the favorites, the rooms, what each card says), and what OK does to each kind of device (plain Kotlin, checked by `tests/app/home_check`). |
| `TvHomePage.kt` | The TV's Home page itself: reading it over a `HaSocket`, following the states while it's on screen, and drawing the cards. |
| `Tv.kt` | Android TV: whether this is a TV, its screens always dark (`darkOnTv`, a watch's too), and the remote's buttons (OK held or search to talk, Menu for Settings). |
| `ReportActivity.kt`, `Report.kt` | Report this reply: shows the question and the reply to edit, then opens GitHub's form (`.github/ISSUE_TEMPLATE/reply_report.yml`) filled in with them. The app posts nothing itself. |
| `About.kt` | The addresses of the privacy policy and source code, and the list behind Settings → Licenses (keep it in step with `THIRD_PARTY_NOTICES.md`). |
| `Logs.kt`, `LogsActivity.kt` | Lena's own log file and Settings → Software version → Logs. |
| `Widgets.kt` | The Quick Settings tile (Talk to Lena) and the home screen widget. |
| `Markdown.kt` | The small Markdown renderer for the Ask sheet and notifications. |
| `Theme.kt` | Material You colors (Material's own before Android 12). |
| `Compat.kt` | What differs between Android 11 (TV boxes like the Shield) and newer Android: each newer feature checked once. |

| File | What it does |
|---|---|
| `android/app/src/main/AndroidManifest.xml` | Permissions, activities, the assistant and share registrations, tile, widget and receivers. |
| `res/xml/network_security_config.xml` | HTTPS only; which certificate authorities to trust. |
| `res/xml/data_extraction_rules.xml` | Keeps all app data out of backups and transfers. |
| `res/xml/shortcuts.xml` | The app icon's long-press shortcuts. |
| `res/xml/lena_widget_info.xml` | The widget's size and description. |
| `scripts/build_apk.sh`, `scripts/check_apk.py` | Build and name the APK with its `SHA256SUMS`; check it before a release. |
| `scripts/check_bundle.py` | Checks the app bundle Google Play takes, built beside every APK ([Publishing on Google Play](Google-Play.md)). |
| `.gitea/workflows/`, `.github/workflows/` | Build on every change and publish releases, on Gitea and on GitHub. See [How the build works](#how-the-build-works). |

## Versions

| Item | Version |
|---|---|
| Android | 11 (API 30) minimum SDK (for the Nvidia Shield; newer calls behind `Compat.kt` or a version check), 16 (API 36) target SDK, 17 (API 37.0) compile SDK, written `compileSdk { version = release(37) { minorApiLevel = 0 } }` because Google publishes Android 17 only as `platforms;android-37.0` (a bare `compileSdk = 37` looks for an `android-37` that doesn't exist). The compile SDK only decides which APIs the build can see, so it follows what the newest Jetpack libraries need; the target SDK changes how the app behaves and stays until the phone runs a newer Android. |
| Android Gradle Plugin | 9.5.3 (compiles Kotlin itself: no Kotlin Android plugin) |
| Gradle | 9.9.4 |
| Kotlin | 2.5.0 (Kotlin Gradle plugin and Compose compiler plugin, same version) |
| Compose BOM | 2026.09.00 (Compose 1.12, Material 3 1.4); material-icons-extended 1.7.8, its last release |
| Other Jetpack | activity-compose 1.13.0, core-ktx 1.19.1, lifecycle 2.11.1, media3 1.11.2 (exoplayer, exoplayer-hls), webkit 1.18.0, work 2.12.0, glance-appwidget 1.2.0 |
| Other libraries | kotlinx-coroutines-android 1.11.0, LiteRT 1.4.2 |
| In `assets/` | three.js 0.188.0, its needed parts ([Her 3D figure](Figure.md)) |
| Java | 17 language level; builds on JDK 17 or 21 |

Newer Jetpack releases may need a newer compile SDK. Check before raising a version. Held back on purpose:

- **Compose BOM 2026.11 and 2026.12 (Compose 1.13, Material 3 1.5)** build only against compile SDK 37.1, and Android Gradle Plugin 9.5 (9.5.3 as of December 2026) supports up to 37; 9.6 is still a preview. Move when a stable Android Gradle Plugin release supports 37.1.
- **LiteRT 2** (2.4 as of December 2026) has the `Interpreter` API that `WakeWord.kt` uses again since 2.1, CPU only, but its library adds foreground-service and NPU entries to the app's manifest and its own model-download support, so moving needs a look at the merged manifest and a test of the wake word on a phone and a TV. 1.4.2 is Google's current release for the `Interpreter` API.

## How Lena talks to Home Assistant

The app talks only to your Home Assistant, with the token from its settings (and GitHub or your Gitea for updates). The calls it makes:

| Call | What for |
|---|---|
| `GET /api/` | **Test connection** in settings |
| `GET /api/lena/context?memory=0` | How she feels, the weather, which agents are hers and her voice with feeling, from the Lena integration (the sheet, the wall display, house alerts) |
| `GET /api/lena/figure` | Her 3D model, once she's switched on ([Her 3D figure](Figure.md)) |
| `POST /api/lena/figure/where` | Whether she's on this display, held open for 3 seconds, while she's switched on and a screen of Lena's is showing ([One of her](Figure.md#one-of-her)). The answer also says whether she's hiding there or `looking` for a spot. With `found`, that somebody touched her in hide and seek |
| `POST /api/conversation/process` | Talking to her, to her agent with this display's device |
| `GET /api/states` | The speakers for Where she speaks, the speech engines, cameras |
| `GET /api/states/{entity}` | The room's motion and presence sensors, while the WebSocket that tells about them is down |
| `GET /api/config`, `GET /api/stt/{engine}`, `POST /api/stt/{engine}` | Hearing you through Home Assistant: the house's language, what the engine takes, then the recording |
| `POST /api/tts_get_url`, then the file it names | Her voice through Home Assistant, played on the device, or on a speaker while the device takes it out of its microphone |
| `POST /api/lena/say` | Her answer for a speaker while she's still writing it: `engine`, `language`, `options` and a first `piece` give an `id` and the `path` of a sound that's still growing; `id` and a `piece` add a sentence and give where it starts (`at`, milliseconds); `id` and `end` finish it |
| `POST /api/services/media_player/play_media`, `media_stop`, `volume_mute`, `volume_set` | Speaking through a Home Assistant speaker, stopping her there, and its volume |
| `POST /api/lena/display`, `/display/sync`, `/display/wake`, `/display/briefing`, `/display/reminder` | This display: registering, its room, what her tools asked of it, One display answers, Speaking first, whether a reminder that's due is for this room |
| `POST /api/services/lena/cancel_timer`, `pause_timer`, `resume_timer`, `snooze_worries`, `answer_emergency` | Cancelling, pausing or resuming a Home Assistant timer from the display; the worried banner's Snooze; an answer during an emergency |
| `POST /api/lena/show`, then `/api/lena/show/{look}` | While a question is open: whether she wants to see something, held open until she does; then the picture, or why there's none |
| `POST /api/lena/cut_in` | Someone cut in on her answer, and how much of it they'd heard |
| `GET /api/lena/media`, `?photos=1` | Picking the slideshow's album, and its photos |
| The photos' own paths (`/immich/…`, `/api/lena/photo/…`, `/media/…`) | The slideshow; only paths on your Home Assistant, never another address |
| `/api/websocket`, `/api/camera_proxy/…`, `/api/camera_proxy_stream/…`, `/api/hls/…` | Camera mode, and making a token when you sign in from your phone |
| Home Assistant's own pages | The wall display's dashboards, in a web view signed in with the token |

## The wake word models

`WakeWord.kt` runs two kinds of model with LiteRT:

- **Hey Lena** (`hey_lena.tflite`) and **Lena** (`lena.tflite`): microWakeWord streaming models, each with its `.json` (the cutoff and window are read from it), plus ESPHome's voice activity model (`vad.tflite`, `vad.json`), which runs on the same features. Detection follows ESPHome's `streaming_model.cpp`: the average over the window must pass the cutoff, not within 100 frames (one second) of starting or of the last detection, counted only while the latest probability is under the cutoff, and only if the voice model heard speech in the last second. **How sure she must be** moves the cutoff halfway towards 1 and widens the window by two (Fewer false starts), or lowers it by the same step (Easier to wake).
- **Hey Lena (new)** (`hey_lena_new.tflite`) and **Lena (new)** (`lena_new.tflite`): the same kind, run the same way, trained for Lena in December 2026 and there to be compared with the two above ([how they were made, and how well they do](Wake-Words.md)).
- Their input is the output of TensorFlow Lite Micro's audio front end, so `MicroFrontend.java` is a line-for-line port of that C code (and of KISS FFT's fixed-point FFT). It's Java because it's all integer arithmetic that relies on C's overflow behavior, which Java's `int`, `long` and `short` reproduce exactly. `tests/app/frontend_check/run.sh` builds the original C and compares both on test audio; the build workflow runs it, and it must match bit for bit.
- **Okay Nabu**, **Hey Mycroft**, **Alexa** and **Hey Home Assistant**, and the **stop** word: microWakeWord models like Hey Lena's, run the same way. The stop word (`StopWord`) always uses its model's own cutoff.
- **Hey Jarvis**: openWakeWord's `melspectrogram.tflite`, `embedding_model.tflite` and `hey_jarvis_v0.1.tflite`.

All the models are committed in `app/src/main/assets/wakeword/`, so the build downloads nothing for the wake word: `hey_lena.tflite` and `hey_lena.json` from [TaterTotterson/Tater-Wake-Words](https://github.com/TaterTotterson/Tater-Wake-Words) `microWakeWordsV6` at commit `6fb0b15` (MIT), `lena.tflite` and its `lena.json` from [TaterTotterson/microWakeWords](https://github.com/TaterTotterson/microWakeWords) at commit `022fd4b`, `vad.tflite` and `vad.json` from [esphome/micro-wake-word-models](https://github.com/esphome/micro-wake-word-models) `models/v2` at commit `40ff33f` (Apache 2.0, Open Home Foundation), `hey_mycroft.*` and `alexa.*` from the same repository's `models/v2` and `hey_home_assistant.*` from its `models/v2/experiments` at commit `40ff33f`, `okay_nabu.*` (release `okay_nabu_20241226.3`) and `stop.*` (release `stop`) from [kahrendt/microWakeWord](https://github.com/kahrendt/microWakeWord)'s releases, the versions Home Assistant Voice's firmware uses (Apache 2.0), and the three Hey Jarvis files from openWakeWord's v0.5.1 release. The C that `tests/app/frontend_check` compares against is in `tests/app/frontend_check/vendor/` for the same reason. (Gradle and the app's libraries still come from their official servers, as in any Android build.) Licences: openWakeWord's code Apache 2.0, its Hey Jarvis model CC BY-NC-SA 4.0 (non-commercial); the Hey Lena and Lena models MIT; Hey Lena (new) and Lena (new) are Lena's own, made with microWakeWord (Apache 2.0) from recordings listed in [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md); the front end is Apache 2.0 (TensorFlow) and BSD (KISS FFT).

## Building locally

There's no Gradle wrapper in the repository. Use Android Studio, or install Gradle 9.9.4, a JDK 17 or 21, and the Android SDK, then:

```sh
cd android
gradle assembleRelease
```

The APK lands in `android/app/build/outputs/apk/release/`. To sign with your key, set these first; otherwise it's debug-signed:

```sh
export LENA_KEYSTORE=/path/to/lena.jks
export LENA_KEYSTORE_PASSWORD='your password'
```

## How the build works

The same scripts build the app everywhere: `scripts/build_apk.sh` builds and signs the release APK, names it `lena-v<version>.apk` (or `lena-<commit>.apk` for test builds) and writes `SHA256SUMS`; for a release, `scripts/check_apk.py` then checks it the way the app's updater and Android will. It also builds the app bundle for Google Play, checks it (`scripts/check_bundle.py`: 64-bit code that works with 16 KB memory pages), and runs all of Android's lint: an error fails the build, a warning only shows in the report.

- **On Gitea** (where the project lives), `.gitea/workflows/test.yml` builds on every push, in the official `gradle:9.9.4-jdk21` image from Docker Hub. It has Gradle and a JDK but no Android SDK, so `scripts/android_sdk.sh` downloads Google's command-line tools, Android 17's platform (the compile SDK), the build tools and the platform tools from dl.google.com, and checks each against its SHA-256 before installing it. Nothing comes from GitHub, so it builds when GitHub is down. `tests/app/commands_check/run.sh` uses the Kotlin compiler inside Gradle there, as the image has no `kotlinc`.
- **On GitHub** (the public mirror), `build.yml` builds each change to the app on GitHub's Ubuntu runner, with the JDK and Android SDK already installed there and Gradle downloaded from gradle.org (checked against its published SHA-256), and keeps the APK and `SHA256SUMS` as the run's artifact. GitHub also keeps what Gradle downloaded (its plugins and the app's libraries) for the next build and for releases. Without that, every build fetched them all again, and Maven Central, which limits how much one internet address may ask for, sometimes refused GitHub's shared runners ("429 Too Many Requests", or only "Plugin ... was not found"). After a library update, just the new version is fetched. GitHub deletes the downloads after 7 days without a build; the next build then fetches everything again. To start afresh, delete the `app-downloads-` entries under **Actions → Caches**.
- **Releases** (`.gitea/workflows/release.yml` and `.github/workflows/release.yml`) load your signing key from the secrets, refuse to go on without it, and publish only after every test has passed. The release step is the only one allowed to write.

## Making a release

1. In `android/app/build.gradle.kts`, raise `versionCode` by one and set `versionName` (the date, for example `2026.12.5`; see [CONTRIBUTING](../../CONTRIBUTING.md#development-rules)). `versionCode` must always go up, whatever the name says: Android compares it, not the name.
2. Set the same version in `custom_components/lena/manifest.json`, and turn `## [Unreleased]` in `CHANGELOG.md` into `## 2026.12.5`. `tools/check.py` catches anything missed.
3. Commit and push.
4. On Gitea: **Actions → Release → Run workflow**, and enter the version without the v (`2026.12.5`).

It checks the version against every part and the changelog, runs every test, builds, signs and checks the APK, creates the tag (`v2026.12.5`) and publishes the release on Gitea. Gitea's push mirror then takes the tag to GitHub, whose release workflow publishes the same release there; that's the one the app updates from. Running it again for the same version updates that release rather than adding a second.

Pushing a tag yourself (`git tag -a v2026.12.5 -m "v2026.12.5" && git push origin main v2026.12.5`) does the same. The tag must match the version, or nothing is published. GitHub's **Actions → Release → Run workflow** releases from GitHub alone, with the same version box. More in [CONTRIBUTING](../../CONTRIBUTING.md#releasing).
