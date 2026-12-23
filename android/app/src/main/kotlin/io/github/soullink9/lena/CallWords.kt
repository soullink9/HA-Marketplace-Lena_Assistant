package io.github.soullink9.lena

/**
 * Words around a call: what someone means when one is ringing and they've said her name, and how a room is called. Plain
 * Kotlin, checked by tests/app/call_check.
 */
object CallWords {
    private val NO = listOf(
        "no", "nope", "not", "don't", "dont", "decline", "reject", "ignore", "stop", "later", "busy", "never", "nobody", "hang up", "go away",
    )
    private val YES = listOf(
        "answer", "accept", "pick up", "pick it up", "take it", "take the call", "yes", "yeah", "yep", "sure", "ok", "okay", "hello", "connect", "put them through",
        "put him through", "put her through", "go ahead",
    )

    /** "the Kitchen", but "Mia's room" (the integration's calls.py says it the same way). */
    fun the(room: String): String {
        val named = listOf("the ", "my ", "our ").any { room.startsWith(it, ignoreCase = true) } || "'s " in room || "’s " in room
        return if (named) room else "the $room"
    }

    /**
     * True to answer, false to decline, null when it was neither. "Don't answer" and "not now" are a no, and so is anything
     * with both: a microphone doesn't open on a maybe.
     */
    fun answers(said: String): Boolean? {
        val words = " " + said.lowercase().replace('’', '\'').replace(Regex("[^a-z' ]"), " ").replace(Regex(" +"), " ").trim() + " "
        return when {
            NO.any { " $it " in words } -> false
            YES.any { " $it " in words } -> true
            else -> null
        }
    }
}
