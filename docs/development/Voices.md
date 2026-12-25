# Voices

[← Back to Development](Development.md)

How Lena tells people apart by their voice (Configure → Privacy and memory → **Recognize voices**, off by default), and how well. For what it does for a household, see [Who's talking](../home-assistant/Integration.md#whos-talking).

## The rules

- **It stays in the house.** The display works out the voiceprint, Home Assistant compares it. No sound is sent for it and none is kept.
- **Everyone decides for themselves.** Off until it's turned on, then only people who taught her their own voice. Turning it off deletes them all.
- **A voice is a hint, never a key.** It decides whose memories come first and whose reminder it is. It never decides what's allowed: a recording or a sibling can sound like someone.
- **Not sure is an answer.** A wrong name is worse than no name.
- **She's the same with everyone.** Her character never depends on who's talking; only with a child is she a little gentler.

## From sound to a name

1. **The sound** (`VoiceId.kt`). While she listens, a copy of the turn is kept in memory, up to 15 seconds, from her name on. What was heard while she herself was still speaking is left out.
2. **The speech** (`VoiceFeatures.speech`). Only the parts clearly louder than the room, up to 8 seconds, however quietly the voice comes in. Android asks a microphone for a level of only about 80 (of 32,767) from someone talking a meter away.
3. **What the model hears** (`VoiceFeatures.features`). 80 log-mel numbers every 10 ms, exactly as Kaldi computes them, since the model was trained on those. `tests/app/voice_check` compares them with Kaldi's own; `gen.py` there makes the reference again.
4. **The voiceprint** (`SpeakerModel.kt`). CAM++ from Alibaba's 3D-Speaker, run with LiteRT, turns two seconds into 192 numbers. Shorter speech is repeated to fill the two seconds; longer speech is taken in stretches and averaged. Your words don't wait long for it: after half a second the first stretch will do, and a display that has none a second later says that it couldn't tell (`VoiceId.Turn.inTime`).
5. **Whose it is** (`speaker.py`). The app sends the voiceprint just before the question, and it's compared with each person's voice. The closest person is the answer if they're close enough (`SURE`) and clearly closer than anyone else (`MARGIN`). When it's nearly that (`MAYBE`), she may say who she thinks it is, as a question; for everything else it's nobody.
6. **Who's asking** (`core.asker`). Her context, her reminders and anything else that needs a person ask there. On a phone it's the signed-in user; on a shared wall display it's whoever's voice that was, or nobody.

**A conversation adds up.** Turns within a minute and a half on one display whose voiceprints are alike (`SAME_TALKER`) are taken together, so she gets surer while someone keeps talking. Whoever was just talking stays the answer with less (`STILL`), and a turn too short to tell carries on with them.

**She gets to know a voice.** Reading six sentences aloud close by isn't how anyone talks to her from across the kitchen. So a turn that is very clearly someone's (`CLEARLY`, `CLEARLY_AHEAD`) adds to how they sound every day, about the last 20 of them, and that counts for half beside what they taught her. It's judged only by what they taught her, never by what was added, so one wrong turn can't lead to the next. It's kept and deleted with the rest, and teaching her again starts over.

## How well it works

Measured with `tools/voice_model.py measure` on [VOiCES](https://iqtlabs.github.io/voices/): recordings of people reading aloud in English, played in four furnished rooms and recorded by microphones close by and across the room, in quiet, with a TV on, and with people talking. 99 people, each teaching her close by in one room and asking in another, from another text. Households are any four of them, and a stranger is someone who isn't one of the four.

| Where, and how long they talk | Right as taught (probably) | Right once she has heard them for a while (probably) |
|---|---|---|
| Close by, quiet, 2 s | 86% (8%) | 90% (6%) |
| Close by, quiet, 4 s | 95% (3%) | 96% (3%) |
| Across the room, quiet, 2 s | 65% (19%) | 77% (13%) |
| Across the room, quiet, 4 s | 87% (7%) | 93% (4%) |
| Across the room, TV on, 2 s | 54% (16%) | 62% (16%) |
| Across the room, TV on, 4 s | 72% (10%) | 80% (11%) |
| Across the room, people talking, 2 s | 44% (17%) | 53% (17%) |
| Across the room, people talking, 4 s | 58% (10%) | 66% (12%) |

The wrong person is named in at most 0.3% of these. A stranger is taken for someone 0.4 to 1.7% of the time as taught, and up to 3.3% once she has heard everyone for a while; she'd ask another 4 to 12% of strangers whether they're someone she knows. With the voice turned down to a level of 80, nothing drops by more than 4 points.

In a conversation of such turns, from across the room in quiet or with the TV on, she was right on the first in 80%, and on the third in 88%.

**What was wrong before.** Up to v2026.12.24.2 this page had figures from rooms made up by a computer, and they were far too good: 95% across a room after three seconds. On these recordings, taught and asked the same way as in the table, that version was right from across a quiet room in 52% after two seconds and 76% after four, and with the TV on in 39% and 57%. The wrong person or a stranger was almost never named: its limits were too strict and its model weaker at a distance. It also dropped every sound under a level of 200, so with a quiet microphone and the device's own speech recognition it could never tell anyone.

**With feeling.** In [CREMA-D](https://github.com/CheyneyComputerScience/CREMA-D), 91 actors say the same sentences in different moods. Someone who taught her calmly was recognized clearly less often when angry or happy. With two of the six sentences said with feeling that rose from 87% to 93% close by, and from 68% to 78% across a (made-up) room, measured with `SURE` at 0.40. That's why the last two sentences ask for it.

**What this doesn't show.** These are adults reading aloud, through a loudspeaker, and nobody is related. Brothers and sisters, children (whose voices are more alike, and change), a cold or two people talking at once make it worse. It hasn't been measured on a real tablet in a home. **Settings → Who's talking** on a display says how close the last voice there was.

## Several people

Two people right after each other ("Tacos!" "No, pizza") are one turn, because she waits for about a second of quiet. Its voiceprint is a mix of theirs, and going by that she names only the first person in about a quarter of such turns, only the second in another quarter, and nobody in the rest: half the time, somebody's words would be given to somebody else.

So the display also sends a voiceprint of each second of speech, every half second (`SpeakerModel.stretches`). `speaker.several` cuts the turn in two at each moment between them, and takes the cut where those before it are most clearly one person and those after it another. Each side has to be at least `STRETCH_SURE` like someone she knows, and `STRETCH_MARGIN` more than like anyone else.

`tools/voice_model.py measure` makes 2,400 such turns from the same recordings: 0.8 to 3 seconds of each person, up to 0.4 seconds of the room between them, in households of four, taught in another room.

| Where | Both named, in the right order, as taught | Once she has heard them for a while |
|---|---|---|
| Close by, quiet | 87% | 88% |
| Close by, TV on | 79% | 83% |
| Across the room, quiet | 66% | 74% |
| Across the room, TV on | 49% | 60% |

In the others she mostly goes by the whole turn, as above. Two other names than the right ones come out in at most 0.8%, and one person talking for 1.5 to 6 seconds is taken for two in 0.3 to 0.7%. When the second one is a guest, she takes them for someone who lives there in 5 to 14%: that's the price of these limits. With `STRETCH_SURE` at 0.35 it's about half that, and both are named 8 in a hundred times less often. Naming each second by itself, without cutting, found both about 5 in a hundred times less often for as many mistakes, and parts of 1.5 or 2 seconds do too, because people answer in a few words. Only two people are told apart in one turn, not three.

The voiceprints of the seconds are worked out after the whole one, and nobody waits for them in a conversation with one person; with several, up to 0.3 seconds. When they aren't there in time, she goes by the whole.

She learns nothing from a turn with two people in it, and doesn't add it to the conversation's voice. While several people are talking, a turn isn't taken for whoever spoke last either (`STILL`, or one too short to tell). Someone there she's nearly sure of (`MAYBE`) is "Sam?" to her model, and nobody to anything else.

What her model is told and how it reads who said what is in `together.py`. **These limits belong to this voice model:** measure them again with a new one, and the same doubts apply as [above](#how-well-it-works).

## The limits

The limits in `speaker.py` come from that measurement, and `tools/voice_model.py` has the same numbers. With `SURE` at 0.40 she's right about two in a hundred times more often and takes strangers for someone almost twice as often; at 0.45 it's four in a hundred less, and half the strangers. Each sentence taught has to be at least `SAME_PERSON` like the others: in CREMA-D fewer than one in 200 sentences by the same person, said with feeling, was under it.

## Changing the model

Voiceprints from different models can't be compared, so each is kept with its model's name (`SpeakerModel.NAME`). A new model needs a new name; everyone then teaches her again. Until they do she isn't sure who they are, says why when asked, and Who's talking in the app asks for it. Measure it first and set the limits from that. `tools/voice_model.py make` writes the app's copy: it builds the network anew from the original's weights, because converting the original's file gives one that LiteRT in the app can't load, and makes the weights 8-bit, a quarter of the size and twice as fast.

Tried on the same recordings, each with limits that let 1% of strangers through: CAM++ (Chinese and English) was right in 77%, WeSpeaker's ResNet34 (used up to v2026.12.24.2) in 67%, WeSpeaker's CAM++ in 65%, and 3D-Speaker's ERes2Net (Chinese) in 41%. Two models together did no better than the best one. Its license goes in `assets/voices/licenses` and [Third-party notices](../../THIRD_PARTY_NOTICES.md).
