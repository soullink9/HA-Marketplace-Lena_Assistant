package io.github.soullink9.lena

import android.animation.Animator
import android.animation.AnimatorListenerAdapter
import android.animation.ValueAnimator
import android.annotation.SuppressLint
import android.app.Activity
import android.app.Application
import android.content.Context
import android.content.Intent
import android.content.SharedPreferences
import android.graphics.Canvas
import android.graphics.Path
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.service.dreams.DreamService
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.animation.LinearInterpolator
import android.webkit.RenderProcessGoneDetail
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import androidx.compose.runtime.State
import androidx.compose.runtime.mutableStateOf
import androidx.webkit.WebViewAssetLoader
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.MainScope
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.time.LocalTime
import java.util.WeakHashMap
import kotlin.coroutines.resume
import kotlin.math.hypot
import kotlin.random.Random

/**
 * Her 3D figure on this device: always there on the wall display, where she stands, sits on a card or flies to another
 * place, and there while you talk to her. There's one of her in the house: she's here only while [FigureWhere] says so.
 *
 * The model comes from Home Assistant (custom_components/lena/figure.py). She's off at first, and switched on for one
 * device at a time (docs/development/Figure.md).
 *
 * She's a see-through web page ([assets/figure][PAGE], drawn with three.js) in a layer over Lena's screens. The page is
 * made once and handed from screen to screen, so she stays where she is when you start talking to her. Touches and the
 * remote go straight through to what's under her. Where she is comes from [FigureStage] and what she does from
 * [FigureActs].
 *
 * Everything here runs on the main thread.
 */
object FigureShow {
    private const val TAG = "Figure"
    private const val ORIGIN = "https://appassets.androidplatform.net"
    private const val PAGE = "$ORIGIN/assets/figure/figure.html"

    /** How often her mouth follows her voice. */
    private const val MOUTH_MS = 50L
    /** On screen this long, the model has shown that this device can take it ([FigureTries]). */
    private const val FINE_MS = 30_000L
    /** How long her page is kept when no screen shows her, in case one does again. */
    private const val KEEP_MS = 60_000L
    /** After her page crashed, how long until it's tried again. */
    private const val AGAIN_MS = 5_000L
    private const val FADE_MS = 300L
    /** Between two things she does while nobody needs her. */
    private const val IDLE_FROM_MS = 20_000L
    private const val IDLE_TO_MS = 60_000L
    /** She's off the screen by then, however long her show on the way out takes with this model. */
    private const val LEAVE_MS = 10_000L
    /** The cards have been still for this long: she can sit down on one again. */
    private const val STILL_MS = 1_500L
    /** Between two gestures that go with her words; more would be fidgeting. */
    private const val GESTURE_MS = 5_000L
    /** How long she holds her ears or pushes the button of something that rings, before she points at Stop. */
    private const val FUSS_MS = 3_600L
    /** Away for this long, she waves when she's back. */
    private const val LONG_MS = 30 * 60_000L
    /** Asleep here less than this ago when somebody talks to her: that woke her. One screen takes a moment to follow another. */
    private const val WOKEN_MS = 5_000L
    /** No screen of Lena's in front for this long: it's not just one following another. */
    private const val ABSENT_MS = 1_000L

    /**
     * What a screen says about itself: whether she's in the way there, whether her words are at its top, whether it's a
     * dashboard with cards, which screen saver it shows and whether that's the night's, whether something keeps ringing, and
     * what plays her voice.
     */
    private data class Scene(
        val hidden: Boolean, val low: Boolean, val cards: Boolean, val saver: Saver?, val night: Boolean, val rings: Boolean,
        val voice: VoicePlayer?,
    )

    /**
     * What the model can do, as her page found: how long each motion takes in seconds, by its name, her expressions, and
     * whether she can go without wings.
     */
    private class Model(val motions: Map<String, Float>, val looks: List<String>, val build: Build, val wings: Boolean, val ways: Set<String>) {
        /** How long [motion] takes; null when she can't do it. */
        fun msOf(motion: String): Long? =
            motions.entries.firstOrNull { it.key.equals(motion, ignoreCase = true) }?.let { (it.value * 1_000).toLong() }
    }

    private val main = Handler(Looper.getMainLooper())
    private val scope: CoroutineScope = MainScope()
    private val scenes = WeakHashMap<Context, Scene>()

    /** The screen she's on: one of Lena's, or Android's screen saver ([LenaDream]), which is no activity. */
    private var host: Context? = null
    private var front: Activity? = null // Lena's screen in front, which the screen saver can be over
    private var lena: Context? = null // the app
    private var calling: Activity? = null // a call to another room, which she keeps out of
    private var layer: Layer? = null
    private var web: FigurePage? = null
    private var model: Model? = null // once her page is ready
    private var shown = false
    private var fetching: Job? = null

    private var feelings: Feelings? = null
    private var told = ""

    /** The cards on the dashboard, while there's one behind her. */
    private var cards = emptyList<Card>()
    private var known = false // whether the page has told where they are since the dashboard is there
    private var sitsSoon = false // she had to get up, and sits down again once they're still

    /** What's written on the screen saver, each piece by a key of its own. */
    private val texts = HashMap<Any, Card>()
    /** And the time on it, down to its digits' edges, for her to sit on. */
    private val clocks = LinkedHashMap<Any, Digits>()

    /** What rings on its screen, and the texts and buttons there. */
    private var alarm: Card? = null
    private val alarmTexts = HashMap<Any, Card>()
    private var fussing: Job? = null

    /** What she's doing about the ringing just now ([FigureActs.fuss]): the stopwatch shakes, or gives way as she pushes it. */
    val fuss: State<String?> get() = fusses
    private val fusses = mutableStateOf<String?>(null)

    /** Where she belongs while nobody talks to her; null until she's been on a screen that's laid out. */
    private var place: Place? = null
    private var saver: Saver? = null // the screen saver her [place] is for
    private var turn = 0
    private var at = Spot(1f, 1f)
    private var sits = false
    private var gotDown: Spot? = null // where she stood before she sat down, for getting up again
    private var going: Spot? = null // where she's on her way to; null once she's there
    private var heading: Float? = null // which way she's flying or walking; null while she isn't
    private var way = Gait.FLY // and how
    private var trip: Job? = null
    private var gestured = 0L

    /** Where she's hiding, in a game of hide and seek; null when she isn't. */
    private var nook: Nook? = null
    private var peeked = 0
    private var awaySince = 0L

    /** How much of the screen's width her words leave free for her, from the left and from the right ([FigureStage.room]). */
    val room: State<Pair<Float, Float>> get() = taken
    private val taken = mutableStateOf(0f to 0f)

    /** Follows Lena's screens (set up in [LenaApp]): she's on whichever of hers is in front. */
    fun followScreens(app: Application) {
        lena = app
        app.registerActivityLifecycleCallbacks(object : Application.ActivityLifecycleCallbacks {
            override fun onActivityResumed(activity: Activity) {
                if (activity is CallActivity) {
                    calling = activity
                    report()
                }
                if (activity !is DashboardActivity && activity !is DisplayActivity && !talks(activity)) return
                front = activity
                arrive(activity)
            }
            override fun onActivityPaused(activity: Activity) {
                if (front === activity) front = null
                if (calling === activity) {
                    calling = null
                    main.postDelayed(absent, ABSENT_MS)
                }
                if (host === activity) leave()
            }
            override fun onActivityDestroyed(activity: Activity) {
                scenes.remove(activity)
            }
            override fun onActivityCreated(activity: Activity, savedInstanceState: Bundle?) {}
            override fun onActivityStarted(activity: Activity) {}
            override fun onActivityStopped(activity: Activity) {
                // Paused, the dashboard is still behind the screen for talking to her; stopped, it isn't.
                // Asked again when it's back, its page tells where the cards are, also when none of them moved.
                if (activity is DashboardActivity) {
                    cards = emptyList()
                    known = false
                    activity.watchCards(false)
                }
            }
            override fun onActivitySaveInstanceState(activity: Activity, outState: Bundle) {}
        })
        DisplayPhase.listen { soon() }
    }

