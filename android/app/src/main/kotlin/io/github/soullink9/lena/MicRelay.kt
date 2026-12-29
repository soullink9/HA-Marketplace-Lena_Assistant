package io.github.soullink9.lena

import android.annotation.SuppressLint
import android.content.Context
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.ParcelFileDescriptor
import android.os.SystemClock
import java.io.Closeable
import java.io.IOException
import kotlin.math.sqrt

/**
 * The microphone handed from the wake word straight to the sheet, so it never goes off in between.
 *
 * Before, the wake word closed the microphone when it heard her name, the sheet opened, and the speech
 * recognizer opened it again: a second or two with no microphone, so what you said straight after her
 * name was lost, and sometimes the recognizer found the microphone still busy. Now the wake word keeps
 * recording and passes the sound on ([offer]); the sheet takes it ([take]) and gives it to the recognizer through
 * a pipe (Android's EXTRA_AUDIO_SOURCE) or to Home Assistant's speech-to-text. The whole question is kept until then
 * ([QuestionSound]), so one that has to start again, or takes over, hears it from the first word. Closing the relay
 * ends the hand-off, and the wake word lets go of the microphone.
 *
 * The audio is 16 kHz, 16-bit, mono PCM, little-endian, the same the wake word listens to.
 */
object MicRelay {
    /** An offered relay not taken within this long is closed: the sheet didn't come. */
    private const val TAKE_WITHIN_MS = 8_000L

    const val RATE = 16_000

    /** One question's [sound] from Lena's microphone, which goes on until [close]. */
    class Relay(val sound: QuestionSound, private val onClose: () -> Unit) : Closeable {
        /**
         * A new pipe with the question from its first word on. Everything that tries to turn it into words gets one of its
         * own, so what you said while an earlier try failed isn't lost. Whoever asked for it closes it.
         */
        fun pipe(): ParcelFileDescriptor {
            val (read, write) = ParcelFileDescriptor.createPipe()
            Thread({
                try {
                    ParcelFileDescriptor.AutoCloseOutputStream(write).use { sound.copyTo(it) }
                } catch (_: IOException) {
                    // The reader closed its side: it has what it needs.
                }
            }, "lena-mic-relay").start()
            return read
        }

        /** Ends the question: the microphone stops recording for it. Safe to call more than once. */
        override fun close() {
            if (sound.ended) return
            sound.end()
            onClose()
        }
    }

    private var pending: Relay? = null
    private var pendingSince = 0L

    /**
     * The wake word heard her name and is passing its microphone on, or something that couldn't turn the question into words
     * leaves it to the next. Replaces an older, untaken relay.
     */
    @Synchronized
    fun offer(relay: Relay) {
        if (pending !== relay) pending?.close()
        pending = relay
        pendingSince = SystemClock.elapsedRealtime()
    }

    /** Whether a relay is waiting to be taken: the sheet then listens at once, without waiting for the mic. */
    @Synchronized
    fun waiting(): Boolean {
        if (pending == null) return false
        if (SystemClock.elapsedRealtime() - pendingSince <= TAKE_WITHIN_MS) return true
        drop()
        return false
    }

    /** Takes the waiting relay, if there's a fresh one. The taker must close it when done, or offer it again. */
    @Synchronized
    fun take(): Relay? {
        if (!waiting()) return null
        return pending.also { pending = null }
    }

    /** Closes a waiting relay nobody will take. */
    @Synchronized
    fun drop() {
        pending?.close()
        pending = null
    }

    /** The same for this one, if it's still waiting; another that waits is somebody else's. */
    @Synchronized
    fun drop(relay: Relay) {
        if (pending === relay) drop()
    }

    /**
     * The same for one that has been waiting since [left] or longer. Android may tell a sheet that it's gone as much as ten
     * seconds after it closed, when somebody can be calling her again: that question belongs to the next sheet.
     */
    @Synchronized
    fun dropFrom(left: Long) {
        if (pendingSince <= left) drop()
    }

    /** Reads a relay as 16-bit samples, the way an AudioRecord would. */
    class Reader(private val relay: Relay) : Closeable {
        private val input = ParcelFileDescriptor.AutoCloseInputStream(relay.pipe())
        private var bytes = ByteArray(0)

        /** Fills up to [count] samples into [into] from [offset]; returns how many, or -1 at the end. */
        fun read(into: ShortArray, offset: Int, count: Int): Int {
            if (bytes.size < count * 2) bytes = ByteArray(count * 2)
            var got = 0
            try {
                while (got < count * 2) {
                    val n = input.read(bytes, got, count * 2 - got)
                    if (n < 0) break
                    got += n
                    if (got % 2 == 0 && got > 0) break // hand back whole samples as they come
                }
            } catch (_: IOException) {
                if (got == 0) return -1
            }
            if (got == 0) return -1
            val samples = got / 2
            for (i in 0 until samples) {
                into[offset + i] = ((bytes[2 * i].toInt() and 0xff) or (bytes[2 * i + 1].toInt() shl 8)).toShort()
            }
            return samples
        }

        override fun close() {
            runCatching { input.close() }
            relay.close()
        }
    }
}

/**
 * Lena's own microphone, piped to the phone's recognizer for one question ([PhoneEar]), the same way the
 * wake word hands its microphone on ([MicRelay]). The recognizer then never opens the microphone itself:
 * on a Galaxy Z Fold6 it stopped getting any sound that way (the level never moved, and it heard nothing),
 * while Lena's own recording still worked. The words still come
 * from the phone's own speech-to-text, and the sound never leaves the phone.
 *
 * [onLevel] gets the loudness of each 20 ms (0 to 1), for the orb: the recognizer may not report a level
 * for sound it's given. Returns null when the microphone can't be opened; the recognizer then opens its own.
 */
object MicFeed {
    private const val FRAME = MicRelay.RATE / 50 // 20 ms
    private const val MAX_MS = 45_000L

    @SuppressLint("MissingPermission") // the sheet asks for the microphone before it listens
    fun open(context: Context, onLevel: (Float) -> Unit): MicRelay.Relay? {
        val min = AudioRecord.getMinBufferSize(MicRelay.RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
        val rec = runCatching {
            AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION, MicRelay.RATE, AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT, maxOf(min, FRAME * 2 * 10))
        }.getOrNull()
        if (rec == null || rec.state != AudioRecord.STATE_INITIALIZED) {
            Logs.w("Voice", "Couldn't open the microphone for the phone's recognizer; it opens its own")
            rec?.release()
            return null
        }
        val turn = VoiceId.begin(context)
        val sound = QuestionSound()
        Thread({
            val buf = ShortArray(FRAME)
            val until = SystemClock.elapsedRealtime() + MAX_MS
            try {
                rec.startRecording()
                while (!sound.ended && SystemClock.elapsedRealtime() < until) {
                    val n = rec.read(buf, 0, FRAME)
                    if (n <= 0) break
                    turn?.heard(buf, n)
                    sound.add(buf, n)
                    var sum = 0.0
                    for (i in 0 until n) sum += buf[i].toDouble() * buf[i]
                    onLevel((sqrt(sum / n) / 3_000.0).toFloat().coerceIn(0f, 1f))
                }
            } catch (e: IllegalStateException) {
                Logs.w("Voice", "The microphone stopped recording for the phone's recognizer", e)
            } finally {
                runCatching { rec.stop() }
                rec.release()
                sound.end()
                turn?.ended()
            }
        }, "lena-mic-feed").start()
        return MicRelay.Relay(sound) {} // the thread sees that the question has ended
    }
}
