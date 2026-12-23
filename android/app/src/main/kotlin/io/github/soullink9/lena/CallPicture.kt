package io.github.soullink9.lena

import android.content.Context
import android.media.MediaCodec
import android.media.MediaCodecInfo
import android.media.MediaFormat
import android.os.Bundle
import android.os.SystemClock
import android.view.Surface
import android.view.SurfaceHolder
import java.io.IOException
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit

/**
 * The picture from this device's camera, made small enough to send in a call: H.264, which every Android device makes
 * and shows with its own hardware. The camera draws on [surface] ([ShowCamera.film]); each picture goes to [onPicture],
 * with whether it's a whole one, which can be shown without the ones before it.
 */
class PictureSender(size: PictureSize, private val onPicture: (ByteArray, Boolean) -> Unit) {
    private companion object {
        const val BITS = 1_000_000 // a second: a tenth of what weak Wi-Fi carries
        const val RATE = 20
        const val WHOLE_EVERY_S = 10 // besides when the other side asks for one
        const val WAIT_US = 100_000L
    }

    private val codec = MediaCodec.createEncoderByType(MediaFormat.MIMETYPE_VIDEO_AVC)

    /** Where the camera draws. */
    val surface: Surface

    @Volatile private var running = true
    private val thread: Thread

    init {
        try {
            codec.configure(MediaFormat.createVideoFormat(MediaFormat.MIMETYPE_VIDEO_AVC, size.width, size.height).apply {
                setInteger(MediaFormat.KEY_COLOR_FORMAT, MediaCodecInfo.CodecCapabilities.COLOR_FormatSurface)
                setInteger(MediaFormat.KEY_BIT_RATE, BITS)
                setInteger(MediaFormat.KEY_FRAME_RATE, RATE)
                setFloat(MediaFormat.KEY_MAX_FPS_TO_ENCODER, RATE.toFloat())
                setInteger(MediaFormat.KEY_I_FRAME_INTERVAL, WHOLE_EVERY_S)
                setInteger(MediaFormat.KEY_PRIORITY, 0) // now, not when there's time
            }, null, null, MediaCodec.CONFIGURE_FLAG_ENCODE)
            surface = codec.createInputSurface()
            codec.start()
        } catch (e: Exception) { // IllegalStateException and its CodecException, IllegalArgumentException
            codec.release()
            throw IOException("This device couldn't make a video", e)
        }
        thread = Thread({ run() }, "Lena call camera").apply { start() }
    }

    /** The next picture will be a whole one. */
    fun whole() {
        if (running) runCatching { codec.setParameters(Bundle().apply { putInt(MediaCodec.PARAMETER_KEY_REQUEST_SYNC_FRAME, 0) }) }
    }

    private fun run() {
        val info = MediaCodec.BufferInfo()
        var how = ByteArray(0) // how to read the pictures, sent along with each whole one
        try {
            while (running) {
                val i = codec.dequeueOutputBuffer(info, WAIT_US)
                if (i < 0) continue
                val bytes = ByteArray(info.size)
                codec.getOutputBuffer(i)!!.apply { position(info.offset) }.get(bytes)
                codec.releaseOutputBuffer(i, false)
                when {
                    info.flags and MediaCodec.BUFFER_FLAG_CODEC_CONFIG != 0 -> how = bytes
                    info.flags and MediaCodec.BUFFER_FLAG_KEY_FRAME != 0 -> onPicture(how + bytes, true)
                    bytes.isNotEmpty() -> onPicture(bytes, false)
                }
            }
        } catch (e: IllegalStateException) {
            if (running) Logs.w("Call", "This device stopped making the video of a call", e)
        } finally {
            codec.release()
            surface.release()
        }
    }

    /** Ends it; the camera has to be closed first. */
    fun stop() {
        running = false
        thread.join(1_000)
    }
}

/**
 * Shows the other side's camera on [surface]: pictures of [size] that have to be turned [turn] degrees clockwise to be
 * upright. [needsWhole] asks the other side for a whole picture when one can't be shown for want of the ones before;
 * [onShown] is told with true once the first one is on the surface, or with false when this device can't show them.
 */
