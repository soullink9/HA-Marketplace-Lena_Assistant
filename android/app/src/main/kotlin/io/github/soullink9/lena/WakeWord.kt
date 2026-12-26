package io.github.soullink9.lena

import android.Manifest
import android.annotation.SuppressLint
import android.content.Context
import android.content.pm.PackageManager
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.Handler
import android.os.Looper
import org.tensorflow.lite.DataType
import org.tensorflow.lite.Interpreter
import org.json.JSONObject
import java.io.Closeable
import java.nio.ByteBuffer
import java.nio.ByteOrder

/** What one 80 ms piece of audio told the wake word. */
data class WakeResult(
    /** How sure it is, 0 to 1 (for a meter). */
    val score: Float,
    /** It's her name and every check passed: wake up. */
    val heard: Boolean = false,
    /** It sounded like her name, but the voice check said nobody was speaking (a TV jingle, a clatter). */
    val notSpeech: Boolean = false,
)

/** One wake word model: fed 80 ms of 16 kHz audio at a time. */
interface WakeEngine : Closeable {
    /** At or above this (on average over the model's window), it's her name. */
    val threshold: Float
    /** Feeds 80 ms of 16 kHz audio and says how sure it is, and whether that was her name. */
    fun listen(chunk: ShortArray): WakeResult
    /** What comes next was heard earlier than what came last ([OwnVoice.again]), so it settles anew. */
    fun again()
}

/** How sure she must be before she wakes: fewer false starts, or easier to wake from across the room. */
enum class WakeSensitivity(val label: String, val detail: String) {
    STRICT("Fewer false starts", "She needs to be surer, for longer. Speak clearly and a little louder."),
    BALANCED("Balanced", "The model's own setting"),
    RELAXED("Easier to wake", "Hears you more easily from across the room, but starts by mistake more often");

    /** One step easier, or null when there's none. */
    val easier: WakeSensitivity? get() = entries.getOrNull(ordinal + 1)
}

/** The wake words: picking one, and whether this build of the app has its model. */
object WakeWord {
    const val CHUNK = 1280 // 80 ms at 16 kHz
    private const val DIR = "wakeword"

    /** Whether this build has the phrase's model (they're bundled in the app's assets). */
    fun available(c: Context, phrase: WakePhrase = Prefs.wakePhrase(c)): Boolean =
        runCatching { c.assets.list(DIR)?.contains(phrase.file) == true }.getOrDefault(false)

    /**
     * The engine for a phrase: openWakeWord for Hey Jarvis, microWakeWord for the rest (Hey Lena, Lena, and
     * Home Assistant's standard ones from ESPHome).
     */
    fun open(c: Context, phrase: WakePhrase = Prefs.wakePhrase(c), sensitivity: WakeSensitivity = Prefs.wakeSensitivity(c)): WakeEngine =
        when (phrase) {
            WakePhrase.JARVIS -> OpenWakeWord(c, phrase.file, sensitivity)
            else -> MicroWakeWord(c, phrase.file, sensitivity)
        }

    /** Whether an asset is bundled. */
    internal fun has(c: Context, name: String) = runCatching { c.assets.list(DIR)?.contains(name) == true }.getOrDefault(false)

    /** A model file in direct memory, which LiteRT needs. */
    internal fun load(c: Context, name: String): ByteBuffer {
        val bytes = c.assets.open("$DIR/$name").use { it.readBytes() }
        return ByteBuffer.allocateDirect(bytes.size).order(ByteOrder.nativeOrder()).put(bytes).also { it.rewind() }
    }

    /** A microWakeWord model's own cutoff and window, from the .json that comes with it. */
    internal fun settings(c: Context, model: String, cutoff: Float, window: Int): Pair<Float, Int> = runCatching {
        val json = c.assets.open("$DIR/${model.removeSuffix(".tflite")}.json").use { String(it.readBytes()) }
        val micro = JSONObject(json).getJSONObject("micro")
        micro.optDouble("probability_cutoff", cutoff.toDouble()).toFloat() to micro.optInt("sliding_window_size", window)
    }.getOrDefault(cutoff to window)

    /** A direct buffer for n floats, in the device's byte order, for the models' inputs and outputs. */
    internal fun floats(n: Int): ByteBuffer = ByteBuffer.allocateDirect(4 * n).order(ByteOrder.nativeOrder())
}

