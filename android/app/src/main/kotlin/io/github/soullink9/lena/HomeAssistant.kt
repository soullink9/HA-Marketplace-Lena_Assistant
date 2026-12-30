package io.github.soullink9.lena

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import androidx.compose.foundation.layout.Column
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec
import kotlin.math.roundToInt

// HaAuthException, HaForbiddenException and HaHttpException are in Retry.kt, with the rules for trying again.

/** How Lena feels right now, from her helpers in Home Assistant. */
data class Feelings(val mood: String, val moodWhy: String, val energy: String, val moment: String?, val momentWhy: String)

/** The weather at home, from the weather entity chosen in the Lena integration. */
data class Weather(val condition: String, val temperature: Double?, val unit: String)

/** A worry someone snoozed (lena.snooze_worries): its entity, its name ("Front door") and when the snooze ends. */
data class SnoozedWorry(val entityId: String, val name: String, val until: Long)

/** How she feels, the weather and the worries snoozed for now, together, for the display. */
data class HouseNow(val feelings: Feelings?, val weather: Weather?, val snoozed: List<SnoozedWorry> = emptyList())

/** Assist's answer, and the conversation it belongs to (sent back with the next question, to continue it). */
data class AssistReply(val speech: String, val conversationId: String?)

/**
 * Lena's conversation agents, as the Lena integration names them: [agent], the one its setup made, and [talking], the
 * one that answers what's spoken to her without thinking first. Null when there's none.
 * With them, her voice with feeling ([voice]), null while it's off.
 */
data class LenaAgents(val agent: String?, val talking: String?, val voice: FeelingVoice? = null) {
    /** Whom to ask: hers, and for something [spoken], the one that answers it quickly. */
    fun pick(spoken: Boolean): String? = if (spoken) talking ?: agent else agent
}

/**
 * Which of Home Assistant's speech-to-text engines hears you, and in which language: the ones of Lena's voice assistant
 * there. Blank for the first engine, and for the language that suits it.
 */
data class HaHearing(val engine: String = "", val language: String = "")

/** Which of Home Assistant's text-to-speech engines she speaks with, its language and which of its voices; blank for the first, and for its own. */
data class HaVoice(val engine: String = "", val language: String = "", val name: String = "")

/** When Lena's agents were last looked up, and what they were ([HomeAssistant.lenaAgents]). */
@Volatile
private var lenaAgentsFound: Pair<Long, LenaAgents>? = null

/**
 * The optional link to your Home Assistant, where Lena's feelings and shared memory live.
 *
 * Uses a long-lived access token you paste into settings. It's stored encrypted with a key that
 * never leaves the phone's keystore, and sent only to the Home Assistant address you enter.
 */
