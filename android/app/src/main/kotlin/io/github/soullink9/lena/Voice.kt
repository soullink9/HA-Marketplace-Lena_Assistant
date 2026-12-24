package io.github.soullink9.lena

import android.content.Context
import android.content.Intent
import android.media.AudioAttributes
import android.media.AudioDeviceInfo
import android.media.AudioFocusRequest
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Deferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.async
import kotlinx.coroutines.cancelChildren
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.channels.ReceiveChannel
import kotlinx.coroutines.channels.consumeEach
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.UUID
import java.util.concurrent.ConcurrentHashMap
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException
import kotlin.math.pow
import kotlin.math.sqrt

/** The phone's on-device speech model isn't installed yet (Android starts downloading it). */
class EarUnavailable : Exception("On-device speech recognition isn't ready")

/** Turns your voice into text. */
interface Ear {
    /** How long to wait for you to say something; less when she only thinks someone spoke ([CuttingIn.TALKING]). */
    var patienceMs: Long

    /** Listens until you stop talking and returns what you said, or "" if nothing was heard. */
    suspend fun listen(onPartial: (String) -> Unit, onLevel: (Float) -> Unit): String

    /** Stop listening now and use what was heard so far. */
    fun finish()

    /** Frees the microphone and any recognizer. Called when the sheet closes; an ear can't be used after it. */
    fun release()
}

/** The usual [Ear.patienceMs]. */
const val PATIENCE_MS = 7_000L

/** The phone's recognizer reported an error. [code] is one of SpeechRecognizer's ERROR_ constants. */
class EarError(val code: Int) : IOException("Speech recognition error $code") {
    /** Errors that usually clear if you just try again. */
    val transient: Boolean
        get() = code in setOf(
            SpeechRecognizer.ERROR_RECOGNIZER_BUSY, SpeechRecognizer.ERROR_CLIENT,
            SpeechRecognizer.ERROR_SERVER_DISCONNECTED, SpeechRecognizer.ERROR_TOO_MANY_REQUESTS,
            SpeechRecognizer.ERROR_SERVER,
        )

    /** The error in plain words, for the note under the mic and the logs. */
    fun describe(): String = when (code) {
        SpeechRecognizer.ERROR_AUDIO -> "the microphone is in use"
        SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> "no microphone permission"
        SpeechRecognizer.ERROR_RECOGNIZER_BUSY -> "the phone's recognizer was busy"
        SpeechRecognizer.ERROR_TOO_MANY_REQUESTS -> "the phone's recognizer was still busy with the last time (error 10)"
        else -> "error $code"
    }
}

/**
 * Android's on-device speech recognizer: shows your words as you speak, and the audio never
 * leaves the phone. Lena records and hands the sound to it ([MicFeed]) rather than letting it open the
 * microphone itself. On Android TV, and before Android 12, it's the device's own speech service instead
 * ([onDevice]), which opens its own: on a TV, that's what hears through the remote's microphone.
 *
 * One recognizer per sheet, destroyed when the sheet closes: a recognizer kept longer can outlive the
 * speech service it's connected to (Android restarts it while the tablet sits idle) and then never
 * answers. Within a sheet, the speech service runs one session at a time and refuses a new one while the
 * last is still closing ("error 10", ERROR_TOO_MANY_REQUESTS), so a new session waits a moment after the
 * last is cancelled, and a busy recognizer gets a pause and another try. A session that never gets ready
 * is given up after a few seconds, so listening can't hang; the sheet then uses Home Assistant's speech-to-text.
 */
class PhoneEar(private val context: Context) : Ear {

