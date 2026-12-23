package io.github.soullink9.lena

import android.content.Context
import android.media.MediaActionSound
import android.os.SystemClock
import android.view.SurfaceHolder
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Cameraswitch
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material.icons.outlined.Pause
import androidx.compose.material.icons.outlined.PlayArrow
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.withFrameMillis
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import java.io.IOException
import kotlin.math.ceil
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.delay
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.launch
import org.json.JSONException

/** What came of a look: the picture as a JPEG, or why there's none, in the integration's words for it (showing.py). */
class Seen private constructor(val picture: ByteArray?, val problem: String?) {
    companion object {
        fun picture(jpeg: ByteArray) = Seen(jpeg, null)
        /** Android doesn't let Lena use the camera. */
        fun notAllowed() = Seen(null, "not_allowed")
        /** You closed it before the picture was taken. */
        fun closed() = Seen(null, "closed")
        /** The camera didn't open or took no picture. */
        fun failed() = Seen(null, "failed")
    }
}

/**
 * Showing her something: you ask about a thing in your hands ("what's wrong with this plant?"), and she looks at it
 * through this device's camera.
 *
 * She decides that she needs to see it, so the question goes to her as always. While it's open, this keeps one
 * request open at the integration ([during]), which answers it when she wants to look; then the camera opens on the
 * whole screen ([Viewfinder]), counts down, takes one picture, and closes. With no question open there's nothing
 * waiting, so nothing in Home Assistant can open the camera by itself. The picture goes to your Home Assistant, which
 * passes it to your llama.cpp server; nothing keeps it, this app included.
 */
object Showing {
    private const val TAG = "Camera"

    /** How long to wait before asking again when Home Assistant dropped the open request. */
    private const val AGAIN_MS = 1_000L
    private const val PAUSE_MS = 250L

    /** What this device says about its camera (showing.py): "on", "off" (switched off in Settings), or "none". */
    fun camera(c: Context): String = when {
        ShowCamera.lenses(c).isEmpty() -> "none"
        Prefs.showThings(c) -> "on"
        else -> "off"
    }

    /**
     * Asks her something with [ask], and meanwhile, should she want to see what you're showing her, gets a picture
     * with [show] and sends it. The camera part ends with the question, however that ends, on [scope].
     */
    suspend fun <T> during(c: Context, scope: CoroutineScope, show: suspend () -> Seen, ask: suspend () -> T): T {
        if (camera(c) != "on" || Room.info(c).value == null) return ask()
        val waiting = scope.launch { follow(c, show) }
        try {
            return ask()
        } finally {
            waiting.cancel()
        }
    }

    /** Waits for her to want to see something, as often as she does, until it's cancelled. */
    private suspend fun follow(c: Context, show: suspend () -> Seen) {
        val ha = HomeAssistant.from(c) ?: return
        while (true) {
            val look = try {
                ha.waitToLook(Room.id(c), camera(c))
            } catch (e: IOException) {
                currentCoroutineContext().ensureActive() // the question is over: that's what ended the request
                // An integration older than this, or one that doesn't let this user in, never wants to look.
                if (e is HaAuthException || (e as? HaHttpException)?.code in 400..499) return
                delay(AGAIN_MS)
                continue
            } catch (e: JSONException) {
                return // something else answered in Home Assistant's place
            }
            if (look == null) {
                delay(PAUSE_MS) // not a tight loop, whatever the reason; the integration holds a look for longer
                continue
            }
            val shown = show()
            try {
                ha.showPicture(look, shown)
            } catch (e: IOException) {
                currentCoroutineContext().ensureActive()
                Logs.w(TAG, "Couldn't send her the picture", e)
            }
        }
    }
}

/** Seconds you get to hold something up before the picture is taken. */
private const val COUNT_SECONDS = 5

/** Her red for "the camera is on", the color cameras' own lights have. */
private val onAir = Color(0xFFFF3B30)
private val plate = Color(0xB3000000)

