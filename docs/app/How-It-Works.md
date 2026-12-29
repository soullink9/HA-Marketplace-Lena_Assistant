# How It Works

[← Back to README](../../README.md)

Lena is a voice front end for her voice assistant in Home Assistant, plus the things Home Assistant's own app doesn't do: being your phone's assistant, a wake word, and a wall display. Everything she says comes from Home Assistant: her character, feelings and memory are in the Lena integration, and she runs on Home Assistant's own llama.cpp agent and Assist. The app talks only to your Home Assistant, with the address and token from its settings.

There's no chat screen. You talk to her in the **Ask sheet**: the assistant gesture, the wake word, the tile, the widget or sharing to her opens it, listening or ready to type. The app icon opens **Home**, your Home Assistant dashboards with her bar (Settings, until Home Assistant is set up).

## Talking to her

- **Her agent:** everything you ask goes to the agent the Lena integration's setup made, which the app finds by itself. What you say aloud goes through Home Assistant's Assist pipeline over its WebSocket API (just the conversation part, with that agent), so she hears her answer as it's written and **starts speaking after her first sentence** instead of after her whole reply; the sheet shows the words as they come. What you type goes to `/api/conversation/process` and waits for the whole answer. If the WebSocket can't be opened, a spoken question goes that way too.
- **When her AI server is down,** what you say still switches lights, sets timers and adds to your lists ([Without her AI server](../home-assistant/Integration.md#without-her-ai-server)).
- **One conversation at a time:** talking to her continues the ongoing Assist conversation, so she knows what was just said; **New conversation** in the sheet starts another. Home Assistant forgets a conversation a few minutes after the last message, and then the next one simply starts fresh.
- **She hears you on the device itself.** With Android's own on-device speech recognition your words appear as you speak, and the sound never leaves the device. Home Assistant's speech-to-text (Whisper, say) steps in where that can't be used ([which one when](#how-she-hears-you)). There's nothing to set.
- **Her voice is Home Assistant's:** its text-to-speech (Piper, say), so she sounds the same on the wall and on your phone. It's the voice of your **Lena** assistant there (Settings → Voice assistants), so that's where you change it, and the speech-to-text too.
- **Words only:** Assist takes no photos. It can switch things in your home, so from the lock screen the sheet waits until you unlock, unless **On the lock screen** is on, and then it starts a fresh, private conversation.
- **Her memory** is a to-do list in Home Assistant, **Lena Memory**. Look at it and change it there ([Memory](../home-assistant/Memory.md)), or just tell her what to remember or forget.

**Away from the wall** there's a small screen for [your watch](Watch.md), and [your car's voice button](In-the-Car.md). What you were talking about comes along.

## Settings

Open them from the wall display's menu (or long-press Lena's icon). **Search settings** at the top finds any setting by its name or by what it's about ("photos", "voice", "token") and says where it lives. On a TV, moving onto it with the remote only highlights it; press OK to type.

