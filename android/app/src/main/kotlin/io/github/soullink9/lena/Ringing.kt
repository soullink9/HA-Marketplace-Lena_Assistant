package io.github.soullink9.lena

import android.app.Activity
import android.app.Application
import android.app.KeyguardManager
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.ServiceInfo
import android.media.AudioAttributes
import android.media.MediaPlayer
import android.media.RingtoneManager
import android.net.Uri
import android.os.Bundle
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.PowerManager
import android.os.SystemClock
import android.os.VibrationEffect
import android.os.Vibrator
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Snooze
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.async
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import java.io.IOException
import java.lang.ref.WeakReference
import kotlin.math.PI
import kotlin.math.max
import kotlin.math.sin

/**
 * A timer or alarm ringing: the alarm sound over and over, with pauses (at the alarm volume), a notification with Stop
 * (and Snooze for an alarm) that opens [RingActivity] full screen, and that screen straight away when
 * Lena is on screen (the wall display). Saying "stop" on the ringing screen stops it too ([StopWord]). It
 * gives up by itself after [MAX_RING_MS].
 *
 * When several ring at once, each has its own Stop, one after the other ([RingQueue]).
 */
object Ringing {
    const val CHANNEL = "alarms"
    private const val MAX_RING_MS = 10 * 60_000L
    const val SNOOZE_MS = 10 * 60_000L

    private var queue = RingQueue()
    private val ringing = MutableStateFlow<Countdown?>(null)
    private val behind = MutableStateFlow<List<Countdown>>(emptyList())

    /** What's ringing now, or null: the one in front, when there are several. */
    val now: StateFlow<Countdown?> = ringing

    /** What else is ringing, and is next once that's stopped. */
    val alsoRinging: StateFlow<List<Countdown>> = behind

    /** How long the one in front may still ring before it stops by itself (a reminder's notice: a minute). */
    @Synchronized
    fun ringsFor(): Long = if (queue.front?.kind == CountdownKind.REMINDER) REMINDER_MS else queue.left(SystemClock.elapsedRealtime(), MAX_RING_MS)

    /** The sound alarms ring with on this device, or its notification sound where it has none. */
    fun sound(c: Context): Uri? = RingtoneManager.getActualDefaultRingtoneUri(c, RingtoneManager.TYPE_ALARM)
        ?: RingtoneManager.getDefaultUri(RingtoneManager.TYPE_NOTIFICATION)