    companion object {
        /** After the recognizer never gets ready, how long it's passed over for another way of hearing. */
        private const val UNRELIABLE_MS = 24 * 60 * 60_000L

        /**
         * Whether this phone has a recognizer that works: one that never got ready lately (some tablets have
         * one that never answers) counts as not having one, for a day.
         */
        fun available(c: Context): Boolean {
            val exists = if (onDevice(c)) SpeechRecognizer.isOnDeviceRecognitionAvailable(c) else SpeechRecognizer.isRecognitionAvailable(c)
            return exists &&
                System.currentTimeMillis() - c.getSharedPreferences("lena_voice", Context.MODE_PRIVATE).getLong("phone_unreliable", 0) > UNRELIABLE_MS
        }

        /**
         * Whether to use the on-device recognizer (Android 12 and later), which never sends your voice
         * anywhere. On a TV it's the TV's own speech recognition instead: that's the one that can hear
         * through the remote's microphone, as the TV's voice search does. Before Android 12 there's only
         * the device's speech service (Google's, on most).
         */
        @androidx.annotation.ChecksSdkIntAtLeast(api = android.os.Build.VERSION_CODES.S)
        fun onDevice(c: Context): Boolean = Compat.onDeviceRecognizer && !Tv.isTv(c)

        /**
         * Whether Lena hears the sound herself while the recognizer listens, and so whose voice it is ([VoiceId]):
         * only when it can listen through her microphone (see [listen]).
         */
        fun givesSound(c: Context): Boolean = Compat.recognizerTakesAudio && onDevice(c)

        /** Gives the phone's recognizer another chance (choosing On this phone again in Settings). */
        fun trustAgain(c: Context) {
            c.getSharedPreferences("lena_voice", Context.MODE_PRIVATE).edit().remove("phone_unreliable").apply()
        }

        /** The recognizer never got ready: use another way of hearing for a day (see [available]). */
        fun markUnreliable(c: Context) {
            Logs.w("Voice", "The phone's recognizer never got ready; using another way of hearing for a day")
            c.getSharedPreferences("lena_voice", Context.MODE_PRIVATE).edit().putLong("phone_unreliable", System.currentTimeMillis()).apply()
        }

        /** How long the speech service needs to close a cancelled session before the next can start. */
        private const val SETTLE_MS = 300L

        /** How long a session may take to get ready before it's given up. */
        private const val READY_TIMEOUT_MS = 3_000L

        /** Through Lena's microphone: the longest a question can be. */
        private const val LONGEST_MS = 30_000L

        /** After ending the sound, how long to wait for the recognizer's final result. */
        private const val RESULT_WAIT_MS = 2_500L

        /** Waits before each retry when the service was busy: it's usually free again within a second. */
        private val BUSY_RETRY_MS = listOf(500L, 1_200L)

        /** Errors meaning the service is still busy with an earlier session; waiting is enough. */
        private val BUSY = setOf(SpeechRecognizer.ERROR_TOO_MANY_REQUESTS, SpeechRecognizer.ERROR_RECOGNIZER_BUSY)
    }

    override var patienceMs = PATIENCE_MS

    private var recognizer: SpeechRecognizer? = null

    /** Whether a session is open: started, and no result or error yet (main thread only). */
    private var sessionOpen = false

    /** Counts sessions, so a late cancel only ever touches its own session (main thread only). */
    private var session = 0

    /** Whether the last session listened through Lena's microphone ([MicRelay], [MicFeed]). */
    private var lastRelayed = false

