package io.github.soullink9.lena

import androidx.compose.material.icons.rounded.VideocamOff
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.input.pointer.PointerEventType
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.graphics.Brush
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.animation.fadeOut
import androidx.compose.animation.fadeIn
import androidx.compose.animation.AnimatedVisibility
import android.content.Context
import android.content.Intent
import android.graphics.BitmapFactory
import android.os.Bundle
import android.os.SystemClock
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsFocusedAsState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material.icons.automirrored.rounded.VolumeOff
import androidx.compose.material.icons.automirrored.rounded.VolumeUp
import androidx.compose.material.icons.rounded.ChevronLeft
import androidx.compose.material.icons.rounded.ChevronRight
import androidx.compose.material.icons.rounded.Mic
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.input.key.KeyEventType
import androidx.compose.ui.input.key.key
import androidx.compose.ui.input.key.nativeKeyCode
import androidx.compose.ui.input.key.onPreviewKeyEvent
import androidx.compose.ui.input.key.type
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import org.json.JSONArray
import org.json.JSONObject

/**
 * Camera mode: the Home Assistant cameras this device may show ([Cameras]), as a grid of still
 * pictures or one live in the spotlight, in the five views of [CameraDirector]. Opened only by someone (the
 * Cameras card on the TV home, the bar's camera button, Settings, or asking her to show the cameras), and
 * everything stops when it closes: the connection to Home Assistant, the pictures, the motion it watches.
 *
 * The remote: arrows move between pictures, OK puts one in the spotlight, OK held selects it, left and right
 * change camera in the spotlight and OK turns its sound on or off (muted at first), Menu chooses the view or talks to
 * her, Back goes to the grid and then out. On a touch screen: tap, long press, the arrows and the sound button on the
 * spotlight, and the views along the top.
 *
 * She hears her name here too, and changes or closes it when asked ([Shows]). OK held in the spotlight, the remote's
 * search button, and the microphone at the top on a touch screen do the same as her name.
 */
class CameraActivity : ComponentActivity(), ShowScreen {

    // Dark on a TV (Tv.darkOnTv).
    override fun attachBaseContext(newBase: Context) {
        super.attachBaseContext(newBase)
        Tv.darkOnTv(this, newBase)
    }

    companion object {
        private const val TAG = "Cameras"
        private const val TICK_MS = 500L
        private const val STILL_MS = 2_000L

        /** How often [refreshStills] looks for a camera whose picture is due. */
        private const val STILL_LOOK_MS = 250L

        /** What was asked ("show me the front door camera"): a camera named in it opens in the spotlight. */
        const val EXTRA_ASKED = "asked"

        /** The ID of the camera to open in the spotlight. */
        const val EXTRA_CAMERA = "camera"

        /** The waits before connecting again after the connection to Home Assistant ends, longer each time. */
        private val RECONNECT_MS = listOf(2_000L, 5_000L, 10_000L, 30_000L)

        /** How long the bar stays over the pictures after a touch or a key. */
        private const val CHROME_MS = 4_000L

        /** More cameras than fit a screen (3 × 3): their pictures refresh half as often. */
        private const val MANY = 9
    }

    private val tv by lazy { Tv.isTv(this) }

    /** Listens for her name while the cameras are up; nothing else does then. */
    private val herName = HerName(this)

    /** The remote in the spotlight: OK held, or its search button, talks to her. */
    private val remote = Remote(onTalk = { herName.talk() })

    private var socket: HaSocket? = null

    /** The live picture's player; state, so a new one (after a reconnect, or a crashed page) goes on screen. */
    private var live by mutableStateOf<CameraLive?>(null)
    private var director: CameraDirector? = null
    private var running: Job? = null

    /** The included cameras, in their order. */
    private var cameras by mutableStateOf<List<FoundCamera>>(emptyList())
    private var screen by mutableStateOf<CameraDirector.Screen?>(null)
    private var problem by mutableStateOf<String?>(null)

    /** Until when the bar shows over the pictures ([showChrome]); it fades away after that. */
    private var chromeUntil by mutableLongStateOf(0L)

    /** While the connection is down with cameras on screen: what's happening, in a line over them. */
    private var reconnecting by mutableStateOf<String?>(null)
    private var liveState by mutableStateOf(CameraLive.State.CONNECTING)
    private var choosingView by mutableStateOf(false)
    private var selected by mutableStateOf<Set<String>>(emptySet())
    private var view by mutableStateOf(CameraView.SHOW_ALL)

