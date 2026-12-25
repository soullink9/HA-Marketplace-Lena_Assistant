# Tone of voice

[← Back to Development](Development.md)

How Lena notices that someone sounds tired, upset or happy (Configure → Privacy and memory → **Hear how someone sounds**, off by default), and how often she's right. For what it does for a household, see [How someone sounds](../home-assistant/Integration.md#how-someone-sounds). It builds on [Voices](Voices.md), and needs it on.

## The rules

- **A hint, never a fact.** She's wrong often enough that it only changes how she says something. It decides nothing in the house, and the words always count for more.
- **Against their own usual.** One person's cheerful is another's every day. So she compares someone with themselves, and makes nothing of a voice she isn't sure of.
- **She doesn't bring it up.** Nobody wants to hear "you sound tired" from the wall. She may ask whether everything's okay, if the words fit too, at most once in four hours. If someone asks what she hears, she says so, and that she can be wrong.
- **It goes nowhere.** What she made of a turn is forgotten after five minutes. It isn't stored, isn't in her memory, the log, the diagnostics or the context the app shows, and she isn't told of it when somebody else is talking.
- **It stays in the house.** No sound is sent for it.

## From sound to a hint

1. **The voiceprint** (`SpeakerModel.kt`) is there already, for who's talking. A voice model hears more than who it is: the same person's voiceprint moves in the same directions when they're angry or sad.
2. **How it was said** (`HowSaid.kt`): nine numbers from the same speech. How high the voice was and how much it moved, how much of it was voice and not breath, how clear, how many syllables a second, how much the loudness varied (twice, in two ways), and how sharp it sounded (twice). They're sent with the voiceprint. `tests/app/tone_check` compares them with the tool's.
3. **Their usual** (`tone.py`, `Usual`). Once she's sure who it is, the turn goes into the average of that person's 192 + 9 numbers. After six turns (`READY`) she starts to make something of the difference. The average keeps following them slowly, so a new tablet or a week-long cold becomes their usual.
4. **What the difference says** (`Weights`). A weighted sum for each way of saying something, made into a score for low, upset and happy against calm. The last three turns of a conversation are averaged first. Nothing is said below a limit, and when upset and happy are too close to tell apart, only that they're livelier.
5. **A whisper** needs no usual and no name (`whispered`): hardly any of it is voice, it's as strong between 1000 and 3000 Hz as below, and its syllables still stand out. The first of those isn't enough. In real rooms, one normal sentence in ten from across the room has as little clear voice.
6. **What she does with it.** One or two lines in her prompt (`Tone.lines`), written again when it changes in the middle of a conversation, and her soft voice if she has [her voice with feeling](../voice/Chatterbox.md): hushed after a whisper. When nothing stands out, or she can't tell, the lines say that outright: Gemma 4 12B otherwise claims to hear a long day in anyone's voice.

There's no new model in the app, and it's no slower: the nine numbers take a small part of the time of a voiceprint, beside it.

## How well it works

Measured with `tools/tone_model.py measure`, on people she didn't learn from. The calm ones are from real rooms (VOiCES, as in [Voices](Voices.md#how-well-it-works)), compared with their usual from another reading. Nobody shows a feeling in those, so the rest are actors, whose sound was given a made-up room's echo and noise, half close by and half from across a lively room. What she'd be told:

| What they did | After one turn | After three |
|---|---|---|
| **Talked calmly, close by** (100 people, quiet / TV on / people talking) | nothing 98% / 98% / 98% | nothing 98% / 98% / 98% |
| **Talked calmly, across the room** (the same) | nothing 97% / 96% / 97% | nothing 97% / 97% / 98% |
| **Sad** (91 actors) | low 36%, upset 5%, nothing 58% | low 57%, upset 5%, nothing 37% |
| **Angry** (the same) | upset 59%, livelier 8%, nothing 32% | upset 74%, livelier 10%, nothing 16% |
| **Afraid** (the same) | upset 38%, low 11%, livelier 8%, nothing 41% | upset 56%, low 10%, livelier 9%, nothing 23% |
| **Happy** (the same) | happy 32%, livelier 12%, upset 7%, nothing 48% | happy 49%, livelier 21%, upset 4%, nothing 27% |

On recordings of a quite different kind, none of them learned from, she notices less, and rarely wrongly:

| | After one turn | After three |
|---|---|---|
| **Sad** (10 people / 4 people) | low 18% / 48% | low 26% / 74% |
| **Angry** (10 people) | upset 15%, livelier 4% | upset 23%, livelier 13% |
| **Happy** (10 people / 4 people) | happy 26% / 2%, livelier 2% / 0% | happy 44% / 2%, livelier 4% / 0% |
| **Nothing special** (10 people / 4 people) | nothing 100% / 100% | nothing 100% / 100% |

**A whisper** (4 people) is heard as one 90% of the time close by and 82% across a room, and 1% of normal sentences in real rooms are taken for one.

So: most of the time she says nothing about it, about four calm turns in a hundred are taken for something, and she misses more than she catches, above all in a single short question. Because calm turns are by far the most, many of the hints she gets are wrong ones. That's why they stay hints.

**What this doesn't show.** The feelings are acted, by adults, in English. Real ones are milder and mixed. **Tired** isn't in any of these recordings: that she'd hear it as low is a guess, since tired and sad voices are both flatter, lower and slower. Laughing and crying aren't noticed as such. The actors' rooms are made up, and real ones are harder on a voice, so expect her to notice less than this at home. Nothing has been measured on a real tablet.

**She has to know who it is first.** Someone who's talking with feeling sounds less like the voice they taught her, so she's sure of them less often ([With feeling](Voices.md#how-well-it-works)), and a turn she can't put a name to says nothing about how it sounded. When she's only nearly sure, it isn't used either.

## The weights

`custom_components/lena/tone.json` is made by `tools/tone_model.py make`:

- **How feelings differ** is learned from [CREMA-D](https://github.com/CheyneyComputerScience/CREMA-D): 91 actors say twelve sentences angry, disgusted, afraid, happy, sad and neutral. Disgust counts as calm: nobody asks for the lights that way.
- **What means nothing** is learned from LibriSpeech, where people read calmly on different days, and VOiCES, where they're heard in four real rooms, near and far, with and without a TV or people talking. Without them, she'd take another place in the room for a mood more often.
- **The limits** let one calm turn in a hundred pass for each feeling, measured on the readers it wasn't learned from. One line per number of turns: the more turns, the less it takes.

**They only fit one voice model.** `tone.json` names it (`SpeakerModel.NAME`), and voiceprints from another one are ignored. After changing the voice model, or anything in `HowSaid.kt`, change the tool the same way and run it: `reference`, `make`, then `measure`. People's usual starts over with a new model.
