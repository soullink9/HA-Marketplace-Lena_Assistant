package io.github.soullink9.lena

import android.app.Notification
import android.app.NotificationManager
import android.content.Context
import android.os.SystemClock
import androidx.activity.ComponentActivity
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import java.time.LocalDate
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.async
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import org.json.JSONArray
import org.json.JSONObject

/**
 * This display and the Lena integration keeping each other up to date: what she's been asked to do here
 * by her tools (timers, alarms, reminders, the volume, announcements from another room or from
 * lena.announce), and what's set here, so she can say how long is left or cancel the right one.
 *
 * A wall display syncs every few seconds while one of Lena's screens is showing ([watch]); any device
 * syncs right after each answer ([now]), which is when her tools have just run.
 *
 * On a wall display it also watches the room's sensors ([Doorway]): someone walking in brings the dashboards back
 * from the screensaver, and asks the integration whether there's something to say (the morning's briefing, a worry not
 * yet mentioned here), and she says it. What's set for every display comes along with each sync ([SharedSettings]).
 */
object DisplaySync {
    private const val PREFS = "lena_room"
    private const val POLL_MS = 3_000L
    private const val AFTER_FAILURE_MS = 30_000L
    private const val NOTIFICATION = 7101
    private val lock = Mutex()

    /**
     * While [a] is showing on a wall display (the home screen, or a TV: [DashboardActivity.isWallDisplay]):
     * syncs every few seconds and watches the room's sensors. [onWalkIn]: someone walked in, on a display whose screen
     * is to wake for them. Without [doorway] it leaves the sensors alone: she doesn't speak first over a camera someone
     * is watching.
     */
    fun watch(a: ComponentActivity, from: AskActivity.From? = null, doorway: Boolean = true, onWalkIn: () -> Unit = {}) {
        a.lifecycleScope.launch {
            a.repeatOnLifecycle(Lifecycle.State.RESUMED) {
                if (!DashboardActivity.isWallDisplay(a)) return@repeatOnLifecycle
                // A change in what it's doing (listening, thinking, speaking) is reported at once, not at the
                // next poll, so a light following its Assist satellite keeps up with her.
                val changed = Channel<Unit>(Channel.CONFLATED)
                val stop = DisplayPhase.listen { changed.trySend(Unit) }
                val sensors = if (doorway) Doorway(a, this, onWalkIn) else null
                try {
                    launch { sensors?.follow() }
                    while (true) {
                        val ok = runCatching { sync(a, from) }.isSuccess
                        // Only while Home Assistant isn't telling it about the sensors itself.
                        if (sensors?.told == false) runCatching { sensors.look() }
                        // In an emergency it doesn't wait longer when Home Assistant couldn't be reached.
                        val soon = ok || Emergencies.now.value != null
                        withTimeoutOrNull(if (soon) POLL_MS else AFTER_FAILURE_MS) { changed.receive() }
                    }
                } finally {
                    stop()
                }
            }
        }
    }

    /** When it last synced, on the clock that doesn't jump. */
    @Volatile private var synced = 0L

    /**
     * Asks only whether there's an emergency or a call from another room, on a wall display's screen that doesn't sync
     * (the sheet, what's ringing, a call, the screen saver): nothing is reported and no command collected, so those wait as they did.
     * Does nothing while another screen is syncing. Throws when Home Assistant can't be reached.
     */
    private suspend fun onlyEmergency(c: Context) = lock.withLock {
        if (SystemClock.elapsedRealtime() - synced < POLL_MS || !DashboardActivity.isWallDisplay(c)) return@withLock
        val ha = HomeAssistant.from(c) ?: return@withLock
        if (Room.info(c).value == null) return@withLock
        val reply = try {
            ha.syncDisplay(JSONObject().put("id", Room.id(c)).put("wall", true).put("only", "emergency"))
        } catch (e: HaHttpException) {
            if (e.code == 404) return@withLock // not registered yet, or an older integration
            throw e
        }
        Emergencies.update(c, reply.optJSONObject("emergency"))
        Calls.update(c, reply.optJSONObject("call"))
    }

    /** [onlyEmergency] every few seconds, until it's cancelled. */
    suspend fun watchEmergencies(c: Context) {
        while (true) {
            delay(POLL_MS)
            runCatching { onlyEmergency(c) }.onFailure {
                if (it is CancellationException) throw it
                if (Emergencies.now.value == null) delay(AFTER_FAILURE_MS)
            }
        }
    }

