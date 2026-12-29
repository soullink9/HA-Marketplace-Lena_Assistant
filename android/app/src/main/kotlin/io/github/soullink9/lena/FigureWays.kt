package io.github.soullink9.lena

import kotlin.math.abs
import kotlin.math.sign

/** What she wears, as Home Assistant calls it, and which version of it. */
data class Outfit(val name: String, val version: String)

/** How she gets around, in the words of assets/figure/figure.js: with her wings, or without them. */
enum class Gait(val word: String) { FLY("fly"), WALK("walk"), RUN("run"), TIPTOE("tiptoe"), HOP("hop"), CLIMB("climb") }

/** One stretch of her way: she gets [to] a spot in [ms]. [heading]: -1 to the left, 1 to the right. */
data class Leg(val way: Gait, val to: Spot, val ms: Long, val heading: Float)

/**
 * How she gets from place to place on her own feet: along the bottom of the screen or the top of a card, up its front hand
 * over hand, and down with a hop. Plain Kotlin, checked by tests/app/figure_check.
 */
object FigureWays {
    // How long she takes for as far as she's tall. That's quick for her size, and a wall display is thirty times as wide.
    private const val WALK_MS = 420L
    private const val RUN_MS = 190L
    private const val CLIMB_MS = 480L
    /** Farther than this, in her own heights, she runs. */
    private const val FAR = 7f
    private const val LONGEST_MS = 4_000L
    private const val SHORTEST_MS = 250L
    /** The model's jump at the speed figure.js plays it with, and when in it she's off the ground. */
    const val HOP_MS = 1_130L
    private const val OFF = 0.3f
    private const val DOWN = 0.68f
    /** What's no higher than this is a step, in her own heights, and up to here she hops onto it; more is a climb. */
    private const val STEP = 0.15f
    private const val HOPS = 0.6f
    /** How far to the side a hop takes her. */
    private const val ASIDE = 0.7f
    /** With her wings she still walks where it's no farther than this, on the same level. */
    private const val STROLL = 5f
    /** While somebody waits for her, all of her way takes no longer than this. */
    private const val HURRY_MS = 1_500L

    private fun tall(stage: Stage) = 2 * (stage.build.feet - 0.5f) * stage.side

    /** From [from] to [to], both of them something she stands on. In a [hurry] she runs. */
    fun legs(stage: Stage, from: Spot, to: Spot, hurry: Boolean = false): List<Leg> {
        val tall = tall(stage)
        val legs = mutableListOf<Leg>()
        var at = from
        fun across(x: Float, y: Float = at.y) {
            val far = abs(x - at.x) * stage.width / tall
            if (far < 0.02f && y == at.y) return
            val runs = hurry || far > FAR
            val ms = (far * if (runs) RUN_MS else WALK_MS).toLong().coerceIn(SHORTEST_MS, LONGEST_MS)
            legs += Leg(if (runs) Gait.RUN else Gait.WALK, Spot(x, y), ms, sign(x - at.x))
            at = Spot(x, y)
        }
        fun hop(x: Float, y: Float) {
            legs += Leg(Gait.HOP, Spot(x, y), HOP_MS, sign(x - at.x))
            at = Spot(x, y)
        }
        val up = (from.y - to.y) * stage.height / tall
        val side = ASIDE * tall / stage.width
        val way = sign(to.x - from.x)
        when {
            abs(up) <= STEP -> across(to.x, to.y)
            up in STEP..HOPS -> { // from beside it, up on it
                if (abs(to.x - from.x) > side) across(to.x - way * side)
                hop(to.x, to.y)
            }
            up > 0 -> {
                across(to.x)
                legs += Leg(Gait.CLIMB, to, (up * CLIMB_MS).toLong().coerceIn(SHORTEST_MS, LONGEST_MS), 0f)
            }
            else -> { // off it, on the side she has to go to
                val x = if (abs(to.x - from.x) > side) from.x + way * side else to.x
                hop(x, to.y)
                across(to.x)
            }
        }
        val all = legs.sumOf { it.ms }
        return if (!hurry || all <= HURRY_MS) legs else legs.map { it.copy(ms = it.ms * HURRY_MS / all) }
    }

    /** Whether she'd walk there, also with wings: a few steps along what she stands on. */
    fun strolls(stage: Stage, from: Spot, to: Spot): Boolean =
        abs(from.y - to.y) * stage.height < STEP * tall(stage) && abs(from.x - to.x) * stage.width < STROLL * tall(stage)

    /** Where she is [part] of the way (0 to 1) through a [leg] that began at [from]. */
    fun along(from: Spot, leg: Leg, part: Float): Spot {
        val t = part.coerceIn(0f, 1f)
        if (leg.way != Gait.HOP) return Spot(from.x + (leg.to.x - from.x) * t, from.y + (leg.to.y - from.y) * t)
        val air = ((t - OFF) / (DOWN - OFF)).coerceIn(0f, 1f)
        val down = if (leg.to.y > from.y) air * air else 1 - (1 - air) * (1 - air) // she falls, or jumps up on it
        return Spot(from.x + (leg.to.x - from.x) * air, from.y + (leg.to.y - from.y) * down)
    }
}
