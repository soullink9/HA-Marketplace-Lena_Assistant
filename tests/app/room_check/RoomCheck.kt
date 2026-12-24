// Checks what tuning her to a room finds (RoomTuning), with a made-up voice in made-up rooms and a pretend wake word,
// away from Android. Run by run.sh next to this file.
import io.github.soullink9.lena.EchoFilter
import io.github.soullink9.lena.OwnVoice
import io.github.soullink9.lena.Played
import io.github.soullink9.lena.RoomReport
import io.github.soullink9.lena.RoomTuning
import java.util.Random
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.exp
import kotlin.math.log10
import kotlin.math.pow
import kotlin.math.sin
import kotlin.math.sqrt
import kotlin.math.tanh

private const val RATE = 16_000
private const val CHUNK = OwnVoice.CHUNK
private const val LEAD = 4 * CHUNK // the microphone runs this long before she speaks
private var failures = 0

private fun check(ok: Boolean, what: String) {
    println((if (ok) "ok    " else "FAIL  ") + what)
    if (!ok) failures++
}

/** Something like speech: a buzz whose pitch wanders, shaped into syllables, with hisses and pauses between them. */
private fun voice(seconds: Int, seed: Long): FloatArray {
    val random = Random(seed)
    val out = FloatArray(seconds * RATE)
    var at = 0
    var phase = 0.0
    while (at < out.size) {
        val length = RATE / 10 + random.nextInt(RATE / 6)
        val f = 200 * (0.85 + 0.3 * random.nextDouble())
        val formant = 400 + 2_000 * random.nextDouble()
        val hiss = random.nextInt(4) == 0
        var a = 0.0
        var b = 0.0
        for (i in 0 until length) {
            if (at + i >= out.size) break
            phase = (phase + f / RATE) % 1
            val source = if (hiss) random.nextGaussian() * 0.3 else (1 - 2 * phase) + 0.03 * random.nextGaussian()
            val now = source + 1.8 * kotlin.math.cos(2 * PI * formant / RATE) * a - 0.81 * b
            b = a
            a = now
            out[at + i] = (now * sin(PI * i / length) * 1_500).toFloat()
        }
        at += length + if (random.nextInt(5) == 0) RATE / 5 else RATE / 50
    }
    return out
}

/** The name the pretend wake word knows: a sound that climbs from 300 to 1500 Hz in 0.4 s. */
private val NAME = ShortArray(RATE * 4 / 10) { i ->
    val t = i.toDouble() / RATE
    (sin(2 * PI * (300 * t + 1_500 * t * t)) * sin(PI * i / (RATE * 0.4)) * 500).toInt().toShort()
}

/** A quarter of the samples are enough to know it by. */
private fun fewer(sound: ShortArray) = FloatArray(sound.size / 4) { i -> (0 until 4).sumOf { sound[4 * i + it].toInt() } / 4f }

/** Listens for [NAME] by laying it over the last bit of sound; [limit] is how much of that has to be the name. */
private class PretendEar(private val limit: Float) : RoomTuning.NameEar {
    private val name = fewer(NAME)
    private val norm = sqrt(name.fold(0f) { sum, x -> sum + x * x })
    private var recent = FloatArray(name.size + CHUNK / 4)
    private var rest = 0

    override fun hear(chunk: ShortArray): Pair<Float, Boolean> {
        val new = fewer(chunk)
        recent = recent.copyOfRange(new.size, recent.size) + new
        var best = 0f
        var all = name.indices.sumOf { recent[it].toDouble() * recent[it] }
        for (from in 0 until new.size) {
            var both = 0f
            for (i in name.indices) both += recent[from + i] * name[i]
            best = maxOf(best, abs(both) / (norm * sqrt(1_000f + all.toFloat())))
            all += recent[from + name.size].toDouble().pow(2) - recent[from].toDouble().pow(2)
        }
        if (--rest > 0) return best / limit to false
        return (best / limit to (best > limit)).also { if (it.second) rest = 10 }
    }

    override fun close() = Unit
}

/** A room with a speaker that distorts by [bend] when loud, and is [close] times as loud at the microphone as it is. */
private class ARoom(private val close: Float, private val bend: Float, seed: Long) {
    private val random = Random(seed)
    private val way = FloatArray(1_200) { (random.nextGaussian() * 0.05 * exp(-it / 300.0)).toFloat() }.also {
        it.fill(0f, 0, 10)
        it[10] = 0.8f
    }

    /** She says [her] at [volume], and what's known while she does. */
    fun take(her: FloatArray, volume: Int): RoomTuning.Take {
        val loud = 10f.pow((volume - 60) * 0.5f / 20)
        val out = FloatArray(her.size) { i ->
            val x = her[i] * loud
            (1 - bend) * x + bend * 6_000 * (tanh(x / 2_000) + 0.3f * (x / 6_000).coerceIn(-1f, 1f).let { it * it })
        }
        val chunks = (LEAD + her.size) / CHUNK + 2
        val mic = ShortArray(chunks * CHUNK) { n ->
            var s = random.nextGaussian().toFloat() * 4
            for (k in way.indices) s += way[k] * close * (out.getOrNull(n - LEAD - k) ?: continue)
            s.coerceIn(-32_768f, 32_767f).toInt().toShort()
        }
        val wrong = random.nextInt(1_200) - 600 // how far Android is off about what's sounding
        return RoomTuning.Take(volume, mic, her,
            handed = LongArray(chunks) { ((it + 3L) * CHUNK - LEAD).coerceIn(0, her.size.toLong()) },
            sounding = LongArray(chunks) { val at = (it + 1L) * CHUNK - LEAD; if (at <= 0) -1 else at + wrong })
    }

