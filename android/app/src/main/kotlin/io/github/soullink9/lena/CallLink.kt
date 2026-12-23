package io.github.soullink9.lena

import java.io.IOException
import java.util.ArrayDeque

/**
 * One side's connection for a call between rooms, to the Lena integration (its calls.py), which passes everything on to
 * the other side: sound, pictures, and what each side tells the other. It goes over Home Assistant's own address, the
 * only one every display is sure to reach.
 *
 * Two threads, ahead of the screen's work, as late sound is heard and a late button isn't: one reads and hands on what
 * comes ([Listener]), one sends. What's told goes first, then sound, then
 * pictures. On a slow connection old sound and then pictures are left out, so nobody hears or sees the past. When the
 * connection drops it's opened again with the [key] this side was given, for as long as the integration waits for it.
 *
 * Plain Kotlin, checked by tests/app/call_check.
 */
class CallLink(
    private val url: String,
    private val headers: Map<String, String>,
    private val listener: Listener,
) {
    /** What happens on the link; called from its threads. */
    interface Listener {
        /** Something the integration says, as JSON. */
        fun told(message: String)
        /** Sound from the other side: 16 kHz, 16-bit, mono. */
        fun sound(samples: ShortArray)
        /** A picture from the other side; [whole] when it can be shown without the ones before. */
        fun picture(h264: ByteArray, whole: Boolean)
        /** The next picture sent has to be a whole one: some were left out. */
        fun needsWhole()
        /** The connection dropped, and it's being opened again. */
        fun dropped()
        /** It's over: [refused] when there's no such call (any more), else Home Assistant couldn't be reached. */
        fun ended(refused: Boolean)
    }

    companion object {
        /** What a message with sound or a picture begins with (calls.py: SOUND, WHOLE, CHANGE). */
        const val SOUND: Byte = 1
        const val WHOLE: Byte = 2
        const val CHANGE: Byte = 3

        private const val MOST_SOUND = 16 // half a second
        private const val MOST_PICTURES = 8

        /** The integration asks every 10 seconds whether this side is still there; hearing nothing for this long, it's gone. */
        private const val SILENT_MS = 25_000

        /** How long to keep trying to come back, a little longer than the integration waits (its BACK_SECONDS). */
        private const val BACK_MS = 18_000L
        private const val AGAIN_MS = 700L

        /** Sound as it's sent: little-endian, after what kind of message it is. */
        fun message(samples: ShortArray): ByteArray {
            val out = ByteArray(1 + 2 * samples.size)
            out[0] = SOUND
            for (i in samples.indices) {
                out[1 + 2 * i] = samples[i].toByte()
                out[2 + 2 * i] = (samples[i].toInt() shr 8).toByte()
            }
            return out
        }

        /** And back, from a [message] of sound. */
        fun samples(message: ByteArray): ShortArray = ShortArray((message.size - 1) / 2) { i ->
            ((message[1 + 2 * i].toInt() and 0xFF) or (message[2 + 2 * i].toInt() shl 8)).toShort()
        }
    }

    /** What this side comes back with after its connection dropped; the integration gives it with what it says first. */
    @Volatile var key: String? = null

    @Suppress("PLATFORM_CLASS_MAPPED_TO_KOTLIN") // Kotlin's own Any can't be waited on
    private val lock = Object()
    private val telling = ArrayDeque<String>()
    private val sound = ArrayDeque<ByteArray>()
    private val pictures = ArrayDeque<ByteArray>()
    private var skipping = false // until the next whole picture
    private var closed = false
    private var socket: MiniWebSocket? = null

    /** Opens it, and keeps it open until [close] or the end of the call. */
    fun open() {
        thread("Lena call") { run() }
    }

    /** Tells the integration something, as JSON. */
    fun tell(message: String): Unit = synchronized(lock) {
        telling.add(message)
        lock.notifyAll()
    }

    /** Sends a piece of sound from here. */
    fun send(samples: ShortArray): Unit = synchronized(lock) {
        if (socket == null) return
        while (sound.size >= MOST_SOUND) sound.poll()
        sound.add(message(samples))
        lock.notifyAll()
    }

    /** Sends a picture from here; [whole] when it can be shown without the ones before. */
    fun send(h264: ByteArray, whole: Boolean) {
        val missing = synchronized(lock) {
            if (socket == null) return
            if (!whole && pictures.size >= MOST_PICTURES) {
                pictures.clear()
                skipping = true
                true
            } else {
                if (whole) {
                    pictures.clear() // it starts over from here
                    skipping = false
                }
                if (!skipping) {
                    pictures.add(ByteArray(h264.size + 1).also {
                        it[0] = if (whole) WHOLE else CHANGE
                        h264.copyInto(it, 1)
                    })
                    lock.notifyAll()
                }
                false
            }
        }
        if (missing) listener.needsWhole()
    }

    /** Ends it from here, once what's told is on its way ([tell] hang_up first). [Listener.ended] isn't called for it. */
    fun close(): Unit = synchronized(lock) {
        closed = true
        sound.clear()
        pictures.clear()
        lock.notifyAll()
    }

    private fun isClosed() = synchronized(lock) { closed }

    private fun thread(name: String, does: () -> Unit) = Thread(does, name).apply {
        isDaemon = true
        priority = Thread.MAX_PRIORITY
        start()
    }

    private fun run() {
        var lost = 0L // when the connection dropped
        while (!isClosed()) {
            val ws = try {
                MiniWebSocket(url, headers + listOfNotNull(key?.let { "X-Lena-Key" to it }), prompt = true)
            } catch (e: IOException) {
                val refused = e is RefusedException && e.code in 400..499
                if (refused || key == null || lost == 0L || now() - lost > BACK_MS) {
                    if (!isClosed()) listener.ended(refused)
                    return
                }
                Thread.sleep(AGAIN_MS)
                continue
            }
            ws.readTimeout(SILENT_MS)
            synchronized(lock) { socket = ws }
            val sender = thread("Lena call sending") { sendAll(ws) }
            try {
                readAll(ws)
            } catch (e: IOException) {
                // Either side ended it, or the network did: whether that's the end of the call is decided above.
            }
            synchronized(lock) {
                socket = null
                sound.clear()
                pictures.clear()
                skipping = true // the other side starts over
                lock.notifyAll()
            }
            ws.drop()
            sender.join()
            if (!isClosed()) {
                lost = now()
                listener.dropped()
            }
        }
    }

    private fun now() = System.nanoTime() / 1_000_000

    private fun readAll(ws: MiniWebSocket) {
        var got = 0L // bytes of pictures, which the integration waits for before it sends many more
        while (true) {
            when (val message = ws.next()) {
                is String -> listener.told(message)
                is ByteArray -> when (message.firstOrNull()) {
                    SOUND -> listener.sound(samples(message))
                    WHOLE, CHANGE -> {
                        got += message.size
                        tell("""{"type":"got","bytes":$got}""")
                        listener.picture(message.copyOfRange(1, message.size), message[0] == WHOLE)
                    }
                    else -> Unit
                }
            }
        }
    }

    /** Sends what there is on [ws], until it's gone or this is closed and everything has been told. */
    private fun sendAll(ws: MiniWebSocket) {
        try {
            while (true) {
                when (val next = toSend(ws) ?: break) {
                    is String -> ws.send(next)
                    is ByteArray -> ws.send(next)
                }
            }
            ws.close()
        } catch (e: IOException) {
            ws.drop() // the reading notices
        }
    }

    /** The next message for [ws], waiting for one; null when there won't be any. */
    private fun toSend(ws: MiniWebSocket): Any? = synchronized(lock) {
        var next: Any? = null
        while (socket === ws) {
            next = telling.poll() ?: sound.poll() ?: pictures.poll()
            if (next != null || closed) break
            lock.wait()
        }
        next
    }
}
