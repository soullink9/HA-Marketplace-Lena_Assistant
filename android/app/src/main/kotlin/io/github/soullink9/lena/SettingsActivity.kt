@file:OptIn(ExperimentalMaterial3Api::class)

package io.github.soullink9.lena

import android.content.Context
import androidx.compose.material.icons.automirrored.outlined.List
import androidx.compose.material.icons.outlined.Call
import androidx.compose.material.icons.outlined.Tune
import androidx.compose.material.icons.outlined.QrCode2
import androidx.compose.material.icons.outlined.Psychology
import androidx.compose.material.icons.outlined.Videocam
import android.Manifest
import android.app.StatusBarManager
import android.app.TimePickerDialog
import android.appwidget.AppWidgetManager
import android.content.ActivityNotFoundException
import android.content.ComponentName
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.drawable.Icon as PlatformIcon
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
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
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
import androidx.compose.material.icons.outlined.Alarm
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material.icons.outlined.Code
import androidx.compose.material.icons.outlined.Description
import androidx.compose.material.icons.outlined.PrivacyTip
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.collectAsState
import kotlinx.coroutines.delay
import androidx.compose.material.icons.outlined.Place
import androidx.compose.material.icons.outlined.Speaker
import androidx.compose.material.icons.outlined.AutoFixHigh
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material.icons.automirrored.outlined.AddToHomeScreen
import androidx.compose.material.icons.outlined.Bolt
import androidx.compose.material.icons.outlined.Dashboard
import androidx.compose.material.icons.outlined.Delete
import androidx.compose.material.icons.outlined.Home
import androidx.compose.material.icons.outlined.Lock
import androidx.compose.material.icons.outlined.Face
import androidx.compose.material.icons.outlined.GraphicEq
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
import androidx.compose.material.icons.outlined.Schedule
import androidx.compose.material.icons.outlined.SmartToy
import androidx.compose.material.icons.outlined.TouchApp
import androidx.compose.material.icons.outlined.Widgets
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CenterAlignedTopAppBar
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.FilterChip
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SegmentedButton
import androidx.compose.material.icons.outlined.Animation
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
import androidx.compose.material.icons.outlined.Crop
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
import androidx.glance.appwidget.updateAll
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.launch

/**
 * Lena's settings: a short list of categories, each opening its own page. Changes save as you
 * make them; addresses are saved once they're valid https:// addresses.
 */
class SettingsActivity : ComponentActivity() {

    // Dark on a TV (Tv.darkOnTv).
    override fun attachBaseContext(newBase: Context) {
        super.attachBaseContext(newBase)
        Tv.darkOnTv(this, newBase)
    }

    companion object {
        /** Opens Settings straight on Alarms and timers (from Android's alarm icon and the clock). */
        const val ACTION_ALARMS = "io.github.soullink9.lena.ALARMS"

        /** Opens Settings straight on Cameras (from camera mode, when it has nothing to show). */
        const val ACTION_CAMERAS = "io.github.soullink9.lena.CAMERAS"
    }

    /**
     * The pages of Settings. One activity shows them all, so changes save as you go and the update download
     * carries on while you look at other pages.
     */
    private enum class Page(val title: String, val section: Area?) {
        MAIN("Settings", null),
        HOME_ASSISTANT("Home Assistant", Area.CONNECTIONS), AGENT("Her agent", Area.CONNECTIONS),
        WALL_IDLE("Screensaver", Area.WALL), WALL_DASHBOARDS("Dashboards", Area.WALL), CAMERAS("Cameras", Area.WALL),
        WAKE("Wake word", Area.TALKING), LOOK_SOUND("How she looks and sounds", Area.TALKING), GESTURE("Interacting with Lena", Area.TALKING),
        CAR("Your car", Area.TALKING),
        NOTIFICATIONS("Notifications", Area.DEVICE), PHONE("Widgets and tile", Area.DEVICE),
        QUICK("Quick prompts", Area.DEVICE), SCHEDULED("Scheduled prompts", Area.DEVICE), SCHEDULE("Scheduled prompt", Area.DEVICE),
        ALARMS("Alarms and timers", Area.DEVICE),
        LICENSES("Licenses", Area.ABOUT), DEVELOPMENT("Development", Area.ABOUT), UPDATES("Updates", Area.ABOUT);

        /**
         * Where back goes: a scheduled prompt to the list, Updates to Development (the hidden page behind
         * Software version), everything else to the main list.
         */
        val parent: Page?
            get() = when (this) {
                MAIN -> null
                SCHEDULE -> SCHEDULED
                UPDATES -> DEVELOPMENT
                else -> MAIN
            }

        val depth: Int get() = parent?.let { it.depth + 1 } ?: 0
    }

