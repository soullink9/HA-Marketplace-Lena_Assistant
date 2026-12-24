package io.github.soullink9.lena

import android.content.Context
import android.content.SharedPreferences
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import org.json.JSONArray
import org.json.JSONObject

/**
 * What's the same on every display, set once in Home Assistant (the Lena integration, Configure → Displays): her wake
 * word and how sure she must be of it, keep listening, cutting in, her look, the screensaver and its album, which
 * cameras may be shown, the sensors that say someone walked in, whose speech-to-text and voice she uses, and where
 * updates come from. It comes with every sync ([DisplaySync]), is kept under the names [Prefs], [Room], [Cameras] and
 * [Updates] read, and stays as it is while Home Assistant can't be reached.
 *
 * Up to v2026.12.23.5 each device had its own. An app updated from there says once what it had ([had]), so the home
 * starts from that instead of from the defaults (display_settings.adopt in the integration), and goes by its own until
 * it has been answered. An integration that knows nothing of this answers without settings, and nothing changes.
 *
 * Whether this device listens, looks or shows cameras at all never comes from there: that's asked on the device.
 */
object SharedSettings {
    private fun p(c: Context) = c.getSharedPreferences("lena_shared", Context.MODE_PRIVATE)

    /** Goes up with every change that came from Home Assistant, for what's on screen or listening meanwhile. */
    private val counted = MutableStateFlow(0)
    val changes: StateFlow<Int> get() = counted

    /** At the app's start: an app that knew Home Assistant before it knew of this has settings to report. */
    fun start(c: Context) {
        if (!p(c).contains(HAD)) p(c).edit().putBoolean(HAD, Prefs.haServer(c) != null && !Watch.isWatch(c)).apply()
    }

    /** What was set here before, to send with the sync until it's answered; null once it has been, or with nothing to say. */
    fun had(c: Context): JSONObject? {
        if (!p(c).getBoolean(HAD, false)) return null
        val slides = Prefs.slides(c)
        return JSONObject()
            .put("wake_word", Prefs.wakePhrase(c).name.lowercase())
            .put("wake_sensitivity", Prefs.wakeSensitivity(c).name.lowercase())
            .put("keep_listening", Prefs.followUp(c).name.lowercase())
            .put("cutting_in", Prefs.cuttingIn(c).name.lowercase())
            .put("look", Prefs.askStyle(c).name.lowercase())
            .put("screensaver_after", Prefs.dimSeconds(c))
            .put("photos", slides.on).put("album", slides.album).put("album_name", slides.albumName)
            // Only from a device that shows cameras: what's left on a list nobody sees says nothing.
            .apply { if (Prefs.cameraMode(c)) put("cameras", JSONArray(Cameras.included(c))) }
            .put("wake_sensor", Prefs.motionEntity(c).trim())
            .put("speak_sensor", Room.briefingSensor(c).trim())
            .put("updates", Updates.giteaAddress(c))
    }

    /** Whether Home Assistant has sent them yet. */
    fun arrived(c: Context): Boolean = p(c).contains(LAST)

    /**
     * The settings Home Assistant answered with. Only what's new is written. What this app doesn't know (a look from a
     * newer integration) leaves things as they are. A watch takes only how she hears, speaks and updates: it has its
     * own two settings, and none of the rest.
     */
    @Synchronized
    fun take(c: Context, settings: JSONObject) {
        val said = settings.toString()
        if (p(c).getString(LAST, null) == said) return
        if (!Watch.isWatch(c)) {
            Prefs.edit(c).apply {
                choice<WakePhrase>("wake_phrase", settings, "wake_word")
                choice<WakeSensitivity>("wake_sensitivity", settings, "wake_sensitivity")
                choice<FollowUp>("follow_up", settings, "keep_listening")
                choice<CuttingIn>("cutting_in", settings, "cutting_in")
                choice<AskStyle>("ask_style", settings, "look")
                if (settings.has("screensaver_after")) putInt("dim_seconds", settings.optInt("screensaver_after").coerceAtLeast(0))
                if (settings.has("photos")) {
                    putBoolean("slides_on", settings.optBoolean("photos"))
                    putString("slides_album", settings.optString("album"))
                    putString("slides_album_name", settings.optString("album_name"))
                }
                texts(settings, "wake_screen")?.let { putString("wake_sensors", JSONArray(it).toString()) }
            }.apply()
            texts(settings, "cameras")?.let { Cameras.setIncluded(c, it) }
            texts(settings, "speak_first")?.let { Room.setSpeakSensors(c, it) }
        }
        settings.optJSONObject("speech")?.takeIf { it.length() > 0 }?.let { speech ->
            fun text(name: String) = if (speech.isNull(name)) "" else speech.optString(name)
            Room.setSpeech(c, HaHearing(text("stt"), text("stt_language")), HaVoice(text("tts"), text("tts_language"), text("tts_voice")))
        }
        // Only an address Lena can use ([UpdateSource]); what's downloaded is checked against the signing key either way.
        if (settings.has("updates")) settings.optString("updates").let { if (UpdateSource.from(it) != null) Updates.setGiteaAddress(c, it) }
        p(c).edit().putString(LAST, said).putBoolean(HAD, false).apply()
        counted.value++
    }

    /** Puts a choice under [key] by its name in the app, when Home Assistant's [name] is one the app knows. */
    private inline fun <reified E : Enum<E>> SharedPreferences.Editor.choice(key: String, settings: JSONObject, name: String) {
        val said = settings.optString(name)
        enumValues<E>().firstOrNull { it.name.equals(said, ignoreCase = true) }?.let { putString(key, it.name) }
    }

    /** A list of ids, or null when it isn't there. */
    private fun texts(settings: JSONObject, name: String): List<String>? =
        settings.optJSONArray(name)?.let { a -> List(a.length()) { a.optString(it) }.filter { it.isNotBlank() } }

    private const val HAD = "had"
    private const val LAST = "last"
}
