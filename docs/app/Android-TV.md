# Lena on Android TV

Lena runs on Android TV and Google TV boxes, such as the **Nvidia Shield**, and on TVs with Android TV or Google TV built in. There she's the wall display only: your Home Assistant dashboards with her bar, the screensaver and photo frame, timers and alarms, announcements, and talking to her with the remote. There's no chat, since a TV has no keyboard to type with.

It's the same app as on a phone, from the same releases. It needs **Android 11** or newer (Settings → Device Preferences → About → Android TV OS version), which every Shield on current software has. (Releases 0.6.36 to 0.7.1 needed Android 15, so the Shield couldn't install them.)

## Install

1. On the TV, allow installs from one app: **Settings → Device Preferences → Security & restrictions → Unknown sources** (Shield and Android TV; on Google TV it's under **Settings → Privacy → Security & restrictions**), and turn it on for the app you'll install with (a file manager, or Downloader).
2. Download `lena-<version>.apk` from the [latest release](../../../../releases/latest) with that app and open it. With adb on a computer, `adb install lena-<version>.apk` does the same.
3. Open **Lena** from the TV's apps.

Later updates come through Lena herself, as on a phone (**Settings → Software version → Updates**). The first time, Android asks you to allow Lena to install apps.

## Set her up

Lena opens on **Connect Home Assistant**. Choose **Set up from your phone**: the TV shows an address and its QR code.

1. **From your phone**: scan the QR code with your phone's camera, on the same Wi-Fi as the TV. On the page that opens, check your Home Assistant's address and tap **Sign in with Home Assistant**; you sign in on your Home Assistant's own page (your password manager works there), and Lena on the TV makes herself a long-lived token, named after the TV, which you'll see in your Home Assistant profile under **Security**. The same page takes a token you made yourself instead. **Send to this TV**, then press **Save** on the TV, which lists what will change. What you type is encrypted on the phone with a key in the QR code ([how](Privacy-and-Security.md)). It's also the first item in **Settings**: **Set up from your phone**.

If the page says Home Assistant won't talk to the TV (HTTP 403), Home Assistant has most likely banned the TV's address after earlier failed sign-ins (a token mistyped with the remote counts). Its notifications name the address; remove that line from `ip_bans.yaml` in Home Assistant's config folder (with the File editor or Studio Code Server add-on) and restart Home Assistant. A proxy or firewall in front of Home Assistant can also refuse a device.

For anything the phone page doesn't cover, the **Google TV** app's remote on your phone has a keyboard that types into the TV, and you can paste there too.
2. **Her agent**: nothing to do. She finds the agent the Lena integration made in Home Assistant by herself.
3. **How she hears you**: nothing to do. She uses the TV's own voice search, the only one that hears through the remote's microphone. It's usually Google's and may send what you say to them. With a USB microphone, webcam or headset plugged into the TV box, she hears you through that and Home Assistant's speech-to-text instead.

## Make her the TV's home screen

Android TV has no setting to choose another home screen. Without one, Lena opens from the TV's apps, and the Home button still goes to the TV's own home screen. To make the Home button open Lena, run [`tools/devices/android-tv-home.sh`](../../tools/devices/android-tv-home.sh) once from a computer with adb:

1. On the TV: **Settings → Device Preferences → About**, click **Build** 7 times, then turn on **Network debugging** (Shield) or **USB debugging** in **Developer options**.
2. On the computer: `./tools/devices/android-tv-home.sh --connect <the TV's IP address>` shows what it would change, and accept the "Allow network debugging?" prompt on the TV.
3. `./tools/devices/android-tv-home.sh --connect <the TV's IP address> --apply` makes the change.

It turns off the TV's own launcher and its setup app (nothing is uninstalled) and makes Lena the home app. The setup app is a home screen too: with only the launcher off, Android falls back to it whenever Lena is briefly gone, which is every time she updates, and it then sits on **Completing setup** for good. With it off as well, the TV just waits for Lena to come back. `--restore` turns both back on, as does a factory reset. A system update may turn the launcher back on; run `--apply` again if the Home button stops opening Lena.

To strip the TV down as well (Nvidia's and Google's extras, keeping what the TV and Lena need), [`tools/devices/wall-display-debloat.sh`](../../tools/devices/wall-display-debloat.sh) works over the network the same way: see [On an Nvidia Shield or Android TV](Wall-Display-Tablet.md#on-an-nvidia-shield-or-android-tv).

## The TV home

On a TV, Lena's home screen is rows you move through with the remote, over your photo slideshow (dimmed) if you've chosen an album. A row with more cards than fit runs on to the edges of the screen. What you read or choose keeps a little away from them, as some TVs crop the edges of the picture. A dashboard and camera mode use the whole screen, edge to edge.

- At the top, the time, the date and weather, and how Lena feels.
- **Lena**: **Talk to Lena**, chosen when the screen opens, so pressing OK talks straight away; every timer, alarm and reminder that's running, with the time left; **Home**, Home Assistant's default dashboard, full screen with Lena's bar (Back from its first page, or Home, returns to the rows); and Lena's settings and the TV's.
- **Apps**: your TV apps, the ones you open most first; **Choose apps**; and **All apps**.

With **Settings → Show the house's cameras** on, the Lena row also has **Cameras**, right after **Talk to Lena**: it opens your Home Assistant's cameras straight away, on a security monitor's screen, in a grid or live ([Camera mode](Cameras.md)). Or [ask Lena](Cameras.md#ask-lena) for one, and go on talking to her while it's up. The dashboards' bar has no camera button on a TV.

**Choose apps** lists every TV app; press OK on one to hide it from the Apps row, and again to show it. It stays installed, and Back is done. Hidden apps are still in **All apps**.

Lena's screens are always dark on a TV (Android TV has no dark mode setting of its own). Home Assistant's dashboards follow when your Home Assistant profile's **Theme** is left on **Auto**; a theme you've chosen there wins.

## The Home page

Home Assistant's own Home page is made for touch and a mouse, so on a TV Lena draws a simple one of her own instead: a quick way to check the lights and the rest from the sofa. It opens from the **Home** card, unless another dashboard is set as the default in Home Assistant (then that one opens), and the arrows go where they point.

- **Favorites**: the ones on Home Assistant's Home page, then its suggestions if you leave those on. Press OK to switch one on or off, or to run a scene or script.
- **Your rooms**, by floor, each with its temperature (when the room has a temperature sensor chosen in Home Assistant) and how many lights are on. OK opens a room, with its lights, switches, fans, covers, thermostats, media players, locks, scenes and scripts; Back returns.

There's nothing to set up: it all comes from Home Assistant, and changes there show here (a new room or favorite, the next time you open the page). Locks, garage doors, gates, doors and windows are only shown, so a stray press of OK never opens one; so are thermostats. To change how bright a light is, hold OK and ask her.

## The remote

| Button | What it does |
|---|---|
| **OK**, held down | She listens, anywhere. Hold it again to send what you said, or to stop her talking. |
| **OK**, pressed | Presses whatever is chosen on screen, as usual. |
| **Search** button, on remotes that send one | She listens. |
| **Menu** (☰) | Lena's settings. |
| **Back** | Back, as usual; closes her when she's open. |
| Any button, on the screensaver | Wakes the screen, and does nothing else. |

The arrows move along the rows and around the Home page. On any other Home Assistant dashboard, down and right go to the next card or button and up and left to the one before, in the page's order (Home Assistant outlines the chosen one), and OK presses it; up from the first card goes to Lena's bar, for the dashboard's views.

**The remote's microphone button** opens Google Assistant: Android keeps that button for its own assistant, so no app can have it. Two ways round it:

- **A button of its own.** Lena has a second entry in the TV's apps, **Talk to Lena**, which opens her listening. Put it on a button the remote lets you customize (on a Shield or Google TV, **Settings → Remotes & Accessories** or the remote maker's app; remotes with a programmable button, such as the Google TV Streamer's star button, have one) and choose **Talk to Lena**. It works from any app, not only Lena's home.
- **Hold OK**, on Lena's screens.

Either way she listens through **The TV's voice search**. Some remotes send their microphone button as "search", and then Lena takes it directly. To see what your remote's buttons send, press them while `adb logcat -s Lena/Remote` runs: each says what it sent.

## What's different from a phone

- **No typing**: talk to her.
- **Hearing**: **The TV's voice search** uses the remote's microphone. **Home Assistant** records the sound itself, which needs a microphone plugged into the TV box: Android doesn't give apps the remote's.
- **Wake word**: needs a microphone plugged into the TV box (USB), as the remote's microphone is only on while you hold its button.
- **Calls between rooms** ([how they work](How-It-Works.md#calls-between-rooms)) need a microphone plugged into the TV box, for the same reason. Without one, the TV can't be called and can't call. A webcam plugged into it can be your camera, if Android on the box supports it.
- **Her volume**: the TV box's volume is the volume of everything on the TV, so Lena keeps her own changes to it (quieter in the morning and at night, "speak more quietly") at 40% or more of it.
- Settings that only make sense on a phone (the assistant gesture, widgets) aren't shown.
- **Android 11 and 12** (the Shield is on 11): after her name the microphone briefly changes hands before she listens, since only Android 13 and later let the TV's voice search take Lena's microphone; with **Home Assistant** hearing it doesn't. Her words may not appear as you speak, depending on the TV's voice search. Lena's screens use Material's own colours, as there are no system colours to take before Android 12.

## Not yet checked on a real TV

This was built without a TV, or the Shield on Android 11, to try it on. If something here doesn't work on yours, the log (**Settings → Logs**) says what happened; send it along.

- Whether the TV's voice search hears through the remote when Lena asks, from a customized button or OK held (it does for other apps' voice search).
- The TV's settings for customizing a remote button (they differ between remotes and TVs).
- Moving around a Home Assistant dashboard with the arrows, and up from its first card to Lena's bar.