    /**
     * Free-form speech with partial results, so your words appear as you speak. With [relay], the sound
     * comes from Lena's microphone (the wake word's, which never closed, or [MicFeed]'s) instead of the
     * recognizer opening its own.
     */
    private fun request(relay: MicRelay.Relay? = null) = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
        .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
        .putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
        .apply {
            if (relay != null && Compat.recognizerTakesAudio) {
                putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE, relay.pipe)
                putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE_CHANNEL_COUNT, 1)
                putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE_ENCODING, android.media.AudioFormat.ENCODING_PCM_16BIT)
                putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE_SAMPLING_RATE, MicRelay.RATE)
            }
        }

    /** The on-device recognizer, or the device's speech service (see [onDevice]). */
    private fun newRecognizer(): SpeechRecognizer =
        if (onDevice(context)) SpeechRecognizer.createOnDeviceSpeechRecognizer(context) else SpeechRecognizer.createSpeechRecognizer(context)

    /**
     * Listens once. If the service was still busy (error 10, or "busy"), waits and tries again, up to
     * twice. If the recognizer broke or never got ready, starts over with a new one once.
     */
    override suspend fun listen(onPartial: (String) -> Unit, onLevel: (Float) -> Unit): String {
        var reconnected = false
        var busyTries = 0
        var relayFailed = false
        while (true) {
            try {
                // The recognizer listens through Lena's microphone: the wake word's, still open after her
                // name, or else one opened for this question ([MicFeed]); the phone's recognizer doesn't
                // open its own (a Galaxy Z Fold6's got only silence that way). On a TV it does, since that's
                // what hears through the remote. If the recognizer can't take the sound, it opens its own, and
                // before Android 13 it always does: only Android 13 and later can give it Lena's microphone.
                val relay = when {
                    relayFailed || !Compat.recognizerTakesAudio -> null.also { MicRelay.drop() }
                    else -> MicRelay.take() ?: if (onDevice(context)) MicFeed.open(context, onLevel) else null
                }
                return once(onPartial, onLevel, relay = relay)
            } catch (e: EarError) {
                when {
                    // The recognizer couldn't use Lena's microphone: let it open its own.
                    lastRelayed && !relayFailed -> {
                        Logs.i("Voice", "The recognizer couldn't take Lena's microphone (${e.describe()}); it opens its own")
                        relayFailed = true
                        delay(SETTLE_MS)
                    }
                    e.code in BUSY && busyTries < BUSY_RETRY_MS.size -> {
                        Logs.i("Voice", "The phone's recognizer was busy (${e.describe()}); trying again")
                        delay(BUSY_RETRY_MS[busyTries++])
                    }
                    e.transient && !reconnected -> {
                        Logs.i("Voice", "The phone's recognizer stopped answering (${e.describe()}); starting a new one")
                        withContext(Dispatchers.Main) { release() }
                        reconnected = true
                        delay(SETTLE_MS)
                    }
                    else -> throw e
                }
            }
        }
    }

    /**
     * One recognition, turned from the recognizer's callbacks into a suspending call that returns the text.
     * Recognizers must be driven from the main thread.
     */
    private suspend fun once(onPartial: (String) -> Unit, onLevel: (Float) -> Unit, relay: MicRelay.Relay? = null): String =
        withContext(Dispatchers.Main) {
            lastRelayed = relay != null
            val r = recognizer ?: newRecognizer().also { recognizer = it }
            if (sessionOpen) {
                // Close the last session and let the service catch up, or this one is refused.
                r.cancel()
                sessionOpen = false
                delay(SETTLE_MS)
            }
            val mine = ++session
            val main = android.os.Handler(android.os.Looper.getMainLooper())
            suspendCancellableCoroutine { cont ->
                var latest = ""
                var ready = false
                lateinit var watchdog: Runnable
                lateinit var endpointer: Runnable
                /** Ends this session's bookkeeping, if it's still the current one, and lets go of the relay. */
                fun close() {
                    main.removeCallbacks(watchdog)
                    main.removeCallbacks(endpointer)
                    relay?.close()
                    if (session == mine) sessionOpen = false
                }
                /** Finishes with the text, once: the recognizer can call back more than once. */
                fun done(text: String) {
                    close()
                    if (cont.isActive) cont.resume(text)
                }
                /** Fails with the error, once. */
                fun fail(e: Exception) {
                    close()
                    if (cont.isActive) cont.resumeWithException(e)
                }
                // Listening through Lena's microphone, the recognizer never decides by itself that
                // you've finished (the sound keeps coming), so Lena does: once your words stop changing for a
                // moment, or nothing is said at all, the sound ends and the recognizer gives its result.
                val started = android.os.SystemClock.elapsedRealtime()
                var changed = started
                var stopping = false
                endpointer = Runnable {
                    val now = android.os.SystemClock.elapsedRealtime()
                    val quiet = now - changed
                    val finished = (latest.isNotBlank() && quiet > EndOfTurn.waitMs(latest)) ||
                        (latest.isBlank() && now - started > patienceMs) || now - started > LONGEST_MS
                    if (!stopping && finished && session == mine) {
                        stopping = true
                        relay?.close() // the end of the sound
                        runCatching { r.stopListening() }
                        // If the result still doesn't come, use what was heard.
                        main.postDelayed({ if (session == mine) { runCatching { r.cancel() }; done(latest) } }, RESULT_WAIT_MS)
                    } else if (!stopping) {
                        main.postDelayed(endpointer, 200)
                    }
                }
                // Never got ready: the service isn't answering. Give up on it rather than wait forever.
                watchdog = Runnable {
                    if (!ready && session == mine) {
                        runCatching { r.cancel() }
                        fail(EarError(SpeechRecognizer.ERROR_SERVER_DISCONNECTED))
                    }
                }
                r.setRecognitionListener(object : RecognitionListener {
                    /**
                     * The input level for the mic animation: the recognizer's dB value (about -2 to 10)
                     * mapped to 0..1.
                     */
                    override fun onRmsChanged(rmsdB: Float) = onLevel(((rmsdB + 2f) / 12f).coerceIn(0f, 1f))

                    /** The microphone is open: from here on it's only a matter of you speaking. */
                    override fun onReadyForSpeech(params: Bundle?) {
                        ready = true
                        main.removeCallbacks(watchdog)
                        if (relay != null) main.postDelayed(endpointer, 200)
                    }

                    // Callbacks the recognizer requires but Lena doesn't need: she only uses readiness,
                    // the level, the partial and final results, and errors.
                    override fun onBeginningOfSpeech() {}
                    override fun onBufferReceived(buffer: ByteArray?) {}
                    override fun onEndOfSpeech() {}
                    override fun onEvent(eventType: Int, params: Bundle?) {}

                    /**
                     * Keeps the newest partial result, both to show it and to fall back on if the final one
                     * comes back empty.
                     */
                    override fun onPartialResults(partialResults: Bundle?) {
                        partialResults?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()
                            ?.takeIf { it.isNotBlank() }?.let {
                                if (it != latest) changed = android.os.SystemClock.elapsedRealtime()
                                latest = it
                                onPartial(it)
                            }
                    }

                    /** The final text, or the last partial one if the recognizer returned nothing better. */
                    override fun onResults(results: Bundle?) {
                        val text = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()
                        done(text?.takeIf { it.isNotBlank() } ?: latest)
                    }

                    /**
                     * No match or a timeout means you said nothing, not a failure. Anything else, after
                     * you'd been heard, still uses what was heard.
                     */
                    override fun onError(error: Int) {
                        when {
                            latest.isNotBlank() -> done(latest) // we heard you; use it
                            error == SpeechRecognizer.ERROR_NO_MATCH || error == SpeechRecognizer.ERROR_SPEECH_TIMEOUT -> done("")
                            error == SpeechRecognizer.ERROR_LANGUAGE_NOT_SUPPORTED ||
                                error == SpeechRecognizer.ERROR_LANGUAGE_UNAVAILABLE -> {
                                // Android 13 can start the on-device model's download, for next time.
                                if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.TIRAMISU) {
                                    runCatching { r.triggerModelDownload(request()) }
                                }
                                fail(EarUnavailable())
                            }
                            else -> fail(EarError(error))
                        }
                    }
                })
                sessionOpen = true
                r.startListening(request(relay))
                main.postDelayed(watchdog, READY_TIMEOUT_MS)
                cont.invokeOnCancellation {
                    // Can come from any thread; the recognizer only takes calls on the main one. Only this
                    // session is cancelled, never a newer one that started meanwhile.
                    main.post {
                        main.removeCallbacks(watchdog)
                        relay?.close()
                        if (session == mine && sessionOpen) {
                            runCatching { r.cancel() }
                            sessionOpen = false
                        }
                    }
                }
            }
        }

    /** Ends listening now; the recognizer then delivers what it has. */
    override fun finish() {
        recognizer?.stopListening()
    }

    /** Destroys the recognizer, which holds the microphone and a connection to the speech service. */
    override fun release() {
        recognizer?.destroy()
        recognizer = null
        sessionOpen = false
    }
}

