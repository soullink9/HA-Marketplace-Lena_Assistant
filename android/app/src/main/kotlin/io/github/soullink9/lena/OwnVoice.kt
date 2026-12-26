package io.github.soullink9.lena

import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.exp
import kotlin.math.hypot
import kotlin.math.log10
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sin
import kotlin.math.sqrt

/**
 * Taking her own voice out of the microphone, so you can be heard while she speaks ([CutInListener]).
 *
 * A display's speaker is right beside its microphone: there, she's ten to thirty decibels louder than someone across
 * the room, and no wake word finds her name under that. Android has echo cancelling of its own, but on many tablets it
 * only works in a phone call. So Lena does it herself: she knows exactly what she's playing ([Played], from
 * [VoicePlayer]), learns what this device and room make of it on the way to the microphone ([EchoFilter]), and
 * subtracts that. A ringing alarm is taken out the same way ([StopWord]); that's a [tune], with long notes and parts that
 * repeat.
 *
 * Plain Kotlin, checked by tests/app/echo_check; docs/development/Cutting-In.md has the measurements.
 */
class OwnVoice(private val filter: EchoFilter = EchoFilter(), private val tune: Boolean = false) {
    companion object {
        /** 16 kHz samples in one piece of microphone sound. */
        const val CHUNK = 1280

        /** What she's playing is taken this much earlier than it's heard, so the filter always has all it needs. */
        private const val EARLY = 400

        /** Pieces between two looks at how far the sound and the microphone are apart: at first, and once it's known. */
        private const val LOOK_FIRST = 3
        private const val LOOK_AGAIN = 25

        /** The same while it could be anywhere within a few seconds, a speaker elsewhere: each look sees only one of them. */
        private const val LOOK_WIDE = 1

        /** Less of what she should sound like than this in the microphone, for so many pieces, and that speaker is silent. */
        private const val THERE = 0.3f
        private const val GONE = 3

        /** Pieces of her speaking, once that's known, before what's left says anything about someone else. */
        private const val SETTLE = 6

        /** How far back it goes over what the microphone heard, once she's found in it: 4 seconds, in pieces. */
        private const val BACK = 50

        /** And how much of that from before she began. */
        private const val ROOM = 12
    }

    private val delay = Delay()
    private var heard = 0L // microphone samples so far
    private var played: Played? = null

    /** Sample n of the microphone holds sample n + [apart] of what she played; null until it's been found. */
    private var apart: Long? = null
    private var moved: Long? = null // another distance, seen once
    private var sinceLook = 0
    private var tried = 0 // seconds looked in, one after the other, for a speaker elsewhere
    private var missing = 0 // pieces in a row she wasn't in, though she should be
    private var settled = 0
    private val block = FloatArray(EchoFilter.BLOCK)
    private val reference = FloatArray(EchoFilter.BLOCK)
    private val plain = ShortArray(CHUNK + EchoFilter.BLOCK)
    private val raw = ArrayDeque<ShortArray>() // the last pieces of the microphone, as it heard them

    /** Whether a voice that isn't hers was in the last piece, as far as the sound alone tells. */
    val someoneElse: Boolean get() = settled >= SETTLE && filter.someoneElse

    /** Which sample of what she's playing is in the microphone now; null while that isn't known. */
    val hearing: Long? get() = apart?.plus(heard)

    /**
     * The pieces before the last one once more, this time without her: it takes her a second or so to be found when she
     * begins, and a wake word that has just heard her that loud is deaf to a name said soon after. Empty but for the
     * moment she's found; whoever listens for a name listens to these first.
     */
    var again: List<ShortArray> = emptyList()
        private set

