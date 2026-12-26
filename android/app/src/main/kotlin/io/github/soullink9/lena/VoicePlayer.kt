package io.github.soullink9.lena

import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioTimestamp
import android.media.AudioTrack
import android.media.MediaCodec
import android.media.MediaDataSource
import android.media.MediaExtractor
import android.media.MediaFormat
import android.os.Process
import android.os.SystemClock
import androidx.annotation.OptIn
import androidx.media3.common.C
import androidx.media3.common.audio.AudioProcessor
import androidx.media3.common.audio.SonicAudioProcessor
import androidx.media3.common.util.UnstableApi
import kotlinx.coroutines.CompletableDeferred
import java.io.IOException
import java.nio.ByteBuffer
import java.nio.ByteOrder

/** One piece of what she says as plain sound: one channel, on the 16-bit scale. */
class VoiceSound(val rate: Int, val samples: ShortArray) {

    /** The same words at another [speed], as high or low as they were, the way Android's own player does it (Sonic). */
    @OptIn(UnstableApi::class)
    fun at(speed: Float): VoiceSound {
        if (speed == 1f) return this
        val sonic = SonicAudioProcessor()
        sonic.setSpeed(speed)
        sonic.configure(AudioProcessor.AudioFormat(rate, 1, C.ENCODING_PCM_16BIT))
        sonic.flush(AudioProcessor.StreamMetadata.DEFAULT)
        val input = ByteBuffer.allocateDirect(samples.size * 2).order(ByteOrder.nativeOrder())
        input.asShortBuffer().put(samples)
        sonic.queueInput(input)
        sonic.queueEndOfStream()
        var all = ShortArray(0)
        while (true) {
            val out = sonic.output
            if (!out.hasRemaining()) break
            all += out.asShortBuffer().let { s -> ShortArray(s.remaining()).also { s.get(it) } }
            out.position(out.limit())
        }
        sonic.reset()
        return VoiceSound(rate, all)
    }

    companion object {
        private const val WAIT_US = 10_000L
        private const val LEAST_S = 2

        /**
         * The sound in a file Home Assistant's text-to-speech made, or of an alarm (WAV, MP3, Ogg, FLAC: whatever Android can
         * play); its first [most] seconds, when it's longer. On a device so slow that it's still reading after
         * [patienceMs], as much as it has read by then will do, from [LEAST_S] seconds.
         */
        fun of(file: ByteArray, most: Int = Int.MAX_VALUE, patienceMs: Long = Long.MAX_VALUE): VoiceSound {
            val began = SystemClock.elapsedRealtime()
            val enough = { seconds: Int -> seconds >= most || seconds >= LEAST_S && SystemClock.elapsedRealtime() - began > patienceMs }
            val extractor = MediaExtractor()
            try {
                extractor.setDataSource(object : MediaDataSource() {
                    override fun readAt(position: Long, buffer: ByteArray, offset: Int, size: Int): Int {
                        if (position >= file.size) return -1
                        val n = minOf(size.toLong(), file.size - position).toInt()
                        file.copyInto(buffer, offset, position.toInt(), position.toInt() + n)
                        return n
                    }

                    override fun getSize() = file.size.toLong()
                    override fun close() {}
                })
                val track = (0 until extractor.trackCount).firstOrNull {
                    extractor.getTrackFormat(it).getString(MediaFormat.KEY_MIME).orEmpty().startsWith("audio/")
                } ?: throw IOException("The file has no sound in it")
                extractor.selectTrack(track)
                val format = extractor.getTrackFormat(track)
                return if (format.getString(MediaFormat.KEY_MIME) == MediaFormat.MIMETYPE_AUDIO_RAW) plain(extractor, format, enough)
                else decoded(extractor, format, enough)
            } finally {
                extractor.release()
            }
        }

        /** A WAV's samples, which need no decoding. */
        private fun plain(extractor: MediaExtractor, format: MediaFormat, enough: (Int) -> Boolean): VoiceSound {
            val collected = Collected()
            val buffer = ByteBuffer.allocateDirect(1 shl 18).order(ByteOrder.nativeOrder())
            while (!enough(collected.seconds)) {
                val n = extractor.readSampleData(buffer, 0)
                if (n < 0) break
                buffer.position(0).limit(n)
                collected.add(buffer, format)
                buffer.clear()
                extractor.advance()
            }
            return collected.sound()
        }

        /** Anything else, through Android's decoder for it. */
        private fun decoded(extractor: MediaExtractor, format: MediaFormat, enough: (Int) -> Boolean): VoiceSound {
            val codec = MediaCodec.createDecoderByType(format.getString(MediaFormat.KEY_MIME)!!)
            try {
                codec.configure(format, null, null, 0)
                codec.start()
                val collected = Collected()
                val info = MediaCodec.BufferInfo()
                var fed = false
                while (true) {
                    if (!fed) {
                        val i = codec.dequeueInputBuffer(WAIT_US)
                        if (i >= 0) {
                            val n = extractor.readSampleData(codec.getInputBuffer(i)!!, 0)
                            fed = n < 0
                            codec.queueInputBuffer(i, 0, maxOf(n, 0), maxOf(extractor.sampleTime, 0),
                                if (fed) MediaCodec.BUFFER_FLAG_END_OF_STREAM else 0)
                            if (!fed) extractor.advance()
                        }
                    }
                    val o = codec.dequeueOutputBuffer(info, WAIT_US)
                    if (o < 0) continue
                    if (info.size > 0) {
                        val out = codec.getOutputBuffer(o)!!
                        out.position(info.offset).limit(info.offset + info.size)
                        collected.add(out.order(ByteOrder.nativeOrder()), codec.getOutputFormat(o))
                    }
                    codec.releaseOutputBuffer(o, false)
                    if (info.flags and MediaCodec.BUFFER_FLAG_END_OF_STREAM != 0 || enough(collected.seconds)) return collected.sound()
                }
            } finally {
                codec.release()
            }
        }
    }

