package io.github.soullink9.lena

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Bitmap
import android.graphics.Color
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.view.PixelCopy
import android.view.SurfaceView
import androidx.annotation.OptIn
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.MimeTypes
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.common.Tracks
import androidx.media3.common.VideoSize
import androidx.media3.common.util.UnstableApi
import androidx.media3.datasource.DefaultHttpDataSource
import androidx.media3.datasource.HttpDataSource
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.hls.HlsMediaSource
import kotlin.coroutines.resume
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.suspendCancellableCoroutine

/**
 * Plays Home Assistant's HLS stream of a camera with Android's own video decoding, straight onto a surface of
 * its own ([view]), for [CameraLive]. The player is Media3's ExoPlayer, the one Home Assistant's own app uses.
 * It used to play in a web view, whose video stayed black on a TV while the page said it was playing.
 *
 * A picture counts as drawn only when the surface was looked at and isn't black ([look]), so Live is never
 * shown over a black screen without the app knowing.
 */
@OptIn(UnstableApi::class)
class CameraVideo(private val context: Context, private val scope: CoroutineScope) {
    companion object {
        /** How often, and how many times, a surface that's still black is looked at before it's given up on. */
        private const val LOOK_MS = 500L
        private const val LOOKS = 6

        /** The size of the copy that's looked at: enough to find any picture, and quick. */
        private const val LOOK_WIDTH = 64
        private const val LOOK_HEIGHT = 36

        /** Red, green and blue at or under this (of 255) are black: decoders turn a video's black into 1 or 2. */
        private const val BLACK = 8
    }

    val view = FittedSurface(context)
    private var player: ExoPlayer? = null
    private var looking: Job? = null

    /** Turns the camera's sound on or off, also while it plays. */
    fun sound(on: Boolean) {
        val exo = player ?: return
        exo.trackSelectionParameters = exo.trackSelectionParameters.buildUpon().setTrackTypeDisabled(C.TRACK_TYPE_AUDIO, !on).build()
    }

    /**
     * Plays the stream at [address] (on Home Assistant itself; it carries its own short-lived token, so Lena's
     * isn't sent), with [sound] or without. [onDrawn] once a picture is on the surface; [onBlack] when the video
     * plays but the surface stays black; [onFailed] with the reason when it can't play, also later on.
     * [startMs]: how long Home Assistant may take over an answer (it holds the first until its stream runs).
     */
    fun play(address: String, sound: Boolean, startMs: Int, onDrawn: () -> Unit, onBlack: () -> Unit, onFailed: (String) -> Unit) {
        stop()
        val http = DefaultHttpDataSource.Factory().setConnectTimeoutMs(8_000).setReadTimeoutMs(startMs)
        // No telemetry: without this, the player reports each playback to Android's media metrics.
        val exo = ExoPlayer.Builder(context).setUsePlatformDiagnostics(false).build()
        player = exo
        sound(sound)
        exo.addListener(object : Player.Listener {
            override fun onVideoSizeChanged(size: VideoSize) = view.fit(size.width * size.pixelWidthHeightRatio, size.height.toFloat())

            override fun onRenderedFirstFrame() {
                if (looking == null) looking = scope.launch { if (look()) onDrawn() else onBlack() }
            }

            override fun onTracksChanged(tracks: Tracks) {
                if (tracks.isEmpty || tracks.isTypeSelected(C.TRACK_TYPE_VIDEO)) return
                val codec = tracks.groups.firstOrNull { it.type == C.TRACK_TYPE_VIDEO }?.getTrackFormat(0)?.codecs
                onFailed(if (codec == null) "the stream has no video" else "this device can't play the camera's video ($codec)")
            }

            override fun onPlayerError(error: PlaybackException) {
                // Fell further behind than Home Assistant keeps (the device was busy): carry on from the newest.
                if (error.errorCode == PlaybackException.ERROR_CODE_BEHIND_LIVE_WINDOW) {
                    exo.seekToDefaultPosition()
                    exo.prepare()
                } else {
                    onFailed(reason(error))
                }
            }
        })
        exo.setVideoSurfaceView(view)
        exo.setMediaSource(HlsMediaSource.Factory(http)
            .createMediaSource(MediaItem.Builder().setUri(Uri.parse(address)).setMimeType(MimeTypes.APPLICATION_M3U8).build()))
        exo.playWhenReady = true
        exo.prepare()
    }

    /** Why it can't play, in words: what the network or Home Assistant said, or else the player's own name for it. */
    private fun reason(error: PlaybackException): String {
        val cause = error.cause
        return when {
            cause is HttpDataSource.InvalidResponseCodeException -> Logs.http(cause.responseCode)
            cause is HttpDataSource.HttpDataSourceException -> Logs.reason(cause.cause ?: cause)
            else -> error.errorCodeName
        }
    }

    fun stop() {
        looking?.cancel()
        looking = null
        player?.release()
        player = null
    }

    /** Whether a picture is on the surface: looks a few times, as the first can be the one before the video's. */
    private suspend fun look(): Boolean {
        repeat(LOOKS) {
            if (!black()) return true
            delay(LOOK_MS)
        }
        return false
    }

    /**
     * Whether everything on the surface is black. A camera's picture hardly ever is, even at night: something in
     * it is lighter, and most have the time on it. A device that can't copy its surface is taken at the player's word.
     */
    private suspend fun black(): Boolean {
        val copy = Bitmap.createBitmap(LOOK_WIDTH, LOOK_HEIGHT, Bitmap.Config.ARGB_8888)
        val copied = suspendCancellableCoroutine { answer ->
            try {
                PixelCopy.request(view, copy, { answer.resume(it == PixelCopy.SUCCESS) }, Handler(Looper.getMainLooper()))
            } catch (e: IllegalArgumentException) {
                answer.resume(false) // the surface is gone
            }
        }
        if (!copied) return false
        val pixels = IntArray(LOOK_WIDTH * LOOK_HEIGHT)
        copy.getPixels(pixels, 0, LOOK_WIDTH, 0, 0, LOOK_WIDTH, LOOK_HEIGHT)
        return pixels.all { Color.red(it) <= BLACK && Color.green(it) <= BLACK && Color.blue(it) <= BLACK }
    }
}

/** A surface that keeps the video's shape inside the space it's given, instead of stretching it. */
@SuppressLint("ViewConstructor") // made in code only
class FittedSurface(context: Context) : SurfaceView(context) {
    private var ratio = 0f

    fun fit(width: Float, height: Float) {
        val now = if (width > 0 && height > 0) width / height else return
        if (now == ratio) return
        ratio = now
        requestLayout()
    }

    override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
        val width = MeasureSpec.getSize(widthMeasureSpec)
        val height = MeasureSpec.getSize(heightMeasureSpec)
        when {
            ratio == 0f || width == 0 || height == 0 -> setMeasuredDimension(width, height)
            width > height * ratio -> setMeasuredDimension((height * ratio).toInt(), height)
            else -> setMeasuredDimension(width, (width / ratio).toInt())
        }
    }
}