    /**
     * One [chunk] of the microphone without her voice, in place. [now] is what's playing, and [sounding] which of its
     * samples comes out of the speaker as the chunk ends, as well as Android can say; null while she's silent. On a
     * speaker elsewhere it's the most that can have been played by now, and it may be up to [behind] samples less.
     */
    fun remove(chunk: ShortArray, now: Played?, sounding: Long?, behind: Int = 0) {
        if (now !== played) {
            played = now
            apart = null
            moved = null
            delay.clear()
            sinceLook = 0
            tried = 0
            missing = 0
            settled = 0
        }
        delay.hear(chunk, heard)
        heard += chunk.size
        val lost = apart == null
        if (now != null && sounding != null) look(now, sounding, behind)
        val from = apart
        again = if (now != null && from != null && lost) goBack(now, from) else emptyList()
        raw.addLast(chunk.copyOf())
        if (raw.size > BACK) raw.removeFirst()
        if (behind > 0) {
            // What the microphone heard, as late as the filter gives it back.
            plain.copyInto(plain, 0, CHUNK, CHUNK + EchoFilter.BLOCK)
            chunk.copyInto(plain, EchoFilter.BLOCK)
        }
        takeOut(chunk, if (from == null) null else now, heard - chunk.size + (from ?: 0))
        // A speaker elsewhere stops when it gets round to it, and doesn't tell. Taking her out of a room she isn't in
        // would put her in there instead.
        if (behind > 0 && from != null && settled >= SETTLE) {
            missing = if (filter.there < THERE) missing + 1 else 0
            if (missing > 0) plain.copyInto(chunk, 0, 0, CHUNK)
            if (missing >= GONE) {
                apart = null
                moved = null
                missing = 0
                settled = 0
            }
        }
    }

    /** [chunk] without what she was [playing] from sample [at] on, in place. */
    private fun takeOut(chunk: ShortArray, playing: Played?, at: Long) {
        for (b in chunk.indices step EchoFilter.BLOCK) {
            for (i in block.indices) block[i] = chunk[b + i].toFloat()
            if (playing == null) reference.fill(0f) else playing.copy(at + b + EARLY, reference)
            filter.next(block, reference)
            for (i in block.indices) chunk[b + i] = block[i].toInt().coerceIn(-32768, 32767).toShort()
        }
        if (reference.any { it != 0f }) settled++
    }

    /** What the microphone heard since just before she began, now that it's known where she is in it ([again]). */
    private fun goBack(playing: Played, from: Long): List<ShortArray> {
        val first = heard - CHUNK * (raw.size + 1) + from // the sample of hers the oldest piece begins with
        val before = (-first / CHUNK - ROOM).coerceIn(0, raw.size.toLong()).toInt()
        if (before == raw.size) return emptyList()
        takeOut(raw[before].copyOf(), null, 0) // what the filter still holds of the piece just now goes with this one
        return raw.drop(before).mapIndexed { i, piece ->
            piece.copyOf().also { takeOut(it, playing, first + (before + i).toLong() * CHUNK) }
        }
    }

    /** Finds how far apart the two are, and notices when that changes (Android ran out of sound for a moment). */
    private fun look(now: Played, sounding: Long, behind: Int) {
        if (++sinceLook < if (apart != null) LOOK_AGAIN else if (behind > 0) LOOK_WIDE else LOOK_FIRST) return
        sinceLook = 0
        val about = if (behind == 0) sounding - heard else apart ?: (sounding - heard - tried * Delay.STEP).also {
            tried = (tried + 1) % (behind / Delay.STEP + 1)
        }
        val found = delay.find(now, about, sure = behind > 0 && apart == null, tune) ?: return
        val before = apart
        when {
            before == null -> apart = found
            abs(found - before) <= 8 -> moved = null
            // The same new distance twice in a row: it really moved. What the room does to her voice hasn't.
            moved?.let { abs(it - found) <= 8 } == true -> {
                apart = found
                moved = null
                settled = 0
            }
            else -> {
                moved = found
                sinceLook = LOOK_AGAIN - LOOK_FIRST
            }
        }
    }
}

/** What she's playing, as 16 kHz sound, from its first sample on; the last few seconds are kept, or [all] of it. */
class Played(private val all: Boolean = false) {
    private companion object {
        const val KEPT = 1 shl 17 // 8 seconds
    }

    private var ring = FloatArray(KEPT)

    /** How many samples she's played (or handed to Android to play) so far. */
    @Volatile
    var total = 0L
        private set

    /** The next [count] samples of [sound], on the 16-bit scale. */
    @Synchronized
    fun add(sound: FloatArray, count: Int = sound.size) {
        while (all && total + count > ring.size) ring = ring.copyOf(ring.size * 2)
        for (i in 0 until count) ring[((total + i) and (ring.size - 1L)).toInt()] = sound[i]
        total += count
    }