    /** Android's screen saver is on the screen now. Being no activity, it says so itself. */
    fun dreams(dream: DreamService) = arrive(dream)

    /** It's gone; the screen under it may never have been paused. */
    fun wakes(dream: DreamService) {
        scenes.remove(dream)
        if (host !== dream) return
        leave()
        front?.let(::arrive)
    }

    /** Whether [screen] is one where she talks, with her words on it, rather than one where she's at home. */
    private fun talks(screen: Context?) = screen is AskActivity || screen is RingActivity

    /**
     * What [screen] shows now: [hidden] when she'd be in the way (a story, typing), [low] when her words
     * are at its top, [cards] when it's a dashboard ([cards][onCards] come from it), the [saver] when it's a screen
     * saver, which is as dark as it goes at [night], [rings] when a timer or an alarm does, and the [voice] her mouth follows.
     */
    fun scene(
        screen: Context, hidden: Boolean = false, low: Boolean = false, cards: Boolean = false, saver: Saver? = null, night: Boolean = false,
        rings: Boolean = false, voice: VoicePlayer? = null,
    ) {
        // At night she sleeps on the clock; photos have nothing for her to lie on, and she'd be a light in the dark.
        val scene = Scene(hidden || (night && saver == Saver.PHOTOS), low, cards, saver, night, rings, voice)
        if (scenes.put(screen, scene) != scene && host === screen) soon()
    }

    /** Something is written at [where] on the screen saver, which she keeps off; null when it's gone. */
    fun written(key: Any, where: Card?) {
        val was = if (where == null) texts.remove(key) else texts.put(key, where)
        if (was != where && scenes[host]?.saver != null) soon()
    }

    /**
     * The time on the clock is at [where], as exactly as can be; null when it's gone. The clock drifts a little every
     * minute, and she goes along with it, dot by dot.
     */
    fun clock(key: Any, where: Digits?) {
        val was = if (where == null) clocks.remove(key) else clocks.put(key, where)
        if (was == where || scenes[host]?.saver != Saver.CLOCK) return
        if (nook != null) return soon()
        val home = place?.takeIf { shown && !leaving && going == null && it.onClock != null && it.sit == at }
        val now = if (home == null) null else stage()?.let { onClock(it, home.onClock) }
        if (now?.sit == null || FigureStage.flies(at, now.sit)) return soon()
        place = now
        at = now.sit
        put()
    }

    /** Her place on the clock, if there's one: at the [end][was] where she is, or the one for this [turn]. */
    private fun onClock(stage: Stage, was: End? = null): Place? {
        val scene = scenes[host]?.takeIf { it.saver == Saver.CLOCK } ?: return null
        return clocks.values.lastOrNull()?.let { FigureStage.onClock(stage, it, scene.night, turn, was) }
    }

    /** Whether she's lying on the clock, asleep. */
    private val asleep: Boolean get() = sits && place?.onClock == End.ASLEEP && !talks(host)

    /** What rings is at [where] on its screen; null when it's gone. */
    fun rings(where: Card?) {
        if (alarm == where) return
        alarm = where
        if (host is RingActivity) soon()
    }

    /** Something is written at [where] there, or a button, which she keeps off; null when it's gone. */
    fun writtenByAlarm(key: Any, where: Card?) {
        val was = if (where == null) alarmTexts.remove(key) else alarmTexts.put(key, where)
        if (was != where && host is RingActivity) soon()
    }

    /** Her place beside what rings; null when there's no room, or nothing rings. */
    private fun atAlarm(): Spot? {
        val stage = stage() ?: return null
        return alarm?.takeIf { host is RingActivity }?.let { FigureStage.atAlarm(stage, it, alarmTexts.values.toList()) }
    }

    /** She's beside what rings: startled, and while it [keepsOn] ringing by turns busy with it and pointing at Stop. */
    private fun fuss(keepsOn: Boolean) {
        if (fussing != null) return
        fussing = scope.launch {
            while (going != null) delay(100)
            act(FigureActs.RINGS)
            delay(model?.msOf("Startled") ?: FUSS_MS / 2)
            var turn = 0
            while (keepsOn) {
                val at = atAlarm()
                val stage = stage()
                val ringing = alarm
                fusses.value = FigureActs.fuss(turn++, near = at != null && stage != null && ringing != null && FigureStage.reaches(stage, ringing, at))
                tell()
                delay(FUSS_MS)
                fusses.value = null
                tell()
                delay(FADE_MS)
                val point = FigureActs.pointing(this@FigureShow.at, 0.5f, 0.7f) // about where Stop is
                act(Act(point, "Curious"))
                delay(model?.msOf(point) ?: 0)
            }
        }
    }

    /**
     * What Home Assistant just said ([HomeAssistant.now]): how she feels, which model there is, or null for none, and what
     * she wears today when that has [outfit]s of its own.
     */
    fun heard(c: Context, feelings: Feelings?, version: String?, outfit: Outfit?) {
        val app = c.applicationContext
        main.post {
            val was = this.feelings?.moment
            this.feelings = feelings
            if (version != kept(app).getString(VERSION, null)) newModel(app, version)
            if (outfit != wished(app)) kept(app).edit().putString(OUTFIT, outfit?.name).putString(OUTFIT_VERSION, outfit?.version).apply()
            if (version != null && (Prefs.figure(app) || rehearsing != null)) fetch(app, version)
            update()
            if (feelings?.moment != was) FigureActs.forMoment(feelings?.moment)?.let(::act)
        }
    }

    // ---- The model ------------------------------------------------------------------------------

    private const val VERSION = "version" // the model Home Assistant has
    private const val FETCHED = "fetched" // the one that's here
    private const val TRIES = "tries"
    private const val OUTFIT = "outfit" // what she should wear
    private const val OUTFIT_VERSION = "outfit_version"
    private const val WEARS = "wears" // what she wears: the last one that's all here
    private const val HAS = "has_" // the version of each outfit that's here

    /** What Home Assistant says she should wear; null for a model that has its clothes on. */
    private fun wished(c: Context): Outfit? =
        kept(c).getString(OUTFIT, null)?.let { Outfit(it, kept(c).getString(OUTFIT_VERSION, null) ?: "") }

    /** Whether her clothes are files of their own. Such a model can do without its wings, too. */
    fun wearsOutfits(c: Context): Boolean = kept(c).getString(OUTFIT, null) != null

    /** What she has on; null for a model that has its clothes on. */
    private fun wears(c: Context): String? = kept(c).getString(WEARS, null)

    private fun outfits(c: Context) = File(folder(c), "outfits")
    private fun file(c: Context, outfit: Outfit) = File(outfits(c), "${outfit.name}.glb")
    private fun has(c: Context, outfit: Outfit) = kept(c).getString(HAS + outfit.name, null) == outfit.version

    private fun kept(c: Context): SharedPreferences = c.getSharedPreferences("figure", Context.MODE_PRIVATE)
    private fun folder(c: Context) = File(c.filesDir, "figure")
    private fun file(c: Context) = File(folder(c), "lena.glb")

    // Written at once: a crash right after must not lose it.
    @SuppressLint("ApplySharedPref")
    private fun tries(c: Context) = FigureTries({ kept(c).getInt(TRIES, 0) }) { kept(c).edit().putInt(TRIES, it).commit() }

    /** Whether Home Assistant has a model of her. */
    fun offered(c: Context): Boolean = kept(c).getString(VERSION, null) != null

    /** Whether she's on this device's screens. */
    fun lives(c: Context): Boolean = Prefs.figure(c) && fetched(c) && !gaveUp(c)

    /**
     * What Home Assistant is told of her here (looks.py), so she knows what she looks like when you ask her: whether she has
     * her wings, and whether a second one of her always stays here. Null while she isn't on this device's screens.
     */
    fun report(c: Context): JSONObject? =
        if (!lives(c)) null
        else JSONObject().put("wings", !wearsOutfits(c) || Prefs.figureWings(c)).put("stays", Prefs.secondFigure(c))