/**
 * The camera, on the whole screen, for as long as it's on: what it sees, a red light with "Camera on", and a countdown
 * to the one picture she gets. Tapping the countdown takes it now, the button beside it stops the countdown while you
 * get ready, and there's one to switch to the other camera. The close button, or back, closes it without a picture.
 * [onShown] is told what came of it; the camera is closed by then, or closes as this leaves the screen.
 */
@Composable
fun Viewfinder(onShown: (Seen) -> Unit) {
    val context = LocalContext.current
    val screen = LocalView.current
    val lenses = remember { ShowCamera.lenses(context) }
    var lens by remember { mutableStateOf(lenses.firstOrNull { it.front == Prefs.showFront(context) } ?: lenses.firstOrNull()) }
    var live by remember { mutableStateOf(false) } // there's a picture on the screen
    var holding by remember { mutableStateOf(false) } // the countdown is stopped
    var left by remember { mutableFloatStateOf(COUNT_SECONDS.toFloat()) }
    val now = remember { mutableStateOf<CompletableDeferred<Unit>?>(null) } // done by a tap: take it now
    val surface = remember { FittedSurface(context) }

    BackHandler { onShown(Seen.closed()) }

    // A typed question leaves the keyboard open, over half of the picture and the countdown.
    val focus = LocalFocusManager.current
    LaunchedEffect(Unit) { focus.clearFocus() }

    LaunchedEffect(lens) {
        val chosen = lens ?: return@LaunchedEffect onShown(Seen.failed())
        live = false
        left = COUNT_SECONDS.toFloat()
        val tapped = CompletableDeferred<Unit>().also { now.value = it }
        val shown = try {
            ShowCamera.use(context, chosen) { camera ->
                val rotation = screen.display?.rotation ?: 0
                camera.shape(rotation).let { surface.fit(it.width.toFloat(), it.height.toFloat()) }
                camera.open(surface.sized(camera.preview), rotation)
                live = true
                var before = SystemClock.uptimeMillis()
                while (left > 0f && !tapped.isCompleted) withFrameMillis {
                    val at = SystemClock.uptimeMillis()
                    if (!holding) left = (left - (at - before) / 1000f).coerceAtLeast(0f)
                    before = at
                }
                val picture = camera.take()
                // The click everyone knows, so you can lower your hands; not in a bedroom at night.
                if (!Loudness.roomWantsQuiet) MediaActionSound().play(MediaActionSound.SHUTTER_CLICK)
                Seen.picture(picture)
            }
        } catch (e: kotlinx.coroutines.TimeoutCancellationException) {
            Logs.w("Camera", "This device's camera didn't answer in time")
            Seen.failed()
        } catch (e: CancellationException) {
            throw e // closed, switched to the other camera, or the question is over
        } catch (e: Exception) {
            Logs.w("Camera", "This device's camera gave no picture to show her", e)
            Seen.failed()
        }
        onShown(shown)
    }

    // Takes every tap: what's underneath closes the sheet on one.
    Box(Modifier.fillMaxSize().background(Color.Black).pointerInput(Unit) { detectTapGestures { } }) {
        // Clipped: a SurfaceView clears what's drawn where it shows, and unclipped that's this whole box.
        AndroidView({ surface }, Modifier.align(Alignment.Center).clipToBounds())
        Box(Modifier.fillMaxSize().safeDrawingPadding().padding(16.dp)) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(10.dp),
                modifier = Modifier.align(Alignment.TopStart).clip(RoundedCornerShape(24.dp)).background(plate)
                    .padding(horizontal = 16.dp, vertical = 10.dp).semantics(mergeDescendants = true) { liveRegion = LiveRegionMode.Polite },
            ) {
                Box(Modifier.size(12.dp).background(onAir, CircleShape))
                Column {
                    Text("Camera on", style = MaterialTheme.typography.titleMedium, color = Color.White)
                    Text("One picture for Lena, and it isn't kept", style = MaterialTheme.typography.bodySmall, color = Color.White.copy(alpha = 0.8f))
                }
            }
            RoundButton(Icons.Outlined.Close, "Close the camera", Modifier.align(Alignment.TopEnd)) { onShown(Seen.closed()) }
            Column(
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(14.dp),
                modifier = Modifier.align(Alignment.BottomCenter).widthIn(max = 420.dp).fillMaxWidth(),
            ) {
                Text(
                    when {
                        !live -> "Opening the camera…"
                        left <= 0f -> "Hold still…"
                        holding -> "Tap the circle when you're ready"
                        lens?.front == true -> "Hold it up to the screen"
                        else -> "Point it at what she should see"
                    },
                    style = MaterialTheme.typography.titleMedium, color = Color.White, textAlign = TextAlign.Center,
                    modifier = Modifier.clip(RoundedCornerShape(16.dp)).background(plate).padding(horizontal = 16.dp, vertical = 8.dp),
                )
                Row(Modifier.fillMaxWidth(), Arrangement.SpaceEvenly, Alignment.CenterVertically) {
                    if (lenses.size > 1) RoundButton(Icons.Outlined.Cameraswitch, "Switch camera") {
                        lens = lenses.first { it.front != lens?.front }.also { Prefs.setShowFront(context, it.front) }
                    } else Box(Modifier.size(56.dp))
                    Countdown(left, holding) { now.value?.complete(Unit) }
                    RoundButton(
                        if (holding) Icons.Outlined.PlayArrow else Icons.Outlined.Pause,
                        if (holding) "Go on with the countdown" else "Stop the countdown",
                    ) { holding = !holding }
                }
            }
        }
    }
}

