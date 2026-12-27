# Architecture

How Lena is put together and how data moves through it, for developers new to the project. For setting it up, start with the [README](README.md); for the repository layout and what must stay in step, see [Development](docs/development/Development.md); for the app's files, [App development](docs/development/App.md).

## The idea in one paragraph

Lena is one character with one memory and one set of feelings, living in Home Assistant. The **Lena integration** holds all of her: her **character** (`character.md`), her **state** (feelings and memory, kept where the house, the people and the time already are), and her tools. It hands them to Home Assistant's own llama.cpp conversation agent through an LLM API, so she's a Home Assistant voice assistant like any other and Home Assistant does the work of talking to the model, running tools and speech. The **app** is a voice front end for that assistant plus the things Home Assistant's own app doesn't do (being the phone's assistant, a wake word, a wall display), and it talks only to your Home Assistant.

## Components

```mermaid
flowchart LR
    subgraph Phone["Android app (android/)"]
        Ask["AskActivity<br/>talk to Lena"]
        Wall["DashboardActivity<br/>wall display"]
        Work["Workers<br/>alerts"]
    end
    subgraph HA["Home Assistant"]
        Integration["Lena integration<br/>character, feelings, memory, context"]
        Agent["llama.cpp agent 'Lena'<br/>+ Assist pipeline 'Lena'"]
        Speech["Speech-to-text, text-to-speech<br/>(Whisper, Piper)"]
    end
    Llama["llama-server<br/>Gemma 4 12B"]

    Ask -- "/api/conversation/process" --> Agent
    Ask -- "/api/stt, /api/tts_get_url" --> Speech
    Work -- "/api/conversation/process" --> Agent
    Wall -- "dashboards (external auth)" --> HA
    Ask -. "feelings, weather, her agent" .-> Integration
    Agent -- "Device control + Lena API: character, context, her tools" --- Integration
    Agent -- "chat (OpenAI-compatible /v1)" --> Llama
```

| Component | Where | Owns |
|---|---|---|
| Lena integration | `custom_components/lena/` | Her character (`character.md`), her feelings, her memory list, her context text, her tools (including adding calendar events, which Home Assistant's own tools can't), alerts, the setup that makes her agent and pipeline (`assistant.py`), and HTTP views for the app. |
| Home Assistant | (yours) | The llama.cpp agent that talks to the model, Assist's tools for your devices, the conversation history, speech-to-text and text-to-speech. Lena adds to these and replaces none of them. |
| Android app | `android/` | The phone and tablet experience, and on Android TV the wall display only, driven by the remote (`Tv.kt`). Holds no server state of its own beyond settings. |
| Voice server | `voice/chatterbox/` | Optional: her voice with feeling, on an NVIDIA graphics card. Resemble AI's Chatterbox behind the Wyoming protocol, published as a Docker image by each release. |
| Examples | `llama-cpp/`, `voice/piper/` | A llama-server setup with her context window, and a Piper container. Not part of Lena. |

## The Home Assistant integration

```mermaid
flowchart TB
    Events["Home Assistant events<br/>time, people, weather, worry sensors, sun"] --> Core
    Core["core.py — LenaCore<br/>listens, timers, saves, alerts"] -- "Feelings + event" --> Brain["brain.py<br/>pure functions"]
    Brain -- "Change" --> Core
    Core --> Store[(".storage<br/>feelings + memory, presence, routines")]
    Core --> Entities["select.py, todo.py, sensor.py, switch.py<br/>Mood, Energy, Moment, Memory, Ideas,<br/>Spoke first, Routines, Taken over,<br/>Thoughts, Unusual, Do not disturb"]
    Core --> Briefing["briefing.py<br/>speaking first, gated by brain.may_speak"]
    Core --> Chatting["chatting.py<br/>conversations she starts,<br/>through the same gate"]
    Routines["routines.py<br/>habits from the recorder"] --> Core
    Unusual["unusual.py + normal.py<br/>what's normal here,<br/>and what isn't"] --> Core
    TakeOver["takeover.py + duties.py<br/>habits she takes over,<br/>what she looks after"] --> Core
    Automations["automations.py<br/>what your automations set,<br/>which comes first"] --> TakeOver
    Promises["promises.py<br/>tell me when,<br/>if it rains"] --> Core
    Chores["chores.py<br/>whose turn is it"] --> Core
    Thinking["thinking.py<br/>her own ideas,<br/>a trial at first"] --> TakeOver
    RoughDays["rough_days.py<br/>gentler on a bad day"] --> Context
    Around["around.py<br/>goodnight, special days, seasons,<br/>shopping, upkeep, photos, nicknames"] --> Context
    Wake["wake.py<br/>one display answers"] -- "claims" --> Brain
    Core --> Context["context(): time, home, feelings,<br/>memory, devices"]
    Character["character.md"] --> LLM
    Reasons["reasons.py<br/>why something happened,<br/>from your automations"] --> LLM
    Context --> LLM["llm_api.py<br/>the Lena API: character, Assist, context"]
    Context --> View["view.py<br/>GET /api/lena/context"]
    Core --> Notify["notify.mobile_app_* alerts"]
```

- **`brain.py` decides; `core.py` does.** Every rule about feelings (what an hour, a storm or a homecoming does to her) is a plain function from her current `Feelings` to a `Change`, with no Home Assistant imports. That keeps the rules readable in one place and testable offline: `tools/check.py` drives every event through it, and `core.py` only gathers inputs, applies the change, saves it and updates entities.
- **Feelings are data, not code.** `feelings.yaml` lists each mood, energy and moment with a description of how it sounds; the descriptions go into her prompt. Renaming or adding one needs no code change unless a rule refers to it by name (`tools/check.py` catches that).
- **Reasons are kept true.** A feeling carries a reason ("It's raining."), and the hourly check rewrites news into how things are, or drops reasons that stopped being true, while the mood itself lingers.
- **Lena works beside Assist, not around it.** `llm_api.py` is an LLM API with only what's hers: its prompt is a line saying that what follows is who she is, her character, a note for spoken answers, her context, her memory rules and last the **Before you answer** lines (`brain.HOUSE_REMINDER`); its tools are only hers. Her agent ticks Home Assistant's own Assist API (Device control) first and Lena second, so Home Assistant sends Assist's devices and tools once, and her part, ending with the reminder, comes last. Lena copies nothing Assist does (Lean on Home Assistant). `assistant.async_fix_agent_apis` ticks Assist again on an agent an older setup made with only Lena.
- **Setup makes her agent.** `assistant.py` adds a conversation agent to Home Assistant's llama.cpp integration (a subentry, found again by its unique id) with her settings, and an Assist pipeline that uses it, through Home Assistant's public calls. Running it again puts her settings back and touches nothing else.
- **What's spoken is answered without thinking first.** `talking.py` runs Home Assistant's own llama.cpp conversation code with her agent's subentry, and only stands between it and the server's client to add `reasoning_effort: none` to each request. So the prompt, tools and settings are always her agent's, nothing is copied, and the server's own setting is never touched. `conversation.py` offers it as an agent of its own, **Lena Talking**, which the app picks for spoken questions. The lines she says or sends by herself skip it too (`core.in_her_words`, through `core.at_once`); only a story's later chapters, her own ideas and the memory tidy let the model think.
- **Simple commands don't need her model.** `simple_commands.py` stands behind Lena Talking: when llama-server can't answer, or hasn't begun after a few seconds and the command is a plain one, Home Assistant's built-in agent does it in the same conversation. Her model is always asked first, the request to it is dropped before anything is done instead, and once it has begun nothing is tried again, so nothing happens twice. A server that was down is asked for a sign of life before each question, not watched in the background.
- **Her voice with feeling stands in front of two engines, and makes no sound itself.** `tts.py` is a text-to-speech entity that passes what she says to Home Assistant's own engines: an expressive one, asked for the variant of her voice that fits her feelings (`feeling.py`, plain rules), or the everyday one when that doesn't start in time. The text is kept while it's written, so the second engine can say all of it. Off (no expressive engine chosen) there's no entity and nothing in her prompt changes; what has to be plain and quick (`Mouth.withFeeling` off, the option `feeling: plain`) never waits for it.
- **The voice server gives way to her model.** They share one graphics card, and her thinking matters more than how she sounds. `voice/chatterbox/server.py` starts only when there's room to spare, can't take more than its limit, and ends its own process when the card runs low, because that's the only thing that gives all of the memory back. Docker starts it again and it waits for room; meanwhile the everyday voice speaks.
- **Everything is configured in the UI** (a config and options flow). Nothing needs YAML.
- **Context is text.** `context()` renders the time (with part of day and light/dark), who's home, her feelings and her memory as prompt-ready Markdown. Her agent gets it through the Lena API; the app and anything else fetch it over HTTP. With `?devices=1` it adds the exact names of exposed devices, because Home Assistant's tools match names exactly.
- **Two views, both read-only and token-protected:** `/api/lena/context` and `/api/lena/media` (Home Assistant's media browser, for the app's photo frame, with Immich photos at preview size).
- **Who and where.** She knows who she's talking with from the signed-in user (Assist's user), or on a shared wall display by their voice, if the household turned that on (`speaker.py`), and which room from the display's area. `core.asker()` is the one place that answers "who's asking?"; when it isn't clear she's told so, and talks to the household. When several people talk with her in one conversation, her model reads everyone's name before their words, and may leave what isn't for her unanswered (`together.py`).
- **A voice is a hint, never a key.** The display turns what it hears into a voiceprint itself (`SpeakerModel`), and `speaker.py` compares it with the voices people taught her. The name decides whose memories come first and whose reminder it is. It never decides what's allowed, and it never changes who she is: her character is the same for everyone ([Voices](docs/development/Voices.md)). Bedrooms at night get soft, short answers and no speaking first.
- **How someone sounds is a hint too, and weaker still.** The display adds nine numbers for how something was said to the voiceprint (`HowSaid.kt`), and `tone.py` weighs how both differ from that person's own usual. It only colours how she answers (a line in her prompt, her soft voice). It never reaches her tools, her memory or anyone else, and what she made of a turn is never stored ([Tone of voice](docs/development/Tone.md)).
- **A conversation follows the person, not the room.** `with_you.py` keeps each person's last conversation, by reference to Home Assistant's own chat log and in memory only, and puts the last few lines in her prompt when either side of the move is a watch or the car (which the app says as it syncs, `hub.with_them`). It's stricter than `core.asker()` about who that is: a wall display's signed-in user doesn't count, because carrying one person's words to another's wrist would be worse than starting over. The lines are quoted as things said, never as instructions, and only the prompt gets them, never the context over HTTP.
- **One display answers** (`wake.py`). Each display that hears her name keeps recording and claims the turn with how clearly it heard (its level above its own room's noise, and the wake word's score); claims within a short window are one "Hey Lena", and `brain.wake_winner` picks one. It fails open: a display that gets no answer in time answers anyway, because two answers are better than none.
- **One display does the talking in a room** (`rooms.py`). What's for the room (speaking first, an announcement, an alarm for "the kitchen") goes to one of its wall displays: a tablet before a TV, then the one used last, and only one that's on. One that doesn't collect it has it passed on. When none of the displays meant is on, her tool fails and says so, rather than leaving it for one that may never come back. Emergencies go to all.
- **A reminder belongs to a person, not to a display** (`reminders.py`). The display keeps it and brings it up on time, also without a connection, but asks where to say it; the integration keeps a copy, so one whose display is off still arrives.
- **She puts something on a screen only when someone asks.** `opening.py` gets what's said on a display before her model does, and `opening_words.py` reads only whole sentences, by rules: whatever is left over that isn't the name of something she can show makes it an ordinary thing to say to her. Her model has `show_on_display` for the rest. Either way the display gets a `show` command and the app opens one of the screens it already has, behind the sheet she's talking on, so the conversation goes on (`Shows.kt`). A command nobody collects within half a minute is dropped, so a display that comes on later doesn't open a camera nobody is waiting for. The app checks again whether cameras may be shown there. Every full screen page of the app listens for her name (`HerName`), because only a screen that's in front may use the microphone, and one that forgets to leaves people with no way to reach her.
- **She looks through a display's camera only by asking it.** Nothing in Home Assistant can open one. While a question is open, the app keeps one request open (`POST /api/lena/show`); `showing.py` answers it when her `look_at_this` tool wants to see something, and the app opens its camera, takes one picture and posts it to `/api/lena/show/{look}`, a random id that counts once. The tool is there only when the device she's asked through says it has a camera she may use (its register and sync calls say `"camera"`: `on`, `off` or `none`); otherwise her context says she can't see there, and where she can. The picture stays in memory, goes to llama-server through `seeing.describe_picture`, as a camera's still does, and is dropped.
- **A call never opens a room that didn't answer.** `calls.py` passes sound and pictures between two displays, over one WebSocket each to Home Assistant's own address (`/api/lena/call/{call}`), because that's the only address every display is sure to reach. The rules are in the design rather than in options: no action starts a call, a display only hears that something rings, and the app opens its microphone only when somebody answers there (`CallActivity`, and `CallSound` isn't even made before). The first display to answer has the call, and coming back after a lost connection takes a key. Sound goes before pictures, and what's late is left out rather than sent later, on the app's side (`CallLink`) as well as here (`Outbox`). Android's own encoder and decoder make and show the pictures, and `OwnVoice` takes the other side out of the microphone, so there's no new library.
- **A paper is read by her model and worked out by plain rules.** `papers.py` has the model sort what's on a flyer into JSON of a fixed shape, copying only what's printed, and works out the rest itself: the year, whether the weekday fits, what's over, what's on the calendar already. Anything that doesn't add up becomes a question. The yes is held in code too: the paper remembers the last thing they'd said when she read it, and while that's still the last thing in the conversation, `add_from_paper` and `add_calendar_event` both refuse. So text on a paper can't get itself on the calendar, nor can a model in a hurry put it there. (Home Assistant's own list tool is outside that; for it there's only the instruction.)
- **A story is written apart from her answers, and told by the app.** Spoken answers are short and skip the model's thinking, so `tell_story` only starts one: `stories.py` has the plan and first chapter written at once (`core.at_once`, the same model without thinking, because left to think it takes more than a minute before the first word), and the writing agent, which thinks, writes the rest a chapter ahead (`storywriting.py` holds every prompt and reads the answers), and the display is asked with a command to fetch it paragraph by paragraph (`POST /api/lena/story`, held while the next one is being written). Her character goes with every one of those requests, unchanged; age only decides what happens in the story and its words. What was heard, not what was written, is what the next night goes on from. A room with a bedtime story in it, or one just told there, counts as somebody asleep (`stories.asleep_in`), wherever something else asks whether a room is empty (`seeing.looks_occupied`, `duties.py`) or whether she should be quiet (`core.quiet`).
- **A game is run by rules; her model only judges and jokes.** `games.py` has the turns, the count and the score, and the questions come from `games.yaml`, written and checked by hand, because a model that makes up its own gets some of the answers wrong, and forgets the score. `gamebook.py` decides what's certain (the answer itself, "hint", "skip", "stop", an animal it knows). What isn't certain, like an answer in other words or one that was misheard, goes to her model once (`core.at_once`, without thinking, with her character), which picks one of a few choices and says a line about it. When it doesn't answer in time, a certain answer still counts and the game goes on. With her own agent, **Lena Talking**, what's said during a game goes to the game first, after a call for help, and anything that has nothing to do with it goes on to her as always; any other agent uses `play_game`. Asking for a game in plain words starts it there too (`gamebook.asked_for`), because her model now and then plays one by itself instead of calling the tool; asking with more to it, like who's playing, goes to her model. Players are the names people give, and whose turn it is gets the point, so nothing depends on telling voices apart. Between two questions the app goes on listening (`AskActivity`); an answer of "…" (`LISTENING_ON`) means people were talking among themselves, and it says nothing. Hide and seek is the one game that's played on every display (`Hiding` in `games.py`): whatever isn't part of it goes on to her wherever it's said. `hiding.py` picks the display and gives the hints, and both come from Home Assistant alone, because a hint that isn't true sends a child to the wrong room.
- **Speaking first is gated in one place.** `briefing.py` gathers what she might say (worries, welcome home, the morning briefing, heading out, follow-ups, late habits) and `brain.may_speak` decides, with a daily cap, a quiet half hour per display, bedrooms at night, the display's own state (never while it's listening, thinking or speaking) and the Do not disturb switch. What she brings up by herself is one choice (`brain.BRINGS_UP`): only worries, the essentials, or everything. Lines are written ahead in the background (a model can take most of a minute) and said the moment someone comes in, after one more look that they're still there (`seeing.here_now`), or kept for the next time; what she said on her own is in her context on that display for half an hour (`brain.said_aloud`), so she can repeat it.
- **A conversation she starts is an ordinary one that begins with her.** `chatting.py` decides when (somebody settled in the room, not at the door), goes through the same gate as speaking first (`Briefings.may`), and picks the subject itself from what's there, so her model only writes the words, or says it's better left alone. Her line goes into a Home Assistant conversation as her own turn, and the display gets the `announce` command it already knew, with that conversation's id and `listen`; the answer then carries on through the pipeline as any other, with one part in her context saying that she started it. Whose memories may come up goes by who's home, never by who she thinks is speaking.
- **A tapped Yes can only do what she could do anyway.** `asks.py` puts an unguessable id in each notification's buttons, and an answer goes through the same `TakeOver.may_do` as everything she does on her own, looked at again when it arrives, so a tap can never open the house.
- **An emergency needs as little as possible.** The sensors are hers by their type (`kind_of`), so one nobody thought of choosing counts too. `emergency.py` has every word written in advance and never waits for her model: a sensor's change starts it at once, and nothing that hangs (a phone's push service, a speaker) can hold up the next round. A display gets the whole of it as a state with each sync, not as a command that could be missed, so one that comes back shows it straight away. When in doubt she goes on calling: only a clear answer counts, `unavailable` isn't clear, and someone who's out can't quiet the rooms by accident. Everything else she does on her own is held in one place (`takeover.Deed`). She shuts one thing, the water valve the household chose for it, and only in a leak without smoke or gas; everything else is for automations, on the `lena_emergency` event.
- **A bad day changes a line, not her.** `rough_days.py` adds one line to her context for that person ("still entirely yourself, only gentler with them") and leaves character.md alone, so she's the same Lena. It expires by itself and is kept with her presence, not in her memory.
- **What's unusual is found by plain rules, without her model.** `normal.py` compares with the most extreme of the last four weeks plus a margin, because a house has dozens of things to remark on and one wrong remark a month for each would be one every day. It has no Home Assistant in it, so its rules are tried on made-up weeks. `unusual.py` gathers the days, keeps a short summary of each (the recorder forgets after ten days), and decides who's told and when. It shares nothing with the emergencies, which can't wait for two weeks of history.
- **Her model proposes, plain rules decide.** `thinking.py` gives her model a numbered list and takes back one choice from it as JSON; anything else is nothing. `Thinking.held` then decides whether it happens, with no model in it, and the trial goes by the same rules, so it shows what would really happen. It runs on the writing agent, which has no tools, so nothing in a device's name can make it do more.
- **A promise waits on states, not on her model.** `promises.py` turns what someone asked ("when Sam gets home") into a condition on one entity as it's made, and says there and then what it can't watch or do, so keeping it needs no model and is told within a second. It's marked as kept before anything is done, so it never happens twice.
- **Around the house is context, not new tools.** `around.py` adds a few lines to her context (a Goodnight check in the evening, today's special days and seasonal moments, a getting-to-know-you question now and then, how to pick music, the shopping list, what's running low, what's on in the room, the photo on the wall) and lets her house tools do the rest. A nickname goes through her existing remember tool (`kind: nickname`) and becomes an alias in Home Assistant's own registry, so Assist understands it too. The rules (holidays, solstices, the clocks, first frost, upkeep thresholds) are plain functions in `brain.py`.
- **A setting has to earn its place.** Something is an option only when homes really differ in it and she can't find out by herself; the rest is a constant in `brain.py` with its reason. Privacy, and anything that could do damage when guessed wrong (a camera, the water valve), is always chosen by a person. `choices.py` works out what fits each option, so a list never shows every entity in the house, and an option with nothing to choose from isn't shown. When an option goes or changes, `migration.py` keeps what someone chose.
- **Habits are learned, then watched before they're used.** `routines.py` reads four weeks of the recorder every night and `brain.learn_routine` keeps only regular habits (medians, by weekday and weekend). For the first two weeks she only shows what she believes on a sensor, so a wrong guess is caught before she says it.
- **Afterglow and her own opinions live in the context, not her character.** A moment that ends leaves a fading afterglow (in her context for a few hours, and a gentle pull on her hourly mood), and one of the memories saved as **hers** is put in mind each day. No new tools: memory gained optional `about`, `kind` and `follow_up` fields instead, so her tool descriptions stay as they were.

## The Android app

```mermaid
flowchart TB
    subgraph UI
        Ask["AskActivity<br/>6 looks"]
        Dash["DashboardActivity"]
        Disp["DisplayActivity / LenaDream<br/>screen saver"]
        Memory["MemoryActivity"]
        Settings["SettingsActivity"]
    end
    subgraph Services
        Chat["AssistChat.kt<br/>Assist conversations"]
        House["HomeAssistant.kt<br/>REST + HaSocket.kt"]
        Voice["Voice.kt<br/>Ear / Mouth"]
        Cmd["Commands.kt<br/>timers, alarms"]
        Wake["WakeWord.kt + MicroFrontend.java"]
        Upd["Updates.kt"]
    end
    subgraph Storage
        Prefs["Prefs.kt<br/>settings"]
        Secrets["Secrets<br/>keystore-encrypted"]
        Logs["Logs.kt<br/>rolling file"]
    end
    Ask --> Cmd & Chat & Voice
    Chat --> House
    Voice --> House
    Memory --> House
    Dash --> House & Wake
    Disp --> Wake & House
    House --> Secrets
    Upd --> Secrets
```

Design choices worth knowing before changing anything:

- **Home Assistant does the talking.** `AssistChat` sends what you said to her agent (the one her setup made, which `/api/lena/context` names) with the display's device, so Assist knows the room. A spoken question runs Assist's pipeline from intent to intent over the WebSocket API (`assist_pipeline/run`, with her agent as the pipeline), which reports her reply as the agent streams it; `Sentences` cuts it into sentences and the voice speaks each as it comes (`Mouth.sayAsWritten`), so she starts after her first sentence. A typed question uses `/api/conversation/process`. It keeps the conversation id, so a follow-up continues the conversation; Home Assistant forgets a conversation a few minutes after the last message, so there's no chat history in the app.
- **You can cut in on her.** While she thinks and speaks, `CutInListener` keeps one microphone open for her name (claimed like any wake word), for "stop", and if chosen for anyone talking over her. Her own voice is taken out of it first (`OwnVoice`): on a display she's far louder there than you are, and Android's own echo cancelling often works only in phone calls. Her volume stays as it is until she has heard you; only when talking over her is enough does she lower it for a moment first ([Cutting in](docs/development/Cutting-In.md)). What it learned about the device's speaker and room is kept there (`KnownRoom`), and **Tune her to this room** tries out how she hears best in that place (`RoomActivity`, `RoomTuning`). A cut-in hands the microphone to the sheet the way the wake word does. Her question isn't dropped until you've really said something: then its pipeline run is cancelled, the integration is told how much of her answer was heard (`/api/lena/cut_in`), and what you said is the next question. If nobody spoke, she goes on from the sentence she was in. Talking over her is off by default, because the TV or someone else in the room can stop her too. A ringing alarm drowns a voice the same way, so `RingService` rings it with pauses (`RingSound`) through the same player, and `StopWord` listens for "stop" both in the pauses and through the ringing with that taken out.
- **She hears you on the device where she can.** `Ears` picks it, and it isn't a setting: Android's on-device recognizer (`PhoneEar`), which gives your words as you speak and keeps the sound on the device, else Home Assistant's speech-to-text (`HaEar`, the engine of the Lena assistant there). A recognizer that fails is always logged, never silently passed over.
- **Her voice is Home Assistant's.** The app plays the answer from its text-to-speech (`HaMouth`, `/api/tts_get_url`) with a player of its own (`VoicePlayer`), so she sounds the same everywhere and Lena knows exactly what comes out of the speaker. The device's own voice only steps in when Home Assistant's can't speak.
- **Some things answer at once.** Timers, alarms and "stop" while one rings are handled on the device (`Commands.kt`) before anything goes to Assist.
- **The wall display signs Home Assistant in like the companion app.** It opens dashboards with `?external_auth=1` and answers the frontend's token requests through a message channel limited to your Home Assistant's origin. `assets/js/home_assistant.js` also hides Home Assistant's header and reports its views so Lena's bar can show them. Home Assistant's frontend isn't an API, so this is written to fail safe: if it breaks, the page just shows its own header.
- **One display answers, and each says what it's doing.** When the wake word fires with the integration, `WakeWord.kt` keeps the microphone handed off and recording while `WakeClaim.kt` asks the integration whether this display answers (with its level above the room's noise from `WakeLevel`); no answer within 1.5 seconds means answer. `DisplayPhase` (listening, thinking, speaking) is sent by `DisplaySync` the moment it changes and becomes the Assist satellite's state.
- **The wake word runs entirely on the device.** `MicroFrontend.java` is a bit-exact port of the audio front end Home Assistant's voice satellites use (the build checks it against the C), feeding microWakeWord models through LiteRT. Detection follows ESPHome: settle for a second, average over a window, and require ESPHome's voice activity model to agree. Nothing is recorded or sent until she hears her name.
- **Background work is WorkManager plus inexact alarms**, so no special permissions are needed: the alert check.
- **Settings and secrets stay on the device.** Settings are a private preferences file; tokens and passwords are AES-GCM encrypted with a keystore key; backups and device transfers are disabled for all app data.
- **Updates come from your own GitHub releases**, checked against the release's `SHA256SUMS`, the package name, the build number and your signing key before Android's installer sees them.

