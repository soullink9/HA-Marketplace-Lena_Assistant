# In the car

[← Back to README](../../README.md)

Hold the voice button on the steering wheel or the dashboard, and talk to Lena through the car's microphone and speakers. She knows you're in the car, so she keeps it short, and she [still knows what you were talking about at home](../home-assistant/Integration.md#she-comes-with-you).

## What you need

- A phone with the Lena app, set up and signed in to your Home Assistant as you, and an address for Home Assistant that works away from home.
- A car (or a hands-free kit) paired with the phone over Bluetooth **for calls**, with a button for voice commands. On many cars that's the same button as for the car's own voice commands, held a little longer.
- Android Auto **not running** in the car, see [below](#with-android-auto).

## Set it up

Do this at home, before you drive:

1. In Lena: **Settings → Your car → Choose your car.** Android asks whether Lena may see nearby devices and use the microphone; both are needed. Then pick your car from the paired devices.
2. **Give her the voice button.** Android shows its list of apps for it: pick **Lena**, then **Always**. Lena says "Lena answers your car's voice button". If another app opens instead, Android has given it the button for good: open that app's page in Android's settings, **Set as default** (or **Open by default**) → **Clear defaults**, and tap the row again.
3. In the car, connected, hold the voice button. The music stops, the car shows a call or its voice screen, and Lena listens.

Your phone can stay in your pocket, locked. She answers through the car, then listens again (**Keep listening** in her settings). Say nothing, or "thanks", and it's over. Press the button again to stop her at any time.

## What she can do there

Everything she does at home, through your Home Assistant: "is the garage closed?", "turn the heating up, I'm on my way", "remind me at six to call Sam", "add oat milk". Timers and reminders ring on your phone. She doesn't open screens, so no cameras there.

Whatever you've set for her voice, she speaks in the car, as there's nothing to look at. She hears you through Home Assistant's speech-to-text there, and says so if she can't reach Home Assistant.

## A locked phone

Choosing your car lets her answer it **while the phone is locked**. Anyone sitting in the car with your phone can talk to her, and she can do there what she can at home, the garage door included if you've exposed it. Her screen shows only that she's listening, never what's said. If that's not what you want, choose **None**: then Android doesn't offer Lena for the button at all.

It's only for the car you chose. The button of any other Bluetooth headset opens the [Ask sheet](How-It-Works.md#talking-to-her) on the phone, with its own rules for a locked phone.

## With Android Auto

While Android Auto is running, wired or wireless, the voice button belongs to Google's assistant, and Android gives no other app a way to take it. Google also allows only certain kinds of apps on Android Auto's screen, and an assistant isn't one of them. So Lena has no Android Auto screen, and this works only on plain Bluetooth.

To use her instead, turn Android Auto off for that car (the phone's Android settings → Connected devices → Android Auto → your car), or disconnect it for the drive. Bluetooth calls and music keep working.

## If it doesn't work

| What happens | What to do |
|---|---|
| The car's own voice assistant answers | Hold the button longer: a short press is usually the car's own. Some cars have a setting for it, or a separate button with a phone or a speech symbol. |
| Google, Gemini or Bixby opens | Android gave them the button: see step 2 above. |
| Nothing happens | Check in the car's or phone's Bluetooth settings that the phone is connected for **calls**, not only for music. |
| It rings off at once, or Lena opens on the phone instead | Settings → **Your car**: is it the car you're in? A car that was paired again counts as a new device. |
| She says she can't reach Home Assistant | Open your Home Assistant address in the phone's browser on mobile data. |
| Something else | Settings → Software version → **Logs**, entries marked **Car**. |