    /** Syncs once now (after an answer); quietly does nothing without Home Assistant or the integration. */
    suspend fun now(c: Context) {
        runCatching { sync(c, null) }
    }

    /** How long Home Assistant has to say where a reminder goes, before it's said here. */
    private const val PLACE_MS = 4_000L

    /**
     * Whether a reminder that's due is for this room: a phone says its own, and a wall display asks Home Assistant, which
     * knows where people are. Without an answer in time, or with an older integration, it's said here.
     */
    suspend fun isHere(c: Context, reminder: Countdown): Boolean {
        if (!DashboardActivity.isWallDisplay(c) || Room.info(c).value == null) return true
        // On its own, since a request that's waiting for an answer can't be cut short.
        val asked = asking.async {
            runCatching { HomeAssistant.from(c)?.reminderIsHere(Room.id(c), reminder.at, reminder.label) }.getOrNull()
        }
        return withTimeoutOrNull(PLACE_MS) { asked.await() } ?: true
    }

    private val asking = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    /** Whether what she says here is made by Home Assistant's text-to-speech, for this device or for a speaker. */
    private fun speaksThroughHa(c: Context): Boolean = Prefs.speaking(c) == Speaking.HOME_ASSISTANT

    /**
     * Reports what's set here and does what's waiting. Throws when Home Assistant can't be reached. Only
     * one sync at a time, so a command is never done twice.
     */
    private suspend fun sync(c: Context, from: AskActivity.From?) = lock.withLock {
        val ha = HomeAssistant.from(c) ?: return@withLock
        if (Room.info(c).value == null) return@withLock
        val p = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val countdowns = JSONArray()
        Timers.all(c).forEach {
            countdowns.put(JSONObject().put("kind", it.kind.name.lowercase()).put("label", it.label)
                .put("at", it.at).put("duration", it.durationMs / 1000).put("ha_id", it.haId).put("repeat", Timers.daysTo(it.repeat))
                .put("snoozed", it.snoozed))
        }
        val body = JSONObject()
            .put("id", Room.id(c))
            .put("after", p.getInt("sync_seq", 0))
            .put("boot", p.getString("sync_boot", "") ?: "")
            .put("countdowns", countdowns)
            .put("volume", runCatching { Loudness.level(c) }.getOrNull() ?: JSONObject.NULL)
            // For its Assist satellite's wake word choice in Home Assistant.
            .put("wake_word", if (Prefs.wakeWord(c)) Prefs.wakePhrase(c).name else JSONObject.NULL)
            // What it's doing (idle, listening, processing, responding), which its Assist satellite shows.
            .put("phase", DisplayPhase.now.ha)
            .put("photo", OnScreen.photo)
            // Whether she may look through this device's camera at what someone shows her.
            .put("camera", Showing.camera(c))
            // Whether it can tell a story bit by bit; elsewhere she tells a short one in her answer.
            .put("stories", Storytime.can(c))
            // Whether it shows games, and goes on listening between two questions.
            .put("games", Games.can(c))
            // Whether it can have calls with other rooms.
            .put("calls", Calls.can(c))
            // What she can show on this screen, and what's up on it now.
            .put("screen", Shows.report(c) ?: JSONObject.NULL)
            // Whether her 3D figure is switched on here, so she knows that she has looks, and which.
            .put("figure", FigureShow.report(c) ?: JSONObject.NULL)
            // A wall display syncs every few seconds while it shows her, so Home Assistant can tell when it
            // stops (it's off, or another app is in front) and show its Assist satellite as unavailable.
            // Phones sync only after an answer, so they never say this.
            .put("wall", DashboardActivity.isWallDisplay(c))
            // With several displays in a room, one does the talking: a tablet before a TV, then the one used last.
            .put("tv", Tv.isTv(c))
            .put("used", WallDisplay.usedSecondsAgo() ?: JSONObject.NULL)
            // With someone rather than in a room: what you were talking about comes along, and she keeps it short.
            .put("place", when { Watch.isWatch(c) -> "watch"; Car.talking -> "car"; else -> JSONObject.NULL })
            // Whether she speaks here with her voice with feeling, so she may laugh or sigh in what she says.
            .put("feeling", speaksThroughHa(c) && ha.feelingVoice(Room.voice(c).engine) != null)
            // What was set here before the home's settings, until they've arrived.
            .apply { SharedSettings.had(c)?.let { put("had", it) } }
        val reply = try {
            ha.syncDisplay(body)
        } catch (e: HaHttpException) {
            if (e.code == 404) return@withLock // not registered yet, or an older integration
            throw e
        }
        synced = SystemClock.elapsedRealtime()
        Emergencies.update(c, reply.optJSONObject("emergency")) // before anything else she's asked to do
        Calls.update(c, reply.optJSONObject("call"))
        Games.update(reply.optJSONObject("game"))
        Shows.hers = reply.optBoolean("screens")
        Loudness.roomWantsQuiet = reply.optBoolean("quiet")
        VoiceId.wanted(c, reply.optBoolean("voices"))
        HowSaid.wanted = reply.optBoolean("tone")
        reply.optJSONObject("settings")?.let { settings ->
            runCatching { SharedSettings.take(c, settings) }.onFailure { Logs.w("Display", "Couldn't take over the settings from Home Assistant", it) }
        }
        val commands = reply.optJSONArray("commands") ?: JSONArray()
        val boot = reply.optString("boot")
        for (i in 0 until commands.length()) {
            val command = commands.getJSONObject(i)
            runCatching { act(c, command, from) }
                .onFailure { Logs.w("Display", "Couldn't do what Home Assistant asked", it) }
            // Her place is saved after each command (each carries its own number, see the integration's
            // hub.py), so if the app is closed partway through, the next sync carries on from the next one
            // rather than saying an announcement or setting a timer twice.
            if (command.has("seq")) p.edit().putInt("sync_seq", command.optInt("seq")).putString("sync_boot", boot).apply()
        }
        p.edit().putInt("sync_seq", reply.optInt("seq")).putString("sync_boot", boot).apply()
    }

