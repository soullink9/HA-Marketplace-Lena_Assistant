# Overview

[← Back to the README](../README.md)

Lena is one character, reached by voice through Home Assistant and through the Lena app on your phone, a wall tablet or a TV. All of it runs on your own hardware.

## How the pieces fit together

```
 Lena app (phone, tablet, TV)                     voice satellites, Assist in Home Assistant
        │ HTTPS: Assist with her agent,                     │
        │ speech-to-text, text-to-speech                    │
        ▼                                                   ▼
   Home Assistant ── Assist pipeline "Lena" ──► llama.cpp agent "Lena" ──► llama-server (Gemma 4 12B)
        │                   │                         │
        │            Whisper + Piper           Lena API: her character, how she feels,
        │            (Wyoming)                 who's home, her memory, Assist's tools + hers
        │                                             │
        └──────────── Lena integration: feelings, memory list, displays, briefings
```

- **llama.cpp**'s llama-server runs the model (Gemma 4 12B). Nothing of hers is built into it: no Modelfile.
- **Home Assistant** is where she lives. The **Lena integration** keeps her **character** (`custom_components/lena/character.md`), her **feelings** (mood, energy and moment) and her **memory** (a to-do list), and gives her her tools. Its setup makes her **conversation agent** on Home Assistant's own llama.cpp integration and an **Assist pipeline** called Lena. Her agent ticks Home Assistant's own **Device control** (Assist) and **Lena** side by side: with every request, Assist sends its instructions for your devices, then her Lena API sends her character, the time, who's home, how she feels and what she remembers, and a short reminder last; Home Assistant runs the tools she calls and speaks the reply with your text-to-speech.
- **The Lena app** makes her your phone's assistant: a voice sheet, the wake word, a widget, a Quick Settings tile, Share to Lena, scheduled prompts, and on a tablet or TV an always-on Home Assistant dashboard. It asks her through Assist with her agent, and hears and speaks with Home Assistant's speech-to-text and text-to-speech (or the phone's own), so she's the same Lena with the same memory everywhere.

## Who decides what

| Part | Decides |
|---|---|
| `custom_components/lena/character.md` | Who she is: character, voice, values, honesty, how she runs the house and acts on feelings |
| The rest of the Lena integration (`feelings.yaml` for how each feeling sounds) | How she feels right now, and why; the time, who's home and what she remembers; her tools |
| Home Assistant's llama.cpp agent (made by her setup) | Which model |
| llama-server | The model's context window (`LLAMA_ARG_CTX_SIZE`) |
| Home Assistant's Assist | Which devices she can see and control (Settings → Voice assistants → Expose) |

More: [Her personality](personality/Personality.md) and [Her feelings](personality/Moods.md).

## One memory

Her memory is one Home Assistant to-do list, **Lena Memory** (`todo.lena_memory`), shared everywhere: the integration adds it to every request, and her tools save, correct and forget. The app's **Her memory** screen shows and edits the same list. See [Memory](home-assistant/Memory.md).

## One context size

llama-server sets the context window, not her agent: give it at least 32768 (`LLAMA_ARG_CTX_SIZE`; more is fine). Her character, your devices and her context come to about 8,000 tokens before anyone says a word. The [example llama.cpp setup](../llama-cpp/docker-compose.example.yml) sets it. See [Performance tuning](home-assistant/Performance-Tuning.md).
