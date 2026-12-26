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

1. **The same sound.** Home Assistant makes her answer once, at one address. The speaker plays that, and the display fetches it too. Where the speaker can play her like ordinary sound, that address already exists after her first sentence, and the rest is added to it while she writes on (`POST /api/lena/say`, `saying.py` in the integration): one WAV that's still growing, with silence where the next sentence isn't ready. An announcement is only made from a whole answer (`/api/tts_get_url`), so there it waits for that. Asking for the clips one after the other instead left gaps of 1.2 to 2.3 seconds in Music Assistant.
2. **Where it is.** The speaker may start up to ten seconds after it's asked: it fetches the sound, and may chime first. So she's looked for all through that time, a second of it with every piece of microphone sound, and only believed where she speaks for at least half of that second (`OwnVoice.remove` with `behind`). From then on it works as above, with a filter for each speaker, kept like the display's own.
3. **When she's done.** Once she's been found, the display knows to the moment when the last of it has sounded, so it listens for your answer right after. Before that, and without a microphone, what Home Assistant says about the speaker has to do.
4. **Stopping her.** The speaker is told to stop, which takes as long as it takes. When what she should sound like is no longer in the microphone (`EchoFilter.there`), the microphone is left as it is, so your question isn't spoiled by taking out a voice that isn't there.

**Music Assistant** holds a speaker for as long as an announcement lasts. A stop waits its turn, and would then stop the music that has just come back. What it plays the ordinary way stops at once. So she's ordinary sound there while the speaker is silent, and an announcement only while music is playing or paused, or when other speakers play together with it. Such an announcement can't be stopped, so the speaker is muted until it's over (`SpeakerNow`). Its stable version of December 2026 was run against a made-up Denon speaker: it passed her voice on unchanged apart from being 3 dB louder, asked for it 0.2 seconds after being told (0.5 for one that's still growing), and stopped at once. How long a real speaker takes on top of that isn't known; tuning her to the room shows it.

Simulated with 24 people, her voice from across the room at the display's microphone, first try / by the second, four seconds later:

| How much louder she is there | As the microphone hears it | With her taken out |
|---|---|---|
| 3 dB | 0 / 0 | 23 / 24 |
| 8 dB | 0 / 0 | 22 / 24 |
| 12 dB | 0 / 0 | 21 / 24 |
| 16 dB | 0 / 0 | 16 / 22 |

The first try came when she'd been speaking for two and a half seconds, on a speaker the display hardly knew yet. She was found about a second after she started, a second and a half at most.

**Going back.** In v2026.12.24 the first try was 20, 10 and 5 in the first three rows. By then she was already taken out well. What was missing is that until she's found, the wake word hears all of her, and that loud a voice leaves it deaf to a name said in the next second or two. So once she's found, the last four seconds of the microphone are gone over again without her (`OwnVoice.again`), and the wake word starts afresh with those. It didn't set off by itself in any of the scenes.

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

This is for the speaker she speaks on: the display's own, or the one chosen under **Where she speaks**. What's found is kept for each.

How loud she is in her own microphone, what a frame or a wall sends back and how much the speaker distorts can't be looked up, so **Tune her to this room** (`RoomActivity.kt`) tries it out:

1. Someone says her name three times while it's quiet, and the app keeps that sound.
2. She says two sentences at each of up to four volumes: the one she has, one step louder and two quieter. On a speaker elsewhere she says them just as she says an answer there, and when it's turned down (30% or less) it's one quieter and two louder. The app keeps what the microphone hears and what was playing when. There's no test sound, because her own voice is what has to be taken out.
3. A microphone simply adds sounds together. So the names are laid over her sentences afterwards, at different places, which gives what it would have heard if they had been said at once (`RoomTuning.kt`). Every way of listening then looks for them, with the same code and the same wake word model that listen for real: two settings of the filter (`RoomTuning.WAYS`), each with the wake word as it's set and a step easier.

What comes of it (`KnownRoom.kt`):

- **What the filter learned** is what she goes on with.
- **Another setting or an easier wake word** is used only where it finds the name clearly more often (8 more in 100), or where she would set off her own name the usual way. The easier wake word also needs her own voice to stay below half of its limit, so she can't stop herself. It counts only while she's speaking, and only as long as the wake word and **How sure she must be** stay the same.
- **Her volume** (the media volume, which her voice plays on: `speechAttributes` in `Voice.kt`) changes only when someone taps **Use 40%**. The screen says how often she'd catch her name at each volume, and offers the loudest one at which it's 8 times in 10.
- **A volume of her own on a speaker elsewhere,** when someone taps **Use 30% and 18%**: the loudest that works by day, and 60% of that before 8 AM, after 10 PM and in a bedroom at night, as on the display itself. The speaker is set to it as she begins and set back when she's done, unless someone changed it meanwhile (`HaSpeakerMouth`); a Music Assistant announcement is given it instead. "Speak louder" changes this one from then on, not the speaker's. If the app is closed in the middle of an answer, the speaker stays at her volume.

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
| began after | On a speaker elsewhere: how long it took to start, from being asked |