/**
 * An ear that records until you stop talking and then has the recording turned into text somewhere else:
 * Home Assistant ([HaEar]). The text appears all at once, after you stop,
 * unlike on the phone. With a [context], what's said is a question for her, so whose voice it is matters
 * ([VoiceId]). [through]: the microphone to use, when it isn't the device's own (the car's).
 */
abstract class RecordingEar(private val context: Context? = null, private val through: AudioDeviceInfo? = null) : Ear {

    override var patienceMs = PATIENCE_MS

    @Volatile
    private var finishNow = false

    /** Turns 16 kHz, 16-bit mono PCM into text. */
    protected abstract suspend fun transcribe(pcm: ByteArray): String

    override suspend fun listen(onPartial: (String) -> Unit, onLevel: (Float) -> Unit): String {
        finishNow = false
        val pcm = withContext(Dispatchers.IO) { record(onLevel) }
        if (pcm.isEmpty()) return ""
        onLevel(0f)
        return transcribe(pcm).trim()
    }

    /**
     * Records 16 kHz mono until a moment of quiet ([EndOfTurn.QUIET_MS]) after you've started talking (or 30
     * seconds, or finish()), so you don't have to tap to stop. "Talking" is measured against the room: the first
     * 200 ms learn its background noise. After her name you may already be talking then, so the room is never
     * taken to be louder than the wake word heard it before. Returns the raw audio, or nothing if you didn't
     * speak within [patienceMs].
     */
    @android.annotation.SuppressLint("MissingPermission") // the sheet asks for the microphone before it listens
    private suspend fun record(onLevel: (Float) -> Unit): ByteArray {
        val frame = RATE / 50 // 20 ms
        // Opened by her name: the wake word's microphone, which never closed ([MicRelay]); otherwise its own.
        val relayed = MicRelay.take()?.let { MicRelay.Reader(it) }
        val rec = if (relayed != null) null else {
            val min = AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
            AudioRecord(
                MediaRecorder.AudioSource.VOICE_RECOGNITION, RATE,
                AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, maxOf(min, frame * 2 * 10),
            )
        }
        // The wake word's microphone keeps a copy for this itself ([HandOff]).
        val turn = if (rec != null && context != null) VoiceId.begin(context) else null
        val out = ByteArrayOutputStream()
        val buf = ShortArray(frame)
        var noise = 0.0
        val before = if (relayed != null) RoomNoise.now()?.let { 32_768 * 10.0.pow(it / 20) } else null
        var frames = 0
        var speaking = false
        var silentMs = 0
        var totalMs = 0
        if (through != null) rec?.setPreferredDevice(through)
        rec?.startRecording()
        try {
            while (currentCoroutineContext().isActive && !finishNow) {
                val n = rec?.read(buf, 0, frame) ?: relayed!!.read(buf, 0, frame)
                if (n <= 0) break
                turn?.heard(buf, n)
                var sum = 0.0
                for (i in 0 until n) {
                    val s = buf[i].toInt()
                    sum += (s * s).toDouble()
                    out.write(s and 0xff)
                    out.write((s shr 8) and 0xff)
                }
                val rms = sqrt(sum / n)
                totalMs += 20
                frames++
                if (frames <= 10) { // first 200 ms: learn the room's background noise
                    noise += (rms - noise) / frames
                    if (frames == 10 && before != null) noise = minOf(noise, before)
                    continue
                }
                val threshold = maxOf(noise * 2.5, 300.0)
                onLevel((rms / (threshold * 4)).toFloat().coerceIn(0f, 1f))
                if (rms > threshold) {
                    speaking = true
                    silentMs = 0
                } else if (speaking) {
                    silentMs += 20
                }
                if (speaking && silentMs >= EndOfTurn.QUIET_MS) break // you stopped talking
                if (!speaking && totalMs >= patienceMs) return ByteArray(0) // nothing said
                if (totalMs >= 30_000) break
            }
        } finally {
            rec?.stop()
            rec?.release()
            relayed?.close()
            turn?.ended()
        }
        return if (speaking || finishNow) out.toByteArray() else ByteArray(0)
    }

