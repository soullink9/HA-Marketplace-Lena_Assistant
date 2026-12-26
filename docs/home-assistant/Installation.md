# Home Assistant installation

[← Back to Getting started](../Getting-Started.md)

The **Lena** integration is Lena: her character, her feelings, her shared memory and her tools, running on Home Assistant's own llama.cpp conversation agent and Assist. You install it, connect llama.cpp, and tick one box: it makes her conversation agent and her voice assistant (an Assist pipeline) itself, so there are no helpers, blueprints, scripts or templates to set up, no Modelfile to build, and nothing in YAML.

Menu names change between Home Assistant versions; if a path doesn't match, look for the closest equivalent.

## What you need

- **Needs:** Home Assistant 2026.12.2 or newer. Lena is built for the newest Home Assistant only: each release of hers may need the Home Assistant release that came out before it, so update Home Assistant first.
- A machine running [llama.cpp](https://github.com/ggml-org/llama.cpp)'s **llama-server** with her model, for example `gemma-4-12b-it-qat-q4_0.gguf`, and a context window of at least 32768 (`LLAMA_ARG_CTX_SIZE`; a GPU that fits a 12B model and that context, 16 GB of VRAM is comfortable). A bigger model with tool calling works too; nothing smaller. [The example](../../llama-cpp/docker-compose.example.yml) runs it in router mode.
- For voice: speech-to-text and text-to-speech connected to Home Assistant, for example Whisper and Piper through the Wyoming integration ([Piper](../voice/Piper.md)). Not needed if you only type to her.
- Home Assistant's analytics off: Settings → System → Analytics, every box unticked. Lena sends no telemetry and her house shouldn't either ([Privacy and Security](../app/Privacy-and-Security.md#no-telemetry)).
- To install by hand rather than from the Marketplace: a way to copy a folder into your Home Assistant config folder (the File editor or Studio Code Server add-on, a Samba share, or SSH).

## 1. Install the integration

**From the Marketplace** (Settings → Marketplace, which replaced HACS in Home Assistant 2026.11): select **Add from link** and enter this repository (the first time, it asks you to connect a GitHub account, which only reads public repositories):

```
https://github.com/soullink9/HA-Marketplace-Lena_Assistant
```

Then open **Lena**, select **Install**, and Home Assistant goes straight on to adding her (step 2), with no restart. Updates show up under Settings → Updates whenever a new version is released; installing one needs a restart, which Home Assistant offers in Repairs. It offers released versions only, never work in progress. If you had installed her with HACS before 2026.11, she moved to the Marketplace by herself.

**By hand:** copy `custom_components/lena` from this repository into your Home Assistant config folder (the one with `configuration.yaml`), so you have:

```
config/custom_components/lena/__init__.py
config/custom_components/lena/feelings.yaml
...
```

Then restart Home Assistant (Settings → System → Restart).

## 2. Connect llama.cpp

Settings → Devices & services → Add integration → **llama.cpp**, with your server's address (`http://<server>:8080/v1`) and its API key (`LLAMA_API_KEY`; the example requires one, since llama-server answers anyone who can reach it otherwise), then pick any model it offers. Home Assistant makes a conversation agent for that model; you can delete it once Lena's setup has made hers in the next step.

## 3. Add Lena

Settings → Devices & services → **Add integration** → **Lena**. There's only ever one Lena.

It takes two short steps. In the first, leave **Set up Lena's voice assistant** ticked and pick the model your server offers (and the server, if you have more than one; a model that isn't in the list can be typed, in router mode as its file name without `.gguf`: `gemma-4-12b-it-qat-q4_0`). Lena then makes, on that llama.cpp server:

- **A conversation agent called Lena**, with her settings: Home Assistant's **Device control** and **Lena** ticked under Control Home Assistant, in that order (Device control brings your devices and the tools to control them, Lena her character, context and own tools), a one-line Instructions that hands over to her character, and **Recommended settings** on (Home Assistant's own temperature, 0.7, and answer length for the agent). The context window is llama-server's, not the agent's.
- **A second agent called Lena writing**, with nothing ticked under Control Home Assistant and **Maximum tokens** 16384 (Recommended off; Home Assistant's own temperature, 0.7), so a model that thinks first has room to answer after it. It tidies her memory and writes her alerts, briefings, greetings and stories.
- **An Assist pipeline called Lena** that uses that agent, with your default pipeline's speech-to-text and text-to-speech, and **Prefer handling commands locally** off, so every answer is hers, in her voice.

It changes no other agent or pipeline. Doing it again later (Configure → **Her voice assistant**) puts her settings back, or moves her to another server or model. Without a llama.cpp server in Home Assistant this step isn't shown: add llama.cpp first, then use Configure → **Her voice assistant**. Before making anything, setup asks llama-server what context window it gives the model, and stops with an error if it's less than 32768: llama-server shrinks it on its own when the GPU can't fit what it was given, and her prompt would then be cut without any error (the first request loads the model, so it can take a minute).

The second step, **Who lives here**, asks for the people in the house, the bedrooms (the ones she recognizes by their name are filled in) and the phones to tell when something's wrong. Everything else has a good default.

It also creates a **Lena** device with:

| Entity | What it is |
|---|---|
| `select.lena_mood` | Her mood. The reason, if there is one, is in its `reason` attribute. |
| `select.lena_energy` | Her energy through the day. |
| `select.lena_moment` | A reaction to something that just happened, or **Nothing**. Also has a `reason`. |
| `todo.lena_memory` | Her memory, shared by everywhere she talks: your house, the app and your phone. |
| `todo.lena_ideas` | What she'd do around the house by herself, to read before you let her (**Thinking for herself** in Configure). |

You can change any of the three dropdowns by hand, use them in automations, or put them on a dashboard. Details: [the integration](Integration.md).

## 4. Tell her about your house

Settings → Devices & services → Lena → **Configure**:

- **Your home:** who lives here, bedrooms, the rooms you pass on the way out, her day, and your own weather station (an Ecowitt in the backyard: temperature, humidity, wind, rain), which she uses for what it's like outside right now, before any forecast. See [Your home](Integration.md#your-home).
- **Displays:** her wake word, her look, the screensaver and photos, and what she brings up by herself, once for every display in the home. See [The same on every display](Integration.md#the-same-on-every-display).
- **Worries and alerts:** the phones she tells (they need the Home Assistant companion app), and what worries her: problem sensors, a door left open, locks left unlocked or jammed, and covers such as a garage door left open, each after two minutes. She's worried until they clear, then relieved. With people working on the house coming and going, **Snooze** on a display's red banner (or the `lena.snooze_worries` action) puts a worry off for up to 8 hours. A lock that's fine unlocked while someone's home belongs under **Check these when everyone leaves** instead. See [Alerts](Integration.md#alerts).
- **Emergencies:** what she does with smoke, gas, carbon monoxide, a water leak or someone calling for help, on from the start as an extra beside your real alarms. She finds the sensors herself. Rehearse it once: [Emergencies](Integration.md#emergencies).
- **What she does on her own:** whether she takes over steady habits and tidies up after you, and what she must never touch. See [Taking over](Integration.md#taking-over).
- **Special days and shopping:** calendars with birthdays, anniversaries or holidays, which put her in a good mood, and the shops where your phone gets the shopping list. See [Around the house](Integration.md#around-the-house).
- **Privacy and memory:** who may use her, telling voices apart, your cameras, and her weekly memory tidy. See [Memory](Memory.md).
- **Her voice:** an expressive voice, if you have an engine for it. See [Her voice with feeling](../voice/Chatterbox.md).
- **Her voice assistant:** makes her agents and her pipeline again, on another model if you like.

A page shows only what fits it: cameras under cameras, locks and doors under what to check when everyone leaves. A setting with nothing to choose from (no water valve, one weather service) isn't there at all.

All optional; she still has a day of her own without them.

## 5. Choose what she can see

Settings → Voice assistants → **Expose**: expose only the devices you'd mention out loud. Under about a hundred entities is faster and more accurate, and give duplicates distinct names (four lights all called "Light Switch" cause wrong-device errors). Her own entities don't need exposing; her Lena API gives her everything she needs about herself.

## 6. Use her voice assistant

Settings → Voice assistants: the **Lena** assistant is there, using her agent. Make it the preferred one (its menu → **Set as preferred**) so the Assist button, the companion app and new voice satellites use her, and pick **Lena** on any voice satellite you already have. For quicker answers from a voice satellite, choose **Lena Talking** as that assistant's conversation agent ([Quick answers](Integration.md#quick-answers)); the Lena app does that by itself. Check its speech-to-text and text-to-speech: for voice, your Whisper and Piper (or Home Assistant Cloud's).

## 7. Try it

- "Who are you?"
- "Turn on the kitchen light."
- "Remember that Alex likes the office at seventy degrees." Then look at **Lena Memory** in the To-do lists panel, and ask "What do you remember about Alex?"
- Set **Lena Mood** to **Grumpy** and ask how her day is going. Then **Fond**, and ask again.
- "Thank you, Lena, that was perfect." **Lena Moment** may change to **Pleased**.

If something's wrong, see [Troubleshooting](Troubleshooting.md). Then put her on your phone: [the Lena app](../app/Installation.md).

## Updating

From the Marketplace, install the update under Settings → Updates, then restart. By hand, copy the new `custom_components/lena` folder over the old one and restart. Either way, your edits to `feelings.yaml` and `character.md` are overwritten, so keep a copy if you've changed them. Her character comes with each update, so there's nothing to rebuild on the model server.

## Removing

Settings → Devices & services → **Lena** → ⋮ → **Delete**. That removes her entities, her displays' devices and her place under Control Home Assistant. Her agent and her **Lena** voice assistant stay (they're llama.cpp's and Assist's): delete them under the llama.cpp integration and Settings → Voice assistants if you don't want them. Her saved feelings and memory stay in Home Assistant's `.storage` folder (`lena.memory`, `lena.feelings` and the other `lena.*` files), so adding her again later picks up where she left off; delete those files to forget everything. Then remove her from the Marketplace (or delete `custom_components/lena`) and restart.

## Moving from Ollama to llama.cpp (2026.12.6)

Up to 2026.12.5 her setup made her agent on Home Assistant's Ollama integration. From 2026.12.6 it makes it on llama.cpp:

1. Run llama-server with her model and a context of at least 32768, and add Home Assistant's **llama.cpp** integration (step 2).
2. Lena → Configure → **Her voice assistant**: pick the model (and the llama.cpp server, if there's more than one), Submit. Her **Lena** voice assistant switches to the new agent.
3. Delete her old agent under the Ollama integration (and Ollama, if nothing else uses it).

## Moving from Open WebUI and the Modelfile (before 0.7.0)

Before 0.7.0 her character was built into an Ollama model (`ollama create lena`), and she also ran in Open WebUI with a filter, a tool and a voice bridge. From 0.7.0 she's only in Home Assistant, and the app talks to her through Assist. To move:

1. Update the integration and the app.
2. Set up llama.cpp with her base model (see [Moving from Ollama to llama.cpp](#moving-from-ollama-to-llamacpp-2026126) and step 2), then Settings → Devices & services → Lena → Configure → **Her voice assistant**: pick the model, Submit.
3. Use the new **Lena** voice assistant (step 6). Your old agent with the `lena` model, and the old voice assistant, can go.
4. Delete what's left over: the `lena` model (`ollama rm lena`), Lena's filter, tool and model settings in Open WebUI (and Open WebUI itself, if nothing else uses it), and the voice bridge container. Her memory and feelings are in Home Assistant, so nothing is lost.
