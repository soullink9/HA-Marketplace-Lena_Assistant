package io.github.soullink9.lena

import android.content.Context
import android.net.Uri
import org.json.JSONArray
import org.json.JSONObject
import java.security.SecureRandom
import java.util.Locale
import java.util.UUID

/**
 * What the assistant gesture opens: talk (the Ask sheet, listening) or type (the Ask sheet, keyboard). (A
 * saved choice that no longer exists, such as a new chat, reads as the default, talk.)
 */
enum class AssistAction { ASK, TYPE }

/**
 * Who turns your voice into text in the Ask sheet: Home Assistant (the speech-to-text its voice assistants
 * use) or the phone's own recognizer. (A saved "your server" from the Open WebUI days reads as the default.)
 */
enum class Hearing { PHONE, HOME_ASSISTANT }

/**
 * Who reads Lena's spoken replies aloud: Home Assistant's text-to-speech (played here), the phone's own
 * voice, or nobody. (A saved "your server's voice" reads as the default.)
 */
enum class Speaking { HOME_ASSISTANT, PHONE, OFF }

/** When the mic opens again after Lena answers a spoken question. */
enum class FollowUp { ALWAYS, QUESTIONS, OFF }

/** What talking to Lena looks like over other apps. */
enum class AskStyle(val label: String, val detail: String) {
    ORB("Orb", "Her logo pulses in the middle of a darkened screen, with her words underneath"),
    SHEET("Sheet", "A panel from the bottom with your conversation"),
    GLOW("Glow", "Light around the edges of the screen that follows your voice, with a small caption"),
    BAR("Bar", "A small bar at the bottom; her answer pops up in a card above it"),
    ISLAND("Island", "A small pill at the top; her answer drops down under it"),
    SUBTITLES("Subtitles", "No panel: her words appear at the bottom like film subtitles"),
}

/** How one photo gives way to the next in the slideshow. */
enum class SlideTransition(val label: String) { FADE("Fade"), SLIDE("Slide"), ZOOM("Slow zoom and fade"), NONE("None") }

/** How a photo fits the screen. */
enum class Framing(val label: String, val detail: String) {
    SMART("Smart", "Fills the screen when little would be cut off, keeping faces in; portrait and panorama photos show whole"),
    FILL("Fill the screen", "Always fills it, cropping the edges around the faces it finds"),
    WHOLE("Whole photo", "Every photo shown whole, on a blurred copy of itself"),
}

/** The photo slideshow in the screen saver, display mode and dashboard mode's idle screen. */
data class Slides(
    val on: Boolean = false,
    val album: String = "",
    val albumName: String = "",
    val seconds: Int = Defaults.SLIDE_SECONDS,
    val transition: SlideTransition = Defaults.SLIDE_TRANSITION,
    val shuffle: Boolean = Defaults.SLIDE_SHUFFLE,
    val framing: Framing = Defaults.SLIDE_FRAMING,
    val overlay: Boolean = Defaults.SLIDE_OVERLAY,
    val clockAtNight: Boolean = Defaults.SLIDE_CLOCK_AT_NIGHT,
)

/**
 * Camera mode (Settings → Cameras, [CameraActivity]): off unless switched on. Which cameras are included,
 * selected and their motion sensors are kept apart ([Cameras]), as Return to defaults doesn't touch them.
 */
data class CameraSettings(
    val on: Boolean = Defaults.CAMERA_MODE,
    val view: CameraView = Defaults.CAMERA_VIEW,
    val motion: MotionKind = Defaults.CAMERA_MOTION,
    val rotateSeconds: Int = Defaults.CAMERA_ROTATE_SECONDS,
    val holdSeconds: Int = Defaults.CAMERA_HOLD_SECONDS,
    val sound: Boolean = Defaults.CAMERA_SOUND,
)

/** One of your Home Assistant dashboards, shown as a tab in dashboard mode. */
data class Dashboard(val name: String, val path: String)

