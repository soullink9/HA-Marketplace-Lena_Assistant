package io.github.soullink9.lena

import android.content.Context
import android.os.Build
import android.os.SystemClock
import android.provider.Settings as AndroidSettings
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.util.UUID

/** A media player in Home Assistant. [musicAssistant]: Music Assistant's, which plays music by name. */
data class Speaker(val entityId: String, val name: String, val musicAssistant: Boolean)

/**
 * This display as Home Assistant knows it: its device (under the Lena integration), the room you put it
 * in there, that room's speakers, and the Announcement entity that lena.announce fires.
 */
data class RoomInfo(
    val deviceId: String,
    val name: String,
    val area: String?,
    val speakers: List<Speaker>,
    /** Its Assist satellite in Home Assistant (assist_satellite.…), once it's there. */
    val satellite: String?,
)

/**
 * Where this display is, like a Home Assistant Voice satellite: the app registers itself with the Lena
 * integration as a display (a device you put in a room in Home Assistant), and from then on:
 *
 * - Assist is told which device it's hearing from, so "turn on the lights" means this room's, and music
 *   asked for without a room plays in it.
 * - Announcements (lena.announce) for this display are spoken here ([DisplaySync]).
 *
 * The registration is checked again every [REFRESH_MS], so moving the display to another room in Home
 * Assistant reaches the app within minutes.
 */
object Room {
    private const val PREFS = "lena_room"
    private const val REFRESH_MS = 10 * 60_000L

    private val current = MutableStateFlow<RoomInfo?>(null)
    private var loaded = false
    @Volatile private var lastRefresh = 0L

    /** This display as last seen in Home Assistant, or null before it's registered (or without Lena there). */
    fun info(c: Context): StateFlow<RoomInfo?> {
        if (!loaded) {
            loaded = true
            current.value = p(c).getString("info", null)?.let { runCatching { parse(JSONObject(it)) }.getOrNull() }
        }
        return current
    }

    /** This app's own id for its display, made once. */
    fun id(c: Context): String {
        p(c).getString("id", null)?.let { return it }
        val id = UUID.randomUUID().toString()
        p(c).edit().putString("id", id).apply()
        return id
    }

    /** The name the display gets in Home Assistant: the device's name in Android's settings, or its model. */
    fun deviceName(c: Context): String =
        runCatching { AndroidSettings.Global.getString(c.contentResolver, AndroidSettings.Global.DEVICE_NAME) }.getOrNull()
            ?.takeIf { it.isNotBlank() } ?: Build.MODEL

    /**
     * Registers this display with the Lena integration (or reads it, once it's there) and keeps what it
     * says. At most every ten minutes unless [force]. Without Home Assistant or the integration, it
     * forgets the room.
     */
    suspend fun refresh(c: Context, force: Boolean = false) {
        if (!force && SystemClock.elapsedRealtime() - lastRefresh < REFRESH_MS && lastRefresh != 0L) return
        val ha = HomeAssistant.from(c)
        if (ha == null) {
            save(c, null)
            return
        }
        lastRefresh = SystemClock.elapsedRealtime()
        try {
            val info = parse(ha.registerDisplay(id(c), deviceName(c), Showing.camera(c), Storytime.can(c), Games.can(c), Calls.can(c)))
            if (info != current.value) Logs.i("Room", "This display: ${info.name}, ${info.area ?: "no room yet"}")
            save(c, info)
        } catch (e: IOException) {
            if (e.message == "HTTP 404") save(c, null) // the integration isn't there (or is too old)
            else Logs.w("Room", "Couldn't check this display's room", e)
        } catch (e: Exception) {
            Logs.w("Room", "Couldn't check this display's room", e)
        }
    }

    /** Whose speech-to-text hears you, and whose voice she has: those of Lena's voice assistant ([SharedSettings]). */
    fun hearing(c: Context) = HaHearing(text(c, "stt_engine"), text(c, "stt_language"))
    fun voice(c: Context) = HaVoice(text(c, "voice_engine"), text(c, "voice_language"), text(c, "voice_name"))

    fun setSpeech(c: Context, hearing: HaHearing, voice: HaVoice) {
        p(c).edit().putString("stt_engine", hearing.engine).putString("stt_language", hearing.language)
            .putString("voice_engine", voice.engine).putString("voice_language", voice.language).putString("voice_name", voice.name).apply()
    }

    private fun text(c: Context, key: String): String = p(c).getString(key, "") ?: ""

    /** The Home Assistant speaker she speaks on (Where she speaks), or "" for this device. */
    fun voiceSpeaker(c: Context): String = text(c, "voice_speaker")

    /** Chooses the speaker; "" means she speaks on this device again. */
    fun chooseVoiceSpeaker(c: Context, speaker: String) {
        p(c).edit().putString("voice_speaker", speaker).apply()
    }

    /** Whether everything she says goes to a Home Assistant speaker instead of this device. */
    fun speaksThroughSpeaker(c: Context): Boolean = voiceSpeaker(c).isNotBlank() && HomeAssistant.from(c) != null

    /**
     * The sensors that make her speak first when someone walks in: the ones in this display's room, as Home Assistant
     * says ([SharedSettings]), or none where she isn't to. Before it has said, the one typed in here before.
     */
    fun speakSensors(c: Context): List<String> {
        val said = p(c).getString("speak_sensors", null) ?: return listOfNotNull(briefingSensor(c).ifBlank { null })
        return runCatching { JSONArray(said).let { a -> List(a.length()) { a.getString(it) } } }.getOrDefault(emptyList())
    }

    fun setSpeakSensors(c: Context, sensors: List<String>) {
        p(c).edit().putString("speak_sensors", JSONArray(sensors).toString()).apply()
    }

    /** The sensor typed in up to v2026.12.23.5, or "". */
    fun briefingSensor(c: Context): String = text(c, "briefing_sensor")

    private fun save(c: Context, info: RoomInfo?) {
        current.value = info
        loaded = true
        p(c).edit().apply {
            if (info == null) remove("info") else putString("info", toJson(info).toString())
        }.apply()
    }

    private fun parse(o: JSONObject): RoomInfo {
        val speakers = o.optJSONArray("speakers") ?: JSONArray()
        return RoomInfo(
            deviceId = o.getString("device_id"),
            name = o.optString("name"),
            area = o.optJSONObject("area")?.optString("name")?.ifBlank { null },
            speakers = List(speakers.length()) { i ->
                val s = speakers.getJSONObject(i)
                Speaker(s.optString("entity_id"), s.optString("name"), s.optBoolean("music_assistant"))
            },
            satellite = o.optString("satellite").takeIf { it.isNotBlank() && !o.isNull("satellite") },
        )
    }

    private fun toJson(info: RoomInfo): JSONObject = JSONObject()
        .put("device_id", info.deviceId)
        .put("name", info.name)
        .put("area", info.area?.let { JSONObject().put("name", it) } ?: JSONObject.NULL)
        .put("speakers", JSONArray().apply {
            info.speakers.forEach { put(JSONObject().put("entity_id", it.entityId).put("name", it.name).put("music_assistant", it.musicAssistant)) }
        })
        .put("satellite", info.satellite ?: JSONObject.NULL)

    private fun p(c: Context) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
}
