package io.github.soullink9.lena

import kotlin.math.roundToInt

/**
 * Finding out how a display hears best over her own voice, where it hangs ([RoomActivity]).
 *
 * How loud she is in her own microphone, what a frame or a wall sends back and how much a small speaker distorts differ
 * for every device and every place, and can't be looked up. So it's tried out: someone says her name a few times while
 * it's quiet, and she says a few sentences at a few volumes. The microphone simply adds sounds together, so laying
 * the name over her sentences gives just what it would have heard had they been said at once, as often as needed
 * without anyone repeating anything. Each way of listening then gets to find the name in that, with the same code and
 * the same wake word model that listen for real.
 *
 * Plain Kotlin, checked by tests/app/room_check.
 */
object RoomTuning {
    private const val RATE = 16_000
    private const val CHUNK = OwnVoice.CHUNK

    /** The ways of taking her out that are tried, the usual one first. */
    val WAYS = listOf(Way(), Way(firmness = 16f))

    /** The name is laid over each sentence this often, a little later each time, so it meets different words. */
    private const val TURNS = 3
    private const val FIRST = 1.3f // seconds: the wake word needs one to settle
    private const val LATER = 0.8f
    private const val APART = 2.5f

    /** The name counts as heard until this long after it was said. */
    private const val GRACE = 0.6f

    /** Another way than the usual one has to find the name this much more often, or the difference may be luck. */
    private const val CLEARLY = 0.08f

    /** An easier wake word is only for where her own voice never comes near its limit. */
    private const val NEAR = 0.5f

    /** Hearing the name this often is good; louder than that, she'd better not speak. */
    const val GOOD = 0.8f

    /** The quietest she speaks on a speaker elsewhere, in percent. */
    const val QUIETEST = 5

    /** Early in the morning and late at night she speaks at this much of her volume ([Loudness]). */
    private const val QUIET = 0.6

    /** What her [volume] by day becomes then. */
    fun quiet(volume: Int): Int = (volume * QUIET).roundToInt()

    /**
     * The volumes to try, around the one she speaks at [now], within [limits]. Someone may have turned a speaker
     * [elsewhere] down so she'd hear them, so from a low volume it looks further up.
     */
    fun volumes(now: Int, limits: IntRange, elsewhere: Boolean): List<Int> {
        val steps = if (elsewhere && now <= LOW) -1..2 else -2..1
        val here = if (elsewhere) (now + 2) / 5 * 5 else (now + 5) / 10 * 10
        return steps.map { here + 10 * it }.filter { it in limits }.ifEmpty { listOf(now.coerceIn(limits)) }
    }

    /** A speaker at this volume has been turned down. */
    private const val LOW = 30

    /** One of her sentences as the microphone heard it, with what was playing. */
    class Take(
        /** The device's volume, 0 to 100. */
        val volume: Int,
        /** The microphone, in whole pieces of [OwnVoice.CHUNK]. */
        val mic: ShortArray,
        /** What she played, as 16 kHz sound from its first sample on. */
        val her: FloatArray,
        /** For each piece of the microphone, how much of [her] had been handed to Android by then. */
        val handed: LongArray,
        /** And which sample was coming out of the speaker, as well as Android could say; -1 when it couldn't. */
        val sounding: LongArray,
        /** When each piece of the microphone had come in, on a clock in nanoseconds. */
        val came: LongArray = LongArray(0),
        /**
         * On a speaker elsewhere, which starts when it gets round to it: how many samples less than [sounding] it may be
         * at ([OwnVoice.remove]); 0 for this device's own.
         */
        val behind: Int = 0,
        /** The first sample of the microphone she's in there; what came before doesn't tell anything about hearing over her. */
        val begins: Int = 0,
    )

    /** Something that listens for her name, as [WakeEngine] does; a new one for every try. */
    interface NameEar : AutoCloseable {
        /** One piece of sound: how close it came to her name (1 is the limit), and whether it was. */
        fun hear(chunk: ShortArray): Pair<Float, Boolean>

