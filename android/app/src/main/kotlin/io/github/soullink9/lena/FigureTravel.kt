package io.github.soullink9.lena

import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.hypot

/** How she gets from one spot to the next: gently, popping up a little too far, faster and faster, slowing down, or evenly. */
enum class Pace {
    EASE, POP, RUSH, BRAKE, STEADY;

    /** How far along she is after [t] of the time, both 0 to 1; [POP] goes past the end and comes back. */
    fun at(t: Float): Float = when (this) {
        EASE -> t * t * (3 - 2 * t)
        POP -> (t - 1).let { 1 + 2.7f * it * it * it + 1.7f * it * it }
        RUSH -> t * t
        BRAKE -> 1 - (1 - t) * (1 - t)
        STEADY -> t
    }
}

/**
 * How all of her is turned on top of whatever she's doing, in radians: [roll] over to the viewer's left, [turn] around to
 * the viewer's right, and her head to that [side] and [up]. It's done by the page, so no model has to bring anything for it.
 */
data class Pose(val roll: Float = 0f, val turn: Float = 0f, val side: Float = 0f, val up: Float = 0f)

/**
 * One moment of a show: she gets [to] a spot in [ms] at that [pace], and into that [pose] on the way. Meanwhile she does
 * the first of the [motions] that the model has, to its end, with an expression ([look]). [heading]: which way she
 * flies, or null when she doesn't.
 */
data class Beat(
    val to: Spot, val ms: Long, val pose: Pose = Pose(), val pace: Pace = Pace.EASE,
    val motions: List<String> = emptyList(), val look: String? = null, val heading: Float? = null,
)

/**
 * How she comes in and goes out by herself, on her way from one display to another: a bit of a show, another one each
 * time. Someone who talks to her never waits for it ([FigureShow] cuts it short): for them there's only a [Dash].
 *
 * A show moves her across the screen, turns her as a whole, and uses motions by name with others to stand in for them, so
 * it goes with any model. Plain Kotlin, checked by tests/app/figure_check.
 */
object FigureTravel {
    /**
     * [words]: what it's called in a rehearsal. [small]: it keeps to the edge of the screen, for a screen saver someone may
     * be watching. [calm]: for when she's tired, and for the night. [flies]: only with her wings.
     */
    enum class Entrance(val words: String, val small: Boolean = false, val calm: Boolean = false, val flies: Boolean = false) {
        PEEK("Peeks in, waves and comes in", small = true, calm = true),
        PERISCOPE("Pops up from below", small = true, calm = true),
        BACKWARD("Sneaks in backward", calm = true),
        UPSIDE_DOWN("Hangs in from the top", flies = true),
        CARTWHEEL("Cartwheels in and gets dizzy"),
        TOO_FAR("Flies in too fast and misses", flies = true),
    }

    enum class Exit(val words: String, val small: Boolean = false, val calm: Boolean = false, val flies: Boolean = false) {
        ONE_MORE_LOOK("Waves, leaves and looks in once more", small = true, calm = true),
        ELEVATOR("Goes down like an elevator", small = true, calm = true),
        ROCKET("Takes off like a rocket", flies = true),
        CARTWHEEL("Cartwheels out"),
        BUMP("Bumps into the edge of the screen"),
    }

    /**
     * The same when somebody calls her: off at once here and there at once, so it's one quick move. [leaves] and [comes]:
     * what they're called in a rehearsal.
     */
    enum class Dash(val leaves: String, val comes: String, val flies: Boolean = false) {
        ASIDE("Called: off to the side", "Called: in from the side"),
        UP("Called: up and away", "Called: twirls down from above", flies = true),
        DOWN("Called: drops out of sight", "Called: jumps up from below"),
    }

    /** One of them, another one than [last]. */
    fun dash(last: Dash?, wings: Boolean = true, pick: (Int) -> Int): Dash =
        Dash.entries.filter { it != last && (wings || !it.flies) }.let { it[pick(it.size)] }

    /** Leaving a display takes this long when somebody calls her: with the word to Home Assistant it's under half a second. */
    const val DASH_MS = 380L
    /** Meanwhile she fades: from the middle of a big screen she can't get to the end of it in that time. */
    const val DASH_FADE_MS = 200L
    private const val ARRIVE_MS = 550L
    /** She never dashes farther than this, in her picture's sides, or she'd be too fast to be seen at all. */
    private const val DASH_FAR = 2.6f