    /** One short chime, before a reminder is said. */
    fun chime(c: Context) {
        runCatching {
            val uri = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_NOTIFICATION)
            RingtoneManager.getRingtone(c, uri)?.apply {
                audioAttributes = soundAttributes
                play()
            }
        }
    }

    /** How long a reminder's notification stays up, ringing once, before it goes. */
    private const val REMINDER_MS = 60_000L

    /**
     * Starts ringing for [item], or has it wait its turn behind what already rings. A reminder is said
     * instead: with Lena on screen (the wall display) she says it in the sheet after a chime; otherwise it
     * shows like a timer, with one chime rather than a ringing sound.
     */
    @Synchronized
    fun start(c: Context, item: Countdown) {
        queue = queue.with(item, SystemClock.elapsedRealtime())
        Logs.i("Timers", "Ringing: ${item.name(c)}")
        val before = ringing.value
        turn(c)
        val front = ringing.value
        if (front != null && front.id != before?.id) c.startForegroundService(Intent(c, RingService::class.java))
    }

    /**
     * Stops the one in front (the sound, the notification and the ringing screen), or the ones [meant]. What rang behind
     * it is next.
     */
    @Synchronized
    fun stop(c: Context, meant: ((Countdown) -> Boolean)? = null) {
        val front = ringing.value?.id
        queue = queue.without(SystemClock.elapsedRealtime(), MAX_RING_MS, meant ?: { it.id == front })
        turn(c)
        // The service is ours and running on this same process, so it's told directly rather than through
        // Android, which may refuse to start a service while Lena is in the background.
        Handler(Looper.getMainLooper()).post { RingService.running?.follow() }
    }

    /** Whoever is in front now is on the screen. A reminder whose turn it is, with Lena on screen, is said and done with. */
    private fun turn(c: Context) {
        while (true) {
            val front = queue.front ?: break
            if (front.id == ringing.value?.id || front.kind != CountdownKind.REMINDER || !AppVisible.now || Watch.isWatch(c)) break
            queue = queue.without(SystemClock.elapsedRealtime(), MAX_RING_MS) { it.id == front.id }
            chime(c)
            c.startActivity(AskActivity.announce(c, "Reminder: ${front.label}", listen = false))
        }
        behind.value = queue.behind
        ringing.value = queue.front
    }

    /** Stops the one in front and rings again in [ms] (Snooze). */
    fun snooze(c: Context, ms: Long = SNOOZE_MS) {
        val item = ringing.value ?: return
        stop(c)
        Timers.snooze(c, item, ms)
    }

    /** Puts everything that's ringing off ([Emergencies]). */
    @Synchronized
    fun snoozeAll(c: Context) {
        val all = queue.items
        stop(c) { true }
        all.forEach { Timers.snooze(c, it, SNOOZE_MS) }
    }

    /**
     * Whether Android lets the ringing screen open over the lock screen. If not, the notification with Stop
     * and Snooze still shows and the sound still plays; Settings → Alarms and timers says so.
     */
    fun mayShowScreen(c: Context): Boolean =
        !Compat.asksForRingingScreen || c.getSystemService(NotificationManager::class.java).canUseFullScreenIntent()

    /**
     * Whether Android shows Lena's ringing notification. Without it there's no Stop on the lock screen, and no
     * ringing screen either, since Android opens that from the notification.
     */
    fun mayNotify(c: Context): Boolean {
        val nm = c.getSystemService(NotificationManager::class.java)
        return nm.areNotificationsEnabled() && nm.getNotificationChannel(CHANNEL)?.importance != NotificationManager.IMPORTANCE_NONE
    }

    /** The Lena screen in front, to ask from. */
    private var front = WeakReference<Activity>(null)
    private var asked = false

    /**
     * Asks to show notifications (Android 13 and later), the first time there's something to ring and a Lena
     * screen to ask on. Android itself stops asking someone who has said no twice.
     */
    fun askForNotifications(c: Context) {
        val screen = front.get() ?: return
        if (asked || !Compat.asksForNotifications || c.notificationsAllowed()) return
        if (c.getSystemService(KeyguardManager::class.java).isKeyguardLocked) return
        asked = true
        screen.runOnUiThread { screen.requestPermissions(arrayOf(android.Manifest.permission.POST_NOTIFICATIONS), 3) }
    }

    /**
     * Follows Lena's screens (set up in [LenaApp]). While something rings, any of them that comes up brings
     * the ringing screen, so opening Lena is always a way to stop it; not the sheet, where saying "stop" does, nor an
     * emergency, which puts it off for ten minutes ([Emergencies]).
     */
    fun followScreens(app: Application) {
        app.registerActivityLifecycleCallbacks(object : Application.ActivityLifecycleCallbacks {
            override fun onActivityStarted(activity: Activity) {
                if (ringing.value != null && activity !is RingActivity && activity !is AskActivity && activity !is EmergencyActivity) showScreen(activity)
            }
            override fun onActivityResumed(activity: Activity) {
                front = WeakReference(activity)
                if (Timers.all(activity).isNotEmpty()) askForNotifications(activity)
            }
            override fun onActivityPaused(activity: Activity) {
                if (front.get() === activity) front.clear()
            }
            override fun onActivityCreated(activity: Activity, savedInstanceState: Bundle?) {}
            override fun onActivityStopped(activity: Activity) {}
            override fun onActivitySaveInstanceState(activity: Activity, outState: Bundle) {}
            override fun onActivityDestroyed(activity: Activity) {}
        })
    }

    /** Opens the ringing screen. */
    fun showScreen(c: Context) = c.startActivity(Intent(c, RingActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))

    /**
     * Whether the service opens the ringing screen itself rather than leaving it to the notification: with
     * Lena on screen; on a wall display that's locked or asleep; and on a TV, which has no notification to
     * tap. Android lets the home screen app open a screen from the background, and ignores it from others.
     */
    fun opensScreen(c: Context): Boolean {
        if (AppVisible.now || Tv.isTv(c)) return true
        val away = c.getSystemService(KeyguardManager::class.java).isKeyguardLocked ||
            !c.getSystemService(PowerManager::class.java).isInteractive
        return away && DashboardActivity.isHomeScreen(c)
    }

    /** The channel: loud, on the lock screen, allowed through as an alarm. */
    fun channel(c: Context) {
        val channel = NotificationChannel(CHANNEL, "Alarms and timers", NotificationManager.IMPORTANCE_HIGH).apply {
            description = "Lena's timers and alarms when they ring"
            setSound(null, null) // the service plays the sound itself, looping
            setBypassDnd(true)
        }
        c.getSystemService(NotificationManager::class.java).createNotificationChannel(channel)
    }
}

