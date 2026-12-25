# Lena's privacy policy

[← Back to README](../../README.md)

*Last changed December 24, 2026.*

This is the privacy policy of the Lena app for Android phones, tablets, TVs and watches (`io.github.soullink9.lena`), published by soullink9 on [GitHub](https://github.com/soullink9/HA-Marketplace-Lena_Assistant). Lena is a voice assistant for your own Home Assistant. [Privacy and Security](Privacy-and-Security.md) explains the same things in more technical detail.

## In short

- The app sends the people who make Lena nothing by itself: no recordings, messages, usage data or crash reports.
- What you say and type goes to the Home Assistant server you connect Lena to, and nowhere else, unless you choose to report a reply.
- There are no ads, no analytics and no accounts with us, and nothing is sold or shared.

## What the app handles, and where it goes

| What | Why | Where it goes |
|---|---|---|
| **Your voice**, from the microphone | To hear what you ask | Nowhere, where Android's own on-device speech recognition turns it into text: the sound stays on the device. Where that can't be used, your Home Assistant, which turns it into text. On a TV, the TV's own speech service, unless a microphone is plugged in. |
| **Your voice, and your picture if you turn the camera on**, during a call between two rooms | So the person at the other display can hear and see you | Your Home Assistant, which passes it to the other display. Nothing of it is kept. A call only begins when someone answers it. |
| **What you type or say**, and her answers | To answer you | Your Home Assistant and the assistant you've set up in it. The app keeps no conversation. |
| **The sound around you**, while the wake word is on, and while Lena is answering you | To notice her name, or that you're cutting in | Nowhere. The device listens for the wake word by itself and throws the sound away (after **Tune her to this room**, too); only what you say after her name is sent, as above. The wake word is off until you turn it on. |
| **What a voice is like** (a voiceprint: numbers, not a recording), only once your household has turned on **Who's talking** and someone has taught Lena their voice | To know who's talking on a display you share | Worked out on the device from what you ask her, and sent only to your Home Assistant, which compares it with the voices it was taught. Only the voices of people who taught her theirs are kept, made more exact as they talk to her, until they're forgotten there. The recording is dropped. |
| **How something was said** (nine numbers, such as how high and how fast; not a recording), only once your household has turned on **Hear how someone sounds** too | To answer someone who sounds tired, upset or happy accordingly | Worked out on the device and sent with the voiceprint, only to your Home Assistant. It keeps how each person whose voice it knows usually sounds, as an average, until their voice is forgotten there. |
| **Your Home Assistant's address and access token** | To connect to it | Kept on the device, the token encrypted. Sent only to your Home Assistant. |
| **A picture of what you show her**, from the device's own camera, only when you ask her something she needs to see | To answer you | Your Home Assistant, which has the AI model you run there look at it. One picture each time, after a countdown on the screen. The app doesn't save it, and leaves out the place, time and device a camera app would write into it. If it's a paper with dates or things to bring, your Home Assistant adds them to your calendar and shopping list only after you've said yes. |
| **Camera pictures, photos and dashboards** from your Home Assistant | To show them to you | Shown on the device. The app doesn't save the pictures. |
| **Which paired device is your car**, only if you choose one | To answer its voice button, and to keep it short while you drive | The device's name and address are kept on the phone. Your Home Assistant is told only that you're talking from a car. |
| **Timers, alarms and settings** | To do what you set | Kept on the device. On a display, its timers, alarms and what it's doing (listening, speaking, the photo it shows) are also told to your Home Assistant. |
| **A reply you report**, with what you asked | So something offensive or harmful she said can be fixed | GitHub, once you've looked it over and tapped **Continue to GitHub**. It's posted as a public issue only if you submit it there, with your own GitHub account. |
| **A log of problems** | So you can see what went wrong | Kept on the device, without messages or passwords. It leaves only if you copy or share it. |

Your Home Assistant is a server you, or someone you know, run. What it keeps, and which services it uses in turn, is decided there and isn't covered by this policy.

## Other connections

- **Reports.** **Report this reply** shows you exactly what the report says, and you can change it. Continuing opens GitHub's website with that text, so GitHub receives it then, under its privacy statement (below).
- **Updates.** When you open the Updates page or tap a button on it, the app asks GitHub (or your own Gitea) for the latest release. GitHub then sees your device's internet address, as any website does, under [GitHub's privacy statement](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement).
- **Links and dashboards.** Your dashboards load whatever your Home Assistant's pages contain. Links to other sites open in your browser.
- **The device's own voice and speech recognition** are made by whoever made your device or its speech app, and follow their policies. On a phone or tablet Lena uses only the recognition that works on the device itself. A TV's own speech service, usually Google's, may send what you say into the remote to whoever made it. The device's own voice only speaks when Home Assistant's can't.

## Permissions

- **Microphone:** talking to Lena, the wake word, and calls between rooms once someone has answered. Android shows its indicator whenever it's in use, and the app doesn't listen in the background.
- **Camera:** showing Lena something when you ask about it. Android asks you the first time. While the camera is on, it fills the screen and says **Camera on**; it closes after one picture. Switch it off under **Settings → Show her things**. In a call between rooms it's on only while you've turned it on, and the screen says so.
- **Notifications:** timers and alarms, and house alerts.
- **Alarms, and showing over the lock screen:** so a timer or alarm rings on time and you can stop it.
- **Nearby devices** (Bluetooth): only if you choose your car in Settings, to find it among your paired devices. The app doesn't look for other devices around you.
- **Installing apps:** only for installing Lena's own updates, when you tap Install.

The app never asks for your location, contacts or files.

## Keeping and deleting

Everything the app keeps is in its private storage, isn't in Android's backups, and is deleted when you uninstall it or clear its data in Android's settings. What your Home Assistant keeps (her memory, for example) you delete there; the voices she knows you can also delete in the app, under **Who's talking**. We hold nothing about you beyond any issue you've posted on GitHub, which you can edit there, or ask us to delete.

## Security

Everything the app sends to Home Assistant is encrypted (HTTPS only). **Set up from your phone** serves a page on your home network for up to 15 minutes; what you type there is encrypted on your phone when you scan the code.

## Children

Lena isn't made for children, and we don't knowingly collect anything from anyone, children included.

## Changes

A change to this policy is published on this page, with its date, and every earlier version stays in the project's public history.

## Questions

Open an issue in [Lena's repository](https://github.com/soullink9/HA-Marketplace-Lena_Assistant/issues). Issues are public, so leave out anything private. For a security problem, use **Report a vulnerability** on the repository's [Security tab](https://github.com/soullink9/HA-Marketplace-Lena_Assistant/security), which is private.