    /** Fills [into] with the samples from [from] on; silence where there aren't any (yet, or any more). */
    @Synchronized
    fun copy(from: Long, into: FloatArray) {
        for (i in into.indices) {
            val n = from + i
            into[i] = if (n < 0 || n >= total || n < total - ring.size) 0f else ring[(n and (ring.size - 1L)).toInt()]
        }
    }
}

/** How far what she plays and what the microphone hears are apart, found by laying one over the other. */
internal class Delay {
    companion object {
        private const val SIZE = 1 shl 15
        private const val HEARD = 1 shl 14 // about a second of the microphone
        private const val EITHER_WAY = 8_000 // half a second around where Android says it is
        private const val LOUD = 100.0 // she has to be playing something, on the 16-bit scale
        private const val CLEAR = 9.0 // how far the best match has to stand out from the rest
        private const val NEAR = 2_400 // in a tune: 150 ms, more than Android is usually wrong by
        private const val FADE = 800f // 50 ms, at each end of a stretch of a tune
        private const val PARTS = 32 // of what she's playing there, about 60 ms each

        /** From one place to look in to the next, when it could be anywhere: they overlap a little. */
        const val STEP = 14_000
    }

    private val fft = Fft(SIZE)
    private val ring = FloatArray(HEARD)
    private var end = 0L
    private val mic = FloatArray(HEARD)
    private val her = FloatArray(HEARD + 2 * EITHER_WAY)
    private val aRe = FloatArray(SIZE)
    private val aIm = FloatArray(SIZE)

    fun clear() = ring.fill(0f)

    fun hear(chunk: ShortArray, at: Long) {
        for (i in chunk.indices) ring[((at + i) % HEARD).toInt()] = chunk[i].toFloat()
        end = at + chunk.size
    }

    /**
     * The distance, close to [about]; null while it can't be told for sure. To be [sure] while [about] is only one guess
     * of many, she has to be speaking most of the time there: a few words at the edge match any noise a little. A [tune]
     * fits almost as well one round earlier or later, so there a match close to [about] wins from any further away.
     */
    fun find(played: Played, about: Long, sure: Boolean = false, tune: Boolean = false): Long? {
        val start = end - HEARD
        for (i in 0 until HEARD) mic[i] = ring[Math.floorMod(start + i, HEARD.toLong()).toInt()]
        played.copy(start + about - EITHER_WAY, her)
        var power = 0.0
        for (v in her) power += v * v
        if (sqrt(power / her.size) < LOUD) return null
        if (sure && (0 until PARTS).count { part ->
                val size = her.size / PARTS
                sqrt((part * size until (part + 1) * size).sumOf { her[it].toDouble() * her[it] } / size) >= LOUD
            } < PARTS / 2) return null
        // Both at once: the microphone as the real part and she as the imaginary one.
        for (i in 0 until SIZE) {
            aRe[i] = if (i < HEARD) mic[i] * (if (tune) fade(i, HEARD) else 1f) else 0f
            aIm[i] = if (i < her.size) her[i] * (if (tune) fade(i, her.size) else 1f) else 0f
        }
        fft.forward(aRe, aIm)
        val low = SIZE * 300 / 16_000
        val high = SIZE * 5_000 / 16_000
        val re = FloatArray(SIZE)
        val im = FloatArray(SIZE)
        for (k in low..high) {
            val j = SIZE - k
            val mRe = (aRe[k] + aRe[j]) / 2
            val mIm = (aIm[k] - aIm[j]) / 2
            val hRe = (aIm[k] + aIm[j]) / 2
            val hIm = (aRe[j] - aRe[k]) / 2
            // Only how the two line up counts, not how loud each pitch is.
            val cRe = hRe * mRe + hIm * mIm
            val cIm = hIm * mRe - hRe * mIm
            val size = hypot(cRe, cIm) + 1e-6f
            re[k] = cRe / size
            im[k] = cIm / size
            re[j] = re[k]
            im[j] = -im[k]
        }
        fft.back(re, im)
        var sum = 0.0
        for (i in 0..2 * EITHER_WAY) sum += abs(re[i])
        val clear = CLEAR * sum / (2 * EITHER_WAY + 1)
        for (reach in if (tune) listOf(NEAR, EITHER_WAY) else listOf(EITHER_WAY)) {
            val best = (EITHER_WAY - reach..EITHER_WAY + reach).maxBy { abs(re[it]) }
            if (abs(re[best]) >= clear) return about - EITHER_WAY + best
        }
        return null
    }

