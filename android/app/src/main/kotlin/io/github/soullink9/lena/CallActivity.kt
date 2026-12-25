package io.github.soullink9.lena

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.media.AudioAttributes
import android.media.AudioManager
import android.media.RingtoneManager
import android.media.ToneGenerator
import android.os.Bundle
import android.os.SystemClock
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Call
import androidx.compose.material.icons.outlined.CallEnd
import androidx.compose.material.icons.outlined.Cameraswitch
import androidx.compose.material.icons.outlined.Mic
import androidx.compose.material.icons.outlined.MicOff
import androidx.compose.material.icons.outlined.Videocam
import androidx.compose.material.icons.outlined.VideocamOff
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.lifecycle.lifecycleScope
import java.io.IOException
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.TimeoutCancellationException
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import org.json.JSONException
import org.json.JSONObject

/**
 * A call between two rooms ([Calls]), on the whole screen from beginning to end: choosing a room, ringing there or
 * ringing here, talking, and why it's over.
 *
 * Until somebody answers, the microphone is closed on both sides ([CallSound] is only made then), but for hearing your
 * wake word while it rings, as on the wall display's other screens. Answering takes a person: a button here, or her name
 * and "answer". Cameras stay off until the person in front of one turns it on; answering with the video button or asking
 * for a video call does. What's open shows at the top, all the time.
 *
 * Leaving this screen hangs up: a call can't go on where nobody sees it.
 */
class CallActivity : ComponentActivity() {

    companion object {
        private const val EXTRA_CALL = "call"
        private const val EXTRA_PLACE = "place"
        private const val EXTRA_VIDEO = "video"
        private const val EXTRA_RINGING = "ringing"

        /** Why it's over stays on the screen this long. */
        private const val OVER_MS = 5_000L

        /** A press this soon after the ringing screen came up was meant for what was there before. */
        private const val STRAY_MS = 800L

        /** Ringing: a moment of the sound, then a pause to be heard in. */
        private const val RING_MS = 2_500L
        private const val PAUSE_MS = 3_500L
        private const val SOFTLY = 0.25f

        /** Not hearing from Home Assistant for this long while it rings, nobody can be waiting any more. */
        private const val SILENT_MS = 20_000L
        private const val WORDS_MS = 8_000L

        /** Nobody has said anything on either side for this long: they've walked away. */
        private const val ASLEEP_MS = 5 * 60_000L

        private fun intent(c: Context) = Intent(c, CallActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)

        /** To choose which room to call. */
        fun choosing(c: Context): Intent = intent(c)

        /** For a call she was asked for. */
        fun calling(c: Context, next: Calls.Next): Intent =
            intent(c).putExtra(EXTRA_CALL, next.call).putExtra(EXTRA_PLACE, next.place).putExtra(EXTRA_VIDEO, next.video)

        /** For one that's ringing here. */
        fun ringing(c: Context, ring: Calls.Ring): Intent =
            intent(c).putExtra(EXTRA_CALL, ring.id).putExtra(EXTRA_PLACE, ring.title).putExtra(EXTRA_VIDEO, ring.video).putExtra(EXTRA_RINGING, true)

        private val BACKGROUND = Color(0xFF101418)
        private val PLATE = Color(0xB3000000)
        private val GREEN = Color(0xFF2E7D32)
        private val RED = Color(0xFFB3261E)
    }

    /** How far the call has come. */
    private enum class Stage { CHOOSING, RINGING_THERE, RINGING_HERE, CONNECTING, TALKING, OVER }

    // Dark on a TV (Tv.darkOnTv).
    override fun attachBaseContext(newBase: Context) {
        super.attachBaseContext(newBase)
        Tv.darkOnTv(this, newBase)
    }

    private val stage = mutableStateOf(Stage.CHOOSING)
    /** The other side: a room, a phone's name, or while it rings here the whole line ("The Kitchen is calling"). */
    private val with = mutableStateOf("")
    private val lost = mutableStateOf(false) // the connection, on either side, for a moment
    private val muted = mutableStateOf(false)
    private val theyMuted = mutableStateOf(false)
    private val problem = mutableStateOf<String?>(null)
    private val why = mutableStateOf("") // it's over
    private val since = mutableLongStateOf(0L)
    private val filming = mutableStateOf(false) // this device's camera is on, or being opened
    private val seen = mutableStateOf(false) // a picture of the other side is on the screen
    private val listening = mutableStateOf(false) // for "answer", after her name
    private val byName = mutableStateOf(false) // her name is being listened for

