package io.github.soullink9.lena

/**
 * A game with her on this display, as the integration describes it (games.py, for_display): the integration knows the
 * questions, the turns and the score, and this only shows them. No Android in it, so tests/app/games_check runs it.
 * [question] is what she asked last, [where] how far it is ("Question 3 of 10"), [turn] whose it is when they take
 * turns, and [log] the last few answers. [patienceMs] is how long she waits for somebody to begin, and [helps] what
 * the buttons say ("Hint", "Skip"). [over]: it has ended, and this is how.
 */
data class Game(
    val id: String,
    val title: String,
    val question: String,
    val where: String,
    val turn: String,
    val scores: List<Score>,
    val log: List<String>,
    val patienceMs: Long,
    val helps: List<String>,
    val over: Boolean,
) {
    /** Somebody's points, or everyone's together. */
    data class Score(val name: String, val points: Int)

    /** Whether there's somebody to wait for: after her answer she listens again. */
    val on: Boolean get() = !over

    /** The score that's furthest ahead, for the one to show as leading; null while nobody is. */
    val best: Int? get() = scores.maxOfOrNull { it.points }?.takeIf { most -> scores.size > 1 && scores.any { it.points < most } }

    /** The question as the screen shows it: whose turn it is stands above it, so the name she says first goes. */
    val shown: String get() = if (turn.isBlank()) question else question.removePrefix("$turn: ")

    /** What she said around the question ("Ooh, close. It starts with the letter B."), which the screen shows below it. */
    fun remark(answer: String): String =
        (if (over) answer else answer.trim().removeSuffix(question).trim().removeSuffix("$turn:")).trim()

    companion object {
        /**
         * Her answer when people were only talking among themselves ("let me think", "it's your turn"): she says
         * nothing and goes on listening. The integration's games.py has the same (LISTENING_ON).
         */
        const val LISTENING_ON = "…"

        /** How long a game stays on the screen with nobody saying anything, before a wall display goes back. */
        const val WAITS_MS = 2 * 60_000L

        /** Longest and shortest wait for an answer, whatever the integration says. */
        private val PATIENCE = 5_000L..60_000L

        /** How long to wait for somebody to begin, [seconds] from the integration (0 when it says nothing). */
        fun patience(seconds: Long, otherwise: Long): Long = if (seconds <= 0) otherwise else (seconds * 1_000).coerceIn(PATIENCE)

        /** Whether her [answer] means that nobody was talking to her. */
        fun wasNothing(answer: String): Boolean = answer.trim() == LISTENING_ON

        /** Whether what's written of her answer so far may still turn out to be nothing, so it isn't shown or said yet. */
        fun maybeNothing(written: String): Boolean = written.isBlank() || LISTENING_ON.startsWith(written.trim())
    }
}
