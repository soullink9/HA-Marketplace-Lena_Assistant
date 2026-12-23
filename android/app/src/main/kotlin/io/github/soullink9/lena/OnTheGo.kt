package io.github.soullink9.lena

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.async
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.channels.ReceiveChannel
import kotlinx.coroutines.channels.consumeEach
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

/**
 * A conversation with her where the sheet ([AskActivity]) doesn't fit: through the car ([CarActivity]) and on a watch
 * ([WatchActivity]). It listens, asks, says her answer while it's still being written, and listens again, until
 * you've nothing more to say. What the screen shows comes from [now] and [level]; stopping her is cancelling
 * [converse].
 *
 * Everything that needs Android or the network is behind [Parts] ([GoParts]), so tests/app/onthego_check runs whole
 * conversations on any computer.
 */
class OnTheGo(private val parts: Parts) {

    enum class Phase { IDLE, LISTENING, THINKING, SPEAKING }

    /** What's going on: the last thing you said, her answer as far as it's written, and what went wrong, if anything. */
    data class Now(val phase: Phase = Phase.IDLE, val heard: String = "", val answer: String = "", val problem: String? = null)

    /** Something went wrong that's worth telling whoever is talking to her, in words. */
    class Trouble(message: String) : Exception(message)

    /** What a conversation is made of. Each of these throws [Trouble] with what to tell you when it can't do it. */
    interface Parts {
        /** Gets Home Assistant ready for the first question: where she is, first of all. Runs while you're talking. */
        suspend fun ready()
        /** Listens once: what you said, or "" when you said nothing. */
        suspend fun hear(onLevel: (Float) -> Unit): String
        /** Whether that was only a goodbye. */
        fun goodbye(said: String): Boolean
        /** Her answer to something she handles on this device (a timer), or null for everything else. */
        fun own(question: String): String?
        /** Asks her: her whole answer, and to [onText] each bit of it as it's written. */
        suspend fun ask(question: String, onText: (String) -> Unit): String
        /** How an answer reads aloud, without its formatting. */
        fun plain(answer: String): String
        /** Whether she speaks here. */
        val speaks: Boolean
        /** Says [pieces] as they come, telling [onPiece] as each begins to sound. */
        suspend fun say(pieces: ReceiveChannel<String>, onPiece: () -> Unit)
        /** Says something with this device's own voice, when [say] couldn't, or Home Assistant isn't there. */
        suspend fun sayAnyway(text: String)
        /** Whether what went wrong is said too, because nobody's looking at a screen. */
        val tellsTrouble: Boolean
        /** Whether she listens again after this answer. */
        fun listensAfter(answer: String): Boolean
    }

    companion object {
        /** After she's spoken, a moment before listening, so the microphone doesn't catch the end of her voice. */
        const val AFTER_HER_MS = 350L
    }

    private val state = MutableStateFlow(Now())
    private val loud = MutableStateFlow(0f)

    val now: StateFlow<Now> = state.asStateFlow()

    /** How loud you are while she listens, 0 to 1. */
    val level: StateFlow<Float> = loud.asStateFlow()

    /** Talks until the conversation is over. Cancelling it stops her at once. */
    suspend fun converse() {
        try {
            coroutineScope {
                val ready = async { runCatching { parts.ready() }.onFailure { if (it is CancellationException) throw it } }
                var first = true
                while (true) {
                    state.update { it.copy(phase = Phase.LISTENING, heard = "", problem = null) }
                    val said = parts.hear { loud.value = it }.trim()
                    loud.value = 0f
                    if (said.isEmpty()) {
                        // Saying nothing after an answer is how a conversation ends; before one, it's worth a word.
                        if (first) throw Trouble("I didn't catch that.")
                        break
                    }
                    if (parts.goodbye(said)) break
                    state.update { Now(Phase.THINKING, heard = said) }
                    val own = parts.own(said)
                    val answer = if (own != null) own.also { sayWhole(it) } else {
                        ready.await()
                        ask(said)
                    }
                    if (!parts.listensAfter(answer)) break
                    first = false
                    if (parts.speaks) delay(AFTER_HER_MS)
                }
                ready.cancel()
            }
        } catch (e: Trouble) {
            state.update { it.copy(phase = if (parts.tellsTrouble) Phase.SPEAKING else Phase.IDLE, problem = e.message) }
            if (parts.tellsTrouble) sayAnyway(e.message.orEmpty())
        } finally {
            loud.value = 0f
            state.update { it.copy(phase = Phase.IDLE) }
        }
    }

    /** Says something that's already whole. */
    private suspend fun sayWhole(answer: String) = coroutineScope {
        state.update { it.copy(answer = parts.plain(answer)) }
        val saying = Saying(this)
        saying.add(answer)
        saying.end()
    }

    /** Asks [question] and says the answer while it's being written; returns once it's all said. */
    private suspend fun ask(question: String): String = coroutineScope {
        val saying = Saying(this)
        val sentences = Sentences(saying::add)
        val written = StringBuilder()
        try {
            val answer = parts.ask(question) { text ->
                written.append(text)
                state.update { it.copy(answer = parts.plain(written.toString())) }
                sentences.add(text)
            }
            // An agent that doesn't write as it goes gives it all at the end.
            if (written.isEmpty()) sentences.add(answer)
            sentences.finish()
            state.update { it.copy(answer = parts.plain(answer)) }
            answer
        } finally {
            saying.end() // what was already written is still said before anything that went wrong
        }
    }

    /**
     * One answer being said, piece by piece: it starts with the first piece. When her voice fails partway, this
     * device's own voice says what's left.
     */
    private inner class Saying(private val scope: CoroutineScope) {
        private val pieces = Channel<String>(Channel.UNLIMITED)
        private val all = mutableListOf<String>()
        private var begun = 0 // how many of them have begun to sound
        private var job: Job? = null

        fun add(piece: String) {
            val plain = parts.plain(piece)
            if (!parts.speaks || plain.isBlank()) return
            all += plain
            pieces.trySend(plain)
            if (job == null) job = scope.launch { say() }
        }

        /** Nothing more is coming: waits until it's all said. */
        suspend fun end() {
            pieces.close()
            job?.join()
        }

        private suspend fun say() {
            try {
                parts.say(pieces) {
                    begun++
                    state.update { it.copy(phase = Phase.SPEAKING) }
                }
            } catch (e: CancellationException) {
                throw e
            } catch (_: Exception) { // logged where it happened
                pieces.consumeEach { }
                state.update { it.copy(phase = Phase.SPEAKING) }
                // The piece it failed in is said again: half a sentence is worse than hearing its start twice.
                sayAnyway(all.drop((begun - 1).coerceAtLeast(0)).joinToString(" "))
            }
        }
    }

    private suspend fun sayAnyway(text: String) {
        try {
            parts.sayAnyway(text)
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) { // nothing left to say it with; it's on the screen
        }
    }
}
