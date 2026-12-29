package io.github.soullink9.lena

import kotlin.math.abs

/** Something her 3D figure does once: a [motion] and an expression ([look]), named as in the model; either can be missing. */
data class Act(val motion: String?, val look: String? = null)

/** One step of a rehearsal: what's shown ([motion], [look]) for [ms], and its [name] in words. */
data class Try(val motion: String?, val look: String?, val ms: Long, val name: String)

/**
 * What her 3D figure does with her hands and face: along with her words, when something happens, and now and then while
 * nobody needs her. The names are the model's (docs/development/Figure.md); for one it doesn't have the page takes
 * what's nearest, or leaves it out.
 * Plain Kotlin, checked by tests/app/figure_check.
 */
object FigureActs {
    private fun words(pattern: String) = Regex("(?<![\\w'])(?:$pattern)(?![\\w'])", RegexOption.IGNORE_CASE)

    /** The same, but only where a sentence begins: "No." and not "there's no milk". */
    private fun starting(pattern: String) = Regex("(?:^|[.!?] +)(?:$pattern)(?![\\w'])", RegexOption.IGNORE_CASE)

    /** What goes with a sentence of hers; the first that fits wins, so what's rarer and says more comes first. */
    private val SAID = listOf(
        Regex("\\[laugh]", RegexOption.IGNORE_CASE) to Act("Laugh", "Amused"),
        Regex("\\[chuckle]", RegexOption.IGNORE_CASE) to Act("Giggle", "Amused"),
        Regex("\\[gasp]", RegexOption.IGNORE_CASE) to Act("Startled", "Surprised"),
        Regex("\\[(?:sigh|groan)]", RegexOption.IGNORE_CASE) to Act("EyeRoll", "Exasperated"),
        words("hehe|tee-?hee") to Act("Giggle", "Amused"),
        words("ha ?ha(?: ?ha)*|that's hilarious") to Act("Laugh", "Amused"),
        words("well done|good job|great job|bravo|proud of you") to Act("Clap", "Delighted"),
        words("congratulations|hooray|happy birthday|you did it|we did it|you found me|you got me|there you are") to Act("Cheer", "Delighted"),
        words("good ?night|sleep well|sweet dreams") to Act("BlowKiss", "Tender"),
        words("hugs?") to Act("OfferHug", "Tender"),
        words("thank you|thanks|my pleasure|you're welcome|at your service") to Act("Curtsy", "Fond"),
        words("goodbye|bye|see you") to Act("Goodbye", "Cheerful"),
        words("hello|hi|hey|good morning|good evening|good afternoon|welcome (?:home|back)") to Act("Wave", "Cheerful"),
        words("watch out|careful|warning|leak|smoke|alarm went off") to Act("Startled", "Afraid"),
        words("wow|no way|oh my|really\\?|you're kidding") to Act("Startled", "Surprised"),
        words("yuck|eww?|gross|disgusting") to Act("ShakeHead", "Disgusted"),
        words("i love|my favorite|adorable|gorgeous") to Act("HeartHands", "Delighted"),
        words("our secret|between you and me|quiet|hush|shh+") to Act("Shush", "Playful"),
        words("just kidding|kidding|you know i'm right|told you") to Act("Wink", "Smug"),
        words("time to go|running late|you're late|hurry") to Act("TapWrist", "Curious"),
        words("i(?:'ll| will) (?:handle|take care|make sure|see to)|consider it done|leave it to me") to Act("Nod", "Determined"),
        words("sorry|i can't|i couldn't|couldn't|unfortunately|that didn't work|unable") to Act("ShakeHead", "Uneasy"),
        words("if you insist|if you say so|whatever you say|must i") to Act("Shrug", "Contemptuous"),
        words("how dare you|that's outrageous") to Act("ShakeHead", "Angry"),
        words("i don't know|no idea|not sure|who knows|up to you|your call") to Act("Shrug", "Curious"),
        words("i miss|that's sad|poor thing") to Act(null, "Sad"),
        words("aww?|you're sweet|flattered|blush") to Act("HandOnHeart", "Shy"),
        words("let me (?:see|think|check)|hmm+|interesting|i wonder") to Act(null, "Focused"),
        words("phew|finally|that's a relief") to Act("Nod", "Relieved"),
        starting("no(?! problem| worries)|nope|never|not a chance") to Act("ShakeHead"),
        starting("done|okay|ok|sure|of course|all set|got it|yes|yep|absolutely|will do") to Act("Nod"),
        words("ta-?da|look at (?:me|that)|surprise") to Act("Twirl", "Proud"),
    )

    /** What she does along with [piece] of her answer; null for most of what she says. */
    fun forWords(piece: String): Act? = SAID.firstOrNull { it.first.containsMatchIn(piece.replace('’', '\'')) }?.second

    /** What she does the moment something makes her feel [moment]; her face goes on showing it by itself. */
    fun forMoment(moment: String?): Act? = when (moment) {
        "Worried" -> Act("Startled", "Afraid")
        "Amused" -> Act("Laugh")
        "Delighted" -> Act("Cheer")
        "Proud" -> Act("Twirl")
        "Touched" -> Act("HandOnHeart", "Tender")
        "Relieved" -> Act("Nod")
        "Exasperated" -> Act("EyeRoll")
        "Offended" -> Act("ShakeHead")
        else -> null
    }

    /** She couldn't do what was asked, or didn't hear it. */
    val FAILED = Act("ShakeHead", "Uneasy")

    /** Somebody touched her where she was hiding (hide and seek). */
    val FOUND = Act("Cheer", "Surprised")

    /** A timer or an alarm starts ringing beside her, and what she does then ([fuss]), by turns with pointing at Stop. */
    val RINGS = Act("Startled", "Surprised")