    /** Does one thing she asked this display to do. */
    private suspend fun act(c: Context, command: JSONObject, from: AskActivity.From?) {
        when (command.optString("type")) {
            // A Home Assistant timer asked through this display: a copy here that rings on time.
            "timer" -> {
                val haId = command.optString("ha_id")
                if (haId.isBlank() || Timers.all(c).none { it.haId == haId }) {
                    Timers.addTimer(c, command.optLong("duration") * 1000, command.optString("label"), haId)
                }
            }
            "timer_update" -> Timers.updateFromHa(c, command.optString("ha_id"), command.optLong("seconds"),
                command.optBoolean("active", true), command.optString("label"))
            "alarm" -> Timers.addAlarm(
                c, command.optInt("hour"), command.optInt("minute"), command.optString("label"),
                date = command.optString("date").takeIf { it.isNotBlank() }?.let { LocalDate.parse(it) }, repeat = Timers.daysOf(command.optJSONArray("repeat")),
            )
            "reminder" -> Timers.addReminder(c, command.optLong("at"), command.optString("message"))
            "cancel" -> cancel(c, command)
            "volume" -> volume(c, command)
            // How loud alarms and timers ring: always this device's, wherever her voice comes from.
            "alarm_volume" -> if (command.has("level")) AlarmVolume.set(c, command.optInt("level"))
                else AlarmVolume.change(c, louder = command.optString("change") == "louder")
            "announce" -> announce(c, command, from)
            "story" -> Storytime.begin(
                c, Storytime.Next(command.optString("story"), command.optInt("said"), command.optBoolean("bedtime")), from,
            )
            "call" -> Calls.begin(c, Calls.Next(command.optString("call"), command.optString("place"), command.optBoolean("video")))
            "show" -> Shows.begin(
                c, Show(
                    command.optString("what"), command.optString("camera"), command.optString("path"), command.optString("title"),
                    command.optString("area"),
                ),
            )
            "wake_word" -> wakeWord(c, command.optString("phrase"))
        }
    }

    /**
     * An announcement from Home Assistant (its satellite's announce or start_conversation): a chime first
     * if asked, then her voice saying the message, or the sound it sent. To start a conversation she then
     * listens, and the answer carries on Home Assistant's conversation.
     */
    private fun announce(c: Context, command: JSONObject, from: AskActivity.From?) {
        val message = command.optString("message")
        val media = command.optString("media")
        val listen = command.optBoolean("listen")
        command.optString("conversation_id").takeIf { it.isNotBlank() }?.let { Prefs.setAssistConversation(c, it) }
        if (command.optBoolean("chime")) Ringing.chime(c)
        if (media.isNotBlank()) {
            HomeAssistant.from(c)?.let { ha -> Sounds.play(c, ha.absolute(media)) }
            if (message.isBlank() && !listen) return
        }
        say(c, message.ifBlank { "Yes?" }, listen, from)
    }

