package io.github.soullink9.lena

import androidx.activity.result.contract.ActivityResultContracts
import android.Manifest
import android.app.KeyguardManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Paint
import android.graphics.Path
import android.os.Bundle
import android.service.dreams.DreamService
import android.text.format.DateFormat
import android.view.WindowManager
import android.view.WindowInsetsController
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.animateDpAsState
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.AcUnit
import androidx.compose.material.icons.outlined.Air
import androidx.compose.material.icons.outlined.Cloud
import androidx.compose.material.icons.outlined.FilterDrama
import androidx.compose.material.icons.outlined.NightsStay
import androidx.compose.material.icons.outlined.Thunderstorm
import androidx.compose.material.icons.outlined.WaterDrop
import androidx.compose.material.icons.outlined.WbSunny
import androidx.compose.material.icons.rounded.Mic
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.boundsInWindow
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.layout.positionInWindow
import androidx.compose.ui.platform.ComposeView
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.TextLayoutResult
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.font.resolveAsTypeface
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleOwner
import androidx.lifecycle.LifecycleRegistry
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.setViewTreeLifecycleOwner
import androidx.savedstate.SavedStateRegistry
import androidx.savedstate.SavedStateRegistryController
import androidx.savedstate.SavedStateRegistryOwner
import androidx.savedstate.setViewTreeSavedStateRegistryOwner
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import java.util.Calendar
import java.util.Date
import kotlin.math.roundToInt
import kotlin.random.Random

/** Whether her display is the night's, as dark as it goes: also when somebody just fell asleep here over a story, however early. */
internal fun isNight(hour: Int, feelings: Feelings?): Boolean =
    hour >= 22 || hour < 6 || Loudness.roomWantsQuiet || feelings?.energy == "Drained"

/** Whether the wake word is listening, for the hint at the bottom of the display. */
enum class Listening { OFF, ON, BLOCKED }

/**
 * Lena's display: the clock, the weather, how she feels and the last thing she said, on black,
 * for a docked phone or a tablet on the wall. Used by [DisplayActivity] and the [LenaDream]
 * screen saver. [locked]: shown over the lock screen, so no reasons and nothing she said. [onShows] is told whether it's
 * the clock or photos, and whether it's as dark as at night. [asked]: the one someone asked to see, whatever is set.
 */