private class PictureShower(
    private val surface: Surface, private val size: PictureSize, private val turn: Int,
    private val needsWhole: () -> Unit, private val onShown: (Boolean) -> Unit,
) {
    private companion object {
        const val WAIT_US = 10_000L
        const val MOST = 30 // pictures waiting, before it starts again from a whole one
        const val AGAIN_MS = 1_000L
    }

    private val coming = LinkedBlockingQueue<Pair<ByteArray, Boolean>>()
    @Volatile private var running = true
    private val thread = Thread({ run() }, "Lena call picture").apply { start() }

    /** A picture from the other side. */
    fun add(h264: ByteArray, whole: Boolean) {
        coming.add(h264 to whole)
    }

    /** Ends it, before the surface goes. */
    fun stop() {
        running = false
        thread.join(1_000)
    }

    /**
     * Shows what comes. Android may take a decoder away in the middle, for another app: then it's made anew, going on from
     * the next whole picture. One that won't even start is given up on.
     */
    private fun run() {
        while (running) {
            val codec = try {
                decoder()
            } catch (e: Exception) { // IOException, IllegalStateException and its CodecException, IllegalArgumentException
                if (running) {
                    Logs.e("Call", "This device can't show the video of a call", e)
                    onShown(false)
                }
                return
            }
            try {
                show(codec)
            } catch (e: IllegalStateException) {
                if (running) Logs.w("Call", "Showing the video of a call stopped; starting it again", e)
            } finally {
                codec.release()
            }
            val since = SystemClock.elapsedRealtime()
            while (running && SystemClock.elapsedRealtime() - since < AGAIN_MS) Thread.sleep(50) // [stop] waits for this
        }
    }

    /** Android's decoder for these pictures, started. */
    private fun decoder(): MediaCodec {
        val codec = MediaCodec.createDecoderByType(MediaFormat.MIMETYPE_VIDEO_AVC)
        try {
            val prompt = codec.codecInfo.getCapabilitiesForType(MediaFormat.MIMETYPE_VIDEO_AVC)
                .isFeatureSupported(MediaCodecInfo.CodecCapabilities.FEATURE_LowLatency)
            codec.configure(MediaFormat.createVideoFormat(MediaFormat.MIMETYPE_VIDEO_AVC, size.width, size.height).apply {
                setInteger(MediaFormat.KEY_ROTATION, turn)
                if (prompt) setInteger(MediaFormat.KEY_LOW_LATENCY, 1) // one that can't refuses to start over it on Android 11
                setInteger(MediaFormat.KEY_PRIORITY, 0)
                setInteger(MediaFormat.KEY_MAX_INPUT_SIZE, size.width * size.height)
            }, surface, null, 0)
            codec.start()
            return codec
        } catch (e: Exception) {
            codec.release()
            throw e
        }
    }

    private fun show(codec: MediaCodec) {
        val info = MediaCodec.BufferInfo()
        var following = false // a whole picture came, and everything since
        var shown = false
        var asked = -AGAIN_MS
        var at = 0L
        while (running) {
            if (coming.size > MOST) {
                coming.clear()
                following = false
            }
            val next = coming.poll(10, TimeUnit.MILLISECONDS)
            if (next != null) {
                val (picture, whole) = next
                if (whole) following = true
                if (following) {
                    var i = codec.dequeueInputBuffer(WAIT_US)
                    while (i < 0 && running) {
                        shown = draw(codec, info, shown)
                        i = codec.dequeueInputBuffer(WAIT_US)
                    }
                    if (i < 0) return
                    val room = codec.getInputBuffer(i)!!
                    val fits = picture.size <= room.remaining()
                    if (fits) room.put(picture) else following = false // no picture this size is that large
                    codec.queueInputBuffer(i, 0, if (fits) picture.size else 0, at, 0)
                    at += 50_000 // only their order counts: each is shown as soon as it's ready
                }
            }
            if (!following && SystemClock.elapsedRealtime() - asked > AGAIN_MS) {
                asked = SystemClock.elapsedRealtime()
                needsWhole()
            }
            shown = draw(codec, info, shown)
        }
    }

    /** Puts what's ready on the surface; returns whether anything has been by now. */
    private fun draw(codec: MediaCodec, info: MediaCodec.BufferInfo, before: Boolean): Boolean {
        var shown = before
        while (true) {
            val i = codec.dequeueOutputBuffer(info, 0)
            if (i == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED) continue
            if (i < 0) return shown
            codec.releaseOutputBuffer(i, true)
            if (!shown) onShown(true)
            shown = true
        }
    }
}

/** The other side's camera, as it describes its pictures: their size, and how far they have to be turned to be upright. */
data class TheirCamera(val size: PictureSize, val turn: Int)

/**
 * The other side's picture on the screen ([view]), for as long as their camera is on ([camera]) and there's a surface to
 * show it on. On the main thread, except [add]. [needsWhole] and [onShown] as for [PictureShower], from its thread.
 */
class TheirPicture(context: Context, private val needsWhole: () -> Unit, private val onShown: (Boolean) -> Unit) {
    @Volatile private var shower: PictureShower? = null
    private var there = false // the surface

    val view = FittedSurface(context).also {
        it.holder.addCallback(object : SurfaceHolder.Callback {
            override fun surfaceCreated(holder: SurfaceHolder) {
                there = true
                restart()
            }
            override fun surfaceChanged(holder: SurfaceHolder, format: Int, width: Int, height: Int) {}
            override fun surfaceDestroyed(holder: SurfaceHolder) {
                there = false
                restart()
            }
        })
    }

    /** What's coming, or null while their camera is off. */
    var camera: TheirCamera? = null
        set(value) {
            if (value == field) return
            field = value
            restart()
        }

    private fun restart() {
        shower?.stop()
        shower = null
        val now = camera ?: return
        val upright = now.turn % 180 == 0
        view.fit((if (upright) now.size.width else now.size.height).toFloat(), (if (upright) now.size.height else now.size.width).toFloat())
        if (there) shower = PictureShower(view.holder.surface, now.size, now.turn, needsWhole, onShown)
    }

    /** A picture that came. */
    fun add(h264: ByteArray, whole: Boolean) {
        shower?.add(h264, whole)
    }
}
