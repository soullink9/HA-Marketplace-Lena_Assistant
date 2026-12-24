# Cutting in

[← Back to Development](Development.md)

How Lena hears you while she's speaking herself, and how well. For what it does for a household, see [Going back and forth](../app/How-It-Works.md#going-back-and-forth).

## The problem

A display's speaker sits right beside its microphone. There, Lena is 10 to 30 dB louder than someone across the room, and no wake word finds her name under that. In simulation "Lena" is heard about half the time when she's 10 dB quieter than you, 7% when you're equally loud, and never once she's 5 dB louder.

Android can take a device's own sound out of its microphone, but on many tablets only in a phone call, and an app can't tell whether it's working. So Lena does it herself.

## From the microphone to a cut-in

1. **What she's playing** (`VoicePlayer.kt`). Her voice is played sample by sample instead of handed to Android's media player, which doesn't tell what comes out of the speaker when. Every sample is also kept as 16 kHz sound (`Played`).
2. **How far apart the two are** (`Delay` in `OwnVoice.kt`). Android says roughly which sample is sounding. Laying what she played over what the microphone heard gives the exact distance, and it's looked at again every two seconds.
3. **Taking her out** (`EchoFilter`). A filter learns the way from the speaker to the microphone, a quarter of a second of the room included, and subtracts what it predicts. It weighs what it doesn't know yet against how much else there is in the microphone, so it doesn't learn your voice as hers. What a small speaker's distortion leaves over is then turned down pitch by pitch. What it learned is kept on the device (`KnownRoom.kt`), so it helps from her first answer on, also after a restart.
4. **You cut in** (`CutInListener.kt`). Her name and "stop" are listened for all along, in what's left without her. Until she has heard her name, her volume stays as it is.
5. **You just talk** (`Interrupted` in `CutIn.kt`), with **By just talking** only. When there's clearly a voice in the microphone that isn't hers, she lowers hers to a quarter. Someone who goes on for about half a second after that has cut in. If nobody does, she's back at her usual volume after two seconds and leaves it there for at least five, longer each time.

With the phone's own voice, Lena doesn't know what's being played. Then Android's echo cancelling is used where the device has it, and `TalkedOver` decides.

## On a speaker elsewhere

When a Home Assistant speaker says it (`HaSpeakerMouth` in `Voice.kt`), the display knows what is played but not when.

1. **The same sound.** Home Assistant makes her answer once (`/api/tts_get_url`). The speaker plays that, and the display fetches it too.
2. **Where it is.** The speaker may start up to ten seconds after it's asked: it fetches the sound, and may chime first. So she's looked for all through that time, a second of it with every piece of microphone sound, and only believed where she speaks for at least half of that second (`OwnVoice.remove` with `behind`). From then on it works as above, with a filter for each speaker, kept as long as the app runs.
3. **When she's done.** Once she's been found, the display knows to the moment when the last of it has sounded, so it listens for your answer right after. Before that, and without a microphone, what Home Assistant says about the speaker has to do.
4. **Stopping her.** The speaker is told to stop, which takes as long as it takes. When what she should sound like is no longer in the microphone (`EchoFilter.there`), the microphone is left as it is, so your question isn't spoiled by taking out a voice that isn't there.

**Music Assistant** holds a speaker for as long as an announcement lasts. A stop waits its turn, and would then stop the music that has just come back. What it plays the ordinary way stops at once. So she's ordinary sound there while the speaker is silent, and an announcement only while music is playing or paused, or when other speakers play together with it. Such an announcement can't be stopped, so the speaker is muted until it's over (`SpeakerNow`). This was read in the source of its stable version in December 2026, not tried on a speaker.

Simulated with 24 people, her voice from across the room at the display's microphone, first try / by the second, four seconds later:

| How much louder she is there | As the microphone hears it | With her taken out |
|---|---|---|
| 3 dB | 0 / 0 | 20 / 24 |
| 8 dB | 0 / 0 | 10 / 24 |
| 12 dB | 0 / 0 | 5 / 24 |

The first try came when she'd been speaking for two and a half seconds, on a speaker the display hardly knew yet. She was found about a second after she started, a second and a half at most. Distance alone isn't enough, then, but it does make her quieter than the display's own speaker would. A speaker whose clock runs a little differently (60 millionths) costs some of it: 7 / 19 at 8 dB.

## How well it works

Simulated, with the app's own wake word models and Kotlin code: 24 people saying "Lena" while she speaks, in made-up rooms, through a made-up tablet speaker without bass. She had spoken in that room once before. The second try comes two seconds after the first.

| How much louder she is | A speaker that hardly distorts: first try / by the second | One turned up until it distorts: first try / by the second |
|---|---|---|
| 15 dB | 91% / 95% | 50% / 70% |
| 20 dB | 83% / 83% | 16% / 45% |
| 28 dB | 29% / 50% | 4% / 8% |

Without any of this it's 0% everywhere in the table. These are for **Fewer false starts**, the default for how sure she must be; **Balanced** hears a few more. Her very first answer on a new device does worse when she's very loud, because the filter is still learning.

