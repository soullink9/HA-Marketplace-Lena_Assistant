# Getting started

[← Back to the README](../README.md)

This page takes you from nothing to Lena everywhere: as your Home Assistant voice, and in the Lena app on your phone. Do the parts in order; each one builds on the last, and each ends with a quick test. You can stop after any part.

| Part | You get | Time |
|---|---|---|
| [1. Her model](#1-her-model) | The model she runs on, in Ollama | 10 minutes |
| [2. Home Assistant](#2-home-assistant) | Lena herself: her voice in your house, her feelings and her shared memory | 30 minutes |
| [3. The Lena app](#3-the-lena-app) | Lena as your phone's assistant, and a wall display | 10 minutes |

Lena lives in Home Assistant: her character, feelings, memory and tools are all in the **Lena** integration, and she runs on Home Assistant's own Ollama agent and Assist. The app talks to her through Home Assistant too, so there's nothing else to run.

## 1. Her model

You need a machine running [Ollama](https://ollama.com/) with a GPU that fits `gemma4:12b` and a 32k context (16 GB of VRAM is comfortable). A bigger model with tool calling works too; nothing smaller.

1. Pull the model: `ollama pull gemma4:12b`.
2. Optional: the [example Ollama setup](../ollama/docker-compose.example.yml) keeps her model loaded, so the first request isn't slow, and turns off Ollama's cloud features. See [Performance tuning](home-assistant/Performance-Tuning.md).

**Test:** `ollama run gemma4:12b "Hello"` answers. Her character isn't in the model: Home Assistant sends it with every request (part 2).

## 2. Home Assistant

Full details: [Home Assistant installation](home-assistant/Installation.md). Everything is done in the Home Assistant UI:

1. **Install the integration** from Home Assistant's Marketplace (or copy `custom_components/lena` into your config folder and restart).
2. **Connect Ollama:** Settings → Devices & services → Add integration → **Ollama**, with your Ollama address.
3. **Add Lena:** Add integration → **Lena**. Leave **Set up Lena's voice assistant** ticked, pick your Ollama server and the model `gemma4:12b`. She makes her own conversation agent and a voice assistant called Lena, with her settings.
4. **Configure** it (optional): the people she misses, your weather, special-days calendars and sensors that worry her.
5. **Make Lena your preferred voice assistant** (Settings → Voice assistants), with your speech-to-text and text-to-speech, for example Whisper and Piper ([Piper](voice/Piper.md)).

**Test:** in Assist, "Who are you?", "Remember that Alex likes the office at seventy degrees", then set **Lena Mood** by hand and ask the same thing again.

## 3. The Lena app

Full details: [App installation](app/Installation.md).

1. Install `lena-<version>.apk` from the [latest release](../../../releases/latest) (Android 15 or newer; on a TV, see [Lena on Android TV](app/Android-TV.md)).
2. Connect it to Home Assistant (Settings → Connections → Home Assistant): your Home Assistant's `https://` address and a long-lived access token (an admin's, or one of a user allowed under **Who may use Lena** in Lena's options). Or **Set up from your phone**: scan its QR code and **Sign in with Home Assistant** on your phone, and Lena makes her own token, the easy way on a TV or a wall tablet.
3. Make her your assistant: Android Settings → Apps → Default apps → **Digital assistant app** → Lena.

The app asks her through Assist with her agent, so it's the same Lena with the same feelings, memory and tools. She hears you and speaks with Home Assistant's speech-to-text and text-to-speech by default (Settings → Talking to Lena → How she looks and sounds lets you use the phone's own instead).

**Test:** use your phone's assistant gesture and ask her something out loud. Then ask her on your phone what she remembers about Alex: it's the same memory.

## What next

- [How her feelings work](personality/Moods.md), and how to change them.
- [Overview](Overview.md) of how all the pieces fit together.