    /** Off she goes from where she is, [from]. */
    fun leaves(dash: Dash, stage: Stage, from: Spot): Beat = with(Scenery(stage, from)) {
        when (dash) {
            Dash.ASIDE -> Beat(near(from, side(-OUT)), DASH_MS, lean(-0.35f), Pace.RUSH, look = "Surprised", heading = -way)
            Dash.UP -> Beat(near(from, top(-OUT).copy(x = from.x)), DASH_MS, Pose(turn = way * 2 * HALF_TURN), Pace.RUSH, look = "Surprised", heading = 0f)
            Dash.DOWN -> Beat(near(from, bottom(-OUT).copy(x = from.x)), DASH_MS, pace = Pace.RUSH, look = "Surprised")
        }
    }

    /** And there she is, where somebody called her: out of sight at first, and [to] her place in one go. */
    fun arrives(dash: Dash, stage: Stage, to: Spot): List<Beat> = with(Scenery(stage, to)) {
        when (dash) {
            Dash.ASIDE -> listOf(Beat(near(to, side(-OUT)), 0, lean(0.35f)), Beat(to, ARRIVE_MS, pace = Pace.POP, look = "Delighted", heading = way))
            Dash.UP -> listOf(Beat(near(to, top(-OUT).copy(x = to.x)), 0), Beat(to, ARRIVE_MS, Pose(turn = way * 2 * HALF_TURN), Pace.BRAKE, look = "Delighted"))
            Dash.DOWN -> listOf(Beat(near(to, bottom(-OUT).copy(x = to.x)), 0), Beat(to, ARRIVE_MS, pace = Pace.POP, look = "Delighted"))
        }
    }

    /** A show that fits, another one than [last]: [pick] chooses among them by their number. [wings]: whether she has any. */
    fun entrance(saver: Boolean, calm: Boolean, last: Entrance?, wings: Boolean = true, pick: (Int) -> Int): Entrance =
        Entrance.entries.filter { it != last && (it.small || !saver) && (it.calm || !calm) && (wings || !it.flies) }.let { it[pick(it.size)] }

    fun exit(saver: Boolean, calm: Boolean, last: Exit?, wings: Boolean = true, pick: (Int) -> Int): Exit =
        Exit.entries.filter { it != last && (it.small || !saver) && (it.calm || !calm) && (wings || !it.flies) }.let { it[pick(it.size)] }

    private const val HALF_TURN = PI.toFloat()
    private val WAVE = listOf("Wave", "Greeting")
    private val DIZZY = listOf("Dizzy", "ShakeHead")
    private val TIPTOE = listOf("Tiptoe")
    private val GOODBYE = listOf("Goodbye", "Wave", "Greeting")
    private const val WHEEL = "Cartwheel"

    /** Half as tall as a picture's side was when these distances were chosen. A model can have more room around it. */
    private const val HALF = 0.37f

    /** Her middle is this far outside, in her picture's sides, when nothing of her shows, however she's turned. */
    const val OUT = 0.55f

    /** How big she is on this [stage], in pixels: what all distances of a show are in. */
    internal fun unit(stage: Stage) = stage.side * (stage.build.feet - 0.5f) / HALF

    /**
     * The screen as a show sees it, from the side nearest to [spot]. Distances go by her own size, so a show looks the
     * same on a phone and on a TV. [way]: the way in from there, 1 (to the right) or -1.
     */
    private class Scenery(val stage: Stage, val spot: Spot) {
        val way = if (spot.x < 0.5f) 1f else -1f
        private val across = unit(stage) / stage.width.coerceAtLeast(1)
        private val down = unit(stage) / stage.height.coerceAtLeast(1)

        /** Her middle this far [inside] of the side she's nearest to, or of the [far] one; and [lower] than [spot]. */
        fun side(inside: Float, lower: Float = 0f, far: Boolean = false): Spot {
            val left = (way > 0) != far
            return Spot(if (left) inside * across else 1 - inside * across, spot.y + lower * down)
        }

        /** This far below the top of the screen, above its bottom, or away from [from]: [over] to the way in. */
        fun top(inside: Float, over: Float = 0f) = Spot(within(spot.x + way * over * across), inside * down)
        fun bottom(inside: Float, over: Float = 0f) = Spot(within(spot.x + way * over * across), 1 - inside * down)

        /** [there], or as far that way from [here] as she gets in a dash. */
        fun near(here: Spot, there: Spot): Spot {
            val far = hypot((there.x - here.x) / across, (there.y - here.y) / down)
            val part = if (far > DASH_FAR) DASH_FAR / far else 1f
            return Spot(here.x + (there.x - here.x) * part, here.y + (there.y - here.y) * part)
        }
        fun by(from: Spot, over: Float, lower: Float) = Spot(from.x + way * over * across, from.y + lower * down)

        private fun within(x: Float) = x.coerceIn(stage.halfWide, 1 - stage.halfWide)

        /** Leaning into the screen by [roll], with her head turned the way in by [side]. */
        fun lean(roll: Float, side: Float = 0f, up: Float = 0f, turn: Float = 0f) = Pose(-way * roll, way * turn, way * side, up)
    }