    /** Stops recording at the next 20 ms frame. */
    override fun finish() {
        finishNow = true
    }

    /** Nothing to free: the recorder is closed after each recording. */
    override fun release() {}

    companion object {
        const val RATE = 16_000

        /** Raw 16-bit mono PCM with a WAV header, which every speech-to-text engine accepts. */
        fun wav(pcm: ByteArray, rate: Int): ByteArray {
            val header = ByteBuffer.allocate(44).order(ByteOrder.LITTLE_ENDIAN).apply {
                put("RIFF".toByteArray()); putInt(36 + pcm.size); put("WAVE".toByteArray())
                put("fmt ".toByteArray()); putInt(16); putShort(1); putShort(1)
                putInt(rate); putInt(rate * 2); putShort(2); putShort(16)
                put("data".toByteArray()); putInt(pcm.size)
            }
            return header.array() + pcm
        }
    }
}

/**
 * Home Assistant's speech-to-text, the engine Lena's voice assistant there uses: Whisper, Speech-to-Phrase, Home Assistant Cloud. Like a Home Assistant Voice
 * satellite, the display only records; Home Assistant does the hearing.
 */
class HaEar(context: Context, private val ha: HomeAssistant, private val chosen: HaHearing, through: AudioDeviceInfo? = null) :
    RecordingEar(context, through) {
    /** The chosen engine, or Home Assistant's first when none is chosen. */
    override suspend fun transcribe(pcm: ByteArray): String {
        val use = chosen.takeIf { it.engine.isNotBlank() } ?: ha.sttEngines().firstOrNull()?.let { HaHearing(it.entityId) }
            ?: throw IllegalStateException("Home Assistant has no speech-to-text set up (Settings → Voice assistants).")
        return ha.transcribe(use, pcm)
    }
}

/** Reads Lena's replies aloud. */
interface Mouth {
    /**
     * Whether she says it the way she feels, with her voice with feeling when it's on ([FeelingVoice]). Off unless it's
     * set before speaking, so what has to be plain and quick is said with the ordinary voice.
     */
    var withFeeling: Boolean
    /** How to say it instead of the way she feels, while she's telling a story ([Teller]); null for everything else. */
    var manner: Manner?
    /** Has the start of [text] made ahead, as [manner] says, so [say] can begin at once; not every voice needs it. */
    suspend fun prepare(text: String, manner: Manner) {}
    /** Told each piece of what she's saying as it starts to sound, for how much of it was heard ([Speech]). */
    var onPiece: ((String) -> Unit)?
    /** Speaks the text and returns when she's finished (or was stopped). */
    suspend fun say(text: String)
    /**
     * Speaks a reply that's still being written: each piece ([Sentences]) as it comes, in order, returning
     * once [pieces] is closed and all of it is said. A voice that can't start before the end waits for it.
     */
    suspend fun sayAsWritten(pieces: ReceiveChannel<String>) {
        val all = StringBuilder()
        for (piece in pieces) all.append(piece).append(' ')
        say(all.toString().trim())
    }
    /** Lowers her voice while it's decided whether someone called her, and back; not every voice can. */
    fun hush(on: Boolean) {}
    /** What plays her voice here, when it can tell what comes out of the speaker ([OwnVoice]); null when it can't. */
    val player: VoicePlayer? get() = null
    /** The speaker elsewhere in the room that says it instead; null when it's this device. */
    val elsewhere: SpeakerElsewhere? get() = null
    /** Stops speaking now. */
    fun stop()
    /** Frees the player or speech engine. */
    fun release()
}

/** Her voice as an assistant's sound, which Android puts on the media volume. */
val speechAttributes: AudioAttributes = AudioAttributes.Builder()
    .setUsage(AudioAttributes.USAGE_ASSISTANT)
    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
    .build()

/** Her voice as a phone call's sound: what goes through the car while its voice button has her listening ([CarLink]). */
val callAttributes: AudioAttributes = AudioAttributes.Builder()
    .setUsage(AudioAttributes.USAGE_VOICE_COMMUNICATION)
    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
    .build()

/** Splits a reply into short pieces so speaking can start before the whole reply is turned into audio. */
private fun pieces(text: String): List<String> {
    val sentences = text.split(Regex("(?<=[.!?])\\s+|\\n+")).map { it.trim() }.filter { it.isNotEmpty() }
    val out = mutableListOf<String>()
    val sb = StringBuilder()
    for (s in sentences) {
        val limit = if (out.isEmpty()) 160 else 400 // a short first piece starts speaking sooner
        if (sb.isNotEmpty() && sb.length + s.length > limit) {
            out += sb.toString()
            sb.clear()
        }
        if (sb.isNotEmpty()) sb.append(' ')
        sb.append(s)
    }
    if (sb.isNotEmpty()) out += sb.toString()
    return out
}

/** How her voice with feeling should sound here because of the room: hushed in a bedroom at night, else as she feels. */
private object NightVoice {
    val now: String? get() = if (Loudness.roomWantsQuiet) "night" else null
}