    /** The same on a speaker elsewhere: it was asked as the microphone began, and starts [late] samples after that. */
    fun away(her: FloatArray, volume: Int, late: Int): RoomTuning.Take {
        val here = take(her, volume)
        val before = (late - LEAD) / CHUNK * CHUNK
        val mic = ShortArray(before + here.mic.size) { if (it < before) (random.nextGaussian() * 4).toInt().toShort() else here.mic[it - before] }
        val chunks = mic.size / CHUNK
        return RoomTuning.Take(volume, mic, her, handed = LongArray(chunks) { her.size.toLong() }, sounding = LongArray(chunks) { (it + 1L) * CHUNK + random.nextInt(300) },
            behind = 160_000, begins = before + LEAD)
    }
}

private val sentences = List(4) { voice(6, 20L + it) }

private fun tune(room: ARoom, volumes: List<Int>, usual: Float, easier: Float?): RoomTuning.Tuned = RoomTuning.work(
    volumes.flatMapIndexed { i, volume -> List(2) { room.take(sentences[(2 * i + it) % 4], volume) } },
    listOf(NAME, NAME, NAME),
    ear = { if (it) easier?.let(::PretendEar) else PretendEar(usual) },
    voice = { { true } },
    each = { jobs -> jobs.parallelStream().map { it() }.toList() },
)

private fun loud(sound: ShortArray, from: Int, to: Int): Double = 10 * log10((from until to).sumOf { sound[it].toDouble() * sound[it] } / (to - from) + 1e-9)

