// Checks calls between rooms away from Android: one side's connection (CallLink.kt) against a small server of its own,
// how the other side's sound is evened out (JitterBuffer.kt), which words answer a call (CallWords.kt) and how large the
// picture is (ShowPicture.kt). Run by run.sh next to this file.
import io.github.soullink9.lena.CallLink
import io.github.soullink9.lena.CallWords
import io.github.soullink9.lena.JitterBuffer
import io.github.soullink9.lena.PictureSize
import io.github.soullink9.lena.ShowPicture
import java.io.DataInputStream
import java.net.ServerSocket
import java.net.Socket
import java.security.MessageDigest
import java.util.Base64
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit
import kotlin.math.abs
import kotlin.random.Random
import kotlin.system.exitProcess

private var failures = 0

private fun check(ok: Boolean, what: String) {
    println((if (ok) "ok    " else "FAIL  ") + what)
    if (!ok) failures++
}

/** One connection as Home Assistant has it: the request's headers, and its messages. */
private class Side(private val socket: Socket, accept: (Map<String, String>) -> Boolean) {
    private val input = DataInputStream(socket.getInputStream().buffered())
    private val output = socket.getOutputStream()
    val headers = HashMap<String, String>()

    init {
        while (true) {
            val line = buildString {
                while (true) input.read().let { if (it == '\n'.code || it < 0) return@buildString else append(it.toChar()) }
            }.trim()
            if (line.isEmpty()) break
            if (": " in line) headers[line.substringBefore(": ")] = line.substringAfter(": ")
        }
        if (accept(headers)) {
            val key = MessageDigest.getInstance("SHA-1").digest((headers["Sec-WebSocket-Key"] + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").toByteArray())
            output.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n" +
                "Sec-WebSocket-Accept: ${Base64.getEncoder().encodeToString(key)}\r\n\r\n").toByteArray())
        } else {
            output.write("HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n".toByteArray())
            socket.close()
        }
    }

    fun send(message: Any) {
        val payload = if (message is String) message.toByteArray() else message as ByteArray
        output.write(byteArrayOf((0x80 or if (message is String) 1 else 2).toByte()))
        output.write(if (payload.size < 126) byteArrayOf(payload.size.toByte()) else byteArrayOf(126, (payload.size shr 8).toByte(), payload.size.toByte()))
        output.write(payload)
        output.flush()
    }

    /** The next message; null when the connection ended. */
    fun next(): Any? = try {
        val kind = input.readByte().toInt() and 0x0F
        var length = (input.readByte().toInt() and 0x7F).toLong()
        if (length == 126L) length = input.readUnsignedShort().toLong() else if (length == 127L) length = input.readLong()
        val mask = ByteArray(4).also { input.readFully(it) }
        val payload = ByteArray(length.toInt()).also { input.readFully(it) }
        for (i in payload.indices) payload[i] = (payload[i].toInt() xor mask[i % 4].toInt()).toByte()
        when (kind) { 1 -> String(payload); 2 -> payload; else -> null }
    } catch (e: java.io.IOException) {
        null
    }

    fun drop() = socket.close()
}

/** What a link tells the app, one after the other. */
private class Heard : CallLink.Listener {
    val all = LinkedBlockingQueue<String>()
    override fun told(message: String) { all.add("told $message") }
    override fun sound(samples: ShortArray) { all.add("sound ${samples.toList()}") }
    override fun picture(h264: ByteArray, whole: Boolean) { all.add("picture ${h264.toList()} $whole") }
    override fun needsWhole() { all.add("whole") }
    override fun dropped() { all.add("dropped") }
    override fun ended(refused: Boolean) { all.add("ended $refused") }
    fun next(): String? = all.poll(5, TimeUnit.SECONDS)
}