    /** Whether this device gave up on the model; the log says why. */
    fun gaveUp(c: Context): Boolean = !tries(c).allowed

    /** Whether the model is on this device. */
    fun fetched(c: Context): Boolean = kept(c).getString(FETCHED, null) != null && (!wearsOutfits(c) || wears(c) != null)

    /** Switches her on or off on this device. On, a device that gave up tries again. */
    fun switch(c: Context, on: Boolean) {
        Prefs.setFigure(c, on)
        if (on) tries(c).fine()
        val version = kept(c).getString(VERSION, null)
        if (on && version != null) fetch(c.applicationContext, version)
        if (!on) close()
    }

    /**
     * Another model, or none any more. While she's on, the old one stays until the new one is here ([fetch]): an update of
     * Lena in Home Assistant writes the file again, mostly the same one, and she'd be gone for as long as the download takes.
     */
    private fun newModel(c: Context, version: String?) {
        fetching?.cancel()
        fetching = null
        if (version != null && Prefs.figure(c)) {
            kept(c).edit().putString(VERSION, version).apply()
            return
        }
        close()
        folder(c).deleteRecursively()
        kept(c).edit().clear().putString(VERSION, version).apply()
    }

    /**
     * Downloads the model and what she wears today, unless they're here or on their way. When it fails, the next minute's
     * look tries again. She stays as she is until all of it is here: another model's clothes may not fit her.
     */
    private fun fetch(c: Context, version: String) {
        val outfit = wished(c)
        val model = kept(c).getString(FETCHED, null) != version
        val clothes = outfit != null && !has(c, outfit)
        if (fetching?.isActive == true) return
        if (!model && !clothes) return wear(c, outfit)
        if (outfit != null && !outfit.name.all { it.isLetterOrDigit() || it == '-' }) return // it becomes a file's name
        val house = HomeAssistant.from(c) ?: return
        fetching = scope.launch {
            val part = File(folder(c), "lena.part")
            val sewn = File(folder(c), "outfit.part")
            try {
                val same = withContext(Dispatchers.IO) {
                    outfits(c).mkdirs()
                    if (clothes) download(house, "/api/lena/figure/outfit/${outfit!!.name}", sewn)
                    if (model) download(house, "/api/lena/figure", part)
                    !model || file(c).sameAs(part)
                }
                if (!same) {
                    close() // she comes back as the new one
                    tries(c).fine()
                    if (!part.renameTo(file(c))) throw IOException("the model couldn't be stored")
                }
                part.delete()
                val now = kept(c).edit().putString(FETCHED, version)
                if (clothes) {
                    if (!sewn.renameTo(file(c, outfit!!))) throw IOException("the outfit couldn't be stored")
                    now.putString(HAS + outfit.name, outfit.version)
                }
                if (outfit == null) now.remove(WEARS)
                now.apply()
                wear(c, outfit, again = clothes)
                update()
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                part.delete()
                sewn.delete()
                if (rehearsing != null) endRehearsal("Couldn't get her from Home Assistant. Logs says why.")
                if (!Outage.failed(e)) Logs.w(TAG, "Couldn't get her 3D model", e)
            }
        }
    }

    private fun download(house: HomeAssistant, path: String, to: File) {
        val conn = house.openStream(path)
        try {
            conn.inputStream.use { from -> to.outputStream().use { from.copyTo(it) } }
            val whole = conn.contentLengthLong
            if (whole >= 0 && to.length() != whole) throw IOException("the download was cut off")
        } finally {
            conn.disconnect()
        }
    }

    /** She changes into [outfit], which is here; [again]: also when that's what she has on, since it's another file now. */
    private fun wear(c: Context, outfit: Outfit?, again: Boolean = false) {
        if (outfit == null || (outfit.name == wears(c) && !again)) return
        kept(c).edit().putString(WEARS, outfit.name).apply()
        if (model != null) change(outfit.name) // else once she's ready
    }

    private var worn: String? = null // what her page has her in, or is putting on her

    private fun change(outfit: String) {
        worn = outfit
        call("wear(${JSONObject.quote(clothes(outfit))})")
    }

    /** Where her page finds an outfit. */
    private fun clothes(name: String) = "/model/outfits/$name.glb"

    /** Whether both files hold the same bytes. */
    private fun File.sameAs(other: File): Boolean {
        if (length() != other.length()) return false
        inputStream().buffered().use { a ->
            other.inputStream().buffered().use { b ->
                while (true) {
                    val byte = a.read()
                    if (byte != b.read()) return false
                    if (byte < 0) return true
                }
            }
        }
    }

    // ---- On this display, or on another ---------------------------------------------------------

    /** Whether a second one of her stays here. This device is none of the displays she goes to then. */
    private fun second(c: Context) = Prefs.figure(c) && Prefs.secondFigure(c)

    /** Whether she's here now. */
    private fun present(c: Context) = second(c) || FigureWhere.here

    /** Whether she's to be shown on this device at all. */
    private fun wanted(c: Context) = (Prefs.figure(c) || rehearsing != null) && fetched(c) && tries(c).allowed

    /**
     * Tells [FigureWhere] what's going on here. Something that needs her is a conversation, her voice, what rings, a call
     * to another room, or a rehearsal; the wake word waiting for its turn isn't.
     */
    private fun report() {
        val screen = host ?: calling ?: return
        main.removeCallbacks(absent)
        val app = screen.applicationContext
        val scene = scenes[screen]
        FigureWhere.says(app, if (!wanted(app) || second(app)) null else FigureWhere.Scene(
            could = screen === host && scene != null && !scene.hidden,
            happening = talks(screen) || calling != null || rehearsing != null || DisplayPhase.now != DisplayPhase.Phase.IDLE,
        ))
    }

    private val absent = Runnable { if (host == null && calling == null) lena?.let { FigureWhere.says(it, null) } }

    /** She's here now: something's happening, and she's there at once, or she comes in by herself, with a show. */
    fun comes() {
        woken = FigureWhere.woken
        hid = false
        place = null
        placed = false
        soon()
    }

    /** She has begun to hide right here, or she's been found. */
    fun hidesOrNot() = soon()

    /** Somebody woke her on the display she was on, or on this one, and she hasn't stretched yet. */
    private var woken = false
    private var sleptAt = 0L // when she was last seen asleep here, on a clock that doesn't jump

    /** Woken by somebody talking to her, she stretches and yawns while she listens; an alarm is no time for it. */
    private fun wake() {
        if (asleep) sleptAt = SystemClock.elapsedRealtime()
        if (!shown || !talks(host) || heading != null) return // she's just coming in, and does it then
        val now = woken || SystemClock.elapsedRealtime() - sleptAt < WOKEN_MS
        woken = false
        sleptAt = -WOKEN_MS
        if (now && host !is RingActivity) call("wake()")
    }

    /** She's on her way out. */
    private var leaving = false

    /** She's in the middle of a show on her way in or out ([FigureTravel]), and how many there have been. */
    private var showing = false
    private var shows = 0
    private var cameIn: FigureTravel.Entrance? = null
    private var wentOut: FigureTravel.Exit? = null
    private var dashed: FigureTravel.Dash? = null

    /** Somebody called her here, and she's on her way in: too short to be cut shorter. */
    private var dashes = false

    /** She has just come in and is still in the air, so she doesn't take off for the rest of the way. */
    private var aloft = false

    /** No acrobatics then: she's tired, or people are going to bed. */
    private val calm: Boolean get() = feelings?.energy == "Groggy" || isNight(LocalTime.now().hour, feelings)

