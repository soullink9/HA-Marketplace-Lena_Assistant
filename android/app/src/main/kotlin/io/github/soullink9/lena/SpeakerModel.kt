package io.github.soullink9.lena

import android.content.Context
import org.tensorflow.lite.Interpreter
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sqrt

/** A voice as numbers: alike for the same person, different for someone else. [seconds] is how much speech it's from. */
class Voiceprint(val numbers: FloatArray, val seconds: Float)

/**
 * The model that turns speech into a voiceprint, on this device: WeSpeaker's ResNet34, trained on thousands of
 * voices (assets/voices, THIRD_PARTY_NOTICES.md). It can't be turned back into words or sound.
 *
 * Loaded when the first voice is heard and kept for the next; [close] lets it go when recognizing is turned off.
 */
object SpeakerModel {
    /** Kept with every voiceprint in Home Assistant: prints from different models can't be compared. */
    const val NAME = "wespeaker-resnet34-lm"

    private const val FILE = "voices/wespeaker-resnet34-lm.tflite"

    /** Less speech than this says nothing about whose it is. */
    private const val LEAST_SECONDS = 0.5f

    private var model: Interpreter? = null

    /**
     * The voiceprint of whoever speaks in [sound] (16 kHz), or null when there's hardly any speech in it. More than
     * three seconds of speech takes several rounds; [soFar] gets the voiceprint after each, for whoever can't wait.
     */
    @Synchronized
    fun of(context: Context, sound: ShortArray, soFar: (Voiceprint) -> Unit = {}): Voiceprint? {
        val speech = VoiceFeatures.speech(sound)
        val seconds = speech.size.toFloat() / VoiceFeatures.RATE
        if (seconds < LEAST_SECONDS) return null
        val rows = VoiceFeatures.features(speech)
        val interpreter = model ?: load(context).also { model = it }

        // The model takes a fixed stretch. Shorter speech is repeated to fill it; longer speech is taken in
        // stretches that together cover all of it, and their prints are averaged.
        val length = interpreter.getInputTensor(0).shape()[1]
        val starts = if (rows.size <= length) listOf(0) else {
            val steps = (rows.size - 1) / length
            List(steps + 1) { it * (rows.size - length) / steps }
        }
        val input = ByteBuffer.allocateDirect(length * VoiceFeatures.MELS * 4).order(ByteOrder.nativeOrder())
        val output = Array(1) { FloatArray(interpreter.getOutputTensor(0).shape()[1]) }
        val sum = FloatArray(output[0].size)
        for (start in starts) {
            input.rewind()
            for (i in 0 until length) rows[(start + i) % rows.size].forEach { input.putFloat(it) }
            input.rewind()
            interpreter.run(input, output)
            val one = unit(output[0])
            for (i in sum.indices) sum[i] += one[i]
            soFar(Voiceprint(unit(sum), seconds))
        }
        return Voiceprint(unit(sum), seconds)
    }

    /** Loads the model, if it isn't yet. */
    @Synchronized
    fun ready(context: Context) {
        if (model == null) model = load(context)
    }

    @Synchronized
    fun close() {
        model?.close()
        model = null
    }

    private fun load(context: Context): Interpreter {
        val bytes = context.assets.open(FILE).use { it.readBytes() }
        val buffer = ByteBuffer.allocateDirect(bytes.size).order(ByteOrder.nativeOrder()).put(bytes)
        buffer.rewind()
        val threads = min(4, max(1, Runtime.getRuntime().availableProcessors() / 2))
        return Interpreter(buffer, Interpreter.Options().setNumThreads(threads))
    }

    /** [v] made length 1. */
    private fun unit(v: FloatArray): FloatArray {
        val length = sqrt(v.fold(0f) { sum, x -> sum + x * x }).coerceAtLeast(1e-9f)
        return FloatArray(v.size) { v[it] / length }
    }
}