**What's the same on every display is set once, in Home Assistant**, so you don't go around the house with it: under **Settings → Devices & services → Lena → Configure → Displays** ([the page](../home-assistant/Integration.md#the-same-on-every-display)). There are her wake word and how sure she must be, keep listening, cutting in, her look, the screensaver and its photo album, which cameras may be shown, what happens when someone walks in, and where updates come from. A wall display has a change within seconds. One room can have photos and cameras of its own.

What's left in the app is what belongs to one device. A setting with several choices shows **only the current one**; tap it for the list. Rows with ↗ open Android's own settings.

| Section | Rows |
|---|---|
| **Connections** | **Set up from your phone**, and **Home Assistant** (address, token, test, this display's room). Under Home Assistant, how it answered its last check: working, and when, or what went wrong. The refresh button at the end of that row checks again, reloads your dashboards when you go back to them, and gives the device's own speech recognition another try if it wasn't working. |
| **On this tablet** (or phone, or TV) | **Listen for her name**, **Where she speaks**, **Show her things**, **Calls between rooms**, **Show the house's cameras**, **Alarm volume**, **Alarms and timers** and **Tune her to this room**. |
| **The same everywhere** | **Set in Home Assistant** (what's set there, to look at) and **Who's talking** (the people whose voices she knows). |
| **Your phone** (or tablet) | Not on a wall display or a TV, unless something in it is still in use there: **On the lock screen**, **Your car** ([in the car](In-the-Car.md)) and **Notifications** (house alerts). |
| **In Android's settings** | **Make it this device's home screen** ↗ (dashboard mode), **Make it this device's screensaver** ↗ (Android's screen saver while charging) and **Make Lena your digital assistant** ↗. |
| **About** | The **software version**. Tap it for **Development**, a page with no row of its own: **Updates**, **Logs** and **Return to defaults**. |

**Where she speaks** is the device itself, a speaker in the same room (any speaker in the house when that room has none), or nowhere: then her replies only show on the screen.

**A microphone or a camera is only ever switched on at the device.** Nothing in Home Assistant, and no update, turns on **Listen for her name** or **Show the house's cameras**.

**Return to defaults** puts where she speaks, showing her things, calls between rooms, the lock screen and alerts back to how a new install starts. It keeps your Home Assistant connection, whether she listens for her name and shows the house's cameras there, and your car. What's set in Home Assistant stays as it is. It asks first.

**Any screen size.** On a foldable's outer screen (or any narrow screen) her clock, the photo frame's clock and the orb shrink to fit. On a wide inner screen or a tablet, Settings and Memory stay a readable width in the middle.

## Wall display

Making Lena the home screen turns a tablet on the wall (or a docked phone) into a home panel: your Home Assistant dashboards while someone's using it, a photo frame or her clock when no one is, and her name to talk to her from across the room.

**Dashboard mode is the home screen.** Only when Lena's wall display is the device's home screen are the dashboards **full screen** and kept on, and only then does the **screen saver** come on by itself. Anywhere else (on your phone, say), Home shows your dashboards as a normal screen with Android's bars, which sleeps as usual.

| Row | What it does |
|---|---|
| **Make it this device's home screen** | Android's choice of home app; pick Lena. That's dashboard mode: full screen and the screensaver. Home then always brings the wall display back, and **Apps** (in Home Assistant's menu, or the bar) lists everything else on the tablet. Apps only shows on the wall display, where there's no launcher; its pencil chooses which apps it lists, without changing anything in Android. |
| **Make it this device's screensaver** | Android's screen saver setting; pick Lena, and the same idle screen appears by itself whenever the device charges. |

The app icon opens the dashboards.

A tablet that's only a wall display can be stripped down to Lena and a few apps you choose: see [Preparing a tablet for the wall display](Wall-Display-Tablet.md). On Android TV (Android 11 or newer, the Nvidia Shield included) the wall display is all she is, driven by the remote: see [Lena on Android TV](Android-TV.md).

### Dashboards

Your dashboards are signed in with the token from Lena's settings, through the same "external auth" the Home Assistant companion app uses, so there's no login page. Every display opens Home Assistant's **default dashboard**: the one set there for everyone (Settings → Dashboards), or in the profile of the user whose token it has. All the others are a tap away in Home Assistant's menu. Links that lead away from Home Assistant open in your browser; iframe and camera cards load inside it. If a dashboard can't load (Home Assistant restarting, the Wi-Fi down), Lena says so on her own screen instead of an error page and shows the dashboard again by herself once Home Assistant answers ([Troubleshooting](Troubleshooting.md#the-wall-display-says-cant-reach-home-assistant)).

**One bar across the top.** Home Assistant's own header (the dashboard's name, its view tabs, search, Assist and edit) is replaced by Lena's bar, so there's a single bar:

| From left to right | What it does |
|---|---|
| **Menu** | Home Assistant's sidebar, with all its dashboards, settings and the rest, and at its bottom Lena's own **Apps** (the tablet's other apps) and **Lena settings**. Back is your device's back gesture (or button): up out of a subview, or back through what you opened. |
| **Time, date and weather** | |
| **The dashboard's views** | Its view tabs, as chips (only when it has more than one). |
| **Lena** | Her mood and why. Tap to talk to her. |
| **A cloud with a line through it** | Only when Home Assistant didn't answer its last check. Opens Settings, where **Connections** says why. |
| **Apps, Settings** | Only if they couldn't be added to Home Assistant's menu (after a Home Assistant update, say): then they stay in the bar, in a **⋮** menu on a narrow screen. On a narrow screen the time and her mood's words also step aside to leave the views room. To reload the dashboard, use Settings → **Refresh all connections**. |

The same goes for Home Assistant's own pages opened from its menu (Overview, Energy, Calendar, To-do, Activity, Map, History, Media and so on): their header goes too and the page moves up into its space, though a second row of filters stays where a page has one, and buttons that lived only in a page's header (such as Calendar's refresh or To-do's ⋮ menu) go with it. Apps served through the Ingress Proxy integration (Music Assistant and the like) lose the proxy's toolbar the same way. Settings and your Profile lose the menu button, back arrow and title the same way; their row only stays where it still holds something that's nowhere else (tabs such as Automations | Scenes | Scripts, a page's own buttons and ⋮ menu like Save or Restart, a list's search box on a phone), and pages with none of that sit right under Lena's bar. The dashboard's name isn't shown. Editing a dashboard (from Home Assistant's menu) brings its own header back while you edit, since its Done button lives there. **When she's worried** about something at home, the bar turns into a red banner with what's wrong and a **Talk to her** button, and the screen wakes up if it was idle. **Snooze** on the banner puts what's worrying her off for 30 minutes up to 8 hours, on every display and the phones too, for when people working on the house come and go through a door that's left unlocked. While it's snoozed, the bar shows it beside the timers, counting down like one (the snooze icon, the time left and what it's about, "+1" when more than one is snoozed); tap it to worry about one again now, when the builders have left. If it's still open or unlocked when the time is up, the banner comes back. Other worries (a leak, say) still show.

### Screensaver

In dashboard mode the screen never goes dark, on any of Lena's screens. After a while without a touch (**Screensaver after** on the [Displays page](../home-assistant/Integration.md#the-same-on-every-display): 30 seconds to an hour, or never; 2 minutes by default) the screen saver comes on, whichever screen is showing: the dashboards, Memory, Settings or Logs. It's one clock for all of them, so moving between screens doesn't start the wait again. Typing and talking to her (listening, thinking, speaking) count as someone being there, so it never comes on mid-answer. **A touch on the screen saver always shows the dashboard**, whatever screen it came from. Android's own screen saver shows the same.

