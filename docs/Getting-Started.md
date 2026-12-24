# Getting started

[← Back to the README](../README.md)

This page takes you from nothing to Lena everywhere: as your Home Assistant voice, and in the Lena app on your phone. Do the parts in order; each one builds on the last, and each ends with a quick test. You can stop after any part.

| Part | You get | Time |
|---|---|---|
| [1. Her model](#1-her-model) | The model she runs on, in llama.cpp | 10 minutes |
| [2. Home Assistant](#2-home-assistant) | Lena herself: her voice in your house, her feelings and her shared memory | 30 minutes |
| [3. The Lena app](#3-the-lena-app) | Lena as your phone's assistant, and a wall display | 10 minutes |

Lena lives in Home Assistant: her character, feelings, memory and tools are all in the **Lena** integration, and she runs on Home Assistant's own llama.cpp agent and Assist. The app talks to her through Home Assistant too, so there's nothing else to run.

## 1. Her model

You need a machine running [llama.cpp](https://github.com/ggml-org/llama.cpp)'s **llama-server** with a GPU that fits Gemma 4 12B and a context of at least 32768 tokens (16 GB of VRAM is comfortable). A bigger model with tool calling works too; nothing smaller.

1. Download the model file, for example `gemma-4-12b-it-qat-q4_0.gguf`, into llama-server's models folder.
2. Run llama-server with a context of at least 32768 (`LLAMA_ARG_CTX_SIZE`) and an API key (`LLAMA_API_KEY`), so only Home Assistant can use it. The [example llama.cpp setup](../llama-cpp/docker-compose.example.yml) does, in router mode. See [Performance tuning](home-assistant/Performance-Tuning.md).

**Test:** `curl -H "Authorization: Bearer $LLAMA_API_KEY" http://<llama-server>:8080/v1/models` lists the model, and `/props?model=<name>` shows `n_ctx` of 32768 or more. Her character isn't in the model: Home Assistant sends it with every request (part 2).

## 2. Home Assistant

Full details: [Home Assistant installation](home-assistant/Installation.md). Everything is done in the Home Assistant UI:

1. **Install the integration** from Home Assistant's Marketplace (or copy `custom_components/lena` into your config folder and restart).
2. **Connect llama.cpp:** Settings → Devices & services → Add integration → **llama.cpp**, with your server's address (`http://<llama-server>:8080/v1`) and its API key.
3. **Add Lena:** Add integration → **Lena**. Leave **Set up Lena's voice assistant** ticked, pick your llama.cpp server and type the model's name (`gemma-4-12b-it-qat-q4_0`). She makes her own conversation agent and a voice assistant called Lena, with her settings.
4. **Configure** it (optional): the people she misses, your weather, special-days calendars and sensors that worry her.
5. **Make Lena your preferred voice assistant** (Settings → Voice assistants), with your speech-to-text and text-to-speech, for example Whisper and Piper ([Piper](voice/Piper.md)).

**Test:** in Assist, "Who are you?", "Remember that Alex likes the office at seventy degrees", then set **Lena Mood** by hand and ask the same thing again.

## 3. The Lena app

Full details: [App installation](app/Installation.md).

1. Install `lena-<version>.apk` from the [latest release](../../../releases/latest) (Android 11 or newer; on a TV, see [Lena on Android TV](app/Android-TV.md)).
2. Connect it to Home Assistant (Settings → Connections → Home Assistant): your Home Assistant's `https://` address and a long-lived access token (an admin's, or one of a user allowed under **Who may use Lena** in Lena's options). Or **Set up from your phone**: scan its QR code and **Sign in with Home Assistant** on your phone, and Lena makes her own token, the easy way on a TV or a wall tablet.
3. Make her your assistant: Android Settings → Apps → Default apps → **Digital assistant app** → Lena.

The app asks her through Assist with her agent, so it's the same Lena with the same feelings, memory and tools. She hears you and speaks with Home Assistant's speech-to-text and text-to-speech by default (**Hearing you** in Settings lets a phone use its own recognizer instead). What's the same on every display, such as her wake word and the screensaver, is set once in Home Assistant ([Displays](home-assistant/Integration.md#the-same-on-every-display)).

**Test:** use your phone's assistant gesture and ask her something out loud. Then ask her on your phone what she remembers about Alex: it's the same memory.

## What next

- [How her feelings work](personality/Moods.md), and how to change them.
- [Overview](Overview.md) of how all the pieces fit together.
