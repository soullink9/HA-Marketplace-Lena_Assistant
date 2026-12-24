package io.github.soullink9.lena

import kotlin.math.abs
import kotlin.math.log10
import kotlin.math.roundToInt

/**
 * Why a display does or doesn't hear someone over her own voice, in numbers, from what tuning her to the room recorded
 * ([RoomTuning]): how often she catches her name says that something is wrong, this says what. Only numbers, no sound.
 *
 * Plain Kotlin, checked by tests/app/room_check.
 */
object RoomReport {
    private const val CHUNK = OwnVoice.CHUNK
    private const val CHUNK_NS = 80_000_000L

    /** Pieces between two looks at how far what she plays and the microphone are apart. */
    private const val LOOK = 6

    /** Pieces at the start of a sentence that don't count: the filter is still finding its place. */
    private const val SETTLED = 25

    /** A distance this many samples from the one before has moved. */
    private const val MOVED = 8

    // From here on, it's what keeps her from hearing you.
    private const val LOST_MS = 40
    private const val MOVES = 2
    private const val FLAT = 0.005f
    private const val LITTLE_OUT = 20
    private const val COVERED = -10

    /** What was measured at one volume. */
    data class Measured(
        val volume: Int,
        /** How much louder she is in the microphone than whoever said her name, in dB. */
        val louder: Int,
        /** How much of her Lena took out, in dB. */
        val out: Int,
        /** The loudest the microphone got, in percent of the most it can say. */
        val peak: Int,
        /** The share of samples right at that loudest: next to none in plain sound, more when it's cut off there. */
        val flat: Float,
        /** Microphone sound that never came, in milliseconds. */
        val lost: Int,
        /** How often it could tell how far apart the speaker and the microphone are, of [looks]; and how often that moved. */
        val found: Int,
        val looks: Int,
        val moves: Int,
        /** How far Android was off about that, in milliseconds; on a speaker [elsewhere], how long it took to begin. */
        val off: Int,
        val elsewhere: Boolean = false,
    ) {
        override fun toString() = "$volume%: $louder dB louder than you, $out dB taken out, peak $peak% (${"%.2f".format(java.util.Locale.ROOT, flat * 100)}% flat), " +
            "$lost ms lost, place found $found of $looks, moved $moves, " + if (elsewhere) "began after $off ms" else "off $off ms"
    }

    /** The most likely reason she's not heard over, for [Measured] at the volume she has. */
    enum class Reason { LOSES_SOUND, OVERLOADED, NOT_FOUND, DISTORTED, JUST_LOUD }

    fun reason(at: Measured): Reason = when {
        at.found * 2 < at.looks && at.lost < LOST_MS -> Reason.NOT_FOUND
        at.lost >= LOST_MS || at.moves >= MOVES -> Reason.LOSES_SOUND
        at.flat >= FLAT -> Reason.OVERLOADED
        // When she's quiet there, there isn't much to take out in the first place.
        at.out < LITTLE_OUT && at.louder - at.out > COVERED -> Reason.DISTORTED
        else -> Reason.JUST_LOUD
    }

    /** What there is to say about [takes] at each volume, quietest first, next to the [names] said in the same place. */
    fun of(takes: List<RoomTuning.Take>, names: List<ShortArray>): List<Measured> {
        val you = names.map(::loudness).average()
        return takes.groupBy { it.volume }.toSortedMap().map { (volume, here) ->
            val filter = EchoFilter()
            for (take in here) RoomTuning.replay(take, filter, null) { _, _ -> }
            val out = here.map { takenOut(it, filter) }.average()
            val places = here.map { if (it.behind > 0) placesElsewhere(it) else places(it) }
            val loudest = here.maxOf { take -> take.mic.maxOf { abs(it.toInt()) } }.coerceAtLeast(1)
            Measured(
                volume,
                louder = (here.map { loudness(it.mic) }.average() - you).roundToInt(),
                out = out.roundToInt(),
                peak = (loudest * 100f / 32_767).roundToInt().coerceAtMost(100),
                flat = here.sumOf { take -> take.mic.count { abs(it.toInt()) >= loudest * 0.985f } } / here.sumOf { it.mic.size }.toFloat(),
                lost = here.maxOf(::lost),
                found = places.sumOf { p -> p.count { it != null } },
                looks = places.sumOf { it.size },
                moves = places.sumOf { p -> p.filterNotNull().zipWithNext().count { (a, b) -> abs(a - b) > MOVED } },
                off = places.flatMap { it.filterNotNull() }.sorted().let { if (it.isEmpty()) 0 else (it[it.size / 2] / 16).toInt() },
                elsewhere = here.any { it.behind > 0 },
            )
        }
    }