    /** Goes through a show, beat by beat. After it she's upright again, unless she [keeps] the way she's turned. */
    private suspend fun play(beats: List<Beat>, keeps: Boolean = false) {
        val mine = ++shows
        showing = true
        try {
            for (beat in beats) {
                if (mine != shows) break // cut short, and about to be cancelled
                heading = beat.heading
                call("strike(${beat.pose.run { "{roll: $roll, turn: $turn, side: $side, up: $up}" }}, ${beat.ms})")
                way = if (grounded) Gait.RUN else Gait.FLY
                tell()
                val motion = beat.motions.firstOrNull { model?.msOf(it) != null }
                if (motion != null || beat.look != null) call("act(${motion?.let(JSONObject::quote)}, ${beat.look?.let(JSONObject::quote)})")
                if (beat.ms > 0) glide(beat.ms) { from, part -> FigureTravel.along(from, beat, part) }
                at = beat.to
                put()
                delay(FigureTravel.stays(beat) { model?.msOf(it) })
            }
        } finally {
            if (mine == shows && !keeps) endShow() // one that was cut short gets here late, when there may be another
        }
    }

    /** The show is over, or somebody needs her: she's upright again. */
    private fun endShow() {
        if (!showing) return
        showing = false
        shows++
        heading = null
        call("strike({}, $FADE_MS)")
    }

    /**
     * She goes to another display: with a show, or, in a [hurry], in one quick move. Asleep she fades. Returns once nothing
     * of her is left here.
     */
    suspend fun goes(hurry: Boolean) {
        if (!shown) return
        endRehearsal()
        stopMoving()
        nook = null
        behind(null)
        leaving = true
        try {
            val stage = stage()
            if (!hurry && !asleep && stage != null && !talks(host)) withTimeoutOrNull(LEAVE_MS) {
                if (sits) getUp()
                if (grounded) go(stage, stage.below(at), hurry = false)
                val show = FigureTravel.exit(saver != null, calm, wentOut, !grounded, Random::nextInt)
                wentOut = show
                play(FigureTravel.beats(show, stage, at) { model?.msOf(it) })
            }
            if (hurry && stage != null) dashOff(stage) else {
                vanish()
                delay(FADE_MS)
            }
            placed = false
            sits = false
        } finally {
            // Something may have started here meanwhile: then she turns round where she is.
            leaving = false
            going = null
            heading = null
            place = null
            soon()
        }
    }

    /** Somebody called her to another display: she's off before they've noticed that she isn't there yet. */
    private suspend fun dashOff(stage: Stage) {
        sits = false
        val dash = FigureTravel.dash(dashed, !grounded, Random::nextInt)
        dashed = dash
        try {
            coroutineScope {
                launch {
                    delay(FigureTravel.DASH_MS - FigureTravel.DASH_FADE_MS)
                    web?.show(false, FigureTravel.DASH_FADE_MS)
                }
                play(listOf(FigureTravel.leaves(dash, stage, at)))
            }
        } finally {
            gone() // also when she's wanted here after all: then she comes in again
        }
        tell()
    }

    /** Home Assistant hasn't been heard from, so she may be on another display by now: she's gone at once. */
    fun lost() {
        endRehearsal("Lost the connection to Home Assistant.")
        stopMoving()
        vanish()
        place = null
        placed = false
        sits = false
    }

    private fun vanish() {
        gone()
        web?.show(false, FADE_MS)
        tell()
    }

    /** Home Assistant doesn't know where she is: its Lena is older than this, or isn't set up. */
    fun unknown() {
        if (rehearsing != null) endRehearsal("Update the Lena integration in Home Assistant first.")
    }

    // ---- On the screen --------------------------------------------------------------------------

    /** Lets every touch through to what's under it. */
    private class Layer(context: Context) : FrameLayout(context) {
        init {
            isFocusable = false
            descendantFocusability = FOCUS_BLOCK_DESCENDANTS
            importantForAccessibility = IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS
            clipChildren = false
        }

        /** What's in front of her where she hides; null when nothing is. */
        var cover: Path? = null
            set(path) {
                field = path
                invalidate()
            }

        override fun drawChild(canvas: Canvas, child: View, drawingTime: Long): Boolean {
            val path = cover?.takeIf { child is WebView } ?: return super.drawChild(canvas, child, drawingTime)
            val saved = canvas.save()
            canvas.leaveOut(path, child.x, child.y, child.width)
            return super.drawChild(canvas, child, drawingTime).also { canvas.restoreToCount(saved) }
        }

        override fun dispatchTouchEvent(event: MotionEvent): Boolean {
            if (event.actionMasked == MotionEvent.ACTION_DOWN && width > 0 && height > 0) touched(event.x / width, event.y / height)
            return false
        }

        override fun dispatchGenericMotionEvent(event: MotionEvent) = false
    }

    /** The screen saver keeps this touch to itself, which wakes the display; but it finds her when she's hiding there. */
    fun saverTouched(event: MotionEvent) {
        if (FigureWhere.hiding) layer?.dispatchTouchEvent(event)
    }

    private fun arrive(screen: Context) {
        if (host !== screen) leave()
        host = screen
        main.removeCallbacks(closing)
        soon()
    }

    private fun leave() {
        if (host != null) endRehearsal() // it's for the home screen alone
        host = null
        stopMoving()
        gone()
        tell()
        web?.leave()
        layer?.let { (it.parent as? ViewGroup)?.removeView(it) }
        layer = null
        if (web != null) main.postDelayed(closing, KEEP_MS)
        main.postDelayed(absent, ABSENT_MS)
    }

    /** She isn't on the screen any more. */
    private fun gone() {
        nook = null
        behind(null)
        if (shown) awaySince = System.currentTimeMillis()
        shown = false
        taken.value = 0f to 0f
    }

    private val closing = Runnable { close() }

    /** Lets go of her page, in good order. */
    private fun close() {
        val gone = web ?: return
        tries(gone.context).fine()
        drop()
    }

    /** Lets go of her page, whatever state it's in. */
    private fun drop() {
        stopMoving()
        main.removeCallbacks(closing)
        main.removeCallbacks(fine)
        web?.let {
            it.leave()
            it.destroy()
        }
        web = null
        model = null
        place = null
        gone()
    }

    private val fine = Runnable { web?.let { tries(it.context).fine() } }

    /**
     * [update], once whatever is going on is done: a screen says what it shows ([scene]) while it's still being put
     * together, and that's no moment to add a layer to it.
     */
    private fun soon() {
        main.removeCallbacks(updating)
        main.post(updating)
    }

    private val updating = Runnable { update() }

    /** Puts everything the way it should be now: whether she's here, what she's doing, and where. */
    private fun update() {
        val screen = host ?: return
        val app = screen.applicationContext
        val scene = scenes[screen]
        report()
        val here = scene != null && !scene.hidden && wanted(app)
        if (screen is DashboardActivity) {
            screen.watchCards(here && scene.cards)
            if (scene?.cards != true) {
                cards = emptyList()
                known = false
                if (place?.card != null) place = null // no card to sit on any more: somewhere else
            }
        }
        if (!talks(screen) && scene != null && scene.saver != saver) {
            saver = scene.saver
            place = null
        }
        if (screen is Activity) rehearsing?.show(screen)
        if (here) {
            val on = layer ?: Layer(screen).also {
                layer = it
                it.addOnLayoutChangeListener { _, left, top, right, bottom, wasLeft, wasTop, wasRight, wasBottom ->
                    if (right - left != wasRight - wasLeft || bottom - top != wasBottom - wasTop) main.post { laidOut(right - left to bottom - top) }
                }
                val whole = FrameLayout.LayoutParams(MATCH_PARENT, MATCH_PARENT)
                if (screen is DreamService) screen.addContentView(it, whole) else (screen as Activity).addContentView(it, whole)
                rehearsing?.toFront()
            }
            val page = web ?: open(app) ?: return
            page.enter(on)
        }
        if (leaving) return // she has her own way out, and this follows
        // Her page is ready on every display, so she's there the moment she's needed.
        val appears = here && model != null && present(app) && (screen !is RingActivity || atAlarm() != null)
        if (appears != shown) {
            if (appears) shown = true else gone()
            web?.show(appears, FADE_MS)
            if (appears && awaySince > 0 && System.currentTimeMillis() - awaySince > LONG_MS) main.postDelayed({ act(Act("Wave", "Cheerful")) }, FADE_MS)
        }
        if (!appears) {
            stopMoving()
            tell()
            return
        }
        rehearsing?.let { if (!it.started) it.start() }
        settle(scene)
        tell()
        if (screen is RingActivity) fuss(scene.rings)
        main.removeCallbacks(mouth)
        if (FigureStage.doing(DisplayPhase.now) == FigureStage.Doing.TALKING) main.post(mouth)
        if (rehearsing == null && !talks(screen) && !lively) {
            lively = true
            main.postDelayed(restless, FigureStage.PERCH_MS)
            main.postDelayed(idling, Random.nextLong(IDLE_FROM_MS, IDLE_TO_MS))
        }
    }

