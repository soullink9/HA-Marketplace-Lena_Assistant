package io.github.soullink9.lena

import android.app.Activity
import android.app.Application
import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import androidx.activity.ComponentActivity
import androidx.lifecycle.DefaultLifecycleObserver
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleOwner
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch
import org.json.JSONObject

/** Something she's asked to put on this display's screen, or to do with what's there ([Shows]). */
data class Show(
    /** One of the integration's words for it (its opening.py): camera, cameras, page, room, photos, clock, timers, settings, home, close, back, next, previous. */
    val what: String,
    /** Which camera, by its ID ([FoundCamera.id]). */
    val camera: String = "",
    /** A dashboard's or a room's address in Home Assistant, and its name. */
    val path: String = "",
    val title: String = "",
    /** The room's area ID, for the TV's own Home page. */
    val area: String = "",
)

/** What a screen of Lena's has up because someone wanted to see it. */
data class Up(val what: String, val camera: String = "")

/** One of Lena's screens that she can change while it's open. */
interface ShowScreen {
    /** Shows [next] here instead of what's there; false when that isn't for this screen. */
    fun take(next: Show): Boolean

    /** One step back, as the Back button. */
    fun goBack()

    /** Takes what's up off the screen. */
    fun close()
}

/**
 * What's on this display's screen because someone asked: the cameras, a dashboard, a room, the photos, the clock, the
 * timers. She changes it when she's asked to, by voice here or on another display ("put the driveway on the TV"): the
 * integration works out what was meant (opening.py) and sends a "show" command ([DisplaySync]).
 *
 * A screen that's open already changes in place, also behind the sheet, so she goes on talking and listening while the
 * picture is there. A new one opens behind the sheet ([behindHer]). Nothing here opens by itself.
 */
object Shows {
    /** The screens with something up, the one on top last. */
    private val open = LinkedHashMap<ShowScreen, Up>()

    /** The dashboards, while that screen exists. */
    private var dashboards: DashboardActivity? = null

    /** What the dashboards are to show as soon as they open. */
    private var pending: Show? = null

