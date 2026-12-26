package io.github.soullink9.lena

import kotlin.math.abs
import kotlin.math.min

/**
 * An alarm sound rung the way a phone rings: [RING_MS] of it, then as long a pause, over and over. In the pauses you can
 * be heard saying "stop" ([RingPauses]): a tune that never stops for breath drowns a voice from across the room.
 *
 * Plain Kotlin, checked by tests/app/echo_check; docs/development/Cutting-In.md has the measurements.
 */
class RingSound(private val rate: Int, sound: ShortArray) {
    companion object {
        /** How long it rings, and how long it then pauses. */
        const val RING_MS = 2_000

        /** So it starts and ends without a click. */
        private const val EDGE_MS = 20

        /** Quieter than this part of its loudest moment is silence: many alarm sounds end in some. */
        private const val SILENT = 100
    }

    private val tune = trimmed(sound)
    private var at = 0

    /** The next [RING_MS] of the tune, from the beginning again after its end, with the pause behind it; null for a silent one. */
    fun next(): ShortArray? {
        if (tune.isEmpty()) return null
        val ring = rate * RING_MS / 1000
        val edge = rate * EDGE_MS / 1000
        val piece = ShortArray(2 * ring)
        for (i in 0 until ring) {
            piece[i] = (tune[at] * min(1f, min(i, ring - 1 - i) / edge.toFloat())).toInt().toShort()
            at = (at + 1) % tune.size
        }
        return piece
    }

    /** Without the silence before and after it, which would leave a ring empty now and then. */
    private fun trimmed(sound: ShortArray): ShortArray {
        val loudest = sound.maxOfOrNull { abs(it.toInt()) } ?: 0
        fun heard(sample: Short) = abs(sample.toInt()) > loudest / SILENT
        val first = sound.indexOfFirst(::heard)
        return if (first < 0) ShortArray(0) else sound.copyOfRange(first, sound.indexOfLast(::heard) + 1)
    }
}

/**
 * What the microphone hears while the alarm pauses, and silence for the rest. Someone listening for "stop" in that
 * starts afresh in every pause, so it works however badly the alarm can be taken out of the microphone ([OwnVoice]).
 */
class RingPauses {
    private companion object {
        /** How long the room takes to go quiet after it, in 16 kHz samples: a fifth of a second. */
        const val DIES_AWAY = 3_200

        /** Less than this in what's playing, on the 16-bit scale, is a pause. */
        const val SILENT = 20f
    }

    private var played = FloatArray(0)
    private var silentFor = 0

    /**
     * A copy of [chunk] with silence wherever the alarm was in it: sample [end] of what's [playing] sounded as the chunk
     * ended. Without knowing that, all of it is silence.
     */
    fun only(chunk: ShortArray, playing: Played?, end: Long?): ShortArray {
        val out = ShortArray(chunk.size)
        if (playing == null || end == null) {
            silentFor = 0
            return out
        }
        if (played.size != chunk.size) played = FloatArray(chunk.size)
        playing.copy(end - chunk.size, played)
        for (i in chunk.indices) {
            silentFor = if (abs(played[i]) > SILENT) 0 else min(silentFor + 1, DIES_AWAY + 1)
            if (silentFor > DIES_AWAY) out[i] = chunk[i]
        }
        return out
    }
}
