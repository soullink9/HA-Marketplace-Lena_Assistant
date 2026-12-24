package io.github.soullink9.lena

import android.annotation.SuppressLint
import android.content.Context
import android.media.AudioAttributes
import android.media.AudioDeviceInfo
import android.media.AudioFocusRequest
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioRecord
import android.media.AudioTimestamp
import android.media.AudioTrack
import android.media.MediaRecorder
import android.media.audiofx.AcousticEchoCanceler
import android.media.audiofx.AutomaticGainControl
import android.media.audiofx.NoiseSuppressor
import android.os.Process
import android.os.SystemClock
import kotlin.math.roundToInt

/**
 * The sound of a call between rooms on this device: the microphone here for the other side ([onPiece], in pieces of
 * [JitterBuffer.PIECE] samples), and the other side's voice ([heard]) out of the speaker. Only made once somebody
 * answered ([CallActivity]), so the microphone isn't open before that.
 *
 * Both sides usually talk to a tablet on the wall, its speaker right beside its microphone, so without more the other
 * side would hear itself. Android's own echo cancelling for calls comes first, where there is one; what's left goes
 * through the one Lena hears you over her own voice with ([OwnVoice]), with a filter of its own, as calls play through
 * another part of Android.
 *
 * [onProblem] is told, on one of its threads, when the microphone or the speaker doesn't work, in words for the screen.
 */
class CallSound(private val c: Context, private val onPiece: (ShortArray) -> Unit, private val onProblem: (String) -> Unit) {
    private companion object {
        const val RATE = 16_000
        const val PIECE = JitterBuffer.PIECE

        /** Louder than this (dB below full scale), someone's talking, or at least there. */
        const val VOICE_DB = -50.0

        /** Pieces of nothing but zeros before Android must be blocking the microphone: three seconds. */
        const val BLOCKED = 94

        /** Pieces after which it looks whether this device is quick enough for [OwnVoice]: three seconds. */
        const val LOOK = 94

        /** Looks in a row at which it wasn't, before it goes without. The first is often slow: Android makes code fast as it runs. */
        const val TOO_SLOW = 2
    }

    /** What's come from the other side and wasn't heard yet. */
    val heard = JitterBuffer()

    /** While true, nothing from here goes to the other side. */
    @Volatile var muted = false

    /** When there was last a voice, on either side, on the clock that doesn't jump. */
    @Volatile var lastVoice = SystemClock.elapsedRealtime()
        private set

