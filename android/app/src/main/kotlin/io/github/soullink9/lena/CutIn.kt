package io.github.soullink9.lena

/**
 * Talking with her like with a person: when you've finished your turn ([EndOfTurn]), and cutting in on hers.
 * What listens while she thinks and speaks is [CutInListener]; the sheet ([AskActivity]) stops her and listens to
 * you. This file is the part that decides, in plain Kotlin, checked by tests/app/presence_check.
 */

/** What makes her stop and listen while she's talking (Cutting in, the same on every display: [SharedSettings]). */
enum class CuttingIn {
    /** Her name, with the wake word on. Also while she's still thinking. */
    NAME,

    /** Talking over her is enough ([TalkedOver]); her name works too, with the wake word on. */
    TALKING,

    /** Only "stop" stops her. */
    OFF,
}

/** How long a pause means you've finished, when Lena decides it from your words so far. */
object EndOfTurn {
    /** Your words haven't changed for this long: your turn is over. */
    const val DONE_MS = 1_000L

    /** The same, when what you've said so far can't be the end of it ("turn off the…"). */
    const val MID_SENTENCE_MS = 2_000L

    /** The same, by the sound alone, with no words to go by (Home Assistant's speech-to-text hears you afterwards). */
    const val QUIET_MS = 900

    /** Words a sentence doesn't end on: the next one is still being looked for. */
    private val UNFINISHED = setOf(
        "a", "an", "the", "my", "your", "our", "his", "their", "and", "or", "but", "so", "because", "if", "when", "while",
        "to", "of", "for", "from", "with", "at", "by", "in", "into", "is", "are", "was", "um", "uh", "uhm", "hmm", "like", "then",
    )

    /** How long to wait after the last change to [words], what's been heard so far. */
    fun waitMs(words: String): Long {
        val text = words.trim()
        val last = text.lowercase().split(' ').last().trim { !it.isLetter() }
        return if (text.endsWith(",") || last in UNFINISHED) MID_SENTENCE_MS else DONE_MS
    }
}

/**
 * Whether someone is talking over her, from the microphone while she speaks with a voice that [OwnVoice] can't take
 * out (the phone's own, or a speaker elsewhere). It hears her too, as loud as this device's echo cancelling leaves
 * her, so the first second of her speaking only teaches it how loud that is; after that, a voice clearly louder than
 * she has been, for about half a second, is someone else's. On a device that barely removes her voice, nobody is that
 * much louder, so it stays quiet rather than have her interrupt herself.
 *
 * Fed every 80 ms by [CutInListener].
 */
class TalkedOver {
    companion object {
        /** 80 ms pieces of her speaking to learn from first. */
        const val LEARN = 12

        /** How much louder than her own echo a voice has to be, in decibels. */
        const val LOUDER_DB = 8.0

        /** Of the last [WINDOW] pieces, this many have to be that loud. */
        const val WINDOW = 6
        const val ENOUGH = 5

        /** Her echo is taken to be this much quieter with each piece, so one loud word doesn't count forever. */
        const val FADE_DB = 0.05
    }

    private var echo = -90.0
    private var learned = 0
    private val recent = ArrayDeque<Boolean>()

    /** One piece's level (dB below full scale), and whether the voice check hears speech. True: talked over. */
    fun hear(db: Double, voice: Boolean): Boolean {
        if (learned < LEARN) {
            learned++
            echo = maxOf(echo, db)
            return false
        }
        val over = voice && db > echo + LOUDER_DB
        if (!over) echo = maxOf(echo - FADE_DB, db)
        recent.addLast(over)
        while (recent.size > WINDOW) recent.removeFirst()
        return recent.count { it } >= ENOUGH
    }

    /** She isn't speaking: next time she does, her echo is learned again. */
    fun reset() {
        echo = -90.0
        learned = 0
        recent.clear()
    }
}

/**
 * When someone who's just talking over her has cut in ([CuttingIn.TALKING]), from the microphone without her own voice
 * ([OwnVoice]). She first lowers her voice, as anyone would: that makes them easier to hear, and if they go on, they've
 * cut in. If they don't, it wasn't for her: she's back at her usual volume after two seconds and stays there for a
 * while, longer each time, so a TV or someone talking to somebody else can't keep her down.
 *
 * Only for that setting. When it takes her name to cut in, her volume stays as it is until she's heard it: the
 * microphone always has something in it that isn't her, and she'd be hard to hear for no reason.
 *
 * Fed every 80 ms by [CutInListener].
 */
class Interrupted {
    private companion object {
        const val LOWERED = 25 // pieces she keeps her voice down: two seconds
        const val SETTLED = 3 // pieces until her lower voice has reached the microphone
        const val WINDOW = 10
        const val ENOUGH = 6
        const val FIRST = 2 // pieces of talking, out of one more, that make her lower her voice
        const val REST = 60 // pieces before she does it again when it was nothing
        const val LONGEST_REST = 8 * REST
    }

