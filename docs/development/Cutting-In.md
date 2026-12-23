# Cutting in

[← Back to Development](Development.md)

How Lena hears you while she's speaking herself, and how well. For what it does for a household, see [Going back and forth](../app/How-It-Works.md#going-back-and-forth).

## The problem

A display's speaker sits right beside its microphone. There, Lena is 10 to 30 dB louder than someone across the room, and no wake word finds her name under that. In simulation "Lena" is heard about half the time when she's 10 dB quieter than you, 7% when you're equally loud, and never once she's 5 dB louder.

Android can take a device's own sound out of its microphone, but on many tablets only in a phone call, and an app can't tell whether it's working. So Lena does it herself.

## From the microphone to a cut-in

1. **What she's playing** (`VoicePlayer.kt`). Her voice is played sample by sample instead of handed to Android's media player, which doesn't tell what comes out of the speaker when. Every sample is also kept as 16 kHz sound (`Played`).
2. **How far apart the two are** (`Delay` in `OwnVoice.kt`). Android says roughly which sample is sounding. Laying what she played over what the microphone heard gives the exact distance, and it's looked at again every two seconds.
3. **Taking her out** (`EchoFilter`). A filter learns the way from the speaker to the microphone, a quarter of a second of the room included, and subtracts what it predicts. It weighs what it doesn't know yet against how much else there is in the microphone, so it doesn't learn your voice as hers. What a small speaker's distortion leaves over is then turned down pitch by pitch. What it learned is kept for her next answer, as long as the app runs.
4. **You cut in** (`CutInListener.kt`). Her name and "stop" are listened for all along, in what's left without her. Until she has heard her name, her volume stays as it is.
5. **You just talk** (`Interrupted` in `CutIn.kt`), with **By just talking** only. When there's clearly a voice in the microphone that isn't hers, she lowers hers to a quarter. Someone who goes on for about half a second after that has cut in. If nobody does, she's back at her usual volume after two seconds and leaves it there for at least five, longer each time.

With the phone's own voice, or a speaker elsewhere in the room, Lena doesn't know what's being played. Then Android's echo cancelling is used where the device has it, and `TalkedOver` decides.

## How well it works

Simulated, with the app's own wake word models and Kotlin code: 24 people saying "Lena" while she speaks, in made-up rooms, through a made-up tablet speaker without bass. She had spoken in that room once before. The second try comes two seconds after the first.

| How much louder she is | A speaker that hardly distorts: first try / by the second | One turned up until it distorts: first try / by the second |
|---|---|---|
| 15 dB | 87% / 91% | 29% / 62% |
| 20 dB | 75% / 79% | 4% / 29% |
| 28 dB | 20% / 33% | 0% / 0% |

Without any of this it's 0% everywhere in the table. These are for **Fewer false starts**, the default for how sure she must be; **Balanced** hears a few more. The very first answer after the app starts does a little worse when she's very loud, because the filter is still learning.

**By just talking**, with her 15 dB louder than 24 people: all of them cut in, about a second after they started. At 20 dB through a distorting speaker it's 19, and with other people talking in the room 13 (their talk alone also stopped her, in 5 of 8 stretches of 40 seconds). In 5 minutes of her speaking alone she didn't interrupt herself, but through a speaker that evens out loud and quiet sounds, as many small ones do, she did in half of those stretches. That's why her name is the default.

## Why she doesn't lower her voice for a sound

In 2026.12.23 she lowered her voice for any sound that wasn't clearly hers, whichever way of cutting in was chosen, so that her name would be easier to hear the second time. In a real kitchen there's always such a sound: what's left of her own voice, the TV, someone talking to somebody else. Each new one kept her down for another two seconds. Simulated with other people talking in the room, she was hard to hear for up to half of her answer, and up to an eighth of it with nobody there. It did help: through a distorting speaker, a second try was heard 50% of the time instead of 29%. That isn't worth an answer you can't hear.

Lowering it only for something a little like her name was tried too. It gained about five in a hundred second tries, and with a tablet in a frame her voice still dipped about once every minute or two.

**What this doesn't show.** It hasn't been measured on a real tablet in a real kitchen. How much a real speaker distorts matters most, and that isn't known. Turning a loud display down helps twice: she's less loud, and her speaker distorts less.

## Checking a change

`tests/app/echo_check` runs the same Kotlin on a made-up voice in a made-up room: how much of her is taken out, that a person talking over her is left alone, that a gap in the sound is noticed, and when she lowers her voice. A change to the filter also needs a try with real speech and the wake word models, because a filter that removes more of her can remove more of you too.