/** Plays the ringing and keeps its notification while it rings. */
class RingService : Service() {
    companion object {
        const val ACTION_STOP = "io.github.soullink9.lena.STOP_RINGING"
        const val ACTION_SNOOZE = "io.github.soullink9.lena.SNOOZE"
        private val ALARM = AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ALARM)
            .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build()

        /** Seconds of the alarm sound it goes round in: a whole song would take a while to read before it rings. */
        private const val MOST_S = 30

        /** After this long, what has been read of it will do. */
        private const val PATIENCE_MS = 1_500L

        /** Seconds that reading it may take, before Android plays it instead. */
        private const val READING_S = 5
        private const val READING_RATE = 16_000
        private const val NOTIFICATION = 7002 // its own: a house alert (Alerts) used the same, and took its place

        /** The service while it rings, so [Ringing.stop] can end it. */
        @Volatile
        var running: RingService? = null
            private set
    }

    /** Rings the alarm sound and knows what comes out of the speaker when, so "stop" can be heard over it ([StopWord]). */
    @Volatile
    var player: VoicePlayer? = null
        private set

    /** Android's own player, for a sound that can't be read here. */
    private var androids: MediaPlayer? = null
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main)
    private var ringing: Job? = null

    /** The one it's showing (its id), so another one in front is noticed. */
    private var shown = ""
    private val handler = Handler(Looper.getMainLooper())
    private val giveUp = Runnable { Ringing.stop(this) }

    /**
     * Someone unlocked the device. With notifications off and no Lena screen showing there's nothing to tap,
     * so that stops it.
     */
    private val unlocked = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            if (!Ringing.mayNotify(context) && !AppVisible.now) Ringing.stop(context)
        }
    }

    override fun onCreate() {
        super.onCreate()
        registerReceiver(unlocked, IntentFilter(Intent.ACTION_USER_PRESENT))
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_STOP -> {
                Ringing.stop(this)
                if (Ringing.now.value == null) finishRinging()
                return START_NOT_STICKY
            }
            ACTION_SNOOZE -> {
                Ringing.snooze(this)
                return START_NOT_STICKY
            }
        }
        running = this
        follow()
        return START_NOT_STICKY
    }

    /** What's in front now has the sound, the notification and the screen; nothing at all ends the service. */
    fun follow() {
        val item = Ringing.now.value ?: return finishRinging()
        if (item.id == shown) return
        shown = item.id
        Ringing.channel(this)
        // Android 14 and later want the kind of work named: systemExempted is the one for an app that sets
        // exact alarms and keeps one ringing. Before that the kind isn't checked.
        if (Compat.asksForRingingScreen) {
            startForeground(NOTIFICATION, notification(item), ServiceInfo.FOREGROUND_SERVICE_TYPE_SYSTEM_EXEMPTED)
        } else {
            startForeground(NOTIFICATION, notification(item))
        }
        if (item.kind == CountdownKind.REMINDER) {
            silence() // of what rang before it
            Ringing.chime(this)
        } else play()
        if (Watch.isWatch(this)) buzz(again = item.kind != CountdownKind.REMINDER)
        handler.removeCallbacks(giveUp)
        handler.postDelayed(giveUp, Ringing.ringsFor())
        // Otherwise the notification's full-screen intent brings it.
        if (Ringing.opensScreen(this)) Ringing.showScreen(this)
        else if (!Ringing.mayNotify(this)) Logs.w("Timers", "Notifications are off for Lena, so Android hides Stop for what's ringing. " +
            "Unlock the device or open Lena to stop it, and turn them on in Settings → Alarms and timers")
    }

    /** The alarm sound over and over, with a pause after every two seconds of it ([RingSound]), at the alarm volume. */
    private fun play() {
        if (ringing != null) return
        ringing = scope.launch {
            try {
                val on = VoicePlayer(ALARM).also { player = it }
                // A sleeping device goes back to sleep unless something plays, so silence does while the file is read.
                launch { runCatching { on.play(VoiceSound(READING_RATE, ShortArray(READING_RATE * READING_S))) {} } }
                val reading = scope.async(Dispatchers.IO) { VoiceSound.of(alarm(), MOST_S, PATIENCE_MS) }
                val sound = withTimeoutOrNull(READING_S * 1_000L) { reading.await() } ?: throw IOException("Reading the alarm sound took too long")
                on.stop()
                val rings = RingSound(sound.rate, sound.samples)
                while (true) if (!on.play(VoiceSound(sound.rate, rings.next() ?: throw IOException("The alarm sound is silent"))) {}) break
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                // Whatever is wrong with it, it has to ring: a file only Android itself may open, or of a kind it can't take apart.
                Logs.w("Timers", "Couldn't ring with pauses, so \u201Cstop\u201D is harder to hear", e)
                player?.stop()
                player = null
                playWithoutPauses()
            }
        }
    }

    /** The file of the alarm sound. */
    private fun alarm(): ByteArray {
        val uri = checkNotNull(Ringing.sound(this)) { "This device has no sounds" }
        return contentResolver.openInputStream(uri)?.use { it.readBytes() } ?: throw IOException("Couldn't open the alarm sound")
    }

    /** The alarm sound on a loop, played by Android. */
    private fun playWithoutPauses() {
        androids = runCatching {
            MediaPlayer().apply {
                setAudioAttributes(ALARM)
                setDataSource(this@RingService, checkNotNull(Ringing.sound(this@RingService)) { "This device has no sounds" })
                isLooping = true
                prepare()
                start()
            }
        }.onFailure { Logs.e("Timers", "Couldn't play the alarm sound", it) }.getOrNull()
    }

    /** On your wrist it's felt too: over and over, or once for a reminder. */
    private fun buzz(again: Boolean) = runCatching {
        getSystemService(Vibrator::class.java).vibrate(VibrationEffect.createWaveform(longArrayOf(0, 500, 300, 500, 900), if (again) 0 else -1))
    }

    private fun notification(item: Countdown): Notification {
        val open = PendingIntent.getActivity(
            this, 0, Intent(this, RingActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        fun action(action: String, code: Int) = PendingIntent.getService(
            this, code, Intent(this, RingService::class.java).setAction(action),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        return Notification.Builder(this, Ringing.CHANNEL)
            .setSmallIcon(R.drawable.ic_stat_lena)
            .setContentTitle(title(item.kind))
            .setContentText(item.name(this))
            .setCategory(Notification.CATEGORY_ALARM)
            .setOngoing(true)
            .setFullScreenIntent(open, true)
            .setContentIntent(open)
            .addAction(0, "Stop", action(ACTION_STOP, 1))
            .apply { if (item.kind == CountdownKind.ALARM) addAction(0, "Snooze 10 min", action(ACTION_SNOOZE, 2)) }
            .build()
    }

    /** Silence, the notification gone, and the service ended. */
    fun finishRinging() {
        running = null
        shown = ""
        handler.removeCallbacks(giveUp)
        silence()
        stopForeground(STOP_FOREGROUND_REMOVE)
        stopSelf()
    }

    private fun silence() {
        ringing?.cancel()
        ringing = null
        player?.stop()
        player = null
        androids?.runCatching { stop(); release() }
        androids = null
        if (Watch.isWatch(this)) runCatching { getSystemService(Vibrator::class.java).cancel() }
    }

    override fun onDestroy() {
        unregisterReceiver(unlocked)
        finishRinging()
        super.onDestroy()
    }
}

/**
 * The ringing screen: what's ringing, big, with Stop (and Snooze for an alarm). Shows over the lock
 * screen and turns the screen on; closes by itself once the ringing stops.
 */
class RingActivity : ComponentActivity() {

    // Dark on a TV (Tv.darkOnTv).
    override fun attachBaseContext(newBase: Context) {
        super.attachBaseContext(newBase)
        Tv.darkOnTv(this, newBase)
    }

    private var stopWord: WakeListener? = null
    private var starting: Job? = null

    /** Whether sound is reaching the stop word right now: only then does the screen say to say "stop". */
    private val hearing = mutableStateOf(false)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setShowWhenLocked(true)
        setTurnScreenOn(true)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        // Her 3D figure is busy with the stopwatch, beside it (FigureStage.atAlarm). A reminder only chimes once.
        Ringing.now.value?.let { FigureShow.scene(this, rings = it.kind != CountdownKind.REMINDER) }
        setContent {
            LenaTheme {
                val item by Ringing.now.collectAsState()
                LaunchedEffect(item) { if (item == null) finish() }
                val ringing = item ?: return@LenaTheme
                if (Watch.isWatch(this)) {
                    OnTheWrist(ringing)
                    return@LenaTheme
                }
                Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.surface) {
                    Column(
                        horizontalAlignment = Alignment.CenterHorizontally,
                        verticalArrangement = Arrangement.spacedBy(20.dp, Alignment.CenterVertically),
                        modifier = Modifier.fillMaxSize().padding(32.dp),
                    ) {
                        Icon(
                            countdownIcon(ringing.kind), null,
                            tint = MaterialTheme.colorScheme.primary, modifier = Modifier.places { _, at -> FigureShow.rings(at) }.fussed().size(96.dp),
                        )
                        Text(title(ringing.kind), style = MaterialTheme.typography.displaySmall, modifier = Modifier.places(FigureShow::writtenByAlarm))
                        Text(if (ringing.kind == CountdownKind.REMINDER) ringing.label else ringing.name(this@RingActivity),
                            style = MaterialTheme.typography.titleLarge,
                            color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.places(FigureShow::writtenByAlarm))
                        Button(onClick = { Ringing.stop(this@RingActivity) }, modifier = Modifier.places(FigureShow::writtenByAlarm).widthIn(min = 240.dp).height(64.dp)) {
                            Text(if (ringing.kind == CountdownKind.REMINDER) "Done" else "Stop", style = MaterialTheme.typography.titleLarge)
                        }
                        if (ringing.kind == CountdownKind.ALARM) {
                            OutlinedButton(onClick = { Ringing.snooze(this@RingActivity) }, modifier = Modifier.places(FigureShow::writtenByAlarm).widthIn(min = 240.dp)) {
                                Icon(Icons.Outlined.Snooze, null)
                                Text("  Snooze 10 minutes")
                            }
                        }
                        // What it was, and what's next: each has its own Stop.
                        val behind by Ringing.alsoRinging.collectAsState()
                        if (behind.isNotEmpty()) Text(alsoRinging(behind), style = MaterialTheme.typography.titleMedium, textAlign = TextAlign.Center,
                            color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.places(FigureShow::writtenByAlarm))
                        if (hearing.value) Text("Or say “stop”", style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant,
                            modifier = Modifier.fillMaxWidth().padding(top = 8.dp), textAlign = TextAlign.Center)
                    }
                }
            }
        }
    }

    /** "Next: eggs timer, 7:00 AM alarm" */
    private fun alsoRinging(behind: List<Countdown>) = "Next: " + behind.joinToString(", ") { it.name(this) }

    /** The same on a watch's small round screen. */
    @Composable
    private fun OnTheWrist(ringing: Countdown) = RoundPage {
        Text(title(ringing.kind), style = MaterialTheme.typography.titleMedium, color = MaterialTheme.colorScheme.primary)
        Text(if (ringing.kind == CountdownKind.REMINDER) ringing.label else ringing.name(this@RingActivity),
            style = MaterialTheme.typography.bodyLarge, color = MaterialTheme.colorScheme.onSurface, textAlign = TextAlign.Center)
        RoundButton(if (ringing.kind == CountdownKind.REMINDER) "Done" else "Stop", strong = true) { Ringing.stop(this@RingActivity) }
        if (ringing.kind == CountdownKind.ALARM) RoundButton("Snooze 10 minutes") { Ringing.snooze(this@RingActivity) }
        val behind by Ringing.alsoRinging.collectAsState()
        if (behind.isNotEmpty()) Text(alsoRinging(behind), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
            textAlign = TextAlign.Center)
    }

    /**
     * Listens for "stop" while this screen shows. The screen behind it lets go of the microphone as it stops
     * listening for her name, so this waits a moment for that first. Waking the screen can bring this one up,
     * down and up again, so leaving it also ends the wait (onPause cancels it): two listeners would fight over
     * the microphone. Don't check here that the screen is resumed instead: Android only says so once onResume
     * has returned, and with the microphone already free this runs before that, so she'd never listen.
     */
    override fun onResume() {
        super.onResume()
        if (Watch.isWatch(this)) return // Stop is under your finger there, and listening costs its battery
        listen()
    }

    private fun listen() {
        starting = lifecycleScope.launch {
            withTimeoutOrNull(1_000) { while (WakeListener.micsOpen > 0) delay(50) }
            if (checkSelfPermission(android.Manifest.permission.RECORD_AUDIO) != android.content.pm.PackageManager.PERMISSION_GRANTED) return@launch
            stopWord = StopWord.listener(
                this@RingActivity,
                ringing = { RingService.running?.player },
                onSilenced = { hearing.value = false },
                onScore = { hearing.value = stopWord != null },
            ) {
                Ringing.stop(this@RingActivity)
                // It listens for one "stop". Whatever rings next needs its own.
                if (Ringing.now.value != null) listen()
            }.also { it.start() }
        }
    }

    override fun onPause() {
        starting?.cancel()
        stopWord?.stop()
        stopWord = null
        hearing.value = false
        super.onPause()
    }
}

/** With her 3D figure there, what rings shakes while she holds her ears, and gives way as often as she pushes it (PUSH_S in figure.js). */
@Composable
private fun Modifier.fussed(): Modifier {
    val fuss by FigureShow.fuss
    if (fuss == null) return this
    val part by rememberInfiniteTransition(label = "ringing").animateFloat(0f, 1f, infiniteRepeatable(tween(900, easing = LinearEasing)), label = "part")
    return graphicsLayer {
        val wave = sin(part * 2 * PI.toFloat())
        if (fuss == "push") {
            rotationZ = -7 * max(0f, wave)
            translationX = -4.dp.toPx() * max(0f, wave)
        } else rotationZ = 9 * sin(part * 16 * PI.toFloat()) * max(0f, wave) // a rattle, and a short rest
    }
}

/** What the ringing screen and notification say at the top. */
private fun title(kind: CountdownKind) = when (kind) {
    CountdownKind.TIMER -> "Time's up"
    CountdownKind.ALARM -> "Alarm"
    CountdownKind.REMINDER -> "Reminder"
}