    /** Whether she's doing small things and changing places by herself. */
    private var lively = false

    private fun stopMoving() {
        trip?.cancel()
        trip = null
        fussing?.cancel()
        fussing = null
        fusses.value = null
        endShow()
        dashes = false
        hides = false
        going = null
        heading = null
        aloft = false
        lively = false
        main.removeCallbacks(mouth)
        main.removeCallbacks(restless)
        main.removeCallbacks(idling)
        main.removeCallbacks(sitting)
    }

    /** She's been in this place for a while. */
    private val restless = object : Runnable {
        override fun run() {
            // Watching the photos she stays in her seat: on the way to another she'd face the room. And she isn't woken.
            if ((saver == Saver.PHOTOS && sits) || asleep || nook != null) main.postDelayed(this, FigureStage.PERCH_MS) else elsewhere()
        }
    }

    /** Nobody has needed her for a bit. */
    private val idling = object : Runnable {
        private var round = Random.nextInt(100)

        override fun run() {
            main.postDelayed(this, Random.nextLong(IDLE_FROM_MS, IDLE_TO_MS))
            if (DisplayPhase.now != DisplayPhase.Phase.IDLE) return
            round++
            val card = if (round % 4 == 0) cards.filter { it !== place?.card }.randomOrNull() else null
            if (card != null && !sits) point(card, "Curious") else act(FigureActs.idle(feelings?.mood, feelings?.energy, round) { model?.msOf(it) != null })
        }
    }

    // ---- Where she is ---------------------------------------------------------------------------

    /** The screen she's on and how she's built; null until both are known. */
    private fun stage(): Stage? {
        val on = layer?.takeIf { it.width > 0 && it.height > 0 } ?: return null
        return Stage(on.width, on.height, inch, model?.build ?: return null, grounded)
    }

    /** Whether she goes without wings: she needs something under her feet then. */
    private val grounded: Boolean get() = model?.run { wings && "walk" in ways } == true && lena?.let(Prefs::figureWings) == false

    /** Somebody gave her wings or took them off: she goes where she can be now. */
    fun wingsChanged() {
        place = null
        soon()
    }

    /** How many of the screen's pixels make an inch, looked up when her layer gets its size. */
    private var inch = 160f

    /** How big the screen says it is, corner to corner in inches; null when it doesn't know. */
    fun screenSays(c: Context): Float? {
        val screen = ScreenDots.display(c) ?: return null
        val now = ScreenDots.metrics(screen)
        // The screen's own pixels: a TV box may draw at 1080p on a 4K TV, and the pixels per inch are the TV's.
        return ScreenInches.said(Tv.isTv(c), screen.mode.physicalWidth, screen.mode.physicalHeight, now.xdpi, now.ydpi)
    }

    private fun measure(c: Context) {
        val now = ScreenDots.metrics(ScreenDots.display(c) ?: return)
        val inches = ScreenInches.of(Prefs.screenInches(c), screenSays(c), Tv.isTv(c), now.widthPixels, now.heightPixels, now.densityDpi)
        inch = hypot(now.widthPixels.toFloat(), now.heightPixels.toFloat()) / inches
    }

    /** Someone said how big this screen is ([Prefs.screenInches]): she has another size, so she finds a place again. */
    fun resized() {
        size = null
        layer?.takeIf { it.width > 0 }?.let { laidOut(it.width to it.height) }
    }

    /** Flies somewhere else on the wall display, unless someone is talking to her. */
    private fun elsewhere(hurried: Boolean = false) {
        val stage = stage() ?: return
        if (rehearsing != null) return
        main.removeCallbacks(restless)
        if (lively) main.postDelayed(restless, FigureStage.PERCH_MS)
        turn++
        place = choose(stage, at)
        this.hurried = hurried
        update()
    }

    /** The place for this [turn], somewhere else than [now]. */
    private fun choose(stage: Stage, now: Spot?): Place = onClock(stage)
        ?: saver?.let { FigureStage.beside(stage, it, texts.values.toList(), turn, now) } ?: FigureStage.next(stage, cards, turn, now)

    /** The cards are still again after she had to get up: she sits down on one, when there's one to sit on. */
    private val sitting = Runnable {
        sitsSoon = false
        val stage = stage() ?: return@Runnable
        if (host !is DashboardActivity || saver != null || FigureStage.seats(stage, cards).isEmpty()) return@Runnable
        if (turn % 2 != 0) turn++ // the next turn is one for a card
        elsewhere()
    }

    /**
     * Her place as things are now. The card she sits on can be somewhere else by now, or gone, whatever happened in
     * between (another screen, a rehearsal), and then she gets up at once: she never sits on nothing.
     */
    private fun checked(stage: Stage): Place {
        val home = place ?: return choose(stage, null)
        val saver = saver
        if (saver == Saver.CLOCK) onClock(stage, home.onClock)?.let { return it }
        if (saver != null) return FigureStage.off(stage, saver, texts.values.toList(), turn, home)
        if (home.card == null || !known) return home
        FigureStage.follow(stage, home, cards)?.let { return it }
        turn += if (turn % 2 == 0) 2 else 1 // to a perch, off the cards that are moving
        hurried = true
        sitsSoon = true
        main.removeCallbacks(sitting)
        main.postDelayed(sitting, STILL_MS)
        return choose(stage, at)
    }

    /** Off at once, without the taking off and landing. */
    private var hurried = false

    /** Goes to where she should be, unless she's there or on her way. */
    private fun settle(scene: Scene) {
        val stage = stage() ?: return // once it's laid out, again
        if (dashes) return
        if (FigureWhere.hiding && rehearsing == null && host?.let(::second) == false) return hide(stage, scene)
        nook?.let { return comeOut(it) }
        val atHome = !talks(host)
        if (place == null || (atHome && rehearsing == null)) place = checked(stage)
        val home = place ?: return
        val stand = if (atHome) home.stand else atAlarm() ?: FigureStage.talking(stage, home.stand, scene.low)
        val sit = home.sit?.takeIf { atHome }
        val to = sit ?: stand
        taken.value = FigureStage.room(stage, stand)
        if (!placed) { // she appears where she belongs
            placed = true
            // By herself she comes in with a show, and to somebody who calls her in one quick move. Asleep she's just there,
            // and so is one who stays on this display.
            val travels = !second(host ?: return) && rehearsing == null && (!atHome || home.onClock != End.ASLEEP)
            val beats = when {
                !travels -> null
                atHome && FigureWhere.looking -> FigureNooks.looksAround(stage, Random.nextInt(2))
                FigureWhere.hurried -> FigureTravel.dash(dashed, !grounded, Random::nextInt).let {
                    dashed = it
                    FigureTravel.arrives(it, stage, stand)
                }
                atHome -> FigureTravel.entrance(saver != null, calm, cameIn, !grounded, Random::nextInt).let {
                    cameIn = it
                    FigureTravel.beats(it, stage, if (grounded) stage.below(stand) else stand) { motion -> model?.msOf(motion) }
                }
                else -> null
            }
            at = beats?.first()?.to ?: to
            sits = sit != null && beats == null
            gotDown = stand
            put()
            if (beats != null) return comeIn(beats, dash = FigureWhere.hurried && !FigureWhere.looking)
        }
        if (showing && rehearsing == null) {
            if (atHome && DisplayPhase.now == DisplayPhase.Phase.IDLE) return // her place is looked up again when she's done
            trip?.cancel() // somebody needs her, and that doesn't wait
            endShow()
            going = null
            hurried = true
        }
        if (rehearsing != null || to == going || (going == null && to == at)) return
        trip?.cancel()
        heading = null
        going = to
        val quick = hurried || !atHome
        hurried = false
        trip = scope.launch {
            travel(stand, sit, quick)
            going = null
            tell()
            if (home.onClock != null) soon() // the clock may have moved on meanwhile
        }
    }