How firmly what's left of her is turned down (`Way.firmness` and `Way.least`) was chosen on the same scenes. It was gentler in 2026.12.23, and the table then said 87%, 75% and 20% for the first try on the left, and 29%, 4% and 0% on the right. Twice as firm again gained nothing on average.

**By just talking**, with her 15 dB louder than 24 people: all of them cut in, about a second after they started. At 20 dB through a distorting speaker it's 19, and with other people talking in the room 13 (their talk alone also stopped her, in 5 of 8 stretches of 40 seconds). In 5 minutes of her speaking alone she didn't interrupt herself, but through a speaker that evens out loud and quiet sounds, as many small ones do, she did in half of those stretches. With the tablet in a frame that sends her voice back, she interrupted herself in half of them too. That's why her name is the default.

## Why she doesn't lower her voice for a sound

In 2026.12.23 she lowered her voice for any sound that wasn't clearly hers, whichever way of cutting in was chosen, so that her name would be easier to hear the second time. In a real kitchen there's always such a sound: what's left of her own voice, the TV, someone talking to somebody else. Each new one kept her down for another two seconds. Simulated with other people talking in the room, she was hard to hear for up to half of her answer, and up to an eighth of it with nobody there. It did help: through a distorting speaker, a second try was heard 50% of the time instead of 29%. That isn't worth an answer you can't hear.

Lowering it only for something a little like her name was tried too. It gained about five in a hundred second tries, and with a tablet in a frame her voice still dipped about once every minute or two.

**What this doesn't show.** It hasn't been measured on a real tablet in a real kitchen. How much a real speaker distorts matters most, and that isn't known. Turning a loud display down helps twice: she's less loud, and her speaker distorts less.

## Tuning her to a room

How loud she is in her own microphone, what a frame or a wall sends back and how much the speaker distorts can't be looked up, so **Tune her to this room** (`RoomActivity.kt`) tries it out:

1. Someone says her name three times while it's quiet, and the app keeps that sound.
2. She says two sentences at each of up to four volumes: the one she has, one step louder and two quieter. The app keeps what the microphone hears and what was playing when. There's no test sound, because her own voice is what has to be taken out.
3. A microphone simply adds sounds together. So the names are laid over her sentences afterwards, at different places, which gives what it would have heard if they had been said at once (`RoomTuning.kt`). Every way of listening then looks for them, with the same code and the same wake word model that listen for real: two settings of the filter (`RoomTuning.WAYS`), each with the wake word as it's set and a step easier.

What comes of it (`KnownRoom.kt`):

- **What the filter learned** is what she goes on with.
- **Another setting or an easier wake word** is used only where it finds the name clearly more often (8 more in 100), or where she would set off her own name the usual way. The easier wake word also needs her own voice to stay below half of its limit, so she can't stop herself. It counts only while she's speaking, and only as long as the wake word and **How sure she must be** stay the same.
- **Her volume** changes only when someone taps **Use 40%**. The screen says how often she'd catch her name at each volume, and offers the loudest one at which it's 8 times in 10.

In 11 of 14 simulated rooms the usual way of listening was as good as any; in the other three another one found about 10 more names in 100. What differed a lot from room to room was the volume from which she no longer hears her name. So that's mainly what the screen is for.

**When it comes out badly** (less than 8 times in 10 at the volume she has), the screen says what most likely gets in the way, with the numbers behind it, and the same numbers go into the app's log (`RoomReport.kt`). For each volume:

| Number | What it tells |
|---|---|
| dB louder than you | Her voice next to yours in the microphone, the louder half of each |
| dB taken out | How much of her the filter removes, once it knows the room. A plain speaker gives 25 to 30 in simulation; much less means the speaker or the tablet's own sound processing changes her voice in ways that can't be predicted |
| peak, and how much is flat | The loudest the microphone got. More than 0.5% of the samples right at that level means the sound is cut off there |
| ms lost | Microphone sound that never arrived, from when each piece came in |
| place found, moved | How often it could tell how far apart the speaker and the microphone are. That distance never moves unless sound gets lost |
| off | How wrong Android was about it |

She also says two sentences with the device's own echo removal, once as usual and once the way a call does, and the report says how loud she still is with each. Nothing is chosen by that: it only shows whether it would be better on this device.

What this leaves out: someone talking over her speaks up a little, which helps, and stands somewhere else tomorrow. About ten names for each volume are also few, so the times in 10 are a rough figure.

## Checking a change

`tests/app/echo_check` runs the same Kotlin on a made-up voice in a made-up room: how much of her is taken out, that a person talking over her is left alone, that a gap in the sound is noticed, when she lowers her voice, and that she's found and taken out when a speaker elsewhere starts late and stops early. `tests/app/room_check` tunes her to made-up rooms with a pretend wake word: that a quieter volume comes out better when the speaker distorts, that an easier wake word is chosen only when it's safe, and that what she learned can be kept. It also spoils the sound on purpose, by overloading it, losing bits of it or distorting it, and checks that the report names the right reason. A change to the filter also needs a try with real speech and the wake word models, because a filter that removes more of her can remove more of you too.