    @Volatile private var running = false
    private val audio = c.getSystemService(AudioManager::class.java)
    private val played = Played()
    private var track: AudioTrack? = null
    private val stamp = AudioTimestamp()
    private var volumeBefore: Int? = null
    private val attributes = AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_VOICE_COMMUNICATION)
        .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build()
    private val focus = AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_EXCLUSIVE).setAudioAttributes(attributes).build()

    /** Opens the microphone and the speaker. The microphone permission is asked for before ([CallActivity]). */
    fun start() {
        if (running) return
        running = true
        lastVoice = SystemClock.elapsedRealtime()
        audio.requestAudioFocus(focus) // music here stops for as long as the call lasts
        audio.mode = AudioManager.MODE_IN_COMMUNICATION
        runCatching { CallMode.aloud(audio, true) }.onFailure { Logs.w("Call", "Couldn't choose the speaker for a call", it) }
        runCatching { volumeBefore = CallMode.asLoudAsHer(c, audio) }.onFailure { Logs.w("Call", "Couldn't set the volume for a call", it) }
        Thread({ speak() }, "Lena call speaker").start()
        Thread({ listen() }, "Lena call microphone").start()
    }

    /** Closes both, and leaves the device's sound as it was. */
    fun stop() {
        if (!running) return
        running = false
        runCatching {
            volumeBefore?.let { audio.setStreamVolume(CallMode.STREAM, it, 0) }
            CallMode.aloud(audio, false)
        }.onFailure { Logs.w("Call", "Couldn't put the sound back after a call", it) }
        audio.mode = AudioManager.MODE_NORMAL
        audio.abandonAudioFocusRequest(focus)
    }

    /** The other side's voice, a piece after the other, silence included, until [stop]. */
    private fun speak() {
        Process.setThreadPriority(Process.THREAD_PRIORITY_URGENT_AUDIO)
        val player = try {
            val least = AudioTrack.getMinBufferSize(RATE, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT)
            AudioTrack.Builder().setAudioAttributes(attributes)
                .setAudioFormat(AudioFormat.Builder().setSampleRate(RATE).setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                    .setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build())
                .setTransferMode(AudioTrack.MODE_STREAM)
                .setBufferSizeInBytes(maxOf(least, 2 * PIECE * 2)) // as little as there can be: it all adds to the delay
                .build().also { it.play() }
        } catch (e: Exception) { // UnsupportedOperationException, or IllegalStateException when it can't play
            Logs.e("Call", "Couldn't open the speaker for a call", e)
            return onProblem("The speaker couldn't be opened")
        }
        synchronized(played) { track = player }
        val levels = FloatArray(PIECE)
        try {
            while (running) {
                val piece = heard.next()
                for (i in piece.indices) levels[i] = piece[i].toFloat()
                played.add(levels)
                noteVoice(piece)
                if (player.write(piece, 0, PIECE) < 0) {
                    if (running) {
                        Logs.e("Call", "Android stopped playing a call")
                        onProblem("The speaker stopped")
                    }
                    return
                }
            }
        } finally {
            synchronized(played) {
                track = null
                player.release()
            }
        }
    }

    /** Which sample of [played] comes out of the speaker now, as well as Android can say; null before any does. */
    private fun sounding(): Long? = synchronized(played) {
        val player = track ?: return null
        val frame = if (player.getTimestamp(stamp) && stamp.framePosition > 0)
            stamp.framePosition + (System.nanoTime() - stamp.nanoTime) * RATE / 1_000_000_000
        else player.playbackHeadPosition.toLong() and 0xFFFFFFFFL
        if (frame <= 0) null else frame
    }

    /** The microphone, without the other side's own voice, until [stop]. */
    @SuppressLint("MissingPermission") // asked for before
    private fun listen() {
        Process.setThreadPriority(Process.THREAD_PRIORITY_URGENT_AUDIO)
        val least = AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
        val mic = runCatching {
            AudioRecord(MediaRecorder.AudioSource.VOICE_COMMUNICATION, RATE, AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT, maxOf(least, PIECE * 2 * 4))
        }.getOrNull()
        if (mic == null || mic.state != AudioRecord.STATE_INITIALIZED) {
            mic?.release()
            Logs.w("Call", "Couldn't open the microphone for a call")
            return onProblem("The microphone couldn't be opened, so they can't hear you")
        }
        WakeListener.opened()
        val helpers = helpers(mic.audioSessionId)
        var ownVoice: OwnVoice? = OwnVoice(EchoFilter())
        var took = 0L // for [ownVoice], since the last look
        var pieces = 0
        var slow = 0
        val piece = ShortArray(PIECE)
        var zeros = 0
        try {
            mic.startRecording()
            while (running) {
                var read = 0
                while (read < PIECE && running) {
                    val n = mic.read(piece, read, PIECE - read)
                    if (n <= 0) {
                        if (running) {
                            Logs.w("Call", "Android stopped the microphone in a call ($n)")
                            onProblem("The microphone stopped, so they can't hear you")
                        }
                        return
                    }
                    read += n
                }
                if (read < PIECE) break
                // A blocked microphone delivers exact zeros; real rooms never do.
                zeros = if (piece.all { it.toInt() == 0 }) zeros + 1 else 0
                if (zeros == BLOCKED) onProblem("Android blocks the microphone, so they can't hear you")
                ownVoice?.let {
                    val from = System.nanoTime()
                    it.remove(piece, played, sounding())
                    took += System.nanoTime() - from
                    if (++pieces < LOOK) return@let
                    // More time than the sound itself takes, and the other side would only hear scraps of what's said.
                    slow = if (took / 1_000_000_000.0 > 0.8 * LOOK * PIECE / RATE) slow + 1 else 0
                    took = 0
                    pieces = 0
                    if (slow >= TOO_SLOW) {
                        Logs.w("Call", "This device is too slow to take the other side's voice out of the microphone; Android's own echo cancelling has to do")
                        ownVoice = null
                    }
                }
                if (muted) continue
                noteVoice(piece)
                onPiece(piece.copyOf())
            }
        } catch (e: IllegalStateException) {
            Logs.w("Call", "Another app has the microphone", e)
            onProblem("Another app is using the microphone, so they can't hear you")
        } finally {
            helpers.forEach { it.release() }
            mic.release()
            WakeListener.closed()
        }
    }

    /** Android's own help for calls, where the device has it: taking out the echo and noise, and evening out how loud it is. */
    private fun helpers(session: Int) = listOfNotNull(
        if (AcousticEchoCanceler.isAvailable()) AcousticEchoCanceler.create(session) else null,
        if (NoiseSuppressor.isAvailable()) NoiseSuppressor.create(session) else null,
        if (AutomaticGainControl.isAvailable()) AutomaticGainControl.create(session) else null,
    ).onEach { runCatching { it.enabled = true } }

    private fun noteVoice(piece: ShortArray) {
        if (RoomNoise.level(piece) > VOICE_DB) lastVoice = SystemClock.elapsedRealtime()
    }
}