    /**
     * The wake word chosen on its Assist satellite's page in Home Assistant: it listens, or with none it doesn't. Which
     * word it is comes with the settings, as it's the same on every display.
     */
    private fun wakeWord(c: Context, phrase: String) {
        val chosen = runCatching { WakePhrase.valueOf(phrase) }.getOrNull()
        Prefs.save(c, Prefs.load(c).copy(wakeWord = chosen != null))
        Logs.i("Display", "Wake word set in Home Assistant: ${chosen?.label ?: "off"}")
    }

    /** Cancels what she meant: one of Home Assistant's timers, the ones with that name, all of a kind, or the only one. */
    private fun cancel(c: Context, command: JSONObject) {
        command.optString("ha_id").takeIf { it.isNotBlank() }?.let { haId ->
            Timers.all(c).filter { it.haId == haId }.forEach { Timers.cancel(c, it.id) }
            Ringing.stop(c) { it.haId == haId }
            return
        }
        val kind = command.optString("kind").takeIf { it.isNotBlank() }?.uppercase()
        val label = command.optString("label").lowercase()
        val all = command.optBoolean("all")
        val ofKind = Timers.all(c).filter { kind == null || it.kind.name == kind }
        val meant = if (label.isBlank()) ofKind else ofKind.filter {
            it.label.lowercase().let { l -> l.isNotBlank() && (label in l || l in label) }
        }
        if (meant.size > 1 && !all && label.isBlank()) return // she asks which first
        meant.forEach { Timers.cancel(c, it.id) }
        // One ringing now counts too ("stop the timer").
        Ringing.now.value?.let { ringing -> if (kind == null || ringing.kind.name == kind) if (all) Ringing.stop(c) { kind == null || it.kind.name == kind } else Ringing.stop(c) }
    }

    /** Her volume: on the Home Assistant speaker she speaks through, or this device. */
    private suspend fun volume(c: Context, command: JSONObject) {
        val change = command.optString("change")
        val ha = HomeAssistant.from(c)
        if (Room.speaksThroughSpeaker(c) && ha != null) {
            val speaker = Room.voiceSpeaker(c)
            val hers = KnownRoom.tuning(c, speaker)?.volume // her own there, not the music's
            val now = hers ?: ha.speakerVolume(speaker) ?: 50
            val level = if (command.has("level")) command.optInt("level") else now + if (change == "louder") 15 else -15
            if (hers != null) KnownRoom.speakAt(c, speaker, level) else ha.setSpeakerVolume(speaker, level)
            return
        }
        when {
            command.has("level") -> Loudness.set(c, command.optInt("level"))
            change == "louder" -> Loudness.change(c, louder = true)
            change == "quieter" -> Loudness.change(c, louder = false)
        }
    }

    /**
     * Says something here: in the sheet when Lena is on screen; otherwise as a notification, since Android
     * doesn't let an app open itself from the background.
     */
    fun say(c: Context, message: String, listen: Boolean, from: AskActivity.From? = null) {
        if (message.isBlank()) return
        Logs.i("Display", "Saying: $message")
        if (AppVisible.now && !Watch.isWatch(c)) {
            c.startActivity(AskActivity.announce(c, message, listen, from))
            return
        }
        Ringing.channel(c)
        val notification = Notification.Builder(c, Ringing.CHANNEL)
            .setSmallIcon(R.drawable.ic_stat_lena)
            .setContentTitle("Lena")
            .setContentText(message)
            .setStyle(Notification.BigTextStyle().bigText(message))
            .setAutoCancel(true)
            .setContentIntent(android.app.PendingIntent.getActivity(
                c, 0, AskActivity.announce(c, message, listen, from),
                android.app.PendingIntent.FLAG_UPDATE_CURRENT or android.app.PendingIntent.FLAG_IMMUTABLE,
            ))
            .build()
        runCatching { c.getSystemService(NotificationManager::class.java).notify(NOTIFICATION, notification) }
    }
}

/**
 * Someone walking in, on a wall display: when one of the room's sensors turns on while none was, the screen wakes
 * ([onWalkIn]) and she's asked whether there's something to say, each only where the home's settings want it (the lists
 * of sensors are empty otherwise, [SharedSettings]). The integration decides what she says and how often, so she never
 * repeats herself.
 *
 * Home Assistant tells it about the sensors the moment they change ([follow]), so she can speak as someone walks in
 * and not seconds later, when they may have walked on. While that connection is down it asks every few seconds
 * instead ([look]), as part of the display's sync. All of it runs on the main thread, in [scope], which ends when
 * the screen isn't showing any more.
 */