/** The word that wakes her in display mode, and the model file the build adds for it. */
enum class WakePhrase(val label: String, val file: String, val detail: String) {
    HEY_LENA("Hey Lena", "hey_lena.tflite", "Two words, so far fewer false starts. A microWakeWord model, like Home Assistant's voice satellites."),
    LENA("Lena", "lena.tflite", "Just her name: quicker to say, but ordinary speech wakes her more often"),
    JARVIS("Hey Jarvis", "hey_jarvis_v0.1.tflite", "openWakeWord's model, free for personal, non-commercial use"),
    OKAY_NABU("Okay Nabu", "okay_nabu.tflite", "Home Assistant Voice's own wake word"),
    HEY_MYCROFT("Hey Mycroft", "hey_mycroft.tflite", "One of Home Assistant's standard wake words"),
    ALEXA("Alexa", "alexa.tflite", "One of Home Assistant's standard wake words. Nearby Echo speakers will hear it too."),
    HEY_HOME_ASSISTANT("Hey Home Assistant", "hey_home_assistant.tflite", "Home Assistant's experimental model: may start by mistake more often"),
}

/** How often a scheduled prompt runs. */
enum class Repeat(val label: String) {
    DAILY("Every day"), WEEKDAYS("Weekdays"), WEEKENDS("Weekends"), DAYS("On the days you pick"),
    HOURS("Every few hours"), MONTHLY("Once a month"), ONCE("Once"),
}

/**
 * A prompt Lena sends on her own at [hour]:[minute], as often as [repeat] says, through Assist; her
 * answer comes as a notification.
 */
data class Schedule(
    val id: String = UUID.randomUUID().toString(),
    val name: String = "",
    val hour: Int = 7,
    val minute: Int = 0,
    val prompt: String = "",
    val enabled: Boolean = true,
    val repeat: Repeat = Repeat.DAILY,
    /** For [Repeat.DAYS]: ISO days of the week, 1 = Monday ... 7 = Sunday. */
    val days: Set<Int> = setOf(1, 2, 3, 4, 5),
    /** For [Repeat.HOURS]: every this many hours, from [hour]:[minute] until midnight. */
    val everyHours: Int = 3,
    /** For [Repeat.MONTHLY]: the day of the month (the last day, in shorter months). */
    val dayOfMonth: Int = 1,
    /** For [Repeat.ONCE]: the date, as days since 1970-01-01. */
    val date: Long = 0,
) {
    /** What it's called in Settings: its name, or the start of its prompt. */
    val title: String get() = name.trim().ifBlank { prompt.lineSequence().firstOrNull()?.take(40)?.ifBlank { null } ?: "Scheduled prompt" }

    /** How it's kept in the app's settings. Every field has a default when read, so adding one never loses old schedules. */
    fun toJson(): JSONObject = JSONObject()
        .put("id", id).put("name", name).put("hour", hour).put("minute", minute)
        .put("prompt", prompt).put("enabled", enabled)
        .put("repeat", repeat.name).put("days", JSONArray(days.sorted()))
        .put("every_hours", everyHours).put("day_of_month", dayOfMonth).put("date", date)

    companion object {
        /** Reads one back, putting anything out of range back in range. */
        fun fromJson(o: JSONObject): Schedule {
            val days = o.optJSONArray("days")
            return Schedule(
                id = o.getString("id"),
                name = o.optString("name"),
                hour = o.getInt("hour"),
                minute = o.getInt("minute"),
                prompt = o.getString("prompt"),
                enabled = o.optBoolean("enabled", true),
                repeat = runCatching { Repeat.valueOf(o.optString("repeat", "DAILY")) }.getOrDefault(Repeat.DAILY),
                days = if (days == null) setOf(1, 2, 3, 4, 5) else List(days.length()) { days.optInt(it) }.filter { it in 1..7 }.toSet(),
                everyHours = o.optInt("every_hours", 3).coerceIn(1, 12),
                dayOfMonth = o.optInt("day_of_month", 1).coerceIn(1, 31),
                date = o.optLong("date", 0),
            )
        }
    }
}

