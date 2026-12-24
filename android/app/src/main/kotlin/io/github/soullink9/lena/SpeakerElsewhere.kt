package io.github.soullink9.lena

/**
 * The speaker elsewhere in the room that says what she says ([HaSpeakerMouth]), by its [id] in Home Assistant, and what
 * it's playing, so she can be taken out of the microphone here ([OwnVoice]). How its sound gets from there to here is
 * in [KnownRoom].
 *
 * Plain Kotlin, checked by tests/app/echo_check.
 */
class SpeakerElsewhere private constructor(val id: String) {
    companion object {
        /** How long after being asked it may start, at most, in samples: it fetches the sound first, and may chime. */
        const val BEHIND = 10 * 16_000

        private val known = mutableMapOf<String, SpeakerElsewhere>()

        /** The one with this [id], the same for whoever speaks there and whoever listens. */
        @Synchronized
        fun of(id: String): SpeakerElsewhere = known.getOrPut(id) { SpeakerElsewhere(id) }
    }

    /** What it was last asked to play; null once that's over, or when this display couldn't get the same sound. */
    @Volatile
    var playing: Clip? = null

    /**
     * One sound it was asked to play just now, or at [asked] on this [clock] of milliseconds. It may still be growing:
     * she speaks while she's writing the rest.
     */
    class Clip(private val clock: () -> Long, private val asked: Long = clock()) {
        private companion object {
            const val MS = 16 // samples
            const val AFTER_MS = 300L // for the last of it to die away
        }

        /** What this display has of it. */
        val played = Played(all = true)
        val lengthMs get() = played.total / MS

        /** All of it is there. */
        @Volatile
        var whole = false
            private set

        /** This display can't have it, so nothing here says how far she is. */
        @Volatile
        var missing = false
            private set

        @Volatile
        private var began: Long? = null

        /** Whether the microphone here has heard it, which tells its place to the moment. */
        @Volatile
        var found = false
            private set

        /** The next of its [sound], at 16 kHz. */
        fun add(sound: FloatArray) = played.add(sound)

        /** That was the last of it, or, when it [failed], all there will be. */
        fun ends(failed: Boolean = false) {
            if (failed) missing = true else whole = true
        }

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

        /** How many milliseconds into it the speaker is; null before it's known to have started. */
        fun reached(): Long? = began?.let { (clock() - it).coerceAtLeast(0) }

        /** How long the speaker took to begin, in milliseconds, once the microphone has heard it. */
        fun tookMs(): Long? = began?.takeIf { found }?.let { it - asked }

        /** Whether the last of it has been heard, by the microphone's own reckoning. */
        fun over(): Boolean = found && whole && clock() - began!! >= lengthMs + AFTER_MS
    }
}

/**
 * How a speaker is doing as she's about to speak on it, and what that means for her: [state] as Home Assistant has it,
 * the address of what's [playing] there, whether it comes from Music Assistant ([music]), how many speakers play
 * [together] with it, whether it's [muted], and its [volume] (0 to 100), when it says.
 *
 * Music Assistant holds a speaker until an announcement is over, so it can't be stopped partway: a stop would wait, and
 * then stop the music that came back. What it plays the ordinary way stops at once, but takes the place of what was
 * there. So she only announces there while there's something to come back to, or other speakers would join in.
 */
class SpeakerNow(state: String, playing: String, private val music: Boolean, together: Int, val muted: Boolean,
    val volume: Int? = null) {
    /**
     * Whether it's in the middle of something, so that what Home Assistant says about it isn't about her. What she said
     * there herself a moment ago isn't something to go back to.
     */
    val busy = state in setOf("playing", "buffering", "paused") && "/api/tts_proxy/" !in playing

    /** Said as an announcement, after which it goes on with what it was doing. */
    val announce = !music || busy || together > 1

    /** Whether she can start there before she has written all of it: an announcement is only made from a whole one. */
    val early = music && !announce

    /** Whether it can be told to stop while she speaks; if not, muting it is what silences her. */
    val stops = !(music && announce)
}
