# Privacy and Security

[← Back to README](../../README.md)

Lena is built so that your conversations go to your Home Assistant and nowhere else. The short version, also linked in the app under Settings → About, is her [privacy policy](Privacy-Policy.md).

## What Lena connects to

Your Home Assistant address, and whatever its pages themselves load. GitHub (or your own Gitea) only for updates: when you open Settings → Software version → Updates (it looks for a newer release once) or tap check or download there, never in the background. Nothing else: no analytics, no crash reporting sent anywhere, and no server run by anyone else.

Links to other sites open in your normal browser, not in Lena, so those sites never see Lena's storage or your token.

## Home Assistant

Lena uses a long-lived access token you create in Home Assistant (or that **Sign in with Home Assistant** makes for you) to talk to her voice assistant (Assist, speech-to-text and text-to-speech), read her feelings and the weather from the Lena integration, check for house alerts if you turn them on, and show your dashboards.

- The token is encrypted with a key kept in the phone's keystore, which can't be copied off the phone, and is sent only to the Home Assistant address you entered (HTTPS only).
- Lena never shows the saved token again. Paste a new one to replace it, or remove it with the bin icon.
- A token can do anything its Home Assistant user can, so consider a dedicated non-admin user for Lena. Talking to her doesn't need admin rights; reading her context and memory over the app's own calls does by default, which the Lena integration's **Who may use Lena** option can open to other users.
- Revoke it any time in Home Assistant (your profile → Security), and Lena simply stops working until you give her a new one.

