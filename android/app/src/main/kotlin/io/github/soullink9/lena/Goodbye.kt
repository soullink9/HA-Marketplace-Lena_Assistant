package io.github.soullink9.lena

/**
 * What people say to end a conversation ("thanks", "that's all", "stop"). Said on its own, she doesn't answer it: the
 * sheet just closes, and goes back to the wall display or screen saver.
 *
 * "Goodnight" is one too, but the first time she answers it, with what's still open or on in the house (the
 * integration's around.py). Said again after that, it's only a goodbye.
 *
 * Plain Kotlin, checked by tests/app/onthego_check.
 */
object Goodbye {
    private val GOODNIGHTS = setOf("good night", "goodnight")
    private val GOODBYES = GOODNIGHTS + setOf(
        "stop", "cancel", "never mind", "nevermind", "nothing", "that's all", "that is all", "that's it",
        "thats all", "thats it", "thank you", "thanks", "thanks a lot", "thank you very much", "no thanks", "no thank you",
        "goodbye", "good bye", "bye", "bye bye", "all done", "done", "i'm done", "im done", "i am done", "we're done",
        "go away", "dismiss", "close", "that'll be all", "thatll be all", "okay thanks", "ok thanks", "okay thank you",
        "ok thank you", "got it thanks", "perfect thanks", "great thanks",
    )

    /** Whether everything [said] is a goodbye, ignoring her name and punctuation. "Thanks, turn off the lights" isn't. */
    fun isOne(said: String): Boolean = words(said) in GOODBYES

    /** Whether [said] ends a conversation in which [before] was said to her. */
    fun ends(said: String, before: List<String>): Boolean =
        isOne(said) && (words(said) !in GOODNIGHTS || before.any { words(it) in GOODNIGHTS })

    private fun words(said: String): String = said.lowercase().replace('’', '\'').replace(Regex("[^a-z' ]"), " ")
        .split(' ').filter { it.isNotBlank() && it != "lena" && it != "jarvis" && it != "hey" }.joinToString(" ")
}