    /** Decoded sound as it comes, its channels made into one. */
    private class Collected {
        private var rate = 0
        private var samples = ShortArray(0)
        private var count = 0

        /** How much there is so far. */
        val seconds get() = if (rate == 0) 0 else count / rate

        fun add(buffer: ByteBuffer, format: MediaFormat) {
            rate = format.getInteger(MediaFormat.KEY_SAMPLE_RATE)
            val channels = format.getInteger(MediaFormat.KEY_CHANNEL_COUNT)
            val kind = format.getInteger(MediaFormat.KEY_PCM_ENCODING, AudioFormat.ENCODING_PCM_16BIT)
            // Copied out in one go: asking the buffer for each number is slow while the app has only just started.
            val sound = when (kind) {
                AudioFormat.ENCODING_PCM_16BIT -> buffer.asShortBuffer().let { b -> ShortArray(b.remaining()).also { b.get(it) } }
                AudioFormat.ENCODING_PCM_FLOAT -> {
                    val floats = buffer.asFloatBuffer().let { b -> FloatArray(b.remaining()).also { b.get(it) } }
                    ShortArray(floats.size) { (floats[it] * 32_767).toInt().coerceIn(-32_768, 32_767).toShort() }
                }
                else -> throw IOException("This device can't read that kind of sound ($kind)")
            }
            val frames = sound.size / channels
            if (count + frames > samples.size) samples = samples.copyOf(maxOf(count + frames, 2 * samples.size))
            if (channels == 1) {
                sound.copyInto(samples, count)
            } else {
                for (frame in 0 until frames) {
                    var sum = 0
                    for (channel in 0 until channels) sum += sound[frame * channels + channel]
                    samples[count + frame] = (sum / channels).toShort()
                }
            }
            count += frames
        }

        fun sound(): VoiceSound {
            if (rate == 0) throw IOException("The file has no sound in it")
            return VoiceSound(rate, samples.copyOf(count))
        }
    }
}

/**
 * Plays what she says, and keeps count of exactly what comes out of the speaker when, so it can be taken out of the
 * microphone again ([OwnVoice]). Android's MediaPlayer doesn't tell. From the first piece until a little after the last,
 * sound runs without a gap, silence between the pieces included, so the two never drift apart.
 */
class VoicePlayer(private val attributes: AudioAttributes) {
    private companion object {
        const val STEP_MS = 20
        const val AHEAD_MS = 160 // sound handed to Android before it's heard; also how long a change of volume takes
        const val LINGER_MS = 3_000 // how long it keeps running for a next piece
        const val FADE_MS = 60f // from full volume to nothing, or back
    }

    /** What's playing now, for [OwnVoice.remove]; null while nothing is. */
    @Volatile
    var playing: Playing? = null
        private set

    /** Of this device's volume; takes effect within a fifth of a second. */
    @Volatile
    var volume = 1f

    internal class Piece(val samples: ShortArray, val onStart: () -> Unit) {
        val done = CompletableDeferred<Unit>()
        var starts = -1L // the frame it starts at
        var ends = Long.MAX_VALUE
    }

    /**
     * Plays [sound] and returns once it's been heard; [onStart] runs as it starts to sound, on another thread. False
     * when it was stopped. Throws an IOException when Android can't play it.
     */
    suspend fun play(sound: VoiceSound, onStart: () -> Unit): Boolean {
        val piece = Piece(sound.samples, onStart)
        val on = playing?.takeIf { it.rate == sound.rate && it.add(piece) }
            ?: run {
                playing?.stop()
                Playing(sound.rate).also { it.add(piece); playing = it; it.start() }
            }
        try {
            piece.done.await()
        } finally {
            if (!piece.done.isCompleted) on.stop()
        }
        return !on.stopped
    }

