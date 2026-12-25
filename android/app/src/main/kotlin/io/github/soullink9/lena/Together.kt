package io.github.soullink9.lena

/**
 * Whether several people are talking with her at this display, and what that changes here: she keeps listening after each
 * answer, whoever's turn it is, and when something wasn't for her she says nothing and listens on. The integration knows
 * who's there by their voices ([VoiceId], together.py). Plain Kotlin, so tests/app/connection_check checks it away from
 * Android.
 */
class Together {

    companion object {
        /** So many things in a row that weren't for her: they're talking to each other, and she leaves them to it. */
        const val LEAVES_THEM = 4
    }

    @Volatile private var people = emptyList<String>()
    private var passed = 0

    /** Whether several people are talking with her here. */
    val now: Boolean get() = people.size > 1

    /** Who's in the conversation, as the integration just said; empty for a conversation with one person. */
    fun are(names: List<String>) {
        if (names.size < 2) passed = 0
        people = names
    }

    /**
     * Whether to listen on after her [answer], which is blank when it wasn't for her; null when it's a conversation with
     * one person, which goes by the setting.
     */
    fun listensOn(answer: String): Boolean? {
        if (!now) return null
        passed = if (answer.isBlank()) passed + 1 else 0
        if (passed < LEAVES_THEM) return true
        passed = 0
        return false
    }
}
