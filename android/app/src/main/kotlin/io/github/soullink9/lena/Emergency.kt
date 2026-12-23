package io.github.soullink9.lena

import android.Manifest
import android.app.Activity
import android.app.Application
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.media.AudioAttributes
import android.media.RingtoneManager
import android.os.Bundle
import android.os.SystemClock
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.MainScope
import kotlinx.coroutines.async
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.distinctUntilChangedBy
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull
import org.json.JSONArray
import org.json.JSONObject

/**
 * An emergency as the Lena integration tells this display (its emergency.py): what's wrong and where, what to do,
 * what to say out loud and the buttons to answer with. All its words are written there, so an app that's a little
 * older still says the right thing.
 */
data class EmergencyNow(
    val id: String,
    val round: Int, // goes up each time she calls everyone again: said once for each
    val title: String,
    val about: String,
    val advice: String,
    val say: String,
    val sound: Boolean, // the alarm first; not on the display someone called for help from, who needs to hear her
    val rehearsal: Boolean,
    val buttons: List<Answer>,
) {
    /** A button: what it says, and the answer it stands for. */
    data class Answer(val answer: String, val title: String)

    companion object {
        fun of(o: JSONObject): EmergencyNow {
            val buttons = o.optJSONArray("buttons") ?: JSONArray()
            return EmergencyNow(
                id = o.getString("id"),
                round = o.optInt("round"),
                title = o.optString("title"),
                about = o.optString("about"),
                advice = o.optString("advice"),
                say = o.optString("say"),
                sound = o.optBoolean("sound", true),
                rehearsal = o.optBoolean("rehearsal"),
                buttons = List(buttons.length()) { i ->
                    buttons.getJSONObject(i).let { Answer(it.optString("answer"), it.optString("title")) }
                },
            )
        }
    }
}

/**
 * Whether there's an emergency, on a wall display. Every sync asks ([DisplaySync]), and on the screens that don't sync
 * (the camera, the sheet, what's ringing) this does ([followScreens]), so she's heard whatever is on the display as
 * long as it's Lena's. With the screen off, or another app in front, Android lets no app do this: that's why the
 * phones are called too, and why she's an extra beside real alarms.
 */
object Emergencies {
    private val current = MutableStateFlow<EmergencyNow?>(null)

    /** What's going on, or null. */
    val now: StateFlow<EmergencyNow?> = current

    /** Whether its screen is in front. */
    @Volatile var showing = false

    private var told = 0L

    /** How long since the integration last said how it stands, on the clock that doesn't jump. */
    val silentFor: Long get() = SystemClock.elapsedRealtime() - told