    /**
     * How she comes in on her way to [to]. The first beat takes no time: it's where she starts, out of sight. After the
     * last she's upright and in sight, and flies on to her place.
     */
    fun beats(show: Entrance, stage: Stage, to: Spot, msOf: (String) -> Long? = { null }): List<Beat> = with(Scenery(stage, to)) {
        when (show) {
            Entrance.PEEK -> listOf(
                Beat(side(-OUT), 0, lean(0.7f)),
                Beat(side(-0.12f), 550, lean(0.7f, side = 0.2f), Pace.POP, look = "Curious"),
                Beat(side(-0.12f), 700, lean(0.75f, side = 0.9f)),
                Beat(side(-0.12f), 700, lean(0.65f, side = -0.7f, up = 0.2f)),
                Beat(side(-0.02f), 350, lean(0.6f), look = "Delighted"),
                Beat(side(0.2f), 500, lean(0.2f), Pace.POP, WAVE, "Cheerful"),
            )
            Entrance.PERISCOPE -> listOf(
                Beat(bottom(-OUT), 0),
                Beat(bottom(-0.14f), 700, look = "Curious"),
                Beat(bottom(-0.14f), 600, lean(0f, side = 0.9f)),
                Beat(bottom(-0.14f), 600, lean(0f, side = -0.9f)),
                Beat(bottom(-OUT), 250, pace = Pace.RUSH),
                Beat(bottom(-OUT, over = 1f), 400),
                Beat(bottom(0.1f, over = 1f), 400, pace = Pace.POP, look = "Surprised"),
                Beat(bottom(0.6f, over = 1f), 500, pace = Pace.POP, motions = listOf("Cheer"), look = "Delighted"),
            )
            Entrance.BACKWARD -> listOf(
                Beat(side(-OUT), 0, lean(0f, turn = -1.3f)),
                Beat(side(0f), 600, lean(-0.12f, turn = -1.3f), Pace.BRAKE, TIPTOE),
                Beat(side(0.3f), 600, lean(0.08f, turn = -1.3f), Pace.BRAKE, TIPTOE),
                Beat(side(0.6f), 600, lean(-0.12f, turn = -1.3f), Pace.BRAKE, TIPTOE),
                Beat(side(0.6f), 500, lean(0f, turn = -1.3f, side = 1.1f), look = "Curious"), // over her shoulder
                Beat(side(0.7f), 250, motions = listOf("Startled"), look = "Surprised"),
                Beat(side(0.7f), 300, motions = listOf("Curtsy"), look = "Shy"),
            )
            Entrance.UPSIDE_DOWN -> listOf(
                Beat(top(-OUT, over = 0.3f), 0, Pose(HALF_TURN)),
                Beat(top(-0.02f, over = 0.3f), 600, Pose(HALF_TURN), Pace.POP, look = "Curious"),
                Beat(top(-0.02f, over = 0.3f), 600, Pose(HALF_TURN - 0.12f, side = 0.9f)),
                Beat(top(-0.02f, over = 0.3f), 600, Pose(HALF_TURN + 0.12f, side = -0.9f)),
                Beat(top(0.02f, over = 0.3f), 300, Pose(HALF_TURN), motions = WAVE, look = "Playful"),
                // Over the way in, or her head would swing out over the side of the screen.
                Beat(top(0.75f, over = 0.3f), 800, Pose(if (way > 0) 2 * HALF_TURN else 0f), Pace.BRAKE, look = "Delighted"),
            )
            Entrance.CARTWHEEL -> (msOf(WHEEL)?.let { ms -> // her own, which goes to the right
                listOf(
                    Beat(side(-OUT), 0, Pose(turn = if (way > 0) 0f else HALF_TURN)),
                    Beat(side(1f), ms * 9 / 10, Pose(turn = if (way > 0) 0f else HALF_TURN), Pace.STEADY, listOf(WHEEL)),
                )
            } ?: listOf(
                Beat(side(-OUT), 0),
                Beat(side(1f), 1_500, Pose(-way * 4 * HALF_TURN), Pace.BRAKE, look = "Delighted"),
            )) + listOf(
                Beat(side(1.05f), 350, lean(0.3f), look = "Uneasy"),
                Beat(side(0.95f), 450, lean(-0.25f)),
                Beat(side(1f), 450, lean(0.15f)),
                Beat(side(1f), 300, motions = DIZZY, look = "Playful"),
            )
            Entrance.TOO_FAR -> listOf(
                Beat(side(-OUT), 0),
                Beat(side(-OUT, far = true), 1_000, heading = way),
                Beat(side(-OUT, far = true), 600, lean(-0.7f)),
                Beat(side(-0.08f, far = true), 500, lean(-0.7f), Pace.POP, look = "Surprised"),
                Beat(side(-0.08f, far = true), 700, lean(-0.65f, side = -0.8f), look = "Uneasy"),
                Beat(side(0.35f, far = true), 500, pace = Pace.POP, motions = listOf("Shrug"), look = "Playful"),
            )
        }
    }