    /** A stretch cut out of a long note begins and ends with a click, and those would line up instead of the tune, so its ends fade. */
    private fun fade(i: Int, size: Int) = min(1f, min(i, size - 1 - i) / FADE)
}

/** How her voice is taken out. What suits one device and room best isn't best in another ([RoomTuning]). */
data class Way(
    /** How many times over what's probably left of her is turned down. More hides more of her, and a little more of you. */
    val firmness: Float = 8f,
    /** Her pitches are never turned down further than this. */
    val least: Float = 0.01f,
)

/**
 * The echo canceller: a filter that learns the way from the speaker to the microphone (the direct sound and a quarter
 * of a second of the room) and subtracts what it predicts, then turns down what's left of her pitch by pitch.
 *
 * It's a partitioned frequency-domain Kalman filter (Enzner and Vary, 2006; Kuech and others, 2014). It weighs what it
 * doesn't know yet against how much else is in the microphone, so it keeps still while you talk over her instead of
 * learning your voice as hers.
 */
class EchoFilter(val way: Way = Way()) {
    companion object {
        const val BLOCK = 256
        private const val SIZE = 2 * BLOCK
        private const val BINS = BLOCK + 1
        private const val PARTS = 16
        private const val TURNS = 2

        /** How much of what it knows it trusts from one block to the next; the rest lets it follow a changing room. */
        private const val KEEP = 0.9995f * 0.9995f

        private const val LOW = 6 // 190 Hz to 3.4 kHz, where voices are
        private const val HIGH = 110

        /** Blocks of her speaking to learn from before it says anything about someone else. */
        private const val LEARN = 60

        /** How many numbers [learned] is. */
        const val STATE = 3 * PARTS * BINS + 2 * BINS
        private const val CLEARLY = 1.5
        private const val EVERY = 5 // blocks (80 ms) between two answers to that
    }

    private val fft = Fft(SIZE)
    private val wRe = Array(PARTS) { FloatArray(BINS) }
    private val wIm = Array(PARTS) { FloatArray(BINS) }
    private val unsure = Array(PARTS) { p -> FloatArray(BINS) { exp(-p / 3f) } }
    private val xRe = Array(PARTS) { FloatArray(BINS) }
    private val xIm = Array(PARTS) { FloatArray(BINS) }
    private var newest = 0
    private var turn = 0
    private val before = FloatArray(BLOCK) // what she played in the block before
    private val noise = FloatArray(BINS) { 1e4f }
    private var silentFor = PARTS + 1
    private val re = FloatArray(SIZE)
    private val im = FloatArray(SIZE)
    private val eRe = FloatArray(BINS)
    private val eIm = FloatArray(BINS)
    private val kRe = FloatArray(BINS)
    private val kIm = FloatArray(BINS)

    // Turning down what's left
    private val window = FloatArray(SIZE) { sin(PI * it / SIZE).toFloat() }
    private val lastLeft = FloatArray(BLOCK)
    private val lastEcho = FloatArray(BLOCK)
    private val overlap = FloatArray(BLOCK)
    private val left = FloatArray(BLOCK)
    private val echo = FloatArray(BLOCK)
    private val meanEcho = FloatArray(BINS)
    private val meanLeft = FloatArray(BINS)
    private val together = DoubleArray(BINS) { 1e-3 }
    private val spread = DoubleArray(BINS) { 1.0 }
    private val rest = FloatArray(BINS)
    private val gain = FloatArray(BINS) { 1f }

    // Someone else
    private val smooth = FloatArray(BINS)
    private val room = FloatArray(BINS) { 1e12f }
    private var alike = 0f
    private var expected = 1f

    /** How much of what it expects of her is really in the microphone, lately: about 1 while she's heard, 0 once she isn't. */
    val there: Float get() = alike / expected

    /** Blocks of her speaking it has learned from; 0 while it knows nothing about this device and room. */
    @Volatile
    var heardHer = 0
        private set
    private val more = ArrayDeque<Float>()
    private var blocks = 0
    private var usual = 0.0
    private var varies = 9.0

