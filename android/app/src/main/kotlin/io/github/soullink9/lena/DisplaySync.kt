package io.github.soullink9.lena

import android.app.Notification
import android.app.NotificationManager
import android.content.Context
import android.os.SystemClock
import androidx.activity.ComponentActivity
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.NonCancellable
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
 * On a wall display it also watches the Speaking first sensor ([Doorway]): someone coming into the room asks
 * the integration whether there's something to say (the morning's briefing, a worry not yet mentioned here),
 * and she says it.
 */
object DisplaySync {
    private const val PREFS = "lena_room"
    private const val POLL_MS = 3_000L
    private const val AFTER_FAILURE_MS = 30_000L
    private const val NOTIFICATION = 7101
    private val lock = Mutex()

    /**
     * While [a] is showing on a wall display (the home screen, or a TV: [DashboardActivity.isWallDisplay]):
     * syncs every few seconds and watches the Speaking first sensor.
     */
    fun watch(a: ComponentActivity, from: AskActivity.From? = null) {
        a.lifecycleScope.launch {
            a.repeatOnLifecycle(Lifecycle.State.RESUMED) {
                if (!DashboardActivity.isWallDisplay(a)) return@repeatOnLifecycle
                // A change in what it's doing (listening, thinking, speaking) is reported at once, not at the
                // next poll, so a light following its Assist satellite keeps up with her.
                val changed = Channel<Unit>(Channel.CONFLATED)
                val stop = DisplayPhase.listen { changed.trySend(Unit) }
                val doorway = Doorway(a, this)
                try {
                    launch { doorway.follow() }
                    while (true) {
                        val ok = runCatching { sync(a, from) }.isSuccess
                        // Only while Home Assistant isn't telling it about the sensor itself.
                        if (!doorway.told) runCatching { doorway.look() }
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
     * (the camera's, the sheet, what's ringing, a call, the screen saver): nothing is reported and no command collected, so those wait as they did.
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

    /** Whether what she says here is made by Home Assistant's text-to-speech, for this device or for a speaker. */
    private fun speaksThroughHa(c: Context): Boolean = when (Prefs.speaking(c)) {
        Speaking.HOME_ASSISTANT -> true
        Speaking.PHONE -> Room.speaksThroughSpeaker(c)
        Speaking.OFF -> false
    }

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
                .put("at", it.at).put("duration", it.durationMs / 1000).put("ha_id", it.haId))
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
            // Whether it can have calls with other rooms.
            .put("calls", Calls.can(c))
            // A wall display syncs every few seconds while it shows her, so Home Assistant can tell when it
            // stops (it's off, or another app is in front) and show its Assist satellite as unavailable.
            // Phones sync only after an answer, so they never say this.
            .put("wall", DashboardActivity.isWallDisplay(c))
            // With someone rather than in a room: what you were talking about comes along, and she keeps it short.
            .put("place", when { Watch.isWatch(c) -> "watch"; Car.talking -> "car"; else -> JSONObject.NULL })
            // Whether she speaks here with her voice with feeling, so she may laugh or sigh in what she says.
            .put("feeling", speaksThroughHa(c) && ha.feelingVoice(Room.voiceEngine(c)) != null)
        val reply = try {
            ha.syncDisplay(body)
        } catch (e: HaHttpException) {
            if (e.code == 404) return@withLock // not registered yet, or an older integration
            throw e
        }
        synced = SystemClock.elapsedRealtime()
        Emergencies.update(c, reply.optJSONObject("emergency")) // before anything else she's asked to do
        Calls.update(c, reply.optJSONObject("call"))
        Loudness.roomWantsQuiet = reply.optBoolean("quiet")
        VoiceId.wanted(c, reply.optBoolean("voices"))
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
            "alarm" -> Timers.addAlarm(c, command.optInt("hour"), command.optInt("minute"), command.optString("label"))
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

    /** The wake word chosen on its Assist satellite's page in Home Assistant (none: not listening). */
    private fun wakeWord(c: Context, phrase: String) {
        val chosen = runCatching { WakePhrase.valueOf(phrase) }.getOrNull()
        val s = Prefs.load(c)
        Prefs.save(c, if (chosen == null) s.copy(wakeWord = false) else s.copy(wakeWord = true, wakePhrase = chosen))
        Logs.i("Display", "Wake word set in Home Assistant: ${chosen?.label ?: "off"}")
    }

    /** Cancels what she meant: one of Home Assistant's timers, the ones with that name, all of a kind, or the only one. */
    private fun cancel(c: Context, command: JSONObject) {
        command.optString("ha_id").takeIf { it.isNotBlank() }?.let { haId ->
            Timers.all(c).filter { it.haId == haId }.forEach { Timers.cancel(c, it.id) }
            Ringing.now.value?.let { if (it.haId == haId) Ringing.stop(c) }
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
        Ringing.now.value?.let { ringing -> if (kind == null || ringing.kind.name == kind) Ringing.stop(c) }
    }

    /** Her volume: on the Home Assistant speaker she speaks through, or this device. */
    private suspend fun volume(c: Context, command: JSONObject) {
        val change = command.optString("change")
        val ha = HomeAssistant.from(c)
        if (Room.speaksThroughSpeaker(c) && ha != null) {
            val speaker = Room.voiceSpeaker(c)
            val now = ha.speakerVolume(speaker) ?: 50
            val level = if (command.has("level")) command.optInt("level") else now + if (change == "louder") 15 else -15
            ha.setSpeakerVolume(speaker, level)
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
 * Speaking first on a wall display: when the sensor turns on (someone came in), asks whether there's something to
 * say and says it. The integration decides what and how often, so she never repeats herself.
 *
 * Home Assistant tells it about the sensor the moment it changes ([follow]), so she can speak as someone walks in
 * and not seconds later, when they may have walked on. While that connection is down it asks every few seconds
 * instead ([look]), as part of the display's sync. All of it runs on the main thread, in [scope], which ends when
 * the screen isn't showing any more.
 */
private class Doorway(private val c: Context, private val scope: CoroutineScope) {
    /** Whether Home Assistant is telling it about the sensor as it changes. */
    var told = false
        private set
    private var on: Boolean? = null
    private var asking: Job? = null

    /** Keeps a connection open that tells it about the sensor, and opens it again after a while when it ends. */
    suspend fun follow() {
        while (true) {
            val sensor = Room.briefingSensor(c)
            if (sensor.isNotBlank() && HomeAssistant.from(c) != null) {
                try {
                    hear(sensor)
                } catch (e: CancellationException) {
                    throw e
                } catch (e: Exception) {
                    // The sync asks for the sensor's state meanwhile, and logs a Home Assistant that's down.
                    Logs.i("Display", "Not hearing about the Speaking first sensor right now: ${e.message}")
                }
            }
            delay(AFTER_MS)
        }
    }

    /** Listens to [sensor] until the connection ends, or another sensor is chosen in Settings. */
    private suspend fun hear(sensor: String) {
        // Opening can't be stopped halfway, so leaving the screen meanwhile never leaves one open.
        var opened: HaSocket? = null
        try {
            withContext(Dispatchers.IO + NonCancellable) { opened = HaSocket.open(c) }
            val socket = opened ?: return
            socket.subscribe(JSONObject().put("type", "subscribe_entities").put("entity_ids", JSONArray(listOf(sensor)))) { event ->
                stateIn(event, sensor)?.let { state -> scope.launch(Dispatchers.Main) { seen(state) } }
            }
            told = true
            while (!socket.closed && Room.briefingSensor(c) == sensor) delay(CHECK_MS)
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

    /** Asks Home Assistant for the sensor's state once. */
    suspend fun look() {
        val sensor = Room.briefingSensor(c)
        if (sensor.isBlank()) return
        HomeAssistant.from(c)?.state(sensor)?.let { seen(it) }
    }

    /** The sensor's state is [state]: when it just turned on, someone came in. */
    private fun seen(state: String) {
        val was = on
        on = state in SOMEONE
        // Not while she's being talked to, nor while the last question is still being answered.
        if (on != true || was != false || Busy.talking || asking?.isActive == true) return
        asking = scope.launch { runCatching { speakFirst(Room.briefingSensor(c)) } }
    }

    /** Asks what there is to say, and says it unless someone started talking to her meanwhile. */
    private suspend fun speakFirst(sensor: String) {
        val said = HomeAssistant.from(c)?.briefing(Room.id(c), sensor) ?: return
        if (said.text.isBlank() || Busy.talking) return
        DisplaySync.say(c, said.text, said.listen, AskActivity.From.DASHBOARD.takeIf { c is DashboardActivity })
    }

    private companion object {
        /** What a sensor says when someone's there (the integration's seeing.py takes the same ones). */
        val SOMEONE = setOf("on", "home", "detected", "occupied")
        /** How long after a connection ends, or can't be opened, before the next one. */
        const val AFTER_MS = 30_000L
        /** How often it checks that the connection is open and the sensor still the chosen one. */
        const val CHECK_MS = 5_000L
    }
}

/** A sound Home Assistant sent to play (an announcement that's a sound, not words): played once, as speech. */
object Sounds {
    fun play(c: Context, url: String) {
        runCatching {
            android.media.MediaPlayer().apply {
                setAudioAttributes(android.media.AudioAttributes.Builder().setUsage(android.media.AudioAttributes.USAGE_ASSISTANT)
                    .setContentType(android.media.AudioAttributes.CONTENT_TYPE_SPEECH).build())
                setDataSource(url)
                setOnPreparedListener { it.start() }
                setOnCompletionListener { it.release() }
                setOnErrorListener { player, _, _ -> player.release(); true }
                prepareAsync()
            }
        }.onFailure { Logs.w("Display", "Couldn't play the announcement's sound", it) }
    }
}
