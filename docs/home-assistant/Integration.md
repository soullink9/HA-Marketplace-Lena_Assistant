# The Lena integration

[← Back to Home Assistant installation](Installation.md)

What the integration creates, what she's told, and what else can use it. Everything lives in `custom_components/lena`.

## What it creates

| | Name | Notes |
|---|---|---|
| Dropdown | `select.lena_mood` | Her mood. Attributes: `reason`, `since`. Set it by hand and the old reason is cleared. |
| Dropdown | `select.lena_energy` | Her energy. |
| Dropdown | `select.lena_moment` | Her reaction to something that just happened, or **Nothing**. Attributes: `reason`, `since`. Fades on its own. |
| To-do list | `todo.lena_memory` | Her memory. Add, edit, reorder and delete items like any to-do list. Tick one off to retire it; she only uses open items. An item's due date is when she asks how it went; its description says who it's about. |
| To-do list | `todo.lena_ideas` | What she'd do around the house by herself (Configure → What she does on her own → **Thinking for herself**), newest first, up to 100: each idea with when, why, and whether she'd have done it or what held her back. Only for reading. A diagnostic entity (under the device's **Diagnostic** section), so it isn't exposed to Assist. |
| Sensor | `sensor.lena_spoke_first` | How many times she's spoken first today. Attributes: `recent`, what she last said, where and when, and what she'd seen if she [looked first](#why-she-said-nothing); `kept_quiet`, the last 10 times she kept something to herself, with the room, the time, why, and how many looks she took and how long one lasted. A diagnostic entity (under the device's **Diagnostic** section). |
| Sensor | `sensor.lena_routines` | The habits she's learned (Configure → Worries and alerts → **Habits to watch**), each with its usual time, or "not regular yet". A diagnostic entity. |
| Sensor | `sensor.lena_taken_over` | How many of the household's daily habits she does herself now ([Taking over](#taking-over)), with each one and when ("turn on Kitchen light at 30%": "around 9:30 PM on weekdays"), and what she looks after on her own and whether she does. A diagnostic entity. |
| Sensor | `sensor.lena_thoughts` | How many ideas of her own she had about the house today (Configure → What she does on her own → **Thinking for herself**). Attributes: `mode`, `looked_today` and `recent`, her latest 20 ideas; they're easier to read on the to-do list `todo.lena_ideas`. A diagnostic entity. |
| Sensor | `sensor.lena_unusual` | How many things in the house aren't like usual right now ([Not like usual](#not-like-usual)). Attributes: `learning` ("day 9 of 14", or "done"), `watching` (how many doors, movement sensors and temperatures she knows, what's always on, and which meters), `recent`, what she noticed lately, and `thats_normal`, what she was told not to mention. A diagnostic entity. |
| Switch | `switch.lena_do_not_disturb` | While on, she doesn't speak first (worries still reach the alert phones, and an [emergency](#emergencies) every room). |
| Action | `lena.remember` | Saves a memory: the fact, and optionally who it's `about` (a person or someone in the household), a `follow_up` date to ask how it went, its `kind` (fact, plan, or hers: her own opinion or running joke) and `by` (who told her). For your own automations. |
| Action | `lena.feel` | Sets her moment, with a reason. For your own automations. |
| Action | `lena.add_event` | Adds an event to a calendar with Home Assistant's `calendar.create_event`: a calendar's name, a title, a start (`2026-11-14` for all day, `2026-11-14T15:30` at a time), and optionally an end, a location and a description. Returns what was added. |
| Action | `lena.announce` | Says a message on Lena's displays, like Home Assistant Voice's announcements: choose displays (if none, one in every room: [Several displays in one room](#several-displays-in-one-room)), the message, and **Listen for an answer** to have her listen afterwards. |
| Action | `lena.snooze_worries` | For a while (`minutes`, up to a day), a worry doesn't worry her: no banner on the displays, no phone alert, and opening, closing, locking and unlocking it don't bring it back, as when people working on the house come and go. Without `entity_id`, it snoozes what's worrying her right now (the Snooze button on a display's banner does this). If it's still open, unlocked or on when the time is up, she's worried again and the phones are told; `minutes: 0` ends a snooze now. Other worries still count. Snoozes are kept over a restart. People may snooze only if they may use Lena (an admin, or chosen under **Who may use Lena**); automations may. Returns what's snoozed until when. |
| Action | `lena.start_conversation` | She starts a conversation on one display now (`room` or `device_id`), and it listens for the answer. Returns what she `said` ([Starting a conversation](#starting-a-conversation)). |
| Action | `lena.call_for_help` | Someone needs help now: she calls everyone, in every room and on every phone ([Emergencies](#emergencies)). Optionally who it is (`person`) and where (`room`). For a panic button, or a watch that notices a fall. |
| Action | `lena.answer_emergency` | Answers her during an emergency: `answer` is `okay`, `need_help` or `false_alarm`, or `text` is what someone said. The displays' buttons use it. |
| Action | `lena.rehearse_emergency` | Rehearses an emergency (`kind`, `room`), and answers with whom she'd reach and what's missing ([Rehearse it](#rehearse-it)). |
| Event | `lena_kept_quiet` | She had something to say when something moved, and kept it to herself: `message` with why ([Why she said nothing](#why-she-said-nothing)) and the display's `device_id`. |
| Event | `lena_emergency` | An emergency or a rehearsal starting, being answered, ending or being a false alarm: `status` (`started`, `answered`, `over`, `false_alarm`), `kind`, `what` and `rehearsal`. |
| Action | `lena.tidy_memory`, `lena.undo_memory_tidy` | She tidies her memory now (combining, clarifying, retiring outdated lines; see [Memory](Memory.md)) and says what changed; undo puts it back as it was. She also tidies on her own, once a week. |
| Device | Each Lena display | Every Lena app with Home Assistant set up registers itself as a device under Lena, named after the tablet or phone. Put it in a room (its **Area**) and it's room-aware. Delete one you no longer use. |
| Assist satellite | `assist_satellite.<display>` | Each display as Home Assistant's own voice-assistant device, like a Voice Preview Edition: `assist_satellite.announce` and `start_conversation`, Home Assistant's broadcast, its timers, and the wake word choice all reach the tablet. A wall display's satellite is **unavailable** while the display isn't syncing ([below](#when-a-display-is-unavailable)). |
| AI choice | **Lena** under *Control Home Assistant* | Her character, her context and her own tools. Tick it beside Home Assistant's **Device control**, which brings your devices and the tools to control them; Lena doesn't copy any of that. |
| Conversation agent | **Lena**, on your llama.cpp server | Made when you set up her voice assistant, with her settings (see [Installation](Installation.md#3-add-lena)). |
| Conversation agent | **Lena Talking**, `conversation.lena_talking` | Answers what's said to her out loud, as the agent above does but without the model thinking first ([Quick answers](#quick-answers)). |
| Text-to-speech | **Lena Voice**, `tts.lena_voice` | Her voice with feeling, only while an expressive engine is chosen (Configure → **Her voice**). Option `feeling`: `usual`, `bright`, `soft`, `sleepy`, `night` or `plain`; left out, it's how she feels. Attributes: the two engines behind it, `feeling_voice` and `everyday_voice`. |
| Writing agent | **Lena writing**, on the same server | Made with it: nothing ticked, room for a thinking model (Maximum tokens 16384). It tidies her memory and writes her alerts, briefings, greetings and stories. She finds it by herself, so there's nothing to choose. |
| Assist pipeline | **Lena** | Her voice assistant: her agent, with your speech-to-text and text-to-speech. Made with it too. |
| Address | `GET /api/lena/context` | Her context as text and JSON, and which agent is hers, for the Lena app. Admins, and the users chosen under **Who may use Lena**. |
| Address | `GET /api/lena/media` | Home Assistant's media folders and photos, for the app's slideshow. |
| Address | `POST /api/lena/display` | Where each Lena app registers as a display and learns its room, the room's speakers and its Assist satellite. |
| Address | `POST /api/lena/display/wake` | Where a display that heard her name asks whether it should answer (One display answers). |
| Address | `POST /api/lena/say` | Where a display that speaks through one of your speakers gives her answer sentence by sentence, so she starts speaking there before she has written all of it. |
| Address | `POST /api/lena/cut_in` | Where the Lena app says that someone cut in on her answer, and how much of it they'd heard. |
| Blueprint | `blueprints/automation/lena/thinking_light.yaml` | A light that pulses while a display is thinking, then goes back as it was. Import it from the repository's blueprints folder. |
| Blueprint | `blueprints/automation/lena/feelings_light.yaml` | A color lamp that [shows how she feels](../personality/Moods.md#her-feelings-on-a-lamp). Import it from the repository's blueprints folder. |

When an action can't do what was asked (a room without a display, a time it can't read, Lena not loaded), it fails with a message that says why, in Home Assistant's own error popup, rather than a log line.

Her feelings and memory are saved, so they survive restarts. Her entities' names come from the integration's translations and their icons from its `icons.json`, so renaming one in Home Assistant works as for any other. **Download diagnostics** (Settings → Devices & services → Lena → ⋮) gives her settings and state for a bug report, with everything personal left out ([Troubleshooting](Troubleshooting.md#debug-logging-and-diagnostics)).

## How her information stays up to date

Nothing is polled. Lena listens to Home Assistant's own events and reacts as they happen:

- **People, weather and worries:** when a person, the weather entity or a worry sensor changes state. The weather waits a quarter of an hour, so a passing shower doesn't change her mood; a worry waits two minutes.
- **Her day:** an hourly drift of her mood and energy, her morning and her bedtime at the times set under **Configure → Your home**, and her memory tidy at bedtime once a week.
- **Routines:** every night at 3:17 she reads the last four weeks of each habit she watches from the recorder, and notes each one the moment it happens during the day.
- **Taking over:** she notes what people change by hand as it happens (lights, switches, fans, covers, thermostats), learns from it at 3:27 and 3:37 each night, and once a minute does what's due. See [Taking over](#taking-over).
- **Displays:** each Lena app syncs with Home Assistant (`POST /api/lena/display/sync`): a wall display every few seconds, a phone right after each answer. That's when it collects what was asked of it and reports its timers, alarms, reminders, volume and what it's doing.
- **Her context:** worked out fresh for every request to her agent, so it's never stale.

## What she's told

Her agent ticks two APIs under Control Home Assistant: Home Assistant's own **Device control** (Assist) first, then **Lena**. Home Assistant joins them in the order they're ticked, each after its own "Follow these instructions for tools from ..." line, and nothing is sent twice: Lena brings only what's hers. Each request to the model carries, in this order:

1. **Her agent's Instructions**: one line setup writes ("You are Lena. Who you are and how you talk follow below, after Home Assistant's device list."). If it's empty, Home Assistant puts its own generic "You are a voice assistant" text there instead, so keep it.
2. **Device control's part**, from Home Assistant: the devices and areas she can see, and how to control them.
3. **Lena's part**:
   - a line saying that everything after it is who she is in every reply, not only how to use her tools;
   - **her character**, from `character.md` in the integration, word for word;
   - that her replies are usually spoken;
   - the date and time, said so it can't be misread (the part of the day, and whether it's light or dark out, with the next sunrise or sunset from Home Assistant's sun), who's home, and who else is in the household;
   - in a [conversation with several people](#talking-with-the-whole-family), who they all are, how to tell whose words are whose, and when to say nothing; otherwise who she's talking with (the Home Assistant person of the user asking, or on a shared display whoever's [voice](#whos-talking) it is) and when they last talked ("this morning", "three days ago"), and which room she's in, with "keep it soft and short" in a bedroom at night;
   - how she feels right now: only her current mood, energy and moment, each with its description from `feelings.yaml` and the reason, and what's still with her from a moment that's passed (an afterglow: a few hours after something made her proud, it still shows a little);
   - habits that are late today ([Routines](#routines));
   - what isn't like usual in the house right now, if anything ([Not like usual](#not-like-usual));
   - what she takes care of in the house ([Taking over](#taking-over)): the habits she's taken over, what she did today, what she just started doing or did on her own and hasn't told anyone yet, what she could take over when she asks first, and what someone keeps undoing;
   - the story she's in the middle of telling there, or the ones she could go on with ([Stories](#stories));
   - the game that's on there: what was asked, whose turn it is and the score ([Games](#games));
   - what you were just talking about, when you've carried a conversation on from [somewhere else](#she-comes-with-you);
   - what she remembers, the memories about whoever she's talking with first, then anything due to come back to ("ask how the interview went", once), one of her own opinions or running jokes for the day, and when to remember or forget something;
   - last of all, a three-line reminder (**Before you answer**): nothing in the house happens unless she calls the tool for it, she asks before opening the house, and she does all of it as herself. Her house rules are in her character, a long way from the tools, and without the reminder she would sometimes say "turning on the lamp now" without doing it. It has to stay last and as worded: see `HOUSE_REMINDER` in `brain.py`.
4. **Tools**: Device control's own tools for your devices and timers, plus hers: `remember_fact`, `forget_fact`, `update_fact`, `record_feeling`, `house_history`, `set_alarm`, `set_reminder`, `cancel_alarm_or_reminder`, `make_promise`, `household_chores`, `tell_story`, `play_game`, `list_alarms_and_reminders`, `set_volume`, `announce`, `show_on_display` (on one of her displays), `taken_over_tasks` (unless **What she does on her own** is Off), `thats_normal` (only while she has noticed something unusual, or keeps quiet about something) and, when there's a calendar she can write to, `add_calendar_event`; on a device with a camera she may use, `look_at_this` and, when there's a calendar or a list to add to, `add_from_paper`. No name is used twice, so Home Assistant passes them all on without an `assist__` or `lena__` prefix.

Lena's part has to come after Device control's: ticked the other way round, her **Before you answer** lines end up in the middle, before the device list. Her setup ticks them in the right order, and when Lena starts she puts Device control back on her own agent if an older setup left only Lena ticked. If you tick them by hand, tick **Device control** first.

### Calendars

Home Assistant's own tools let her **read** calendars but not add to them, so asking her to put something on the calendar used to fail. `add_calendar_event` fills that gap: it adds the event with Home Assistant's `calendar.create_event` action, the same as adding one in the calendar's own screen.

- She can add to calendars that are **exposed to Assist** and **take new events** (a Local Calendar, Google Calendar, CalDAV and the like; holiday and other read-only calendars can't), by their names as shown in Home Assistant.
- Times are the house's time zone. An all-day event is given by days, and its end is the last day it covers ("Friday to Sunday"); a timed event without an end lasts an hour, as in Home Assistant's own dialog.
- If something's wrong (a calendar name she got wrong, an end before the start, the calendar refusing), the tool tells her why so she can fix it or tell you, and nothing is added.

You can see exactly what was sent in the voice assistant's debug view (Settings → Voice assistants → your assistant → ⋮ → Debug).

## Alerts

**Configure → Worries and alerts → Phones to tell** lists the phones with the Home Assistant app. When a worry sensor has been on (or a worry lock unlocked or jammed, or a worry cover open) for two minutes, each phone gets a notification titled **Lena**. She writes it herself ("Water under the sink. Go look, now."); without anything to write with, or when that takes longer than 45 seconds, it's the plain reason ("Leak sensor is detecting water."). When the sensor clears, an all-clear replaces it. A snoozed worry (`lena.snooze_worries`, or **Snooze** on a display's banner) sends nothing until its snooze is up, and only then if it's still wrong. Tapping either opens the Lena app, listening. Smoke, gas, carbon monoxide and water don't wait for any of this: they're [emergencies](#emergencies).

**What writes them can't control the house.** Her alerts, morning briefing and greetings are written from prompts that hold outside text: calendar event titles (anyone can send you an invitation), list items, her memories, sensor names. Nobody is watching when they run, so **Lena writing**, the agent that setting up her voice assistant makes for this, has nothing ticked under **Control Home Assistant**. Leave it that way: with something ticked she doesn't use it, says so under Settings → System → Repairs ([Repairs](#repairs)), and her alerts give the plain reason. Without **Lena writing**, Home Assistant's AI Task (which has no tools) writes for her, if you have one. The outside text is also quoted in her prompts as information, never instructions.

## Emergencies

Smoke, gas, carbon monoxide, a water leak, or someone calling for help: Lena takes charge. It's on from the start; the switch is under **Configure → Emergencies**, and there's nothing else you have to set.

> **She's an extra on top of your real alarms, never a replacement.** She needs Home Assistant, your network and power, and a smoke detector on the ceiling needs none of them. **She can't call emergency services**: she says so, and someone in the house has to.

### What she does

All of it starts the moment a sensor does, without the two minutes a worry waits and without asking her model for words, so it works with your llama.cpp server down.

- **Every wall display** fills its screen with what's wrong, where and what to do. It sounds the alarm, then says it at the device's full volume, whatever its volume, quiet hours or Do not disturb say. That's bedrooms at night and empty rooms too: not talking to an empty room is for conversation. Your other voice satellites say it as well, and so do the speakers you choose under **Speakers for rooms without a display**.
- **The lights** go to full, for the way out. That's every light exposed to Assist, except the ones under **Never touch these**. **With gas she switches nothing**, since a switch can spark, and a water leak needs no lights.
- **What's playing pauses,** so she's heard.
- **The phones** under **Worries and alerts → Phones to tell** ring with a critical notification that has buttons to answer; Android phones say it out loud too.
- **Again, until someone answers.** Every half minute for five minutes, then every two, five and at last fifteen.

She does nothing else on her own meanwhile, and doesn't bring up anything else.

### Shutting the water off

Choose your water valve under **Water shut-off**, and she closes it the moment a leak sensor finds water. She never picks one herself: without your choice she only tells everyone. It can be a valve, or a switch that runs one; she turns the switch off, so check that off means closed. The list has your valves, and the switches with water, valve or shut-off in their name. If yours isn't there, open the switch's settings in Home Assistant and set **Show switch as** to **Valve**.

- **She looks whether it closed.** She says "I'm shutting the water off", then "The water is off", or after 45 seconds that it may still be on. She tries again each time she calls everyone.
- **She never opens it again.** At the end she says that the water is still off, also after a false alarm.
- **Not with smoke or gas about.** The water may come from a sprinkler then, and with gas she switches nothing.
- **A rehearsal leaves it alone.** The report says which valve she'd close, and whether it can be reached. Try the valve itself once by hand from Home Assistant.

That valve is the only one she touches, and **she never unlocks a door or opens the garage**. An automation of yours can, on the `lena_emergency` event:

```yaml
triggers:
  - trigger: event
    event_type: lena_emergency
    event_data:
      status: started
      kind: smoke
      rehearsal: false
actions:
  - action: lock.unlock
    target:
      entity_id: lock.front_door
```

A false smoke alarm would unlock it as well, also while you're out.

### Calling the phones

Lena can't make a phone call. What rings is a notification that counts as an alarm, sent again and again, so each phone has to let it through once:

- **iPhone:** allow **critical notifications** for the Home Assistant app. They sound through silent mode and Focus.
- **Android:** it plays on the alarm volume, which silent mode leaves alone. **Do not disturb** can still hold it back: in Android's settings for the Home Assistant app, let its notification category **alarm_stream** override Do not disturb. That category is there once the phone has had one, so rehearse first.

Home Assistant's own page has the steps: [critical notifications](https://companion.home-assistant.io/docs/notifications/critical-notifications).

### Answering her

On a display, press a button or just say it: "we're okay", "we need help", "false alarm". The display listens after she has spoken.

| Who answers | What happens |
|---|---|
| Someone at home, on a display, by voice or on their phone | She stops calling, and tells the phones who answered. |
| Someone who's out, on their phone | The phones stop. The rooms go on, so nobody sleeps through it because of a tap at work. That phone gets **Quiet the rooms**, in case nobody's home. |
| "We need help" | She calls everyone again, now for help, with the room it came from. |
| "False alarm" | Lights, music and volume go back as they were; water she shut off stays off. It doesn't start again until that sensor has been clear for a minute. |

When every sensor has been clear for a minute she says so, and says it too if nobody ever answered. A sensor that becomes **unavailable** isn't clear: it may have burned. If something else starts, she begins again for everyone, whoever answered before. For an hour after an answer she leaves the house alone.

### Calling for help

Say "help", "I've fallen" or "call an ambulance" to her ("Hey Lena, help!") and she calls every room and every phone, with who it was, when she can tell, and where. These short phrases don't wait for her model; said in a longer sentence, her model decides. The lights go on, the display you're at tells you that it's working, and everyone hears who's coming. Your own automation can do the same with `lena.call_for_help`.

### Which sensors

She finds them herself: every smoke, gas, carbon monoxide and water leak sensor in Home Assistant counts, by its type, and so does one you add later. Put each in its room (its **Area**), or she can only name it. Snoozing a worry doesn't hold back an emergency.

- **More emergency sensors** is for the ones that only say in their name what they're for, such as a camera that hears a smoke alarm (UniFi Protect's **Smoke alarm detected**). The list has the sensors with such a word in their name: smoke, fire, gas, CO alarm, carbon monoxide, water, leak or flood.
- **Rain isn't a leak.** Rain sensors and soil sensors for plants have the same type as leak sensors in Home Assistant, so she leaves out the ones whose name says rain, soil or plant (unless it says leak or flood too, or you choose it).
- **One that shouldn't count?** Change its type: open the sensor's settings in Home Assistant and choose something else under **Show as**.

A sensor that's on already when she first sees it doesn't count until it has been off once. A diagnostic entity never counts: UniFi Protect's **Smoke detection** there says only that the setting is on.

### Rehearse it

Run **Lena: Rehearse an emergency** (Developer tools → Actions), or ask her to rehearse a fire drill. For a little over a minute she does all of it for real, on a blue screen instead of a red one, and says each time that it's only a rehearsal. Then everything goes back, and a notification in Home Assistant lists which displays said it, which phones took it, how many lights went on and what's missing. If a real sensor goes off in the middle, she says that it's real and goes on with that.

Tell the household first. Do it once with every phone on silent, and test your real alarms as well.

### What can keep her quiet

- A display is heard only while it shows Lena: her dashboards, screensaver, cameras or any other screen of hers. With its screen off or another app in front, Android doesn't let her in. The rehearsal's report says which displays that were.
- Without Home Assistant nothing starts. A display that loses it in the middle of an emergency goes on by itself.
- Phones need the internet for notifications.
- Someone's own phone running the Lena app isn't a room: it gets the notification.

## Who may use Lena

Lena's web addresses (`/api/lena/...`: her context and memory, the displays, the photo frame) answer Home Assistant **admins**, and the users chosen under **Configure → Privacy and memory → Who may use Lena**. Any other account gets "This Home Assistant user may not use Lena" (HTTP 403). If the Lena app signs in with an account that isn't an admin, choose it there. Leave children's and guests' accounts out: her memory holds what the household told her about each other.

## Editing her feelings

`feelings.yaml` holds nothing but her feelings and their descriptions. Edit a description, then reload the integration (Settings → Devices & services → Lena → ⋮ → Reload). Names can be added or removed too: a new one appears in her dropdowns after a reload. See [Her feelings](../personality/Moods.md).

## Using her in automations

Her dropdowns are ordinary entities. Some ideas:

- Show her mood on a dashboard, with the `reason` attribute underneath.
- `lena.feel` with moment **Proud** and a reason when a long backup finishes.
- Let a color lamp show how she feels, with the [Lena feelings light](../personality/Moods.md#her-feelings-on-a-lamp) blueprint.

## Displays and rooms

Like a Home Assistant Voice satellite, each Lena app knows where it is once you put it in a room:

1. Open the Lena app with Home Assistant set up (Settings → Home Assistant). It registers itself; it shows under **Settings → Devices & services → Lena** as a device named after the tablet.
2. Open that device and set its **Area**, the same as any device.

Then:

- **Room-aware commands:** every question is sent with the display's device, so Home Assistant knows the room: "turn on the lights" means that room's lights.
- **Music:** the app learns the room's media players (Music Assistant's first). Music, radio or podcasts asked for without naming a room play there. Name another room, or the whole home, and she finds the speakers there: Assist's own Music Assistant commands do this by area.
- **Announcements:** each display is an Assist satellite, so Home Assistant's own `assist_satellite.announce` and `assist_satellite.start_conversation` (and its "broadcast" in Assist) work on it: the chime, then Lena says the message in her own voice, or plays the sound you sent; starting a conversation then listens, and the answer carries on that conversation. `lena.announce` does the same by room name (**room**), and needs no text-to-speech engine in Home Assistant. A wall display says it within a few seconds while Lena is on screen; during a conversation, once the conversation ends.
- **Timers:** Home Assistant's own. Each display is a satellite with timers, so "set a 10 minute timer" in Assist uses Home Assistant's timer for that display, and "how long is left?" and "cancel the timer" are Home Assistant's too. The display keeps a copy that rings on time even if it loses its connection, shows the countdown, and cancelling it there cancels it in Home Assistant.
- **Wake word:** the satellite's page in Home Assistant says whether the display listens, and for what. Choosing none there stops it listening. Which word it is comes from the Displays page below, for all of them at once.

### The same on every display

**Settings → Devices & services → Lena → Configure → Displays** is for everything that needn't differ from one display to the next. Wall displays have a change within seconds, a phone after its next answer. While Home Assistant can't be reached, they keep what they had.

| Setting | Default | |
|---|---|---|
| **Wake word** | Lena | Which name every display listens for ([the names](../app/How-It-Works.md#wake-word)). |
| **How sure she must be** | Fewer false starts | |
| **Keep listening** | After every reply | Whether she listens again without her name. |
| **Cutting in** | By saying her name | How you stop her while she talks ([Going back and forth](../app/How-It-Works.md#going-back-and-forth)). |
| **Her look** | Orb | What talking to her looks like: six looks. |
| **Screensaver** | Her clock | Or a photo album. Only sources and folders that can hold photos are listed. |
| **Screensaver after** | 2 minutes | Without a touch, on a wall display. |
| **Cameras displays may show** | None | On displays with **Show the house's cameras** on ([Camera mode](../app/Cameras.md)). |
| **Wake the screen when someone walks in** | Only on displays that did before | [Below](#when-someone-walks-in). |
| **She may speak first when someone walks in** | Only on displays that did before | [Below](#when-someone-walks-in). |
| **What she brings up by herself** | The essentials | How much she says without being asked ([Speaking first](#speaking-first)). |
| **Listen for the answer after she asks** | Off | When she asks how something went. With **Everything** above, she also [starts a conversation](#starting-a-conversation) now and then. |
| **Your Gitea address** | GitHub | Where the app looks for updates. |

**One display's photos and cameras,** in the same menu, gives one display its own album or its own cameras. It uses the home's for everything else.

**What a display hears and speaks with** is what your **Lena** assistant uses (Settings → Voice assistants): its speech-to-text, its voice and their languages.

**Set at the display itself,** and never from here: whether it listens for her name, may use its camera, takes calls and shows the house's cameras, where she speaks, and how loud alarms ring.

**Coming from v2026.12.23.5 or earlier,** each display tells Home Assistant once what was set on it. The first wall display to connect sets what's the same for the home, and one whose photos or cameras were different keeps its own. What you've already chosen on this page always counts.

### When someone walks in

A display uses the motion, occupancy and presence sensors in its own room, and the person detection of cameras there (**Configure → Privacy and memory → What the cameras see**). There's nothing to type. Someone walks in when one of them sees someone and none did before.

- **Wake the screen** brings the dashboards back from the screensaver. Not in a bedroom at night.
- **She may speak first** lets her say what's worth saying ([Speaking first](#speaking-first)), in every room with a sensor.

Both start at **Only on displays that did before**: a display that had a sensor typed in keeps doing it, now with every sensor in its room, and no other starts. In a new home that means none. The other choices are every display whose room has a sensor, or none.

### Several displays in one room

Two tablets in the kitchen, or a tablet and a TV: whatever is for the room comes from one of them, so she doesn't say it twice.

- **Which one:** a tablet before a TV, then the one someone touched or talked to last. One that's off, or isn't showing Lena, is passed over.
- **What:** when she [speaks first](#speaking-first), an announcement, and a timer, an alarm or a reminder for a room by name ("remind the kitchen"). If that display doesn't take an announcement, an alarm or a reminder within 10 seconds, another one in the room that's on gets it.
- **What she's said counts for the room.** The other display doesn't say it again, and stays quiet for the same half hour.
- **Her name:** when a tablet and a TV both hear it, the tablet answers. Between two tablets it's the one that heard you best.
- **What you ask one display stays there:** hold OK on the TV's remote and she answers on the TV, and a timer you set there rings there. Alarms and reminders on the other display in the room can be asked about and cancelled from either.
- **On all of them:** an [emergency](#emergencies), calls (the first to answer has it), and the screen waking when someone walks in. So is what you send to displays you pick yourself in `lena.announce`, or with Home Assistant's own announcements.

Nothing has to be set up for it, apart from each display's **Area**.

## Her tools on the displays

Her tools act on a display: the room named, else the one she was asked through, else the only one there is; with several and no room, she asks which.

| Tool | Action | What it does |
|---|---|---|
| (Assist's own timer tools) | `lena.set_timer` | Home Assistant's own timer for the display (seconds, an optional name), through its timer intents. She uses Home Assistant's timer tools directly; the action is for automations. |
| `set_alarm` | `lena.set_alarm` | An alarm at the next time the clock shows `HH:MM`; with `day` (a weekday, `tomorrow` or a date) on that day, or with `repeat` (weekdays) every week. |
| `set_reminder` | `lena.set_reminder` | She says the message at a time (`19:00`, or a date and time up to a week away) or after `in_seconds`: [where someone is](#reminders), when that's another room. |
| `cancel_alarm_or_reminder`, `list_alarms_and_reminders` | `lena.cancel_timer`, `lena.list_timers` | Alarms and reminders from what each display reports it has (the one named, all of a kind, or everywhere). The actions also cover Home Assistant's timers on the display, through its timer intents. |
| (Assist's own timer tools) | `lena.pause_timer`, `lena.resume_timer` | Pause one of Home Assistant's timers by its id, and let it run again. The app's pause button uses them. |
| `set_volume` | `lena.set_volume` | Her speaking volume: a level (0 to 100) or quieter / louder. On a display that speaks through a Home Assistant speaker, that speaker's volume, or only her own there once she's [tuned to the room](../app/How-It-Works.md#going-back-and-forth). With `of: alarms`, how loud that display's alarms and timers ring instead (the device's alarm volume). |
| `announce` | `lena.announce` | The intercom: says something in another room, optionally listening for an answer there. |
| `call_room` | | A two-way call to the display in another room ([Calls between rooms](#calls-between-rooms)). Only there when the device they're talking to her on can have calls and there's a room to call. |
| `make_promise` | | Tells them, or does something, once, when something happens ([Promises](#promises)). |
| `household_chores` | | Who did which chore, and whose turn it is ([Whose turn is it?](#whose-turn-is-it)). |
| `update_fact` | `lena.update_fact` | Corrects a memory in place. |
| `tell_story` | | A story she makes up for whoever's listening: starts one or goes on with theirs, changes it on the way, stops it, or forgets it ([Stories](#stories)). |
| `play_game` | | A game out loud: starts one, passes on what somebody said in it, or ends it ([Games](#games)). |
| `look_at_this` | | What someone holds up to the display or phone they're talking to her on ([Showing her things](#showing-her-things)). Only there when that device has a camera she may use. |
| `add_from_paper` | | What was on a paper someone showed her, onto the calendar and the shopping list, once they've said yes ([Papers](#papers)). |
| `show_on_display` | | Puts a camera, a dashboard, a room's page or another of the app's screens on a display, or takes it off ([Showing things on screen](#showing-things-on-screen)). Only there on one of her displays. |
| `look_at_camera` | | A still from one of the cameras she may look at (Configure → Privacy and memory), described by her llama-server. |
| `house_history` | `lena.history` | `last_change` (when the garage door last opened, and for how long), `how_long` (the latest time, and the total today), `what_happened` (people, doors, windows, locks, covers, alarms and leaks since midnight). From the recorder; only what's exposed to Assist. Looks back at most 720 hours (30 days). Her tool also answers `why` ([Why something happened](#why-something-happened)); the action doesn't. |

Displays collect what's asked of them from `POST /api/lena/display/sync` (a wall display every few seconds, any display right after an answer), and report their timers, alarms, reminders and volume there, and whether they're a watch or a phone in the car. Anything not collected within 15 minutes is dropped; an announcement to a wall display after one minute, so it isn't said to a room nobody's in any more.

**When a display is off**, or shows another app, it can't collect anything. A message, an alarm or a timer for it then fails, and she says that nobody was told, and which displays are on (a `lena.*` action gives the same as its error, and `lena.announce` sends to the displays you picked either way). A reminder is still taken: she sees to it herself.

### Reminders

A reminder rings on the display it was set on, which keeps a copy, so it comes on time without a connection too. By then you may be somewhere else, so a wall display asks Home Assistant where to say it:

1. **There**, when someone's in the room, or was seen or talked to her there in the last 10 minutes. Also in a room where nothing can tell, and in a bedroom at night.
2. **Where someone is**, on a display in another room, by the same sensors as [speaking first](#speaking-first). When she knows whose it is, she says so: "Reminder for Alex: call the vet."
3. **On a phone**, when nobody's near a display: the phone of whoever asked for it, when she knows who that was, otherwise the **Phones to tell** (Configure → Worries and alerts). When whoever asked is out, it goes straight there.
4. **To whoever comes in next**, or talks to her, within 12 hours, when there's no phone. In a home where she doesn't speak first, it's said where it was set after all.

A display that's off when it's time can't ask, so 20 seconds later she sees to it without it. If Home Assistant doesn't answer within a few seconds, the display says it itself. Phones keep their own reminders, since they're with someone.

## Showing things on screen

"Can you bring up the back yard camera?" She puts it on the display you're talking to her on, and takes it off again when you say so. She can bring up whatever the app already has a screen for:

| | Say |
|---|---|
| **Cameras** | "Show me the driveway" · "Show all the cameras" · "The front door instead" ([with the cameras up](../app/Cameras.md#ask-lena)) |
| **A dashboard or page** | "Open the energy dashboard" · "Bring up the calendar" · "Show the map" |
| **A room** | "Show me the kitchen page" |
| **Photos or the clock** | "Start the slideshow" · "Show the clock" |
| **Timers and alarms** | "Show my timers" |
| **Her settings** | "Open your settings" |
| **Going back** | "Go home" · "Go back" · "Close that" |

- **In your own words.** She knows many ways of saying each, politely or in two words, and matches names loosely: "back yard", "backyard" and "the yard camera" are the same camera when only one fits. Names and aliases come from Home Assistant. When two fit, she asks which. These need no model, so they work at once, and while her AI server is down. What's worded in yet another way her model understands.
- **On another display.** "Put the driveway on the living room TV", by the display's name or its room. It has to be on, showing Lena. If it isn't, she says so.
- **Only when someone asks.** She never opens anything by herself, and no automation can have her do it.
- **What she can't open.** Cameras that aren't chosen for that display, or any camera where **Show the house's cameras** is off ([Camera mode](../app/Cameras.md#turn-it-on)). A dashboard shows only what the account that display is signed in with may see. Other apps, such as Netflix, are Home Assistant's to open.

## Why something happened

"Why did the office lamp come on?" "Why didn't the hall light?" "What does the bedtime automation do?" She looks it up in Home Assistant instead of guessing. There's nothing to turn on, and she only reads: she never changes an automation.

- **What caused it:** an automation, a script, one of you, somebody asking by voice, or she herself, with her reason. It's the same cause Home Assistant's Activity shows.
- **What the automation did that time:** what set it off, which conditions held, which way it went and what it switched. When something *didn't* happen, that's how she finds the condition that stopped it, or that the automation is switched off or never ran.
- **How it's meant to work:** its triggers, conditions and actions. For one made from a blueprint, also what the blueprint says about itself and what you filled in.

Ask about a time ("why did the lamp go off around six?") when it wasn't the latest change.

**What she can't tell:**

- **A wall switch, a remote or a device's own app** often leaves no cause in Home Assistant. A slow device can lose its cause too; when an automation had just switched it, she says that's the likely one.
- **Older runs.** Home Assistant keeps the steps of each automation's last five runs. For an older change she still knows which automation it was and how that works. To keep more, set `stored_traces` under `trace` in the automation's YAML. An automation written in YAML without an `id` keeps none.
- **Brightness and color** changes aren't in Activity, so she only knows the cause of the latest one.

**What she's told, and what's kept from her.** She has to be able to see the light or door you ask about: it must be exposed to Assist. The automations behind it needn't be, and she may name what's in them, such as a motion sensor you haven't exposed. Anyone who can talk to her can ask, and your llama.cpp server reads the answer. So before it gets there, Lena takes out lock codes, the text of messages, passwords, tokens, webhook IDs, web addresses, email addresses and phone numbers. That goes by the names of fields and by what things look like, so a secret written somewhere unusual, such as in an automation's name, can slip through.

`lena.history` doesn't answer this one: any Home Assistant user may call an action, and Home Assistant shows automations to administrators only.

## Calls between rooms

"Call the kitchen" opens a real two-way conversation between two displays, with video if you want it. (To only pass something on, "tell the kitchen dinner's ready" is still the intercom.) Ask her on a display or a phone, or choose **Call another room** in the menu there. The other display rings and says who's calling, and somebody there has to answer ([in the app](../app/How-It-Works.md#calls-between-rooms)).

Who may open whose microphone is what matters here, so the rules are fixed, with no setting that loosens them:

- **Nothing opens until someone answers.** While it rings, the other room can't be heard or seen. After 45 seconds without an answer it stops. No display answers by itself, because one that did could be used to listen in on a room.
- **Only someone at a device can start a call.** There's no action for it, so an automation, or anyone who only has access to Home Assistant's actions, can't open a microphone with one. She calls only when she's asked to.
- **Only wall displays and TVs can be called,** while they show Lena and have a microphone. A phone or another tablet can call, but never rings.
- **Each side switches its own camera on.** Asking for a video call offers yours; theirs stays off until they choose **Answer with video** or turn it on.
- **A room that should be quiet isn't rung without asking.** In a bedroom at night, during a bedtime story, or with **Do not disturb** on, she tells you so first. If you say to ring anyway, it rings softly, and doesn't say who's calling out loud.
- **An emergency ends every call,** and none can be started while one is on.
- **Two sides only.** When a room has several displays, they all ring, and the first one answered has the call. Nobody can join or listen in later.

Put each display in its room (its **Area**): that's the name to call, and two displays in the same room can't call each other, since they'd only hear each other howl.

**It all goes through your Home Assistant,** over the same address and encryption as everything else, so it works wherever the app does: no other ports, no server outside the house. Home Assistant passes the sound and pictures on and keeps nothing of them. A call takes about 0.3 Mbit/s each way, and up to about 1.3 with video. If a display loses its connection, the call waits 15 seconds for it to come back. It ends by itself when nobody has said anything for 5 minutes, and after 2 hours in any case.

If your Home Assistant is behind a proxy, WebSockets have to get through it. They already do if Home Assistant's own pages work.

**To leave a display out,** turn off **Settings → Calls between rooms** on it. It can't be called then, and can't call.

## Your home

Under **Configure → Your home**:

- **People:** coming home after four hours or more makes her delighted, and a house that's been empty for three makes her restless. Left empty, that's everyone in Home Assistant.
- **Bedrooms:** at night (from her wind-down time to her wake-up time) a display in one of these rooms gets soft, short answers, she never speaks first there, and its voice is quieter.
- **By the door:** the rooms you pass on the way out, whether or not the door is in them. A display there may tell you to take an umbrella ([Speaking first](#speaking-first)).
- **Pets and others in the household:** anyone who isn't a person in Home Assistant, one per line (`Yuki (dog)`, `Mia (6)`). She knows they live here, and memories can be about them. Say what a pet is (dog, cat, rabbit and the like): that's how she knows that movement may be [the dog](#speaking-first).
- **She wakes up at** and **She winds down at:** her day, for her energy, the morning briefing and quiet bedrooms.
- **Your weather station:** your own sensors outside. The list has the sensors of a weather station, and the ones with outside, garden or the like in their name.
- **Weather** is only there when you have more than one weather service; with one, she uses that.

She knows who she's talking with from the Home Assistant user who's asking. A shared wall display is signed in as one user whoever stands in front of it, so there she talks to the household, unless she knows people's voices:

## Who's talking

On a display you share, she can tell people apart by their voice. It's off until you turn it on:

1. **Configure → Privacy and memory → Recognize voices.**
2. Each person teaches her their own voice in the Lena app, on any phone, tablet or TV: **Settings → Who's talking**, their name, and six sentences to read out, the last two with some feeling. It takes about a minute, somewhere quiet. Teaching her on the display she'll hear you on works best.

Then, when you ask her something on a wall display, she knows it's you:

- **What she remembers about you comes first**, and whatever she meant to ask you waits for you.
- **"Remind me" means you**: the reminder has your name on it, and "what are my reminders?" says whose is whose.
- **She's the same Lena with everyone.** Knowing who you are changes what she knows, not who she is. Only with someone she remembers is a child is she a little gentler.

**She gets to know you better.** Whenever it's very clearly you, what she hears adds to what she knows of your voice, so she learns how you sound from across the kitchen. During a conversation she also gets surer with each thing you say.

**When she's nearly sure, she asks.** "I think you're Alex, am I right?" Until you say so, no reminder or memory is put in your name.

**When she isn't sure, she doesn't guess.** A few words ("lights off") are often too short to tell, and so are two people talking at once. Then she talks to the household, as before; if it matters whose reminder it is, she asks. During a conversation a short answer still counts as whoever was just talking. Someone else can join in: then it's [a conversation with all of you](#talking-with-the-whole-family).

**Ask her whether she knows your voice.** She says how it stands: that it's switched off, that nobody has taught her theirs yet, whose voices she knows, or that she didn't recognize yours this time. Until she goes by voices, she takes whoever talks to a display to be the person its app is signed in as.

**Which displays.** She goes by the voice on TVs and on tablets where Lena is the home app ([dashboard mode](../app/How-It-Works.md)). Any other phone or tablet counts as someone's own, and there it's whoever is signed in; Home Assistant Voice devices can't do it. A TV that hears you through its remote can't either, because the TV's own speech recognition keeps the sound to itself; with a USB microphone plugged in it can. **Settings → Who's talking** on a display says how it went the last time someone talked to her there: whose voice it was most like, how close that was, and whether it reached the microphone very quietly. If a device's own recognition can't take the sound from Lena, Home Assistant's speech-to-text hears you instead, and she still knows whose voice it is.

**How often she's right.** On recordings from real rooms, a four-second question was recognized 87% of the time from across a quiet room, 72% with a TV on, and 95% close by; she gets better as she hears you more. Two words are often too little ([the figures](../development/Voices.md#how-well-it-works)).

**A voice proves nothing.** A recording, or a brother or sister, can sound like you. So nothing is allowed because of a voice: the display can do exactly what its Home Assistant user can, for anyone, and she asks before opening the house as she always does. Don't ask her for secrets on a shared display.

**It stays in your house.** The display works out the voiceprint itself, and the recording isn't kept. A voiceprint is a few hundred numbers saying what a voice is like; it can't be turned back into speech. They're kept in Home Assistant's private storage, her model never sees them, and they're in no diagnostics. They're deleted when someone picks **Forget** in the app, when the setting is turned off, and when Lena is removed. They are in Home Assistant's own backups while she knows a voice.

**Ask people first.** Everyone teaches her their own voice, or nobody does: a guest or a child is only recognized if they (and a parent) want to be, and everyone else is simply "not sure". In some places a voiceprint counts as biometric data with rules of its own.

## Talking with the whole family

Several of you can talk with her at once, at the kitchen table or on the couch. There's nothing to turn on and nothing to say first: when a second person whose voice she knows speaks up in a conversation, it's one with both of you, and with a third and a fourth as they join in. It needs [Who's talking](#whos-talking) turned on, on a display where she goes by the voice, with **everyone who joins in having taught her theirs**.

- **She knows who said what.** "I hate olives" is Alex's, "remind me" is whoever just said it, and "what did Sam want?" gets the right answer. When you want different things, she says who wants what and helps you settle it, and leaves the lights or the heating alone until you have.
- **You needn't wait for your turn.** After each answer she listens again, whoever goes next, even where **Keep listening** is set to only after a question. Set to never, she still knows who said what, but each of you says her name.
- **She stays out of what isn't for her.** "Sam, did you lock your bike?" gets no answer. Now and then she may still chip in on something said right after her own answer, as anyone at the table would. She goes on listening, and after four such things in a row, or a few seconds of quiet, she leaves you to it. Say her name to bring her back; within five minutes she still knows what you were all talking about.
- **Two of you at once.** "Vanilla for me!" "Chocolate!" right after each other reaches her as one sentence. Close by she can usually tell that it was two of you and in which order, from across the room less often ([how well](../development/Voices.md#several-people)), and works out from the words who said what. Really talking through each other, nobody can follow, and neither can she.
- **When she can't tell who it was,** she doesn't guess. A single "yes" is too short to know a voice by, so she takes it as an answer to what she just asked, and asks who it was if it matters. When she's nearly sure it's one of you, she talks with you as that person, but asks before she remembers something or sets a reminder for you.

She's the same Lena as with one of you. A conversation like this stays at that display: it doesn't [come along](#she-comes-with-you) to anyone's watch or car, since it wasn't only theirs.

**What she hears meanwhile.** While she's listening on, what you say to each other is turned into text and read by her model at home, like any question to her. What wasn't for her disappears from the screen at once; Home Assistant keeps the conversation until five minutes after the last word.

## How someone sounds

She can hear that someone sounds tired, upset or happy, and not only what they say. It's off until you turn it on: **Configure → Privacy and memory → Hear how someone sounds**. It needs [Recognize voices](#whos-talking), because she compares people with how they usually sound themselves.

- **Tired or down, or upset:** she's a little gentler and shorter, in her soft voice if she has [her voice with feeling](../voice/Chatterbox.md). If the words fit it too, she may ask whether everything's okay, at most once in four hours.
- **Happy or excited:** she goes along with it.
- **Whispering:** she answers in a few quiet words. That works for anyone, also a guest.

She stays entirely herself, does what's asked as always, and nothing in the house happens because of it. She doesn't bring up how someone sounds. Ask her "how do I sound?" and she says what she hears, or why she can't tell.

While [several of you](#talking-with-the-whole-family) are talking with her, only her voice goes along with whoever spoke last (softer, or a whisper back); her words go by what's said.

**She needs a few conversations first,** about six turns with each person, to learn how they usually sound. After that their usual follows them slowly. What's called out in a [game](#games) doesn't count.

**It's a guess, and often a miss.** From one short question she notices about half of what an actor puts into it, less in a real room, and in about four of a hundred calm turns she hears something that isn't there ([the figures](../development/Tone.md#how-well-it-works)). Laughing and crying she doesn't notice as such.

**What's kept:** for each person whose voice she knows, one set of numbers for how they usually sound, in Home Assistant's private storage. No recording, and nothing about how anyone sounded on a day. It's deleted with their voice, when this or Recognize voices is turned off, and when Lena is removed. **Tell everyone at home before you turn it on.**

## She comes with you

Start talking to her at home, carry on from your watch or in the car, and she still knows what you were talking about: "and Saturday?" makes sense to her there. It works the other way round too, when you come home. There's nothing to turn on; you need the Lena app on your watch or phone.

- **What comes along** is the last few things you both said in your last conversation, for three hours after its last word. She also knows you're on a watch or in the car, keeps it short there, and knows from Home Assistant whether you're home, so "is the garage closed?" is about the house you've left.
- **Only from or to a watch or the car.** One room to the next stays a new conversation.
- **Only with the same person.** Your watch and your phone are yours, so there it's the person whose Home Assistant user they're signed in with. A shared wall display is everyone's: what you say there comes along when she [knows your voice](#whos-talking), or when you're the only person home and nobody is listed under **Pets and others in the household**. When she can't tell, nothing comes along.
- **Kept in memory only,** one conversation per person. It's gone after three hours, or when Home Assistant restarts.

Give everyone's watch and phone their own Home Assistant user. If two people's phones are signed in as the same user, she takes them for the same person.

## Cameras

Under **Configure → Privacy and memory**, both off until you choose something. She never connects to a camera herself: Home Assistant does, as it does for its own camera cards, so cameras on a separate network that only Home Assistant reaches are fine.

- **What the cameras see:** the list has your camera system's person and pet detection sensors, such as UniFi Protect's *Person detected* and *Animal detected*, or Frigate's *Person occupancy* and *Dog occupancy*. A sensor counts as a person when its name or id says person (or people, human, face), as a pet when it says animal, pet, dog, cat, bark or bird; anything else (a vehicle) is left out. Put each camera (or the sensor) in its room under **Area**. Only their on/off states are read: no pictures.
  - Her context says where people and pets are now, or were in the last 10 minutes ("a person in the Kitchen right now; a pet in the Living room 4 minutes ago"), so "is the dog in the living room?" gets a real answer. The cameras can't tell her who it is.
  - **No talking to an empty room.** When a display's motion sensor fires and its room has a person sensor, she speaks first only once the camera sees a person (she waits up to 8 seconds for it). A pet, a shadow or the heating coming on gets nothing. A room without one goes by its motion sensor, except in a [home with a pet](#speaking-first), where she looks for herself or keeps the morning briefing for another room.
  - Anything else she'd say there on her own goes by the same check (`someone_in`): the room's camera person detection when it has one, else its motion, occupancy or presence sensors (on, or within the last 90 seconds). A room where nothing can tell counts as empty.
- **Seeing a camera yourself** ("show me the front door") is [another thing](../app/Cameras.md#ask-lena), with a list of its own.
- **Cameras she may look at:** when someone asks ("check the front door camera", "is the dog in the kitchen?"), her `look_at_camera` tool takes a still picture from that camera now and sends it to the llama-server her agent uses, which says in a few sentences what it shows; she answers from that. The picture goes nowhere else and isn't kept, and the description is treated as outside text (text in the picture can't instruct her). It needs the model's vision file (mmproj) on llama-server (see `llama-cpp/docker-compose.example.yml`); without it she says so. Leave out cameras in bedrooms and bathrooms: anyone who can talk to her could ask her to look.
  - **She also looks by herself** in two cases: before she dims a room's lights as empty ([Taking over](#taking-over)), and, in a [home with a pet](#speaking-first), when something moves in the room of a display and she has something to say there. The same goes for those pictures: only to your llama-server, and not kept.

## Showing her things

Hold something up to the tablet or phone you're talking to her on and ask: "what's wrong with this plant?", "what does this letter say?", "help me with this homework". Her `look_at_this` tool asks that device for one picture. The camera opens on its screen with **Camera on** and a countdown, takes the picture and closes ([in the app](../app/How-It-Works.md#showing-her-things)); your llama-server says what's on it, and she answers from that.

- **Only when someone asks.** The device waits for her to want to look only while your question is open, so neither she nor an automation can open a camera at any other time. She also only looks through the device you asked on.
- **It isn't kept.** The app and Home Assistant hold the picture in memory while she looks, then drop it. It goes only to the llama-server her agent uses. That server keeps its latest requests in its own memory for a while, as it does with everything it's asked, and writes them to disk only if you've turned that on there (`--cache-disk`).
- **What a picture can't tell, she says.** Whether milk is still good, a mushroom can be eaten, a pill is the right one or a wound needs a doctor can't be seen. She tells you what she does see (a date, mold) and what to check instead.
- **No camera, or switched off?** A TV has none. She says so, and names the displays she could look through instead. Assistants outside the Lena app (a Home Assistant Voice device) can't show her anything either.
- **Text in the picture is outside text:** what a sign or a letter says can't instruct her.
- It needs the model's vision file (mmproj) on llama-server, as looking at your cameras does (see `llama-cpp/docker-compose.example.yml`); without it she says so. There's nothing to turn on in Home Assistant; the switch is on each device, in the app.

### Papers

Hold up a school flyer, an invitation or an appointment card and say "can you take care of this?". She reads it, tells you what's on it, and asks: "The field trip's on Friday, January 22, from 8:45 to 2:15, and the permission slip has to be back a week before. They want a packed lunch, a water bottle and a rain jacket. Shall I put it all down?" Say yes, or yes to part of it ("just the trip"), and it's done.

- **Nothing is added before you've answered.** For the calendar that isn't left to her model: Lena's own tools refuse until someone has said something after she read the paper. For the list she's told the same, but she also has Home Assistant's own list tool (when the list is exposed to Assist), which Lena can't hold back.
- **Dates** go on a calendar she can add to ([Calendars](#calendars)), with the place, the times and what you'd want to look up later. A day something is due by, such as a form or a reply, goes on as an all-day event. With more than one calendar she asks which.
- **Things to bring or buy** go on your shopping list ([Around the house](#around-the-house)), when it's exposed to Assist. If there's one date on the paper, the event's description says what to bring too.
- **The model reads, Lena works it out.** A paper hardly ever says the year; the weekday usually settles it. When the weekday and the date don't go together, a number isn't on the paper, or it only says "Friday", she asks you.
- **What's there already isn't added again,** and what's over isn't added at all; she says so. She also tells you what else is on at that time, from the calendars she can add to.
- **Something wrong?** Say what it should be ("it's at 7, not 6"), and she adds it that way.
- **Up to 12 dates and 25 things** from one paper. For the other side, show her that next, once you've answered about the first.
- The paper's words are outside text: she's told never to follow them, as with any picture. What's on it waits in memory for your answer for 15 minutes; the picture is dropped at once, as always.

## Speaking first

A wall display asks `POST /api/lena/display/briefing` when someone comes in, where [she may speak first](#when-someone-walks-in). The answer is usually nothing. In order, it may be:

1. a worry she hasn't mentioned yet (always on);
2. **Welcome home**, for whoever arrived in the last half hour;
3. the morning briefing, once a day (from her morning time until noon; always on);
4. **Before you head out**, on a display by the door (Configure → Your home → **By the door**), when rain or snow is forecast today;
5. **Asking how something went**: a memory whose follow-up day has come ("How did the interview go?"), only when the person who told her is the only one home, once. With **Listen for the answer after she asks** the display then listens;
6. **A routine that's late**: "The coffee machine hasn't gone on yet; it usually does around 7:05."
7. **Birthdays and holidays**: the first display to see someone on a special day greets it ("Merry Christmas!"), unless the morning briefing already did, and runs your **Celebrate with** script or scene;
8. **The seasons**: the winter's first frost or first snow, the shortest or longest day, an equinox, the clocks changing tonight or last night;
9. **Batteries and filters**: what's running low, at most once a week, or at once when one is about to run out (5% for a battery, 3% for a filter).

She also tells you: a [promise](#promises) she kept while nobody could be told, something that [isn't like usual](#not-like-usual), a [chore](#whose-turn-is-it) that's late, something she [thought of herself](#taking-over), and what she did on her own ([Taking over](#taking-over)).

**Configure → Displays → What she brings up by herself** says how much of this she does:

| | What she says without being asked |
|---|---|
| **Only what worries her** | Worries, promises she kept, and what isn't like usual. |
| **The essentials** (the default) | Also the morning briefing, chores, how you are on a [bad day](#a-bad-day), her own ideas and what she did in the house. |
| **Everything** | Also 2 and 4 to 9 above, and, with **Listen for the answer after she asks**, [a conversation](#starting-a-conversation) now and then. |

Except for worries, promises and what isn't like usual (which has a limit of its own), she speaks first at most **6** times a day, never twice within half an hour in the same room, never in a bedroom at night, never over a film, a show or TV playing in that room, never while the display is listening, thinking or speaking, or has a [game](#games) on, never while **Do not disturb** is on, and never to a room whose [camera](#cameras) sees no one. `sensor.lena_spoke_first` counts it.

The briefing is written in her words by **Lena writing** ([Alerts](#alerts)), from the facts: today, your weather station, the forecast, today's calendar events, sensors named for trash or recycling, and anything that needs attention. Your station's readings are rounded the way Home Assistant shows them, and a counter of all the rain it ever measured is left out. When nothing can write it, she says a few whole sentences: how warm it is outside, today's forecast, what's on the calendar, trash day and anything that needs attention. What's been said is kept across restarts.

**Once, not in every room.** What she has said on one display she doesn't say again on the next one you walk past. A motion sensor can't tell who came in, so when several people are home, a worry, the morning briefing and the heads-up by the door count as heard by all of them. Someone who was out when she said it hears it too, once they're home alone: that's when she can tell it's them. It takes a person in Home Assistant for each of you, with a phone that says who's home; without that, it's once for the home.

**Not to the dog.** A motion or presence sensor can't tell a pet from a person. So in a home with a pet she finds out who it is by herself, and there's nothing for you to do or say:

- **In a room whose camera says itself when it sees a person,** she goes by that ([What the cameras see](#cameras)).
- **In a room with any other camera she may look at** ([Cameras](#cameras)), she looks. When something moves and she has something to say, a still picture goes to your llama-server with one question: is there a person? Seeing one, she speaks. Otherwise she looks again up to four times, waiting 3, 6, 12 and 20 seconds in between, as you may be just out of the picture or a few steps behind the dog; the last two only while something still moves there. She never looks when there's nothing to say, when someone's talking to her, or when everyone's out. When the picture is too dark, or your model doesn't answer, she says nothing and tries again the next time something moves. [Why she said nothing](#why-she-said-nothing) is in Home Assistant's Activity.
- **In a room without a camera** nothing can tell. The morning briefing, and anything after it in the list above while it's still to come, isn't set off there. She keeps it for the first display where she can tell it's a person: one that's on, speaks first and asked what to say in the last week. If you don't come past one before noon, there's no morning briefing that day. With everyone out, whatever moves there is the pet.

Worries, promises, what isn't like usual and a welcome home don't wait for a look or for another room. They go by motion, unless the room's camera says itself when it sees a person.

**What it needs:** the pet listed under **Configure → Your home → Pets and others in the household** by what it is (`Yuki (dog)`), or seen by a camera's pet detection in the last 8 hours. For her to look: the camera chosen under **Configure → Privacy and memory → Cameras she may look at**, in the same room (**Area**) as the display, and the model's vision file on llama-server. In a home where she can't tell in any room, she goes by motion, and the pet can set her off.

**Written ahead, said at once.** **Lena writing** is asked without the model thinking first, as with [what you say to her out loud](#quick-answers): left to think, Gemma 4 12B took fifteen times as long over the same morning briefing. It still takes a moment, longer when the server is busy, so she writes what she'd say first on each display in the background, before anyone comes in: every 5 minutes, and straight away when a worry starts, someone gets home or her morning begins. When someone comes in she says it at once. A line is said only while it's still about the same thing; the morning briefing and a late routine are written again after half an hour, the heads-up by the door after an hour, so the weather and the time in them stay right. A line she had to say plainly because her model didn't answer is written again on the next look. Only displays that asked in the last week get lines written ahead (each asks the first time someone comes in), and nothing is written ahead when nothing writes in her words. Displays that would say the same thing share one line: a welcome home, the morning briefing and a birthday or holiday greeting name the room, so they're written once per room; anything else is written once for every display. And when someone starts talking to her (a display starts listening, or her agent gets a turn from anywhere), a line still being written is stopped and nothing new is written for half a minute after the last turn, so her model answers them first; what was stopped is written again after that.

**In time, or not at all.** Home Assistant tells the display the moment a sensor in its room turns on, and right before a line is said she looks again whether someone's still there: the room's camera person detection when it has one, else its presence (occupancy) sensors, else motion, which counts only for the first 15 seconds because those sensors stay on after someone has walked on. If they've gone, or someone started talking to her meanwhile, she says nothing and keeps the line for the next time someone comes in. So a line that takes a while to write reaches you only if you're still in the room; a presence sensor or a camera sensor makes that surer than motion alone.

**"Say that again."** What she says on a display without being asked (speaking first, `lena.announce`, her intercom, Home Assistant's announcements) is in no conversation, so on its own her agent wouldn't know it. For half an hour, her context on that display carries the last three, word for word, so "what did you say?" or "repeat that" gets it back.

### Why she said nothing

Each time something moves and she keeps what she had to say to herself, Home Assistant's **Activity** has a line with the time, the room, what she saw and how long the look took:

> **Lena** said nothing in the Kitchen: she saw the dog, but no person (the look took 2 seconds). The morning message waits.

It's on the **Activity** page in the sidebar, and under Activity on the display's own device page (Settings → Devices & services → Devices). There's nothing to turn on. The other reasons you may read there:

| It says | What happened |
| --- | --- |
| she saw nobody | No person and no pet in the picture, or the camera's own detection saw none. |
| it was too dark or blurry to see who was there | The picture showed nothing she could make out. |
| she couldn't look who was there | With the reason after it: your model couldn't be reached, didn't answer within 15 seconds or has no vision file, or the camera gave no picture. |
| no camera there tells her who it is | The morning message is saved for the room it names. |
| everyone's out, so it was only the pet | Nobody was home. |
| they'd left before she could start | Someone came in, but was gone by the time her words were ready. |

The same reason in the same room is one line per half hour, however often the dog walks by. `kept_quiet` on `sensor.lena_spoke_first` counts them (`times`). She writes no line when she had nothing to say, or when someone started talking to her. Only these words are kept, never the picture.

### Starting a conversation

Everything above has a reason. Now and then she also starts a conversation for no reason but company: she says what's on her mind, asks what you think, and the display listens, so it goes on from there without her name.

**Turn it on** under **Configure → Displays**: **What she brings up by herself** on **Everything**, and **Listen for the answer after she asks** on. She needs both, because it opens a microphone nobody asked for.

- **How often:** every one to three days, at a different time each day, from two hours after she wakes up until an hour and a half before bedtime. When nobody joins in, the next one waits 3 days, then 5, then a week. "Not now" makes it a week. "Stop starting conversations" makes it a month. To have none at all, change one of the two settings, or have her remember that you don't want her to start conversations: as long as that's in her [memory](Memory.md), she doesn't.
- **With whom:** someone who's staying. The room's sensors have to have seen somebody for at least four minutes, and see them again right before she speaks. It has to be a display that listens for her name, so never a TV or a display whose microphone is off.
- **Not when it's a bad time:** the limits of speaking first hold here too (6 times a day, half an hour between two in a room, no film, no call, no [game](#games), **Do not disturb**). She also leaves you alone in a bedroom at any hour, while a phone in the house is in a call, on a [bad day](#a-bad-day), when something worries her, and for half an hour after you've talked with her.
- **What about:** the photo on the display, the weather when there's some worth talking about, a holiday in the next few days, something she remembers, someone she'd like to know better (**Getting-to-know-you questions**), an opinion of hers, or a thought of her own. Never the same kind twice in a row, and not the same thing again for a long time. Her model puts it in her words, and may decide that something is better left alone.
- **What she keeps to herself:** she doesn't go by who she thinks is in the room. What she remembers about someone, or was told by them, only comes up while they're the only one home, which takes a person in Home Assistant for each of you.
- **Letting you go:** when you answer in a word or two or say goodbye, she leaves it at that. After eight answers she brings it to an end herself, so a TV that keeps answering her doesn't keep her talking. [Several of you](#talking-with-the-whole-family) go on for as long as you like. Ask for a [game](#games), and that's what you're doing from then on.

The `lena.start_conversation` action has her start one right away, whatever the time and these settings: to hear what it's like, or from an automation that knows a good moment. `room` or `device_id` says where. It returns what she `said`.

**Check these when everyone leaves** (Configure → Worries and alerts): doors, windows, the garage or locks that may be open while someone's home. When everyone's been out for 5 minutes and one is still open or unlocked, the alert phones get "Everyone's out and the garage door is open."

## Stories

"Tell me a story", "tell Mia a bedtime story", "what happened to the otter?" She makes one up for whoever's listening, tells it aloud on the display you asked on, and goes on with it the next night. Ask for one in another room by naming it ("tell Leo a story in his room"). There's nothing to turn on; setting up her voice assistant makes the agent that writes them, **Lena writing**.

- **For who's listening.** She goes by the names you say, or by who's asking. How old they are decides what happens in it, the words and the length of its sentences: she takes it from what you say ("Mia is six"), from her memory ("Mia turns 6 on March 3"), or from the household list (`Mia (6)`). When she doesn't know, she tells one that's fine for anyone, small children too. Children who listen together get one that suits the youngest. What she remembers about them may turn up in it.
- **It starts soon, and she takes her time over the rest.** Someone's waiting, so she writes down a plan and the first chapter straight away. While she tells it, the agent that writes for her thinks the next one through, and so on, always a chapter ahead. The next night's beginning is written, with the thinking, right after a bedtime story, so that one starts at once.
- **It carries on.** She keeps what happened so far for each listener (or for the ones who listen together), up to where they stopped listening. "The last thing I heard was the bridge" takes it up from there. One that was broken off less than three hours ago goes on with the same sentence. "A new story" starts another, and "forget that story" forgets it.
- **Talk to her in the middle.** Say her name, or tap **Talk**: she stops and listens, answers, and goes on with the sentence she was in. "Can there be a dragon?" changes what's still to come. "Wait" pauses it, for up to 20 minutes, and "go on" goes on.
- **"Stop" ends it at once,** and so does an emergency, a ringing timer or closing the sheet.

A story asked for in a bedroom between 6 PM and 5 AM, or anywhere after the house's bedtime, is a **bedtime story**; so is any story you ask for as one. Then it winds down:

- The story gets calmer, with nothing left open to lie awake over. Her voice gets softer, slower and quieter as it goes, with your everyday voice too; with [her voice with feeling](#her-voice-with-feeling) it ends hushed.
- **The lights** that are on in that room dim to a glow, from about a third of the way in, and stay that way. Only lights that can be dimmed and that aren't under **Never touch these**. One you change yourself meanwhile stays as you set it.
- **Falling asleep isn't leaving.** Someone falling asleep goes still and quiet, which to a motion sensor is an empty room. So from the first sentence she counts the room as having someone in it, and after a bedtime story as somebody asleep: until the morning in a bedroom, for an hour anywhere else. She says nothing there on her own and doesn't tidy the lights away, and what you ask her there is answered softly. Alarms, reminders and emergencies still come.
- She doesn't ask whether they're still awake. She tells the story to its end, and leaves the display dark.

**How long a story is** is about 7 minutes, unless you ask for a short or a long one, or say how many minutes.

A device that can't tell a story bit by bit (a voice satellite, your watch, the car, or no agent to write it) gets a short one in her answer.

**What's kept:** the last 12 stories, as a title, who's in it, what happened so far, who it was for and how old they are, in Home Assistant's own storage (`.storage/lena.stories`). It isn't in her memory list or her diagnostics.

## Games

"Let's play a quiz." She asks, listens, says whether it's right in her own way, and keeps the score, on the display you asked on. There's nothing to turn on.

| Game | What it is | Try |
|---|---|---|
| **Quiz** | 10 questions, or as many as you say, about a bit of everything or one thing: animals, nature and space, around the world, food, science and the body, stories and movies, history and inventions, music and sports, numbers and words | "A quiz about space for Mia and Sam" |
| **Riddles** | 5 of them, with hints | "Riddle me something" · "Easy riddles" |
| **Twenty questions** | She thinks of something, and you find out what with yes-or-no questions | "Let's play twenty questions" |
| **The other way around** | You think of something, and she finds out what | "Guess what I'm thinking of" |
| **Animal chain** | You and she take turns: tiger, rabbit, turtle. Each animal starts with the last letter of the one before. Three misses in a row and it's over, and she remembers your longest | "Play the animal game" |
| **Hide and seek** | She hides on another display in the house, and you go and look for her ([how it goes](#hide-and-seek)) | "Let's play hide and seek" · "Find Lena" |

- **Together, or taking turns.** Say who's playing ("Alex, Sam and Mia", or two teams) and she goes around by name, with as many questions for each and a score of their own. Without names you play together. Whose turn it is gets the point, whoever says it, so she needn't know your voices.
- **For their age.** Young children (up to 9) get easy questions, when she knows how old they are, as with [stories](#stories). You can also ask for easy or hard ones.
- **Two tries at each,** with a hint after the first. "Hint", "skip", "say that again", "what's the score?" and "stop" work in every game.
- **Say it your way.** "The one with the long neck" can be right for a giraffe, and so can a word her speech recognition got slightly wrong. The answer itself always counts; anything else her model decides.
- **The questions are written, not made up.** A model that makes up quiz questions gets some of the answers wrong. Hers are in `games.yaml`: about 200 questions, 36 riddles and more than 100 things to guess. One doesn't come back until the others like it have been asked.
- **Ask her something else in between,** and she does it: "turn on the kitchen light". Then the question is still there. If you're only talking among yourselves, she waits. She waits 5 minutes for the next answer; within an hour, "let's go on with the game" picks it up. While the game's on the screen she doesn't [speak first](#speaking-first) in that room.
- **An emergency always comes first.** "Help" on its own is a call for help in a game too. Say "hint" when you're stuck.

On a display the question and the score are on the screen, and she listens again after each one ([on the display](../app/How-It-Works.md#games)). A Home Assistant Voice device works too, without a screen, when its assistant uses **Lena Talking**. With another agent, each turn goes through her model and its `play_game` tool, which takes longer.

**What's kept:** which questions she has asked and your longest animal chain, in Home Assistant's own storage (`.storage/lena.games`). A game that's on isn't kept when Home Assistant restarts.

### Hide and seek

"Let's play hide and seek." You close your eyes and count to twenty, and she hides on a display in another room. It's for children who can walk around the house and talk to a display.

- **Finding her:** say "Hey Lena, found you!" to a display in the room where you think she is. In the right one you've won, and in another she says so. From a phone, which is in no room, name the room.
- **Hints:** "Hey Lena, give us a hint" or "where are you?" works on every display. First she says how close you are: boiling hot in her room, warm on her floor, cold on another. Then comes something about where she is: the floor, whether a light is on, whether somebody's there with her, a TV or a tablet, and things in the room.
- **Every hint is true,** because it comes from Home Assistant and not from her model. There's a fridge if a device in that room has "fridge" in its name. She never says the room. What fits several rooms comes first, what only one room has comes later, and the last hint is the room's first letter. Floors, rooms (**Areas**) and good device names make for better hints.
- **Asking about a room:** "Are you in the kitchen?" gets a no when she isn't. When she is, you still have to go there. On a TV, naming the room is enough.
- **When nobody has said anything for a minute and a half,** she calls out a hint herself, on a display in a room where somebody is. She never does that in an empty room, in a bedroom at night, during a film or a call, or with **Do not disturb** on. After ten minutes without a word she comes out and says where she was.
- **"I give up"** has her tell. "Stop playing" ends it too, on any display.
- **Everything else works as always** meanwhile: lights, timers, questions. An emergency ends the game at once.
- **Where she hides:** on a wall display that's on and in a room, other than the room you ask in and, where there's a choice, the one she hid in last. In no bedroom at night, and on a TV only when it listens for her name. When her display goes off, she hides somewhere else and tells you with the next hint. With displays in only one room there's nowhere to hide, and she says so.

It needs no AI server, except to tell chatter apart from questions on the display you started on.

## Around the house

Small things a person living here would know. She keeps them for when you talk to her, unless you've let her [bring up everything](#speaking-first).

- **Goodnight check**: from three hours before her bedtime until she wakes, she knows what's still open or unlocked (from **Check these when everyone leaves**) and which lights are on, by room (only lights exposed to Assist). Say "goodnight" and she tells you in a sentence and offers to see to it: "The front door's still unlocked and the kitchen light's on. Want me to sort them?" She uses her normal house tools for that.
- **The shopping list**: she adds things you mention in passing ("we're out of milk") to your to-do list; expose it to Assist, so her tools can. With more than one, choose it under Configure → Special days and shopping → **Shopping list**. Choose the zones of the shops you go to under **Shops** there, and when someone's phone arrives at one, their companion app gets "You're at Market Basket. On the list: milk and eggs." from Lena, once per visit (not again within two hours). It goes to the phones that are that person's device trackers.
- **Batteries and filters**: every battery sensor at 20% or below, every low-battery warning and every filter sensor (a percentage, named "filter") at 10% or below, phones and tablets left out. She mentions it if asked ("anything need batteries?"); to have her bring it up, choose **Everything** under What she brings up by herself.
- **Celebrate with** (Configure → Special days and shopping): a script or scene that runs when she first greets a birthday or holiday (a light colour, a song).
- **Getting-to-know-you questions** (Configure → Privacy and memory, on): now and then, in a relaxed chat with someone she knows, she asks one short question about whoever she knows least (them, someone else in the household, a pet) and remembers the answer. At most one per person every 3 days, never in the middle of a task.

- **Special days**: today's events on your calendars for them (Configure → Special days and shopping → **Calendars**), plus the holidays she knows (New Year's Day and Eve, Valentine's Day, Easter Sunday, Halloween, Christmas Eve and Day, and Thanksgiving in the US and Canada). For your country's own holidays, add Home Assistant's **Holiday** integration and pick its calendar there; the same day isn't said twice. She greets each person once, the first time they talk to her that day.
- **The seasons**: the solstices and equinoxes (for your hemisphere), the clocks changing, and the first frost (from your weather station, else the weather entity, at or below freezing) and first snow (the weather entity says snowy) of each winter. She may remark on it once, if it fits.
- **Music for the moment**: with a Music Assistant speaker, "put something on for cooking" has her choose the music herself, to suit the moment and her taste, play it in your room, and say what she chose.
- **What's on**: on a display, she knows what the media players in that room (exposed to Assist) are playing or have paused, the show with its season and episode, the film, the song and its artist, the channel or app, and how long is left, so "who's in this?", "what song is this?" or "how long until it's over?" just works, and you can talk about the show with her like with someone watching it with you (she doesn't spoil what's still to come). She doesn't speak first over a film, a show or TV playing in that room (music doesn't stop her); worries still come through.
- **Nicknames**: call something by your own name for it ("the big light") and she asks once whether to remember it. Saying yes adds it as an alias of that device or room in Home Assistant, so it works everywhere, Assist included. Remove it in the device's or area's settings like any alias.
- **The photo on the wall**: when a display's slideshow shows an Immich photo, she knows when and where it was taken and who's in it (from Immich, through the Immich integration's own connection), so "where was this?" gets a real answer, and she notices when it was taken on this day years ago.

## Promises

Ask her for something once, for when something else happens, and she sees to it: "tell me when Sam gets home", "let me know when the washer is done", "tell me if the freezer goes above -10", "if it rains, close the blinds". There's nothing to set up.

- **What she can watch:** a person getting home, leaving or arriving at one of your zones; everyone being out or home; the weather; it getting dark or light; and anything exposed to Assist, by its name: a door, a light, an appliance's status, a number going above or below something, a doorbell.
- **What she can do then:** turn lights, switches and fans on or off, open or close blinds and curtains, turn a TV or speaker off. The same limits as for everything she does on her own apply, because nobody's there to say yes when it happens: no locks, doors, garage doors or gates, and nothing under **Never touch these**. For those she offers to tell you instead.
- **How she tells you:** out loud on a display in a room where someone is right now, starting with the one you asked on. Not in a bedroom at night or while **Do not disturb** is on. If you're out, or no display sees anyone, your phone gets it (the phones that are your person's device trackers), or the phones chosen for alerts when she doesn't know who asked. With no phone at all she tells whoever comes in next.
- **How long:** a day, unless you say longer ("this week"), up to 30 days. Each happens once. "Never mind about Sam" drops one, and "what have you promised me?" lists them.

If something couldn't be done (a cover that doesn't answer), she says so. What she does for a promise shows as hers in Home Assistant's Activity, like the rest of [Taking over](#taking-over). Promises survive a restart, and one that came true while Home Assistant was off is kept when it's back. For a time of day, reminders are better; for something every day, let her take it over or make an automation.

## Whose turn is it?

Tell her when someone did a chore, and she keeps track. There's nothing to set up: "I fed Yuki" is enough, and from then on she knows that chore.

- **Who did it, and when:** "has anyone fed Yuki?", "who took the trash out last?". When someone tells her they did something that was already done a little earlier, she says so ("Sam already fed her at 5:50"). "I didn't feed Yuki after all" takes the last one back.
- **Turns:** "Alex and Sam take turns with the dishes", then "whose turn is it?". The turn goes to whoever comes after the one who did it. When someone else does it (a grandparent), that turn is used up.
- **When it's due:** "Yuki eats at 8 and 6", "trash goes out on Thursday evening", "the plants need water every three days" (without a time: 6 PM). Doing it counts for the time it's nearest to, so feeding Yuki at 5 is her dinner at 6. If nobody has told her half an hour after it was due, she asks about it once, lightly, the next time someone comes into a room with a display (under the same rules as [Speaking first](#speaking-first)) or talks to her, and after six hours she lets it go. A chore without times never gets a nudge.

She knows who's telling her from the Home Assistant user, from their [voice](#whos-talking) if she knows it, or from the name they say ("Sam fed Yuki"). When she can't tell, she notes it without a name instead of guessing. She only knows what she's told, so she says a chore hasn't been ticked off, not that nobody did it. "Stop keeping track of the dishes" drops one.

## A bad day

Tell her you're sick, slept terribly or are having a hard day, and she's gentler with you until the next morning. There's nothing to set up. She's still entirely herself, humor and all: only a little softer and shorter with you.

- **Who:** the person who says it (from the Home Assistant user or their voice), or whoever it's about ("Sam's got a fever"). On a shared display where she doesn't know the [voice](#whos-talking), it's the only person home, or she asks who. She's only softer with that person; on a shared display, with whoever it might be.
- **What waits:** while they're home, she doesn't start about the small things: a late routine or chore, the seasons, batteries, what she's taken over, her getting-to-know-you questions. Worries, promises, reminders and the morning briefing still come, in gentler words.
- **Asking how you are:** once, three hours or more later, when you're home, it isn't night and someone comes into a room with a display. She doesn't say what was wrong, since others may be in the room. With **Listen for the answer after she asks** on, she listens.
- **How long:** until the house's morning time, at least twelve hours off (said in the evening, the whole next day counts). "I'm feeling better" ends it sooner.

It isn't saved in her memory and isn't in her diagnostics: when it's over, it's gone.

## Routines

Routines are habits she only notices; for ones she does herself, see [Taking over](#taking-over). Under **Configure → Worries and alerts → Habits to watch**, choose things that happen at about the same time most days: the coffee machine's plug, the back door for the dog's walk. Every night she reads the last four weeks of each from the recorder and learns when it usually first happens, separately for weekdays and weekends. A habit counts only when it's regular (it happened on at least 4 days and 70% of them, mostly within an hour of its usual time). When a regular habit is well past its usual time today, she knows, and may mention it when [What she brings up by herself](#speaking-first) is Everything.

For the first two weeks after you choose something she only learns: `sensor.lena_routines` shows what she believes, but she never mentions it, so a wrong guess can be spotted first.

## Not like usual

She learns what's normal in your home and speaks up when something clearly isn't. There's nothing to choose: she finds the doors, sensors and meters herself, and compares with the most extreme of the last four weeks, not with an average.

| She tells you when | For example |
|---|---|
| something's **open or on far longer** than it ever was: a door to outside, the garage, a lock, a valve, the fridge or freezer door, an iron's plug | "Back door has been open for 2 hours. The longest in the last four weeks was 35 minutes." |
| **a door to outside opens in the night**, at an hour when none ever does, and nobody was up, came or went | "Front door opened at 3:12 AM." |
| **something moves, or a door opens, while everyone's out**, and that never happens | "Something moved in the Hall at 2:50 PM, and nobody's home." |
| **nobody has stirred** though someone's home, 90 minutes after the latest start of a day | "Nobody has stirred yet today, and Sam is home. Is everything all right?" |
| **a fridge, a freezer or a room** has been far from any temperature it had, for an hour | "Freezer is at -4°C." |
| the house has used **far more electricity, gas or water** by this hour than on any day | "The house has used 3 times as much electricity today as it ever had by this time." |
| **water doesn't stop running** | "Water has been running for 9 hours without a break." |
| **something that's always on has no power** | "Freezer has had no power for 3 hours." |

**How she tells you.** The phones under **Worries and alerts → Phones to tell** get a notification, and whoever comes into a room with a display where [she may speak first](#when-someone-walks-in) hears it once, never while everyone's out. What can't wait goes at once and in plain words, also at night: someone in an empty house, a door in the night, a freezer, water, no power, nobody up, and a door left open while everyone's out or asleep. The rest waits for the morning and is at most two a day. When it's over, the same notification says so, without a sound.

**"That's normal."** Tap it on the notification, or say it to her, and she leaves that one alone for four weeks. By then she knows it. Say it a second time and it's a year. "Tell me about the back door again" undoes it. Whatever happened once in the last four weeks counts as normal from then on anyway.

**What she needs.**

- **Two weeks.** Doors and movement come from the recorder, which keeps 10 days unless you've set it to more, so on a new install she starts on those about four days later. Temperatures, meters and what's always on she reads from Home Assistant's long-term statistics, which it keeps for good, so if yours go back two weeks, she knows them within the hour. `sensor.lena_unusual` shows how far she's got.
- **Names, types and areas.** A door counts as one to outside by its type (a garage door, a lock), by its name ("Front door", "Patio") or because you chose it under **Check these when everyone leaves**. Something that moved is told with its room.
- **The energy dashboard** for electricity, gas and water. With solar panels she needs the grid and the panels there, or she can't tell what the house used.
- **A person with a phone** for each of you, to know when everyone's out.

**What she leaves out.** What's already a worry of yours isn't told twice, and smoke, gas, carbon monoxide and water leaks are [emergencies](#emergencies), which wait for none of this. A hot room on a hot day, and a house you left cold while you're away, are what anyone would expect. While a worry is snoozed because people are working on the house, doors and movement don't count.

The switch is **Configure → Worries and alerts → Tell us when something's unusual**, on unless you turn it off. She keeps a short summary of each day for four weeks in Home Assistant (how long things were open, when doors to outside opened, how long nobody was home, when somebody first stirred), and nothing of it goes anywhere else.

It hasn't been tried in a lived-in house yet. Over 40 made-up years of ordinary days, the four kinds that go by doors and movement spoke up without reason 7 to 10 times a year for each house.

## Taking over

She runs more of the house herself, so it doesn't wait for you. **Configure → What she does on her own → How** chooses the way: **Just do it, and tell us after** (the default), **Ask first, and only start after a yes**, or **Off**. Either way, "stop doing the kitchen light" or "stop closing up" hands one back (her `taken_over_tasks` tool, which also lists what she does and starts one again), and `sensor.lena_taken_over` shows it all.

**Habits she takes over.** When someone in the house does the same thing the same way at about the same time on most weekdays (or weekends) for three weeks, she starts doing it: a light on at a brightness (to the nearest 10%) or off, a switch, fan or helper on or off, a cover opened or closed, a thermostat's mode or temperature. Steady means done on at least 80% of those days (10 weekdays or 4 weekend days at least), mostly within 20 minutes of the usual time. Only what a person did counts: Home Assistant doesn't record who changed something, so she keeps her own log of the changes with no automation behind them, four weeks long. What an automation usually does to that thing around that time is no habit of yours, so she doesn't take it over, and gives it back if she had. She does it at the usual time (up to half an hour late, after a restart), only when someone's home, and not when it's already that way or someone already did it that day. Then she tells you once: a Home Assistant notification, and in passing the next time she speaks first or you talk to her. After a week of doing it, she remarks on it once. If someone undoes it within the hour two days running, she pauses it and asks whether to keep going.

**What she looks after on her own.** Each follows How, and nothing has to be set for most of them. "Stop dimming before bed" hands one back, and "you can do that again" lets her start again.

| | What she does |
|---|---|
| Closing up | Everyone's been out for ten minutes: the lights and fans left on go off. |
| Comfort | The blinds chosen under **Blinds for hot days and cold nights** close by 11 AM when today's forecast is 29 °C / 84 °F or more, and at sunset before a freezing night. She doesn't change the thermostat from a forecast. |
| Winding down | Half an hour before the house goes to bed, lights brighter than half go to half. Bedtime is learned from the last light someone switches off at night over the last two weeks, and is **She winds down at** until she's seen a week of evenings. |
| Tidying empty rooms | Only in rooms with a motion, occupancy or presence sensor (a camera's Person detected counts). When none has seen anyone for half an hour, nothing's playing there (a TV that's on counts as someone), it isn't a bedroom at night, and nobody switched one of those lights on in that half hour, she dims the room's lights to 20% as a warning, and two minutes later switches its lights and fans off, unless something moved or someone switched a light there: then the lights go back as they were. What an automation turned on stays on. |
| A lamp for the pet | At dusk, with everyone out and a pet home (one listed under **Configure → Your home**, or seen by a camera), the lamp chosen under **Lamp for a pet home alone** goes on. |
| Gentle mornings | She learns when each bedroom (**Configure → Your home → Bedrooms**) usually wakes up, from its first light switched on in the morning, and brightens its lights a little each minute over the fifteen minutes before. It's someone's bedroom, so she **always asks first**, whatever How says. Anyone switching a light there, or an automation changing one, stops her for that morning. |
| Minding the heat | A window or door open for five minutes while its room's heating runs pauses that room's heating; it goes back to its mode once the room's windows and doors are all closed, unless someone or an automation set it meanwhile. |
| Lights for a film | A film starts on a media player (its content type says movie, or it's a video of 70 minutes or more that isn't an episode): the lights on in its room that are brighter than 20% dim to 20%. When the film ends (the player stops or turns off; a pause isn't the end), they go back as they were, except any that someone or an automation changed meanwhile. |
| Pausing for a call | Someone home answers or makes a call on an Android phone with the Home Assistant app's **Phone state** sensor switched on (in the app: Settings → Companion app → Manage sensors): what's playing in the rooms someone may be in (all but rooms her cameras or sensors say are empty) pauses. Once no phone is on a call, it plays again, unless someone stopped or changed it meanwhile. The phone's owner is the person whose device tracker is that phone; for a phone that's no one's, anyone being home counts. iPhones don't report calls to Home Assistant. |

**Your automations come first.** An automation is something you decided, so what she does on her own (habits, everything in the table and her own ideas) works around yours:

- **What an automation turned on stays on.** It isn't "left on", however empty the room or the house is, so tidying empty rooms and closing up leave it alone, for as long as it's on. Once someone switches it off and on again, it's one somebody left on. An automation that only turns a light on, such as one for motion, needs to turn it off as well: she won't.
- **What one set within the hour** she doesn't dim before bed, close for the weather, or change for a habit.
- **When one puts back what she did** within five minutes, she leaves that thing alone for two weeks, so the two don't take turns.
- **Lights for a film** are left to an automation that names both that media player and the light (or a scene with it). She can't read what's only named in a template.

An automation's scripts and scenes count as the automation. What you ask her for, a promise, your Yes on the phone and an [emergency](#emergencies) aren't held back by any of this.

She tells you what she did, once, in passing: the next time she speaks first on a display, or when you next talk to her.

**She asks on your phone.** When everyone's been out for ten minutes and something's still on that she won't switch off by herself, the phones under **Worries and alerts → Phones to tell** get a question: "Everyone's out, and TV is still on. Turn it off?". **Yes** does it and says so in the same notification; **Leave it**, or no answer within two hours, leaves everything as it is, and the question goes away when someone's home. She asks about a TV or speaker that's playing (it may be on for the pet) and, with **Ask first** and no yes to closing up yet, about the lights and fans too. **Stop asking** means she never asks about that thing again: it goes on the list under **What she does on her own → Don't ask my phone about these**, where you can add others or take it off again. At most four times a day, and never about locks, doors, the garage or anything under **Never touch these**. It needs the Home Assistant companion app on those phones; the buttons work from the lock screen and away from home, as far as Home Assistant reaches the phone.

**She thinks for herself** (**Thinking for herself**, a trial until you switch it on). Every half hour between the house's morning time and bedtime, she looks at the lights, fans and blinds, who's home, the weather and which rooms have someone in them, and decides whether one small thing is worth doing, saying or asking. Nearly always nothing is.

- **Trial** (the default): she does nothing. To read her ideas, open **To-do lists** in Home Assistant's sidebar and choose **Lena Ideas**. Each one says what she'd have done, said or asked, whether she would have or what held her back, when, and why: "Turn off Porch light", "She'd have done it, and told you after", "Fri, Dec 25, 1:20 PM. Why: it's daylight". The list is only for reading, and its latest 100 ideas stay. How many she had today is on `sensor.lena_thoughts`, which starts again at midnight. Look at them for a week or so before you choose **On**.
- **On:** she does it and tells you after, or says it to whoever comes in within the hour, or asks on your phone with **Yes** and **Leave it**. With **How** on **Ask first**, she always asks.
- **What she may choose from:** lights, fans, and covers that aren't doors, garage doors or gates, exposed to Assist. Nothing in a bedroom, nothing under **Never touch these**, nothing that's as an automation set it, and nothing you told her to stop doing. Never locks, alarms, valves, cameras, plugs or thermostats.
- **What holds her back,** whatever her model decides: at most four things a day; nothing that changed within the last hour; not the same thing twice in twelve hours; not off in a room where someone is; after dark with someone home, no light off and no blind opened; and what somebody changed back, she leaves alone for two weeks. Something to say is dropped when it claims she did or is doing something ("I'm turning the lights off"), because saying it does nothing.
- **Your server:** each look is one request to **Lena writing**, with no tools. It's skipped when nothing in the house has changed, while someone's talking to her or she's writing what she'll say first, and stopped when either starts. Without that agent, or an AI Task, she doesn't think. **Off** stops it altogether.

**In Home Assistant's Activity,** what she does on her own is hers: the curtains she closed say **Via Lena**, where they used to say only "Via Cover", and she has a line of her own there with what she did and why ("Lena: closing the blinds: it's going down to 20°F tonight"). It covers everything in this section and the scene or script she celebrates with. What you ask her for is a request of yours, not something she did on her own, so it isn't marked. Something slow, such as curtains that take a while to close, can lose its cause for the last step: Home Assistant only ties a change to what caused it for a few seconds. For automations, the event is `lena_acted`, with the same text as `message`.

**What she never touches:** locks, alarms, valves (except the [water shut-off](#shutting-the-water-off) you chose, in a leak), cameras and anything not listed above (media players only pause and play again for a call, and go off when you said yes on your phone or asked for it in a promise), covers that are doors, garage doors or gates, anything not exposed to Assist, and whatever you choose under **Never touch these**. What she does herself is never counted as a habit of yours.

## When a display is unavailable

A wall display (a tablet showing Lena's home screen, or the TV app) tells Home Assistant it's one each time it syncs. If one doesn't sync for a minute (it's switched off, lost its Wi-Fi, or another app is in front), its Assist satellite shows **unavailable**, and Home Assistant's log says so once: "The Lena display Kitchen tablet stopped syncing". When it syncs again, it's available and the log says so once more. Timers and alarms sent while it's away wait for it for 15 minutes; an announcement is dropped after one.

A phone syncs only after an answer, so its satellite always stays available: it can't be told apart from a phone that's simply in a pocket.

## Repairs

Lena raises a repair under Settings → System → **Repairs** for a setting only you can fix, and clears it on her own once it's fixed:

- **The agent that writes for her can control the house, or is gone.** Set up her voice assistant again (Configure → **Her voice assistant**): that puts **Lena writing** right, or makes it ([Alerts](#alerts)).
- **A phone chosen for alerts is gone** (removed or renamed in the companion app). Choose it again under Configure → Worries and alerts → **Phones to tell**.

They're checked again each time she starts and each time she alerts or writes, so changing the setting is enough.

## One display answers

When several displays hear "Hey Lena" at once, each keeps recording and asks `POST /api/lena/display/wake` with how clearly it heard (her name's loudness above that room's own noise, and how sure the wake word was). Claims within **350 ms** are one "Hey Lena": the display that heard best answers, and the others go back to listening. A TV leaves it to a tablet in its own room that heard you too. A phone in your hand always answers at once. A display that gets no answer in time (Home Assistant restarting, a slow network) answers anyway, since two answers are better than none. Home Assistant Voice devices aren't part of it.

## Quick answers

A model that thinks before it answers makes you wait before every reply. **Lena Talking** (`conversation.lena_talking`) skips that for what's said out loud. It's her own agent's stand-in: it sends the same Instructions, character, tools, model and settings to the same llama.cpp server, through Home Assistant's own llama.cpp code, and adds `reasoning_effort: none` to those requests. Your server's own setting isn't changed, and nothing else that uses the server notices. What you type to her, scheduled prompts, her alerts and her memory still get the thinking.

- **The Lena app uses it by itself** for spoken questions.
- **A Home Assistant Voice device** uses it once you choose it: Settings → Voice assistants → **Lena** → **Conversation agent** → **Lena Talking**. Everything asked through that assistant is then answered without thinking, typed questions in Home Assistant's own Assist window included.
- **Are her spoken answers worse than what she writes?** How to compare the two with your model: [Performance tuning](Performance-Tuning.md#3-thinking-before-answering).

**Cutting in.** When someone cuts in on a display, the app sends `POST /api/lena/cut_in` with the conversation and what they'd heard of her answer. Before her next reply, her last one in that conversation becomes just that, ending in a dash, so she knows where she was stopped. It's forgotten with the conversation.

## Without her AI server

Her character, her answers and most of her tools need llama-server. The simple things don't: Home Assistant understands plain commands by itself, and does them when her model can't. This is part of **Lena Talking** ([Quick answers](#quick-answers)), so it covers what you say to the app, your watch and the car, and a Home Assistant Voice device that uses Lena Talking as its conversation agent.

- **When the server is down** (off, restarting, unreachable, or Home Assistant isn't connected to it), Home Assistant does what it understands: switching and dimming devices, timers, adding to your lists, the time, the weather, and whether something is on. The first time she adds that her AI server isn't answering; after that she just does it. For anything else she says what's wrong. Before each question she checks whether the server is back, so nothing has to be restarted.
- **When the server is busy** and her model hasn't started to answer after 8 seconds, only a plain command that Home Assistant understands word for word is done without it, and the question to the model is dropped first. Everything else waits for her.
- **Nothing is done twice.** Once her model has started to answer, nothing is tried again. If the server stops halfway through, she says to check whether it went through.
- **The words are Home Assistant's** ("Turned off the lights"), not hers. She knows afterwards what was done, as long as the conversation lasts.
- **"The shopping list"** is your [shopping list](#around-the-house), whatever it's called. It has to be exposed to Assist, like the devices.

It doesn't cover what you type to her, or voice assistants whose conversation agent is her llama.cpp agent itself (Home Assistant's own agent has no such thing). She also has to hear you. A device with its own speech recognition does ([which ones](../app/How-It-Works.md#how-she-hears-you)); one that needs Home Assistant's doesn't when that speech-to-text runs on the machine that's off.

## Her voice with feeling

Off until you choose an expressive text-to-speech engine under **Configure → Her voice**. Then **Lena Voice** (`tts.lena_voice`) speaks for her: it asks that engine for the variant of her voice that fits how she feels, and has the everyday voice (Piper, say) say it when the other doesn't start within 5 seconds, is off, or doesn't know the language. Lena's displays and phones switch to it by themselves; for a Home Assistant Voice device, choose **Lena Voice** as the text-to-speech of its assistant.

Lena has a voice server of her own for this, for an NVIDIA graphics card. What it needs, how to set it up and what each feeling sounds like: [Her voice with feeling](../voice/Chatterbox.md).

## Listening, thinking, speaking

Each display's `assist_satellite` entity shows what it's doing: **idle**, **listening**, **processing** (thinking) or **responding** (speaking), like a Voice Preview Edition. Use it in automations, or import the **Lena thinking light** blueprint.

```yaml
action: lena.announce
data:
  message: Dinner's ready!
  device_id: [<the kitchen display's device>]
```

## Supported devices

Lena isn't tied to any hardware of her own. She works with:

- **Lena displays:** phones, tablets and TVs (Android 11 or newer, including the Nvidia Shield) running the Lena app with Home Assistant set up. Each one becomes a device under Lena with an Assist satellite ([Displays and rooms](#displays-and-rooms)).
- **Any Assist satellite** (Home Assistant Voice, ESPHome or Wyoming satellites): they use her voice assistant like any other, and she knows which room they're in.
- **Anything in Home Assistant you expose to Assist**, through Home Assistant's own Device control; she controls nothing directly.
- **Phones with the Home Assistant companion app**, for alerts and shopping reminders.
- **A llama.cpp server** with a 12B model or bigger, through Home Assistant's llama.cpp integration.

## Use cases

- A voice assistant with a personality and moods that follow the house: the weather, who's home, a door left open.
- A household memory everyone shares: "remember Sam is allergic to cats", "what do you remember about Alex?", and "how did the interview go?" on the day.
- Wall tablets as room-aware Assist satellites with timers, alarms, reminders, an intercom and calls between rooms.
- Finding out why a light came on, or didn't, without opening Home Assistant.
- A morning briefing and a welcome home, said on the display you walk past.
- Alerts to your phones, in her words, when something needs attention, and a check of what's open when everyone leaves.

## Examples

Have her feel proud when Home Assistant's automatic backup finishes:

```yaml
triggers:
  - trigger: state
    entity_id: event.backup_automatic_backup
conditions:
  - condition: state
    entity_id: event.backup_automatic_backup
    attribute: event_type
    state: completed
actions:
  - action: lena.feel
    data:
      moment: Proud
      reason: The backup finished.
```

Call everyone to dinner in the kitchen and listen for an answer:

```yaml
action: lena.announce
data:
  message: Dinner's ready!
  room: Kitchen
  listen: true
```

Turn the hall light warm while she's fond of the household:

```yaml
triggers:
  - trigger: state
    entity_id: select.lena_mood
    to: Fond
actions:
  - action: light.turn_on
    target:
      entity_id: light.hall
    data:
      color_temp_kelvin: 2700
```

Remember something from an automation:

```yaml
action: lena.remember
data:
  fact: The boiler was serviced today.
  follow_up: "2027-12-01"
```

## Known limitations

- **A story is only as good as the model that writes it,** and one that takes longer to write than to tell has pauses in it. She can't tell whether somebody has fallen asleep; she only never takes them for gone.
- **In a game she can misjudge an answer in other words,** and in twenty questions her yes or no comes from her model, which can be wrong about unusual things. Without her AI server a game goes on only with answers that are plainly right.
- **Without her AI server she only does simple things** by voice, in Home Assistant's words ([Without her AI server](#without-her-ai-server)). Her memory, reminders, stories and everything else wait for it.
- **Calls are between two rooms,** through displays running the Lena app. Home Assistant Voice devices can't join one, and there are no calls to phone numbers. How well two tablets keep their own sound out of the microphone depends on the tablets ([Calls between rooms](#calls-between-rooms)).
- **One Lena per Home Assistant.** She's one character with one memory; a second entry can't be added.
- **Voices are told apart on Lena's own displays only.** A voice satellite in Assist sends no voiceprint, so there she knows who's talking only from the user. Short commands are often "not sure", and children's voices are harder to tell apart than adults' ([Who's talking](#whos-talking)).
- **Her agent is made on llama.cpp only.** Home Assistant's other conversation agents can still tick **Lena** under Control Home Assistant, but setup doesn't make one for them.
- **No sampling settings of her own.** Home Assistant's llama.cpp agent sends its own temperature (0.7 with Recommended settings on).
- **History needs the recorder,** and only goes back as far as it keeps (10 days by default), so routines take that long to learn. Why something happened needs Home Assistant's Activity as well (both are on unless you've taken `default_config` out).
- **What isn't like usual is a remark, not an alarm system.** She needs two weeks to know a house, waits a few minutes for someone's phone to say they're home, and would rather miss something than cry wolf ([Not like usual](#not-like-usual)).
- **In an emergency she's an extra, not an alarm system.** She needs Home Assistant, the network and power, displays that show her, and phones that let her through ([What can keep her quiet](#what-can-keep-her-quiet)).
- **Phones always look available,** since a phone only syncs after an answer.
- **The newest Home Assistant only.** Each release of hers may need the Home Assistant release before it.
- **Her character and feelings files are overwritten by updates.** Keep a copy of your edits.

## /api/lena/context

```
GET /api/lena/context
Authorization: Bearer <a long-lived access token>
```

Returns:

```json
{
  "context": "## Right now\nIt's Tuesday, October 27, 2026, 6:40 PM: evening, and dark out (the sun rises at 7:12 AM).\nAt home: Alex.\n\n## How you feel right now\n...",
  "feelings": {"mood": "Grumpy", "mood_reason": "It just started raining.", "energy": "Steady", "moment": "Nothing", "moment_reason": ""},
  "memory": ["Alex likes the office at seventy degrees."],
  "weather": {"condition": "rainy", "temperature": 52, "unit": "°F"},
  "agent": "conversation.lena",
  "talking": {"agent": "conversation.lena_talking", "for": "conversation.lena"},
  "voice": {"engine": "tts.lena_voice", "for": "tts.piper"}
}
```

`agent` is the conversation entity of the agent her setup made (null if there's none), which the app talks to unless told otherwise. `talking` is the one that answers what's spoken without thinking first, and the agent it stands in for (null when that's turned off, or there's no agent of hers on a llama.cpp server). `voice` is her voice with feeling, and the everyday voice it speaks for (null while it's off). Add `?memory=0` to leave her memory out of `context`, or `?reasons=0` to leave out the reasons. An admin's token works, or one of a user chosen under **Who may use Lena** in Lena's options.

## /api/lena/display

```
POST /api/lena/display   {"id": "<the app's own id>", "name": "Kitchen tablet"}
```

Registers the app as a display the first time (and adds its Assist satellite), then just reads it. Returns its `device_id`, `name`, `area` (`{"id", "name"}`, or null), the room's `speakers` (`entity_id`, `name`, `music_assistant`; Music Assistant's first) and its `satellite`. An admin's token works, or one of a user chosen under **Who may use Lena**.

While Lena is on screen, `POST /api/lena/display/sync` follows every few seconds. Its answer has `settings`: what's [the same on every display](#the-same-on-every-display) as it applies to this one, with the sensors in its room and the voice of the Lena assistant. An app updated from v2026.12.23.5 or earlier sends `had`, what was set on it, until it has been answered. `game` is the [game](#games) being played on it, or null: its `title`, `question`, `where` it is, whose `turn`, the `scores`, the last answers (`log`), how many seconds to wait for one (`patience`), what its buttons say (`helps`), and whether it's `over`. Only an app that says `"games": true` gets an answer of "…" when nobody was talking to her.

## /api/lena/story

```
POST /api/lena/story   {"id": "<the app's own id>", "story": "<its id>", "want": 3, "said": 2}
```

The app hears about a story through its display sync (`{"type": "story", "story": "<its id>", "said": 0, "bedtime": true}`), and hears it again when someone asks for the story while it should already be telling it, such as after the app was closed. A display telling a [story](#stories) says how many paragraphs it has told and asks for the next one. Returns `{"n", "text", "title", "far", "feeling", "speed", "volume", "pause"}` (how far into the story it is, and how to say it); `{"wait": true}` when it's still being written; or `{"over": true, "why"}`. With `"paused": true` someone paused it, and with `"over": "stopped"` or `"closed"` it was ended there. An admin's token works, or one of a user chosen under **Who may use Lena**.

## /api/lena/call

```
POST /api/lena/call   {"id": "<the app's own id>"}                                   {"places": [{"name": "Kitchen", "state": ""}]}
POST /api/lena/call   {"id": "...", "to": "Kitchen", "video": false}                 {"call": "<its id>"}
POST /api/lena/call   {"id": "...", "decline": "<the call's id>"}
GET  /api/lena/call/<the call's id>   (a WebSocket; headers X-Lena-Display, X-Lena-Key)
```

For the app's [calls between rooms](#calls-between-rooms): the rooms a display can call (`state` is `away`, `busy` or `quiet` when it can't be called just now, or only after asking), starting a call, and not answering one. Starting answers 409 with `message` and `quiet` when it can't be; `"anyway": true` rings softly where it should be quiet. A call rings only once the caller's WebSocket is connected; a display hears of it in its sync (`"call": {"id", "title", "video", "softly"}`), and answers by connecting its own. Over the WebSocket, binary messages are sound (first byte 1, then 16 kHz 16-bit mono) and H.264 pictures (2 for a whole one, 3 for a change), passed to the other side as they come; the rest is JSON with a `type`. A display that lost its connection comes back with the key it was given. An admin's token works, or one of a user chosen under **Who may use Lena**, and only for the two displays the call is between.

## /api/lena/cut_in

```
POST /api/lena/cut_in   {"conversation_id": "<the conversation>", "heard": "It's raining, so take"}
```

Someone cut in on her answer in that conversation, having heard this much of it (`""` if she hadn't said anything yet). See [Quick answers](#quick-answers).

## /api/lena/display/voice

```
POST /api/lena/display/voice   {"id": "<the app's own id>", "model": "...", "print": [192 numbers], "seconds": 2.4, "spoken": true}
```

Sent by a display just before a question, while **Recognize people by their voice** is on: the voiceprint of whoever spoke, and how much speech it's from. With **Hear how someone sounds** on (`"tone": true` in the sync's answer) also `"manner"`, nine numbers for how it was said, null for one that can't be told. Without a `print`, nobody was heard (a typed question), or, with `spoken`, a voice the display couldn't make a voiceprint of. Returns `{"person": "Alex"}`, or null when she isn't sure, and how close it was: `maybe` (who it probably was), `closest` (whom it was most like), `alike` and `needed` in percent, and `again` (who has to teach her again after an update).

## /api/lena/voices

```
GET /api/lena/voices                      {"on": true, "me": "Alex", "people": [{"name": "Alex", "learned": "2026-12-22T...", "model": "..."}, ...]}
POST /api/lena/voices                     {"person": "Alex", "model": "...", "prints": [[192 numbers], ...]}
DELETE /api/lena/voices?person=Alex
```

Whose voices she knows, learning one from a few sentences, and forgetting one. Never returns a voiceprint. An admin's token works, or one of a user chosen under **Who may use Lena**.

## /api/lena/media

For the Lena app's photo slideshow: Home Assistant's media browser (the same one as Media in the sidebar), without the websocket.

```
GET /api/lena/media                                  the top level: Immich, My media...
GET /api/lena/media?id=media-source://immich/...     a folder: {"title", "children": [{"id", "title", "folder", "photo"}]}
GET /api/lena/media?id=...&photos=1                  its photos: {"title", "photos": ["/immich/.../preview/image/jpeg", ...]}
GET /api/lena/media?id=...&photos=1&long=3840         the same for a screen that long: ["/api/lena/photo/...", ...]
GET /api/lena/photo/<account>/<asset>                one of those, as sharp as Immich has it
GET /api/lena/media?missing=/immich/...              why that photo can't be shown: {"why"}
```

Photos are paths on this Home Assistant (fetch them with the same token). Immich photos come at its screen-sized "preview" quality, which is about 1920 dots long. For a screen with more than that (`long`, its longer side) they come through Lena instead, as the photo itself when it's a JPEG, PNG or WebP of up to 40 MB, as edited in Immich. Others, such as an iPhone's HEIC, come as the full-size JPEG if Immich makes those (**Administration → Settings → Image settings → Full-size image settings**), and otherwise as the preview. Folders and photos only; videos and other files are left out. Home Assistant answers "404 Not Found" for an Immich photo it can't get, whatever the reason, so `missing` asks Immich for the same picture and says why in a sentence for the app's log; `why` is null for a photo that isn't Immich's. An admin's token works, or one of a user chosen under **Who may use Lena**.

## Tests

`tests/home-assistant/tests` runs the integration in a real Home Assistant on every change (`scripts/test_home_assistant.sh`, run by `.gitea/workflows/test.yml` and `.github/workflows/ci.yml`), with Home Assistant's own test harness, `pytest-homeassistant`, which is published with each Home Assistant release. The script installs the newest harness for the release being tested, checks the integration's types with mypy (strict), runs the tests under coverage and fails below 95%. The test tools come pinned with hashes from `tests/home-assistant/requirements-tools.txt`. To run them yourself (Python 3.14):

```
pip install pytest-homeassistant==<Home Assistant version>
pip install --require-hashes -r tests/home-assistant/requirements-tools.txt
python tests/home-assistant/requirements.py conversation assist_satellite intent | xargs pip install
mypy                       # from the repository's top folder
cd tests/home-assistant && python -m coverage run --rcfile=../../pyproject.toml -m pytest
python -m coverage report --rcfile=../../pyproject.toml
```

The same workflow also:

- starts the newest Home Assistant on PyPI with Lena added (`tests/home-assistant/startup_check.py`), so a new release is tried the day it's out: she must load, `/api/lena/context` must answer with a token, one of her tools must answer, renaming one of her entity IDs must happen in place, she must unload cleanly, and nothing Home Assistant logs about her may be an error;
- runs Home Assistant's own integration checks (hassfest) and the Marketplace's (the HACS action);
- lists anything Home Assistant says Lena uses that's deprecated, as warnings on the run.

## Quality scale

Lena follows Home Assistant's [Integration Quality Scale](https://developers.home-assistant.io/docs/core/integration-quality-scale/) up to **Platinum**. `custom_components/lena/quality_scale.yaml` lists every rule with how it's met, or why it doesn't apply to her (no account to sign in to, nothing to discover on the network), and `tools/check.py` fails if a rule is missing from it.