    /**
     * Whether there was more in the last sixth of a second than the room and what's left of her account for: someone
     * else's voice, or another sound close by.
     */
    var someoneElse = false
        private set

    /**
     * What it knows about the way from the speaker to the microphone, as plain numbers, to go on from later
     * ([goOnFrom]): how sound travels in this device and room, not what was said there.
     */
    @Synchronized
    fun learned(): FloatArray {
        val all = FloatArray(STATE)
        var at = 0
        for (part in listOf(wRe, wIm, unsure)) for (p in part) {
            p.copyInto(all, at)
            at += BINS
        }
        for (k in 0 until BINS) {
            all[at + k] = together[k].toFloat()
            all[at + BINS + k] = spread[k].toFloat()
        }
        return all
    }

    /** Starts from what another one had [learned]; anything that isn't that is left alone, and it learns afresh. */
    @Synchronized
    fun goOnFrom(learned: FloatArray) {
        if (learned.size != STATE || learned.any { !it.isFinite() }) return
        var at = 0
        for (part in listOf(wRe, wIm, unsure)) for (p in part) {
            learned.copyInto(p, 0, at, at + BINS)
            at += BINS
        }
        for (k in 0 until BINS) {
            together[k] = learned[at + k].toDouble()
            spread[k] = learned[at + BINS + k].toDouble()
        }
        heardHer = LEARN + 1
    }

    /** One block: [mic] becomes what's in it besides [her], what she was playing. */
    @Synchronized // the last listener may still be handing its microphone on when the next one starts
    fun next(mic: FloatArray, her: FloatArray) {
        if (her.any { it != 0f }) {
            silentFor = 0
            heardHer++
        } else silentFor++
        remember(her)
        if (silentFor <= PARTS) subtract(mic) else {
            mic.copyInto(left)
            echo.fill(0f)
        }
        turnDown(mic)
    }

    /** Her newest block, as pitches. */
    private fun remember(her: FloatArray) {
        newest = (newest + PARTS - 1) % PARTS
        before.copyInto(re)
        her.copyInto(re, BLOCK)
        her.copyInto(before)
        im.fill(0f)
        fft.forward(re, im)
        re.copyInto(xRe[newest], 0, 0, BINS)
        im.copyInto(xIm[newest], 0, 0, BINS)
    }

    /** [left] is [mic] without the predicted [echo]; then the prediction is made better. */
    private fun subtract(mic: FloatArray) {
        re.fill(0f)
        im.fill(0f)
        for (p in 0 until PARTS) {
            val a = xRe[(newest + p) % PARTS]
            val b = xIm[(newest + p) % PARTS]
            val c = wRe[p]
            val d = wIm[p]
            for (k in 0 until BINS) {
                re[k] += a[k] * c[k] - b[k] * d[k]
                im[k] += a[k] * d[k] + b[k] * c[k]
            }
        }
        mirror()
        fft.back(re, im)
        var both = 0f
        var hers = 0f
        for (i in 0 until BLOCK) {
            echo[i] = re[BLOCK + i]
            left[i] = mic[i] - echo[i]
            both += mic[i] * echo[i]
            hers += echo[i] * echo[i]
        }
        alike = 0.9f * alike + 0.1f * both
        expected = 0.9f * expected + 0.1f * hers + 1f
        re.fill(0f, 0, BLOCK)
        left.copyInto(re, BLOCK)
        im.fill(0f)
        fft.forward(re, im)
        re.copyInto(eRe, 0, 0, BINS)
        im.copyInto(eIm, 0, 0, BINS)
        for (k in 0 until BINS) noise[k] = 0.8f * noise[k] + 0.2f * (eRe[k] * eRe[k] + eIm[k] * eIm[k])
        // How much there is to explain at each pitch: what isn't known about the filter yet, and everything else.
        for (k in 0 until BINS) kRe[k] = noise[k] + 1e-3f
        for (p in 0 until PARTS) {
            val a = xRe[(newest + p) % PARTS]
            val b = xIm[(newest + p) % PARTS]
            val u = unsure[p]
            for (k in 0 until BINS) kRe[k] += 0.5f * u[k] * (a[k] * a[k] + b[k] * b[k])
        }
        kRe.copyInto(kIm)
        turn = (turn + 1) % TURNS
        for (p in 0 until PARTS) {
            val a = xRe[(newest + p) % PARTS]
            val b = xIm[(newest + p) % PARTS]
            val u = unsure[p]
            val c = wRe[p]
            val d = wIm[p]
            for (k in 0 until BINS) {
                val g = u[k] / kIm[k]
                re[k] = g * (a[k] * eRe[k] + b[k] * eIm[k])
                im[k] = g * (a[k] * eIm[k] - b[k] * eRe[k])
                u[k] *= KEEP * (1 - 0.5f * g * (a[k] * a[k] + b[k] * b[k]))
            }
            for (k in 0 until BINS) {
                c[k] += re[k]
                d[k] += im[k]
                u[k] += (1 - KEEP) * (c[k] * c[k] + d[k] * d[k])
            }
            // Only the first half is this part's own sound; the rest belongs to the next part. Taking it out is most
            // of the work, so the parts take turns.
            if (p % TURNS == turn) {
                c.copyInto(re)
                d.copyInto(im)
                mirror()
                fft.back(re, im)
                re.fill(0f, BLOCK, SIZE)
                im.fill(0f)
                fft.forward(re, im)
                re.copyInto(c, 0, 0, BINS)
                im.copyInto(d, 0, 0, BINS)
            }
        }
    }

