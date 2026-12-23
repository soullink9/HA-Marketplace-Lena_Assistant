package io.github.soullink9.lena

/**
 * The sounds she can make between her words, written into her answer as "[laugh]" or "[sigh]" when her voice with
 * feeling will say it (the Lena integration's feeling.py asks her for them). Only that voice can make them: they're
 * taken out of what's shown, and out of what any other voice says. Plain Kotlin, checked by tests/app/connection_check.
 */
object VoiceSounds {
    private val SOUND = Regex("\\[(?:laugh|chuckle|sigh|gasp|groan)][ \\t]*", RegexOption.IGNORE_CASE)

    /** The start of one, at the end of an answer that's still being written. */
    private val STARTED = Regex("\\[[a-z]{0,7}$", RegexOption.IGNORE_CASE)

    /** [text] without them. */
    fun without(text: String): String = text.replace(SOUND, "")

    /** The same for an answer that's still being written, so half a sound never shows. */
    fun withoutYet(text: String): String = without(text).replace(STARTED, "")
}

/**
 * Her voice with feeling, as the Lena integration names it: [engine], the text-to-speech that says things the way she
 * feels, and [everyday], the ordinary one it speaks for.
 */
data class FeelingVoice(val engine: String, val everyday: String?) {
    /** The voice to use on a display where [chosen] is: hers, unless another than the everyday one was chosen ("" is none). */
    fun instead(chosen: String): String? = engine.takeIf { chosen.isBlank() || chosen == everyday || chosen == engine }
}