/**
 * One streaming microWakeWord model (a wake word, or the voice activity model): fed the front
 * end's 40 numbers every 10 ms; every few frames (the model's stride) it gives a probability.
 * The model keeps its own memory between calls.
 */
private class MicroModel(c: Context, file: String) : Closeable {
    private val model = Interpreter(WakeWord.load(c, file))
    private val inTensor = model.getInputTensor(0)
    private val outTensor = model.getOutputTensor(0)
    private val stride = inTensor.shape().let { if (it.size >= 2) it[1] else 3 }
    private val inScale = inTensor.quantizationParams().scale.toDouble()
    private val inZero = inTensor.quantizationParams().zeroPoint
    private val inSigned = inTensor.dataType() == DataType.INT8
    private val outScale = outTensor.quantizationParams().scale
    private val outZero = outTensor.quantizationParams().zeroPoint
    private val outSigned = outTensor.dataType() == DataType.INT8
    private val pending = ArrayList<IntArray>()
    private val input = ByteBuffer.allocateDirect(stride * MicroFrontend.CHANNELS).order(ByteOrder.nativeOrder())
    private val output = ByteBuffer.allocateDirect(outTensor.numBytes()).order(ByteOrder.nativeOrder())

    /** One frame of features in; a probability when the model ran, otherwise null. */
    fun feed(frame: IntArray): Float? {
        pending += frame
        if (pending.size < stride) return null
        // The features as floats (value / 25.6), quantized the way the model expects.
        input.rewind()
        for (f in pending) for (v in f) {
            val q = Math.rint(v * 0.0390625 / inScale + inZero).toInt()
            input.put((if (inSigned) q.coerceIn(-128, 127) else q.coerceIn(0, 255)).toByte())
        }
        pending.clear()
        input.rewind()
        output.rewind()
        model.run(input, output)
        val raw = output.get(0).toInt().let { if (outSigned) it else it and 0xFF }
        return (raw - outZero) * outScale
    }

    /** Frees the model. */
    override fun close() = model.close()
}

/**
 * The voice activity model that comes with microWakeWord (ESPHome's): is someone speaking? A wake
 * word only counts when it says yes, so music, a TV jingle or a dropped pan can't wake her.
 */
private class VoiceActivity(c: Context) : Closeable {
    private companion object {
        const val GRACE = 100 // frames: a wake word is often recognised just after its last sound, so a second's grace
    }

    private val model = MicroModel(c, "vad.tflite")
    private val settings = WakeWord.settings(c, "vad.tflite", 0.5f, 5)
    private val recent = ArrayDeque<Float>()
    private var sinceVoice = Int.MAX_VALUE / 2

    /** One frame of features; call it for every frame, so the grace is counted in time. */
    fun feed(frame: IntArray) {
        sinceVoice++
        val p = model.feed(frame) ?: return
        recent.addLast(p)
        while (recent.size > settings.second) recent.removeFirst()
        if (recent.size == settings.second && recent.average() > settings.first) sinceVoice = 0
    }

    /** Someone spoke within the last second. */
    val speaking: Boolean get() = sinceVoice <= GRACE

    /** Frees the model. */
    override fun close() = model.close()
}

/** Whether someone is speaking in the sound it's fed, for talking over her ([CutInListener]). */
internal class SpeechCheck(c: Context) : Closeable {
    private val voice = VoiceActivity(c)
    private val frontend = MicroFrontend()

    /** Feeds 80 ms of 16 kHz audio; true when someone spoke within the last second. */
    fun hear(chunk: ShortArray): Boolean {
        var at = 0
        while (at < chunk.size) {
            at += frontend.process(chunk, at, chunk.size - at)
            if (frontend.ready) voice.feed(frontend.features.copyOf())
        }
        return voice.speaking
    }

    /** Frees the model. */
    override fun close() = voice.close()
}

/**
 * "Hey Lena" and "Lena": microWakeWord models, the kind Home Assistant's voice satellites run.
 * Audio goes through [MicroFrontend] (the same features an ESP32 computes, bit for bit), and it
 * decides the way ESPHome does: the average of the last few probabilities has to pass the model's
 * cutoff, and not in its first second of listening (the front end and the model are still
 * settling then, which is when a false start is likeliest), nor until it has calmed down after
 * the last time. ESPHome's voice activity model has to agree someone is speaking.
 */
class MicroWakeWord(c: Context, file: String, sensitivity: WakeSensitivity) : WakeEngine {
    private companion object {
        const val SETTLE = 100 // frames (10 ms each) below the cutoff before she can be woken, as in ESPHome
    }

