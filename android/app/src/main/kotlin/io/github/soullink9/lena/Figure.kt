package io.github.soullink9.lena

import kotlin.math.abs
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sqrt

/**
 * Where her 3D figure is on the screen: her middle, as parts of the screen's width and height, and how big the square
 * she's drawn in is, as a part of the screen's shorter side.
 */
data class Spot(val x: Float, val y: Float, val size: Float)

/**
 * What her 3D figure does and where she flies, away from Android ([FigureShow] puts it on the screen, and
 * docs/development/Figure.md tells the whole story). Plain Kotlin, checked by tests/app/figure_check.
 */
object FigureStage {
    /** What she's doing, in the words of assets/figure/figure.js. */
    enum class Doing(val word: String) { IDLE("idle"), LISTENING("listening"), THINKING("thinking"), TALKING("talking"), FLYING("flying") }

    /** The biggest square she's ever drawn in; elsewhere the same picture is shown smaller. */
    const val BIGGEST = 0.5f

    private const val RESTING = 0.24f

    /** Where she rests over the wall display: along the edges, out of the way of what's in the middle. */
    private val PERCHES = listOf(Spot(0.92f, 0.84f, RESTING), Spot(0.08f, 0.84f, RESTING), Spot(0.92f, 0.45f, RESTING), Spot(0.08f, 0.45f, RESTING))

    /** How long she stays on one perch before she flies to another. */
    const val PERCH_MS = 4 * 60_000L

    fun doing(phase: DisplayPhase.Phase): Doing = when (phase) {
        DisplayPhase.Phase.IDLE -> Doing.IDLE
        DisplayPhase.Phase.LISTENING -> Doing.LISTENING
        DisplayPhase.Phase.PROCESSING -> Doing.THINKING
        DisplayPhase.Phase.RESPONDING -> Doing.TALKING
    }

    /** Where she rests, for the [turn]th perch she's been on. */
    fun perch(turn: Int): Spot = PERCHES[Math.floorMod(turn, PERCHES.size)]

    /**
     * Where she is while someone talks to her, on a screen [width] by [height]: beside the orb and above her words, or
     * below them when [low] (a look with its words at the top).
     */
    fun beside(width: Int, height: Int, low: Boolean): Spot {
        val wide = width > height
        return Spot(if (wide) 0.82f else 0.74f, if (low) 0.7f else if (wide) 0.34f else 0.2f, if (wide) BIGGEST else 0.42f)
    }

    /** [spot] moved in from the edges, so all of her is on a screen [width] by [height]. */
    fun fitted(spot: Spot, width: Int, height: Int): Spot {
        if (width <= 0 || height <= 0) return spot
        val half = spot.size * min(width, height) / 2
        val sideways = min(half / width, 0.5f)
        val upright = min(half / height, 0.5f)
        return spot.copy(x = spot.x.coerceIn(sideways, 1 - sideways), y = spot.y.coerceIn(upright, 1 - upright))
    }

    /** How long flying from [a] to [b] takes: farther is longer, but never so long that she arrives after her answer. */
    fun flightMs(a: Spot, b: Spot): Long = (400 + 1100 * hypot(b.x - a.x, b.y - a.y)).toLong().coerceIn(400, 1_500)

    /** Which way she leans on the way: -1 to the left, 1 to the right, and in between when it's mostly up or down. */
    fun heading(a: Spot, b: Spot): Float = ((b.x - a.x) * 2).coerceIn(-1f, 1f)

    /** Whether it's a flight, rather than a shift too small to look like one. */
    fun flies(a: Spot, b: Spot): Boolean = max(abs(b.x - a.x), abs(b.y - a.y)) > 0.05f

    /** [part] of the way (0 to 1) from [a] to [b]: slow at both ends, and in a bow instead of a straight line. */
    fun along(a: Spot, b: Spot, part: Float): Spot {
        val t = part.coerceIn(0f, 1f)
        val eased = t * t * (3 - 2 * t)
        val bow = 4 * t * (1 - t) * 0.08f * min(1f, 2 * hypot(b.x - a.x, b.y - a.y))
        return Spot(a.x + (b.x - a.x) * eased, a.y + (b.y - a.y) * eased - bow, a.size + (b.size - a.size) * eased)
    }

    /** How far her mouth opens for a moment of her voice ([sound], on the 16-bit scale): 0 to 1. */
    fun mouth(sound: FloatArray): Float {
        if (sound.isEmpty()) return 0f
        var sum = 0.0
        for (s in sound) sum += s * s
        val loud = sqrt(sum / sound.size).toFloat()
        return ((loud - QUIET) / (LOUD - QUIET)).coerceIn(0f, 1f)
    }

    private const val QUIET = 250f // breath and hiss
    private const val LOUD = 5_000f // a stressed vowel
}

/**
 * Whether her figure may be drawn on this device. A model too heavy for it can take the whole app down, and a wall
 * display starts it again at once, with the same model: so each start of drawing is counted before it begins, and only
 * one that went well (or was simply put away) takes the count back. After [LIMIT] in a row that didn't, she stays away
 * until there's another model.
 */
class FigureTries(private val read: () -> Int, private val write: (Int) -> Unit) {
    companion object {
        const val LIMIT = 3
    }

    val allowed: Boolean get() = read() < LIMIT

    /** She's about to be loaded; written down before anything can go wrong. */
    fun begins() = write(read() + 1)

    /** She's been on screen for a while, or was put away in good order. */
    fun fine() = write(0)

    /** This model can't be shown here, and trying again won't help. */
    fun hopeless() = write(LIMIT)
}