/**
 * Home Assistant's text-to-speech on this device: the voice Lena's voice
 * assistant uses (Piper, Home Assistant Cloud...), made there and played here, so she sounds the same on
 * every display and speaker ([Room.voice]). [attributes]: what kind of
 * sound it is to Android, which decides where it plays.
 */
class HaMouth(
    private val ha: HomeAssistant,
    private val chosen: HaVoice,
    attributes: AudioAttributes = speechAttributes,
) : Mouth {

    private companion object {
        const val HUSHED = 0.25f // of her usual volume
    }

    override val player = VoicePlayer(attributes)
    private var hushed = false
    override var withFeeling = false
    override var manner: Manner? = null
    override var onPiece: ((String) -> Unit)? = null

    /** The start of what's said next, made ahead ([prepare]): with which feeling, which words, and the sound. */
    private var ahead: Triple<String?, String, ByteArray>? = null

    /** Her voice with feeling, while that's the one speaking. */
    private var feeling: String? = null

    /** The chosen voice, or Home Assistant's first when none is chosen. */
    private suspend fun voice(): HaVoice {
        feeling = if (withFeeling) ha.feelingVoice(chosen.engine) else null
        return feeling?.let { HaVoice(it) } ?: ha.voice(chosen)
    }

    /** One piece as audio: with her [VoiceSounds] in her voice with feeling, without them in any other. */
    private suspend fun speech(voice: HaVoice, piece: String, how: Manner? = manner): ByteArray {
        val sounds = how?.feeling ?: NightVoice.now
        ahead?.let { (with, words, sound) -> if (words == piece && with == sounds) return sound.also { ahead = null } }
        return if (feeling != null) ha.speech(voice, piece, sounds) else ha.speech(voice, VoiceSounds.without(piece))
    }

    /** What [text] is said in, one after the other. */
    private fun parts(text: String) = pieces(text).filter { VoiceSounds.without(it).isNotBlank() }

    override suspend fun prepare(text: String, manner: Manner) {
        val first = parts(text).firstOrNull() ?: return
        val sound = speech(voice(), first, manner)
        ahead = Triple(manner.feeling ?: NightVoice.now, first, sound)
    }

    /**
     * Speaks a reply piece by piece: while one piece plays, the next is already being turned into audio, so
     * long replies start quickly and don't pause between sentences.
     */
    override suspend fun say(text: String) = coroutineScope {
        val parts = parts(text)
        if (parts.isEmpty()) return@coroutineScope
        val voice = voice()
        var next = async { speech(voice, parts[0]) }
        for (i in parts.indices) {
            val audio = next.await()
            if (i + 1 < parts.size) next = async { speech(voice, parts[i + 1]) }
            if (!play(audio, parts[i])) break
        }
        coroutineContext.cancelChildren() // the next piece, when she was stopped before it
    }

    /** Plays one [piece] of audio and waits for it to end; false when she was stopped. */
    private suspend fun play(audio: ByteArray, piece: String): Boolean {
        // How fast a story is told is its own business in her voice with feeling.
        val speed = manner?.speed?.takeIf { feeling == null } ?: 1f
        val sound = withContext(Dispatchers.Default) { VoiceSound.of(audio).at(speed) }
        player.volume = volume()
        val main = Handler(Looper.getMainLooper())
        return player.play(sound) { main.post { onPiece?.invoke(VoiceSounds.without(piece)) } }
    }

    /**
     * Speaks each piece as it's written: a piece starts turning into audio the moment it arrives, while
     * the one before is still playing, so she speaks without waiting for the rest of her reply.
     */
    override suspend fun sayAsWritten(pieces: ReceiveChannel<String>) = coroutineScope {
        val voice = voice()
        val audio = Channel<Pair<String, Deferred<ByteArray>>>(Channel.UNLIMITED)
        launch {
            for (piece in pieces) if (VoiceSounds.without(piece).isNotBlank()) audio.send(piece to async { speech(voice, piece) })
            audio.close()
        }
        for ((piece, sound) in audio) if (!play(sound.await(), piece)) break
        coroutineContext.cancelChildren() // what's still to come, when she was stopped
    }

    /** Of this device's volume: less as a bedtime story goes on, and less while it's decided whether she was called. */
    private fun volume(): Float = (manner?.volume ?: 1f) * (if (hushed) HUSHED else 1f)

    override fun hush(on: Boolean) {
        hushed = on
        player.volume = volume()
    }

    /** Stops at once; say() then ends. */
    override fun stop() = player.stop()

    override fun release() = player.stop()
}

/** The phone's own text-to-speech voice. */
class PhoneMouth(context: Context, attributes: AudioAttributes = speechAttributes) : Mouth {

    private val ready = CompletableDeferred<Boolean>()
    override var withFeeling = false // it has only the one voice
    override var manner: Manner? = null
    override var onPiece: ((String) -> Unit)? = null
    private val tts = TextToSpeech(context.applicationContext) { status -> ready.complete(status == TextToSpeech.SUCCESS) }

    init {
        tts.setAudioAttributes(attributes)
    }