@Composable
fun LenaDisplay(
    locked: Boolean, listening: Listening, onTalk: () -> Unit, onShows: (saver: Saver, night: Boolean) -> Unit = { _, _ -> },
    asked: Saver? = null,
) {
    val context = LocalContext.current
    var now by remember { mutableStateOf(Date()) }
    var house by remember { mutableStateOf<HouseNow?>(null) }
    val said = AssistChat.lastSaid.collectAsState().value?.lineSequence()?.firstOrNull { it.isNotBlank() }
    var shift by remember { mutableIntStateOf(0) }

    // The clock, once a minute, on the minute. The content drifts a little each minute so a
    // screen that's on all day doesn't burn in.
    LaunchedEffect(Unit) {
        while (true) {
            now = Date()
            shift = Random.nextInt(0, 1000)
            delay(60_000L - System.currentTimeMillis() % 60_000L)
        }
    }
    // Her feelings and the weather, every two minutes.
    LaunchedEffect(Unit) {
        val ha = HomeAssistant.from(context) ?: return@LaunchedEffect
        while (true) {
            house = runCatching { ha.now() }.getOrNull() ?: house
            delay(120_000)
        }
    }
    val hour = Calendar.getInstance().apply { time = now }.get(Calendar.HOUR_OF_DAY)
    val night = isNight(hour, house?.feelings)
    // At night: dim, warm and quiet, so it doesn't light up a bedroom.
    val ink = if (night) Color(0xFF9E5A4A) else Color.White
    val soft = ink.copy(alpha = if (night) 0.6f else 0.65f)
    // The photo slideshow instead of the clock, when it's on (by default, not at night).
    val shared = SharedSettings.changes.collectAsState().value
    val slides = remember(shared) { Prefs.slides(context) }
    val photos = slides.album.isNotBlank() && when (asked) {
        Saver.PHOTOS -> true
        Saver.CLOCK -> false
        null -> slides.on && !(night && Defaults.SLIDE_CLOCK_AT_NIGHT)
    }
    SideEffect { onShows(if (photos) Saver.PHOTOS else Saver.CLOCK, night) }
    if (photos) {
        Finest { PhotoFrame(slides, now, house, locked, listening, onTalk) }
        return
    }
    val dx by animateDpAsState(((shift % 17) - 8).dp, label = "dx")
    val dy by animateDpAsState(((shift / 17 % 17) - 8).dp, label = "dy")

    Finest {
        Box(
            Modifier.fillMaxSize().background(Color.Black)
                .clickable(interactionSource = remember { MutableInteractionSource() }, indication = null, onClickLabel = "Talk to Lena", onClick = onTalk),
        ) {
            Column(
                Modifier.fillMaxSize().offset(dx, dy).padding(horizontal = 40.dp, vertical = 32.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                // Date and weather
                Row(Modifier.fillMaxWidth().written(), verticalAlignment = Alignment.CenterVertically) {
                    Text(DateFormat.format("EEEE, MMMM d", now).toString(), color = soft, style = MaterialTheme.typography.titleMedium,
                        modifier = Modifier.weight(1f))
                    house?.weather?.let { w ->
                        Icon(weatherIcon(w.condition, night || hour >= 19 || hour < 7), null, tint = soft, modifier = Modifier.size(22.dp))
                        Spacer(Modifier.size(8.dp))
                        Text(
                            listOfNotNull(w.temperature?.let { "%.0f%s".format(it, w.unit.ifBlank { "°" }) }, weatherWords(w.condition)).joinToString("  "),
                            color = soft, style = MaterialTheme.typography.titleMedium,
                        )
                    }
                }
                Spacer(Modifier.weight(1f))

                // The clock, smaller on a narrow screen (a foldable's outer screen) so it fits on one line
                val clockSize = (112 * displayScale()).sp
                var digits by remember { mutableStateOf<TextLayoutResult?>(null) }
                Text(
                    DateFormat.getTimeFormat(context).format(now).replace(Regex("\\s?[AaPp]\\.?[Mm]\\.?$"), ""),
                    color = ink, fontSize = clockSize, fontWeight = FontWeight.Light, lineHeight = clockSize, maxLines = 1,
                    onTextLayout = { digits = it }, modifier = Modifier.written().clock { digits },
                )
                // The next timer or alarm, if one is set
                NextCountdown(Modifier.padding(top = 8.dp).written(), color = soft, style = MaterialTheme.typography.titleLarge)
                Spacer(Modifier.height(20.dp))

                // How she feels
                Row(Modifier.written(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Box(Modifier.clip(CircleShape)) { LenaAvatar(40.dp) }
                    val f = house?.feelings
                    Column {
                        Text(
                            listOfNotNull("Lena", f?.mood, f?.moment).joinToString(" · "),
                            color = ink, style = MaterialTheme.typography.titleMedium,
                        )
                        val why = f?.let { it.momentWhy.takeIf { w -> it.moment != null && w.isNotBlank() } ?: it.moodWhy }
                        if (!locked && !why.isNullOrBlank()) Text(why, color = soft, style = MaterialTheme.typography.bodyMedium,
                            maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                }
                Spacer(Modifier.weight(1f))

                // The last thing she said
                AnimatedVisibility(visible = !night && !locked && !said.isNullOrBlank(), enter = fadeIn(), exit = fadeOut()) {
                    Text(
                        "“${Markdown.plain(said ?: "")}”",
                        color = soft, style = MaterialTheme.typography.bodyLarge, textAlign = TextAlign.Center,
                        maxLines = 3, overflow = TextOverflow.Ellipsis, modifier = Modifier.widthIn(max = 560.dp).padding(bottom = 16.dp).written(),
                    )
                }
                Row(Modifier.written(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    if (listening == Listening.ON) Icon(Icons.Rounded.Mic, null, tint = soft, modifier = Modifier.size(16.dp))
                    Text(
                        when (listening) {
                            Listening.ON -> "Say \u201C${Prefs.wakePhrase(context).spoken}\u201D or tap to talk"
                            Listening.BLOCKED -> "Tap to talk (the phone won't let her listen here)"
                            Listening.OFF -> "Tap to talk"
                        },
                        color = soft.copy(alpha = 0.5f), style = MaterialTheme.typography.labelLarge,
                    )
                }
            }
        }
    }
}

/** Tells her 3D figure where this is on the screen saver, so she keeps off it. */
@Composable
internal fun Modifier.written(): Modifier = places(FigureShow::written)

/** Has [tell] told where this is on the screen, under a key of its own, and once it's gone: null. */
@Composable
internal fun Modifier.places(tell: (key: Any, where: Card?) -> Unit): Modifier {
    val key = remember { Any() }
    val view = LocalView.current
    val finer = LocalFiner.current
    DisposableEffect(key) { onDispose { tell(key, null) } }
    return onGloballyPositioned {
        val at = it.boundsInWindow()
        val (width, height) = view.rootView.width * finer to view.rootView.height * finer
        // In hundredths of the screen: the clock drifts a little, and that needn't be told dot by dot.
        fun part(px: Float, whole: Int) = (px / whole * 100).roundToInt() / 100f
        tell(key, if (width == 0 || height == 0 || at.isEmpty) null
            else Card(part(at.left, width), part(at.top, height), part(at.right, width), part(at.bottom, height), emptyList()))
    }
}

/** Tells her 3D figure where the time's digits are, so she sits right on them ([FigureShow.clock]). */
@Composable
private fun Modifier.clock(digits: () -> TextLayoutResult?): Modifier {
    val key = remember { Any() }
    val view = LocalView.current
    val finer = LocalFiner.current
    var of by remember { mutableStateOf<TextLayoutResult?>(null) }
    var ink by remember { mutableStateOf<Pair<Rect, List<Float>>?>(null) }
    DisposableEffect(key) { onDispose { FigureShow.clock(key, null) } }
    return onGloballyPositioned {
        val (width, height) = view.rootView.width * finer to view.rootView.height * finer
        val text = digits()
        if (text !== of) ink = text?.let(::inkOf) // looked up once for each time that's shown, not for every dot it drifts
        of = text
        val (edges, tops) = ink ?: return@onGloballyPositioned FigureShow.clock(key, null)
        if (width == 0 || height == 0) return@onGloballyPositioned FigureShow.clock(key, null)
        val at = it.positionInWindow()
        FigureShow.clock(key, Digits(
            Card((at.x + edges.left) / width, (at.y + edges.top) / height, (at.x + edges.right) / width, (at.y + edges.bottom) / height, emptyList()),
            tops.map { top -> if (top == Digits.NOTHING) top else (at.y + top) / height },
        ))
    }
}

/**
 * The edges of what's written, without the room a line of text leaves around it (above digits that's a good part of it),
 * and how far down its top is from left to right, for [Digits].
 */
private fun inkOf(text: TextLayoutResult): Pair<Rect, List<Float>>? {
    val input = text.layoutInput
    val words = input.text.text.ifEmpty { return null }
    val paint = Paint().apply {
        textSize = with(input.density) { input.style.fontSize.toPx() }
        typeface = input.fontFamilyResolver.resolveAsTypeface(input.style.fontFamily, input.style.fontWeight ?: FontWeight.Normal).value
    }
    fun edges(from: Int, to: Int) = android.graphics.Rect().also { paint.getTextBounds(words, from, to, it) }
    val all = edges(0, words.length)
    val ink = Rect(
        text.getBoundingBox(0).left + edges(0, 1).left, text.firstBaseline + all.top,
        text.getBoundingBox(words.lastIndex).left + edges(words.lastIndex, words.length).right, text.firstBaseline + all.bottom,
    )
    val shapes = words.indices.map { i ->
        val path = Path()
        paint.getTextPath(words, i, i + 1, text.getBoundingBox(i).left, text.firstBaseline, path)
        FigureStage.tops(path.approximate(0.5f), ink.left, ink.right, INK_STEPS)
    }
    return ink to List(INK_STEPS) { step -> shapes.minOf { it[step] } }
}

/** How finely the tops of the clock's digits are known, across all of them. */
private const val INK_STEPS = 240

/** An icon for Home Assistant's weather condition, with night versions after dark. */
private fun weatherIcon(condition: String, dark: Boolean): ImageVector = when (condition) {
    "sunny" -> Icons.Outlined.WbSunny
    "clear-night" -> Icons.Outlined.NightsStay
    "partlycloudy" -> if (dark) Icons.Outlined.NightsStay else Icons.Outlined.FilterDrama
    "rainy", "pouring", "hail" -> Icons.Outlined.WaterDrop
    "lightning", "lightning-rainy" -> Icons.Outlined.Thunderstorm
    "snowy", "snowy-rainy" -> Icons.Outlined.AcUnit
    "windy", "windy-variant" -> Icons.Outlined.Air
    else -> Icons.Outlined.Cloud
}

/**
 * Home Assistant's condition in words for a screen, since its own names don't all read well ("partlycloudy"). Null where
 * there's nothing to say: it has none, or only that the weather is "exceptional".
 */
internal fun weatherWords(condition: String): String? = when (condition) {
    "clear-night" -> "Clear"
    "partlycloudy" -> "Partly cloudy"
    "lightning-rainy" -> "Thunderstorms"
    "lightning" -> "Lightning"
    "snowy-rainy" -> "Sleet"
    "windy-variant" -> "Windy"
    "exceptional" -> null
    "" -> null
    else -> condition.replaceFirstChar { it.uppercase() }
}

/** Opens Lena listening, from the display or the screen saver; she comes back here afterwards. */
private fun talk(c: Context, from: AskActivity.From) = c.startActivity(AskActivity.intent(c, talk = true, from = from))

/**
 * Display mode: [LenaDisplay] full screen, kept on, with the wake word if you turned it on.
 * Back (or a swipe from the edge) leaves it.
 */
class DisplayActivity : ComponentActivity(), ShowScreen {

    // Dark on a TV (Tv.darkOnTv).
    override fun attachBaseContext(newBase: Context) {
        super.attachBaseContext(newBase)
        Tv.darkOnTv(this, newBase)
    }

    companion object {
        private const val EXTRA_SCREENSAVER = "screensaver"
        private const val EXTRA_ASKED = "asked"

        /** On a phone or tablet that isn't a wall display: the photos or the clock, because someone asked to see them. */
        fun showing(c: Context, asked: Saver): Intent = Intent(c, DisplayActivity::class.java).putExtra(EXTRA_ASKED, asked.name)

        /**
         * [screensaver]: standing in for the screen saver after a conversation started from it
         * (Android can't be asked to start a screen saver again), so it shows over the lock screen,
         * keeps her reasons and what she said private there, and goes away when the charger is
         * unplugged.
         */
        fun intent(c: Context, screensaver: Boolean = false): Intent = Intent(c, DisplayActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            .putExtra(EXTRA_SCREENSAVER, screensaver)
    }

    private val listening = mutableStateOf(Listening.OFF)
    private var wake: WakeListener? = null
    private var screensaver = false

    /** What someone asked to see here ([Shows]); null when it's just the display. */
    private val asked = mutableStateOf<Saver?>(null)
    private val unplugged = object : android.content.BroadcastReceiver() {
        /** Unplugged while standing in for the screen saver: go away, as the real one would. */
        override fun onReceive(context: Context, intent: Intent) = finish()
    }

    /**
     * Full screen and kept on. As the screen saver's stand-in it shows over the lock screen in its private
     * mode and leaves when the device is unplugged.
     */
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        screensaver = intent.getBooleanExtra(EXTRA_SCREENSAVER, false)
        val locked = screensaver && getSystemService(KeyguardManager::class.java).isKeyguardLocked
        if (screensaver) {
            setShowWhenLocked(true)
            registerReceiver(unplugged, android.content.IntentFilter(Intent.ACTION_POWER_DISCONNECTED), RECEIVER_NOT_EXPORTED)
        }
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        enableEdgeToEdge()
        window.insetsController?.apply {
            hide(android.view.WindowInsets.Type.systemBars())
            systemBarsBehavior = WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
        }
        if (Prefs.wakeWord(this) && checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            askMicrophone.launch(Manifest.permission.RECORD_AUDIO)
        }
        setContent {
            LenaTheme {
                LenaDisplay(locked = locked, listening = listening.value, onTalk = ::onTalk,
                    onShows = { saver, night -> FigureShow.scene(this, saver = saver, night = night) }, asked = asked.value)
            }
        }
        takeAsked()
    }

    /** Asked for again while it's open. */
    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        takeAsked()
    }

    private fun takeAsked() {
        asked.value = intent.getStringExtra(EXTRA_ASKED)?.let { runCatching { Saver.valueOf(it) }.getOrNull() }
        Shows.here(this, this, asked.value?.let { Up(if (it == Saver.PHOTOS) "photos" else "clock") })
    }

    override fun take(next: Show) = false

    override fun goBack() = finish()

    override fun close() = finish()

    /** Stops watching for the unplug. */
    override fun onDestroy() {
        Shows.here(this, this, null)
        if (screensaver) runCatching { unregisterReceiver(unplugged) }
        super.onDestroy()
    }

    /** Opens her listening. The wake word stops first, since only one thing can hold the microphone. */
    private fun onTalk() {
        wake?.stop()
        talk(this, if (screensaver) AskActivity.From.SCREENSAVER else AskActivity.From.DISPLAY)
        // As the screen saver's stand-in, she starts a fresh one when she's done.
        if (screensaver) finish()
    }

    /** Listens for the wake word whenever it's on screen. */
    override fun onResume() {
        super.onResume()
        startListening()
    }

    /** The microphone, for the wake word; allowed or not, try listening again. */
    private val askMicrophone = registerForActivityResult(ActivityResultContracts.RequestPermission()) { startListening() }

    /** Starts the wake word if it's on; shows whether it's listening, or that Android won't let it here. */
    private fun startListening() {
        if (!Prefs.wakeWord(this)) return
        val w = wake ?: WakeListener(this, onHeard = ::onTalk, onSilenced = { listening.value = Listening.BLOCKED }).also { wake = it }
        listening.value = if (w.start()) Listening.ON else Listening.OFF
    }

    /** Off screen: stop listening, so the microphone isn't held in the background. */
    override fun onPause() {
        wake?.stop()
        if (listening.value == Listening.ON) listening.value = Listening.OFF
        super.onPause()
    }
}

/**
 * The same display as Android's screen saver (Settings → Display → Screen saver → Lena), so it
 * appears by itself while the phone charges. Over the lock screen it keeps her reasons and what
 * she said to herself. Tapping wakes the phone and opens Lena listening.
 */
class LenaDream : DreamService(), LifecycleOwner, SavedStateRegistryOwner {
    private val registry = LifecycleRegistry(this)
    private val saved = SavedStateRegistryController.create(this)
    private val listening = mutableStateOf(Listening.OFF)
    private var wake: WakeListener? = null

    override val lifecycle: Lifecycle get() = registry
    override val savedStateRegistry: SavedStateRegistry get() = saved.savedStateRegistry

    /**
     * A dream has no activity, so it provides the lifecycle and saved state that Compose needs to draw in
     * it.
     */
    override fun onCreate() {
        super.onCreate()
        saved.performRestore(null)
        registry.currentState = Lifecycle.State.CREATED
    }

    /**
     * Interactive (a tap talks to her) and full screen; shows her clock or the photo frame, privately if
     * the device is locked.
     */
    override fun onAttachedToWindow() {
        super.onAttachedToWindow()
        isInteractive = true
        isFullscreen = true
        val locked = getSystemService(KeyguardManager::class.java).isKeyguardLocked
        val view = ComposeView(this).apply {
            setContent {
                LenaTheme {
                    LenaDisplay(locked = locked, listening = listening.value, onTalk = ::onTalk,
                        onShows = { saver, night -> FigureShow.scene(this@LenaDream, saver = saver, night = night) })
                }
            }
        }
        window.decorView.setViewTreeLifecycleOwner(this)
        window.decorView.setViewTreeSavedStateRegistryOwner(this)
        view.setViewTreeLifecycleOwner(this)
        view.setViewTreeSavedStateRegistryOwner(this)
        setContentView(view)
        registry.currentState = Lifecycle.State.RESUMED
        FigureShow.dreams(this)
    }

    /** Listens for the wake word while the screen saver shows, if it's on. */
    override fun onDreamingStarted() {
        super.onDreamingStarted()
        if (Prefs.wakeWord(this)) {
            val w = WakeListener(this, onHeard = ::onTalk, onSilenced = { listening.value = Listening.BLOCKED }).also { wake = it }
            listening.value = if (w.start()) Listening.ON else Listening.OFF
        }
        // A screen saver is no activity, so it asks about emergencies itself (Emergencies.followScreens).
        lifecycleScope.launch { DisplaySync.watchEmergencies(this@LenaDream) }
    }

    /**
     * Opens her listening and ends the screen saver; DisplayActivity stands in for it while she talks, and
     * comes back after.
     */
    private fun onTalk() {
        wake?.stop()
        talk(this, AskActivity.From.SCREENSAVER)
        finish()
    }

    /** The screen saver ended: stop listening. */
    override fun onDreamingStopped() {
        wake?.stop()
        super.onDreamingStopped()
    }

    /** Gone from the screen: stop listening and end the Compose lifecycle. */
    override fun onDetachedFromWindow() {
        wake?.stop()
        FigureShow.wakes(this)
        registry.currentState = Lifecycle.State.DESTROYED
        super.onDetachedFromWindow()
    }
}