    private val main = Handler(Looper.getMainLooper())
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main)
    private val count = MutableStateFlow(0)

    /** Counts what she has shown here, so the sheet can make room for it. */
    val shown: StateFlow<Int> get() = count

    /** Whether the integration does the asking (it said so in a sync). An older one leaves the cameras to [Commands]. */
    @Volatile
    var hers = false

    /** Until when the sheet stays although another screen covers it for a moment ([behindHer]). */
    @Volatile
    private var stays = 0L
    private const val STAYS_MS = 15_000L // at most: a slow tablet takes a while to open one

    /** Whether the sheet is only covered for a moment, by what opens behind it. */
    val opening: Boolean get() = SystemClock.elapsedRealtime() < stays && AppVisible.now

    /** The sheet is back on top. */
    fun sheetBack() {
        stays = 0
    }

    /** What's on top, or null when nothing is up. */
    @Volatile
    private var top: Up? = null

    /** What she was just asked for and hasn't come up yet: a camera takes a few seconds on a slow tablet. */
    @Volatile
    private var coming: Up? = null
    @Volatile
    private var comesUntil = 0L

    /** What's up, or about to be; null when nothing is. */
    val up: Up? get() = coming?.takeIf { SystemClock.elapsedRealtime() < comesUntil } ?: top

    /** Whether a picture is up: a camera's, or the photos. The sheet leaves those in sight. */
    val picture: Boolean get() = up?.what in setOf("camera", "cameras", "photos")

    /** [screen] has [now] up, or nothing any more. Home Assistant hears of it at once, so she knows what "it" is. */
    fun here(c: Context, screen: ShowScreen, now: Up?) {
        val before = top
        open.remove(screen)
        if (now != null) open[screen] = now // on top
        val after = open.values.lastOrNull()
        top = after
        if (now == null || now == coming) coming = null
        if (before == after) return
        // A wall display tells it every few seconds anyway, which will do for cameras taking turns.
        if (before?.what == after?.what && DashboardActivity.isWallDisplay(c)) return
        val app = c.applicationContext
        scope.launch { DisplaySync.now(app) }
    }

    /** The dashboards are there, and show what was asked before they were. */
    fun dashboardsOpen(screen: DashboardActivity) {
        dashboards = screen
        pending?.let { screen.take(it) }
        pending = null
    }

    fun dashboardsGone(screen: DashboardActivity) {
        if (dashboards === screen) dashboards = null
        here(screen, screen, null)
    }

    /** What a sync tells the integration, or null on a watch or in the car, which show nothing. */
    fun report(c: Context): JSONObject? = if (Watch.isWatch(c) || Car.talking) null else JSONObject()
        .put("cameras", Cameras.available(c)).put("up", up?.what.orEmpty()).put("camera", up?.camera.orEmpty())

    /** She was asked for [next] here. Not over an alarm, an emergency or a call, nor over other apps. */
    fun begin(c: Context, next: Show) {
        main.post {
            when {
                Calls.showing || Ringing.now.value != null || Emergencies.now.value != null ->
                    Logs.i("Show", "Not showing ${next.what}: something more urgent is on the screen")
                !AppVisible.now -> Logs.i("Show", "Not showing ${next.what}: Lena isn't on screen any more")
                else -> {
                    Logs.i("Show", "Asked for: ${next.what}")
                    show(c, next)
                    count.value++
                }
            }
        }
    }

    private fun show(c: Context, next: Show) {
        val there = open.keys.lastOrNull()
        when (next.what) {
            "close" -> there?.close()
            "back" -> there?.goBack()
            "next", "previous" -> there?.take(next)
            "camera", "cameras" -> if (Cameras.available(c)) {
                coming = Up(next.what, next.camera).takeIf { it != top }
                comesUntil = SystemClock.elapsedRealtime() + STAYS_MS
                if (there?.take(next) != true) Cameras.open(c, camera = next.camera)
            }
            "timers", "settings" -> {
                (there as? SettingsActivity)?.close()
                val intent = Intent(c, SettingsActivity::class.java)
                behindHer(c, if (next.what == "timers") intent.setAction(SettingsActivity.ACTION_ALARMS) else intent)
            }
            // Only a wall display's dashboards have a screensaver; elsewhere the clock and the photos are a screen of their own.
            "photos", "clock" -> if (DashboardActivity.isWallDisplay(c)) onDashboards(c, next)
                else behindHer(c, DisplayActivity.showing(c, if (next.what == "photos") Saver.PHOTOS else Saver.CLOCK))
            else -> onDashboards(c, next)
        }
    }

    /** On the dashboards' screen, with whatever covers it closed; that screen opens when it isn't there. */
    private fun onDashboards(c: Context, next: Show) {
        val above = open.keys.filter { it !== dashboards }
        above.forEach { it.close() }
        val there = dashboards?.takeIf { it.take(next) }
        if (there == null) pending = next
        if (there == null || (above.isEmpty() && !there.lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED))) {
            behindHer(c, Intent(c, DashboardActivity::class.java))
        }
    }

    /**
     * Opens a screen, behind the sheet when she's talking with someone: the sheet comes straight back on top, so what
     * she's saying isn't cut off, and "a different one" can follow. Were Android to close the sheet after all, the new
     * screen listens for her name itself.
     */
    fun behindHer(c: Context, screen: Intent) {
        if (Storytime.sheets > 0) {
            stays = SystemClock.elapsedRealtime() + STAYS_MS
            (c.applicationContext as Application).let { it.registerActivityLifecycleCallbacks(SheetBack(it, screen.component?.className)) }
        }
        c.startActivity(screen.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    }

    /**
     * Brings the sheet back once the new screen is in front. Not both at once: Android (11 at least) then never tells the
     * screen that it's behind the sheet, so it would listen for her name, and play its sound, while she's talking.
     */
    private class SheetBack(private val app: Application, private val screen: String?) : Application.ActivityLifecycleCallbacks {
        override fun onActivityResumed(activity: Activity) {
            if (opening && activity.javaClass.name != screen) return
            app.unregisterActivityLifecycleCallbacks(this)
            if (opening) main.post { activity.startActivity(AskActivity.stay(activity)) }
        }

        override fun onActivityCreated(activity: Activity, savedInstanceState: Bundle?) {}
        override fun onActivityStarted(activity: Activity) {}
        override fun onActivityPaused(activity: Activity) {}
        override fun onActivityStopped(activity: Activity) {}
        override fun onActivitySaveInstanceState(activity: Activity, outState: Bundle) {}
        override fun onActivityDestroyed(activity: Activity) {}
    }
}

/**
 * Listens for her name while [a] is in front, on a screen that isn't the dashboards or the clock: with a camera up,
 * "Hey Lena, show me the driveway instead" works as it does anywhere else. The dashboards' own listening stops while
 * another screen covers them.
 */
class HerName(private val a: ComponentActivity) : DefaultLifecycleObserver {
    private var wake: WakeListener? = null

    init {
        a.lifecycle.addObserver(this)
    }

    /** In front: listens, when the wake word is on. Read each time, as it can be switched in Home Assistant. */
    override fun onResume(owner: LifecycleOwner) {
        if (!Prefs.wakeWord(a)) return
        (wake ?: WakeListener(a, onHeard = ::talk).also { wake = it }).start()
    }

    /** Behind the sheet or gone: the microphone is free for what's in front. */
    override fun onPause(owner: LifecycleOwner) {
        wake?.stop()
    }

    /** Opens her listening over this screen, which stays where it is. */
    fun talk() {
        wake?.stop()
        a.startActivity(AskActivity.intent(a, talk = true, from = AskActivity.From.OTHER))
    }
}