    /** The sections of the main list, in order; each row in them opens a page (or Android's settings). */
    private enum class Area(val title: String) {
        CONNECTIONS("Connections"), WALL("Wall display"), TALKING("Talking to Lena"),
        DEVICE("Device customization"), ABOUT("About"),
    }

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
        original = Prefs.load(this)
        enableEdgeToEdge()
        setContent { LenaTheme { Screen() } }
    }

    /** Things that follow from the settings (alarms, shortcuts, the widget), once you leave. */
    override fun onPause() {
        super.onPause()
        WidgetMoodWorker.sync(this)
        Alerts.sync(this)
        Schedules.rescheduleAll(this)
        Shortcuts.update(this)
        val app = applicationContext
        lifecycleScope.launch { runCatching { LenaWidget().updateAll(app) } }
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
                ACTION_CAMERAS -> Page.CAMERAS
                else -> Page.MAIN
            })
        }
        var editing by remember { mutableStateOf<String?>(null) }
        var query by remember { mutableStateOf("") } // Search settings; kept while you look at a result
        val notifications = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { }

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
            val wantsNotifications = n.schedules.any { it.enabled }
            if (wantsNotifications && Compat.asksForNotifications && !this@SettingsActivity.notificationsAllowed()) {
                notifications.launch(Manifest.permission.POST_NOTIFICATIONS)
            }
        }

        /** Back: up to the page this one belongs to, or out of Settings from the main list. */
        fun back() {
            page.parent?.let { page = it } ?: leave()
        }
        BackHandler { back() }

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
                            Page.HOME_ASSISTANT -> HomeAssistantPage(s, ::set) { page = it }
                            Page.AGENT -> AgentPage(s, ::set) { page = it }
                            Page.GESTURE -> GesturePage(s, ::set)
                            Page.CAR -> CarPage()
                            Page.LOOK_SOUND -> LookSoundPage(s, ::set)
                            Page.QUICK -> QuickPage(s, ::set)
                            Page.SCHEDULED -> ScheduledPage(s, ::set) { id -> editing = id; page = Page.SCHEDULE }
                            Page.SCHEDULE -> SchedulePage(s, editing, ::set) { page = Page.SCHEDULED }
                            Page.NOTIFICATIONS -> NotificationsPage(s, ::set)
                            Page.PHONE -> PhonePage(s, ::set)
                            Page.WALL_DASHBOARDS -> DashboardsPage(s, ::set) { page = it }
                            Page.WALL_IDLE -> IdlePage(s, ::set) { page = it }
                            Page.CAMERAS -> CamerasPage(s, ::set) { page = it }
                            Page.WAKE -> WakePage(s, ::set)
                            Page.ALARMS -> AlarmsPage()
                            Page.LICENSES -> LicensesPage()
                            Page.DEVELOPMENT -> DevelopmentPage(s, ::set) { page = it }
                            Page.UPDATES -> UpdatesPage()
                        }
                    }
                }
            }
        }
    }

    // ---- The list ---------------------------------------------------------------------------

    /**
     * The main list: a search box, then sections (Connections, Wall display, Talking to Lena, Device
     * customization, About). Every row says how it's set and opens its own page, or
     * Android's own setting for the three things only Android can change.
     */
    @Composable
    private fun Main(s: Settings, set: (Settings) -> Unit, query: String, onQuery: (String) -> Unit, open: (Page) -> Unit) {
        val house = hasHouse()
        SearchField(query, "Search settings") { onQuery(it) }
        if (query.isNotBlank()) {
            SearchResults(query, open)
            return
        }
        // Every address and sign-in at once, typed on a phone (the only practical way on a TV) and
        // confirmed here ([PhoneSetupActivity]); Settings shows what it saved when it comes back.
        val setup = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
            if (result.resultCode == RESULT_OK) set(Prefs.load(this@SettingsActivity))
        }
        Section(Area.CONNECTIONS.title) {
            Item(Icons.Outlined.QrCode2, "Set up from your phone", "Addresses and sign-ins, typed on your phone and saved here") {
                setup.launch(Intent(this@SettingsActivity, PhoneSetupActivity::class.java))
            }
            // How each server answered its last check ([Connections.state]); opening Settings checks
            // again if the last check is more than a minute old.
            val status by Connections.state.collectAsState()
            LaunchedEffect(Unit) { Connections.ensure(this@SettingsActivity) }
            Item(Icons.Outlined.Home, "Home Assistant", withStatus(if (house) host(s.haServer) ?: "Connected" else "Not connected", status[Server.HOME_ASSISTANT])) {
                open(Page.HOME_ASSISTANT)
            }
            Item(Icons.Outlined.Assistant, "Her agent", if (s.assistAgent.isEmpty()) "The one the Lena integration set up" else s.assistAgent) {
                open(Page.AGENT)
            }
            RefreshItem()
        }
        // On a TV, Lena is the wall display and nothing else: no widgets, no assistant gesture ([Tv]).
        val tv = remember { Tv.isTv(this@SettingsActivity) }
        Section(Area.WALL.title) {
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
            Item(Icons.Outlined.PhotoAlbum, "Screensaver", idleLabel(s)) { open(Page.WALL_IDLE) }
            Item(Icons.Outlined.Dashboard, "Dashboards",
                if (house) s.dashboards.joinToString(", ") { it.name.ifBlank { it.path } } else "Needs Home Assistant") {
                open(if (house) Page.WALL_DASHBOARDS else Page.HOME_ASSISTANT)
            }
            Item(Icons.Outlined.Videocam, "Cameras", if (!s.cameras.on) "Off" else if (house) "On: ${s.cameras.view.label}" else "Needs Home Assistant") {
                open(Page.CAMERAS)
            }
        }
        Section(Area.TALKING.title) {
            val assistant = remember { isDigitalAssistant() }
            // A TV's voice button belongs to Google Assistant; on a TV, hold OK on the remote instead.
            if (!tv) Item(Icons.Outlined.Assistant, "Make Lena your digital assistant",
                if (assistant) "She is: the assistant gesture opens her" else "So the assistant gesture opens her",
                trailing = { OpenInAndroid() }) { openAssistantSettings() }
            Item(Icons.Outlined.Hearing, "Wake word", wakeLabel(s)) { open(Page.WAKE) }
            Item(Icons.Outlined.RecordVoiceOver, "How she looks and sounds", "${s.askStyle.label} · ${voiceLabel(s)}") { open(Page.LOOK_SOUND) }
            Item(Icons.Outlined.TouchApp, "Interacting with Lena", gestureLabel(s.assist) + if (s.lockScreen) " · on the lock screen" else "") {
                open(Page.GESTURE)
            }
            if (hasCarPage()) Item(Icons.Outlined.DirectionsCar, "Your car", Car.chosen(this@SettingsActivity)?.let { "Answers the voice button of ${it.name}" }
                ?: "Talk to her with the car's voice button") { open(Page.CAR) }
            Item(Icons.Outlined.Psychology, "What she remembers", if (house) "Fix, forget or add a memory" else "Needs Home Assistant") {
                if (house) startActivity(Intent(this@SettingsActivity, MemoryActivity::class.java)) else open(Page.HOME_ASSISTANT)
            }
            Item(Icons.Outlined.RecordVoiceOver, "Who's talking", if (house) "Teach her your voice, or have it forgotten" else "Needs Home Assistant") {
                if (house) startActivity(Intent(this@SettingsActivity, VoicesActivity::class.java)) else open(Page.HOME_ASSISTANT)
            }
        }
        Section(Area.DEVICE.title) {
            Item(Icons.Outlined.Notifications, "Notifications", notificationsLabel(s)) { open(Page.NOTIFICATIONS) }
            if (!tv) Item(Icons.Outlined.Widgets, "Widgets and tile", if (s.widgetMood) "Widget shows her mood" else "Talk to Lena from the home screen or the shade") {
                open(Page.PHONE)
            }
            Item(Icons.Outlined.Bolt, "Quick prompts", count(s.quickPrompts.size, "prompt", "None yet")) { open(Page.QUICK) }
            Item(Icons.Outlined.Schedule, "Scheduled prompts",
                if (s.schedules.isEmpty()) "None yet" else s.schedules.filter { it.enabled }.joinToString(", ") { it.title }.ifBlank { "All paused" }) {
                open(Page.SCHEDULED)
            }
            val countdowns by Timers.items(this@SettingsActivity).collectAsState()
            Item(Icons.Outlined.Alarm, "Alarms and timers", countdowns.orEmpty().let { list ->
                if (list.isEmpty()) "None set" else list.joinToString(", ") { it.name(this@SettingsActivity) }
            }) { open(Page.ALARMS) }
        }
        Section(Area.ABOUT.title) {
            // Opens the Development page (Updates, Logs, Return to defaults), which has no row of its own.
            Row(
                verticalAlignment = Alignment.CenterVertically,
                modifier = rowModifier().clickable { open(Page.DEVELOPMENT) }.padding(horizontal = 20.dp, vertical = 16.dp),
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
                    CountdownKind.ALARM -> "Rings ${Timers.day(item.at)}"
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
        AlarmVolumeItem()
        Footnote("Or ask her: “set a 10 minute pasta timer”, “wake me up at 6:30”, “how long is left?”, “pause the timer”, “cancel my alarm”, " +
            "“make the alarms quieter”. " +
            "They ring on this device with the alarm sound, even while it sleeps, and show on the dashboards and the screensaver. " +
            "Say “stop” or tap Stop when one rings; an alarm can snooze for 10 minutes.")
    }

    /**
     * How loud alarms and timers ring ([AlarmVolume]), for a display whose own volume is hard to reach. It's
     * Android's setting, so it's read again whenever this page comes back.
     */
    @Composable
    private fun AlarmVolumeItem() {
        val levels = remember { AlarmVolume.levels(this) }
        if (levels.isEmpty()) return // fixed, as on some TV boxes
        var level by remember { mutableStateOf(AlarmVolume.level(this)) }
        OnResume { level = AlarmVolume.level(this) }
        Group {
            PickItem(Icons.AutoMirrored.Outlined.VolumeUp, "Alarm volume", (levels + level).distinct().sorted().map { it to "$it%" }, level) {
                level = AlarmVolume.set(this@SettingsActivity, it) ?: level
            }
        }
        Footnote(if (Tv.isTv(this)) "On a TV this is the volume of everything on it."
            else "This is ${Tv.thisDevice(this)}'s own alarm volume, so other clock apps here follow it too.")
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
                set(Prefs.defaultsKeeping(s))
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
            Item(Icons.Outlined.SettingsBackupRestore, "Return to defaults", "Timings, wake word options, look and feel; keeps your connections") {
                resetting = true
            }
        }
        OptimizeMemory()
    }

    /**
     * Optimize memory: runs Lena's memory tidy now (combining, clarifying and retiring lines, as she does by
     * herself every week), to try it or to run it early, and shows what changed, with Undo.
     */
    @Composable
    private fun OptimizeMemory() {
        val ha = remember { HomeAssistant.from(this) } ?: return
        val scope = rememberCoroutineScope()
        var working by remember { mutableStateOf(false) }
        var result by remember { mutableStateOf<Pair<String, Boolean>?>(null) } // what happened, and whether Undo applies
        result?.let { (text, canUndo) ->
            AlertDialog(
                onDismissRequest = { result = null },
                title = { Text("Her memory") },
                text = { Text(text, modifier = Modifier.verticalScroll(rememberScrollState())) },
                confirmButton = { TextButton(onClick = { result = null }) { Text("OK") } },
                dismissButton = if (!canUndo) null else {
                    {
                        TextButton(onClick = {
                            result = null
                            scope.launch {
                                result = try {
                                    ha.undoMemoryTidy()
                                    "Back as it was before the tidy." to false
                                } catch (e: HaHttpException) {
                                    (e.detail ?: "Couldn't undo it.") to false
                                } catch (e: Exception) {
                                    "Couldn't reach Home Assistant." to false
                                }
                            }
                        }) { Text("Undo") }
                    }
                },
            )
        }
        Group {
            Item(Icons.Outlined.AutoFixHigh, "Optimize memory",
                if (working) "Optimizing… her model can take a minute" else "Tidy her memory now instead of waiting for her weekly tidy") {
                if (working) return@Item
                working = true
                scope.launch {
                    result = try {
                        val (changed, summary) = ha.tidyMemory()
                        (if (changed) "She tidied her memory:\n\n$summary" else summary) to changed
                    } catch (e: HaHttpException) {
                        (e.detail ?: if (e.code == 400) "She couldn't tidy it this time." else
                            "Home Assistant doesn't know this yet: update the Lena integration.") to false
                    } catch (e: Exception) {
                        "Couldn't reach Home Assistant." to false
                    } finally {
                        working = false
                    }
                }
            }
        }
        Footnote("Optimize memory asks her model (Home Assistant's AI Task) to combine lines about the same thing, make vague ones " +
            "clear and tick off outdated ones. You'll see exactly what changed, and Undo puts it back.")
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
                    "Timings, the wake word's options, how she looks and sounds, notifications and the screensaver's " +
                        "options go back to how a new install starts.\n\nKept: your Home Assistant connection and her agent, " +
                        "your dashboards, the screensaver's album, your car, whether she listens for her name, and your quick and " +
                        "scheduled prompts."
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

    /**
     * Refresh all connections: checks Home Assistant again ([Connections.ensure], which also updates its
     * row) and says how it answered, and has the dashboards reload their pages when you go back to them. (It replaces the reload buttons that were in the menu and on the wall display.)
     */
    @Composable
    private fun RefreshItem() {
        val scope = rememberCoroutineScope()
        var result by remember { mutableStateOf<String?>(null) }
        Item(Icons.Outlined.Refresh, "Refresh all connections", result ?: "Checks Home Assistant and reloads your dashboards") {
            Refresh.request()
            result = "Checking…"
            scope.launch {
                val c = this@SettingsActivity
                if (!Connections.online(c)) {
                    result = "No network · pages reload when you go back"
                    return@launch
                }
                Connections.ensure(c, fresherThanMs = 0)
                val status = Connections.state.value
                val house = when {
                    HomeAssistant.from(c) == null -> "No Home Assistant"
                    status[Server.HOME_ASSISTANT]?.ok == true -> "Home Assistant connected"
                    else -> "Home Assistant unreachable"
                }
                result = listOf(house, "pages reload when you go back").joinToString(" · ")
            }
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
            Findable("Set up from your phone", "qr code phone scan type password token address sign in remote keyboard", null, Area.CONNECTIONS) {
                startActivity(Intent(this, PhoneSetupActivity::class.java))
            },
            Findable("Cameras", "camera cameras security unifi protect doorbell motion spotlight rotate cctv video live", Page.CAMERAS),
            Findable("Her agent", "home assistant assist conversation agent ollama voice assistant answers through model", Page.AGENT),
            Findable("What she remembers", "memory memories remember forget facts notes", null, Area.TALKING) {
                startActivity(Intent(this, MemoryActivity::class.java))
            },
            Findable("Who's talking", "voice voices recognize recognise know people person family speaker teach learn forget voiceprint", null, Area.TALKING) {
                startActivity(Intent(this, VoicesActivity::class.java))
            },
            Findable("Refresh all connections", "reload refresh reconnect check server page dashboard", null, Area.CONNECTIONS) {
                Refresh.request()
                Toast.makeText(this, "Your dashboards reload when you go back to them", Toast.LENGTH_SHORT).show()
            },
            Findable("Make it this device's home screen", "home app launcher dashboard mode full screen kiosk tablet", null, Area.WALL, ::openHomeSettings),
            Findable("Make it this device's screensaver", "android screen saver dream charging daydream", null, Area.WALL, ::openDreamSettings),
            Findable("Screensaver", "idle dim timeout sleep when no one's around", Page.WALL_IDLE),
            Findable("Photo frame", "photos album immich slideshow pictures shuffle transition fit crop faces", Page.WALL_IDLE),
            Findable("Her clock", "clock night dim time weather", Page.WALL_IDLE),
            Findable("Motion sensor", "presence wake up binary_sensor motion", Page.WALL_IDLE),
            Findable("Speaking first", "briefing morning greeting motion proactive announce alert", Page.WALL_IDLE),
            Findable("Speak through", "speaker tts voice media player sonos echo home assistant speaker", Page.HOME_ASSISTANT),
            Findable("Adjust her volume", "volume quiet loud noise morning night", Page.LOOK_SOUND),
            Findable("Dashboards", "lovelace path tabs home assistant views wall display", Page.WALL_DASHBOARDS),
            Findable("Make Lena your digital assistant", "default assistant power button corner swipe gesture", null, Area.TALKING, ::openAssistantSettings),
            Findable("Wake word", "hey lena jarvis listen name hotword sensitivity false starts always wall display", Page.WAKE),
            Findable("How she looks", "orb sheet glow bar island subtitles style appearance ask overlay look", Page.LOOK_SOUND),
            Findable("Lena in 3D", "figure character model avatar animated fly", Page.LOOK_SOUND).takeIf { FigureShow.offered(this) },
            Findable("Hearing you", "speech-to-text stt microphone recognition on device whisper voice", Page.LOOK_SOUND),
            Findable("Her voice", "text-to-speech tts read aloud piper speak mute sounds", Page.LOOK_SOUND),
            Findable("Her voice follows her mood", "mood voice pitch speed", Page.LOOK_SOUND),
            Findable("Cutting in", "interrupt barge in talk over stop her", Page.LOOK_SOUND),
            Findable("Tune her to this room", "calibrate acoustics echo frame loud microphone hear measure adjust", null, Area.TALKING) { RoomActivity.open(this) },
            Findable("Keep listening", "follow-up continue conversation listen again mic", Page.LOOK_SOUND),
            Findable("The assistant gesture opens", "assistant gesture talk type interacting", Page.GESTURE),
            Findable("On the lock screen", "locked privacy unlock lockscreen", Page.GESTURE),
            Findable("Your car", "bluetooth steering wheel voice button headset hands-free drive driving android auto", Page.CAR),
            Findable("Show her things", "camera picture photo look see hold up plant", Page.GESTURE).takeIf { Showing.camera(this) != "none" },
            Findable("Alerts on ${Tv.thisDevice(this@SettingsActivity)}", "worried leak alarm house warning notify", Page.NOTIFICATIONS),
            Findable("Widget", "home screen launcher mood on widget", Page.PHONE),
            Findable("Quick Settings tile", "notification shade pull-down tile talk", Page.PHONE),
            Findable("Quick prompts", "shortcuts one tap chips widget prompts", Page.QUICK),
            Findable("Scheduled prompts", "briefing morning schedule repeat daily recurring automatic", Page.SCHEDULED),
            Findable("Alarms and timers", "alarm timer wake up countdown ring snooze kitchen clock", Page.ALARMS),
            Findable("Alarm volume", "alarm timer ring volume loud quiet sound", Page.ALARMS),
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
            val text = listOf(f.title, f.words, f.page?.title.orEmpty(), f.section?.title.orEmpty()).joinToString(" ").lowercase()
            words.all { it in text }
        }
        if (found.isEmpty()) {
            Footnote("Nothing matches. Try another word, like voice, photos or notifications.")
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

    /** Where a setting is, from the main list: "Wall display › Screensaver". */
    private fun where(f: Findable): String {
        val trail = generateSequence(f.page) { it.parent }.takeWhile { it != Page.MAIN }.toList().reversed().map { it.title }
        return (listOfNotNull(f.section?.title) + trail).distinct().joinToString(" › ")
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
     * can be given instead, at the bottom.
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

        var gitea by remember { mutableStateOf(Updates.giteaAddress(this)) }
        val from = UpdateSource.from(gitea)?.name ?: "Gitea"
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

        // Your own Gitea instead of GitHub: for when the project lives there and GitHub is its mirror, or
        // can't be reached. The same checks apply to what comes from it, so it can only be your own build.
        Section("Where updates come from") {
            FieldItem {
                val bad = gitea.isNotBlank() && UpdateSource.gitea(gitea) == null
                OutlinedTextField(
                    value = gitea,
                    onValueChange = {
                        gitea = it
                        Updates.setGiteaAddress(this@SettingsActivity, it)
                        // What was found on the other source no longer applies.
                        upd.release = null
                        upd.available = null
                        upd.status = null
                    },
                    label = { Text("Your Gitea (optional)") }, placeholder = { Text("https://gitea.example.com/you") },
                    isError = bad,
                    supportingText = {
                        Text(
                            when {
                                bad -> "Use your Gitea's https:// address and your account, or the repository's address"
                                gitea.isBlank() -> "Empty: Lena's releases on GitHub. Or your Gitea's address and account, if Lena's repository is there; it must be visible without signing in."
                                else -> "Releases from ${UpdateSource.gitea(gitea)?.page}. Empty it to go back to GitHub."
                            }
                        )
                    },
                    singleLine = true, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri), modifier = Modifier.fillMaxWidth(),
                )
            }
        }
    }

    /**
     * Home Assistant's address and token (kept encrypted), and a connection test that also checks for the
     * Lena integration. This phone's alerts are under Notifications.
     */
    @Composable
    private fun HomeAssistantPage(s: Settings, set: (Settings) -> Unit, open: (Page) -> Unit) {
        val scope = rememberCoroutineScope()
        var token by remember { mutableStateOf("") }
        var tokenSaved by remember { mutableStateOf(Secrets.has(this, Secrets.HA_TOKEN)) }
        var check by remember { mutableStateOf<String?>(null) }
        // Signing in from a phone (no typing on a TV) is Set up from your phone, the first item in Settings.
        Footnote("Optional. With the Lena integration in your Home Assistant, the app shows how she feels and lets you see and edit her memory.")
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
        Group {
            Item(Icons.Outlined.NotificationImportant, "Alerts on ${Tv.thisDevice(this@SettingsActivity)}", if (s.alerts) "On" else "Off") { open(Page.NOTIFICATIONS) }
            Item(Icons.Outlined.Dashboard, "Wall display dashboards", "Your dashboards on a tablet") { open(Page.WALL_DASHBOARDS) }
        }
        DisplayRoom(scope)
        Footnote("Home Assistant also gives the wall display its dashboards and photos.")
    }

    /**
     * This display in Home Assistant ([Room]): the room it's in (set in Home Assistant, on its device under
     * Lena) and where music plays when no room is named.
     */
    @Composable
    private fun DisplayRoom(scope: kotlinx.coroutines.CoroutineScope) {
        val room by Room.info(this).collectAsState()
        var all by remember { mutableStateOf<List<Speaker>>(emptyList()) }
        var voices by remember { mutableStateOf<List<Speaker>>(emptyList()) }
        var voiceSpeaker by remember { mutableStateOf(Room.voiceSpeaker(this)) }
        var voiceEngine by remember { mutableStateOf(Room.voiceEngine(this)) }
        LaunchedEffect(Unit) {
            Room.refresh(this@SettingsActivity, force = true)
            val ha = HomeAssistant.from(this@SettingsActivity)
            all = runCatching { ha?.speakers() }.getOrNull().orEmpty()
            voices = runCatching { ha?.voices() }.getOrNull().orEmpty()
        }
        val info = room ?: return
        Group {
            Item(Icons.Outlined.Place, "This display's room",
                info.area?.let { "${info.name} is in the $it" }
                    ?: "Not in a room yet. In Home Assistant, open “${info.name}” under the Lena integration and choose its area.") {
                scope.launch { Room.refresh(this@SettingsActivity, force = true) }
            }
            // Speak through: everything she says on a Home Assistant speaker instead of this device.
            val through = listOf("" to "This device") + (info.speakers + all).distinctBy { it.entityId }.map { it.entityId to it.name }
            PickItem(Icons.Outlined.RecordVoiceOver, "Speak through", through, voiceSpeaker,
                detail = { id -> if (id.isEmpty()) "Her own voice, on this device" else null }) {
                voiceSpeaker = it
                if (it.isNotEmpty() && voiceEngine.isEmpty()) voiceEngine = voices.firstOrNull()?.entityId.orEmpty()
                Room.chooseVoiceSpeaker(this@SettingsActivity, it, voiceEngine)
            }
            if (voiceSpeaker.isNotEmpty()) {
                PickItem(Icons.Outlined.GraphicEq, "Voice on that speaker", voices.map { it.entityId to it.name }, voiceEngine,
                    detail = { null }) {
                    voiceEngine = it
                    Room.chooseVoiceSpeaker(this@SettingsActivity, voiceSpeaker, it)
                }
            }
        }
        if (voiceSpeaker.isNotEmpty() && voices.isEmpty()) Footnote("Speak through needs a text-to-speech voice in Home Assistant (such as Piper): none was found.")
        Footnote("Like Home Assistant Voice: Assist hears which room you're in, so “turn on the lights” means this room's; " +
            "music plays here unless you name another room. " +
            "Announcements (the lena.announce action) are said here.")
    }

    /** What Lena tells you about: scheduled prompts' answers, and worries at home. */
    @Composable
    private fun NotificationsPage(s: Settings, set: (Settings) -> Unit) {
        Footnote("Scheduled prompts always notify you with their answer.")
        Group {
            SwitchItem(Icons.Outlined.NotificationImportant, "Alerts on ${Tv.thisDevice(this@SettingsActivity)}",
                "Checks every 15 minutes and tells you when she's worried about something at home. Needs Home Assistant.", s.alerts) {
                set(s.copy(alerts = it))
                if (it && Compat.asksForNotifications && !this@SettingsActivity.notificationsAllowed()) {
                    requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 2)
                }
            }
        }
        Footnote("For instant alerts, written by her, pick this phone under Tell these phones when she's worried in the Lena integration's Configure (needs the Home Assistant companion app). Use this switch on phones without it.")
        Group {
            Item(Icons.AutoMirrored.Outlined.OpenInNew, "Android's notification settings", "Sounds, and which kinds of notification show") {
                startActivity(Intent(AndroidSettings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(AndroidSettings.EXTRA_APP_PACKAGE, packageName))
            }
        }
    }

    /**
     * Her agent: which of Home Assistant's conversation agents she answers through. By default the one the
     * Lena integration's setup made (it carries her character); the agents are listed from Home Assistant
     * when the page opens.
     */
    @Composable
    private fun AgentPage(s: Settings, set: (Settings) -> Unit, open: (Page) -> Unit) {
        if (!hasHouse()) {
            Group { Item(Icons.Outlined.Home, "Home Assistant", "Not connected yet: its address and a token") { open(Page.HOME_ASSISTANT) } }
            return
        }
        // null while loading; empty when Home Assistant couldn't be asked.
        var agents by remember { mutableStateOf<List<AssistAgent>?>(null) }
        LaunchedEffect(Unit) {
            agents = runCatching { HomeAssistant.from(this@SettingsActivity)?.agents() }
                .onFailure { Logs.w("Settings", "Couldn't list Assist's conversation agents", it) }
                .getOrNull() ?: emptyList()
        }
        Group {
            val found = agents
            when {
                found == null -> Item(Icons.Outlined.SmartToy, "Conversation agent", "Looking in Home Assistant…") { }
                found.isEmpty() && s.assistAgent.isEmpty() ->
                    Item(Icons.Outlined.SmartToy, "Conversation agent", "The one the Lena integration set up (couldn't list the others)") { }
                else -> PickItem(
                    Icons.Outlined.SmartToy, "Conversation agent",
                    listOf("" to "Lena, from her integration") + found.map { it.id to it.name } +
                        // A saved agent that's gone (or couldn't be listed) still shows as picked.
                        listOfNotNull(s.assistAgent.takeIf { id -> id.isNotEmpty() && found.none { it.id == id } }?.let { it to it }),
                    s.assistAgent,
                    detail = { id -> if (id.isEmpty()) "The agent the Lena integration's setup made, with her character" else id },
                ) { set(s.copy(assistAgent = it)) }
            }
        }
        Footnote(
            "Everything that asks her goes to Home Assistant's Assist: talking to her (the assistant gesture, the wake word, " +
                "the tile, the widget and quick prompts) and scheduled prompts. Her character comes from the Lena integration, " +
                "so pick another agent only to try one out. Assist can switch things in your home, so from the lock screen it " +
                "waits until you unlock."
        )
    }

    /**
     * Interacting with Lena: what the assistant gesture opens, whether it works on the lock screen, and whether
     * she may look through this device's camera when you ask, with what each means for privacy.
     */
    @Composable
    private fun GesturePage(s: Settings, set: (Settings) -> Unit) {
        val scope = rememberCoroutineScope()
        val camera = remember { Showing.camera(this) != "none" }
        Group {
            PickItem(Icons.Outlined.TouchApp, "The assistant gesture opens", AssistAction.entries.map { it to gestureLabel(it) }, s.assist,
                detail = { gestureDetail(it) }) { set(s.copy(assist = it)) }
            SwitchItem(Icons.Outlined.Lock, "On the lock screen", "Talk to her without unlocking", s.lockScreen) { set(s.copy(lockScreen = it)) }
        }
        Footnote(
            "On the lock screen she starts a fresh conversation with your history hidden, and nothing opens until you unlock. " +
                "She's asked not to unlock, open or share anything personal, but that's an instruction, not a lock: anyone holding " +
                "your phone can talk to her. Leave it off if she controls locks, doors or alarms."
        )
        Footnote("For the gesture to open her at all, make Lena your digital assistant (Settings → Talking to Lena).")
        if (camera) {
            Group {
                SwitchItem(Icons.Outlined.PhotoCamera, "Show her things", "Ask about something you're holding, and she looks", s.showThings) {
                    set(s.copy(showThings = it))
                    scope.launch { DisplaySync.now(this@SettingsActivity) } // so she knows whether she may look
                    if (it && checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
                        requestPermissions(arrayOf(Manifest.permission.CAMERA), 3)
                    }
                }
            }
            Footnote(
                "The camera opens only when you ask her something she needs to see. It fills the screen, counts down, takes one " +
                    "picture and closes. The picture goes to your Home Assistant and your llama.cpp server, and isn't kept."
            )
        }
        if (Calls.possible(this)) {
            Group {
                SwitchItem(Icons.Outlined.Call, "Calls between rooms", "Talk with whoever's at another display", s.roomCalls) {
                    set(s.copy(roomCalls = it))
                    scope.launch { DisplaySync.now(this@SettingsActivity) } // so nobody calls it, or somebody can
                }
            }
            Footnote(
                (if (DashboardActivity.isWallDisplay(this)) "Other rooms can call this one. It rings, and the microphone opens only when someone here answers; " +
                    "it never answers by itself. " else "Only wall displays can be called, so ${Tv.thisDevice(this)} can call but never rings. ") +
                    "Your camera stays off until you turn it on. Calls go through your Home Assistant, and nothing of them is kept."
            )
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
     * How she looks and sounds: her look when you talk to her (with Try it), who hears you, who speaks,
     * whether her voice follows her mood, and when she listens again.
     */
    @Composable
    private fun LookSoundPage(s: Settings, set: (Settings) -> Unit) {
        Section("How she looks") {
            PickItem(Icons.Outlined.Palette, "Her look", AskStyle.entries.map { it to it.label }, s.askStyle, detail = { it.detail }) {
                set(s.copy(askStyle = it))
            }
            // Only once there's a model of her: until then nothing in Lena speaks of it (docs/development/Figure.md).
            if (FigureShow.offered(this@SettingsActivity)) {
                val detail = if (s.figure && FigureShow.gaveUp(this@SettingsActivity)) "Couldn't be shown on ${Tv.thisDevice(this@SettingsActivity)}. Logs says why."
                    else "Flies around the screen, and shows when she listens, thinks and talks"
                SwitchItem(Icons.Outlined.Face, "Lena in 3D", detail, s.figure) {
                    set(s.copy(figure = it))
                    FigureShow.switched(this@SettingsActivity, it)
                }
            }
            Item(Icons.Outlined.PlayArrow, "Try it", "Opens her the way your assistant gesture does") {
                startActivity(AskActivity.intent(this@SettingsActivity, talk = s.assist != AssistAction.TYPE))
            }
        }
        Footnote("Every look listens, answers and speaks the same way. The sheet is the only one that shows earlier turns; the others show what's happening now.")
        val phoneEar = PhoneEar.available(this) // read each time, so choosing On this phone again shows at once
        // On a TV, "this phone" is the TV's voice search: the one way to hear through the remote's microphone.
        val tv = Tv.isTv(this)
        Section("How she sounds") {
            val hasHa = s.haServer.isNotBlank()
            PickItem(Icons.Outlined.Hearing, "Hearing you",
                listOfNotNull(
                    if (hasHa) Hearing.HOME_ASSISTANT to "Home Assistant" else null,
                    Hearing.PHONE to if (tv) "The TV's voice search" else "On ${Tv.thisDevice(this@SettingsActivity)}",
                ), s.hearing,
                detail = {
                    when (it) {
                        Hearing.PHONE -> when {
                            !phoneEar -> "Not working on this device lately; another way is used."
                            tv -> "The TV's own speech recognition, which hears through the remote's microphone. Hold OK, or press the remote's search button if it has one."
                            else -> "Your words appear as you speak. The audio never leaves the phone."
                        }
                        Hearing.HOME_ASSISTANT -> "Home Assistant's speech-to-text, the one its voice assistants use (Whisper, Speech-to-Phrase, Cloud)" + if (tv) ". Needs a microphone plugged into the TV box; the remote's can't be used." else ""
                    }
                }) {
                // Choosing On this phone (again) gives a recognizer that wasn't answering another chance,
                // such as after putting back the speech packages a debloat removed.
                if (it == Hearing.PHONE) PhoneEar.trustAgain(this@SettingsActivity)
                set(s.copy(hearing = it))
            }
            if (hasHa && s.hearing == Hearing.HOME_ASSISTANT) {
                var engines by remember { mutableStateOf<List<Speaker>>(emptyList()) }
                var engine by remember { mutableStateOf(Room.sttEngine(this@SettingsActivity)) }
                LaunchedEffect(Unit) {
                    engines = runCatching { HomeAssistant.from(this@SettingsActivity)?.sttEngines() }.getOrNull().orEmpty()
                }
                PickItem(Icons.Outlined.GraphicEq, "Speech-to-text in Home Assistant",
                    listOf("" to "Its first one") + engines.map { it.entityId to it.name }, engine, detail = { null }) {
                    engine = it
                    Room.chooseSttEngine(this@SettingsActivity, it)
                }
            }
            PickItem(Icons.Outlined.RecordVoiceOver, "Her voice",
                listOfNotNull(
                    if (hasHa) Speaking.HOME_ASSISTANT to "Home Assistant's voice" else null,
                    Speaking.PHONE to "The phone's voice",
                    Speaking.OFF to "Don't read replies aloud",
                ),
                s.speaking,
                detail = {
                    when (it) {
                        Speaking.HOME_ASSISTANT -> "Home Assistant's text-to-speech (such as Piper), played on ${Tv.thisDevice(this@SettingsActivity)}"
                        Speaking.PHONE -> "Android's text-to-speech"
                        Speaking.OFF -> "Show them only"
                    }
                }) { set(s.copy(speaking = it)) }
            if (hasHa && s.speaking == Speaking.HOME_ASSISTANT && Room.voiceSpeaker(this@SettingsActivity).isEmpty()) {
                var voices by remember { mutableStateOf<List<Speaker>>(emptyList()) }
                var voice by remember { mutableStateOf(Room.voiceEngine(this@SettingsActivity)) }
                LaunchedEffect(Unit) {
                    voices = runCatching { HomeAssistant.from(this@SettingsActivity)?.voices() }.getOrNull().orEmpty()
                }
                PickItem(Icons.Outlined.GraphicEq, "Text-to-speech in Home Assistant",
                    listOf("" to "Its first one") + voices.map { it.entityId to it.name }, voice, detail = { null }) {
                    voice = it
                    Room.chooseVoiceSpeaker(this@SettingsActivity, "", it)
                }
            }
            SwitchItem(null, "Adjust her volume", "Quieter before 8 AM and after 10 PM, louder when the room is noisy (heard by the wake word)", s.autoVolume) {
                set(s.copy(autoVolume = it))
            }
            // The limits of every volume change she makes (Loudness); "this device's own" differs between a
            // TV box, where the volume is the TV's whole sound, and a phone or tablet.
            val ownQuietest = if (tv) Defaults.TV_QUIETEST_VOLUME else Defaults.QUIETEST_VOLUME
            val ownLoudest = if (tv) Defaults.TV_LOUDEST_VOLUME else Defaults.LOUDEST_VOLUME
            PickItem(null, "Her quietest",
                listOf<Pair<Int?, String>>(null to "This device's own ($ownQuietest%)") + listOf(0, 10, 20, 30, 40, 50, 60).map { it to "$it%" },
                s.quietestVolume,
                detail = { if (it == null) "She never speaks quieter, even early in the morning" else null }) {
                set(s.copy(quietestVolume = it))
            }
            PickItem(null, "Her loudest",
                listOf<Pair<Int?, String>>(null to "This device's own ($ownLoudest%)") + listOf(50, 60, 70, 80, 90, 100).map { it to "$it%" },
                s.loudestVolume,
                detail = { if (it == null) "She never speaks louder, even in a noisy room" else null }) {
                set(s.copy(loudestVolume = it))
            }
            SwitchItem(null, "Her voice follows her mood", "Slower when she's groggy, brighter when she's cheerful. Needs Home Assistant.", s.moodVoice) {
                set(s.copy(moodVoice = it))
            }
            PickItem(Icons.Outlined.Replay, "Keep listening",
                listOf(FollowUp.ALWAYS to "After every reply", FollowUp.QUESTIONS to "When she asks a question", FollowUp.OFF to "Off"), s.followUp,
                detail = {
                    when (it) {
                        FollowUp.ALWAYS -> "Talk back without tapping. Stays quiet if you say nothing."
                        FollowUp.QUESTIONS -> "Like Home Assistant's \"continue conversation\""
                        FollowUp.OFF -> "Tap the mic to talk again"
                    }
                }) { set(s.copy(followUp = it)) }
            PickItem(Icons.Outlined.RecordVoiceOver, "Cutting in",
                listOf(CuttingIn.NAME to "By saying her name", CuttingIn.TALKING to "By just talking", CuttingIn.OFF to "Off"), s.cuttingIn,
                detail = {
                    when (it) {
                        CuttingIn.NAME -> if (s.wakeWord) "Say \u201C${s.wakePhrase.label}\u201D and she stops to listen" else "Needs the wake word, which is off"
                        CuttingIn.TALKING -> "Talk over her and she stops. The TV or someone else talking can stop her too."
                        CuttingIn.OFF -> if (s.wakeWord) "Only \u201Cstop\u201D or a tap stops her" else "Only a tap stops her"
                    }
                }) { set(s.copy(cuttingIn = it)) }
            Item(Icons.Outlined.Tune, "Tune her to this room", RoomActivity.summary(this@SettingsActivity)) { RoomActivity.open(this@SettingsActivity) }
        }
    }

    /** Up to six one-tap prompts for the sheet, the widget and the app icon's menu. */
    @Composable
    private fun QuickPage(s: Settings, set: (Settings) -> Unit) {
        var newPrompt by remember { mutableStateOf("") }
        Footnote("One tap from the sheet, the widget and the app icon's long-press menu. Up to six.")
        if (s.quickPrompts.isNotEmpty()) Group {
            s.quickPrompts.forEachIndexed { i, p ->
                Row(verticalAlignment = Alignment.CenterVertically, modifier = rowModifier().padding(start = 20.dp, end = 8.dp, top = 4.dp, bottom = 4.dp)) {
                    Text(p, Modifier.weight(1f), style = MaterialTheme.typography.bodyLarge)
                    IconButton(onClick = { set(s.copy(quickPrompts = s.quickPrompts.filterIndexed { j, _ -> j != i })) }) {
                        Icon(Icons.Outlined.Delete, "Remove")
                    }
                }
            }
        }
        if (s.quickPrompts.size < 6) Group {
            FieldItem {
                OutlinedTextField(
                    value = newPrompt, onValueChange = { newPrompt = it },
                    placeholder = { Text("e.g. What's my day look like?") }, singleLine = true,
                    trailingIcon = {
                        IconButton(enabled = newPrompt.isNotBlank(), onClick = {
                            set(s.copy(quickPrompts = s.quickPrompts + newPrompt.trim()))
                            newPrompt = ""
                        }) { Icon(Icons.Outlined.Add, "Add") }
                    },
                    modifier = Modifier.fillMaxWidth(),
                )
            }
        }
    }

    /** Your scheduled prompts by name; tap one to change it. */
    @Composable
    private fun ScheduledPage(s: Settings, set: (Settings) -> Unit, open: (String) -> Unit) {
        Footnote("Lena asks these on her own, through Assist, and notifies you with the answer.")
        if (s.schedules.isNotEmpty()) Group {
            s.schedules.forEach { sch ->
                Item(Icons.Outlined.Schedule, sch.title, scheduleSummary(sch),
                    trailing = {
                        Switch(checked = sch.enabled, modifier = Modifier.padding(end = 12.dp), onCheckedChange = { on ->
                            set(s.copy(schedules = s.schedules.map { if (it.id == sch.id) it.copy(enabled = on) else it }))
                        })
                    },
                ) { open(sch.id) }
            }
        }
        Group {
            Item(Icons.Outlined.Add, "Add a scheduled prompt", null) {
                val n = Schedule(name = "Morning briefing", prompt = "Give me my morning briefing.")
                set(s.copy(schedules = s.schedules + n))
                open(n.id)
            }
        }
    }

    /** One scheduled prompt: its name, what she's asked, and when. */
    @Composable
    private fun SchedulePage(s: Settings, id: String?, set: (Settings) -> Unit, done: () -> Unit) {
        val sch = s.schedules.firstOrNull { it.id == id } ?: run { Footnote("That scheduled prompt was removed."); return }
        /** Saves a change to this one scheduled prompt. */
        fun put(n: Schedule) = set(s.copy(schedules = s.schedules.map { if (it.id == sch.id) n else it }))
        Group {
            FieldItem {
                OutlinedTextField(value = sch.name, onValueChange = { put(sch.copy(name = it)) }, label = { Text("Name") },
                    placeholder = { Text("e.g. Morning briefing") }, singleLine = true, modifier = Modifier.fillMaxWidth())
            }
            FieldItem {
                OutlinedTextField(value = sch.prompt, onValueChange = { put(sch.copy(prompt = it)) }, label = { Text("What she's asked") },
                    minLines = 2, modifier = Modifier.fillMaxWidth())
            }
            SwitchItem(null, "On", if (sch.enabled) Schedules.next(sch)?.let { "Next: " + nextLabel(it) } ?: "Won't run again" else "Paused", sch.enabled) {
                put(sch.copy(enabled = it))
            }
        }

        Section("When") {
            Item(Icons.Outlined.Timer, if (sch.repeat == Repeat.HOURS) "Starting at" else "Time", timeLabel(sch.hour, sch.minute)) {
                TimePickerDialog(this@SettingsActivity, { _, h, m -> put(sch.copy(hour = h, minute = m)) },
                    sch.hour, sch.minute, DateFormat.is24HourFormat(this@SettingsActivity)).show()
            }
            PickItem(Icons.Outlined.Schedule, "Repeats", Repeat.entries.map { it to it.label }, sch.repeat) {
                put(sch.copy(repeat = it, date = if (it == Repeat.ONCE && sch.date == 0L) java.time.LocalDate.now().toEpochDay() else sch.date))
            }
            when (sch.repeat) {
                Repeat.DAYS -> FieldItem {
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.fillMaxWidth()) {
                        java.time.DayOfWeek.entries.forEach { d ->
                            val on = d.value in sch.days
                            FilterChip(
                                selected = on,
                                onClick = { put(sch.copy(days = if (on) sch.days - d.value else sch.days + d.value)) },
                                label = { Text(d.getDisplayName(java.time.format.TextStyle.NARROW, androidx.compose.ui.platform.LocalConfiguration.current.locales[0])) },
                                modifier = Modifier.weight(1f),
                            )
                        }
                    }
                }
                Repeat.HOURS -> PickItem(null, "Every", listOf(1, 2, 3, 4, 6, 8, 12).map { it to if (it == 1) "Hour, until midnight" else "$it hours, until midnight" },
                    sch.everyHours) { put(sch.copy(everyHours = it)) }
                Repeat.MONTHLY -> PickItem(null, "On the", (1..31).map { it to if (it >= 29) "${ordinal(it)} (or the month's last day)" else ordinal(it) },
                    sch.dayOfMonth) { put(sch.copy(dayOfMonth = it)) }
                Repeat.ONCE -> {
                    val day = if (sch.date > 0) java.time.LocalDate.ofEpochDay(sch.date) else java.time.LocalDate.now()
                    Item(null, "On", java.time.format.DateTimeFormatter.ofLocalizedDate(java.time.format.FormatStyle.LONG).format(day)) {
                        android.app.DatePickerDialog(this@SettingsActivity, { _, y, m, d ->
                            put(sch.copy(date = java.time.LocalDate.of(y, m + 1, d).toEpochDay()))
                        }, day.year, day.monthValue - 1, day.dayOfMonth).show()
                    }
                }
                else -> Unit
            }
        }

        Group {
            Item(Icons.Outlined.PlayArrow, "Run it now", "Asks her straight away and notifies you with the answer") {
                PromptWorker.enqueue(this@SettingsActivity, sch.id)
                Toast.makeText(this@SettingsActivity, "Asked. The answer comes as a notification.", Toast.LENGTH_SHORT).show()
            }
            Item(Icons.Outlined.Delete, "Delete", null) {
                set(s.copy(schedules = s.schedules.filter { it.id != sch.id }))
                done()
            }
        }
    }

    /** 1st, 2nd, 3rd, 4th, 11th, 12th, 13th, 21st… */
    private fun ordinal(n: Int) = "$n" + if (n in 11..13) "th" else when (n % 10) { 1 -> "st"; 2 -> "nd"; 3 -> "rd"; else -> "th" }

    /** "7:00 AM on weekdays" */
    private fun scheduleSummary(sch: Schedule): String {
        val time = timeLabel(sch.hour, sch.minute)
        val days = java.time.DayOfWeek.entries.filter { it.value in sch.days }
            .joinToString(" ") { it.getDisplayName(java.time.format.TextStyle.SHORT, java.util.Locale.getDefault()) }
        val whenText = when (sch.repeat) {
            Repeat.DAILY -> "$time every day"
            Repeat.WEEKDAYS -> "$time on weekdays"
            Repeat.WEEKENDS -> "$time at weekends"
            Repeat.DAYS -> "$time · ${days.ifBlank { "no days picked" }}"
            Repeat.HOURS -> "Every ${if (sch.everyHours == 1) "hour" else "${sch.everyHours} hours"} from $time"
            Repeat.MONTHLY -> "$time on the ${ordinal(sch.dayOfMonth)} of each month"
            Repeat.ONCE -> "Once, " + (if (sch.date > 0) java.time.format.DateTimeFormatter.ofLocalizedDate(java.time.format.FormatStyle.MEDIUM)
                .format(java.time.LocalDate.ofEpochDay(sch.date)) else "date not set") + " at $time"
        }
        return whenText
    }

    /** When a scheduled prompt runs next, in the phone's 12- or 24-hour style. */
    private fun nextLabel(millis: Long): String =
        DateFormat.format(if (DateFormat.is24HourFormat(this)) "EEE, MMM d, HH:mm" else "EEE, MMM d, h:mm a", millis).toString()

    /** The widget and the Quick Settings tile. */
    @Composable
    private fun PhonePage(s: Settings, set: (Settings) -> Unit) {
        Group {
            SwitchItem(null, "Her mood on the widget", "Updated every half hour. Only the mood, never the reasons. Needs Home Assistant.", s.widgetMood) {
                set(s.copy(widgetMood = it))
            }
        }
        Group {
            Item(Icons.AutoMirrored.Outlined.AddToHomeScreen, "Add the widget", "Talk, type and your quick prompts") { addWidget() }
            // Android 13 can add it from here; before that, Quick Settings' own edit button adds it.
            if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.TIRAMISU) {
                Item(Icons.Outlined.TouchApp, "Add the Quick Settings tile", "Talk to Lena from the notification shade") { addTile() }
            }
        }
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

    private val screenSaverDelays = listOf(30, 60, 120, 300, 600, 900, 1800, 3600, 0)

    /** The dashboards it shows, as tabs. */
    @Composable
    private fun DashboardsPage(s: Settings, set: (Settings) -> Unit, open: (Page) -> Unit) {
        if (!hasHouse()) {
            Group { Item(Icons.Outlined.Home, "Home Assistant", "Not connected yet: its address and a token") { open(Page.HOME_ASSISTANT) } }
            return
        }
        Footnote("Each one is a tab across the top. The path is what comes after your Home Assistant's address, like lovelace or dashboard-floorplan/0.")
        Group {
            s.dashboards.forEachIndexed { i, d ->
                FieldItem {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinedTextField(
                            value = d.name, onValueChange = { v -> set(s.copy(dashboards = s.dashboards.mapIndexed { j, o -> if (j == i) o.copy(name = v) else o })) },
                            label = { Text("Name") }, singleLine = true, modifier = Modifier.weight(0.4f),
                        )
                        OutlinedTextField(
                            value = d.path, onValueChange = { v -> set(s.copy(dashboards = s.dashboards.mapIndexed { j, o -> if (j == i) o.copy(path = v.trim()) else o })) },
                            label = { Text("Path") }, singleLine = true, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
                            modifier = Modifier.weight(0.6f),
                        )
                        if (s.dashboards.size > 1) IconButton(onClick = { set(s.copy(dashboards = s.dashboards.filterIndexed { j, _ -> j != i })) }) {
                            Icon(Icons.Outlined.Delete, "Remove")
                        }
                    }
                }
            }
            Item(Icons.Outlined.Add, "Add a dashboard", null) { set(s.copy(dashboards = s.dashboards + Dashboard("", ""))) }
        }
        Footnote("Home Assistant's own header is replaced by Lena's bar: Home Assistant's menu (back is the back gesture), the time and the weather, the dashboard's views as tabs, how she feels (tap to talk), and buttons to reload, for your other apps and for settings. With more than one dashboard here, a dashboards button switches between them. When she's worried about something at home the bar turns into a banner saying what's wrong, with Snooze to put it off for a while (people working on the house, coming and going); while it's snoozed, the bar shows it counting down beside the timers, and a tap brings it back. Editing a dashboard brings Home Assistant's header back while you edit.")
    }

    /**
     * Cameras: camera mode on this device ([CameraActivity]). Off unless switched on; then which of your Home
     * Assistant's cameras it may show, each one's motion sensor, and how it shows them. Cameras run only
     * while camera mode is open: nothing here watches them in the background.
     */
    @Composable
    private fun CamerasPage(s: Settings, set: (Settings) -> Unit, open: (Page) -> Unit) {
        val cams = s.cameras
        fun put(n: CameraSettings) = set(s.copy(cameras = n))
        Footnote("Your Home Assistant's cameras on ${Tv.thisDevice(this@SettingsActivity)}: a grid of still pictures, or one live. They run only while camera mode is open.")
        Group {
            SwitchItem(Icons.Outlined.Videocam, "Camera mode", if (cams.on) "On ${Tv.thisDevice(this@SettingsActivity)}" else "Off: no cameras here", cams.on) {
                put(cams.copy(on = it))
            }
        }
        if (!cams.on) return
        if (!hasHouse()) {
            Group { Item(Icons.Outlined.Home, "Home Assistant", "Needs Home Assistant: its address and a token") { open(Page.HOME_ASSISTANT) } }
            return
        }
        Group { Item(Icons.Outlined.Videocam, "Open camera mode", if (Tv.isTv(this@SettingsActivity)) "Also from its card on the TV home, or \"show the cameras\"" else "Also from the wall display's bar, or \"show the cameras\"") { Cameras.open(this@SettingsActivity) } }

        SectionTitle("Cameras on ${Tv.thisDevice(this@SettingsActivity)}")
        var found by remember { mutableStateOf<List<FoundCamera>?>(null) }
        var problem by remember { mutableStateOf<String?>(null) }
        var included by remember { mutableStateOf(Cameras.included(this)) }
        LaunchedEffect(Unit) {
            try {
                val socket = withContext(Dispatchers.IO) { HaSocket.open(this@SettingsActivity) }
                try {
                    found = Cameras.find(socket)
                } finally {
                    socket.close()
                }
            } catch (e: Exception) {
                problem = "Couldn't list Home Assistant's cameras: ${e.message}"
            }
        }
        val list = found
        Group {
            when {
                problem != null -> Item(null, "Cameras", problem) {}
                list == null -> Item(null, "Looking in Home Assistant…", null) {}
                list.isEmpty() -> Item(null, "No cameras", "Home Assistant has no camera entities") {}
                else -> list.forEach { camera ->
                    val on = camera.id in included
                    val triggers = CameraFinder.triggers(camera, cams.motion, Cameras.chosenSensor(this@SettingsActivity, camera.id))
                    SwitchItem(null, camera.name, if (!on) "Not shown here" else if (triggers.isEmpty()) "Motion: none" else "Motion: " + triggers.joinToString(", "), on) {
                        included = if (it) included + camera.id else included - camera.id
                        Cameras.setIncluded(this@SettingsActivity, included)
                    }
                    if (on && camera.sensors.isNotEmpty()) {
                        var chosen by remember(camera.id) { mutableStateOf(Cameras.chosenSensor(this@SettingsActivity, camera.id)) }
                        PickItem(null, "${camera.name}: its motion sensor",
                            listOf<Pair<String?, String>>(null to "Found on its device", "" to "None") + camera.sensors.map { it to it },
                            chosen) {
                            chosen = it
                            Cameras.chooseSensor(this@SettingsActivity, camera.id, it)
                        }
                    }
                }
            }
        }

        SectionTitle("How it shows them")
        Group {
            PickItem(null, "Show at first", CameraView.entries.map { it to it.label }, cams.view, detail = { it.detail }) { put(cams.copy(view = it)) }
            PickItem(null, "What counts as motion", MotionKind.entries.map { it to it.label }, cams.motion) { put(cams.copy(motion = it)) }
            PickItem(null, "Take turns every", listOf(5, 10, 20, 30).map { it to "$it seconds" }, cams.rotateSeconds) { put(cams.copy(rotateSeconds = it)) }
            PickItem(null, "Stay on motion for", listOf(15 to "15 seconds", 30 to "30 seconds", 60 to "1 minute"), cams.holdSeconds) {
                put(cams.copy(holdSeconds = it))
            }
            SwitchItem(null, "Sound", if (cams.sound) "The camera in the spotlight, when it has sound" else "Off: always muted", cams.sound) {
                put(cams.copy(sound = it))
            }
        }
        Footnote("UniFi Protect: turn on each camera's low resolution stream in Home Assistant (the camera's device page), so the grid's pictures come from it and the console isn't asked for full-size snapshots.")
    }

    /** What it shows when no one's using it, and what wakes it up. Also the screensaver. */
    @Composable
    private fun IdlePage(s: Settings, set: (Settings) -> Unit, open: (Page) -> Unit) {
        val sl = s.slides
        /** Saves a change to the photo frame's settings. */
        fun put(n: Slides) = set(s.copy(slides = n))
        var picking by remember { mutableStateOf(false) }
        val house = hasHouse()

        Footnote("When Lena is this device's home screen, the screen never goes dark, and after a while without a touch on any of Lena's screens (the dashboards, Her memory, Settings) this screensaver comes on. A touch on it shows the dashboard. Anywhere else Lena is a normal app that sleeps as usual. Android's own screensaver shows the same.")
        Group {
            PickItem(Icons.Outlined.Timer, "Screensaver after",
                screenSaverDelays.map { it to if (it == 0) "Never" else "${duration(it)} without a touch" }, s.dimSeconds) {
                set(s.copy(dimSeconds = it))
            }
        }

        SectionTitle("Show")
        SingleChoiceSegmentedButtonRow(Modifier.fillMaxWidth()) {
            SegmentedButton(selected = !sl.on, onClick = { put(sl.copy(on = false)) }, shape = SegmentedButtonDefaults.itemShape(0, 2)) {
                Text("Her clock")
            }
            SegmentedButton(
                selected = sl.on, enabled = house,
                onClick = { put(sl.copy(on = true)); if (sl.album.isBlank()) picking = true },
                shape = SegmentedButtonDefaults.itemShape(1, 2),
            ) { Text("Photo frame") }
        }
        if (!sl.on) {
            Footnote(if (house) "The time, the weather, how she feels and the last thing she said, on black. It drifts a little each minute so it doesn't burn in, and goes dim and warm at night."
                else "The time and the date on black. Connect Home Assistant for the weather, her mood and the photo frame.")
        } else {
            Group {
                Item(Icons.Outlined.PhotoAlbum, "Album", sl.albumName.ifBlank { "Choose one" }) { picking = true }
                PickItem(Icons.Outlined.Schedule, "Each photo for",
                    listOf(5 to "5 seconds", 10 to "10 seconds", 15 to "15 seconds", 30 to "30 seconds", 60 to "1 minute", 300 to "5 minutes"),
                    sl.seconds) { put(sl.copy(seconds = it)) }
                PickItem(Icons.Outlined.Animation, "Transition", SlideTransition.entries.map { it to it.label }, sl.transition) {
                    put(sl.copy(transition = it))
                }
            }
            Group {
                SwitchItem(null, "Shuffle", "Otherwise in the album's order", sl.shuffle) { put(sl.copy(shuffle = it)) }
                PickItem(Icons.Outlined.Crop, "Fit", Framing.entries.map { it to "${it.label}: ${it.detail}" }, sl.framing) { put(sl.copy(framing = it)) }
                SwitchItem(null, "Time and her mood on top", null, sl.overlay) { put(sl.copy(overlay = it)) }
                SwitchItem(null, "Her dim clock at night", "10 PM to 6 AM, and when she's drained, so it doesn't light up the room", sl.clockAtNight) {
                    put(sl.copy(clockAtNight = it))
                }
            }
            Footnote("Albums come from Home Assistant's media: Immich albums, people and favorites, your My media folders. Needs the Lena integration in Home Assistant.")
        }

        SectionTitle("Waking it up")
        Group {
            FieldItem {
                OutlinedTextField(
                    value = s.motionEntity, onValueChange = { set(s.copy(motionEntity = it)) },
                    label = { Text("Motion or presence sensor (optional)") },
                    placeholder = { Text("binary_sensor.hallway_motion") },
                    supportingText = { Text("Brings the dashboards back when it sees someone. Checked every few seconds while it's idle.") },
                    singleLine = true, modifier = Modifier.fillMaxWidth(),
                )
            }
        }
        Footnote("A touch always wakes it, and so does Lena being worried about something at home.")

        SectionTitle("Speaking first")
        var briefingSensor by remember { mutableStateOf(Room.briefingSensor(this)) }
        Group {
            FieldItem {
                OutlinedTextField(
                    value = briefingSensor,
                    onValueChange = { briefingSensor = it; Room.chooseBriefingSensor(this@SettingsActivity, it) },
                    label = { Text("Motion sensor for her briefing (optional)") },
                    placeholder = { Text("binary_sensor.kitchen_motion") },
                    supportingText = { Text("When it sees someone come in, she speaks first. It can be a different sensor from the one above, so the screen can stay a photo frame.") },
                    singleLine = true, modifier = Modifier.fillMaxWidth(),
                )
            }
        }
        Footnote("In the morning she gives a short briefing once (the weather, today's calendar, trash day, anything that needs " +
            "attention), and later in the day she mentions a worry at home once, the first time someone comes in after it starts. " +
            "Never more than one every half hour. Needs the Lena integration, and this display put in a room.")

        if (picking) AlbumPicker(
            onPick = { id, name ->
                picking = false
                put(sl.copy(album = id, albumName = name, on = true))
            },
            onDismiss = { picking = false; if (sl.album.isBlank()) put(sl.copy(on = false)) },
        )
    }

    /**
     * The wake word: on or off, a live test, which phrase, how sure she must be, and what to do about false
     * starts.
     */
    @Composable
    private fun WakePage(s: Settings, set: (Settings) -> Unit) {
        Footnote("Say her name to talk to her. It listens on this device only; nothing is recorded or sent until she hears her name.")
        Group {
            SwitchItem(Icons.Outlined.Hearing, "Listen for \u201C${s.wakePhrase.label}\u201D", null, s.wakeWord) {
                set(s.copy(wakeWord = it))
                if (it && checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
                    requestPermissions(arrayOf(Manifest.permission.RECORD_AUDIO), 3)
                }
            }
            PickItem(Icons.Outlined.Tv, "Listens", listOf(false to "Only on the wall display", true to "Whenever Lena is open"), s.wakeEverywhere,
                detail = {
                    if (it) "Also on her other screens. Stops when you leave Lena, and while a page uses the microphone."
                    else "While the dashboards or the screensaver are showing"
                }) { set(s.copy(wakeEverywhere = it)) }
            WakeTest(s.wakePhrase)
        }
        val there = remember { WakePhrase.entries.associateWith { WakeWord.available(this@SettingsActivity, it) } }
        Group {
            PickItem(Icons.Outlined.RecordVoiceOver, "Her name", WakePhrase.entries.map { it to it.label }, s.wakePhrase,
                detail = { if (there[it] == true) it.detail else "Not in this build" },
                enabled = { there[it] == true }) { set(s.copy(wakePhrase = it)) }
            PickItem(Icons.Outlined.Tune, "How sure she must be", WakeSensitivity.entries.map { it to it.label }, s.wakeSensitivity,
                detail = { it.detail }) { set(s.copy(wakeSensitivity = it)) }
        }
        Footnote("Started by mistake? “Hey Lena” is far less likely to be heard in ordinary talk or on TV than “Lena” on its own, and " +
            "Fewer false starts makes any of them stricter. She also ignores her name until she's been listening for a second, and when " +
            "a voice check says nobody's speaking (music, a jingle, a clatter). Each start is in Android's log (adb logcat) with how sure she was.")
        Footnote("Some phones don't let an app use the microphone from the screensaver; it then says so and you tap to talk.")
    }

    /** Listens for the wake word right here and shows how close each try gets. */
    @Composable
    private fun WakeTest(phrase: WakePhrase) {
        var on by remember { mutableStateOf(false) }
        var level by remember { mutableStateOf(0f) }
        var heard by remember { mutableStateOf(0) }
        val listener = remember {
            WakeListener(this, onHeard = { heard++; on = false }, onScore = { level = it }, relay = false)
        }
        DisposableEffect(Unit) { onDispose { listener.stop() } }
        Item(
            Icons.Outlined.GraphicEq,
            if (on) "Listening… say \u201C${phrase.label}\u201D" else "Try it",
            when {
                on -> "Tap to stop"
                heard > 0 -> "Heard you. Tap to try again."
                else -> "Checks the wake word hears you from where you'll be"
            },
            trailing = if (on) { { LinearProgressIndicator(progress = { level.coerceIn(0f, 1f) }, modifier = Modifier.width(72.dp).padding(end = 12.dp)) } } else null,
        ) {
            if (on) {
                listener.stop()
                on = false
            } else if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
                requestPermissions(arrayOf(Manifest.permission.RECORD_AUDIO), 3)
            } else {
                level = 0f
                on = listener.start()
            }
        }
    }

    // ---- Words for the list -----------------------------------------------------------------

    /** Just the host of an address, for the main list's summaries. */
    private fun host(address: String): String? = Uri.parse(address.trim()).host?.ifBlank { null }

    /** "3 prompts", "1 prompt", or the text for none. */
    private fun count(n: Int, noun: String, none: String) = if (n == 0) none else "$n $noun${if (n == 1) "" else "s"}"

    /** The name of each assistant-gesture choice. */
    private fun gestureLabel(a: AssistAction) = when (a) {
        AssistAction.ASK -> "Talk to Lena"
        AssistAction.TYPE -> "Type to Lena"
    }

    /** What each assistant-gesture choice does. */
    private fun gestureDetail(a: AssistAction) = when (a) {
        AssistAction.ASK -> "Listens straight away, over whatever you're doing"
        AssistAction.TYPE -> "The same sheet, with the keyboard"
    }

    /** The Notifications row's summary: which of the two are on. */
    private fun notificationsLabel(s: Settings): String = when {
        s.alerts -> "House alerts"
        else -> "Off"
    }

    /** The Screensaver row's summary: what it shows, and after how long. */
    private fun idleLabel(s: Settings): String =
        (if (s.slides.on && s.slides.albumName.isNotBlank()) "Photo frame: ${s.slides.albumName}" else "Her clock") +
            if (s.dimSeconds == 0) " · never on its own" else " · after ${duration(s.dimSeconds).lowercase()}"

    /** The Wake word row's summary: off, or her name and where she listens. */
    private fun wakeLabel(s: Settings): String =
        if (!s.wakeWord) "Off"
        else "\u201C${s.wakePhrase.label}\u201D · " + if (s.wakeEverywhere) "whenever Lena is open" else "on the wall display"

    /** The Voice part of a summary: who listens, who speaks, and whether it follows her mood. */
    private fun voiceLabel(s: Settings): String {
        val ear = when (s.hearing) {
            Hearing.PHONE -> "Phone listens"
            Hearing.HOME_ASSISTANT -> "Home Assistant listens"
        }
        val mouth = when (s.speaking) {
            Speaking.HOME_ASSISTANT -> "Home Assistant's voice"
            Speaking.PHONE -> "phone voice"
            Speaking.OFF -> "replies not read aloud"
        }
        return "$ear · $mouth" + if (s.moodVoice) " · follows her mood" else ""
    }

    /** A time in the phone's 12- or 24-hour style. */
    private fun timeLabel(h: Int, m: Int): String =
        if (DateFormat.is24HourFormat(this)) "%02d:%02d".format(h, m)
        else "%d:%02d %s".format(if (h % 12 == 0) 12 else h % 12, m, if (h < 12) "AM" else "PM")

    /** Asks Android to add the Talk to Lena tile to Quick Settings; Android shows its own confirmation (Android 13). */
    @androidx.annotation.RequiresApi(android.os.Build.VERSION_CODES.TIRAMISU)
    private fun addTile() {
        getSystemService(StatusBarManager::class.java).requestAddTileService(
            ComponentName(this, LenaTile::class.java),
            getString(R.string.tile_label),
            PlatformIcon.createWithResource(this, R.drawable.ic_glyph_talk),
            mainExecutor,
        ) { }
    }

    /** Asks the launcher to place Lena's widget, where the launcher supports that. */
    private fun addWidget() {
        val manager = getSystemService(AppWidgetManager::class.java)
        if (manager.isRequestPinAppWidgetSupported) {
            manager.requestPinAppWidget(ComponentName(this, LenaWidgetReceiver::class.java), null, null)
        }
    }
}
