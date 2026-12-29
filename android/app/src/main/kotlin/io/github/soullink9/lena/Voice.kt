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
import android.os.ParcelFileDescriptor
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
import java.io.BufferedInputStream
import java.io.ByteArrayOutputStream
import java.io.DataInputStream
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

    /**
     * Why the last [listen] brought no words although somebody could be heard speaking, for the log; null when nobody could,
     * or it did.
     */
    val missed: String?

    /** Stop listening now and use what was heard so far. */
    fun finish()

    /** Frees the microphone and any recognizer. Called when the sheet closes; an ear can't be used after it. */
    fun release()
}

/** Heard for this long, somebody was speaking, and it wasn't just the end of her name or a knock ([Ear.missed]). */
private const val SPOKE_MS = 400

/** Milliseconds as seconds, for the log. */
private fun seconds(ms: Number): String = "%.1f s".format(ms.toLong() / 1_000.0)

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

    /** Whether it's the recognizer that doesn't work, rather than the microphone, the network, a permission or a busy moment. */
    val broken: Boolean
        get() = code !in setOf(
            SpeechRecognizer.ERROR_AUDIO, SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS, SpeechRecognizer.ERROR_NETWORK,
            SpeechRecognizer.ERROR_NETWORK_TIMEOUT, SpeechRecognizer.ERROR_RECOGNIZER_BUSY, SpeechRecognizer.ERROR_TOO_MANY_REQUESTS,
        )

    /** The error in plain words, for the note under the mic and the logs. */
    fun describe(): String = when (code) {
        SpeechRecognizer.ERROR_SERVER_DISCONNECTED -> "the phone's recognizer never got ready, or stopped answering (error 11)"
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
 * is given up after a few seconds, so listening can't hang; Home Assistant's speech-to-text then does it ([Ears]).
 */
class PhoneEar(private val context: Context) : Ear {

    companion object {
        private const val HOUR_MS = 60 * 60_000L

        /** How long it's passed over, by how often in a row it didn't work, and that in words. */
        private val PASSED_OVER = listOf(
            HOUR_MS to "an hour", 24 * HOUR_MS to "a day", 7 * 24 * HOUR_MS to "a week", 30 * 24 * HOUR_MS to "a month",
        )

        private fun kept(c: Context) = c.getSharedPreferences("lena_voice", Context.MODE_PRIVATE)

        /** Whether this device has a recognizer of the kind Lena would use ([onDevice]). */
        fun exists(c: Context): Boolean =
            if (onDevice(c)) SpeechRecognizer.isOnDeviceRecognitionAvailable(c) else SpeechRecognizer.isRecognitionAvailable(c)

        /**
         * Whether this device has a recognizer that works. One that didn't lately counts as not having one for a while,
         * longer each time in a row: some tablets have one that never answers, and every try costs somebody a question.
         */
        fun available(c: Context): Boolean {
            val left = kept(c).getLong("passed_over_until", 0) - System.currentTimeMillis()
            return exists(c) && left !in 1..PASSED_OVER.last().first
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

        /** Gives it another chance: it just worked, or someone tapped refresh in Settings. */
        fun trustAgain(c: Context) {
            if (kept(c).contains("passed_over_until")) kept(c).edit().remove("passed_over_until").remove("passed_over_times").apply()
        }

        /**
         * It didn't work, because of [why]: Home Assistant's is used for a while ([available]), except on a TV, where
         * nothing else hears the remote. Always in the log.
         */
        private fun passOver(c: Context, why: String) {
            if (!onDevice(c)) return Logs.w("Voice", "This device's own speech recognition didn't work: $why")
            val times = kept(c).getInt("passed_over_times", 0)
            val (ms, words) = PASSED_OVER[times.coerceIn(PASSED_OVER.indices)]
            Logs.w("Voice", "This device's own speech recognition didn't work: $why. Home Assistant's is used for $words, then it gets another try")
            kept(c).edit().putLong("passed_over_until", System.currentTimeMillis() + ms).putInt("passed_over_times", times + 1).apply()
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

    /** How the last session ended without words, and what happened before it, for [missed]. */
    private var wordless = ""
    override var missed: String? = null
        private set

    /**
     * Free-form speech with partial results, so your words appear as you speak. With [pipe], the sound
     * comes from Lena's microphone (the wake word's, which never closed, or [MicFeed]'s) instead of the
     * recognizer opening its own.
     */
    private fun request(pipe: ParcelFileDescriptor? = null) = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
        .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
        .putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
        .apply {
            if (pipe != null && Compat.recognizerTakesAudio) {
                putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE, pipe)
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
     * twice. If the recognizer broke or never got ready, starts over with a new one once. Lena's microphone stays open
     * through all of it and each try gets the question from its first word ([MicRelay.Relay.pipe]): you're talking
     * meanwhile. A recognizer that can't take it is an error here. Then the question waits in [MicRelay] for Home
     * Assistant's speech-to-text, or for whoever called this to drop it. Only one that hears through a TV's remote opens its own.
     */
    override suspend fun listen(onPartial: (String) -> Unit, onLevel: (Float) -> Unit): String {
        var reconnected = false
        var busyTries = 0
        var relayFailed = false
        var relay: MicRelay.Relay? = null
        val troubles = mutableListOf<String>()
        missed = null
        try {
            while (true) try {
                // The recognizer listens through Lena's microphone: the wake word's, still open after her
                // name, or else one opened for this question ([MicFeed]); the phone's recognizer doesn't
                // open its own (a Galaxy Z Fold6's got only silence that way). On a TV it does, since that's
                // what hears through the remote, and before Android 13 it always does: only Android 13 and
                // later can give it Lena's microphone.
                relay = when {
                    relayFailed || !Compat.recognizerTakesAudio -> null.also { MicRelay.drop() }
                    else -> relay ?: MicRelay.take() ?: if (onDevice(context)) MicFeed.open(context, onLevel) else null
                }
                if (relay == null) VoiceId.notHeard("its own speech recognition kept the sound to itself, so she couldn't tell whose voice it was")
                val said = once(onPartial, onLevel, relay)
                val sound = relay?.sound
                if (said.isNotBlank()) trustAgain(context)
                else if (sound != null && sound.spokenMs >= SPOKE_MS) {
                    val before = if (troubles.isEmpty()) "" else ", after ${troubles.joinToString(", then ")}"
                    missed = "this device's own speech recognition made no words of ${seconds(sound.ms)} of sound with " +
                        "${seconds(sound.spokenMs)} of a voice in it ($wordless$before)"
                }
                return said
            } catch (e: EarUnavailable) {
                relay = relay.leave()
                passOver(context, "it doesn't have your language yet")
                throw e
            } catch (e: EarError) {
                troubles += e.describe()
                when {
                    // It couldn't use Lena's microphone, but has one of its own that may hear: a TV's remote.
                    lastRelayed && !relayFailed && !givesSound(context) -> {
                        Logs.i("Voice", "The recognizer couldn't take Lena's microphone (${e.describe()}); it opens its own")
                        relayFailed = true
                        relay?.close()
                        relay = null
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
                    else -> {
                        relay = relay.leave()
                        // Given Lena's microphone, a microphone error means that it can't take the sound.
                        if (e.broken || lastRelayed && e.code == SpeechRecognizer.ERROR_AUDIO) passOver(context, e.describe()) else Logs.w("Voice", "The phone couldn't listen: ${e.describe()}")
                        throw e
                    }
                }
            }
        } finally {
            relay?.close()
        }
    }

    /** Leaves the question, from its first word, to whatever tries next; there's none here any more. */
    private fun MicRelay.Relay?.leave(): MicRelay.Relay? {
        this?.let(MicRelay::offer)
        return null
    }

    /**
     * One recognition, turned from the recognizer's callbacks into a suspending call that returns the text.
     * Recognizers must be driven from the main thread. After an error, [relay] is left open for another try.
     */
    private suspend fun once(onPartial: (String) -> Unit, onLevel: (Float) -> Unit, relay: MicRelay.Relay?): String =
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
            val pipe = relay?.pipe()
            suspendCancellableCoroutine { cont ->
                var latest = ""
                var ready = false
                val asked = SystemClock.elapsedRealtime()
                var readyAt = asked
                lateinit var watchdog: Runnable
                lateinit var endpointer: Runnable
                /** Ends this session's bookkeeping, if it's still the current one, and lets go of its pipe. */
                fun close() {
                    main.removeCallbacks(watchdog)
                    main.removeCallbacks(endpointer)
                    runCatching { pipe?.close() }
                    if (session == mine) sessionOpen = false
                }
                /** Finishes with the text, once: the recognizer can call back more than once. */
                fun done(text: String, how: String) {
                    close()
                    relay?.close() // the question is over
                    val now = SystemClock.elapsedRealtime()
                    if (session == mine) wordless = "$how; ready after ${seconds(readyAt - asked)}, over ${seconds(now - readyAt)} later"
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
                        relay?.close() // the end of the sound: the pipe ends once the recognizer has all of it
                        runCatching { r.stopListening() }
                        // If the result still doesn't come, use what was heard.
                        main.postDelayed({ if (session == mine) { runCatching { r.cancel() }; done(latest, "it never answered") } }, RESULT_WAIT_MS)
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
                        readyAt = SystemClock.elapsedRealtime()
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
                        done(text?.takeIf { it.isNotBlank() } ?: latest, "its answer was empty")
                    }

                    /**
                     * No match or a timeout means you said nothing, not a failure. Anything else, after
                     * you'd been heard, still uses what was heard.
                     */
                    override fun onError(error: Int) {
                        when {
                            latest.isNotBlank() -> done(latest, "") // we heard you; use it
                            error == SpeechRecognizer.ERROR_NO_MATCH || error == SpeechRecognizer.ERROR_SPEECH_TIMEOUT -> done("", "it heard no words, error $error")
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
                r.startListening(request(pipe))
                main.postDelayed(watchdog, READY_TIMEOUT_MS)
                cont.invokeOnCancellation {
                    // Can come from any thread; the recognizer only takes calls on the main one. Only this
                    // session is cancelled, never a newer one that started meanwhile.
                    main.post {
                        main.removeCallbacks(watchdog)
                        main.removeCallbacks(endpointer)
                        runCatching { pipe?.close() }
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
 * How this device hears you, which isn't a setting: with its own speech recognition, and with Home Assistant's
 * speech-to-text where that can't be used.
 */
object Ears {
    /** The ear to listen with. If it's a [PhoneEar] and fails, [house] is the one to try next. */
    fun first(c: Context): Ear = if (own(c)) PhoneEar(c) else house(c) ?: PhoneEar(c)

    /** Home Assistant's; null without one. */
    fun house(c: Context): Ear? = HomeAssistant.from(c)?.let { HaEar(c, it, Room.hearing(c)) }

    /**
     * Whether it's this device's own.
     *
     * - On a phone or tablet only Android's on-device recognition, which never sends the sound anywhere. Before Android 12
     *   there's only the maker's speech service, which may, so there it's Home Assistant's.
     * - Android 12's keeps the sound to itself, so a wall display there that's to know people by their voice ([VoiceId])
     *   hears through Home Assistant.
     * - A TV hears through its own speech service, which is the only way to the remote's microphone; with a microphone
     *   plugged in, it doesn't need that.
     */
    fun own(c: Context): Boolean = when {
        Tv.isTv(c) -> PhoneEar.exists(c) && !pluggedIn(c)
        !PhoneEar.onDevice(c) || !PhoneEar.available(c) -> false
        else -> PhoneEar.givesSound(c) || !VoiceId.isWanted(c) || !DashboardActivity.isWallDisplay(c)
    }

    /** Whether a USB microphone, webcam or headset is plugged in. */
    private fun pluggedIn(c: Context): Boolean =
        c.getSystemService(AudioManager::class.java).getDevices(AudioManager.GET_DEVICES_INPUTS)
            .any { it.type == AudioDeviceInfo.TYPE_USB_DEVICE || it.type == AudioDeviceInfo.TYPE_USB_HEADSET || it.type == AudioDeviceInfo.TYPE_WIRED_HEADSET }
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

    override var missed: String? = null
        protected set

    /** Turns 16 kHz, 16-bit mono PCM into text. */
    protected abstract suspend fun transcribe(pcm: ByteArray): String

    override suspend fun listen(onPartial: (String) -> Unit, onLevel: (Float) -> Unit): String {
        finishNow = false
        missed = null
        val levels = mutableListOf<Level>()
        val pcm = withContext(Dispatchers.IO) { record(onLevel, levels) }
        if (pcm.isNotEmpty()) onLevel(0f)
        val said = if (pcm.isEmpty()) "" else transcribe(pcm).trim()
        val spoken = Level.spokenMs(levels)
        if (said.isBlank() && spoken >= SPOKE_MS) {
            val why = if (pcm.isEmpty()) "it was too quiet to be taken for a question" else "Home Assistant's speech-to-text made no words of it"
            missed = "$why (${seconds(levels.sumOf { it.ms })} of sound with ${seconds(spoken)} of a voice in it, ${levels.maxOf { it.db }.toInt()} dB at the loudest)"
        }
        return said
    }

    /**
     * Records 16 kHz mono until a moment of quiet ([EndOfTurn.QUIET_MS]) after you've started talking (or 30
     * seconds, or finish()), so you don't have to tap to stop. "Talking" is measured against the room: the first
     * 200 ms learn its background noise. After her name you may already be talking then, so the room is never
     * taken to be louder than the wake word heard it before. Returns the raw audio, or nothing if you didn't
     * speak within [patienceMs]. [levels] gets how loud each piece of it was.
     */
    @android.annotation.SuppressLint("MissingPermission") // the sheet asks for the microphone before it listens
    private suspend fun record(onLevel: (Float) -> Unit, levels: MutableList<Level>): ByteArray {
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
                levels += Level.of(buf, n)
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

/**
 * Her voice, on the media volume: the one [Loudness] sets and the device's volume buttons change. Not as an assistant's
 * sound (USAGE_ASSISTANT), though that's what she is: Samsung plays that at Bixby's volume, and Android 17 has a volume
 * of its own for it on every device, so nothing she did to the media volume could be heard.
 */
val speechAttributes: AudioAttributes = onMediaVolume(AudioAttributes.CONTENT_TYPE_SPEECH)

/** Her other sounds, on the same volume as her voice: a chime, a call's ringtone, an emergency's alarm. */
val soundAttributes: AudioAttributes = onMediaVolume(AudioAttributes.CONTENT_TYPE_SONIFICATION)

/** Other apps can record a device's media sound; hers stays private, as an assistant's is. */
private fun onMediaVolume(content: Int) = AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA).setContentType(content)
    .setAllowedCapturePolicy(AudioAttributes.ALLOW_CAPTURE_BY_SYSTEM).build()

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
        return player.play(sound) { main.post { FigureShow.says(piece); onPiece?.invoke(VoiceSounds.without(piece)) } }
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
            FigureShow.says(part)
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
class HaSpeakerMouth(private val ha: HomeAssistant, private val speaker: String, private val chosen: HaVoice,
    /** How loud she speaks there right now, 0 to 100; null leaves the speaker as it is ([KnownRoom.volumeNow]). */
    private val volume: () -> Int? = { null }) : Mouth {
    private companion object {
        /** A speaker that doesn't say it's playing has started by then, and is done this long after the sound's length. */
        const val START_MS = 12_000L
        const val LATE_MS = 3_000L
        const val LONGEST_MS = 10 * 60_000L
        const val LOOK_MS = 500L

        const val WAV_HEADER = 44
        const val WAV_RATE = 24 // where in it the rate is

        /** What's asked of a speaker is seen through, also when the sheet has closed: a muted one has to be heard again. */
        val calls = CoroutineScope(SupervisorJob() + Dispatchers.IO)

        /** Speakers muted until the announcement she was stopped in is over; the next one there waits for that. */
        val muted = ConcurrentHashMap<String, Job>()

        /** Speakers getting their own volume back; the next one there waits for that too. */
        val goingBack = ConcurrentHashMap<String, Job>()
    }

    /** What the speaker was asked to say: how it was doing then ([SpeakerNow]), and the request, which may last as long as she speaks. */
    private class Asked(val now: SpeakerNow, val request: Deferred<Unit>)

    /** The volume the speaker had [before], and the one she speaks at. */
    private class Lent(val before: Int, val hers: Int)

    override var withFeeling = false
    override var manner: Manner? = null
    override var onPiece: ((String) -> Unit)? = null
    override val elsewhere = SpeakerElsewhere.of(speaker)

    @Volatile
    private var asked: Asked? = null

    @Volatile
    private var lent: Lent? = null

    /** A piece of what she says: its words, and where in the sound it starts, in milliseconds. */
    private class Part(val words: String, val at: Long)

    override suspend fun say(text: String) {
        val all = Channel<String>(Channel.UNLIMITED)
        pieces(text).forEach { all.trySend(it) }
        all.close()
        sayAsWritten(all)
    }

    /**
     * Says a reply that's still being written: from its first sentence on where the speaker can ([SpeakerNow.early]),
     * else all of it at once.
     */
    override suspend fun sayAsWritten(pieces: ReceiveChannel<String>) {
        var done = false
        try {
            sayAt(pieces)
            done = true
        } finally {
            giveBack(cutOff = !done)
        }
    }

    /** Sets the speaker to the volume she speaks at, unless it can announce her at that by itself. */
    private suspend fun borrow(now: SpeakerNow) {
        val hers = volume() ?: return
        val before = now.volume ?: return
        if (!now.stops || hers == before) return
        lent = Lent(before, hers)
        attempt("set the volume of") { ha.setSpeakerVolume(speaker, hers) }
    }

    /** Puts the speaker's own volume back, once it's silent when she was [cutOff]; if someone changed it meanwhile, theirs stays. */
    private fun giveBack(cutOff: Boolean = false) {
        val (before, hers) = lent?.let { it.before to it.hers } ?: return
        lent = null
        goingBack[speaker] = calls.launch {
            if (cutOff) delay(LOOK_MS)
            attempt("put back the volume of") {
                if (ha.speakerVolume(speaker).let { it == null || it == hers || it == before }) ha.setSpeakerVolume(speaker, before)
            }
        }
    }

    private suspend fun sayAt(pieces: ReceiveChannel<String>) = coroutineScope {
        // Everything that doesn't need her words is asked while she's still writing the first.
        val ready = async {
            muted[speaker]?.join()
            goingBack[speaker]?.join()
            ha.speakerNow(speaker).also { borrow(it) }
        }
        val feeling = if (withFeeling) ha.feelingVoice(chosen.engine) else null
        val voice = feeling?.let { HaVoice(it) } ?: ha.voice(chosen, onSpeaker = true)
        val how = if (feeling != null) manner?.feeling ?: NightVoice.now else null
        fun spoken(piece: String) = if (feeling != null) piece else VoiceSounds.without(piece)
        var first = ""
        for (piece in pieces) {
            first = piece
            if (VoiceSounds.without(piece).isNotBlank()) break
        }
        if (VoiceSounds.without(first).isBlank()) {
            ready.cancel()
            return@coroutineScope
        }
        val now = ready.await()
        val growing = if (now.early) ha.startSaying(voice, spoken(first), how) else null
        if (growing != null) sayGrowing(growing, now, first, pieces, ::spoken) else {
            val all = StringBuilder(first)
            for (piece in pieces) all.append(' ').append(piece)
            sayWhole(ha.speechPath(voice, spoken(all.toString()), how), now, VoiceSounds.without(all.toString()))
        }
    }

    /** Has the speaker play what's [growing], which began with [first], and adds the [rest] to it as it's written. */
    private suspend fun sayGrowing(growing: HomeAssistant.Growing, now: SpeakerNow, first: String, rest: ReceiveChannel<String>,
        spoken: (String) -> String) = coroutineScope {
        val parts = mutableListOf(Part(VoiceSounds.without(first), 0))
        var broke: Exception? = null
        try {
            val clip = ask(growing.path, now)
            calls.launch { hear(growing.path, clip) }
            val adding = launch {
                try {
                    for (piece in rest) {
                        val words = VoiceSounds.without(piece)
                        if (words.isNotBlank()) parts += Part(words, ha.sayAlso(growing, spoken(piece)))
                    }
                } catch (e: IOException) {
                    broke = e
                }
                calls.launch { attempt("finish what she says on") { ha.saidAll(growing) } }
            }
            follow(clip, now) { parts }
            adding.cancel()
        } catch (c: CancellationException) {
            calls.launch { attempt("finish what she says on") { ha.saidAll(growing) } }
            throw c
        }
        broke?.let { throw it } // what's left is said another way
    }

    /** Has the speaker say what's at [path], all of it ([plain], without her sounds). */
    private suspend fun sayWhole(path: String, now: SpeakerNow, plain: String) = coroutineScope {
        val clip = ask(path, now)
        val sound = launch { fetch(path, clip) }
        val words = pieces(plain)
        val letters = words.sumOf(String::length)
        follow(clip, now) {
            // Where each piece starts is told by its share of the letters.
            var before = 0
            if (clip.whole) words.map { piece -> Part(piece, clip.lengthMs * before / letters).also { before += piece.length } }
            else if (clip.missing) listOf(Part(plain, 0)) else emptyList()
        }
        sound.cancel()
    }

    /** Asks the speaker to play what's at [path]. What this display knows of that sound goes into the clip. */
    private fun ask(path: String, now: SpeakerNow): SpeakerElsewhere.Clip {
        val clip = SpeakerElsewhere.Clip(SystemClock::elapsedRealtime)
        asked = Asked(now, calls.async { ha.play(speaker, path, now.announce, if (now.stops) null else volume()) })
        elsewhere.playing = clip
        return clip
    }

    /** Waits until the speaker has said the [clip], and tells each of its [parts] as it gets there ([onPiece]). */
    private suspend fun follow(clip: SpeakerElsewhere.Clip, now: SpeakerNow, parts: () -> List<Part>) {
        val begin = SystemClock.elapsedRealtime()
        val request = asked?.request ?: return
        var told = 0
        fun tell(until: Long) = parts().let { all ->
            while (told < all.size && all[told].at <= until) {
                FigureShow.says(all[told].words)
                onPiece?.invoke(all[told].words)
                told++
            }
        }
        var started = false
        var looked = 0L
        while (true) {
            val gone = SystemClock.elapsedRealtime() - begin
            // The speaker couldn't, and why. Once she's speaking there, a request that breaks off doesn't matter.
            if (request.isCompleted && !started && clip.reached() == null) request.await()
            if (clip.missing) tell(Long.MAX_VALUE)
            if (clip.whole && now.busy && gone > LATE_MS) clip.started()
            clip.reached()?.let { tell(it) }
            if (clip.over()) break
            if (!now.stops && request.isCompleted) break // it lasts as long as she speaks
            if (now.busy && (clip.whole || !now.stops)) {
                // It was playing already, so what Home Assistant says about it doesn't tell.
                if (now.stops && gone > clip.lengthMs + LATE_MS) break
            } else if ((now.announce || request.isCompleted) && gone - looked >= LOOK_MS) {
                looked = gone
                val state = runCatching { ha.state(speaker) }.getOrNull() ?: break
                if (state == "playing" || state == "buffering") {
                    started = true
                    clip.started()
                } else if (started || gone > maxOf(START_MS, clip.lengthMs + LATE_MS)) break
            }
            if (gone > LONGEST_MS) break
            delay(100)
        }
        tell(Long.MAX_VALUE)
        clip.tookMs()?.let { Logs.i("Voice", "The speaker began $it ms after it was asked") }
        asked = null
        elsewhere.playing = null
    }

    /** Gets the sound at [path] for the [clip], all at once. */
    private suspend fun fetch(path: String, clip: SpeakerElsewhere.Clip) = known(clip) {
        val sound = ha.bytes(path)
        withContext(Dispatchers.Default) {
            val voice = VoiceSound.of(sound)
            clip.add(To16k(voice.rate).next(FloatArray(voice.samples.size) { voice.samples[it].toFloat() }))
        }
    }

    /** The same while it's still growing: plain samples after a WAV's header, the way the integration makes it. */
    private suspend fun hear(path: String, clip: SpeakerElsewhere.Clip) = known(clip) {
        withContext(Dispatchers.IO) {
            val stream = ha.openStream(path)
            try {
                DataInputStream(BufferedInputStream(stream.inputStream)).use { sound ->
                    val header = ByteArray(WAV_HEADER).also(sound::readFully)
                    val at16k = To16k(ByteBuffer.wrap(header).order(ByteOrder.LITTLE_ENDIAN).getInt(WAV_RATE))
                    val bytes = ByteArray(1 shl 12)
                    var kept = 0 // half a sample from the time before
                    while (true) {
                        val n = sound.read(bytes, kept, bytes.size - kept)
                        if (n < 0) break
                        val samples = ByteBuffer.wrap(bytes, 0, kept + n).order(ByteOrder.LITTLE_ENDIAN).asShortBuffer()
                        val count = samples.remaining()
                        clip.add(at16k.next(FloatArray(count) { samples.get(it).toFloat() }))
                        kept = (kept + n) % 2
                        if (kept == 1) bytes[0] = bytes[2 * count]
                    }
                }
            } finally {
                stream.disconnect()
            }
        }
    }

    /** Has [get] fill the [clip]; without it she's still heard, only not taken out of the microphone here. */
    private suspend fun known(clip: SpeakerElsewhere.Clip, get: suspend () -> Unit) = try {
        get()
        clip.ends()
    } catch (c: CancellationException) {
        throw c
    } catch (e: Exception) { // no answer, or a sound Android can't read
        Logs.w("Voice", "Couldn't get what the speaker plays, so it's harder to hear you over her", e)
        clip.ends(failed = true)
        elsewhere.playing = null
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
