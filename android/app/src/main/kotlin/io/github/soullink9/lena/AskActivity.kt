@file:OptIn(ExperimentalLayoutApi::class)

package io.github.soullink9.lena

import android.Manifest
import android.annotation.SuppressLint
import android.app.KeyguardManager
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Bundle
import android.os.SystemClock
import android.view.HapticFeedbackConstants
import android.view.RoundedCorner
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.animateContentSize
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.ScrollState
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.ime
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.Send
import androidx.compose.material.icons.outlined.AddComment
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material.icons.outlined.Call
import androidx.compose.material.icons.outlined.ContentCopy
import androidx.compose.material.icons.outlined.Flag
import androidx.compose.material.icons.outlined.Keyboard
import androidx.compose.material.icons.outlined.OpenInFull
import androidx.compose.material.icons.outlined.PhotoCamera
import androidx.compose.material.icons.rounded.Mic
import androidx.compose.material.icons.rounded.MoreVert
import androidx.compose.material.icons.rounded.Stop
import androidx.compose.material3.AssistChip
import androidx.compose.material3.AssistChipDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TextField
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.BlurredEdgeTreatment
import androidx.compose.ui.draw.blur
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Shadow
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.platform.LocalWindowInfo
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.glance.appwidget.updateAll
import kotlin.math.PI
import kotlin.math.sin
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Deferred
import kotlinx.coroutines.Job
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull

/**
 * Ask Lena: talk (or type) to Lena over whatever app you're in, like Google Assistant or Home
 * Assistant's Assist. [Sheet] holds the conversation; one of six looks (set in Home Assistant, [SharedSettings])
 * draws it. Answers come from her agent through Home Assistant's Assist, with its tools; follow-ups
 * continue the same Assist conversation.
 */
class AskActivity : ComponentActivity() {

    // Dark on a TV (Tv.darkOnTv).
    override fun attachBaseContext(newBase: Context) {
        super.attachBaseContext(newBase)
        Tv.darkOnTv(this, newBase)
    }

    companion object {
        const val ACTION_ASK = "io.github.soullink9.lena.ASK"   // keyboard
        const val ACTION_TALK = "io.github.soullink9.lena.TALK" // listening
        private const val EXTRA_PROMPT = "prompt"
        private const val EXTRA_KEY = "key"

        private const val EXTRA_FROM = "from"
        private const val EXTRA_ANNOUNCE = "announce"
        private const val EXTRA_LISTEN = "listen"
        private const val EXTRA_STORY = "story"

        /**
         * Opens the sheet; with [prompt], sends it straight away (only Lena's own widget and shortcuts
         * use that). [from]: the wall screen that called her, which she goes back to when the
         * conversation's over.
         */
        fun intent(c: Context, prompt: String? = null, talk: Boolean = false, from: From? = null): Intent =
            Intent(c, AskActivity::class.java)
                .setAction(if (talk) ACTION_TALK else ACTION_ASK)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                .apply {
                    if (prompt != null) putExtra(EXTRA_PROMPT, prompt).putExtra(EXTRA_KEY, Prefs.launchKey(c))
                    if (from != null) putExtra(EXTRA_FROM, from.name)
                }

        /**
         * Opens the sheet to say an announcement from Home Assistant ([DisplaySync]); with [listen], she
         * then listens for an answer. Only Lena's own key lets it speak, as with a prompt.
         */
        fun announce(c: Context, message: String, listen: Boolean, from: From? = null): Intent =
            Intent(c, AskActivity::class.java)
                .setAction(ACTION_ASK)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                .putExtra(EXTRA_ANNOUNCE, message)
                .putExtra(EXTRA_LISTEN, listen)
                .putExtra(EXTRA_KEY, Prefs.launchKey(c))
                .apply { if (from != null) putExtra(EXTRA_FROM, from.name) }

        /** Opens the sheet to tell the story that's waiting ([Storytime]). */
        fun story(c: Context, from: From? = null): Intent = Intent(c, AskActivity::class.java)
            .setAction(ACTION_ASK)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            .putExtra(EXTRA_STORY, true)
            .apply { if (from != null) putExtra(EXTRA_FROM, from.name) }

        /**
         * Things people say to end a conversation. Said on their own, she doesn't answer them; the
         * sheet just closes (and goes back to the wall display or screen saver).
         */
        private val GOODBYES = setOf(
            "stop", "cancel", "never mind", "nevermind", "nothing", "that's all", "that is all", "that's it",
            "thats all", "thats it", "thank you", "thanks", "thanks a lot", "thank you very much", "no thanks", "no thank you",
            "goodbye", "good bye", "bye", "bye bye", "all done", "done", "i'm done", "im done", "i am done", "we're done",
            "go away", "dismiss", "close", "that'll be all", "thatll be all", "okay thanks", "ok thanks", "okay thank you",
            "ok thank you", "got it thanks", "perfect thanks", "great thanks", "good night", "goodnight",
        )

        /**
         * True when everything you said is just a goodbye ("thanks", "that's all", "stop"), ignoring her
         * name and punctuation. The whole phrase must match, so "thanks, and turn off the lights" is still
         * a request.
         */
        fun isGoodbye(said: String): Boolean {
            val words = said.lowercase().replace('’', '\'').replace(Regex("[^a-z' ]"), " ")
                .split(' ').filter { it.isNotBlank() && it != "lena" && it != "jarvis" && it != "hey" }
            return words.isNotEmpty() && words.joinToString(" ") in GOODBYES
        }
    }

    /** On the wall display, how long the sheet stays up with no one around once she's done. */
    private val IDLE_CLOSE_MS = 60_000L

    /** Far longer than each should ever take: past this, the sheet is stuck and goes back. */
    private val STUCK_LISTENING_MS = 90_000L
    private val STUCK_SPEAKING_MS = 5 * 60_000L
    private val STUCK_THINKING_MS = 15 * 60_000L

    /** Less height than this above the keyboard and the looks leave out what can be missed ([cramped]). */
    private val CRAMPED = 320.dp

    /**
     * The orb look: what her name, her words and the text box need beside the orb, what her answer needs on top of that
     * while you type, the smallest orb, and when her name goes.
     */
    private val ORB_REST = 260.dp
    private val ORB_ANSWER = 140.dp
    private val ORB_LEAST = 120.dp
    private val ORB_NAME = 220.dp

    /** What the game's Stop button says to her, and "stop" while she speaks in one. */
    private val STOP_GAME = "Stop the game"

    /** How long a paused story waits before the sheet closes; the integration waits as long (stories.py). */
    private val PAUSED_STORY_MS = 20 * 60_000L

    /** Once she's stopped for someone cutting in, how long she waits for them: after her name, and after only a voice. */
    private val CUT_IN_NAME_MS = 4_000L
    private val CUT_IN_TALKING_MS = 2_500L

    /** An answer she's speaking: with which voice, all of it once it's written, and whether to listen after it. */
    private class Answering(val voice: Mouth, val whole: Deferred<String>, val listenAfter: Boolean?)

    /** The wall screen that called her: she goes back to it when the conversation's over. */
    enum class From { DASHBOARD, DISPLAY, SCREENSAVER }

    private var from: From? = null

    /** A touch on the sheet: stops it closing by itself, since you're using it. */
    private var onTouch: (() -> Unit)? = null

    /** What the TV remote's talk button does: the same as tapping the big button (set while the sheet shows). */
    private var onRemoteTalk: (() -> Unit)? = null

    /** Whether this is an Android TV: no typing, and the remote ([Tv]). */
    private val tv by lazy { Tv.isTv(this) }

    /** The TV remote: OK held, or its search button, talks (or stops her talking, or sends what you said). */
    private val remote = Remote(onTalk = { onRemoteTalk?.invoke() })

    /**
     * On a TV, a button on the remote counts as using the sheet, like a touch, and the remote's talk button
     * works the big button. Phones and tablets keep Android's usual keys.
     */
    @SuppressLint("RestrictedApi") // Android's own Activity method; lint reads androidx.core's copy of it as private
    override fun dispatchKeyEvent(event: android.view.KeyEvent): Boolean {
        if (!tv) return super.dispatchKeyEvent(event)
        if (event.action == android.view.KeyEvent.ACTION_DOWN) {
            onTouch?.invoke()
            WallDisplay.touched()
        }
        return remote.dispatch(event) { super.dispatchKeyEvent(it) }
    }

    /**
     * Sees every touch before the views do, so any touch counts as using the sheet (and, on the wall
     * display, as someone being there).
     */
    override fun dispatchTouchEvent(ev: android.view.MotionEvent): Boolean {
        if (ev.actionMasked == android.view.MotionEvent.ACTION_DOWN) {
            onTouch?.invoke()
            WallDisplay.touched()
        }
        return super.dispatchTouchEvent(ev)
    }

    /** Closes the sheet, back to wherever she was called from. */
    private fun goBack() {
        if (from == From.SCREENSAVER) startActivity(DisplayActivity.intent(this, screensaver = true))
        finish()
    }

    /** Which wall screen an intent says called her, if any. */
    private fun fromOf(i: Intent): From? = i.getStringExtra(EXTRA_FROM)?.let { runCatching { From.valueOf(it) }.getOrNull() }

    /** What the sheet is doing; it decides the mic button, the animation and whether it may close by itself. */
    private enum class Phase { IDLE, LISTENING, THINKING, SPEAKING }

    /** One question and its answer as shown on the sheet. The answer fills in as it's written. */
    private class Turn(val question: String) {
        var answer by mutableStateOf("")
        var done by mutableStateOf(false)
        var by by mutableStateOf<String?>(null) // whose question it is, while several people are talking with her

        /** The question as shown, with a name before it when that helps. */
        val shown: String get() = by?.let { "$it: $question" } ?: question
    }

    private var ear: Ear? = null
    private var fallbackEar: Ear? = null // Home Assistant's, when the phone couldn't listen this time
    private var mouth: Mouth? by mutableStateOf(null)
    private var working = false
    private val restart = mutableIntStateOf(0) // bumped when the gesture is used again while the sheet is open
    private var startTalking = false
    private var wasPlaying = false // there was a game here when the sheet opened
    private var style = AskStyle.ORB

    /** Opened over the lock screen and still locked: private mode (see [unlockThen]). */
    private val locked = mutableStateOf(false)
    private val keyguard by lazy { getSystemService(KeyguardManager::class.java) }

    /**
     * Without Home Assistant, Settings first. Otherwise works out whether it's on the lock screen (and
     * whether that's allowed), where it was called from, and whether to start listening, typing or sending
     * a prompt.
     */
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (Watch.isWatch(this)) { // the sheet doesn't fit there: the assistant button and notifications go to her own screen
            startActivity(WatchActivity.intent(this, intent.getStringExtra(EXTRA_ANNOUNCE)?.takeIf { intent.getStringExtra(EXTRA_KEY) == Prefs.launchKey(this) }))
            finish()
            return
        }
        if (HomeAssistant.from(this) == null) {
            startActivity(Intent(this, SettingsActivity::class.java))
            finish()
            return
        }
        startTalking = wantsTalk(intent)
        from = fromOf(intent)

        // Over the lock screen only if you turned it on; otherwise Android asks you to unlock first.
        if (Prefs.lockScreen(this) && intent.action != Intent.ACTION_SEND) setShowWhenLocked(true)
        locked.value = Prefs.lockScreen(this) && keyguard.isKeyguardLocked

        // Shared text only fills the box. A prompt is sent automatically only with Lena's own key.
        val shared = if (intent.action == Intent.ACTION_SEND) {
            listOfNotNull(intent.getStringExtra(Intent.EXTRA_SUBJECT), intent.getStringExtra(Intent.EXTRA_TEXT))
                .distinct().joinToString("\n").trim()
        } else ""
        val auto = intent.getStringExtra(EXTRA_PROMPT)
            ?.takeIf { intent.getStringExtra(EXTRA_KEY) == Prefs.launchKey(this) }
        val announcement = intent.getStringExtra(EXTRA_ANNOUNCE)
            ?.takeIf { intent.getStringExtra(EXTRA_KEY) == Prefs.launchKey(this) }
            ?.let { it to intent.getBooleanExtra(EXTRA_LISTEN, false) }