/** Everything on the settings screen. */
data class Settings(
    val assist: AssistAction = Defaults.ASSIST,
    val quickPrompts: List<String> = emptyList(),
    val schedules: List<Schedule> = emptyList(),
    val hearing: Hearing = Defaults.HEARING,
    val speaking: Speaking = Defaults.SPEAKING,
    val followUp: FollowUp = Defaults.FOLLOW_UP,
    val cuttingIn: CuttingIn = Defaults.CUTTING_IN,
    val haServer: String = "",
    val moodVoice: Boolean = Defaults.MOOD_VOICE,
    /** Quieter early in the morning and late at night, louder when the room is noisy ([Loudness]). */
    val autoVolume: Boolean = Defaults.AUTO_VOLUME,
    /**
     * Her quietest and loudest (0 to 100), the limits of every change she makes to the volume ([Loudness]);
     * null is this kind of device's own (see [quietestVolume]), which is also what Return to defaults gives.
     */
    val quietestVolume: Int? = null,
    val loudestVolume: Int? = null,
    val widgetMood: Boolean = Defaults.WIDGET_MOOD,
    val lockScreen: Boolean = Defaults.LOCK_SCREEN,
    /** She may open this device's camera when you ask about something you're holding ([Showing]). */
    val showThings: Boolean = Defaults.SHOW_THINGS,
    /** Her 3D figure is on this device's screens; there's only something to switch on once there's a model ([FigureShow]). */
    val figure: Boolean = false,
    /** This display can call other rooms, and be called when it's on a wall ([Calls]). */
    val roomCalls: Boolean = Defaults.ROOM_CALLS,
    val askStyle: AskStyle = Defaults.ASK_STYLE,
    val alerts: Boolean = Defaults.ALERTS,
    val wakeWord: Boolean = Defaults.WAKE_WORD,
    val wakePhrase: WakePhrase = Defaults.WAKE_PHRASE,
    val wakeSensitivity: WakeSensitivity = Defaults.WAKE_SENSITIVITY,
    val dashboards: List<Dashboard> = listOf(Dashboard("Home", "lovelace")),
    /** Seconds without a touch before the wall display's screen saver; 0 never. */
    val dimSeconds: Int = Defaults.DIM_SECONDS,
    /** The wake word listens whenever Lena is open, not only on the wall display. */
    val wakeEverywhere: Boolean = Defaults.WAKE_EVERYWHERE,
    /** Her conversation agent (a conversation.* entity), or blank for the one the Lena integration's setup made. */
    val assistAgent: String = "",
    val motionEntity: String = "",
    val slides: Slides = Slides(),
    val cameras: CameraSettings = CameraSettings(),
)

/** Her memory to-do list, created by the Lena integration in Home Assistant. */
const val DEFAULT_MEMORY_LIST = "todo.lena_memory"

/** Lena's settings, stored privately on the phone (and kept out of backups). */
object Prefs {

    /** The app's private settings file. It's excluded from backups (see data_extraction_rules.xml). */
    private fun p(c: Context) = c.getSharedPreferences("lena", Context.MODE_PRIVATE)

    /**
     * A choice saved by its enum name. An unknown or missing name (a choice that no longer exists)
     * gives [default] rather than a crash.
     */
    private inline fun <reified E : Enum<E>> enumPref(c: Context, key: String, default: E): E =
        p(c).getString(key, null)?.let { name -> enumValues<E>().firstOrNull { it.name == name } } ?: default

    /** Her voice gets a little slower, faster, lower or brighter with her mood (needs Home Assistant). */
    fun moodVoice(c: Context): Boolean = p(c).getBoolean("mood_voice", Defaults.MOOD_VOICE)
    fun autoVolume(c: Context): Boolean = p(c).getBoolean("auto_volume", Defaults.AUTO_VOLUME)

