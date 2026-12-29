# Wake words

[← Back to Development](Development.md)

How often Lena wakes by mistake and how well she hears her name, for each wake word, and how **Hey Lena (new)** and **Lena (new)** were made. For what to choose, see [Wake word](../app/How-It-Works.md#wake-word).

## Why there are new ones

In December 2026 a home with a display in every room had Lena waking by mistake all day, most of all while someone was on calls, with both **Lena** and **Hey Lena**. Two things came out of measuring it:

- **The models are the cause.** On recorded calls they take ordinary words for her name that sound nothing like it, such as "greater capacity", "good evening" or "change the name". Typing, mouse clicks and other noises hardly ever wake her.
- **Starting to listen adds to it.** In the first three seconds after she starts listening again, for example after an answer, the old models' false starts were about twice as likely as later on (few of them, so roughly). The sound features have only just begun to settle to the room then. The new ones learned from that too, and had none in those seconds.

So **Hey Lena (new)** and **Lena (new)** are choices beside the old two until it's clear in real homes which are better. Then one of each goes.

## How well they work

Every sound went through the same steps as in the app: its front end, the average over the window, the second to settle, and the voice check. None of it was used in training.

False starts per hour with **Fewer false starts**, the default, and in brackets with **Balanced**:

| | Calls (28 h) | Meetings (9 h) | TV (44 h) | Reading aloud (11 h) | Noises (3 h) |
|---|---|---|---|---|---|
| Lena | 14.9 (21.7) | 0.6 (2.0) | 3.5 (5.9) | 7.7 (12.0) | 0 (0.4) |
| **Lena (new)** | **0.1** (1.0) | 0.1 (0.6) | 0.1 (0.4) | 0 (0) | 0 (0) |
| Hey Lena | 2.7 (4.7) | 0 (0) | 0.4 (0.7) | 1.6 (2.7) | 0.4 (0.4) |
| **Hey Lena (new)** | **0.3** (0.9) | 0.1 (0.3) | 0.1 (0.3) | 0 (0.2) | 0.4 (0.4) |

How often the name is heard, said once, with the same settings:

| | Real people, quiet | Real people, others murmuring | Computer voices, close by | Computer voices, across a noisy room |
|---|---|---|---|---|
| Lena | 67% (72%) | 53% (61%) | 91% (92%) | 46% (53%) |
| **Lena (new)** | 53% (61%) | 51% (59%) | 86% (89%) | 67% (72%) |
| Hey Lena | 29% (34%) | 14% (18%) | 98% (98%) | 52% (59%) |
| **Hey Lena (new)** | 61% (68%) | 53% (61%) | 98% (100%) | 77% (82%) |

So **Hey Lena (new)** is better at both. **Lena (new)** starts by mistake about a hundred times less often on calls, but in a quiet room it hears a real person less often than the old one: 53 times in 100 instead of 67. With **Balanced** it hears people about as well as the old one does with **Fewer false starts**, and still starts by mistake far less.

- **Calls** are company earnings calls with people from many countries ([Earnings-22](https://github.com/revdotcom/speech-datasets)), **meetings** are from a microphone on the table (AMI), **TV** is debates, news and talk shows (VoxConverse), and **reading aloud** is LibriSpeech.
- **The real people** are 58 who weren't in training, each heard three times. Their "Lena" was cut out of the middle of a sentence, some of them say "LAY-nuh", and for "Hey Lena" somebody else's "Hey" was put before it. That's much harder than someone calling her, so compare the rows and don't read them as how often she'd hear you.
- **The computer voices** are 11 voices of Kokoro that weren't in training, though other voices of Kokoro were. Across the room, the voice is only 5 to 15 dB above a meeting going on in the same room, with the room's echo.
- **"Hey" with another word.** "Hey" before 1,200 other words, most of them like her name, wakes **Hey Lena (new)** 3 times in 100, and the old one 4 times.
- **Not measured:** a real home, where it depends on how much talk she hears, and saying her name over her own voice ([Cutting in](Cutting-In.md)) with the new ones.

**The new ones know her name as "LEE-nuh".** With "LAY-nuh" from a computer voice close by, **Lena (new)** hears 56% instead of 86%, and **Hey Lena (new)** 86% instead of 98%. The old two take both about equally.

## How they were made

With [microWakeWord](https://github.com/kahrendt/microWakeWord)'s own network and training code, which Home Assistant's voice devices use too: four blocks of 160 filters, 99,000 weights, 156 KB each, one answer every 30 ms.

1. **The name, said by real people.** 66 of the 124 recordings of "Lena" in MLCommons' [Multilingual Spoken Words](https://huggingface.co/datasets/MLCommons/ml_spoken_words), a collection of single words cut from Mozilla's Common Voice. For "Hey Lena", somebody else's "Hey" from the same collection goes before it (1,400 of them), as nobody in it says both. The other 58 were kept for measuring. 234 more voices come from the end of "Elena", "Helena", "Selena" and the like.
2. **The name, said by computer voices**, 13,000 to 14,000 times for each: Piper's libritts_r voices, mixed with one another, eleven other Piper voices with some 1,000 speakers, and mixed Kokoro voices. A fifth of them go straight on with a request ("Hey Lena, turn on the lamp"), as people do. Only voices whose recordings are free to use.
3. **Words like it.** "Linda", "later", "arena", "hey Tina", "hey Siri" and so on, by computer voices and by real people, about 13,000 in all. The real ones are cut, and "Hey" is put before them, exactly as for the name, or a model learns to hear the cut instead of the name.
4. **Everything else**, 178 hours: talk from People's Speech, meetings, reading aloud, TV, single words and noises. A sixth of it is heard from a cold start, as when she starts listening again.
5. **A room around it.** Each name got the echo of a made-up room with a tablet on its wall, talk or noise behind it, a different loudness, and sometimes a dull or thin microphone.
6. **Five rounds.** After each one, the model listened to all 178 hours, and what it took for her name went into the next round.
7. **The cutoff** was chosen on 20 other hours of meetings, TV and talk, before the false starts above were counted. The models in the app are the average of the last two rounds.

**What didn't work: computer voices alone.** Models trained only on those heard new computer voices far better than the old ones do, and real people far worse: "Lena" was heard from 27 of 100 real people, against 67 of 100 with the old model. Measure any wake word on real people before trusting it.

What they learned from, with the licences, is in [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md). The ready-made sounds that microWakeWord offers for training weren't used: their licence doesn't allow commercial use.