    /** Comes in the way these [beats] say, and then goes to her place, wherever that is by then. A [dash] isn't cut short. */
    private fun comeIn(beats: List<Beat>, dash: Boolean = false) {
        trip?.cancel()
        going = beats.last().to
        dashes = dash
        trip = scope.launch {
            play(beats)
            dashes = false
            aloft = true
            going = null
            soon()
        }
    }

    // ---- Hide and seek --------------------------------------------------------------------------

    /** Whether she's busy hiding, and whether she was already on the screen before this one. */
    private var hides = false
    private var hid = false

    /** The nooks of this screen as it is now. Where her words are, only its edges: what's behind them isn't there. */
    private fun nooks(stage: Stage, scene: Scene): List<Nook> = FigureNooks.all(
        stage, if (scene.cards && host is DashboardActivity && saver == null) cards else emptyList(),
        clocks.values.lastOrNull()?.takeIf { scene.saver == Saver.CLOCK }, if (scene.saver != null) texts.values.toList() else emptyList(),
    )

    /** Hides on this screen, in one nook after another, or goes on with it: what she's behind may have moved. */
    private fun hide(stage: Stage, scene: Scene) {
        val clock = clocks.values.lastOrNull()?.takeIf { scene.saver == Saver.CLOCK }
        val now = nook?.let { FigureNooks.follow(stage, it, if (scene.cards && saver == null) cards else emptyList(), clock) }
        val was = nook
        if (hides && now != null && was != null) {
            if (now == was) return
            nook = now
            at = Spot(at.x + now.up.x - was.up.x, at.y + now.up.y - was.up.y)
            behind(now.cover)
            put()
            return
        }
        val here = placed && !hid // she hides where she already is, for all to see
        hid = true
        trip?.cancel()
        endShow()
        sits = false
        going = null
        placed = true
        place = null
        taken.value = 0f to 0f
        hides = true
        trip = scope.launch {
            if (here) play(listOf(FigureTravel.leaves(FigureTravel.Dash.ASIDE, stage, at)))
            var next = now
            while (true) {
                next = next ?: FigureNooks.pick(stage()?.let { nooks(it, scenes[host] ?: scene) }.orEmpty(), nook, Random::nextInt)
                if (next == null) { // the screen is full of words just now
                    delay(FigureNooks.PEEK_MS.first)
                    continue
                }
                nook = next
                at = next.out
                behind(next.cover)
                web?.blank()
                play(FigureNooks.slipsIn(next), keeps = true)
                lurk()
                nook?.let { play(FigureNooks.ducks(it)) }
                next = null
            }
        }
    }

    /** Keeps low in her nook, and peeks out now and then, until it's time for another. */
    private suspend fun lurk() {
        val until = SystemClock.elapsedRealtime() + FigureNooks.STAY_MS.random()
        while (SystemClock.elapsedRealtime() < until) {
            delay(FigureNooks.PEEK_MS.random())
            nook?.let { play(FigureNooks.peeks(it, peeked++), keeps = true) }
        }
    }

    /** Somebody touched the screen close by: she's gone, and comes out again when the coast is clear. */
    private fun duck() {
        val now = nook?.takeIf { hides } ?: return
        trip?.cancel()
        hides = false
        trip = scope.launch {
            play(FigureNooks.ducks(now), keeps = true)
            delay(FigureNooks.PEEK_MS.first)
            soon() // [hide] goes on in the same nook
        }
    }

    /** Found, or the game is over: she jumps out, and goes about her business. */
    private fun comeOut(from: Nook) {
        nook = null
        hides = false
        hid = false
        behind(null)
        place = null
        comeIn(FigureNooks.comesOut(from))
    }

    /** Puts [cover] in front of her, or nothing any more. */
    private fun behind(cover: Cover?) {
        val on = layer
        val path = if (cover == null || on == null) null else Path().apply {
            val (wide, high) = on.width.toFloat() to on.height.toFloat()
            val step = (cover.right - cover.left) / cover.tops.size
            moveTo(cover.left * wide, high)
            cover.tops.forEachIndexed { i, top ->
                lineTo((cover.left + i * step) * wide, top * high)
                lineTo((cover.left + (i + 1) * step) * wide, top * high)
            }
            lineTo(cover.right * wide, high)
            close()
        }
        on?.cover = path
        web?.cover = path
    }

    /** The size of the screen her [place] is for. */
    private var size: Pair<Int, Int>? = null

    /** Her layer has a size. Another screen of the same size, the one for talking to her say, leaves her where she is. */
    private fun laidOut(now: Pair<Int, Int>) {
        if (now != size) place = null
        size = now
        layer?.let { measure(it.context) }
        put()
        update()
    }

    /** Whether she's had a place on this page yet. */
    private var placed = false

    /**
     * From where she is to [stand], and down on [sit] when there's one. She gets up, takes off and lands on the way,
     * unless she has to be [quick].
     */
    private suspend fun travel(stand: Spot, sit: Spot?, quick: Boolean) {
        val flying = aloft
        aloft = false
        val stage = stage()
        if (stage != null && FigureStage.flies(at, sit ?: stand)) {
            if (sits && quick) sits = false else if (sits) getUp()
            val hovers = FigureStage.aloft(stage, place, at)
            if (grounded || (!hovers && "walk" in model?.ways.orEmpty() && FigureWays.strolls(stage, at, stand))) go(stage, stand, quick)
            else {
                if (!quick && !flying && !hovers) perform("TakeOff")
                way = Gait.FLY
                heading = FigureStage.heading(at, stand)
                tell()
                glide(stand, FigureStage.flightMs(at, stand))
                heading = null
                tell()
                if (!quick && !FigureStage.aloft(stage, place, stand)) perform("Land")
            }
        }
        val down = sit != null
        val ms = model?.msOf(if (down) "SitDown" else "StandUp")?.takeIf { down != sits } ?: FADE_MS
        sits = down
        gotDown = stand
        tell()
        glide(sit ?: stand, ms)
    }

    /** Goes [to] a spot on her own feet: she walks, hops and climbs. */
    private suspend fun go(stage: Stage, to: Spot, hurry: Boolean) {
        for (leg in FigureWays.legs(stage, at, to, hurry)) {
            way = leg.way
            heading = leg.heading
            tell()
            glide(leg.ms) { from, part -> FigureWays.along(from, leg, part) }
            at = leg.to
            put()
        }
        heading = null
        way = Gait.FLY
        tell()
    }

    /** Gets up from what she sits on. */
    private suspend fun getUp() {
        sits = false
        tell()
        glide(gotDown ?: at, model?.msOf("StandUp") ?: 0)
    }

    /** Does [motion] and waits until it's nearly over, so the next one runs into it. */
    private suspend fun perform(motion: String) {
        val ms = model?.msOf(motion) ?: return
        call("act(${JSONObject.quote(motion)})")
        delay(ms * 8 / 10)
    }

    /** Moves her picture to [to] in [ms]. */
    private suspend fun glide(to: Spot, ms: Long) {
        glide(ms) { from, part -> FigureStage.along(from, to, part) }
        at = to
        put()
    }