    /**
     * Her quietest and loudest on this device, 0 to 100: what she keeps her own volume changes within
     * (Adjust her volume, and "speak louder"). Unless you've chosen one, each kind of device has its own: on
     * a TV box the volume is the volume of everything on the TV, so she keeps it higher there than on a
     * phone or tablet (Defaults.TV_QUIETEST_VOLUME).
     */
    fun quietestVolume(c: Context): Int = chosenVolume(c, "quietest_volume")
        ?: if (Tv.isTv(c)) Defaults.TV_QUIETEST_VOLUME else Defaults.QUIETEST_VOLUME
    fun loudestVolume(c: Context): Int = chosenVolume(c, "loudest_volume")
        ?: if (Tv.isTv(c)) Defaults.TV_LOUDEST_VOLUME else Defaults.LOUDEST_VOLUME

    /** A volume limit you've chosen, or null for the device's own. */
    private fun chosenVolume(c: Context, key: String): Int? = p(c).getInt(key, -1).takeIf { it in 0..100 }

    /** The widget shows how she feels (needs Home Assistant). */
    fun widgetMood(c: Context): Boolean = p(c).getBoolean("widget_mood", Defaults.WIDGET_MOOD)

    /** She may open this device's camera when you ask about something you're holding. */
    fun showThings(c: Context): Boolean = p(c).getBoolean("show_things", Defaults.SHOW_THINGS)
    fun roomCalls(c: Context): Boolean = p(c).getBoolean("room_calls", Defaults.ROOM_CALLS)

    /** Her 3D figure flies around on this device, once there's a model of her ([FigureShow]). */
    fun figure(c: Context): Boolean = p(c).getBoolean("figure", false)

    /**
     * Which camera showing her something starts with: the last one you switched to; at first the one that faces you
     * on a tablet (it's on a wall or a counter), and the one on the back on a phone.
     */
    fun showFront(c: Context): Boolean = p(c).getBoolean("show_front", c.resources.configuration.smallestScreenWidthDp >= 600)
    fun setShowFront(c: Context, front: Boolean) = p(c).edit().putBoolean("show_front", front).apply()

    /** The assistant gesture opens the sheet over the lock screen, in its private mode. */
    fun lockScreen(c: Context): Boolean = p(c).getBoolean("lock_screen", Defaults.LOCK_SCREEN)

    /** Your Home Assistant, for Lena's feelings and shared memory. Null when not set. */
    fun haServer(c: Context): String? = p(c).getString("ha_server", "")?.ifBlank { null }
    /** What the assistant gesture opens. */
    fun assistAction(c: Context): AssistAction =
        enumPref(c, "assist_action", Defaults.ASSIST)

    /** Who turns your voice into text: Home Assistant or the phone. */
    fun hearing(c: Context): Hearing =
        enumPref(c, "hearing", Defaults.HEARING)

    /** Who reads her replies aloud: Home Assistant's voice, the phone's, or nobody. */
    fun speaking(c: Context): Speaking =
        enumPref(c, "speaking", Defaults.SPEAKING)

    /** When the mic opens again after she answers. */
    fun followUp(c: Context): FollowUp =
        enumPref(c, "follow_up", Defaults.FOLLOW_UP)

    /** What makes her stop and listen while she's talking. */
    fun cuttingIn(c: Context): CuttingIn =
        enumPref(c, "cutting_in", Defaults.CUTTING_IN)

    /** Her conversation agent as chosen in Settings, or null for the one the Lena integration's setup made. */
    fun assistAgent(c: Context): String? = p(c).getString("assist_agent", "")?.ifBlank { null }

    /**
     * The ongoing Assist conversation (Home Assistant's conversation id), so talking to Lena continues it.
     * Home Assistant forgets a conversation after a while of quiet; a forgotten id simply starts a new one.
     */
    fun assistConversation(c: Context): String? = p(c).getString("assist_conversation", null)
    fun setAssistConversation(c: Context, id: String?) = p(c).edit().putString("assist_conversation", id).apply()

    /** Your quick prompts, in order, blanks dropped. */
    fun quickPrompts(c: Context): List<String> {
        val a = runCatching { JSONArray(p(c).getString("quick_prompts", "[]")) }.getOrDefault(JSONArray())
        return List(a.length()) { a.getString(it) }.filter { it.isNotBlank() }
    }

