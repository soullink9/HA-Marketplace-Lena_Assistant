@file:OptIn(ExperimentalMaterial3Api::class)

package io.github.soullink9.lena

import android.content.Context
import androidx.compose.material.icons.automirrored.outlined.List
import androidx.compose.material.icons.outlined.Air
import androidx.compose.material.icons.outlined.Call
import androidx.compose.material.icons.outlined.Tune
import androidx.compose.material.icons.outlined.QrCode2
import androidx.compose.material.icons.outlined.Videocam
import android.Manifest
import android.app.TimePickerDialog
import android.content.ActivityNotFoundException
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Bundle
import android.provider.Settings as AndroidSettings
import android.text.format.DateFormat
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.slideOutHorizontally
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.LocalIndication
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.PressInteraction
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.wrapContentWidth
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material.icons.automirrored.outlined.OpenInNew
import androidx.compose.material.icons.automirrored.outlined.VolumeUp
import androidx.compose.material.icons.outlined.AspectRatio
import androidx.compose.material.icons.outlined.Alarm
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material.icons.outlined.Code
import androidx.compose.material.icons.outlined.Description
import androidx.compose.material.icons.outlined.PrivacyTip
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.collectAsState
import kotlin.math.roundToInt
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.collectLatest
import androidx.compose.material.icons.outlined.Place
import androidx.compose.material.icons.outlined.Speaker
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material.icons.outlined.Delete
import androidx.compose.material.icons.outlined.Home
import androidx.compose.material.icons.outlined.Lock
import androidx.compose.material.icons.outlined.Face
import androidx.compose.material.icons.outlined.Group
import androidx.compose.material.icons.outlined.Hearing
import androidx.compose.material.icons.outlined.NotificationImportant
import androidx.compose.material.icons.outlined.Notifications
import androidx.compose.material.icons.outlined.Tv
import androidx.compose.material.icons.outlined.SettingsBackupRestore
import androidx.compose.material.icons.outlined.Assistant
import androidx.compose.material.icons.outlined.Palette
import androidx.compose.material.icons.outlined.PhotoAlbum
import androidx.compose.material.icons.outlined.PhotoCamera
import androidx.compose.material.icons.outlined.Pause
import androidx.compose.material.icons.outlined.PlayArrow
import androidx.compose.material.icons.outlined.Slideshow
import androidx.compose.material.icons.outlined.RecordVoiceOver
import androidx.compose.material.icons.outlined.TouchApp
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CenterAlignedTopAppBar
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.material.icons.outlined.Timer
import kotlinx.coroutines.withContext
import kotlinx.coroutines.Dispatchers
import android.widget.Toast
import androidx.compose.runtime.produceState
import androidx.compose.material.icons.outlined.SystemUpdate
import androidx.compose.material.icons.outlined.Shield
import androidx.compose.material.icons.outlined.Refresh
import androidx.compose.material.icons.outlined.InstallMobile
import androidx.compose.material.icons.outlined.Download
import androidx.compose.material.icons.outlined.CheckCircle
import androidx.compose.material.icons.outlined.Bluetooth
import androidx.compose.material.icons.outlined.BugReport
import androidx.compose.material.icons.outlined.DirectionsCar
import androidx.compose.material.icons.outlined.AdminPanelSettings
import androidx.compose.material.icons.outlined.Replay
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.launch

/**
 * Lena's settings: a short list of categories, each opening its own page. Changes save as you
 * make them; addresses are saved once they're valid https:// addresses.
 */
class SettingsActivity : ComponentActivity(), ShowScreen {

    // Dark on a TV (Tv.darkOnTv).
    override fun attachBaseContext(newBase: Context) {
        super.attachBaseContext(newBase)
        Tv.darkOnTv(this, newBase)
    }

    companion object {
        private const val HOLD_MS = 5_000L

        /** Opens Settings straight on Alarms and timers (from Android's alarm icon and the clock). */
        const val ACTION_ALARMS = "io.github.soullink9.lena.ALARMS"

        /** Opens Settings where cameras are turned on, or where it says which are shown (from camera mode, with nothing to show). */
        const val ACTION_CAMERAS = "io.github.soullink9.lena.CAMERAS"

        /** The two choices of Where she speaks that aren't a speaker. */
        private const val HERE = ""
        private const val NOWHERE = "nowhere"
    }

    /**
     * The pages of Settings. One activity shows them all, so changes save as you go and the update download
     * carries on while you look at other pages.
     */
    private enum class Page(val title: String, val section: Area?) {
        MAIN("Settings", null),
        HOME_ASSISTANT("Home Assistant", Area.CONNECTIONS),
        ALARMS("Alarms and timers", Area.HERE),
        SHARED("Set in Home Assistant", Area.HOME),
        CAR("Your car", Area.PHONE), NOTIFICATIONS("Notifications", Area.PHONE),
        LICENSES("Licenses", Area.ABOUT), DEVELOPMENT("Development", Area.ABOUT), UPDATES("Updates", Area.ABOUT),

        FIGURE("Lena in 3D", Area.ABOUT);

        /**
         * Where back goes: Updates to Development (the hidden page behind Software version), everything else to the main
         * list.
         */
        val parent: Page?
            get() = when (this) {
                MAIN -> null
                UPDATES -> DEVELOPMENT
                else -> MAIN
            }

        val depth: Int get() = parent?.let { it.depth + 1 } ?: 0
    }

    /** The sections of the main list, in order. */
    private enum class Area { CONNECTIONS, HERE, HOME, PHONE, ANDROID, ABOUT }

    private fun title(area: Area) = when (area) {
        Area.CONNECTIONS -> "Connections"
        Area.HERE -> "On ${Tv.thisDevice(this)}"
        Area.HOME -> "The same everywhere"
        // On a wall display it's only what was set there before.
        Area.PHONE -> if (wall) "Still in use here" else Tv.thisDevice(this).replace("this", "Your")
        Area.ANDROID -> "In Android's settings"
        Area.ABOUT -> "About"
    }

    /** A wall display or a TV: what's for a phone in your pocket isn't shown there, unless it's still in use ([kept]). */
    private val wall by lazy { DashboardActivity.isWallDisplay(this) }

    /**
     * What this wall display had set before its Settings lost it (up to v2026.12.23.5), so it can still be switched off
     * here. As they were on arrival: nothing disappears while you're looking at it.
     */
    private class Kept(s: Settings) {
        val lockScreen = s.lockScreen
        val alerts = s.alerts
    }
    private val kept by lazy { Kept(original) }

    private lateinit var original: Settings

    /** Every touch or key: someone's using the wall display, so its screensaver waits (see [WallDisplay]). */
    override fun onUserInteraction() {
        super.onUserInteraction()
        WallDisplay.touched()
    }