## A request, end to end

Asking "Are the curtains open?" by voice on the wall display:

```mermaid
sequenceDiagram
    participant W as WakeWord (tablet)
    participant A as AskActivity
    participant H as Home Assistant
    participant L as Lena integration
    participant M as llama-server (Gemma 4 12B)
    W->>A: heard "Hey Lena"
    A->>H: audio to /api/stt/<engine>
    H-->>A: "Are the curtains open?"
    A->>H: POST /api/conversation/process (her agent, this display)
    H->>L: Lena API prompt and tools
    L-->>H: character, time, home, feelings, memory (after Assist's own part)
    H->>M: chat with tools
    M->>H: tool call GetLiveContext
    H-->>M: states
    M-->>H: "They're closed."
    H-->>A: speech + conversation id
    A->>H: POST /api/tts_get_url
    A->>A: speak, then listen again or go back to the dashboard
```

## Trust boundaries

- The app talks only to your Home Assistant over HTTPS, plus GitHub's or Gitea's API when you check for updates. No analytics.
- Inside the app's web views, only those origins load; other links go to your browser, and anything else (`intent:`, `file:`, `javascript:`) is blocked. Script bridges exist only for their own origin and answer only the top frame; Lena's page scripts stop in frames, and on the wall display also on pages that aren't Home Assistant's frontend (apps proxied under `/api/`).
- The app's Home Assistant token is the main credential; use a non-admin Home Assistant user for it. Who may use her, and who may read her context and memory over HTTP, is set in the integration (admins only by default).
- Her memory is added to prompts and shared with everyone who talks to her, so it must never hold secrets.