private class Doorway(private val c: Context, private val scope: CoroutineScope, private val onWalkIn: () -> Unit) {
    /** Whether Home Assistant is telling it about the sensors as they change. */
    var told = false
        private set
    private val states = HashMap<String, String>()
    private val wake = WalkIn()
    private val speak = WalkIn()
    private var asking: Job? = null

    private fun sensors() = (Prefs.wakeSensors(c) + Room.speakSensors(c)).distinct()

    /** Keeps a connection open that tells it about the sensors, and opens it again after a while when it ends. */
    suspend fun follow() {
        while (true) {
            val sensors = sensors()
            if (sensors.isNotEmpty() && HomeAssistant.from(c) != null) {
                try {
                    hear(sensors)
                } catch (e: CancellationException) {
                    throw e
                } catch (e: Exception) {
                    // The sync asks for the sensors' states meanwhile, and logs a Home Assistant that's down.
                    Logs.i("Display", "Not hearing about the room's sensors right now: ${e.message}")
                }
            }
            // Other sensors now: at once. Otherwise the connection ended, or there's nothing to listen to.
            withTimeoutOrNull(AFTER_MS) { while (sensors() == sensors) delay(CHECK_MS) }
        }
    }

    /** Listens to [sensors] until the connection ends, or the home's settings name others. */
    private suspend fun hear(sensors: List<String>) {
        // Opening can't be stopped halfway, so leaving the screen meanwhile never leaves one open.
        var opened: HaSocket? = null
        try {
            withContext(Dispatchers.IO + NonCancellable) { opened = HaSocket.open(c) }
            val socket = opened ?: return
            socket.subscribe(JSONObject().put("type", "subscribe_entities").put("entity_ids", JSONArray(sensors))) { event ->
                val said = sensors.mapNotNull { sensor -> stateIn(event, sensor)?.let { sensor to it } }
                if (said.isNotEmpty()) scope.launch(Dispatchers.Main) { seen(said) }
            }
            told = true
            while (!socket.closed && sensors() == sensors) delay(CHECK_MS)
        } finally {
            told = false
            withContext(Dispatchers.IO + NonCancellable) { opened?.close() }
        }
    }

    /** The state an event of subscribe_entities says [sensor] has: "a" its first one, "c" a new one ("+"), else null. */
    private fun stateIn(event: JSONObject, sensor: String): String? {
        val now = event.optJSONObject("a")?.optJSONObject(sensor)
            ?: event.optJSONObject("c")?.optJSONObject(sensor)?.optJSONObject("+")
        return now?.takeIf { it.has("s") }?.optString("s") // a change of attributes alone has no "s"
    }

    /** Asks Home Assistant for the sensors' states once. */
    suspend fun look() {
        val ha = HomeAssistant.from(c) ?: return
        seen(sensors().mapNotNull { sensor -> ha.state(sensor)?.let { sensor to it } })
    }

    /** What sensors just said: when one turned on while none was, someone came in. */
    private fun seen(said: List<Pair<String, String>>) {
        states += said
        if (wake.by(Prefs.wakeSensors(c), states) != null) onWalkIn()
        val by = speak.by(Room.speakSensors(c), states) ?: return
        // Not while she's being talked to, nor while the last question is still being answered.
        if (Busy.talking || asking?.isActive == true) return
        asking = scope.launch { runCatching { speakFirst(by) } }
    }

    /** Asks what there is to say, and says it unless someone started talking to her meanwhile. */
    private suspend fun speakFirst(sensor: String) {
        val said = HomeAssistant.from(c)?.briefing(Room.id(c), sensor) ?: return
        if (said.text.isBlank() || Busy.talking) return
        DisplaySync.say(c, said.text, said.listen, AskActivity.From.DASHBOARD.takeIf { c is DashboardActivity })
    }

    private companion object {
        /** How long after a connection ends, or can't be opened, before the next one. */
        const val AFTER_MS = 30_000L
        /** How often it checks that the connection is open and the sensors still the same ones. */
        const val CHECK_MS = 5_000L
    }
}

/** A sound Home Assistant sent to play (an announcement that's a sound, not words): played once, as speech. */
object Sounds {
    fun play(c: Context, url: String) {
        runCatching {
            android.media.MediaPlayer().apply {
                setAudioAttributes(speechAttributes)
                setDataSource(url)
                setOnPreparedListener { it.start() }
                setOnCompletionListener { it.release() }
                setOnErrorListener { player, _, _ -> player.release(); true }
                prepareAsync()
            }
        }.onFailure { Logs.w("Display", "Couldn't play the announcement's sound", it) }
    }
}