    override val threshold: Float
    private val window: Int

    init {
        val (cutoff, size) = WakeWord.settings(c, file, 0.76f, 3)
        when (sensitivity) {
            WakeSensitivity.STRICT -> { threshold = cutoff + (1 - cutoff) / 2; window = size + 2 }
            WakeSensitivity.BALANCED -> { threshold = cutoff; window = size }
            WakeSensitivity.RELAXED -> { threshold = maxOf(0.5f, cutoff - (1 - cutoff) / 2); window = size }
        }
    }

    private val model = MicroModel(c, file)
    private val voice = if (WakeWord.has(c, "vad.tflite")) runCatching { VoiceActivity(c) }.getOrNull() else null
    private val frontend = MicroFrontend()
    private val recent = ArrayDeque<Float>()
    private var settle = -SETTLE

    /**
     * Runs the audio through the front end, frame by frame, and decides like ESPHome: the window's average
     * must beat the cutoff, she must have settled, and the voice check must agree. Returns the best average
     * seen, for the meter.
     */
    override fun listen(chunk: ShortArray): WakeResult {
        var best = 0f
        var heard = false
        var notSpeech = false
        var at = 0
        while (at < chunk.size) {
            at += frontend.process(chunk, at, chunk.size - at)
            if (!frontend.ready) continue
            val frame = frontend.features.copyOf()
            voice?.feed(frame)
            model.feed(frame)?.let { p ->
                recent.addLast(p)
                while (recent.size > window) recent.removeFirst()
                if (recent.size == window) {
                    val average = recent.average().toFloat()
                    best = maxOf(best, average)
                    if (settle >= 0 && average > threshold && !heard) {
                        if (voice == null || voice.speaking) {
                            heard = true
                            recent.clear()
                            settle = -SETTLE
                        } else notSpeech = true
                    }
                }
            }
            // It only settles while it's sure it isn't hearing her name.
            if ((recent.lastOrNull() ?: 0f) < threshold) settle = minOf(settle + 1, 0)
        }
        return WakeResult(best, heard, notSpeech && !heard)
    }

    override fun again() {
        recent.clear()
        settle = -SETTLE
    }

    /** Frees both models. */
    override fun close() {
        model.close()
        voice?.close()
    }
}

/**
 * "Hey Jarvis", with openWakeWord's models. Every 80 ms of audio becomes eight rows of a mel
 * spectrogram; the last 76 rows become one 96-number speech embedding; the last 16 embeddings
 * (about 1.3 seconds) go to the wake word model, which scores 0 to 1. The same voice activity
 * check as microWakeWord's applies, and it waits a second after starting.
 */
class OpenWakeWord(c: Context, file: String, sensitivity: WakeSensitivity) : WakeEngine {
    override val threshold = when (sensitivity) {
        WakeSensitivity.STRICT -> 0.7f
        WakeSensitivity.BALANCED -> 0.5f
        WakeSensitivity.RELAXED -> 0.35f
    }

    private companion object {
        const val CONTEXT = 480 // the melspectrogram looks a little further back
        const val ROWS = 76
        const val BINS = 32
        const val FEATURES = 16
        const val EMBEDDING = 96
        const val SETTLE = 12 // chunks (about a second) after the first full window
    }

    private val mel = Interpreter(WakeWord.load(c, "melspectrogram.tflite")).apply {
        resizeInput(0, intArrayOf(1, WakeWord.CHUNK + CONTEXT))
        allocateTensors()
    }
    private val embed = Interpreter(WakeWord.load(c, "embedding_model.tflite"))
    private val word = Interpreter(WakeWord.load(c, file))
    private val voice = if (WakeWord.has(c, "vad.tflite")) runCatching { VoiceActivity(c) }.getOrNull() else null
    private val frontend = MicroFrontend()

    private val melFrames = mel.getOutputTensor(0).shape().let { if (it.size >= 2) it[it.size - 2] else 8 }
    private val audio = FloatArray(WakeWord.CHUNK + CONTEXT)
    private val rows = ArrayDeque<FloatArray>().apply { repeat(ROWS) { add(FloatArray(BINS) { 1f }) } }
    private val features = ArrayDeque<FloatArray>()
    private var settle = SETTLE