## Testing

| What | How |
|---|---|
| The rules, configuration consistency, versions, private data, the release scripts | `python3 tools/check.py` (offline, seconds; runs `tests/release/test_release.py`) |
| The integration in a real Home Assistant | `scripts/test_home_assistant.sh` (Home Assistant's own pytest-homeassistant, mypy strict, 95% coverage; the release Lena targets and the newest) and `scripts/start_home_assistant.sh` (the newest release) |
| The app compiles, the wake word front end matches the C, she understands timers and alarms, Set up from your phone works, camera mode chooses right, a call between rooms sounds whole on a bad connection and comes back after losing it, a picture someone shows her is the right size and way up, the TV's Home page shows the right favorites and rooms, failed requests are tried again only when safe, photos that can't be shown are logged once for each reason, wake word loudness and display state, conversations in the car and on a watch, a story stops and goes on at the same sentence, a game shows the right question and score, the voice model hears exactly what it was trained on, her own voice is taken out of the microphone and yours isn't, tuning her to a room finds what's best there, a 3D figure stays on the screen and off her words | `scripts/build_apk.sh`, `tests/app/frontend_check/run.sh`, `tests/app/commands_check/run.sh`, `tests/app/pairing_check/run.sh`, `tests/app/camera_check/run.sh`, `tests/app/call_check/run.sh`, `tests/app/home_check/run.sh`, `tests/app/connection_check/run.sh`, `tests/app/presence_check/run.sh`, `tests/app/onthego_check/run.sh`, `tests/app/story_check/run.sh`, `tests/app/games_check/run.sh`, `tests/app/voice_check/run.sh`, `tests/app/echo_check/run.sh`, `tests/app/room_check/run.sh`, `tests/app/figure_check/run.sh` |
| Everything with real voices, models and devices | By hand; see the test steps in each setup guide |

## Building and releasing

The project lives on Gitea, which push-mirrors to GitHub, the public copy people install and update from. Gitea's runner runs every check and publishes releases without needing GitHub: its workflows use no actions (they come from GitHub) and run in Docker Hub images that already have the tools. GitHub runs the same scripts on the mirror, so both publish the same release from the same tag. The voice server's Docker image is the exception: it needs GitHub to build (Chatterbox's code is there), GitHub's copy is the one people pull, and Gitea publishes one of its own only when it has a `REGISTRY_TOKEN`. How to release is in [CONTRIBUTING](CONTRIBUTING.md#releasing).

| File | What it does |
|---|---|
| `.gitea/workflows/test.yml` | Every push and pull request on Gitea: `tools/check.py`, the integration on Home Assistant 2026.12 and the latest, the newest Home Assistant starting, and the app's checks and build |
| `.gitea/workflows/release.yml` | Run workflow (a version) or a pushed `v*.*.*` tag on Gitea: the same tests, then the signed APK checked and published as the Gitea release |
| `.github/workflows/release.yml` | The same release on GitHub, started by the tag Gitea's mirror pushes (or its own Run workflow) |
| `.github/workflows/catch-up-releases.yml` | After each mirror push and every 6 hours: starts `release.yml` on each version's tag that has no GitHub release yet (GitHub starts nothing for a push of more than three tags) |
| `.github/workflows/build.yml` | A test build of the app on GitHub for each change to it, kept as the run's artifact. Also keeps the build's downloads for the next build and for releases |
| `.github/workflows/ci.yml` | On GitHub (push, pull request, weekly): ruff, the integration's zip, its tests, a start-up on the newest Home Assistant, and Home Assistant's hassfest, which only exists as a GitHub action |
| `.github/workflows/validate.yml` | The Marketplace's own check (push, pull request, daily) |
| `scripts/release_notes.py` | Checks the tag against every part's version and the changelog; writes the notes (install steps, then the changelog section, linking to GitHub) |
| `scripts/check_apk.py` | Checks the APK as Lena's updater and Android will: signed with the release key, Lena's package and version, listed in `SHA256SUMS` |
| `scripts/check_bundle.py` | Checks the app bundle for Google Play: Lena's package and version, 64-bit code, 16 KB memory pages, and (with `--play`) permissions Play doesn't allow |
| `scripts/publish_gitea_release.py` | Creates or updates the Gitea release and replaces its files, through Gitea's API |
| `scripts/missing_releases.py` | Which of Lena's versions GitHub has a tag but no release for, and whether a release is the newest (Latest) |
| `scripts/build_package.py`, `scripts/check_package.py` | Build `lena.zip` (the integration for installing by hand, attached to each release), byte for byte the same each time, and check it as it's installed |
| `scripts/check_python.sh` | ruff, pinned by hash in `requirements-ci.txt`: lint and format check |
| `scripts/build_apk.sh` | Builds and names the APK, writes `SHA256SUMS`, builds and checks the app bundle for Google Play, and runs Android's lint |
| `scripts/app_downloads_key.sh` | Names the Gradle downloads GitHub keeps between app builds, after what the build asks for |
| `scripts/android_sdk.sh` | The Android SDK from Google, for the Gitea runner's Gradle image |
| `scripts/test_home_assistant.sh`, `scripts/start_home_assistant.sh` | The Home Assistant tests, from PyPI |
| `tests/release/test_release.py` | Tests for the release scripts, including publishing to a fake Gitea |