- **Her clock:** the time, the date, the weather, how she feels and the last thing she said, on black. It drifts a few pixels each minute so it doesn't burn into the screen, and late at night (or when she's drained) it goes dim and warm and hides what she said.
- **Photos:** an album from Home Assistant's media: Immich's albums, people, tags and favorites (with Home Assistant's Immich integration), your My media folders, or any other media source with photos. You choose it on the [Displays page](../home-assistant/Integration.md#the-same-on-every-display), for the whole home or for one room. Each photo shows for a minute, in no particular order, with the time and her mood in a corner.

  **How photos fit:** a photo fills the screen when little would be cut off. Portrait photos on a landscape tablet, panoramas and other odd shapes show whole, on a blurred copy of themselves, so everyone keeps their head. Whenever a photo is cropped, the crop is centred on the faces in it (found on the device by Android's own face finder), or on the upper third of a portrait photo when there are none.

  To use your Immich photos, add the **Immich** integration to Home Assistant (Settings → Devices & services → Add integration → Immich). Its albums, people, tags and favorites are then in the list. From 10 PM to 6 AM, and whenever she's drained, the dim night clock takes the photos' place, so they don't light up the room. Each photo comes as sharp as the screen can show it: the photo itself where Immich's "preview" would be too small, except on mobile data. An iPhone's HEIC photos only come sharper than the preview when Immich makes full-size JPEGs of them (Immich's **Administration → Settings → Image settings → Full-size image settings**). The album is read again every half hour so new photos join in.

**On a 4K or 8K TV** the screen saver uses every dot the TV has. Android TV draws everything else in an app at 1080p and makes it bigger, whatever the TV.

On the wall display, the screen goes to 40% brightness for photos and 2% for the night clock, and changes between them at 10 PM and 6 AM by itself. **A touch wakes it**, and so does Lena being worried. With **Wake the screen when someone walks in** (the [Displays page](../home-assistant/Integration.md#when-someone-walks-in)) it also brings the dashboards back as someone comes into the room.

**As the screen saver** over the lock screen it shows her mood but not the reasons, nor anything she said. Tapping it opens Lena listening (after you unlock, unless **On the lock screen** is on).

### Wake word

**Settings → Listen for her name** lets a device listen while Lena is open on it, on any of her screens; it stops when you leave Lena. It's off until you turn it on, on each device, and even then it only ever opens Lena when it hears her name. Which name is the same on every display, and chosen on the [Displays page](../home-assistant/Integration.md#the-same-on-every-display):

- **Hey Lena:** a [microWakeWord](https://github.com/kahrendt/microWakeWord) model by [Tater Totterson](https://github.com/TaterTotterson/Tater-Wake-Words), the same kind of model Home Assistant's voice satellites run. Two words are much harder to say by accident than one, but talk still sets it off now and then ([how often](../development/Wake-Words.md#how-well-they-work)).
- **Lena** (the default for new setups): the same kind of model for just her name. Quicker to say, but ordinary speech and TV set it off more often, which is why **Fewer false starts** (below) is the default too.
- **Hey Lena (new)** and **Lena (new)**, being tried out: the same two names, with models trained for Lena to start by mistake less often, most of all while people talk or are on calls. You say the same as before, "Hey Lena" or "Lena"; "(new)" only tells them apart in the list. They know her name as "LEE-nuh". If you say "LAY-nuh", keep to the first two. [How they compare](../development/Wake-Words.md).
- **Hey Jarvis:** [openWakeWord](https://github.com/dscripka/openWakeWord)'s ready-made model, free for personal, non-commercial use.
- **Okay Nabu**, **Hey Mycroft** and **Alexa:** Home Assistant's standard wake words, the microWakeWord models its Voice Preview Edition runs (Apache 2.0). An Echo speaker in the room will answer to Alexa too.
- **Hey Home Assistant:** Home Assistant's experimental model; it may start by mistake more often than the others.

**"Stop"**, like on Home Assistant Voice: say it while a timer or alarm rings to stop it, or, with the wake word on, while she's speaking to stop her mid-sentence. It's ESPHome's own stop model. While something rings, the ringing is taken out of what the microphone hears, and in its pauses she listens to the plain microphone, where she has to be a little surer ([how well it works](../development/Cutting-In.md#stop-while-an-alarm-rings)).

The app computes exactly the sound features Home Assistant's voice devices do: its front end is a line-for-line port of TensorFlow Lite Micro's, checked bit for bit against the original on every build.

**How sure she must be:** **Balanced** uses each model's own setting. **Fewer false starts** (the default) needs her to be surer, for longer (the average over a longer stretch of sound has to pass a higher bar). **Easier to wake** lowers the bar, for a big room.

**Against false starts**, she decides the way ESPHome does on Home Assistant's voice devices:

- She can't be woken in the first second after she starts listening, while the sound features settle (that's when a false start is likeliest, for example as the wall display comes up after a restart), nor again until she's calmed down after the last time.
- ESPHome's own **voice check** (a small model that tells speech from other sound) has to agree someone is speaking, so music, a TV jingle or a dropped pan can't wake her. What it turns away is noted in Android's log (`adb logcat -s "Lena/Wake word"`).
- Each time she wakes, Android's log (`adb logcat -s "Lena/Wake word"`) says how sure she was and what she needed, which helps when choosing the setting above.

### Going back and forth

You say her name once. After each answer she listens again (**Keep listening**), so you just go on talking; say nothing, or "thanks", and the conversation's over.

- **Several of you can talk with her at once.** On a display that knows your voices she follows who said what, listens on for whoever's next, and stays out of what you say to each other ([Talking with the whole family](../home-assistant/Integration.md#talking-with-the-whole-family)).
- **She answers quickly.** What you say out loud goes to **Lena Talking**, which answers without the model thinking first, and she starts speaking after her first sentence ([Quick answers](../home-assistant/Integration.md#quick-answers)). What you type still gets the thinking.
- **She notices sooner that you've finished,** after about a second of quiet. With the device's own speech recognition she also goes by your words: after "turn off the…" she waits twice as long.
- **You can cut in** while she's thinking or speaking. **Cutting in** on the [Displays page](../home-assistant/Integration.md#the-same-on-every-display) chooses how:
  - **By saying her name** (the default, where **Listen for her name** is on): say it and she stops at once and listens. Go straight on, as you would when starting ("Lena, the other lamp"). If she missed it, say it again.
  - **By just talking:** talk over her. She lowers her voice for a moment, and stops when you go on. Someone else talking in the room, or the TV, can stop her too; choose her name there.
  - **Off:** only "stop" or a tap stops her.
- **She hears you over herself.** Lena takes her own voice out of what the microphone hears, so you needn't shout. It has a limit: on a display turned up very loud she drowns you out all the same, and turning it down a little helps a lot. It works with Home Assistant's voice, on the display's own speaker or on [another one in the room](#rooms-music-and-announcements).
- **You can tune her to a room.** A frame, a wall or a loud speaker can still make her drown you out. **Settings → Tune her to this room**, or "Lena, tune yourself to this room", finds out how she hears you best where that display is. You say her name three times, she talks for about a minute at a few volumes, and the display works out the rest. Then it tells you how often she'd hear her name at each volume, and offers a better one if there is one; nothing changes the volume unless you tap it. When she hardly hears you at all, it says what gets in the way, with the numbers it measured. Do it while it's quiet, and again when you've moved the display. It needs the wake word and Home Assistant's voice.
  - **When she speaks on another speaker,** it's that one she's tuned to, and she gets a volume of her own there: the loudest at which she still hears you by day, and a quieter one early and late. The speaker goes back to its own volume after each answer, so your music stays as it was. Nothing may be playing on it while you tune.
- **She knows where you cut her off.** She's told how much of her answer you heard (as near as can be worked out from how long she'd been speaking), so she doesn't take for granted that you heard the rest. Anything she'd already done, like switching a light, stays done.
- **If nobody was talking to her after all,** she goes on from the sentence she was in.

### Showing her things

Ask about something you're holding, on a phone or a tablet with a camera: "what's wrong with this plant?", "is this the right screw?", "help me with this homework". The camera opens on the whole screen with **Camera on** and counts down from 5; hold it up, she gets one picture, and the camera closes. Then she answers.

- **Tap the countdown** to take the picture now. The button on its right stops the countdown while you get ready.
- **The button on its left** switches between the front and back camera, and she remembers which you used. A tablet starts with the front one, a phone with the back one.
- **The close button**, or Back, closes the camera without a picture.
- **Show her something**, in the sheet's menu (⋮), shows her something without a question.

The first time, Android asks whether Lena may use the camera. She looks only when you ask, and the picture isn't kept ([Privacy and Security](Privacy-and-Security.md#showing-her-things)). A TV has no camera, so there she tells you to ask on a display that has one. To switch it off on a device: **Settings → Show her things**.

**A paper with dates or a list on it** (a school flyer, an invitation, an appointment card) she can take care of: "can you put this on the calendar?" She reads out what she found and asks, and after your yes the dates are on your calendar and the things to bring on your shopping list ([Papers](../home-assistant/Integration.md#papers)). Hold it so it fills most of the screen, with light on it.

She can't see everything in a picture: whether food is still safe to eat, for one. Then she tells you what she sees, and what to check.

It needs the model's vision file on your llama.cpp server ([Showing her things](../home-assistant/Integration.md#showing-her-things)).

### Calls between rooms

"Hey Lena, call the kitchen." She says she's calling, and the display in the kitchen rings. Once somebody answers there, you talk with each other through the two displays ([who can call whom](../home-assistant/Integration.md#calls-between-rooms)).

- **To call:** ask her, on a display or your phone, or choose **Call another room** in the sheet's menu (⋮). Say "video call" to start with your camera on.
- **To answer:** tap **Answer**, **Answer with video** or **Not now**. From across the room, say her name, wait for "Listening", then "answer" or "not now" (on a wall display with the wake word on). With a remote, **Not now** is chosen first, so a press doesn't answer by accident.
- **Nothing is heard or seen before that.** The microphone opens when someone answers, on both sides at once, with a short tone. The top of the screen says what's on, all the time: **Microphone on**, **Microphone and camera on**.
- **The camera is each person's own choice.** The camera button turns yours on and off; you see your own picture in the corner while it's on. The microphone button mutes you, and the other side is told.
- **To hang up:** the red button, or Back. Leaving the call's screen or turning the screen off hangs up too, since a call never goes on where nobody sees it. She doesn't listen for her name during a call, so there's no hanging up by voice.
- **An alarm or a timer** rings over the call, and the call goes on after you stop it.
- Music on the device pauses, and the call starts at her volume. The volume buttons change it.

Both displays are usually loud and right beside their own microphones, so Lena takes the other side's voice out of what your microphone hears, on top of what Android does. If they still hear themselves, turn your side down a little.

The switch is **Settings → Calls between rooms**, on by default. Off, the device can't be called and can't call.

### Stories

"Hey Lena, tell me a story." She says a few words, thinks for a moment, and tells one she makes up for whoever's listening; the next night it goes on ([Stories](../home-assistant/Integration.md#stories)).

- **The screen goes black,** with only the story's name and three buttons: **Pause**, **Talk** and **Stop**. During a bedtime story it gets darker as the story winds down, and a wall display goes to its dark night clock afterwards.
- **Talk to her in the middle:** say her name (with **Cutting in** on), or tap **Talk**. She answers, then goes on with the sentence she was in. If nobody says anything, she just goes on.
- **"Wait"** pauses, **"go on"** goes on, and **"stop"** or "goodnight" ends it. Those work at once, without her having to think.
- **On a phone** the screen stays on while she tells it. Closing the sheet or locking the phone ends the story; ask again within three hours and she goes on where she was.
- On a watch and in the car, and where she speaks **Nowhere**, she gives a short one as her answer.

### Games

"Hey Lena, let's play a quiz." Riddles, twenty questions and an animal word chain work too ([Games](../home-assistant/Integration.md#games)).

**Hide and seek** is played all over the house: "Hey Lena, let's play hide and seek" on one display, and then "Hey Lena, give us a hint" or "Hey Lena, found you!" on any of them ([how it goes](../home-assistant/Integration.md#hide-and-seek)). The display you started on shows **Hint**, **I give up** and **Stop** for two minutes, then goes back to what it was showing while the game goes on.

- **You say her name once.** She listens again after each question, for longer than usual, so there's time to think. If you talk it over among yourselves, she says nothing and goes on listening.
- **The question stays on the screen,** large, with whose turn it is, the score and the last few answers. **Hint**, **Skip**, **Talk** and **Stop** are there to tap too.
- **When nobody says anything,** the question waits on the screen for two minutes. After that a wall display goes back, and for five minutes in all "Hey Lena" and your answer go on with the game.
- **"Stop"** ends it with the score, also while she's speaking. An alarm, a timer and an emergency come first.
- With **Keep listening** on **Off**, tap **Talk** or say her name for each answer.
- On a watch and in the car there's nothing to see, and you ask her for each turn.

### Reporting a reply

If she says something offensive or harmful, choose **Report this reply** (beside **Copy**, or under **⋮**). You see what would be reported and can take out anything private, then GitHub opens with it filled in. Reports are public, and need a GitHub account.

### Timers and alarms

Ask her: "set a 10 minute pasta timer", "timer for an hour and a half", "wake me up at 6:45" (the morning, unless you say otherwise), "set an alarm for 7 pm", "wake me up at 9 on Saturday", "set an alarm for 6:30 every weekday", "cancel tomorrow's alarm", "turn my alarm off", "how long is left?", "when is my alarm?", "pause the timer", "resume the timer", "cancel the pasta timer", "cancel all alarms", "set the alarm volume to 40", "make the alarms quieter".

- **On a display registered with the Lena integration** (an Assist satellite), **timers are Home Assistant's own**: Assist sets them with its own timer support for this display. The display keeps a copy that rings here on time even if the connection drops, and cancelling it here cancels it in Home Assistant.
- **Alarms**, and timers on a phone or tablet without the integration, are hers: she understands these herself, in English, before anything is sent anywhere, answers at once, and they work without a connection. A longer or less clear sentence goes on to her as usual, and so does one with a second thing to do ("wake me up at 7 and turn on the lights") or about another kind of alarm (the smoke alarm, the house alarm).
- **Days:** name one ("tomorrow", "on Saturday", "this weekend") and the alarm rings once on it; say "every day", "every weekday", "Mondays and Thursdays" or "Monday to Friday" and it rings every week. Between midnight and 4 AM, "tomorrow" is the morning that's coming. An alarm that repeats can be left out for one day ("cancel Friday's alarm") or cancelled for good ("cancel my weekday alarm"). She says back which day it rings, and the display shows the day when it's after tomorrow. A date, another room, or two alarms in one sentence go on to her, and her tools set them.
- **When she asks back** ("For what time?", "Which one?", "For how long?"), just answer: "7 am", "the 7 o'clock one", "ten minutes". Her answer to anything else you say then is the usual one.

They're set on Android's alarm clock, like a clock app's, so they ring on time while the tablet sleeps, and they're set again after a restart (one missed by less than five minutes while it was off rings when it's back). When one rings, the alarm sound plays at the alarm volume, like a phone: two seconds of it, then two seconds of quiet, over and over (of a long song, its first half minute). A full-screen **Stop** appears (over the lock screen too), with **Snooze** for 10 minutes on an alarm, as often as you like; saying "stop" works on that screen, which says so while the microphone is really listening. It stops by itself after 10 minutes. When a second one goes off meanwhile, it waits its turn: the screen shows it under **Next**, and it rings once you've stopped the first. A reminder waits until the alarms and timers are stopped. On a wall display and a TV Lena opens that screen herself; anywhere else Android opens it from her notification, so she asks to show notifications when you set your first timer or alarm. Opening Lena while one rings brings the **Stop** screen too, and with notifications off, unlocking the device stops it. The next one counts down on the dashboards' bar and on the screensaver, and a paused one stays there, marked **Paused**; tap it, or open Settings → **Alarms and timers**, to see them all, pause, resume or cancel one, or set a quick timer or an alarm by hand.

**How loud they ring** is the device's own alarm volume, as it was until you change it: in Settings → **Alarm volume**, or by asking her, also for another room ("make the alarms in the bedroom quieter", with the Lena integration). It never goes to silent, and other clock apps on the device follow it too. On a TV it's the volume of everything on the TV. If she doesn't hear "stop", say it in one of the pauses, or turn the ringing down: a tablet's microphone is right beside its speaker, and a frame around the tablet makes that worse.

**When the conversation's over she goes back by herself** to the dashboard (dimmed, if it was), or to the screen saver: when you say nothing after her answer, when she's answered and isn't listening for more, or straight away when you say something like "thanks", "that's all", "never mind" or "stop" on its own. "Goodnight" she answers first, with [what's still open or on](../home-assistant/Integration.md#around-the-house); say it again and she goes. Touch the screen and she stays until you close her. Then the wake word is listening again.

**When several displays hear her** at once, with the Lena integration only one answers: each display keeps recording and asks Home Assistant, which picks the one that heard her name most clearly above its own room's noise. A TV leaves it to a tablet in the same room. The others go back to listening. A phone in your hand always answers. If Home Assistant doesn't answer in time, the display answers anyway. See [One display answers](../home-assistant/Integration.md#one-display-answers).

**What the display is doing** (listening, thinking, speaking) is its Assist satellite's state in Home Assistant, so an automation can, say, pulse a light while she thinks.

It runs entirely on the device: the sound is scored a few times a second and thrown away, and nothing is recorded or sent until she hears her name; then the microphone is handed to Lena as if you'd tapped. **Tune her to this room** tells you how well she hears it from where you stand. It only listens while Lena is on screen, and Android's microphone indicator stays on while it does. Some phones don't let an app use the microphone from the screen saver; when that happens it says so and you tap to talk.

### Rooms, music and announcements

With the Lena integration, the app registers itself in Home Assistant as a display: a device under Lena, named after the tablet. Put that device in a room (its **Area**, in Home Assistant) and Lena knows where she is, like a Home Assistant Voice satellite. Settings → Home Assistant shows **This display's room**.

- **Room-aware commands:** every question says which display it came from, so "turn on the lights" means that room's.
- **Music:** asked for without naming a room, it plays in the display's room, the way Assist does. Name another room, or the whole home, and she finds the speakers there.
- **Announcements and the intercom:** Home Assistant's `lena.announce` action, or asking her "tell the kitchen dinner's ready", is said on that room's wall display within a few seconds, in the sheet like one of her answers, and she listens for an answer there if asked. If that display is off, she says so instead of passing it on. To talk back and forth, [call the room](#calls-between-rooms). During a conversation it waits until the conversation ends.
- **On a speaker instead:** **Settings → Where she speaks** sends everything she says to one of Home Assistant's speakers instead of the tablet. It lists the speakers in the display's room, or all of them when that room has none. If that fails, the tablet speaks.
  - **It can help her hear you:** a speaker a few steps from the display isn't as loud at its microphone. She still takes her own voice out of what she hears, so say her name and she stops there too, though maybe a moment later than on the display itself. The quieter that speaker is where the display hangs, the better she hears you.
  - **How loud:** at the volume the speaker has, until you [tune her to the room](#going-back-and-forth). From then on she has her own there, by the time of day.
  - **On a speaker from Music Assistant** she starts after her first sentence. If music is playing or paused there, it comes back after her; then she's an announcement, with Music Assistant's chime (and its volume, unless she has her own), after the whole answer is written, and saying her name mutes the speaker until the announcement is over. If nothing is playing, what she says takes the place of the list that was still waiting there.

### Her tools on the display

With the Lena integration, she can do more than answer:

- **Timers, alarms and reminders:** "put a 5 minute timer on for the pasta and remind me to flip the chicken in 20 seconds", "remind me at 7 to take the trash out", "how long is left on the pasta?", "cancel the pasta timer". Timers are Home Assistant's own; alarms and reminders are hers (Home Assistant has none). They ring on the display you asked, or the room you name. A reminder is said out loud after a chime (or shown with one chime when Lena isn't on screen). When nobody's in the room of a wall display, she [says it where someone is](../home-assistant/Integration.md#reminders), or sends it to a phone.
- **Home Assistant's own voice features:** each display is an Assist satellite, so `assist_satellite.announce`, `start_conversation` and Assist's broadcast reach it, and its wake word can be chosen on the satellite's page in Home Assistant.
- **Her volume:** "speak more quietly", "louder". She also speaks more quietly before 8 AM and after 10 PM (and in a room the integration counts as a bedroom, at night), and louder when the room is noisy (the wake word hears how noisy it is), then puts the volume back. Her changes stay between 20% and 100% of the device's volume (on a TV from 40%, since a TV box's volume is the whole TV's sound). If you change the volume while she's speaking, yours stays.
- **The alarm volume:** "make the alarms quieter", "set the alarm volume in the kitchen to 40" ([How loud they ring](#timers-and-alarms)).
- **Correcting what she remembers:** "Alex works nights now" changes the old memory instead of adding a second one.
- **The house's history:** "when did the garage door last open?", "how long was the back door open?", "what did I miss today?" (people coming and going, doors, windows, locks, the garage, alarms and leaks; not lights or motion). Only what's exposed to Assist.

### Who's talking

On a display you share, Lena can know it's you by your voice, once you've turned that on in the integration (**Configure → Privacy and memory → Recognize voices**) and taught her your voice: **Settings → Who's talking**, your name, then six sentences to read out somewhere quiet, the last two with some feeling. She gets to know your voice better the more you talk to her. Tap a name again to teach her afresh (after a cold, or when she's often unsure), or the bin to have her forget it.

The display works out who it is by itself while your words are being turned into text, so she isn't slower for it, and the recording is dropped. She's the same with everyone, she asks when she's nearly sure and doesn't guess when she isn't, and a voice never unlocks anything. If she doesn't know it's you, look there on that display: it says how close she was the last time. More in [Who's talking](../home-assistant/Integration.md#whos-talking).

### Speaking first

**The photo on the wall:** with the Lena integration, the display tells Home Assistant which photo the slideshow is showing, so with Immich photos she knows when and where it was taken and who's in it. Ask "where was this?".

Under **She may speak first when someone walks in** on the [Displays page](../home-assistant/Integration.md#when-someone-walks-in), choose every display whose room has a sensor. The motion and presence sensors in a display's room are found by themselves. The screen can stay on its photos meanwhile: waking it is its own switch. When someone comes in:

- **In the morning** (from the time **She wakes up at**, in the integration's Configure → Your home, until noon), once a day, in the first room you walk into: a short greeting and briefing, the weather from your own weather station, today's calendar, trash or recycling if it's today, anything that needs attention.
- **When something at home needs attention** that she hasn't mentioned yet: once, not in every room.

Never more than once every half hour in the same room. She writes what she'd say ahead of time, so she says it as soon as you walk in, and if you ask "what did you say?" afterwards she knows. If you've already walked on by the time she has something to say, she keeps it for the next time you come in instead of talking to an empty room.

With **What she brings up by herself** on **Everything** (the integration's Configure → Displays) she also welcomes you home, tells you to take an umbrella on a display by the door, asks how something went, or mentions a habit that's late. With **Listen for the answer after she asks** on too, every few days she also starts a conversation with whoever has settled in the room, and listens for the answer: say "not now" and she leaves you alone for a week ([Starting a conversation](../home-assistant/Integration.md#starting-a-conversation)). Never in a bedroom at night or while **Do not disturb** is on. See [Speaking first](../home-assistant/Integration.md#speaking-first).

## House alerts

When something in your house worries her (a leak, smoke, a door left open: the sensors you chose in the Lena integration), she can tell you on your phone, and tapping the alert opens Lena listening so you can ask what's going on.

- **Instant, in her words:** in Home Assistant, Lena integration → Configure → Worries and alerts → **Phones to tell**, pick your phones (they need the Home Assistant companion app). Each alert is written by her, and an "all clear" replaces it when the sensor clears.
- **Backup on this phone:** Settings → Notifications → **Alerts on this device**. The app checks every 15 minutes, the shortest Android allows an app without Google's push service, so an alert can arrive up to 15 minutes late and uses the plain reason ("Leak sensor is detecting water."). Use it on phones without the companion app; on phones with both, you'd get each alert twice.

## Emergencies

With smoke, gas, carbon monoxide, a water leak, or someone calling for help, a wall display turns red with what's wrong, where and what to do. It sounds the alarm, says it at the device's full volume, and listens for your answer: "we're okay", "we need help" or "false alarm", or press a button. It opens over whatever Lena shows, repeats until someone answers, and then puts the volume back. A timer or alarm that's ringing then rings again ten minutes later. A rehearsal looks the same in blue.

There's nothing to set in the app. What sets it off, which lights and speakers join in, how the phones ring and how to rehearse it are in [Emergencies](../home-assistant/Integration.md#emergencies). It's an extra on top of your real alarms, never a replacement: a display with its screen off, or with another app in front, stays quiet.

## Share to Lena

Share text or a link from any app and pick **Ask Lena**. It goes into the sheet's text box so you can add what you want ("Summarise this", "Is this right?") before sending. Nothing is sent until you tap send.

## How she hears you

| Device | What turns your voice into text |
|---|---|
| A phone or tablet with Android 12 or later | Its own on-device speech recognition |
| The same, when that isn't there, doesn't have your language, or fails | Home Assistant's speech-to-text |
| A wall display with Android 12 that [knows people by their voice](../home-assistant/Integration.md#whos-talking) | Home Assistant's: Android 12's own recognition doesn't share the sound |
| Android 11 | Home Assistant's: its own could send your voice to whoever made it |
| A TV | The TV's own voice search, the only one that hears the remote's microphone. Home Assistant's with a USB microphone, webcam or headset plugged in |
| A watch, and your car | Home Assistant's |

When a device's own recognition fails, Home Assistant's takes over for that question, with what you've said so far. The log says why. If it's the recognition itself that's broken, she leaves it alone for an hour, and if it then fails again for a day, a week and a month. The refresh button in Settings has her try it again right away.

## No phone calls

Lena can't call phone numbers, and there's no calling her: talking to her is the Ask sheet (the assistant gesture, the tile, the widget, the wake word), which listens, answers aloud and listens again. Two of her displays can call each other ([Calls between rooms](#calls-between-rooms)).

## Quick Settings tile

Pull the shade all the way down, tap its pencil, and drag **Talk to Lena** in. Tapping it opens the sheet, listening, the same as the assistant gesture (including its lock-screen setting).

## Home screen widget

Add it from your launcher's widget list (hold an empty spot on the home screen). It has a **Talk** and a **Type** button, in your wallpaper's colors.

## A question at a set time

An automation in Home Assistant asks her, and sends the answer wherever you like:

```yaml
triggers:
  - trigger: time
    at: "07:00:00"
actions:
  - action: conversation.process
    data:
      agent_id: conversation.lena
      text: What's my day look like?
    response_variable: answer
  - action: notify.mobile_app_your_phone
    data:
      title: Lena
      message: "{{ answer.response.speech.plain.speech }}"
```

For a word from her as you walk in, there's [speaking first](../home-assistant/Integration.md#speaking-first).

## Links

Links in her answers open in your normal browser. `intent:`, `file:` and other non-web links are blocked.

## Logs

**Settings → Software version → Logs** shows the problems Lena ran into, newest first, each with its reason in words ("HTTP 502 Bad Gateway: the proxy in front of Home Assistant got no answer from it"). The same problem again and again is one entry, with the time it last happened. Photos the slideshow can't show are one entry for each reason, and for Immich's photos the reason is Immich's own (deleted, no permission, no preview made yet), with what to do about it. Only real problems are kept: something that fixed itself (a dropped connection tried again, a camera that played another way, a page Android closed to free memory) isn't one. When Home Assistant can't be reached for more than a minute, that's one entry ("Can't reach Home Assistant: …"), not one for every request that failed, and a green one says when it answers again and how many requests failed meanwhile; a shorter blip, such as a restart, isn't logged. Only something unexpected (a bug, a crash) keeps where it happened: tap it for the details. Search, copy, share or clear it from the top bar. The Logs row in settings says how many problems there were in the last day.

What she was doing (the wake word hearing her, a remote's buttons, a camera trying another way) isn't kept there; it goes to Android's own log, under tags starting `Lena/`, which `adb logcat` shows.

## Updates

**Settings → Software version → Updates** checks the latest release on GitHub (or on your own Gitea, if you've given its address on the [Displays page](../home-assistant/Integration.md#the-same-on-every-display)), downloads it, checks it, and installs it. No token or sign-in is used. **Re-download and install** gets the latest release again even if you already have it, to repair an install or after the version number was reset. See [Installation → Updating](Installation.md#updating).

## Permissions

| Permission | Why |
|---|---|
| Internet | To reach your Home Assistant, and GitHub or Gitea for updates. |
| Microphone | Talking to Lena, the wake word, and [calls between rooms](#calls-between-rooms). Asked the first time. Web pages (your dashboards) can't use it. |
| Camera | [Showing her things](#showing-her-things), and your side of a video call between rooms. Asked the first time. Web pages can't use it. |
| Notifications | Timers and alarms, and house alerts. Asked when you set the first one or turn alerts on. |
| Alarms and full-screen notifications | Timers and alarms ring on time, with Stop over the lock screen. Android allows both by itself, but asks about notifications, which Stop needs; if any of them is off, Settings → Alarms and timers says so and opens the setting. |
| Run at startup | Sets your timers and alarms again after the phone restarts. |
| Change audio settings | Handing the microphone between the wake word and the sheet, and the speaker and volume of a call between rooms. It never prompts. |
| Install apps | Installing an update you downloaded in Settings → Software version → Updates. You allow it in Android's settings, and every install asks you to confirm. |

WorkManager, the Jetpack library that runs the background checks, also adds its own no-prompt permissions for network status and keeping the phone awake during a check. Lena never asks for location, contacts or storage.