    /** Your scheduled prompts. A damaged list reads as empty rather than crashing the app. */
    fun schedules(c: Context): List<Schedule> {
        val a = runCatching { JSONArray(p(c).getString("schedules", "[]")) }.getOrDefault(JSONArray())
        return List(a.length()) { Schedule.fromJson(a.getJSONObject(it)) }
    }

    /**
     * Settings → Return to defaults: every preference back to how a new install starts, keeping what
     * connects Lena and what's yours. Kept: the Home Assistant connection (address and token), her agent,
     * the dashboards and motion sensor, the screensaver's album (and whether the photo frame is on),
     * whether she listens for her name (turning the microphone on or off is yours to decide, never a
     * reset's), and your quick and scheduled prompts. Whether this is the home screen is Android's setting,
     * so it isn't touched either.
     */
    fun defaultsKeeping(current: Settings): Settings = Settings(
        haServer = current.haServer,
        assistAgent = current.assistAgent,
        dashboards = current.dashboards,
        motionEntity = current.motionEntity,
        quickPrompts = current.quickPrompts,
        schedules = current.schedules,
        slides = Slides(on = current.slides.on, album = current.slides.album, albumName = current.slides.albumName),
        wakeWord = current.wakeWord,
        // Camera mode stays on or off: it's whether this device shows cameras at all, not a preference.
        cameras = CameraSettings(on = current.cameras.on),
    )

    /** Every setting at once, for the Settings screen. */
    fun load(c: Context) = Settings(
        assist = assistAction(c),
        quickPrompts = quickPrompts(c),
        schedules = schedules(c),
        hearing = hearing(c),
        speaking = speaking(c),
        followUp = followUp(c),
        cuttingIn = cuttingIn(c),
        haServer = haServer(c) ?: "",
        moodVoice = moodVoice(c),
        autoVolume = autoVolume(c),
        quietestVolume = chosenVolume(c, "quietest_volume"),
        loudestVolume = chosenVolume(c, "loudest_volume"),
        widgetMood = widgetMood(c),
        lockScreen = lockScreen(c),
        showThings = showThings(c),
        figure = figure(c),
        roomCalls = roomCalls(c),
        askStyle = askStyle(c),
        alerts = alerts(c),
        wakeWord = wakeWord(c),
        wakePhrase = wakePhrase(c),
        wakeSensitivity = wakeSensitivity(c),
        dashboards = dashboards(c),
        dimSeconds = dimSeconds(c),
        wakeEverywhere = wakeEverywhere(c),
        assistAgent = assistAgent(c) ?: "",
        motionEntity = motionEntity(c),
        slides = slides(c),
        cameras = cameras(c),
    )

