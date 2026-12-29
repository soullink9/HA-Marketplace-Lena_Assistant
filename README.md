# Disclosure

This project was primarily created for personal use and for my family. While I may provide updates, they are not guaranteed. However, if you've stumbled upon this and find it interesting, feel free to download and use it. I had a great time building this and hope you enjoy it.

Note: Built with the assistance of Claude.ai. I'm putting it here now so you don't have to hunt for it below.

<p align="center">
  <img src="docs/images/logo.png" alt="soullink9 logo" width="200">
</p>

# Lena Assistant (LENA)

Lena is a Jarvis-style assistant that lives in Home Assistant as its voice assistant, running entirely on your own servers, and the Android app brings that same voice to your phone, tablet and TV. She's sharp, sassy and quietly caring. She runs your home, remembers what you tell her, and has feelings that change for real reasons. She's for people who run Home Assistant and Ollama at home and want an assistant with a personality.

[![Open your Home Assistant instance and open this repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=soullink9&repository=HA-Marketplace-Lena_Assistant&category=integration)

[![Open your Home Assistant instance and start setting up LENA.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=lena)

- **One personality, kept in Home Assistant.** Her whole character is part of the Lena integration, which sends it with every request to Home Assistant's own llama.cpp agent. Updating the integration updates her; there's no custom model to build.
- **Feelings with reasons.** Home Assistant gives her a mood, an energy level and short-lived reactions that change with her day, the weather, people coming and going, worries in the house and how she's treated. Only how she feels right now reaches her, and she knows why.
- **Part of the home.** She knows who she's talking with (on a shared display by your voice, if you teach her) and which room she's in (soft and brief in a bedroom at night), when you last talked, and what's still on her mind from earlier. If you let her, she welcomes you home, asks how the interview went, mentions that the coffee machine hasn't gone on yet, and has a few opinions of her own. When several displays hear her name, only the closest answers. She checks the doors and lights when you say goodnight, wishes you a merry Christmas, notices the first frost, keeps the shopping list (and sends it to your phone at the shop), knows which batteries are running low, learns your nicknames for things, and can tell you where the photo on the wall was taken.
- **Bedtime stories.** She makes them up for whoever's listening, to suit their age, in a voice that gets softer while the lights go down, and goes on with them the next night ([Stories](docs/home-assistant/Integration.md#stories)).
- **Games by voice.** A quiz, riddles, twenty questions and an animal word chain for the whole family, with the question and the score on the display, and hide and seek all over the house ([Games](docs/home-assistant/Integration.md#games)).
- **There in an emergency.** With smoke, a water leak or someone calling for help, every display says what's wrong and where, the lights show the way out, and your phones ring until someone answers. She's an extra on top of your real alarms, never a replacement ([Emergencies](docs/home-assistant/Integration.md#emergencies)).
- **Voice control for your home.** Short spoken replies, honest reporting of what actually happened, and real help beyond switching lights. Lights, timers and the shopping list keep working by voice when her AI server is down.
- **One shared memory.** Tell her something in the kitchen and she knows it on your phone.
- **Calls between rooms.** "Call the kitchen" rings the display there, and once somebody answers you talk with each other, with video if you like. No display ever answers by itself ([Calls between rooms](docs/home-assistant/Integration.md#calls-between-rooms)).
- **Your phone's assistant.** The **Lena** Android app (Android 11 and later) is a voice front end for her Home Assistant voice assistant. The assistant gesture or "Hey Lena" opens her already listening, and she answers out loud with your Home Assistant voices. She comes with you, too: on [your watch](docs/app/Watch.md) and through [your car](docs/app/In-the-Car.md), still knowing what you were talking about at home.
- **A Home Assistant dashboard and photo frame for the wall.** On a tablet, the app becomes an always-on Home Assistant dashboard (it can be the tablet's home screen) that turns into a photo frame when no one's around, and you call her by name ("Hey Lena") from across the room. The photos come from any album in Home Assistant's media: add the **Immich** integration to Home Assistant and your Immich albums, people and favorites show up there, ready to pick.
- **Your own voice stack.** Piper and Whisper speak and listen for Home Assistant, and the app uses the same voices through Home Assistant.
- **Nothing leaves your network.** No cloud model, no analytics, no third-party apps holding your data.
- **Set up in the UI.** Setup and settings are done entirely in the UI, with no YAML, API keys or extra packages. One tick-box makes her conversation agent and her voice assistant.

Everything she is appears in Home Assistant as one device, **Lena**: her Mood, Energy and Moment, her Memory list, Do not disturb, and her Spoke first, Routines and Taken over sensors, plus one device for each display running the app. She's a hobby project: she controls what you expose to Assist, so expose only what you'd let a guest with a phone switch.

## Install

**Needs:** Home Assistant 2026.12.2 or newer, and a machine running [llama.cpp](https://github.com/ggml-org/llama.cpp)'s llama-server with a GPU that fits a 12B model and a 32k context (16 GB of VRAM is comfortable).

1. **Download.** Install from the Marketplace (**Settings → Marketplace**, or the first badge above), or copy `custom_components/lena` into `/config/custom_components/` and restart.
2. **Add the integration.** Put her model in llama-server (Gemma 4 12B, for example `gemma-4-12b-it-qat-q4_0.gguf`, with a context of at least 32768), add Home Assistant's **llama.cpp** integration, then **Settings → Devices & services → Add integration → Lena** and leave **Set up Lena's voice assistant** ticked.
3. **Configure.** Lena's **Configure** has a few short pages: your home, the displays, what worries her and whom she tells, and what she does on her own. It all works without touching them; [The Lena integration](docs/home-assistant/Integration.md) and [Feelings](docs/personality/Moods.md) explain the settings. For the app, install the APK from the [latest release](https://github.com/soullink9/HA-Marketplace-Lena_Assistant/releases/latest) and make her your phone's assistant ([App installation](docs/app/Installation.md)).

[Getting started](docs/Getting-Started.md) walks through all of it, with a quick test after each part.

## Documentation

The other pages here cover everything else:

| Page | What's in it |
|---|---|
| [Overview](docs/Overview.md) | How the pieces connect and which part does what |
| [Cheat sheet](docs/Cheat-Sheet.md) | Everything she can do and what to say, with [a guide to print](docs/One-Page-Guide.pdf) for the family |
| [Getting started](docs/Getting-Started.md) | Her model, Home Assistant and the app, step by step |
| [Home Assistant installation](docs/home-assistant/Installation.md) | Installing, updating, removing, and moving from Open WebUI |
| [The Lena integration](docs/home-assistant/Integration.md) | Her entities, actions, tools and settings, and diagnostics |
| [Memory](docs/home-assistant/Memory.md) | What she remembers, and tidying it |
| [Performance tuning](docs/home-assistant/Performance-Tuning.md) | Making her answer faster |
| [Home Assistant troubleshooting](docs/home-assistant/Troubleshooting.md) | Debug logging, common questions, known issues |
| [Personality](docs/personality/Personality.md) | Who she is and how her character reaches her |
| [Feelings](docs/personality/Moods.md) | Her moods, energy and moments, and what moves them |
| [App installation](docs/app/Installation.md) | Installing the app and its updates |
| [How the app works](docs/app/How-It-Works.md) | Talking to her, Home, the Ask sheet and Settings |
| [Wall display tablet](docs/app/Wall-Display-Tablet.md) | An always-on dashboard and photo frame |
| [Android TV](docs/app/Android-TV.md) | Lena on a TV, the Nvidia Shield included |
| [Cameras](docs/app/Cameras.md) | Camera mode on a display |
| [On your watch](docs/app/Watch.md) | Lena on a Galaxy Watch4 or newer, or another Wear OS watch |
| [In the car](docs/app/In-the-Car.md) | Your car's voice button, over Bluetooth |
| [Privacy policy](docs/app/Privacy-Policy.md) | What the app handles and where it goes, in plain words |
| [App privacy and security](docs/app/Privacy-and-Security.md) | Every connection the app makes, what it stores, and no telemetry |
| [App troubleshooting](docs/app/Troubleshooting.md) | When the app doesn't hear, answer or connect |
| [Piper](docs/voice/Piper.md) | An example text-to-speech container |
| [Her voice with feeling](docs/voice/Chatterbox.md) | Optional: she sounds amused, sleepy or hushed, and laughs. Her own voice server, for an NVIDIA card |
| [Development](docs/development/Development.md) | The repository's layout, what must stay in step, and the checks |
| [App development](docs/development/App.md) | Building and releasing the app |
| [Wake words](docs/development/Wake-Words.md) | How often she wakes by mistake and how well she hears her name, for each wake word |
| [Cutting in](docs/development/Cutting-In.md) | How she hears you while she speaks, and how well |
| [Voices](docs/development/Voices.md) | How she tells people apart by voice, and how well |
| [Tone of voice](docs/development/Tone.md) | How she notices that someone sounds tired, upset or happy, and how often she's right |

## Privacy and Security

No accounts, API keys or tracking. The integration talks only to your own Home Assistant and, through it, your llama.cpp server (her conversations) and, if you use the photo frame, your Immich server; a picture she looks at, from a camera you've chosen or of something you show her, goes only to your llama-server and isn't kept; the app talks only to your Home Assistant, and to GitHub or your own Gitea to check for its updates. Her memory is stored in your Home Assistant and shared with everyone who talks to her, so don't tell her passwords or door codes; diagnostics leave it out. There is no telemetry anywhere in Lena, and the workflows turn off the GitHub CLI's telemetry (`GH_TELEMETRY`, `DO_NOT_TRACK`). See [App privacy and security](docs/app/Privacy-and-Security.md), [Memory](docs/home-assistant/Memory.md) and [SECURITY.md](SECURITY.md).

## Contributing

Bug reports and pull requests are welcome: [open an issue](https://github.com/soullink9/HA-Marketplace-Lena_Assistant/issues/new/choose). How the repository works and how to check a change is in [Development](docs/development/Development.md) and [CONTRIBUTING.md](CONTRIBUTING.md).

## Credits

This project builds on, and wouldn't exist without:

- [Home Assistant](https://www.home-assistant.io/) and its Assist, llama.cpp and Wyoming integrations.
- [llama.cpp](https://github.com/ggml-org/llama.cpp) for running the model locally. Her default model is Google's Gemma 4.
- [Piper](https://docs.linuxserver.io/images/docker-piper/) text-to-speech and [Whisper](https://github.com/openai/whisper) speech-to-text, packaged as containers by [LinuxServer.io](https://www.linuxserver.io/), and the [Wyoming protocol](https://github.com/OHF-Voice/wyoming) Home Assistant speaks to them.
- [Chatterbox](https://github.com/resemble-ai/chatterbox) by Resemble AI (MIT), for her voice with feeling.
- Google's open-source [Android Jetpack](https://developer.android.com/jetpack) libraries (Compose, Material 3, WebKit, WorkManager and Glance) and JetBrains' [kotlinx.coroutines](https://github.com/Kotlin/kotlinx.coroutines), all Apache License 2.0.
- [3D-Speaker](https://github.com/modelscope/3D-Speaker)'s CAM++ voice model by Alibaba (Apache 2.0), from [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx)'s files.
- [microWakeWord](https://github.com/kahrendt/microWakeWord) and Tater Totterson's ["Hey Lena"](https://github.com/TaterTotterson/Tater-Wake-Words) and ["Lena"](https://github.com/TaterTotterson/microWakeWords) wake word models (MIT), and microWakeWord's own training code (Apache 2.0) for "Hey Lena (new)" and "Lena (new)" ([what they learned from](THIRD_PARTY_NOTICES.md)); ESPHome's voice activity, "Stop" and standard wake word models (Okay Nabu, Hey Mycroft, Alexa, Hey Home Assistant) from the [Open Home Foundation's model collection](https://github.com/esphome/micro-wake-word-models) and microWakeWord's releases (Apache 2.0); TensorFlow Lite Micro's audio front end (Apache 2.0) and [KISS FFT](https://github.com/mborgerding/kissfft) (BSD), ported to the app.
- [openWakeWord](https://github.com/dscripka/openWakeWord) for the alternative "Hey Jarvis" wake word (code Apache 2.0; the wake word model CC BY-NC-SA 4.0, for non-commercial use), run with Google's [LiteRT](https://ai.google.dev/edge/litert) (Apache 2.0).
- Glyphs from Google's [Material Icons](https://github.com/google/material-design-icons) (Apache License 2.0).
- The idea of a Jarvis-style assistant comes from the J.A.R.V.I.S. of Marvel's *Iron Man*. Lena is an original character and this project isn't affiliated with Marvel.

Lena isn't affiliated with or endorsed by Home Assistant, the Open Home Foundation, llama.cpp, Google or Marvel. Her logo is original artwork made for this project.

Everything else was written for this project, with help from Claude, Anthropic's AI model.

## License

[GNU General Public License v3.0](LICENSE) (a copy ships in the integration folder, `custom_components/lena/LICENSE`). You may use, study, share and change Lena; if you share a changed version, share its source under the same licence. Third-party models and code included in the repository keep their own licences: see [Third-party notices](THIRD_PARTY_NOTICES.md).