    private val melIn = WakeWord.floats(WakeWord.CHUNK + CONTEXT)
    private val melOut = WakeWord.floats(melFrames * BINS)
    private val embedIn = WakeWord.floats(ROWS * BINS)
    private val embedOut = WakeWord.floats(EMBEDDING)
    private val wordIn = WakeWord.floats(FEATURES * EMBEDDING)
    private val wordOut = WakeWord.floats(1)

    /**
     * Scores 80 ms: feeds the voice check, extends the spectrogram, makes one embedding, and scores the
     * last 16 embeddings. Waits a second after starting, and needs the voice check to agree.
     */
    override fun listen(chunk: ShortArray): WakeResult {
        if (voice != null) {
            var at = 0
            while (at < chunk.size) {
                at += frontend.process(chunk, at, chunk.size - at)
                if (frontend.ready) voice.feed(frontend.features.copyOf())
            }
        }
        System.arraycopy(audio, WakeWord.CHUNK, audio, 0, CONTEXT)
        for (i in 0 until WakeWord.CHUNK) audio[CONTEXT + i] = chunk[i].toFloat()

        melIn.rewind(); melIn.asFloatBuffer().put(audio)
        melOut.rewind()
        mel.run(melIn, melOut)
        melOut.rewind()
        val m = melOut.asFloatBuffer()
        repeat(melFrames) { rows.addLast(FloatArray(BINS) { m.get() / 10f + 2f }) } // openWakeWord's own scaling
        while (rows.size > ROWS) rows.removeFirst()

        embedIn.rewind()
        val e = embedIn.asFloatBuffer()
        rows.forEach { e.put(it) }
        embedOut.rewind()
        embed.run(embedIn, embedOut)
        embedOut.rewind()
        features.addLast(FloatArray(EMBEDDING).also { embedOut.asFloatBuffer().get(it) })
        while (features.size > FEATURES) features.removeFirst()
        if (features.size < FEATURES) return WakeResult(0f)

        wordIn.rewind()
        val w = wordIn.asFloatBuffer()
        features.forEach { w.put(it) }
        wordOut.rewind()
        word.run(wordIn, wordOut)
        wordOut.rewind()
        val score = wordOut.asFloatBuffer().get(0)
        if (settle > 0) {
            settle--
            return WakeResult(score)
        }
        if (score < threshold) return WakeResult(score)
        if (voice != null && !voice.speaking) return WakeResult(score, notSpeech = true)
        settle = SETTLE
        return WakeResult(score, heard = true)
    }

    override fun again() {
        settle = SETTLE
    }

    /** Frees all four models. */
    override fun close() {
        mel.close()
        embed.close()
        word.close()
        voice?.close()
    }
}

/**
 * Runs the chosen wake word on the microphone in the background until [stop]. Calls back on the main thread:
 * [onScore] about 12 times a second, [onHeard] once when it hears the phrase (and then stops,
 * freeing the mic for Lena), and [onSilenced] if Android gives it only silence, which is what
 * happens when the phone doesn't let an app listen from where it is (the screen saver, on some phones).
 *
 * Her name's listeners first claim the turn ([WakeClaim]), so when several displays hear her only the one
 * that heard best answers; the others go back to listening. The sound is kept meanwhile. A phone or tablet
 * in someone's hand ([handheld]) doesn't wait: it answers at once.
 */
