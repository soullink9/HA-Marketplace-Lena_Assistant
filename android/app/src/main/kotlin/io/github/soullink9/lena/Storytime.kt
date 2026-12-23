package io.github.soullink9.lena

import android.content.Context
import android.view.WindowInsets
import android.view.WindowInsetsController
import androidx.activity.compose.BackHandler
import androidx.activity.compose.LocalActivity
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Pause
import androidx.compose.material.icons.outlined.PlayArrow
import androidx.compose.material.icons.outlined.Stop
import androidx.compose.material.icons.rounded.Mic
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.SideEffect
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.util.lerp
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.launch

/**
 * Stories on this display: she says she'll tell one, the Lena integration asks this display to ([DisplaySync]), and
 * the sheet tells it ([AskActivity] with a [Teller]), dark and quiet, until it's over.
 */
object Storytime {
    /** A story to tell, by its id, after the paragraphs of it that were [told] before the app was closed. */
    data class Next(val id: String, val told: Int, val bedtime: Boolean)

    /** The story to tell next, until the sheet starts on it. */
    val waiting = MutableStateFlow<Next?>(null)

    /** The id of the one the sheet is telling. */
    @Volatile
    var telling: String? = null

    /** How many sheets are on screen (one, or two for a moment when a new one opens). */
    @Volatile
    var sheets = 0

    /** Whether this device can tell one: it speaks, and it isn't a watch or a phone in the car. */
    fun can(c: Context): Boolean = Prefs.speaking(c) != Speaking.OFF && !Watch.isWatch(c) && !Car.talking

    /** She's been asked to tell the story [next] here: the sheet on screen does, or one opens for it. */
    fun begin(c: Context, next: Next, from: AskActivity.From?) {
        if (next.id.isBlank() || next.id == telling) return
        if (sheets <= 0 && !AppVisible.now) {
            Logs.i("Ask", "Asked for a story, but Lena isn't on screen any more")
            return
        }
        waiting.value = next
        if (sheets <= 0) c.startActivity(AskActivity.story(c, from))
    }

    /** Tells the integration that a story was paused ([over] is null) or ended here, also while the sheet closes. */
    fun ended(c: Context, teller: Teller, over: String?) {
        val ha = HomeAssistant.from(c) ?: return
        val display = Room.id(c)
        CoroutineScope(Dispatchers.IO).launch { runCatching { ha.storyEnded(display, teller.id, teller.said, over) } }
    }
}

/** The screen's own light at the start and the end of a bedtime story, of the most it can be. */
private const val BRIGHT_AT_FIRST = 0.18f
private const val BRIGHT_AT_LAST = 0.01f

/**
 * What the screen shows while she tells a story: next to nothing, on black. [far]: how far into a bedtime story she is
 * (0 to 1), and the screen gets darker with it; null for one that isn't. [doing]: what's going on when she isn't telling.
 * [over]: a bedtime story has ended, and it's only black; a touch is [onStop].
 */
@Composable
fun StoryScreen(
    over: Boolean, title: String, doing: String, far: Float?, paused: Boolean, onPause: () -> Unit, onTalk: () -> Unit, onStop: () -> Unit,
) {
    val window = LocalActivity.current?.window
    SideEffect {
        val light = if (far == null) -1f else lerp(BRIGHT_AT_FIRST, BRIGHT_AT_LAST, far.coerceIn(0f, 1f))
        window?.attributes = window.attributes?.also { it.screenBrightness = light }
        // Set again each time: Android 11 forgets it with new attributes, and then any touch brings the bars back.
        window?.insetsController?.systemBarsBehavior = WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
    }
    DisposableEffect(Unit) {
        val bars = window?.insetsController
        bars?.hide(WindowInsets.Type.systemBars()) // they're bright, and there's nothing on them to need now
        onDispose {
            bars?.show(WindowInsets.Type.systemBars())
            window?.attributes = window.attributes?.also { it.screenBrightness = -1f }
        }
    }
    BackHandler(onBack = onStop)
    // The warm, dim color of her clock at night, fading with a bedtime story; plain white on black in the day.
    val ink = if (far == null) Color.White.copy(alpha = 0.85f) else Color(0xFF9E5A4A).copy(alpha = lerp(1f, 0.55f, far.coerceIn(0f, 1f)))
    Box(
        Modifier.fillMaxSize().background(Color.Black).pointerInput(over) { detectTapGestures { if (over) onStop() } }
            .safeDrawingPadding().padding(24.dp),
    ) {
        if (over) return@Box
        Column(
            Modifier.align(Alignment.Center).widthIn(max = 560.dp),
            horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            if (title.isNotBlank()) Text(title, color = ink, style = MaterialTheme.typography.headlineMedium, textAlign = TextAlign.Center)
            Text(
                doing, color = ink.copy(alpha = ink.alpha * 0.7f), style = MaterialTheme.typography.titleMedium, textAlign = TextAlign.Center,
                modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite },
            )
        }
        Row(Modifier.align(Alignment.BottomCenter), horizontalArrangement = Arrangement.spacedBy(28.dp)) {
            StoryButton(if (paused) Icons.Outlined.PlayArrow else Icons.Outlined.Pause, if (paused) "Go on" else "Pause", ink, onPause)
            StoryButton(Icons.Rounded.Mic, "Talk", ink, onTalk)
            StoryButton(Icons.Outlined.Stop, "Stop", ink, onStop)
        }
    }
}

@Composable
private fun StoryButton(icon: ImageVector, does: String, ink: Color, onClick: () -> Unit) {
    Column(
        horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(4.dp),
        modifier = Modifier.clip(CircleShape).clickable(role = Role.Button, onClick = onClick).padding(horizontal = 18.dp, vertical = 10.dp),
    ) {
        Icon(icon, null, tint = ink, modifier = Modifier.size(32.dp))
        Text(does, color = ink.copy(alpha = ink.alpha * 0.7f), style = MaterialTheme.typography.labelLarge)
    }
}