**Set up from your phone** (the top of Settings, and the wall display before it's connected) serves a small page on your home network, over plain http, only while that screen is open (15 minutes at most, and until something is saved). There your phone fills in Home Assistant's address and token.

- **The page never gets what's saved.** Tokens are never sent to the phone, only whether each is set; leave a field empty to keep it. Addresses are filled in so you can correct them.
- **Encrypted on the phone.** The QR code carries a one-time key after a `#`, which browsers never send over the network. The page encrypts what you type with it (ChaCha20-Poly1305) before sending, so someone listening on your Wi-Fi sees only ciphertext. The short address typed into a browser has no key, so then the page only offers Home Assistant's own sign-in.
- **Nothing is saved until you press Save on the device.** It lists what would change (secrets only as "new") and checks the Home Assistant token and every address first.
- **One phone, a few tries.** The first phone to open the page holds it; any other is told it's in use. Five requests guessing the code close the page.
- **Signing in with Home Assistant** happens on your Home Assistant's own https page; Home Assistant sends a one-time code back through the page, which Lena swaps for a long-lived token named after the device, then signs that first sign-in out.

What it can't stop: someone already inside your network who actively rewrites the page while it loads, during those few minutes. Signing in with Home Assistant avoids that for your Home Assistant password.

## Camera mode

[Camera mode](Cameras.md) is off unless you turn it on, on each device, and shows only the cameras chosen for it. It runs only while it's open: the connection to Home Assistant, the still pictures and the motion it watches all stop when it closes, and nothing opens it by itself. Lena opens it only when somebody asks her to, on that display or from another one, and never where it is switched off; no automation can. While it is open, the display listens for her name as it does on her other screens. Still pictures are fetched by the app with its token and kept in memory, never saved. The live picture comes from Home Assistant: over WebRTC in a page from inside the app (the app does every message to Home Assistant, so that page never holds the token), or over HLS in Android's own video player, from Home Assistant's own address only (the stream's address carries Home Assistant's own short-lived stream token, so Lena's isn't sent). When it falls back to Home Assistant's picture stream, the app reads it itself with its token and keeps the pictures in memory only. Camera pictures never go into Lena's log.

## Showing her things

Asked about something you're holding, Lena can look through the camera of the device you're talking to her on. What keeps that in your hands:

- **It opens only while a question of yours is open.** The app asks Home Assistant whether she wants to look only between your question and her answer. Nothing listens for it otherwise, so nobody with access to Home Assistant can open the camera of a tablet that's just hanging there. She can't look through another device than the one you asked on.
- **You see it.** The camera fills the screen with **Camera on**, beside Android's own camera sign (Android 12 and later), and counts down. The close button or Back closes it without a picture.
- **One picture, not a video, and not kept.** It's a JPEG in the app's memory, made anew so it carries no place, time or device, sent to your Home Assistant with your token. Home Assistant passes it to your llama-server and drops it, without saving it or logging it. llama-server keeps its latest requests in memory for a while, and on disk only if you've turned on its disk cache.
- **What's on a paper is only added after you've answered.** She reads out the dates and things she found and asks. Lena refuses to put them on a calendar before someone has said something after that, whatever her model or the paper says ([Papers](../home-assistant/Integration.md#papers) has the details for the list). Until then they're in Home Assistant's memory, for 15 minutes at most. What you say yes to goes on the calendar and the list you use, wherever those are kept (a Google calendar is at Google).
- **Android asks first,** the first time. **Settings → Show her things** switches it off for good on that device; she then says she can't look there. The camera isn't used to see who's there, and never to recognize a face. The only other thing it's for is your own side of a [call between rooms](#calls-between-rooms), when you turn it on there.

## Calls between rooms

One display can call another ([how it works](How-It-Works.md#calls-between-rooms)), which makes this the one part of Lena where someone in another room could hear you. What keeps it from being used to listen in:

- **A display never opens its microphone or camera because it was called.** It rings. Somebody has to press **Answer**, or say her name and "answer". There's no setting for answering automatically, and the app decides this itself, so nothing in Home Assistant can skip it.
- **Only someone at a device starts one.** No action, automation or notification can, and she calls only when she's asked.
- **You always see it.** For the whole call, the screen says who you're talking with and whether the microphone and camera are on, beside Android's own signs (Android 12 and later). Leaving that screen hangs up. A tone sounds in both rooms as the call begins.
- **Your camera is yours.** Only you turn it on, on your side. It goes off as soon as its picture can't be on your screen.
- **Two devices, no more.** Only the device that called and the one that answered can connect, each with its own key, and Home Assistant refuses anyone else.
- **Through your Home Assistant only.** Sound and pictures go to your Home Assistant's address, encrypted like everything else, and from there to the other device. They're never saved or logged and never reach her model or her memory. Home Assistant itself could hear a call, as it hears what you ask her: it isn't encrypted from one display to the other.
- **While it rings,** a wall display with the wake word on listens for her name, on the device, as it does on its other screens. What's said right after her name goes to your speech recognition, to hear "answer" or "not now". Whoever is calling hears none of it.

Anyone at a wall display can call the others, as with everything else on a shared display. On a display that should have no calls at all, turn off **Settings → Calls between rooms**.

## The wall display

The wall display shows your Home Assistant's own pages in a web view and signs them in with your saved token, handing it over only when Home Assistant's page asks (the way the companion app does), only on your Home Assistant's address, only to the top frame, and only while that frame shows Home Assistant's own frontend. Iframe and camera cards never get it, and neither do other apps served from your Home Assistant's address (add-on ingress or the Ingress Proxy integration, under `/api/`), whether they're in a frame or opened as the whole page; Lena's page script isn't added to them at all. The token is never put in an address or written into the page. Because the dashboard is your real Home Assistant, anyone at the tablet can do whatever that token's user can; for a shared tablet, use a token from a non-admin Home Assistant user.

## The photo slideshow

The slideshow asks the Lena integration for an album's photos and downloads each one from your Home Assistant with your token, decoded in memory and never saved. Lena only fetches paths on your Home Assistant's own address, so the token can't be sent anywhere else, even if a media source names another site.

## Logs

Settings → Software version → Logs shows Lena's own log of problems (a request that failed and why, Home Assistant not answering, a crash with where it happened). What she was doing goes only to Android's own log on the device. It's two small files in Lena's private storage, the oldest part dropped as it fills, and it only leaves the phone if you copy or share it. It records problems, never your messages, her answers, tokens or passwords, and anything shaped like a token is blanked out as a precaution. Clear it any time.

## Reporting a reply

**Report this reply**, beside **Copy** or under **⋮** once she's answered, is for something offensive or harmful. It shows what you asked and what she said, for you to change or cut, and then opens GitHub in your browser with that text filled in. The text is in the address it opens, so GitHub gets it at that point; nothing is posted until you submit the form there, and what you post is public. The app itself sends nothing.

## Updates

Checking happens when you open the Updates page or tap **Check for updates**, and downloading only when you tap it, from Lena's public releases on GitHub (or your own Gitea, if you've given its address), without signing in to anything; the download itself comes from GitHub's file storage (or your Gitea), over https only. Before an update is offered, Lena checks it against the release's SHA-256 file, and that it's Lena, newer, and signed with the same key as the copy you have; Android refuses a different key again when installing. Installing always asks you to confirm.

## What Lena stores

| What | Where |
|---|---|
| Your Home Assistant's address, what's set on the device, a copy of what's [the same on every display](../home-assistant/Integration.md#the-same-on-every-display) | Lena's private app settings |
| What Home Assistant's pages keep in the browser | Lena's private web view storage |
| Your Home Assistant token | Lena's private storage, encrypted with a keystore key |
| Pending background checks | Lena's private WorkManager database |

All of it stays on the phone. Lena turns off Android backups and phone-to-phone transfer for all of its data, so your token never reaches Google's cloud or a new phone. Uninstalling Lena deletes everything.

What you say to her goes to Home Assistant's Assist like any other voice assistant conversation. Home Assistant keeps a conversation only a few minutes after its last message; the app keeps none. The Lena integration keeps each person's last conversation for three hours, in memory only and never on disk, so it can be [carried on from a watch or the car](../home-assistant/Integration.md#she-comes-with-you).

**Stories** she tells are written by your own llama.cpp server. Home Assistant keeps the last 12 so she can go on with them: the title, what happened so far, who it was for and how old they are. The app keeps nothing of them. "Forget that story" deletes one.

**What's normal in your home** ([Not like usual](../home-assistant/Integration.md#not-like-usual)) is learned from your Home Assistant's own history and stays there: a short summary of each of the last 28 days, with how long doors were open, when the ones to outside opened, how long nobody was home and when somebody first stirred. Turning **Tell us when something's unusual** off stops the learning. The notifications themselves reach your phones the way all of Home Assistant's do.

**Looking who's there** ([in detail](../home-assistant/Integration.md#speaking-first)): in a home with a pet, Lena looks through the cameras chosen under **Cameras she may look at** when something moves in a display's room and she has something to say, so she doesn't talk to the dog. The still picture goes from Home Assistant to your own llama.cpp server and nowhere else, and isn't kept. When she then says nothing, Home Assistant's Activity gets a line with why ("she saw the dog, but no person"), which stays in your Home Assistant as long as the rest of its history. Choose no cameras, and she never looks.

**Why something happened** ([in detail](../home-assistant/Integration.md#why-something-happened)) is read from your Home Assistant when someone asks, and nothing of it is kept. Your llama.cpp server gets the automation behind it, without lock codes, messages, passwords, tokens, web addresses and phone numbers.

**Games** with her keep two things in Home Assistant: which questions she has asked, so they don't come back soon, and your longest animal chain. Not who played, and not what anyone said.

## Who can make Lena send a prompt

Sending a prompt can switch things in your home, so Lena is careful about it:

- **Other apps** can open the Ask sheet (by sharing text, for example) but can only fill the box. Nothing is sent until you tap send.
- **Announcements** from Home Assistant, which she says by herself, carry a random secret that only Lena knows, so another app can't have her say something.

## What Lena turns off

- **Google Safe Browsing.** Lena only opens your own Home Assistant, so it doesn't send page lookups to Google.
- **Web view usage reports.** Lena opts out of the usage metrics Android's web view can send to Google.
- **Video player reports.** Camera mode's video player (Google's Media3) can report each playback to Android's own media metrics; Lena turns that off.
- **Plain `http://`.** All traffic to Home Assistant, its pages and the app's own calls alike, must be encrypted.
- **Third-party cookies, file access, location and pop-up windows** in the page.

## The lock screen

Off by default. With it off, Android asks you to unlock before the sheet opens. With **Talk to Lena on the lock screen** on, the sheet opens over the lock screen in a private mode: a fresh conversation, no reasons behind her mood, and nothing opens without unlocking. She's also told the person may not be you and not to unlock, open or disarm anything or share personal details. That's an instruction to the model, not a lock, so anyone holding your phone can still ask her things. Leave it off if she can control locks, doors or alarms.

## Your car

Off until you choose your car in Settings → **Your car**. Until then Android isn't told that Lena can answer a voice button at all. Android asks whether Lena may see nearby devices; she uses that only to list your paired devices when you open that page, and to check that the button pressed was your car's. The car's name and Bluetooth address stay in Lena's private settings, and nothing about it goes to Home Assistant except that you're talking to her from a car.

Choosing a car lets her answer it over the lock screen, so anyone in the car with your phone can talk to her, and she can do what she can at home. Her screen there never shows what's said. Choose **None** to undo it. What you say goes to Home Assistant's speech-to-text.

## Your watch

The app on a watch does the same as on a phone and nothing more: it talks only to your Home Assistant, over https, through the phone's connection or its own. It has its own access token, encrypted on the watch, which you can revoke in your Home Assistant profile if you lose the watch. While you set it up, it asks Android for Wi-Fi so your phone can open its page. What was said is on its screen until she's closed.

## The microphone

When you talk to Lena in the sheet:

- **Android's on-device speech recognition** turns it into text on a phone or tablet with Android 12 or later. The sound stays on the device; only the words go to Home Assistant.
- **Home Assistant** does it where that can't be used ([which one when](How-It-Works.md#how-she-hears-you)): Lena records until you stop talking and sends the recording to its speech-to-text (Whisper, say), as a Home Assistant voice satellite does.
- **On a TV** it's the TV's own speech service, the only one that hears the remote's microphone. It's usually Google's and may send what you say to them. To keep it in your home, plug a USB microphone into the TV box: then Home Assistant does it.
- Spoken replies are made by Home Assistant's text-to-speech (the reply text is already there), or by the phone's own voice when Home Assistant's can't.

The sheet records what you say only while it shows "Listening…". While she thinks and speaks, it also listens for you cutting in (her name and "stop" with the wake word on, or with **Cutting in** on **By just talking** any voice): on the device only, like the wake word, and nothing is sent until you do. Then your question is sent as usual, with the last second before it when you just started talking. The wake word (off unless you turn it on) listens the whole time the wall display or the screen saver is showing (or whenever Lena is on screen, if you choose that), but on the device only: the sound goes through two small models a few times a second (the wake word and a voice check) and is thrown away, and nothing is recorded or sent until it hears her name and hands over to the sheet. Web pages in the app (your dashboards) can use neither the microphone nor the camera.

**Tune her to this room** records her name as you say it three times, and her own voice in the room, only while that screen says so. The recordings stay in the device's memory, are never sent or saved, and are gone when it's done. What the device keeps is numbers: how its speaker sounds in its own microphone, and how often she'd hear her name at each volume. It learns the first of these from her own voice whenever she speaks, too.

**Who's talking** (off unless it's turned on in the Lena integration, and then only for people who taught her their voice): on a wall display, the device also keeps what you ask, from her name on, in memory, works out a voiceprint from it by itself when you stop talking (with several people talking to her, one of each second too, to tell them apart), and drops the sound. The voiceprint, a few hundred numbers that can't be turned back into speech, goes to your Home Assistant with the question and nowhere else. Reading sentences to teach her your voice works the same way: the recordings never leave the device. Home Assistant keeps the voiceprints of the people who taught her in its private storage until they're forgotten there, and adds to them what it hears when it's very clearly that person talking. A recognized voice allows nothing: it isn't proof of who someone is ([Who's talking](../home-assistant/Integration.md#whos-talking)). While several people are talking with her, she goes on listening after each answer, so what they say to each other meanwhile reaches your speech-to-text and her model as well, until they've been quiet for a few seconds or four things in a row weren't for her ([Talking with the whole family](../home-assistant/Integration.md#talking-with-the-whole-family)).

**In a call between rooms** the microphone is on from the moment someone answers until one side hangs up, unless you mute it, and what it hears goes to the other display through your Home Assistant. It isn't turned into text, and she doesn't listen along ([Calls between rooms](#calls-between-rooms)).

**In an emergency** a wall display listens for an answer after she has spoken, until someone at home answers or it's over, and shows "Listening" while it does. What it hears goes the same way as in the sheet, and the Lena integration only checks it for an answer.

Android blocks apps from listening while they're in the background, and shows its privacy indicator whenever the microphone is in use.

## Certificates

Lena trusts the normal public certificate authorities, plus any you've installed on the phone yourself. That second part is what makes a homelab certificate authority work.

If you only use public certificates (for example, Let's Encrypt or Tailscale), you can make Lena stricter: delete the `<certificates src="user" />` line from `app/src/main/res/xml/network_security_config.xml` and rebuild.

## Code from others

Lena uses Google's Android Jetpack libraries, Google's LiteRT (to run the wake word models on the phone) and JetBrains' coroutines library, all open source. The wake word models are openWakeWord's, downloaded and checked against pinned SHA-256 sums when the app is built. There are no ad, analytics or tracking libraries, and nothing that talks to a service of its own.

## No telemetry

Lena never sends usage data, analytics or crash reports, in any of her parts: the app, the Home Assistant integration and the voice server. That's a rule of the project, not a setting. The servers she runs on are other people's software, and some of them have telemetry or outside checks of their own. Turn them off:

| Where | What to set |
|---|---|
| llama.cpp | No telemetry. llama-server serves only the model files in its folder; leave its downloading options (`-hf`, `LLAMA_ARG_HF_REPO`) unset once the model is there ([the example compose file](../../llama-cpp/docker-compose.example.yml)). |
| Home Assistant | Its analytics are off unless you ticked them while setting it up. Check under Settings → System → Analytics and leave every box unticked. |
| Piper | No telemetry. It downloads its voice once; `LOCAL_ONLY=true` stops it going online afterwards ([Piper](../voice/Piper.md)). |
| Lena's voice server | No telemetry: Hugging Face's usage statistics are switched off in the image. It downloads its model once; `HF_HUB_OFFLINE=1` stops it going online afterwards ([Her voice with feeling](../voice/Chatterbox.md#whats-in-it-and-what-it-sends)). |

## Your signing key

Every APK you build is signed with your own key, which lives only in your repository's secrets and wherever you saved the file. Android refuses to install an update signed with a different key, so nobody else can publish an update that installs over your copy.

## Keeping it secure

- Keep **Android System WebView** up to date in the Play Store. It gets security fixes there, not in Lena's updates.
- Keep Home Assistant updated. The wall display shows whatever its pages send.

## Reporting a problem

Open an issue in this repository.