class HomeAssistant(
    server: String,
    private val token: String,
    /** For waiting on the network before trying a dropped request again; null waits only the fixed pauses. */
    private val context: Context? = null,
) {

    private val base = server.trimEnd('/')

    companion object {
        /** A media player's feature: it can be sent something to play (MediaPlayerEntityFeature.PLAY_MEDIA). */
        private const val PLAY_MEDIA = 512

        /** The neutral moment, when nothing in particular just happened. */
        const val NO_MOMENT = "Nothing"

        /** Null until both an address and a token are set. */
        fun from(c: Context): HomeAssistant? {
            val url = Prefs.haServer(c) ?: return null
            val token = Secrets.get(c, Secrets.HA_TOKEN) ?: return null
            return HomeAssistant(url, token, c.applicationContext)
        }
    }

    /**
     * One request to Home Assistant with the token. A 401 means the token was refused and a 403 that Home
     * Assistant won't talk to this device, which the screens report differently from Home Assistant being
     * unreachable. A dropped connection is tried again once the network is back (see [Connections.retrying]).
     */
    private suspend fun call(
        method: String,
        path: String,
        body: JSONObject? = null,
        readTimeoutMs: Int = 30_000, // a large album takes a moment to list
    ): String = Connections.retrying(context, method, "Home Assistant $method ${path.substringBefore('?')}") {
        callOnce(method, path, body, readTimeoutMs)
    }

    /** One request, as [call] describes; [call] tries it again if the connection dropped. */
    private suspend fun callOnce(
        method: String,
        path: String,
        body: JSONObject?,
        readTimeoutMs: Int,
    ): String = withContext(Dispatchers.IO) {
        val conn = URL(base + path).openConnection() as HttpURLConnection
        try {
            conn.requestMethod = method
            conn.instanceFollowRedirects = false
            conn.connectTimeout = 8_000
            conn.readTimeout = readTimeoutMs
            conn.setRequestProperty("Authorization", "Bearer $token")
            conn.setRequestProperty("Accept", "application/json")
            if (body != null) {
                conn.doOutput = true
                conn.setRequestProperty("Content-Type", "application/json")
                conn.outputStream.use { it.write(body.toString().toByteArray()) }
            }
            val code = try {
                conn.responseCode
            } catch (e: IOException) {
                if (!Outage.failed(e)) Logs.w("Home Assistant", "$method ${path.substringBefore('?')} failed", e)
                throw e
            }
            if (code == 403) {
                // The Lena integration refuses a user that isn't allowed to use her (its message says how to
                // fix it); any other 403 is Home Assistant, or something in front of it, refusing the device.
                val lena = if (path.startsWith("/api/lena/")) {
                    runCatching { conn.errorStream?.use { JSONObject(String(it.readBytes())).optString("message") } }
                        .getOrNull()?.ifBlank { null }
                } else null
                Logs.w("Home Assistant", "$method ${path.substringBefore('?')}: " +
                    (lena ?: "Home Assistant won't talk to this device") + " (HTTP 403)")
                throw HaForbiddenException(lena)
            }
            if (code == 401) {
                Logs.w("Home Assistant", "$method ${path.substringBefore('?')}: the token wasn't accepted (HTTP $code)")
                throw HaAuthException()
            }
            val text = (if (code in 200..299) conn.inputStream else conn.errorStream)?.use { String(it.readBytes()) } ?: ""
            if (code !in 200..299) {
                val failure = HaHttpException(code, said(text))
                if (!Outage.failed(failure)) Logs.w("Home Assistant", "$method ${path.substringBefore('?')} failed", failure)
                throw failure
            }
            Outage.answered()
            text
        } finally {
            conn.disconnect()
        }
    }

    /**
     * The status of [conn]'s answer. Not reaching Home Assistant at all goes in the log as an [Outage];
     * the caller says what else went wrong.
     */
    private fun answer(conn: HttpURLConnection): Int = try {
        conn.responseCode
    } catch (e: IOException) {
        Outage.failed(e)
        throw e
    }

    /**
     * What Home Assistant said with an error, for the log: its JSON "message", or a short plain text. A
     * proxy's HTML error page says nothing the status doesn't, so it's left out.
     */
    private fun said(text: String): String? {
        runCatching { JSONObject(text).optString("message") }.getOrNull()?.ifBlank { null }?.let { return it.take(200) }
        val plain = text.trim()
        if (plain.isEmpty() || plain.startsWith("<") || plain.contains("<html", ignoreCase = true)) return null
        return plain.lines().first().take(120)
    }

    /** A full address for a path Home Assistant gave (its own sounds and voices start with /api/). */
    fun absolute(url: String): String = if (url.startsWith("http://") || url.startsWith("https://")) url else base + url

    /** Encodes part of a path. */
    private fun enc(s: String) = URLEncoder.encode(s, "UTF-8")

    /**
     * A file from Home Assistant itself (only paths on it, so the token never goes elsewhere): photos for the
     * slideshow, camera still pictures. Tried again like any other request ([Connections.retrying]). An error answer is
     * logged here unless [log] is false, for a caller that logs it itself.
     */
    suspend fun bytes(path: String, log: Boolean = true): ByteArray = Connections.retrying(context, "GET", "Home Assistant GET ${path.substringBefore('?')}") {
        bytesOnce(path, log)
    }

    private suspend fun bytesOnce(path: String, log: Boolean): ByteArray = withContext(Dispatchers.IO) {
        require(path.startsWith("/") && !path.startsWith("//")) { "Not a Home Assistant path" }
        val conn = URL(base + path).openConnection() as HttpURLConnection
        try {
            conn.instanceFollowRedirects = false
            conn.connectTimeout = 8_000
            conn.readTimeout = 30_000
            conn.setRequestProperty("Authorization", "Bearer $token")
            val code = answer(conn)
            if (code == 403) throw HaForbiddenException()
            if (code == 401) throw HaAuthException()
            if (code !in 200..299) {
                val failure = HaHttpException(code, conn.errorStream?.use { said(String(it.readBytes())) })
                if (!Outage.failed(failure) && log) Logs.w("Home Assistant", "GET ${path.substringBefore('?')} failed", failure)
                throw failure
            }
            Outage.answered()
            conn.inputStream.use { it.readBytes() }
        } finally {
            conn.disconnect()
        }
    }

    /**
     * A stream from Home Assistant itself (only paths on it, so the token never goes elsewhere), open and
     * ready to read as it comes: camera mode's moving pictures ([CameraLive]). Blocking; call it off the main
     * thread. The caller reads it and disconnects it; disconnecting from another thread ends a read under way.
     * Not tried again: a stream that ends is the caller's to start again or give up on.
     */
    fun openStream(path: String): HttpURLConnection {
        require(path.startsWith("/") && !path.startsWith("//")) { "Not a Home Assistant path" }
        val conn = URL(base + path).openConnection() as HttpURLConnection
        try {
            conn.instanceFollowRedirects = false
            conn.connectTimeout = 8_000
            conn.readTimeout = 30_000
            conn.setRequestProperty("Authorization", "Bearer $token")
            val code = answer(conn)
            if (code == 403) throw HaForbiddenException()
            if (code == 401) throw HaAuthException()
            if (code !in 200..299) {
                val failure = HaHttpException(code, null)
                if (!Outage.failed(failure)) Logs.w("Home Assistant", "GET ${path.substringBefore('?')} failed", failure)
                throw failure
            }
            Outage.answered()
            return conn
        } catch (e: Exception) {
            conn.disconnect()
            throw e
        }
    }

    /** The language each speech-to-text engine was found to take, so it's asked only once. */
    private val sttLanguages = mutableMapOf<String, String>()

    /**
     * Turns speech into text with one of Home Assistant's speech-to-text engines (an stt entity, the same
     * its voice assistants use): 16 kHz, 16-bit mono PCM, as a Home Assistant Voice satellite sends it.
     * Returns "" when it heard nothing.
     */
    suspend fun transcribe(chosen: HaHearing, pcm: ByteArray): String = withContext(Dispatchers.IO) {
        val engine = chosen.engine
        val language = chosen.language.ifBlank { sttLanguages[engine] ?: sttLanguage(engine).also { sttLanguages[engine] = it } }
        val conn = URL("$base/api/stt/${enc(engine)}").openConnection() as HttpURLConnection
        try {
            conn.requestMethod = "POST"
            conn.instanceFollowRedirects = false
            conn.connectTimeout = 8_000
            conn.readTimeout = 60_000
            conn.doOutput = true
            conn.setFixedLengthStreamingMode(pcm.size)
            conn.setRequestProperty("Authorization", "Bearer $token")
            conn.setRequestProperty("Content-Type", "application/octet-stream")
            conn.setRequestProperty("X-Speech-Content",
                "format=wav; codec=pcm; sample_rate=16000; bit_rate=16; channel=1; language=$language")
            conn.outputStream.use { it.write(pcm) }
            val code = conn.responseCode
            if (code == 403) throw HaForbiddenException()
            if (code == 401) throw HaAuthException()
            val text = (if (code in 200..299) conn.inputStream else conn.errorStream)?.use { String(it.readBytes()) } ?: ""
            if (code !in 200..299) {
                val failure = HaHttpException(code, said(text))
                if (!Outage.failed(failure)) Logs.w("Home Assistant", "Speech-to-text ($engine) failed", failure)
                throw failure
            }
            val reply = JSONObject(text)
            if (reply.optString("result") != "success") "" else reply.optString("text")
        } finally {
            conn.disconnect()
        }
    }

    /**
     * The language to ask an engine for: Home Assistant's own (its general settings), in the engine's own
     * spelling ("en" or "en-US"), or the engine's first.
     */
    private suspend fun sttLanguage(engine: String): String {
        val house = runCatching { JSONObject(call("GET", "/api/config")).optString("language") }.getOrNull()?.ifBlank { null } ?: "en"
        val offered = runCatching { JSONObject(call("GET", "/api/stt/${enc(engine)}")).optJSONArray("languages") }.getOrNull()
        val languages = List(offered?.length() ?: 0) { offered!!.optString(it) }.filter { it.isNotBlank() }
        return languages.firstOrNull { it.equals(house, ignoreCase = true) }
            ?: languages.firstOrNull { it.lowercase().replace('_', '-').startsWith(house.lowercase() + "-") }
            ?: languages.firstOrNull { house.lowercase().startsWith(it.lowercase()) }
            ?: languages.firstOrNull()
            ?: house
    }

    /** Home Assistant's speech-to-text engines (stt entities), by name. */
    suspend fun sttEngines(): List<Speaker> {
        val states = JSONArray(call("GET", "/api/states"))
        return List(states.length()) { states.getJSONObject(it) }
            .filter { it.optString("entity_id").startsWith("stt.") }
            .map { o ->
                val id = o.optString("entity_id")
                Speaker(id, o.optJSONObject("attributes")?.optString("friendly_name")?.ifBlank { null } ?: id, false)
            }
            .sortedBy { it.name.lowercase() }
    }

    /** The photos in a folder, as paths on Home Assistant, for a screen whose longer side is [long] dots (0: small ones will do). */
    suspend fun photos(id: String, long: Int): List<String> {
        val a = JSONObject(call("GET", "/api/lena/media?id=${enc(id)}&photos=1&long=$long")).optJSONArray("photos") ?: JSONArray()
        return List(a.length()) { a.getString(it) }.filter { it.startsWith("/") && !it.startsWith("//") }
    }

    /**
     * Why Home Assistant has no picture for a photo from [photos], as a sentence that doesn't name the photo:
     * the Lena integration asks Immich, since Home Assistant answers a bare 404 whatever the reason. Null when
     * it can't say (not Immich's photo, or an integration from before 2026.12.21.3).
     */
    suspend fun whyMissing(photo: String): String? {
        val answer = JSONObject(call("GET", "/api/lena/media?missing=${enc(photo)}"))
        return if (answer.isNull("why")) null else answer.optString("why").ifBlank { null }
    }

    /**
     * Sends what you said or typed to Assist (Home Assistant's /api/conversation/process) and returns its
     * spoken answer. [agentId] null uses the agent picked in Home Assistant's own Assist settings;
     * [conversationId] continues an earlier conversation, so the agent remembers what was just said. An
     * AI agent can take a while to answer, hence the long wait. The language is Home Assistant's own.
     * [deviceId] is this display's device ([Room]), so Assist knows which room it's hearing from, as with a
     * Home Assistant Voice satellite.
     */
    suspend fun converse(text: String, agentId: String?, conversationId: String?, deviceId: String? = null): AssistReply {
        val body = JSONObject().put("text", text)
        if (agentId != null) body.put("agent_id", agentId)
        if (deviceId != null) body.put("device_id", deviceId)
        if (conversationId != null) body.put("conversation_id", conversationId)
        val r = JSONObject(call("POST", "/api/conversation/process", body, readTimeoutMs = 180_000))
        val speech = r.optJSONObject("response")
            ?.optJSONObject("speech")
            ?.optJSONObject("plain")
            ?.optString("speech")
            .orEmpty()
        val conversation = r.optString("conversation_id").takeIf { it.isNotBlank() && !r.isNull("conversation_id") }
        return AssistReply(speech, conversation)
    }

    /**
     * Registers this app as one of Lena's displays (or reads it, once registered) with the Lena integration's
     * /api/lena/display: its device, room, the room's speakers and its Announcement entity. [camera]: whether it
     * has one she may look through ([Showing.camera]); [stories]: whether it can tell a story ([Storytime.can]);
     * [games]: whether it shows games ([Games.can]); [calls]: whether it can have calls with other rooms ([Calls.can]). Throws IOException("HTTP 404") without the
     * integration.
     */
    suspend fun registerDisplay(id: String, name: String, camera: String, stories: Boolean, games: Boolean, calls: Boolean): JSONObject =
        JSONObject(call("POST", "/api/lena/display", JSONObject().put("id", id).put("name", name).put("camera", camera).put("stories", stories).put("games", games)
            .put("calls", calls)))

    /** The rooms this display ([id]) can call now, and which of them can't be right now ([CallPlace.state]). */
    suspend fun callPlaces(id: String): List<CallPlace> {
        val places = JSONObject(call("POST", "/api/lena/call", JSONObject().put("id", id))).optJSONArray("places") ?: JSONArray()
        return List(places.length()) { i -> places.getJSONObject(i).let { CallPlace(it.getString("name"), it.optString("state")) } }
    }

    /**
     * Calls the room [to] from this display, and returns the call's id, for [callLink]. [anyway]: also when it should be
     * quiet there. Throws [HaHttpException] with 409 when it can't be called now. Asked once: a call that's asked for
     * twice is two calls.
     */
    suspend fun startCall(id: String, to: String, video: Boolean, anyway: Boolean): String =
        JSONObject(callOnce("POST", "/api/lena/call", JSONObject().put("id", id).put("to", to).put("video", video).put("anyway", anyway),
            readTimeoutMs = 10_000)).getString("call")

    /** Doesn't answer the [call] that's ringing on this display. */
    suspend fun declineCall(id: String, call: String) {
        call("POST", "/api/lena/call", JSONObject().put("id", id).put("decline", call), readTimeoutMs = 10_000)
    }

    /** This display's side of [call], not opened yet: starting it, or answering it. */
    fun callLink(id: String, call: String, listener: CallLink.Listener): CallLink = CallLink(
        base.replaceFirst("https://", "wss://").replaceFirst("http://", "ws://") + "/api/lena/call/" + call,
        mapOf("Authorization" to "Bearer $token", "X-Lena-Display" to id), listener,
    )

    /**
     * Snoozes what's worrying her right now for [minutes] (lena.snooze_worries): while snoozed, a door left
     * open or unlocked doesn't worry her, so the banner goes, on every display, and the bar shows it counting
     * down instead. When the time is up and it's still open, she's worried again. 0 minutes with an [entityId]
     * ends that one's snooze now.
     */
    suspend fun snoozeWorries(minutes: Int, entityId: String? = null) {
        call("POST", "/api/services/lena/snooze_worries", JSONObject().put("minutes", minutes).apply {
            if (entityId != null) put("entity_id", entityId)
        })
    }

    /**
     * Has a media player play what Home Assistant's text-to-speech made at [path] ([speechPath]): as an announcement
     * ([announce], which Music Assistant can make at a [volume] of its own), or like any other sound. Returns once Home Assistant is done with it, which for some speakers is
     * when it has started and for others when it's over.
     */
    suspend fun play(speaker: String, path: String, announce: Boolean, volume: Int? = null) {
        val body = JSONObject().put("entity_id", speaker).put("media_content_type", "music")
            .put("media_content_id", "media-source://tts/-stream-/" + path.substringAfterLast('/'))
        if (announce) body.put("announce", true) else body.put("enqueue", "replace")
        if (volume != null) body.put("extra", JSONObject().put("announce_volume", volume))
        call("POST", "/api/services/media_player/play_media", body, readTimeoutMs = 10 * 60_000)
    }

    /** How a media player is doing right now, for speaking on it. */
    suspend fun speakerNow(speaker: String): SpeakerNow {
        val now = stateWithAttributes(speaker) ?: throw IOException("Home Assistant doesn't have $speaker any more")
        val about = now.optJSONObject("attributes") ?: JSONObject()
        return SpeakerNow(now.optString("state"), about.optString("media_content_id"), music = about.has("mass_player_type"),
            together = about.optJSONArray("group_members")?.length() ?: 0, muted = about.optBoolean("is_volume_muted"),
            volume = volumeOf(about))
    }

    /**
     * [text] spoken by Home Assistant's text-to-speech [voice] (Piper, Cloud...), as audio for
     * this device to play: Home Assistant makes it (POST /api/tts_get_url) and the file comes from its own
     * address ([bytes]). [feeling] is only for her voice with feeling ([FeelingVoice]): how to say it, where this
     * device knows better than Home Assistant (hushed in a bedroom at night); null leaves it to how she feels.
     */
    suspend fun speech(voice: HaVoice, text: String, feeling: String? = null): ByteArray = bytes(speechPath(voice, text, feeling))

    /** The same, only where it is: Home Assistant makes it once, for whoever asks for it there. */
    suspend fun speechPath(voice: HaVoice, text: String, feeling: String? = null): String {
        val r = JSONObject(call("POST", "/api/tts_get_url", JSONObject()
            .put("engine_id", voice.engine).put("message", text).put("cache", true)
            .manner(voice, feeling), readTimeoutMs = 60_000))
        return r.optString("path").takeIf { it.startsWith("/") }
            ?: throw IOException("Home Assistant's text-to-speech didn't give an address")
    }

    /**
     * Her answer for a speaker, while she's still writing it (POST /api/lena/say): [piece] is its first sentence.
     * Null when this Home Assistant's Lena integration doesn't know that yet.
     */
    suspend fun startSaying(voice: HaVoice, piece: String, feeling: String?): Growing? = try {
        val r = JSONObject(call("POST", "/api/lena/say", JSONObject().put("engine", voice.engine).put("piece", piece).manner(voice, feeling), readTimeoutMs = 60_000))
        Growing(r.getString("id"), r.getString("path"))
    } catch (e: HaHttpException) {
        if (e.code == 404) null else throw e
    }

    /** An answer she's saying while she writes: its [id], and where its sound is. */
    class Growing(val id: String, val path: String)

    /** Adds a sentence ([piece]) to it, and says where in the sound it starts, in milliseconds, once that's known. */
    suspend fun sayAlso(growing: Growing, piece: String): Long =
        JSONObject(call("POST", "/api/lena/say", JSONObject().put("id", growing.id).put("piece", piece), readTimeoutMs = 5 * 60_000)).getLong("at")

    /** That was all of it. */
    suspend fun saidAll(growing: Growing) {
        call("POST", "/api/lena/say", JSONObject().put("id", growing.id).put("end", true))
    }

    /** Adds the language and options of a [voice], and how to say it. */
    private fun JSONObject.manner(voice: HaVoice, feeling: String?) = apply {
        if (voice.language.isNotBlank()) put("language", voice.language)
        val options = JSONObject()
        if (voice.name.isNotBlank()) options.put("voice", voice.name)
        if (feeling != null) options.put("feeling", feeling)
        if (options.length() > 0) put("options", options)
    }

    /** Cancels one of Home Assistant's timers by its id (lena.cancel_timer). */
    suspend fun cancelHaTimer(timerId: String) {
        call("POST", "/api/services/lena/cancel_timer", JSONObject().put("timer_id", timerId))
    }

    /** Pauses or resumes one of Home Assistant's timers by its id (lena.pause_timer, lena.resume_timer). */
    suspend fun pauseHaTimer(timerId: String, paused: Boolean) {
        call("POST", "/api/services/lena/${if (paused) "pause_timer" else "resume_timer"}", JSONObject().put("timer_id", timerId))
    }

    /** Stops a media player (her voice on a speaker, when you stop her). */
    suspend fun stopPlaying(speaker: String) {
        call("POST", "/api/services/media_player/media_stop", JSONObject().put("entity_id", speaker))
    }

    /** Mutes a media player, or not any more. */
    suspend fun muteSpeaker(speaker: String, on: Boolean) {
        call("POST", "/api/services/media_player/volume_mute", JSONObject().put("entity_id", speaker).put("is_volume_muted", on))
    }

    /** Sets a media player's volume (0 to 100). */
    suspend fun setSpeakerVolume(speaker: String, percent: Int) {
        call("POST", "/api/services/media_player/volume_set", JSONObject()
            .put("entity_id", speaker).put("volume_level", percent.coerceIn(0, 100) / 100.0))
    }

    /** A media player's volume (0 to 100), or null if it doesn't say. */
    suspend fun speakerVolume(speaker: String): Int? =
        stateWithAttributes(speaker)?.optJSONObject("attributes")?.let(::volumeOf)

    private fun volumeOf(attributes: JSONObject): Int? =
        attributes.optDouble("volume_level").takeIf { it.isFinite() }?.let { (it * 100).roundToInt() }

    /**
     * Home Assistant's text-to-speech voices (tts entities), by name. Her voice with feeling isn't
     * one to choose: it's used by itself in place of the everyday voice ([feelingVoice]). While it's on, that everyday
     * voice comes first, as it's the one that speaks where none is chosen, and the engine behind the feeling last.
     */
    suspend fun voices(): List<Speaker> {
        val states = JSONArray(call("GET", "/api/states"))
        val all = List(states.length()) { states.getJSONObject(it) }.filter { it.optString("entity_id").startsWith("tts.") }
        val (hers, voices) = all.partition { it.optJSONObject("attributes")?.has("feeling_voice") == true }
        val behind = hers.firstOrNull()?.optJSONObject("attributes")
        return voices
            .map { o ->
                val id = o.optString("entity_id")
                Speaker(id, o.optJSONObject("attributes")?.optString("friendly_name")?.ifBlank { null } ?: id, false)
            }
            .sortedWith(compareBy<Speaker>({ it.entityId != behind?.optString("everyday_voice") }, { it.entityId == behind?.optString("feeling_voice") },
                { it.name.lowercase() }))
    }

    /**
     * The voice she speaks with: the one [chosen] for Lena's voice assistant, else the first there is. [onSpeaker]: a
     * media player only takes a tts entity, which an older engine isn't.
     */
    suspend fun voice(chosen: HaVoice, onSpeaker: Boolean = false): HaVoice =
        chosen.takeIf { it.engine.isNotBlank() && (!onSpeaker || it.engine.startsWith("tts.")) }
            ?: voices().firstOrNull()?.let { HaVoice(it.entityId) }
            ?: throw IllegalStateException("Home Assistant has no text-to-speech set up (Settings → Voice assistants).")

    /**
     * Reports this display's timers, alarms, reminders and volume to the Lena integration and collects what
     * she's asked it to do (POST /api/lena/display/sync; see [DisplaySync]).
     */
    suspend fun syncDisplay(body: JSONObject): JSONObject =
        JSONObject(call("POST", "/api/lena/display/sync", body, readTimeoutMs = 15_000))

    /**
     * A reminder is due on this wall display: whether to say it here. When nobody's in the room, the integration says it
     * where someone is, or sends it to a phone (reminders.py).
     */
    suspend fun reminderIsHere(displayId: String, at: Long, message: String): Boolean {
        val body = JSONObject().put("id", displayId).put("at", at).put("message", message)
        return JSONObject(callOnce("POST", "/api/lena/display/reminder", body, readTimeoutMs = 3_000)).optBoolean("here", true)
    }

    /**
     * Someone's answer during an emergency (lena.answer_emergency), from this display ([deviceId]): a button's
     * [answer], or what was [said], which the integration may not take for one. Returns what she says back, or null
     * when it was no answer.
     */
    suspend fun answerEmergency(deviceId: String, answer: String? = null, said: String? = null): String? {
        val body = JSONObject().put("device_id", deviceId)
        if (answer != null) body.put("answer", answer)
        if (said != null) body.put("text", said)
        val r = JSONObject(call("POST", "/api/services/lena/answer_emergency?return_response", body, readTimeoutMs = 15_000))
        return r.optJSONObject("service_response")?.takeIf { it.optBoolean("understood") }?.optString("reply")
    }

    /** What she says first ([briefing]), and whether to listen for an answer after it. */
    data class SpeaksFirst(val text: String, val listen: Boolean)

    /**
     * This display heard someone, and their question is about to follow: whose voice it was, as far as
     * the integration can tell (speaker.py). Without a [print] it's told nobody was heard (a typed question), or,
     * when it was [spoken], a voice that couldn't be told. [stretches] are the voiceprints of each part of it, for
     * two people right after each other. [manner] is how it was said, while it wants that ([HowSaid]).
     * Asked once: it's only worth anything right before the question.
     */
    suspend fun heardVoice(
        displayId: String, print: Voiceprint?, spoken: Boolean, stretches: List<FloatArray>, manner: Array<Double?>?,
    ): WhoItWas {
        // "quiet": when she says nothing, because it wasn't for her, this display listens on ([Together]).
        val body = JSONObject().put("id", displayId).put("spoken", spoken).put("quiet", true)
        if (print != null) body.put("model", SpeakerModel.NAME).put("print", numbers(print.numbers)).put("seconds", print.seconds.toDouble())
        if (stretches.isNotEmpty()) body.put("stretches", JSONArray().also { a -> stretches.forEach { a.put(numbers(it)) } })
        if (manner != null) body.put("manner", JSONArray().also { a -> manner.forEach { a.put(it ?: JSONObject.NULL) } })
        val answer = JSONObject(callOnce("POST", "/api/lena/display/voice", body, readTimeoutMs = 1_500))
        fun name(key: String) = if (answer.isNull(key)) null else answer.optString(key)
        fun names(key: String) = (answer.optJSONArray(key) ?: JSONArray()).let { a -> List(a.length()) { a.getString(it) } }
        return WhoItWas(
            person = name("person"),
            maybe = name("maybe"),
            closest = name("closest"),
            alike = answer.optInt("alike"),
            needed = answer.optInt("needed"),
            again = names("again"),
            several = names("several"),
            together = names("together"),
        )
    }

    /** Whose voices Lena knows ([VoicesActivity]). */
    suspend fun knownVoices(): KnownVoices = known(call("GET", "/api/lena/voices"))

    /** Teaches her [person]'s voice from the sentences they read, and returns whose she knows now. */
    suspend fun learnVoice(person: String, prints: List<Voiceprint>): KnownVoices {
        val all = JSONArray()
        prints.forEach { all.put(numbers(it.numbers)) }
        val body = JSONObject().put("person", person).put("model", SpeakerModel.NAME).put("prints", all)
        return known(call("POST", "/api/lena/voices", body))
    }

    /** Has her forget [person]'s voice, and returns whose she knows now. */
    suspend fun forgetVoice(person: String): KnownVoices = known(call("DELETE", "/api/lena/voices?person=${enc(person)}"))

    private fun numbers(print: FloatArray) = JSONArray().also { a -> print.forEach { a.put(it.toDouble()) } }

    private fun known(answer: String): KnownVoices {
        val o = JSONObject(answer)
        val people = o.optJSONArray("people") ?: JSONArray()
        return KnownVoices(
            on = o.optBoolean("on"),
            people = List(people.length()) { i ->
                people.getJSONObject(i).let { KnownVoices.Person(it.getString("name"), !it.isNull("learned"), it.optString("model")) }
            },
            me = if (o.isNull("me")) null else o.optString("me"),
        )
    }

    /**
     * Someone came into the room, says [sensor]: asks the integration whether there's something to say first (the
     * morning's briefing, or a worry not yet mentioned here), and returns it, blank when there's nothing. It looks
     * again whether they're still there right before it answers, so the answer is to be said at once or not at all.
     */
    suspend fun briefing(displayId: String, sensor: String): SpeaksFirst {
        val body = JSONObject().put("id", displayId).put("sensor", sensor).put("listens", true)
        val reply = JSONObject(call("POST", "/api/lena/display/briefing", body, readTimeoutMs = 120_000))
        return SpeaksFirst(reply.optString("text"), reply.optBoolean("listen"))
    }

    /**
     * This display heard her name: claims the turn, so only the display that heard best answers (the
     * integration's wake.py). True to answer. Asked once, never again on a dropped connection: it's only
     * worth asking within a second or so ([WakeClaim] answers anyway after that).
     */
    suspend fun wakeClaim(displayId: String, level: Double, score: Float, handheld: Boolean): Boolean {
        val body = JSONObject().put("id", displayId).put("level", level).put("score", score.toDouble()).put("handheld", handheld)
        return JSONObject(callOnce("POST", "/api/lena/display/wake", body, readTimeoutMs = 2_000)).optBoolean("answer", true)
    }

    /**
     * Waits, while a question is open, for her to want to see something ([Showing]): returns the look she wants, or
     * null when she hasn't in the integration's while, to be asked again. Cancelling it drops the connection at
     * once, so the integration knows nobody's waiting. A failure isn't logged: the question it goes with says what's wrong.
     */
    suspend fun waitToLook(displayId: String, camera: String): String? {
        val body = held("/api/lena/show", JSONObject().put("id", displayId).put("camera", camera))
        return if (body.isNull("look")) null else body.optString("look").ifBlank { null }
    }

    /**
     * Asks for paragraph [want] of the [story] this display is telling ([Teller]), after [said] of them were told to
     * the end (POST /api/lena/story). The integration holds the request while it's still being written; cancelling it
     * drops the connection.
     */
    suspend fun storyParagraph(displayId: String, story: String, want: Int, said: Int): Page {
        val r = held("/api/lena/story", JSONObject().put("id", displayId).put("story", story).put("want", want).put("said", said))
        return when {
            r.optBoolean("over") -> Page.Over(r.optString("why"))
            r.optBoolean("wait") || r.optString("text").isBlank() -> Page.Waiting
            else -> Page.Paragraph(
                r.getString("text"), r.optString("title"),
                Manner(
                    r.optString("feeling").ifBlank { null }, r.optDouble("speed", 1.0).toFloat().coerceIn(0.7f, 1.2f),
                    r.optDouble("volume", 1.0).toFloat().coerceIn(0.2f, 1f), r.optLong("pause").coerceIn(0, 5_000), r.optDouble("far", 0.0).toFloat(),
                ),
            )
        }
    }

    /** Says that a story was paused here, or ended ([over]: "stopped" by someone, or "closed"), after [said] paragraphs. */
    suspend fun storyEnded(displayId: String, story: String, said: Int, over: String?) {
        val body = JSONObject().put("id", displayId).put("story", story).put("said", said)
        if (over == null) body.put("paused", true) else body.put("over", over)
        call("POST", "/api/lena/story", body, readTimeoutMs = 10_000)
    }

    /**
     * Whether her 3D figure is on this display now ([FigureWhere]): [here] for [ms] from when it asked; [hurry]: something's
     * happening; [woken]: and she was asleep; [hiding]: in a game of hide and seek, so touching her finds her; [looking]: for a
     * spot to hide, before that. [leaving]: she's to go, and has those [ms] for it.
     */
    data class Whereabouts(
        val here: Boolean, val hurry: Boolean, val woken: Boolean, val hiding: Boolean, val looking: Boolean, val leaving: Boolean, val ms: Long,
    )

    /**
     * Says what's going on on this display ([body]) and asks whether her 3D figure is here
     * (POST /api/lena/figure/where). The integration holds the request until that changes, for a few seconds at most.
     */
    suspend fun whereIsShe(body: JSONObject): Whereabouts {
        val r = held("/api/lena/figure/where", body, quietMs = 8_000)
        return Whereabouts(
            here = r.getBoolean("here"), hurry = r.optBoolean("hurry"), woken = r.optBoolean("woken"), hiding = r.optBoolean("hiding"),
            looking = r.optBoolean("looking"), leaving = r.optBoolean("leaving"), ms = r.optLong("seconds") * 1_000,
        )
    }

    /** Says that somebody touched her on this display while she was hiding there (hide and seek, games.py). */
    suspend fun foundHer(displayId: String) {
        call("POST", "/api/lena/figure/where", JSONObject().put("id", displayId).put("found", true), readTimeoutMs = 10_000)
    }

    /**
     * Posts [body] to an address of the integration's that answers when it has something, and returns the answer. Its
     * connection may be quiet for [quietMs], longer than the integration waits (WAIT_SECONDS in showing.py and stories.py).
     */
    private suspend fun held(path: String, body: JSONObject, quietMs: Int = 60_000): JSONObject = coroutineScope {
        val conn = URL("$base$path").openConnection() as HttpURLConnection
        val dropper = launch(Dispatchers.IO) { try { awaitCancellation() } finally { conn.disconnect() } }
        try {
            withContext(Dispatchers.IO) {
                conn.readTimeout = quietMs
                val code = post(conn, "application/json", body.toString().toByteArray())
                if (code !in 200..299) throw HaHttpException(code, null)
                JSONObject(conn.inputStream.use { String(it.readBytes()) })
            }
        } finally {
            dropper.cancel()
        }
    }

    /**
     * Sends her what she asked to see for [look]: the picture, or why there's none. Never tried again, and one that
     * comes too late (a 404) is nobody's any more.
     */
    suspend fun showPicture(look: String, shown: Seen) = withContext(Dispatchers.IO) {
        val conn = URL("$base/api/lena/show/${enc(look)}").openConnection() as HttpURLConnection
        try {
            conn.readTimeout = 30_000
            val code = if (shown.picture != null) post(conn, "image/jpeg", shown.picture)
                else post(conn, "application/json", JSONObject().put("problem", shown.problem).toString().toByteArray())
            if (code !in 200..299 && code != 404) throw HaHttpException(code, null)
        } finally {
            conn.disconnect()
        }
    }

    /** Sends [body] on [conn] with the token, and returns the status of the answer. Blocking. */
    private fun post(conn: HttpURLConnection, type: String, body: ByteArray): Int {
        conn.requestMethod = "POST"
        conn.instanceFollowRedirects = false
        conn.connectTimeout = 8_000
        conn.setRequestProperty("Authorization", "Bearer $token")
        conn.setRequestProperty("Content-Type", type)
        conn.doOutput = true
        conn.setFixedLengthStreamingMode(body.size)
        conn.outputStream.use { it.write(body) }
        return conn.responseCode
    }

    /** The speakers in Home Assistant she can speak on, by name: not a TV, nor one that can't be sent anything to play or is gone. */
    suspend fun speakers(): List<Speaker> {
        val states = JSONArray(call("GET", "/api/states"))
        return List(states.length()) { states.getJSONObject(it) }
            .filter { it.optString("entity_id").startsWith("media_player.") && it.optString("state") != "unavailable" }
            .filter { o ->
                val about = o.optJSONObject("attributes")
                about?.optString("device_class") != "tv" && (about?.optInt("supported_features") ?: 0) and PLAY_MEDIA != 0
            }
            .map { o ->
                val id = o.optString("entity_id")
                Speaker(id, o.optJSONObject("attributes")?.optString("friendly_name")?.ifBlank { null } ?: id, false)
            }
            .sortedBy { it.name.lowercase() }
    }

    /**
     * An entity's state and attributes (an Announcement's time, message and listen), or null if it doesn't
     * exist.
     */
    suspend fun stateWithAttributes(entityId: String): JSONObject? = try {
        JSONObject(call("GET", "/api/states/${enc(entityId)}", readTimeoutMs = 10_000))
    } catch (e: IOException) {
        if (e.message == "HTTP 404") null else throw e
    }

    /** True when the address and token work. */
    suspend fun check(): Boolean = problem() == null

    /**
     * Why Home Assistant can't be used right now, in words for the screen, or null when it answers and takes
     * the token. For Settings' test and the connection status ([Connections.state]).
     */
    suspend fun problem(): String? = try {
        call("GET", "/api/")
        null
    } catch (e: HaAuthException) {
        e.explained("Home Assistant didn't accept Lena's token.")
    } catch (e: IOException) {
        "Couldn't reach Home Assistant: ${Logs.reason(e)}."
    }

    /**
     * How she feels, from the Lena integration's /api/lena/context, or null if the integration
     * isn't set up.
     */
    suspend fun feelings(): Feelings? = now()?.feelings

    /** How she feels and the weather, or null if the integration isn't set up. */
    suspend fun now(): HouseNow? {
        val body = try {
            JSONObject(call("GET", "/api/lena/context?memory=0"))
        } catch (e: IOException) {
            if (e.message == "HTTP 404") return null else throw e
        }
        val feelings = body.optJSONObject("feelings")?.let { f ->
            f.optString("mood").takeIf { it.isNotBlank() }?.let { mood ->
                Feelings(
                    mood = mood,
                    moodWhy = f.optString("mood_reason"),
                    energy = f.optString("energy"),
                    moment = f.optString("moment").takeIf { it.isNotBlank() && it != NO_MOMENT },
                    momentWhy = f.optString("moment_reason"),
                )
            }
        }
        val dressed = body.optJSONObject("dressed")
        val figure = dressed?.optString("version") ?: if (body.isNull("figure")) null else body.optString("figure")
        context?.let { FigureShow.heard(it, feelings, figure, dressed?.run { Outfit(optString("outfit"), optString("outfit_version")) }) }
        val weather = body.optJSONObject("weather")?.let { w ->
            Weather(
                condition = w.optString("condition"),
                temperature = if (w.isNull("temperature")) null else w.optDouble("temperature").takeIf { !it.isNaN() },
                unit = w.optString("unit").takeIf { !w.isNull("unit") } ?: "",
            )
        }
        val snoozed = body.optJSONArray("snoozed")?.let { list ->
            (0 until list.length()).mapNotNull { i ->
                val s = list.optJSONObject(i) ?: return@mapNotNull null
                val until = runCatching { java.time.OffsetDateTime.parse(s.optString("until")).toInstant().toEpochMilli() }
                    .getOrNull() ?: return@mapNotNull null
                SnoozedWorry(s.optString("entity_id"), s.optString("name").ifBlank { s.optString("entity_id") }, until)
            }.sortedBy { it.until }
        }.orEmpty()
        return HouseNow(feelings, weather, snoozed)
    }

    /**
     * Lena's own conversation agents, as the Lena integration's /api/lena/context says, or null when it isn't set
     * up. Remembered for ten minutes, so asking her doesn't cost an extra request each time.
     */
    suspend fun lenaAgents(): LenaAgents? {
        lenaAgentsFound?.let { (at, found) -> if (System.currentTimeMillis() - at < 10 * 60_000L) return found }
        val body = try {
            JSONObject(call("GET", "/api/lena/context?memory=0"))
        } catch (e: IOException) {
            if (e.message == "HTTP 404") return null else throw e
        }
        fun JSONObject.id(name: String) = if (isNull(name)) null else optString(name).ifBlank { null }
        val talking = body.optJSONObject("talking")
        val voice = body.optJSONObject("voice")
        val found = LenaAgents(body.id("agent"), talking?.id("agent"),
            voice?.id("engine")?.let { FeelingVoice(it, voice.id("for")) })
        lenaAgentsFound = System.currentTimeMillis() to found
        return found
    }

    /** Her voice with feeling where the voice [chosen] is set, or null when it's off, not to be used there or can't be asked. */
    suspend fun feelingVoice(chosen: String): String? = try {
        lenaAgents()?.voice?.instead(chosen)
    } catch (e: IOException) {
        null
    }

    /**
     * Someone cut in on her answer in this conversation, having [heard] that much of it: the integration puts the
     * conversation right, so she doesn't take for granted that they heard the rest.
     */
    suspend fun cutIn(conversationId: String, heard: String) {
        callOnce("POST", "/api/lena/cut_in", JSONObject().put("conversation_id", conversationId).put("heard", heard), readTimeoutMs = 2_000)
    }

    /** An entity's state ("on", "off", "home"...), or null if it doesn't exist. */
    suspend fun state(entityId: String): String? = try {
        JSONObject(call("GET", "/api/states/${enc(entityId)}")).optString("state")
    } catch (e: IOException) {
        if (e.message == "HTTP 404") null else throw e
    }
}