    /** How loud a [sound] is where there's something in it, in dB: the louder half of its pieces. */
    fun loudness(sound: ShortArray): Double {
        val pieces = (0..sound.size - CHUNK / 4 step CHUNK / 4).map { from ->
            (from until from + CHUNK / 4).sumOf { sound[it].toDouble() * sound[it] } / (CHUNK / 4)
        }.sortedDescending()
        return 10 * log10(pieces.take((pieces.size + 1) / 2).average() + 1)
    }

    /** How much quieter she got in [take], once it had settled, with a [filter] that knows the room. */
    private fun takenOut(take: RoomTuning.Take, filter: EchoFilter): Double {
        var before = 1.0
        var after = 1.0
        var piece = 0
        RoomTuning.replay(take, filter, null) { chunk, own ->
            val hers = if (take.behind > 0) own.hearing?.let { it < take.her.size } == true else piece > 0 && take.handed[piece] > take.handed[piece - 1]
            if (piece >= SETTLED + take.begins / CHUNK && hers) {
                for (i in chunk.indices) {
                    val s = take.mic[piece * CHUNK + i].toDouble()
                    before += s * s
                    after += chunk[i].toDouble() * chunk[i]
                }
            }
            piece++
        }
        return 10 * log10(before / after)
    }

    /**
     * How far apart what she played and the microphone are, at each look, next to what Android said at the first; null
     * where it couldn't be told. Without lost sound it's the same every time.
     */
    private fun places(take: RoomTuning.Take): List<Long?> {
        val delay = Delay()
        val played = Played()
        val all = mutableListOf<Long?>()
        val chunk = ShortArray(CHUNK)
        var handed = 0
        var said: Long? = null
        for (c in take.handed.indices) {
            take.mic.copyInto(chunk, 0, c * CHUNK, (c + 1) * CHUNK)
            delay.hear(chunk, c.toLong() * CHUNK)
            val upTo = minOf(take.handed[c], take.her.size.toLong()).toInt()
            if (upTo > handed) played.add(take.her.copyOfRange(handed, upTo))
            handed = maxOf(handed, upTo)
            if (c < SETTLED || c % LOOK != 0) continue
            val about = said ?: take.sounding[c].takeIf { it >= 0 }?.minus((c + 1L) * CHUNK)?.also { said = it } ?: continue
            all += delay.find(played, about)?.minus(about)
        }
        return all
    }

    /** The same for a speaker elsewhere, next to when it was asked: there she's looked for all over ([OwnVoice.hearing]). */
    private fun placesElsewhere(take: RoomTuning.Take): List<Long?> {
        val all = mutableListOf<Long?>()
        var piece = 0
        val from = SETTLED + take.begins / CHUNK
        // Only once: the clock is read a little sooner or later with every piece, and that isn't sound that moved.
        val first = take.sounding.indexOfFirst { it >= 0 }
        if (first < 0) return all
        val asked = take.sounding[first] - (first + 1L) * CHUNK
        RoomTuning.replay(take, EchoFilter(), null) { _, own ->
            if (piece >= from && piece % LOOK == 0 && piece * CHUNK < take.begins + take.her.size)
                all += own.hearing?.let { asked + (piece + 1L) * CHUNK - it }
            piece++
        }
        return all
    }

    /**
     * How much microphone sound never came, in milliseconds. Each piece comes 80 ms after the one before, or sooner while
     * there's some waiting; whatever the last ones are late by beyond that was dropped on the way.
     */
    private fun lost(take: RoomTuning.Take): Int {
        if (take.came.size < 2 * SETTLED) return 0
        val late = take.came.mapIndexed { i, at -> at - take.came[0] - i * CHUNK_NS }
        return ((late.takeLast(SETTLED / 2).min() - late.min()) / 1_000_000).toInt()
    }
}