    /** Stops at once. */
    fun stop() {
        playing?.stop()
    }

    /** One run of sound at one [rate], from the first piece until nothing more comes. */
    inner class Playing internal constructor(val rate: Int) {
        /** What came out of the speaker so far. */
        val played = Played()

        @Volatile
        internal var stopped = false
            private set
        private var over = false
        private val waiting = ArrayDeque<Piece>()
        private val track: AudioTrack = try {
            val least = AudioTrack.getMinBufferSize(rate, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT)
            AudioTrack.Builder()
                .setAudioAttributes(attributes)
                .setAudioFormat(AudioFormat.Builder().setSampleRate(rate).setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                    .setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build())
                .setTransferMode(AudioTrack.MODE_STREAM)
                .setBufferSizeInBytes(maxOf(least, rate * AHEAD_MS / 1000 * 2))
                .build()
        } catch (e: UnsupportedOperationException) {
            throw IOException("Android couldn't open the speaker", e)
        }
        private val stamp = AudioTimestamp()

        /** Which sample of [played] comes out of the speaker now, as well as Android can say; null before any does. */
        fun sounding(): Long? = synchronized(track) {
            if (over) return null
            val frame = if (track.getTimestamp(stamp) && stamp.framePosition > 0)
                stamp.framePosition + (System.nanoTime() - stamp.nanoTime) * rate / 1_000_000_000
            else position()
            if (frame <= 0) null else frame * 16_000 / rate
        }

        private fun position() = track.playbackHeadPosition.toLong() and 0xFFFFFFFFL

        /** False when it's too late for another piece here. */
        internal fun add(piece: Piece): Boolean = synchronized(waiting) {
            if (over || stopped) return false
            waiting.addLast(piece)
            true
        }

        internal fun start() = Thread({ run() }, "lena-voice").start()

        internal fun stop() {
            stopped = true
            synchronized(track) {
                if (!over) runCatching {
                    track.pause()
                    track.flush()
                }
            }
        }

        private fun run() {
            Process.setThreadPriority(Process.THREAD_PRIORITY_URGENT_AUDIO)
            val step = ShortArray(rate * STEP_MS / 1000)
            val heard = FloatArray(step.size)
            val to16k = To16k(rate)
            val sounding = ArrayDeque<Piece>() // handed to Android, not all heard yet
            var piece: Piece? = null
            var at = 0
            var written = 0L
            var quietSince = 0L
            var gain = volume
            var problem: Throwable? = null
            try {
                track.play()
                while (!stopped) {
                    for (i in step.indices) {
                        if (piece == null) {
                            piece = synchronized(waiting) { waiting.removeFirstOrNull() }?.also {
                                it.starts = written + i
                                sounding.addLast(it)
                                at = 0
                            }
                        }
                        val now = piece
                        if (gain != volume) gain += (volume - gain).coerceIn(-1000 / FADE_MS / rate, 1000 / FADE_MS / rate)
                        val sample = if (now != null && at < now.samples.size) now.samples[at++] * gain else 0f
                        if (now != null && at >= now.samples.size) {
                            now.ends = written + i + 1
                            piece = null
                        }
                        step[i] = sample.toInt().toShort()
                        heard[i] = sample
                    }
                    played.add(to16k.next(heard))
                    val n = track.write(step, 0, step.size)
                    if (stopped) break
                    if (n < 0) throw IOException("Android stopped playing her voice ($n)")
                    written += step.size
                    val reached = position()
                    for (p in sounding) if (p.starts in 0..reached) {
                        p.starts = -1
                        p.onStart()
                    }
                    while (sounding.isNotEmpty() && sounding.first().ends <= reached) sounding.removeFirst().done.complete(Unit)
                    if (piece != null || sounding.isNotEmpty()) quietSince = written
                    else if (written - quietSince > rate * LINGER_MS / 1000L) {
                        // Nothing more came: over, unless a piece did just now.
                        if (synchronized(waiting) { waiting.isEmpty().also { if (it) over = true } }) break
                    }
                }
            } catch (e: IOException) {
                problem = e
            } catch (e: IllegalStateException) {
                problem = IOException("Android couldn't play her voice", e)
            } finally {
                if (playing === this) playing = null
                synchronized(waiting) { over = true }
                synchronized(track) { track.release() }
                // Whoever still waits for a piece hears how it ended.
                for (p in sounding + waiting) problem?.let { p.done.completeExceptionally(it) } ?: p.done.complete(Unit)
            }
        }
    }
}
