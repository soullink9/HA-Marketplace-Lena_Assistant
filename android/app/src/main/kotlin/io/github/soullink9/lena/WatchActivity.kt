package io.github.soullink9.lena

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Bundle
import android.provider.Settings.ACTION_VOICE_INPUT_SETTINGS
import android.view.HapticFeedbackConstants
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.ScrollState
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.focusable
import androidx.compose.foundation.gestures.scrollBy
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.rotary.onRotaryScrollEvent
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch

/**
 * Lena on a watch: opened, she listens; tap her to stop her, or to talk again. What she says is on the screen as well,
 * to read with the bezel or a finger, and below it the few settings a watch needs.
 *
 * Opened by the app's icon, by a button that opens Lena, or as the watch's assistant, which all come here
 * ([MainActivity], [AskActivity]). What you were talking about at home comes along through Home Assistant.
 */
class WatchActivity : ComponentActivity() {

    companion object {
        private const val EXTRA_MESSAGE = "message"
        private const val EXTRA_KEY = "key"

        /** Opens her listening. With [message], something she has to say (a reminder), it shows that instead. */
        fun intent(c: Context, message: String? = null): Intent = Intent(c, WatchActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            .apply { if (message != null) putExtra(EXTRA_MESSAGE, message).putExtra(EXTRA_KEY, Prefs.launchKey(c)) }
    }

    private var parts: GoParts? = null
    private var talk: Job? = null
    private val going = mutableStateOf<OnTheGo?>(null)
    private val note = mutableStateOf<String?>(null) // instead of a conversation: a message, or what's in the way
    private val connected = mutableStateOf(false)

    private val microphone = registerForActivityResult(ActivityResultContracts.RequestPermission()) { allowed ->
        if (allowed) start() else note.value = "Lena needs the microphone to hear you. Allow it in the watch's settings, under Apps."
    }

    private val setUp = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) {
        connected.value = HomeAssistant.from(this) != null
        // The one who set it up is right there: the watch joins Home Assistant's displays now.
        if (connected.value) lifecycleScope.launch { Room.refresh(this@WatchActivity, force = true) }
    }

    override fun attachBaseContext(newBase: Context) {
        super.attachBaseContext(newBase)
        darkAlways(this)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        connected.value = HomeAssistant.from(this) != null
        setContent { LenaTheme { Screen() } }
        if (savedInstanceState == null) opened(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        opened(intent)
    }

    private fun opened(intent: Intent) {
        connected.value = HomeAssistant.from(this) != null
        val message = intent.getStringExtra(EXTRA_MESSAGE)?.takeIf { intent.getStringExtra(EXTRA_KEY) == Prefs.launchKey(this) }
        if (message != null) {
            stop()
            going.value = null
            note.value = message
        } else if (connected.value) {
            stop()
            AssistChat.newConversation(this) // the last one, wherever it was, comes along through Home Assistant
            start()
        }
    }

    /** Listens and answers until the conversation's over ([OnTheGo]). */
    private fun start() {
        val ha = HomeAssistant.from(this) ?: return
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            microphone.launch(Manifest.permission.RECORD_AUDIO)
            return
        }
        note.value = null
        talk = lifecycleScope.launch {
            val parts = GoParts(this@WatchActivity, ha, car = false)
            this@WatchActivity.parts = parts
            try {
                OnTheGo(parts).also { going.value = it }.converse()
            } finally {
                parts.release()
            }
        }
    }

    private fun stop() {
        talk?.cancel()
        talk = null
    }

    /** A tap on her: enough said while she listens, quiet while she thinks or speaks, and otherwise listening again. */
    private fun tapped() {
        when (going.value?.now?.value?.phase ?: OnTheGo.Phase.IDLE) {
            OnTheGo.Phase.LISTENING -> parts?.heardEnough()
            OnTheGo.Phase.THINKING, OnTheGo.Phase.SPEAKING -> stop()
            OnTheGo.Phase.IDLE -> start()
        }
    }

    /** The watch face again, or the screen off: she stops. */
    override fun onStop() {
        stop()
        tell(OnTheGo.Phase.IDLE) // nothing is drawn any more to say so
        super.onStop()
    }

    override fun onDestroy() {
        Busy.set(this, false)
        DisplayPhase.set(this, DisplayPhase.Phase.IDLE)
        super.onDestroy()
    }

    /** Keeps the screen on while she's at it, and tells the rest of the app and Home Assistant. */
    private fun tell(phase: OnTheGo.Phase) {
        window.decorView.keepScreenOn = phase != OnTheGo.Phase.IDLE
        Busy.set(this, phase != OnTheGo.Phase.IDLE)
        DisplayPhase.set(this, phase.display)
    }

    // ---- The screen ----------------------------------------------------------------------------