class WakeListener(
    private val context: Context,
    private val onHeard: () -> Unit,
    private val onSilenced: () -> Unit = {},
    private val onScore: (Float) -> Unit = {},
    /** Another microWakeWord model to listen for instead of her name ("stop.tflite" for [StopWord]). */
    private val model: String? = null,
    /** What listens for that [model], when it isn't the model by itself. */
    private val engine: (Context) -> WakeEngine = { MicroWakeWord(it, checkNotNull(model), WakeSensitivity.BALANCED) },
    /** What it listens for, for the log. */
    private val label: String? = null,
    /**
     * A phone or tablet in someone's hand (not a wall display): it answers at once without waiting for
     * [WakeClaim]'s verdict, and its claim only tells the wall displays to stay quiet.
     */
    private val handheld: Boolean = false,
    /**
     * When it hears her name, keep the microphone and pass it on to the sheet ([MicRelay]) instead of
     * closing it, so there's no gap before she listens. Her name's listeners do; "stop" doesn't.
     */
    private val relay: Boolean = model == null,
) {
    companion object {
        /** How much sound from before she wakes has her name in it: 13 pieces of 80 ms, a second. */
        private const val NAME_CHUNKS = 13

        /** Seconds of microphone kept while this is busy: going over what it heard once the alarm is found in it ([StopWhileRinging]). */
        private const val KEPT_S = 2

        /**
         * How many wake listeners ([CutInListener] included) have the microphone open right now. stop() only
         * asks the listening thread to finish, so the microphone is let go a moment later; the sheet waits for
         * this to reach 0 before it listens, or the recognizer may find the microphone taken.
         */
        @Volatile
        var micsOpen = 0
            private set

        @Synchronized
        internal fun opened() { micsOpen++ }

        @Synchronized
        internal fun closed() { micsOpen-- }
    }

    private val main = Handler(Looper.getMainLooper())
    @Volatile private var running = false
    private var thread: Thread? = null

    /**
     * Counts starts, so a thread still handing its microphone to the sheet after stop() never carries on
     * listening beside a newer one.
     */
    @Volatile private var generation = 0

    /**
     * Starts listening on its own thread. False if this build lacks the model or there's no microphone
     * permission.
     */
    fun start(): Boolean {
        if (running) return true
        if (if (model != null) !WakeWord.has(context, model) else !WakeWord.available(context)) return false
        if (context.checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) return false
        running = true
        val mine = ++generation
        thread = Thread({ loop(mine) }, "lena-wake").also { it.start() }
        return true
    }

    /**
     * Stops at the next chunk; the thread closes the microphone and the model itself. A microphone already
     * handed to the sheet keeps going until the sheet is done with it.
     */
    fun stop() {
        running = false
        thread = null
    }

    /**
     * The listening loop: opens the model and the microphone, scores audio until stopped or until it hears
     * her, and notices when Android only hands it silence.
     */
    @SuppressLint("MissingPermission") // checked in start()
    private fun loop(mine: Int) {
        /** Still this listener's current run, and not stopped. */
        fun listening() = running && generation == mine
        var settings = SharedSettings.changes.value
        var listensFor = Prefs.wakePhrase(context) to Prefs.wakeSensitivity(context)
        var phrase = label ?: listensFor.first.label
        var model = runCatching {
            if (this.model != null) engine(context) else WakeWord.open(context)
        }.getOrElse {
            Logs.e("Wake word", "Couldn't load the $phrase model", it)
            running = false
            return
        }
        val min = AudioRecord.getMinBufferSize(16_000, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
        val mic = runCatching {
            AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION, 16_000, AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT, maxOf(min, 16_000 * 2 * KEPT_S))
        }.getOrNull()
        if (mic == null || mic.state != AudioRecord.STATE_INITIALIZED) {
            Logs.w("Wake word", "Couldn't open the microphone")
            mic?.release()
            model.close()
            running = false
            return
        }
        opened()
        try {
            mic.startRecording()
            val chunk = ShortArray(WakeWord.CHUNK)
            var silent = 0
            var lastIgnored = 0L
            var handOff: HandOff? = null
            val loudness = WakeLevel()
            var claim: WakeClaim? = null // asking whether this display answers
            var deafUntil = 0L // after another display answered, her name is ignored for a moment
            val latest = ArrayDeque<ShortArray>() // the last second, which has her name in it: it's their voice too
            while (listening() || handOff?.open == true) {
                // The claim is decided: answer here, or let the sound go and listen again.
                when (claim?.verdict) {
                    true -> {
                        claim = null
                        if (listening()) {
                            running = false
                            main.post(onHeard)
                        } else {
                            // Stopped while deciding (the screen went away): no sheet is coming for the sound.
                            handOff?.finish()
                            handOff = null
                            MicRelay.drop()
                        }
                    }
                    false -> {
                        claim = null
                        Logs.i("Wake word", "Another display heard \u201C$phrase\u201D better and answers")
                        handOff?.finish()
                        handOff = null
                        MicRelay.drop() // the sound kept for this display's sheet isn't needed
                        deafUntil = System.currentTimeMillis() + 2_000
                    }
                    null -> Unit
                }
                var read = 0
                while (read < chunk.size && (listening() || handOff?.open == true)) {
                    val n = mic.read(chunk, read, chunk.size - read)
                    if (n <= 0) break
                    read += n
                }
                if (read < chunk.size) break
                // Handing the microphone to the sheet: pass the sound on, don't listen for her name.
                if (handOff != null) {
                    handOff.send(chunk)
                    continue
                }
                if (claim != null) continue // still deciding, without a hand-off to keep the sound
                // A blocked microphone delivers exact zeros; real rooms never do.
                if (chunk.all { it.toInt() == 0 }) {
                    if (++silent == 40) { // about 3 seconds
                        Logs.w("Wake word", "The microphone only gives silence here (Android blocks it), so she can't listen")
                        running = false
                        main.post(onSilenced)
                        break
                    }
                } else silent = 0
                loudness.hear(RoomNoise.hear(chunk), RoomNoise.now() ?: -70.0)
                if (relay && VoiceId.isWanted(context)) {
                    latest.addLast(chunk.copyOf())
                    if (latest.size > NAME_CHUNKS) latest.removeFirst()
                } else latest.clear()
                // Another wake word chosen in Home Assistant while this display listens, maybe all day.
                if (this.model == null && settings != SharedSettings.changes.value) {
                    settings = SharedSettings.changes.value
                    val wanted = Prefs.wakePhrase(context) to Prefs.wakeSensitivity(context)
                    if (wanted != listensFor) {
                        runCatching { WakeWord.open(context) }
                            .onSuccess {
                                model.close()
                                model = it
                                phrase = wanted.first.label
                            }
                            .onFailure { Logs.w("Wake word", "Couldn't load the ${wanted.first.label} model; still listening for \u201C$phrase\u201D", it) }
                        listensFor = wanted
                    }
                }
                val r = model.listen(chunk)
                main.post { onScore(r.score) }
                if (r.notSpeech && System.currentTimeMillis() - lastIgnored > 60_000) {
                    lastIgnored = System.currentTimeMillis()
                    Logs.i("Wake word", "Something sounded like \u201C$phrase\u201D (%.2f) but wasn't a voice; ignored".format(r.score))
                }
                if (r.heard && System.currentTimeMillis() < deafUntil) continue
                if (r.heard) {
                    Logs.i("Wake word", "Heard \u201C$phrase\u201D (%.2f, needs %.2f)".format(r.score, model.threshold))
                    if (relay) handOff = runCatching { HandOff(VoiceId.begin(context, latest)) }.onFailure {
                        Logs.w("Wake word", "Couldn't pass the microphone on; the sheet opens it itself", it)
                    }.getOrNull()
                    latest.clear()
                    if (relay && !handheld) {
                        // Her name: claim the turn, and keep listening (and recording) until it's decided.
                        claim = WakeClaim.start(context, loudness.aboveNoise(), r.score, handheld)
                    } else {
                        // A phone or tablet in someone's hand answers at once: they're talking to it. It still
                        // tells Home Assistant, so the wall displays that heard her too stay quiet.
                        if (relay) WakeClaim.start(context, loudness.aboveNoise(), r.score, handheld)
                        running = false
                        main.post(onHeard)
                    }
                }
            }
            handOff?.finish()
        } finally {
            runCatching { mic.stop() }
            mic.release()
            closed()
            model.close()
        }
    }
}