        /** What comes next was heard before ([OwnVoice.again]). */
        fun again() = Unit
    }

    /** What she'll go by from now on here. */
    data class Tuned(
        /** Which of [WAYS]. */
        val way: Int,
        /** Whether the wake word may be a step easier while she speaks. */
        val easier: Boolean,
        /** How often her name was heard over her at each volume, 0 to 1, quietest first. */
        val heard: Map<Int, Float>,
        /** Whether, by just talking, she'd take her own voice for someone's here. */
        val hearsHerself: Boolean,
        /** What's been learned about the way from the speaker to the microphone, to go on from ([EchoFilter.goOnFrom]). */
        val learned: FloatArray,
    ) {
        /** The loudest volume she still hears you well at; when there's none, the one she hears you best at. */
        val best: Int
            get() = heard.filterValues { it >= GOOD }.keys.maxOrNull()
                ?: heard.entries.sortedByDescending { it.key }.maxBy { it.value }.key
    }

    /** One way of listening, tried: how often the name was found at each volume, and whether she herself set it off. */
    class Tried internal constructor(val way: Int, val easier: Boolean, val heard: Map<Int, Float>, val safe: Boolean) {
        internal val overall = heard.values.average().toFloat()
    }

    /**
     * Tries every way on [takes] (at least two at each volume) with the [names], and says which is best. [ear] opens a
     * wake word, with true a step easier than usual, or null when there's no easier one; [voice] opens a check whether
     * a piece has speech in it. [progress] goes from 0 to 1. [each] runs one job per way, at once when it can.
     */
    fun work(
        takes: List<Take>,
        names: List<ShortArray>,
        ear: (easier: Boolean) -> NameEar?,
        voice: () -> ((ShortArray) -> Boolean),
        each: (List<() -> List<Tried>>) -> List<List<Tried>> = { jobs -> jobs.map { it() } },
        progress: (Float) -> Unit = {},
    ): Tuned {
        val volumes = takes.map { it.volume }.distinct().sorted()
        val steps = WAYS.size * takes.size
        var done = 0
        fun step() = synchronized(this) { done++; progress(done.toFloat() / steps) }

        val tried = each(WAYS.indices.map { way -> { tryWay(way, takes, volumes, names, ear, ::step) } }).flatten()
        val usual = tried.first { it.way == 0 && !it.easier }
        val best = tried.filter { it.safe || it === usual }.maxBy { it.overall }
        // Where the usual way hears her name in her own voice, one that doesn't only has to be as good.
        val chosen = if (best.overall >= usual.overall + if (usual.safe) CLEARLY else 0f) best else usual

        // From here on she goes on with everything heard just now, the volume she'll mostly speak at last.
        val filter = EchoFilter(WAYS[chosen.way])
        val tuned = Tuned(chosen.way, chosen.easier, chosen.heard, false, FloatArray(0))
        for (take in takes.sortedBy { it.volume == tuned.best }) replay(take, filter, null) { _, _ -> }
        val herself = takes.filter { it.volume == tuned.best }.any { take ->
            val speech = voice()
            val interrupted = Interrupted()
            var cut = false
            replay(take, filter, null) { chunk, own ->
                val said = speech(chunk)
                if (interrupted.hear(own.someoneElse && said)) cut = true
            }
            cut
        }
        return tuned.copy(hearsHerself = herself, learned = filter.learned())
    }

