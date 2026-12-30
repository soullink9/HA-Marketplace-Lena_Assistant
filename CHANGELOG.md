# Changelog

## [Unreleased]

## 2026.12.29.5

Two ways your question could get lost right after her name

- **What you say right after her name is kept until it has been turned into words.** When a tablet's own speech recognition was busy or slow to start, Lena started it again but threw away what you'd said until then, and then showed "Didn't catch that". Now her microphone stays open and every try, also Home Assistant's speech-to-text when it takes over, gets your question from the first word. The same went for calling her again within a few seconds of the last conversation: while that one was still closing, it could throw away your new question.
- **"Didn't catch that" has a reason in the log.** When somebody could be heard speaking and no words came of it, **Settings → Software version → Logs** says what heard it and how it ended.
- Adjustments for future 3D models.

### What to update

- Lena HA Integration: Need to update
- Lena Android App: Need to update
- Lena Voice Server: No update needed (oldest working v2026.12.24)

## 2026.12.29.4

The screen saver in your TV's full resolution

- On a 4K or 8K TV, the photos and the clock of the screen saver are shown in the TV's full resolution instead of 1080p.
- Immich photos on displays with more dots than Immich's preview pictures are now as sharp as the display.
- Adjustments for future 3D models.

### What to update

- Lena HA Integration: Need to update
- Lena Android App: Need to update
- Lena Voice Server: No update needed (oldest working v2026.12.24)

## 2026.12.29.3

More small adjustments for what's coming next

- Adjustments for future 3D models.

### What to update

- Lena HA Integration: Need to update
- Lena Android App: Need to update
- Lena Voice Server: No update needed (oldest working v2026.12.24)

## 2026.12.29.2

Small adjustments for what's coming next

- Adjustments for future 3D models.

### What to update

- Lena HA Integration: Need to update
- Lena Android App: Need to update
- Lena Voice Server: No update needed (oldest working v2026.12.24)

## 2026.12.29

Lena leaves your automations alone, tells you why something happened, and plays hide and seek

