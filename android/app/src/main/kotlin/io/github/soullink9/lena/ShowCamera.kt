package io.github.soullink9.lena

import android.annotation.SuppressLint
import android.content.Context
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.ImageFormat
import android.graphics.Matrix
import android.hardware.camera2.CameraAccessException
import android.hardware.camera2.CameraCaptureSession
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraDevice
import android.hardware.camera2.CameraManager
import android.hardware.camera2.CaptureFailure
import android.hardware.camera2.CaptureRequest
import android.hardware.camera2.CaptureResult
import android.hardware.camera2.TotalCaptureResult
import android.hardware.camera2.params.OutputConfiguration
import android.hardware.camera2.params.SessionConfiguration
import android.media.ImageReader
import android.media.MediaCodec
import android.os.Handler
import android.os.HandlerThread
import android.view.OrientationEventListener
import android.view.Surface
import android.view.SurfaceHolder
import java.io.ByteArrayOutputStream
import java.io.IOException
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.android.asCoroutineDispatcher
import kotlinx.coroutines.delay
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeout
import kotlinx.coroutines.withTimeoutOrNull

/** One of this device's cameras: Android's name for it, and whether it faces the same way as the screen. */
data class Lens(val id: String, val front: Boolean)

/**
 * This device's own camera, for showing her something ([Viewfinder]): its live picture on a surface ([open]), one
 * picture of it ([take]), and closed; and for a call between rooms, for as long as your camera is on in it ([film]). Android's own camera calls (Camera2), so nothing is added to the app for it.
 *
 * Nothing is saved: the one picture is a JPEG in memory, turned upright and made smaller, without the place, time and
 * device a camera app writes into its files. Made for one look and closed right after ([close]), also when anything
 * goes wrong on the way; Android shows its own camera sign for as long as it's open.
 *
 * Android's camera calls wait for the camera, closing too, and a slow one would freeze the screen. So everything that
 * touches the camera runs on a thread of its own ([thread]), one call after the other.
 */
class ShowCamera private constructor(private val context: Context, private val lens: Lens) {
    companion object {
        /** How long the camera may take to open, to show its first picture and to take one. */
        private const val OPEN_MS = 8_000L
        private const val TAKE_MS = 8_000L

        /** How long a picture waits for the camera to finish focusing; a little blurred beats none. */
        private const val FOCUS_MS = 1_500L
        private const val QUALITY = 88

        /** While the camera is still looking for focus. */
        private val FOCUSING = setOf(CaptureResult.CONTROL_AF_STATE_PASSIVE_SCAN, CaptureResult.CONTROL_AF_STATE_ACTIVE_SCAN)

        /** One camera at a time: the next one opens once the last has closed, as many devices can't have two on. */
        private val oneAtATime = Mutex()

        /** Uses the camera behind [lens] for [block], and closes it when that ends, however it ends. */
        suspend fun <T> use(c: Context, lens: Lens, block: suspend (ShowCamera) -> T): T = oneAtATime.withLock {
            val camera = withContext(Dispatchers.IO) { ShowCamera(c, lens) }
            try {
                block(camera)
            } finally {
                withContext(NonCancellable) { camera.close() }
            }
        }

        /**
         * This device's cameras: the first one that faces the screen's way and the first that doesn't (a phone's
         * others are for zooming). Empty on a TV, and without any.
         */
        fun lenses(c: Context): List<Lens> {
            if (Tv.isTv(c) || !c.packageManager.hasSystemFeature(PackageManager.FEATURE_CAMERA_ANY)) return emptyList()
            return try {
                val manager = c.getSystemService(CameraManager::class.java)
                manager.cameraIdList.map { id ->
                    Lens(id, manager.getCameraCharacteristics(id).get(CameraCharacteristics.LENS_FACING) == CameraCharacteristics.LENS_FACING_FRONT)
                }.distinctBy { it.front }
            } catch (e: CameraAccessException) {
                emptyList() // the camera service isn't answering: as good as none
            } catch (e: IllegalArgumentException) {
                emptyList() // one was unplugged while they were listed
            }
        }
    }

