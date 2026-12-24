package io.github.soullink9.lena

/**
 * The speaker elsewhere in the room that says what she says ([HaSpeakerMouth]), as far as this display knows it: what
 * it's playing, and how its sound gets from there to the microphone here, so she can be taken out of it ([OwnVoice]).
 *
 * Plain Kotlin, checked by tests/app/echo_check.
 */
class SpeakerElsewhere private constructor() {
    companion object {
        /** How long after being asked it may start, at most, in samples: it fetches the sound first, and may chime. */
        const val BEHIND = 10 * 16_000

        private val known = mutableMapOf<String, SpeakerElsewhere>()

        /** The one with this [id], the same as long as the app runs: what's learned about it helps with the next answer. */
        @Synchronized
        fun of(id: String): SpeakerElsewhere = known.getOrPut(id) { SpeakerElsewhere() }
    }

    val filter = EchoFilter()

    /** What it was last asked to play; null once that's over, or when this display couldn't get the same sound. */
    @Volatile
    var playing: Clip? = null

    /** One [sound] (16 kHz) it was asked to play just now, or at [asked] on this [clock] of milliseconds. */
    class Clip(sound: FloatArray, private val clock: () -> Long, private val asked: Long = clock()) {
        private companion object {
            const val MS = 16 // samples
            const val AFTER_MS = 300L // for the last of it to die away
        }

        val played = Played(sound)
        val lengthMs = sound.size.toLong() / MS

        @Volatile
        private var began: Long? = null

        /** Whether the microphone here has heard it, which tells its place to the moment. */
        @Volatile
        var found = false
            private set

        /** The most samples of it that can have been played by now, for [OwnVoice.remove]. */
        fun sounding(): Long = (clock() - asked) * MS

        /** The microphone here is hearing this [sample] of it ([OwnVoice.hearing]). */
        fun heard(sample: Long) {
            began = clock() - sample / MS
            found = true
        }

        /** Home Assistant says it's playing: near enough, until the microphone knows better. */
        fun started() {
            if (began == null) began = clock()
        }

        /** How far into it the speaker is, from 0 to 1; null before it's known to have started. */
        fun reached(): Float? = began?.let { ((clock() - it).toFloat() / lengthMs.coerceAtLeast(1)).coerceIn(0f, 1f) }

        /** Whether the last of it has been heard, by the microphone's own reckoning. */
        fun over(): Boolean = found && clock() - began!! >= lengthMs + AFTER_MS
    }
}

/**
 * How a speaker is doing as she's about to speak on it, and what that means for her: [state] as Home Assistant has it,
 * the address of what's [playing] there, whether it comes from Music Assistant ([music]), how many speakers play [together] with it, and whether it's [muted].
 *
 * Music Assistant holds a speaker until an announcement is over, so it can't be stopped partway: a stop would wait, and
 * then stop the music that came back. What it plays the ordinary way stops at once, but takes the place of what was
 * there. So she only announces there while there's something to come back to, or other speakers would join in.
 */
class SpeakerNow(state: String, playing: String, private val music: Boolean, together: Int, val muted: Boolean) {
    /**
     * Whether it's in the middle of something, so that what Home Assistant says about it isn't about her. What she said
     * there herself a moment ago isn't something to go back to.
     */
    val busy = state in setOf("playing", "buffering", "paused") && "/api/tts_proxy/" !in playing

    /** Said as an announcement, after which it goes on with what it was doing. */
    val announce = !music || busy || together > 1

    /** Whether it can be told to stop while she speaks; if not, muting it is what silences her. */
    val stops = !(music && announce)
}