    private var call: String? = null
    private var askedHer = false // for this call: she says how it ended, as you may be across the room
    private var video = false
    private var cameUp = 0L
    @Volatile private var link: CallLink? = null
    @Volatile private var sound: CallSound? = null
    /** What the other side was told about this side's camera, while it's on. */
    private var cameraSaid: String? = null
    private var ring: Job? = null
    private var watching: Job? = null
    private var leaving: Job? = null
    private var tone: ToneGenerator? = null
    @Volatile private var sender: PictureSender? = null
    private lateinit var theirs: TheirPicture

    /** Android's answer to being asked for the microphone or the camera. */
    private var allowed: CompletableDeferred<Boolean>? = null
    private val asking = registerForActivityResult(ActivityResultContracts.RequestPermission()) { allowed?.complete(it) }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setShowWhenLocked(true)
        setTurnScreenOn(true)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        volumeControlStream = AudioManager.STREAM_VOICE_CALL
        Calls.showing = true
        Busy.set(this, true) // no screen saver over it, and she doesn't speak first
        theirs = TheirPicture(this, needsWhole = { link?.tell("""{"type":"whole_picture"}""") }, onShown = { shown ->
            runOnUiThread { if (shown) seen.value = true else problem.value = "This device can't show their picture" }
        })
        SystemBarStyle.dark(Color.Transparent.toArgb()).let { enableEdgeToEdge(it, it) } // it's dark, whatever the theme
        setContent { LenaTheme { Screen() } }
        begin(intent)
    }

    /** Another call while this one's screen is still up: the old one is over, or it was still being chosen. */
    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        if (stage.value == Stage.CHOOSING || stage.value == Stage.OVER) begin(intent)
    }

    override fun onStart() {
        super.onStart()
        leaving?.cancel()
    }

    /**
     * Not on the screen any more: it's over, unless that's only an alarm ringing over it for a moment. The camera goes
     * off either way, as its picture has nowhere to show.
     */
    override fun onStop() {
        super.onStop()
        if (isChangingConfigurations) return
        filming.value = false
        leaving = lifecycleScope.launch {
            delay(1_000) // the alarm's screen says that it's there a little later
            while (Ringing.now.value != null && AppVisible.now) delay(500)
            leave()
        }
    }

    override fun onDestroy() {
        close()
        Calls.showing = false
        Busy.set(this, false)
        WallDisplay.waitAgain()
        super.onDestroy()
    }

    // ---- From beginning to end -----------------------------------------------------------------------

    private fun begin(intent: Intent) {
        close()
        watching?.cancel()
        call = intent.getStringExtra(EXTRA_CALL)
        with.value = intent.getStringExtra(EXTRA_PLACE).orEmpty()
        video = intent.getBooleanExtra(EXTRA_VIDEO, false)
        cameUp = SystemClock.elapsedRealtime()
        listOf(lost, muted, theyMuted, filming, seen).forEach { it.value = false }
        problem.value = null
        askedHer = false
        val calling = call
        when {
            calling == null -> stage.value = Stage.CHOOSING
            intent.getBooleanExtra(EXTRA_RINGING, false) -> ringHere(calling)
            else -> {
                askedHer = true
                connect(calling)
            }
        }
    }

    /** Someone chose [place] to call. */
    private fun choose(place: CallPlace, withVideo: Boolean) {
        if (stage.value != Stage.CHOOSING) return
        with.value = place.name
        video = withVideo
        stage.value = Stage.CONNECTING
        lifecycleScope.launch {
            try {
                val ha = HomeAssistant.from(this@CallActivity) ?: throw IOException("Home Assistant isn't connected")
                connect(ha.startCall(Room.id(this@CallActivity), place.name, withVideo, anyway = place.state == "quiet"))
            } catch (e: HaHttpException) {
                if (e.code == 409) over("It can't ring in ${CallWords.the(place.name)} right now") else failed(e)
            } catch (e: IOException) {
                failed(e)
            } catch (e: JSONException) {
                failed(e)
            }
        }
    }

    private fun failed(e: Exception) {
        Logs.w("Call", "Couldn't start a call", e)
        over("Home Assistant can't be reached")
    }

    /** Connects this side to [id]: to make it ring there, or to answer it. The microphone's permission first. */
    private fun connect(id: String) {
        call = id
        stage.value = Stage.CONNECTING
        lifecycleScope.launch {
            if (!allows(Manifest.permission.RECORD_AUDIO)) return@launch over("Lena isn't allowed to use the microphone")
            if (call != id || stage.value != Stage.CONNECTING) return@launch
            val ha = HomeAssistant.from(this@CallActivity) ?: return@launch over("Home Assistant isn't connected")
            val now = ha.callLink(Room.id(this@CallActivity), id, Told(id))
            link = now // first, as its threads use it
            now.open()
        }
    }

    /** What comes over the link, on its threads; what changes the screen goes on on the main one, if it's still this call. */
    private inner class Told(private val id: String) : CallLink.Listener {
        private fun here(block: () -> Unit) = runOnUiThread { if (call == id && stage.value != Stage.OVER && !isDestroyed) block() }

        override fun told(message: String) {
            val said = try {
                JSONObject(message)
            } catch (e: JSONException) {
                return Logs.w("Call", "Home Assistant said something a call doesn't know", e)
            }
            // At once, not on the main thread: the connection may drop right after.
            said.optString("key").takeIf { it.isNotBlank() }?.let { link?.key = it }
            if (said.optString("type") == "whole_picture") sender?.whole() else here { told(said) }
        }

        override fun sound(samples: ShortArray) {
            sound?.heard?.add(samples)
        }
        override fun picture(h264: ByteArray, whole: Boolean) = theirs.add(h264, whole)
        override fun needsWhole() {
            sender?.whole()
        }
        override fun dropped() = here {
            lost.value = true
            sound?.heard?.clear()
        }
        override fun ended(refused: Boolean) = here { over(if (refused) "The call is over" else "The connection was lost", spoken = !refused) }
    }

    private fun told(said: JSONObject) {
        when (said.optString("type")) {
            "ringing" -> {
                stage.value = Stage.RINGING_THERE
                tone(AudioManager.STREAM_MUSIC, ToneGenerator.TONE_SUP_RINGTONE)
            }
            "talking" -> {
                with.value = said.optString("place")
                lost.value = false
                theyMuted.value = !said.optBoolean("microphone", true)
                theirCamera(said.optJSONObject("camera"))
                if (stage.value != Stage.TALKING) talk()
                else {
                    // Back after a lost connection: what was said meanwhile may not have reached the other side.
                    link?.tell(JSONObject().put("type", "microphone").put("on", !muted.value).toString())
                    cameraSaid?.let { link?.tell(it) }
                    sender?.whole()
                }
            }
            "waiting" -> {
                lost.value = true
                sound?.heard?.clear()
                theirCamera(null)
            }
            "microphone" -> {
                theyMuted.value = !said.optBoolean("on", true)
                if (theyMuted.value) sound?.heard?.clear()
            }
            "camera" -> theirCamera(said.optJSONObject("camera"))
            "over" -> {
                val place = CallWords.the(with.value)
                when (said.optString("why")) {
                    "declined" -> over("Nobody in $place can talk now", spoken = true)
                    "no_answer" -> over("Nobody answered in $place", spoken = true)
                    "lost" -> over("The connection was lost", spoken = true)
                    "emergency" -> finish()
                    else -> over("The call is over")
                }
            }
        }
    }

    private fun theirCamera(camera: JSONObject?) {
        val size = camera?.let { PictureSize(it.optInt("width"), it.optInt("height")) }
        val now = if (size == null || size.width !in 16..4096 || size.height !in 16..4096) null else TheirCamera(size, camera.optInt("turn") / 90 * 90 % 360)
        if (now == theirs.camera) return
        seen.value = false
        theirs.camera = now
    }

    /** Somebody answered: now, and only now, the microphone opens. */
    private fun talk() {
        stage.value = Stage.TALKING
        since.longValue = SystemClock.elapsedRealtime()
        ring?.cancel()
        quiet()
        val now = CallSound(this, onPiece = { link?.send(it) }, onProblem = { said -> runOnUiThread { problem.value = said } })
        sound = now
        now.start()
        // Heard on both sides, so nobody is on without knowing it.
        tone(AudioManager.STREAM_VOICE_CALL, ToneGenerator.TONE_PROP_ACK, 200)
        if (video) film(true)
        watching = lifecycleScope.launch {
            while (true) {
                delay(10_000)
                if (SystemClock.elapsedRealtime() - now.lastVoice > ASLEEP_MS) {
                    hangUp("Nobody had said anything for a while, so the call ended")
                }
            }
        }
    }

    private fun mute(on: Boolean) {
        muted.value = on
        sound?.muted = on
        link?.tell(JSONObject().put("type", "microphone").put("on", !on).toString())
    }

    /** Turns this device's camera on or off; [MyCamera] does the rest. */
    private fun film(on: Boolean) {
        if (!on) {
            filming.value = false
            return
        }
        lifecycleScope.launch {
            if (ShowCamera.lenses(this@CallActivity).isEmpty()) return@launch
            if (allows(Manifest.permission.CAMERA)) filming.value = stage.value == Stage.TALKING
            else problem.value = "Lena isn't allowed to use the camera"
        }
    }

    private suspend fun allows(permission: String): Boolean {
        if (checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED) return true
        val answer = CompletableDeferred<Boolean>().also { allowed = it }
        asking.launch(permission)
        return answer.await()
    }

    /** Someone here hangs up, or gives up calling. */
    private fun hangUp(words: String = "The call is over") {
        link?.tell("""{"type":"hang_up"}""")
        over(words)
    }

    /** Leaves the screen, whatever is going on. */
    private fun leave() {
        when (stage.value) {
            Stage.RINGING_HERE -> call?.let { Calls.decline(this, it) }
            Stage.CHOOSING, Stage.OVER -> Unit
            else -> link?.tell("""{"type":"hang_up"}""")
        }
        close()
        finish()
    }

    /** Everything that's open closes: the microphone, the camera, the connection and whatever sounds. */
    private fun close() {
        watching?.cancel()
        ring?.cancel()
        quiet()
        filming.value = false
        sound?.stop()
        sound = null
        theirs.camera = null
        link?.close()
        link = null
    }

    /**
     * It's over: says why on the screen for a moment, then goes. [spoken]: it ended before it began, so when she was
     * asked for it she says so, since whoever asked may be too far away to read.
     */
    private fun over(words: String, spoken: Boolean = false) {
        if (stage.value == Stage.OVER) return
        val early = stage.value != Stage.TALKING
        close()
        call?.let { Calls.over(it) }
        stage.value = Stage.OVER
        why.value = words
        if (spoken && early && askedHer && Prefs.speaking(this) != Speaking.OFF) {
            DisplaySync.say(this, "$words.", listen = false)
            return finish()
        }
        watching = lifecycleScope.launch {
            delay(OVER_MS)
            finish()
        }
    }

    // ---- Ringing here ------------------------------------------------------------------------------------

    private fun ringHere(id: String) {
        stage.value = Stage.RINGING_HERE
        val softly = Calls.ringing.value?.softly == true
        ring = lifecycleScope.launch {
            launch {
                // It stops when the integration says so: they gave up, or another display here answered.
                while (Calls.ringing.value?.id == id && Calls.silentFor < SILENT_MS) delay(250)
                over("It stopped ringing")
            }
            answerByVoice(this, id, softly)
        }
    }

    /** The device's ringtone in bursts, at the volume that suits the moment; after the first, she says who it is. */
    private suspend fun ringing(softly: Boolean) {
        val uri = RingtoneManager.getActualDefaultRingtoneUri(this, RingtoneManager.TYPE_RINGTONE)
            ?: RingtoneManager.getDefaultUri(RingtoneManager.TYPE_NOTIFICATION)
        var said = softly
        withSpeechFocus(this) {
            while (true) {
                val ringtone = runCatching {
                    RingtoneManager.getRingtone(this, uri)?.apply {
                        audioAttributes = AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANT)
                            .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build()
                        volume = if (softly) SOFTLY else 1f
                        play()
                    }
                }.onFailure { Logs.w("Call", "Couldn't play the ringtone", it) }.getOrNull()
                try {
                    delay(RING_MS)
                } finally {
                    ringtone?.stop()
                }
                if (!said) sayWho()
                said = true
                delay(PAUSE_MS)
            }
        }
    }

    /** "The Kitchen is calling", in her voice, unless she doesn't speak on this device. */
    private suspend fun sayWho() {
        val voice = when (Prefs.speaking(this)) {
            Speaking.HOME_ASSISTANT -> HomeAssistant.from(this)?.let { HaMouth(it, Room.voice(this)) }
            Speaking.OFF -> null
        } ?: return
        try {
            withTimeoutOrNull(WORDS_MS) { voice.say(with.value) }
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            Logs.w("Call", "Couldn't say who's calling", e)
        } finally {
            voice.stop()
            voice.release()
        }
    }

    /**
     * Rings, and where the wake word is on, a call can be answered from across the room: her name, then "answer" or "not now". Only
     * her name is listened for while it rings, on this device; what's said after it is heard the way questions are.
     */
    private suspend fun answerByVoice(scope: CoroutineScope, id: String, softly: Boolean) {
        var ringing = scope.launch { ringing(softly) }
        if (!Prefs.wakeWord(this) || !DashboardActivity.isWallDisplay(this)) return
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) return
        while (true) {
            // The screen behind this one lets go of the microphone a moment after it's gone.
            withTimeoutOrNull(1_000) { while (WakeListener.micsOpen > 0) delay(50) }
            val name = CompletableDeferred<Unit>()
            val wake = WakeListener(this, onHeard = { name.complete(Unit) }, onSilenced = { byName.value = false }, relay = false)
            try {
                byName.value = wake.start()
                if (!byName.value) return
                name.await()
            } finally {
                byName.value = false
                wake.stop()
            }
            ringing.cancel()
            ringing.join()
            withTimeoutOrNull(1_000) { while (WakeListener.micsOpen > 0) delay(50) }
            when (withTimeoutOrNull(WORDS_MS) { hear() }?.let(CallWords::answers)) {
                true -> return answer(withVideo = false)
                false -> return notNow()
                null -> if (Calls.ringing.value?.id != id) return
            }
            ringing = scope.launch { ringing(softly) }
        }
    }

    /** What someone says to a call that's ringing; null when this device can't hear them. */
    private suspend fun hear(): String? {
        val first = Ears.first(this)
        return hearWith(first) ?: if (first is PhoneEar) Ears.house(this)?.let { hearWith(it) } else null
    }

    private suspend fun hearWith(ear: Ear): String? {
        listening.value = true
        try {
            return ear.listen({}, {})
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            Logs.w("Call", "Couldn't hear whether to answer a call", e)
            return null
        } finally {
            listening.value = false
            ear.release()
        }
    }

    /** Somebody here answers. */
    private fun answer(withVideo: Boolean) {
        val id = call ?: return
        if (stage.value != Stage.RINGING_HERE) return
        ring?.cancel()
        Calls.over(id)
        video = withVideo
        connect(id)
    }

    private fun notNow() {
        if (stage.value != Stage.RINGING_HERE) return
        call?.let { Calls.decline(this, it) }
        close()
        finish()
    }

    /** Runs [does] unless that press was meant for whatever was on the screen before this one. */
    private fun meant(does: () -> Unit) {
        if (SystemClock.elapsedRealtime() - cameUp > STRAY_MS) does()
    }

    private fun tone(stream: Int, which: Int, ms: Int = -1) {
        quiet()
        tone = runCatching { ToneGenerator(stream, 60).also { it.startTone(which, ms) } }
            .onFailure { Logs.w("Call", "This device couldn't play a tone", it) }.getOrNull()
    }

    private fun quiet() {
        tone?.release()
        tone = null
    }

    // ---- The screen --------------------------------------------------------------------------------------

    @Composable
    private fun Screen() {
        BackHandler { if (stage.value == Stage.TALKING) hangUp() else leave() }
        Box(Modifier.fillMaxSize().background(BACKGROUND), contentAlignment = Alignment.Center) {
            // Always there, so the surface is by the time a picture comes; it covers nothing until then.
            if (stage.value == Stage.TALKING) AndroidView({ theirs.view }, Modifier.align(Alignment.Center).clipToBounds())
            if (stage.value == Stage.TALKING && !seen.value) Box(Modifier.fillMaxSize().background(BACKGROUND))
            Box(Modifier.fillMaxSize().safeDrawingPadding().padding(20.dp)) {
                when (stage.value) {
                    Stage.CHOOSING -> Rooms(Modifier.align(Alignment.Center))
                    Stage.TALKING -> Talking()
                    else -> Column(
                        Modifier.align(Alignment.Center).verticalScroll(rememberScrollState()),
                        horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(24.dp),
                    ) { Before() }
                }
            }
        }
    }

    /** Ringing, there or here, and why it's over. */
    @OptIn(ExperimentalLayoutApi::class)
    @Composable
    private fun Before() {
        val big = MaterialTheme.typography.displaySmall
        val row: @Composable (@Composable () -> Unit) -> Unit = { buttons ->
            FlowRow(horizontalArrangement = Arrangement.spacedBy(16.dp, Alignment.CenterHorizontally), verticalArrangement = Arrangement.spacedBy(16.dp)) { buttons() }
        }
        when (stage.value) {
            Stage.RINGING_HERE -> {
                Words(with.value, big)
                Words(if (video) "It's a video call. Nothing opens until you answer." else "The microphone opens when you answer.", MaterialTheme.typography.titleLarge)
                val careful = remember { FocusRequester() }
                LaunchedEffect(Unit) { runCatching { careful.requestFocus() } } // a remote's OK doesn't answer by accident
                row {
                    Wide("Answer", Icons.Outlined.Call, GREEN) { meant { answer(withVideo = false) } }
                    if (remember { ShowCamera.lenses(this).isNotEmpty() }) Wide("Answer with video", Icons.Outlined.Videocam, GREEN) { meant { answer(withVideo = true) } }
                    Wide("Not now", Icons.Outlined.CallEnd, RED, Modifier.focusRequester(careful)) { meant { notNow() } }
                }
                val name = remember { Prefs.wakePhrase(this).label }
                Words(when {
                    listening.value -> "Listening. Say “answer” or “not now”."
                    byName.value -> "Or say “$name”, then “answer” or “not now”"
                    else -> ""
                }, MaterialTheme.typography.titleMedium)
            }
            Stage.OVER -> Words(why.value, big)
            else -> {
                Words(with.value, big)
                Words(if (stage.value == Stage.RINGING_THERE) "Ringing" else "Connecting", MaterialTheme.typography.titleLarge)
                Wide("Hang up", Icons.Outlined.CallEnd, RED) { leave() }
            }
        }
    }

    /** The call itself: the other side's picture behind, this side's in the corner, what's on, and the buttons. */
    @OptIn(ExperimentalLayoutApi::class)
    @Composable
    private fun Talking() = Box(Modifier.fillMaxSize()) {
        var seconds by remember { mutableLongStateOf(0L) }
        LaunchedEffect(Unit) {
            while (true) {
                seconds = (SystemClock.elapsedRealtime() - since.longValue) / 1000
                delay(500)
            }
        }
        val lenses = remember { ShowCamera.lenses(this@CallActivity) }
        var front by remember { mutableStateOf(true) }
        // What's open, always there.
        Row(
            verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp),
            modifier = Modifier.align(Alignment.TopStart).clip(RoundedCornerShape(24.dp)).background(PLATE).padding(horizontal = 16.dp, vertical = 10.dp)
                .semantics(mergeDescendants = true) { liveRegion = LiveRegionMode.Polite },
        ) {
            val open = listOfNotNull("microphone".takeIf { !muted.value }, "camera".takeIf { filming.value })
            if (open.isNotEmpty()) Box(Modifier.size(12.dp).background(onAir, CircleShape))
            Text(if (open.isEmpty()) "Microphone and camera off" else open.joinToString(" and ").replaceFirstChar { it.uppercase() } + " on",
                style = MaterialTheme.typography.titleMedium, color = Color.White)
        }
        if (filming.value) lenses.firstOrNull { it.front == front }.let { it ?: lenses.firstOrNull() }?.let { lens ->
            MyCamera(lens, Modifier.align(Alignment.TopEnd).size(width = 200.dp, height = 150.dp))
        }
        val doing = when {
            lost.value -> "Waiting for the connection"
            theyMuted.value -> "Their microphone is off"
            else -> null
        }
        if (!seen.value) Column(Modifier.align(Alignment.Center), Arrangement.spacedBy(12.dp), Alignment.CenterHorizontally) {
            Words(with.value, MaterialTheme.typography.displaySmall)
            Words("%d:%02d".format(seconds / 60, seconds % 60), MaterialTheme.typography.titleLarge)
        }
        Column(Modifier.align(Alignment.BottomCenter), Arrangement.spacedBy(16.dp), Alignment.CenterHorizontally) {
            for (note in listOfNotNull(problem.value, doing, "${with.value} · %d:%02d".format(seconds / 60, seconds % 60).takeIf { seen.value })) {
                Text(note, style = MaterialTheme.typography.titleMedium, color = Color.White, textAlign = TextAlign.Center,
                    modifier = Modifier.clip(RoundedCornerShape(20.dp)).background(PLATE).padding(horizontal = 14.dp, vertical = 8.dp))
            }
            FlowRow(horizontalArrangement = Arrangement.spacedBy(20.dp, Alignment.CenterHorizontally), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Round(if (muted.value) Icons.Outlined.MicOff else Icons.Outlined.Mic, if (muted.value) "Turn the microphone on" else "Turn the microphone off",
                    if (muted.value) PLATE else Color(0xFF37474F)) { mute(!muted.value) }
                if (lenses.isNotEmpty()) Round(if (filming.value) Icons.Outlined.Videocam else Icons.Outlined.VideocamOff,
                    if (filming.value) "Turn the camera off" else "Turn the camera on", if (filming.value) Color(0xFF37474F) else PLATE) { film(!filming.value) }
                if (filming.value && lenses.size > 1) Round(Icons.Outlined.Cameraswitch, "Use the other camera", PLATE) { front = !front }
                Round(Icons.Outlined.CallEnd, "Hang up", RED) { hangUp() }
            }
        }
    }

    /** This device's camera while it's on: its picture for the other side, and the same small on this screen. */
    @Composable
    private fun MyCamera(lens: Lens, modifier: Modifier) {
        val screen = LocalView.current
        val turned = LocalConfiguration.current // a phone turned on its side: the camera starts again the right way up
        val own = remember { FittedSurface(this).also { it.setZOrderMediaOverlay(true) } } // over the other side's
        LaunchedEffect(lens, turned.orientation, screen.display?.rotation) {
            var made: PictureSender? = null
            try {
                ShowCamera.use(this@CallActivity, lens) { camera ->
                    val size = camera.filmed ?: throw IOException("The camera has no video a call can use")
                    val rotation = screen.display?.rotation ?: 0
                    camera.shape(rotation, size).let { own.fit(it.width.toFloat(), it.height.toFloat()) }
                    val pictures = withContext(Dispatchers.IO) { PictureSender(size) { bytes, whole -> link?.send(bytes, whole) } }
                    made = pictures
                    val turn = camera.film(pictures.surface, own.sized(size), rotation)
                    sender = pictures
                    val said = JSONObject().put("type", "camera").put("on", true).put("width", size.width).put("height", size.height).put("turn", turn).toString()
                    cameraSaid = said
                    link?.tell(said)
                    awaitCancellation()
                }
            } catch (e: Exception) {
                if (e is CancellationException && e !is TimeoutCancellationException) throw e
                Logs.w("Call", "This device's camera couldn't be used in a call", e)
                problem.value = "The camera couldn't be opened"
                filming.value = false
            } finally {
                cameraSaid = null
                link?.tell("""{"type":"camera","on":false}""")
                sender = null
                withContext(NonCancellable + Dispatchers.IO) { made?.stop() } // the camera is closed by now
            }
        }
        Box(modifier, contentAlignment = Alignment.TopEnd) { AndroidView({ own }, Modifier.clipToBounds()) }
    }

    /** Which room to call. */
    @OptIn(ExperimentalLayoutApi::class)
    @Composable
    private fun Rooms(modifier: Modifier) = Column(
        modifier.verticalScroll(rememberScrollState()).widthIn(max = 720.dp), Arrangement.spacedBy(20.dp), Alignment.CenterHorizontally,
    ) {
        var places by remember { mutableStateOf<List<CallPlace>?>(null) }
        var failed by remember { mutableStateOf(false) }
        var ask by remember { mutableStateOf<CallPlace?>(null) } // it should be quiet there
        LaunchedEffect(Unit) {
            while (true) {
                try {
                    val ha = HomeAssistant.from(this@CallActivity) ?: throw IOException("Home Assistant isn't connected")
                    places = ha.callPlaces(Room.id(this@CallActivity))
                    failed = false
                } catch (e: IOException) {
                    failed = true
                } catch (e: JSONException) {
                    failed = true
                }
                delay(5_000) // one may come back, or finish its call
            }
        }
        val quiet = ask
        val found = places
        Words(if (quiet != null) "It should be quiet in ${CallWords.the(quiet.name)} now" else "Call another room", MaterialTheme.typography.headlineMedium)
        when {
            quiet != null -> {
                Words("Someone may be asleep there, or Do not disturb is on. It can ring softly.", MaterialTheme.typography.titleMedium)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(16.dp, Alignment.CenterHorizontally), verticalArrangement = Arrangement.spacedBy(16.dp)) {
                    Wide("Ring softly", Icons.Outlined.Call, GREEN) { choose(quiet, withVideo = false) }
                    Wide("Don't call", Icons.Outlined.CallEnd, RED) { ask = null }
                }
            }
            found == null -> Words(if (failed) "Home Assistant can't be reached" else "Looking for rooms", MaterialTheme.typography.titleMedium)
            found.isEmpty() -> Words("There's no other room to call yet. Rooms with a wall display that shows Lena appear here.", MaterialTheme.typography.titleMedium)
            else -> FlowRow(horizontalArrangement = Arrangement.spacedBy(16.dp, Alignment.CenterHorizontally), verticalArrangement = Arrangement.spacedBy(16.dp)) {
                found.forEach { place ->
                    val off = when (place.state) { "away" -> "off"; "busy" -> "in a call"; else -> null }
                    Wide(if (off == null) place.name else "${place.name} ($off)", Icons.Outlined.Call, Color(0xFF37474F), enabled = off == null) {
                        if (place.state == "quiet") ask = place else choose(place, withVideo = false)
                    }
                }
            }
        }
        if (quiet == null) Wide("Close", null, PLATE) { leave() }
    }

    @Composable
    private fun Words(text: String, style: TextStyle) = Text(text, style = style, color = Color.White, textAlign = TextAlign.Center)

    @Composable
    private fun Wide(text: String, icon: ImageVector?, color: Color, modifier: Modifier = Modifier, enabled: Boolean = true, onClick: () -> Unit) = Button(
        onClick = onClick, enabled = enabled, modifier = modifier.heightIn(min = 72.dp).widthIn(min = 180.dp).focusOutline(),
        colors = ButtonDefaults.buttonColors(containerColor = color, contentColor = Color.White,
            disabledContainerColor = color.copy(alpha = 0.4f), disabledContentColor = Color.White.copy(alpha = 0.6f)),
    ) {
        if (icon != null) Icon(icon, null, Modifier.padding(end = 10.dp))
        Text(text, style = MaterialTheme.typography.titleLarge)
    }

    @Composable
    private fun Round(icon: ImageVector, does: String, color: Color, onClick: () -> Unit) = Box(
        contentAlignment = Alignment.Center,
        modifier = Modifier.size(72.dp).focusOutline().clip(CircleShape).background(color).clickable(role = Role.Button, onClick = onClick),
    ) { Icon(icon, does, Modifier.size(32.dp), tint = Color.White) }
}