    /** Keeps the settings as they were on arrival. */
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (Watch.isWatch(this)) { // from Android's alarm icon, say: a watch has its few settings on her own screen
            startActivity(WatchActivity.intent(this))
            finish()
            return
        }
        WallDisplay.watch(this)
        HerName(this)
        original = Prefs.load(this)
        enableEdgeToEdge()
        setContent { LenaTheme { Screen() } }
    }

    /** On screen: what she's asked to close, or to go back from ([Shows]). */
    override fun onStart() {
        super.onStart()
        Shows.here(this, this, Up(if (intent.action == ACTION_ALARMS) "timers" else "settings"))
    }

    override fun onStop() {
        Shows.here(this, this, null)
        super.onStop()
    }

    override fun take(next: Show) = false

    override fun goBack() = onBackPressedDispatcher.onBackPressed()

    override fun close() = finish()

    /** The alert check follows from the settings, once you leave. */
    override fun onPause() {
        super.onPause()
        Alerts.sync(this)
    }

    /** Leaving settings. */
    private fun leave() {
        finish()
    }

    /**
     * The current page with a top bar; moving deeper slides in from the right, going back from the left.
     * set() saves every change straight away.
     */
    @Composable
    private fun Screen() {
        var s by remember { mutableStateOf(original) }
        var page by remember {
            mutableStateOf(when (intent.action) {
                ACTION_ALARMS -> Page.ALARMS
                ACTION_CAMERAS -> if (original.cameraMode) Page.SHARED else Page.MAIN
                else -> Page.MAIN
            })
        }
        var query by remember { mutableStateOf("") } // Search settings; kept while you look at a result

        /** Saves a change straight away. Addresses only once they're valid; the page shows why not. */
        fun set(n: Settings) {
            s = n
            val saved = Prefs.load(this@SettingsActivity)
            Prefs.save(
                this@SettingsActivity,
                n.copy(
                    haServer = if (n.haServer.isBlank()) "" else Prefs.normalize(n.haServer) ?: saved.haServer,
                ),
            )
        }

        /** Back: up to the page this one belongs to, or out of Settings from the main list. */
        fun back() {
            page.parent?.let { page = it } ?: leave()
        }
        BackHandler { back() }
        // What's the same on every display, as it is now: Home Assistant's answer redraws what shows it ([SharedSettings]).
        LaunchedEffect(Unit) { DisplaySync.now(this@SettingsActivity) }

        unopened.value?.let { address ->
            AlertDialog(
                onDismissRequest = { unopened.value = null },
                title = { Text("No browser here") },
                text = { Text("Open it on another device:\n$address") },
                confirmButton = { TextButton(onClick = { unopened.value = null }) { Text("OK") } },
            )
        }

        Scaffold(
            containerColor = MaterialTheme.colorScheme.surface,
            topBar = {
                CenterAlignedTopAppBar(
                    title = { Text(page.title, style = MaterialTheme.typography.titleLarge) },
                    navigationIcon = { IconButton(onClick = { back() }) { Icon(Icons.AutoMirrored.Rounded.ArrowBack, "Back") } },
                    colors = TopAppBarDefaults.topAppBarColors(containerColor = MaterialTheme.colorScheme.surface),
                )
            },
        ) { padding ->
            AnimatedContent(
                targetState = page,
                transitionSpec = {
                    val forward = targetState.depth > initialState.depth
                    (slideInHorizontally { w -> if (forward) w / 4 else -w / 4 } + fadeIn()) togetherWith
                        (slideOutHorizontally { w -> if (forward) -w / 4 else w / 4 } + fadeOut())
                },
                modifier = Modifier.padding(padding).fillMaxSize(),
                label = "page",
            ) { shown ->
                // The whole screen scrolls, side margins included; the page inside is centred and no wider than
                // PAGE_MAX_WIDTH, so it stays readable on an unfolded screen.
                Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
                    Column(
                        Modifier.fillMaxWidth().wrapContentWidth().widthIn(max = PAGE_MAX_WIDTH).fillMaxWidth()
                            .padding(horizontal = 16.dp).padding(top = 8.dp, bottom = 24.dp).navigationBarsPadding(),
                        verticalArrangement = Arrangement.spacedBy(16.dp),
                    ) {
                        when (shown) {
                            Page.MAIN -> Main(s, ::set, query, { query = it }) { page = it }
                            Page.HOME_ASSISTANT -> HomeAssistantPage(s, ::set)
                            Page.SHARED -> SharedPage()
                            Page.CAR -> CarPage()
                            Page.NOTIFICATIONS -> NotificationsPage(s, ::set)
                            Page.ALARMS -> AlarmsPage()
                            Page.LICENSES -> LicensesPage()
                            Page.DEVELOPMENT -> DevelopmentPage(s, ::set) { page = it }
                            Page.UPDATES -> UpdatesPage()
                            Page.FIGURE -> FigurePage()
                        }
                    }
                }
            }
        }
    }

    // ---- The list ---------------------------------------------------------------------------

    /**
     * The main list: a search box, then sections. What's set on this device alone is switched right here; everything
     * that's the same on every display is on one page that says how it's set in Home Assistant. A phone also has what
     * only makes sense in a pocket, and the things only Android can change open Android's own settings.
     */
    @Composable
    private fun Main(s: Settings, set: (Settings) -> Unit, query: String, onQuery: (String) -> Unit, open: (Page) -> Unit) {
        val house = hasHouse()
        SearchField(query, "Search settings") { onQuery(it) }
        if (query.isNotBlank()) {
            SearchResults(query) { page ->
                if (page == Page.MAIN) onQuery("")
                open(page)
            }
            return
        }
        // Every address and sign-in at once, typed on a phone (the only practical way on a TV) and
        // confirmed here ([PhoneSetupActivity]); Settings shows what it saved when it comes back.
        val setup = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
            if (result.resultCode == RESULT_OK) set(Prefs.load(this@SettingsActivity))
        }
        Section(title(Area.CONNECTIONS)) {
            Item(Icons.Outlined.QrCode2, "Set up from your phone", "Home Assistant's address and sign-in, typed on your phone and saved here") {
                setup.launch(Intent(this@SettingsActivity, PhoneSetupActivity::class.java))
            }
            // How each server answered its last check ([Connections.state]); opening Settings checks
            // again if the last check is more than a minute old.
            val status by Connections.state.collectAsState()
            LaunchedEffect(Unit) { Connections.ensure(this@SettingsActivity) }
            Item(Icons.Outlined.Home, "Home Assistant", withStatus(if (house) host(s.haServer) ?: "Connected" else "Not connected", status[Server.HOME_ASSISTANT]),
                button = if (house) ({ RefreshButton() }) else null) {
                open(Page.HOME_ASSISTANT)
            }
        }
        ThisDevice(s, set, open)
        Section(title(Area.HOME)) {
            val changes by SharedSettings.changes.collectAsState()
            val shared = remember(changes) {
                listOf("\u201C${Prefs.wakePhrase(this@SettingsActivity).label}\u201D", Prefs.askStyle(this@SettingsActivity).label, screensaverLabel()).joinToString(" · ")
            }
            Item(Icons.Outlined.Home, "Set in Home Assistant", if (house) shared else "Needs Home Assistant") {
                open(if (house) Page.SHARED else Page.HOME_ASSISTANT)
            }
            Item(Icons.Outlined.RecordVoiceOver, "Who's talking", if (house) "Teach her your voice, or have it forgotten" else "Needs Home Assistant") {
                if (house) startActivity(Intent(this@SettingsActivity, VoicesActivity::class.java)) else open(Page.HOME_ASSISTANT)
            }
        }
        if (!wall || kept.lockScreen || kept.alerts) Section(title(Area.PHONE)) {
            if (!wall || kept.lockScreen) SwitchItem(Icons.Outlined.Lock, "On the lock screen",
                if (s.lockScreen) "Anyone holding it can talk to her, and she can do what she does at home. Leave it off if she controls locks or alarms."
                else "Talk to her without unlocking", s.lockScreen) { set(s.copy(lockScreen = it)) }
            if (!wall && hasCarPage()) Item(Icons.Outlined.DirectionsCar, "Your car", Car.chosen(this@SettingsActivity)?.let { "Answers the voice button of ${it.name}" }
                ?: "Talk to her with the car's voice button") { open(Page.CAR) }
            if (!wall || kept.alerts) Item(Icons.Outlined.Notifications, "Notifications", if (s.alerts) "House alerts" else "Off") { open(Page.NOTIFICATIONS) }
        }
        Section(title(Area.ANDROID)) {
            // On a TV, Lena is the wall display and nothing else: no assistant gesture ([Tv]).
            val tv = remember { Tv.isTv(this@SettingsActivity) }
            val home = remember { DashboardActivity.isHomeScreen(this@SettingsActivity) }
            if (tv) {
                // Android TV has no setting for the home app: tools/devices/android-tv-home.sh sets it once.
                Item(Icons.Outlined.Home, "The TV's home screen",
                    if (home) "It is: the Home button opens the wall display" else "Open it from the TV's apps, or make it the home screen once with tools/devices/android-tv-home.sh") {}
            } else Item(Icons.Outlined.Home, "Make it this device's home screen",
                if (home) "It is: the wall display, full screen, with the screensaver" else "Makes the wall display full screen, with the screensaver",
                trailing = { OpenInAndroid() }) { openHomeSettings() }
            val dream = remember { isScreenSaver() }
            Item(Icons.Outlined.Slideshow, "Make it this device's screensaver",
                when (dream) {
                    true -> "It is: Lena shows while the device charges"
                    false -> "Show Lena while the device charges"
                    null -> "Android settings → Screen saver → Lena"
                },
                trailing = { OpenInAndroid() }) { openDreamSettings() }
            val assistant = remember { isDigitalAssistant() }
            // A TV's voice button belongs to Google Assistant; on a TV, hold OK on the remote instead.
            if (!tv) Item(Icons.Outlined.Assistant, "Make Lena your digital assistant",
                if (assistant) "She is: the assistant gesture opens her" else "So the assistant gesture opens her",
                trailing = { OpenInAndroid() }) { openAssistantSettings() }
        }
        Section(title(Area.ABOUT)) {
            // Opens the Development page (Updates, Logs, Return to defaults), which has no row of its own.
            val press = remember { MutableInteractionSource() }
            val held = remember { mutableStateOf(false) }
            LaunchedEffect(press) {
                press.interactions.collectLatest {
                    if (it !is PressInteraction.Press) return@collectLatest
                    held.value = false
                    delay(HOLD_MS)
                    held.value = true
                    open(Page.FIGURE)
                }
            }
            Row(
                verticalAlignment = Alignment.CenterVertically,
                modifier = rowModifier().clickable(press, LocalIndication.current) { if (!held.value) open(Page.DEVELOPMENT) }.padding(horizontal = 20.dp, vertical = 16.dp),
            ) {
                LenaAvatar(32.dp)
                Spacer(Modifier.width(18.dp))
                Column {
                    Text("Software version", style = MaterialTheme.typography.titleMedium)
                    Text("Lena ${appVersion() ?: ""} · your own assistant, on your own hardware", style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
            Item(Icons.Outlined.PrivacyTip, "Privacy policy", "What stays here and what goes to your Home Assistant", trailing = { OpensInBrowser() }) {
                openPage(About.PRIVACY_POLICY)
            }
            Item(Icons.Outlined.Description, "Licenses", "Lena's own, and what she's built with") { open(Page.LICENSES) }
            Item(Icons.Outlined.Code, "Source code", "On GitHub", trailing = { OpensInBrowser() }) { openPage(About.SOURCE_CODE) }
        }
    }

    /**
     * What's set on this device alone: whether she listens, looks and calls here, whether it shows the house's cameras,
     * where she speaks, and how loud alarms ring. Nothing that opens a microphone or a camera is ever switched on from
     * anywhere else.
     */
    @Composable
    private fun ThisDevice(s: Settings, set: (Settings) -> Unit, open: (Page) -> Unit) {
        val scope = rememberCoroutineScope()
        val changes by SharedSettings.changes.collectAsState()
        val name = remember(changes) { Prefs.wakePhrase(this).spoken }
        /** Saves it, and tells Home Assistant what this display can do now. */
        fun tell(n: Settings) {
            set(n)
            scope.launch { DisplaySync.now(this@SettingsActivity) }
        }
        Section(title(Area.HERE)) {
            SwitchItem(Icons.Outlined.Hearing, "Listen for her name",
                if (s.wakeWord) "Say \u201C$name\u201D while Lena is open. Nothing leaves ${Tv.thisDevice(this@SettingsActivity)} until she hears it."
                else "Off: the microphone opens only when you tap", s.wakeWord) {
                tell(s.copy(wakeWord = it))
                if (it && checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
                    requestPermissions(arrayOf(Manifest.permission.RECORD_AUDIO), 3)
                }
            }
            WhereSheSpeaks(s, ::tell)
            if (remember { Showing.camera(this@SettingsActivity) != "none" }) {
                SwitchItem(Icons.Outlined.PhotoCamera, "Show her things",
                    if (s.showThings) "Ask about something you're holding: the camera opens, takes one picture and closes" else "Off: she never opens this camera",
                    s.showThings) {
                    tell(s.copy(showThings = it))
                    if (it && checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
                        requestPermissions(arrayOf(Manifest.permission.CAMERA), 3)
                    }
                }
            }
            if (Calls.possible(this@SettingsActivity)) SwitchItem(Icons.Outlined.Call, "Calls between rooms",
                when {
                    !s.roomCalls -> "Off: it can't call, and nobody can call it"
                    wall -> "Other rooms can call this one. It rings, and never answers by itself."
                    else -> "It can call the wall displays, but never rings"
                }, s.roomCalls) { tell(s.copy(roomCalls = it)) }
            SwitchItem(Icons.Outlined.Videocam, "Show the house's cameras",
                if (s.cameraMode) "Only while you're looking at them" else "Off: no cameras on ${Tv.thisDevice(this@SettingsActivity)}", s.cameraMode) {
                tell(s.copy(cameraMode = it))
            }
            if (s.cameraMode && hasHouse()) Item(Icons.Outlined.PlayArrow, "Open the cameras", "Or say \u201Cshow the cameras\u201D") {
                Cameras.open(this@SettingsActivity)
            }
            AlarmVolumeItem()
            val countdowns by Timers.items(this@SettingsActivity).collectAsState()
            Item(Icons.Outlined.Alarm, "Alarms and timers", countdowns.orEmpty().let { list ->
                if (list.isEmpty()) "None set" else list.joinToString(", ") { it.name(this@SettingsActivity) }
            }) { open(Page.ALARMS) }
            Item(Icons.Outlined.Tune, "Tune her to this room", RoomActivity.summary(this@SettingsActivity)) { RoomActivity.open(this@SettingsActivity) }
        }
    }

    /**
     * Where she speaks: on this device, on one of Home Assistant's speakers, or nowhere (her words only show). The speakers
     * are the ones in this display's room; only where that has none are the rest of the house's offered.
     */
    @Composable
    private fun WhereSheSpeaks(s: Settings, set: (Settings) -> Unit) {
        val room by Room.info(this).collectAsState()
        var all by remember { mutableStateOf<List<Speaker>>(emptyList()) }
        var speaker by remember { mutableStateOf(Room.voiceSpeaker(this)) }
        LaunchedEffect(Unit) {
            all = runCatching { HomeAssistant.from(this@SettingsActivity)?.speakers() }.getOrNull().orEmpty()
        }
        val here = room?.speakers.orEmpty().map { it.entityId }
        val near = all.filter { it.entityId in here }.ifEmpty { all }
        // The chosen one stays on the list, whatever room it's in or while it's off.
        val chosen = speaker.ifBlank { null }?.let { id -> all.firstOrNull { it.entityId == id } ?: Speaker(id, id, false) }
        val speakers = (listOfNotNull(chosen) + near).distinctBy { it.entityId }
        PickItem(Icons.Outlined.Speaker, "Where she speaks",
            listOf(HERE to Tv.thisDevice(this).replaceFirstChar { it.uppercase() }) + speakers.map { it.entityId to it.name } + (NOWHERE to "Nowhere"),
            if (s.speaking == Speaking.OFF) NOWHERE else speaker,
            detail = {
                when (it) {
                    HERE -> "With the voice of your Lena assistant in Home Assistant"
                    NOWHERE -> "Her replies only show on the screen"
                    else -> null
                }
            }) {
            if (it != NOWHERE) {
                speaker = it
                Room.chooseVoiceSpeaker(this, it)
            }
            set(s.copy(speaking = if (it == NOWHERE) Speaking.OFF else Speaking.HOME_ASSISTANT))
        }
    }

    /** What's the same on every display, as it is here now, and where in Home Assistant it's changed. */
    @Composable
    private fun SharedPage() {
        val c = this
        val changes by SharedSettings.changes.collectAsState()
        val rows = remember(changes) {
            val cameras = Cameras.included(c).size
            listOf(
                Triple(Icons.Outlined.Hearing, "Wake word", "\u201C${Prefs.wakePhrase(c).label}\u201D · ${Prefs.wakeSensitivity(c).label.lowercase()}"),
                Triple(Icons.Outlined.Replay, "Keep listening", when (Prefs.followUp(c)) {
                    FollowUp.ALWAYS -> "After every reply"
                    FollowUp.QUESTIONS -> "When she asks a question"
                    FollowUp.OFF -> "Off"
                }),
                Triple(Icons.Outlined.RecordVoiceOver, "Cutting in", when (Prefs.cuttingIn(c)) {
                    CuttingIn.NAME -> "By saying her name" + if (Prefs.wakeWord(c)) "" else ". Needs Listen for her name, which is off here"
                    CuttingIn.TALKING -> "By just talking"
                    CuttingIn.OFF -> "Off"
                }),
                Triple(Icons.Outlined.Palette, "Her look", Prefs.askStyle(c).label),
                Triple(Icons.Outlined.PhotoAlbum, "Screensaver", screensaverLabel()),
                Triple(Icons.Outlined.Videocam, "Cameras", when {
                    !Prefs.cameraMode(c) -> "Off here"
                    cameras == 0 -> "None chosen yet"
                    else -> count(cameras, "camera", "")
                }),
                Triple(Icons.Outlined.TouchApp, "When someone walks in", listOfNotNull(
                    if (Prefs.wakeSensors(c).isNotEmpty()) "The screen wakes" else null,
                    if (Room.speakSensors(c).isNotEmpty()) "she may speak first" else null,
                ).joinToString(", and ").ifEmpty { "Nothing" }.replaceFirstChar { it.uppercase() }),
                Triple(Icons.Outlined.SystemUpdate, "Where updates come from", Updates.sourceName(c)),
            )
        }
        Footnote("These are the same on every display. Change them in Home Assistant, under Settings → Devices & services → Lena → Configure → Displays: " +
            "they arrive here in seconds. There, a room can also have photos and cameras of its own.")
        Group { rows.forEach { (icon, title, now) -> Item(icon, title, now) {} } }
        Group {
            Item(Icons.Outlined.PlayArrow, "Try her look", "Opens her the way your assistant gesture does") { startActivity(AskActivity.intent(c, talk = true)) }
            Item(Icons.Outlined.Home, "Open Home Assistant", "On Lena's page", trailing = { OpensInBrowser() }) {
                Prefs.haServer(c)?.let { openPage("$it/config/integrations/integration/lena") }
            }
        }
        if (!SharedSettings.arrived(c)) Footnote("Home Assistant hasn't sent these yet, so this is how ${Tv.thisDevice(c)} was set before. Check the connection, " +
            "and that the Lena integration is up to date.")
    }

    /** The small arrow on rows that open a web page. */
    @Composable
    private fun OpensInBrowser() {
        Icon(Icons.AutoMirrored.Outlined.OpenInNew, "Opens in your browser",
            tint = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(end = 16.dp).size(20.dp))
    }

    /** The address of a page nothing here can open (a TV has no browser), shown instead. */
    private val unopened = mutableStateOf<String?>(null)

    /** Opens a web page in the browser, or shows its address where there's none. */
    private fun openPage(address: String) {
        try {
            startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(address)).addCategory(Intent.CATEGORY_BROWSABLE))
        } catch (_: ActivityNotFoundException) {
            unopened.value = address
        }
    }

    /** Licenses: Lena's own and those of what the app includes ([About.PARTS]); tap one for its terms. */
    @Composable
    private fun LicensesPage() {
        var reading by remember { mutableStateOf<About.Part?>(null) }
        reading?.let { part ->
            val terms = remember(part) { part.file?.let { file -> assets.open(file).bufferedReader().use { it.readText() } } }
            AlertDialog(
                onDismissRequest = { reading = null },
                title = { Text(part.name) },
                text = { Text(terms.orEmpty(), style = MaterialTheme.typography.bodySmall, modifier = Modifier.verticalScroll(rememberScrollState())) },
                confirmButton = { TextButton(onClick = { reading = null }) { Text("OK") } },
            )
        }
        Group {
            About.PARTS.forEach { part ->
                if (part.file != null) Item(null, part.name, part.license) { reading = part }
                else Item(null, part.name, part.license, trailing = { OpensInBrowser() }) { openPage(part.page) }
            }
        }
        Footnote("Wake word names may be other companies' trademarks. Lena isn't affiliated with them, or with Home Assistant or Google.")
    }

    /**
     * Alarms and timers: Lena's own, set here or by asking her ("set a 10 minute timer", "wake me up at 6:30").
     * Each shows when it rings and can be cancelled; quick timers and an alarm can be set right here.
     */
    @Composable
    private fun AlarmsPage() {
        val items by Timers.items(this).collectAsState()
        var now by remember { mutableLongStateOf(System.currentTimeMillis()) }
        LaunchedEffect(Unit) {
            while (true) {
                now = System.currentTimeMillis()
                delay(1_000)
            }
        }
        AlarmPermissions()
        val list = items.orEmpty()
        if (list.isNotEmpty()) Group {
            list.forEach { item ->
                val summary = when (item.kind) {
                    CountdownKind.TIMER -> if (item.paused) "Paused with ${Timers.countdown(item.left(now))} left"
                        else "${Timers.countdown(item.left(now))} left · rings at ${Timers.clock(this@SettingsActivity, item.at)}"
                    CountdownKind.ALARM -> if (item.snoozed) "Rings again at ${Timers.clock(this@SettingsActivity, item.at)}" else "Rings ${Timers.rings(item)}"
                    CountdownKind.REMINDER -> "At ${Timers.clock(this@SettingsActivity, item.at)} ${Timers.day(item.at)}"
                }
                Item(
                    countdownIcon(item.kind),
                    item.name(this@SettingsActivity), summary,
                    trailing = {
                        if (item.kind == CountdownKind.TIMER) IconButton(onClick = { setPaused(item, !item.paused) }) {
                            if (item.paused) Icon(Icons.Outlined.PlayArrow, "Resume") else Icon(Icons.Outlined.Pause, "Pause")
                        }
                        IconButton(onClick = { Timers.cancelEverywhere(this@SettingsActivity, item.id) }) { Icon(Icons.Outlined.Close, "Cancel") }
                    },
                ) {}
            }
        }
        Group {
            Row(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically,
                modifier = rowModifier().padding(horizontal = 20.dp, vertical = 12.dp),
            ) {
                Icon(Icons.Outlined.Timer, null, Modifier.size(24.dp))
                Spacer(Modifier.width(12.dp))
                listOf(1, 5, 10, 15).forEach { minutes ->
                    AssistChip(onClick = { Timers.addTimer(this@SettingsActivity, minutes * 60_000L) }, label = { Text("$minutes min") })
                }
            }
            Item(Icons.Outlined.Alarm, "Set an alarm", "Rings at the next time you pick") {
                val at = java.util.Calendar.getInstance()
                android.app.TimePickerDialog(
                    this@SettingsActivity,
                    { _, hour, minute -> Timers.addAlarm(this@SettingsActivity, hour, minute) },
                    at.get(java.util.Calendar.HOUR_OF_DAY), at.get(java.util.Calendar.MINUTE),
                    android.text.format.DateFormat.is24HourFormat(this@SettingsActivity),
                ).show()
            }
        }
        Footnote("Or ask her: “set a 10 minute pasta timer”, “wake me up at 6:30 every weekday”, “how long is left?”, “pause the timer”, “cancel my alarm”, " +
            "“make the alarms quieter”. " +
            "They ring on this device with the alarm sound, even while it sleeps, and show on the dashboards and the screensaver. " +
            "Say “stop” or tap Stop when one rings; an alarm can snooze for 10 minutes.")
    }

    /**
     * How loud alarms and timers ring ([AlarmVolume]), for a display whose own volume is hard to reach. It's
     * Android's setting (on a TV, the volume of everything on it), so it's read again whenever this page comes back.
     */
    @Composable
    private fun AlarmVolumeItem() {
        val levels = remember { AlarmVolume.levels(this) }
        if (levels.isEmpty()) return // fixed, as on some TV boxes
        var level by remember { mutableStateOf(AlarmVolume.level(this)) }
        OnResume { level = AlarmVolume.level(this) }
        PickItem(Icons.AutoMirrored.Outlined.VolumeUp, "Alarm volume", (levels + level).distinct().sorted().map { it to "$it%" }, level) {
            level = AlarmVolume.set(this, it) ?: level
        }
    }

    /** Pauses or resumes a timer, and says so if Home Assistant, which keeps it, couldn't be told. */
    private fun setPaused(item: Countdown, paused: Boolean) {
        lifecycleScope.launch {
            try {
                Timers.setPaused(this@SettingsActivity, item, paused)
            } catch (e: kotlinx.coroutines.CancellationException) {
                throw e
            } catch (e: Exception) {
                Logs.w("Timers", "Couldn't ${if (paused) "pause" else "resume"} it in Home Assistant", e)
                Toast.makeText(this@SettingsActivity, "Home Assistant didn't ${if (paused) "pause" else "resume"} it. " +
                    "Check the connection, and that the Lena integration is up to date.", Toast.LENGTH_LONG).show()
            }
        }
    }

    /**
     * What Android has to allow for alarms to ring on time and be stopped: exact alarms and the ringing
     * screen, which it allows by itself, and notifications, which it asks about. This shows only what's off,
     * each row opening Android's setting for it.
     */
    @Composable
    private fun AlarmPermissions() {
        var onTime by remember { mutableStateOf(Timers.allowed(this)) }
        var overLock by remember { mutableStateOf(Ringing.mayShowScreen(this)) }
        var notifies by remember { mutableStateOf(Ringing.mayNotify(this)) }
        OnResume {
            notifies = Ringing.mayNotify(this)
            onTime = Timers.allowed(this)
            overLock = Ringing.mayShowScreen(this)
        }
        if (onTime && overLock && notifies) return
        Group {
            if (!notifies) Item(Icons.Outlined.Notifications, "Let alarms show Stop",
                "Off: Android hides Stop when one rings while Lena isn't on screen", trailing = { OpenInAndroid() }) {
                startActivity(Intent(AndroidSettings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(AndroidSettings.EXTRA_APP_PACKAGE, packageName))
            }
            if (!onTime && Compat.asksForExactAlarms) Item(Icons.Outlined.Alarm, "Let alarms ring on time",
                "Off: Android isn't letting Lena set alarms", trailing = { OpenInAndroid() }) {
                openForLena(AndroidSettings.ACTION_REQUEST_SCHEDULE_EXACT_ALARM)
            }
            if (!overLock && Compat.asksForRingingScreen) Item(Icons.Outlined.Alarm, "Show alarms on the lock screen",
                "Off: a ringing alarm shows only as a notification", trailing = { OpenInAndroid() }) {
                openForLena(AndroidSettings.ACTION_MANAGE_APP_USE_FULL_SCREEN_INTENT)
            }
        }
    }

    /** Opens one of Android's settings at Lena's own page of it. */
    private fun openForLena(action: String) {
        try {
            startActivity(Intent(action, Uri.parse("package:$packageName")))
        } catch (_: ActivityNotFoundException) {
            Toast.makeText(this, "Android has no page for this here", Toast.LENGTH_LONG).show()
        }
    }

    /** Runs [action] whenever this screen comes back, for what may have changed in Android's settings. */
    @Composable
    private fun OnResume(action: () -> Unit) {
        val owner = androidx.lifecycle.compose.LocalLifecycleOwner.current
        DisposableEffect(owner) {
            val observer = androidx.lifecycle.LifecycleEventObserver { _, event ->
                if (event == androidx.lifecycle.Lifecycle.Event.ON_RESUME) action()
            }
            owner.lifecycle.addObserver(observer)
            onDispose { owner.lifecycle.removeObserver(observer) }
        }
    }

    /** Her 3D figure on this device: the switch, off at first, and seeing everything she can do without it. */
    @Composable
    private fun FigurePage() {
        val c = this
        var on by remember { mutableStateOf(Prefs.figure(c)) }
        var second by remember { mutableStateOf(Prefs.secondFigure(c)) }
        // Downloading takes a moment, and giving up happens on another screen: look again while the page is open.
        val state by produceState("", on, second) {
            while (true) {
                value = when {
                    !FigureShow.offered(c) -> "Update the Lena integration in Home Assistant first: it brings her 3D model"
                    FigureShow.gaveUp(c) -> "Couldn't be shown on ${Tv.thisDevice(c)}. Logs says why."
                    on && !FigureShow.fetched(c) -> "Getting her from Home Assistant…"
                    second -> "Always there on ${Tv.thisDevice(c)}"
                    else -> "She's on one display at a time, and comes here when you talk to her on ${Tv.thisDevice(c)}"
                }
                delay(1_000)
            }
        }
        Group {
            SwitchItem(Icons.Outlined.Face, "Lena in 3D", state, on) {
                on = it
                FigureShow.switch(c, it)
            }
            var wings by remember { mutableStateOf(Prefs.figureWings(c)) }
            if (on && FigureShow.wearsOutfits(c)) SwitchItem(
                Icons.Outlined.Air, "Wings", if (wings) "She flies" else "She walks, hops and climbs", wings,
            ) {
                wings = it
                Prefs.setFigureWings(c, it)
                FigureShow.wingsChanged()
            }
            // Home Assistant hears of it right away, so she knows what she looks like here ([FigureShow.report]).
            LaunchedEffect(state, wings, second) { DisplaySync.now(c) }
            if (on) SwitchItem(
                Icons.Outlined.Group, "Allow a second Lena here permanently",
                "For testing: one of her always stays on ${Tv.thisDevice(c)}, while she comes and goes on the others", second,
            ) {
                second = it
                Prefs.setSecondFigure(c, it)
            }
            // She's as tall on every screen, which takes knowing how big this one is. Not every device does.
            var inches by remember { mutableStateOf(Prefs.screenInches(c)) }
            val own = remember {
                FigureShow.screenSays(c)?.let { "What ${Tv.thisDevice(c)} says: ${it.roundToInt()} inches" }
                    ?: if (Tv.isTv(c)) "This TV doesn't say: about ${ScreenInches.TV.roundToInt()} inches" else "${Tv.thisDevice(c).replaceFirstChar(Char::uppercase)} doesn't say: a guess"
            }
            val sizes = if (Tv.isTv(c)) ScreenInches.ON_TV else ScreenInches.ON_OTHERS
            PickItem(Icons.Outlined.AspectRatio, "Screen size, corner to corner", listOf<Pair<Float?, String>>(null to own) + sizes.map { it.toFloat() to "$it inches" }, inches) {
                inches = it
                Prefs.setScreenInches(c, it)
                FigureShow.resized()
            }
            Item(Icons.Outlined.PlayArrow, "Test her", "Opens the home screen with every motion and expression, one after another. The switch stays as it is.") {
                if (FigureShow.offered(c)) FigureShow.rehearse(c)
                else Toast.makeText(c, "There's no 3D model in your Home Assistant yet", Toast.LENGTH_LONG).show()
            }
        }
    }

    /**
     * Development: the page behind Software version, for keeping the app itself in order rather than for
     * everyday settings. Updates, Logs and Return to defaults.
     */
    @Composable
    private fun DevelopmentPage(s: Settings, set: (Settings) -> Unit, open: (Page) -> Unit) {
        var resetting by askReset
        if (resetting) ResetDialog(
            onConfirm = {
                resetting = false
                Room.chooseVoiceSpeaker(this, HERE)
                set(Prefs.defaultsKeeping(s))
                FigureShow.switch(this, false)
                Prefs.setSecondFigure(this, false)
                Prefs.setFigureWings(this, true)
                FigureShow.wingsChanged()
                Toast.makeText(this, "Back to defaults", Toast.LENGTH_SHORT).show()
            },
            onDismiss = { resetting = false },
        )
        Group {
            val waiting = remember { Updates.pending(this@SettingsActivity) }
            Item(Icons.Outlined.SystemUpdate, "Updates",
                waiting?.let { "${it.first} downloaded, ready to install" } ?: upd.available ?: "From your ${Updates.sourceName(this@SettingsActivity)} releases") { open(Page.UPDATES) }
            val problems by produceState<Int?>(null) {
                value = withContext(Dispatchers.IO) {
                    val day = System.currentTimeMillis() - 24 * 60 * 60 * 1000L
                    Logs.problems(Logs.read().filter { it.level != Logs.Level.FIXED && it.time > day }).size
                }
            }
            Item(Icons.Outlined.BugReport, "Logs", when (problems) {
                null -> null
                0 -> "No problems in the last day"
                1 -> "1 problem in the last day"
                else -> "$problems problems in the last day"
            }) { openLogs() }
            Item(Icons.Outlined.SettingsBackupRestore, "Return to defaults", "What's set on ${Tv.thisDevice(this@SettingsActivity)}; keeps your connection and prompts") {
                resetting = true
            }
        }
    }

    /** Whether the Return to defaults question is showing. */
    private val askReset = mutableStateOf(false)

    /** Asks before Return to defaults, saying what changes and what's kept. */
    @Composable
    private fun ResetDialog(onConfirm: () -> Unit, onDismiss: () -> Unit) {
        AlertDialog(
            onDismissRequest = onDismiss,
            title = { Text("Return to defaults?") },
            text = {
                Text(
                    "Where she speaks, showing her things, calls between rooms, the lock screen and alerts go back to how a " +
                        "new install starts.\n\nKept: your Home Assistant connection, whether she listens for her name and shows the house's " +
                        "cameras here, and your car. What's set in Home Assistant for every display " +
                        "stays as it is there."
                )
            },
            confirmButton = {
                TextButton(colors = ButtonDefaults.textButtonColors(contentColor = MaterialTheme.colorScheme.error), onClick = onConfirm) {
                    Text("Return to defaults")
                }
            },
            dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } },
        )
    }

    /**
     * A Connections row's text: the server's address, then how it answered its last check, "working at 9:41"
     * or what went wrong. Just the address before the first check.
     */
    private fun withStatus(address: String, status: ServerStatus?): String {
        status ?: return address
        val at = DateFormat.getTimeFormat(this).format(java.util.Date(status.checkedAt))
        return if (status.ok) "$address · working at $at" else "$address · ${status.problem}"
    }

    /** Whether [refreshAll] is still checking. */
    private val refreshing = mutableStateOf(false)

    /**
     * Checks Home Assistant again (the row says how it answered), has the dashboards reload their pages when you go back
     * to them, and gives this device's own speech recognition another chance ([PhoneEar.available]).
     */
    private fun refreshAll() {
        if (refreshing.value) return
        refreshing.value = true
        Refresh.request()
        PhoneEar.trustAgain(this)
        lifecycleScope.launch {
            val online = Connections.online(this@SettingsActivity)
            if (online) Connections.ensure(this@SettingsActivity, fresherThanMs = 0)
            refreshing.value = false
            val how = when {
                !online -> "No network"
                Connections.state.value[Server.HOME_ASSISTANT]?.ok == true -> "Home Assistant answers"
                else -> "Home Assistant doesn't answer"
            }
            Toast.makeText(this@SettingsActivity, "$how. Your dashboards reload when you go back to them.", Toast.LENGTH_SHORT).show()
        }
    }

    /** Refresh all connections, at the end of the Home Assistant row. */
    @Composable
    private fun RefreshButton() {
        IconButton(onClick = ::refreshAll, enabled = !refreshing.value) {
            if (refreshing.value) CircularProgressIndicator(Modifier.size(20.dp), strokeWidth = 2.dp)
            else Icon(Icons.Outlined.Refresh, "Refresh all connections")
        }
    }

    /** The small arrow on rows that open Android's own settings rather than a page of Lena's. */
    @Composable
    private fun OpenInAndroid() {
        Icon(Icons.AutoMirrored.Outlined.OpenInNew, "Opens Android's settings",
            tint = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(end = 16.dp).size(20.dp))
    }

    /** Android's choice of home app (Lena's wall display is dashboard mode). */
    private fun openHomeSettings() {
        try {
            startActivity(Intent(AndroidSettings.ACTION_HOME_SETTINGS))
        } catch (_: ActivityNotFoundException) {
            startActivity(Intent(AndroidSettings.ACTION_MANAGE_DEFAULT_APPS_SETTINGS))
        }
    }

    /** Android's screen saver settings, where Lena can be picked. */
    private fun openDreamSettings() {
        try {
            startActivity(Intent(AndroidSettings.ACTION_DREAM_SETTINGS))
        } catch (_: ActivityNotFoundException) {
        }
    }

    /** Android's default apps, where the digital assistant is chosen. */
    private fun openAssistantSettings() {
        try {
            startActivity(Intent(AndroidSettings.ACTION_MANAGE_DEFAULT_APPS_SETTINGS))
        } catch (_: ActivityNotFoundException) {
        }
    }

    /** Whether Lena is the digital assistant (Android's assistant role). */
    private fun isDigitalAssistant(): Boolean =
        runCatching { getSystemService(android.app.role.RoleManager::class.java).isRoleHeld(android.app.role.RoleManager.ROLE_ASSISTANT) }
            .getOrDefault(false)

    /**
     * Whether Lena is Android's screen saver, or null when Android won't say (it keeps that setting
     * private on some devices).
     */
    private fun isScreenSaver(): Boolean? = runCatching {
        AndroidSettings.Secure.getString(contentResolver, "screensaver_components")?.contains(packageName)
    }.getOrNull()

    /** This app's version, as shown in About. */
    private fun appVersion(): String? = runCatching { packageManager.getPackageInfo(packageName, 0).versionName }.getOrNull()

    private fun openLogs() = startActivity(Intent(this, LogsActivity::class.java))

    // ---- Search -----------------------------------------------------------------------------

    /**
     * One setting the search box can find: its name, the words someone might look for it by, and where it
     * is: a page, or (with run) something that opens elsewhere, like Logs or Android's own settings.
     */
    private class Findable(
        val title: String,
        val words: String,
        val page: Page?,
        val section: Area? = page?.section,
        val run: (() -> Unit)? = null,
    )

    /**
     * Every setting, by name and by what people call it. Keep this in step with the pages: a new setting
     * goes here too, under the page it's on.
     */
    private val findable by lazy {
        listOfNotNull(
            Findable("Home Assistant address and token", "ha url connect long-lived access token test connection integration", Page.HOME_ASSISTANT),
            Findable("This display's room", "area room satellite voice preview where location", Page.HOME_ASSISTANT),
            Findable("Set in Home Assistant", "shared every display displays configure", Page.SHARED),
            Findable("Set up from your phone", "qr code phone scan type password token address sign in remote keyboard", null, Area.CONNECTIONS) {
                startActivity(Intent(this, PhoneSetupActivity::class.java))
            },
            Findable("Listen for her name", "wake word hey lena jarvis microphone hotword always on", Page.MAIN, Area.HERE),
            Findable("Where she speaks", "speaker speak through tts voice media player sonos echo mute silent read aloud", Page.MAIN, Area.HERE),
            Findable("Show her things", "camera picture photo look see hold up plant", Page.MAIN, Area.HERE).takeIf { Showing.camera(this) != "none" },
            Findable("Calls between rooms", "call intercom talk room ring", Page.MAIN, Area.HERE).takeIf { Calls.possible(this) },
            Findable("Show the house's cameras", "camera cameras security unifi protect doorbell cctv video live camera mode", Page.MAIN, Area.HERE),
            Findable("Cameras", "which cameras security unifi protect doorbell choose", Page.SHARED),
            Findable("Who's talking", "voice voices recognize recognise know people person family speaker teach learn forget voiceprint", null, Area.HOME) {
                startActivity(Intent(this, VoicesActivity::class.java))
            },
            Findable("Refresh all connections", "reload refresh reconnect check server page dashboard", null, Area.CONNECTIONS, ::refreshAll),
            Findable("Make it this device's home screen", "home app launcher dashboard mode full screen kiosk tablet", null, Area.ANDROID, ::openHomeSettings),
            Findable("Make it this device's screensaver", "android screen saver dream charging daydream", null, Area.ANDROID, ::openDreamSettings),
            Findable("Screensaver", "idle dim timeout sleep when no one's around clock", Page.SHARED),
            Findable("Photo album", "photos photo frame immich slideshow pictures screensaver", Page.SHARED),
            Findable("When someone walks in", "motion sensor presence wake up screen speaking first briefing morning proactive", Page.SHARED),
            Findable("Make Lena your digital assistant", "default assistant power button corner swipe gesture", null, Area.ANDROID, ::openAssistantSettings).takeIf { !Tv.isTv(this) },
            Findable("Wake word", "hey lena jarvis name hotword sensitivity how sure false starts", Page.SHARED),
            Findable("Her look", "orb sheet glow bar island subtitles style appearance how she looks", Page.SHARED),
            Findable("Cutting in", "interrupt barge in talk over stop her", Page.SHARED),
            Findable("Tune her to this room", "calibrate acoustics echo frame loud microphone hear measure adjust", null, Area.HERE) { RoomActivity.open(this) },
            Findable("Keep listening", "follow-up continue conversation follow up again mic", Page.SHARED),
            Findable("On the lock screen", "locked privacy unlock lockscreen", Page.MAIN, Area.PHONE).takeIf { !wall || kept.lockScreen },
            Findable("Your car", "bluetooth steering wheel voice button headset hands-free drive driving android auto", Page.CAR).takeIf { !wall && hasCarPage() },
            Findable("Alerts on ${Tv.thisDevice(this@SettingsActivity)}", "worried leak alarm house warning notify", Page.NOTIFICATIONS).takeIf { !wall || kept.alerts },
            Findable("Alarms and timers", "alarm timer wake up countdown ring snooze kitchen clock", Page.ALARMS),
            Findable("Alarm volume", "alarm timer ring volume loud quiet sound", Page.MAIN, Area.HERE),
            Findable("Updates", "update version release github gitea download install", Page.UPDATES),
            Findable("Privacy policy", "privacy data collected policy", null, Area.ABOUT) { openPage(About.PRIVACY_POLICY) },
            Findable("Licenses", "license licence open source credits legal notices trademarks", Page.LICENSES),
            Findable("Source code", "github repository gpl code project", null, Area.ABOUT) { openPage(About.SOURCE_CODE) },
        )
    }

    /** The settings that match what you typed, each with where it lives; tap one to go there. */
    @Composable
    private fun SearchResults(query: String, open: (Page) -> Unit) {
        val words = query.trim().lowercase().split(Regex("\\s+")).filter { it.isNotBlank() }
        val found = findable.filter { f ->
            val text = listOf(f.title, f.words, f.page?.title.orEmpty(), f.section?.let { title(it) }.orEmpty()).joinToString(" ").lowercase()
            words.all { it in text }
        }
        if (found.isEmpty()) {
            Footnote("Nothing matches. Try another word, like voice, photos or alarms.")
            return
        }
        Group {
            found.forEach { f ->
                Item(null, f.title, where(f)) {
                    val page = f.page
                    if (page != null) open(page) else f.run?.invoke()
                }
            }
        }
    }

    /** Where a setting is, from the main list: "About › Development › Updates". */
    private fun where(f: Findable): String {
        val trail = generateSequence(f.page) { it.parent }.takeWhile { it != Page.MAIN }.toList().reversed().map { it.title }
        return (listOfNotNull(f.section?.let { title(it) }) + trail).distinct().joinToString(" › ")
    }

    // ---- Pages ------------------------------------------------------------------------------

    /** Update state lives with the activity, so a download carries on while you look at other pages. */
    private class UpdateState {
        var release by mutableStateOf<Updates.Release?>(null)
        var status by mutableStateOf<String?>(null)
        var progress by mutableStateOf<Float?>(null)
        var available by mutableStateOf<String?>(null)
        var checked = false
    }

    private val upd = UpdateState()

    /**
     * Asks GitHub (or your Gitea) for the latest release and says whether it's newer. A different, lower version is pointed
     * at Re-download and install, since that's what a reset version number looks like.
     */
    private fun checkForUpdate() {
        lifecycleScope.launch {
            upd.status = "Checking…"
            try {
                val r = Updates.latest(this@SettingsActivity)
                upd.release = r
                val installed = Updates.installed(this@SettingsActivity)
                val newer = Updates.newer(r.version, installed)
                upd.available = if (newer) "${r.version} is available" else null
                upd.status = when {
                    newer -> "Lena ${r.version} is available"
                    Updates.different(r.version, this@SettingsActivity) ->
                        "The latest release is ${r.version} (you have $installed). After a version reset, use Re-download and install."
                    else -> "You have the latest ($installed)"
                }
            } catch (e: Exception) {
                Logs.w("Updates", "Couldn't check for updates", e)
                upd.status = e.message ?: "Couldn't reach ${Updates.sourceName(this@SettingsActivity)}."
            }
        }
    }

    /**
     * Downloads and checks a release in the activity's scope, so it continues if you move to another page.
     * With reinstall, the same build may be installed again.
     */
    private fun download(r: Updates.Release, reinstall: Boolean = false, done: () -> Unit) {
        if (upd.progress != null) return
        lifecycleScope.launch {
            upd.progress = 0f
            try {
                Updates.download(this@SettingsActivity, r, reinstall) { upd.progress = it }
                upd.status = "Downloaded and checked ${r.version}"
                done()
            } catch (e: Exception) {
                upd.status = e.message ?: "The download failed."
            } finally {
                upd.progress = null
            }
        }
    }

    /**
     * Updates: what's waiting to install and the steps for it, checking, downloading, and Re-download and
     * install. Releases come from Lena's public repository, so there's nothing to set up; your own Gitea
     * can be given instead, for every display at once in Home Assistant ([SharedSettings]).
     */
    @Composable
    private fun UpdatesPage() {
        val installed = remember { Updates.installed(this) }
        var pending by remember { mutableStateOf(Updates.pending(this)) }
        var mayInstall by remember { mutableStateOf(Updates.mayInstall(this)) }

        // Coming back from Android's settings: see what changed.
        OnResume {
            mayInstall = Updates.mayInstall(this)
            pending = Updates.pending(this)
        }
        LaunchedEffect(Unit) {
            if (!upd.checked && pending == null) {
                upd.checked = true
                checkForUpdate()
            }
        }

        val changes by SharedSettings.changes.collectAsState()
        val from = remember(changes) { Updates.sourceName(this) }
        Footnote("This is Lena $installed. Updates come from Lena's releases on $from.")

        pending?.let { (version, file) ->
            Section("Ready to install $version") {
                Item(Icons.Outlined.AdminPanelSettings, "1. Let Lena install apps",
                    if (mayInstall) "Allowed" else "Not allowed yet: tap, turn on Allow from this source, then come back",
                    trailing = if (mayInstall) { { Icon(Icons.Outlined.CheckCircle, null, tint = MaterialTheme.colorScheme.primary, modifier = Modifier.padding(end = 12.dp)) } } else null,
                ) {
                    startActivity(Intent(AndroidSettings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:$packageName")))
                }
                Item(Icons.Outlined.Shield, "2. If Auto Blocker stops it",
                    "Opens Security and privacy: turn Auto Blocker off, then come back here and install. Lena reminds you to turn it back on afterwards.") {
                    Updates.remindAutoBlocker(this@SettingsActivity, true)
                    try {
                        startActivity(Updates.autoBlocker())
                        Toast.makeText(this@SettingsActivity, "Auto Blocker is under Security and privacy", Toast.LENGTH_LONG).show()
                    } catch (_: ActivityNotFoundException) {
                        Toast.makeText(this@SettingsActivity, "Open Settings → Security and privacy → Auto Blocker", Toast.LENGTH_LONG).show()
                    }
                }
                Item(Icons.Outlined.InstallMobile, "3. Install $version", "Android asks you to confirm. The download is deleted once the update is in.") {
                    if (!mayInstall) {
                        startActivity(Intent(AndroidSettings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:$packageName")))
                    } else {
                        try {
                            Updates.install(this@SettingsActivity)
                        } catch (e: Exception) {
                            Logs.e("Updates", "Couldn't start the install", e)
                            upd.status = "Couldn't start the install. See Settings → Software version → Logs."
                        }
                    }
                }
                Item(Icons.Outlined.Delete, "Delete the download", "%.1f MB".format(file.length() / 1_048_576.0)) {
                    Updates.discard(this@SettingsActivity)
                    pending = null
                }
            }
        }

        Group {
            Item(Icons.Outlined.Refresh, "Check for updates", upd.status ?: "From Lena's releases on $from") { checkForUpdate() }
            val r = upd.release
            if (r != null && Updates.newer(r.version, installed) && pending?.first != r.version) {
                val p = upd.progress
                Item(
                    Icons.Outlined.Download,
                    if (p != null) "Downloading ${r.version}… ${(p * 100).toInt()}%" else "Download ${r.version}",
                    "%.1f MB, checked against the release's SHA256SUMS and your signing key".format(r.size / 1_048_576.0),
                    trailing = if (p != null) { { LinearProgressIndicator(progress = { p }, modifier = Modifier.width(72.dp).padding(end = 12.dp)) } } else null,
                ) { download(r) { pending = Updates.pending(this@SettingsActivity) } }
                if (r.notes.isNotBlank()) FieldItem {
                    Column {
                        Text("What's new", style = MaterialTheme.typography.titleSmall)
                        Text(r.notes.trim().take(1500), style = MaterialTheme.typography.bodyMedium,
                            color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                }
            }
        }
        if (pending == null) Group {
            val p = upd.progress
            val r = upd.release
            Item(
                Icons.Outlined.Replay,
                if (p != null && r != null) "Downloading ${r.version}… ${(p * 100).toInt()}%" else "Re-download and install",
                "Gets the latest release again even if you have it: to repair Lena, or after the version number was reset. Checked the same way.",
                trailing = if (p != null) { { LinearProgressIndicator(progress = { p }, modifier = Modifier.width(72.dp).padding(end = 12.dp)) } } else null,
            ) {
                val again = { rel: Updates.Release -> download(rel, reinstall = true) { pending = Updates.pending(this@SettingsActivity) } }
                if (r != null) again(r) else lifecycleScope.launch {
                    upd.status = "Checking…"
                    try {
                        val latest = Updates.latest(this@SettingsActivity)
                        upd.release = latest
                        upd.status = "The latest release is ${latest.version}"
                        again(latest)
                    } catch (e: Exception) {
                        upd.status = e.message ?: "Couldn't reach ${Updates.sourceName(this@SettingsActivity)}."
                    }
                }
            }
        }

    }

    /**
     * Home Assistant's address and token (kept encrypted), and a connection test that also checks for the
     * Lena integration. This phone's alerts are under Notifications.
     */
    @Composable
    private fun HomeAssistantPage(s: Settings, set: (Settings) -> Unit) {
        val scope = rememberCoroutineScope()
        var token by remember { mutableStateOf("") }
        var tokenSaved by remember { mutableStateOf(Secrets.has(this, Secrets.HA_TOKEN)) }
        var check by remember { mutableStateOf<String?>(null) }
        // Signing in from a phone (no typing on a TV) is Set up from your phone, the first item in Settings.
        Footnote("Optional. With the Lena integration in your Home Assistant, the app shows how she feels.")
        Group {
            FieldItem {
                val bad = s.haServer.isNotBlank() && Prefs.normalize(s.haServer) == null
                OutlinedTextField(
                    value = s.haServer, onValueChange = { set(s.copy(haServer = it)); check = null },
                    label = { Text("Address") }, placeholder = { Text("https://ha.example.com") },
                    isError = bad, supportingText = if (bad) { { Text("Use your https:// address") } } else null,
                    singleLine = true, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri), modifier = Modifier.fillMaxWidth(),
                )
            }
            FieldItem {
                OutlinedTextField(
                    value = token,
                    onValueChange = {
                        token = it
                        check = null
                        if (it.isNotBlank()) {
                            Secrets.put(this@SettingsActivity, Secrets.HA_TOKEN, it.trim())
                            tokenSaved = true
                        }
                    },
                    label = { Text(if (tokenSaved && token.isBlank()) "Access token (saved)" else "Long-lived access token") },
                    placeholder = { Text(if (tokenSaved) "Paste a new one to replace it" else "Your profile → Security") },
                    supportingText = { Text("Stored encrypted on ${Tv.thisDevice(this@SettingsActivity)} and sent only to your Home Assistant.") },
                    singleLine = true,
                    visualTransformation = PasswordVisualTransformation(),
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
                    trailingIcon = {
                        if (tokenSaved) IconButton(onClick = {
                            Secrets.put(this@SettingsActivity, Secrets.HA_TOKEN, null)
                            tokenSaved = false
                            token = ""
                            check = null
                        }) { Icon(Icons.Outlined.Delete, "Remove the saved token") }
                    },
                    modifier = Modifier.fillMaxWidth(),
                )
            }
            Item(null, "Test connection", check ?: "Checks the address, the token and the Lena integration") {
                val url = Prefs.normalize(s.haServer)
                val saved = Secrets.get(this@SettingsActivity, Secrets.HA_TOKEN)
                if (url == null || saved == null) check = "Add the address and token first."
                else scope.launch {
                    check = "Checking…"
                    val house = HomeAssistant(url, saved, this@SettingsActivity)
                    val problem = house.problem()
                    check = if (problem != null) problem
                    else when (val f = runCatching { house.feelings() }.getOrNull()) {
                        null -> "Connected, but the Lena integration isn't set up in Home Assistant."
                        else -> "Connected. She's ${f.mood.lowercase()}."
                    }
                }
            }
        }
        DisplayRoom(scope)
    }

    /** This display in Home Assistant ([Room]): the room it's in, which is set there, on its device under Lena. */
    @Composable
    private fun DisplayRoom(scope: kotlinx.coroutines.CoroutineScope) {
        val room by Room.info(this).collectAsState()
        LaunchedEffect(Unit) { Room.refresh(this@SettingsActivity, force = true) }
        val info = room ?: return
        Group {
            Item(Icons.Outlined.Place, "This display's room",
                info.area?.let { "${info.name} is in the $it" }
                    ?: "Not in a room yet. In Home Assistant, open “${info.name}” under the Lena integration and choose its area.") {
                scope.launch { Room.refresh(this@SettingsActivity, force = true) }
            }
        }
        Footnote("The room is what makes “turn on the lights” mean this room's, plays music here unless you name another, and " +
            "tells her which motion sensors see someone walk in.")
    }

    /** What Lena tells you about: worries at home. */
    @Composable
    private fun NotificationsPage(s: Settings, set: (Settings) -> Unit) {
        Group {
            SwitchItem(Icons.Outlined.NotificationImportant, "Alerts on ${Tv.thisDevice(this@SettingsActivity)}",
                "Checks every 15 minutes and tells you when she's worried about something at home. Needs Home Assistant.", s.alerts) {
                set(s.copy(alerts = it))
                if (it && Compat.asksForNotifications && !this@SettingsActivity.notificationsAllowed()) {
                    requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 2)
                }
            }
        }
        Footnote("For instant alerts, written by her, pick this phone in the Lena integration: Configure → Worries and alerts → Phones to tell (needs the Home Assistant companion app). Use this switch on phones without it.")
        Group {
            Item(Icons.AutoMirrored.Outlined.OpenInNew, "Android's notification settings", "Sounds, and which kinds of notification show") {
                startActivity(Intent(AndroidSettings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(AndroidSettings.EXTRA_APP_PACKAGE, packageName))
            }
        }
    }

    /** Your car is for phones and tablets with Bluetooth: a TV has no car. */
    private fun hasCarPage() = !Tv.isTv(this) && packageManager.hasSystemFeature(PackageManager.FEATURE_BLUETOOTH)

    /**
     * Your car: which paired Bluetooth device's voice button she answers ([Car]), and whether Android opens her for it,
     * which only you can choose, on Android's own list.
     */
    @Composable
    private fun CarPage() {
        var car by remember { mutableStateOf(Car.chosen(this)) }
        var allowed by remember { mutableStateOf(Car.allowed(this)) }
        var opens by remember { mutableStateOf(Car.buttonOpens(this)) }
        var refused by remember { mutableStateOf(false) }
        OnResume {
            allowed = Car.allowed(this)
            opens = Car.buttonOpens(this)
        }
        val ask = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
            allowed = Car.allowed(this)
            refused = !allowed
        }
        Group {
            if (!allowed) {
                Item(Icons.Outlined.Bluetooth, "Choose your car", "Android asks first: for your paired devices and the microphone") { ask.launch(Car.permissions) }
            } else {
                val paired = remember(allowed, opens) { Car.paired(this@SettingsActivity) }
                // The chosen one stays on the list while Bluetooth is off, or once it's no longer paired.
                val choices = (listOfNotNull(car?.takeIf { c -> paired.none { it.address == c.address } }) + paired)
                    .map<Car.Paired, Pair<Car.Paired?, String>> { it to it.name }
                PickItem<Car.Paired?>(Icons.Outlined.DirectionsCar, "Choose your car", listOf<Pair<Car.Paired?, String>>(null to "None") + choices, choices.firstOrNull { it.first?.address == car?.address }?.first) {
                    Car.choose(this@SettingsActivity, it)
                    car = it
                    opens = Car.buttonOpens(this@SettingsActivity)
                }
            }
            if (car != null) Item(
                Icons.Outlined.TouchApp, "Give her the voice button",
                when (opens) {
                    Car.Opens.LENA -> "She has it: the button opens her"
                    Car.Opens.ASKS -> "Android asks which app: pick Lena, then Always"
                    Car.Opens.SOMETHING_ELSE -> "Another app has it. Tap to see which"
                },
            ) { Car.tryButton(this@SettingsActivity) }
        }
        if (refused) Footnote("Android didn't allow it. Allow Nearby devices and Microphone for Lena in Android's settings, under Apps.")
        else if (allowed && Car.paired(this).isEmpty()) Footnote("No paired device with sound here. Pair ${Tv.thisDevice(this)} with your car first, with Bluetooth on.")
        Footnote(
            "Hold the voice button on the steering wheel or the dashboard, and talk to her through the car. Press it again to stop " +
                "her. Not while Android Auto is running: there the button always belongs to Google's assistant."
        )
        Footnote(
            "She answers your car while ${Tv.thisDevice(this)} is locked, so you can leave it in your pocket. That also means anyone in the car " +
                "with it can talk to her, and she can do there what she can at home. Choose None if that's not what you want."
        )
    }

    /**
     * Whether Home Assistant is set up (address and token), which the wall display's dashboards and photos
     * need.
     */
    private fun hasHouse() = Prefs.haServer(this) != null && Secrets.has(this, Secrets.HA_TOKEN)

    /** A delay in plain words: 30 seconds, 1 minute, 5 minutes, 1 hour. */
    private fun duration(seconds: Int): String = when {
        seconds == 0 -> "Never"
        seconds < 60 -> "$seconds seconds"
        seconds == 60 -> "1 minute"
        seconds < 3600 -> "${seconds / 60} minutes"
        seconds == 3600 -> "1 hour"
        else -> "${seconds / 3600} hours"
    }

    // ---- Words for the list -----------------------------------------------------------------

    /** Just the host of an address, for the main list's summaries. */
    private fun host(address: String): String? = Uri.parse(address.trim()).host?.ifBlank { null }

    /** "3 cameras", "1 camera", or the text for none. */
    private fun count(n: Int, noun: String, none: String) = if (n == 0) none else "$n $noun${if (n == 1) "" else "s"}"

    /** The screensaver in a few words: what it shows, and after how long. */
    private fun screensaverLabel(): String {
        val slides = Prefs.slides(this)
        val after = Prefs.dimSeconds(this)
        return (if (slides.on && slides.albumName.isNotBlank()) "Photos: ${slides.albumName}" else "Her clock") +
            if (after == 0) ", never by itself" else " after ${duration(after)}"
    }

    /** A time in the phone's 12- or 24-hour style. */
    private fun timeLabel(h: Int, m: Int): String =
        if (DateFormat.is24HourFormat(this)) "%02d:%02d".format(h, m)
        else "%d:%02d %s".format(if (h % 12 == 0) 12 else h % 12, m, if (h < 12) "AM" else "PM")
}
