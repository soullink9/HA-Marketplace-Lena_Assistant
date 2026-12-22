package io.github.soullink9.lena

import android.Manifest
import android.annotation.SuppressLint
import android.content.Context
import android.content.pm.PackageManager
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.media.audiofx.AcousticEchoCanceler
import android.os.Handler
import android.os.Looper

/**
 * Listens while she thinks and speaks, so you can cut in: for her name (with the wake word on), for you simply
 * talking over her ([TalkedOver], when Cutting in is set to that), and for "stop". When you do, it keeps the
 * microphone and hands it to the sheet ([MicRelay]), as the wake word does, so what you say straight after isn't
 * lost.
 *
 * She's talking meanwhile, so it records the way a phone call does, with Android's echo cancelling, which takes
 * out what this device plays, where the device has it. Whatever is left of her is dealt with too: her name or
 * "stop" doesn't count while she's saying that word herself, and see [TalkedOver].
 *
 * Her name goes through [WakeClaim] like any wake word, so someone calling her in another room doesn't stop her
 * here. How loud the room was is taken from before she spoke, so her own voice doesn't count as this room's noise.
 * Callbacks come on the main thread.
 */
class CutInListener(
    private val context: Context,
    private val by: CuttingIn,
    /** A phone or tablet in someone's hand (not a wall display), which her name is meant for ([WakeClaim]). */
    private val handheld: Boolean,
    /** What she's saying right now, "" while she isn't ([Speech.saying]). */
    private val saying: () -> String,
    /** Her name was heard, and it's being decided whether it was meant for this display: she lowers her voice. */
    private val onName: (Boolean) -> Unit,
    /** You cut in; true when you just started talking. Your voice waits in [MicRelay]. */
    private val onCutIn: (byTalking: Boolean) -> Unit,
    private val onStop: () -> Unit,
) {
    companion object {
        private const val RATE = 16_000

        /** The sound kept from before you were noticed: the half second it takes, and a little of the room first. */
        private const val LEAD_CHUNKS = 12

        /** How long to wait for whatever used the microphone last (your question's recording) to let go of it. */
        private const val MIC_WAIT_MS = 1_000L

        /** After another display took her name, it's ignored for a moment. */
        private const val DEAF_MS = 2_000L

        /** Whether there's anything to listen for: the wake word is on, or talking over her is enough. */
        fun wanted(c: Context): Boolean = Prefs.wakeWord(c) || Prefs.cuttingIn(c) == CuttingIn.TALKING
    }

    private val main = Handler(Looper.getMainLooper())
    @Volatile private var running = false

    /** Starts listening on its own thread; does nothing without the microphone permission. */
    fun start() {
        if (running || context.checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) return
        running = true
        Thread({ listen() }, "lena-cut-in").start()
    }

    /** Stops at the next piece of sound. A microphone already handed to the sheet goes on until it's done with it. */
    fun stop() {
        running = false
    }

    /** The microphone with echo cancelling where there is any, or the plain one. */
    @SuppressLint("MissingPermission") // checked in start()
    private fun microphone(): AudioRecord? {
        val min = AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
        val source = if (AcousticEchoCanceler.isAvailable()) MediaRecorder.AudioSource.VOICE_COMMUNICATION
        else MediaRecorder.AudioSource.VOICE_RECOGNITION
        val mic = runCatching {
            AudioRecord(source, RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, maxOf(min, WakeWord.CHUNK * 2 * 4))
        }.getOrNull()
        if (mic?.state == AudioRecord.STATE_INITIALIZED) return mic
        mic?.release()
        return null
    }

    private fun listen() {
        val until = System.currentTimeMillis() + MIC_WAIT_MS
        while (running && WakeListener.micsOpen > 0 && System.currentTimeMillis() < until) Thread.sleep(20)
        if (!running) return
        val phrase = Prefs.wakePhrase(context)
        val wake = Prefs.wakeWord(context)
        val name = if (wake && by != CuttingIn.OFF && WakeWord.available(context, phrase)) opened("her name") { WakeWord.open(context) } else null
        val stop = if (wake && StopWord.available(context)) opened("“stop”") { StopWord.engine(context) } else null
        val voice = if (by == CuttingIn.TALKING) opened("a voice") { SpeechCheck(context) } else null
        val mic = if (name != null || stop != null || voice != null) microphone() else null
        if (mic == null) {
            if (name != null || stop != null || voice != null) Logs.w("Ask", "Couldn't open the microphone while she talks, so you can't cut in this time")
            name?.close()
            stop?.close()
            voice?.close()
            running = false
            return
        }
        val echo = if (AcousticEchoCanceler.isAvailable()) runCatching { AcousticEchoCanceler.create(mic.audioSessionId)?.apply { enabled = true } }.getOrNull() else null
        WakeListener.opened()
        try {
            mic.startRecording()
            loop(mic, phrase, name, stop, voice)
        } catch (e: IllegalStateException) {
            Logs.w("Ask", "The microphone stopped while she talked, so you can't cut in this time", e)
        } finally {
            running = false
            runCatching { mic.stop() }
            echo?.release()
            mic.release()
            WakeListener.closed()
            name?.close()
            stop?.close()
            voice?.close()
        }
    }

    /** Loads a model, or says in the log what can't be listened for without it. */
    private fun <T> opened(what: String, open: () -> T): T? =
        runCatching(open).onFailure { Logs.e("Ask", "Couldn't load the model that listens for $what while she talks", it) }.getOrNull()

    /** The microphone passed on to the sheet, after [lead]; null when it can't be (the sheet then opens its own). */
    private fun handOff(lead: Collection<ShortArray> = emptyList()): HandOff? = runCatching { HandOff(VoiceId.begin(context), lead) }
        .onFailure { Logs.w("Ask", "Couldn't pass the microphone on; the sheet opens it itself", it) }.getOrNull()

    private fun loop(mic: AudioRecord, phrase: WakePhrase, name: WakeEngine?, stop: WakeEngine?, voice: SpeechCheck?) {
        val chunk = ShortArray(WakeWord.CHUNK)
        val lead = ArrayDeque<ShortArray>()
        val talked = TalkedOver()
        val loudness = WakeLevel()
        val room = RoomNoise.now() ?: -70.0
        var handOff: HandOff? = null
        var claim: WakeClaim? = null
        var deafUntil = 0L

        /** Hands over to the sheet, unless it has moved on meanwhile (she finished, or was stopped). */
        fun cutIn(byTalking: Boolean) {
            if (running) main.post { onCutIn(byTalking) } else MicRelay.drop()
            running = false
        }

        while (running || handOff?.open == true) {
            when (claim?.verdict) {
                true -> {
                    claim = null
                    Logs.i("Ask", "Heard “${phrase.label}”; she stops to listen")
                    cutIn(byTalking = false)
                }
                false -> {
                    claim = null
                    MicRelay.drop()
                    // She finished meanwhile and the sheet is already listening to this sound: leave it that.
                    if (running) {
                        handOff?.finish()
                        handOff = null
                        deafUntil = System.currentTimeMillis() + DEAF_MS
                        main.post { onName(false) }
                    }
                }
                null -> Unit
            }
            var read = 0
            while (read < chunk.size && (running || handOff?.open == true)) {
                val n = mic.read(chunk, read, chunk.size - read)
                if (n <= 0) break
                read += n
            }
            if (read < chunk.size) break
            if (handOff != null) {
                handOff.send(chunk)
                continue
            }
            if (claim != null) continue // still deciding, without a hand-off to keep the sound
            val db = RoomNoise.level(chunk)
            loudness.hear(db, room)
            val now = saying()
            if (stop?.listen(chunk)?.heard == true && !Words.says(now, "stop")) {
                running = false
                main.post(onStop)
                break
            }
            if (name?.listen(chunk)?.heard == true && System.currentTimeMillis() > deafUntil && !Words.says(now, phrase.label)) {
                handOff = handOff()
                claim = WakeClaim.start(context, loudness.aboveNoise(), 1f, handheld)
                main.post { onName(true) }
                continue
            }
            if (voice == null) continue
            lead.addLast(chunk.copyOf())
            while (lead.size > LEAD_CHUNKS) lead.removeFirst()
            val speech = voice.hear(chunk)
            if (now.isEmpty()) talked.reset() else if (talked.hear(db, speech)) {
                Logs.i("Ask", "Someone's talking over her; she stops to listen")
                handOff = handOff(lead)
                cutIn(byTalking = true)
            }
        }
        handOff?.finish()
    }
}
