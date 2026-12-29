# Troubleshooting

[← Back to README](../../README.md)

## She can't reach Home Assistant

- **Settings → Connections → Home Assistant → Test connection** says what went wrong. The address must start with `https://` and match how you reach Home Assistant in a browser on this phone, including any port.
- **Certificate errors:** make sure the certificate is valid for that name, or that your certificate authority is installed on the phone.
- **Away from home**, the phone needs a route to your Home Assistant, such as your VPN or Tailscale.
- If the token was revoked, make a new one (your Home Assistant profile → Security → Long-lived access tokens) and paste it in.

## She answers, but not as Lena

Check the integration made her agent (Home Assistant → Settings → Devices & services → Lena → Configure → **Her voice assistant**), and see [Home Assistant troubleshooting](../home-assistant/Troubleshooting.md).

## The assistant gesture opens something else

- Check **Settings → Apps → Default apps → Digital assistant app** is set to Lena.
- Some phones also bind the power button to their own assistant. Look under **Settings → System → Gestures** (or your phone's button settings) for a "press and hold power button" option.

## Lena isn't listed as a digital assistant

Restart the phone after installing, then look again. A few phone makers hide this setting or limit it to their own assistant; the Talk shortcut (long-press Lena's icon), the widget and the Quick Settings tile work everywhere.

## The Ask sheet says it couldn't reach Home Assistant

Away from home, the phone needs a route to Home Assistant (VPN or Tailscale). Lena already tries a dropped connection again and waits for Wi-Fi to come back, so this means Home Assistant really couldn't be reached: Settings → Software version → Logs says what happened.

## Lena says she added a calendar event, but it isn't there, or she can't add one

- She can only add to calendars that are **exposed to Assist** (Settings → Voice assistants → Expose) and that **take new events** (a Local Calendar, Google Calendar, CalDAV and the like; holiday and other read-only calendars can't). Open the calendar in Home Assistant and check you can add an event there by hand.
- She's told to say she added it only after it worked; if it failed, she gets Home Assistant's reason and should tell you.

## Her feelings or her memory don't show

- **Settings → Home Assistant → Test connection.** "Connected, but the Lena integration isn't set up" means the app reached Home Assistant but the [integration](../home-assistant/Installation.md) hasn't been added there yet.
- If the test fails, check the address is the `https://` one you use from your phone, and that the token hasn't been revoked. Paste a new one to replace it.
- **Her memory** isn't in the app: it's the **Lena Memory** list under **To-do lists** in Home Assistant ([Memory](../home-assistant/Memory.md)).

## The wall display shows Home Assistant's login page

The page didn't get Lena's token. Check **Settings → Home Assistant → Test connection**. Updating **Android System WebView** helps if it's very old; the sign-in needs its newer features.

## The wall display says "Can't reach Home Assistant"

The dashboard didn't load: Home Assistant is restarting or down, the Wi-Fi dropped, or a proxy in front of it answered with an error. Lena shows why, asks Home Assistant again every 15 seconds and as soon as the network comes back, and shows the dashboard again by herself once it answers; **Try again** asks now. If it says Home Assistant won't talk to this device (HTTP 403), Home Assistant has most likely banned the device's address after failed sign-ins: its notifications name the address; remove that line from `ip_bans.yaml` in Home Assistant's config folder and restart Home Assistant.

A cloud mark with a line through it in the wall display's bar means Home Assistant didn't answer its last check. **Settings → Connections** says why.

## The wall display isn't full screen, or the screen saver never comes on

Both happen only in dashboard mode: when Lena's wall display is the device's **home screen** (Settings → **Make it this device's home screen**, then pick Lena). The row's summary says whether it is. Anywhere else the dashboards are a normal screen that sleeps as usual, on purpose, so a phone doesn't stay lit.

## The wake word starts by mistake

Connect the device with `adb` and run `adb logcat -s "Lena/Wake word"`, then look for "Heard …": each says how sure she was and what she needed. (The app's own Logs screen keeps problems only.)

- Switch to **Hey Lena** (in Home Assistant, [Configure → Displays](../home-assistant/Integration.md#the-same-on-every-display) → **Wake word**). One word on its own, "Lena", is far easier to hear in ordinary talk and on TV.
- Choose **Fewer false starts** under **How sure she must be**.
- Keep the tablet away from a TV or speaker if you can. Music and jingles are turned away by the voice check ("wasn't a voice; ignored" in the logs), but a voice on TV is still a voice.

## The wake word never hears me

Check that **Settings → Listen for her name** is on, then do **Settings → Tune her to this room** from where you'll stand: it says how well she hears her name. If it's seldom, choose **Easier to wake** under **How sure she must be**, or another name, in Home Assistant ([Configure → Displays](../home-assistant/Integration.md#the-same-on-every-display)). Note she ignores her name for the first second after she starts listening. In the screen saver some phones block the microphone; it says so on screen, and the wall display itself will hear you.

## "Stop" doesn't stop a ringing timer or alarm

- The ringing screen says **Or say "stop"** only while she's listening. If it isn't there, allow the microphone in Android's **Settings → Apps → Lena → Permissions**.
- If it's there and she still doesn't hear you, say it in one of the pauses: the alarm rings for two seconds and is quiet for two.
- Still nothing? Lower **Settings → Alarm volume**, or say "make the alarms quieter".
- A tablet in a frame hears you much worse when the wood covers its microphone holes, and the alarm echoes in the gap. Give each hole a clear way out, and put some soft foam between it and the speakers beside it.
- An alarm that rings without pauses is one Lena couldn't read; **Settings → Software version → Logs** says so. Choose another alarm sound in Android's own sound settings.

## Talking to Lena doesn't hear me

- Allow the microphone when asked, or in **Settings → Apps → Lena → Permissions**.
- She hears you with the device's own speech recognition, and with Home Assistant's where that can't be used ([which one when](How-It-Works.md#how-she-hears-you)). **Settings → Software version → Logs** says so when the device's own failed, and why.
- Home Assistant's needs a speech-to-text engine there (Whisper, Speech-to-Phrase or Cloud), chosen in your **Lena** assistant under Settings → Voice assistants. Check it works in Home Assistant's own Assist first.
- **"It doesn't have your language yet"** in the log: Android has to download its speech model for your language first. Lena asks it to on Android 13 and later, and uses Home Assistant's meanwhile. In Android's settings, search for **On-device recognition** to see which languages it has.
- **"Couldn't hear you (error 11)"**, after a few seconds with the microphone off: the phone's recognizer never got ready (some tablets' never answer, like a Galaxy Tab A9+ whose Android System Intelligence was removed). Lena then hears you through Home Assistant's speech-to-text straight away and keeps to that for an hour, then a day, a week and a month if it still doesn't answer. Once you've put back what was missing, tap the refresh button at the end of **Settings → Home Assistant** to have her try it again.
- **"Didn't catch that"** means that no words came of what she heard. If somebody could be heard speaking, **Settings → Software version → Logs** says what heard it, for how long, and how it ended.
- The warning says what went wrong, for example that the microphone is in use by another app.
- **"Couldn't hear you (error 10)"** (or "still busy with the last time") means Android's speech service hadn't finished with the previous turn. Lena waits for the service and tries again by herself, with everything you've said meanwhile, so this should be rare; if it still shows, check that no other app is listening (a voice assistant's wake word, for example).
- If the mic doesn't open again after Lena replies, check **Keep listening** in Lena's settings.
- **After the wake word**, she listens through the same microphone that heard her name, so you can go straight on ("Hey Lena, turn off the lights"). If your device's own speech recognizer can't take the sound that way, Home Assistant's speech-to-text gets what you said instead, so there's no need to say it again. (On a TV the recognizer opens its own microphone, the remote's, which takes a second.)

## She stops in the middle of an answer, or won't be interrupted

- **She stops by herself:** with **Cutting in** on **By just talking**, she may be hearing the TV or someone else in the room, or on a very loud display herself. Choose **By saying her name**, or turn her volume down.
- **She doesn't hear you over her own voice:** say it once more. If it happens often, do **Settings → Tune her to this room** on that display: it shows from which volume on she stops hearing you. A small speaker turned up high distorts, and that part of her voice can't be taken out of the microphone, so a little quieter can help a lot. With **Where she speaks** on another speaker, it finds the volume for that one.
- **She gets quieter for a moment** in the middle of an answer: with **Cutting in** on **By just talking**, she thought someone was talking to her. With **By saying her name** her volume stays the same.
- **Saying her name does nothing:** **Settings → Listen for her name** has to be on, also if you started with a tap. While she's saying that word herself it doesn't count. She hears it best with Home Assistant's voice, on the display itself or on a speaker (**Where she speaks**).
- **She answers before you've finished:** go straight on; saying her name while she's thinking stops her, and the rest of your sentence becomes a new question.

## A call between rooms doesn't work

- **A room isn't in the list:** its display must be a wall display (Lena is the tablet's home app) or a TV, have a microphone, be in another room than this one (its **Area** in Home Assistant), and have **Settings → Calls between rooms** on. A tablet or TV that has just been updated is there once it has shown Lena for a moment.
- **It says "off":** that display isn't showing Lena now. Wake it, or open Lena on the TV.
- **It rings, but nobody can answer by voice:** that needs the wake word on that display. The ringing screen shows what to say only while she's listening for it.
- **You hear yourself:** the other display is too loud for its own microphone. Turn that one down a little. On a slow tablet, Lena leaves the echo to Android during the call, and her log says so.
- **"Waiting for the connection":** one side lost its Wi-Fi for a moment. The call goes on if it comes back within 15 seconds.
- **"They can't hear you":** the screen says why. Usually another app has the microphone, or it's switched off in Android's quick settings.

## Lena doesn't speak her replies

- Check **Lena's voice** in Lena's settings isn't **Off**.
- She only reads replies aloud when you spoke. Typed questions get text replies.
- With **Home Assistant's voice** (the default), Home Assistant needs a text-to-speech engine (Piper, say); if it fails, Lena uses the phone's voice.
- Replies play at the media volume, also on Samsung devices and on Android 17, which have another one for assistants. She's quieter before 8 AM and after 10 PM, but never below 20% of the volume (40% on a TV). Turn the device up with its own buttons, or ask her to speak louder.
- With **Settings → Where she speaks** on a speaker, she speaks there instead of on the tablet; on **Nowhere**, she only shows it. Check the speaker is on and your Lena assistant's voice works in Home Assistant (Developer tools → Actions → `tts.speak`).
- **She takes a while to begin on a speaker:** on one from Music Assistant with nothing playing or paused, she starts after her first sentence; on any other she has to write her whole answer first. The rest is the speaker itself: **Settings → Tune her to this room** ends with how long it took.
- **She doesn't stop at once on a speaker:** Home Assistant has to pass it on, and some speakers finish what they already have. If there was music playing on a speaker from Music Assistant, her next answer waits until the one you cut off would have ended.

## She waits for her whole reply before speaking

She should start speaking once her first sentence is written. If she still speaks only at the end:

- The app's log (Settings → Logs) says "Couldn't open Home Assistant's WebSocket" when the connection that hears her answer as it's written couldn't be made; check that your reverse proxy passes WebSockets through to `/api/websocket` (camera mode needs the same).
- Home Assistant's llama.cpp integration streams only when the server was added with streaming, which it checks by itself when you add the server. If the server was down or answering oddly then, delete the llama.cpp server in Home Assistant and add it again, then use Lena's Configure → **Her voice assistant** once to make her agents again.
- A short answer ("Done.") is one sentence anyway, so it's spoken when it's finished.

## Speaking first doesn't say anything

- It needs **She may speak first when someone walks in** on the [Displays page](../home-assistant/Integration.md#when-someone-walks-in), the display put in a room, and a motion, occupancy or presence sensor in that room (or a camera there that tells people apart). It only works while Lena is on screen as the home screen.
- Look at **Activity** in Home Assistant's sidebar. When she had something to say and kept it to herself, it says so with the reason: she saw only the dog, it was too dark, your model didn't answer, or the message is saved for another room ([every reason](../home-assistant/Integration.md#why-she-said-nothing)).
- The morning briefing comes once a day, on the first display that sees someone and not on the others after it, from the time **She wakes up at** (the integration's Configure → Your home) until noon. After that she only speaks first about something that needs attention, once, and never twice within half an hour.

## She never starts a conversation

- It needs three things on the [Displays page](../home-assistant/Integration.md#when-someone-walks-in): **She may speak first when someone walks in** for that display, **What she brings up by herself** on **Everything**, and **Listen for the answer after she asks** on. The display also has to listen for her name.
- Then it's days between two, and only when someone has been in the room for a few minutes. To hear one now, run `lena.start_conversation` with the room under **Developer tools → Actions** ([Starting a conversation](../home-assistant/Integration.md#starting-a-conversation)).

## Speaking first comes late

- The first time a display asks after the integration is updated (or after a week without asking), the line is written while you wait. From then on she writes it ahead, so it's ready when you come in.
- She writes ahead only with **Lena writing**, the agent that setting up her voice assistant makes (or an AI Task). If that agent is slow even in the background, see [Performance tuning](../home-assistant/Performance-Tuning.md).
- Home Assistant tells the display the moment its sensor turns on. While that connection is down (Home Assistant restarting) it looks every 3 seconds instead.
- She looks again right before she speaks, and says nothing when you've already left. A motion sensor stays on for a while after you've gone, so she trusts it only for the first 15 seconds; a presence (occupancy) sensor, or a camera that tells people apart, lets her take longer when you stay in the room.

## No house alert notifications

- **Settings → Apps → Lena → Notifications** must be allowed.
- If they arrive late or not at all, set **Settings → Apps → Lena → Battery** to **Unrestricted**. Android delays background work for apps it's saving battery on.

## An update won't install

"App not installed" or "conflicts with an existing package" means the new APK was signed with a different key from the one on your phone. This happens when going between a debug-signed test build and a properly signed one, or after changing keys.

Uninstall Lena, install the new APK, and connect Home Assistant again. Check that both secrets are set (see [Installation](Installation.md#2-add-the-secrets)) so future builds use the same key.

"Its build number is lower than this Lena's" means the release's `versionCode` went down (after resetting the version, say). Android never installs a lower build number over a higher one: raise `versionCode` above the installed one and build again, or uninstall Lena first.

## The build fails

Open the failed run under **Actions** and expand the red step.

- **Load signing key** or **Build** failing right after you changed secrets usually means `KEYSTORE_B64` isn't the complete one-line text from `lena.jks.b64`, or `KEYSTORE_PASSWORD` doesn't match. Make the `.b64` file again with `base64 -w0` (no line breaks) and paste it again.
- Anything else, open an issue with the log.