    private val talk = ArrayDeque<Boolean>()
    private var left = 0 // pieces until her voice comes back up
    private var rest = 0 // pieces until she may lower it again
    private var nextRest = REST

    /** Whether she should be speaking softly now. */
    val lower: Boolean get() = left > 0

    /** One piece: whether there's a voice in it that isn't hers. True when someone has clearly cut in. */
    fun hear(talking: Boolean): Boolean {
        talk.addLast(talking)
        while (talk.size > WINDOW) talk.removeFirst()
        if (left > 0) {
            // What was said until her lower voice arrived isn't looked at.
            if (left > LOWERED - SETTLED) talk.clear()
            if (--left > 0) return talk.count { it } >= ENOUGH
            talk.clear()
            rest = nextRest
            nextRest = minOf(2 * nextRest, LONGEST_REST)
        } else if (rest > 0) rest--
        else if (talk.takeLast(FIRST + 1).count { it } >= FIRST) left = LOWERED
        return false
    }
}

/**
 * One answer as she says it aloud, piece by piece (her voice tells it as each one starts, [Mouth.onPiece]), so it's
 * known how much of it was heard when someone cuts in, and where to go on when nobody did after all.
 */
class Speech(private val clock: () -> Long) {
    private companion object {
        /** How fast she talks, for how far into a piece she got: about 160 words a minute. */
        const val MS_PER_WORD = 375L
        val SPACES = Regex("\\s+")
    }

    private val done = mutableListOf<String>()
    private var since = 0L

    /** The piece she was in the middle of when she stopped, until she goes on with it ([resumes]). */
    private var stoppedIn = ""

    /** What she's saying right now; "" before she starts and once she's done. Read by the listening thread. */
    @Volatile
    var saying = ""
        private set

    /** A new answer. */
    fun begins() {
        done.clear()
        saying = ""
        stoppedIn = ""
    }

    /** She goes on with the same answer after stopping: the piece she was in the middle of comes again. */
    fun resumes() {
        if (saying.isNotEmpty()) stoppedIn = saying
        saying = ""
    }

    /** She starts on [piece]; the one before it has been said. */
    fun starts(piece: String) {
        finishes()
        stoppedIn = ""
        since = clock()
        saying = tidy(piece)
    }

    /** She's said all of it. */
    fun finishes() {
        if (saying.isNotEmpty()) done += saying
        saying = ""
    }

    /** What was heard of it so far: the pieces she finished, and the words she got to in the one she's saying. */
    fun heard(): String {
        val words = saying.split(' ').filter { it.isNotEmpty() }.take(((clock() - since) / MS_PER_WORD).toInt())
        return (done + words).joinToString(" ")
    }

    /** Everything she's said and is saying, for telling her own words from yours ([isEcho]). */
    fun soFar(): String = (done + saying).joinToString(" ").trim()

    /**
     * What's left of the [whole] answer, from the start of the piece she was saying: all of it before she's begun,
     * "" when she'd finished.
     */
    fun rest(whole: String): String {
        val text = tidy(whole)
        val piece = saying.ifEmpty { stoppedIn }
        if (piece.isEmpty()) return if (done.isEmpty()) text else ""
        var from = 0
        for (said in done) {
            val at = text.indexOf(said, from)
            if (at >= 0) from = at + said.length
        }
        val at = text.indexOf(piece, from)
        return text.substring(if (at >= 0) at else from).trim()
    }

    private fun tidy(text: String) = text.trim().replace(SPACES, " ")
}

/** Telling her words from yours. */
object Words {
    private fun of(text: String): List<String> =
        text.lowercase().replace('’', '\'').split(Regex("[^\\p{L}\\p{N}']+")).filter { it.isNotEmpty() }

    /**
     * Whether what was [heard] is only her own voice coming back through the microphone: nearly all of its words, in
     * order, are ones she just said ([hers]). One or two words don't say enough to call it her ("the kitchen").
     */
    fun isEcho(heard: String, hers: String): Boolean {
        val words = of(heard)
        if (words.size < 3) return false
        val said = of(hers)
        // The longest run of common words in the same order (the recognizer may mishear one in between).
        var row = IntArray(said.size + 1)
        for (word in words) {
            val next = IntArray(said.size + 1)
            for (i in said.indices) next[i + 1] = if (said[i] == word) row[i] + 1 else maxOf(row[i + 1], next[i])
            row = next
        }
        return row.last() >= words.size * 0.8
    }

    /** Whether she says [phrase] herself in [saying], so hearing it now means nothing ("Lena", "stop"). */
    fun says(saying: String, phrase: String): Boolean =
        " ${of(saying).joinToString(" ")} ".contains(" ${of(phrase).joinToString(" ")} ")
}
