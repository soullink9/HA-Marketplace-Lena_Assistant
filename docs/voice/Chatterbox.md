# Her voice with feeling

[← Back to README](../../README.md)

With this on, Lena sounds the way she feels: brighter when she's amused, slower when she's half asleep, hushed in a bedroom at night, with a laugh or a sigh now and then. Her words and her character stay the same; only how they sound changes.

It's optional and off until you set it up. Without it, her voice is exactly what it was.

## What you need

- **An NVIDIA graphics card with about 3 GB free while her model is loaded**, and the [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html), so Docker can use the card. The voice takes about 2 GB of it.
- **About 16 GB of disk.** The image is a 4.5 GB download, and the voice model another 3 GB at the first start.
- **Your ordinary voice too**, such as [Piper](Piper.md). It takes over whenever this one can't speak.

It speaks English only.

## Setting it up

1. Copy [`voice/chatterbox/docker-compose.example.yml`](../../voice/chatterbox/docker-compose.example.yml) to a folder of its own on the machine with the card, as `docker-compose.yml`, and in that folder run:

   ```bash
   docker compose up -d
   docker compose logs -f
   ```

   Nothing is built: Lena's releases publish the image. If your own Gitea publishes it too ([Releasing](../../CONTRIBUTING.md#releasing)), you can pull it from there: change `image:` to `<your Gitea's address>/<owner>/lena-voice:latest`, without the `https://`, and run `docker login <your Gitea's address>` first if Gitea asks for a sign-in. The first start downloads the model, and then the log says `Ready on port 10304`.
2. Home Assistant → Settings → Devices & services → **Add integration** → **Wyoming Protocol**: that machine's address, port `10304`. The port has no password, so keep it inside your network.
3. Lena → **Configure** → **Her voice** → **Voice with feeling**: `chatterbox`. **Everyday voice** is the one that takes over, such as Piper. It's only asked when you have several; empty means the one your **Lena** assistant uses.
4. **Lena's displays and phones** switch by themselves within ten minutes, when the voice of your **Lena** assistant (Settings → Voice assistants) is the everyday one. For **a Home Assistant Voice device**, open its assistant (Settings → Voice assistants) and choose **Lena Voice** as its text-to-speech.

**To update it**, when a release's **What to update** says so: `docker compose pull && docker compose up -d`. Only what changed is downloaded.

**To take it away:** clear **Voice with feeling**, delete the Wyoming entry with port 10304, and run `docker compose down --volumes --rmi all` in its folder. Assistants you set to Lena Voice by hand need their old voice chosen again.

If you once installed `wyoming-chatterbox-turbo`, which an earlier version of this page pointed to, stop it, remove its image and delete its Wyoming entry. It was a small, little-used server that had never been run with Lena, and this replaces it.

Another expressive text-to-speech engine in Home Assistant works as well, if its voices have the names below. Before you install one, look at who makes it, how many people use it and whether it's kept up to date: it runs in your house, and it's given everything Lena says.

## Sharing the card with her model

**It always gives way to her model.** It starts only when there's room for it with 700 MB left over (`KEEP_FREE_MB`), never takes more than its limit, and when less than 300 MB is free on the card it stops within about 5 seconds and hands everything back. Then it waits for room again, and Lena speaks with her everyday voice.

What it can't do is step aside in advance. If her model needs more of the card than was free when it loads again, that load can fail once: `docker compose stop`, load her model, and `docker compose start`.

On an RTX 4070 Ti Super (16 GB) with a 12B model loaded, it took about 1.9 GB, and the first sound of a short answer came after 0.3 seconds, of a 15-word sentence after 0.9. That was while her model was idle. To measure yours:

```bash
docker compose stop
docker compose run --rm voice --measure
docker compose start
```

If there isn't enough room, set `MODEL=nano` in the compose file, a smaller model that needs about half a gigabyte less. Without a graphics card (`DEVICE=cpu`, and the `deploy:` part removed) it runs too, but too slowly for her: on four processor cores a 15-word sentence took about 4 seconds with the small model and 12 with the usual one, and she waits 5 at most.

## How she sounds

| Voice | When |
| --- | --- |
| `lena` | Usually |
| `lena-bright` | Something just amused, delighted or flattered her, or she's cheerful or playful |
| `lena-sleepy` | She's groggy or drained: early in the morning, late in the evening |
| `lena-soft` | Something worries or touches her, someone at home is having a bad day, or she's wistful, uneasy or fond. There's no recording for it, so she uses her usual voice |
| `lena-night` | In a bedroom at night (Configure → Your home → **Bedrooms**): low and hushed |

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

Chatterbox copies a voice from a short clip. Lena's clips are in `voice/chatterbox/voices/` and in the image. They were made with Piper's `en_US-libritts_r-medium`, speaker 0 (length 1.1, noise 0.4), so Lena keeps sounding like that voice. The bright, sleepy and hushed ones are the same recording with its melody, speed and breath changed.

For another voice, put your own recordings (`.flac` or `.wav`) in a folder, uncomment the `./voices:/voices:ro` line in the compose file, and start it again. They go by the names `name`, `name-bright`, `name-soft`, `name-sleepy` and `name-night`. Lena uses the name that has the most of these. Each is one person speaking for 8 to 15 seconds in that mood; one that's missing sounds like the usual one. A real whisper came out rough when we tried it: soft, breathy speech works better. Only use a voice you have the right to use.

## What's in it, and what it sends

The server is Lena's own: [`voice/chatterbox/server.py`](../../voice/chatterbox/server.py), short enough to read, around [Resemble AI's Chatterbox](https://github.com/resemble-ai/chatterbox) (MIT, widely used; Resemble stopped updating it in August 2026). Lena's release workflow builds the image from that folder. Everything in it is pinned: Python's official image by digest, the packages from PyPI by version and hash, and Chatterbox and its model, from Resemble's own pages, at one exact version.

It sends nothing. Hugging Face's usage statistics are switched off, and it goes online only to look for its model there. Uncomment `HF_HUB_OFFLINE=1` in the compose file after the first start and it never goes online again. What's said isn't kept or logged. Everything it says carries Resemble's inaudible watermark, which marks it as made by a computer.
