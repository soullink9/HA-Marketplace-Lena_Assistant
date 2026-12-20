package io.github.soullink9.lena

/**
 * Cuts her reply into pieces to speak while it's still being written ([AssistChat.askStreaming]): text comes in
 * as the model writes it, a few characters at a time, and each sentence goes to [onPiece] as soon as it ends, so
 * she starts speaking after her first sentence instead of after her whole reply.
 *
 * A sentence ends at ".", "!" or "?" followed by a space, or at a line break; a full stop inside a number
 * ("2.5") or a web address doesn't end one, because no space follows it. A piece shorter than [SHORT]
 * characters ("Okay.") waits for the next sentence, so she doesn't stop and start between tiny ones. Plain
 * Kotlin, so tests/app/connection_check checks it away from Android.
 */
class Sentences(private val onPiece: (String) -> Unit) {

    companion object {
        /** A piece shorter than this is joined to the next sentence. */
        const val SHORT = 20

        /** Where a sentence ends: its punctuation and the space after it, or a line break. */
        private val END = Regex("[.!?…]+[\"'”’)]*\\s+|\\n+")
    }

    private val pending = StringBuilder()

    /** Whether any piece has gone to [onPiece] yet. */
    var started = false
        private set

    /** Adds what the model just wrote, and passes on every sentence it finished. */
    fun add(text: String) {
        pending.append(text)
        var from = 0
        var cut = -1
        for (end in END.findAll(pending)) {
            if (end.range.last + 1 - from >= SHORT || end.value.contains('\n')) {
                cut = end.range.last + 1
                emit(pending.substring(from, cut))
                from = cut
            }
        }
        if (cut >= 0) pending.delete(0, cut)
    }

    /** The reply is finished: passes on whatever is left. */
    fun finish() {
        emit(pending.toString())
        pending.clear()
    }

    private fun emit(piece: String) {
        val clean = piece.trim()
        if (clean.isEmpty()) return
        started = true
        onPiece(clean)
    }
}
