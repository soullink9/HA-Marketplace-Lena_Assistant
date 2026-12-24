# On your watch

[← Back to README](../../README.md)

Press a button on your watch and talk to Lena. She listens, answers out loud and on the screen, and [still knows what you were talking about at home](../home-assistant/Integration.md#she-comes-with-you). She knows you're on a watch, so she keeps it short.

It's the same app as on your phone, with one small screen made for a round watch: no dashboards, cameras or wake word there.

## What you need

- A watch with **Wear OS 3 or newer**: a Samsung Galaxy Watch4 or any newer Galaxy Watch, or a Pixel Watch, for example. Older Samsung watches (Galaxy Watch3, Watch Active2 and before) run Tizen, which can't run Android apps, so Lena can't be put on those.
- A computer with [Android's platform tools](https://developer.android.com/tools/releases/platform-tools) (`adb`), once for installing and again for each update. Lena isn't in the watch's app store.
- The watch on your home Wi-Fi while you install and set it up.

## Install it

The names of these settings differ a little between watches; these are Samsung's.

1. On the watch: **Settings → About watch → Software information**, and tap **Software version** until it says developer mode is on.
2. **Settings → Developer options**: turn on **ADB debugging**, then **Wireless debugging**.
3. In **Wireless debugging**, tap **Pair new device**. On the computer, with the address and the code the watch shows:

   ```sh
   adb pair ADDRESS:PORT
   ```

4. Then connect, with the address on the **Wireless debugging** page itself (its port is a different one), and install the APK of the [latest release](https://github.com/soullink9/HA-Marketplace-Lena_Assistant/releases/latest):

   ```sh
   adb connect ADDRESS:PORT
   adb -s ADDRESS:PORT install -r lena-v2026.12.23.5.apk
   ```

5. Turn **Wireless debugging** off again. It uses the battery, and nobody else needs it.

An update is the same from step 4 on; the pairing stays. The app on the watch doesn't look for updates by itself.

## Set it up

1. Open **Lena** on the watch and tap **Set up**. The watch turns on its Wi-Fi and shows a QR code.
2. Scan it with your phone, on the same Wi-Fi, and sign in to Home Assistant **as you**: that's how she knows it's you. Use the address that also works away from home.
3. Open Lena again and allow the microphone. She listens.

In Home Assistant the watch shows up as one of Lena's displays, under the watch's name.

Everyone's watch needs its own Home Assistant user, as their phone does. Two people signed in as the same user are the same person to her.

## Open her with a button

- **As the watch's assistant:** in Lena, scroll down to **Make her the watch's assistant** and pick Lena. The assistant button then opens her.
- **Or on a button of your choice:** on a Galaxy Watch, **Settings → Buttons and gestures**, and choose Lena for a double press, say.

"Hey Lena" doesn't work on a watch: Android lets only the maker's own assistant listen there all the time.

## Talking to her

She listens as soon as she opens. Tap her picture to send what you've said right away, to stop her while she's thinking or speaking, or to talk again. Read longer answers with the bezel or a finger. Going back to the watch face stops her.

Scroll down when she's done for the settings:

| Setting | What it does |
|---|---|
| **Speak aloud** | On the watch's speaker, or earphones connected to it. Off: only on the screen. |
| **Keep listening** | She listens again after each answer, until you say nothing. |
| **Make her the watch's assistant** | Opens the watch's own setting for it. |
| **Set up again** | The QR code again, for another address or sign-in. |

Timers, alarms and reminders you ask for on the watch ring there, and it vibrates. The last problem the app had is at the very bottom.

## Away from home

The watch reaches your Home Assistant through your phone's connection while the phone is near, or over its own Wi-Fi or mobile network. It needs nothing else: everything goes to your Home Assistant's address, over https.

## If it doesn't work

| What happens | What to do |
|---|---|
| `adb pair` or `adb connect` fails | Both on the same Wi-Fi? The watch drops its Wi-Fi when it's near the phone and not charging; put it on the charger. The ports change each time Wireless debugging is turned on. |
| "Turning on the watch's Wi-Fi…" stays | Connect the watch to your home Wi-Fi in its own settings, then tap **Set up** again. |
| The phone can't open the page | The phone has to be on the same Wi-Fi as the watch, and a guest network often keeps devices apart. |
| "I can't reach Home Assistant right now" | Does the address work in your phone's browser on mobile data? A certificate from your own authority isn't trusted by the watch; one from Let's Encrypt is. |
| She doesn't know what you were talking about | Is the watch signed in as you? On a shared wall display she has to [know your voice](../home-assistant/Integration.md#whos-talking), or you have to be the only one home. |
| She takes a while | Speech goes through the phone's Bluetooth, which is slow. The watch on Wi-Fi is faster. |