    /** Speaks with the phone's engine, waiting for the utterance to finish. */
    override suspend fun say(text: String) {
        if (!ready.await()) return
        for (part in pieces(VoiceSounds.without(text))) speakPiece(part)
    }

    /** Speaks each piece as it's written, in order. */
    override suspend fun sayAsWritten(pieces: ReceiveChannel<String>) {
        if (!ready.await()) {
            pieces.consumeEach { } // nothing to speak with: let the reply finish
            return
        }
        for (piece in pieces) VoiceSounds.without(piece).let { if (it.isNotBlank()) speakPiece(it) }
    }

    /** One piece, returning when it's been said (or skipped on an error). */
    private suspend fun speakPiece(part: String) {
        tts.setSpeechRate(manner?.speed ?: 1f)
        val volume = Bundle().apply { putFloat(TextToSpeech.Engine.KEY_PARAM_VOLUME, manner?.volume ?: 1f) }
        suspendCancellableCoroutine { cont ->
            val id = UUID.randomUUID().toString()
            tts.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                /** Nothing to do when an utterance starts. */
                override fun onStart(utteranceId: String?) {}

                /** Finished: say() moves on to the next piece. */
                override fun onDone(utteranceId: String?) {
                    if (cont.isActive) cont.resume(Unit)
                }

                /** Older engines report failures here; a failed piece is skipped rather than stopping her. */
                // Android's older form, which older speech engines still call: kept on purpose.
                @Suppress("OVERRIDE_DEPRECATION")
                @Deprecated("Deprecated in Java")
                override fun onError(utteranceId: String?) {
                    if (cont.isActive) cont.resume(Unit)
                }

                /** The same, with the engine's error code. */
                override fun onError(utteranceId: String?, errorCode: Int) {
                    if (cont.isActive) cont.resume(Unit)
                }
            })
            tts.speak(part, TextToSpeech.QUEUE_FLUSH, volume, id)
            onPiece?.invoke(part)
            cont.invokeOnCancellation { tts.stop() }
        }
    }

    /** Stops speaking now. */
    override fun stop() {
        tts.stop()
    }

    /** Shuts the phone's speech engine down. */
    override fun release() {
        tts.shutdown()
    }
}

/**
 * Ducks music and other audio while Lena talks, at the volume that suits the moment ([Loudness]). On a
 * Home Assistant speaker ([HaSpeakerMouth]) neither applies: the tablet stays as it is.
 */
suspend fun <T> withSpeechFocus(context: Context, block: suspend () -> T): T {
    if (Room.speaksThroughSpeaker(context)) return block()
    val audio = context.getSystemService(AudioManager::class.java)
    val request = AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_MAY_DUCK)
        .setAudioAttributes(speechAttributes)
        .build()
    audio.requestAudioFocus(request)
    try {
        return Loudness.whileSpeaking(context) { block() }
    } finally {
        audio.abandonAudioFocusRequest(request)
    }
}

/**
 * An emergency's own way of being heard ([EmergencyActivity]): everything else on this device stops, and it's as loud
 * as this device goes, whatever the settings or the hour say. Always here, also when she speaks through a speaker.
 */
suspend fun <T> withEmergencyFocus(context: Context, block: suspend () -> T): T {
    val audio = context.getSystemService(AudioManager::class.java)
    val request = AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_EXCLUSIVE)
        .setAudioAttributes(speechAttributes)
        .build()
    audio.requestAudioFocus(request)
    try {
        return Loudness.atFullVolume(context) { block() }
    } finally {
        audio.abandonAudioFocusRequest(request)
    }
}

/**
 * Lena's voice on a speaker in Home Assistant (Settings → Where she speaks): everything she says is made by Home
 * Assistant's text-to-speech and played on that media player. This display gets the same sound, so she can be taken out
 * of its microphone ([SpeakerElsewhere]) and it knows when she's done. It returns once the speaker has finished, so
 * listening afterwards still works.
 */
class HaSpeakerMouth(private val ha: HomeAssistant, private val speaker: String, private val chosen: HaVoice) : Mouth {
    private companion object {
        /** A speaker that doesn't say it's playing has started by then, and is done this long after the sound's length. */
        const val START_MS = 12_000L
        const val LATE_MS = 3_000L
        const val LONGEST_MS = 10 * 60_000L
        const val LOOK_MS = 500L

        /** What's asked of a speaker is seen through, also when the sheet has closed: a muted one has to be heard again. */
        val calls = CoroutineScope(SupervisorJob() + Dispatchers.IO)

        /** Speakers muted until the announcement she was stopped in is over; the next one there waits for that. */
        val muted = ConcurrentHashMap<String, Job>()
    }

    /** What the speaker was asked to say: how it was doing then ([SpeakerNow]), and the request, which may last as long as she speaks. */
    private class Asked(val now: SpeakerNow, val request: Deferred<Unit>)

    override var withFeeling = false
    override var manner: Manner? = null
    override var onPiece: ((String) -> Unit)? = null
    override val elsewhere = SpeakerElsewhere.of(speaker)

    @Volatile
    private var asked: Asked? = null

