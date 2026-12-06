# Home Assistant installation

[← Back to Getting started](../Getting-Started.md)

The **Lena** integration is Lena: her character, her feelings, her shared memory and her tools, running on Home Assistant's own Ollama conversation agent and Assist. You install it, connect Ollama, and tick one box: it makes her conversation agent and her voice assistant (an Assist pipeline) itself, so there are no helpers, blueprints, scripts or templates to set up, no Modelfile to build, and nothing in YAML.

Menu names change between Home Assistant versions; if a path doesn't match, look for the closest equivalent.

## What you need

- **Needs:** Home Assistant 2026.12 or newer. Lena is built for the newest Home Assistant only: each release of hers may need the Home Assistant release that came out before it, so update Home Assistant first.
- A machine running [Ollama](https://ollama.com/) with her model pulled: `ollama pull gemma4:12b` (a GPU that fits a 12B model and a 32k context; 16 GB of VRAM is comfortable). A bigger model with tool calling works too; nothing smaller.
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

## 2. Connect Ollama

Settings → Devices & services → Add integration → **Ollama**, with your Ollama address (`http://<server>:11434`). Don't add a conversation agent to it yourself: Lena's setup makes hers in the next step.

## 3. Add Lena

Settings → Devices & services → **Add integration** → **Lena**. There's only ever one Lena.

Leave **Set up Lena's voice assistant** ticked, pick your Ollama server and type the model (`gemma4:12b`), then Submit. Lena then makes, on that Ollama server:

- **A conversation agent called Lena**, with her settings: Home Assistant's **Device control** and **Lena** ticked under Control Home Assistant, in that order (Device control brings your devices and the tools to control them, Lena her character, context and own tools), a one-line Instructions that hands over to her character, a 32768 context window, keep-alive -1 (her model stays loaded), thinking off, and no temperature or other sampling setting, so the model's own defaults apply.
- **An Assist pipeline called Lena** that uses that agent, with your default pipeline's speech-to-text and text-to-speech, and **Prefer handling commands locally** off, so every answer is hers, in her voice.

It changes no other agent or pipeline. Ticking the box again later (Configure → **Her voice assistant**) puts her settings back, or moves her to another server or model. Without an Ollama server in Home Assistant the box isn't shown: add Ollama first, then use Configure → **Her voice assistant**.

It also creates a **Lena** device with:

| Entity | What it is |
|---|---|
| `select.lena_mood` | Her mood. The reason, if there is one, is in its `reason` attribute. |
| `select.lena_energy` | Her energy through the day. |
| `select.lena_moment` | A reaction to something that just happened, or **Nothing**. Also has a `reason`. |
| `todo.lena_memory` | Her memory, shared by everywhere she talks: your house, the app and your phone. |

You can change any of the three dropdowns by hand, use them in automations, or put them on a dashboard. Details: [the integration](Integration.md).

## 4. Tell her about your house

Settings → Devices & services → Lena → **Configure**:

- **People she misses:** coming home after a while makes her delighted; an empty house makes her restless.
- **Weather:** a weather entity, such as your forecast. Rain, storms, snow and sunshine color her mood.
- **Your weather station:** your own weather sensors (an Ecowitt in the backyard: temperature, humidity, wind, rain). She uses them for what it's like outside right now, before any forecast, in conversations and her morning briefing.
- **Special days calendars:** birthdays, anniversaries or holidays. Anything on them today puts her in a good mood, and she knows why.
- **Things that worry her:** problem sensors like leaks, smoke or a door left open, locks left unlocked or jammed, and covers such as a garage door left open, each after two minutes. She's worried until they clear (off, locked, closed), then relieved. A lock that's fine unlocked while someone's home belongs under **Check these when everyone leaves** instead.
- **Her day:** when she wakes up and winds down.
- **Alerts:** the phones she tells when something worries her (they need the Home Assistant companion app), and your Lena agent, so she writes each alert herself. Tapping an alert opens the Lena app, listening. See [House alerts](../app/How-It-Works.md#house-alerts).
- **How quickly her feelings move:** the defaults are a good start. See [Her feelings](../personality/Moods.md).
- **Her memory:** how often she tidies it (every 7 days by default; 0 never) and with which AI Task. See [Memory](Memory.md).

All optional; she still has a day of her own without them.

## 5. Choose what she can see

Settings → Voice assistants → **Expose**: expose only the devices you'd mention out loud. Under about a hundred entities is faster and more accurate, and give duplicates distinct names (four lights all called "Light Switch" cause wrong-device errors). Her own entities don't need exposing; her Lena API gives her everything she needs about herself.

## 6. Use her voice assistant

Settings → Voice assistants: the **Lena** assistant is there, using her agent. Make it the preferred one (its menu → **Set as preferred**) so the Assist button, the companion app and new voice satellites use her, and pick **Lena** on any voice satellite you already have. Check its speech-to-text and text-to-speech: for voice, your Whisper and Piper (or Home Assistant Cloud's).

## 7. Try it

- "Who are you?"
- "Turn on the kitchen light."
- "Remember that Alex likes the office at seventy degrees." Then look at **Lena Memory** in the To-do lists panel, and ask "What do you remember about Alex?"
- Set **Lena Mood** to **Grumpy** and ask how her day is going. Then **Fond**, and ask again.
- "Thank you, Lena, that was perfect." **Lena Moment** may change to **Pleased**.

If something's wrong, see [Troubleshooting](Troubleshooting.md). Then put her on your phone: [the Lena app](../app/Installation.md).

## Updating

From the Marketplace, install the update under Settings → Updates, then restart. By hand, copy the new `custom_components/lena` folder over the old one and restart. Either way, your edits to `feelings.yaml` and `character.md` are overwritten, so keep a copy if you've changed them. Her character comes with each update, so there's nothing to rebuild in Ollama.

## Removing

Settings → Devices & services → **Lena** → ⋮ → **Delete**. That removes her entities, her displays' devices and her place under Control Home Assistant. Her agent and her **Lena** voice assistant stay (they're Ollama's and Assist's): delete them under the Ollama integration and Settings → Voice assistants if you don't want them. Her saved feelings and memory stay in Home Assistant's `.storage` folder (`lena.memory`, `lena.feelings` and the other `lena.*` files), so adding her again later picks up where she left off; delete those files to forget everything. Then remove her from the Marketplace (or delete `custom_components/lena`) and restart.

## Moving from Open WebUI and the Modelfile (before 0.7.0)

Before 0.7.0 her character was built into an Ollama model (`ollama create lena`), and she also ran in Open WebUI with a filter, a tool and a voice bridge. From 0.7.0 she's only in Home Assistant, and the app talks to her through Assist. To move:

1. Update the integration and the app.
2. Pull her base model on the Ollama server (`ollama pull gemma4:12b`), then Settings → Devices & services → Lena → Configure → **Her voice assistant**: tick **Set up Lena's voice assistant**, pick the server and the model, Submit.
3. Use the new **Lena** voice assistant (step 6). Your old agent with the `lena` model, and the old voice assistant, can go.
4. Delete what's left over: the `lena` model (`ollama rm lena`), Lena's filter, tool and model settings in Open WebUI (and Open WebUI itself, if nothing else uses it), and the voice bridge container. Her memory and feelings are in Home Assistant, so nothing is lost.