    /**
     * Saves every setting at once. Settings calls this on each change, so nothing is lost if you leave
     * mid-way.
     */
    fun save(c: Context, s: Settings) {
        val schedules = JSONArray(s.schedules.map { it.toJson() })
        p(c).edit()
            .putString("assist_action", s.assist.name)
            .putString("quick_prompts", JSONArray(s.quickPrompts.filter { it.isNotBlank() }).toString())
            .putString("schedules", schedules.toString())
            .putString("hearing", s.hearing.name)
            .putString("speaking", s.speaking.name)
            .putString("follow_up", s.followUp.name)
            .putString("cutting_in", s.cuttingIn.name)
            .putString("ha_server", s.haServer)
            .putBoolean("mood_voice", s.moodVoice)
            .putBoolean("auto_volume", s.autoVolume)
            .putInt("quietest_volume", s.quietestVolume ?: -1)
            .putInt("loudest_volume", s.loudestVolume ?: -1)
            .putBoolean("widget_mood", s.widgetMood)
            .putBoolean("lock_screen", s.lockScreen)
            .putBoolean("show_things", s.showThings)
            .putBoolean("figure", s.figure)
            .putBoolean("room_calls", s.roomCalls)
            .putString("ask_style", s.askStyle.name)
            .putBoolean("alerts", s.alerts)
            .putBoolean("wake_word", s.wakeWord)
            .putString("wake_phrase", s.wakePhrase.name)
            .putString("wake_sensitivity", s.wakeSensitivity.name)
            .putBoolean("wake_everywhere", s.wakeEverywhere)
            .putString("assist_agent", s.assistAgent)
            .putString("dashboards", JSONArray().apply {
                s.dashboards.filter { it.path.isNotBlank() }.forEach { put(JSONObject().put("name", it.name).put("path", it.path)) }
            }.toString())
            .putInt("dim_seconds", s.dimSeconds)
            .putString("motion_entity", s.motionEntity.trim())
            .putBoolean("slides_on", s.slides.on)
            .putString("slides_album", s.slides.album)
            .putString("slides_album_name", s.slides.albumName)
            .putInt("slides_seconds", s.slides.seconds)
            .putString("slides_transition", s.slides.transition.name)
            .putBoolean("slides_shuffle", s.slides.shuffle)
            .putString("slides_framing", s.slides.framing.name)
            .putBoolean("slides_overlay", s.slides.overlay)
            .putBoolean("slides_night", s.slides.clockAtNight)
            .putBoolean("cameras_on", s.cameras.on)
            .putString("cameras_view", s.cameras.view.name)
            .putString("cameras_motion", s.cameras.motion.name)
            .putInt("cameras_rotate_seconds", s.cameras.rotateSeconds)
            .putInt("cameras_hold_seconds", s.cameras.holdSeconds)
            .putBoolean("cameras_sound", s.cameras.sound)
            .apply()
    }

    /** This phone checks Home Assistant every 15 minutes and tells you when she's worried. */
    fun alerts(c: Context): Boolean = p(c).getBoolean("alerts", Defaults.ALERTS)

    /** What the last alert was about, so the same worry isn't announced twice. */
    fun lastAlert(c: Context): String? = p(c).getString("last_alert", null)
    /** Remembers the last alert's reason, or clears it once the worry is gone. */
    fun setLastAlert(c: Context, reason: String?) = p(c).edit().putString("last_alert", reason).apply()

    /** Display mode and the screen saver listen for the wake word. */
    fun wakeWord(c: Context): Boolean = p(c).getBoolean("wake_word", Defaults.WAKE_WORD)

    /** Dashboard mode's tabs; Home Assistant's default dashboard until you add your own. */
    fun dashboards(c: Context): List<Dashboard> {
        val a = runCatching { JSONArray(p(c).getString("dashboards", null) ?: "[]") }.getOrDefault(JSONArray())
        val list = List(a.length()) { i -> a.getJSONObject(i).let { Dashboard(it.optString("name"), it.optString("path")) } }
            .filter { it.path.isNotBlank() }
        return list.ifEmpty { listOf(Dashboard("Home", "lovelace")) }
    }

    /** The photo frame's settings. */
    fun slides(c: Context): Slides = Slides(
        on = p(c).getBoolean("slides_on", false),
        album = p(c).getString("slides_album", "") ?: "",
        albumName = p(c).getString("slides_album_name", "") ?: "",
        seconds = p(c).getInt("slides_seconds", Defaults.SLIDE_SECONDS),
        transition = enumPref(c, "slides_transition", Defaults.SLIDE_TRANSITION),
        shuffle = p(c).getBoolean("slides_shuffle", Defaults.SLIDE_SHUFFLE),
        framing = enumPref(c, "slides_framing", Defaults.SLIDE_FRAMING),
        overlay = p(c).getBoolean("slides_overlay", Defaults.SLIDE_OVERLAY),
        clockAtNight = p(c).getBoolean("slides_night", Defaults.SLIDE_CLOCK_AT_NIGHT),
    )

    /** Camera mode's settings. */
    fun cameras(c: Context): CameraSettings = CameraSettings(
        on = p(c).getBoolean("cameras_on", Defaults.CAMERA_MODE),
        view = enumPref(c, "cameras_view", Defaults.CAMERA_VIEW),
        motion = enumPref(c, "cameras_motion", Defaults.CAMERA_MOTION),
        rotateSeconds = p(c).getInt("cameras_rotate_seconds", Defaults.CAMERA_ROTATE_SECONDS),
        holdSeconds = p(c).getInt("cameras_hold_seconds", Defaults.CAMERA_HOLD_SECONDS),
        sound = p(c).getBoolean("cameras_sound", Defaults.CAMERA_SOUND),
    )

