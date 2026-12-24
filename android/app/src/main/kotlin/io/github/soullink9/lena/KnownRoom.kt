package io.github.soullink9.lena

import android.content.Context
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.nio.ByteBuffer

/**
 * What she knows about where this device is, for hearing someone while she speaks: the way her voice takes from the
 * speaker to the microphone ([EchoFilter]), which she learns whenever she speaks, and what tuning her to the room
 * found ([RoomTuning], [RoomActivity]). That differs for each speaker she speaks on: this device's own, "" here, and
 * those of Home Assistant ([Room.voiceSpeaker]), by their entity. Each is still known when she's back on it. Kept on
 * this device only, so after a restart she hears you from her first answer on. It's numbers about the device and the
 * room; no sound is kept.
 */
object KnownRoom {
    private const val PREFS = "lena_room"

    /** Blocks of her speaking (16 ms each) between two times it's written down: about a minute. */
    private const val WORTH_KEEPING = 4_000

    /** The last tuning, for Settings and the wake word. */
    class Tuning(val at: Long, val way: Int, val easier: Boolean, val phrase: String, val sensitivity: String, val heard: Map<Int, Float>,
        /** How loud she speaks there by day; null where that's simply the volume it has, as on this device. */
        val volume: Int?)

    /** What takes her out of the microphone, and how much of her it had heard when it was last written down. */
    private class Filter(val now: EchoFilter, var kept: Int)

    private val filters = mutableMapOf<String, Filter>()

    private fun p(c: Context) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    private fun file(c: Context, speaker: String) = File(c.noBackupFilesDir, if (speaker.isEmpty()) "room" else "room-$speaker")

    private fun tuningOf(speaker: String) = if (speaker.isEmpty()) "tuning" else "tuning-$speaker"

    /** What takes her voice out here, going on from what it knew; the same one as long as the app runs. */
    @Synchronized
    fun filter(c: Context, speaker: String): EchoFilter = filters.getOrPut(speaker) {
        val new = EchoFilter(RoomTuning.WAYS[tuning(c, speaker)?.way ?: 0])
        runCatching { read(c, speaker)?.let(new::goOnFrom) }
            .onFailure { Logs.w("Room", "Couldn't read what she knew about this room; she learns it again", it) }
        Filter(new, new.heardHer)
    }.now

    /** After she's spoken: writes down what she's learned, now and then. Not on the main thread. */
    @Synchronized
    fun keep(c: Context, speaker: String) {
        val filter = filters[speaker] ?: return
        // The first time as soon as there's something to know, since that's when it helps most.
        val enough = if (filter.kept == 0) WORTH_KEEPING / 4 else WORTH_KEEPING
        if (filter.now.heardHer - filter.kept < enough) return
        filter.kept = filter.now.heardHer
        runCatching { write(c, speaker, filter.now.learned()) }.onFailure { Logs.w("Room", "Couldn't keep what she learned about this room", it) }
    }

    /** What a tuning found becomes how she listens here, from now on. How loud she speaks stays as it is. */
    @Synchronized
    fun tuned(c: Context, speaker: String, found: RoomTuning.Tuned) {
        p(c).edit().putString(tuningOf(speaker), JSONObject()
            .put("at", System.currentTimeMillis()).put("way", found.way).put("easier", found.easier)
            .put("phrase", Prefs.wakePhrase(c).name).put("sensitivity", Prefs.wakeSensitivity(c).name)
            .put("heard", JSONObject().apply { found.heard.forEach { (volume, share) -> put("$volume", share.toDouble()) } })
            .putOpt("volume", tuning(c, speaker)?.volume).toString()).apply()
        filters[speaker] = EchoFilter(RoomTuning.WAYS[found.way]).also { it.goOnFrom(found.learned) }.let { Filter(it, it.heardHer) }
        runCatching { write(c, speaker, found.learned) }.onFailure { Logs.w("Room", "Couldn't keep what she learned about this room", it) }
    }

    /** From now on she speaks on a tuned [speaker] of Home Assistant at [volume] by day, and more quietly early and late. */
    @Synchronized
    fun speakAt(c: Context, speaker: String, volume: Int) {
        val saved = p(c).getString(tuningOf(speaker), null) ?: return
        p(c).edit().putString(tuningOf(speaker), JSONObject(saved).put("volume", volume.coerceIn(RoomTuning.QUIETEST, 100)).toString()).apply()
    }

    /** How loud she speaks on that [speaker] right now, or null when that's just the volume it has. */
    fun volumeNow(c: Context, speaker: String): Int? = tuning(c, speaker)?.volume?.let { if (Loudness.quietHours()) RoomTuning.quiet(it) else it }

    /** Forgets the tuning and what she learned here, as on the first day. */
    @Synchronized
    fun forget(c: Context, speaker: String) {
        p(c).edit().remove(tuningOf(speaker)).apply()
        file(c, speaker).delete()
        filters.remove(speaker)
    }

    /** The last tuning here, or null when there hasn't been one. */
    fun tuning(c: Context, speaker: String): Tuning? = p(c).getString(tuningOf(speaker), null)?.let { saved ->
        runCatching {
            val o = JSONObject(saved)
            val heard = o.getJSONObject("heard")
            Tuning(o.getLong("at"), o.getInt("way").coerceIn(RoomTuning.WAYS.indices), o.getBoolean("easier"), o.getString("phrase"),
                o.getString("sensitivity"), heard.keys().asSequence().associate { it.toInt() to heard.getDouble(it).toFloat() }.toSortedMap(),
                if (o.has("volume")) o.getInt("volume") else null)
        }.getOrNull()
    }

    /**
     * How sure she must be of her name while she speaks: a step easier than usual where a tuning found that safe, as
     * long as it's still the same wake word and setting.
     */
    fun sensitivity(c: Context, speaker: String): WakeSensitivity {
        val usual = Prefs.wakeSensitivity(c)
        val tuning = tuning(c, speaker) ?: return usual
        val same = tuning.phrase == Prefs.wakePhrase(c).name && tuning.sensitivity == usual.name
        return if (tuning.easier && same) usual.easier ?: usual else usual
    }

    private fun read(c: Context, speaker: String): FloatArray? {
        val bytes = file(c, speaker).takeIf { it.exists() }?.readBytes() ?: return null
        return FloatArray(bytes.size / 4).also { ByteBuffer.wrap(bytes).asFloatBuffer().get(it) }
    }

    /** Written beside the old one first, so losing power halfway doesn't lose both. */
    private fun write(c: Context, speaker: String, learned: FloatArray) {
        val bytes = ByteBuffer.allocate(4 * learned.size).also { it.asFloatBuffer().put(learned) }.array()
        val new = File(c.noBackupFilesDir, "room.new")
        new.writeBytes(bytes)
        val old = file(c, speaker)
        if (!new.renameTo(old)) throw IOException("Couldn't replace $old")
    }
}