    @Composable
    private fun Screen() {
        val go = going.value
        val now = go?.now?.collectAsState()?.value ?: OnTheGo.Now()
        val level = go?.level?.collectAsState()?.value ?: 0f
        val scroll = rememberScrollState()
        SideEffect { tell(now.phase) }
        LaunchedEffect(now.phase) {
            if (now.phase == OnTheGo.Phase.LISTENING) {
                scroll.scrollTo(0)
                window.decorView.performHapticFeedback(HapticFeedbackConstants.CONFIRM)
            }
        }
        RoundPage(scroll) {
            if (!connected.value) {
                LenaAvatar(40.dp)
                Said("Connect Lena to your Home Assistant with your phone.")
                RoundButton("Set up") { setUp.launch(Intent(this@WatchActivity, PhoneSetupActivity::class.java)) }
                return@RoundPage
            }
            TalkingAvatar(now.phase, level, if (now.answer.isBlank() && note.value == null) 88.dp else 56.dp,
                Modifier.clickable(remember { MutableInteractionSource() }, null, onClickLabel = "Talk to Lena", role = Role.Button) { tapped() })
            val heading = doing(now.phase).ifBlank { if (now.answer.isBlank() && note.value == null) "Tap to talk" else "" }
            if (heading.isNotBlank()) Text(heading, style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.primary)
            if (now.heard.isNotBlank()) Said(now.heard, quiet = true)
            if (now.answer.isNotBlank()) Said(now.answer)
            (now.problem ?: note.value)?.let { Said(it) }
            if (now.phase == OnTheGo.Phase.IDLE) Settings()
        }
    }

    /** The settings that matter on a watch. */
    @Composable
    private fun Settings() {
        var s by remember { mutableStateOf(Prefs.load(this)) }
        fun set(new: io.github.soullink9.lena.Settings) {
            s = new
            Prefs.save(this, new)
        }
        RoundSwitch("Speak aloud", s.speaking != Speaking.OFF) { set(s.copy(speaking = if (it) Speaking.HOME_ASSISTANT else Speaking.OFF)) }
        RoundSwitch("Keep listening", s.followUp != FollowUp.OFF) { set(s.copy(followUp = if (it) FollowUp.ALWAYS else FollowUp.OFF)) }
        RoundButton("Make her the watch's assistant") {
            runCatching { startActivity(Intent(ACTION_VOICE_INPUT_SETTINGS)) }
                .onFailure { note.value = "This watch has no setting for it. Choose Lena for one of its buttons instead." }
        }
        RoundButton("Set up again") { setUp.launch(Intent(this, PhoneSetupActivity::class.java)) }
        // There's no log screen here: the last thing that went wrong, for when you're asked.
        val trouble = remember { runCatching { Logs.read().lastOrNull { it.level == Logs.Level.WARN || it.level == Logs.Level.ERROR } }.getOrNull() }
        trouble?.let { Said("Last problem: ${it.message}", quiet = true) }
        Said("Lena ${runCatching { packageManager.getPackageInfo(packageName, 0).versionName }.getOrNull().orEmpty()}", quiet = true)
    }

    @Composable
    private fun Said(text: String, quiet: Boolean = false) = Text(
        text, textAlign = TextAlign.Center,
        style = if (quiet) MaterialTheme.typography.bodySmall else MaterialTheme.typography.bodyLarge,
        color = if (quiet) MaterialTheme.colorScheme.onSurfaceVariant else MaterialTheme.colorScheme.onSurface,
    )
}

/**
 * A page on a watch's round screen: black, a centered column that starts a little below the top and scrolls with a
 * finger or the bezel, kept clear of the round edge.
 */
@Composable
fun RoundPage(scroll: ScrollState = rememberScrollState(), color: Color = Color.Black, content: @Composable ColumnScope.() -> Unit) {
    val focus = remember { FocusRequester() }
    val scope = rememberCoroutineScope()
    LaunchedEffect(Unit) { focus.requestFocus() }
    val edge = roundEdge()
    Box(
        Modifier.fillMaxSize().background(color)
            .onRotaryScrollEvent { scope.launch { scroll.scrollBy(it.verticalScrollPixels) }; true }
            .focusRequester(focus).focusable()
    ) {
        Column(
            Modifier.fillMaxSize().verticalScroll(scroll).padding(horizontal = edge, vertical = edge * 1.6f),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(8.dp, Alignment.CenterVertically),
            content = content,
        )
    }
}

/** How far from a round screen's edge rows of text stay whole while they're near the middle. */
@Composable
private fun roundEdge(): Dp {
    val screen = LocalConfiguration.current
    return (minOf(screen.screenWidthDp, screen.screenHeightDp) * if (screen.isScreenRound) 0.1f else 0.05f).dp
}

/** A row to tap on a watch: big enough for a finger on the move. */
@Composable
fun RoundButton(text: String, strong: Boolean = false, onClick: () -> Unit) = Text(
    text, textAlign = TextAlign.Center, style = MaterialTheme.typography.labelLarge,
    color = if (strong) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurface,
    modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(24.dp))
        .background(if (strong) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.surfaceContainerHigh)
        .clickable(role = Role.Button, onClick = onClick).heightIn(min = 48.dp).padding(horizontal = 12.dp, vertical = 14.dp),
)

/** A setting that's on or off, lit while it's on. */
@Composable
private fun RoundSwitch(text: String, on: Boolean, onChange: (Boolean) -> Unit) = Text(
    "$text: ${if (on) "on" else "off"}", textAlign = TextAlign.Center, style = MaterialTheme.typography.labelLarge,
    color = if (on) MaterialTheme.colorScheme.onPrimaryContainer else MaterialTheme.colorScheme.onSurface,
    modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(24.dp))
        .background(if (on) MaterialTheme.colorScheme.primaryContainer else MaterialTheme.colorScheme.surfaceContainerHigh)
        .toggleable(on, role = Role.Switch, onValueChange = onChange).heightIn(min = 48.dp).padding(horizontal = 12.dp, vertical = 14.dp),
)