    /** The upper half of a real sound's pitches, from the lower. */
    private fun mirror() {
        im[0] = 0f
        im[BLOCK] = 0f
        for (k in 1 until BLOCK) {
            re[SIZE - k] = re[k]
            im[SIZE - k] = -im[k]
        }
    }

    /**
     * What's [left] into [out], with every pitch where it's mostly still her turned down. How much of her is left at
     * each pitch is learned from how it rises and falls with the prediction, so your voice doesn't count as hers.
     */
    private fun turnDown(out: FloatArray) {
        var loud = 0.0
        for (i in 0 until BLOCK) {
            re[i] = lastEcho[i] * window[i]
            re[BLOCK + i] = echo[i] * window[BLOCK + i]
        }
        im.fill(0f)
        fft.forward(re, im)
        val predicted = kRe // borrowed: its work is done for this block
        for (k in 0 until BINS) {
            predicted[k] = re[k] * re[k] + im[k] * im[k]
            loud += predicted[k]
        }
        for (i in 0 until BLOCK) {
            re[i] = lastLeft[i] * window[i]
            re[BLOCK + i] = left[i] * window[BLOCK + i]
        }
        im.fill(0f)
        fft.forward(re, im)
        left.copyInto(lastLeft)
        echo.copyInto(lastEcho)
        var there = 0.0
        var expected = 0.0
        for (k in 0 until BINS) {
            val power = re[k] * re[k] + im[k] * im[k]
            if (loud > 1e6) {
                val dE = (predicted[k] - meanEcho[k]).toDouble()
                val dL = (power - meanLeft[k]).toDouble()
                meanEcho[k] += 0.05f * dE.toFloat()
                meanLeft[k] += 0.05f * dL.toFloat()
                together[k] += 0.01 * (dE * dL - together[k])
                spread[k] += 0.01 * (dE * dE - spread[k])
            }
            val leak = (together[k] / (spread[k] + 1)).coerceIn(0.0003, 1.0).toFloat()
            rest[k] = max(leak * predicted[k], 0.6f * rest[k])
            val g = max(1 - way.firmness * rest[k] / (power + 1), way.least)
            gain[k] = if (g > gain[k]) (g + gain[k]) / 2 else g
            smooth[k] = 0.7f * smooth[k] + 0.3f * power
            room[k] = min(room[k] * 1.003f, smooth[k])
            if (k in LOW until HIGH) {
                there += power
                expected += 2 * rest[k] + 3 * room[k]
            }
            re[k] *= gain[k]
            im[k] *= gain[k]
        }
        listen((10 * log10((there + 1) / (expected + 1))).toFloat())
        mirror()
        fft.back(re, im)
        for (i in 0 until BLOCK) {
            out[i] = re[i] * window[i] + overlap[i]
            overlap[i] = re[BLOCK + i] * window[BLOCK + i]
        }
    }

