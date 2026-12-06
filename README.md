# Disclosure

This project was primarily created for personal use and for my family. While I may provide updates, they are not guaranteed. However, if you've stumbled upon this and find it interesting, feel free to download and use it. I had a great time building this and hope you enjoy it.

Note: Built with the assistance of Claude.ai. I'm putting it here now so you don't have to hunt for it below.

<p align="center"><img src="custom_components/lena/brand/dark_logo@2x.png" width="500" alt="Lena's logo"></p>

# Lena: a personal AI assistant on your own hardware

Lena is a Jarvis-style assistant that runs entirely on your own servers. She lives in Home Assistant as its voice assistant, and the Android app brings that same voice to your phone, tablet and TV. She's sharp, sassy and quietly caring. She runs your home, remembers what you tell her, and has feelings that change for real reasons.

- **One personality, kept in Home Assistant.** Her whole character is part of the Lena integration, which sends it with every request to Home Assistant's own Ollama agent. Updating the integration updates her; there's no custom model to build.
- **Feelings with reasons.** Home Assistant gives her a mood, an energy level and short-lived reactions that change with her day, the weather, people coming and going, worries in the house and how she's treated. Only how she feels right now reaches her, and she knows why.
- **Part of the home.** She knows who she's talking with and which room she's in (soft and brief in a bedroom at night), when you last talked, and what's still on her mind from earlier. If you let her, she welcomes you home, asks how the interview went, mentions that the coffee machine hasn't gone on yet, and has a few opinions of her own. When several displays hear her name, only the closest answers. She checks the doors and lights when you say goodnight, wishes you a merry Christmas, notices the first frost, keeps the shopping list (and sends it to your phone at the shop), knows which batteries are running low, learns your nicknames for things, and can tell you where the photo on the wall was taken.
- **Voice control for your home.** Short spoken replies, honest reporting of what actually happened, and real help beyond switching lights.
- **One shared memory.** Tell her something in the kitchen and she knows it on your phone.
- **Your phone's assistant.** The **Lena** Android app (Android 11 and later) is a voice front end for her Home Assistant voice assistant. The assistant gesture or "Hey Lena" opens her already listening, and she answers out loud with your Home Assistant voices.
- **A Home Assistant dashboard and photo frame for the wall.** On a tablet, the app becomes an always-on Home Assistant dashboard (it can be the tablet's home screen) that turns into a photo frame when no one's around, and you call her by name ("Hey Lena") from across the room. The photos come from any album in Home Assistant's media: add the **Immich** integration to Home Assistant and your Immich albums, people and favorites show up there, ready to pick.
- **Your own voice stack.** Piper and Whisper speak and listen for Home Assistant, and the app uses the same voices through Home Assistant.
- **Nothing leaves your network.** No cloud model, no analytics, no third-party apps holding your data.

## What's in this repository

| Folder | What it is |
|---|---|
| [`ollama/`](ollama) | An example Ollama setup that keeps her model loaded |
| [`custom_components/lena/`](custom_components/lena) | The **Lena** integration: her character (`character.md`), feelings, shared memory and tools, in one folder |
| [`android/`](android) | The **Lena** app for Android 11 and later, phones, tablets and Android TV (the Nvidia Shield included), built and signed by the release workflows |
| [`voice/`](voice) | An example Piper container |
| [`tools/`](tools) | `check.py`, offline checks to run before committing, and scripts for a wall display tablet or TV (`tools/devices/`) |
| [`tests/`](tests) | The tests: the integration in a real Home Assistant, the app's checks and the release scripts' |
| [`docs/`](docs) | Everything in detail (see below) |

## Get started

**[Getting started](docs/Getting-Started.md)** walks through it in three parts, each with a quick test:

1. **Her model:** pull `gemma4:12b` in Ollama.
2. **Home Assistant:** install the Lena integration and tick one box; she sets up her own agent and voice assistant.
3. **The app:** install the APK from the [latest release](../../releases/latest) and make her your phone's assistant.

You can stop after any part. You'll need a machine running [Ollama](https://ollama.com/) with a GPU that fits a 12B model (16 GB of VRAM is comfortable).

## Documentation

Start with the [Overview](docs/Overview.md): how the pieces connect and which part does what.

| Area | Pages |
|---|---|
| **Setup** | [Getting started](docs/Getting-Started.md) · [Home Assistant installation](docs/home-assistant/Installation.md) · [App installation](docs/app/Installation.md) |
| **Her personality** | [Personality](docs/personality/Personality.md) · [Feelings](docs/personality/Moods.md) · [Memory](docs/home-assistant/Memory.md) |
| **Home Assistant** | [The Lena integration](docs/home-assistant/Integration.md) · [Performance tuning](docs/home-assistant/Performance-Tuning.md) · [Troubleshooting](docs/home-assistant/Troubleshooting.md) |
| **Android app** | [How it works](docs/app/How-It-Works.md) · [Wall display tablet](docs/app/Wall-Display-Tablet.md) · [Android TV](docs/app/Android-TV.md) · [Cameras](docs/app/Cameras.md) · [Privacy and security](docs/app/Privacy-and-Security.md) · [Troubleshooting](docs/app/Troubleshooting.md) |
| **Voice** | [Piper](docs/voice/Piper.md) |
| **Development** | [Architecture](ARCHITECTURE.md) · [Repository guide](docs/development/Development.md) · [App development](docs/development/App.md) · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) |