/**
 * The wake word's microphone passed on to the sheet ([MicRelay]): a pipe, with its own thread writing to
 * it, so a slow reader never holds up the microphone (up to [BUFFER_CHUNKS] of sound wait in between).
 * It ends when the sheet closes its side, or after [MAX_MS] at the most.
 *
 * [lead] is the sound from just before, when someone talked over her ([CutInListener]): your first words, noticed
 * only once you'd said them. It goes first, and is the one part that may hold a trace of her own voice, so [turn]
 * (whose voice this is, [VoiceId]) gets everything but that.
 */
internal class HandOff(private val turn: VoiceId.Turn?, lead: Collection<ShortArray> = emptyList()) {
    companion object {
        private const val BUFFER_CHUNKS = 150 // 12 seconds
        private const val MAX_MS = 45_000L
    }

    private val queue = java.util.concurrent.LinkedBlockingQueue<ByteArray>(BUFFER_CHUNKS)
    private val until = android.os.SystemClock.elapsedRealtime() + MAX_MS
    @Volatile private var ended = false

    /** True while the sheet still wants the sound. */
    val open: Boolean get() = !ended && android.os.SystemClock.elapsedRealtime() < until

    init {
        val (read, write) = android.os.ParcelFileDescriptor.createPipe()
        val out = android.os.ParcelFileDescriptor.AutoCloseOutputStream(write)
        Thread({
            try {
                while (true) {
                    val bytes = queue.poll(200, java.util.concurrent.TimeUnit.MILLISECONDS)
                    if (bytes == null) {
                        if (!open) break
                        continue
                    }
                    out.write(bytes)
                }
            } catch (_: java.io.IOException) {
                // The sheet closed its side: it has what it needs.
            } finally {
                ended = true
                runCatching { out.close() }
                turn?.ended()
            }
        }, "lena-mic-relay").start()
        lead.forEach { pass(it) }
        MicRelay.offer(MicRelay.Relay(read) { ended = true })
    }