    /** One of [WAYS] with the usual wake word and the easier one. */
    private fun tryWay(
        way: Int, takes: List<Take>, volumes: List<Int>, names: List<ShortArray>, ear: (Boolean) -> NameEar?, step: () -> Unit,
    ): List<Tried> {
        val found = Array(2) { volumes.associateWith { 0 }.toMutableMap() }
        val said = volumes.associateWith { 0 }.toMutableMap()
        val safe = booleanArrayOf(true, true)
        var easierThereIs = true
        for ((n, take) in takes.withIndex()) {
            // It knows the device from her other sentences at this volume, as it would after her last answer.
            val filter = EchoFilter(WAYS[way])
            for (other in takes) if (other !== take && other.volume == take.volume) repeat(2) { replay(other, filter, null) { _, _ -> } }
            val known = filter.learned()
            for (turn in 0..TURNS) { // the last one is without a name: she mustn't set it off herself
                val start = generateSequence(FIRST + LATER * turn) { it + APART }.map { take.begins + (it * RATE).toInt() }
                val placed = if (turn == TURNS) emptyList() else start.withIndex().map { (i, at) -> at to names[(i + turn + n) % names.size] }
                    .takeWhile { (at, name) -> at + name.size + GRACE * RATE <= take.mic.size }.toList()
                val ears = listOf(false, true).map { if (it && !easierThereIs) null else ear(it) }
                if (ears[1] == null) easierThereIs = false
                val fired = Array(2) { mutableListOf<Int>() }
                val nearest = FloatArray(2)
                var at = 0
                replay(take, EchoFilter(WAYS[way]).also { it.goOnFrom(known) }, over(placed, take.mic.size)) { chunk, own ->
                    at += CHUNK
                    ears.forEachIndexed { i, e ->
                        if (e == null) return@forEachIndexed
                        fun hear(piece: ShortArray, until: Int) {
                            val (score, heard) = e.hear(piece)
                            nearest[i] = maxOf(nearest[i], score)
                            if (heard) fired[i] += until
                        }
                        if (own.again.isNotEmpty()) e.again()
                        own.again.forEachIndexed { n, piece -> hear(piece, at - (own.again.size - n) * CHUNK) }
                        hear(chunk, at)
                    }
                }
                ears.forEach { it?.close() }
                if (turn == TURNS) {
                    if (fired[0].isNotEmpty()) safe[0] = false
                    if (nearest[1] > NEAR) safe[1] = false
                } else {
                    said[take.volume] = said.getValue(take.volume) + placed.size
                    for (i in 0..1) found[i][take.volume] = found[i].getValue(take.volume) +
                        placed.count { (from, name) -> fired[i].any { it > from && it <= from + name.size + GRACE * RATE } }
                }
            }
            step()
        }
        return listOf(false, true).filter { !it || easierThereIs }.map { easier ->
            val i = if (easier) 1 else 0
            Tried(way, easier, volumes.associateWith { found[i].getValue(it).toFloat() / maxOf(1, said.getValue(it)) }, safe[i])
        }
    }

    /** The names where they're [placed], in [size] samples of silence. */
    private fun over(placed: List<Pair<Int, ShortArray>>, size: Int): FloatArray? {
        if (placed.isEmpty()) return null
        val sound = FloatArray(size)
        for ((at, name) in placed) for (i in name.indices) sound[at + i] += name[i].toFloat()
        return sound
    }

    /** Runs a [take], with [over] on top, through [filter] as if it were happening now; [out] gets each piece without her. */
    internal fun replay(take: Take, filter: EchoFilter, over: FloatArray?, out: (ShortArray, OwnVoice) -> Unit) {
        val own = OwnVoice(filter)
        val played = Played(all = take.behind > 0)
        val chunk = ShortArray(CHUNK)
        var handed = 0
        for (c in take.handed.indices) {
            for (i in 0 until CHUNK) {
                val at = c * CHUNK + i
                chunk[i] = (take.mic[at] + (over?.get(at) ?: 0f)).roundToInt().coerceIn(-32_768, 32_767).toShort()
            }
            val upTo = minOf(take.handed[c], take.her.size.toLong()).toInt()
            if (upTo > handed) played.add(take.her.copyOfRange(handed, upTo))
            handed = maxOf(handed, upTo)
            own.remove(chunk, if (handed > 0) played else null, take.sounding[c].takeIf { it >= 0 }, take.behind)
            out(chunk, own)
        }
    }

    /** "9 times in 10", for a share of tries. */
    fun inTen(share: Float): String = when (val n = (share * 10).roundToInt()) {
        0 -> "hardly ever"
        1 -> "once in 10 times"
        10 -> "every time"
        else -> "$n times in 10"
    }
}
