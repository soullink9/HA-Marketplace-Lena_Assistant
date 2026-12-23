package io.github.soullink9.lena

import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull

/**
 * The voice button of your car, or of any Bluetooth headset, once you've picked Lena for it ([Car]).
 *
 * From the car chosen in Settings, she listens and answers through the car, also while the phone is locked in your
 * pocket: choosing that car is what allows it. Her screen then says only what she's doing, never what was said. From
 * any other headset it opens the sheet, as the assistant gesture does, with the sheet's own rules for a locked phone.
 */
class CarActivity : ComponentActivity() {

    companion object {
        /** From Settings, to have Android ask which app the button opens: nothing starts. */
        const val EXTRA_FROM_SETTINGS = "from_settings"

        /** For Lena's screen to be showing, before Android lets it use a microphone. */
        private const val SHOW_MS = 3_000L
    }

    private var going: OnTheGo? = null
    private val showing = mutableStateOf<OnTheGo?>(null)
    private var talk: Job? = null

    override fun attachBaseContext(newBase: Context) {
        super.attachBaseContext(newBase)
        darkAlways(this)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (intent.getBooleanExtra(EXTRA_FROM_SETTINGS, false)) {
            Toast.makeText(this, "Lena answers your car's voice button.", Toast.LENGTH_LONG).show()
            finish()
            return
        }
        // The phone may be asleep in a pocket. Before it's known whose button it was, since Android decides early on
        // whether a screen may show on a locked phone; nothing is drawn until then.
        overLock(Car.chosen(this) != null && Car.allowed(this))
        enableEdgeToEdge()
        setContent { LenaTheme { showing.value?.let { Look(it) } } } // see-through until it's known to be the car
        talk = lifecycleScope.launch { answer() }
    }

    /** Pressed again before this has closed: the car ends the talk itself ([CarLink.untilClosed]). */
    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        if (intent.getBooleanExtra(EXTRA_FROM_SETTINGS, false)) return
        if (talk?.isActive != true) talk = lifecycleScope.launch { answer() }
    }

    private fun overLock(on: Boolean) {
        setTurnScreenOn(on)
        setShowWhenLocked(on)
    }

    /** Whose button was it? */
    private suspend fun answer() {
        val car = Car.chosen(this)
        val ha = HomeAssistant.from(this)
        val link = if (car == null || ha == null || !Car.allowed(this)) null else CarLink.to(this, car.address)
        if (link == null || ha == null) {
            overLock(false)
            startActivity(AskActivity.intent(this, talk = true))
            finish()
            return
        }
        try {
            withTimeoutOrNull(SHOW_MS) { lifecycle.currentStateFlow.first { it.isAtLeast(Lifecycle.State.STARTED) } }
            Car.talking = true
            // Whatever was being talked about comes along through Home Assistant, not as the same conversation.
            AssistChat.newConversation(this)
            if (link.open()) through(link, ha) else Logs.w("Car", "The car didn't open its microphone for Lena")
        } finally {
            link.close()
            Car.talking = false
            AssistChat.newConversation(this)
            DisplayPhase.set(this, DisplayPhase.Phase.IDLE)
            Busy.set(this, false)
            // Home Assistant hears that this phone isn't in the car any more, even as this screen goes.
            val app = applicationContext
            CoroutineScope(Dispatchers.IO).launch { DisplaySync.now(app) }
            finish()
        }
    }

    /** The conversation, for as long as the car keeps its microphone open. */
    private suspend fun through(link: CarLink, ha: HomeAssistant) = coroutineScope {
        val parts = GoParts(this@CarActivity, ha, car = true, microphone = link.microphone)
        val go = OnTheGo(parts).also { going = it; showing.value = it }
        try {
            val conversation = launch { go.converse() }
            val open = launch {
                link.untilClosed()
                conversation.cancel()
            }
            conversation.join()
            open.cancel()
        } finally {
            parts.release()
        }
    }

    /** Another app in front, or the screen switched off: she stops, once she'd started. */
    override fun onStop() {
        super.onStop()
        if (going != null && !isChangingConfigurations) finish()
    }

    @Composable
    private fun Look(go: OnTheGo) {
        val now by go.now.collectAsState()
        val level by go.level.collectAsState()
        SideEffect { tell(now.phase) }
        Column(
            Modifier.fillMaxSize().background(Color.Black).padding(32.dp),
            verticalArrangement = Arrangement.spacedBy(32.dp, Alignment.CenterVertically),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            TalkingAvatar(now.phase, level, 160.dp)
            Text(doing(now.phase), color = Color.White, style = MaterialTheme.typography.headlineMedium, textAlign = TextAlign.Center)
            Button(onClick = { finish() }) { Text("Stop", style = MaterialTheme.typography.titleLarge, modifier = Modifier.padding(16.dp)) }
        }
    }

    /** What she's doing, for her Assist satellite in Home Assistant and the rest of the app. */
    private fun tell(phase: OnTheGo.Phase) {
        if (isFinishing) return
        window.decorView.keepScreenOn = phase != OnTheGo.Phase.IDLE
        Busy.set(this, phase != OnTheGo.Phase.IDLE)
        DisplayPhase.set(this, phase.display)
    }
}

/** The same thing, as a display reports it. */
val OnTheGo.Phase.display: DisplayPhase.Phase
    get() = when (this) {
        OnTheGo.Phase.IDLE -> DisplayPhase.Phase.IDLE
        OnTheGo.Phase.LISTENING -> DisplayPhase.Phase.LISTENING
        OnTheGo.Phase.THINKING -> DisplayPhase.Phase.PROCESSING
        OnTheGo.Phase.SPEAKING -> DisplayPhase.Phase.RESPONDING
    }

/** What she's doing, in a word. */
fun doing(phase: OnTheGo.Phase): String = when (phase) {
    OnTheGo.Phase.IDLE -> ""
    OnTheGo.Phase.LISTENING -> "Listening…"
    OnTheGo.Phase.THINKING -> "Thinking…"
    OnTheGo.Phase.SPEAKING -> "Speaking"
}

/**
 * Lena's avatar moving with what she's doing: with your voice while she listens, breathing while she thinks or speaks.
 * Still otherwise, so an idle watch screen draws nothing.
 */
@Composable
fun TalkingAvatar(phase: OnTheGo.Phase, level: Float, size: Dp, modifier: Modifier = Modifier) {
    val scale = when (phase) {
        OnTheGo.Phase.IDLE -> 1f
        OnTheGo.Phase.LISTENING -> animateFloatAsState(0.9f + 0.2f * level, label = "level").value
        OnTheGo.Phase.THINKING -> breath(1_100)
        OnTheGo.Phase.SPEAKING -> breath(600)
    }
    val seen = if (phase == OnTheGo.Phase.THINKING) 0.6f + (scale - SMALLEST) * 5 else 1f
    LenaAvatar(size, modifier.graphicsLayer { scaleX = scale; scaleY = scale; alpha = seen })
}

private const val SMALLEST = 0.92f

/** In and out, [ms] each way. */
@Composable
private fun breath(ms: Int): Float =
    rememberInfiniteTransition(label = "breath").animateFloat(SMALLEST, 1f, infiniteRepeatable(tween(ms), RepeatMode.Reverse), label = "breath").value