private fun link() {
    val server = ServerSocket(0)
    val heard = Heard()
    val link = CallLink("ws://127.0.0.1:${server.localPort}/api/lena/call/abc", mapOf("Authorization" to "Bearer t", "X-Lena-Display" to "tab"), heard)
    link.send(shortArrayOf(9)) // not connected yet: goes nowhere
    link.open()
    val first = Side(server.accept()) { true }
    check(first.headers["Authorization"] == "Bearer t" && first.headers["X-Lena-Display"] == "tab" && "X-Lena-Key" !in first.headers,
        "it says who it is, and has no key yet")
    first.send("""{"type":"ringing"}""")
    check(heard.next() == """told {"type":"ringing"}""", "what the integration says")
    link.key = "secret"

    val said = shortArrayOf(0, 1, -1, 32767, -32768, 258)
    link.send(said)
    val sent = first.next() as ByteArray
    check(sent[0] == CallLink.SOUND && sent.size == 13 && sent[11] == 2.toByte() && sent[12] == 1.toByte(), "sound goes out little-endian")
    first.send(sent)
    check(heard.next() == "sound ${said.toList()}", "and comes back as it was")
    link.send(byteArrayOf(5, 6), whole = true)
    link.send(byteArrayOf(7), whole = false)
    check((first.next() as ByteArray).toList() == listOf<Byte>(CallLink.WHOLE, 5, 6), "a whole picture")
    check((first.next() as ByteArray).toList() == listOf<Byte>(CallLink.CHANGE, 7), "a change to it")
    first.send(byteArrayOf(CallLink.WHOLE, 1, 2))
    check(heard.next() == "picture [1, 2] true", "a picture from the other side")
    check(first.next() == """{"type":"got","bytes":3}""", "and it says that it got it")

    // The network drops: it comes back with its key, and pictures start with a whole one.
    first.drop()
    check(heard.next() == "dropped", "it notices a dropped connection")
    val second = Side(server.accept()) { true }
    check(second.headers["X-Lena-Key"] == "secret", "and comes back with its key")
    Thread.sleep(200)
    link.send(byteArrayOf(8), whole = false)
    link.send(byteArrayOf(9), whole = true)
    check((second.next() as ByteArray).toList() == listOf<Byte>(CallLink.WHOLE, 9), "its pictures begin with a whole one again")

    // Hanging up is said before it closes.
    link.tell("""{"type":"hang_up"}""")
    link.close()
    check(second.next() == """{"type":"hang_up"}""", "hanging up is said")
    check(second.next() == null, "then it closes")
    check(heard.all.poll(500, TimeUnit.MILLISECONDS) == null, "which it doesn't report as a lost call")

    // No such call, first or when coming back.
    val none = Heard()
    CallLink("ws://127.0.0.1:${server.localPort}/", emptyMap(), none).open()
    Side(server.accept()) { false }
    check(none.next() == "ended true", "a call that's over is refused")
    val back = Heard()
    val again = CallLink("ws://127.0.0.1:${server.localPort}/", emptyMap(), back).also { it.key = "k" }
    again.open()
    Side(server.accept()) { true }.drop()
    check(back.next() == "dropped", "dropped again")
    Side(server.accept()) { false }
    check(back.next() == "ended true", "and over by the time it's back")

    // A network that takes nothing: pictures are left out, and sound isn't late once it takes something again.
    val slow = Heard()
    val stuck = CallLink("ws://127.0.0.1:${server.localPort}/", emptyMap(), slow)
    stuck.open()
    val reader = Side(server.accept()) { true }
    Thread.sleep(200)
    val picture = ByteArray(60_000)
    stuck.send(picture, whole = true)
    var tries = 0
    while (slow.all.isEmpty() && tries++ < 2_000) {
        stuck.send(picture, whole = false)
        Thread.sleep(1)
    }
    check(slow.next() == "whole", "with too many waiting, it asks for a whole picture ($tries)")
    for (i in 1..100) stuck.send(shortArrayOf(i.toShort()))
    val sounds = ArrayList<Int>()
    while (sounds.lastOrNull() != 100) (reader.next() as ByteArray).let { if (it[0] == CallLink.SOUND) sounds += CallLink.samples(it)[0].toInt() }
    check(sounds.size <= 17, "and only the latest sound goes out (${sounds.size} of 100 pieces)")
    stuck.close()
    server.close()
}

/** A voice as it's sent: a loud tone for a second, then a quiet one, over and over. */
private fun voice(n: Int) = ShortArray(JitterBuffer.PIECE) { i ->
    val at = n * JitterBuffer.PIECE + i
    (kotlin.math.sin(at * 0.05) * if (n / 31 % 2 == 0) 8_000 else 100).toInt().toShort()
}

