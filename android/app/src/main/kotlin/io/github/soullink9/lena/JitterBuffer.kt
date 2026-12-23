package io.github.soullink9.lena

import java.util.ArrayDeque

/**
 * The other side's voice in a call, between coming in and being heard. It's sent in even pieces but comes in fits and
 * starts, so a few pieces wait here: enough that there's always a next one, and no more, since every piece that waits
 * makes the two talk over each other a little more.
 *
 * How many depends on the network, which only shows as it goes. Each time it runs out, one more waits from then on; when
 * some have been waiting for nothing for a while, one is left out, in a quiet moment when there is one.
 *
 * Plain Kotlin, checked by tests/app/call_check.
 */
class JitterBuffer(private val size: Int = PIECE) {
    companion object {
        /** Samples in one piece: 32 ms at 16 kHz. */
        const val PIECE = 512

        private const val FIRST = 3
        private const val MOST = 12

        /** Never more waiting than this (a second): after a pause in the network all of it comes at once. */
        private const val FULL = 31

        /** Pieces over which it looks at how few were waiting: two seconds. */
        private const val LOOK = 64

        /** On the 16-bit scale: nobody notices a piece this quiet going missing. */
        private const val QUIET = 250
    }

    private val waiting = ArrayDeque<ShortArray>()
    private var wanted = FIRST
    private var filling = true
    private var fewest = Int.MAX_VALUE
    private var looked = 0
    private var spare = 0 // looks in a row with pieces waiting for nothing
    private var last = ShortArray(size)
    private var silent = true

    /** How many pieces are waiting. */
    val length: Int @Synchronized get() = waiting.size

    /** A piece from the other side. */
    @Synchronized
    fun add(piece: ShortArray) {
        if (piece.size != size) return
        waiting.add(piece)
        if (waiting.size > FULL) while (waiting.size > wanted) waiting.poll()
    }

    /** What to play next: always a piece, silence when there's nothing to hear. */
    @Synchronized
    fun next(): ShortArray {
        if (filling && waiting.size >= wanted) filling = false
        val piece = if (filling) null else waiting.poll()
        if (piece == null) {
            if (!filling) {
                filling = true
                wanted = minOf(wanted + 1, MOST)
                fewest = Int.MAX_VALUE
                looked = 0
                spare = 0
            }
            return fadeOut()
        }
        look()
        val out = if (spare > 0 && waiting.isNotEmpty() && (quiet(piece) || spare > 2)) {
            spare = 0
            wanted = maxOf(wanted - 1, FIRST)
            joined(piece, waiting.poll()!!)
        } else piece
        if (silent) for (i in out.indices) out[i] = (out[i] * i / size).toShort() // no click as it begins
        silent = false
        last = out
        return out
    }

    /** The other side switched its microphone off: what's heard ends here, and running out now says nothing. */
    @Synchronized
    fun clear() {
        waiting.clear()
        filling = true
    }

    private fun look() {
        fewest = minOf(fewest, waiting.size)
        if (++looked < LOOK) return
        // One is for safety; any more were never needed.
        spare = if (fewest > 1) spare + 1 else 0
        fewest = Int.MAX_VALUE
        looked = 0
    }

    private fun quiet(piece: ShortArray) = piece.all { it in -QUIET..QUIET }

    /** One piece made of two, going over from the one to the other. */
    private fun joined(a: ShortArray, b: ShortArray) = ShortArray(size) { i -> ((a[i] * (size - i) + b[i] * i) / size).toShort() }

    /** Nothing came: the last piece backwards, dying away, rather than a click; silence after that. */
    private fun fadeOut(): ShortArray {
        if (silent) return ShortArray(size)
        silent = true
        val before = last
        return ShortArray(size) { i -> (before[size - 1 - i] * (size - i) / size).toShort() }
    }
}