    /** What she does about the ringing the [turn]th time: she holds her ears or, when it's [near] enough, pushes its button. */
    fun fuss(turn: Int, near: Boolean): String = if (near && turn % 2 != 0) "push" else "ears"

    /** Something small to do while nobody needs her, by her [mood] and [energy]: [turn] picks one of those she [can]. */
    fun idle(mood: String?, energy: String?, turn: Int, can: (String) -> Boolean = { true }): Act {
        val own = when {
            energy == "Drained" || energy == "Groggy" -> listOf(Act("Yawn"), Act("LookLeft"), Act("Yawn"), Act("LookRight"), Act("Yawn"), Act("Drink"), Act("Stretch"))
            else -> when (mood) {
                "Cheerful", "Playful", "Smug", "Restless" -> listOf(
                    Act("Twirl", "Playful"), Act("Wink"), Act("LookLeft"), Act("Dance"), Act("Curtsy", "Playful"), Act("HairFlip"), Act("LookRight"),
                    Act("FairyDust"), Act("HappyWiggle"), Act("Peekaboo"), Act("Butterfly"), Act("Toss"), Act("WingShake"),
                )
                "Grumpy" -> listOf(Act("LookLeft"), Act("Shrug"), Act("LookRight"), Act("ShakeHead"), Act("EyeRoll"), Act("HandsOnHips"), Act("Dust"))
                "Wistful", "Uneasy" -> listOf(Act("LookLeft"), Act(null, "Tender"), Act("LookRight"), Act(null, "Sad"), Act("PlayWithHair"), Act("Butterfly"), Act("LookUp"))
                else -> listOf(
                    Act("LookLeft", "Curious"), Act("Read"), Act("Nod", "Content"), Act("Preen"), Act("LookRight", "Curious"), Act("Drink"), Act(null, "Content"),
                    Act("PlayWithHair"), Act("Twirl", "Happy"), Act("Dust"), Act("Butterfly"), Act("Stretch"), Act("WingShake"),
                )
            }
        }.filter { it.motion == null || can(it.motion) }
        return if (own.isEmpty()) Act(null, "Content") else own[Math.floorMod(turn, own.size)]
    }

    /** Pointing from where she is ([from]) at [x], [y] on the screen; the model's left and right are the viewer's. */
    fun pointing(from: Spot, x: Float, y: Float): String {
        val (across, down) = x - from.x to y - from.y
        return when {
            abs(across) >= abs(down) * 0.6f -> if (across < 0) "PointLeft" else "PointRight"
            down < 0 -> "PointUp"
            else -> "PointDown"
        }
    }

    /** Which way a touch at [x] is from her, for a glance at it: -1 (left) to 1. */
    fun glance(from: Spot, x: Float): Float = ((x - from.x) * 2.5f).coerceIn(-1f, 1f)

    private val STATES = setOf("on", "off", "open", "closed", "home", "away", "today", "unavailable", "unknown", "more", "now", "lights", "locked", "unlocked")

    /** Letters and spaces only, and "lights" as "light", for finding a name in a sentence. */
    private fun bare(text: String) = text.lowercase().replace(Regex("[^\\p{L}\\p{N}]+"), " ").trim()
        .split(' ').joinToString(" ") { if (it.length > 3) it.removeSuffix("s") else it }

    /** The card she's talking about in [piece]: the one with the longest name on it that she says; null for none. */
    fun about(piece: String, cards: List<Card>): Card? {
        val said = " ${bare(piece)} "
        return cards.flatMap { card -> card.words.map { card to it } }
            .filter { (_, name) -> name.count(Char::isLetter) >= 4 && name.lowercase() !in STATES }
            .map { (card, name) -> card to bare(name) }
            .filter { (_, name) -> name.isNotEmpty() && " $name " in said }
            .maxByOrNull { (_, name) -> name.length }?.first
    }

    /** Whether she's speaking of a timer, alarm or reminder, which are at the top of the wall display. */
    fun aboutCountdown(piece: String): Boolean = words("timers?|alarms?|reminders?").containsMatchIn(piece)

    /** How a rehearsal goes: what she does on the ground, in the air and sitting, then her moods. */
    private val ORDER = listOf(
        "Greeting", "Idle", "Listening", "Thinking", "Talking", "Nod", "ShakeHead", "Shrug", "Curtsy", "PointLeft", "PointRight",
        "PointUp", "PointDown", "LookLeft", "LookRight", "TakeOff", "Flying", "Land", "SitDown", "Sit", "StandUp", "Twirl", "Laugh",
        "Cheer", "Startled", "Yawn", "Wink",
    )
    private const val LOOK_MS = 1_800L

    /**
     * Everything a model can do, one after another: each of its [motions] (with their lengths in seconds), together with
     * the expression of the same name, and then the expressions ([looks]) that are left.
     */
    fun rehearsal(motions: Map<String, Float>, looks: List<String>): List<Try> {
        val known = ORDER.mapNotNull { name -> motions.keys.firstOrNull { it.equals(name, ignoreCase = true) } }
        val moving = (known + (motions.keys - known.toSet())).map { name ->
            val ms = (motions.getValue(name) * 1_000).toLong().coerceIn(1_500, 4_000)
            Try(name, looks.firstOrNull { it.equals(name, ignoreCase = true) }, ms, spoken(name))
        }
        val shown = moving.mapNotNull { it.look }.toSet()
        return moving + (looks - shown).map { Try(null, it, LOOK_MS, spoken(it)) }
    }

    /** "ShakeHead" as "Shake head". */
    private fun spoken(name: String): String = name.replace('_', ' ').replace(Regex("(?<=[a-z])(?=[A-Z])"), " ").lowercase().replaceFirstChar(Char::uppercase)
}
