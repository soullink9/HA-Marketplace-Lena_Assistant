package io.github.soullink9.lena

import java.io.OutputStream
import kotlin.math.log10
import kotlin.math.sqrt

/**
 * The sound of one question, kept in memory from its first moment until it's been turned into words, and then gone.
 *
 * The microphone writes to it ([add]) without ever waiting for a reader. Whatever turns it into words reads it with
 * [copyTo], always from the beginning: when a speech recognizer has to start again, or Home Assistant's takes over, it
 * gets what you've said meanwhile too, however long that took.
 */
class QuestionSound {
    private val lock = Object()
    private val pieces = ArrayList<ByteArray>()
    private val levels = ArrayList<Level>()

    /** Whether it's complete: nothing is added any more, and readers stop at its end. */
    @Volatile
    var ended = false
        private set

    /** How long it is, in milliseconds. */
    val ms: Int get() = synchronized(lock) { levels.sumOf { it.ms } }

    /** How long somebody could be heard speaking in it, about ([Level.spokenMs]). */
    val spokenMs: Int get() = synchronized(lock) { Level.spokenMs(levels) }

    /** Adds the first [count] samples of [sound] (16 kHz, 16 bits, mono). Nothing, once it has ended. */
    fun add(sound: ShortArray, count: Int = sound.size) {
        val bytes = ByteArray(count * 2)
        for (i in 0 until count) {
            val v = sound[i].toInt()
            bytes[2 * i] = (v and 0xff).toByte()
            bytes[2 * i + 1] = ((v shr 8) and 0xff).toByte()
        }
        synchronized(lock) {
            if (ended) return
            pieces += bytes
            levels += Level.of(sound, count)
            lock.notifyAll()
        }
    }

    /** That was all of it. */
    fun end() = synchronized(lock) {
        ended = true
        lock.notifyAll()
    }

    /** Writes all of it to [out], from the beginning and then as it comes, until it has [ended]. */
    fun copyTo(out: OutputStream) {
        var next = 0
        while (true) {
            val piece = synchronized(lock) {
                while (next == pieces.size && !ended) lock.wait()
                pieces.getOrNull(next++)
            } ?: return
            out.write(piece) // may wait for the reader, but never holds up the microphone
        }
    }
}

/** How loud a piece of sound of [ms] milliseconds is, in dB below full scale. */
class Level(val db: Double, val ms: Int) {
    companion object {
        private const val RATE_MS = 16 // samples in a millisecond

        /** A voice is this much louder than the room. */
        private const val VOICE_DB = 10.0

        /** The first [count] samples of [sound]. */
        fun of(sound: ShortArray, count: Int = sound.size): Level {
            var sum = 0.0
            for (i in 0 until count) sum += sound[i].toDouble() * sound[i]
            val rms = sqrt(sum / count.coerceAtLeast(1)).coerceAtLeast(1.0)
            return Level(20 * log10(rms / 32768.0), count / RATE_MS)
        }

        /** How much of [levels] is clearly louder than its quietest fifth, which is taken for the room. */
        fun spokenMs(levels: List<Level>): Int {
            if (levels.isEmpty()) return 0
            val room = levels.map { it.db }.sorted()[levels.size / 5]
            return levels.filter { it.db > room + VOICE_DB }.sumOf { it.ms }
        }
    }
}