/** The countdown: a ring that empties around the seconds left. A tap takes the picture now. */
@Composable
private fun Countdown(left: Float, holding: Boolean, onNow: () -> Unit) {
    Box(
        contentAlignment = Alignment.Center,
        modifier = Modifier.size(84.dp).clip(CircleShape).background(plate)
            .clickable(onClickLabel = "Take the picture now", role = Role.Button, onClick = onNow),
    ) {
        Canvas(Modifier.size(72.dp)) {
            val stroke = Stroke(5.dp.toPx(), cap = StrokeCap.Round)
            val inset = stroke.width / 2
            val size = Size(size.width - stroke.width, size.height - stroke.width)
            drawArc(Color.White.copy(alpha = 0.25f), 0f, 360f, false, Offset(inset, inset), size, style = stroke)
            drawArc(Color.White, -90f, 360f * left / COUNT_SECONDS, false, Offset(inset, inset), size, style = stroke)
        }
        if (holding) Box(Modifier.size(44.dp).background(Color.White, CircleShape))
        else Text("${ceil(left).toInt()}", style = MaterialTheme.typography.headlineMedium, color = Color.White)
    }
}

@Composable
private fun RoundButton(icon: ImageVector, does: String, modifier: Modifier = Modifier, onClick: () -> Unit) {
    Box(
        contentAlignment = Alignment.Center,
        modifier = modifier.size(56.dp).clip(CircleShape).background(plate).clickable(role = Role.Button, onClick = onClick),
    ) { Icon(icon, does, tint = Color.White) }
}

/** This view's surface once it has [size], which is how the camera is told how large a live picture to give. */
private suspend fun FittedSurface.sized(size: PictureSize): android.view.Surface {
    val ready = CompletableDeferred<Unit>()
    val callback = object : SurfaceHolder.Callback {
        override fun surfaceCreated(holder: SurfaceHolder) {}
        override fun surfaceDestroyed(holder: SurfaceHolder) {}
        override fun surfaceChanged(holder: SurfaceHolder, format: Int, width: Int, height: Int) {
            if (width == size.width && height == size.height) ready.complete(Unit)
        }
    }
    holder.addCallback(callback)
    try {
        val now = holder.surfaceFrame
        if (holder.surface?.isValid == true && now.width() == size.width && now.height() == size.height) return holder.surface
        holder.setFixedSize(size.width, size.height)
        ready.await()
        return holder.surface
    } finally {
        holder.removeCallback(callback)
    }
}