/** How a call sounds on this device; also for trying that out ([RoomActivity]). */
object CallMode {
    const val STREAM = AudioManager.STREAM_VOICE_CALL

    /** Through the loudspeaker, unless something's plugged in or connected to talk through. */
    @Suppress("DEPRECATION") // the only way before Android 12
    fun aloud(audio: AudioManager, on: Boolean) {
        val worn = audio.getDevices(AudioManager.GET_DEVICES_OUTPUTS).any {
            it.type == AudioDeviceInfo.TYPE_WIRED_HEADSET || it.type == AudioDeviceInfo.TYPE_USB_HEADSET
        }
        if (Compat.choosesCallDevice) {
            if (!on) return audio.clearCommunicationDevice()
            if (!worn) audio.availableCommunicationDevices.firstOrNull { it.type == AudioDeviceInfo.TYPE_BUILTIN_SPEAKER }?.let(audio::setCommunicationDevice)
        } else audio.isSpeakerphoneOn = on && !worn
    }

    /** Calls have a volume of their own in Android, which nobody ever set on a wall display: it starts at hers. Returns what it was. */
    fun asLoudAsHer(c: Context, audio: AudioManager): Int? {
        if (audio.isVolumeFixed) return null
        val before = audio.getStreamVolume(STREAM)
        val most = audio.getStreamMaxVolume(STREAM)
        audio.setStreamVolume(STREAM, (Loudness.level(c) * most / 100.0).roundToInt().coerceIn(audio.getStreamMinVolume(STREAM).coerceAtLeast(1), most), 0)
        return before
    }

    /** Runs [block] with the device set up as in a call, as loud as she is now, then leaves its sound as it was. */
    suspend fun <T> asInCall(c: Context, block: suspend () -> T): T {
        val audio = c.getSystemService(AudioManager::class.java)
        var before: Int? = null
        try {
            audio.mode = AudioManager.MODE_IN_COMMUNICATION
            aloud(audio, true)
            before = asLoudAsHer(c, audio)
            return block()
        } finally {
            runCatching {
                before?.let { audio.setStreamVolume(STREAM, it, 0) }
                aloud(audio, false)
            }.onFailure { Logs.w("Call", "Couldn't put the sound back after trying out a call", it) }
            audio.mode = AudioManager.MODE_NORMAL
        }
    }
}
