package io.github.soullink9.lena

import java.io.IOException
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay

/**
 * Telling a story: the part that decides, in plain Kotlin, checked by tests/app/story_check. The Lena integration
 * writes the story a chapter ahead (stories.py) and gives it out paragraph by paragraph; [Teller] says them one after
 * the other, with the next one's sound made while this one plays. The sheet ([AskActivity]) stops and resumes it.
 */

/** How a paragraph is told (stories.py, how_told): at bedtime softer, slower and quieter as the story goes on. */
data class Manner(
    /** For her voice with feeling: usual, bright, soft or night. */
    val feeling: String?,
    /** Beside her usual speed and volume, which are 1. */
    val speed: Float = 1f,
    val volume: Float = 1f,
    /** How long she's quiet after it. */
    val pauseMs: Long = 0,
    /** How far into the story it is, 0 to 1. */
    val far: Float = 0f,
)

/** What the integration answers when it's asked for a paragraph. */
sealed interface Page {
    data class Paragraph(val text: String, val title: String, val manner: Manner) : Page

    /** It isn't written yet: ask again. */
    data object Waiting : Page

    /** There's none: the story is finished (done), nobody could think of one (failed), or it was ended somewhere else. */
    data class Over(val why: String) : Page
}

/**
 * One story, told on this display. Cancelling [tell] stops her; called again it goes on where she was, from the
 * piece of the paragraph given to [stoppedWith].
 */
class Teller(
    val id: String,
    /** How many paragraphs of it were told before. */
    told: Int = 0,
    /** It's to fall asleep to: everything gets darker and quieter with it, and stays so afterwards. */
    val bedtime: Boolean = false,
    /** Asks for paragraph [want], after [said] of them were told to the end. */
    private val fetch: suspend (want: Int, said: Int) -> Page,
    /** Has the sound of the next one made. */
    private val prepare: suspend (Page.Paragraph) -> Unit,
    /** Says one, or what's left of it, and returns when it's been said. */
    private val say: suspend (String, Page.Paragraph) -> Unit,
    /** Runs after each one: anything else that has to be said comes there. */
    private val between: suspend () -> Unit = {},
) {
    companion object {
        /** When Home Assistant doesn't answer: how often it's asked again, and how long it waits before each time. */
        private const val TRIES = 5
        private const val AGAIN_MS = 3_000L

        /** A story still being written is asked for again after this, whatever the reason the answer came early. */
        private const val WAIT_MS = 300L

        /** Why a story is over when Home Assistant stopped answering. */
        const val LOST = "lost"
    }

    /** How many paragraphs were told to the end. */
    var said = told
        private set

    /** The one she's telling, or was when she stopped; null while it's still being written. */
    var paragraph: Page.Paragraph? = null
        private set

    /** The words of it she's saying: all of it, or what was left when she went on. */
    var telling = ""
        private set

    /** What's left of [paragraph] since she stopped in it; null when she didn't. */
    private var left: String? = null

    /** She stopped in [paragraph] with this [rest] of what she was [telling] still to say: "" when she'd just finished. */
    fun stoppedWith(rest: String) {
        if (paragraph != null) left = rest
    }

    /** Tells it to its end, and returns how it ended. */
    suspend fun tell(): Page.Over = coroutineScope {
        if (left?.isBlank() == true) done() // stopped in the breath after it
        var page = ask(said)
        while (page !is Page.Over) {
            if (page !is Page.Paragraph) {
                delay(WAIT_MS)
                page = ask(said)
                continue
            }
            val now = page
            // The rest of the one she was in, unless what comes now is another one (it was written again).
            telling = left?.takeIf { now.text == paragraph?.text } ?: now.text
            paragraph = now
            left = null
            val next = async { ask(said + 1).also { if (it is Page.Paragraph) prepare(it) } }
            say(telling, now)
            done()
            delay(now.manner.pauseMs)
            between()
            // Anything but a paragraph was the answer to a question from before this one was told: asked again.
            page = next.await() as? Page.Paragraph ?: ask(said)
        }
        page
    }

    /** [paragraph] was told to its end. */
    private fun done() {
        said++
        paragraph = null
        telling = ""
        left = null
    }

    /** Paragraph [want], asked for again while Home Assistant doesn't answer. */
    private suspend fun ask(want: Int): Page {
        repeat(TRIES) { again ->
            if (again > 0) delay(AGAIN_MS)
            try {
                return fetch(want, said)
            } catch (e: CancellationException) {
                throw e
            } catch (_: IOException) {
                // Home Assistant restarting, or the Wi-Fi: she waits for it.
            }
        }
        return Page.Over(LOST)
    }
}

/** What someone says in the middle of a story that she doesn't have to think about. */
enum class StoryWord {
    STOP, PAUSE, GO_ON;

    companion object {
        private val WORDS = mapOf(
            STOP to setOf(
                "stop", "stop it", "stop the story", "stop please", "please stop", "enough", "that's enough", "thats enough", "no more",
                "no more story", "good night", "goodnight", "night", "night night", "the end", "end the story", "cancel", "turn it off",
                "i'm done", "im done", "we're done", "bye", "goodbye",
            ),
            PAUSE to setOf(
                "pause", "pause the story", "pause it", "wait", "wait a minute", "wait a second", "wait a moment", "wait please", "hold on",
                "hang on", "one moment", "one second", "just a second", "just a minute", "just a moment",
            ),
            GO_ON to setOf(
                "go on", "keep going", "carry on", "continue", "continue the story", "keep telling", "more", "more please", "and then",
                "what happens next", "what happened next", "go on please", "please go on", "never mind", "nevermind", "nothing", "okay",
                "ok", "yes", "yes please", "yeah", "thanks", "thank you", "sorry",
            ),
        )

        /** The one that [said] is, ignoring her name and punctuation; null for anything she should answer. */
        fun of(said: String): StoryWord? {
            val words = said.lowercase().replace('’', '\'').replace(Regex("[^a-z' ]"), " ")
                .split(' ').filter { it.isNotBlank() && it != "lena" && it != "hey" }.joinToString(" ")
            return WORDS.entries.firstOrNull { words in it.value }?.key
        }
    }
}