## Privacy

Everything runs on your own hardware. The model is on your Ollama server, her character, feelings and memory are in your Home Assistant, and the app talks only to your Home Assistant (and to GitHub or Gitea to check for updates), with no analytics and no backups of your sign-in. Her memory is shared with everyone who talks to her and added to her prompts, so don't store passwords, door codes or similar secrets in it. See [App privacy and security](docs/app/Privacy-and-Security.md) and [Memory](docs/home-assistant/Memory.md).

## Contributing

Issues and suggestions are welcome, with the caveat from the disclosure: updates aren't guaranteed. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Credits

This project builds on, and wouldn't exist without:

- [Home Assistant](https://www.home-assistant.io/) and its Assist, Ollama and Wyoming integrations.
- [Ollama](https://ollama.com/) for running the model locally. Her default model is Google's Gemma 4.
- [Piper](https://docs.linuxserver.io/images/docker-piper/) text-to-speech and [Whisper](https://github.com/openai/whisper) speech-to-text, packaged as containers by [LinuxServer.io](https://www.linuxserver.io/), and the [Wyoming protocol](https://github.com/OHF-Voice/wyoming) Home Assistant speaks to them.
- Google's open-source [Android Jetpack](https://developer.android.com/jetpack) libraries (Compose, Material 3, WebKit, WorkManager and Glance) and JetBrains' [kotlinx.coroutines](https://github.com/Kotlin/kotlinx.coroutines), all Apache License 2.0.
- [microWakeWord](https://github.com/kahrendt/microWakeWord) and Tater Totterson's ["Hey Lena"](https://github.com/TaterTotterson/Tater-Wake-Words) and ["Lena"](https://github.com/TaterTotterson/microWakeWords) wake word models (MIT); ESPHome's voice activity, "Stop" and standard wake word models (Okay Nabu, Hey Mycroft, Alexa, Hey Home Assistant) from the [Open Home Foundation's model collection](https://github.com/esphome/micro-wake-word-models) and microWakeWord's releases (Apache 2.0); TensorFlow Lite Micro's audio front end (Apache 2.0) and [KISS FFT](https://github.com/mborgerding/kissfft) (BSD), ported to the app.
- [openWakeWord](https://github.com/dscripka/openWakeWord) for the alternative "Hey Jarvis" wake word (code Apache 2.0; the wake word model CC BY-NC-SA 4.0, for non-commercial use), run with Google's [LiteRT](https://ai.google.dev/edge/litert) (Apache 2.0).
- Glyphs from Google's [Material Icons](https://github.com/google/material-design-icons) (Apache License 2.0).
- [curl](https://curl.se/), used by the Ollama watchdog example.
- The idea of a Jarvis-style assistant comes from the J.A.R.V.I.S. of Marvel's *Iron Man*. Lena is an original character and this project isn't affiliated with Marvel.

No code was copied from another project; everything else was written for this one, with help from Claude, Anthropic's AI model.

## License

[GNU General Public License v3.0](LICENSE). You may use, study, share and change Lena; if you share a changed version, share its source under the same licence. Third-party models and code included in the repository keep their own licences: see [Third-party notices](THIRD_PARTY_NOTICES.md).
