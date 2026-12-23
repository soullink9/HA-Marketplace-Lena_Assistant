# Publishing on Google Play

[← Back to README](../../README.md)

Lena isn't on Google Play. The app is kept ready for it: this page lists what's left to do on the day, and the answers for Play Console. Play's rules change, so check the linked pages again first (last checked December 21, 2026).

## Left to do before the first upload

1. **Her own updater.** Play removes apps that [update themselves](https://support.google.com/googleplay/android-developer/answer/9888379). Take `REQUEST_INSTALL_PACKAGES` and `UpdateReceiver` out of the version that goes to Play, with the Updates page. A `play` product flavor beside the GitHub one keeps the updater for everyone else.
2. **Alarms.** Play allows `USE_EXACT_ALARM` only for alarm clock and calendar apps. In the Play version, remove that line from the manifest and the `maxSdkVersion` from `SCHEDULE_EXACT_ALARM`. Nothing else is needed: the app already checks whether it may set alarms, says so when it can't, opens Android's setting, and sets them again once it's allowed. On Android 14 and later people then have to allow **Alarms & reminders** once.
3. **Report this reply.** Play asks apps with an AI chat for [a way to report offensive replies](https://support.google.com/googleplay/android-developer/answer/13985936), without leaving the app. Lena's opens GitHub, where the report is submitted (the owner's choice), so a reviewer may ask for one that's sent inside the app. That would need somewhere to send it.
4. **A contact email.** Play Console requires one and shows it on the store page.
5. **A way in for reviewers.** Play's reviewers must be able to use the app, which needs a Home Assistant with the Lena integration they can sign in to.
6. **Wake words.** "Alexa" and "Jarvis" are other companies' names, and the Hey Jarvis model is for non-commercial use only. A reviewer or an owner may object to them.
7. **The signing key.** In Play App Signing choose your own key (the one in `KEYSTORE_B64`), not a new one from Google, so the Play and GitHub versions can update each other.

Then `python3 scripts/check_bundle.py --play lena-<version>.aab` must pass. It fails while 1 or 2 is left.

## The file to upload

Play takes an app bundle (`.aab`), not an APK. `scripts/build_apk.sh` builds and checks one with every build. On GitHub it's in the artifacts of each **Build APK** and **Release** run; it isn't attached to releases, as nobody can install it.

## Play Console answers

### Store listing

- **Name:** Lena
- **Short description:** Your own voice assistant for Home Assistant, on your own hardware.
- **Full description:** Lena is a voice assistant for your own Home Assistant. Talk or type to her on your phone, or make a tablet or TV a wall display with your dashboards, a photo frame, cameras, timers and alarms. She answers through your Home Assistant and the AI model you run there: no account, no ads, no tracking. You need a Home Assistant server with the Lena integration installed. Lena is an independent project and isn't affiliated with Home Assistant or the Open Home Foundation.
- **Graphics to make:** a 512×512 icon, a 1024×500 feature graphic, and screenshots from a phone, a tablet and a TV. Show no real names, rooms or cameras.
- **Privacy policy:** `https://github.com/soullink9/HA-Marketplace-Lena_Assistant/blob/main/docs/app/Privacy-Policy.md`

### Data safety

Play counts anything [sent off the device](https://support.google.com/googleplay/android-developer/answer/10787469) as collected, and says nothing about a server people run themselves, so declare it:

| Question | Answer |
|---|---|
| Does the app collect data? | Yes |
| Which | Audio → Voice or sound recordings. Photos and videos → Photos (one picture when someone shows her something). Messages → Other in-app messages (what people type to her, and a reply they choose to report). Personal info → Other info (a voiceprint, only of people who teach her their voice). |
| Shared with third parties? | No |
| Processed ephemerally? | No (the person's own server decides what it keeps) |
| Required or optional? | Optional: they're only sent when someone talks or types to her, a picture only when someone asks her to look at something, a voiceprint only once the household turns on **Who's talking** |
| Why | App functionality |
| Encrypted in transit? | Yes |
| Can people ask for deletion? | They delete it on their own Home Assistant; we hold none |

### Declarations

| Form | Answer |
|---|---|
| Ads | None |
| Target audience | 18 and over |
| Content rating | An assistant (utility); it has an AI chat whose replies aren't fixed in advance; no violence, gambling or purchases |
| Foreground service, if asked about `systemExempted` | Keeps a timer or alarm the person set ringing until they stop it, for up to 10 minutes. Stopped, the alarm would go silent. |
| Full-screen intent | Alarms: shows Stop and Snooze when a timer or alarm the person set rings |
| Exact alarms, if asked | Timers and alarms the person sets ring at the second they chose |
| Camera, if asked | Core to one feature people start themselves: they ask Lena about something they're holding, the camera fills the screen with a countdown, takes one picture and closes |
| News, health, finance, government | None |

For the video some forms ask for: set a one-minute timer in Settings → Alarms and timers, lock the phone, let it ring over the lock screen, tap Stop.

### Android TV

Opt in under the release's form factors, then check on a TV against [Google's list](https://developer.android.com/docs/quality-guidelines/tv-app-quality): everything reachable with the arrows and OK, it's always visible what's selected, and Back from the first screen leads to the TV's home.

## Testing first

A personal developer account made after November 13, 2023 needs a [closed test](https://support.google.com/googleplay/android-developer/answer/14151465) with at least 12 people for 14 days in a row before it can publish to everyone.
