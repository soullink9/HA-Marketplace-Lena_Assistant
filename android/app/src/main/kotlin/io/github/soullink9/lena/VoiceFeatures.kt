package io.github.soullink9.lena

import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.ln
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.sin
import kotlin.math.sqrt

/**
 * What the voice model hears ([SpeakerModel]): the speech in a recording without the silence around it
 * ([speech]), as 80 log-mel numbers every 10 ms ([features]), computed exactly as Kaldi does, which is what the
 * model was trained on.
 * Plain Kotlin, so `tests/app/voice_check` can compare it with Kaldi's own numbers away from Android.
 */
object VoiceFeatures {
    const val RATE = 16_000
    const val MELS = 80

    /** More speech than this adds nothing but time. */
    private const val MOST_SECONDS = 8

    private const val WINDOW = 400 // 25 ms
    private const val HOP = 160 // 10 ms
    private const val FFT = 512
    private const val LOWEST_HZ = 20.0
    private const val PRE_EMPHASIS = 0.97
    private const val SMALLEST = 1.1920928955078125e-7 // Kaldi's floor before the logarithm

    private const val BLOCK = RATE / 50 // 20 ms, for telling speech from silence
    private const val AROUND = 5 // blocks kept on each side of speech: soft starts and ends of words
    private const val QUIETEST = 20.0 // below this level it's silence, however quiet the room

    /**
     * A voice may be this quiet: a tablet in a frame, across the room. Android asks for about 80 from someone
     * talking a meter away. Then it has to stand out from the room ([CLEAR]), or it's only the room.
     */
    private const val QUIET_VOICE = 200.0
    private const val CLEAR = 3

    /** Kaldi's own "povey" window, which the model was trained with. */
    private val window = DoubleArray(WINDOW) { (0.5 - 0.5 * cos(2 * PI * it / (WINDOW - 1))).pow(0.85) }

    /** Each mel band's first FFT bin and its weights from there on. */
    private val bands: List<Pair<Int, DoubleArray>> = run {
        fun mel(hz: Double) = 1127.0 * ln(1 + hz / 700)
        val low = mel(LOWEST_HZ)
        val step = (mel(RATE / 2.0) - low) / (MELS + 1)
        List(MELS) { band ->
            val left = low + band * step
            val centre = left + step
            val right = centre + step
            val weights = DoubleArray(FFT / 2) { bin ->
                val m = mel(bin * RATE.toDouble() / FFT)
                max(0.0, min((m - left) / (centre - left), (right - m) / (right - centre)))
            }
            val first = weights.indexOfFirst { it > 0 }.coerceAtLeast(0)
            val last = weights.indexOfLast { it > 0 }
            first to (if (last < first) DoubleArray(0) else weights.copyOfRange(first, last + 1))
        }
    }

    /**
     * Only the speech in [sound] (16 kHz): the stretches clearly louder than the room, joined up, at most
     * [MOST_SECONDS] of it. Empty when nobody spoke.
     */
    fun speech(sound: ShortArray): ShortArray {
        val levels = levels(sound)
        val blocks = levels.size
        if (blocks == 0) return ShortArray(0)
        val sorted = levels.sortedArray()
        // The room is its quietest moments; the voice its loudest. Speech is what stands clear of the room, but
        // a recording that's all speech has no quiet moments, so the line never goes above a quarter of the voice.
        val room = sorted[blocks / 10]
        val voice = sorted[(blocks * 95 / 100).coerceAtMost(blocks - 1)]
        if (voice < QUIET_VOICE && voice < room * CLEAR) return ShortArray(0)
        val line = max(QUIETEST, min(room * 2.5, voice / 4))
        val keep = BooleanArray(blocks)
        for (b in 0 until blocks) if (levels[b] > line) {
            for (k in max(0, b - AROUND)..min(blocks - 1, b + AROUND)) keep[k] = true
        }
        val kept = (0 until blocks).filter { keep[it] }.take(MOST_SECONDS * 50)
        val out = ShortArray(kept.size * BLOCK)
        kept.forEachIndexed { n, b -> sound.copyInto(out, n * BLOCK, b * BLOCK, (b + 1) * BLOCK) }
        return out
    }

    /** How loud the voice in [sound] is at its loudest, from 0 to 32,767. */
    fun loudness(sound: ShortArray): Int {
        val sorted = levels(sound).sortedArray()
        return if (sorted.isEmpty()) 0 else sorted[(sorted.size * 95 / 100).coerceAtMost(sorted.size - 1)].toInt()
    }

    /** The level of each block of [sound]. */
    private fun levels(sound: ShortArray) = DoubleArray(sound.size / BLOCK) { b ->
        var sum = 0.0
        for (i in b * BLOCK until (b + 1) * BLOCK) sum += sound[i].toDouble() * sound[i]
        sqrt(sum / BLOCK)
    }

    /**
     * The model's input for [speech]: a row of [MELS] numbers for every 10 ms, each band's average taken away, so
     * the room and the microphone matter less. Empty for less than one window of sound.
     */
    fun features(speech: ShortArray): Array<FloatArray> {
        val frames = if (speech.size < WINDOW) 0 else 1 + (speech.size - WINDOW) / HOP
        val re = DoubleArray(FFT)
        val im = DoubleArray(FFT)
        val rows = Array(frames) { frame ->
            re.fill(0.0)
            im.fill(0.0)
            var average = 0.0
            for (i in 0 until WINDOW) average += speech[frame * HOP + i]
            average /= WINDOW
            for (i in 0 until WINDOW) re[i] = speech[frame * HOP + i] - average
            for (i in WINDOW - 1 downTo 1) re[i] -= PRE_EMPHASIS * re[i - 1]
            re[0] -= PRE_EMPHASIS * re[0]
            for (i in 0 until WINDOW) re[i] *= window[i]
            transform(re, im)
            FloatArray(MELS) { band ->
                val (first, weights) = bands[band]
                var energy = 0.0
                for (k in weights.indices) {
                    val bin = first + k
                    energy += weights[k] * (re[bin] * re[bin] + im[bin] * im[bin])
                }
                ln(max(energy, SMALLEST)).toFloat()
            }
        }
        for (band in 0 until MELS) {
            var sum = 0.0
            for (row in rows) sum += row[band]
            val average = (sum / max(1, frames)).toFloat()
            for (row in rows) row[band] -= average
        }
        return rows
    }

    /** The fast Fourier transform, in place, of [FFT] complex numbers. */
    private fun transform(re: DoubleArray, im: DoubleArray) {
        var j = 0
        for (i in 1 until FFT) { // bit-reversed order
            var bit = FFT shr 1
            while (j and bit != 0) {
                j = j xor bit
                bit = bit shr 1
            }
            j = j or bit
            if (i < j) {
                re[i] = re[j].also { re[j] = re[i] }
                im[i] = im[j].also { im[j] = im[i] }
            }
        }
        var length = 2
        while (length <= FFT) {
            val half = length / 2
            for (k in 0 until half) {
                val angle = -2 * PI * k / length
                val c = cos(angle)
                val s = sin(angle)
                for (a in k until FFT step length) {
                    val b = a + half
                    val x = re[b] * c - im[b] * s
                    val y = re[b] * s + im[b] * c
                    re[b] = re[a] - x
                    im[b] = im[a] - y
                    re[a] += x
                    im[a] += y
                }
            }
            length *= 2
        }
    }
}