/**
 * [seconds] of someone talking over a network that delays each piece by [delay] ms: how many pieces were missing when it
 * was their turn in the second half, and how many were waiting on average then.
 */
private fun network(seconds: Int, delay: (Int) -> Int): Pair<Int, Double> {
    val buffer = JitterBuffer()
    val pieces = seconds * 1000 / 32
    val arrives = IntArray(pieces) { it * 32 + delay(it) }
    for (i in 1 until pieces) arrives[i] = maxOf(arrives[i], arrives[i - 1]) // in order, as TCP does
    var next = 0
    var missing = 0
    var waiting = 0L
    for (turn in 0 until pieces) {
        while (next < pieces && arrives[next] <= turn * 32 + 5) buffer.add(voice(next++))
        val late = turn > pieces / 2
        if (late && buffer.length == 0) missing++
        if (late) waiting += buffer.length
        buffer.next()
    }
    return missing to waiting.toDouble() / (pieces / 2)
}

private fun jitter() {
    val random = Random(7)
    network(60) { random.nextInt(8) }.let { (missing, waiting) ->
        check(missing == 0 && waiting < 4, "a good network: nothing missing, little waiting ($missing missing, %.1f waiting)".format(waiting))
    }
    network(60) { random.nextInt(150) }.let { (missing, waiting) ->
        check(missing < 12 && waiting < 9, "a jumpy one: little missing ($missing missing, %.1f waiting)".format(waiting))
    }
    // It was bad for a while: the wait goes away again.
    network(120) { if (it < 900) random.nextInt(300) else 5 }.let { (missing, waiting) ->
        check(missing == 0 && waiting < 4.5, "one that got better: it catches up ($missing missing, %.1f waiting)".format(waiting))
    }
    // Two seconds of nothing, then all of it at once.
    network(60) { if (it in 400..460) 2_000 - (it - 400) * 32 else 5 }.let { (missing, waiting) ->
        check(waiting < 4.5, "a pause: it doesn't stay behind ($missing missing, %.1f waiting)".format(waiting))
    }
    val buffer = JitterBuffer()
    check(buffer.next().all { it.toInt() == 0 }, "silence before anything comes")
    repeat(3) { buffer.add(ShortArray(JitterBuffer.PIECE) { 8_000 }) }
    val heard = List(6) { buffer.next() }.flatMap { it.toList() }
    check(heard.zipWithNext().all { (a, b) -> abs(a - b) <= 40 }, "no clicks where it begins and runs out")
    check(heard.last().toInt() == 0, "and silence after")
    buffer.add(ShortArray(100))
    check(buffer.length == 0, "a piece of another size is left out")
}

private fun words() {
    for (yes in listOf("Answer it", "yes please", "Okay", "Hey Lena, pick up!", "hello?"))
        check(CallWords.answers(yes) == true, "“$yes” answers")
    for (no in listOf("No", "not now", "Don't answer", "Don’t answer it", "ignore it", "I'm busy", "ok, not now"))
        check(CallWords.answers(no) == false, "“$no” doesn't")
    for (other in listOf("", "what's the weather", "yesterday", "I know", "broken"))
        check(CallWords.answers(other) == null, "“$other” is neither")
}

private fun rooms() {
    check(listOf("Kitchen", "Mia's room", "The den").map(CallWords::the) == listOf("the Kitchen", "Mia's room", "The den"), "rooms named after someone take no “the”")
}

private fun picture() {
    val usual = listOf(PictureSize(1920, 1080), PictureSize(1280, 720), PictureSize(960, 540), PictureSize(640, 480), PictureSize(320, 240))
    check(ShowPicture.filmed(usual) == PictureSize(640, 480), "a usual camera sends 640 by 480")
    check(ShowPicture.filmed(usual + PictureSize(864, 480)) == PictureSize(864, 480), "a wide one a little more")
    check(ShowPicture.filmed(listOf(PictureSize(1920, 1088), PictureSize(1280, 720))) == PictureSize(1280, 720), "one with only large ones its smallest")
    check(ShowPicture.filmed(emptyList()) == null, "none without any")
}

fun main() {
    link()
    jitter()
    words()
    rooms()
    picture()
    if (failures > 0) {
        println("$failures failed")
        exitProcess(1)
    }
    println("All good")
}
