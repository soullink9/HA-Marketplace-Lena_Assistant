# Her voice with feeling

[← Back to README](../../README.md)

With this on, Lena sounds the way she feels: brighter when she's amused, slower when she's half asleep, hushed in a bedroom at night, with a laugh or a sigh now and then. Her words and her character stay the same; only how they sound changes.

It's optional and off until you choose an expressive text-to-speech engine. Without one, her voice is exactly what it was.

## What you need

- **A text-to-speech engine in Home Assistant that can sound more than one way.** Lena doesn't come with one, and **there's none we recommend yet**. This page used to point to a small, little-used server that had never been run with Lena. That was a mistake, and it's gone. If you installed it from here (`wyoming-chatterbox-turbo`), stop it, remove its image, and delete it under Settings → Devices & services → Wyoming Protocol.
- **Your ordinary voice too**, such as [Piper](Piper.md). It takes over whenever the other one can't speak.

Before you install any voice server, look at who makes it, how many people use it and whether it's kept up to date: it runs in your house, and it's given everything Lena says.

## Setting it up

1. Lena → **Configure** → **Her voice with feeling** → **Voice with feeling**: choose the engine. **Everyday voice** is the one that takes over, such as Piper; empty means the first one.
2. **Lena's displays and phones** switch by themselves within ten minutes, where **Her voice** is Home Assistant's and no other voice than the everyday one was chosen. For **a Home Assistant Voice device**, open its assistant (Settings → Voice assistants) and choose **Lena Voice** as its text-to-speech.

To turn it off, clear **Voice with feeling**. Assistants you set to Lena Voice by hand need their old voice chosen again.

## How she sounds

| Voice | When |
| --- | --- |
| `lena` | Usually |
| `lena-bright` | Something just amused, delighted or flattered her, or she's cheerful or playful |
| `lena-sleepy` | She's groggy or drained: early in the morning, late in the evening |
| `lena-soft` | Something worries or touches her, someone at home is having a bad day, or she's wistful, uneasy or fond. There's no recording for it here, so she uses her usual voice |
| `lena-night` | In a bedroom at night (Configure → Rooms and household): low and hushed |

What just happened counts first, then how awake she is, then her mood; a bedroom at night comes before everything. The volume isn't part of it: the app already lowers that at night.

**Laughs and sighs** are hers to write, at most one in an answer and usually none. She's only asked for them when you talk to her out loud where this voice answers (through **Lena Talking**, see [Quick answers](../home-assistant/Integration.md#quick-answers)), and never in a bedroom at night. They're taken out of what's shown and of what any other voice says.

## When it doesn't work

She's never left without a voice. When the server is off, runs out of memory, or hasn't made a sound 5 seconds after there was a sentence to say, the everyday voice says the whole thing, and the other isn't asked again for a minute. The second time in a row, Home Assistant's log says so and why, and once more when it's back. A language the server doesn't speak also goes to the everyday voice.

An automation can have something said plainly, without waiting for any of this, with the option `feeling: plain`:

```yaml
action: tts.speak
target:
  entity_id: tts.lena_voice
data:
  media_player_entity_id: media_player.kitchen
  message: The smoke alarm in the kitchen is going off.
  options:
    feeling: plain   # or usual, bright, soft, sleepy, night
```

## Her voice's recordings

The recordings in `voice/chatterbox/voices/` are for an engine that copies a voice from a short clip. They were made with Piper's `en_US-libritts_r-medium`, speaker 0 (length 1.1, noise 0.4), so Lena keeps sounding like that voice. The bright, sleepy and hushed ones are the same recording with its melody, speed and breath changed.

For another voice, use your own recordings under the names `name`, `name-bright`, `name-soft`, `name-sleepy` and `name-night`. Lena uses the name that has the most of these. Each is one person speaking for 8 to 15 seconds in that mood; one that's missing sounds like the usual one. A real whisper came out rough when we tried it: soft, breathy speech works better. Only use a voice you have the right to use.