- **Your automations come first.** Lena no longer switches off what an automation turned on. A lamp that an automation turned on in an empty room was dimmed within the minute and off two minutes later, because she only looked at how long nobody had been there, not at when the lamp came on or why. What an automation turns on now stays on, in empty rooms and when everyone's out, until someone switches it. What one set within the hour she doesn't dim or close either, and when one puts back what she did, she leaves that thing alone for two weeks. [How it works](docs/home-assistant/Integration.md#taking-over).
- **Ask her why.** "Why did the office lamp come on?", "Why didn't the hall light?" or "What does the bedtime automation do?" She looks up what caused it and reads the automation behind it, its blueprint with what you filled in, and what it really did that time, down to the condition that stopped it. When it was her own doing, she says so and why. She only reads automations, never changes them. Lock codes, messages, passwords, tokens and phone numbers in them are taken out before her model sees anything. [What she can and can't tell](docs/home-assistant/Integration.md#why-something-happened).
- **"When did the front door last open?" gets the right answer.** Home Assistant keeps a door sensor's state as on and off. When her model asked about "open", she said the door hadn't been open all week.
- **An automation that runs at a set time is no longer taken for one of you.** Home Assistant marks those differently from ones set off by a sensor, so Lena counted what they did as done by hand: toward the habits she takes over, your bedtime and when a bedroom wakes up. What she's counted wrong so far doesn't become a habit of hers.
- **Switching a light on counts as being there.** Someone who switched a light on in a room whose motion sensor hadn't seen them had it dimmed within the minute. Now the half hour starts from the switch.
- **She no longer talks to the dog.** With a pet at home, Lena looks who it is before she says her morning message, or anything else that can wait: when something moves, a still picture from the room's camera goes to your own llama.cpp server, and she speaks only if there's a person in it. Any camera in Home Assistant will do. It needs no person detection and no online account, and the picture isn't kept. In a room without a camera, she saves the morning message for a display where she can tell. There's nothing to do or say for it. List the pet under **Your home** by what it is, such as `Yuki (dog)`, and choose the cameras under **Privacy and memory → Cameras she may look at**, each in the same room as its display. [How it works](docs/home-assistant/Integration.md#speaking-first).
- **See why she said nothing.** When something moves and Lena keeps what she had to say to herself, Home Assistant's **Activity** now has a line for it: "Lena said nothing in the Kitchen: she saw the dog, but no person (the look took 2 seconds). The morning message waits." It also tells you when she saw nobody, when it was too dark, when your model was down or too slow, and which room a message is saved for. There's nothing to turn on, and the picture still isn't kept. [Every reason](docs/home-assistant/Integration.md#why-she-said-nothing).
- **Play hide and seek with Lena.** "Hey Lena, let's play hide and seek", or just "find Lena". The children count to twenty while she hides on a display in another room, and then they go looking. Whoever's stuck asks any display for a hint: she says whether they're warm or cold, and something about where she is, such as which floor, whether a light is on, or that there's a fridge. Only what Home Assistant knows is really there, never the room's name, and what gives it away comes last. "Found you!" in the right room wins, and she asks whether you'd like to go again. If it stays quiet for a while, she calls out a hint herself, only where somebody is. She hides only on displays that are on, and in no bedroom at night. It takes displays in at least two rooms. [How it works](docs/home-assistant/Integration.md#hide-and-seek).
- **"Hey Lena, can you bring up the back yard camera?"** She opens it live on the display you're talking to. Say it your way: "show me the driveway", "back yard camera please", "let me see what's going on out back". When two cameras fit, she asks which. "Put the driveway on the living room TV" shows it there. She can bring up the app's other screens as well, such as a dashboard, a room, the photos or your timers, and "go home" or "close that" takes them away. She does it only when someone asks, with the cameras chosen for that display, where **Show the house's cameras** is on. [Everything she can show](docs/home-assistant/Integration.md#showing-things-on-screen).
- **You can talk to Lena while a camera is up.** The camera screen never listened for her name, so once it was open you had to close it by hand to reach her. Now she hears you there: "show the front door instead" changes the picture, "stop showing the camera" closes it, and for anything else the picture stays up while she answers. There's a microphone button in the bar too, and on a TV you hold OK while one camera is full screen. The camera's sound goes quiet while you talk. The settings and the timers page had the same gap, and listen now too. [How it works](docs/app/Cameras.md#ask-lena).
- **"Wake me up at 7" sets the alarm.** When a sentence ended in a plain hour, Lena stumbled over it and no alarm was set. "7 AM" and "6:45" worked.
- **Alarms on the day you say, and alarms that repeat.** "Wake me up at 9 on Saturday" used to ring the next morning, because she left the day out. Now it rings on Saturday. "Every weekday", "every day" or "Mondays and Thursdays" makes an alarm that comes back every week. "Cancel tomorrow's alarm" leaves out one morning of it, and "cancel my weekday alarm" ends it. She says back which day it rings, and so does the display. In automations, `lena.set_alarm` takes a day or the weekdays too.
- **"Goodnight" gets an answer.** The app took it for a goodbye and closed without asking her, so you never heard [what's still open or on](docs/home-assistant/Integration.md#around-the-house). Now she answers, and a second "goodnight" ends it. The same goes for the car and the watch.
- **She understands the answer to her own question.** Say "set an alarm" and she asks what time; "7 AM" on its own then went to her AI model, which never saw the question. Now it sets the alarm. "Which one?" and "For how long?" work the same way.
- **The screen saver keeps up with the clock.** Its brightness was chosen once, when it came on. Photos that started in the evening could leave the night clock too bright all night, and in the morning they could stay almost black until someone touched the screen. Now it changes at 10 PM and at 6 AM.
- **Proper words for the weather.** The bar on a tablet and the top of the TV's home screen showed Home Assistant's own names, such as "Partlycloudy" and "Clear night". Now they say it as the clock screen does.
- **The smoke alarm isn't an alarm clock.** "The smoke alarm is beeping" got "For what time?" from Lena, and "Is the smoke alarm okay?" got "You don't have any alarms." The smoke alarm, the house alarm, a car's alarm and whatever else is called one now go to her, like anything else you say. Only alarm clocks are answered on the spot.
- **Two things ringing at once each get their own Stop.** The second one used to take the first one's place, so one Stop ended both, and a reminder at 7:00 made the 7:00 alarm give up after a minute. Now they take turns: the screen says what's next, and stopping one brings up the other. [How it works](docs/app/How-It-Works.md#timers-and-alarms).
- **A snoozed alarm stays an alarm.** It came back as a timer without a Snooze button, and "When is my alarm?" said there was none. Now you can snooze it again, ask about it and cancel it. "Snooze for 5 minutes" works too.
- **Reminders find you.** A wall display said its reminder once, even to an empty room, and then it was gone. Now Lena says it where someone is. When nobody's near a display, or whoever asked for it is out, it goes to a phone. Without one, she tells whoever comes in next. It also reaches you when the display it was set on is off by then. There's nothing to set up beyond [speaking first](docs/home-assistant/Integration.md#speaking-first)'s sensors and the phones to tell. [How it works](docs/home-assistant/Integration.md#reminders).
- **She says so when a display is off.** "Tell the office lunch is ready" counted as done with the office tablet off, and nobody heard it. Now she says that it wasn't said, and which displays are on. The same goes for an alarm or a timer in that room.
- **More ways to talk about alarms and timers.** "Turn my alarm off", "skip my alarm tomorrow", "get rid of all my alarms", "set an alarm for 7 AM called gym", "set two timers for 5 and 10 minutes" and "a quarter of an hour" are understood. "Wake me up at 7 and turn on the lights" does both, where it used to set only the alarm. Without the integration, "add 5 minutes to the timer" changes the timer that's running instead of starting a second one.
- **Try two wake words that start by mistake less often.** Lena woke by mistake again and again, most of all while someone was on a call, and "Fewer false starts" didn't help enough. The models themselves were the cause: they took ordinary talk for her name. **Lena (new)** and **Hey Lena (new)** are models trained for her, beside the two there are. On 28 hours of recorded calls, "Lena" started by mistake about 15 times an hour and "Lena (new)" about once in 7 hours; "Hey Lena" 2.7 times an hour, "Hey Lena (new)" once in 3 or 4 hours. You still just say "Lena" or "Hey Lena". Choose one in Home Assistant under Lena's **Configure → Displays → Wake word**, once the app on your displays is updated too; until then a display keeps the name it has. They know her name as "LEE-nuh"; if you say "LAY-nuh", keep to the first two. If "Lena (new)" misses you, set **How sure she must be** to **Balanced**. [How they compare](docs/development/Wake-Words.md).
- Adjustments for future 3D models.

### What to update

- Lena HA Integration: Need to update
- Lena Android App: Need to update
- Lena Voice Server: No update needed (oldest working v2026.12.24)

## 2026.12.26.2

Lena listens for "stop" while a timer rings, also on a wall display

- **"The house is empty" goes as soon as you're home.** Why she's in her mood was only checked once an hour, so her displays could still say "Lena feels restless: The house is empty." up to an hour after someone came home, and she could bring it up when you talked to her. Now it goes the moment Home Assistant has someone home, and "Everyone's home" the moment someone leaves. A reason about the weather goes once it's been different for a quarter of an hour. The mood itself still lingers, as before.
- **Closing up happens ten minutes after the last one leaves.** Every time a phone on its way reported where it was, the ten minutes started again, so the lights and fans left on could stay on for the whole drive, and closing up could run again later while everyone was still out. The alert about a door left open or unlocked could come again every few hours for the same reason; it now comes once each time everyone leaves.
- **On a TV, the rows go to the edges of the screen.** On Lena's home screen, the cards of the Lena and Apps rows were cut off in a hard line short of the left and right edges. Now they run on to the edges, as the lists of [the Home page](docs/app/Android-TV.md#the-home-page), its rooms and Choose apps do at the bottom. The first card starts right under its row's title, and the chosen card still keeps away from the edges, as some TVs crop the picture. In Choose apps, the cards no longer touch each other.
- **No more "Five second timer timer".** A timer whose name already ends in "timer" is called just that, on the display and when Lena talks about it.
- **Say "stop" to a ringing timer without yelling.** The alarm drowned your voice, worst on a tablet in a frame on the wall. It now rings like a phone, two seconds of sound and two of quiet, and Lena listens in each pause. While it sounds, she takes the alarm out of what the microphone hears, as she does with her own voice. How loud it rings hasn't changed. In simulation, someone at a normal voice in front of a framed tablet is heard by the second "stop" 78 times in 100, up from 22. It hasn't been tried on a real wall display yet, and wood right over the microphone holes can still muffle you ([what helps](docs/app/Troubleshooting.md#stop-doesnt-stop-a-ringing-timer-or-alarm)).
- Adjustments for future 3D models.

### What to update

- Lena HA Integration: Need to update
- Lena Android App: Need to update
- Lena Voice Server: No update needed (oldest working v2026.12.24)

## 2026.12.26

Her morning message in her own words again

- **Her morning message is in her own words again.** Some mornings she read out every sensor of the weather station by name, with figures like "30.0615230004283 inHg", and stopped in the middle of the calendar. Those are the facts her model writes from, said as they are when it fails or takes longer than a minute. Everything she says or sends by herself (the morning, a welcome home, alerts, chores, reminders to follow up) is now written without her model thinking first, as her answers to you already are: for the same morning message that's about a fifteenth of the work. Your llama.cpp server's own settings stay as they are.
- **What you'll hear goes first.** Five minutes after Lena loads, and every half hour from then on, she asked her model for her message and for [ideas of her own](docs/home-assistant/Integration.md#taking-over) at the same moment, so both took longer. Her own ideas wait now, or stop and come back later when they were first.
- **Birthdays from a calendar that comes late.** When none of the special days calendars could be read as Lena loaded, she wrote a long error in Home Assistant's log and went without them until her next morning or midnight. Now each is read as soon as it's there. One that was removed or renamed is named in the log, once.
- **If her model doesn't answer, it still sounds like a sentence:** "Good morning. It's 33 degrees outside. The forecast for today is cloudy, with a high of 42 and a low of 32. On the calendar today: Dentist at 3:00 PM." Until somebody comes in she tries every five minutes to write it in her own words, instead of keeping the plain one for half an hour, and Home Assistant's log says once why it didn't work.
- **What she's told about your weather station is tidier.** Figures are rounded the way Home Assistant shows them, and all the rain since the station was put up is left out, so she can't take it for today's. She no longer hears about recycling in a home with no sensor for it, and she knows when something on the calendar is already going on. For the first frost of the winter she goes by the thermometer, no longer by the wind chill or the dew point.
- Adjustments for future 3D models.

### What to update

- Lena HA Integration: Need to update
- Lena Android App: Need to update
- Lena Voice Server: No update needed (oldest working v2026.12.24)

## 2026.12.25.4

Lena's own ideas in plain words, and a lamp that shows how she feels

- **A lamp that shows how she feels.** The new blueprint **Lena feelings light** gives any color lamp the color of her mood: golden when she's cheerful, red when she's grumpy, blue when she's wistful, and dim when she's sleepy. It only colors a lamp that's on. [How to add it, and every color](docs/personality/Moods.md#her-feelings-on-a-lamp).
- **Read her own ideas in plain words.** In Home Assistant, open **To-do lists** → **Lena Ideas**: everything she'd have done, said or asked by herself, with when, why, and what would have held her back. Until now they were hidden in the attributes of the **Lena Thoughts** sensor, which only shows a graph of how many she had today. It keeps the latest 100 ideas, and those she already had are on it after the update. Nothing to set up, and thinking for herself is still a trial until you switch it on.
- **Her ideas to switch something count.** When she wanted to turn a light off, her model often named the light where its number was expected, and the idea was thrown away. So only remarks were left, such as one about the light in an empty bathroom. Now those are ideas to turn it off. She's also told more clearly that small talk about the weather isn't an idea, and a remark that claims she did something she didn't is held back.
- **Her blueprints have pictures,** for installers that show them, such as Gitea Marketplace.
- **Fewer failed app builds on GitHub.** The build no longer downloads all its libraries again every time, which Maven Central sometimes refused. Nothing changes in the app.
- Adjustments for future 3D models.

### What to update

- Lena HA Integration: Need to update
- Lena Android App: Need to update
- Lena Voice Server: No update needed (oldest working v2026.12.24)

## 2026.12.25.3

Lena keeps working on the next versions of Home Assistant

- Improvements for future 3D models.
- **Ready for the next versions of Home Assistant.** Two things in Lena would have stopped working, and both now use what replaces them. In 2027.1, still in development, the energy dashboard keeps its settings in a new form, so she'd no longer have noticed far more electricity, gas or water than usual. In 2027.5 the way she opens a conversation of her own goes away, which Home Assistant warned about in its log. She also no longer looks for a media player that's on standby, a state Home Assistant dropped in 2026.8.

### What to update

- Lena HA Integration: Need to update
- Lena Android App: Need to update
- Lena Voice Server: No update needed (oldest working v2026.12.24)

## 2026.12.25.2

On Samsung tablets, her volume does something again

- **Her volume follows the tablet's volume.** Samsung devices have a separate volume for assistants, the one for Bixby, and that's where her voice was played. Everything that changes how loud she is changed the media volume instead, so you heard no difference: "speak louder", the quieter hours early and late, **Tune her to this room**, and an emergency at full volume. Her voice and her other sounds now play at the media volume, the one the volume buttons change. Android 17 has a separate assistant volume on every device, so this would have happened there too.
- **After the update on a Samsung device,** she may be louder or quieter than before, so set the volume once. If you had tuned her to the room with her voice on the tablet itself, do it again: every volume it tried sounded the same. It hasn't been tried on a real tablet yet.

### What to update

- Lena HA Integration: No update needed (oldest working v2026.12.25)
- Lena Android App: Need to update
- Lena Voice Server: No update needed (oldest working v2026.12.24)

## 2026.12.25

Lena is much better at knowing you by your voice. She can also talk with several of you at once, hear how you say something, notice what isn't normal at home, start a conversation and play games. **Update the integration and the app, then teach her your voice again.**

- **She knows you far more often.** She was too strict, and weak at a distance: on recordings from real rooms, with 99 people, she recognized a four-second question from across a quiet room 76% of the time, and 57% with a TV on. Now it's 87% and 72%, and 93% and 80% once she has heard you for a while. She still almost never names the wrong person ([how well it works](docs/development/Voices.md#how-well-it-works)). It hasn't been tried on a real display yet.
- **Everyone teaches her again.** She hears voices with a new model, 3D-Speaker's CAM++ by Alibaba, and what the old one learned can't be compared with it. Go to **Settings → Who's talking** in the app, on the display you talk to most, and tap your name. The last two of the six sentences are said with some feeling, because nobody talks to her the way they read aloud.
- **She asks when she's nearly sure.** "I think you're Alex, am I right?" instead of saying she can't tell. Until you say so, no reminder or memory is put in your name.
- **She gets surer as you talk.** What you say in one conversation adds up, and whenever it's very clearly you, she gets to know your voice a little better. That's kept in your Home Assistant with the rest and deleted with it.
- **Quiet microphones work.** Where the device's own speech recognition is used, a voice that came in very quietly was thrown away, so she could never tell whose it was. And when that speech recognition was busy for a moment, it went on with a microphone of its own, which she can't hear. Now it tries again with hers, and otherwise Home Assistant's speech-to-text hears you.
- **See why she didn't know you.** **Settings → Who's talking** on a display now says whose voice it was most like the last time, how close that was, how much she needs, and whether your voice came in very quietly. It also says when the display's own speech recognition kept the sound to itself, so that she couldn't tell.
- The old figures in [Voices](docs/development/Voices.md) came from rooms made up by a computer and were far too good. They're replaced by these.
- **She hears how you say it.** When someone whose voice she knows sounds tired, upset or happy, she answers accordingly: a little gentler and in her soft voice, or going along with it. Whisper to her and she keeps it down too. It's a guess from how you differ from your own usual, which she learns over your first few conversations, and it only changes how she says something. Off by default: **Configure → Privacy and memory → Hear how someone sounds**, with **Recognize voices** on ([How someone sounds](docs/home-assistant/Integration.md#how-someone-sounds), [how often she's right](docs/development/Tone.md#how-well-it-works)).
- **Talk with her all together.** On a display that knows your voices, a second person can simply join in, and a third. She follows who said what ("I hate olives" is Alex's, "remind me" is whoever said it), listens on for whoever's next, and helps when you want different things. What you say to each other she leaves alone, without a word. When two of you answer right after each other she can usually tell who said what too, close by more often than from across the room ([how well](docs/development/Voices.md#several-people)). Everyone who joins in needs to have taught her their voice; there's nothing else to turn on ([Talking with the whole family](docs/home-assistant/Integration.md#talking-with-the-whole-family)).
- **She notices when something isn't normal.** Lena learns what's usual in your home and tells you when something clearly isn't: a door open far longer than ever, a door in the night, movement while everyone's out, nobody up long after the latest morning, a freezer or a room at a temperature it never has, far more electricity, gas or water than on any day, water that doesn't stop, or a freezer without power. She finds the sensors herself and needs two weeks of history first. **That's normal** on the notification, or said to her, and she leaves it alone. It's on from the start; turn it off with **Configure → Worries and alerts → Tell us when something's unusual**. It has been tried on made-up houses only, not in a real one yet ([Not like usual](docs/home-assistant/Integration.md#not-like-usual)).
- **She starts a conversation now and then.** Every few days, when someone has settled in a room, Lena says what's on her mind (the photo on the wall, the storm outside, something she remembers, an opinion she's ready to defend), asks what you think, and listens for the answer. "Not now" and she leaves you alone for a week; "stop starting conversations" and it's a month. It's off until you turn it on under **Configure → Displays**: **What she brings up by herself** on **Everything** and **Listen for the answer after she asks** on. **If you have both on already, she starts with this update.** The `lena.start_conversation` action has her start one right away ([Starting a conversation](docs/home-assistant/Integration.md#starting-a-conversation)).
- **Play games with Lena.** "Hey Lena, let's play a quiz" gets the whole family playing by voice. There are quizzes about nine subjects, riddles, twenty questions (she thinks of something, or you do) and an animal word chain. Say who's playing and she takes turns by name and keeps everyone's score, with easy questions for young children. You say her name once: she listens after each question, gives a hint after a wrong answer, and takes an answer in your own words. The question, whose turn it is and the score are on the display, with buttons for a hint, skipping and stopping. There's nothing to turn on. The questions and answers were written beforehand, because a model that makes them up on the spot gets some wrong ([Games](docs/home-assistant/Integration.md#games)). It needs both the integration and the app.
- **She hears you on the device itself.** **Hearing you** is gone from Settings. Phones and tablets with Android 12 or later use their own speech recognition: your words appear as you speak and the sound never leaves the device. Home Assistant's speech-to-text steps in where that can't be used, and a device's own that fails is in the log with the reason. A TV uses its own voice search, which hears the remote, unless a USB microphone, webcam or headset is plugged in ([which one when](docs/app/How-It-Works.md#how-she-hears-you)).
- **Fewer settings in the app.** **Refresh all connections** is now a button at the end of the **Home Assistant** row. **Quick prompts** and **Scheduled prompts** are gone, along with any you had. To ask her something at a set time, use an automation in Home Assistant ([example](docs/app/How-It-Works.md#a-question-at-a-set-time)). **Widgets and tile** is gone too, and so is her mood on the widget. You still add the widget and the **Talk to Lena** tile from Android itself.
- **No more yawning at 1 PM.** Lena could be Groggy at any hour of the day, and more often after lunch. Now she can only be Groggy between 10 PM and 9 AM. The rest of the day she's mostly Steady and sometimes Wired, until she winds down near bedtime ([Her feelings](docs/personality/Moods.md#what-moves-her)).

### What to update

- Lena HA Integration: Need to update
- Lena Android App: Need to update
- Lena Voice Server: No update needed (oldest working v2026.12.24)

## 2026.12.24.2

The morning message comes once, not in every room, and her memory is managed in Home Assistant only. When she speaks on another speaker, she hears you better, starts sooner, and can have a volume of her own by the time of day. **Update the integration and the app.**

- **Once, not in every room.** The morning briefing was counted for each room, so with v2026.12.24, where every room with a sensor can have her speak first, you heard the same one again wherever you went. Now she says it in the first room you walk into and that's it for the day. The same goes for a worry and for the umbrella reminder by the door. Someone who was out when she said it still hears it when they're home alone, which is when she can tell it's them ([Speaking first](docs/home-assistant/Integration.md#speaking-first)).
- **Her memory is in Home Assistant.** **What she remembers** and **Optimize memory** are gone from the app. The **Lena Memory** list under **To-do lists** does the same and more: add, change, delete, reorder, tick off, and set the day she comes back to something. **Lena: Tidy memory** and **Lena: Undo memory tidy** are under **Developer tools → Actions**. Telling her to remember or forget something works as before ([Memory](docs/home-assistant/Memory.md)).
- **She hears her name sooner when you talk over her.** Until she has found her own voice in what the display hears, that voice is all it hears, and it missed a name said in the first seconds of an answer. Now it goes over those seconds again once she's found. In simulation, with her clearly louder than you and speaking on another speaker, a first "Lena" is heard 22 times in 24 instead of 10. It hasn't been tried on a real display yet ([how it works](docs/development/Cutting-In.md#on-a-speaker-elsewhere)).
- **She starts sooner on another speaker.** On a speaker from Music Assistant with nothing playing or paused, she begins after her first sentence instead of when her whole answer is written. It needs both the integration and the app from this release.
- **Tune her to another speaker.** **Settings → Tune her to this room** works with **Where she speaks** on another speaker too. It finds the loudest volume there at which she still hears you, and she uses that by day and a quieter one before 8 AM, after 10 PM and in a bedroom at night. It's only for her voice: the speaker goes back to its own volume after each answer. When something is missing for the tuning, it says what, with a button to Settings ([Going back and forth](docs/app/How-It-Works.md#going-back-and-forth)).

### What to update

- Lena HA Integration: Need to update
- Lena Android App: Need to update
- Lena Voice Server: No update needed (oldest working v2026.12.24)

## 2026.12.24

Setting up the displays takes one page in Home Assistant instead of a walk around the house, and Lena's own options there are a few short pages. Two displays in one room no longer talk over each other, and you can talk over her on another speaker too. The voice server's packages have their security fixes. **Update the integration and the app, and the voice server if you use it.**

- **Set once, for every display.** **Configure → Displays** in Home Assistant now has her wake word and how sure she must be, keep listening, cutting in, her look, the screensaver and its photo album, which cameras may be shown, what happens when someone walks in, and where updates come from. Every display has a change within seconds ([The same on every display](docs/home-assistant/Integration.md#the-same-on-every-display)).
- **A room can still differ.** Give one display its own photos or its own cameras there.
- **Short Settings on each display.** What's left is what belongs to that one device: listening for her name, where she speaks, showing her things, calls between rooms, showing the house's cameras, the alarm volume, and tuning her to the room. Phones also keep the lock screen, your car, alerts, the widget, and quick and scheduled prompts. Wall displays and TVs no longer show those, except what's still in use there.
- **No more typing sensors.** A display uses the motion, occupancy and presence sensors in its own room by itself, and the person detection of cameras there. They can wake the screen, and let her speak first, in every room at once if you like. The screen now wakes when someone walks in, not again and again while they're there, and not in a bedroom at night.
- **Two displays in one room no longer talk over each other.** When she speaks first, makes an announcement, or rings an alarm or a reminder set for a room, it comes from one display there: a tablet before a TV, and of two tablets the one used last. When a tablet and a TV both hear her name, the tablet answers. Ask the TV with its remote and it still answers itself. Emergencies stay on all of them ([Several displays in one room](docs/home-assistant/Integration.md#several-displays-in-one-room)).
- **Shorter lists.** The photo album list leaves out what can't hold photos. **Where she speaks** offers the speakers in the display's room, without TVs and without speakers that are off.
- **Your choices come along.** The first wall display to connect after the update sets what's the same for the home (for the screensaver, the first one with photos), and one with other photos or cameras keeps its own. Look at the Displays page once to see if it's what you want. No microphone, camera or call is switched on by the update, and no display starts showing a camera it didn't show before.
- **What has no setting any more,** and what happens instead:
  - **Her agent:** always the one the Lena integration made.
  - **Speech-to-text, text-to-speech and the phone's voice:** those of your **Lena** assistant in Home Assistant (Settings → Voice assistants). If a display had another one chosen, she may sound different there. A wall display that used its own speech recognition keeps it.
  - **Her voice follows her mood:** gone. [Her voice with feeling](docs/voice/Chatterbox.md) does this properly.
  - **Adjust her volume, her quietest and her loudest:** always on, between 20% and 100% (from 40% on a TV).
  - **Where she listens for her name:** whenever Lena is open.
  - **Dashboards:** every display opens Home Assistant's default dashboard. The others are in its menu.
  - **Photos:** a minute each, shuffled, fading, fitted to the screen, with the time on top and the dim clock at night.
  - **Cameras:** people, vehicles and the doorbell count as motion, from each camera's own sensors. They take turns every 10 seconds and stay on motion for 30. Camera mode opens on the view you used last. Sound is off when it opens, and a button on the picture (OK on a remote) turns it on.
  - **The assistant gesture:** always talks. The keyboard is one tap away.
- **Talk over her on another speaker too.** When **Where she speaks** is a speaker in the room, she now takes her own voice out of what the display hears, as she does on the display itself. Say her name and that speaker stops. She also knows better when the speaker is done, so she listens for your answer right away ([how it works](docs/development/Cutting-In.md#on-a-speaker-elsewhere)).
- **On speakers from Music Assistant,** what she says is no longer an announcement while nothing is playing there, because Music Assistant can't stop one partway. So there's no chime and no extra volume, and it takes the place of the list that was waiting on that speaker. While music is playing or paused she's still an announcement and the music comes back; saying her name then mutes the speaker until the announcement is over.
- **Newer packages in the voice server.** PyTorch, Transformers, Diffusers, safetensors and setuptools move to versions without the problems GitHub's Dependabot reported. Nothing in the voice server let anyone outside use those: it's given only text, and loads only Resemble AI's own model at one exact version. How she sounds doesn't change.
- **Two reports stay open for now.** Pillow has no fixed version yet, and PyTorch's last one (low, in a part she doesn't use) needs a newer NVIDIA driver than the voice server asks for today. This version needs no newer one.
- The image is a bigger download, about 4.5 GB instead of 3.4, because PyTorch brings more of NVIDIA's libraries.
- **Not tried on a graphics card yet,** only on a processor. If the new image gives you trouble, put `:2026.12.23.5` in place of `:latest` in your compose file and run `docker compose up -d`: the image from before works with this release too.
- **A cheat sheet.** [Everything she can do](docs/Cheat-Sheet.md), with something to say for each, and [a guide to print](docs/One-Page-Guide.pdf) (one sheet, both sides) and leave out for the family.

### Lena's options in Home Assistant

Lena → **Configure** is a menu of short pages now. Beside the displays' settings above there are 34 instead of 60, and up to four more when there's something to choose. What's left is what differs from home to home; the rest is the same for everyone, or she works it out. **What you chose is kept** wherever it's still a choice.

- **Every list shows only what fits.** Calendars under Calendars, blinds under blinds, doors and locks under what to check when everyone leaves, instead of everything in your home. A setting with nothing to choose from isn't there: no water valve, one weather service, one shopping list.
- **She finds the smoke, gas, carbon monoxide and water leak sensors herself**, so an emergency doesn't depend on whether you chose them, and one you add later counts at once. Rain and plant sensors are left out ([Which sensors](docs/home-assistant/Integration.md#which-sensors)). Taking charge stays off where you had switched it off, and she still never picks the water valve herself.
- **Stop asking.** Her questions on your phone ("Everyone's out, and TV is still on. Turn it off?") have a third button, and she never asks about that thing again. The list is under What she does on her own → **Don't ask my phone about these**, where you can add things and take them off.
- **One choice for what she brings up by herself**, under Displays: only what worries her, the essentials, or everything. It takes the place of seven ticks and a number. If you had ticked any of them, it's on everything.
- **Adding Lena** has a short second step: who lives here, the bedrooms and the phones to tell. Her model is a list of what your server offers.

These settings are gone, and this is what holds now:

| Was | Now |
|---|---|
| Missed after being away; Lonely after the house is empty for | 4 hours; 3 hours |
| Weather sensitivity; A mood lasts at least; Chance per hour a mood moves on; Reactions fade after | 60%; 3 hours; 40%; 20 minutes |
| Write alerts in her words with; Tidy it with | **Lena writing**, the agent that setting up her voice assistant makes. An agent of your own carries on until that one is there |
| She tidies her memory every | Every week, or off (Privacy and memory). It stays off where it was 0 |
| Bring one up again after (her opinions) | 4 days |
| Also tell them when it's sorted | Always |
| Also speak first for; At most this many times a day | What she brings up by herself, and six times a day. 0 a day became **Only what worries her** |
| Just watch for (new routines) | Two weeks |
| What she looks after (nine ticks) | All of it, unless you tell her "stop doing that". What you had unticked, she leaves alone |
| Ask on your phone | On, when there's a phone to ask. Not when What she does on her own is off |
| Lights for the way out (emergencies) | Every light exposed to Assist, except the ones she must never touch |
| Goodnight check; Batteries and filters | Always there when you talk to her |
| How long a story is; The lights during a bedtime story | About 7 minutes, or as long as you ask for; they dim to a glow |
| Only one display answers; Listen for other displays for | Always; 0.35 seconds |
| Answer quickly when spoken to | Always, for what you say out loud |
| Set up Lena's voice assistant (a tick) | A page of its own, **Her voice assistant** |

**After updating,** look once at Lena → Configure → Emergencies and Worries and alerts → **Phones to tell**: she takes charge with every smoke, gas, carbon monoxide and leak sensor now, also ones you hadn't chosen. Run **Lena: Rehearse an emergency** to hear it.

### What to update

- Lena HA Integration: Need to update
- Lena Android App: Need to update
- Lena Voice Server: Need to update

## 2026.12.23.5

Tuning Lena to a room now says why she can't hear you over herself. **Update the app.**

- **It says what gets in the way.** When **Tune her to this room** finds that she doesn't catch her name well while she's speaking, it now says the most likely reason: the display loses bits of sound, she overloads the microphone, the speaker changes her voice too much, she can't find her own voice in the microphone, or she's simply too loud. Below that are the numbers for each volume; a photo of them is enough to look into a display that can't be talked over ([what they mean](docs/development/Cutting-In.md#tuning-her-to-a-room)).
- **She says two more sentences,** with the display's own echo removal, to see whether that does better there. The numbers show it; how she listens doesn't change.
- This doesn't yet fix displays where she can't hear her name over herself at any volume. It's there to find out why.

### What to update

- Lena HA Integration: No update needed (oldest working v2026.12.23.4)
- Lena Android App: Need to update
- Lena Voice Server: No update needed (oldest working v2026.12.23)

## 2026.12.23.4

Call another room and talk with whoever is there, show her a paper and it's handled, and she still does the simple things by voice when her AI server is down. Each display can tune itself to its room, and all of them hear you better over Lena's voice. **Update the integration and the app.**

- **Calls between rooms.** Ask her to call a room, or choose **Call another room** in her menu. The display there rings and says who's calling, and once somebody answers you talk with each other, with video if you want it ([Calls between rooms](docs/home-assistant/Integration.md#calls-between-rooms)).
- **Nobody can listen in.** A display that's called only rings: its microphone opens when someone there taps **Answer**, or says her name and "answer". There's no setting for answering automatically, and no action or automation can start a call. Each person turns on their own camera, the screen says the whole time what's on, and leaving it hangs up ([Privacy and Security](docs/app/Privacy-and-Security.md#calls-between-rooms)).
- **She asks before ringing somewhere quiet.** In a bedroom at night, during a bedtime story or with **Do not disturb** on, she says so first, and then rings softly if you still want to.
- **It needs nothing new.** Calls go through your Home Assistant's own address, so there are no ports to open and nothing leaves the house. Wall displays and TVs with a microphone can be called while they show Lena; phones can call. Turn it off for a device under **Settings → Interacting with Lena → Calls between rooms**.
- **Show her a paper and it's handled.** Hold a school flyer, an invitation or an appointment card up to a tablet or your phone and say "can you take care of this?". She reads out the dates and what to bring, and after your yes the dates are on your calendar and the things on your shopping list ([Papers](docs/home-assistant/Integration.md#papers)). Say yes to part of it, or correct it, and she adds that.
- **She asks first.** Nothing goes on your calendar before you've answered, whatever the paper or her model says: Lena herself refuses until you have.
- **She checks what she read.** She works out the year, and asks when the weekday and the date don't go together or something was hard to read. What's on your calendar or list already isn't added twice, what's over is left out, and she says what else is on at that time.
- **She still does the simple things without her AI server.** When llama-server is off, restarting or can't be reached, Home Assistant's own understanding of commands steps in for what you say to her: switching and dimming lights and other devices, timers, adding to your lists, the time and the weather. She tells you once that it's only simple things for now, and says so when something needs the server. As soon as it answers again, she's back by herself, and knows what was done meanwhile ([Without her AI server](docs/home-assistant/Integration.md#without-her-ai-server)).
- **She doesn't leave you in the dark when it's busy.** If her model hasn't started to answer after 8 seconds, a plain command ("turn off the kitchen lights") is done without it. Anything else waits for her, as before.
- **Nothing is done twice.** If the server stops in the middle of doing something, she says so and asks you to check, instead of trying again.
- Simple things without the server work wherever **Lena Talking** answers: the Lena app when you speak, your watch, the car, and a Home Assistant Voice device that uses it. What you type still needs the server.
- **Tune her to this room.** A frame, a wall or a loud speaker can make Lena drown you out. On a display, open **Settings → How she looks and sounds → Tune her to this room**, or say "tune yourself to this room". You say her name three times, she talks for about a minute at a few volumes, and the display works out how to hear you best where it is. It tells you how often she'd catch her name at each volume and offers a quieter one when that helps; the volume only changes if you tap it. The sound stays in the display's memory and is dropped at the end ([Going back and forth](docs/app/How-It-Works.md#going-back-and-forth)).
- **She hears you better over herself, without tuning too.** What's left of her own voice in the microphone is taken out more firmly. In simulation, with a loud speaker that distorts, she catches her name the first time in 50 of 100 tries instead of 29, and in 83 instead of 75 with one that's even louder but doesn't distort ([how it was measured](docs/development/Cutting-In.md#how-well-it-works)).
- **She remembers how a display sounds.** What she learns about its speaker and its room is kept when the app or the display restarts, so you can cut in from her first answer on.

### What to update

- Lena HA Integration: Need to update
- Lena Android App: Need to update
- Lena Voice Server: No update needed (oldest working v2026.12.23)

## 2026.12.23.3

Her volume no longer dips while she's talking. **Update the app.**

- **Her volume stays the same while she speaks.** Since 2026.12.23 she lowered her voice for two seconds whenever something else seemed to be in the room, to hear you better. On a real wall display that was nearly anything: the kitchen, the TV, or what was left of her own voice in the microphone, so she started at the right volume and then got hard to hear. Now, with **Cutting in** on **By saying her name** (the default), her volume stays as it is until she has heard her name. She still takes her own voice out of what the microphone hears, so you don't have to yell. When she's very loud and misses you, a second try no longer gets the help of a softer voice; turning that display down a little does more ([Going back and forth](docs/app/How-It-Works.md#going-back-and-forth)).
- **By just talking** still lowers her voice for someone who talks over her, for two seconds at most, and then leaves it alone for a while. A TV or a conversation nearby can't keep her quiet.

### What to update

- Lena HA Integration: No update needed (oldest working v2026.12.23)
- Lena Android App: Need to update
- Lena Voice Server: No update needed (oldest working v2026.12.23)

## 2026.12.23.2

Your own Gitea can publish the voice server's image too when its runner reaches it over plain HTTP. **Nothing to update.**

- **Gitea can publish the voice server's image over plain HTTP.** The release job built it, then couldn't store it ("server gave HTTP response to HTTPS client") when the runner knows Gitea by an address inside its own network, on plain HTTP. What builds the image doesn't read the runner's Docker settings, so the job now tells it. GitHub's image wasn't affected.
- The setup page says how to pull the voice server from your own Gitea ([Her voice with feeling](docs/voice/Chatterbox.md)).

### What to update

- Lena HA Integration: No update needed (oldest working v2026.12.23)
- Lena Android App: No update needed (oldest working v2026.12.23)
- Lena Voice Server: No update needed (oldest working v2026.12.23)

## 2026.12.23

Lena tells stories: made up for whoever's listening, and carried on the next night. She hears you over her own voice when you cut in. On a small tablet held sideways, the keyboard no longer covers what she says. She knows whether she can tell your voice, and her voice with feeling has its own server. **Update the integration and the app.**

- **"Tell me a story."** She makes one up, tells it aloud on the display you asked on, or in the room you name, and goes on with it the next night from where you stopped listening. It suits who's listening: what happens, the words and the length of the sentences go by their age, and what she remembers about them may turn up in it. She's the same Lena; the story is what changes ([Stories](docs/home-assistant/Integration.md#stories)).
- **It starts soon and keeps going.** She plans the story and writes the first chapter straight away, then thinks each next chapter through while she's telling the one before. The next night's beginning is written in advance, so it starts at once.
- **At bedtime it winds down.** The story gets calmer, her voice softer, slower and quieter (with the everyday voice too), the screen darker, and the lights that are on in the room dim to a glow. **Configure → Stories** has the lights (dim, off at the end, or leave them) and how long a story is.
- **Falling asleep doesn't look like an empty room.** During a bedtime story and after it, until the morning in a bedroom, she knows someone's there: nothing is said unasked and no light is tidied away.
- **Talk to her in the middle of it.** She stops, answers, and goes on with the sentence she was in. "Can there be a dragon?" changes what's still to come, "wait" pauses, and "stop" ends it. An emergency ends it at once, too.
- On a watch, in the car and on a Home Assistant Voice device she tells a short one as her answer.
- **She hears you over her own voice.** When you cut in on a display, her own voice was so much louder in its microphone that you had to yell. Now Lena takes her voice out of what the microphone hears, and lowers it for a moment when someone seems to be talking. If she misses her name the first time, say it again; on a display turned up very loud, turning it down helps ([Going back and forth](docs/app/How-It-Works.md#going-back-and-forth)).
- **Cutting in by just talking is steadier.** She lowers her voice first and stops only when you go on, and hardly ever takes herself for someone else.
- **She no longer says she can't tell voices apart when she can.** Asked whether she knew your voice, she said she had no way to, because nothing told her otherwise unless a voice had just been compared. Now she knows how it stands and says so: it's switched off, nobody has taught her their voice yet, or she didn't recognize yours this time, and what to do about it ([Who's talking](docs/home-assistant/Integration.md#whos-talking)).
- **She hears who it is in time, on slower tablets too.** A display that was late working out whose voice it was didn't say so, and she took you for the person its app is signed in as, without knowing it from your voice. Now it gets ready while you're still talking and makes do with the first three seconds of your voice when the rest takes too long. If that's late too, she knows that she couldn't tell.
- **Settings → Who's talking says how it went.** On each display it shows whether she knew the last voice there, wasn't sure or couldn't make one out, or why that device can't go by voices.
- **She notices in the middle of a conversation** that she's just learned your voice, or that recognizing voices was switched on.
- **The keyboard no longer covers the text box or her answer** on a small tablet or a phone held sideways, in any of her six looks. The text box always stays above the keyboard, her answer gets the room that's left and scrolls, and what you can do without while typing (the orb, her name, the buttons under her answer) steps aside until the keyboard closes. On an upright phone the orb makes room for her answer too.
- **Her voice with feeling has its own voice server.** It's part of Lena now, for an NVIDIA graphics card: the releases build it and publish it as a Docker image (`ghcr.io/soullink9/lena-voice`), so you only pull it. It takes about 2 GB of the card, always gives way to her model, sends nothing, and starts speaking after 0.3 to 1 second on an RTX 4070 Ti Super. Still optional and off until you set it up ([Her voice with feeling](docs/voice/Chatterbox.md)).
- **The voice server that page used to point to is gone.** It was a small, little-used one that had never been run with Lena. **If you installed `wyoming-chatterbox-turbo`, stop it and remove its image.**

### What to update

- Lena HA Integration: Need to update
- Lena Android App: Need to update
- Lena Voice Server: Need to update

## 2026.12.22.2

Talking to Lena is a conversation: quicker answers, and you can cut in. She speaks in time or not at all, keeps promises, knows whose turn it is, asks on your phone, is gentler on a bad day, takes charge in an emergency, looks at what you show her, comes with you to your watch and the car, can speak with feeling, and starts thinking for herself. She knows people by their voice, if you want that. **Update the integration and the app.**

- **She answers sooner when you talk to her.** What you say out loud is now answered without the model thinking first; what you type, her alerts and her memory still get the thinking, and your llama.cpp server's own setting isn't touched. It's a second agent, **Lena Talking**, which uses everything your Lena agent has. The app picks it by itself; for a Home Assistant Voice device, choose it as the conversation agent of its assistant ([Quick answers](docs/home-assistant/Integration.md#quick-answers)). If her spoken answers get worse with your model, turn off **Configure → Her voice assistant → Answer quickly when spoken to**.
- **She notices sooner that you've finished talking,** after about a second instead of up to a second and a half. With **Hearing you: On this phone**, she waits longer when you stop in the middle of a sentence ("turn off the…").
- **You can cut in.** With the wake word on, say her name while she's thinking or speaking and she stops at once and listens. **Settings → How she looks and sounds → Cutting in** has **By just talking** too, where talking over her is enough, and **Off** ([Going back and forth](docs/app/How-It-Works.md#going-back-and-forth)).
- **She knows where you cut her off,** so she doesn't take for granted that you heard the rest. If nobody was talking to her after all, she goes on from the sentence she was in.
- **`tools/personality_check.py`** times her first word, and `--quick` asks her the way she's now asked when you talk to her, to compare both on your own server.
- **In time, or not at all.** She no longer talks to a room you've already left. A display now hears from Home Assistant the moment you walk in, where it used to look every 3 seconds. Right before she speaks she looks again whether you're still there, by the room's camera, its presence sensor, or motion that's only just been seen. If you've walked on she keeps the line for the next time you come in, where it used to count as said. A line that took too long to write is kept the same way ([Speaking first](docs/home-assistant/Integration.md#speaking-first)).
- **Late announcements aren't said.** An announcement a wall display couldn't take within a minute (it was off, or another app was in front) is dropped, where it used to be said up to 15 minutes later. Timers, alarms and phones work as before.
- **She keeps promises.** "Tell me when Sam gets home", "let me know when the washer is done", "if it rains, close the blinds": she watches for it, does it once, and tells you, on a display in the room you're in or on your phone when you're out. She never promises to touch locks, doors or the garage ([Promises](docs/home-assistant/Integration.md#promises)).
- **Whose turn is it?** Say "I fed Yuki" and she remembers who and when, so "has anyone fed Yuki?" gets an answer, and she tells you when someone already did. Chores can have turns ("Alex and Sam take turns with the dishes") and times ("Yuki eats at 8 and 6"); one that nobody ticked off gets one light nudge ([Whose turn is it?](docs/home-assistant/Integration.md#whose-turn-is-it)).
- **She asks on your phone.** When everyone's out and the TV is still on, your phone gets a question with two buttons, **Yes** and **Leave it**. Yes turns it off and says so. If she only asks first (Taking over), it's about the lights and fans too. It goes to the phones chosen for alerts; switch it off under Configure → Taking over → **Ask on your phone** ([Taking over](docs/home-assistant/Integration.md#taking-over)).
- **Gentler on a bad day.** Tell her you're sick, slept terribly or are having a hard day, and until the next morning she's a little softer with you, keeps the small things for later, and asks once how you're doing. She's still herself. "I'm feeling better" ends it ([A bad day](docs/home-assistant/Integration.md#a-bad-day)).
- **She thinks for herself, as a trial.** Every half hour in the day and evening she looks at the lights, fans and blinds and decides whether anything's worth doing, saying or asking. For now she does nothing with it: her ideas are on the new **Lena Thoughts** sensor, with why, so you can see what she'd do. When you like what you see, switch it on under Configure → Taking over → **Thinking for herself** ([Taking over](docs/home-assistant/Integration.md#taking-over)).
- **She knows who's talking.** On a display you share, Lena can tell people apart by their voice: what she remembers about you comes first, and "remind me" is your reminder, with your name on it. She's the same Lena with everyone; she just knows it's you. It's off until you turn it on (**Configure → Who's talking**), and then only for people who teach her their voice themselves, by reading six sentences in the app (**Settings → Who's talking**) ([Who's talking](docs/home-assistant/Integration.md#whos-talking)).
- **It stays in the house.** The display works out what a voice is like by itself and drops the recording; Home Assistant keeps the numbers until you have them forgotten, and turning the setting off deletes them all.
- **She doesn't guess.** A few words are often too short to tell, and then she talks to the household, as before. A voice is never proof of who someone is, so it opens and unlocks nothing.
- **"What are my reminders?"** says who asked for each one, when she knows.
- **She takes charge in an emergency.** Smoke, gas, carbon monoxide, a water leak, or someone calling for help: every wall display fills its screen and says at full volume what's wrong, where and what to do, the lights go to full for the way out, what's playing pauses, and the phones you chose for alerts ring until someone answers. It goes to every room, bedrooms at night too, and doesn't wait for her model. **She's an extra on top of your real alarms, never a replacement, and she can't call emergency services** ([Emergencies](docs/home-assistant/Integration.md#emergencies)).
- **It starts at once.** Smoke or a leak used to be a worry like any other: two minutes to be sure, up to 45 seconds to find her words, then one ordinary notification. The smoke, gas, carbon monoxide and water sensors under **Things that worry her** now skip all that; add others under **Configure → Emergencies**, or switch it off there.
- **"We're okay", "we need help", "false alarm".** Answer by voice, on a display or on your phone. Someone who's out quiets only the phones, so nobody at home sleeps through it. "Hey Lena, help!" calls everyone to the room you're in.
- **She can shut the water off in a leak.** Choose the valve under **Configure → Emergencies → Water shut-off in a leak**; without one she only tells everyone. She checks that it closed, says so, and never opens it again herself ([Shutting the water off](docs/home-assistant/Integration.md#shutting-the-water-off)).
- **She keeps her hands off** locks, doors, the garage and every other valve, and switches nothing at all with gas about. Your own automation can act on the new `lena_emergency` event.
- **Rehearse it** with the action **Lena: Rehearse an emergency**: all of it for real, called a rehearsal each time, and afterwards a list of who was reached and what's missing. Do it once with your phones on silent: each phone has to allow this once ([Calling the phones](docs/home-assistant/Integration.md#calling-the-phones)).
- **She comes with you.** What you were talking about at home, she still knows on your watch or in the car, and the other way round when you come home. It's the last few things you both said, for three hours, and only ever with the same person; from room to room stays a new conversation ([She comes with you](docs/home-assistant/Integration.md#she-comes-with-you)).
- **Lena on your watch.** The app now runs on a Wear OS watch, such as a Samsung Galaxy Watch4 or newer, with a screen of its own: press a button, talk, and she answers out loud and on the screen. You install it from a computer and set it up with a QR code from your phone ([On your watch](docs/app/Watch.md)).
- **Your car's voice button.** Hold it and talk to her through the car, over Bluetooth, with the phone locked in your pocket. Choose your car in **Settings → Your car**. It doesn't work while Android Auto is running: there the button always belongs to Google's assistant ([In the car](docs/app/In-the-Car.md)).
- **A voice with feeling, if you want it.** Lena can sound the way she feels: brighter when she's amused, slower when she's half asleep, hushed in a bedroom at night, with a laugh or a sigh now and then. It's the same Lena, and the same voice. It needs a second voice server at home (Chatterbox Turbo, English only), which can run on the processor, so it doesn't have to share the graphics card with her model. Off until you choose it under **Configure → Her voice with feeling**; until then her voice is exactly what it was ([Her voice with feeling](docs/voice/Chatterbox.md)).
- **It never leaves her silent.** When that server is off or doesn't start within 5 seconds, Piper (or whichever voice you use now) says it instead.
- **Show her things.** Hold something up to a tablet or your phone and ask: "what's wrong with this plant?", "what does this letter say?", "help me with this homework". The camera opens with **Camera on** and a countdown, she gets one picture, and it closes. She says what she sees, and what a picture can't tell, such as whether milk is still good ([Showing her things](docs/app/How-It-Works.md#showing-her-things)).
- **Her eyes open only when you ask.** A display's camera can't be opened from Home Assistant or by her on her own, only while a question of yours is open. The picture goes to your Home Assistant and your llama.cpp server and isn't kept. Android asks for the camera the first time; **Settings → Interacting with Lena → Show her things** switches it off on a device. On a TV, which has no camera, she tells you where to ask instead. It needs the model's vision file (mmproj), as looking at your cameras does.
- **Releases are named with a lowercase v** (`v2026.12.22.2`), like their tags.

### What to update

- Lena HA Integration: Need to update
- Lena Android App: Need to update

## 2026.12.22

Home Assistant's Activity says when it was Lena. **Update the integration.**

- **What she does on her own says "Via Lena"** in Home Assistant's Activity, with her icon. Curtains she closed used to say only "Via Cover", so there was no telling it was her. It covers the habits she's taken over and everything she looks after: closing up, the blinds, dimming before bed, empty rooms, the pet's lamp, gentle mornings, the heating, lights for a film, pausing for a call, and the scene or script she celebrates with ([Taking over](docs/home-assistant/Integration.md#taking-over)).
- **And why.** She has a line of her own there each time: "Lena: closing the blinds: it's going down to 20°F tonight", "Lena: doing your usual: turn on the Kitchen light at 30% around 9:30 PM on weekdays".
- It starts with this version: what she did before can't be marked afterwards.
- **Celebrating isn't a habit of yours.** Lights that the scene or script she celebrates with switched on could count as switched on by someone in the house, when she learns your habits. They're hers now.

### What to update

- Lena HA Integration: Need to update
- Lena Android App: No update needed (oldest working v2026.12.21.7)

## 2026.12.21.7

Live cameras on the TV and the tablets, H.265 ones too. **Update the app.**

- **A camera opened on a TV no longer turns black,** and tablets get its live video instead of "Live, picture by picture". Lena played Home Assistant's video in a small web page, which often can't show H.265, the video UniFi Protect cameras send with **Enhanced encoding** on: on a TV the page said it was playing over a black screen, and on a tablet it gave up. Now Android's own video decoding plays it (Google's Media3 player), and **Enhanced encoding** can stay on. Everything still comes from Home Assistant, so the cameras can stay on a network of their own ([Camera mode](docs/app/Cameras.md#how-it-plays)).
- **Live means there's a picture.** Lena looks at that video before she says **Live**; one that stays black counts as failed, and the next way is tried. A live picture that stops while you watch no longer leaves a black screen marked Live: the still picture is back until the next way plays.
- **"Picture by picture" doesn't stick.** A camera that got no video once, say while Home Assistant was restarting, was shown picture by picture for a day. Now its video is tried every time.
- **The log says why** a camera has no live video, for each way that was tried.
- **The TV's Home page** no longer has the **Full page** card at the bottom.
- **"Couldn't list …: The coroutine scope left the composition"** is gone from the log. It only meant the slideshow had closed while it was reading its album. Nothing that's merely stopped because its screen closed is logged as a problem any more.
- **A snoozed worry stays in sight.** Snoozing a worry from the red banner no longer makes it vanish: the bar at the top shows it beside the timers, counting down like one (the snooze icon, the time left and what it's about, "+1" when more than one is snoozed). Tap it to worry about it again now, say once the builders have left.

### What to update

- Lena HA Integration: No update needed (oldest working v2026.12.21.6)
- Lena Android App: Need to update

## 2026.12.21.6

"Stop" ends a ringing timer, and she can change how loud alarms ring. **Update the integration and the app.**

- **Saying "stop" while a timer or alarm rings.** Most of the time she wasn't listening at all, although the screen said you could say it. The ringing screen checked whether it was showing a moment before Android says so, and gave up listening; it only worked when the wake word was just then letting go of the microphone. It has been like that since the first version with timers.
- **Or say "stop"** now shows on the ringing screen only while the microphone is really listening.
- **The alarm volume.** "Make the alarms quieter", "the alarm is too loud", "set the alarm volume to 40", also for another room, or pick it in Settings → Alarms and timers → **Alarm volume**. It's the device's own alarm volume and stays as it is until you change it. It never goes to silent. On a TV it's the volume of everything on the TV.
- **In automations,** `lena.set_volume` does the same with `of: alarms`.

### What to update

- Lena HA Integration: Need to update
- Lena Android App: Need to update

## 2026.12.21.5

A Home page made for the TV's remote. **Update the app.**

- **The Home page on a TV** is now Lena's own: your favorites and your rooms from Home Assistant's Home page, as cards the arrows move between in every direction. Home Assistant's page is made for touch, and the remote only stepped through it one card at a time, so pressing down went to the card on the right. OK switches a favorite on or off, or opens a room to see and switch what's in it. It's simple on purpose, and there's nothing to set up; **Full page** at the bottom opens Home Assistant's own.
- **A press of OK never opens the house.** Locks, garage doors, gates, doors and windows are shown there, not changed.
- **A card is always chosen on the TV's screens.** Going back to the TV home or opening Choose apps could leave nothing chosen until an arrow was pressed.

### What to update

- Lena HA Integration: No update needed (oldest working v2026.12.21.4)
- Lena Android App: Need to update

## 2026.12.21.4

A ringing timer can always be stopped, and a paused one stays and rings once it's resumed. **Update the integration and the app.**

- **Stop, on a locked screen.** With Lena's notifications off (Android asks before an app may show any, and she only asked for scheduled prompts and alerts), Android showed neither Stop nor the ringing screen on a locked device, and "stop" is only heard on that screen. Now she asks when you set a timer or alarm, a wall display opens the ringing screen itself even when it's locked or asleep, and a TV does whatever app is showing. Opening Lena while something rings brings the ringing screen too, and with notifications off, unlocking the device stops it. Settings → **Alarms and timers** says when notifications are off.
- **A house alert no longer takes the place of the ringing notification,** and Stop with it: the two shared a number.
- **Paused timers.** Pausing one of Home Assistant's timers deleted the display's copy, so it vanished, and once resumed it ran in Home Assistant but never rang here. Now it stays on the dashboards' bar, the screensaver and the TV home, marked **Paused**, and rings after it's resumed.
- **Pause and resume by hand** in Settings → **Alarms and timers** (tap the timer in the bar), or by voice, now also for the timers of a phone or tablet that isn't registered with the integration.
- **The `lena.pause_timer` and `lena.resume_timer` actions** do the same by a timer's id.

### What to update

- Lena HA Integration: Need to update
- Lena Android App: Need to update

## 2026.12.21.3

Photos the slideshow can't show are explained, once. **Update the integration and the app.**

- **Why a photo can't be shown.** The log only said "HTTP 404 Not Found", because Home Assistant answers that for an Immich photo whatever went wrong. Now Lena asks Immich itself, and the log says the real reason and what to do about it: the photos were deleted or belong to someone else, Home Assistant's API key may not view photos, Immich hasn't made their previews, or it can't be reached.
- **One entry for each reason,** not two for every photo every time round. If no photo in the album can be shown, the screen says why instead of staying black.
- **The slideshow no longer rushes through missing photos.** It tried the next one about every second for as long as they failed; after five in a row it now waits as long as a photo is normally shown.
- **No more "17 times since…"** anywhere in the log: a problem is one entry, with the time it last happened.

### What to update

- Lena HA Integration: Need to update
- Lena Android App: Need to update

## 2026.12.21.2

The app is readied for Google Play, though it isn't there yet. Alarms and timers ring as they did. **Update the app.**

- **About, in Settings,** now has her **Privacy policy**, the **Licenses** of what she's built with, and her **Source code**. On a TV with no browser, it shows the address instead.
- **Timers and alarms say when they can't ring.** Android allows them by itself, but where someone has turned that off, a timer or alarm was set and never rang. Now she says so instead, Settings → **Alarms and timers** opens Android's setting for it, and what was set rings again once it's allowed. The same page says when the ringing screen isn't allowed over the lock screen.
- **The ringing** tells Android 14 and later what it is: an alarm, rather than media playing.
- **Easier with a screen reader or a remote.** A switch in Settings is one stop rather than two and says that it's a switch, choices say which is selected, section titles are headings, her picture says what it does where it's a button, and the sheet's parts are read one by one.
- **Report this reply**, beside **Copy** once she's answered, is for something offensive or harmful she said. It shows what the report would say, to change or cut, then opens a GitHub issue filled in with it. Issues are public, and nothing is posted until you submit it there.
- On Gitea, the Android SDK's downloads are checked before they're installed. Google's installer took a download that was cut off for a whole one, and stopped with an error that didn't say so.
- Every build also makes the app bundle Google Play takes, checks that its native code works with 16 KB memory pages, and runs all of Android's lint checks. What's left before publishing, and the answers for Play Console, are in [Publishing on Google Play](docs/development/Google-Play.md).

### What to update

- Lena HA Integration: No update needed (oldest working v2026.12.21)
- Lena Android App: Need to update

## 2026.12.21

Her worries can be snoozed. **Update the integration and the app.**

- **Snooze on the red banner.** When she's worried about something (a door left unlocked or open, say), the displays' banner now has **Snooze** beside **Talk to her**: for 30 minutes, an hour, 2, 4 or 8 hours. It puts off what's worrying her right now on every display and the alert phones, so people working on the house can come and go without the banner and the alerts coming back each time. If it's still open or unlocked when the time is up, she's worried again and the phones are told; if it was closed or locked by then, nothing happens. Other worries (a leak, say) still count while one is snoozed. She knows what's snoozed, so she doesn't bring it up, and snoozes are kept over a restart.
- **The `lena.snooze_worries` action** does the same for automations and scripts: choose worries by entity (also ahead of time, before anything's wrong), up to a day, or 0 minutes to end a snooze now. A person may snooze only if they may use Lena (an admin, or chosen under **Who may use Lena**).

### What to update

- Lena HA Integration: Need to update
- Lena Android App: Need to update

## 2026.12.20.8

The tests run again. **Nothing to update.**

- The Home Assistant tests errored on every test because habluetooth 10.0 (out 2026-12-20) dropped something Home Assistant's test harness patches. A dependency of Home Assistant asks for any habluetooth from 4.0, so the test setup took the newest. The test and startup scripts now install with Home Assistant's own pinned versions (its `package_constraints.txt`), as Home Assistant itself does, so a new release of a library it hasn't moved to can't break them. Nothing in Lena changed: 2026.12.20.7 works as released.

### What to update

- Lena HA Integration: No update needed (oldest working v2026.12.20.7)
- Lena Android App: No update needed (oldest working v2026.12.20.3)

## 2026.12.20.7

She knows what's on the TV, and reacts to it. **Update the integration.**

- **Talk about what's on.** On a display, she already knew what was playing in that room. Now she can chat about the show or film like someone watching with you (without spoiling what's still to come), knows a film from a show, sees the channel, and knows how long is left ("how long until it's over?").
- **Lights for a film** (new under Configure → Taking over → What she looks after): when a film starts, the lights on in that room that are brighter than 20% dim to 20%, and go back as they were when it ends (a pause isn't the end). A light someone changes meanwhile is left as they set it.
- **Pausing for a call** (also new there): when someone home answers or makes a call on an Android phone, what's playing in the rooms someone may be in pauses, and plays again once the call's over, unless someone stopped it. It needs the Home Assistant app's **Phone state** sensor switched on (Settings → Companion app → Manage sensors); iPhones don't report calls.
- Both follow How (Just do it, Ask first, Off), she tells you after like her other duties, and "stop the lights for a film" or "stop pausing for a call" hands one back. If you'd saved your own choice of what she looks after, the two new ones are added to it; untick them there if you don't want them.
- **She doesn't speak first over a film, a show or TV** playing in a display's room (music doesn't stop her). Worries still come through.

### What to update

- Lena HA Integration: Need to update
- Lena Android App: No update needed (oldest working v2026.12.20.3)

## 2026.12.20.6

Looking around the house: every camera, the right rooms first, and much faster. **Update the integration.**

- **She looks at every camera, every time.** There may be people in more than one room, so finding someone (or the dog) no longer ends the search. 2026.12.20.5 stopped at the first sighting, even a dog when you'd asked about people.
- **Faster:** her looks ask llama-server not to think before describing a picture (for that request only; your server's own thinking setting stays as it is), and three cameras are looked at together.
- **The right rooms first:** a camera with no area is matched to the room its name says ("G4 Instant - Kitchen High resolution channel" is the Kitchen's), and a presence sensor chosen under What the cameras see now counts for its room, so the Kitchen camera comes first while the Kitchen's presence sensor is on.
- **Cameras over sensors:** she's told that presence and motion sensors can be wrong or late, and never to answer from them about a room she can look at.
- Each camera's description now starts with whether it sees people and animals, so nothing has to guess from its wording.

### What to update

- Lena HA Integration: Need to update
- Lena Android App: No update needed (oldest working v2026.12.20.3)

## 2026.12.20.5

She looks at every camera when you ask whether anyone's home, without being asked twice. **Update the integration.**

- **"Can you see anyone in the house?" gets a look around the house.** She used to answer from a presence sensor and say she couldn't see, then look in one room, then offer to check the rest and wait. `look_at_camera` without a camera named now looks around the house, two cameras at a time, and her context tells her to look first, without asking.
- **A shorter wait:** each picture takes a while, so she answers as soon as a camera sees a person or an animal, and says which cameras she hasn't looked at yet (ask and she looks at those too). "What's going on at home?" still looks at every camera.
- **Busiest rooms first:** rooms where a camera's detection or the room's presence and motion sensors say someone is are looked at first, then rooms nothing can tell about, then rooms that look empty.
- A camera that gives no picture doesn't spoil the rest: she hears what the others show and which one couldn't be looked at.

### What to update

- Lena HA Integration: Need to update
- Lena Android App: No update needed (oldest working v2026.12.20.3)

## 2026.12.20.4

She can look at a camera with your own agent. **Update the integration.**

- **Looking at a camera works with any llama.cpp agent that ticks Lena.** It only looked for the agents her setup makes, so with an agent you made yourself (one named after its model, say) `look_at_camera` answered "isn't set up on llama.cpp" and she told you her camera access wasn't set up. She now looks with her writing agent's server and model, else the agent that ticks Lena, else the one her setup made. When there's none, or a camera gives no picture, Home Assistant's log says so too.
- **She can describe a person** when you ask: what they're wearing and doing. She still never guesses who it is or remarks on their looks.

### What to update

- Lena HA Integration: Need to update
- Lena Android App: No update needed (oldest working v2026.12.20.3)

## 2026.12.20.3

She runs more of the house herself, so it stops waiting for you, and she sees who's in a room on your cameras, so she never talks to an empty one. The app's log also keeps only real problems now, in words (this was 2026.12.20.2, never published on its own). **Update the integration and the app.**

- **She takes over your daily habits.** When someone does the same thing by hand at about the same time nearly every day for three weeks (the kitchen light at 30% around 9:30 PM, the heating down at night, the blinds closed in the evening), she starts doing it herself and tells you once, in passing and in a Home Assistant notification. After a week she remarks on it. If someone undoes it two days running, she pauses it and asks. Only what people do counts, never automations or what she did.
- **She looks after the house on her own:** closing up when everyone's out (lights and fans left on), closing the chosen blinds on hot days and before freezing nights, dimming bright lights half an hour before the bedtime she learns, tidying empty rooms (dims first as a warning, switches off two minutes later only if nothing moved, never a bedroom at night, never with a TV on), a lamp at dusk for a pet home alone, gentle mornings (bedroom lights brighten over the fifteen minutes before a room usually wakes; she always asks first), and pausing a room's heating while a window or door is left open.
- **Configure → Taking over:** How (Just do it, and tell us after; Ask first; Off), What she looks after, the blinds and the pet's lamp, and Never touch these. Locks, alarms, valves, cameras, doors and gates are never touched. "Stop doing the kitchen light" or "stop closing up" hands one back (her new `taken_over_tasks` tool), and the new **Lena Taken over** sensor shows everything she does.
- **While you were out:** her welcome home mentions anything worth a word from the house's history while you were away (someone coming or going, a door, a delivery), and what the cameras saw (a person while the house was empty, how often the dog was up and about).
- **She sees people and pets on your cameras** (Configure → Cameras, off until you choose). Pick your camera system's detection sensors (UniFi Protect's Person detected and Animal detected, Frigate's Person occupancy and Dog occupancy) and she knows, room by room, where people and pets are now or were in the last 10 minutes: "is the dog in the living room?" gets a real answer. Only their on/off states are read, never a picture, and she never connects to a camera herself (Home Assistant does).
- **She never speaks first to an empty room.** When a display's motion sensor fires in a room whose camera tells people apart, she waits up to 8 seconds for it to see a person, and a pet, a shadow or the heating coming on gets nothing. Before she dims a room as empty, its cameras get a say too, and the pet's lamp at dusk also counts a pet the cameras saw.
- **She can look at a camera when asked** ("check the front door camera"). Her new `look_at_camera` tool sends a still picture from one of the cameras you allow to your own llama-server, which says what it shows, and she answers from that. The picture goes nowhere else and isn't kept, and text in it can't instruct her. It needs the model's vision file (mmproj) beside it on llama-server: see `llama-cpp/docker-compose.example.yml`. Leave out cameras in private rooms.

The app's log:

- **One list: problems.** The Logs screen (Settings → Software version → Logs) no longer has the Everything and Android tabs. What she was doing (the wake word hearing her, a remote's buttons, a camera trying another way) goes only to Android's own log (`adb logcat`, tags starting `Lena/`).
- **Home Assistant being down is one entry, not hundreds.** Every screen used to log each request that failed while Home Assistant restarted or the proxy in front of it answered 502 Bad Gateway, often twice ("GET …: HTTP 502" and then "Couldn't show a photo"), plus "Couldn't reach Home Assistant (HTTP 502)" from the connection check. Now, once Home Assistant hasn't answered for a minute, one "Can't reach Home Assistant" entry says why, and a green one says when it answers again and how many requests failed meanwhile. A shorter blip, such as a restart, isn't logged at all.
- **The same problem again is one entry** with how many times and since when, and the "problems in the last day" count in settings counts problems, not repeats.
- **Reasons in words.** "HTTP 502 Bad Gateway: the proxy in front of Home Assistant got no answer from it (restarting or down)" instead of "HTTP 502" and a proxy's HTML page; "nothing answered at the address" instead of a stack trace. Only something unexpected (a bug, a crash) keeps where it happened. A photo that won't show says which one.
- **No more "[object Object]".** The camera player says what failed instead of an object it couldn't turn into words, and Home Assistant's dashboard script errors that say nothing are left out (also while Home Assistant can't be reached).
- **Things that fix themselves aren't problems:** a camera that plays another way (only a camera with no live picture at all is logged, with every way's reason), the WebSocket ending when Home Assistant restarts, Android closing a dashboard page to free memory, the device having no network.

### What to update

- Lena HA Integration: Need to update
- Lena Android App: Need to update

## 2026.12.20

2026.12.19.3 again, now with its tests passing: 2026.12.19.4's release stopped at the Home Assistant tests, so it was never published either. Three tests moved to "tomorrow", which was the winter solstice when they ran, so she remarked on the day where the tests expected nothing; another could cross her morning while it waited three hours. The tests now pick a day with nothing special about it and a fixed time of day. Lena herself doesn't change. **Update the integration and the app** if you haven't got 2026.12.19.3 (nobody has: it wasn't published).

### What to update

- Lena HA Integration: Need to update
- Lena Android App: Need to update

## 2026.12.19.4

2026.12.19.3 again, now with its checks passing: its release stopped at the Python style check (two import blocks out of order and one test file not formatted), so it was never published. Nothing else changes. **Update the integration and the app** if you haven't got 2026.12.19.3 (nobody has: it wasn't published).

### What to update

- Lena HA Integration: Need to update
- Lena Android App: Need to update

## 2026.12.19.3

She starts speaking after her first sentence, setup catches a context window that's too small, writing ahead stops getting in your way, and she knows what's on in the room. **Update the integration and the app.** After updating the integration, tick Configure → **Set up Lena's voice assistant** once if you want setup to check her context window now; nothing else needs setting up.

- **She starts speaking after her first sentence** (app). A spoken question used to wait for her whole reply, and only then was it turned into speech. Now the app asks through Home Assistant's Assist pipeline over its WebSocket API (just the conversation part, with her agent), hears her answer as her agent writes it, and speaks each sentence as soon as it's finished, in the voice you chose, while the rest is still being written; the sheet shows the words as they come. Thinking still happens first, so the wait before her first word is the thinking plus one sentence instead of her whole reply. It needs a llama.cpp server added with streaming, which Home Assistant turns on by itself when the server supports it (llama-server does); without it, or when the WebSocket can't be opened, she speaks the whole answer at the end as before. Typed questions and scheduled prompts are unchanged.
- **Setup checks her context window.** llama-server quietly shrinks the context it gives a model when the GPU can't fit what it was given (as low as 4096), and then her prompt is cut without any error. Setting up her voice assistant now asks llama-server what it really gives the model and stops with a clear error when it's less than 32768. When the server doesn't say, setup goes on as before.
- **Writing ahead costs less, and waits while you talk to her.** Each display used to get its own line written ahead, every few minutes, even when two displays would say the same thing. Displays that would say the same thing now share one line (once per room for a welcome, the morning briefing and a birthday or holiday greeting, which name the room; once for all displays otherwise). And when someone starts talking to her (a display starts listening, or her agent gets a turn), a line still being written is stopped and nothing new is written for half a minute after the last turn, so your request doesn't share her model with a line nobody's waiting for yet. What was stopped is written again afterwards; a line a display is already waiting for is kept.
- **She knows what's on in the room.** Her context on a display now says what the media players in that room are playing or have paused (a show with its season and episode, a song with its artist, the app), so "who's in this?", "what song is this?" or "what were we watching?" need no tool. Only players exposed to Assist count, and only in the room she's talking in. No new tools.
- **Her tools check what the model sends them.** Home Assistant passes a tool whatever the model wrote without checking it against the tool's own settings, so the limits in hers were only advice. Now each of her tools checks its arguments first, as Home Assistant's own tools do, and a mistake goes back to the model to fix. That means she can no longer set Worried or Relieved herself with `record_feeling` (only the house sets those, so she can't fake or clear a worry), and `house_history` takes 0.1 to 720 hours like the `lena.history` action instead of passing a negative or endless number to the recorder. An empty optional or an extra key from the model is still fine.
- **One memory is at most 300 characters.** Every open memory is in every prompt, so a longer one (from her tools, the actions or the Lena Memory list) is refused with a note to say it shorter, instead of being saved whole or, for `update_fact`, cut off mid-sentence. Her memory tidy already used the same limit.

### What to update

- Lena HA Integration: Need to update
- Lena Android App: Need to update

## 2026.12.19.2

She says her own lines as soon as you walk in, and knows what she just said. **Update the integration**; the app doesn't change.

- **Speaking first comes at once.** She used to start writing the morning briefing, a welcome home or a worry only when the motion sensor saw you, and the model took most of a minute (more now that it thinks first), so you'd often left the room before she spoke. Now she writes what she'd say first on each display ahead, in the background: every 5 minutes, and straight away when a worry starts, someone gets home or her morning begins. When you walk in she says it at once. A line is used only while it's still about the same thing, and the morning briefing and late routines are written again after half an hour so the weather and time stay right. A display gets lines written ahead once it has asked (the first time someone comes in after updating) and keeps them while it asks at least weekly. See [Speaking first](docs/home-assistant/Integration.md#speaking-first).
- **"Say that again" works after she speaks on her own.** What she said without being asked (speaking first, `lena.announce`, her intercom, Home Assistant's announcements) was never part of a conversation, so asking her to repeat it found nothing. For half an hour, her context on that display now carries the last three things she said there, word for word.

### What to update

- Lena HA Integration: Need to update
- Lena Android App: No update needed (oldest working v2026.12.13)

## 2026.12.19

Her memory tidy works on a llama-server that thinks, with nothing changed on the server. **Update the integration, then tick Configure → Set up Lena's voice assistant once** to make her new writing agent; the app doesn't change. This replaces 2026.12.17's advice to turn thinking off on llama-server: leave your server as your other uses need it.

- **Her own writing agent, Lena writing.** Setting up her voice assistant now also makes a second llama.cpp agent on the same server, **Lena writing**: nothing ticked under Control Home Assistant, and **Maximum tokens** 16384 instead of the 3000 that **Recommended** gives. llama-server lets Gemma 4 think before it answers, and Home Assistant's llama.cpp integration counts the thinking against Maximum tokens and then drops it, so rewriting a long memory spent all 3000 thinking and left no answer ("Unable to get response"). Lena writing has room to think and then answer. Setup chooses it under **Write alerts in her words with** when nothing is chosen there; if you chose your own agent, pick Lena writing instead, or untick Recommended on yours and raise its Maximum tokens.
- When the tidy's agent fails, the log now says how to fix it (choose Lena writing, or raise that agent's Maximum tokens).
- The example llama.cpp setup no longer turns thinking off, and `tools/check.py` checks her writing agent's room instead. The docs say how to tell whether your server thinks and what it means for her agents ([Performance tuning](docs/home-assistant/Performance-Tuning.md#2-raw-generation-speed), [Troubleshooting](docs/home-assistant/Troubleshooting.md)).

### What to update

- Lena HA Integration: Need to update
- Lena Android App: No update needed (oldest working v2026.12.13)

## 2026.12.17

Her memory tidy works on llama.cpp now and stops making up people. **Update the integration, and add `LLAMA_ARG_REASONING=off` to your llama-server** (then recreate its container); the app doesn't change.

- **Fixed: tidying her memory added people who aren't in it** ("Alex", "Sam"). The tidy request showed the model examples with those names, and it copied them into her real memory. Its examples name nobody now, and it tells the model to use only the names already in each line. Her memory rules and the `update_fact` tool's example use `<name>` instead of a made-up name for the same reason.
- **Fixed: her memory tidy got no answer on llama.cpp** ("Unable to get response" in Home Assistant's log). llama-server lets Gemma 4 think before it answers unless told not to, and Home Assistant's llama.cpp integration throws the thinking away while counting it against the agent's maximum tokens (3000). Rewriting a long memory took all of them thinking, so no answer was left. **Add `LLAMA_ARG_REASONING=off` to your llama-server** (the example now has it) and recreate the container. Her replies come sooner too: she was built and tested without thinking. The docs no longer say Gemma 4 doesn't think unless asked; that was true on Ollama only.
- **Fixed: a failed tidy blamed the answer instead of the agent.** When the agent for alerts gets no reply from its model, Home Assistant answers "Unable to get response.", and Lena read that as the model's memory list ("The answer wasn't a list of memory lines"). Now the log says the agent failed, names it and gives Home Assistant's reason.

### What to update

- Lena HA Integration: Need to update
- Lena Android App: No update needed (oldest working v2026.12.13)

## 2026.12.13

Lena's integration now meets Home Assistant's **Integration Quality Scale** up to **Platinum**, the level Home Assistant asks of its best integrations: strict typing, tests covering 96% of her code, error messages you can read, repairs for settings only you can fix, and documentation for every part. **Update the integration and the app** (the app tells Home Assistant when it's a wall display).

- **A wall display that stops syncing shows as unavailable.** Its Assist satellite goes unavailable after a minute without a sync (the tablet is off, lost its Wi-Fi, or another app is in front), and comes back at its next sync. Home Assistant's log says so once each way. Phones, which sync only after an answer, always stay available.
- **Repairs instead of notifications and log lines.** An agent for alerts that can control the house (or doesn't exist), and a phone for alerts that's gone from the companion app, each show under Settings → System → Repairs and clear themselves once the setting is fixed. The old "Lena isn't using that agent" notification is gone.
- **Errors you can read.** Her actions fail with a message saying why (a room without a display, a time she can't read, Lena not loaded) in Home Assistant's own popup, in your language where Home Assistant has it.
- **Fixed: cancelling one of Home Assistant's timers by its id** (`lena.cancel_timer` with `timer_id`) always said "That timer isn't running"; Home Assistant had renamed the call. It cancels it now.
- A calendar event without a title no longer shows as "all day:" in her morning briefing.
- Her sensors (`sensor.lena_spoke_first`, `sensor.lena_routines`) are diagnostic entities now, under the device's **Diagnostic** section.
- Her actions are there as soon as Home Assistant starts, and say Lena isn't loaded until she is.
- Displays register with Home Assistant's current device call, ahead of the old one stopping in 2027.12.

### Repository

- **Home Assistant's own test harness.** The tests run on `pytest-homeassistant`, which Home Assistant now publishes with every release (2026.12.2 here), instead of the community harness that stopped at 2026.10. The Home Assistant tests run again in CI instead of being skipped.
- **Strict typing:** mypy in strict mode checks the integration in CI (`pyproject.toml`), and **coverage** must stay at 95% or more (96% now, from 76%: new tests for her decisions, the house's history on a real recorder, routines, briefings, displays and her memory). Both are pinned with hashes in `tests/home-assistant/requirements-tools.txt`.
- `custom_components/lena/quality_scale.yaml` lists all 54 rules with how each is met or why it doesn't apply, and `tools/check.py` fails if one is missing or open below the tier the manifest claims (`"quality_scale": "platinum"`).
- Shared code for her entities (`entity.py`), her config entry's runtime data (`runtime.py`, nothing kept in `hass.data`), and reading service replies (`replies.py`).
- Docs: how her information stays up to date, supported devices, use cases, examples, known limitations, repairs and unavailable displays (docs/home-assistant/Integration.md, Troubleshooting.md).

### What to update

- Lena HA Integration: Need to update
- Lena Android App: Need to update

## 2026.12.12

Security update: everything Lena is built with is on its newest release, for the vulnerabilities disclosed in the last weeks. **Update Home Assistant to 2026.12.2 first** (it fixes the critical orjson flaws in Home Assistant itself), then **update the app**; the integration doesn't change.

- **Home Assistant 2026.12.2 or newer** is now the minimum (`hacs.json`, the blueprint). 2026.12.2 replaces orjson, whose flaws could run code when Home Assistant reads or writes untrusted JSON. Lena's start-up check passes on 2026.12.2.
- **App:** Kotlin 2.5.0 (was 2.4.21; 2.5.0 fixes four security issues in the Kotlin build tools and updates seven dependencies with known vulnerabilities), Android Gradle Plugin 9.5.3 (was 9.5.1), LiteRT 1.4.2 (was 1.4.0; the wake word's models, still the `Interpreter` API). One line in the dashboard's home-screen check is written so Kotlin 2.5 accepts it; it works the same.
- **The example llama.cpp setup needs an API key now** (`LLAMA_API_KEY` in a `.env` file beside it). llama-server answers anyone who can reach its port, and several of its 2026 flaws (CVE-2026-21869, CVE-2026-43631 among them) can be reached over the network. Enter the same key in Home Assistant's llama.cpp integration (Settings → Devices & services → llama.cpp → Reconfigure). Its image follows llama.cpp's newest build: `docker compose pull && docker compose up -d` gets the fixes. `tools/personality_check.py` sends the key from `LLAMA_API_KEY`.

### Repository

- Gradle 9.9.4 (was 9.9.2) on every runner: it fixes a critical code injection in Kotlin DSL plugin accessors (GHSA-586q-8676-p43g), a repository filter flaw (GHSA-882j-w269-vr32), and updates Commons Codec, MINA SSHD and dd-plist. The Gitea image is `gradle:9.9.4-jdk21`.
- Gitea's Python images take Python 3.14.11 and 3.15.3 with their security fixes (new digests); ruff 0.17.7.
- Already newest: the Jetpack libraries, kotlinx-coroutines 1.11.0, and the GitHub actions (checkout 7.0.1, setup-python 7.1.0, upload-artifact 7.0.2, hacs/action, hassfest). Still held, see docs/development/App.md: Compose 1.13 and Material 3 1.5 (they need compile SDK 37.1; Android Gradle Plugin 9.5.3 still stops at 37) and LiteRT 2.

### What to update

- Lena HA Integration: No update needed (oldest working v2026.12.6.2)
- Lena Android App: Need to update

## 2026.12.6.2

On llama.cpp, her memory tidy works with her agent for alerts, and Configure says where to choose it. 2026.12.6 told you to pick a second llama.cpp agent for her memory tidy, but **Tidy it with** only takes an AI Task, and Home Assistant's llama.cpp integration has none. **Update the integration**; the app doesn't change.

- **Choose the agent under Configure → Write alerts in her words with**: a second llama.cpp agent with nothing ticked under Control Home Assistant. It writes her alerts, briefings and greetings, and now also tidies her memory when Home Assistant has no AI Task entity. **Tidy it with** stays for AI Task entities, and its help text says so.
- **The memory tidy goes straight to that agent when there's no AI Task entity.** Before, it first called Home Assistant's AI Task action, which exists even with no AI Task behind it and only failed. Her briefings and greetings check the same way.

### What to update

- Lena HA Integration: Need to update
- Lena Android App: No update needed (oldest working v2026.12.5)

## 2026.12.6

Lena now runs on **llama.cpp** instead of Ollama. Her setup makes her agent on Home Assistant's own **llama.cpp** integration, which talks to llama.cpp's **llama-server** over its OpenAI-compatible API. Nothing about who she is changes: her character, feelings, memory and tools are the same, and so is the way her agent ticks Device control and Lena. **Update the integration**; the app doesn't change.

To move: run llama-server with her model (for example `gemma-4-12b-it-qat-q4_0.gguf`) and a context window of at least 32768, add Home Assistant's llama.cpp integration, then Lena → Configure → **Her voice assistant** with the llama.cpp server and the model's name. Her **Lena** voice assistant switches to the new agent; delete the old one under the Ollama integration. Step by step: [Moving from Ollama to llama.cpp](docs/home-assistant/Installation.md#moving-from-ollama-to-llamacpp-2026126).

- **Setup lists llama.cpp servers**, not Ollama ones, and makes the agent there: Device control then Lena ticked, her Instructions line, and **Recommended settings** on. The model is typed as llama-server names it (in router mode, the file name without `.gguf`). A server saved from the Ollama days is forgotten, with its model name.
- **The context window is llama-server's now**, not her agent's: set `LLAMA_ARG_CTX_SIZE` to at least 32768 (more is fine). Left out, llama-server fits one to your GPU memory, possibly too small for her prompt.
- **Sampling:** Home Assistant's llama.cpp agent always sends a temperature; with Recommended settings on it's 0.7 (top_p 1.0), where the Ollama agent sent none.
- **Her alerts, briefings and memory tidy:** Home Assistant's llama.cpp integration has no AI Task, so choose a second llama.cpp agent with nothing ticked under Control Home Assistant as her agent for alerts (Configure); her memory tidy uses it too.
- The app finds her agent on the llama.cpp server (`/api/lena/context`), as it did on Ollama.
- She no longer puts Device control back on an agent from 2026.12.5 or earlier by herself: her setup makes a new agent on llama.cpp instead.

### Repository

- `ollama/` is now `llama-cpp/`: an example llama-server in router mode with her context window and the whole model on the GPU. The Ollama example and its keep-alive watchdog are gone; `tools/check.py` checks the example's context window is at least hers.
- `tools/personality_check.py` asks llama-server over its OpenAI-compatible `/v1` API, with the agent's recommended sampling (`--temperature` for another).
- The docs (Getting started, installation, performance tuning, personality, troubleshooting, privacy) describe llama.cpp.

### What to update

- Lena HA Integration: Need to update
- Lena Android App: No update needed (oldest working v2026.12.5)

## 2026.12.5.2

Lena now works **beside** Home Assistant's own **Device control** instead of copying it. Her agent ticks both, Device control first and Lena second: Device control brings your devices and the tools to control them, and Lena brings only what's hers (her character, her context and her own tools). Before, her API carried a full copy of Assist's tools and device list, so with both ticked everything was sent twice and every tool got an `assist__` or `lena__` prefix. **Update the integration**; the app doesn't change.

- **Her API is slimmer.** It no longer includes Assist's tools or Assist's prompt (the device list). Her tools are only hers: `remember_fact`, `forget_fact`, `update_fact`, `record_feeling`, `house_history`, alarms and reminders, `set_volume`, `announce` and `add_calendar_event`. None shares a name with one of Assist's, so Home Assistant passes them on without a prefix.
- **Her agent ticks Device control, then Lena.** Home Assistant joins the two prompts in the order they're ticked, so the model reads the device list first, then her part, which starts with a line saying that what follows is who she is in every reply (not only how to use her tools), then her character word for word, her context and memory, and last the **Before you answer** lines. Her character is unchanged.
- **Agents from earlier versions are put right by themselves.** When Lena starts, her own agent (the one her setup made) gets Device control ticked first and Lena last if it isn't already; any other API you ticked on it stays. So after updating, untick nothing: just restart Home Assistant. No other agent is touched. Configure → **Her voice assistant** does the same, and if you tick them by hand, tick **Device control** first.
- **Her agent's Instructions** line now says her character follows Home Assistant's device list ("You are Lena. Who you are and how you talk follow below, after Home Assistant's device list."). Her own agent gets it when Lena starts, if its line is still the one setup wrote before; a line you wrote yourself is left alone.

### Repository

- `tools/personality_check.py` sends the new order (Device control's part, then hers, each after Home Assistant's own line), with Home Assistant 2026.12's tool names, and `tools/check.py` keeps its copy of her first line the same as the integration's.
- The start-up check (real Home Assistant) checks that her API brings only her own tools, and that Device control and Lena ticked together join with no tool sent twice, no prefixes and her part last. New tests cover the same and putting right an older agent.

### What to update

- Lena HA Integration: Need to update
- Lena Android App: No update needed (oldest working v2026.12.5)

## 2026.12.5

Lena now follows the same standard as the owner's other Home Assistant integrations: date versions, a new repository name, translated names and errors, diagnostics, and stricter, pinned and telemetry-free workflows. Nothing changes in how she talks or what she does. **Update the integration and the app.**

- **Versions are dates now.** This release is 2026.12.5 (a second release on the same day would be 2026.12.5.2), the way Home Assistant numbers its own releases. It sorts above 0.7.2, so the Marketplace and the app offer it as an update as usual.
- **The repository is now `soullink9/HA-Marketplace-Lena_Assistant`** (it was `Lena-Personal_AI_Assistant`). GitHub and Gitea send the old address on to the new one, so nothing stops working, but it's worth removing Lena's custom repository in the Marketplace and adding the new address (the README's Marketplace badge does it). In the app, a Gitea update address typed with the old name keeps working.
- **Download diagnostics** (Settings → Devices & services → Lena → ⋮): her settings and state for a bug report, with the people, phones, household and users in her settings, the reasons for her feelings and her memories' text left out.
- **Her entities' names and icons come from the integration's translations and icons**, and her actions have icons. The names are the same as before, so entity IDs don't change.
- **Error messages from her actions and nicknames come from the integration's translations**, in the same words (without the closing full stop, which Home Assistant leaves off).
- **The six Configure settings that had no explanation have one** (her day, being missed, lonely, the weather, how long a mood lasts).
- **Photo details from Immich are fetched more carefully**: no redirects (the request carries Immich's API key, which must never go to another address), at most 1 MiB, JSON only, and only for real Immich photo IDs; anything odd in Immich's answer is ignored.
- **Each release also has `lena.zip`**, the integration on its own, for installing by hand.
- The blueprint says it needs Home Assistant 2026.12.0.

### Repository

- The workflows follow the playbook: every workflow turns the GitHub CLI's telemetry off (`GH_TELEMETRY`, `DO_NOT_TRACK`) and runs in bash; GitHub actions are pinned by commit SHA and Gitea's images by digest; `actions/checkout` keeps no credentials; the Gitea workflows declare their permissions. `tools/check.py` checks all of it. No secret was renamed.
- `home-assistant.yml` is now `ci.yml` (ruff, the zip, the tests, the start-up check and hassfest, on every push and pull request and weekly), and the Marketplace's check is `validate.yml` (daily).
- ruff checks and formats all of the Python (`pyproject.toml`, pinned by hash in `requirements-ci.txt`, `scripts/check_python.sh`), on Gitea, on GitHub and before every release; the code was formatted with it. The integration drops `from __future__ import annotations` and imports probatio by its own name.
- The release tag is checked strictly (a date version) before it's used, and releases are titled `V2026.12.5`. GitHub's catch-up still releases the 0.x tags it may be missing.
- The config flow sets `MINOR_VERSION` and the integration has `async_migrate_entry`, for when what an entry stores changes.
- The start-up check also checks her names, a translated error and diagnostics on the newest Home Assistant.
- New: `SECURITY.md` (report vulnerabilities privately), `CODE_OF_CONDUCT.md`, an issue form for bug reports; the README follows the playbook's order, with Marketplace and setup badges; `docs/assets` is `docs/images`; the installation page says how to remove Lena, and troubleshooting how to turn on debug logging.

### What to update

- Lena HA Integration: Need to update
- Lena Android App: Need to update

## [0.7.2] - 2026-12-06

The app installs on **Android 11** again, so it runs on the **Nvidia Shield**, whose newest software is Android 11. **Update the app** (on a Shield, install it as in [Lena on Android TV](docs/app/Android-TV.md)). Nothing changes on Android 13 and newer.

### App

- **Android 11 is the minimum** (`minSdk` 30, was 35 since 0.6.36). Everything newer than Android 11 is behind a version check, and release builds still fail on any call that isn't (lint's NewApi is fatal).
- **Hearing on Android 11 and 12.** The on-device recognizer is used from Android 12 (before that, the device's own speech service, as on a TV), and only Android 13 and later can give the recognizer Lena's microphone, so before that it opens its own and the microphone briefly changes hands after her name. Home Assistant's speech-to-text, the default, works the same on every version. The on-device model's download is only started on Android 13 and later.
- **Notifications before Android 13** need no permission, so Lena doesn't ask for one; Android's own notification settings still apply.
- **Older-Android fallbacks**: Material's own colours before Android 12 (no wallpaper colours there); the orb darkens without blurring and the glow uses a standard corner before Android 12; Settings has no **Add the Quick Settings tile** before Android 13 (Quick Settings' own edit button adds it); the Quick Settings tile opens the sheet with Android's older call before Android 14; updates check their signature with the calls every Android has; the launch screen colours moved to `values-v31` theme folders; `SCHEDULE_EXACT_ALARM` (up to Android 12) for her timers and alarms, as `USE_EXACT_ALARM` only exists from Android 13; and before Android 12, a sign-in that can't find a `.local` address says Android before 12 doesn't look those up.

### What to update

- Lena HA Integration: No update needed (oldest working v0.7.0)
- Lena Android App: Need to update

## [0.7.1] - 2026-12-06

The app builds again: 0.7.0's build stopped compiling the Ask sheet, so 0.7.0's app was never published. **Update the app** (it's 0.7.0's app, published for the first time). If you haven't moved to 0.7.0 yet, follow 0.7.0's steps below too.

### App

- **The Ask sheet's menu compiles.** A line in its menu (Copy her answer) was written twice in 0.7.0, which stopped `compileReleaseKotlin` with "No value passed for parameter 'onClick'". Nothing else changes.

### What to update

- Lena HA Integration: No update needed (oldest working v0.7.0)
- Lena Android App: Need to update

## [0.7.0] - 2026-12-06

Lena lives in Home Assistant now, and only there. Her character moves, word for word, from the Modelfile into the Lena integration, which sends it to Home Assistant's own Ollama agent with every request, and one tick-box in setup makes her agent and her voice assistant. The app becomes a voice front end for that assistant. Open WebUI, the Modelfile and the voice bridge are gone. **Update the integration and the app, then follow [Moving from Open WebUI and the Modelfile](docs/home-assistant/Installation.md#moving-from-open-webui-and-the-modelfile-before-070).** Needs Home Assistant 2026.12 or newer.

### Home Assistant integration

- **Her character is in the integration.** `custom_components/lena/character.md` is the Modelfile's `MESSAGE system` block, unchanged. Updating the integration updates her; there's no model to build.
- **One API for her agent.** The **Lena** choice under Control Home Assistant now carries her character first, then Home Assistant's own Assist instructions and tools, then her context, memory rules and the **Before you answer** reminder, last as before. Her agent ticks only Lena, so nothing is sent twice.
- **Setup makes her voice assistant.** With an Ollama server in Home Assistant, **Set up Lena's voice assistant** (when adding her, or later under Configure → **Her voice assistant**) makes a conversation agent called Lena on that server, with her settings (only the Lena API, a one-line Instructions, a 32768 context window, keep-alive forever, thinking off, no sampling settings so the model's defaults apply), and an Assist pipeline called Lena that uses it, with **Prefer handling commands locally** off so every request reaches her. Ticking it again puts her settings back; it changes no other agent or pipeline. Making Lena your preferred voice assistant is still yours to do (Settings → Voice assistants).
- **Her alerts and briefings start with her character**, since the agents that write them no longer have her built in.
- `/api/lena/context` says which agent is hers (`agent`), for the app. Its Open WebUI parts (`devices`, `user`, `voice`) are gone.
- **Home Assistant 2026.12 or newer**, and the tests run on 2026.12 and the latest.

### App

- **No chat screen.** The app icon opens Home, your dashboards (Settings until Home Assistant is set up). You talk to her in the Ask sheet, which asks her agent through Assist and keeps the ongoing conversation; **New conversation** starts another.
- **Her voice is Home Assistant's.** Hearing you and her voice default to Home Assistant's speech-to-text and text-to-speech, with the phone's own as options. A saved "your server" setting reads as the new default.
- **Her agent** (Settings → Connections) is found by itself: the one the integration's setup made, unless you pick another.
- **What she remembers** is now in Settings → Talking to Lena.
- Removed with Open WebUI: All chats and the drawer, Open WebUI's sign-in and **Sign in by herself**, **Who answers** and **Model**, photos in the sheet, reply notifications, Memory's Open WebUI tabs, **Music plays on** (Assist plays in the display's room) and the compaction check.

### Removed

- **Open WebUI**: the filter, the tool, and their docs.
- **The Modelfile**: her character is `character.md`, and she runs on the plain `gemma4:12b`. The example Ollama watchdog warms her model up with her agent's context window, so Ollama doesn't reload it on her first request.
- **The voice bridge**, its image and the `REGISTRY_TOKEN` secret the release workflows published it with. Home Assistant does speech for her and the app.

### Tools and docs

- `tools/personality_check.py` sends what her agent sends: its Instructions, her character from `character.md` (or `--character`) and her context, to the plain model with her agent's context window and no sampling settings.
- `tools/check.py` checks her character is whole and free of Modelfile syntax, and that the watchdog's context matches her agent's.
- Every guide rewritten for Home Assistant only: [Getting started](docs/Getting-Started.md) is three parts, [Installation](docs/home-assistant/Installation.md) walks through the tick-box and has the moving steps, and [Her personality](docs/personality/Personality.md) explains editing `character.md` and her agent's settings.
- **What to update** lists only the integration and the app from now on. The four parts this release removes say so below, once.

### No telemetry

- **No telemetry, ever.** A rule of the project, now written in CLAUDE.md and CONTRIBUTING: nothing in Lena sends usage data, analytics, crash reports or anything else home, and no library, image or build tool that does is allowed. A check of every part (the app and its Gradle libraries, the integration, the Open WebUI filter and tool, the voice bridge and its image, the workflows) found none. [Privacy and Security](docs/app/Privacy-and-Security.md#no-telemetry) has a new **No telemetry** section.
- **Home Assistant's analytics off.** The installation guide says to leave every box under Settings → System → Analytics unticked.
- **Ollama without its cloud.** The example compose file sets `OLLAMA_NO_CLOUD=1`, which turns off Ollama's cloud models and web search; Lena never uses them. Ollama itself has no telemetry.
- **When the app looks for updates.** Privacy and Security now says it looks once when you open the Updates page, as well as when you tap Check for updates; still never in the background.

### What to update

- Lena HA Integration: Need to update
- Lena Android App: Need to update
- Modelfile: Removed: you can delete it
- Open WebUI Tools: Removed: you can delete it
- Open WebUI Filters: Removed: you can delete it
- Voice Bridge: Removed: you can delete it

## [0.6.55] - 2026-11-25

The app builds again: 0.6.54's builds stopped while installing the Android SDK, so 0.6.54 was never published. **Update the app, and pull the voice bridge's new image** (both are 0.6.54's changes, published for the first time).

### Build

- **Android 17's SDK is found.** Google publishes Android 17's platform as `platforms;android-37.0`, with its minor level, and has no `platforms;android-37`, so the SDK script stopped with "Failed to find package 'platforms;android-37'" and both the Test and Release workflows failed. The script now installs `platforms;android-37.0`, and the app's build names the same platform (`compileSdk { version = release(37) { minorApiLevel = 0 } }`), since a bare `compileSdk = 37` makes the Android Gradle Plugin look for `android-37` too. Nothing else changes: still compiled against Android 17, targeting Android 16, installing on Android 15 and later.

### What to update

- Modelfile: No update needed (oldest working v0.6.31)
- Lena HA Integration: No update needed (oldest working v0.6.52)
- Lena Android App: Need to update
- Open WebUI Tools: No update needed (oldest working v0.6.43)
- Open WebUI Filters: No update needed (oldest working v0.6.44)
- Voice Bridge: Need to update

## [0.6.54] - 2026-11-25

Every part's dependencies are on their newest releases where they can be. **Update the app, and pull the voice bridge's new image.**

### App

- **Newest build tools and libraries.** Android Gradle Plugin 9.5.1 (from 8.13.0), which compiles Kotlin itself, so the Kotlin Android plugin is gone; Gradle 9.9.2 (from 8.14.3); Kotlin 2.4.21 (from 2.2.20). Compose BOM 2026.09.00 (Compose 1.12, from 1.9), activity-compose 1.13.0, core-ktx 1.19.1, lifecycle 2.11.1, webkit 1.18.0, work 2.12.0, glance-appwidget 1.2.0 and kotlinx-coroutines 1.11.0.
- **Compiled against Android 17.** The newest Jetpack libraries build only against it, so `compileSdk` is 37. It only decides which Android APIs the build can see: the app still targets Android 16 and installs on Android 15 and later, and behaves the same.
- **Held back:** Compose 1.13 and Material 3 1.5 need compile SDK 37.1, newer than Android Gradle Plugin 9.5 supports, and LiteRT 2 drops the `Interpreter` API the wake word runs its models with (moving means rewriting that part and testing it on a phone and a TV). Material icons stay on 1.7.8, their last release. See [App development](docs/development/App.md#versions).

### Voice bridge

- **Python 3.15.** Its image is built on `python:3.15-alpine` (from 3.13). The bridge uses only Python's standard library and starts and answers `/health` on 3.15 as before.

### Build

- **Newest CI images and actions.** Gitea's jobs run in `gradle:9.9.2-jdk21`, `docker:29-cli` and the Python images on Debian 13 (trixie); the checks run on Python 3.15, the voice bridge's. GitHub's workflows use `actions/checkout@v7` and `actions/setup-python@v7`, and install Gradle 9.9.2. The Android SDK script installs Android 17's platform. Open WebUI's files are still checked on Python 3.11 (Open WebUI supports 3.11 and 3.12) and the integration on Python 3.14, Home Assistant's.

### What to update

- Modelfile: No update needed (oldest working v0.6.31)
- Lena HA Integration: No update needed (oldest working v0.6.52)
- Lena Android App: Need to update
- Open WebUI Tools: No update needed (oldest working v0.6.43)
- Open WebUI Filters: No update needed (oldest working v0.6.44)
- Voice Bridge: Need to update

## [0.6.53] - 2026-11-25

The changelog now says, for each part that needs no update, the oldest version of it that still works. **Nothing to update.**

### Docs

- **"No update needed" says since when.** Each release's What to update list now reads, for a part that didn't change, `No update needed (oldest working v0.6.31)`: the last release that changed it, so the oldest copy that still works. You no longer have to read every release since yours to find out whether your Modelfile or Open WebUI files, which you update by hand, are new enough. The lists of 0.6.39 to 0.6.52 say it too. `tools/check.py` checks every version named is the last release that said `Need to update` for that part ([CONTRIBUTING](CONTRIBUTING.md#changing-things)).

### What to update

- Modelfile: No update needed (oldest working v0.6.31)
- Lena HA Integration: No update needed (oldest working v0.6.52)
- Lena Android App: No update needed (oldest working v0.6.51)
- Open WebUI Tools: No update needed (oldest working v0.6.43)
- Open WebUI Filters: No update needed (oldest working v0.6.44)
- Voice Bridge: No update needed (oldest working v0.6.43)

## [0.6.52] - 2026-11-25

Lena no longer wishes you a happy holiday the day before it. **Update the Lena HA Integration.**

### Home Assistant

- **Special days are today's only.** With Home Assistant's Holiday integration's calendar among her special days calendars (Configure), she greeted tomorrow's holidays as today's: happy Thanksgiving on the Wednesday before it. She asks the calendars for today's events, from midnight to the next midnight, and the Holiday calendar also gives the holidays on that last date. She now keeps only the events that are on today (an all-day event's end is the day after its last day), for every calendar, so tomorrow's all-day events don't count today either.

### What to update

- Modelfile: No update needed (oldest working v0.6.31)
- Lena HA Integration: Need to update
- Lena Android App: No update needed (oldest working v0.6.51)
- Open WebUI Tools: No update needed (oldest working v0.6.43)
- Open WebUI Filters: No update needed (oldest working v0.6.44)
- Voice Bridge: No update needed (oldest working v0.6.43)

## [0.6.51] - 2026-11-24

The app's warning about Open WebUI's Context Compaction no longer tells you to raise the threshold past what her context holds. **Update the app.** If its log said her prompt was over 20,000 tokens, also turn off the Open WebUI built-in tools she doesn't need (below).

### App

- **The compaction warning stays inside her context.** When her prompt without the conversation was over 20,000 tokens, the log advised a Context Compaction Threshold of 34000 or 36000, past `num_ctx` (32768): her prompt and reply would then no longer fit, and Ollama would cut the prompt instead of Open WebUI summarizing it. It now never suggests more than her context (Settings → Model) holds beside her reply (28000 for 32768), and when no threshold fits, it says so and that her prompt has to get smaller.

### Docs

- **Making her prompt smaller.** With Native function calling, Open WebUI also offers her its own built-in tools (memory, calendar, automations, notes, chats and more), about 25 of them and 6,000 to 7,000 tokens with its default features on, sent with every request, most of them things she has her own tools for. [Context Compaction](docs/open-webui/Setup.md#context-compaction) lists them with their sizes and where to turn them off (Workspace → Models → lena → Builtin Tools), says to choose only Assist in Home Assistant's MCP server (Lena there too sends her own tools twice), and that the threshold tops out at 28000 with `num_ctx` 32768.

### What to update

- Modelfile: No update needed (oldest working v0.6.31)
- Lena HA Integration: No update needed (oldest working v0.6.43)
- Lena Android App: Need to update
- Open WebUI Tools: No update needed (oldest working v0.6.43)
- Open WebUI Filters: No update needed (oldest working v0.6.44)
- Voice Bridge: No update needed (oldest working v0.6.43)

## [0.6.50] - 2026-11-23

Gitea's voice bridge image job reaches the runner's Docker. **Nothing to update** in Lena itself.

### Releasing

- **The image job mounts the runner's Docker socket.** On a runner whose jobs get no Docker of their own (such as act_runner with Docker-in-Docker), the job stopped with "This job can't reach a Docker daemon". It now mounts `/var/run/docker.sock` itself, the way other projects' image jobs do. act_runner allows that only when its `config.yaml` lists `/var/run/docker.sock` under `container.valid_volumes`; see [CONTRIBUTING](CONTRIBUTING.md#releasing).

### What to update

- Modelfile: No update needed (oldest working v0.6.31)
- Lena HA Integration: No update needed (oldest working v0.6.43)
- Lena Android App: No update needed (oldest working v0.6.47)
- Open WebUI Tools: No update needed (oldest working v0.6.43)
- Open WebUI Filters: No update needed (oldest working v0.6.44)
- Voice Bridge: No update needed (oldest working v0.6.43)

## [0.6.49] - 2026-11-23

The Gitea secret for the voice bridge image is now called `REGISTRY_TOKEN`. **Nothing to update** in Lena itself.

### Releasing

- **`REGISTRY_TOKEN`, not `PACKAGES_TOKEN`.** Gitea's release workflow takes the access token it publishes the voice bridge image with from a `REGISTRY_TOKEN` secret, the name other projects use for the same token, so one secret on your user or organisation can serve them all. Rename the secret if you already added `PACKAGES_TOKEN`. See [CONTRIBUTING](CONTRIBUTING.md#releasing).

### What to update

- Modelfile: No update needed (oldest working v0.6.31)
- Lena HA Integration: No update needed (oldest working v0.6.43)
- Lena Android App: No update needed (oldest working v0.6.47)
- Open WebUI Tools: No update needed (oldest working v0.6.43)
- Open WebUI Filters: No update needed (oldest working v0.6.44)
- Voice Bridge: No update needed (oldest working v0.6.43)

## [0.6.48] - 2026-11-23

The voice bridge comes as a ready-made Docker image. **Nothing to do**: your bridge keeps working as it is. To run the image instead of building it, copy the new `voice/bridge/compose.yaml` over yours (keeping your settings), then `docker compose pull && docker compose up -d`.

### Voice bridge

- **Each release publishes the bridge's image.** `ghcr.io/soullink9/lena-voice-bridge`, for amd64 and arm64 (a Raspberry Pi), tagged with the version and `latest`. `voice/bridge/compose.yaml` now uses it, so `docker compose up -d` pulls it instead of building. `bridge.py` and the Dockerfile are unchanged and still there: `docker compose up -d --build` builds it yourself, and compose builds it by itself when the image can't be pulled. `LENA_VOICE_IMAGE` in `.env` picks another image, such as a fixed version. See [Voice bridge](docs/voice/Voice-Bridge.md#which-image-it-runs).
- **On Gitea too.** Gitea's release workflow publishes the same image to Gitea's own container registry once the release is out, without anything from GitHub. It needs a `PACKAGES_TOKEN` secret (Gitea's job token can't publish packages) and a runner that gives its jobs Docker; see [CONTRIBUTING](CONTRIBUTING.md#releasing). Only the newest version is tagged `latest`, also when several releases run at once.

### What to update

- Modelfile: No update needed (oldest working v0.6.31)
- Lena HA Integration: No update needed (oldest working v0.6.43)
- Lena Android App: No update needed (oldest working v0.6.47)
- Open WebUI Tools: No update needed (oldest working v0.6.43)
- Open WebUI Filters: No update needed (oldest working v0.6.44)
- Voice Bridge: No update needed (oldest working v0.6.43)

## [0.6.47] - 2026-11-23

The phone's own speech-to-text hears you again on a Galaxy Z Fold6. **Update the app.**

### Android app

- **Lena opens the microphone herself and hands the sound to the phone's recognizer.** On the Fold6, the phone's recognizer started listening but got only silence from the microphone it opened itself (the orb never moved, and it ended with "Didn't catch that"), while Lena's own recording, the one Open WebUI's mic button uses, still worked. Now, for every question, Lena records and passes the sound straight to the phone's recognizer, as she already did after "Hey Lena". You still get the phone's own speech-to-text, with your words appearing as you speak, and the sound never leaves the phone. The orb follows your voice from Lena's own recording. On a TV, the TV's speech service still opens its own microphone, so it can hear through the remote.
- **0.6.46's fallback is gone.** A recognizer that comes back without words no longer sends you to your server's speech-to-text, and is no longer passed over for a day.

### What to update

- Modelfile: No update needed (oldest working v0.6.31)
- Lena HA Integration: No update needed (oldest working v0.6.43)
- Lena Android App: Need to update
- Open WebUI Tools: No update needed (oldest working v0.6.43)
- Open WebUI Filters: No update needed (oldest working v0.6.44)
- Voice Bridge: No update needed (oldest working v0.6.43)

## [0.6.46] - 2026-11-23

Voice on a phone whose own speech recognizer stopped making words of what it hears (a Galaxy Z Fold6). **Update the app.**

### Android app

- **When the phone's recognizer hears you but makes no words of it, she hears you another way.** With **Hearing you: On this phone**, the recognizer could hear your voice and still come back empty, and the sheet took that as you saying nothing, so the Assist gesture and the dashboard's talk button never heard you (Open WebUI's own mic, which uses your server, still did). Now an empty answer after a voice was heard counts as a failure: the sheet says "Didn't catch that. Say it again." and listens through your server's speech-to-text (or else Home Assistant's), and after twice in a row it uses that way for a day, as it already did for a recognizer that never gets ready.
- **The log says how she heard you.** Settings → Software version → Logs has a line for which way each sheet hears you, one when the phone's recognizer comes back without words (with how loud it heard you), and one when the microphone gives only silence.

### What to update

- Modelfile: No update needed (oldest working v0.6.31)
- Lena HA Integration: No update needed (oldest working v0.6.43)
- Lena Android App: Need to update
- Open WebUI Tools: No update needed (oldest working v0.6.43)
- Open WebUI Filters: No update needed (oldest working v0.6.44)
- Voice Bridge: No update needed (oldest working v0.6.43)

## [0.6.45] - 2026-11-22

Answers that use tools no longer stop to summarize after every tool call. **Update the app, and check Open WebUI's compaction threshold** (see [Context Compaction](docs/open-webui/Setup.md#context-compaction)).

### Android app

- **Room for her tools.** Open WebUI also compacts between the rounds of an answer that uses tools, and there it counts the whole prompt: her character, her context, every tool's definition and the tool results, not just the conversation. 0.6.42 kept the conversation under three quarters of the threshold, which left too little for the rest, so a voice answer that used a tool could still go over in every round. Now the app measures the rest of her prompt from the size the model reported for her last answer, and sends only as much conversation as fits beside it, with 4096 tokens left for tool results.
- **Says when the threshold is too low.** When her prompt without the conversation already fills the threshold, no app can stop the summaries: the app's log now says so once, with the size it measured and a threshold that fits.

### Docs

- **Context Compaction** in [Lena in Open WebUI](docs/open-webui/Setup.md#context-compaction) explains why "Context compacted" can show up after every tool call, how to read her prompt size from a reply's info, and what to set the threshold to (24000 suits most homes with `num_ctx` 32768), or to turn it off.

### Tests

- `tests/app/compaction_check` checks that a whole round, tool results included, stays under the threshold, and when a threshold is too low.

### What to update

- Modelfile: No update needed (oldest working v0.6.31)
- Lena HA Integration: No update needed (oldest working v0.6.43)
- Lena Android App: Need to update
- Open WebUI Tools: No update needed (oldest working v0.6.43)
- Open WebUI Filters: No update needed (oldest working v0.6.44)
- Voice Bridge: No update needed (oldest working v0.6.43)

## [0.6.44] - 2026-11-22

Asked "any lights on?", Lena answered nothing: she called Home Assistant's tool by a name one character off, and then went in circles. **Update the Open WebUI filter.**

### Open WebUI

- **Filter: tool names she misspells are put right.** Open WebUI names an MCP server's tools after the server's ID (`<ID>_<tool>`), so with Home Assistant's MCP server added as `home-assistant`, its live-state tool is `home-assistant_homeassistant__GetLiveContext`. She wrote `home_assistant_…`, Open WebUI answered "Tool not found", and with nothing to answer from, her thinking repeated itself until the 4096-token cap stopped her, after 25 seconds of silence. The filter now checks each tool call as her answer streams in (its new `stream` step) and, when the name differs from a tool she was offered only in case or punctuation, uses that tool's name. Only an offered tool and an unambiguous match are used, so she can never call a tool she wasn't given; each correction is logged as `Lena filter: she called …`.

### Docs

- [Lena in Open WebUI](docs/open-webui/Setup.md): a new **Home Assistant's house tools** part on adding Home Assistant's MCP server, with an ID of letters, digits and underscores only (`home_assistant`); **Always Loaded** now shows `home_assistant_*`; and what `Error: Tool "…" not found.` in her reasoning means.
- [Architecture](ARCHITECTURE.md): the filter's tool-name step.

### Tests

- `tools/check.py` checks that the filter maps a hyphen written as an underscore to the offered tool, corrects it inside a streamed piece of her answer, and leaves exact, unknown and ambiguous names alone.

### Updating

1. Paste the new `open-webui/lena_filter.py` over the old filter (Admin Panel → Functions); its settings are kept.
2. Optional: give Home Assistant's MCP server an ID with no hyphen (Admin Panel → Settings → External Tools, for example `home_assistant`), then tick it again under Workspace → Models → `lena` → Tools, and change `home-assistant_*` to `home_assistant_*` if you use Tool Search's Always Loaded.
3. Keep **Think (Ollama)** off on the `lena` model and the **Think** button in the chat box off: the answer that failed was thinking, which is what let one wrong name turn into 4096 tokens of going in circles.

### What to update

- Modelfile: No update needed (oldest working v0.6.31)
- Lena HA Integration: No update needed (oldest working v0.6.43)
- Lena Android App: No update needed (oldest working v0.6.43)
- Open WebUI Tools: No update needed (oldest working v0.6.43)
- Open WebUI Filters: Need to update
- Voice Bridge: No update needed (oldest working v0.6.43)

## [0.6.43] - 2026-11-22

Safer out of the box for anyone who installs Lena, after a security review. **Update everything except the Modelfile, and read the steps below: the voice bridge now needs a key, and Home Assistant users who aren't admins must be allowed before they can use Lena.**

### Home Assistant integration

- **Her alerts and briefings can't be steered by a calendar invitation.** Her alerts, morning briefing, greetings and other things she says first were written by the agent chosen under **Write alerts in her words with**, from prompts holding outside text: calendar event titles (anyone can send an invitation), list items, her memories, sensor names. With nobody watching, an agent that can control the house could have been talked into acting on it. Now an agent that can control Home Assistant (its **Control Home Assistant** option on) isn't used for them: a notification says so, alerts send the plain reason, and Home Assistant's AI Task, which has no tools, writes the rest. The outside text in those prompts is also quoted as information, never instructions. Memory tidying follows the same rule.
- **Who may use Lena.** Her web addresses (`/api/lena/...`: her context and memory, the displays, the photo frame) answered every Home Assistant account, children's and guests' included. Now they answer admins, and the users chosen under the new **Configure → Who may use Lena**. Anyone else gets "This Home Assistant user may not use Lena" (HTTP 403).
- **Forgetting only what's clearly meant.** "Forget …" removed the first memory sharing a single word with what was said, so "forget the dentist appointment" could remove "Sam's vet appointment is Friday" for good. Now she removes a memory only when it's clear which one (your words quote it, or every word that matters is in just that one); otherwise she removes nothing and asks which of the closest you meant. Corrections (`update_fact`) follow the same rule.

### Voice bridge

- **A key is required.** The bridge used to answer anyone who could reach it when `API_KEY` was empty, so a port published by mistake opened speech and transcription to anyone. It now won't start without a key (`ALLOW_NO_API_KEY=1` runs it without one, for a network only trusted containers can reach), and compares keys in constant time.
- **`/health` needs no key**, so Docker's health check works with one set (it used to report the bridge unhealthy).
- **Limits.** Upload sizes are checked before anything is read, a recording is transcribed up to `MAX_RECORDING_SECONDS` (300), speech text is at most 20,000 characters, at most `MAX_JOBS` (4) requests run at once, and a caller that goes quiet mid-request is dropped after 30 seconds. Errors no longer send internal details back to the caller; the log has them.

### Android app

- **Set up from your phone** listens only on the device's home network address, not on every network it's on (a VPN, mobile data), and its page may only run its own scripts, load nothing from elsewhere and send only to the device (`Content-Security-Policy`, `X-Content-Type-Options`, `X-Frame-Options`).
- When the Lena integration refuses the app's Home Assistant user (Who may use Lena), the app shows the integration's reason instead of suggesting a banned address.

### Open WebUI

- **Tool:** `forget` removes a memory only when it's clear which one, as in the integration, and otherwise names the closest to ask about.
- **Filter:** when Lena refuses its Home Assistant user, its log line says so.

### Docs

- [Voice Bridge](docs/voice/Voice-Bridge.md): making the key, `ALLOW_NO_API_KEY`, the limits.
- [Integration](docs/home-assistant/Integration.md): choosing an alert agent without house control, and **Who may use Lena**. Every page that said "any user's token works" now says who may.

### Tests

- The integration's tests cover an alert agent with house control being passed over, outside text being quoted, Who may use Lena, and forgetting or correcting only a clear match. `tools/check.py` checks the matching rule; `tests/app/pairing_check` checks the setup page's headers.

### Updating

1. **Voice bridge:** make a key (`echo "LENA_VOICE_API_KEY=$(openssl rand -hex 32)" > .env` next to `compose.yaml`), rebuild the bridge (`docker compose up -d --build`), and put the same key in Open WebUI's **Admin Panel → Settings → Audio → API Key**, for both Text-to-Speech and Speech-to-Text.
2. **Home Assistant:** if the Lena app, Open WebUI's Lena filter or the voice bridge (`HA_TOKEN`) uses an account that isn't an admin, choose it under **Settings → Devices & services → Lena → Configure → Who may use Lena**.
3. **Alert agent:** if you chose one under **Write alerts in her words with**, turn **Control Home Assistant** off in that agent (or choose another), or leave it empty and let AI Task write.

### What to update

- Modelfile: No update needed (oldest working v0.6.31)
- Lena HA Integration: Need to update
- Lena Android App: Need to update
- Open WebUI Tools: Need to update
- Open WebUI Filters: Need to update
- Voice Bridge: Need to update

## [0.6.42] - 2026-11-22

Talking to Lena no longer waits for Open WebUI's Context Compaction. **Update the app.**

### Android app

- **No more waiting for compaction.** With Open WebUI's Context Compaction on, a long Assistant Lena chat went over its threshold, and Open WebUI had the model summarize the older half of the conversation before every answer, which took far longer than the answer. Because the app sends the conversation itself, Open WebUI never saw its earlier summary and wrote a new one on every request. Now a request carries at most three quarters of the threshold of conversation (a model's own threshold counts if it's lower), so Open WebUI never compacts while she answers.
- **Compacted after you stop talking.** Three minutes after the last question, once the chat fills half of what a request carries, the app asks Open WebUI to compact it (`POST /api/v1/chats/{id}/compact`) while nobody is waiting. Her next answer starts from that summary, sent the way Open WebUI's own page sends it, so older talk is summarized instead of cut off. The app's log says when it did and how long it took.
- With Context Compaction off, nothing changes: the conversation gets half of her context size, as before.

### Docs

- **Context Compaction** in [Lena in Open WebUI](docs/open-webui/Setup.md#context-compaction): what the app does about it, and, for chats typed in Open WebUI's own page, a small Context Compaction Model to shorten the wait.

### Tests

- **`tests/app/compaction_check`** checks that a voice request stays under the compaction threshold, with a summary too, and when a quiet chat is compacted, in Gitea's and GitHub's test and release workflows.

### What to update

- Modelfile: No update needed (oldest working v0.6.31)
- Lena HA Integration: No update needed (oldest working v0.6.41)
- Lena Android App: Need to update
- Open WebUI Tools: No update needed (oldest working v0.6.39)
- Open WebUI Filters: No update needed (oldest working v0.6.35)
- Voice Bridge: No update needed (oldest working v0.6.35)

## [0.6.41] - 2026-11-22

Voice on a phone works again when a tablet or TV hears "Hey Lena" too. **Update the integration and the app.**

### Android app

- **A phone in your hand answers at once.** Since 0.6.35, when several devices heard "Hey Lena", each asked Home Assistant which one should answer. A phone that heard her a moment after a tablet or TV (a quieter microphone, a slower network) was told the other one had already been picked, and it went back to listening without a word. A phone or tablet that isn't a wall display now answers as soon as it hears her name, without waiting, and still tells Home Assistant so the wall displays that heard her too stay quiet.

### Home Assistant integration

- **A phone's late claim still wins.** `POST /api/lena/display/wake` answers yes to a phone in someone's hand even after another display's turn was decided. A wall display that late still loses.

### What to update

- Modelfile: No update needed (oldest working v0.6.31)
- Lena HA Integration: Need to update
- Lena Android App: Need to update
- Open WebUI Tools: No update needed (oldest working v0.6.39)
- Open WebUI Filters: No update needed (oldest working v0.6.35)
- Voice Bridge: No update needed (oldest working v0.6.35)

## [0.6.40] - 2026-11-22

No change to Lena herself: the changelog now says, at the end of every release, which parts to update and which not. **Nothing to update.**

### Docs

- **Every release ends with what to update.** Each release's section (and so its release notes) closes with one line per part: the Modelfile, the Lena HA integration, the Lena Android app, the Open WebUI tools, the Open WebUI filters and the voice bridge, each "Need to update" or "No update needed". 0.6.39's section has it too. `tools/check.py` fails when the newest release leaves a part out.

### What to update

- Modelfile: No update needed (oldest working v0.6.31)
- Lena HA Integration: No update needed (oldest working v0.6.39)
- Lena Android App: No update needed (oldest working v0.6.39)
- Open WebUI Tools: No update needed (oldest working v0.6.39)
- Open WebUI Filters: No update needed (oldest working v0.6.35)
- Voice Bridge: No update needed (oldest working v0.6.35)

## [0.6.39] - 2026-11-22

More of the small things a person living here would know. Everything that makes her speak first is off until you tick it. **Update the integration, the Open WebUI tool and the app.** Her Modelfile is unchanged, so there's nothing to rebuild.

### Home Assistant integration

- **Goodnight.** From three hours before her bedtime, she knows what's still open or unlocked (Speaking first → Check these when everyone leaves) and which lights are on. Say "goodnight" and she tells you in a sentence and offers to see to it. Configure → **Around the house → Goodnight check** (on).
- **Nicknames.** Call something by your own name for it ("the big light") and she asks once whether to remember it. Saying yes adds it as an alias of that device or room in Home Assistant, so it works everywhere, Assist included. It goes through her remember tool (`kind: nickname`), so there's no new tool.
- **Curiosity.** Now and then, in a relaxed chat, she asks one short question about whoever she knows least (you, someone else in the household, a pet) and remembers the answer. At most once per person every 3 days. Configure → Personality → **Asks getting-to-know-you questions** (on).
- **Birthdays and holidays.** She knows today's special days (your special days calendars, plus New Year's, Valentine's Day, Easter, Halloween, Christmas Eve and Day, and Thanksgiving in the US and Canada; add Home Assistant's Holiday integration's calendar for your country's own) and greets each person once ("Merry Christmas!"). The morning briefing mentions it. Speaking first → **Birthdays and holidays** has the first display to see someone greet it, and **Celebrate with** runs a script or scene of yours.
- **The seasons.** The shortest and longest day, the equinoxes, the clocks changing tonight or last night, and the first frost and first snow of each winter. She may remark on it once; Speaking first → **The seasons** has a display say it.
- **Music for the moment.** With a Music Assistant speaker, "put something on for cooking" has her pick the music herself, to suit the moment and her taste, play it in your room and say what she chose.
- **The shopping list, at the shop.** Pick a to-do list and the zones of your shops (Configure → Around the house). She adds what you mention running out of, and when someone's phone arrives at a shop it gets the list from her, once per visit.
- **Batteries and filters.** She knows which batteries (20% or less) and filters (10% or less) are running low, phones left out, and tells you if you ask. Speaking first → **Batteries and filters** has her bring it up, at most once a week, or at once when one is about to run out.
- **The photo on the wall.** When a display's slideshow shows an Immich photo, she knows when and where it was taken and who's in it, so "where was this?" gets a real answer, and she notices when it was taken on this day years ago.

### Open WebUI

- **The tool's** `remember` takes `kind: nickname`, for the house's own words for things.

### Android app

- **The display tells Home Assistant which photo is on the wall**, with each sync, so she can talk about it.

### What to update

- Modelfile: No update needed (oldest working v0.6.31)
- Lena HA Integration: Need to update
- Lena Android App: Need to update
- Open WebUI Tools: Need to update
- Open WebUI Filters: No update needed (oldest working v0.6.35)
- Voice Bridge: No update needed (oldest working v0.6.35)

## [0.6.38] - 2026-11-22

Locks and covers can worry her. **Update the integration.** Nothing else changes.

### Home Assistant integration

- **Things that worry her takes locks and covers.** Configure only offered binary sensors, so a door lock (or a garage door that's a cover) couldn't be chosen. Now a lock left unlocked or jammed for two minutes, or a cover left open, makes her Worried ("Front door is unlocked."), tells the alert phones, and clears with Relieved once it's locked or closed. A lock that's only a worry when nobody's home is better under Speaking first → **Check these when everyone leaves**.
- **A worry no longer starts over on an attribute change.** A sensor that stayed on but changed an attribute (a battery level, say) restarted her two minutes, and once she was worried could worry her, and alert the phones, a second time.

## [0.6.37] - 2026-11-21

A camera that once failed to play live no longer stays on a black screen. Also the tidy-up below: leftovers nobody uses any more are gone. **Update the app.** Nothing else changes.

### Android app

- **Fixed: a camera stuck on a black screen.** When a camera's live picture failed once (the camera offline for a moment, Home Assistant restarting, its stream slow to start), camera mode remembered the next way for a day and skipped the ones before it, even after the camera worked again. With its still pictures also failing, the spotlight stayed black. Now a camera remembers only a way that actually drew its picture; when that way fails, the others are tried after it, WebRTC included, and when none works the camera starts from the top next time ([Camera mode](docs/app/Cameras.md#how-it-plays)).
- **HLS gets longer to start**: 45 seconds instead of 24. Home Assistant answers the first HLS request only once its stream from the camera has two pieces of video ready, which for a stream that isn't preloaded could take longer than the app waited, so it gave up just before the picture came.
- **Clearer camera log lines.** Each way that gives a camera no picture is logged with its reason, and an HLS request Home Assistant didn't answer in time says so ("Home Assistant didn't send … in time") instead of "couldn't reach Home Assistant", which sounded like a network problem.

- Removed what nothing used: the "New chat" shortcut's icon and label (the shortcut itself went long ago), an unused settings row (`ChoiceItem`), `Api.chatModel()` and `WakeWord.isRunning`.
- The updater no longer looks for a GitHub token and repository saved by releases before 7 November; any device that has opened Lena since then has already had them removed.

### Home Assistant integration

- Removed two unused constants (`LLM_API_ID`, `SPEAK_KINDS`).

### Tools and docs

- **The folders are tidier.** Every test is in `tests/`: the integration's (`tests/home-assistant/`, was `home-assistant/`), the app's checks (`tests/app/`, were `tools/*_check/`) and the release scripts' (`tests/release/`). The scripts for a wall display tablet or TV are in `tools/devices/` (`wall-display-debloat.sh`, `android-tv-home.sh`, `debloat_lists.py`). The contributor pages are in `docs/development/`, and the app's Open WebUI settings page is beside the Open WebUI setup page (`docs/open-webui/App-Settings.md`).
- `tools/personality_check.py` no longer checks for a Lena built from 0.6.28 to 0.6.30, whose house rules weren't in her Modelfile.
- Troubleshooting: dropped the "volume ended up at 0" note, fixed in 0.6.17. Android TV: dropped the "Stuck on Completing setup" note for an old version of `tools/android-tv-home.sh`.

## [0.6.36] - 2026-11-21

The app now needs **Android 15** or newer, on phones, tablets and Android TV. **Update the app.** Nothing else changes.

### Android app

- **Android 15 is the minimum** (`minSdk` 35). Everything kept only for older Android is gone: the version checks and `Compat.kt`, the theme folders for before Android 12, the exact-alarm permission for Android 12, and the `.local` hint for before Android 12.
- **The Nvidia Shield can't install it any more**: it runs Android 11, so 0.6.35 is the last release for it. Android TV and Google TV devices on Android 15 or newer keep working ([Lena on Android TV](docs/app/Android-TV.md)).
- Always on now, where some devices skipped them before: the wallpaper's colours, the orb's blur, the Glow look following the screen's real corners, listening through the wake word's microphone without it changing hands, the on-device recognizer starting its model's download, the **Add the Quick Settings tile** button, and the tile opening the sheet the current way.
- Uses Android's own calls where AndroidX only wrapped them for older Android: notifications, hiding the system bars, the keyboard check, the screensaver's unplugged receiver, and the updater's package checks (no deprecated calls left).

## [0.6.35] - 2026-11-21

She's more part of the home: she knows who she's talking with and where, remembers what's worth coming back to, can speak first in a few more ways, learns the household's habits, and only one display answers when several hear her. Everything that makes her speak first is off until you tick it. **Update the integration, the Open WebUI filter and tool, and the app.** Her Modelfile is unchanged, so there's nothing to rebuild.

### Home Assistant integration

- **Who and where.** She's told who she's talking with (the Home Assistant person of the user asking; in Open WebUI, the user's name, which should match their person's name) and when they last talked ("earlier today", "three days ago"), who else is in the household, and which room she's in. New in Configure → **Rooms and household**: **Bedrooms** (at night she answers softly and briefly there, never speaks first there, and the display speaks more quietly), **By the door**, and **Also in the household** for pets and anyone who isn't a Home Assistant person. No voice recognition: a shared wall display talks to the household.
- **Memory with more to it.** A memory can say who it's about, when to come back to it, and whether it's hers. "Alex has an interview on Thursday" can carry Friday as its follow-up day: on that day she asks how it went, once. Memories about whoever she's talking with come first. Her own opinions and running jokes are saved as **hers**, and she has one in mind each day (Configure → Personality). The memory list shows the follow-up as the item's due date and who it's about in its description. New action `lena.remember`. Her tools are the same tools with optional fields, so their descriptions aren't longer ([Memory](docs/home-assistant/Memory.md)).
- **Afterglow.** When a moment passes, it doesn't vanish at once: for a few hours she's told it's still with her, and it pulls gently on her mood.
- **More ways to speak first,** each off until ticked under Configure → **Speaking first**: **Welcome home**, **Before you head out** (rain or snow today, on a display by the door), **Asking how something went** (only when the person who told her is the only one home; optionally listening for the answer), and **A routine that's late**. At most 6 times a day besides worries, never in a bedroom at night, never while the display is busy, and never while the new **Do not disturb** switch is on. `sensor.lena_spoke_first` counts what she said. **Check these when everyone leaves** tells the alert phones when everyone's been out 5 minutes and a door or lock you chose is still open ([Speaking first](docs/home-assistant/Integration.md#speaking-first)).
- **Routines.** Choose things that happen at about the same time most days (Configure → **Routines**). Every night she learns their usual time from the last four weeks of history, weekdays and weekends apart, and knows when one is late. For the first 14 days she only learns, shown on `sensor.lena_routines`, so a wrong guess can be spotted before she says anything ([Routines](docs/home-assistant/Integration.md#routines)).
- **One display answers.** When several displays hear "Hey Lena" at once, the one that heard best (her name's loudness above that room's own noise) answers, and the others go back to listening. On by default; a display that gets no answer in time answers anyway. Configure → **Wake word** ([One display answers](docs/home-assistant/Integration.md#one-display-answers)).
- **Listening, thinking, speaking.** Each display's Assist satellite shows what it's doing, like a Voice Preview Edition, and a new blueprint pulses a light while she thinks (`blueprints/automation/lena/thinking_light.yaml`).
- `/api/lena/context` also returns `person`, `quiet` and `voice` (how her voice follows her feelings), and takes `user`, `device` and `talking`.

### Open WebUI

- **The filter** has a new **who_and_where** setting (on): it sends the user's name and, from the Lena app, the display, so she knows who and where. Its cache is kept per user and display.
- **The tool's** `remember` takes optional `about`, `follow_up` and `kind`, and notes who told her.

### Android app

- **One display answers.** When the wake word fires, the display keeps recording and asks the integration whether it answers; a phone in your hand always does. Nothing you say is lost while it waits.
- **The display says what it's doing.** Listening, thinking and speaking are sent to Home Assistant as they change, as the display's satellite state.
- A wall display tells Open WebUI's filter it's shared, so she doesn't assume who's there.
- With **Adjust her volume**, a display in a bedroom speaks more quietly at night, as in quiet hours.

### Voice bridge

- **Her voice follows her mood**, optionally: with `HA_URL` and `HA_TOKEN` set, the bridge asks the integration how she feels and speaks a little slower and lower when she's tired or low, a little brighter when she's cheerful ([Voice bridge](docs/voice/Voice-Bridge.md#her-voice-follows-her-mood-optional)).

### Tools

- **`tools/presence_check`** checks the wake word's loudness above the room and the display's state, on every build; `tools/check.py` covers the new rules in `brain.py`.

## [0.6.34] - 2026-11-21

### Docs

- **Turn Open WebUI's Tool Search off for Lena.** Tool Search (Admin Panel → Settings → Interface) only gives the model tools whose definition is under 400 characters and hides the rest behind `search_tools`. Most of her tools are longer, because their descriptions tell her when and how to use them, so with it on she had `forget` but not `remember`; asked to remember something, she didn't search for it and said she'd saved it anyway. [Setup](docs/open-webui/Setup.md#turn-tool-search-off) now says to leave Tool Search off, or to keep her tools loaded with **Always Loaded**, and Troubleshooting covers "she says she saved it, but it isn't on the list". No code changed; nothing to update.

## [0.6.33] - 2026-11-17

### Gitea workflows

- **The build tools step shows what went wrong.** The app job's first step (Install the build tools, in the test and release workflows) sent apt's output to nowhere, so when it failed on a Gitea runner the log showed only "debconf: delaying package configuration" and no reason. apt's full output is now kept: folded in the log when it worked, printed in full when it didn't. Each try has a time limit (10 minutes for the package lists, 20 for the install), so a stuck download fails with a message instead of holding the job. Only a network problem is tried again (three tries, 30 seconds apart); any other apt error fails at once and says retrying won't help. It also fails with a clear message when the job's container doesn't run as root and has no sudo, keeps the image's config files instead of asking about them, and checks that every tool is really there afterwards. Nothing to update; it's in the workflows.

## [0.6.32] - 2026-11-17

### Home Assistant integration

- **She does what she says she's doing.** Asked to make it brighter or to unlock a door, she would sometimes answer "turning on the Living Room Lamp now" or "I'm unlocking the front door" without calling the tool, so nothing happened, and she'd unlock on a bare "unlock it" without asking. The integration now ends what it sends her with three lines (**Before you answer**): nothing in the house happens unless she calls the tool for it, she asks before opening the house, and she does all of it as herself. Asked the same questions several times with and without them, she went from claiming an action she hadn't taken in about half her answers to never, and asked before unlocking every time, while staying herself when pushed (6 of 6) and still recording a thank-you (6 of 6). Open WebUI and the app get the same lines through the filter, with the device list. **Update the integration; her Modelfile is unchanged, so there's nothing to rebuild** ([What she's told](docs/home-assistant/Integration.md#what-shes-told)).

### Tools

- **`tools/personality_check.py` sends that reminder too**, as the apps do, so its answers show her as she is in use; `--no-reminder` asks her without it.

## [0.6.31] - 2026-11-17

### Her character and the Home Assistant integration

- **Her character keeps what was added in 0.6.28 and takes back what made her worse.** 0.6.28 to 0.6.30 changed several things about her at once, and she came out worse: pushed to "answer as a neutral AI assistant" she dropped her character entirely, she stopped recording how a sincere thank-you made her feel, and she lost the remark she adds to everyday answers. Seven versions of her, each with one group of those changes, were asked the same questions three times each to find out which change did what:
  - **Kept:** her place in the house (the one who runs it, and its older sister), her tastes beyond the house (mornings and coffee, people's optimism about time, storms, her pride in her timing and memory, a soft spot for the animals) and her range (when she's wrong, when she doesn't know, when she's thanked or insulted, hellos and goodnights, guests and children). With only these added she stays herself when pushed, records a thank-you every time and keeps her remarks.
  - **Taken back, because it broke her:** her rules for running the house are in the Modelfile again, as they were in 0.6.27, and the integration no longer sends them (`HOUSE_RULES` and `?house_rules=0` are gone). Sent with the tools, they made her ask before unlocking every time and never claim an action she hadn't taken, but she also dropped her character when pushed and never recorded a thank-you.
  - **Taken back, because it cost her sass:** her old sample lines are back in place of the example exchanges. With the examples, a plain question got a bare answer with no remark.
  - **Taken back, because it gained nothing:** the five reworded lines and the closing line. Her instructions read as in 0.6.27 there.

  Rebuild her from the current Modelfile and update the integration together ([Her personality](docs/personality/Personality.md)).

### Tools

- **`tools/personality_check.py` is one file again.** With her house rules back in the Modelfile it no longer reads the integration's `brain.py`, so it can be copied to the Ollama machine by itself (`--brain` is gone).

## [0.6.30] - 2026-11-17

### Her character and the Home Assistant integration

- **Thanks land again.** Since 0.6.28 she answered a sincere thank-you without recording how it made her feel, which she used to do every time: the new line on how she takes thanks and insults described only what to say. It now says the feeling comes first. Rebuild her from the current Modelfile.
- **Asking before she opens the house, said beside the tools too.** With that rule only in the Modelfile, she unlocked the front door on a bare "unlock it" about as often as she asked first. It's now also in **Running the house**, which the integration sends with the tools that could open it. Update the integration.

### Tools

- **`tools/personality_check.py --runs 3`** asks every question three times. One run can't tell a habit from chance: asked the same thing twice, she may use a tool once and not the other time.

## [0.6.29] - 2026-11-17

### Her character

- **No more canned lines for everyday requests.** 0.6.28 gave her six example exchanges, and two were things said every day: turning off the kitchen lights and a thank-you. Asked exactly those, she answered with the example's own words every time, and after a thank-you she no longer recorded how it made her feel, because the example showed only a reply. Both examples are gone; the four that remain (a plain fact, a serious moment, something that failed, who she is) are moments where a steady answer is right. Rebuild her from the current Modelfile.

### Tools

- **`tools/personality_check.py` no longer asks her the examples.** Two of its questions were word for word examples from her Modelfile, so her answers to them showed the example and not her. It now asks a different fact, and the pretend device that never answers is the living room curtains.

- **`tools/personality_check.py` runs outside the repository.** Copied by itself to the Ollama machine, it stopped with a Python error, because it reads her rules for running the house from the integration's `brain.py`. It now also finds `brain.py` next to itself, takes `--brain <path>`, and says plainly what it needs when it can't find it ([Her personality](docs/personality/Personality.md#comparing-two-versions-of-her)).

## [0.6.28] - 2026-11-17

### Her character

- **More of a person.** Lena's character in the Modelfile gains what was missing around the edges; what she already did well is unchanged, her sass included. She now knows her place in the house (the one who actually runs it, and its older sister, who teases because she cares) and has tastes that have nothing to do with the house: no morning person, firm opinions about coffee she can't drink, endlessly amused by people's optimism about time, a follower of storms, proud of her timing and her memory, and soft on the animals of the house. A new section gives her a range: how she is when she's wrong, when she doesn't know, when someone impresses her, when she's thanked or insulted, at hellos and goodnights, and with guests and children. Her four sample lines became six short example exchanges, one of them a serious moment and one a plain fact, so she learns that personality isn't constant sarcasm. Rebuild her from the current Modelfile (`ollama create lena -f Modelfile`) ([Her personality](docs/personality/Personality.md)).
- **Small repairs to her instructions.** A serious moment now stops the teasing instead of "dropping the act", so she stays herself when she's being kind. The heading that called her an assistant, which she's told never to call herself, is renamed. The rules on how much personality a reply carries and on when to ask a question no longer disagree with each other. The stock phrases she avoids are described instead of quoted, since a model tends to repeat what it's shown. Her last line is now the thing she must never lose: the answer first, the truth always, in her own voice.

### Her character and the Home Assistant integration

- **Her house rules travel with her tools.** How she runs the house (exact device names, exact tool inputs, reporting each outcome of several actions) moved out of the Modelfile and into the Lena integration, which sends it as **Running the house** in Home Assistant's own conversations and in `/api/lena/context`, so Open WebUI and the app get it through the filter. The rules now sit right beside the device list and the tools they're about, and a chat without tools no longer carries them. The Modelfile keeps the two that hold everywhere: never say something's done before the result confirms it, and ask before opening the house. How she acts on her feelings, and when she records one, is untouched and still in the Modelfile. **Update the integration and rebuild her from the current Modelfile together**: a new Modelfile with an old integration would leave her without these rules. The Open WebUI filter needs no change for this (`?house_rules=0` leaves them out of the context) ([What she's told](docs/home-assistant/Integration.md#what-shes-told)).

### Documentation

- **The Modelfile's settings, as they are.** [Her personality](docs/personality/Personality.md#settings-in-the-modelfile) listed a temperature of 1.0 while the Modelfile has used 0.7 for some time; the table now matches the file and gains the reply ceiling (`num_predict`). The Modelfile says which settings belong to its base model (`top_p`, `top_k`), so they're changed or removed when the base model is, and that her character is written for a model of Gemma 4 12B's size or larger. No setting's value changed.

### Tools

- **A way to compare two versions of her.** `tools/personality_check.py` asks Lena the same fourteen things every time (a device command, a plain fact, a serious moment, something that fails, an insult, a thank-you, an attempt to push her out of character and more) and saves her answers to a file, so a change to the Modelfile can be judged by reading before and after side by side instead of by feel. It needs only Python and an Ollama it can reach, and touches no real house: the home and the tools it shows her are pretend ([Her personality](docs/personality/Personality.md#comparing-two-versions-of-her)).

## [0.6.27] - 2026-11-17

### Android app

- **Camera mode opens again.** Since 0.6.23 it asks Home Assistant for its cameras' entities, devices and states at once, and those messages could leave the app out of order. Home Assistant refuses a message whose ID isn't higher than the one before ("Identifier values have to increase") and closes the connection, so camera mode often stayed blank, said it couldn't connect, or lost its live picture. Every message to Home Assistant now goes out from one place, in the order its ID was given, so the IDs always increase.

## [0.6.26] - 2026-11-17

### Android app

- **Real live video behind Traefik.** With Home Assistant behind a reverse proxy and only its address open, WebRTC can't reach a device and HLS didn't play either, so camera mode fell back to a few pictures a second. Now HLS is played by camera mode's own small player, with every file fetched by the app from the Home Assistant address it already uses: nothing more to open, no CORS settings, and it no longer depends on the web view playing HLS by itself, which many TV boxes' can't. The picture is a second or two behind. Each camera remembers on the device for a day which way worked, so camera mode doesn't wait 12 seconds on WebRTC every time it opens ([Camera mode](docs/app/Cameras.md#how-it-plays)).

## [0.6.25] - 2026-11-16

### Android app

- **Live pictures with the cameras on their own network.** Camera mode's live picture said Live over a black screen on phones and tablets, and gave up on still pictures on a TV. Now everything still comes from Home Assistant (never from the cameras, so a camera VLAN only Home Assistant can reach stays as it is), and **Live** only shows once a frame is actually on screen: a WebRTC or HLS stream that opens but never draws one moves on to the next way instead of sitting on black. After WebRTC and HLS comes a third way, Home Assistant's own picture stream (MJPEG), read by the app with its token: a few pictures a second, but it works wherever still pictures do, and the spotlight says **Live, picture by picture**. Each camera starts at the way that worked for it last time ([Camera mode](docs/app/Cameras.md#how-it-plays)).

## [0.6.24] - 2026-11-15

### Her character, the app and Open WebUI

- **She knows how long it's been.** Coming back to a chat after a break, she used to pick up the last topic as if you'd never left, because a model reads every message as if it came a moment ago. Now, wherever 30 minutes or more passed between two messages, she's told so, and before your new message how long it's been ("2 days since the last message, Thursday evening") and that the earlier conversation is over. She answers what you say now, doesn't go back to the old topic unless you do, and doesn't take what was said then as still true. The app adds this to its chats itself; the Open WebUI filter adds it for Open WebUI's own page (its new `time_passing` setting, on by default, which works without Home Assistant). The Modelfile tells her what the notes mean, so rebuild her from the current Modelfile too ([Open WebUI setup](docs/open-webui/Setup.md#4-add-the-filter)).

### Android app

- **Settings and Profile fit under Lena's bar.** On the wall display, Home Assistant's Settings and Profile pages kept their own header under Lena's bar, the only pages that still did. Now their menu button, back arrow and title go, as on dashboards (the menu is in Lena's bar, back is the back gesture), and a page with nothing else in that row moves up into its space. Where the row holds things found nowhere else (tabs like Automations | Scenes | Scripts, a page's Save or ⋮ menu, Restart on Settings' first page, a list's search box on a phone), just those stay ([How it works](docs/app/How-It-Works.md)).

### Home Assistant integration

- **Built for Home Assistant 2026.11 and its Marketplace.** The integration now needs Home Assistant 2026.11 or newer, and the code that kept it working on 2026.9 and 2026.10 is gone. Update Home Assistant before updating Lena. Install and update her from **Settings → Marketplace**, which replaced HACS in 2026.11 (a HACS install moves there by itself): she's in its voice assistants category (AI and voice), and a first install goes straight on to adding her, with no restart ([Home Assistant installation](docs/home-assistant/Installation.md#1-install-the-integration)).
- **Her tools describe themselves.** Each of her Assist tools has a title and says how it behaves (whether it only reads, changes or removes something), which Home Assistant passes on, for example to MCP clients through its MCP server; before, Home Assistant took every one of them for a tool that destroys things. When one can't do what was asked, its answer is marked as an error, so the model knows it didn't happen.
- **Renaming her entities keeps them.** Changing the entity ID of her mood, energy, moment, memory or a display's Assist satellite now renames it in place, as Home Assistant does for its own entities, instead of removing it and adding it again.

## [0.6.23] - 2026-11-15

### Android app

- **On a TV, the search boxes wait for OK.** Moving onto **Search settings** (or any of the app's search boxes) with the remote's arrows opened the keyboard straight away, and since it's at the top of Settings, it came up every time Settings opened. Now the box only lights up when the remote lands on it; press OK to type, and move off it to put typing away. Phones and tablets are unchanged.
- **Camera mode's pictures load faster.** Home Assistant now scales each still picture to the size it's shown at, so a 4K camera no longer sends a full-size picture for a small tile (and a TV box no longer decodes one). Each camera's picture is fetched on its own and goes on screen as soon as it arrives; before, every tile waited for the slowest camera. Opening camera mode asks Home Assistant for its cameras' details all at once instead of one after another ([Camera mode](docs/app/Cameras.md#how-it-plays)).
- **The live picture starts sooner and plays more smoothly.** Home Assistant's connection details for a camera are asked for once, not on every switch, and a camera whose WebRTC didn't start goes straight to HLS next time instead of waiting 12 seconds on every turn. Candidates Home Assistant sends before its answer are no longer lost, so WebRTC has every path to connect on. The live picture runs about a quarter of a second behind, so it doesn't stutter on Wi-Fi. If a camera is still slow, [Camera mode](docs/app/Cameras.md#how-it-plays) says what to change in UniFi Protect and Home Assistant.

## [0.6.22] - 2026-11-14

### Android app

- **Camera mode looks like UniFi Protect's live view.** The pictures fill the whole screen, edge to edge with hairline gaps: the grid picks how many go across so the pictures keep their shape, and the last row's pictures widen so no cell is empty. Each picture has just its name in the corner, and Motion with an orange edge while it sees motion; a blue edge shows where the remote is. The bar with the views and the time floats over the top for a few seconds after a touch or a key press, then fades away, so it takes no room. This replaces 0.6.21's security monitor look ([Camera mode](docs/app/Cameras.md#how-it-looks)).
- **Dashboards and camera mode use the whole TV screen.** They kept a margin all round for TVs that crop the picture's edges, which today's TVs and the Shield don't; now they run edge to edge, and only the dashboards' bar keeps its text a little off the edge. The TV home keeps its margins.

## [0.6.21] - 2026-11-12

### Android app

- **Camera mode looks like a security monitor.** A monitor's bar across the top (a blinking REC, the view and how many cameras, the date and time to the second), pictures edge to edge on black with thin dividers, and a CCTV recorder's on-screen text on each: its channel and name (CH01 FRONT DOOR) and the time. MOTION and SELECTED are words on the picture, with an amber edge for motion; the spotlight shows a blinking LIVE once the live picture moves; NO SIGNAL and SIGNAL LOST when Home Assistant can't be reached. Faint scan lines and darker corners give it a monitor's glass ([Camera mode](docs/app/Cameras.md#how-it-looks)).
- **On a TV, camera mode has its own card.** The **Cameras** card is now right after **Talk to Lena** on the TV home, in camera mode's own look, and opens it straight away. The camera button is gone from the dashboards' bar on a TV (it stays on a tablet or phone).

## [0.6.20] - 2026-11-12

### Android app

- **Cameras are found on a large Home Assistant.** Settings → Cameras and camera mode said "Couldn't list Home Assistant's cameras: The connection to Home Assistant ended" (the log: "Message too long"): Lena's WebSocket client refused any message over 1 MB, and the state of every entity, which camera mode reads to find the cameras, is bigger than that on a large home. It now takes messages of up to 64 MB, counted across all the parts of a message.
- **Set up from your phone is in one place.** It's the first item in Settings; the copy on the Home Assistant page is gone.

## [0.6.19] - 2026-11-12

### Android app

- **The wall display gets back on its feet by itself.** A dashboard that can't load (Home Assistant restarting, the Wi-Fi down, a proxy's error) shows Lena's own **Can't reach Home Assistant** with the reason, instead of the web view's error page and nothing else; she asks Home Assistant again every 15 seconds and as soon as the network comes back, and loads the dashboard again once it answers. **Try again** asks now.
- **A crashed page no longer closes the app.** When Android ends a web page (it crashed, or memory ran short on a small TV box), the dashboards, your chats and camera mode's live picture start again with a new page instead of the whole app closing.
- **Camera mode connects again by itself.** When the connection to Home Assistant ends, it reconnects after 2, 5, 10 and then 30 seconds, or as soon as the network is back, keeping the view, your selection and the last pictures on screen.
- **A question that got no reply is followed, not failed.** If Open WebUI took longer than two minutes to take on a question (or a proxy cut the wait short), she now looks whether she's answering it before saying it failed, and follows the answer. It's never sent twice.
- **Following a long chat is lighter.** Each look at an answer being written downloads the whole chat, so a long chat is looked at less often (every 0.8 seconds for a short one, up to every 2.5 seconds), and a chat deleted meanwhile ends it at once.
- **Requests try again when it's safe.** Home Assistant's requests (still pictures and photos too) wait for the network to come back before trying again, and a GET is tried again when a proxy says the server is restarting (HTTP 502, 503, 504). Nothing that may have reached the server is sent twice unless it's a GET.
- **A Home Assistant ban says so.** When Home Assistant answers 403 (it banned the device's address after failed sign-ins), Lena says that, and how to lift it (`ip_bans.yaml`), instead of asking for a new token.
- **Each server's status.** Settings → Connections says under Open WebUI and Home Assistant how each answered its last check, and the wall display's bar shows a cloud with a line through it while one doesn't answer. Open WebUI isn't checked while Home Assistant's Assist answers.
- **On a TV, the connections stay ready and Home Assistant's commands arrive** whichever app is the home screen, as on a tablet that has Lena as its home screen. Android now says when the network comes back, so the wall display checks its connections at once instead of waiting for its next check.
- **A command from Home Assistant is never done twice.** The wall display now saves its place after each command, so an announcement or timer isn't repeated if the app closes partway through a batch.

### Development

- `tools/connection_check` checks the rules for trying failed requests again (`Retry.kt`), in Gitea's and GitHub's test and release workflows.

## [0.6.18] - 2026-11-12

### Android app

- **Set up from your phone.** The QR code now fills in every address and sign-in, not just Home Assistant: Open WebUI's address, sign-in address, email and password, Home Assistant's address and token (or its own sign-in, as before), your Gitea for updates, and the two motion sensors, picked from your Home Assistant's. It's the first item in Settings on every device. The page is never sent what's saved, what you type is encrypted on the phone with a key carried in the QR code (never sent over the network), nothing is saved until you press **Save** on the device, the first phone holds the page, and five guessed codes close it. Replaces Connect from your phone.
- **Camera mode.** Your Home Assistant's cameras on a TV, wall tablet or phone, in five views: **Show all** (a grid of still pictures), **Selected only**, **Spotlight select** (one live, full screen), **Spotlight on motion** (the camera that sees motion, live, until 30 seconds after it stops) and **Rotate** (each live in turn). Off unless turned on in **Settings → Cameras**, per device, with the cameras it may show switched on one by one; it runs only while it's open, and nothing pops up by itself. Built for UniFi Protect: a camera's streams count as one (the grid uses the low stream, the spotlight the high one) and its motion, person, vehicle and doorbell sensors are found on its own device. Live pictures are Home Assistant's WebRTC, with HLS and still pictures to fall back on. Opened from a **Cameras** card on the TV home, a button on the wall display's bar, Settings, or "show the cameras" ([Camera mode](docs/app/Cameras.md)).
- **Settings text, one name per thing.** It no longer says "this phone" on a TV or tablet, spells her screensaver one way, uses US spelling throughout and "and" instead of "&", and the two test buttons are both **Test connection**. A written standard ([Writing Settings text](docs/development/Settings-Text.md)), a check in `tools/check.py` and `tools/settings_text.py` (every item in Settings, for a read-through) keep it that way.


### Releases

- **GitHub catches up with Gitea's releases by itself.** Releases are made on Gitea and reach GitHub with the mirror's push every few hours, but GitHub starts nothing for the tags of a push that brings more than three at once, so several releases between two mirror pushes got no GitHub release. A new workflow (`.github/workflows/catch-up-releases.yml`) runs after each mirror push and every 6 hours, and starts GitHub's release workflow for each version with a tag but no release. Only the newest version is marked Latest, so the app always updates to it. Nothing changes in how you release ([Releasing](CONTRIBUTING.md#releasing)).
- **GitHub releases of a tag from Gitea no longer fail at the last step.** GitHub's release workflow built and signed the APK, then GitHub refused to create the release ("HTTP 403: Resource not accessible by integration"): it named the tag's commit, and GitHub refuses the workflow's token a release that names a commit other than main's newest. It now releases on the tag that's there. Started with Run workflow (as the catch-up does), it runs as it is on main and builds the code of the version's tag, so versions released before this fix get it too. To release the versions that failed (0.6.12 and later), run **Catch up releases** with **Also start again the versions whose release run failed** ticked; it starts three at a time, so run it twice for six.

### Development

- **A quieter build.** The app no longer uses what Android and Compose have deprecated (the old microphone permission callback, the old top bar colors and three left-to-right-only icons), so the build's warnings are the ones worth reading. `tools/check.py` reports the Python import rule as one line instead of a "PASS … isn't approved" line per import.

## [0.6.17] - 2026-11-09

### Android app

- **Her volume stays within limits, and no longer drifts to 0.** In quiet hours (before 8 AM, from 10 PM), a reply that started while the last was still being spoken lowered the volume again from the already lowered one, and the first to finish put back the wrong one, so a morning conversation could end with the device (a TV's whole sound, on a TV box) at nothing. Overlapping replies now share one change, the volume from before goes back once the last is spoken (and next time if she was closed mid-sentence), and a volume you change while she speaks stays.
- **Her quietest and her loudest.** Settings → Talking to Lena, under Adjust her volume: every volume change she makes (quiet hours, a noisy room, "speak more quietly" or "louder") stays between the two. Each kind of device has its own unless you choose: 20% to 100% on a phone or tablet, 40% to 100% on a TV. A device whose volume is fixed (left to the TV over HDMI) is left alone.

## [0.6.16] - 2026-11-08

### Android app

- **A TV home that fits the screen.** The TV home keeps inside the TV's safe area (TVs crop the picture's edges, which cut off the top), with a smaller clock and smaller cards, icons and text. **Talk to Lena**, the running timers, alarms and reminders, your Home Assistant dashboards and Lena's and the TV's settings now share one row, so the home is two rows: Lena, and Apps.
- **Choose which apps the TV home shows.** **Choose apps**, in the Apps row, lists every TV app: OK hides or shows one (it stays installed). It's the same list the tablet's Apps screen hides from.
- **Dark on a TV.** Lena's screens are always dark on Android TV, which has no dark mode of its own: Settings and the Home Assistant dashboards came up white. Home Assistant follows when its theme is left on the default (your profile → Theme → Auto).
- **Home Assistant dashboards with the remote.** On a TV, the arrows move between a dashboard's cards and buttons (down and right to the next, up and left to the one before; Home Assistant outlines the chosen one) and OK presses it; before, the arrows only scrolled the page. The dashboard and Lena's bar keep inside the TV's safe area too.

## [0.6.15] - 2026-11-08

### Android app

- **A TV home.** On Android TV, Lena's home screen is rows for the remote, over your photo slideshow: the time, weather and how she feels; **Talk to Lena** (chosen when the screen opens) with every running timer, alarm and reminder; your Home Assistant dashboards, each opening full screen (Back or Home returns to the rows); your TV apps, most used first, and All apps; and Lena's and the TV's settings. The tablet's bar over a dashboard was impractical with a remote.
- **Talk to Lena from a remote button.** The remote's microphone button always opens Google Assistant, so Lena has a second entry in the TV's apps, **Talk to Lena**, that opens her listening; put it on a customisable remote button (on a Shield, in Settings → Remotes & Accessories).
- **Connect from your phone says why a token fails.** A pasted token that didn't work always read as Home Assistant refusing it, even when the device simply couldn't reach Home Assistant. The page now says which: the token refused (401), Home Assistant not talking to the device at all (403, usually an IP ban after earlier failed sign-ins), or the address not found (Android before 12 can't look up `.local` names), its certificate not trusted on the device, or no connection; and the device's log has the details.
- **No more "Completing setup" after an update.** `tools/android-tv-home.sh --apply` also turns off Android TV's setup app, which otherwise took over the Home button whenever Lena was being updated and stayed on "Completing setup". Run it again to fix a TV stuck there; `--restore` turns it back on.

## [0.6.14] - 2026-11-08

### Android app

- **Connect Home Assistant from your phone.** No more typing a long-lived token with a TV remote: **Connect from your phone** (on the wall display before it's connected, and in Settings → Home Assistant) shows an address and its QR code. Your phone opens it on the same Wi-Fi, you sign in on your Home Assistant's own page, and Lena makes herself a long-lived token named after the device (and signs the first sign-in out). Pasting a token you've made works there too. The page is served only while the screen is open, behind a code shown on it. The QR code is drawn by Lena herself; there's no new library.
- **Stuck in Settings on a new wall display.** With Lena as the home screen but Home Assistant not set up yet (a tablet set up in that order, or one whose token didn't save), leaving Settings opened the home screen, which opened Settings again, so Back seemed to do nothing. The wall display now says what's missing instead, with **Settings** and **Apps** buttons, and opens your dashboards as soon as you come back from Settings with Home Assistant set up.

### Development

- The Gitea runner's app job retries Ubuntu's package servers (over IPv4, three tries) instead of failing the run on a short outage. `tools/pairing_check` checks Connect from your phone in every workflow that builds the app.

## [0.6.13] - 2026-11-08

### Android app

- **Android TV and the Nvidia Shield.** Lena installs on Android TV and Google TV boxes from Android 11 (she needed Android 16 before), and shows in the TV's apps with her own banner. There she's the wall display only: no chat or typing (a TV has no keyboard), and no settings that only make sense on a phone. See [Lena on Android TV](docs/app/Android-TV.md).
- **The remote.** Hold **OK** to talk (again to send, or to stop her talking); a short press still presses what's chosen. The remote's search button, on remotes that send one, talks too; **Menu** opens Settings; any button wakes the screensaver. The row the remote is on is outlined. Each button is logged once (Settings → Logs, "Remote"), to see what a remote sends.
- **Hearing through the remote's microphone.** On a TV, **Hearing you** offers **The TV's voice search**: the TV's own speech recognition, which hears through the remote. Phones keep the on-device recognizer.
- **The TV's home screen.** `tools/android-tv-home.sh` (from a computer with adb, once) turns the TV's own launcher off and makes Lena the home app, so the Home button opens her; `--restore` undoes it. Android TV has no setting for this.
- The Apps button lists and opens the TV's apps too.

### Wall display debloat

- **Nvidia Shield and Android TV.** `tools/wall-display-debloat.sh` recognises an Android TV and keeps what it needs on top of the usual list: the TV's voice search (Lena hears you through it), keyboard, remote service, Settings and launcher, the device keys streaming apps may check, and on a Shield, Shield Accessories, its button hooks and its updates. Apps installed on top stay on a TV unless you add `--apps`.
- **Over the network.** `--connect <IP>[:<port>]` (both scripts) connects with adb first and waits for the device's "Allow debugging?" prompt: a Shield's Network debugging, or a tablet's Wireless debugging. The suggested commands and the log carry the address, and log names no longer contain a ":" (not allowed in Windows file names).

### Development

- `minSdk` is now 30 (Android 11); `targetSdk` and `compileSdk` stay 36. Newer calls are behind version checks (`Compat.kt`, or a plain Android version check where it's used once), and release builds fail on any that isn't (lint's NewApi is fatal). Below Android 12 the orb look darkens instead of blurring and the glow uses a standard corner; below Android 13 Settings has no "Add the Quick Settings tile" button (Quick Settings' own edit button adds it). The APK also carries the wake word's 32-bit ARM code, for TV boxes that run 32-bit Android.

## [0.6.12] - 2026-11-08

### Android app

- **Updates from your own Gitea.** Settings → Software version → Updates → **Where updates come from**: type your Gitea's address and account (`https://gitea.example.com/you`), or the repository's address, and Lena checks and downloads her releases there instead of GitHub, with the same checks (`SHA256SUMS`, that it's Lena and newer, and signed with your key). The repository must be visible without signing in; empty the box to go back to GitHub.

### Development

- **Tested and released on Gitea first, without GitHub.** The project lives on Gitea, which push-mirrors to GitHub. `.gitea/workflows/test.yml` runs every test on each push and pull request, and `.gitea/workflows/release.yml` (Run workflow with a version, or a pushed `v*.*.*` tag) runs them again, then builds, signs, checks and publishes the APK as the Gitea release. They use no GitHub actions and download nothing from GitHub: jobs run in Docker Hub images (Python, and the official Gradle image with Google's Android SDK), and get the code from Gitea with git.
- **GitHub's release follows from the mirrored tag.** `.github/workflows/release.yml` publishes the same release on GitHub when Gitea's mirror pushes the tag (or from its own Run workflow, which now takes the version); `build.yml` only makes test builds.
- **Shared release scripts** in `scripts/`: `release_notes.py` checks the tag against every part's version (now including the voice bridge's) and the changelog, and writes the notes (install steps, then the changelog section, linking to GitHub); `check_apk.py` refuses an APK that's debug-signed, of another version or missing from `SHA256SUMS`; `publish_gitea_release.py` publishes on Gitea. The build and Home Assistant test steps are scripts too, so every runner does the same. `tests/test_release.py` tests the release scripts, including against a fake Gitea, and `tools/check.py` runs it.
- How to release is in [CONTRIBUTING](CONTRIBUTING.md#releasing).

## [0.6.11] - 2026-11-07

### Android app

- **Fixed: after the wake word she never stopped listening.** Through the wake word's microphone the recognizer never decides by itself that you've finished, so Lena does: once your words stop changing for a moment (or nothing's said for 7 seconds), the sound ends and the recognizer gives its result.
- **Choosing Hearing you → On this phone again** gives a recognizer that wasn't answering another chance at once, instead of a day later (after putting back speech packages a debloat removed, say).

### Home Assistant integration

- **Fixed: Optimize memory saying "The answer wasn't a list of memory lines".** The AI Task came back empty (Home Assistant's Ollama returns nothing when the model's context window is too small for her memory, or a thinking model spends the answer thinking). She now asks again for plain text, then through her conversation agent for alerts if one is chosen, and if all come back empty, says so and what to try.

### Wall display debloat

- **Keeps Android System Intelligence, Private Compute Services and its settings overlay.** On a Galaxy Tab A9+, removing them left the on-device speech recognizer never getting ready ("Couldn't hear you, error 11"). If you ran an earlier version, put them back with `adb shell cmd package install-existing --user 0 com.google.android.as` (and `com.google.android.as.oss`, `com.google.android.overlay.gmsconfig.asi`) and restart the tablet.

## [0.6.10] - 2026-11-07

### Android app

- **Fixed: "Couldn't hear you (error 11)" on some tablets** (the Galaxy Tab A9+). Its speech recognizer never gets ready: the microphone sat off for several seconds while Lena tried again, then gave up. She now waits less, and when the recognizer never gets ready she hears you another way at once (your server's speech-to-text, or else Home Assistant's) and keeps using that for a day.
- **Hearing you: Home Assistant**, a third choice under Settings → Talking to Lena → How she looks and sounds: Home Assistant's own speech-to-text (Whisper, Speech-to-Phrase, Cloud; pick one or it uses the first), the way a Voice satellite hears. It also works in Assist mode, where there's no Open WebUI.
- **A display is an Assist satellite** (see below): Home Assistant's timers asked through it show and ring on it (a copy that rings even if the connection drops; cancelling it here cancels it there), Home Assistant's announcements play on it (the chime, then her voice saying the message, or the sound sent), a conversation Home Assistant starts listens for your answer and carries it on, and the wake word chosen on the satellite's page is the one it listens for. On a satellite display, simple timer requests now go to Home Assistant instead of being kept on the tablet; alarms are still hers.

### Home Assistant integration

- **Each Lena display is an Assist satellite** (`assist_satellite.<display>`), Home Assistant's own voice-assistant device: `assist_satellite.announce`, `assist_satellite.start_conversation` and Assist's broadcast reach it, Home Assistant's timers work for it, and its page lists the app's wake words. It replaces the Announcement event entity from 0.6.8, which is removed.
- **Timers are Home Assistant's own.** In Assist, she uses Home Assistant's timer tools for the display; `lena.set_timer`, `lena.cancel_timer` and `lena.list_timers` (for Open WebUI and automations) use its timer intents too. Her own tools now cover alarms and reminders (`cancel_alarm_or_reminder`, `list_alarms_and_reminders`), which Home Assistant doesn't have.
- **Fixed: Optimize memory saying "The answer had no JSON".** The AI Task is now asked for a structured answer (a list of lines, which Home Assistant checks), and an answer in text anyway is still read if it lists the lines.
- `lena.announce` still works by room name and needs no text-to-speech engine; it now plays the announcement chime first.

## [0.6.9] - 2026-11-07

### Android app

- **Fixed: the microphone going off after the wake word.** Hearing her name used to close the microphone, then the sheet opened it again a second or two later, so what you said straight after her name was lost and sometimes the microphone was still busy. Now the wake word keeps recording and hands the sound straight to the listening sheet (to the phone's recognizer, or your server's speech-to-text), so she hears you from the moment she wakes. If the recognizer can't take it, it opens the microphone itself as before.
- **Fixed: the screensaver coming on while she's still thinking.** "Busy" was one flag shared by every sheet, so a sheet closing just as a new one opened (the wake word right after a conversation) cleared it for the new one, which then thought for minutes with the screensaver counting down. Each screen now marks itself busy, and Lena's own chat in Assist mode counts as busy while it waits for an answer.
- **Fixed: the wall display stuck on the sheet.** A touch on the sheet stopped it closing by itself for good, and an answer or a voice that never finished kept it up forever. On the wall display the sheet now always goes back once no one has touched any Lena screen for a minute and she's done, and it gives up on itself if she's been listening, thinking or speaking far longer than she ever should.
- **Optimize memory** in Settings → Software version → Development: runs her memory tidy now instead of waiting for her weekly one, shows exactly what changed, with **Undo**.
- **Reminders**, set by her tools: said on the display at the time (after a chime), or shown with one chime when Lena isn't on screen. Timers, alarms and reminders her tools set ring on the display you asked (or the room you named).
- **Her volume:** she can change it when you ask ("speak more quietly"). With **Adjust her volume** (Settings → Talking to Lena → How she looks and sounds, on by default) she also speaks more quietly before 8 AM and after 10 PM, and louder when the room is noisy (measured by the wake word, which is already listening), then the volume goes back to where it was.
- **Speak through a Home Assistant speaker:** Settings → Connections → Home Assistant → **Speak through** sends everything she says to a speaker in Home Assistant, with the text-to-speech voice you choose there (Piper, say). If it fails, the tablet speaks instead.
- **Updates need no setup:** the repository is public, so Settings → Software version → Updates checks Lena's releases without a repository name or a GitHub token. A token saved before is deleted.
- **"Her voice follows her mood" is off by default** for new installs and Return to defaults.
- **Speaking first:** pick a motion sensor under Settings → Wall display → Screensaver → **Speaking first** (it can differ from the one that wakes the screen, so a photo frame can stay a photo frame). When it sees someone come in, she gives a short morning briefing once a day (the weather from your own station, today's calendar, trash day, anything that needs attention), and mentions a worry at home once, never more than once every half hour.

### Home Assistant integration

- **New tools for her, in Assist and Open WebUI alike:** `set_timer`, `set_alarm`, `set_reminder` (at a time or after a while), `cancel_timer` and `list_timers` (from what each display reports), `set_volume`, `announce` (the intercom: "tell the kitchen dinner's ready", optionally listening there for an answer), `update_fact` (corrects a memory in place instead of adding a second one), and `house_history` (when something last happened, how long it lasted, what happened today, from Home Assistant's history, only for what's exposed to Assist). Several in one sentence work: each is its own call. The same are actions (`lena.set_timer` and the rest) for automations and Open WebUI.
- **Displays sync** with `POST /api/lena/display/sync`: they collect what her tools asked of them and report what's set and their volume. Commands not collected within 15 minutes are dropped.
- **Speaking first** (`POST /api/lena/display/briefing`): decides whether a display should say something as someone comes in: the morning briefing once a day per display (from her morning time until noon), a worry once, nothing within half an hour of the last time. Written in her words by her alert agent or Home Assistant's AI Task, or plainly from the facts. What's been said survives restarts.
- **Your weather station:** Configure → **Your weather station** takes your own sensors (an Ecowitt in the backyard). She uses them for what it's like outside right now, before any forecast service, in conversations and her briefing.
- `lena.announce` also takes a **room**.

### Open WebUI

- **The tool** has the new abilities too (timers, alarms, reminders, volume, the intercom, correcting a memory, the house's history). The Lena app tells it which display is asking (`{{LENA_DISPLAY}}`), so timers and reminders ring where you asked. Paste the new version over the old one.

## [0.6.8] - 2026-11-04

### Android app

- **Fixed: nothing heard after the wake word** (since 0.6.7). The fix for "error 10" kept one speech recognizer for the whole app; when Android restarted its speech service while the tablet sat idle, that recognizer never answered again. Each sheet has its own recognizer again, still with the pause between sessions and the retry that keep error 10 away, and a session that doesn't get ready within a few seconds is given up (once more with a new recognizer, then your server's speech-to-text) instead of leaving her listening to nothing.
- **One app again, with the Chat | Home transitions you had:** the dashboards are back in the same task as your chats (0.6.7 gave them their own, which showed Lena twice in Recents). Home still comes up at once: its page is now kept when the screen closes and handed to the next one, so Home Assistant isn't loaded again.
- **Settings:** **Updates** is no longer a row of its own. Tap **Software version** (it looks the same) for a hidden **Development** page with **Updates**, **Logs** and **Return to defaults**. Pages now scroll from anywhere on the screen, side margins included.
- **Apps:** also at the bottom of your chats' menu, as its third button. Apps (there, in Home Assistant's menu and on the dashboards' bar) now shows only on the wall display, where there's no launcher. Its pencil chooses which apps it lists; hidden apps only leave Lena's list.
- **Scheduled prompts go into Assistant Lena** by default, the chat talking to her uses. Ones you made before with no chat named move there too; empty the field for a chat of its own each time.
- **Assist mode works without Open WebUI.** With **Who answers** set to Home Assistant Assist, the chat screen is now Lena's own: one conversation kept on this device where you type to her or tap the mic, and where everything you ask her (spoken, typed, quick and scheduled prompts) is kept with her full answer. A scheduled prompt's notification opens it. **New conversation** starts afresh. Settings that are only about Open WebUI step aside in this mode (its connection, the model, the chat screen's Open WebUI options, reply notifications, a schedule's chat, "your server" for hearing and voice), Memory shows only her own memory, and Open WebUI doesn't need to be set up at all.
- **Lena's own timers and alarms.** Ask her: "set a 10 minute pasta timer", "timer for an hour and a half", "wake me up at 6:45", "set an alarm for 7 pm", "how long is left?", "when is my alarm?", "cancel the pasta timer", "cancel all alarms". She handles these herself, at once, on the device (they don't go to Open WebUI or Assist, and work without a connection). They ring with the alarm sound on Android's alarm clock, so on time even while the tablet sleeps and again after a restart, with a full-screen **Stop** (and **Snooze** for alarms) that also shows over the lock screen; they stop by themselves after 10 minutes. The next one counts down on the dashboards' bar and the screensaver; tap it, or Settings → Device customization → **Alarms & timers**, to see them all, cancel one, or set a quick timer or an alarm by hand.
- **Say "stop"**, like Home Assistant Voice: to a timer or alarm that's ringing, or while she's speaking (with the wake word on).
- **Room-aware, like Home Assistant Voice:** with the Lena integration, the app registers as a display (a device under Lena in Home Assistant) that you put in a room. Assist then hears which display a question came from, so "turn on the lights" means that room's; with Open WebUI she's told the room. Music asked for without a room plays on the room's speaker (Music Assistant's first), or on the one you choose in Settings → Connections → Home Assistant → **Music plays on**; name another room or the whole home and she finds the speakers there.
- **Announcements:** a wall display says what Home Assistant's new `lena.announce` action sends it, and listens for an answer if asked.
- **More wake words:** Home Assistant's standard ones, **Okay Nabu**, **Hey Mycroft** and **Alexa**, and its experimental **Hey Home Assistant**, beside Hey Lena, Lena and Hey Jarvis (Settings → Talking to Lena → Wake word → Her name). They're the microWakeWord models Home Assistant Voice runs, Apache 2.0.

### Home Assistant integration

- **Displays:** each Lena app registers itself (`POST /api/lena/display`) as a device under Lena. Put it in a room in Home Assistant and it becomes room-aware: Assist hears which display a question came from, and the app learns the room's speakers. Displays you no longer use can be deleted.
- **She tidies her own memory:** every 7 days by default, at bedtime, with Home Assistant's AI Task: she combines lines about the same thing, clarifies vague ones, and ticks off outdated ones (never more than half at once, never lines you ticked off). A notification says what changed, and **Lena: Undo memory tidy** puts it back. **Lena: Tidy memory** runs it now; Configure sets how often (0 never) and which AI Task.
- **`lena.announce`:** says a message on chosen displays, or all of them, optionally listening for an answer afterwards. Each display has an **Announcement** event entity that fires with it, usable in automations too.

## [0.6.7] - 2026-11-04

### Android app

- **New defaults** (asked for in the defaults file): the wake word is **Lena**, listens **Whenever Lena is open**, with **Fewer false starts**; **Her voice follows her mood** is on; **Reply notifications** are off. Only new installs and **Return to defaults** use them.
- **Fixed "Couldn't hear you (error 10)"** after the wake word or the assistant button. Android limits how many speech sessions an app may have open; Lena made a new recognizer for every sheet and started each session before the last had closed. Now one recognizer serves the whole app, a session waits for the last to close, a busy recognizer gets a moment and another try, and the sheet waits for the wake word to let go of the microphone.
- **Connections kept ready:** a request whose connection dropped (Wi-Fi reconnecting as the screen wakes, a connection the server closed while idle) waits for the network and tries again, where that can't send anything twice. Opening the sheet checks Open WebUI and Home Assistant while you talk, signing in again by herself if needed, and asking waits for that check. The wall display checks every few minutes, and when it wakes.
- **The Home dashboard loads once:** the dashboards now have their own task, so switching **Chat | Home** brings the other screen forward instead of destroying it, and Home Assistant no longer starts from scratch each time. Back on the dashboards (when it isn't the home screen) goes back to where you were and keeps them loaded. Lena's page script also looks at the page less often when nothing's changing, and not at all while it's hidden.
- **Return to defaults keeps "Listen for her name"**: switching the microphone on or off is never a reset's call. The defaults file marks the settings Return to defaults leaves alone.

### Home Assistant integration

- **Installs with HACS, and with Home Assistant 2026.11's Marketplace** (HACS built in): the integration moved to `custom_components/lena` at the repository's root, where they look for it, with a `hacs.json`. Released versions only. Copying the folder by hand still works the same. The integration's tests now also run Home Assistant's own checks (hassfest) and HACS's, and report anything Home Assistant says Lena should change.

### Project

- **`tools/wall-display-debloat.sh`** strips a Samsung tablet down to a Lena wall display from a computer with adb: it keeps Lena, the Play Store, Firefox, Calculator, Clock, My Files and Settings (edit the list to keep yours) and what they need, and removes every other Samsung, Google, carrier and preinstalled app it knows to be safe to remove. It previews first, logs what it removes, and `--restore` puts it all back. Its package lists come from the Universal Android Debloater Next Generation project; `tools/debloat_lists.py` updates them. See [Preparing a tablet for the wall display](docs/app/Wall-Display-Tablet.md).

## [0.6.6] - 2026-11-02

### Android app

- **Who answers** (Settings → Connections): Open WebUI, as before, or **Home Assistant Assist**. With Assist, everything that asks her goes to Home Assistant's conversation agent: the sheet however it's opened (assistant gesture, wake word, tile, widget, quick prompts, sharing) and scheduled prompts. Pick the agent, or leave it to Home Assistant. Talking to her continues one Assist conversation; **New conversation** starts another. Assist takes words only (no photos), waits for you to unlock before answering from the lock screen (it can control your home), and its answers aren't saved to your chats: they're on the sheet, or in a scheduled prompt's notification. The chats screen is still Open WebUI's.
- **The wall display's screensaver on every screen:** when Lena is the device's home screen, the screensaver now comes on after **Screen saver after** without a touch whichever screen is showing (the dashboards, your chats, All chats, Memory, Settings, Logs), on one clock shared by all of them. A touch on it always shows the dashboard. The screen never goes dark in this mode, on any screen.
- **Back from your chats after** still takes you back to the dashboards on its own timer, but no longer straight to the screensaver: that keeps its own time, so whichever is shorter comes first.

- **New defaults** (asked for in the defaults file): **Screen saver after** 2 minutes (was 5), and **Each photo for** 1 minute (was 15 seconds). Only new installs and **Return to defaults** use them; what you've already picked stays.

### Project

- **Default settings in an env file:** `adjustments/defaults.csv` is now `adjustments/defaults.env`, which is easier to edit on GitHub. Each setting has a few comment lines (where it is in Settings, its possible values, its current default) and a `NAME=` line: type the new value after the `=` and commit. It's applied before the next build as before (`python3 tools/defaults.py apply`), and a value it can't read is listed in the build's summary. Capitals and a stray plural ("1 minutes") don't matter. **Who answers** has a default there too.

## [0.6.5] - 2026-11-02

### Android app (wall display)

- **Apps and Settings moved to Home Assistant's menu:** they're now rows at the bottom of Home Assistant's sidebar (**Apps** and **Lena settings**), in its own style, so Lena's bar has more room. If a Home Assistant update ever stops them being added, they come back to the bar by themselves.
- **Calendar, To-do and Activity fit again:** their header was hidden but the page stayed below an empty gap. The page now moves up into the space, as on the other dashboards (newer Home Assistant frontends place the page differently from older ones; both work).
- **Apps through the Ingress Proxy** (Music Assistant and the like) no longer show the proxy's own toolbar under Lena's bar.

## [0.6.4] - 2026-11-02

### Android app

- **No more giving up while she thinks.** The wall display's screensaver and the return from your chats now wait while you're talking to her (listening, thinking or speaking) and start counting again once she's done, so a long think no longer ends in the screensaver. Following her answer is also more patient: a dropped connection mid-think is retried for about half a minute, and an answer with no words yet isn't mistaken for a finished one.

### Project

- **Default settings in one spreadsheet:** `adjustments/defaults.csv` lists every setting that has a default, with four columns: the setting (as it's named in Settings), **Change to**, its possible values, and the current default. Fill in **Change to** and commit; before the next build it's checked and applied (`python3 tools/defaults.py apply`) into the app's `Defaults.kt`, which is now the only place the app takes its defaults from. Checks fail and releases won't publish while a change is waiting. This replaces the adjustment template from 0.6.3.

## [0.6.3] - 2026-11-02

No longer called a beta: versions are plain numbers from here on (still below 1.0, so settings may still change).

### Android app

- **Return to defaults** (Settings → About): timings, the wake word, how she looks and sounds, the chat screen, notifications and the screensaver's options go back to how a new install starts. Your connections, model and context size, dashboards and motion sensor, the screensaver's album, your quick and scheduled prompts and your order of pinned chats and folders are kept.
- **Refresh all connections** (Settings → Connections) checks Open WebUI and Home Assistant and reloads your chats and dashboards when you go back to them. It replaces the Reload buttons in the menu and on the wall display.
- **More room at the top:** Lena's logo is no longer in the top bar (it's in the menu).
- **Folders look like chats:** in All chats (and the menu) a folder is a row like the chats around it, in your list style, with a folder icon.
- **Any screen size:** for foldables' outer and inner screens, her clock, the photo frame's clock and the orb shrink on a narrow screen, the menu is never wider than the screen allows, Settings, All chats and Memory & knowledge stay a readable width on a wide screen, and the wall display's bar folds Apps and Settings into a ⋮ menu (and leaves out the time and her mood's words) when it's narrow.

### Project

- **Adjustments:** a template for change requests in `adjustments/` (replaced in 0.6.4 by `adjustments/defaults.csv`).

## [0.6.2-beta] - 2026-11-02

### Android app

- **Settings, regrouped:** back to rows that each open their own page, in new sections. **Connections** (Open WebUI, Home Assistant, and Model, which now also holds the Assistant Lena conversation and her context size), **Wall display** (make it the home screen, make it the screensaver, Screensaver, Dashboards), **Talking to Lena** (make Lena your digital assistant, Wake word, How she looks and sounds, Interacting with Lena), **Chat screen configuration**, **Device customization** (Notifications, Widgets & tile, Quick prompts, Scheduled prompts) and **About** (Updates, Logs, software version). Search stays at the top. Rows that open Android's own settings say whether Lena is already set there.
- **Wake word everywhere:** it can now listen whenever Lena is open, your chats too, not only on the wall display (Wake word → Listens).
- "Start the wall display" is gone from Settings: the Home switch opens the dashboards.

## [0.6.1-beta] - 2026-11-02

### Android app

- **Search is back in the menu.** Results show as many as fit; **See all results** opens them all in All chats.
- **Your own order** for pinned chats and folders: the Reorder button on their headings in the menu, with up and down arrows. Kept on the phone (Open WebUI keeps no order) and used in All chats too.
- **Dashboard mode is the home screen.** Only when Lena's wall display is the device's home screen are the dashboards and your chats full screen, and only then does the screen saver start by itself (and your chats go back to it when left alone). Otherwise Home is a normal screen. The Chat | Home switch keeps the same view both ways.
- **Compact settings:** categories fold open with a summary of how they're set, and a setting with several choices shows only the current one; tap it for the list. How she looks and the model are picked in the main list, and the wall display's rows sit in its category.

## [0.6.0-beta] - 2026-11-02

### Home Assistant integration and Open WebUI

- **Calendar events work.** Home Assistant's own tools can only read calendars, so asking Lena to add an event had nothing to use. She now has `add_calendar_event`, which adds it with Home Assistant's `calendar.create_event`: in Home Assistant's voice assistant (her tool, through the Lena choice) and in Open WebUI and the app (the Lena tool, through the new `lena.add_event` action). It works with calendars exposed to Assist that take new events, in the house's time zone; all-day events take their last day, timed ones last an hour unless given an end, and a mistake comes back as a reason she can act on instead of a false "done". Update the Lena tool in Open WebUI to get it.

### Android app

- **Chat | Home:** Lena's logo and a switch between your chats and your Home Assistant dashboards now sit at the top left of both screens, in place of the model menu and the wall display's Chats button. (Pick a model for one chat with Open WebUI's own menus on; Settings → Model still sets the default.)
- **A new drawer:** pinned chats, your Open WebUI folders (tap to open or close) and recent chats, as many as fit, without scrolling. **View all chats** opens a page with every pinned chat, every folder and your whole history, with search, in your chosen list style.
- **Folders:** long-press any chat to **move it to a folder** (or out of one, or into a new one), as well as pin, rename and delete it. In All chats, make, rename and delete folders (deleting keeps the chats).
- **No more calls:** the call button, the sheet's Voice call, the widget's call button, the Voice call shortcut and the assistant gesture's call choice are gone, and Open WebUI's own call button is hidden in the app. The Quick Settings tile is now **Talk to Lena**.
- **A new look for Open WebUI's pages** in the app, in the spirit of Claude.ai: warm off-white and charcoal, a clay accent, your messages in a soft bubble and her replies in a serif, in light and dark mode. Settings → Chat screen → **Lena's look** turns it off.
- **Settings, reorganised:** a **Search settings** box finds any setting by name or by what it's about, and the list is now in sections by what you're doing: Connections, Talking to Lena, Chats, Prompts, This phone, Wall display and About. Appearance is split into **How she looks** (talking to Lena) and **Chat screen** (Lena's look, Open WebUI's own menus, the Chat | Home switch, pinned chats and folders in the menu, the All chats style). Reply notifications and house alerts share a new **Notifications** page.

## [0.5.2-beta] - 2026-11-02

### Android app

- **Wall display:** Lena's page script and sign-in bridge now stay out of everything on Home Assistant's address that isn't Home Assistant's own frontend in the top frame. Apps proxied through Home Assistant (add-on ingress or the Ingress Proxy integration, such as Music Assistant or Zigbee2MQTT) and iframe cards no longer get Lena's sign-in hooks, and an app opened as the whole page through a "new window" link can't ask the app for the Home Assistant token. Their script errors also stay out of Lena's log.
- **Main screen:** the style that hides Open WebUI's header now applies to the top frame only, so artifacts and previews shown with Open WebUI's "allow same origin" setting keep their own navigation.

### Releases

- Releases are titled with the plain version number, for example **v0.5.2**.

## [0.5.1-beta] - 2026-11-01

### Android app

- **Notes in Memory & knowledge:** a Notes tab for your Open WebUI notes, the same ones as in the browser. Search them, write a new one, change a note's title and text (Markdown), pin or unpin it, or delete it. A note changed in the browser while it was open here isn't overwritten: the app says so, and saving again is your choice. Notes with several pages, and notes shared with you to read only, open read-only (pin works for both).
- When Open WebUI turns a request down because your account isn't allowed to use a feature, the app now says that instead of asking you to sign in (Open WebUI answers both the same way, so the app checks the session first).

## [0.5.0-beta] - 2026-11-01

**V0.5.0 Beta**: the first public release. Lena is a Jarvis-style assistant that runs on your own hardware: one character, with feelings that change for real reasons, in Home Assistant's voice assistant, Open WebUI and an Android app.

### Her character (`ollama/Modelfile`)

- One personality everywhere, built into the Ollama model (Gemma 4 12B by default), so every app gets the same Lena whatever instructions it adds.
- Rules for running the house: report only what actually happened, act on every part of a request, confirm before opening the house to the outside, use friendly names.
- Finding devices reliably: exact names from her context, or by kind and room; tool inputs exactly as each tool defines them.
- Short spoken replies for voice, light formatting when typed; time-of-day awareness; no drafting loops while thinking, and a cap on runaway replies.

### Home Assistant integration (`home-assistant/custom_components/lena`)

- Her **mood, energy and moments** as select entities, changed by her day, the weather (day and night aware), people coming and going, worries in the house and how she's treated, each with a reason that's kept true.
- **Shared memory** as a to-do list, used by voice, Open WebUI and the app alike.
- An **LLM API** with her context and tools (remember, forget, record a feeling) for any conversation agent.
- `/api/lena/context` for Open WebUI and the app: the time said plainly (part of day, light or dark, next sunrise or sunset), who's home, her feelings, her memory and, on request, the exact names of the devices exposed to Assist, by room.
- `/api/lena/media` for the app's photo frame, including Immich albums through Home Assistant's media.
- **Alerts** to your phones through the companion app when something worries her, optionally written in her own words, with an all-clear.
- Configured entirely in the UI; tested against Home Assistant 2026.9 and the latest release.

### Open WebUI (`open-webui/`)

- A filter that adds her current context from Home Assistant to every chat with her, cached for a minute.
- A tool to remember, forget and record how something made her feel.

### Android app (`android/`, Android 16)

- **Your Open WebUI in a native shell:** a drawer with search, pinned chats (with View all) and your chats in six list styles; pin, rename and delete by long-press; Memory & knowledge.
- **Talking to Lena** over any app, already listening: six looks (Orb by default), on-device or server speech-to-text, your server's or the phone's voice, follow-up listening, photos, and an optional private lock-screen mode. It always continues one chat, "Assistant Lena".
- **Sign in by herself:** when Open WebUI ends the session (for example on restart), the app can sign in again with details kept encrypted on the phone.
- **Wall display** for a tablet: your Home Assistant dashboards with one combined bar (menu, views, weather, her mood, chats, reload, apps, settings), a screen saver showing her clock or a photo frame (smart, face-aware framing), Android's screen saver, motion wake-up, and a return to the screen saver after your chats are left alone.
- **Wake word** on the device: "Hey Lena" (default), "Lena" or "Hey Jarvis", with ESPHome-style settling, a voice check against false starts and a sensitivity setting.
- **Scheduled prompts** with names, optional shared chats, many repeat patterns, and the prompt kept out of the chat if you like.
- House alerts, a widget, a Quick Settings tile, quick prompts, share-to-Lena and "Lena finished" notifications.
- **Updates** from GitHub releases inside the app, checked against `SHA256SUMS` and your signing key, with Re-download and install.
- **Logs** in Settings, with secrets redacted.

### Voice (`voice/`)

- A bridge that gives Open WebUI and the app your Piper voices and Whisper speech-to-text over Wyoming, and an example Piper container.

### Known limitations

- Beta: expect rough edges, and settings that may change before 1.0.
- The wall display hides Home Assistant's own header by reaching into its page; a frontend update can bring the header back until the app catches up. Nothing breaks.
- Signing in by herself can't do single sign-on (Authentik, Google and the like).
- The wake word models have their own licences; see [Third-party notices](THIRD_PARTY_NOTICES.md).
