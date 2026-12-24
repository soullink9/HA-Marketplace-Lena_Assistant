package io.github.soullink9.lena

import android.content.Context
import android.content.SharedPreferences
import android.net.Uri
import org.json.JSONArray
import org.json.JSONObject
import java.security.SecureRandom
import java.util.Locale
import java.util.UUID

/**
 * Who turns your voice into text in the Ask sheet: Home Assistant (the speech-to-text its voice assistants
 * use) or the phone's own recognizer. (A saved "your server" from the Open WebUI days reads as the default.)
 */
enum class Hearing { PHONE, HOME_ASSISTANT }

/**
 * Whether Lena's spoken replies are read aloud, with Home Assistant's text-to-speech: here or on a speaker
 * ([Room.voiceSpeaker]), or not at all. (A saved "the phone's voice" from before v2026.12.24 reads as the default; that
 * voice still steps in when Home Assistant's can't speak.)
 */
enum class Speaking { HOME_ASSISTANT, OFF }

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

/** The photo slideshow in the screen saver, display mode and dashboard mode's idle screen: whether it's on, and of which album. */
data class Slides(val on: Boolean = false, val album: String = "", val albumName: String = "")

/** A Home Assistant dashboard, by its path there. */
data class Dashboard(val name: String, val path: String) {
    companion object {
        /**
         * The default dashboard, the one every display opens: at Home Assistant's bare address it shows whichever is set as
         * default there, for everyone or for the token's user. The others are in Home Assistant's menu.
         */
        val DEFAULT = Dashboard("Home", "")
    }
}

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

/**
 * Everything on the settings screen: what's set on this device alone. What's the same on every display (her wake word,
 * her look, the screensaver...) is set in Home Assistant and arrives with each sync ([SharedSettings]), so it isn't
 * here, and saving these never touches it.
 */
