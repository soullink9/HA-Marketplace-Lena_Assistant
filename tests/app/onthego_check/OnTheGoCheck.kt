import io.github.soullink9.lena.Goodbye
import io.github.soullink9.lena.OnTheGo
import io.github.soullink9.lena.OnTheGo.Phase
import java.io.IOException
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.channels.ReceiveChannel
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout

private var failures = 0

private fun check(what: String, ok: Boolean) {
    println("${if (ok) "PASS" else "FAIL"}  $what")
    if (!ok) failures++
}

/** A made-up car or watch: what's said to her in turn, what she answers, and a record of what happened. */
private class Pretend(
    private val said: List<String>,
    private val answers: Map<String, List<String>> = emptyMap(),
    override val speaks: Boolean = true,
    override val tellsTrouble: Boolean = true,
    private val again: Boolean = true,
    private val voiceFailsAfter: Int = Int.MAX_VALUE,
    private val streams: Boolean = true,
) : OnTheGo.Parts {
    val log = mutableListOf<String>()
    lateinit var go: OnTheGo
    private var turn = 0
    private var spoken = 0

    override suspend fun ready() {
        delay(20)
        log += "ready"
    }

    override suspend fun hear(onLevel: (Float) -> Unit): String {
        log += "listens (${go.now.value.phase})"
        onLevel(0.5f)
        return said.getOrElse(turn++) { "" }
    }

    override fun own(question: String) = if ("timer" in question) "Ten minutes." else null

    override suspend fun ask(question: String, onText: (String) -> Unit): String {
        log += "asked: $question"
        val written = answers[question] ?: throw OnTheGo.Trouble("I can't reach home right now.")
        for (text in written) {
            if (text == "BROKEN") throw OnTheGo.Trouble("I lost the connection to home.")
            if (streams) onText(text)
            delay(5)
        }
        return written.joinToString("")
    }

    override fun plain(answer: String) = answer.replace("*", "").trim()

    override suspend fun say(pieces: ReceiveChannel<String>, onPiece: () -> Unit) {
        for (piece in pieces) {
            onPiece()
            if (spoken++ >= voiceFailsAfter) throw IOException("no voice")
            log += "says: $piece (${go.now.value.phase})"
            delay(5)
        }
    }

    override suspend fun sayAnyway(text: String) {
        log += "phone says: $text"
    }

    override fun listensAfter(answer: String) = again
}

private fun talk(parts: Pretend): OnTheGo = OnTheGo(parts).also { go ->
    parts.go = go
    runBlocking { withTimeout(5_000) { go.converse() } }
}