    /** Passes a piece of sound on, 80 ms (dropped if the sheet is more than 12 seconds behind). */
    fun send(chunk: ShortArray) {
        turn?.heard(chunk)
        pass(chunk)
    }

    private fun pass(chunk: ShortArray) {
        val bytes = ByteArray(chunk.size * 2)
        for (i in chunk.indices) {
            val v = chunk[i].toInt()
            bytes[2 * i] = (v and 0xff).toByte()
            bytes[2 * i + 1] = ((v shr 8) and 0xff).toByte()
        }
        queue.offer(bytes)
    }

    /** No more sound: the writer finishes what's queued and closes the pipe. */
    fun finish() {
        ended = true
    }
}

/**
 * "Stop", like Home Assistant Voice: while a timer or alarm rings ([RingActivity]) or she's speaking (the
 * sheet, through [CutInListener]), saying it stops her. ESPHome's own stop model (microWakeWord, Apache 2.0), always at its own
 * setting; nothing happens if this build lacks it.
 */
object StopWord {
    private const val MODEL = "stop.tflite"

    /** Whether this build has the stop model. */
    fun available(c: Context): Boolean = WakeWord.has(c, MODEL)

    /** The model by itself, for [CutInListener], which listens for more than this. */
    fun engine(c: Context): WakeEngine = MicroWakeWord(c, MODEL, WakeSensitivity.BALANCED)

    /**
     * A listener for "stop" while an alarm rings on this device, played by [ringing], that calls [onStop] (on the main thread) when it hears it. Call start() on it.
     * [onScore] and [onSilenced] tell whether it's getting any sound, as for [WakeListener].
     */
    fun listener(c: Context, ringing: () -> VoicePlayer?, onSilenced: () -> Unit = {}, onScore: (Float) -> Unit = {}, onStop: () -> Unit): WakeListener =
        WakeListener(c, onHeard = onStop, onSilenced = onSilenced, onScore = onScore, model = MODEL,
            engine = { StopWhileRinging(engine(it), MicroWakeWord(it, MODEL, WakeSensitivity.STRICT), ringing) }, label = "Stop")
}

/**
 * Listens for "stop" while this device rings, in two ways at once, since the alarm is far louder at the microphone than
 * someone across the room, all the more in a frame:
 *
 * - [through] the ringing, with the alarm taken out of what the microphone hears ([OwnVoice]);
 * - in its [pauses][RingPauses], in the plain microphone. That still works on a device whose own sound processing keeps
 *   the alarm from being taken out. A word cut off by the ringing can sound like "stop", so it has to be surer there.
 *
 * What the filter learns about the room isn't kept: it finds its way within a second, and the next alarm may be louder.
 * When Android plays the alarm by itself ([Ringing]), so that nobody knows what's sounding, it's the plain microphone.
 */
private class StopWhileRinging(private val through: WakeEngine, private val pauses: WakeEngine, private val ringing: () -> VoicePlayer?) : WakeEngine {
    override val threshold get() = through.threshold
    private val own = OwnVoice(tune = true)
    private val pause = RingPauses()

    override fun listen(chunk: ShortArray): WakeResult {
        val playing = ringing()?.playing
        val sounding = playing?.sounding()
        val without = chunk.copyOf()
        own.remove(without, playing?.played, sounding)
        // The alarm has just been found in what the microphone heard: "stop" may have been said before that.
        val before = own.again
        if (before.isNotEmpty()) through.again()
        val results = before.map(through::listen) + through.listen(without) +
            pauses.listen(pause.only(chunk, playing?.played, own.hearing ?: sounding))
        return WakeResult(results.maxOf { it.score }, results.any { it.heard }, results.any { it.notSpeech } && results.none { it.heard })
    }

    override fun again() {
        through.again()
        pauses.again()
    }

    /** Frees both models. */
    override fun close() {
        through.close()
        pauses.close()
    }
}