    /** Moves her picture for [ms] along a [way]: where she is part of the way (0 to 1) from where she was. */
    private suspend fun glide(ms: Long, way: (Spot, Float) -> Spot) = suspendCancellableCoroutine { done ->
        val from = at
        val move = ValueAnimator.ofFloat(0f, 1f)
        move.duration = ms
        move.interpolator = LinearInterpolator() // the way itself slows down and speeds up
        move.addUpdateListener {
            at = way(from, it.animatedValue as Float)
            put()
        }
        move.addListener(object : AnimatorListenerAdapter() {
            override fun onAnimationEnd(animation: Animator) {
                if (done.isActive) done.resume(Unit)
            }
        })
        done.invokeOnCancellation { main.post { move.cancel() } }
        move.start()
    }

    /** Puts her page at [at] on the screen as it is now. */
    private fun put() {
        val on = layer ?: return
        val page = web ?: return
        if (on.width == 0 || on.height == 0) return
        val side = (stage() ?: return).side.toInt()
        page.put(side, at.x * on.width - side / 2f, at.y * on.height - side / 2f)
    }

    // ---- What she does --------------------------------------------------------------------------

    private fun call(what: String) {
        if (model != null) web?.evaluateJavascript("window.figure && window.figure.$what", null)
    }

    /** Tells her page what she's doing and how she feels, when that changed. */
    private fun tell() {
        if (model == null) return
        val doing = if (heading != null) FigureStage.Doing.FLYING else FigureStage.doing(DisplayPhase.now)
        val state = JSONObject()
            .put("shown", shown)
            .put("doing", doing.word)
            .put("heading", heading ?: 0f)
            .put("way", way.word)
            .put("wings", !grounded)
            .put("aloft", !sits && heading == null && stage()?.let { FigureStage.aloft(it, place, at) } == true)
            .put("sits", sits)
            .put("watching", watched() ?: JSONObject.NULL)
            .put("aside", place?.onClock?.aside?.takeIf { sits && !talks(host) } ?: 0)
            .put("sleeps", asleep)
            .put("dim", scenes[host]?.night == true)
            .put("fuss", fusses.value ?: JSONObject.NULL)
            .put("feelings", feelings?.let { f -> JSONObject().put("mood", f.mood).put("energy", f.energy).put("moment", f.moment) } ?: JSONObject.NULL)
            .toString()
        if (state != told) {
            told = state
            call("show($state)")
        }
        wake()
    }

    /** Where the photos she watches are, seen from her; null when she doesn't watch any. */
    private fun watched(): JSONObject? {
        val seat = place?.sit ?: return null
        val stage = stage()?.takeIf { sits && saver == Saver.PHOTOS && !talks(host) } ?: return null
        return FigureStage.middle(stage, seat).let { (x, y) ->
            JSONObject().put("x", x).put("y", y).put("half", stage.width / 2f / minOf(stage.width, stage.height))
        }
    }

    /** Has her do something once, unless she's flying, coming or going, hiding, asleep or rehearsing. */
    fun act(what: Act) {
        if (!shown || asleep || nook != null || heading != null || showing || rehearsing != null) return
        call("act(${what.motion?.let(JSONObject::quote)}, ${what.look?.let(JSONObject::quote)})")
    }

    private fun point(card: Card, look: String? = null) =
        act(Act(FigureActs.pointing(at, (card.left + card.right) / 2, (card.top + card.bottom) / 2), look))

    /** She starts on [piece] of what she says aloud: she points at what it's about, or does what goes with it. */
    fun says(piece: String) {
        if (!shown || System.currentTimeMillis() - gestured < GESTURE_MS) return
        val card = FigureActs.about(piece, cards)
        val countdown = cards.isNotEmpty() && FigureActs.aboutCountdown(piece) && host?.let { !Timers.items(it).value.isNullOrEmpty() } == true
        val what = FigureActs.forWords(piece)
        when {
            card != null -> point(card, what?.look)
            countdown -> act(Act("PointUp", what?.look))
            what != null -> act(what)
            else -> return
        }
        gestured = System.currentTimeMillis()
    }

    /**
     * Someone touched the screen at [x], [y], which goes on to what's there: she looks, and moves off it. Hiding here, she's
     * been found when it's her they touched, and ducks when they missed.
     */
    private fun touched(x: Float, y: Float) {
        val stage = stage() ?: return
        if (!shown || leaving || rehearsing != null) return
        if (FigureWhere.hiding && FigureStage.caught(stage, at, x, y)) {
            lena?.let(FigureWhere::found)
            soon() // out she comes
            return
        }
        if (nook != null) return duck()
        if (going != null) return
        if (!talks(host) && FigureStage.behind(stage, at, x, y)) elsewhere(hurried = true)
        else call("glance(${FigureActs.glance(at, x)})")
    }

    /** Where the dashboard's cards are now. When the one she sits on is gone or somewhere else, she gets up. */
    fun onCards(now: List<Card>) {
        cards = now
        known = true
        if (host !is DashboardActivity) return // looked at when it's back ([checked])
        if (sitsSoon) {
            main.removeCallbacks(sitting)
            main.postDelayed(sitting, STILL_MS)
        }
        val rehearsal = rehearsing
        if (rehearsal != null) rehearsal.cardsMoved()
        else if (place?.card != null || nook?.card != null) update()
    }

    // ---- A rehearsal ----------------------------------------------------------------------------

    private var rehearsing: Rehearsal? = null

    /**
     * Opens the home screen with her on it, going through everything she can do, whether she's switched on or not.
     * It ends by itself, with Stop, or when the screen is left, and changes no setting.
     */
    fun rehearse(from: Activity) {
        val app = from.applicationContext
        val version = kept(app).getString(VERSION, null) ?: return
        tries(app).fine()
        rehearsing?.end()
        rehearsing = Rehearsal()
        fetch(app, version)
        from.startActivity(Intent(from, DashboardActivity::class.java))
    }

    /** Ends it; [why] when it couldn't go on. */
    private fun endRehearsal(why: String? = null) {
        val was = rehearsing ?: return
        rehearsing = null
        was.end(why)
        endShow()
        behind(null)
        call("attempt()")
        placed = false // back to where she belongs
        trip?.cancel()
        sits = false
        main.post {
            update()
            val app = web?.context ?: return@post
            if (!Prefs.figure(app)) main.postDelayed({ if (rehearsing == null && !Prefs.figure(app)) close() }, FADE_MS)
        }
    }

    private class Rehearsal {
        private val caption = FigureCaption { endRehearsal() }
        private var job: Job? = null
        val started: Boolean get() = job != null

        /** Whether she's sitting, and whether she's just on her way down or up. */
        private var sat = false
        private var moving = false

        fun show(screen: Activity) = caption.show(screen)
        fun toFront() = caption.toFront()

        fun start() {
            val can = model ?: return
            stopMoving()
            val steps = FigureActs.rehearsal(can.motions, can.looks)
            job = scope.launch {
                delay(1_000) // the cards are known by then
                steps.forEachIndexed { i, step ->
                    WallDisplay.waitAgain()
                    caption.say("${step.name} · ${i + 1} of ${steps.size}")
                    run(step, can)
                }
                comeAndGo()
                endRehearsal()
            }
        }

        /** The card she sits on moved: she goes along, or to another one. */
        fun cardsMoved() {
            val stage = stage() ?: return
            val home = place?.takeIf { sat || it.card != null } ?: return
            val now = home.takeIf { it.card != null }?.let { FigureStage.follow(stage, it, cards) } ?: FigureStage.next(stage, cards, 1, null)
            if (now == home) return
            place = now
            if (!sat || moving) return
            trip?.cancel()
            trip = scope.launch { glide(now.sit ?: now.stand, FADE_MS) }
        }