fun main() {
    val flight = "Is the Lisbon flight cheaper on Friday?"
    val answer = listOf("Friday's cheaper, ", "by forty. Satur", "day's the *dear* one.")

    Pretend(listOf(flight, "thanks"), mapOf(flight to answer)).let { p ->
        val go = talk(p)
        check("a conversation: listens, gets Home Assistant ready before it asks, speaks sentence by sentence, listens again",
            p.log == listOf("listens (LISTENING)", "ready", "asked: $flight", "says: Friday's cheaper, by forty. (SPEAKING)",
                "says: Saturday's the dear one. (SPEAKING)", "listens (LISTENING)"))
        check("a goodbye ends it, with nothing wrong and her answer still there",
            go.now.value == OnTheGo.Now(Phase.IDLE, "", "Friday's cheaper, by forty. Saturday's the dear one.", null) && go.level.value == 0f)
    }
    Pretend(listOf(flight), mapOf(flight to answer)).let { p ->
        val go = talk(p)
        check("saying nothing after an answer just ends it", go.now.value.problem == null && p.log.none { "phone says" in it })
    }
    val house = listOf("The back door's still unlocked. Shall I lock it?")
    Pretend(listOf("Goodnight, Lena.", "Good night"), mapOf("Goodnight, Lena." to house, "Good night" to house)).let { p ->
        talk(p)
        check("goodnight gets an answer, and ends it the second time", p.log.count { it.startsWith("asked") } == 1 && p.log.last() == "listens (LISTENING)")
    }
    for ((said, before, wanted) in listOf(
        Triple("Thanks, Lena!", emptyList<String>(), true), Triple("That’s all.", emptyList(), true), Triple("Thanks, turn off the lights", emptyList(), false),
        Triple("Hey Lena, goodnight", emptyList(), false), Triple("Goodnight", listOf("is the garage closed"), false),
        Triple("goodnight", listOf("is the garage closed", "Good night!"), true), Triple("", emptyList(), false),
    )) check("\"$said\" after $before ${if (wanted) "ends it" else "is answered"}", Goodbye.ends(said, before) == wanted)
    Pretend(emptyList()).let { p ->
        val go = talk(p)
        check("saying nothing at all is told, aloud in the car", go.now.value.problem == "I didn't catch that." && p.log.last() == "phone says: I didn't catch that.")
    }
    Pretend(emptyList(), tellsTrouble = false).let { p ->
        val go = talk(p)
        check("and only shown on a watch", go.now.value.problem != null && p.log.none { "says" in it })
    }
    Pretend(listOf("set a 10 minute timer"), again = false).let { p ->
        talk(p)
        check("a timer is answered here, without asking her, and without waiting for Home Assistant",
            p.log == listOf("listens (LISTENING)", "says: Ten minutes. (SPEAKING)"))
    }
    Pretend(listOf("hello"), mapOf("hello" to listOf("Hi there, you. ", "How was work today?")), speaks = false, again = false).let { p ->
        val go = talk(p)
        check("with her voice off, she only writes", p.log.none { "says" in it } && go.now.value.answer == "Hi there, you. How was work today?")
    }
    Pretend(listOf("hello"), mapOf("hello" to listOf("Hi there, you. ", "How was work today?")), streams = false, again = false).let { p ->
        talk(p)
        check("an agent that answers all at once is still said",
            p.log.filter { "says" in it } == listOf("says: Hi there, you. How was work today? (SPEAKING)"))
    }
    Pretend(listOf(flight), mapOf(flight to answer), voiceFailsAfter = 1, again = false).let { p ->
        talk(p)
        check("when her voice fails partway, the phone's own voice says the rest, once",
            p.log.filter { "says" in it } == listOf("says: Friday's cheaper, by forty. (SPEAKING)", "phone says: Saturday's the dear one."))
    }
    Pretend(listOf(flight), mapOf(flight to answer), voiceFailsAfter = 0, again = false).let { p ->
        talk(p)
        check("and all of it when it never began", p.log.last() == "phone says: Friday's cheaper, by forty. Saturday's the dear one.")
    }
    Pretend(listOf("where are you?")).let { p ->
        val go = talk(p)
        check("Home Assistant out of reach is said, and ends it", p.log.last() == "phone says: I can't reach home right now." && go.now.value.phase == Phase.IDLE)
    }
    Pretend(listOf(flight), mapOf(flight to listOf("Friday's cheaper, by forty. ", "BROKEN"))).let { p ->
        talk(p)
        check("a connection lost halfway: what was written is said first, then what happened",
            p.log.takeLast(2) == listOf("says: Friday's cheaper, by forty. (SPEAKING)", "phone says: I lost the connection to home."))
    }
    runBlocking {
        val started = CompletableDeferred<Unit>()
        val parts = Pretend(listOf(flight), mapOf(flight to List(200) { "And another thing, number $it. " }))
        val go = OnTheGo(parts).also { parts.go = it }
        val job = launch { go.converse() }
        launch { while (go.now.value.phase != Phase.SPEAKING) delay(1); started.complete(Unit) }
        withTimeout(5_000) { started.await(); job.cancel(); job.join() }
        val then = parts.log.size
        delay(30)
        check("stopping her stops everything at once", parts.log.size == then && go.now.value.phase == Phase.IDLE && parts.log.none { "phone says" in it })
    }
    println(if (failures == 0) "All checks passed." else "$failures failed.")
    if (failures > 0) kotlin.system.exitProcess(1)
}