    /** How she goes out from where she is, [from], on her feet. After the last beat nothing of her shows. */
    fun beats(show: Exit, stage: Stage, from: Spot, msOf: (String) -> Long? = { null }): List<Beat> = with(Scenery(stage, from)) {
        when (show) {
            Exit.ONE_MORE_LOOK -> listOf(
                Beat(from, 300, motions = GOODBYE, look = "Cheerful"),
                Beat(side(-OUT), 600, pace = Pace.RUSH, heading = -way),
                Beat(side(-OUT), 700, lean(0.7f)),
                Beat(side(-0.08f), 450, lean(0.7f), Pace.POP, look = "Playful"),
                Beat(side(-0.08f), 900, lean(0.6f, side = 0.4f), motions = listOf("Wink")),
                Beat(side(-OUT), 300, lean(0.7f), Pace.RUSH),
            )
            Exit.ELEVATOR -> listOf(
                Beat(from, 300, motions = listOf("Nod"), look = "Content"),
                Beat(bottom(-OUT).copy(x = from.x), 2_600, pace = Pace.STEADY, motions = GOODBYE, look = "Playful"),
            )
            Exit.ROCKET -> listOf(
                Beat(by(from, 0f, 0.05f), 500, motions = listOf("TakeOff"), look = "Determined"),
                Beat(by(from, 0.04f, 0.05f), 90, lean(0.09f)),
                Beat(by(from, -0.04f, 0.05f), 90, lean(-0.09f)),
                Beat(by(from, 0.04f, 0.05f), 90, lean(0.09f)),
                Beat(by(from, -0.04f, 0.05f), 90, lean(-0.09f)),
                Beat(top(-OUT).copy(x = from.x), 550, pace = Pace.RUSH, look = "Delighted", heading = 0f),
            )
            Exit.CARTWHEEL -> listOf(Beat(from, 300, motions = GOODBYE, look = "Playful")) + (msOf(WHEEL)?.let { ms ->
                val turned = Pose(turn = if (way < 0) 0f else HALF_TURN)
                listOf(Beat(from, 350, turned), Beat(side(-OUT), ms * 9 / 10, turned, Pace.RUSH, listOf(WHEEL)))
            } ?: listOf(
                Beat(by(from, 0.12f, 0f), 450, lean(0.35f)),
                Beat(side(-OUT), 1_100, Pose(way * 4 * HALF_TURN), Pace.RUSH, look = "Delighted"),
            ))
            Exit.BUMP -> listOf(
                Beat(by(from, 0.5f, 0f), 700, lean(0f, turn = -0.9f), look = "Determined"),
                Beat(side(0.14f), 300, lean(0f, turn = -0.9f), Pace.RUSH),
                Beat(side(0.55f), 450, lean(0.45f), Pace.BRAKE, listOf("Startled"), "Surprised"),
                Beat(side(0.55f), 300, motions = listOf("Bonk", "ShakeHead"), look = "Annoyed"),
                Beat(side(-OUT), 900, lean(0f, turn = -1.1f)),
            )
        }
    }

    /** How long a show takes with a model whose motions take that long ([msOf]; null when it doesn't have one). */
    fun lasts(beats: List<Beat>, msOf: (String) -> Long?): Long = beats.sumOf { it.ms + stays(it, msOf) }

    /** How much longer than its way a beat takes, until its motion is nearly over, so the next one runs into it. */
    fun stays(beat: Beat, msOf: (String) -> Long?): Long =
        ((beat.motions.firstNotNullOfOrNull(msOf) ?: 0) * 8 / 10 - beat.ms).coerceAtLeast(0)

    /** Where she is [part] of the way through a [beat] that began at [from]. */
    fun along(from: Spot, beat: Beat, part: Float): Spot {
        val done = beat.pace.at(part.coerceIn(0f, 1f))
        return Spot(from.x + (beat.to.x - from.x) * done, from.y + (beat.to.y - from.y) * done)
    }

    /** Whether nothing of her shows at [spot], however she's turned. */
    fun unseen(stage: Stage, spot: Spot): Boolean {
        val outside = maxOf(abs(spot.x - 0.5f) * stage.width - stage.width / 2f, abs(spot.y - 0.5f) * stage.height - stage.height / 2f)
        return outside >= (OUT - 0.001f) * unit(stage)
    }
}