        /** Every way she comes in and goes out, on her way from one display to another. */
        private suspend fun comeAndGo() {
            val stage = stage() ?: return
            call("attempt()")
            sits = false
            val ins = FigureTravel.Entrance.entries.filter { !grounded || !it.flies }
            val outs = FigureTravel.Exit.entries.filter { !grounded || !it.flies }
            val dashes = FigureTravel.Dash.entries.filter { !grounded || !it.flies }
            val hides = scenes[host]?.let { nooks(stage, it) }.orEmpty().groupBy { it.hole }.values.map { it.random() }
            val shows = ins.size + outs.size + 2 * dashes.size + 1 + hides.size
            var number = 0
            suspend fun show(words: String, beats: List<Beat>) {
                WallDisplay.waitAgain()
                caption.say("$words · ${++number} of $shows")
                play(beats)
            }
            val stand = FigureStage.perches(stage).first().stand
            val long = { motion: String -> model?.msOf(motion) }
            // By turns, so she goes out before she comes in again.
            if (grounded) go(stage, stage.below(at), hurry = false)
            for (i in 0 until maxOf(ins.size, outs.size)) {
                outs.getOrNull(i)?.let { show(it.words, FigureTravel.beats(it, stage, at, long)) }
                ins.getOrNull(i)?.let { show(it.words, FigureTravel.beats(it, stage, stand, long)) }
                if (grounded) {
                    go(stage, stand, hurry = false)
                    continue
                }
                way = Gait.FLY
                heading = FigureStage.heading(at, stand)
                tell()
                glide(stand, FigureStage.flightMs(at, stand))
                heading = null
                tell()
            }
            // And when somebody calls her, and in hide and seek.
            for (dash in dashes) {
                show(dash.leaves, listOf(FigureTravel.leaves(dash, stage, at)))
                delay(FADE_MS)
                show(dash.comes, FigureTravel.arrives(dash, stage, if (grounded) stage.below(stand) else stand))
                delay(FADE_MS)
            }
            show("Looks for a spot to hide", FigureNooks.looksAround(stage, 0))
            play(listOf(FigureTravel.leaves(FigureTravel.Dash.ASIDE, stage, at)))
            for (nook in hides) {
                behind(nook.cover)
                web?.blank()
                show(nook.hole.words, FigureNooks.slipsIn(nook) + FigureNooks.peeks(nook, 0) + FigureNooks.ducks(nook))
            }
            behind(null)
        }

        private suspend fun run(step: Try, can: Model) {
            val stage = stage() ?: return
            val ms = step.motion?.let(can::msOf) ?: step.ms
            when (step.motion) {
                // Off to a card for the sitting that comes next, when there's one.
                "Flying" -> {
                    val seat = FigureStage.next(stage, cards, 1, at)
                    val there = FigureStage.next(stage, cards, 0, seat.stand)
                    if (grounded) for (to in listOf(there.stand, seat.stand)) {
                        call("attempt()")
                        go(stage, to, hurry = false)
                    } else for (to in listOf(there.stand, seat.stand)) {
                        heading = FigureStage.heading(at, to)
                        call("attempt()")
                        tell()
                        glide(to, 2 * FigureStage.flightMs(at, to))
                    }
                    place = seat
                    heading = null
                    tell()
                }
                "SitDown", "StandUp" -> {
                    call("attempt(${JSONObject.quote(step.motion)})")
                    sat = step.motion == "SitDown"
                    fun goal() = place?.let { if (sat) it.sit else it.stand }
                    moving = true
                    cardsMoved() // they may have, while she flew
                    goal()?.let { glide(it, ms) } ?: delay(ms)
                    goal()?.let { if (it != at) glide(it, FADE_MS) } // the card moved meanwhile
                    moving = false
                }
                else -> {
                    call("attempt(${step.motion?.let(JSONObject::quote)}, ${step.look?.let(JSONObject::quote)})")
                    delay(step.ms)
                }
            }
        }

        fun end(why: String? = null) {
            job?.cancel()
            if (why != null) caption.say(why)
            caption.close(if (why == null) 0 else 6_000)
        }
    }

    /** Her mouth, with what comes out of the speaker at this moment. */
    private val mouth: Runnable = object : Runnable {
        private val sound = FloatArray(800) // a twentieth of a second

        override fun run() {
            if (!shown || FigureStage.doing(DisplayPhase.now) != FigureStage.Doing.TALKING) return
            val voice = host?.let { scenes[it] }?.voice
            // The phone's own voice, or a speaker elsewhere: how loud she is isn't known here, and the page makes it up.
            val heard = voice?.playing?.let { playing ->
                playing.sounding()?.also { now -> playing.played.copy(now - sound.size / 2, sound) }
            } != null
            val open = if (heard) FigureStage.mouth(sound) else if (voice == null) -1f else 0f
            val shape = if (heard) FigureStage.shape(sound) else MouthShape()
            call("level($open, {wide: ${shape.wide}, round: ${shape.round}, press: ${shape.press}})")
            main.postDelayed(this, MOUTH_MS)
        }
    }

    // ---- Her page -------------------------------------------------------------------------------

    /** Makes her page and starts loading the model; null when this device's web view is too old for it. */
    @SuppressLint("SetJavaScriptEnabled")
    private fun open(app: Context): FigurePage? {
        if (!WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER)) {
            giveUp(app, "Android System WebView is too old here; update it in the Play Store")
            return null
        }
        tries(app).begins()
        told = ""
        val files = WebViewAssetLoader.Builder()
            .addPathHandler("/assets/", WebViewAssetLoader.AssetsPathHandler(app))
            .addPathHandler("/model/", WebViewAssetLoader.InternalStoragePathHandler(app, folder(app)))
            .build()
        val page = FigurePage(app, ScreenDots.finer(app))
        page.settings.apply {
            javaScriptEnabled = true
            allowFileAccess = false
            allowContentAccess = false
            blockNetworkLoads = true // the page, the engine and the model are all on this device
        }
        page.webViewClient = object : WebViewClient() {
            override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse? =
                files.shouldInterceptRequest(request.url)

            // The page is the app's own and goes nowhere else.
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest) = true

            /** Android ended her page (it crashed, or memory ran short). Unhandled, that would end the whole app. */
            override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
                if (web === view) crashed(app, "her page crashed") else view.destroy()
                return true
            }
        }
        WebViewCompat.addWebMessageListener(page, "lenaFigure", setOf(ORIGIN)) { view, message, _, _, _ ->
            val said = runCatching { JSONObject(message.data ?: "") }.getOrNull()
            if (web === view && said != null) when {
                said.optBoolean("ready") -> {
                    model = able(said)
                    wears(app)?.let { if (it != worn) change(it) }
                    main.postDelayed(fine, FINE_MS)
                    update()
                }
                said.optBoolean("lost") -> crashed(app, "the graphics chip gave up on her")
                else -> giveUp(app, said.optString("failed"))
            }
        }
        web = page
        placed = false
        worn = wears(app)
        page.loadUrl(worn?.let { "$PAGE?wears=${clothes(it)}" } ?: PAGE)
        return page
    }

    /** What her page said she can do. */
    private fun able(said: JSONObject): Model {
        val motions = said.optJSONArray("motions") ?: JSONArray()
        val looks = said.optJSONArray("looks") ?: JSONArray()
        return Model(
            (0 until motions.length()).map(motions::getJSONObject).associate { it.getString("name") to it.getDouble("seconds").toFloat() },
            (0 until looks.length()).map(looks::getString),
            Build(
                feet = said.getDouble("feet").toFloat(),
                wide = said.getDouble("wide").toFloat(),
                seat = if (said.isNull("seat")) null else said.getDouble("seat").toFloat(),
                reach = said.optDouble("reach", 0.0).toFloat(),
                bed = said.getDouble("bed").toFloat(),
                middle = said.getDouble("middle").toFloat(),
            ),
            said.optBoolean("wings"),
            said.optJSONArray("ways")?.let { ways -> (0 until ways.length()).map(ways::getString).toSet() }.orEmpty(),
        )
    }

    /** Something went wrong that may go right the next time; not more than [FigureTries.LIMIT] times in a row. */
    private fun crashed(app: Context, why: String) {
        drop()
        if (tries(app).allowed) main.postDelayed({ update() }, AGAIN_MS) else giveUp(app, why)
    }

    private fun giveUp(app: Context, why: String) {
        drop()
        tries(app).hopeless()
        if (rehearsing != null) endRehearsal("She can't be shown on this device. Logs says why.")
        Logs.w(TAG, "Her 3D figure can't be shown on this device: $why")
    }
}
