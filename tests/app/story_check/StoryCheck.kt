// Checks telling a story (Teller) and what's said in the middle of one (StoryWord), away from Android. Run by run.sh
// next to this file.
import io.github.soullink9.lena.Manner
import io.github.soullink9.lena.Page
import io.github.soullink9.lena.Speech
import io.github.soullink9.lena.StoryWord
import io.github.soullink9.lena.Teller
import java.io.IOException
import kotlin.system.exitProcess
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import kotlinx.coroutines.yield

private var failures = 0

private fun check(ok: Boolean, what: String) {
    println((if (ok) "ok    " else "FAIL  ") + what)
    if (!ok) failures++
}

/** Home Assistant's side of it (stories.py): the paragraphs written so far, and what it was asked. */
private class Writer(vararg texts: String) {
    val written = texts.toMutableList()
    var finished = true
    var problems = 0
    val asked = mutableListOf<Pair<Int, Int>>()

    fun answer(want: Int, said: Int): Page {
        asked += want to said
        if (problems-- > 0) throw IOException("HTTP 502")
        return when {
            want < written.size -> Page.Paragraph(written[want], "The Otter", Manner("soft"))
            !finished -> Page.Waiting
            else -> Page.Over(if (said >= written.size) "done" else "last")
        }
    }
}

private fun ends(page: Page.Over) = page.why

fun main() = runBlocking {
    withTimeout(60_000) {
        checkTelling()
        checkStopping()
        checkWaiting()
        checkWords()
    }
    if (failures > 0) exitProcess(1)
}

private suspend fun checkTelling() {
    val house = Writer("One.", "Two.", "Three.")
    val told = mutableListOf<String>()
    val ahead = mutableListOf<String>()
    var breaks = 0
    val teller = Teller("a", 0, true, house::answer, { ahead += it.text }, { text, _ ->
        yield() // the next one's sound is made while this one plays
        yield()
        told += "$text(${ahead.lastOrNull()})"
    }) { breaks++ }
    check(ends(teller.tell()) == "done", "a story is told to its end")
    check(told == listOf("One.(Two.)", "Two.(Three.)", "Three.(Three.)"), "in order, with the next one made ready while one is told ($told)")
    check(teller.said == 3 && breaks == 3, "every paragraph counts, with room for an announcement after each")
    val rest = mutableListOf<String>()
    Teller("a", 2, true, house::answer, {}, { text, _ -> rest += text }).tell()
    check(rest == listOf("Three."), "one that was begun before the app was closed goes on from there ($rest)")
    check(house.asked.last() == 3 to 3, "Home Assistant hears that the last one was told (${house.asked})")
}

private suspend fun checkStopping() = kotlinx.coroutines.coroutineScope {
    val house = Writer("The otter swam. The moon was up. The river was slow.", "Two.")
    val told = mutableListOf<String>()
    var now = 0L
    val speech = Speech { now }
    var hold = CompletableDeferred<Unit>()
    /** Says [pieces] of what it's given, then waits to be stopped, or says it all. */
    var pieces: Int? = 2
    val teller = Teller("a", 0, true, house::answer, {}, { text, _ ->
        told += text
        speech.begins()
        val sentences = text.split(Regex("(?<=\\.) "))
        sentences.take(pieces ?: sentences.size).forEach { speech.starts(it) }
        if (pieces != null) {
            hold.complete(Unit)
            awaitCancellation()
        }
        speech.finishes()
    })
    suspend fun stopIn(sentences: Int) {
        pieces = sentences
        hold = CompletableDeferred()
        val telling = launch { teller.tell() }
        hold.await()
        teller.stoppedWith(speech.rest(teller.telling))
        telling.cancel()
        telling.join()
    }
    stopIn(2)
    check(teller.said == 0, "a paragraph she was stopped in doesn't count as told")
    stopIn(2)
    check(told.last() == "The moon was up. The river was slow.", "she goes on with the sentence she was in (${told.last()})")
    pieces = null
    house.problems = 1
    check(ends(teller.tell()) == "done", "stopped twice, it still ends")
    check(told.takeLast(2) == listOf("The river was slow.", "Two."), "and only what was left is told ($told)")

    // "Can there be a dragon?" keeps the paragraph she's in, and stopping between two starts with the next.
    val changed = Writer("One. More of one.", "Two.")
    val heard = mutableListOf<String>()
    lateinit var second: Teller
    second = Teller("b", 0, true, changed::answer, {}, { text, _ -> heard += text })
    second.stoppedWith("nothing was being told")
    second.tell()
    check(heard == listOf("One. More of one.", "Two."), "stopped before it began, it begins at the beginning ($heard)")

    val rewritten = Writer("One. More of one.", "Two.")
    val parts = mutableListOf<String>()
    var stop = true
    val third = Teller("c", 0, true, rewritten::answer, {}, { text, _ ->
        parts += text
        if (stop) {
            hold.complete(Unit)
            awaitCancellation()
        }
    })
    hold = CompletableDeferred()
    val telling = launch { third.tell() }
    hold.await()
    third.stoppedWith("More of one.")
    telling.cancel()
    telling.join()
    rewritten.written[0] = "A dragon."
    stop = false
    third.tell()
    check(parts == listOf("One. More of one.", "A dragon.", "Two."), "a paragraph written again is told whole ($parts)")

    hold = CompletableDeferred()
    stop = true
    val last = mutableListOf<String>()
    val fourth = Teller("d", 0, true, Writer("One.", "Two.")::answer, {}, { text, _ ->
        last += text
        if (stop) {
            hold.complete(Unit)
            awaitCancellation()
        }
    })
    val again = launch { fourth.tell() }
    hold.await()
    fourth.stoppedWith("")
    again.cancel()
    again.join()
    stop = false
    fourth.tell()
    check(last == listOf("One.", "Two.") && fourth.said == 2, "stopped in the breath after a paragraph, the next one comes ($last)")
}

private suspend fun checkWaiting() {
    val house = Writer("One.").apply { finished = false }
    val told = mutableListOf<String>()
    var asks = 0
    val teller = Teller("a", 0, true, { want, said ->
        if (++asks == 4) {
            house.written += "Two."
            house.finished = true
        }
        house.answer(want, said)
    }, {}, { text, _ -> told += text })
    check(ends(teller.tell()) == "done" && told == listOf("One.", "Two."), "one that's still being written is waited for ($told)")
    check(1 to 1 in house.asked, "and meanwhile Home Assistant knows how far she is (${house.asked})")

    val nobody = Teller("b", 0, true, { _, _ -> Page.Over("failed") }, {}, { _, _ -> error("nothing to say") })
    check(ends(nobody.tell()) == "failed", "no story at all is over at once")
}

private fun checkWords() {
    val meant = mapOf(
        "Stop." to StoryWord.STOP, "Lena, stop the story" to StoryWord.STOP, "That’s enough!" to StoryWord.STOP,
        "Good night, Lena" to StoryWord.STOP, "wait" to StoryWord.PAUSE, "Hold on, Lena." to StoryWord.PAUSE,
        "go on" to StoryWord.GO_ON, "Nothing." to StoryWord.GO_ON, "Okay" to StoryWord.GO_ON,
        "What happened next?" to StoryWord.GO_ON,
        "" to null, "can there be a dragon?" to null, "why did the otter stop" to null, "wait, who's Pip?" to null,
        "turn on the light" to null, "help" to null,
    )
    for ((said, word) in meant) check(StoryWord.of(said) == word, "“$said” is ${word ?: "for her to answer"}")
}