    /** Seconds without a touch before the wall display's screen saver; 0 never. */
    fun dimSeconds(c: Context): Int = p(c).getInt("dim_seconds", Defaults.DIM_SECONDS)

    /**
     * Where the wake word listens: false only on the wall display and its screen saver, true whenever
     * Lena is open.
     */
    fun wakeEverywhere(c: Context): Boolean = p(c).getBoolean("wake_everywhere", Defaults.WAKE_EVERYWHERE)

    /**
     * Apps left out of Lena's apps list (package names). Only the list: Android isn't changed. Not a
     * setting with a default, so Return to defaults keeps it.
     */
    fun hiddenApps(c: Context): Set<String> = idList(c, "hidden_apps").toSet()

    fun setHiddenApps(c: Context, packages: Set<String>) = setIdList(c, "hidden_apps", packages.sorted())

    /** A list of ids saved as a JSON array; empty when there's none. */
    private fun idList(c: Context, key: String): List<String> = runCatching {
        val a = JSONArray(p(c).getString(key, "[]"))
        List(a.length()) { a.getString(it) }
    }.getOrDefault(emptyList())

    private fun setIdList(c: Context, key: String, ids: List<String>) {
        p(c).edit().putString(key, JSONArray(ids).toString()).apply()
    }

    /** How sure the wake word must be. */
    fun wakeSensitivity(c: Context): WakeSensitivity =
        enumPref(c, "wake_sensitivity", Defaults.WAKE_SENSITIVITY)

    /** A motion or presence sensor that wakes dashboard mode, or blank. */
    fun motionEntity(c: Context): String = p(c).getString("motion_entity", "") ?: ""

    /** Which wake word: Hey Lena unless you chose another. */
    fun wakePhrase(c: Context): WakePhrase =
        enumPref(c, "wake_phrase", Defaults.WAKE_PHRASE)

    /** How talking to Lena looks. */
    fun askStyle(c: Context): AskStyle =
        enumPref(c, "ask_style", Defaults.ASK_STYLE)

    /**
     * A random secret only Lena knows. Lena's own widget and shortcuts include it, so a prompt
     * is only ever sent automatically when Lena herself asked; other apps can't trigger a send.
     */
    fun launchKey(c: Context): String {
        p(c).getString("launch_key", null)?.let { return it }
        val bytes = ByteArray(24).also { SecureRandom().nextBytes(it) }
        val key = bytes.joinToString("") { "%02x".format(it) }
        p(c).edit().putString("launch_key", key).apply()
        return key
    }

    /** A clean https://host[:port][/path]/ address, or null if it isn't a usable https address. */
    fun normalize(raw: String): String? {
        val u = Uri.parse(raw.trim())
        val origin = origin(u) ?: return null
        val path = (u.path ?: "").trimEnd('/')
        return "$origin$path/"
    }

    /** Sign-in addresses separated by spaces, commas or new lines → "https://a https://b"; null if any isn't https. */
    fun normalizeSignIn(raw: String): String? {
        val out = mutableListOf<String>()
        for (part in raw.trim().split(Regex("[\\s,]+"))) {
            if (part.isEmpty()) continue
            val o = origin(Uri.parse(part)) ?: return null
            if (o !in out) out += o
        }
        return out.joinToString(" ")
    }

    /**
     * https://host[:port] for an address, or null if it isn't https or has a user name or password in it
     * (never allowed: it would end up in logs and history).
     */
    private fun origin(u: Uri): String? {
        val host = u.host
        if (!"https".equals(u.scheme, ignoreCase = true) || host.isNullOrEmpty() || u.userInfo != null) return null
        val port = if (u.port == -1) "" else ":${u.port}"
        return "https://${host.lowercase(Locale.ROOT)}$port"
    }
}