On the display's own speaker she also says two sentences with the device's own echo removal, once as usual and once the way a call does, and the report says how loud she still is with each. Nothing is chosen by that: it only shows whether it would be better on this device.

What this leaves out: someone talking over her speaks up a little, which helps, and stands somewhere else tomorrow. About ten names for each volume are also few, so the times in 10 are a rough figure.

## "Stop" while an alarm rings

An alarm is louder than she is, and it doesn't stop to breathe. At the microphone of a tablet on the wall it can be 20 to 30 dB louder than someone at a normal voice across the room, more with a frame around it. The stop word then hears hardly anything, except between the beeps of an alarm that has gaps.

1. **It rings like a phone** (`RingSound.kt`): two seconds of the alarm sound, two seconds of quiet, and on with the tune. It's played by the same `VoicePlayer` as her voice, at the alarm volume, so it's known what sounds when. The volume itself never changes. A device slow at reading the sound rings with as much of it as it has after a second and a half. A sound Lena can't read, or not within five seconds, is played by Android on a loop, as before, and the log says so.
2. **In the pauses** (`RingPauses`) the stop word listens to the plain microphone, a fifth of a second after the ringing ends, and hears silence in between. So it isn't deafened by the ringing, and it works even where a tablet's own sound processing keeps the alarm from being taken out. A word cut off by the ringing sounds a little like "stop": at the model's own setting, people reading aloud stopped the alarm about once in four minutes. Now it has to be surer there (`WakeSensitivity.STRICT`).
3. **Through the ringing** a second one listens all the time, with the alarm taken out as her voice is (`OwnVoice`, with `tune`). Finding the alarm in the microphone needed two changes for that, which her voice doesn't use. A stretch cut out of a long note begins and ends with a click, and those clicks lined up instead of the tune, so its ends are faded. And a tune that repeats itself fits as well one round later, so the place closest to where Android says it is wins.

Simulated with the app's own code and stop model, 30 people for each of six of Android's alarm sounds, the alarm at 82 dB at the microphone through a speaker that distorts a little. Each says "stop" at a random moment and again 1.2 to 3 seconds later. First try / by the second:

| How loud a voice is at the tablet | Ringing without pauses, as until 2026.12.26 | Now | Now, if the alarm can't be taken out at all |
|---|---|---|---|
| 60 dB, no frame | 20% / 29% | 64% / 93% | 33% / 77% |
| 65 dB, in a frame | 19% / 29% | 54% / 88% | 28% / 79% |
| 60 dB, in a frame | 16% / 22% | 38% / 78% | 27% / 73% |
| 55 dB, in a frame | 7% / 9% | 24% / 60% | 19% / 52% |

60 dB is a normal voice a step away, 65 dB a raised one. Nearly all that was heard before was heard over the one alarm with gaps of its own; over continuous tunes it was close to nothing. Without any alarm the stop word hears about 80% of these recordings, so it can't get much better than that. With a speaker that distorts badly, or a tablet that evens out loud and quiet sounds, it's 80% and 82% by the second try in the third row.

**By mistake:** with someone reading aloud beside the ringing tablet for 20 minutes, it stopped once, as it did before. With a stream of single short words ("up", "go", "no") it was 18 times instead of 8, because she hears more of them now.

**What this doesn't show.** The frame is made up: 4 dB less of the low pitches of a voice, 14 dB less of the high ones, and more of the alarm sent back. Wood right over the microphone hole may well take away more, and no software brings back what doesn't reach the microphone.

## Checking a change

`tests/app/echo_check` runs the same Kotlin on a made-up voice in a made-up room: how much of her is taken out, that a person talking over her is left alone, that a gap in the sound is noticed, when she lowers her voice, and that she's found and taken out when a speaker elsewhere starts late, stops early, or is asked while she's still writing. It also rings a made-up alarm: that it pauses, that its place is never lost in a tune that repeats itself, and that only its pauses get through whole. `tests/app/room_check` tunes her to made-up rooms with a pretend wake word: that a quieter volume comes out better when the speaker distorts, that an easier wake word is chosen only when it's safe, that what she learned can be kept, and that it works for a speaker elsewhere, where a name said just as she begins is caught by going back. It also spoils the sound on purpose, by overloading it, losing bits of it or distorting it, and checks that the report names the right reason. A change to the filter also needs a try with real speech and the wake word models, because a filter that removes more of her can remove more of you too.
