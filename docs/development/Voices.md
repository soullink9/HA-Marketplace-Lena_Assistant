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
2. **The speech** (`VoiceFeatures.speech`). Only the parts clearly louder than the room, up to 8 seconds.
3. **What the model hears** (`VoiceFeatures.features`). 80 log-mel numbers every 10 ms, exactly as Kaldi computes them, since the model was trained on those. `tests/app/voice_check` compares them with Kaldi's own; `gen.py` there makes the reference again.
4. **The voiceprint** (`SpeakerModel.kt`). WeSpeaker's ResNet34, run with LiteRT, turns three seconds into 256 numbers. Shorter speech is repeated to fill the three seconds; longer speech is taken in stretches and averaged. Your words don't wait long for it: after half a second the first stretch will do, and a display that has none a second later says that it couldn't tell (`VoiceId.Turn.inTime`).
5. **Whose it is** (`speaker.py`). The app sends the voiceprint just before the question, and it's compared with the middle of each person's six. The closest person is the answer if they're close enough (`SURE`) and clearly closer than anyone else (`MARGIN`).
6. **Who's asking** (`core.asker`). Her context, her reminders and anything else that needs a person ask there. On a phone it's the signed-in user; on a shared wall display it's whoever's voice that was, or nobody.

In a conversation, a turn too short to tell carries on with whoever was just talking on that display, for a minute and a half.

## How well it works

Measured with `tools/voice_model.py measure`: 73 people reading aloud (LibriSpeech's test sets), each teaching her with six sentences of four seconds, then asking from other recordings. The sound is given a room's echo, noise and a tablet's narrower microphone first: a quiet room close by, or across a lively room. Households are any four of the 73, and a stranger is someone who isn't one of the four.

| How long they talk | Close by: right / not sure | Across a lively room: right / not sure | The wrong person | A stranger taken for someone |
|---|---|---|---|---|
| 0.8 s ("lights off") | 61% / 39% | 40% / 60% | under 0.1% | 0.2% |
| 1.2 s | 85% / 15% | 65% / 35% | under 0.1% | 0.2% |
| 2 s | 95% / 5% | 86% / 14% | under 0.1% | 0.4% |
| 3 s | 98% / 2% | 95% / 5% | under 0.1% | 0.8% |
| 5 s | 99.7% / 0.3% | 99% / 1% | under 0.1% | 0.8% |

With the four most alike voices of all 73 in one house, the wrong person is still named less than 0.2% of the time, and a stranger who sounds like one of them is taken for them up to 5% of the time.

**What this doesn't show.** Real homes are harder: these are adults reading clearly in English, the room is simulated, and nobody is related. Brothers and sisters, children (whose voices are more alike, and change), a cold, two people talking at once or a TV behind them all make it worse. It hasn't been measured on a real tablet in a real room.

## The limits

`SURE`, `MARGIN`, `STILL`, `TOO_SHORT_SECONDS` and `SAME_PERSON` in `speaker.py` come from that measurement, and `tools/voice_model.py` has the same numbers. Lower `SURE` to 0.40 and she knows a few more short questions but takes strangers for someone about three times as often; raise it to 0.55 and she almost never does, but is unsure about four in ten two-second questions from across a room.

## Changing the model

Voiceprints from different models can't be compared, so each is kept with its model's name (`SpeakerModel.NAME`). A new model needs a new name; everyone then teaches her again, and until they do she's not sure who they are. Measure it first and set the limits from that. `tools/voice_model.py make` writes the app's copy with 8-bit weights: a quarter of the size and several times faster, with the same results. Its license goes in `assets/voices/licenses` and [Third-party notices](../../THIRD_PARTY_NOTICES.md).
