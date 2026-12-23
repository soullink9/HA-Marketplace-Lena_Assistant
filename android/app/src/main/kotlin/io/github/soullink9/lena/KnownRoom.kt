package io.github.soullink9.lena

import android.content.Context
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.nio.ByteBuffer

/**
 * What she knows about where this device is, for hearing someone while she speaks: the way her voice takes from the
 * speaker to the microphone ([EchoFilter]), which she learns whenever she speaks, and what tuning her to the room
 * found ([RoomTuning], [RoomActivity]). Kept on this device only, so after a restart she hears you from her first
 * answer on. It's numbers about the device and the room; no sound is kept.
 */
object KnownRoom {
    private const val PREFS = "lena_room"

    /** Blocks of her speaking (16 ms each) between two times it's written down: about a minute. */
    private const val WORTH_KEEPING = 4_000

    /** The last tuning, for Settings and the wake word. */
    class Tuning(val at: Long, val way: Int, val easier: Boolean, val phrase: String, val sensitivity: String, val heard: Map<Int, Float>)

    private var filter: EchoFilter? = null
    private var kept = 0 // how much of her it had heard when it was last written down

    private fun p(c: Context) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    private fun file(c: Context) = File(c.noBackupFilesDir, "room")

    /** What takes her voice out here, going on from what it knew; the same one as long as the app runs. */
    @Synchronized
    fun filter(c: Context): EchoFilter = filter ?: EchoFilter(way(c)).also { new ->
        filter = new
        runCatching { read(c)?.let(new::goOnFrom) }.onFailure { Logs.w("Room", "Couldn't read what she knew about this room; she learns it again", it) }
        kept = new.heardHer
    }

    private fun way(c: Context) = RoomTuning.WAYS[tuning(c)?.way ?: 0]

    /** After she's spoken: writes down what she's learned, now and then. Not on the main thread. */
    @Synchronized
    fun keep(c: Context) {
        val now = filter ?: return
        // The first time as soon as there's something to know, since that's when it helps most.
        val enough = if (kept == 0) WORTH_KEEPING / 4 else WORTH_KEEPING
        if (now.heardHer - kept < enough) return
        kept = now.heardHer
        runCatching { write(c, now.learned()) }.onFailure { Logs.w("Room", "Couldn't keep what she learned about this room", it) }
    }

    /** What a tuning found becomes how she listens here, from now on. */
    @Synchronized
    fun tuned(c: Context, found: RoomTuning.Tuned) {
        p(c).edit().putString("tuning", JSONObject()
            .put("at", System.currentTimeMillis()).put("way", found.way).put("easier", found.easier)
            .put("phrase", Prefs.wakePhrase(c).name).put("sensitivity", Prefs.wakeSensitivity(c).name)
            .put("heard", JSONObject().apply { found.heard.forEach { (volume, share) -> put("$volume", share.toDouble()) } })
            .toString()).apply()
        filter = EchoFilter(RoomTuning.WAYS[found.way]).also { it.goOnFrom(found.learned) }
        kept = filter!!.heardHer
        runCatching { write(c, found.learned) }.onFailure { Logs.w("Room", "Couldn't keep what she learned about this room", it) }
    }

    /** Forgets the tuning and what she learned here, as on the first day. */
    @Synchronized
    fun forget(c: Context) {
        p(c).edit().clear().apply()
        file(c).delete()
        filter = null
        kept = 0
    }

    /** The last tuning here, or null when there hasn't been one. */
    fun tuning(c: Context): Tuning? = p(c).getString("tuning", null)?.let { saved ->
        runCatching {
            val o = JSONObject(saved)
            val heard = o.getJSONObject("heard")
            Tuning(o.getLong("at"), o.getInt("way").coerceIn(RoomTuning.WAYS.indices), o.getBoolean("easier"), o.getString("phrase"),
                o.getString("sensitivity"), heard.keys().asSequence().associate { it.toInt() to heard.getDouble(it).toFloat() }.toSortedMap())
        }.getOrNull()
    }

    /**
     * How sure she must be of her name while she speaks: a step easier than usual where a tuning found that safe, as
     * long as it's still the same wake word and setting.
     */
    fun sensitivity(c: Context): WakeSensitivity {
        val usual = Prefs.wakeSensitivity(c)
        val tuning = tuning(c) ?: return usual
        val same = tuning.phrase == Prefs.wakePhrase(c).name && tuning.sensitivity == usual.name
        return if (tuning.easier && same) usual.easier ?: usual else usual
    }

    private fun read(c: Context): FloatArray? {
        val bytes = file(c).takeIf { it.exists() }?.readBytes() ?: return null
        return FloatArray(bytes.size / 4).also { ByteBuffer.wrap(bytes).asFloatBuffer().get(it) }
    }

    /** Written beside the old one first, so losing power halfway doesn't lose both. */
    private fun write(c: Context, learned: FloatArray) {
        val bytes = ByteBuffer.allocate(4 * learned.size).also { it.asFloatBuffer().put(learned) }.array()
        val new = File(c.noBackupFilesDir, "room.new")
        new.writeBytes(bytes)
        if (!new.renameTo(file(c))) throw IOException("Couldn't replace ${file(c)}")
    }
}