        // A game from before: it shows again once Home Assistant says that it's still on (see Sheet).
        wasPlaying = Games.now.value != null
        Games.update(null)

        style = Prefs.askStyle(this)
        // The orb blurs whatever's behind it, where the phone supports it (Android 12; otherwise it just darkens).
        if (style == AskStyle.ORB && android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.S) {
            window.addFlags(WindowManager.LayoutParams.FLAG_BLUR_BEHIND)
            window.attributes = window.attributes.also { it.blurBehindRadius = 64 }
        }
        // On the wall display the screen never goes dark, the sheet included.
        if (DashboardActivity.isHomeScreen(this)) WallDisplay.keepScreenOn(this, true)
        enableEdgeToEdge()
        setContent { LenaTheme { Sheet(shared, auto, announcement) } }
    }

    /**
     * Whether this intent should start listening straight away: Talk to Lena, or the assistant gesture. The keyboard is
     * a tap away on the sheet.
     */
    private fun wantsTalk(i: Intent) = i.action == ACTION_TALK || i.action == Intent.ACTION_ASSIST

    /**
     * Called again while already open (the gesture twice, the wake word): listen again rather than open a
     * second sheet.
     */
    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        fromOf(intent)?.let { from = it }
        if (intent.getBooleanExtra(EXTRA_STORY, false)) return // the sheet sees it waiting
        // An announcement or a reminder while the sheet is open: said once she's free (see Sheet).
        intent.getStringExtra(EXTRA_ANNOUNCE)?.takeIf { intent.getStringExtra(EXTRA_KEY) == Prefs.launchKey(this) }?.let {
            incoming.value = it to intent.getBooleanExtra(EXTRA_LISTEN, false)
            return
        }
        if (wantsTalk(intent)) restart.intValue++
    }

    /** An announcement that arrived while the sheet was already open, waiting for her to be free. */
    private val incoming = mutableStateOf<Pair<String, Boolean>?>(null)

    /** Unlocked while the sheet was open: the private lock-screen mode ends. */
    override fun onResume() {
        super.onResume()
        if (locked.value) locked.value = keyguard.isKeyguardLocked
    }

    /** Runs [action] now, or once you've unlocked the phone if the sheet is on the lock screen. */
    private fun unlockThen(action: () -> Unit) {
        if (!keyguard.isKeyguardLocked) return action()
        keyguard.requestDismissKeyguard(this, object : KeyguardManager.KeyguardDismissCallback() {
            /** Unlocked: leave the lock-screen mode and carry on with what was asked. */
            override fun onDismissSucceeded() {
                locked.value = false
                action()
            }
        })
    }

    /**
     * Whoever Hearing you names: Home Assistant's speech-to-text (her pipeline's) or the phone's
     * recognizer. When the phone's recognizer isn't there, Home Assistant's.
     */
    private fun newEar(): Ear {
        val ha = HomeAssistant.from(this)
        return when (Prefs.hearing(this)) {
            Hearing.HOME_ASSISTANT -> if (ha != null) HaEar(this, ha, Room.hearing(this)) else PhoneEar(this)
            Hearing.PHONE -> if (PhoneEar.available(this)) PhoneEar(this) else otherEar() ?: PhoneEar(this)
        }
    }

    /** Another way of hearing when the phone can't: Home Assistant's speech-to-text. */
    private fun otherEar(): Ear? = HomeAssistant.from(this)?.let { HaEar(this, it, Room.hearing(this)) }

    /**
     * Home Assistant's voice where Settings says she speaks: on this device or on a speaker, or none when replies
     * aren't read aloud. Without Home Assistant, the phone's own voice.
     */
    private fun newMouth(): Mouth? {
        val ha = HomeAssistant.from(this)
        return when {
            Prefs.speaking(this) == Speaking.OFF -> null
            ha == null -> PhoneMouth(this)
            Room.speaksThroughSpeaker(this) -> Room.voiceSpeaker(this).let { HaSpeakerMouth(ha, it, Room.voice(this)) { KnownRoom.volumeNow(this, it) } }
            else -> HaMouth(ha, Room.voice(this))
        }
    }

    /** The story being told on the sheet, so it's known to have ended when the sheet closes. */
    private var telling: Teller? = null
        set(value) {
            field = value
            Storytime.telling = value?.id
        }

    override fun onStart() {
        super.onStart()
        Storytime.sheets++
    }

    /** Leaving: the sheet closes. */
    override fun onStop() {
        super.onStop()
        Storytime.sheets--
        if (!isChangingConfigurations) finish()
    }

    /**
     * Frees the microphone and the voice, and stops counting as busy. The end of a conversation counts as
     * a touch, so the wall display's screensaver doesn't come on the moment she's done.
     */
    override fun onDestroy() {
        telling?.let {
            Storytime.ended(this, it, "closed")
            telling = null
        }
        MicRelay.drop()
        Busy.set(this, false)
        DisplayPhase.set(this, DisplayPhase.Phase.IDLE)
        WallDisplay.waitAgain()
        ear?.release()
        mouth?.release()
        super.onDestroy()
    }

    /**
     * The conversation: everything the sheet does (listening, sending, speaking, follow-ups, closing by
     * itself on a wall screen), drawn by whichever look is chosen.
     */
    @Composable
    private fun Sheet(initial: String, autoPrompt: String?, announcement: Pair<String, Boolean>? = null) {
        val scope = rememberCoroutineScope()
        val view = LocalView.current
        var typing by remember { mutableStateOf(!startTalking) }
        var text by remember { mutableStateOf(initial) }
        val turns = remember { mutableStateListOf<Turn>() }
        var phase by remember { mutableStateOf(Phase.IDLE) }
        // Keep the screen on while she listens, thinks or speaks, so a long question isn't cut off, and tell
        // the wall display's timers she's busy, so they don't count that time as no one being around.
        SideEffect {
            view.keepScreenOn = phase != Phase.IDLE
            Busy.set(this@AskActivity, phase != Phase.IDLE)
            // And Home Assistant: the display's Assist satellite shows it (a light can pulse while she thinks).
            DisplayPhase.set(this@AskActivity, when (phase) {
                Phase.IDLE -> DisplayPhase.Phase.IDLE
                Phase.LISTENING -> DisplayPhase.Phase.LISTENING
                Phase.THINKING -> DisplayPhase.Phase.PROCESSING
                Phase.SPEAKING -> DisplayPhase.Phase.RESPONDING
            })
            if (phase == Phase.THINKING) WallDisplay.touched() // someone asked her something here
        }
        var heard by remember { mutableStateOf("") }
        var level by remember { mutableStateOf(0f) }
        var note by remember { mutableStateOf<String?>(null) }
        var feelings by remember { mutableStateOf<Feelings?>(null) }
        val house = remember { HomeAssistant.from(this) }
        var job by remember { mutableStateOf<Job?>(null) }
        val prompts = remember { Prefs.quickPrompts(this) }
        val startedForStory = remember { intent.getBooleanExtra(EXTRA_STORY, false) }
        // Locked: a fresh, private conversation; the ongoing one (and its history) stays hidden.
        val startedLocked = remember { locked.value }
        // Unlocked, talking to Lena continues the ongoing Assist conversation.
        val ongoing = !startedLocked
        val focus = remember { FocusRequester() }
        val scroll = rememberScrollState()

        // Cutting in: how much of her answer has been heard, and what's needed to stop it or go on with it.
        val speech = remember { Speech(SystemClock::elapsedRealtime) }
        var asking by remember { mutableStateOf<Job?>(null) } // her answer being asked for and written
        var answering by remember { mutableStateOf<Answering?>(null) } // her answer being spoken
        var inConversation by remember { mutableStateOf(false) } // that answer is Assist's, in the ongoing conversation
        var cutting by remember { mutableStateOf<CompletableDeferred<Unit>?>(null) } // you may be cutting in; done if you didn't

        // Showing her something ([Showing]): the camera is open while there's a picture to come.
        var showing by remember { mutableStateOf<CompletableDeferred<Seen>?>(null) }
        var allowing by remember { mutableStateOf<CompletableDeferred<Boolean>?>(null) } // Android is asking about the camera
        val cameraPermission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { allowing?.complete(it) }

        /** Opens the camera over the sheet for one picture, once Android lets Lena use it (it asks the first time). */
        suspend fun show(): Seen {
            if (checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
                val allowed = CompletableDeferred<Boolean>().also { allowing = it }
                cameraPermission.launch(Manifest.permission.CAMERA)
                if (!allowed.await()) return Seen.notAllowed()
            }
            val shown = CompletableDeferred<Seen>().also { showing = it }
            try {
                return shown.await()
            } finally {
                showing = null
                WallDisplay.touched() // you were there just now: the sheet stays for her answer
            }
        }

        // A story ([Teller]) and what's been asked in the middle of it: it goes on once that's answered.
        var story by remember { mutableStateOf<Teller?>(null) }
        var page by remember { mutableStateOf<Page.Paragraph?>(null) } // the paragraph she's telling, for the screen
        var paused by remember { mutableStateOf(false) }
        var dark by remember { mutableStateOf(false) } // a bedtime story is over: only black, until the sheet closes
        var syncing by remember { mutableStateOf<Job?>(null) } // finding out whether her answer started a story or a game

        // A game on this display ([Games]): she listens again after each answer, and what's said goes to the game.
        val game by Games.now.collectAsState()

        lateinit var listen: (followUp: Boolean) -> Unit
        lateinit var tellStory: () -> Unit

        // Called from a wall screen: when the conversation's over, she goes back to it by herself.
        val handsFree = from != null
        var closer by remember { mutableStateOf<Job?>(null) }
        /**
         * On a wall screen only: closes the sheet and goes back after [ms], unless something happens first
         * (a touch, or her listening or speaking again).
         */
        fun closeAfter(ms: Long) {
            if (!handsFree) return
            closer?.cancel()
            closer = scope.launch {
                delay(ms)
                Logs.i("Ask", "Conversation over; back to the ${from?.name?.lowercase()}")
                goBack()
            }
        }
        LaunchedEffect(phase) { if (phase != Phase.IDLE) closer?.cancel() }

        // On the wall display the sheet never stays up by itself: once no one has touched any Lena screen
        // for a minute and she's not listening, thinking or speaking, it goes back (a touch used to stop it
        // closing for good). And if she's been stuck listening, thinking or speaking far longer than she
        // ever should (a voice or a reply that never ends), it gives up and goes back too.
        val wall = remember { handsFree || DashboardActivity.isHomeScreen(this@AskActivity) }
        LaunchedEffect(Unit) {
            if (!wall) return@LaunchedEffect
            var seen = phase
            var since = SystemClock.elapsedRealtime()
            while (true) {
                delay(2_000)
                val now = SystemClock.elapsedRealtime()
                // Showing her something takes as long as it takes, and so does a story.
                if (phase != seen || showing != null || (story != null && phase == Phase.SPEAKING)) {
                    seen = phase
                    since = now
                }
                val stuckAfter = when (phase) {
                    Phase.LISTENING -> STUCK_LISTENING_MS
                    Phase.SPEAKING -> STUCK_SPEAKING_MS
                    Phase.THINKING -> STUCK_THINKING_MS
                    Phase.IDLE -> null
                }
                if (stuckAfter != null && now - since > stuckAfter) {
                    Logs.w("Ask", "Stuck ${phase.name.lowercase()} for ${(now - since) / 1000} s; closing the sheet")
                    job?.cancel()
                    goBack()
                    break
                }
                val patience = if (story != null) PAUSED_STORY_MS else if (Games.on != null) Game.WAITS_MS else IDLE_CLOSE_MS
                if (phase == Phase.IDLE && !dark && WallDisplay.idleMillis() > patience && !WallDisplay.typing(this@AskActivity)) {
                    Logs.i("Ask", "Left alone; closing the sheet")
                    goBack()
                    break
                }
            }
        }
        DisposableEffect(Unit) {
            onTouch = { closer?.cancel() }
            onDispose { onTouch = null }
        }

        /**
         * Whether to listen again after her answer, by the Keep listening setting: always, only after a
         * question, or never.
         */
        fun listenAgainAfter(answer: String): Boolean = when (Prefs.followUp(this@AskActivity)) {
            FollowUp.ALWAYS -> true
            FollowUp.QUESTIONS -> answer.trimEnd().endsWith("?") || Games.on != null
            FollowUp.OFF -> false
        }

        /**
         * She's said her whole [answer]: listens again, or closes after [stays]. In the middle of a story it goes on
         * instead, unless she asked something; and when what she answered was that she'll tell one, it begins. In a
         * game she listens again after anything, an announcement too, and one that's waiting comes between two turns.
         */
        suspend fun afterAnswer(answer: String, listenAfter: Boolean?, stays: Long) {
            withTimeoutOrNull(3_000) { syncing?.join() }
            // With several people it doesn't end after each answer, unless she's set to never listen again.
            val several = if (listenAfter == null && Prefs.followUp(this@AskActivity) != FollowUp.OFF) VoiceId.together.listensOn(answer) else null
            val asks = listenAfter?.takeIf { it || Games.on == null } ?: listenAgainAfter(answer)
            val again = several ?: (answer.isNotBlank() && asks)
            when {
                Games.on != null && incoming.value != null -> phase = Phase.IDLE
                Storytime.waiting.value != null || Calls.waiting.value != null -> phase = Phase.IDLE
                story != null && !paused && !(again && answer.trimEnd().endsWith("?")) -> {
                    delay(700)
                    tellStory()
                }
                again -> listen(true)
                else -> {
                    phase = Phase.IDLE
                    // A paused one waits on the screen, and so does a game, or for a moment how it ended.
                    if (story == null) closeAfter(if (Games.now.value == null) stays else maxOf(stays, if (Games.on != null) Game.WAITS_MS else 15_000L))
                }
            }
        }

        /**
         * Speaks with [voice] ([speak] says what), then listens again or (on a wall screen) closes after a
         * moment, by her whole [answer]: while she speaks a reply that's still being written ([askSpeaking])
         * it isn't finished yet, so it's waited for before deciding. If your Home Assistant's voice fails, the
         * phone's voice says what's left of the answer and takes over for the rest of the sheet. [resuming]: she
         * goes on with the answer she stopped for someone who wasn't cutting in after all ([cutIn]).
         */
        fun speakThen(voice: Mouth, answer: Deferred<String>, listenAfter: Boolean?, resuming: Boolean = false, speak: suspend (Mouth) -> Unit) {
            // Her whole answer, or "" if asking failed (send() then says why).
            suspend fun whole(): String = try {
                Markdown.plain(answer.await())
            } catch (c: CancellationException) {
                throw c
            } catch (e: Exception) {
                ""
            }
            phase = Phase.SPEAKING
            voice.manner = null
            voice.withFeeling = true
            voice.hush(false)
            voice.onPiece = speech::starts
            answering = Answering(voice, answer, listenAfter)
            if (resuming) speech.resumes() else speech.begins()
            job = scope.launch {
                try {
                    withSpeechFocus(this@AskActivity) { speak(voice) }
                } catch (c: CancellationException) {
                    throw c
                } catch (e: Exception) {
                    // Home Assistant's voice or speaker failed (no text-to-speech engine set, the speaker
                    // off): use the phone's.
                    val fallback = voice is HaMouth || voice is HaSpeakerMouth
                    Logs.w("Voice", "Couldn't speak with ${if (fallback) "${if (voice is HaMouth) "Home Assistant's voice" else "the Home Assistant speaker"}; trying the phone's" else "the phone's voice"}", e)
                    if (fallback) {
                        val left = speech.rest(whole())
                        runCatching {
                            val phone = PhoneMouth(this@AskActivity).also { mouth = it; it.onPiece = speech::starts }
                            answering = Answering(phone, answer, listenAfter)
                            speech.resumes()
                            withSpeechFocus(this@AskActivity) { phone.say(left) }
                        }
                    }
                }
                val plain = whole()
                speech.finishes()
                afterAnswer(plain, listenAfter, 5_000)
            }
        }

        /**
         * Reads the answer aloud, then listens again or (on a wall screen) closes after a moment. If your
         * Home Assistant's voice fails, the phone's voice takes over for the rest of the sheet.
         */
        fun speakThenMaybeListen(answer: String, listenAfter: Boolean? = null) {
            val voice = mouth ?: newMouth().also { mouth = it }
            val plain = Markdown.plain(answer)
            if (voice == null || plain.isBlank()) {
                // Not read aloud: time to read it first.
                job = scope.launch { afterAnswer(plain, listenAfter, (4_000L + plain.length * 50L).coerceAtMost(30_000L)) }
                return
            }
            speakThen(voice, CompletableDeferred(answer), listenAfter) { it.say(Markdown.spoken(answer)) }
        }

        /**
         * Asks Home Assistant's Assist (her agent) and returns its answer. It continues the ongoing Assist
         * conversation, except from the lock screen.
         */
        suspend fun askAssist(question: String): String = AssistChat.ask(this@AskActivity, question, conversation = ongoing)

        /**
         * Asks Assist about a spoken [turn] and speaks her answer while it's still being written
         * ([AssistChat.askStreaming]): the sheet shows it as it comes, and she starts speaking once her first
         * sentence is done ([Sentences]) instead of after the whole reply. Returns her answer, and whether
         * it's already being spoken; when it isn't (a short answer, an agent that doesn't stream, speaking
         * off), send() speaks it as before.
         */
        suspend fun askSpeaking(turn: Turn): Pair<String, Boolean> {
            if (VoiceId.tell(this@AskActivity, spoken = true) && ongoing) AssistChat.someoneElse(this@AskActivity)
            if (VoiceId.together.now) turn.by = VoiceId.asked
            val voice = mouth ?: newMouth().also { mouth = it }
            if (voice == null) return askAssist(turn.question) to false
            val pieces = Channel<String>(Channel.UNLIMITED)
            val whole = CompletableDeferred<String>()
            var started = false
            val sentences = Sentences { piece ->
                val said = Markdown.spoken(piece)
                if (said.isNotBlank()) {
                    pieces.trySend(said)
                    if (!started && cutting == null) {
                        started = true
                        speakThen(voice, whole, null) { it.sayAsWritten(pieces) }
                    }
                }
            }
            val written = StringBuilder()
            try {
                val answer = AssistChat.askStreaming(this@AskActivity, turn.question, conversation = ongoing) { text ->
                    written.append(text)
                    if (Games.on != null && Game.maybeNothing(written.toString())) return@askStreaming
                    turn.answer = written.toString()
                    sentences.add(text)
                }
                if (started) sentences.finish()
                whole.complete(answer)
                return answer to started
            } catch (e: Exception) {
                whole.complete("") // she stops after what she's said; send() says what went wrong
                throw e
            } finally {
                pieces.close()
            }
        }

        /**
         * Runs [block], and when you may be cutting in as it ends ([cutIn]), waits until that's settled before its
         * answer or its error counts: if you did, this never returns, as the question is dropped.
         */
        suspend fun <T> unlessCutIn(block: suspend () -> T): T = try {
            block()
        } finally {
            cutting?.await()
        }

        /**
         * Sends a question to her through Assist, then speaks the answer if you spoke. Timers and alarms are hers ([Commands]) and never leave the device. Errors
         * become a short note on the sheet rather than a crash.
         */
        fun send(q: String, spoken: Boolean) {
            if (q.isBlank()) return
            if (locked.value) {
                // Assist can switch things in your home (locks, doors, alarms), so it isn't asked from the
                // lock screen: unlock first, then it's sent.
                note = "Unlock your phone to ask Assist."
                unlockThen {
                    // Already unlocked (unlockThen runs it straight away): leave the lock-screen mode here too.
                    locked.value = false
                    send(q, spoken)
                }
                return
            }
            val turn = Turn(q.trim())
            turns += turn
            text = ""
            note = null
            phase = Phase.THINKING
            job?.cancel()
            val before = asking
            speech.begins()
            answering = null
            inConversation = false
            asking = scope.launch {
                // Dropped by a newer question: Home Assistant answers one at a time in a conversation.
                before?.cancelAndJoin()
                var alreadySpeaking = false // her answer is being spoken as it's written (askSpeaking)
                try {
                    // Her own timers and alarms ("set a 10 minute timer") are answered here, at once and
                    // without a connection; everything else goes to Assist.
                    val own = Commands.handle(this@AskActivity, turn.question, timersHere = Room.info(this@AskActivity).value?.satellite == null)
                    if (own != null) {
                        turn.answer = own
                    } else {
                        // Joins the check started when the sheet opened (or makes one if that was a while ago).
                        unlessCutIn { Connections.ensure(this@AskActivity) }
                        inConversation = ongoing
                        working = true
                        // Should she want to see what you're holding, the camera opens while the question is.
                        Showing.during(this@AskActivity, this, ::show) {
                            if (spoken) {
                                val (answer, speaking) = unlessCutIn { askSpeaking(turn) }
                                turn.answer = answer
                                alreadySpeaking = speaking
                            } else {
                                VoiceId.tell(this@AskActivity, spoken = false)
                                turn.answer = askAssist(turn.question)
                            }
                        }
                    }
                    if (spoken && Game.wasNothing(turn.answer)) {
                        // They were talking among themselves: not a word about it, and on with the game.
                        turns -= turn
                        working = false
                        if (Games.on != null && Prefs.followUp(this@AskActivity) != FollowUp.OFF) listen(true) else phase = Phase.IDLE
                        return@launch
                    }
                    turn.done = true
                    working = false
                    // It wasn't for her, so it doesn't stay on the screen either.
                    if (spoken && turn.answer.isBlank() && VoiceId.together.now) turns -= turn
                    // Her tools may have just set a timer or a reminder for this display: collect it now.
                    if (own == null) syncing = scope.launch { DisplaySync.now(this@AskActivity) }
                    // She may have reacted to what you said; show how she feels now.
                    if (house != null) scope.launch {
                        feelings = runCatching { house.feelings() }.getOrNull() ?: feelings
                        if (Prefs.widgetMood(this@AskActivity)) runCatching { LenaWidget().updateAll(this@AskActivity) }
                    }
                    if (!spoken) phase = Phase.IDLE else if (!alreadySpeaking) speakThenMaybeListen(turn.answer)
                } catch (e: CancellationException) {
                    throw e
                } catch (e: HaAuthException) {
                    note = e.explained("Home Assistant didn't accept Lena's token. Check Settings → Home Assistant.")
                    phase = Phase.IDLE
                } catch (e: IllegalStateException) {
                    Logs.w("Ask", "Couldn't ask", e)
                    note = e.message
                    phase = Phase.IDLE
                } catch (e: Exception) {
                    Logs.e("Ask", "Couldn't get an answer", e)
                    if (phase == Phase.THINKING) {
                        note = "Couldn't reach Home Assistant."
                        phase = Phase.IDLE
                        closeAfter(8_000)
                    }
                } finally {
                    working = false
                }
            }
            job = asking
        }

        val micPermission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
            if (granted) listen(false) else {
                note = "Lena needs the microphone to hear you."
                typing = true
            }
        }

        // Home Assistant's speech-to-text, for when the phone's recognizer can't listen this time.
        suspend fun hearViaServer(patience: Long, onPartial: (String) -> Unit, onLevel: (Float) -> Unit): String {
            val other = otherEar() ?: return ""
            return try {
                other.also { fallbackEar = it; it.patienceMs = patience }.listen(onPartial, onLevel)
            } catch (c: CancellationException) {
                throw c
            } catch (e: Exception) {
                Logs.w("Voice", "Hearing through Home Assistant failed", e)
                note = "Couldn't hear you: Home Assistant's speech-to-text didn't answer. Check Settings → Voice assistants there."
                ""
            }
        }

        /**
         * Listens once and returns what you said. Falls back to Home Assistant's speech-to-text when the
         * phone's recognizer is still downloading or can't listen, and turns every failure into a note. Waits
         * [patience] ms for you to start.
         */
        suspend fun hear(patience: Long = PATIENCE_MS): String {
            val onPartial = { t: String -> heard = t }
            val onLevel = { l: Float -> level = l }
            // Opened by her name: the wake word passes its microphone on ([MicRelay]), so she listens at
            // once. Otherwise wait for any wake word to let go of the microphone first.
            if (!MicRelay.waiting()) withTimeoutOrNull(1_000) {
                while (WakeListener.micsOpen > 0) delay(50)
            }
            val e = ear ?: newEar().also { ear = it }
            e.patienceMs = patience
            return try {
                e.listen(onPartial, onLevel)
            } catch (c: CancellationException) {
                throw c
            } catch (_: EarUnavailable) {
                // The phone's speech model is still downloading: use Home Assistant's meanwhile.
                e.release()
                val other = otherEar()
                if (other == null) {
                    ear = null
                    note = "The phone's speech model is downloading. Try again in a minute."
                    ""
                } else {
                    ear = other
                    note = "The phone's speech model is downloading; using Home Assistant for now."
                    hearViaServer(patience, onPartial, onLevel)
                }
            } catch (err: EarError) {
                Logs.w("Voice", "The phone couldn't listen: ${err.describe()}")
                if (err.code == android.speech.SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS) {
                    note = "Lena needs the microphone to hear you."
                    ""
                } else {
                    // Never got ready, even after starting afresh: some tablets' recognizers never answer.
                    // Hear another way from now on (for a day), starting with this time.
                    if (err.code == android.speech.SpeechRecognizer.ERROR_SERVER_DISCONNECTED) {
                        PhoneEar.markUnreliable(this@AskActivity)
                        otherEar()?.let { e.release(); ear = it }
                    }
                    // The phone couldn't listen this time; Home Assistant can.
                    hearViaServer(patience, onPartial, onLevel).also {
                        if (it.isBlank() && note == null) note = "Couldn't hear you (${err.describe()})."
                    }
                }
            } catch (e: HaAuthException) {
                note = e.explained("Home Assistant didn't accept Lena's token. Check Settings → Home Assistant.")
                ""
            } catch (e: Exception) {
                Logs.w("Voice", "Listening failed", e)
                note = "Couldn't hear you: Home Assistant's speech-to-text didn't answer. Check Settings → Voice assistants there."
                ""
            }
        }

        /** The story ended as [over] says: a bedtime one leaves the room dark. */
        fun storyOver(over: Page.Over) {
            val bedtime = story?.bedtime == true
            story = null
            telling = null
            page = null
            paused = false
            phase = Phase.IDLE
            Logs.i("Ask", "The story is over (${over.why})")
            when {
                over.why == "failed" -> speakThenMaybeListen("Nothing good is coming to me right now. Ask me again in a bit.", listenAfter = false)
                bedtime -> {
                    // Somebody's asleep here, or nearly: nothing bright from now on. The black screen stays until a wall
                    // display's screensaver covers it, or a phone goes to sleep by itself; then the sheet closes.
                    dark = true
                    Loudness.roomWantsQuiet = true // the next sync says so too
                    if (wall) startActivity(DisplayActivity.intent(this@AskActivity, screensaver = true))
                }
                else -> closeAfter(3_000)
            }
        }

        /** Stops telling, keeping where she was: the words she was in the middle of come again. */
        fun holdStory() {
            val teller = story ?: return
            if (answering == null && phase == Phase.SPEAKING) {
                teller.stoppedWith(speech.rest(VoiceSounds.without(teller.telling)))
            }
            job?.cancel()
            mouth?.stop()
        }

        /** Someone has had enough of the story, or is off to sleep ([goodnight]). */
        fun stopStory(goodnight: Boolean = false) {
            val teller = story ?: return
            holdStory()
            Storytime.ended(this@AskActivity, teller, "stopped")
            val voice = mouth
            if (!goodnight || voice == null) return storyOver(Page.Over("stopped"))
            phase = Phase.SPEAKING
            job = scope.launch {
                runCatching { withSpeechFocus(this@AskActivity) { voice.say("Goodnight. The rest will keep.") } }
                    .onFailure { if (it is CancellationException) throw it }
                storyOver(Page.Over("stopped"))
            }
        }

        /** She waits until someone taps Go on, or calls her and says so. */
        fun pauseStory() {
            val teller = story ?: return
            holdStory()
            paused = true
            phase = Phase.IDLE
            Storytime.ended(this@AskActivity, teller, null)
        }

        /**
         * What was [said] in the middle of a story, when she needn't think about it: nothing at all, "go on", "wait",
         * "stop". False for anything she should answer.
         */
        fun midStory(said: String): Boolean {
            when (StoryWord.of(said)) {
                StoryWord.STOP -> stopStory(goodnight = "night" in said.lowercase())
                StoryWord.PAUSE -> pauseStory()
                StoryWord.GO_ON -> tellStory()
                null -> if (said.isBlank()) tellStory() else if (isGoodbye(said)) stopStory() else return false
            }
            return true
        }

        tellStory = tell@{
            val teller = story ?: return@tell
            job?.cancel()
            paused = false
            answering = null
            inConversation = false
            note = null
            heard = ""
            phase = Phase.SPEAKING
            job = scope.launch {
                val over = try {
                    withSpeechFocus(this@AskActivity) { teller.tell() }
                } catch (e: CancellationException) {
                    throw e
                } catch (e: Exception) {
                    Logs.w("Voice", "Couldn't go on with the story: this device has no voice that works", e)
                    Storytime.ended(this@AskActivity, teller, "closed")
                    Page.Over(Teller.LOST)
                }
                speech.finishes()
                storyOver(over)
            }
        }

        /** Says a paragraph of the story, or the [rest] of one, with the phone's voice when Home Assistant's fails. */
        suspend fun sayParagraph(rest: String, now: Page.Paragraph) {
            page = now
            val voice = mouth ?: newMouth()?.also { mouth = it } ?: return
            /** As the story wants it said, told to [speech] piece by piece. */
            fun Mouth.ready() = apply {
                manner = now.manner
                withFeeling = true
                hush(false)
                onPiece = speech::starts
            }
            speech.begins()
            // The sheet's answers sync it; in a long story this does, so an announcement for this room still comes.
            scope.launch { DisplaySync.now(this@AskActivity) }
            try {
                voice.ready().say(rest)
            } catch (c: CancellationException) {
                throw c
            } catch (e: Exception) {
                if (voice is PhoneMouth) throw e
                Logs.w("Voice", "Couldn't tell the story with Home Assistant's voice; going on with the phone's", e)
                val phone = PhoneMouth(this@AskActivity).also { mouth = it }
                val left = speech.rest(VoiceSounds.without(rest))
                speech.resumes()
                phone.ready().say(left)
            }
            speech.finishes()
        }

        /** An announcement for this room that came during the story: said between two paragraphs. */
        suspend fun sayIncoming() {
            val (message, _) = incoming.value ?: return
            incoming.value = null
            mouth?.let {
                it.manner = null
                try {
                    it.say(message)
                } catch (e: CancellationException) {
                    throw e
                } catch (e: Exception) {
                    Logs.w("Voice", "Couldn't say an announcement in the middle of a story", e)
                }
                delay(800)
            }
        }

        // A call she was asked for: its own screen takes over once she's said that she's calling.
        val calling by Calls.waiting.collectAsState()
        LaunchedEffect(calling, phase) {
            val next = calling ?: return@LaunchedEffect
            if (phase != Phase.IDLE) return@LaunchedEffect
            Calls.waiting.value = null
            startActivity(CallActivity.calling(this@AskActivity, next))
            finish()
        }

        // A story to tell: her answer started it, or it was asked for from another room.
        val waiting by Storytime.waiting.collectAsState()
        LaunchedEffect(waiting, phase) {
            val next = waiting ?: return@LaunchedEffect
            if (phase != Phase.IDLE || house == null) return@LaunchedEffect
            Storytime.waiting.value = null
            typing = false
            dark = false
            closer?.cancel()
            val display = Room.id(this@AskActivity)
            page = null
            story = Teller(
                next.id, next.told, next.bedtime,
                fetch = { want, said -> house.storyParagraph(display, next.id, want, said) },
                prepare = { ahead ->
                    // A sound that couldn't be made ahead is made, or fails, when it's its turn.
                    runCatching { mouth?.prepare(ahead.text, ahead.manner) }.onFailure { if (it is CancellationException) throw it }
                },
                say = ::sayParagraph,
                between = ::sayIncoming,
            ).also { telling = it }
            tellStory()
        }
        // Whatever happened to a question in the middle of it (no answer, no network), the story goes on by itself.
        LaunchedEffect(story, phase, paused) {
            if (story == null || paused || phase != Phase.IDLE || waiting != null) return@LaunchedEffect
            delay(4_000)
            tellStory()
        }

        listen = listen@{ followUp ->
            if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
                micPermission.launch(Manifest.permission.RECORD_AUDIO)
                return@listen
            }
            job?.cancel()
            mouth?.stop()
            typing = false
            note = null
            heard = ""
            level = 0f
            phase = Phase.LISTENING
            view.performHapticFeedback(HapticFeedbackConstants.GESTURE_START)
            job = scope.launch {
                // After Lena speaks, a short pause so the mic doesn't catch the end of her voice.
                if (followUp) delay(350)
                val said = hear(Games.on?.patienceMs ?: PATIENCE_MS)
                level = 0f
                if (story != null && midStory(said)) return@launch
                if (said.isBlank()) {
                    phase = Phase.IDLE
                    // Saying nothing after a reply just ends the conversation; no warning.
                    if (note == null && !followUp) note = "Didn't catch that."
                    // From a wall screen, silence means you're done: back to it. In a game somebody may be thinking.
                    if (Games.on != null) {
                        note = null
                        WallDisplay.touched()
                        closeAfter(Game.WAITS_MS)
                    } else closeAfter(if (note != null && !followUp) 2_000 else 300)
                } else if (isGoodbye(said) && Games.on == null) { // in a game it's how that ends, or an answer
                    Logs.i("Ask", "Heard a goodbye; closing")
                    view.performHapticFeedback(HapticFeedbackConstants.CONFIRM)
                    phase = Phase.IDLE
                    goBack()
                } else {
                    heard = said
                    view.performHapticFeedback(HapticFeedbackConstants.CONFIRM)
                    send(said, spoken = true)
                }
            }
        }

        /**
         * You cut in ([CutInListener]): she stops at once and listens. What you say is your next question, asked
         * once Home Assistant knows how much of her answer you heard. If nobody was talking to her after all
         * (nothing said, or it was her own voice), she goes on from the piece she was in the middle of, or with
         * thinking about your question, which was never dropped.
         */
        fun cutIn(byTalking: Boolean) {
            val stopped = answering
            val speaking = phase == Phase.SPEAKING
            if (story != null && stopped == null && speaking) holdStory()
            if (!speaking && phase != Phase.THINKING) {
                MicRelay.drop()
                return
            }
            val untilHere = speech.heard()
            val settled = CompletableDeferred<Unit>()
            cutting = settled
            if (speaking) {
                job?.cancel()
                stopped?.voice?.stop()
            }
            note = null
            heard = ""
            level = 0f
            phase = Phase.LISTENING
            view.performHapticFeedback(HapticFeedbackConstants.GESTURE_START)
            job = scope.launch {
                val said = hear(if (byTalking) CUT_IN_TALKING_MS else CUT_IN_NAME_MS)
                level = 0f
                if (story != null) {
                    val meant = if (Words.isEcho(said, speech.soFar())) "" else said
                    // Nobody after all: the story goes on, or first what she was answering or thinking about.
                    if ((meant.isNotBlank() || (speaking && stopped == null)) && midStory(meant)) {
                        cutting = null
                        settled.complete(Unit)
                        return@launch
                    }
                }
                when {
                    said.isBlank() || Words.isEcho(said, speech.soFar()) -> {
                        Logs.i("Ask", "Nobody was cutting in; she goes on")
                        heard = ""
                        cutting = null
                        if (speaking && stopped != null) {
                            speakThen(stopped.voice, stopped.whole, stopped.listenAfter, resuming = true) {
                                it.say(speech.rest(Markdown.plain(stopped.whole.await())))
                            }
                        } else {
                            phase = Phase.THINKING
                            job = asking
                        }
                        settled.complete(Unit)
                    }
                    isGoodbye(said) && Games.on == null -> {
                        Logs.i("Ask", "Heard a goodbye; closing")
                        view.performHapticFeedback(HapticFeedbackConstants.CONFIRM)
                        asking?.cancel()
                        phase = Phase.IDLE
                        goBack()
                    }
                    else -> {
                        heard = said
                        view.performHapticFeedback(HapticFeedbackConstants.CONFIRM)
                        phase = Phase.THINKING
                        asking?.cancelAndJoin()
                        if (inConversation) AssistChat.cutIn(this@AskActivity, untilHere)
                        cutting = null
                        send(said, spoken = true)
                    }
                }
            }
        }

        // While she thinks about something you said, or speaks, you can cut in, or stop her with "stop".
        // Not while the camera's open: what you say to someone beside you as you hold something up isn't for her.
        val hers = showing == null && (phase == Phase.SPEAKING || (phase == Phase.THINKING && !typing))
        val speaker = remember(hers, answering, mouth) {
            if (hers) answering?.voice ?: mouth ?: newMouth().also { mouth = it } else null
        }
        DisposableEffect(hers, speaker) {
            val listener = if (hers && CutInListener.wanted(this@AskActivity)) CutInListener(
                this@AskActivity, Prefs.cuttingIn(this@AskActivity), handheld = !wall, player = speaker?.player, elsewhere = speaker?.elsewhere,
                saying = speech::saying,
                onSomeone = { on -> mouth?.hush(on) },
                onCutIn = { byTalking -> cutIn(byTalking) },
                onStop = {
                    if (phase == Phase.SPEAKING && story != null) {
                        Logs.i("Ask", "Heard “stop”; the story stops")
                        stopStory()
                    } else if (phase == Phase.SPEAKING && Games.on != null) {
                        Logs.i("Ask", "Heard “stop”; the game stops")
                        mouth?.stop()
                        send(STOP_GAME, spoken = true)
                    } else if (phase == Phase.SPEAKING) {
                        Logs.i("Ask", "Heard “stop”; she stops speaking")
                        job?.cancel()
                        mouth?.stop()
                        phase = Phase.IDLE
                        closeAfter(3_000)
                    }
                },
            ).also { it.start() } else null
            onDispose { listener?.stop() }
        }

        /** The big button: stop listening and send, stop her speaking, or start listening. */
        fun tapOrb() {
            when (phase) {
                Phase.LISTENING -> {
                    ear?.finish()
                    fallbackEar?.finish()
                }
                Phase.SPEAKING -> if (story != null) cutIn(byTalking = false) else {
                    job?.cancel()
                    mouth?.stop()
                    phase = Phase.IDLE
                }
                Phase.THINKING -> Unit
                Phase.IDLE -> listen(false)
            }
        }
        /** One of the game's buttons: what's on it is said to her, whatever she's doing. */
        fun sayInGame(word: String) {
            job?.cancel()
            ear?.finish()
            mouth?.stop()
            heard = ""
            send(word, spoken = true)
        }
        // The remote's talk button, kept up to date with this composition's tapOrb.
        SideEffect { onRemoteTalk = { tapOrb() } }
        // Her 3D figure, when there is one, stays out of a story, the camera and the keyboard's way.
        SideEffect {
            FigureShow.scene(this, hidden = story != null || dark || game != null || showing != null || (typing && !tv),
                low = style == AskStyle.ISLAND, voice = mouth?.player)
        }

        // Check Home Assistant while you talk, and find out whom to ask, so asking doesn't wait for it.
        LaunchedEffect(Unit) {
            Connections.ensure(this@AskActivity)
            AssistChat.prepare(this@AskActivity)
        }
        LaunchedEffect(Unit) { if (wasPlaying) DisplaySync.now(this@AskActivity) }

        LaunchedEffect(Unit) {
            if (house != null) feelings = runCatching { house.feelings() }.getOrNull()
        }
        // Only while typing does the sheet take a keyboard. Android 11 shows one that was open again by itself
        // later, long after its text box is gone: a bright keyboard over a bedtime story.
        DisposableEffect(typing) {
            if (typing) window.clearFlags(WindowManager.LayoutParams.FLAG_ALT_FOCUSABLE_IM)
            else window.addFlags(WindowManager.LayoutParams.FLAG_ALT_FOCUSABLE_IM)
            onDispose { }
        }
        LaunchedEffect(restart.intValue) {
            dark = false
            when {
                // An announcement from Home Assistant: said like one of her answers, then (if it asks) she listens.
                restart.intValue == 0 && announcement != null -> {
                    val (message, listenAfter) = announcement
                    turns += Turn("Announcement").also { it.answer = message; it.done = true }
                    typing = false
                    inConversation = false
            speakThenMaybeListen(message, listenAfter)
                }
                restart.intValue == 0 && startedForStory -> typing = false // it begins above
                restart.intValue == 0 && autoPrompt != null -> send(autoPrompt, spoken = false)
                restart.intValue > 0 && story != null -> tapOrb() // cuts in on it
                restart.intValue > 0 || !typing -> listen(false)
                else -> runCatching { focus.requestFocus() }
            }
        }
        // An announcement or a reminder that came while the sheet was open: said once she's not listening,
        // thinking or speaking, so it never cuts across the conversation.
        LaunchedEffect(incoming.value, phase) {
            val (message, listenAfter) = incoming.value ?: return@LaunchedEffect
            if (phase != Phase.IDLE) return@LaunchedEffect
            incoming.value = null
            turns += Turn("Announcement").also { it.answer = message; it.done = true }
            inConversation = false
            speakThenMaybeListen(message, listenAfter)
        }

        val canShow = remember(phase) { Showing.camera(this) == "on" }
        val f = feelings
        val ui = AskUi(
            phase = phase,
            // A TV has no keyboard: talking is the only way to ask ([Tv]).
            typing = typing && !tv,
            text = text,
            turns = turns,
            heard = heard,
            level = level,
            note = note,
            // Locked: her mood, but not the reasons (they can mention people and the house).
            feelings = if (f != null && locked.value) f.copy(moodWhy = "", momentWhy = "") else f,
            prompts = prompts,
            lockedHint = startedLocked && turns.isEmpty(),
            locked = locked.value,
            scroll = scroll,
            focus = focus,
            onText = { text = it },
            send = { if (phase == Phase.IDLE) send(text, spoken = false) },
            sendPrompt = { send(it, spoken = false) },
            tapOrb = { tapOrb() },
            show = if (!canShow) null else ({ send("Take a look at this.", spoken = !typing) }),
            toggleTyping = {
                if (typing) listen(false) else {
                    job?.takeIf { phase == Phase.LISTENING }?.cancel()
                    ear?.release()
                    ear = null
                    if (phase == Phase.LISTENING) phase = Phase.IDLE
                    typing = true
                }
            },
            newConversation = {
                // Start over: the next thing you say starts a new Assist conversation.
                job?.cancel()
                mouth?.stop()
                ear?.finish()
                turns.clear()
                note = null
                heard = ""
                if (ongoing) AssistChat.newConversation(this@AskActivity)
                phase = Phase.IDLE
                if (!typing) listen(false)
            },
            open = {
                unlockThen {
                    startActivity(Intent(this@AskActivity, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                    finish()
                }
            },
            copy = {
                turns.lastOrNull()?.let {
                    getSystemService(ClipboardManager::class.java).setPrimaryClip(ClipData.newPlainText("Lena", Markdown.plain(it.answer)))
                }
            },
            report = {
                turns.lastOrNull()?.let {
                    unlockThen {
                        startActivity(ReportActivity.intent(this@AskActivity, it.question, Markdown.plain(it.answer)))
                        finish()
                    }
                }
            },
            close = { finish() },
        )

        // A game fills the screen instead of any look; not on a phone's lock screen, nor while somebody types: a look has
        // the text box.
        val playing = game?.takeIf { story == null && !dark && !ui.typing && !locked.value }
        if (playing != null) GameScreen(
            playing,
            said = turns.lastOrNull()?.takeIf { it.answer.isNotBlank() }?.let { playing.remark(Markdown.plain(it.answer)) }.orEmpty(),
            doing = when (phase) {
                Phase.LISTENING -> heard.ifBlank { "Listening…" }
                Phase.THINKING -> heard.ifBlank { "Thinking…" }
                Phase.SPEAKING -> ""
                Phase.IDLE -> note ?: if (playing.on) "Tap Talk, or say her name, when you’re ready" else ""
            },
            busy = phase == Phase.THINKING,
            onSay = { sayInGame(it) },
            onTalk = { if (phase == Phase.SPEAKING) cutIn(byTalking = false) else tapOrb() },
            onStop = { if (playing.on) sayInGame(STOP_GAME) else goBack() },
        ) else when (style) {
            AskStyle.SHEET -> SheetLook(ui)
            AskStyle.GLOW -> GlowLook(ui)
            AskStyle.BAR -> BarLook(ui)
            AskStyle.ORB -> OrbLook(ui)
            AskStyle.ISLAND -> IslandLook(ui)
            AskStyle.SUBTITLES -> SubtitlesLook(ui)
        }
        if (story != null || dark) StoryScreen( // over any look: a dark room stays dark
            over = story == null,
            title = page?.title.orEmpty(),
            doing = when {
                paused -> "Paused"
                phase == Phase.LISTENING -> heard.ifBlank { "Listening…" }
                phase == Phase.THINKING -> heard
                note != null -> note.orEmpty()
                page == null -> "Thinking one up…"
                else -> ""
            },
            far = if (dark) 1f else if (story?.bedtime == true) page?.manner?.far ?: 0f else null,
            paused = paused,
            onPause = { if (paused) tellStory() else pauseStory() },
            onTalk = { tapOrb() },
            onStop = { if (story != null) stopStory() else goBack() },
        )
        showing?.let { wanted -> key(wanted) { Viewfinder { wanted.complete(it) } } } // over any look
    }

    /** Everything a look needs: what's happening, and what it can do. All six looks share it. */
    private class AskUi(
        val phase: Phase,
        val typing: Boolean,
        val text: String,
        val turns: List<Turn>,
        val heard: String,
        val level: Float,
        val note: String?,
        val feelings: Feelings?,
        val prompts: List<String>,
        val lockedHint: Boolean,
        val locked: Boolean,
        val scroll: ScrollState,
        val focus: FocusRequester,
        val onText: (String) -> Unit,
        val send: () -> Unit,
        val sendPrompt: (String) -> Unit,
        val tapOrb: () -> Unit,
        /** Shows her something through the camera, or null when this device has none she may use. */
        val show: (() -> Unit)?,
        val toggleTyping: () -> Unit,
        val newConversation: () -> Unit,
        val open: () -> Unit,
        val copy: () -> Unit,
        val report: () -> Unit,
        val close: () -> Unit,
    ) {
        val last: Turn? get() = turns.lastOrNull()
        val canSend: Boolean get() = text.isNotBlank() && phase == Phase.IDLE
        val answered: Boolean get() = last?.done == true && phase == Phase.IDLE

        /** One line saying what's happening, for the looks that don't show the whole answer. */
        val status: String
            get() = when (phase) {
                Phase.LISTENING -> heard.ifBlank { "Listening…" }
                Phase.THINKING -> "Thinking…"
                Phase.SPEAKING -> "Speaking"
                Phase.IDLE -> if (typing) "Type to Lena" else "Tap to talk"
            }
    }

    // ---- Shared pieces ------------------------------------------------------------------------

    /** The answer so far, or a spinner while she thinks. */
    @Composable
    private fun Answer(t: Turn, style: TextStyle, ink: Color, codeBg: Color, align: TextAlign = TextAlign.Start) {
        val shown = t.answer.trim()
        if (!t.done && shown.isBlank()) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                CircularProgressIndicator(Modifier.size(18.dp), color = ink, strokeWidth = 2.dp)
                Text(if (t.answer.isBlank()) "Thinking…" else "Using tools…", style = MaterialTheme.typography.bodyMedium, color = ink.copy(alpha = 0.75f))
            }
        } else if (shown.isNotBlank()) {
            Text(Markdown.render(t.answer, codeBg), style = style, color = ink, textAlign = align)
        }
    }

    /** Scrolls itself to the end as her answer streams in. */
    @Composable
    private fun FollowingScroll(a: AskUi, modifier: Modifier, content: @Composable ColumnScope.() -> Unit) {
        val scroll = rememberScrollState()
        val length = a.last?.answer?.length ?: 0
        LaunchedEffect(a.turns.size, length) { scroll.animateScrollTo(scroll.maxValue) }
        Column(modifier.verticalScroll(scroll), content = content)
    }

    /** Problems, and the lock-screen notice. */
    @Composable
    private fun Notes(a: AskUi, ink: Color, error: Color, align: TextAlign = TextAlign.Start) {
        if (a.lockedHint) Text(
            "Locked: earlier conversations stay hidden and nothing opens until you unlock.",
            style = MaterialTheme.typography.bodySmall, color = ink.copy(alpha = 0.7f), textAlign = align,
        )
        a.note?.let { Text(it, style = MaterialTheme.typography.bodyMedium, color = error, textAlign = align) }
    }

    /** Everything that doesn't fit on a small look: talk or type, start over, copy, open. */
    @Composable
    private fun MoreMenu(a: AskUi, tint: Color, everything: Boolean = true) {
        var open by remember { mutableStateOf(false) }
        Box {
            IconButton(onClick = { open = true }) { Icon(Icons.Rounded.MoreVert, "More", tint = tint) }
            DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
                if (everything) {
                    DropdownMenuItem(
                        text = { Text(if (a.typing) "Talk instead" else "Type instead") },
                        leadingIcon = { Icon(if (a.typing) Icons.Rounded.Mic else Icons.Outlined.Keyboard, null) },
                        onClick = { open = false; a.toggleTyping() },
                    )
                    if (a.turns.isNotEmpty()) DropdownMenuItem(
                        text = { Text("New conversation") },
                        leadingIcon = { Icon(Icons.Outlined.AddComment, null) },
                        onClick = { open = false; a.newConversation() },
                    )
                    if (a.answered) DropdownMenuItem(
                        text = { Text("Copy her answer") },
                        leadingIcon = { Icon(Icons.Outlined.ContentCopy, null) },
                        onClick = { open = false; a.copy() },
                    )
                }
                if (a.show != null && a.phase == Phase.IDLE) DropdownMenuItem(
                    text = { Text("Show her something") },
                    leadingIcon = { Icon(Icons.Outlined.PhotoCamera, null) },
                    onClick = { open = false; a.show() },
                )
                if (Calls.can(this@AskActivity) && a.phase == Phase.IDLE && !a.lockedHint) DropdownMenuItem(
                    text = { Text("Call another room") },
                    leadingIcon = { Icon(Icons.Outlined.Call, null) },
                    onClick = {
                        open = false
                        startActivity(CallActivity.choosing(this@AskActivity))
                        finish()
                    },
                )
                if (a.answered) DropdownMenuItem(
                    text = { Text("Report this reply") },
                    leadingIcon = { Icon(Icons.Outlined.Flag, null) },
                    onClick = { open = false; a.report() },
                )
                DropdownMenuItem(
                    text = { Text("Open Lena") },
                    leadingIcon = { Icon(Icons.Outlined.OpenInFull, null) },
                    onClick = { open = false; a.open() },
                )
            }
        }
    }

    /**
     * Whether the keyboard leaves little room (a small tablet or a phone on its side). The looks then leave out what
     * can be missed, so that the text box and her answer are both on the screen. The text box itself never gives way:
     * her answer takes the room that's left (the weights in each look) and scrolls.
     */
    @Composable
    private fun cramped(): Boolean {
        val density = LocalDensity.current
        val keyboard = WindowInsets.ime
        val height = LocalWindowInfo.current.containerSize.height
        // Derived: the keyboard's height changes with every frame as it slides in, this once.
        val cramped by remember(density, keyboard, height) {
            derivedStateOf { with(density) { (height - keyboard.getBottom(this)).toDp() } < CRAMPED }
        }
        return cramped
    }

    /** A rounded box to type in, with your quick prompts above it before you've said anything. */
    @Composable
    private fun TypeBar(a: AskUi, modifier: Modifier = Modifier, leading: (@Composable () -> Unit)? = null) {
        Column(modifier, verticalArrangement = Arrangement.spacedBy(8.dp)) {
            if (a.turns.isEmpty() && a.prompts.isNotEmpty()) {
                val chips = @Composable {
                    a.prompts.forEach { p ->
                        AssistChip(
                            onClick = { a.sendPrompt(p) },
                            label = { Text(p, maxLines = 1) },
                            colors = AssistChipDefaults.assistChipColors(containerColor = MaterialTheme.colorScheme.surfaceContainerHigh),
                        )
                    }
                }
                // One row to swipe through when there's little room: more would leave none for the text box.
                if (cramped()) Row(Modifier.horizontalScroll(rememberScrollState()), Arrangement.spacedBy(8.dp)) { chips() }
                else FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) { chips() }
            }
            Surface(shape = RoundedCornerShape(28.dp), color = MaterialTheme.colorScheme.surfaceContainerHigh, modifier = Modifier.fillMaxWidth()) {
                TextField(
                    value = a.text,
                    onValueChange = a.onText,
                    placeholder = { Text(if (a.turns.isEmpty()) "Ask Lena" else "Reply") },
                    maxLines = 5,
                    keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send),
                    keyboardActions = KeyboardActions(onSend = { a.send() }),
                    colors = TextFieldDefaults.colors(
                        focusedContainerColor = Color.Transparent,
                        unfocusedContainerColor = Color.Transparent,
                        focusedIndicatorColor = Color.Transparent,
                        unfocusedIndicatorColor = Color.Transparent,
                    ),
                    leadingIcon = leading,
                    trailingIcon = {
                        IconButton(onClick = a.send, enabled = a.canSend) { Icon(Icons.AutoMirrored.Rounded.Send, "Send") }
                    },
                    modifier = Modifier.fillMaxWidth().focusRequester(a.focus),
                )
            }
        }
    }

    /** The round talk / stop button. */
    @Composable
    private fun TalkButton(a: AskUi, size: Dp, container: Color, ink: Color) {
        Box(
            contentAlignment = Alignment.Center,
            modifier = Modifier.size(size).clip(CircleShape).background(container)
                .clickable(enabled = a.phase != Phase.THINKING, onClick = a.tapOrb),
        ) {
            when (a.phase) {
                Phase.THINKING -> CircularProgressIndicator(Modifier.size(size * 0.4f), color = ink, strokeWidth = 2.dp)
                Phase.SPEAKING -> Icon(Icons.Rounded.Stop, "Stop", tint = ink)
                Phase.LISTENING -> Icon(Icons.Rounded.Mic, "Done talking", tint = ink)
                Phase.IDLE -> Icon(Icons.Rounded.Mic, "Talk", tint = ink)
            }
        }
    }

    /** Lena's colours, from her logo. */
    private val glowColors = listOf(
        Color(0xFF22D3EE), Color(0xFF3B82F6), Color(0xFFA855F7), Color(0xFFEC4899), Color(0xFFF97316), Color(0xFF22D3EE),
    )

    /** Bars that move with your voice while she listens, and gently while she speaks. */
    @Composable
    private fun Wave(a: AskUi, color: Color, bars: Int = 5, height: Dp = 18.dp, modifier: Modifier = Modifier) {
        val t = rememberInfiniteTransition(label = "wave")
        val phase by t.animateFloat(0f, (2 * PI).toFloat(), infiniteRepeatable(tween(1100, easing = LinearEasing)), label = "phase")
        val loud by animateFloatAsState(
            when (a.phase) {
                Phase.LISTENING -> 0.25f + a.level * 0.75f
                Phase.SPEAKING -> 0.6f
                Phase.THINKING -> 0.3f
                Phase.IDLE -> 0.15f
            },
            label = "loud",
        )
        Canvas(modifier.size(width = (bars * 6).dp, height = height)) {
            val w = size.width / (bars * 2 - 1)
            for (i in 0 until bars) {
                val h = size.height * (0.25f + 0.75f * loud * (0.5f + 0.5f * sin(phase + i * 1.3f)))
                drawRoundRect(
                    color,
                    topLeft = Offset(i * 2 * w, (size.height - h) / 2),
                    size = Size(w, h),
                    cornerRadius = CornerRadius(w / 2, w / 2),
                )
            }
        }
    }

    /**
     * A tap on empty space closes the look. Only a touch: as a button it would be one to a screen reader
     * too, which would read everything inside as its name (back closes the look there).
     */
    private fun Modifier.closesOnTap(a: AskUi): Modifier = pointerInput(Unit) { detectTapGestures { a.close() } }

    /** Stops a tap from falling through to [closesOnTap] behind it. */
    private fun Modifier.keepsTaps(): Modifier = pointerInput(Unit) { detectTapGestures { } }

    // ---- 1. Sheet: the conversation in a panel from the bottom ---------------------------------

    /** The Sheet look: a panel from the bottom with the whole conversation, the input row and quick prompts. */
    @Composable
    private fun SheetLook(a: AskUi) {
        val maxHeight = (LocalConfiguration.current.screenHeightDp * 0.85f).dp
        val cramped = cramped()
        val codeBg = MaterialTheme.colorScheme.surfaceVariant
        val length = a.last?.answer?.length ?: 0
        LaunchedEffect(a.turns.size, length) { a.scroll.animateScrollTo(a.scroll.maxValue) }

        Box(Modifier.fillMaxSize().background(Color.Black.copy(alpha = 0.32f)).closesOnTap(a)) {
            Surface(
                shape = RoundedCornerShape(topStart = 28.dp, topEnd = 28.dp),
                tonalElevation = 3.dp,
                modifier = Modifier.align(Alignment.BottomCenter).statusBarsPadding().fillMaxWidth().keepsTaps(),
            ) {
                Column(
                    Modifier.navigationBarsPadding().imePadding().heightIn(max = maxHeight)
                        .padding(start = 20.dp, end = 12.dp, top = 8.dp, bottom = 12.dp),
                ) {
                    if (!cramped) Box(
                        Modifier.align(Alignment.CenterHorizontally).padding(vertical = 6.dp)
                            .size(width = 32.dp, height = 4.dp)
                            .background(MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = 0.4f), RoundedCornerShape(2.dp)),
                    )
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        LenaAvatar(36.dp, Modifier.padding(end = 12.dp))
                        Column(Modifier.weight(1f)) {
                            Text("Lena", style = MaterialTheme.typography.titleMedium)
                            val f = a.feelings
                            if (f != null) FeelingsLine(f)
                        }
                        if (a.turns.isNotEmpty()) IconButton(onClick = a.newConversation) {
                            Icon(Icons.Outlined.AddComment, "New conversation")
                        }
                        IconButton(onClick = a.toggleTyping) {
                            Icon(if (a.typing) Icons.Rounded.Mic else Icons.Outlined.Keyboard, if (a.typing) "Talk" else "Type")
                        }
                        // Less-used actions, out of the way so her name and mood have room.
                        MoreMenu(a, MaterialTheme.colorScheme.onSurfaceVariant, everything = cramped)
                    }

                    if (a.lockedHint) {
                        Text(
                            "Your phone is locked, so earlier conversations stay hidden and she won't open or unlock anything. Unlock to see everything.",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            modifier = Modifier.padding(top = 8.dp, end = 8.dp),
                        )
                    }

                    // The conversation so far
                    if (a.turns.isNotEmpty()) {
                        Column(Modifier.weight(1f, fill = false).verticalScroll(a.scroll).padding(end = 8.dp)) {
                            a.turns.forEachIndexed { i, t ->
                                Spacer(Modifier.height(if (i == 0) 8.dp else 16.dp))
                                Text(t.shown, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                                Spacer(Modifier.height(8.dp))
                                Answer(t, MaterialTheme.typography.bodyLarge, MaterialTheme.colorScheme.onSurface, codeBg)
                            }
                        }
                    }

                    a.note?.let {
                        Text(it, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodyMedium,
                            modifier = Modifier.padding(top = 8.dp))
                    }

                    // Continue / copy once there's an answer
                    if (a.answered && !cramped) { // in the menu then
                        Row(horizontalArrangement = Arrangement.spacedBy(4.dp), modifier = Modifier.padding(top = 4.dp)) {
                            TextButton(onClick = a.copy) {
                                Icon(Icons.Outlined.ContentCopy, null, Modifier.size(18.dp))
                                Spacer(Modifier.width(6.dp))
                                Text("Copy")
                            }
                            TextButton(onClick = a.report) { Text("Report this reply") }
                        }
                    }


                    if (a.typing) TypeBar(a, Modifier.padding(top = 12.dp, end = 8.dp))
                    else VoiceBar(a.phase, a.heard, a.level, onTap = a.tapOrb)
                }
            }
        }
    }

    /** The mic button with its status line and level ring, shared by several looks. */
    @Composable
    private fun VoiceBar(phase: Phase, heard: String, level: Float, onTap: () -> Unit) {
        val status = when (phase) {
            Phase.LISTENING -> heard.ifBlank { "Listening…" }
            Phase.THINKING -> heard.ifBlank { "Thinking…" }
            Phase.SPEAKING -> "Tap to stop"
            Phase.IDLE -> "Tap to talk"
        }
        val pulse = rememberInfiniteTransition(label = "pulse")
        val breathe by pulse.animateFloat(
            initialValue = 1f, targetValue = 1.08f,
            animationSpec = infiniteRepeatable(tween(900), RepeatMode.Reverse), label = "breathe",
        )
        val scale by animateFloatAsState(
            when (phase) {
                Phase.LISTENING -> 1f + level * 0.35f
                Phase.SPEAKING -> breathe
                else -> 1f
            },
            label = "scale",
        )
        Column(
            horizontalAlignment = Alignment.CenterHorizontally,
            modifier = Modifier.fillMaxWidth().padding(top = 16.dp, end = 8.dp),
        ) {
            Text(
                status,
                style = if (phase == Phase.LISTENING && heard.isNotBlank()) MaterialTheme.typography.titleMedium
                else MaterialTheme.typography.bodyMedium,
                color = if (phase == Phase.LISTENING && heard.isNotBlank()) MaterialTheme.colorScheme.onSurface
                else MaterialTheme.colorScheme.onSurfaceVariant,
                textAlign = TextAlign.Center,
                maxLines = 3,
            )
            Spacer(Modifier.height(16.dp))
            val active = phase == Phase.LISTENING || phase == Phase.SPEAKING
            Box(
                contentAlignment = Alignment.Center,
                modifier = Modifier.size(72.dp)
                    .graphicsLayer { scaleX = scale; scaleY = scale }
                    .clip(CircleShape)
                    .background(if (active) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.primaryContainer)
                    .clickable(enabled = phase != Phase.THINKING, onClick = onTap),
            ) {
                when (phase) {
                    Phase.THINKING -> CircularProgressIndicator(Modifier.size(28.dp), strokeWidth = 3.dp)
                    Phase.SPEAKING -> Icon(Icons.Rounded.Stop, "Stop", tint = MaterialTheme.colorScheme.onPrimary)
                    Phase.LISTENING -> Icon(Icons.Rounded.Mic, "Done talking", tint = MaterialTheme.colorScheme.onPrimary)
                    Phase.IDLE -> Icon(Icons.Rounded.Mic, "Talk", tint = MaterialTheme.colorScheme.onPrimaryContainer)
                }
            }
            Spacer(Modifier.height(8.dp))
        }
    }

    // ---- 2. Glow: light around the edges of the screen, like Siri ------------------------------

    /**
     * The Glow look: Lena's colours run around the screen's edge, brighter as you speak, with a caption
     * card.
     */
    @Composable
    private fun GlowLook(a: AskUi) {
        val view = LocalView.current
        val density = LocalDensity.current
        // Follow the screen's own rounded corners, so the glow hugs the glass (Android 12 can say what they
        // are; 36 dp where it doesn't).
        val corner = remember(view) {
            if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.S) {
                view.rootWindowInsets?.getRoundedCorner(RoundedCorner.POSITION_TOP_LEFT)?.radius?.toFloat()
            } else {
                null
            }
        } ?: with(density) { 36.dp.toPx() }
        val spin = rememberInfiniteTransition(label = "spin")
        val turn by spin.animateFloat(
            0f, 360f,
            infiniteRepeatable(tween(if (a.phase == Phase.THINKING) 1400 else 4200, easing = LinearEasing)),
            label = "turn",
        )
        val breathe by spin.animateFloat(0.75f, 1f, infiniteRepeatable(tween(900), RepeatMode.Reverse), label = "breathe")
        val strength by animateFloatAsState(
            when (a.phase) {
                Phase.LISTENING -> 0.55f + a.level * 0.45f
                Phase.THINKING -> 0.8f
                Phase.SPEAKING -> breathe
                Phase.IDLE -> 0.45f
            },
            animationSpec = tween(180), label = "strength",
        )
        Box(Modifier.fillMaxSize().background(Color.Black.copy(alpha = 0.18f)).closesOnTap(a)) {
            // Soft outer glow, then a crisp line on the edge.
            Canvas(Modifier.fillMaxSize().blur(28.dp, BlurredEdgeTreatment.Unbounded)) {
                drawGlowFrame(turn, corner, with(density) { (14 + 22 * strength).dp.toPx() }, strength)
            }
            Canvas(Modifier.fillMaxSize()) { drawGlowFrame(turn, corner, with(density) { 3.dp.toPx() }, strength) }

            // A small floating caption above the navigation bar.
            Column(
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(10.dp),
                modifier = Modifier.align(Alignment.BottomCenter).fillMaxWidth()
                    .navigationBarsPadding().imePadding().padding(horizontal = 16.dp, vertical = 20.dp),
            ) {
                val showCard = a.turns.isNotEmpty() || a.phase == Phase.LISTENING || a.note != null || a.lockedHint
                if (showCard) Surface(
                    shape = RoundedCornerShape(28.dp),
                    color = MaterialTheme.colorScheme.surfaceContainerHigh.copy(alpha = 0.94f),
                    modifier = Modifier.weight(1f, fill = false).fillMaxWidth().keepsTaps(),
                ) {
                    Column(Modifier.padding(horizontal = 20.dp, vertical = 16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        val last = a.last
                        when {
                            a.phase == Phase.LISTENING -> Text(a.heard.ifBlank { "Listening…" }, style = MaterialTheme.typography.titleMedium,
                                color = if (a.heard.isBlank()) MaterialTheme.colorScheme.onSurfaceVariant else MaterialTheme.colorScheme.onSurface)
                            last != null -> {
                                Text(last.shown, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 2)
                                FollowingScroll(a, Modifier.weight(1f, fill = false).heightIn(max = (LocalConfiguration.current.screenHeightDp * 0.4f).dp)) {
                                    Answer(last, MaterialTheme.typography.bodyLarge, MaterialTheme.colorScheme.onSurface, MaterialTheme.colorScheme.surfaceVariant)
                                }
                            }
                        }
                        Notes(a, MaterialTheme.colorScheme.onSurface, MaterialTheme.colorScheme.error)
                    }
                }
                if (a.typing) TypeBar(a, Modifier.keepsTaps(), leading = { MoreMenu(a, MaterialTheme.colorScheme.onSurfaceVariant) })
                else Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(16.dp),
                    modifier = Modifier.keepsTaps(),
                ) {
                    MoreMenu(a, Color.White)
                    TalkButton(a, 56.dp, Color.White.copy(alpha = 0.92f), Color.Black)
                    IconButton(onClick = a.toggleTyping) { Icon(Icons.Outlined.Keyboard, "Type", tint = Color.White) }
                }
            }
        }
    }

    /** Lena's colours swept round the screen's edge, turning with [turn]. */
    private fun DrawScope.drawGlowFrame(turn: Float, corner: Float, width: Float, strength: Float) {
        drawRoundRect(
            brush = Brush.sweepGradient(glowColors.shifted(turn), center = center),
            topLeft = Offset(width / 2, width / 2),
            size = Size(size.width - width, size.height - width),
            cornerRadius = CornerRadius(corner, corner),
            style = Stroke(width),
            alpha = strength.coerceIn(0f, 1f),
        )
    }

    /** The colour wheel turned by [degrees]: the same colours, starting further round. */
    private fun List<Color>.shifted(degrees: Float): List<Color> {
        val steps = size - 1 // the last colour repeats the first, closing the circle
        val f = ((degrees / 360f) * steps) % steps
        val whole = f.toInt()
        val part = f - whole
        val ring = dropLast(1)
        return (0..steps).map { i -> lerp(ring[(i + whole) % ring.size], ring[(i + whole + 1) % ring.size], part) }
    }

    // ---- 3. Bar: a compact bar at the bottom, like Google's assistant ---------------------------

    /** The Bar look: a compact bar at the bottom, her answer in a card above it. */
    @Composable
    private fun BarLook(a: AskUi) {
        val cramped = cramped()
        Box(Modifier.fillMaxSize().background(Color.Black.copy(alpha = 0.25f)).closesOnTap(a)) {
            Surface(
                shape = RoundedCornerShape(32.dp),
                color = MaterialTheme.colorScheme.surfaceContainer,
                tonalElevation = 2.dp,
                shadowElevation = 8.dp,
                modifier = Modifier.align(Alignment.BottomCenter).fillMaxWidth()
                    .navigationBarsPadding().imePadding().padding(12.dp).keepsTaps(),
            ) {
                Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    // Her answer, in a card that grows above the bar.
                    val last = a.last
                    if (last != null) Surface(
                        shape = RoundedCornerShape(22.dp),
                        color = MaterialTheme.colorScheme.surfaceContainerHighest,
                        modifier = Modifier.weight(1f, fill = false),
                    ) {
                        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                LenaAvatar(22.dp)
                                Text(last.shown, style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.onSurfaceVariant,
                                    maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
                            }
                            FollowingScroll(a, Modifier.weight(1f, fill = false).heightIn(max = (LocalConfiguration.current.screenHeightDp * 0.45f).dp)) {
                                Answer(last, MaterialTheme.typography.bodyLarge, MaterialTheme.colorScheme.onSurface, MaterialTheme.colorScheme.surfaceVariant)
                            }
                            if (a.answered && !cramped) Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                AssistChip(onClick = a.copy, label = { Text("Copy") }, leadingIcon = { Icon(Icons.Outlined.ContentCopy, null, Modifier.size(18.dp)) })
                                AssistChip(onClick = a.newConversation, label = { Text("New") },
                                    leadingIcon = { Icon(Icons.Outlined.AddComment, null, Modifier.size(18.dp)) })
                                AssistChip(onClick = a.report, label = { Text("Report") })
                            }
                        }
                    }
                    Notes(a, MaterialTheme.colorScheme.onSurface, MaterialTheme.colorScheme.error)

                    // The bar: listening shows your words and a wave; otherwise a box to type in.
                    if (a.phase == Phase.LISTENING) {
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(12.dp),
                            modifier = Modifier.fillMaxWidth().heightIn(min = 56.dp).clip(RoundedCornerShape(28.dp))
                                .background(MaterialTheme.colorScheme.surfaceContainerHigh).padding(start = 18.dp, end = 6.dp),
                        ) {
                            Wave(a, MaterialTheme.colorScheme.primary)
                            Text(a.heard.ifBlank { "Listening…" }, style = MaterialTheme.typography.bodyLarge, maxLines = 2,
                                overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f),
                                color = if (a.heard.isBlank()) MaterialTheme.colorScheme.onSurfaceVariant else MaterialTheme.colorScheme.onSurface)
                            TalkButton(a, 44.dp, MaterialTheme.colorScheme.primary, MaterialTheme.colorScheme.onPrimary)
                        }
                    } else {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            TypeBar(a, Modifier.weight(1f))
                            Spacer(Modifier.width(6.dp))
                            TalkButton(
                                a, 52.dp,
                                if (a.phase == Phase.SPEAKING) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.primaryContainer,
                                if (a.phase == Phase.SPEAKING) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onPrimaryContainer,
                            )
                            MoreMenu(a, MaterialTheme.colorScheme.onSurfaceVariant, everything = cramped)
                        }
                    }
                }
            }
        }
    }

    // ---- 4. Orb: her logo, alive in the middle of the screen ------------------------------------

    /** The Orb look: her logo pulsing in the middle of a darkened screen, her words underneath. */
    @Composable
    private fun OrbLook(a: AskUi) {
        val white = Color.White
        val dim = Color.White.copy(alpha = 0.7f)
        val pulse = rememberInfiniteTransition(label = "orb")
        val breathe by pulse.animateFloat(0f, 1f, infiniteRepeatable(tween(1600), RepeatMode.Reverse), label = "breathe")
        val ripple by pulse.animateFloat(0f, 1f, infiniteRepeatable(tween(2200, easing = LinearEasing)), label = "ripple")
        val grow by animateFloatAsState(
            when (a.phase) {
                Phase.LISTENING -> 1f + a.level * 0.3f
                Phase.SPEAKING -> 1f + breathe * 0.08f
                Phase.THINKING -> 0.9f + breathe * 0.05f
                Phase.IDLE -> 1f
            },
            label = "grow",
        )
        val accent = glowColors[2]

        Box(Modifier.fillMaxSize().background(Color(0xE6050513)).closesOnTap(a)) {
            BoxWithConstraints(Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding().imePadding().padding(horizontal = 24.dp)) {
                val room = maxHeight
                Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.fillMaxSize()) {
                    // Who, and how she feels
                    if (room >= ORB_NAME) Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.padding(top = if (cramped()) 8.dp else 24.dp)) {
                        Text("Lena", style = MaterialTheme.typography.titleLarge, color = white)
                        a.feelings?.let { f ->
                            Text(listOfNotNull(f.mood, f.energy.ifBlank { null }, f.moment).joinToString(" · "),
                                style = MaterialTheme.typography.labelLarge, color = dim)
                        }
                    }

                    // The orb, with rings that spread while she listens or speaks; smaller on a narrow screen, and when
                    // the keyboard leaves less room, so her words and the text box keep theirs. Too small to be one, it's
                    // left out while you type; otherwise it's what you tap to talk.
                    val fits = room - ORB_REST - if (a.typing && a.last != null) ORB_ANSWER else 0.dp
                    val orb = (260.dp * displayScale()).coerceAtMost(maxOf(fits, ORB_LEAST))
                    val scale = orb / 260.dp
                    val shown = fits >= ORB_LEAST || !a.typing
                    if (shown) Spacer(Modifier.weight(0.8f))
                    if (shown) Box(contentAlignment = Alignment.Center, modifier = Modifier.size(orb)) {
                        Canvas(Modifier.fillMaxSize()) {
                            val base = 70.dp.toPx() * scale * grow
                            val active = a.phase == Phase.LISTENING || a.phase == Phase.SPEAKING
                            drawCircle(Brush.radialGradient(listOf(accent.copy(alpha = 0.55f), Color.Transparent), radius = base * 1.9f), base * 1.9f)
                            if (active) for (k in 0..1) {
                                val p = (ripple + k * 0.5f) % 1f
                                drawCircle(glowColors[k * 3].copy(alpha = (1 - p) * 0.5f), base * (1f + p * 0.8f), style = Stroke(2.dp.toPx()))
                            }
                        }
                        Box(
                            Modifier.size(140.dp * scale).graphicsLayer { scaleX = grow; scaleY = grow }.clip(CircleShape)
                                .clickable(enabled = a.phase != Phase.THINKING, onClickLabel = "Talk or stop", onClick = a.tapOrb),
                        ) { LenaAvatar(140.dp * scale, label = "Lena") }
                    }
                    Spacer(Modifier.height(if (cramped()) 8.dp else 24.dp))

                    // Her words, as captions
                    val last = a.last
                    FollowingScroll(a, Modifier.weight(1f).fillMaxWidth()) {
                        Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.fillMaxWidth()) {
                            when {
                                a.phase == Phase.LISTENING -> Text(a.heard.ifBlank { "Listening…" }, style = MaterialTheme.typography.headlineSmall,
                                    color = if (a.heard.isBlank()) dim else white, textAlign = TextAlign.Center)
                                last != null -> Answer(last, MaterialTheme.typography.titleLarge, white, Color.White.copy(alpha = 0.12f), TextAlign.Center)
                                else -> Text(if (a.typing) "Type to Lena" else "Tap me to talk", style = MaterialTheme.typography.titleMedium,
                                    color = dim, textAlign = TextAlign.Center)
                            }
                            Spacer(Modifier.height(12.dp))
                            Notes(a, white, Color(0xFFFFB4AB), TextAlign.Center)
                        }
                    }

                    if (a.typing) TypeBar(a, Modifier.padding(bottom = 12.dp).keepsTaps(), leading = { MoreMenu(a, MaterialTheme.colorScheme.onSurfaceVariant) })
                    else Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(24.dp),
                        modifier = Modifier.padding(bottom = 16.dp).keepsTaps(),
                    ) {
                        IconButton(onClick = a.toggleTyping) { Icon(Icons.Outlined.Keyboard, "Type", tint = white) }
                        IconButton(onClick = a.close) { Icon(Icons.Outlined.Close, "Close", tint = white) }
                        MoreMenu(a, white)
                    }
                }
            }
        }
    }

    // ---- 5. Island: a small pill at the top that grows into a card -------------------------------

    /** The Island look: a small pill at the top that drops down to show her answer. */
    @Composable
    private fun IslandLook(a: AskUi) {
        val ink = Color.White
        val last = a.last
        val expanded = last != null || a.note != null || a.lockedHint
        val cramped = cramped()
        Box(Modifier.fillMaxSize().closesOnTap(a)) {
            Surface(
                shape = RoundedCornerShape(if (expanded) 32.dp else 28.dp),
                color = Color.Black,
                shadowElevation = 12.dp,
                modifier = Modifier.align(Alignment.TopCenter).statusBarsPadding()
                    // Never down to the text box, which is at the bottom, or above the keyboard.
                    .navigationBarsPadding().imePadding().padding(top = 8.dp, start = 12.dp, end = 12.dp, bottom = if (a.typing) 80.dp else 8.dp)
                    .animateContentSize().then(if (expanded) Modifier.fillMaxWidth() else Modifier.widthIn(min = 220.dp)).keepsTaps(),
            ) {
                Column(Modifier.padding(start = 10.dp, end = 6.dp, top = 6.dp, bottom = 6.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        Box(Modifier.clip(CircleShape).clickable(enabled = a.phase != Phase.THINKING, onClickLabel = "Talk or stop", onClick = a.tapOrb)) {
                            LenaAvatar(32.dp, label = "Lena")
                        }
                        Text(
                            if (a.phase == Phase.IDLE && last?.done == true) "Lena" else a.status,
                            style = MaterialTheme.typography.titleSmall, color = ink, maxLines = 1, overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.weight(1f, fill = expanded),
                        )
                        if (a.phase == Phase.THINKING) CircularProgressIndicator(Modifier.size(16.dp), color = glowColors[0], strokeWidth = 2.dp)
                        else Wave(a, glowColors[0], bars = 4, height = 16.dp)
                        MoreMenu(a, ink)
                    }
                    if (expanded) Column(
                        Modifier.weight(1f, fill = false).padding(start = 6.dp, end = 10.dp, top = 8.dp, bottom = 10.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        if (last != null) FollowingScroll(a, Modifier.weight(1f, fill = false).heightIn(max = (LocalConfiguration.current.screenHeightDp * 0.45f).dp)) {
                            Text(last.shown, style = MaterialTheme.typography.bodySmall, color = ink.copy(alpha = 0.6f), maxLines = 2)
                            Spacer(Modifier.height(6.dp))
                            Answer(last, MaterialTheme.typography.bodyLarge, ink, Color.White.copy(alpha = 0.14f))
                        }
                        Notes(a, ink, Color(0xFFFFB4AB))
                        if (a.answered && !cramped) Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                            TextButton(onClick = a.tapOrb) { Text("Reply", color = glowColors[0]) }
                            TextButton(onClick = a.copy) { Text("Copy", color = glowColors[0]) }
                        }
                    }
                }
            }
            if (a.typing) TypeBar(
                a, Modifier.align(Alignment.BottomCenter).fillMaxWidth().navigationBarsPadding().imePadding().padding(12.dp).keepsTaps(),
            )
        }
    }

    // ---- 6. Subtitles: her words at the bottom of the screen, nothing else ----------------------

    /** The Subtitles look: no panel, just her words at the bottom like film subtitles. */
    @Composable
    private fun SubtitlesLook(a: AskUi) {
        val ink = Color.White
        val shadow = Shadow(Color.Black, Offset(0f, 2f), 8f)
        val last = a.last
        val cramped = cramped()
        Box(Modifier.fillMaxSize().closesOnTap(a)) {
            Column(
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(10.dp),
                modifier = Modifier.align(Alignment.BottomCenter).fillMaxWidth()
                    .background(Brush.verticalGradient(listOf(if (cramped) Color.Black.copy(alpha = 0.5f) else Color.Transparent, Color.Black.copy(alpha = 0.6f), Color.Black.copy(alpha = 0.88f))))
                    .navigationBarsPadding().imePadding().padding(start = 24.dp, end = 24.dp, top = if (cramped) 24.dp else 96.dp, bottom = 12.dp),
            ) {
                Text("LENA", style = MaterialTheme.typography.labelMedium.copy(letterSpacing = 3.sp, shadow = shadow), color = glowColors[0])
                FollowingScroll(a, Modifier.weight(1f, fill = false).heightIn(max = (LocalConfiguration.current.screenHeightDp * 0.4f).dp).fillMaxWidth()) {
                    val big = MaterialTheme.typography.titleLarge.copy(shadow = shadow, lineHeight = 30.sp)
                    when {
                        a.phase == Phase.LISTENING -> Text(
                            a.heard.ifBlank { "Listening…" }, style = big.copy(fontStyle = FontStyle.Italic),
                            color = ink.copy(alpha = 0.75f), textAlign = TextAlign.Center, modifier = Modifier.fillMaxWidth(),
                        )
                        last != null -> Box(Modifier.fillMaxWidth(), contentAlignment = Alignment.Center) {
                            Answer(last, big, ink, Color.White.copy(alpha = 0.16f), TextAlign.Center)
                        }
                        else -> Text(if (a.typing) "Type to Lena" else "Tap the mic to talk", style = big, color = ink.copy(alpha = 0.7f),
                            textAlign = TextAlign.Center, modifier = Modifier.fillMaxWidth())
                    }
                }
                Notes(a, ink, Color(0xFFFFB4AB), TextAlign.Center)
                if (a.typing) TypeBar(a, Modifier.keepsTaps(), leading = { MoreMenu(a, MaterialTheme.colorScheme.onSurfaceVariant) })
                else Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(20.dp),
                    modifier = Modifier.keepsTaps(),
                ) {
                    IconButton(onClick = a.toggleTyping) { Icon(Icons.Outlined.Keyboard, "Type", tint = ink.copy(alpha = 0.8f)) }
                    Box(contentAlignment = Alignment.Center) {
                        TalkButton(a, 48.dp, Color.White.copy(alpha = 0.16f), ink)
                    }
                    MoreMenu(a, ink.copy(alpha = 0.8f))
                }
            }
        }
    }
}