    override suspend fun say(text: String) = coroutineScope {
        val plain = VoiceSounds.without(text)
        if (plain.isBlank()) return@coroutineScope
        val feeling = if (withFeeling) ha.feelingVoice(chosen.engine) else null
        val voice = feeling?.let { HaVoice(it) } ?: ha.voice(chosen, onSpeaker = true)
        muted[speaker]?.join()
        val path = if (feeling != null) ha.speechPath(voice, text, manner?.feeling ?: NightVoice.now) else ha.speechPath(voice, plain)
        val now = ha.speakerNow(speaker)
        val begin = SystemClock.elapsedRealtime()
        val request = calls.async { ha.play(speaker, path, now.announce) }
        asked = Asked(now, request)
        elsewhere.playing = null
        val sound = async { clip(path, begin) }
        val parts = pieces(plain)
        // Where in the sound each piece starts, by its share of the letters.
        val starts = parts.runningFold(0) { sum, part -> sum + part.length }.map { it.toFloat() / parts.sumOf(String::length) }
        var told = 0
        fun tell(until: Int) {
            for (i in told until minOf(until, parts.size)) onPiece?.invoke(parts[i])
            told = maxOf(told, minOf(until, parts.size))
        }
        var started = false
        var looked = 0L
        while (true) {
            val gone = SystemClock.elapsedRealtime() - begin
            val clip = if (sound.isCompleted) sound.await() else null
            // The speaker couldn't, and why. Once she's speaking there, a request that breaks off doesn't matter.
            if (request.isCompleted && !started && clip?.reached() == null) request.await()
            if (sound.isCompleted && clip == null && told == 0) {
                onPiece?.invoke(plain)
                told = parts.size
            }
            if (clip != null && now.busy && gone > LATE_MS) clip.started()
            clip?.reached()?.let { at -> tell(starts.count { it <= at }) }
            if (clip?.over() == true) break
            val length = clip?.lengthMs ?: 0
            if (!now.stops && request.isCompleted) break // it lasts as long as she speaks
            if (now.busy && (clip != null || !now.stops)) {
                // It was playing already, so what Home Assistant says about it doesn't tell.
                if (now.stops && gone > length + LATE_MS) break
            } else if ((now.announce || request.isCompleted) && gone - looked >= LOOK_MS) {
                looked = gone
                val state = runCatching { ha.state(speaker) }.getOrNull() ?: break
                if (state == "playing" || state == "buffering") {
                    started = true
                    clip?.started()
                } else if (started || gone > maxOf(START_MS, length + LATE_MS)) break
            }
            if (gone > LONGEST_MS) break
            delay(100)
        }
        tell(parts.size)
        asked = null
        elsewhere.playing = null
        sound.cancel()
    }

    /** The sound at [path], which the speaker was asked to play at [begin]; null when this display can't have it. */
    private suspend fun clip(path: String, begin: Long): SpeakerElsewhere.Clip? = try {
        val sound = ha.bytes(path)
        withContext(Dispatchers.Default) {
            val voice = VoiceSound.of(sound)
            val heard = To16k(voice.rate).next(FloatArray(voice.samples.size) { voice.samples[it].toFloat() })
            SpeakerElsewhere.Clip(heard, SystemClock::elapsedRealtime, begin).also { elsewhere.playing = it }
        }
    } catch (c: CancellationException) {
        throw c
    } catch (e: Exception) { // no answer, or a sound Android can't read
        Logs.w("Voice", "Couldn't get what the speaker plays, so it's harder to hear you over her", e)
        null
    }

    /**
     * Stops the speaker. One that can't be stopped partway ([SpeakerNow.stops]) is muted until it's done; Music
     * Assistant turns the sound on again as an announcement starts, so that's looked after until then.
     */
    override fun stop() {
        val (now, request) = asked?.let { it.now to it.request } ?: return
        asked = null
        val clip = elsewhere.playing
        val silencing = calls.launch {
            if (now.stops) {
                val early = request.isActive
                attempt("stop") { ha.stopPlaying(speaker) }
                // It may not have begun yet, and would now.
                if (early && withTimeoutOrNull(LATE_MS) { request.join() } != null && asked == null) attempt("stop") { ha.stopPlaying(speaker) }
            } else {
                var silent = now.muted
                while (request.isActive && attempt("mute") { if (!ha.speakerNow(speaker).muted) ha.muteSpeaker(speaker, true).also { silent = true } }) delay(LOOK_MS)
                request.join()
                if (silent && !now.muted) attempt("unmute") { ha.muteSpeaker(speaker, false) }
            }
        }
        if (!now.stops) muted[speaker] = silencing
        calls.launch {
            // The last of it may still be in the room.
            delay(LATE_MS)
            if (elsewhere.playing === clip) elsewhere.playing = null
        }
    }

    /** Asks the speaker to [what]; false when it can't. */
    private suspend fun attempt(what: String, block: suspend () -> Unit): Boolean = try {
        block()
        true
    } catch (e: IOException) {
        Logs.w("Voice", "Couldn't $what the speaker she speaks on", e)
        false
    }

    override fun release() {}
}