    /** Whether the camera in the spotlight is heard: always off when camera mode opens, and quiet while she's talked to. */
    private var sound by mutableStateOf(false)

    /** The latest still picture of each camera (by camera ID), in memory only. */
    private val stills = mutableStateMapOf<String, ImageBitmap>()

    /** Which of each camera's motion sensors are on now: the camera moves while any is. */
    private val activeSensors = HashMap<String, MutableSet<String>>()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        // A camera wall stays on while it's open; the rest of the time Android's own screen timeout applies.
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        setContent { LenaTheme { Screen() } }
        // A wall display goes on collecting what it's asked: another camera, from here or from another display.
        DisplaySync.watch(this, AskActivity.From.OTHER, doorway = false)
    }

    /** Asked again while open ("show the back yard"): goes to that camera. */
    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        director?.let { takeAsked(it) }
    }

    /** Puts the camera this was opened for in the spotlight, once: Back then goes to the grid. */
    private fun takeAsked(d: CameraDirector) {
        val named = intent.getStringExtra(EXTRA_ASKED)?.let { Cameras.named(cameras, it)?.id }
        val wanted = intent.getStringExtra(EXTRA_CAMERA).orEmpty().ifBlank { named }
        intent.removeExtra(EXTRA_ASKED)
        intent.removeExtra(EXTRA_CAMERA)
        if (wanted == null) return
        d.choose(wanted)
        tick()
    }

    /** She was asked for another camera, or for all of them, while this is open. */
    override fun take(next: Show): Boolean {
        val d = director
        val now = System.currentTimeMillis()
        when (next.what) {
            "camera" -> if (d != null) d.choose(next.camera) else intent.putExtra(EXTRA_CAMERA, next.camera) // still connecting
            // Out of the spotlight, whatever put a camera there.
            "cameras" -> if (d != null) { d.back(now); if (d.screen(now).spotlight != null) switchView(CameraView.SHOW_ALL) }
            "next" -> d?.next(now)
            "previous" -> d?.previous(now)
            else -> return false
        }
        tick()
        showChrome()
        return true
    }

    /** To the grid from a camera that was chosen, or else out. */
    override fun goBack() {
        val d = director
        if (d != null && d.back(System.currentTimeMillis())) tick() else finish()
    }

    override fun close() = finish()

    /** Behind the sheet: the camera is quiet while she listens and speaks, and the picture goes on. */
    override fun onPause() {
        live?.sound = false
        super.onPause()
    }

    override fun onResume() {
        super.onResume()
        live?.sound = sound
    }

    override fun onStart() {
        super.onStart()
        problem = null
        showChrome()
        Shows.here(this, this, Up("cameras"))
        running = lifecycleScope.launch { runCameras() }
    }

    /** Everything stops when camera mode isn't on screen: cameras only run while it's open. */
    override fun onStop() {
        Shows.here(this, this, null)
        running?.cancel()
        running = null
        live?.destroy()
        live = null
        socket?.close()
        socket = null
        director?.let { Cameras.setSelected(this, it.selected) }
        director = null
        screen = null
        cameras = emptyList()
        reconnecting = null
        liveState = CameraLive.State.CONNECTING
        stills.clear()
        activeSensors.clear()
        super.onStop()
    }

    /**
     * Connects, finds the included cameras, watches their motion and keeps the screen up to date. When the
     * connection to Home Assistant ends (it restarted, the Wi-Fi dropped), it connects again by itself,
     * waiting a little longer each time ([RECONNECT_MS]) or until the network comes back, and keeps the view,
     * the selection and the last pictures on screen meanwhile. A refused token, camera mode turned off or no
     * cameras included stop it: those need Settings, not another try.
     */
    private suspend fun runCameras() {
        if (!Prefs.cameraMode(this)) {
            problem = "Cameras are off on ${Tv.thisDevice(this)}. Turn on Show the house's cameras in Settings."
            return
        }
        if (!Cameras.available(this)) {
            problem = "Camera mode needs Home Assistant. Connect it in Settings → Home Assistant."
            return
        }
        var tries = 0
        while (true) {
            val why = try {
                connectAndRun { tries = 0 }
            } catch (e: CancellationException) {
                throw e
            } catch (e: HaAuthException) {
                problem = e.explained("Home Assistant didn't accept Lena's token. Connect it again in Settings → Home Assistant.")
                return
            } catch (e: NoCameras) {
                problem = e.message
                return
            } catch (e: Exception) {
                Logs.w(TAG, "Camera mode couldn't connect", e)
                "Couldn't reach Home Assistant's cameras (${e.message ?: e.javaClass.simpleName})."
            }
            closeConnection()
            val wait = RECONNECT_MS[minOf(tries, RECONNECT_MS.lastIndex)]
            tries++
            // With cameras on screen already, they stay, with a line saying what's happening; before then,
            // the reason fills the screen.
            val waiting = "$why Trying again in ${wait / 1000} seconds…"
            if (director == null) problem = waiting else reconnecting = waiting
            val seen = Connections.networkReturns.value
            withTimeoutOrNull(wait) { Connections.networkReturns.first { it != seen } }
            reconnecting = if (director == null) null else "Connecting to Home Assistant again…"
            if (director == null) problem = null
        }
    }

    /** Camera mode has nothing to show until something changes in Settings. */
    private class NoCameras(message: String) : Exception(message)

    /**
     * One connection to Home Assistant, from opening it to its end: returns why it ended. [onConnected] is
     * called once the cameras are found, so a working connection starts the waits from the shortest again.
     * The director (the view, the selection, a camera in the spotlight) is made the first time and kept
     * across connections while the same cameras are included.
     */
    private suspend fun connectAndRun(onConnected: () -> Unit): String {
        // If camera mode closes while it connects, the connection made meanwhile is closed, not left open.
        var opened: HaSocket? = null
        val sock = try {
            withContext(Dispatchers.IO) { HaSocket.open(this@CameraActivity).also { opened = it } }
        } catch (e: CancellationException) {
            opened?.close()
            throw e
        }
        socket = sock
        val ended = CompletableDeferred<Unit>()
        sock.onClosed = { ended.complete(Unit) }
        if (sock.closed) ended.complete(Unit)
        val found = Cameras.find(sock)
        val list = Cameras.included(this).mapNotNull { id -> found.firstOrNull { it.id == id } }
        if (list.isEmpty()) throw NoCameras("No cameras are chosen yet. Choose them in Home Assistant: Settings → Devices & services → Lena → Configure → Displays.")
        val kept = director?.takeIf { it.included == list.map { camera -> camera.id } }
        val d = kept ?: CameraDirector(list.map { it.id }, Cameras.selected(this), Prefs.cameraView(this),
            Defaults.CAMERA_ROTATE_SECONDS * 1000L, Defaults.CAMERA_HOLD_SECONDS * 1000L)
        cameras = list
        director = d
        selected = d.selected
        view = d.view
        takeAsked(d)
        Logs.i(TAG, "Camera mode: ${list.size} camera(s), ${d.view.label}" + if (kept != null) " (connected again)" else "")
        onConnected()
        reconnecting = null

        // Motion starts again from Home Assistant's first report on the new connection.
        activeSensors.clear()
        watchMotion(sock, list)
        val base = Prefs.haServer(this) ?: throw NoCameras("Camera mode needs Home Assistant. Connect it in Settings → Home Assistant.")
        val ha = HomeAssistant.from(this) ?: throw NoCameras("Camera mode needs Home Assistant. Connect it in Settings → Home Assistant.")
        live = newPlayer(sock, ha, base)
        coroutineScope {
            val loops = launch {
                launch {
                    while (true) {
                        tick()
                        delay(TICK_MS)
                    }
                }
                launch { refreshStills() }
            }
            ended.await()
            loops.cancel()
        }
        return "The connection to Home Assistant ended."
    }

    /**
     * The live picture's player on [sock]. If Android ends its web view's page (it crashed, or memory ran
     * short), a new player takes its place and the camera in the spotlight plays again. Pictures from Home
     * Assistant's picture stream ([CameraLive.State.PICTURES]) take the place of the spotlight camera's still
     * picture, as each arrives.
     */
    private fun newPlayer(sock: HaSocket, ha: HomeAssistant, base: String): CameraLive =
        CameraLive(this, sock, ha, base, lifecycleScope, onState = { liveState = it },
            onPicture = { entity, picture ->
                cameras.firstOrNull { it.live == entity }?.let { stills[it.id] = picture.asImageBitmap() }
            },
            onGone = {
                live?.destroy()
                live = if (sock.closed) null else newPlayer(sock, ha, base)
                liveState = CameraLive.State.CONNECTING
                tick()
            }).also { it.sound = sound && lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED) }

    /** Closes the player and the connection, keeping what's on screen for when it's back. */
    private fun closeConnection() {
        live?.destroy()
        live = null
        socket?.close()
        socket = null
        liveState = CameraLive.State.CONNECTING
    }

    /**
     * Subscribes to the motion sensors and events of the included cameras (only those), and tells the
     * director when each camera starts and stops moving. Home Assistant sends their states first (a sensor
     * already on counts as moving), then each change.
     */
    private suspend fun watchMotion(sock: HaSocket, list: List<FoundCamera>) {
        val cameraOf = HashMap<String, String>()
        list.forEach { camera ->
            CameraFinder.triggers(camera, Defaults.CAMERA_MOTION).forEach { cameraOf[it] = camera.id }
        }
        if (cameraOf.isEmpty()) return
        sock.subscribe(JSONObject().put("type", "subscribe_entities").put("entity_ids", JSONArray(cameraOf.keys.toList()))) { event ->
            val changes = mutableListOf<Triple<String, String, Boolean>>() // entity, state, whether it's the first report
            event.optJSONObject("a")?.let { added ->
                added.keys().forEach { entity -> changes += Triple(entity, added.optJSONObject(entity)?.optString("s").orEmpty(), true) }
            }
            event.optJSONObject("c")?.let { changed ->
                changed.keys().forEach { entity ->
                    // Only a new state counts; a change of attributes alone has no "s".
                    val plus = changed.optJSONObject(entity)?.optJSONObject("+")
                    if (plus != null && plus.has("s")) changes += Triple(entity, plus.optString("s"), false)
                }
            }
            if (changes.isEmpty()) return@subscribe
            runOnUiThread {
                val d = director ?: return@runOnUiThread
                val now = System.currentTimeMillis()
                for ((entity, state, first) in changes) {
                    val camera = cameraOf[entity] ?: continue
                    if (entity.startsWith("event.")) {
                        // An event entity's state is when it last fired: only a new one is a moment of motion.
                        if (!first && CameraFinder.isMotion(entity, state)) d.pulse(camera, now)
                        continue
                    }
                    val on = activeSensors.getOrPut(camera) { mutableSetOf() }
                    if (CameraFinder.isMotion(entity, state)) on += entity else on -= entity
                    d.motion(camera, on.isNotEmpty(), now)
                }
                tick()
            }
        }
    }

    /** What's on screen now, and the live picture to match. */
    private fun tick() {
        val d = director ?: return
        val now = d.screen(System.currentTimeMillis())
        if (now != screen) {
            screen = now
            Shows.here(this, this, now.spotlight?.let { Up("camera", it) } ?: Up("cameras"))
        }
        val camera = now.spotlight?.let { id -> cameras.firstOrNull { it.id == id } }
        live?.show(camera?.live)
    }

    /**
     * Still pictures, every [STILL_MS] (twice that with more than [MANY]): the grid's, from each camera's
     * lightest stream; behind the spotlight, its own camera's best stream, until the live picture moves.
     *
     * Each camera is fetched on its own: a picture goes on screen as soon as it arrives, and a camera slow
     * to answer is skipped while its last request is still out, instead of holding up every other picture.
     * Home Assistant scales each picture to the size it's shown at ([stillWidth]), so a 4K camera doesn't
     * send (and the TV doesn't decode) a full-size picture for a small tile.
     */
    private suspend fun refreshStills() {
        val ha = HomeAssistant.from(this) ?: return
        // By stream entity, not by camera: opening the spotlight fetches its best stream's picture at once,
        // even if the grid fetched the camera's light stream a moment ago.
        val fetching = HashMap<String, Job>()
        val startedAt = HashMap<String, Long>()
        coroutineScope {
            while (true) {
                val now = screen
                val wanted: List<Pair<String, String>> = when {
                    now == null -> emptyList()
                    now.spotlight != null -> {
                        val camera = cameras.firstOrNull { it.id == now.spotlight }
                        // Not while it's live: in the web view, or picture by picture from the picture stream.
                        val moving = liveState == CameraLive.State.PLAYING || liveState == CameraLive.State.PICTURES
                        if (camera == null || moving) emptyList() else listOf(camera.id to camera.live)
                    }
                    else -> now.grid.mapNotNull { id -> cameras.firstOrNull { it.id == id }?.let { it.id to it.still } }
                }
                val every = if (wanted.size > MANY) STILL_MS * 2 else STILL_MS
                val width = stillWidth(now)
                val clock = SystemClock.elapsedRealtime()
                for ((id, entity) in wanted) {
                    if (fetching[entity]?.isActive == true) continue
                    val last = startedAt[entity]
                    if (last != null && clock - last < every) continue
                    startedAt[entity] = clock
                    fetching[entity] = launch {
                        val picture = withContext(Dispatchers.IO) {
                            runCatching {
                                val bytes = ha.bytes("/api/camera_proxy/$entity?width=$width")
                                BitmapFactory.decodeByteArray(bytes, 0, bytes.size)?.asImageBitmap()
                            }.getOrNull()
                        }
                        if (picture != null) stills[id] = picture
                    }
                }
                delay(STILL_LOOK_MS)
            }
        }
    }

    /**
     * The width, in pixels, a still picture is shown at on this screen: the whole screen's behind the
     * spotlight; in the grid, its widest tile's (the last row's tiles are the widest, [CameraGrid]).
     */
    private fun stillWidth(now: CameraDirector.Screen?): Int {
        val metrics = resources.displayMetrics
        val full = metrics.widthPixels
        if (now == null || now.spotlight != null) return full
        val rows = CameraGrid.rows(now.grid.size, metrics.widthPixels.toFloat(), metrics.heightPixels.toFloat())
        val fewest = rows.minOrNull() ?: return full
        return full / fewest
    }

    /**
     * On a TV: Menu chooses the view; left and right change camera in the spotlight. OK is the sound there, and held it
     * talks to her, as on the dashboards; in the grid it belongs to the pictures, which are selected by holding it.
     */
    @android.annotation.SuppressLint("RestrictedApi") // Android's own Activity method; lint reads androidx.core's copy of it as private
    override fun dispatchKeyEvent(event: KeyEvent): Boolean {
        // Any key brings the bar back for a moment, as a touch does.
        if (event.action == KeyEvent.ACTION_DOWN) {
            showChrome()
            WallDisplay.touched()
        }
        val inGrid = screen?.spotlight == null && event.keyCode in Remote.OK_KEYS
        if (!tv || choosingView || inGrid) return pressed(event)
        return remote.dispatch(event, ::pressed)
    }

    /** A key that isn't for talking to her. */
    @android.annotation.SuppressLint("RestrictedApi") // Android's own Activity method; lint reads androidx.core's copy of it as private
    private fun pressed(event: KeyEvent): Boolean {
        val d = director
        if (d != null && event.action == KeyEvent.ACTION_DOWN && !choosingView) {
            val spotlight = screen?.spotlight != null
            when (event.keyCode) {
                KeyEvent.KEYCODE_MENU -> { choosingView = true; return true }
                KeyEvent.KEYCODE_DPAD_RIGHT -> if (spotlight) { d.next(System.currentTimeMillis()); tick(); return true }
                // Nothing on the spotlight to press OK on, so it's the sound.
                KeyEvent.KEYCODE_DPAD_CENTER, KeyEvent.KEYCODE_ENTER, KeyEvent.KEYCODE_NUMPAD_ENTER ->
                    if (tv && spotlight && event.repeatCount == 0) { switchSound(); return true }
                KeyEvent.KEYCODE_DPAD_LEFT -> if (spotlight) { d.previous(System.currentTimeMillis()); tick(); return true }
            }
        }
        return super.dispatchKeyEvent(event)
    }

    private fun switchView(to: CameraView) {
        val d = director ?: return
        d.switchTo(to, System.currentTimeMillis())
        view = to
        Prefs.setCameraView(this, to)
        tick()
    }

    /** Turns the sound of the camera in the spotlight on or off, until camera mode closes. */
    private fun switchSound() {
        sound = !sound
        live?.sound = sound
        showChrome()
    }

    /** Any touch is someone using this display. */
    override fun dispatchTouchEvent(ev: MotionEvent): Boolean {
        if (ev.actionMasked == MotionEvent.ACTION_DOWN) WallDisplay.touched()
        return super.dispatchTouchEvent(ev)
    }

    /**
     * Camera mode, as UniFi Protect's live view: the pictures fill the whole screen, edge to edge, with the
     * live picture's web view always underneath (so it's made once). The bar with the views and the time
     * floats over them only after a touch or a key, and fades away again ([showChrome]).
     */
    @Composable
    private fun Screen() {
        BackHandler { goBack() }
        var clock by remember { mutableLongStateOf(System.currentTimeMillis()) }
        LaunchedEffect(Unit) {
            while (true) {
                clock = System.currentTimeMillis()
                delay(1_000 - clock % 1_000)
            }
        }
        Box(
            Modifier.fillMaxSize().background(CameraLook.screen)
                // Any touch brings the bar back, without taking the touch from the picture under it.
                .pointerInput(Unit) {
                    awaitPointerEventScope {
                        while (true) {
                            val event = awaitPointerEvent(PointerEventPass.Initial)
                            if (event.type == PointerEventType.Press) showChrome()
                        }
                    }
                },
        ) {
            val now = screen
            val message = problem
            when {
                message != null -> Problem(message)
                now == null -> Text("Looking for cameras…", style = CameraLook.labelStyle(16.sp, CameraLook.textDim),
                    modifier = Modifier.align(Alignment.Center))
                else -> {
                    live?.let { player ->
                        key(player) { AndroidView(factory = { player.view }, modifier = Modifier.fillMaxSize()) }
                    }
                    val chrome = clock < chromeUntil
                    if (now.spotlight != null) Spotlight(now.spotlight, now.moving, chrome) else Grid(now)
                    AnimatedVisibility(chrome, enter = fadeIn(), exit = fadeOut(), modifier = Modifier.align(Alignment.TopStart)) {
                        Bar(now, clock)
                    }
                }
            }
            reconnecting?.let { line ->
                if (message == null && now != null) CameraLook.Pill(
                    line, dot = CameraLook.motion, blink = true, size = 14.sp,
                    modifier = Modifier.align(Alignment.BottomCenter).padding(bottom = edge() + 8.dp),
                )
            }
        }
        if (choosingView) ViewPicker()
    }

    /** How far labels keep from the screen's edge: a TV's edge can be a little cropped, a phone's rounded. */
    private fun edge() = if (tv) 24.dp else 12.dp

    /** Shows the bar over the pictures for a few seconds: after a touch, a key, or on opening. */
    private fun showChrome() {
        chromeUntil = System.currentTimeMillis() + CHROME_MS
    }

    /**
     * The bar that floats over the top of the pictures for a moment: Cameras, the view and how many, the
     * time; on a touch screen also back and the five views, on a TV what the remote's keys do.
     */
    @Composable
    private fun Bar(now: CameraDirector.Screen, clock: Long) {
        Column(
            Modifier.fillMaxWidth()
                .background(Brush.verticalGradient(listOf(Color(0xCC000000), Color.Transparent)))
                .safeDrawingPadding()
                .padding(horizontal = edge(), vertical = if (tv) 16.dp else 4.dp)
                .padding(bottom = 24.dp),
        ) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                if (!tv) IconButton(onClick = { finish() }) {
                    Icon(Icons.AutoMirrored.Rounded.ArrowBack, "Close camera mode", tint = CameraLook.text)
                }
                Text("Cameras", style = CameraLook.labelStyle(if (tv) 20.sp else 18.sp, bold = true))
                Spacer(Modifier.width(12.dp))
                Text(
                    "${view.label} · ${now.grid.size} ${if (now.grid.size == 1) "camera" else "cameras"}",
                    style = CameraLook.labelStyle(14.sp, CameraLook.textDim), maxLines = 1, overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f),
                )
                if (tv) {
                    Text(if (now.spotlight != null) "Hold OK: talk to Lena · OK: sound · Left, right: next camera · Menu: views" else "Menu: views, talk to Lena · OK: full screen · Hold OK: select", style = CameraLook.labelStyle(13.sp, CameraLook.textDim))
                    Spacer(Modifier.width(24.dp))
                }
                Text(CameraLook.date(clock) + "  " + CameraLook.time(this@CameraActivity, clock),
                    style = CameraLook.labelStyle(if (tv) 18.sp else 14.sp, bold = true))
                if (!tv) IconButton(onClick = { herName.talk() }) { Icon(Icons.Rounded.Mic, "Talk to Lena", tint = CameraLook.text) }
            }
            if (!tv) Row(
                Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(top = 4.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                CameraView.entries.forEach { option -> ViewTab(option) }
            }
        }
    }

    /** One of the views along the top on a touch screen: blue when it's on. */
    @Composable
    private fun ViewTab(option: CameraView) {
        val on = view == option
        Text(
            option.label,
            style = CameraLook.labelStyle(13.sp, bold = on),
            modifier = Modifier
                .clip(RoundedCornerShape(16.dp))
                .background(if (on) CameraLook.focus else CameraLook.plate)
                .clickable { switchView(option); showChrome() }
                .padding(horizontal = 12.dp, vertical = 6.dp),
        )
    }

    /** Why camera mode can't show anything, and where to fix it. */
    @Composable
    private fun Problem(message: String) {
        Column(Modifier.fillMaxSize().padding(48.dp), verticalArrangement = Arrangement.spacedBy(16.dp, Alignment.CenterVertically),
            horizontalAlignment = Alignment.CenterHorizontally) {
            Icon(Icons.Rounded.VideocamOff, null, tint = CameraLook.textDim, modifier = Modifier.size(48.dp))
            Text("Cameras", style = MaterialTheme.typography.headlineSmall, color = CameraLook.text)
            Text(message, style = MaterialTheme.typography.bodyLarge, color = CameraLook.textDim, textAlign = TextAlign.Center)
            val focus = remember { FocusRequester() }
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                FilledTonalButton(modifier = Modifier.focusRequester(focus), onClick = {
                    startActivity(Intent(this@CameraActivity, SettingsActivity::class.java).setAction(SettingsActivity.ACTION_CAMERAS))
                }) { Text("Settings") }
                OutlinedButton(onClick = { finish() }) { Text("Back") }
            }
            LaunchedEffect(Unit) { runCatching { focus.requestFocus() } }
        }
    }

    /**
     * The grid of still pictures, filling the whole screen: as many across as fit a picture's shape best,
     * the last row's pictures wider so no cell is empty ([CameraGrid]), with hairline gaps.
     */
    @Composable
    private fun Grid(now: CameraDirector.Screen) {
        val first = remember { FocusRequester() }
        BoxWithConstraints(Modifier.fillMaxSize().background(CameraLook.screen)) {
            val counts = CameraGrid.rows(now.grid.size, maxWidth.value, maxHeight.value)
            val rows = buildList {
                var at = 0
                counts.forEach { n ->
                    add(now.grid.subList(at, at + n))
                    at += n
                }
            }
            Column(Modifier.fillMaxSize(), verticalArrangement = Arrangement.spacedBy(CameraLook.gap)) {
                rows.forEach { row ->
                    Row(Modifier.fillMaxWidth().weight(1f), horizontalArrangement = Arrangement.spacedBy(CameraLook.gap)) {
                        row.forEach { id ->
                            key(id) {
                                val camera = cameras.firstOrNull { it.id == id }
                                val place = Modifier.weight(1f).fillMaxHeight()
                                if (camera == null) Box(place.background(CameraLook.emptyPicture))
                                else Tile(camera, id in now.moving, id in selected,
                                    if (id == now.grid.first()) place.focusRequester(first) else place)
                            }
                        }
                    }
                }
            }
        }
        LaunchedEffect(now.grid.firstOrNull()) {
            repeat(10) {
                if (runCatching { first.requestFocus() }.isSuccess) return@LaunchedEffect
                delay(100)
            }
        }
    }

    /**
     * One camera's picture in the grid, filling its cell (cropped at the edges if it must), with its name in
     * the corner, Motion and an orange edge while it sees motion, a tick when it's selected, and a blue edge
     * when the remote is on it. OK or a tap: full screen; OK held or a long press: select it.
     */
    @Composable
    private fun Tile(camera: FoundCamera, moving: Boolean, isSelected: Boolean, modifier: Modifier) {
        val interaction = remember { MutableInteractionSource() }
        val focused by interaction.collectIsFocusedAsState()
        var held by remember { mutableStateOf(false) }
        Box(
            modifier
                .background(CameraLook.emptyPicture)
                // OK held: select, as a long press does (the remote's OK only ever clicks on its own).
                .onPreviewKeyEvent { e ->
                    val ok = e.key.nativeKeyCode in setOf(KeyEvent.KEYCODE_DPAD_CENTER, KeyEvent.KEYCODE_ENTER, KeyEvent.KEYCODE_NUMPAD_ENTER)
                    if (!ok) return@onPreviewKeyEvent false
                    when {
                        e.type == KeyEventType.KeyDown && e.nativeKeyEvent.repeatCount > 0 -> {
                            if (!held) {
                                held = true
                                toggleSelected(camera.id)
                            }
                            true
                        }
                        e.type == KeyEventType.KeyUp && held -> {
                            held = false
                            true
                        }
                        else -> false
                    }
                }
                .combinedClickable(
                    interactionSource = interaction,
                    indication = null,
                    onClick = { director?.choose(camera.id); tick() },
                    onLongClick = { toggleSelected(camera.id) },
                ),
        ) {
            val picture = stills[camera.id]
            if (picture != null) {
                Image(picture, camera.name, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
            } else {
                Text("Connecting…", style = CameraLook.labelStyle(13.sp, CameraLook.textDim), modifier = Modifier.align(Alignment.Center))
            }
            val small = if (cameras.size > MANY) 11.sp else 13.sp
            Row(Modifier.align(Alignment.BottomStart).padding(8.dp), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                CameraLook.Pill(camera.name, size = small)
                if (moving) CameraLook.Pill("Motion", dot = CameraLook.motion, size = small)
            }
            if (isSelected) Icon(Icons.Rounded.CheckCircle, "Selected", tint = CameraLook.focus,
                modifier = Modifier.align(Alignment.TopEnd).padding(8.dp).size(24.dp).background(Color.White, CircleShape))
            when {
                focused -> Box(Modifier.fillMaxSize().border(3.dp, CameraLook.focus))
                moving -> Box(Modifier.fillMaxSize().border(2.dp, CameraLook.motion))
            }
        }
    }

    private fun toggleSelected(camera: String) {
        val d = director ?: return
        d.toggleSelected(camera)
        selected = d.selected
        Cameras.setSelected(this, d.selected)
        tick()
    }

    /**
     * One camera live, the whole screen: its still picture shows until the live picture moves (and stays,
     * if live pictures don't work here). In the corner, its name and Live (or what it's waiting for) and
     * Motion; on a touch screen, while the bar shows, arrows to the camera before and after.
     */
    @Composable
    private fun Spotlight(id: String, moving: Set<String>, chrome: Boolean) {
        val camera = cameras.firstOrNull { it.id == id } ?: return
        Box(Modifier.fillMaxSize()) {
            if (liveState != CameraLive.State.PLAYING) {
                Box(Modifier.fillMaxSize().background(CameraLook.screen))
                stills[id]?.let { Image(it, camera.name, contentScale = ContentScale.Fit, modifier = Modifier.fillMaxSize()) }
            }
            Row(
                Modifier.align(Alignment.BottomStart).safeDrawingPadding().padding(edge()),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                CameraLook.Pill(camera.name, size = 15.sp)
                when (liveState) {
                    CameraLive.State.PLAYING -> CameraLook.Pill("Live", dot = CameraLook.live, blink = true, size = 15.sp)
                    CameraLive.State.PICTURES -> CameraLook.Pill("Live, picture by picture", dot = CameraLook.live, blink = true, size = 15.sp)
                    CameraLive.State.CONNECTING -> CameraLook.Pill("Connecting…", dot = CameraLook.motion, size = 15.sp)
                    CameraLive.State.STILL -> CameraLook.Pill("Still pictures: no live picture from Home Assistant", size = 15.sp)
                }
                if (id in moving) CameraLook.Pill("Motion", dot = CameraLook.motion, size = 15.sp)
                if (tv && sound) CameraLook.Pill("Sound on", size = 15.sp)
            }
            if (!tv && chrome) IconButton(
                onClick = ::switchSound,
                modifier = Modifier.align(Alignment.BottomEnd).safeDrawingPadding().padding(edge()).background(CameraLook.plate, CircleShape),
            ) {
                if (sound) Icon(Icons.AutoMirrored.Rounded.VolumeUp, "Mute", tint = CameraLook.text)
                else Icon(Icons.AutoMirrored.Rounded.VolumeOff, "Turn the sound on", tint = CameraLook.text)
            }
            if (!tv && chrome && cameras.size > 1) {
                IconButton(onClick = { director?.previous(System.currentTimeMillis()); tick() }, modifier = Modifier.align(Alignment.CenterStart)) {
                    Icon(Icons.Rounded.ChevronLeft, "Camera before", tint = CameraLook.text, modifier = Modifier.size(40.dp))
                }
                IconButton(onClick = { director?.next(System.currentTimeMillis()); tick() }, modifier = Modifier.align(Alignment.CenterEnd)) {
                    Icon(Icons.Rounded.ChevronRight, "Next camera", tint = CameraLook.text, modifier = Modifier.size(40.dp))
                }
            }
        }
    }

    /** Menu on the remote: the five views to choose from, and talking to her, as holding OK selects a picture in the grid. */
    @Composable
    private fun ViewPicker() {
        AlertDialog(
            onDismissRequest = { choosingView = false },
            title = { Text("Show") },
            text = {
                Column {
                    CameraView.entries.forEach { option ->
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp))
                                .clickable { switchView(option); choosingView = false }.padding(vertical = 4.dp),
                        ) {
                            RadioButton(selected = view == option, onClick = null, modifier = Modifier.padding(horizontal = 8.dp))
                            Column(Modifier.padding(vertical = 6.dp)) {
                                Text(option.label, style = MaterialTheme.typography.bodyLarge)
                                Text(option.detail, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                            }
                        }
                    }
                }
            },
            confirmButton = { TextButton(onClick = { choosingView = false; herName.talk() }) { Text("Talk to Lena") } },
            dismissButton = { TextButton(onClick = { choosingView = false }) { Text("Close") } },
        )
    }
}