    /** What the integration says now: its screen opens, changes, or (null) closes by itself. */
    fun update(c: Context, answer: JSONObject?) {
        told = SystemClock.elapsedRealtime()
        val emergency = answer?.let { runCatching { EmergencyNow.of(it) }.getOrNull() }
        if (emergency == null) {
            current.value = null
            return
        }
        Calls.quietHere() // a call ringing here can wait too; the integration has ended the ones going on
        // Something ringing would drown her out, and can wait: it rings again in ten minutes.
        if (Ringing.now.value != null) Ringing.snooze(c)
        if (current.value?.id != emergency.id) Logs.i("Emergency", "${if (emergency.rehearsal) "Rehearsal: " else ""}${emergency.about}")
        current.value = emergency
        if (!showing) c.startActivity(Intent(c, EmergencyActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    }

    /** Someone answered here, but Home Assistant can't be told: this display stops until it hears from it again. */
    fun quietHere() {
        current.value = null
    }

    /** Follows Lena's screens (set up in [LenaApp]): asks from whichever is in front, when that screen doesn't sync. */
    fun followScreens(app: Application) {
        val scope = MainScope()
        var asking: Job? = null
        app.registerActivityLifecycleCallbacks(object : Application.ActivityLifecycleCallbacks {
            override fun onActivityResumed(activity: Activity) {
                asking?.cancel()
                if (DashboardActivity.isWallDisplay(activity)) asking = scope.launch { DisplaySync.watchEmergencies(activity.applicationContext) }
            }
            override fun onActivityPaused(activity: Activity) {
                asking?.cancel()
            }
            override fun onActivityCreated(activity: Activity, savedInstanceState: Bundle?) {}
            override fun onActivityStarted(activity: Activity) {}
            override fun onActivityStopped(activity: Activity) {}
            override fun onActivitySaveInstanceState(activity: Activity, outState: Bundle) {}
            override fun onActivityDestroyed(activity: Activity) {}
        })
    }
}

/**
 * The emergency screen of a wall display: what's wrong, where and what to do, as big as it fits, with the answers as
 * buttons. Each time she calls everyone again ([EmergencyNow.round]) it sounds the alarm and says it at full volume
 * ([withEmergencyFocus]), then listens for an answer until the next time. It closes by itself once someone at home has
 * answered, or it's over.
 */
class EmergencyActivity : ComponentActivity() {

    private companion object {
        /** How long the alarm sounds before she speaks. */
        const val ALARM_MS = 3_000L
        /** A voice that hasn't started by then is given up for the other one. */
        const val VOICE_MS = 5_000L
        /** With nothing heard from Home Assistant for this long, this display goes on by itself, this often. */
        const val ALONE_MS = 45_000L
        /** The longest her reply to an answer keeps the screen. */
        const val REPLY_MS = 8_000L
        val RED = Color(0xFFB00020)
        /** A rehearsal looks different from the real thing, from across a room. */
        val REHEARSAL = Color(0xFF1F4E79)
    }

    // Dark on a TV (Tv.darkOnTv).
    override fun attachBaseContext(newBase: Context) {
        super.attachBaseContext(newBase)
        Tv.darkOnTv(this, newBase)
    }

    private var telling: Job? = null
    /** The round she said last, so each is said once however often this screen comes and goes. */
    private var said: Pair<String, Int>? = null
    private var replying: Job? = null
    private val listening = mutableStateOf(false)
    /** What she said back to an answer, shown in the place of the buttons. */
    private val reply = mutableStateOf<String?>(null)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setShowWhenLocked(true)
        setTurnScreenOn(true)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        window.attributes = window.attributes.also { it.screenBrightness = WindowManager.LayoutParams.BRIGHTNESS_OVERRIDE_FULL }
        DisplaySync.watch(this)
        enableEdgeToEdge()
        setContent { LenaTheme { Screen() } }
    }

    /** In front: says it, now and each time it's due again. */
    override fun onResume() {
        super.onResume()
        Emergencies.showing = true
        Busy.set(this, true) // no screensaver over it, and no speaking first
        telling = lifecycleScope.launch { rounds() }
    }

    override fun onPause() {
        Emergencies.showing = false
        telling?.cancel()
        listening.value = false
        super.onPause()
    }

    override fun onDestroy() {
        Busy.set(this, false)
        WallDisplay.touched()
        super.onDestroy()
    }

    /** Tells each round as it comes. What changes within one (the water is off now) shows on screen, and is said the next time. */
    private suspend fun rounds() =
        Emergencies.now.distinctUntilChangedBy { it?.let { now -> now.id to now.round } }.collectLatest { if (it != null) tell(it) }

    /**
     * One round: the alarm, what she says, then listening until the next round takes its place (which cancels this).
     * When Home Assistant can't be reached any more, no round comes, and this display goes on by itself.
     */
    private suspend fun tell(emergency: EmergencyNow) {
        replying?.join()
        while (true) {
            val round = emergency.id to emergency.round
            if (said != round) {
                withEmergencyFocus(this) {
                    if (emergency.sound) alarm()
                    speak(emergency.say)
                }
                said = round
            }
            val since = SystemClock.elapsedRealtime()
            // Not a child of this: a request that hangs can't be cancelled, and would hold up the next round.
            val hearing = lifecycleScope.launch { listen() }
            try {
                while (minOf(Emergencies.silentFor, SystemClock.elapsedRealtime() - since) < ALONE_MS) delay(1_000)
            } finally {
                hearing.cancel()
            }
            said = null
        }
    }

    /** The device's alarm sound, for a moment: it wakes people better than a voice does. */
    private suspend fun alarm() {
        val ringtone = runCatching {
            RingtoneManager.getRingtone(this, Ringing.sound(this))?.apply {
                audioAttributes = AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANT)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build()
                play()
            }
        }.onFailure { Logs.w("Emergency", "Couldn't play the alarm sound", it) }.getOrNull() ?: return
        try {
            delay(ALARM_MS)
        } finally {
            ringtone.stop()
        }
    }

    /**
     * Says it on this device, also when her replies aren't read aloud or go to a speaker: with the voice chosen in
     * Settings, plainly (no mood), or with the other one when that doesn't start in time.
     */
    private suspend fun speak(text: String) {
        val house: () -> Mouth? = { HomeAssistant.from(this)?.let { HaMouth(it, Room.voiceEngine(this)) } }
        val device: () -> Mouth? = { PhoneMouth(this) }
        val hers = Prefs.speaking(this) == Speaking.HOME_ASSISTANT || Room.speaksThroughSpeaker(this)
        for (voice in if (hers) listOf(house, device) else listOf(device, house)) if (says(voice() ?: continue, text)) return
        Logs.e("Emergency", "Neither Home Assistant's voice nor this device's could say it")
    }

    /** Whether [voice] said it, or at least began to. */
    private suspend fun says(voice: Mouth, text: String): Boolean {
        var began = false
        voice.onPiece = { began = true }
        // Not a child of this: a request that hangs can't be cancelled, and would keep the other voice waiting.
        val saying = lifecycleScope.async { voice.say(text) }
        try {
            withTimeoutOrNull(VOICE_MS) { while (!began && saying.isActive) delay(50) }
            if (began) saying.await()
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            Logs.w("Emergency", "A voice stopped partway", e)
        } finally {
            saying.cancel()
            voice.stop()
            voice.release()
        }
        return began
    }

