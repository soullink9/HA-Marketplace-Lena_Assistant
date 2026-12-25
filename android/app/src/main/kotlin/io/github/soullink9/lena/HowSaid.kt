package io.github.soullink9.lena

import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.log10
import kotlin.math.log2
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sqrt

/**
 * How something was said, as nine numbers: how high and how lively the voice was, how fast, how much of it was voice
 * and not breath, and how sharp and how uneven it sounded ([of]). The Lena integration weighs them, with the voiceprint,
 * against how that person usually sounds (tone.py), so she can tell someone who's tired or upset from someone who isn't.
 * Neither what was said nor the sound can be made out of them.
 *
 * Worked out only while the integration says that it wants them ([wanted], with each sync, [DisplaySync]), and
 * exactly as `tools/tone_model.py` does, whose weights were learned from its numbers: `tests/app/tone_check` compares
 * the two. Plain Kotlin, so that it can.
 */
object HowSaid {
    /** Whether the integration listens to how things are said (Configure → Privacy and memory; off by default). */
    @Volatile var wanted = false

    private const val RATE = 16_000
    private const val HALF = RATE / 2 // pitch is looked for at half the rate
    private const val WIDTH = 320 // 40 ms
    private const val HOP = 80 // every 10 ms
    private const val SHORTEST = 16 // periods from 500 Hz...
    private const val LONGEST = 133 // ...down to 60
    private const val FFT = 512
    private const val LEAST = 20 // moments: less than this says nothing

    /**
     * The nine numbers for [speech] (16 kHz, only the speech in it: [VoiceFeatures.speech]), null for one that can't be
     * told (a whisper has no pitch). Null altogether for less than about a quarter of a second.
     */
    fun of(speech: ShortArray): Array<Double?>? {
        val sound = DoubleArray(speech.size / 2) { (speech[2 * it].toDouble() + speech[2 * it + 1]) / 2 }
        val count = (sound.size - WIDTH - LONGEST) / HOP
        if (count < LEAST) return null

        val pitch = DoubleArray(count) // semitones above 100 Hz
        val clear = DoubleArray(count) // how alike each moment is to itself one period later
        val loud = DoubleArray(count)
        val frame = DoubleArray(WIDTH + LONGEST)
        for (n in 0 until count) {
            sound.copyInto(frame, 0, n * HOP, n * HOP + frame.size)
            val middle = frame.average()
            for (i in frame.indices) frame[i] -= middle
            var energy = 0.0
            for (i in 0 until WIDTH) energy += frame[i] * frame[i]
            var later = 0.0 // the energy one period later, kept up as the period grows
            for (i in SHORTEST until SHORTEST + WIDTH) later += frame[i] * frame[i]
            var best = Double.NEGATIVE_INFINITY
            for (period in SHORTEST..LONGEST) {
                var together = 0.0
                for (i in 0 until WIDTH) together += frame[i] * frame[i + period]
                val alike = together / sqrt(energy * later + 1)
                val score = alike - 0.0008 * (period - SHORTEST) // of two alike, the shorter: not an octave down
                if (score > best) {
                    best = score
                    clear[n] = alike
                    pitch[n] = 12 * log2(HALF.toDouble() / period / 100)
                }
                if (period < LONGEST) {
                    later += frame[period + WIDTH] * frame[period + WIDTH] - frame[period] * frame[period]
                }
            }
            loud[n] = sqrt(energy / WIDTH)
        }
        val line = 0.1 * percentile(loud, 95)
        val voiced = (0 until count).filter { clear[it] > 0.6 && loud[it] > line }
        val sings = voiced.size >= 10
        val high = if (sings) DoubleArray(voiced.size) { pitch[voiced[it]] } else DoubleArray(0)

        val level = DoubleArray(count) { 20 * log10(loud[it] + 1) }
        val average = level.average()
        val bands = Bands(speech)
        return arrayOf(
            if (sings) percentile(high, 50) else null,
            if (sings) percentile(high, 90) - percentile(high, 10) else null,
            voiced.size.toDouble() / count,
            if (sings) voiced.sumOf { clear[it] } / voiced.size else null,
            beats(level).toDouble() * RATE / speech.size,
            sqrt(level.sumOf { (it - average) * (it - average) } / count),
            bands.level(300, 1000) - bands.level(1000, 3000),
            bands.level(80, 1000) - bands.level(3000, 6000),
            percentile(level, 90) - percentile(level, 20),
        )
    }

    /** How many times the voice swells, about once a syllable. */
    private fun beats(level: DoubleArray): Int {
        val last = level.size - 1
        val smooth = DoubleArray(level.size) { i ->
            val from = max(0, i - 2)
            val to = min(last, i + 2)
            var sum = 0.0
            for (k in from..to) sum += level[k]
            sum / (to - from + 1)
        }
        val loudest = smooth.max()
        return smooth.indices.count { i ->
            val here = smooth[i]
            (max(0, i - 6) until i).all { smooth[it] < here } && (i + 1..min(last, i + 6)).all { smooth[it] <= here } &&
                here - (max(0, i - 12)..min(last, i + 12)).minOf { smooth[it] } > 4 && here > loudest - 25
        }
    }

    /** The average spectrum of the louder parts of [speech]. */
    private class Bands(speech: ShortArray) {
        private val power = DoubleArray(FFT / 2)

        init {
            val fft = Fft(FFT)
            val window = FloatArray(FFT) { (0.5 - 0.5 * cos(2 * PI * it / (FFT - 1))).toFloat() }
            val blocks = List(speech.size / FFT) { block ->
                val re = FloatArray(FFT) { speech[block * FFT + it] * window[it] }
                val im = FloatArray(FFT)
                fft.forward(re, im)
                DoubleArray(FFT / 2) { re[it].toDouble() * re[it] + im[it].toDouble() * im[it] }
            }
            val totals = DoubleArray(blocks.size) { blocks[it].sum() }
            val line = percentile(totals, 30)
            val louder = blocks.filterIndexed { i, _ -> totals[i] >= line }
            for (bin in power.indices) power[bin] = louder.sumOf { it[bin] } / louder.size
        }

        /** How loud it is from [low] up to [high] Hz, in decibels. */
        fun level(low: Int, high: Int): Double {
            var sum = 1.0
            for (bin in power.indices) if (bin * RATE >= low * FFT && bin * RATE < high * FFT) sum += power[bin]
            return 10 * log10(sum)
        }
    }

    /** The value [q]% of the way up, without anything in between. */
    private fun percentile(values: DoubleArray, q: Int): Double = values.sortedArray()[(values.size - 1) * q / 100]
}