    private val manager = context.getSystemService(CameraManager::class.java)
    private val about = manager.getCameraCharacteristics(lens.id)
    private val sizes = about.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP) ?: throw IOException("The camera doesn't say what it can do")

    /** The size of the picture it takes, and of the live picture to give the surface before [open]. */
    private val taken = ShowPicture.taken(sizes.getOutputSizes(ImageFormat.JPEG).orEmpty().map { PictureSize(it.width, it.height) })
        ?: throw IOException("The camera takes no pictures")
    val preview: PictureSize = ShowPicture.shown(sizes.getOutputSizes(SurfaceHolder::class.java).orEmpty().map { PictureSize(it.width, it.height) }, taken)
        ?: throw IOException("The camera shows no live picture")

    /** The size of the pictures of a call ([film]), or null when it has none a call can use. */
    val filmed: PictureSize? = ShowPicture.filmed(sizes.getOutputSizes(MediaCodec::class.java).orEmpty().map { PictureSize(it.width, it.height) })

    private val sensor = about.get(CameraCharacteristics.SENSOR_ORIENTATION) ?: 0

    private val thread = HandlerThread("Lena camera").apply { start() }
    private val handler = Handler(thread.looper)
    private val onThread = handler.asCoroutineDispatcher()
    private val reader = ImageReader.newInstance(taken.width, taken.height, ImageFormat.JPEG, 1)
    private var device: CameraDevice? = null
    private var session: CameraCaptureSession? = null

    /** Android is still opening the camera, so its answer is still to come. Like the camera, only for [thread]. */
    private var opening = false
    private var closed = false
    @Volatile private var focus: Int? = null

    /** How far the device is turned clockwise: as the screen has it, until its own sensor says. */
    @Volatile private var turned = 0
    private val turning = object : OrientationEventListener(context) {
        override fun onOrientationChanged(orientation: Int) {
            turned = ShowPicture.quarter(orientation, turned)
        }
    }

    /**
     * The live picture's shape on the screen (width, height) when the screen is turned by [rotation] (Surface.ROTATION_*):
     * the camera's own ([size], as given to the surface), on its side when the camera sits a quarter turn from the screen.
     */
    fun shape(rotation: Int, size: PictureSize = preview): PictureSize {
        val upright = ShowPicture.turn(sensor, clockwise(rotation), lens.front)
        return if (upright % 180 == 0) size else PictureSize(size.height, size.width)
    }

    /** Android's screen rotation is how far the screen's picture is turned back; the device itself went the other way. */
    private fun clockwise(rotation: Int): Int = (360 - rotation * 90) % 360

    /**
     * Opens the camera and shows its live picture on [surface] (sized as [preview]); returns once the first one is
     * there. [rotation] is the screen's (Surface.ROTATION_*). The camera permission is asked for before ([AskActivity]).
     */
    suspend fun open(surface: Surface, rotation: Int) = withTimeout(OPEN_MS) {
        withContext(onThread) { start(listOf(surface), listOf(surface, reader.surface), rotation) }
    }

    /**
     * Opens the camera for a call ([CallActivity]): its picture goes to [sent] (sized as [filmed]) and shows on [shown]
     * (that size too), until it's closed. [rotation] as in [open]. Returns how many degrees clockwise the pictures
     * sent have to be turned to be upright.
     */
    suspend fun film(sent: Surface, shown: Surface, rotation: Int): Int {
        withTimeout(OPEN_MS) { withContext(onThread) { listOf(sent, shown).let { start(it, it, rotation) } } }
        return ShowPicture.turn(sensor, clockwise(rotation), lens.front)
    }

    /** Opens the camera with [outputs], and shows its live picture on the ones that are [live]. */
    @SuppressLint("MissingPermission")
    private suspend fun start(live: List<Surface>, outputs: List<Surface>, rotation: Int) {
        turned = clockwise(rotation)
        if (turning.canDetectOrientation()) turning.enable()
        val camera = suspendCancellableCoroutine<CameraDevice> { answer ->
            val answers = object : CameraDevice.StateCallback() {
                override fun onOpened(camera: CameraDevice) {
                    opening = false
                    if (!closed) device = camera
                    if (answer.isActive) answer.resume(camera)
                    // Closed while it was still opening: let go of it now, or it would stay on.
                    if (closed) {
                        camera.close()
                        thread.quitSafely()
                    }
                }

                override fun onDisconnected(camera: CameraDevice) = failed(camera, "Another app took the camera")
                override fun onError(camera: CameraDevice, error: Int) = failed(camera, "The camera stopped with error $error")

                private fun failed(camera: CameraDevice, why: String) {
                    opening = false
                    camera.close()
                    if (answer.isActive) answer.resumeWithException(IOException(why))
                    if (closed) thread.quitSafely()
                }
            }
            manager.openCamera(lens.id, answers, handler)
            opening = true // not when that threw: then there's no answer to come
        }
        val running = suspendCancellableCoroutine<CameraCaptureSession> { answer ->
            camera.createCaptureSession(SessionConfiguration(
                SessionConfiguration.SESSION_REGULAR,
                outputs.map { OutputConfiguration(it) },
                { handler.post(it) },
                object : CameraCaptureSession.StateCallback() {
                    override fun onConfigured(session: CameraCaptureSession) {
                        if (answer.isActive) answer.resume(session)
                    }

                    override fun onConfigureFailed(session: CameraCaptureSession) {
                        if (answer.isActive) answer.resumeWithException(IOException("The camera couldn't show its picture"))
                    }
                },
            ))
        }
        session = running
        val first = CompletableDeferred<Unit>()
        val pictures = request(camera, CameraDevice.TEMPLATE_PREVIEW).apply { live.forEach(::addTarget) }.build()
        running.setRepeatingRequest(pictures, object : CameraCaptureSession.CaptureCallback() {
            override fun onCaptureCompleted(session: CameraCaptureSession, request: CaptureRequest, result: TotalCaptureResult) {
                focus = result.get(CaptureResult.CONTROL_AF_STATE)
                first.complete(Unit)
            }
        }, handler)
        first.await()
    }

    /** A request for a picture: exposure and white balance by themselves, focus following what's held up, no flash. */
    private fun request(camera: CameraDevice, kind: Int): CaptureRequest.Builder = camera.createCaptureRequest(kind).apply {
        set(CaptureRequest.CONTROL_MODE, CaptureRequest.CONTROL_MODE_AUTO)
        val focuses = about.get(CameraCharacteristics.CONTROL_AF_AVAILABLE_MODES) ?: intArrayOf()
        if (CaptureRequest.CONTROL_AF_MODE_CONTINUOUS_PICTURE in focuses) {
            set(CaptureRequest.CONTROL_AF_MODE, CaptureRequest.CONTROL_AF_MODE_CONTINUOUS_PICTURE)
        }
        set(CaptureRequest.JPEG_ORIENTATION, 0) // turned here instead ([ShowPicture.turn])
        set(CaptureRequest.JPEG_QUALITY, 95.toByte())
    }

    /** Takes one picture, upright and no longer than [ShowPicture.LONG_SIDE], as a JPEG. After [open]. */
    suspend fun take(): ByteArray {
        val turn: Int
        val raw = withContext(onThread) {
            withTimeoutOrNull(FOCUS_MS) { while (focus in FOCUSING) delay(50) }
            turn = ShowPicture.turn(sensor, turned, lens.front)
            withTimeout(TAKE_MS) { capture() }
        }
        return withContext(Dispatchers.Default) { upright(raw, turn) }
    }

    /** One picture as the camera gives it: a JPEG, lying the way the camera sits. */
    private suspend fun capture(): ByteArray {
        val camera = device ?: throw IOException("The camera isn't open")
        val running = session ?: throw IOException("The camera isn't open")
        return suspendCancellableCoroutine { answer ->
            reader.setOnImageAvailableListener({ r ->
                val bytes = if (closed) null else r.acquireLatestImage()?.use { image ->
                    val buffer = image.planes[0].buffer
                    ByteArray(buffer.remaining()).also { buffer.get(it) }
                }
                if (bytes != null && answer.isActive) answer.resume(bytes)
            }, handler)
            val still = request(camera, CameraDevice.TEMPLATE_STILL_CAPTURE).apply { addTarget(reader.surface) }.build()
            running.capture(still, object : CameraCaptureSession.CaptureCallback() {
                override fun onCaptureFailed(session: CameraCaptureSession, request: CaptureRequest, failure: CaptureFailure) {
                    if (answer.isActive) answer.resumeWithException(IOException("The camera took no picture"))
                }
            }, handler)
        }
    }

    /** The camera's JPEG turned by [turn] degrees and made smaller, as a new JPEG with nothing but the picture in it. */
    private fun upright(raw: ByteArray, turn: Int): ByteArray {
        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeByteArray(raw, 0, raw.size, bounds)
        val options = BitmapFactory.Options()
        // A camera with only very large pictures: decoded at half the size, or a quarter, while that's still enough.
        while (maxOf(bounds.outWidth, bounds.outHeight) / (options.inSampleSize.coerceAtLeast(1) * 2) >= ShowPicture.LONG_SIDE) {
            options.inSampleSize = options.inSampleSize.coerceAtLeast(1) * 2
        }
        val whole = BitmapFactory.decodeByteArray(raw, 0, raw.size, options) ?: throw IOException("The camera's picture couldn't be read")
        val scale = ShowPicture.scale(PictureSize(whole.width, whole.height))
        val matrix = Matrix().apply { postScale(scale, scale); postRotate(turn.toFloat()) }
        val picture = Bitmap.createBitmap(whole, 0, 0, whole.width, whole.height, matrix, true)
        val out = ByteArrayOutputStream()
        picture.compress(Bitmap.CompressFormat.JPEG, QUALITY, out)
        if (picture !== whole) picture.recycle()
        whole.recycle()
        return out.toByteArray()
    }

    /** Lets go of the camera, and returns once it has; Android's camera sign goes out. */
    private suspend fun close() {
        turning.disable()
        withContext(onThread) {
            closed = true
            // The session goes with the device; closing it by itself first can throw when the camera was taken away.
            runCatching { device?.close() }
            device = null
            session = null
            reader.close()
        }
        // Still opening: the thread waits for Android's answer, to close the camera then ([start]).
        handler.post { if (!opening) thread.quitSafely() }
    }
}