fun main() {
    // Her voice barely reaches the microphone: nothing to gain, so everything stays as usual.
    val easy = tune(ARoom(0.2f, 0f, 1), listOf(50, 60), usual = 0.6f, easier = 0.55f)
    check(easy.heard.keys.toList() == listOf(50, 60), "it says how well she hears at each volume, quietest first (${easy.heard})")
    check(easy.heard.values.all { it >= 0.9f } && easy.best == 60, "in an easy room she hears her name at any volume")
    check(easy.way == 0 && !easy.easier, "and goes on listening the usual way")
    check(!easy.hearsHerself, "and doesn't take herself for someone else")

    // A loud speaker that distorts: that can't be taken out, so quieter is better.
    val hard = tune(ARoom(2f, 0.6f, 2), listOf(30, 80), usual = 0.6f, easier = null)
    check(hard.heard.getValue(30) > hard.heard.getValue(80) + 0.3f && hard.best == 30, "with a speaker that distorts, she hears better when it's quieter (${hard.heard})")
    check(!hard.easier, "without an easier wake word there's none to choose")

    // A wake word that's too strict for what's left of the name, and one that isn't.
    val strict = tune(ARoom(1f, 0.1f, 3), listOf(60), usual = 0.97f, easier = 0.6f)
    check(strict.easier, "an easier wake word is chosen where it hears the name more often (${strict.heard})")
    val herself = tune(ARoom(1f, 0.1f, 3), listOf(60), usual = 0.97f, easier = 0.02f)
    check(!herself.easier, "but not when her own voice comes near its limit")

    // What was learned is worth something: the next filter starts where this one stopped.
    val room = ARoom(1f, 0f, 4)
    val learned = tune(room, listOf(60), usual = 0.6f, easier = null).learned
    fun left(filter: EchoFilter): Double {
        val take = room.take(sentences[3], 60)
        val own = OwnVoice(filter)
        val played = Played()
        val out = take.mic.copyOf()
        var handed = 0
        for (c in take.handed.indices) {
            val upTo = take.handed[c].toInt()
            if (upTo > handed) played.add(take.her.copyOfRange(handed, upTo)).also { handed = upTo }
            val piece = out.copyOfRange(c * CHUNK, (c + 1) * CHUNK)
            own.remove(piece, if (handed > 0) played else null, take.sounding[c].takeIf { it >= 0 })
            piece.copyInto(out, c * CHUNK)
        }
        // Her first second and a half, after the moment it takes to find how far apart the two are.
        return loud(take.mic, LEAD + RATE / 2, LEAD + 2 * RATE) - loud(out, LEAD + RATE / 2, LEAD + 2 * RATE)
    }
    val fresh = left(EchoFilter())
    val known = left(EchoFilter().also { it.goOnFrom(learned) })
    check(known > fresh + 3, "what she learned takes her voice out sooner (%.0f dB instead of %.0f)".format(known, fresh))
    val same = EchoFilter().also { it.goOnFrom(learned) }.learned()
    check(same.contentEquals(learned), "and can be kept and taken up again")
    val broken = EchoFilter()
    broken.goOnFrom(FloatArray(5))
    broken.goOnFrom(learned.copyOf().also { it[7] = Float.NaN })
    check(broken.heardHer == 0, "a file that's cut short or broken is left alone")

    // Why she isn't heard over, from the same recordings.
    fun report(room: ARoom, change: (RoomTuning.Take) -> RoomTuning.Take = { it }) =
        RoomReport.of(List(2) { change(room.take(sentences[it], 60)) }, listOf(NAME)).single()
    val fine = report(ARoom(1f, 0f, 5))
    check(fine.out >= 15 && fine.moves == 0 && fine.lost == 0 && fine.found > fine.looks / 2 && RoomReport.reason(fine) == RoomReport.Reason.JUST_LOUD,
        "a plain speaker: she's just loud ($fine)")
    val bent = report(ARoom(1f, 1f, 5))
    check(RoomReport.reason(bent) == RoomReport.Reason.DISTORTED, "a speaker that distorts ($bent)")
    val over = report(ARoom(1f, 0f, 5)) { take ->
        val most = take.mic.maxOf { abs(it.toInt()) } / 5
        RoomTuning.Take(take.volume, ShortArray(take.mic.size) { take.mic[it].toInt().coerceIn(-most, most).toShort() }, take.her, take.handed, take.sounding)
    }
    check(RoomReport.reason(over) == RoomReport.Reason.OVERLOADED, "a microphone that's overloaded ($over)")
    // 60 ms of the microphone gone every second: the sound that comes after it is early, and comes late.
    val holes = report(ARoom(1f, 0f, 5)) { take ->
        val left = take.mic.filterIndexed { i, _ -> i % RATE >= RATE * 6 / 100 }.toShortArray()
        val chunks = left.size / CHUNK
        fun at(c: Int) = minOf((c + 1) * CHUNK * 100 / 94 / CHUNK, take.handed.size - 1)
        RoomTuning.Take(take.volume, left.copyOf(chunks * CHUNK), take.her, LongArray(chunks) { take.handed[at(it)] }, LongArray(chunks) { take.sounding[at(it)] },
            LongArray(chunks) { (it + 1) * 80_000_000L * 100 / 94 })
    }
    check(holes.lost > 200 && holes.moves > 2 && RoomReport.reason(holes) == RoomReport.Reason.LOSES_SOUND, "a tablet that loses sound ($holes)")
    val other = report(ARoom(1f, 0f, 5)) { take -> RoomTuning.Take(take.volume, room.take(voice(6, 99), 60).mic, take.her, take.handed, take.sounding) }
    check(RoomReport.reason(other) == RoomReport.Reason.NOT_FOUND, "a microphone she isn't in ($other)")

    // On a speaker elsewhere, which starts when it gets round to it.
    val late = 30_000
    val across = ARoom(1f, 0f, 6)
    val takes = listOf(20, 60).flatMap { volume -> List(2) { across.away(sentences[it], volume, late) } }
    val there = RoomTuning.work(takes, listOf(NAME), ear = { if (it) null else PretendEar(0.6f) }, voice = { { true } })
    check(there.heard.values.all { it >= RoomTuning.GOOD } && there.best == 60, "she can be tuned to a speaker elsewhere (${there.heard})")
    val far = RoomReport.of(takes, listOf(NAME)).last()
    check(far.out >= 15 && far.moves == 0 && far.found > far.looks / 2 && abs(far.off - late / 16) < 120, "and it's known how long that took to begin ($far)")
    // Said while she isn't found yet: it's in what's gone over once she is.
    val soon = FloatArray(takes[2].mic.size).also { all -> NAME.forEachIndexed { i, s -> all[takes[2].begins + RATE / 4 + i] = s.toFloat() } }
    fun caught(back: Boolean): Boolean {
        val ear = PretendEar(0.6f)
        var heard = false
        RoomTuning.replay(takes[2], EchoFilter().also { it.goOnFrom(there.learned) }, soon) { piece, own ->
            if (back) own.again.forEach { if (ear.hear(it).second) heard = true }
            if (ear.hear(piece).second) heard = true
        }
        return heard
    }
    check(caught(back = true) && !caught(back = false), "a name said just as she begins is caught by going back over it")

    check(RoomTuning.volumes(50, 20..100, elsewhere = false) == listOf(30, 40, 50, 60), "the volumes to try are around the one she has")
    check(RoomTuning.volumes(95, 20..100, elsewhere = false) == listOf(80, 90, 100), "and within her limits")
    check(RoomTuning.volumes(8, 5..100, elsewhere = true) == listOf(10, 20, 30), "a speaker that's been turned down is tried louder")
    check(RoomTuning.quiet(30) == 18, "early and late she's quieter")

    check(RoomTuning.inTen(1f) == "every time" && RoomTuning.inTen(0.72f) == "7 times in 10" && RoomTuning.inTen(0.02f) == "hardly ever", "how often, in words")

    if (failures > 0) {
        println("$failures check(s) failed")
        kotlin.system.exitProcess(1)
    }
    println("All room checks passed.")
}