data class Settings(
    val haServer: String = "",
    /** It listens for her name. Which name is the home's ([wakePhrase]). */
    val wakeWord: Boolean = Defaults.WAKE_WORD,
    /** She may open this device's camera when you ask about something you're holding ([Showing]). */
    val showThings: Boolean = Defaults.SHOW_THINGS,
    /** This display can call other rooms, and be called when it's on a wall ([Calls]). */
    val roomCalls: Boolean = Defaults.ROOM_CALLS,
    /** Camera mode ([CameraActivity]): this device may show the house's cameras. Which ones is the home's ([Cameras]). */
    val cameraMode: Boolean = Defaults.CAMERA_MODE,
    val speaking: Speaking = Defaults.SPEAKING,
    val hearing: Hearing = Defaults.HEARING,
    /** Only a watch sets this itself; everywhere else it's the home's. */
    val followUp: FollowUp = Defaults.FOLLOW_UP,
    val lockScreen: Boolean = Defaults.LOCK_SCREEN,
    val alerts: Boolean = Defaults.ALERTS,
    val widgetMood: Boolean = Defaults.WIDGET_MOOD,
    /** Her 3D figure is on this device's screens; there's only something to switch on once there's a model ([FigureShow]). */
    val figure: Boolean = false,
    val quickPrompts: List<String> = emptyList(),
    val schedules: List<Schedule> = emptyList(),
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

    /** Who turns your voice into text: Home Assistant or the phone. */
    fun hearing(c: Context): Hearing =
        enumPref(c, "hearing", Defaults.HEARING)

    /** Whether her replies are read aloud. */
    fun speaking(c: Context): Speaking =
        enumPref(c, "speaking", Defaults.SPEAKING)

    /** When the mic opens again after she answers. */
    fun followUp(c: Context): FollowUp =
        enumPref(c, "follow_up", Defaults.FOLLOW_UP)

    /** What makes her stop and listen while she's talking. */
    fun cuttingIn(c: Context): CuttingIn =
        enumPref(c, "cutting_in", Defaults.CUTTING_IN)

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
     * Settings → Return to defaults: what's set on this device back to how a new install starts, keeping what
     * connects Lena and what's yours. Kept: the Home Assistant connection (address and token), whether she listens for
     * her name and whether it shows the house's cameras (turning a microphone or a camera on or off is yours to decide,
     * never a reset's), and your quick and scheduled prompts. Whether this is the home screen is Android's setting, and
     * what every display shares is Home Assistant's ([SharedSettings]), so neither is touched.
     */
    fun defaultsKeeping(current: Settings): Settings = Settings(
        haServer = current.haServer,
        wakeWord = current.wakeWord,
        cameraMode = current.cameraMode,
        followUp = current.followUp,
        quickPrompts = current.quickPrompts,
        schedules = current.schedules,
    )

    /** Every setting at once, for the Settings screen. */
    fun load(c: Context) = Settings(
        haServer = haServer(c) ?: "",
        wakeWord = wakeWord(c),
        showThings = showThings(c),
        roomCalls = roomCalls(c),
        cameraMode = cameraMode(c),
        speaking = speaking(c),
        hearing = hearing(c),
        followUp = followUp(c),
        lockScreen = lockScreen(c),
        alerts = alerts(c),
        widgetMood = widgetMood(c),
        figure = figure(c),
        quickPrompts = quickPrompts(c),
        schedules = schedules(c),
    )

    /**
     * Saves every setting at once. Settings calls this on each change, so nothing is lost if you leave
     * mid-way.
     */
    fun save(c: Context, s: Settings) {
        val schedules = JSONArray(s.schedules.map { it.toJson() })
        edit(c)
            .putString("ha_server", s.haServer)
            .putBoolean("wake_word", s.wakeWord)
            .putBoolean("show_things", s.showThings)
            .putBoolean("room_calls", s.roomCalls)
            .putBoolean("cameras_on", s.cameraMode)
            .putString("speaking", s.speaking.name)
            .putString("hearing", s.hearing.name)
            // The home's anywhere but on a watch: Settings held open mustn't put an older one back.
            .apply { if (Watch.isWatch(c)) putString("follow_up", s.followUp.name) }
            .putBoolean("lock_screen", s.lockScreen)
            .putBoolean("alerts", s.alerts)
            .putBoolean("widget_mood", s.widgetMood)
            .putBoolean("figure", s.figure)
            .putString("quick_prompts", JSONArray(s.quickPrompts.filter { it.isNotBlank() }).toString())
            .putString("schedules", schedules.toString())
            .apply()
    }

    /** For [SharedSettings], which writes what Home Assistant says under the same names as they're read here. */
    internal fun edit(c: Context): SharedPreferences.Editor = p(c).edit()

    /** This phone checks Home Assistant every 15 minutes and tells you when she's worried. */
    fun alerts(c: Context): Boolean = p(c).getBoolean("alerts", Defaults.ALERTS)

    /** What the last alert was about, so the same worry isn't announced twice. */
    fun lastAlert(c: Context): String? = p(c).getString("last_alert", null)
    /** Remembers the last alert's reason, or clears it once the worry is gone. */
    fun setLastAlert(c: Context, reason: String?) = p(c).edit().putString("last_alert", reason).apply()

    /** Display mode and the screen saver listen for the wake word. */
    fun wakeWord(c: Context): Boolean = p(c).getBoolean("wake_word", Defaults.WAKE_WORD)

    /** The photo frame: whether the screensaver shows one, and of which album. */
    fun slides(c: Context): Slides = Slides(
        on = p(c).getBoolean("slides_on", false),
        album = p(c).getString("slides_album", "") ?: "",
        albumName = p(c).getString("slides_album_name", "") ?: "",
    )

    /** Whether camera mode is on: this device may show the house's cameras. */
    fun cameraMode(c: Context): Boolean = p(c).getBoolean("cameras_on", Defaults.CAMERA_MODE)

    /** The view camera mode opens with: the one used last on this device. */
    fun cameraView(c: Context): CameraView = enumPref(c, "cameras_view", Defaults.CAMERA_VIEW)
    fun setCameraView(c: Context, view: CameraView) = edit(c).putString("cameras_view", view.name).apply()

    /** Seconds without a touch before the wall display's screen saver; 0 never. */
    fun dimSeconds(c: Context): Int = p(c).getInt("dim_seconds", Defaults.DIM_SECONDS)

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

    /**
     * The sensors that say someone walked in, for bringing the dashboards back from the screensaver: the ones in this
     * display's room, as Home Assistant says ([SharedSettings]), or none. Before it has said, the one that was typed in
     * here up to v2026.12.23.5.
     */
    fun wakeSensors(c: Context): List<String> =
        if (p(c).contains("wake_sensors")) idList(c, "wake_sensors") else listOfNotNull(motionEntity(c).ifBlank { null })

    /** The sensor typed in up to v2026.12.23.5, or blank. */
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