    /**
     * Listens for an answer, again and again until this is cancelled; the integration knows which words are one. With
     * the way of hearing chosen in Settings, or Home Assistant's when the device's own doesn't work.
     */
    private suspend fun listen() {
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) return
        withTimeoutOrNull(1_000) { while (WakeListener.micsOpen > 0) delay(50) }
        val device: () -> Ear? = { PhoneEar(this).takeIf { Prefs.hearing(this) == Hearing.PHONE && PhoneEar.available(this) } }
        val house: () -> Ear? = { HomeAssistant.from(this)?.let { HaEar(this, it, Room.sttEngine(this)) } }
        for (choose in listOf(device, house)) {
            val ear = choose() ?: continue
            try {
                while (true) {
                    listening.value = true
                    val words = ear.listen({}, {})
                    if (words.isNotBlank() && answer(words = words)) {
                        listening.value = false
                        replying?.join()
                    }
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                // The buttons still work, and it listens again after the next round.
                Logs.w("Emergency", "Couldn't listen for an answer", e)
            } finally {
                listening.value = false
                ear.release()
            }
        }
    }

    /**
     * Passes an answer on: a [button]'s, or the [words] someone said. Returns whether it was one, and shows and says
     * what she says back ([replying]).
     */
    private suspend fun answer(button: String? = null, words: String? = null): Boolean {
        var alone = false
        val back = try {
            val device = Room.info(this).value?.deviceId ?: return false
            HomeAssistant.from(this)?.answerEmergency(device, button, words) ?: return false
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            Logs.w("Emergency", "Couldn't pass the answer on to Home Assistant", e)
            if (button == null) return false
            alone = true
            "I can't reach Home Assistant, so nobody else heard that. It's quiet here until I can."
        }
        reply.value = back
        replying = lifecycleScope.launch {
            withTimeoutOrNull(REPLY_MS) { withSpeechFocus(this@EmergencyActivity) { speak(back) } }
            if (alone) Emergencies.quietHere()
            reply.value = null
        }
        return true
    }

    /** Someone pressed a button: she stops talking at once. */
    private fun pressed(answer: String) {
        telling?.cancel()
        listening.value = false
        said = Emergencies.now.value?.let { it.id to it.round } // whoever pressed it has heard enough of this one
        telling = lifecycleScope.launch {
            answer(button = answer)
            // It may still be going: someone needs help, or it's a rehearsal.
            rounds()
        }
    }

    /** What's wrong, where, what to do, and the answers. Scrolls where it doesn't fit, so no button is out of reach. */
    @OptIn(ExperimentalLayoutApi::class)
    @Composable
    private fun Screen() {
        val now by Emergencies.now.collectAsState()
        LaunchedEffect(now) {
            if (now == null) {
                replying?.join()
                finish()
            }
        }
        BackHandler { } // it goes when someone answers
        val emergency = now
        Box(Modifier.fillMaxSize().background(if (emergency?.rehearsal == true) REHEARSAL else RED), contentAlignment = Alignment.Center) {
            Column(
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(20.dp),
                modifier = Modifier.verticalScroll(rememberScrollState()).safeDrawingPadding().padding(32.dp).widthIn(max = 960.dp),
            ) {
                if (emergency != null) {
                    if (emergency.rehearsal) Words("This is only a rehearsal", MaterialTheme.typography.headlineMedium)
                    Words(emergency.title, MaterialTheme.typography.displayLarge, FontWeight.Bold)
                    Words(emergency.about, MaterialTheme.typography.headlineMedium)
                    Words(emergency.advice, MaterialTheme.typography.headlineSmall)
                }
                val back = reply.value
                if (back != null) Words(back, MaterialTheme.typography.headlineSmall, FontWeight.Bold)
                else if (emergency != null) {
                    FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(16.dp, Alignment.CenterHorizontally),
                        verticalArrangement = Arrangement.spacedBy(16.dp),
                        modifier = Modifier.padding(top = 12.dp),
                    ) {
                        emergency.buttons.forEach { button ->
                            Button(
                                onClick = { pressed(button.answer) },
                                colors = ButtonDefaults.buttonColors(containerColor = Color.White, contentColor = Color.Black),
                                modifier = Modifier.heightIn(min = 72.dp).widthIn(min = 200.dp).focusOutline(),
                            ) { Text(button.title, style = MaterialTheme.typography.headlineSmall) }
                        }
                    }
                    if (listening.value) emergency.buttons.firstOrNull()?.let {
                        Words("Listening. Say “${it.title}”, or press a button.", MaterialTheme.typography.titleLarge)
                    }
                }
            }
        }
    }

    @Composable
    private fun Words(text: String, style: androidx.compose.ui.text.TextStyle, weight: FontWeight? = null) =
        Text(text, style = style, color = Color.White, fontWeight = weight, textAlign = TextAlign.Center)
}
