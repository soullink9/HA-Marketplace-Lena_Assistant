package io.github.soullink9.lena

import android.animation.ValueAnimator
import android.annotation.SuppressLint
import android.app.Activity
import android.app.Application
import android.content.Context
import android.content.SharedPreferences
import android.graphics.Color
import android.os.Bundle
import android.os.Handler
import android.os.Looper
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
import androidx.webkit.WebViewAssetLoader
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.MainScope
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.util.WeakHashMap

/**
 * Her 3D figure on this device: flying over the wall display, and beside her words while you talk to her.
 *
 * There's a model only once somebody dropped one into Home Assistant (custom_components/lena/figure.py). Until then this
 * does nothing at all, and Settings doesn't mention it. With a model there's a switch, off at first.
 *
 * She's a see-through web page ([assets/figure][PAGE], drawn with three.js) in a layer over Lena's screens. The page is
 * made once and handed from screen to screen, so she flies from her perch to where you're talking. Touches and the
 * remote go straight through to what's under her. What she does and where she is comes from [FigureStage].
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

    /** What a screen says about itself: whether she's in the way there, where her words are, and what plays her voice. */
    private data class Scene(val hidden: Boolean, val low: Boolean, val voice: VoicePlayer?)

    private val main = Handler(Looper.getMainLooper())
    private val scope: CoroutineScope = MainScope()
    private val scenes = WeakHashMap<Activity, Scene>()

    private var host: Activity? = null
    private var layer: Layer? = null
    private var web: WebView? = null
    private var ready = false
    private var shown = false
    private var fetching: Job? = null

    private var feelings: Feelings? = null
    private var turn = 0
    private var at = FigureStage.perch(0)
    private var flight: ValueAnimator? = null
    private var told = ""

    /** Follows Lena's screens (set up in [LenaApp]): she's on whichever of hers is in front. */
    fun followScreens(app: Application) {
        app.registerActivityLifecycleCallbacks(object : Application.ActivityLifecycleCallbacks {
            override fun onActivityResumed(activity: Activity) {
                if (activity is DashboardActivity || activity is AskActivity) arrive(activity)
            }
            override fun onActivityPaused(activity: Activity) {
                if (host === activity) leave()
            }
            override fun onActivityDestroyed(activity: Activity) {
                scenes.remove(activity)
            }
            override fun onActivityCreated(activity: Activity, savedInstanceState: Bundle?) {}
            override fun onActivityStarted(activity: Activity) {}
            override fun onActivityStopped(activity: Activity) {}
            override fun onActivitySaveInstanceState(activity: Activity, outState: Bundle) {}
        })
        DisplayPhase.listen { soon() }
    }

    /**
     * What [screen] shows now: [hidden] when she'd be in the way (the screensaver, a story, typing), [low] when her words
     * are at its top, and the [voice] her mouth follows.
     */
    fun scene(screen: Activity, hidden: Boolean, low: Boolean = false, voice: VoicePlayer? = null) {
        val scene = Scene(hidden, low, voice)
        if (scenes.put(screen, scene) != scene && host === screen) soon()
    }

    /** What Home Assistant just said ([HomeAssistant.now]): how she feels, and which model there is, or null for none. */
    fun heard(c: Context, feelings: Feelings?, version: String?) {
        val app = c.applicationContext
        main.post {
            this.feelings = feelings
            if (version != kept(app).getString(VERSION, null)) newModel(app, version)
            if (version != null && Prefs.figure(app)) fetch(app, version)
            update()
        }
    }

    // ---- The model ------------------------------------------------------------------------------

    private const val VERSION = "version" // the model Home Assistant has
    private const val FETCHED = "fetched" // the one that's here
    private const val TRIES = "tries"

    private fun kept(c: Context): SharedPreferences = c.getSharedPreferences("figure", Context.MODE_PRIVATE)
    private fun folder(c: Context) = File(c.filesDir, "figure")
    private fun file(c: Context) = File(folder(c), "lena.glb")

    // Written at once: a crash right after must not lose it.
    @SuppressLint("ApplySharedPref")
    private fun tries(c: Context) = FigureTries({ kept(c).getInt(TRIES, 0) }) { kept(c).edit().putInt(TRIES, it).commit() }

    /** Whether there's a model to show, and so a switch for it in Settings. */
    fun offered(c: Context): Boolean = kept(c).getString(VERSION, null) != null

    /** Whether this device gave up on the model; the log says why. */
    fun gaveUp(c: Context): Boolean = !tries(c).allowed

    /** Switched on or off in Settings. On, a device that gave up tries again. */
    fun switched(c: Context, on: Boolean) {
        if (on) tries(c).fine()
        val version = kept(c).getString(VERSION, null)
        if (on && version != null) fetch(c.applicationContext, version)
        if (!on) close()
    }

    /** Another model, or none any more: the old one goes. */
    private fun newModel(c: Context, version: String?) {
        fetching?.cancel()
        fetching = null
        close()
        folder(c).deleteRecursively()
        kept(c).edit().clear().putString(VERSION, version).apply()
    }

    /** Downloads the model, unless it's here or on its way. When it fails, the next minute's look tries again. */
    private fun fetch(c: Context, version: String) {
        if (kept(c).getString(FETCHED, null) == version || fetching?.isActive == true) return
        val house = HomeAssistant.from(c) ?: return
        fetching = scope.launch {
            val part = File(folder(c), "lena.part")
            try {
                withContext(Dispatchers.IO) {
                    folder(c).mkdirs()
                    val conn = house.openStream("/api/lena/figure")
                    try {
                        conn.inputStream.use { from -> part.outputStream().use { from.copyTo(it) } }
                        val whole = conn.contentLengthLong
                        if (whole >= 0 && part.length() != whole) throw IOException("the download was cut off")
                    } finally {
                        conn.disconnect()
                    }
                    if (!part.renameTo(file(c))) throw IOException("the model couldn't be stored")
                }
                kept(c).edit().putString(FETCHED, version).apply()
                update()
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                part.delete()
                if (!Outage.failed(e)) Logs.w(TAG, "Couldn't get her 3D model", e)
            }
        }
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

        override fun dispatchTouchEvent(event: MotionEvent) = false
        override fun dispatchGenericMotionEvent(event: MotionEvent) = false
    }

    private fun arrive(screen: Activity) {
        if (host !== screen) leave()
        host = screen
        main.removeCallbacks(closing)
        soon()
    }

    private fun leave() {
        host = null
        stopMoving()
        shown = false
        tell()
        web?.let { (it.parent as? ViewGroup)?.removeView(it) }
        layer?.let { (it.parent as? ViewGroup)?.removeView(it) }
        layer = null
        if (web != null) main.postDelayed(closing, KEEP_MS)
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
            (it.parent as? ViewGroup)?.removeView(it)
            it.destroy()
        }
        web = null
        ready = false
        shown = false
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
        val here = scene != null && !scene.hidden && Prefs.figure(app) && kept(app).getString(FETCHED, null) != null &&
            tries(app).allowed
        if (here) {
            val on = layer ?: Layer(screen).also {
                layer = it
                it.addOnLayoutChangeListener { _, left, top, right, bottom, wasLeft, wasTop, wasRight, wasBottom ->
                    if (right - left != wasRight - wasLeft || bottom - top != wasBottom - wasTop) main.post { place(); update() }
                }
                screen.addContentView(it, FrameLayout.LayoutParams(MATCH_PARENT, MATCH_PARENT))
            }
            val page = web ?: open(app) ?: return
            if (page.parent == null) on.addView(page)
        }
        val appears = here && ready
        if (appears != shown) {
            shown = appears
            web?.animate()?.alpha(if (appears) 1f else 0f)?.setDuration(FADE_MS)
        }
        if (!appears) {
            stopMoving()
            tell()
            return
        }
        fly(scene!!)
        tell()
        main.removeCallbacks(mouth)
        if (FigureStage.doing(DisplayPhase.now) == FigureStage.Doing.TALKING) main.post(mouth)
        main.removeCallbacks(restless)
        if (screen is DashboardActivity) main.postDelayed(restless, FigureStage.PERCH_MS)
    }

    private fun stopMoving() {
        flight?.cancel()
        flight = null
        main.removeCallbacks(mouth)
        main.removeCallbacks(restless)
    }

    /** She's been on this perch for a while. */
    private val restless = Runnable {
        turn++
        update()
    }

    /** Off to where she should be, unless she's there or on her way. */
    private fun fly(scene: Scene) {
        val on = layer?.takeIf { it.width > 0 && it.height > 0 } ?: return // once it's laid out, again
        val to = goal(scene, on)
        if (!placed) { // she appears where she belongs
            placed = true
            at = to
            place()
        }
        if (to == going || (going == null && to == at)) return
        flight?.cancel()
        val from = at
        going = to
        flight = ValueAnimator.ofFloat(0f, 1f).apply {
            duration = FigureStage.flightMs(from, to)
            interpolator = LinearInterpolator() // FigureStage.along slows down at the ends
            addUpdateListener {
                at = FigureStage.along(from, to, it.animatedValue as Float)
                place()
            }
            addListener(object : android.animation.AnimatorListenerAdapter() {
                override fun onAnimationEnd(animation: android.animation.Animator) {
                    if (flight !== animation) return
                    flight = null
                    going = null
                    heading = null
                    tell()
                }
            })
        }
        heading = if (FigureStage.flies(from, to)) FigureStage.heading(from, to) else null
        flight?.start()
    }

    /** Whether she's had a place on this page yet. */
    private var placed = false
    /** Where she's flying to; null once she's there. */
    private var going: Spot? = null
    /** Which way she's flying; null while she isn't. */
    private var heading: Float? = null

    private fun goal(scene: Scene, on: View): Spot {
        val (w, h) = on.width to on.height
        val spot = if (host is AskActivity) FigureStage.beside(w, h, scene.low) else FigureStage.perch(turn)
        return FigureStage.fitted(spot, w, h)
    }

    /** Puts her page at [at] on the screen as it is now. */
    private fun place() {
        val on = layer ?: return
        val page = web ?: return
        if (on.width == 0 || on.height == 0) return
        val side = (FigureStage.BIGGEST * minOf(on.width, on.height)).toInt()
        if (page.layoutParams?.width != side) page.post { page.layoutParams = FrameLayout.LayoutParams(side, side) }
        page.translationX = at.x * on.width - side / 2f
        page.translationY = at.y * on.height - side / 2f
        page.scaleX = at.size / FigureStage.BIGGEST
        page.scaleY = page.scaleX
    }

    /** Tells her page what she's doing and how she feels, when that changed. */
    private fun tell() {
        val page = web ?: return
        if (!ready) return
        val doing = if (heading != null) FigureStage.Doing.FLYING else FigureStage.doing(DisplayPhase.now)
        val state = JSONObject()
            .put("shown", shown)
            .put("doing", doing.word)
            .put("heading", heading ?: 0f)
            .put("size", (going ?: at).size / FigureStage.BIGGEST)
            .put("feelings", feelings?.let { f -> JSONObject().put("mood", f.mood).put("energy", f.energy).put("moment", f.moment) } ?: JSONObject.NULL)
            .toString()
        if (state == told) return
        told = state
        page.evaluateJavascript("window.figure && window.figure.show($state)", null)
    }

    /** Her mouth, with what comes out of the speaker at this moment. */
    private val mouth = object : Runnable {
        private val sound = FloatArray(800) // a twentieth of a second

        override fun run() {
            val page = web ?: return
            if (!shown || FigureStage.doing(DisplayPhase.now) != FigureStage.Doing.TALKING) return
            val voice = host?.let { scenes[it] }?.voice
            // The phone's own voice, or a speaker elsewhere: how loud she is isn't known here, and the page makes it up.
            val open = if (voice == null) -1f else voice.playing?.let { playing ->
                playing.sounding()?.let { now ->
                    playing.played.copy(now - sound.size / 2, sound)
                    FigureStage.mouth(sound)
                }
            } ?: 0f
            page.evaluateJavascript("window.figure && window.figure.level($open)", null)
            main.postDelayed(this, MOUTH_MS)
        }
    }

    // ---- Her page -------------------------------------------------------------------------------

    /** Makes her page and starts loading the model; null when this device's web view is too old for it. */
    @SuppressLint("SetJavaScriptEnabled")
    private fun open(app: Context): WebView? {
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
        val page = WebView(app)
        page.setBackgroundColor(Color.TRANSPARENT)
        page.alpha = 0f
        page.isFocusable = false
        page.layoutParams = FrameLayout.LayoutParams(1, 1) // place() gives her size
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
                    ready = true
                    main.postDelayed(fine, FINE_MS)
                    update()
                }
                said.optBoolean("lost") -> crashed(app, "the graphics chip gave up on her")
                else -> giveUp(app, said.optString("failed"))
            }
        }
        web = page
        placed = false
        page.loadUrl(PAGE)
        return page
    }

    /** Something went wrong that may go right the next time; not more than [FigureTries.LIMIT] times in a row. */
    private fun crashed(app: Context, why: String) {
        drop()
        if (tries(app).allowed) main.postDelayed({ update() }, AGAIN_MS) else giveUp(app, why)
    }

    private fun giveUp(app: Context, why: String) {
        drop()
        tries(app).hopeless()
        Logs.w(TAG, "Her 3D figure can't be shown on this device: $why")
    }
}
