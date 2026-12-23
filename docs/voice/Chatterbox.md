# Her voice with feeling (Chatterbox Turbo)

[← Back to README](../../README.md)

With this on, Lena sounds the way she feels: brighter when she's amused, slower when she's half asleep, hushed in a bedroom at night, with a laugh or a sigh now and then. Her words and her character stay the same; only how they sound changes.

It's optional and off until you choose an expressive text-to-speech engine. Without one, her voice is exactly what it was.

## What you need

- **A second voice server.** The example uses [wyoming-chatterbox-turbo](https://github.com/wilbowes/wyoming-chatterbox-turbo), which runs Resemble AI's Chatterbox Turbo at home (both MIT). It speaks **English only**, and everything it says carries Resemble's inaudible watermark. Resemble ended its own commercial service for Chatterbox in August 2026; the model stays available, without their support.
- **Your ordinary voice too**, such as [Piper](Piper.md). It takes over whenever the other one can't speak.

## On the processor or on the graphics card

| | On the processor (`0.3.0-cpu`) | On an NVIDIA card (`0.3.0`) |
| --- | --- | --- |
| Memory | None on the graphics card | About 2 GB by its maker's account; [another server](https://github.com/justinlime/Fatterbox) for the same model measured 3.5 GB |
| First sound of a 15-word sentence | 1.4 s on a six-core Intel i5-12500 (its maker's measurement) | Sooner, when the card isn't busy with her model |
| Download | 2.7 GB | 18 GB |

**Start on the processor.** It can't take anything from her model. Before moving it to the card, look at `nvidia-smi` right after talking to her: her model with a context of 262144 took 13.2 GB of a 16 GB card, which leaves about 3 GB, and that may be too little. When there isn't room, whichever starts last fails, and that can be her model. On the same card, the voice and the model also slow each other down while she's still writing.

Its maker hasn't tried the processor version on an AMD processor yet.

## Setting it up

1. Copy `voice/chatterbox/` from this repository to your server: [the example compose file](../../voice/chatterbox/docker-compose.example.yml) (as `docker-compose.yml`) with the `voices` folder beside it. Then `docker compose up -d`. The first start downloads the model and takes a few minutes.
2. Home Assistant → Settings → Devices & services → **Add integration** → **Wyoming Protocol**, with the server's address and port `10304`.
3. Lena → **Configure** → **Her voice with feeling** → **Voice with feeling**: choose it. **Everyday voice** is the one that takes over, such as Piper; empty means the first one.
4. **Lena's displays and phones** switch by themselves within ten minutes, where **Her voice** is Home Assistant's and no other voice than the everyday one was chosen. For **a Home Assistant Voice device**, open its assistant (Settings → Voice assistants) and choose **Lena Voice** as its text-to-speech.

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

## Another voice than hers

The recordings in `voices/` were made with Piper's `en_US-libritts_r-medium`, speaker 0 (length 1.1, noise 0.4), so Lena keeps sounding like that voice. The bright, sleepy and hushed ones are the same recording with its melody, speed and breath changed.

For another voice, put your own recordings in their place under the same names, or add yours to `voices.json` as `name`, `name-bright`, `name-soft`, `name-sleepy` and `name-night`. Lena uses the name that has the most of these. Each is one person speaking for 8 to 15 seconds in that mood; one that's missing sounds like the usual one. A real whisper comes out rough on this engine: soft, breathy speech works better. Only use a voice you have the right to use.

## No telemetry

The server's code sends nothing. The example turns off the usage statistics of the libraries it uses, Hugging Face's and OpenVINO's, and `HF_HUB_OFFLINE=1` keeps it from going online at all after the first start.