    /**
     * By how many [db] there's more than expected, averaged over a sixth of a second. While she's still learning a
     * device or a room it's often some, so it only counts when it's clearly more than has been usual lately.
     */
    private fun listen(db: Float) {
        more.addLast(db)
        while (more.size > 2 * EVERY) more.removeFirst()
        if (++blocks % EVERY != 0 || silentFor > EVERY) return
        val now = more.average()
        someoneElse = heardHer > LEARN && now > max(1.0, usual + CLEARLY * sqrt(varies))
        // Someone talking shouldn't become usual, but what stays that way does in the end.
        val step = if (someoneElse) 0.005 else 0.02
        varies += step * ((now - usual) * (now - usual) - varies)
        usual += step * (now - usual)
    }
}

/** A fast Fourier transform of [size] (a power of two) complex numbers, in place. */
class Fft(private val size: Int) {
    private val cosines = FloatArray(size / 2) { cos(2 * PI * it / size).toFloat() }
    private val sines = FloatArray(size / 2) { sin(2 * PI * it / size).toFloat() }
    private val bits = 32 - Integer.numberOfTrailingZeros(size)

    /** From sound to pitches. */
    fun forward(re: FloatArray, im: FloatArray) = run(re, im)

    /** And back, at the original size. */
    fun back(re: FloatArray, im: FloatArray) {
        run(im, re) // swapping the two parts turns it around
        val scale = 1f / size
        for (i in 0 until size) {
            re[i] *= scale
            im[i] *= scale
        }
    }

    private fun run(re: FloatArray, im: FloatArray) {
        for (i in 0 until size) {
            val j = Integer.reverse(i) ushr bits
            if (j > i) {
                val a = re[i]
                re[i] = re[j]
                re[j] = a
                val b = im[i]
                im[i] = im[j]
                im[j] = b
            }
        }
        var half = 1
        while (half < size) {
            val step = size / (2 * half)
            var start = 0
            while (start < size) {
                var t = 0
                for (i in start until start + half) {
                    val j = i + half
                    val c = cosines[t]
                    val s = sines[t]
                    val a = re[j] * c + im[j] * s
                    val b = im[j] * c - re[j] * s
                    re[j] = re[i] - a
                    im[j] = im[i] - b
                    re[i] += a
                    im[i] += b
                    t += step
                }
                start += 2 * half
            }
            half *= 2
        }
    }
}

/** Sound at [rate] turned into 16 kHz as it comes, for [Played]: sample n of it is what plays at n/16000 of a second. */
class To16k(private val rate: Int) {
    private companion object {
        const val SIDE = 24 // samples of the slower of the two rates looked at on each side
    }

    private val common = generateSequence(rate to 16_000) { (a, b) -> if (b == 0) null else b to a % b }.last().first
    private val up = 16_000 / common
    private val down = rate / common
    private val reach = if (rate > 16_000) SIDE * rate / 16_000 + 1 else SIDE

    /** For each place an outcoming sample can fall between two incoming ones, how much each one around it counts. */
    private val weights = Array(up) { phase ->
        val pass = min(1.0, 16_000.0 / rate) * 0.95
        val w = DoubleArray(2 * reach) { i ->
            val x = i - reach + 1 - phase.toDouble() / up
            val sinc = if (x == 0.0) 1.0 else sin(PI * pass * x) / (PI * pass * x)
            sinc * (0.5 + 0.5 * cos(PI * (x / (reach + 1)).coerceIn(-1.0, 1.0)))
        }
        val sum = w.sum()
        FloatArray(2 * reach) { (w[it] / sum).toFloat() }
    }
    private var kept = FloatArray(reach) // the first sample has silence before it
    private var first = -reach.toLong() // which incoming sample kept[0] is
    private var next = 0L // the sample that comes out next

    /** The next piece of sound in; as much as can be told by now comes out. */
    fun next(sound: FloatArray): FloatArray {
        kept += sound
        val known = first + kept.size
        val out = ArrayList<Float>(sound.size * 16_000 / rate + 2)
        while (true) {
            val at = next * down / up
            if (at + reach >= known) break
            val w = weights[(next * down % up).toInt()]
            val from = (at - reach + 1 - first).toInt()
            var sum = 0f
            for (i in w.indices) sum += w[i] * kept[from + i]
            out += sum
            next++
        }
        val drop = (next * down / up - reach - first).toInt().coerceIn(0, kept.size)
        kept = kept.copyOfRange(drop, kept.size)
        first += drop
        return out.toFloatArray()
    }
}