/** "Grumpy · Groggy · Exasperated" and why, under Lena's name. */
@Composable
fun FeelingsLine(f: Feelings, modifier: Modifier = Modifier) {
    val why = f.momentWhy.takeIf { f.moment != null && it.isNotBlank() } ?: f.moodWhy
    Column(modifier) {
        Text(
            listOfNotNull(f.mood, f.energy.ifBlank { null }, f.moment).joinToString(" · "),
            style = MaterialTheme.typography.labelMedium,
            color = MaterialTheme.colorScheme.primary,
        )
        if (why.isNotBlank()) {
            Text(
                why,
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
        }
    }
}

/**
 * Small secrets (the Home Assistant token), encrypted with an AES key kept in the Android
 * keystore. The key can't be exported, and the app's data is already kept out of backups.
 */
object Secrets {
    const val HA_TOKEN = "ha_token"
    private const val ALIAS = "lena-secrets"

    /** Where the encrypted values are kept (excluded from backups like the rest of the app's data). */
    private fun p(c: Context) = c.getSharedPreferences("lena-secrets", Context.MODE_PRIVATE)

    /**
     * The AES key in Android's keystore, made the first time. It never leaves the keystore (and on most
     * phones lives in secure hardware), so a copy of the app's files can't be decrypted elsewhere.
     */
    private fun key(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (store.getEntry(ALIAS, null) as? KeyStore.SecretKeyEntry)?.let { return it.secretKey }
        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        generator.init(
            KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256)
                .build()
        )
        return generator.generateKey()
    }

    /** Whether a value is saved, without decrypting it (the screens only need to show "(saved)"). */
    fun has(c: Context, name: String): Boolean = p(c).contains(name)

    /** Encrypts and saves a value with AES-GCM and a fresh IV each time; blank removes it. */
    fun put(c: Context, name: String, value: String?) {
        if (value.isNullOrBlank()) {
            p(c).edit().remove(name).apply()
            return
        }
        val cipher = Cipher.getInstance("AES/GCM/NoPadding").apply { init(Cipher.ENCRYPT_MODE, key()) }
        val sealed = cipher.doFinal(value.toByteArray())
        val stored = Base64.encodeToString(cipher.iv, Base64.NO_WRAP) + ":" + Base64.encodeToString(sealed, Base64.NO_WRAP)
        p(c).edit().putString(name, stored).apply()
    }

    /**
     * Decrypts a saved value, or null if there's none or it can't be read (for example after the keystore
     * was reset).
     */
    fun get(c: Context, name: String): String? = runCatching {
        val (iv, sealed) = p(c).getString(name, null)!!.split(":").map { Base64.decode(it, Base64.NO_WRAP) }
        val cipher = Cipher.getInstance("AES/GCM/NoPadding").apply { init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, iv)) }
        String(cipher.doFinal(sealed))
    }.getOrNull()
}
