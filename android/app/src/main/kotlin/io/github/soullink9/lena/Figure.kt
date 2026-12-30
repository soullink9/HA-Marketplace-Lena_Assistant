package io.github.soullink9.lena

import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sqrt

/** Where the middle of her 3D figure's picture is, as parts of the screen's width and height. */
data class Spot(val x: Float, val y: Float)

/** A card on the dashboard: its edges, as parts of the screen, and what's written on it. */
data class Card(val left: Float, val top: Float, val right: Float, val bottom: Float, val words: List<String>)

/**
 * The time on the clock: the edges of its digits ([box]), and how far down the screen the top of them is, from its left
 * to its right end in even steps ([tops]; [NOTHING] between two digits).
 */
data class Digits(val box: Card, val tops: List<Float>) {
    companion object {
        /** Lower than anything on the screen. */
        const val NOTHING = Float.MAX_VALUE
    }
}

/**
 * How much of her (square) picture she takes, as the page found in the model: down to her [feet], how [wide] she is, and
 * down to the edge she sits on ([seat]), or null for a model that can't sit. [reach]: how far to the side of her middle the
 * end of the clock is when she sits on it, turned aside. Asleep she lies on something [bed] down the picture, with her
 * [middle] there from the left.
 */
data class Build(
    val feet: Float = 0.87f, val wide: Float = 0.6f, val seat: Float? = null,
    val reach: Float = 0.1f, val bed: Float = 0.6f, val middle: Float = 0.5f,
)

/**
 * Somewhere she can be: where she [stand]s, and when it's the top of a [card] or the clock, where she [sit]s on it or
 * lies. [onClock]: which [End] of the time that is.
 */
data class Place(val stand: Spot, val sit: Spot? = null, val card: Card? = null, val onClock: End? = null)

/** Where she is on the time of the clock: sitting on its left or right end, or lying across it, asleep. */
enum class End(val aside: Int) { LEFT(-1), RIGHT(1), ASLEEP(0) }

/** What a screen saver shows: the clock, or an album's photos. */
enum class Saver { CLOCK, PHOTOS }

/** How her mouth is formed at a moment, each from 0 to 1: stretched ("ee"), [round] ("oo"), or lips together ("mm"). */
data class MouthShape(val wide: Float = 0f, val round: Float = 0f, val press: Float = 0f)

/**
 * The screen she's on, in pixels, how many of them make an [inch], and how she's built. [grounded]: she has no wings today,
 * so she needs something under her feet.
 */
data class Stage(val width: Int, val height: Int, val inch: Float, val build: Build = Build(), val grounded: Boolean = false) {
    /** Her picture's side, in pixels. */
    val side: Float = min(FigureStage.TALL * inch / max(2 * (build.feet - 0.5f), 0.1f), FigureStage.MOST * min(width, height))

    /** Lying down: there's room for her words beside her, instead of above or below. */
    val lying: Boolean get() = width > height

    /** From her middle to her side, and from her middle to her feet (or to the top of her head). */
    val halfWide: Float get() = min(build.wide * side / 2 / max(width, 1), 0.5f)
    val halfTall: Float get() = min((build.feet - 0.5f) * side / max(height, 1), 0.5f)

    /** From her middle down to the edge she sits on. */
    val seat: Float? get() = build.seat?.let { (it - 0.5f) * side / max(height, 1) }

    /** [spot] moved in from the edges, so all of her is on the screen. */
    fun fitted(spot: Spot): Spot =
        Spot(spot.x.coerceIn(halfWide, 1 - halfWide), spot.y.coerceIn(halfTall, 1 - halfTall))

    /** Right below [spot], on the bottom edge of the screen. */
    fun below(spot: Spot): Spot = Spot(spot.x, 1 - halfTall)
}

/**
 * What her 3D figure does and where she flies, away from Android ([FigureShow] puts it on the screen, and
 * docs/development/Figure.md tells the whole story). What she does with her hands and face is in [FigureActs]. Plain
 * Kotlin, checked by tests/app/figure_check.
 */
object FigureStage {
    /** What she's doing, in the words of assets/figure/figure.js. */
    enum class Doing(val word: String) { IDLE("idle"), LISTENING("listening"), THINKING("thinking"), TALKING("talking"), FLYING("flying") }

    /**
     * How tall she is, in inches: the same on every device, a TV included. At 2.75 she was far too big on a real tablet,
     * and as a part of the screen, right on a tablet, she was 5 inches tall on a TV.
     */
    const val TALL = 1.1f

    /** The most her picture takes of the screen's shorter side, however small the screen is. */
    const val MOST = 0.6f

    /** Where she stands or hovers on the wall display: at the sides, out of the way of what's in the middle. */
    private val PERCHES = listOf(Spot(1f, 1f), Spot(0f, 1f), Spot(1f, 0.38f), Spot(0f, 0.38f))

    /** And where she stands without her wings. */
    private val GROUND = listOf(Spot(1f, 1f), Spot(0f, 1f), Spot(0.82f, 1f), Spot(0.18f, 1f))

    /** How far from the edge she may reach on a screen lying down, so her words always have room beside her. */
    private const val SIDEWAYS = 0.45f

    /** How far she keeps from what's written on a screen saver, as a part of the screen. */
    private const val MARGIN = 0.015f
    /** From the side of a ringing stopwatch to her middle, as a part of her picture: an arm's length. */
    private const val BESIDE = 0.18f
    /** On the clock: what's under her when she sits, from her knees back, and when she lies, as parts of her picture. */
    private const val LAP = 0.2f
    private const val LYING = 0.55f
    /** Digits are round: she rests on what's no farther than this below their top, as a part of her picture, */
    private const val ROUND = 0.05f
    /** and that has to be this much of what's under her, or she'd seem to hang in the air. */
    private const val ENOUGH = 0.65f
    /** Lying down, less of it will do: she can lie from one digit to the next. */
    private const val ENOUGH_LYING = 0.4f
    /** How far in from the end of the time she looks for that, as a part of its height: about one digit. */
    private const val DIGIT = 0.6f
    private const val EDGE = 16 // how many steps there are along the bottom of the screen

    /** How long she stays in one place before she flies to another. */
    const val PERCH_MS = 4 * 60_000L

    fun doing(phase: DisplayPhase.Phase): Doing = when (phase) {
        DisplayPhase.Phase.IDLE -> Doing.IDLE
        DisplayPhase.Phase.LISTENING -> Doing.LISTENING
        DisplayPhase.Phase.PROCESSING -> Doing.THINKING
        DisplayPhase.Phase.RESPONDING -> Doing.TALKING
    }

    /** Whether there's nothing under her feet at [spot], where she'd [stand][Place.stand] by herself: then she hovers. */
    fun aloft(stage: Stage, place: Place?, spot: Spot): Boolean =
        !stage.grounded && spot.y < stage.below(spot).y - 0.02f && !(place != null && place.sit != null && place.stand == spot)

    /** The perches on this [stage]. */
    fun perches(stage: Stage): List<Place> = (if (stage.grounded) GROUND else PERCHES).map { Place(stage.fitted(it)) }.distinct()

    /**
     * The cards she can sit on: they're at least as wide as she is, all of her fits above their top edge, and she leaves
     * the middle of the screen free. With room to choose she takes the right end: a card's name starts at its left.
     */
    fun seats(stage: Stage, cards: List<Card>): List<Place> {
        val seat = stage.seat ?: return emptyList()
        val half = stage.halfWide
        return cards.mapNotNull { card ->
            val end = if (card.right - card.left > 4 * half) card.right - half else (card.left + card.right) / 2
            val x = end.coerceIn(half, max(half, 1 - half))
            if (x in card.left..card.right) Place(Spot(x, card.top - stage.halfTall), Spot(x, card.top - seat), card) else null
        }.filter { (it.card!!.right - it.card.left) >= 2 * half && it.stand.y >= stage.halfTall && aside(stage, it.stand) }
    }

    /**
     * Her place on a screen saver, off what's written there ([texts]): with photos she sits on the bottom edge of the
     * screen and watches along, as far to the side as there's room. Where there's none, and next to the clock, it's one
     * of her perches. The [turn]th place, somewhere else than [now].
     */
    fun beside(stage: Stage, saver: Saver, texts: List<Card>, turn: Int, now: Spot?): Place {
        val near = texts.map { Card(it.left - MARGIN, it.top - MARGIN, it.right + MARGIN, it.bottom + MARGIN, it.words) }
        fun over(place: Place) = covers(stage, place.sit ?: place.stand, near)
        val edge = if (saver == Saver.PHOTOS) edge(stage) else emptyList()
        val free = edge.filter { over(it) == 0f }.ifEmpty { perches(stage).filter { over(it) == 0f } }
        if (free.isEmpty()) return (edge + perches(stage)).minBy(::over)
        val elsewhere = free.filter { now == null || flies(now, it.sit ?: it.stand) }.ifEmpty { free }
        val best = elsewhere.sortedByDescending { abs(it.stand.x - 0.5f) }.take(3)
        return best[Math.floorMod(turn, best.size)]
    }

    /**
     * On top of the time on the screen saver: by day she sits on one of its ends, by turns, with her legs hanging beside
     * it, and at [night] she lies on it asleep. On a TV its digits are bigger than she is, and the end of an 8 is round
     * and far below its top: there she sits as far in as it takes to have something under her. [was]: the end she's on,
     * which she keeps while the clock moves or changes. Null when there's no room above it, or she can't sit.
     */
    fun onClock(stage: Stage, clock: Digits, night: Boolean, turn: Int, was: End? = null): Place? {
        val box = clock.box
        val across = stage.side / max(stage.width, 1)
        val down = stage.side / max(stage.height, 1)
        if (night) {
            val half = LYING * across / 2
            val center = (box.left + box.right) / 2
            val far = max(0f, (box.right - box.left) / 2 - half)
            // Not on the dots between the hours and the minutes, where she'd fit on a TV.
            val high = clock.copy(tops = clock.tops.map { if (it > box.top + 0.25f * (box.bottom - box.top)) Digits.NOTHING else it })
            val (x, top) = rest(high, steps(far).flatMap { listOf(center - it, center + it) }, -half, half, ROUND * down, ENOUGH_LYING)
            val lies = Spot(x - (stage.build.middle - 0.5f) * across, top - (stage.build.bed - 0.5f) * down)
            return Place(Spot(lies.x, box.top - stage.halfTall), lies, onClock = End.ASLEEP).takeIf { box.top >= stage.halfTall }
        }
        val seat = stage.seat ?: return null
        val end = was?.takeIf { it != End.ASLEEP } ?: if (Math.floorMod(turn, 2) == 0) End.RIGHT else End.LEFT
        val far = min(DIGIT * (box.bottom - box.top) * stage.height / max(stage.width, 1), (box.right - box.left) / 2)
        val lap = LAP * across
        val (knees, top) = if (end == End.RIGHT) rest(clock, steps(far).map { box.right - it }, -lap, 0f, ROUND * down, ENOUGH)
        else rest(clock, steps(far).map { box.left + it }, 0f, lap, ROUND * down, ENOUGH)
        val sit = Spot(knees - end.aside * stage.build.reach * across, top - seat)
        return Place(Spot(sit.x, box.top - stage.halfTall), sit, onClock = end).takeIf { sit.y >= stage.halfTall }
    }

    /** From none of the way to [far], step by step. */
    private fun steps(far: Float) = (0..STEPS).map { far * it / STEPS }
    private const val STEPS = 40

    /**
     * Where she rests on the digits and how high they are there: the first of the [spots] with [enough] under her, [from]
     * and [to] so far from there, or the one with the most, such as right on top of a 1.
     */
    private fun rest(clock: Digits, spots: List<Float>, from: Float, to: Float, round: Float, enough: Float): Pair<Float, Float> {
        val (box, tops) = clock
        val wide = max(box.right - box.left, 0.0001f)
        val held = spots.map { spot ->
            val under = tops.indices.filter { box.left + wide * (it + 0.5f) / tops.size in spot + from..spot + to }
            val top = under.minOfOrNull { tops[it] } ?: Digits.NOTHING
            val all = (to - from) / wide * tops.size
            Triple(spot, top, if (top == Digits.NOTHING) 0f else under.count { tops[it] <= top + round } / max(all, 1f))
        }
        val most = held.maxOfOrNull { it.third } ?: 0f
        if (most <= 0f) return spots.first() to box.top
        val good = held.firstOrNull { it.third >= enough } ?: held.filter { it.third >= most - 0.02f }.let { it[it.size / 2] }
        return good.first to good.second
    }

    /**
     * The tops of something drawn, for [Digits]: the highest of its [outline] in each of [count] even steps from [left] to
     * [right]. The outline comes as Android gives it (Path.approximate): how far along it, across and down, for each of its
     * points; two points equally far along are two shapes.
     */
    fun tops(outline: FloatArray, left: Float, right: Float, count: Int): List<Float> {
        val tops = MutableList(count) { Digits.NOTHING }
        val step = (right - left) / count
        for (i in 3 until outline.size - 2 step 3) {
            if (outline[i] == outline[i - 3]) continue
            val (a, b) = listOf(outline[i - 2] to outline[i - 1], outline[i + 1] to outline[i + 2]).sortedBy { it.first }
            for (column in tops.indices) {
                val (start, end) = left + column * step to left + (column + 1) * step
                if (b.first < start || a.first > end) continue
                // The straight piece between two points is highest at one of the two ends of it that are in this step.
                for (x in listOf(max(a.first, start), min(b.first, end))) {
                    val part = if (b.first > a.first) (x - a.first) / (b.first - a.first) else 0f
                    val y = if (b.first > a.first) a.second + (b.second - a.second) * part else min(a.second, b.second)
                    if (tops[column] == Digits.NOTHING || y < tops[column]) tops[column] = y
                }
            }
        }
        return tops
    }

    /**
     * Beside what rings on its screen (the stopwatch, [alarm]), on its right with her feet level with its bottom, or
     * farther off or higher where she'd be in front of the [texts] or a button. Null when she fits nowhere.
     */
    fun atAlarm(stage: Stage, alarm: Card, texts: List<Card>): Spot? {
        val y = max(alarm.bottom - stage.halfTall, stage.halfTall)
        val near = texts.map { Card(it.left - MARGIN, it.top, it.right + MARGIN, it.bottom, it.words) }
        val step = 0.05f * stage.side / max(stage.width, 1)
        return generateSequence(alarm.right + BESIDE * stage.side / max(stage.width, 1)) { it + step }
            .takeWhile { it <= 1 - stage.halfWide }.map { Spot(it, y) }.firstOrNull { covers(stage, it, near) == 0f }
    }

    /** Whether she can reach the [alarm] from [spot]. */
    fun reaches(stage: Stage, alarm: Card, spot: Spot): Boolean =
        spot.x - alarm.right < (BESIDE + 0.06f) * stage.side / max(stage.width, 1) && spot.y - stage.halfTall < alarm.top

    /** [place], or a better one when she'd be in front of the [texts] there: they change, and come after she does. */
    fun off(stage: Stage, saver: Saver, texts: List<Card>, turn: Int, place: Place): Place {
        fun over(it: Place) = covers(stage, it.sit ?: it.stand, texts)
        if (over(place) == 0f) return place
        return beside(stage, saver, texts, turn, null).takeIf { over(it) < over(place) } ?: place
    }

    /**
     * How far the middle of the screen is to the right of her eyes and above them when she's at [spot], as parts of the
     * screen's shorter side.
     */
    fun middle(stage: Stage, spot: Spot): Pair<Float, Float> {
        val short = max(min(stage.width, stage.height), 1)
        val eyes = spot.y - 0.75f * stage.halfTall // three quarters of the way up from her middle
        return (0.5f - spot.x) * stage.width / short to (eyes - 0.5f) * stage.height / short
    }

    /** Places along the bottom of the screen, where she sits on its edge. */
    private fun edge(stage: Stage): List<Place> = (0..EDGE).map { i ->
        val x = stage.halfWide + (1 - 2 * stage.halfWide) * i / EDGE
        Place(Spot(x, 1 - stage.halfTall), stage.seat?.let { Spot(x, 1 - it) })
    }

    private fun aside(stage: Stage, spot: Spot) =
        !stage.lying || min(spot.x, 1 - spot.x) + stage.halfWide <= max(SIDEWAYS, 2 * stage.halfWide + 0.001f)

    /** How much of the [cards] she'd be in front of at [spot]. */
    internal fun covers(stage: Stage, spot: Spot, cards: List<Card>): Float = cards.sumOf { card ->
        val across = min(spot.x + stage.halfWide, card.right) - max(spot.x - stage.halfWide, card.left)
        val down = min(spot.y + stage.halfTall, card.bottom) - max(spot.y - stage.halfTall, card.top)
        (max(0f, across) * max(0f, down)).toDouble()
    }.toFloat()

    /**
     * The [turn]th place she goes to, somewhere else than [now]: a card to sit on and a perch by turns, choosing among
     * the ones where she's least in front of things.
     */
    fun next(stage: Stage, cards: List<Card>, turn: Int, now: Spot?): Place {
        val seats = seats(stage, cards)
        val from = if (turn % 2 != 0 && seats.isNotEmpty()) seats else perches(stage)
        val elsewhere = from.filter { now == null || flies(now, it.sit ?: it.stand) }.ifEmpty { from }
        val best = elsewhere.sortedBy { covers(stage, it.sit ?: it.stand, cards) }.take(3)
        return best[Math.floorMod(turn / 2, best.size)]
    }

    /**
     * Her [place] with the [cards] where they are now, or null when the card she sits on is gone or somewhere else.
     * Something written on it is the same then: the rest can change with the house, and after scrolling there's another
     * card in its place. She goes along with a small shift, as when a bar comes or goes at the top of the screen.
     */
    fun follow(stage: Stage, place: Place, cards: List<Card>): Place? {
        val card = place.card ?: return place
        val now = cards.filter { (card.words.isEmpty() || it.words.any(card.words::contains)) && abs(it.left - card.left) < 0.01f }
            .minByOrNull { abs(it.top - card.top) } ?: return null
        val shift = abs(now.top - card.top)
        return when {
            shift < 0.01f -> place
            shift < 0.06f -> seats(stage, listOf(now)).minByOrNull { abs(it.stand.x - place.stand.x) }
            else -> null
        }
    }

    /**
     * Where she is while someone talks to her: where she was. Only on a screen standing up, where there's no room beside
     * her, does she go up or (when [low]: a look with its words at the top) down, off her words.
     */
    fun talking(stage: Stage, at: Spot, low: Boolean): Spot =
        stage.fitted(if (stage.lying) at else at.copy(y = if (low) 1f else 0f))

    /** How much room her words leave for her, from the left and from the right, as parts of the screen's width. */
    fun room(stage: Stage, at: Spot): Pair<Float, Float> = when {
        !stage.lying -> 0f to 0f
        at.x < 0.5f -> min(at.x + stage.halfWide, 0.5f) to 0f
        else -> 0f to min(1 - at.x + stage.halfWide, 0.5f)
    }

    /** Just off the side of the screen that's nearest to [spot], level with it: where she flies out, and comes in. */
    fun outside(stage: Stage, spot: Spot): Spot = Spot(if (spot.x < 0.5f) -stage.halfWide else 1 + stage.halfWide, spot.y)

    /** Whether [x], [y] on the screen is behind her when she's at [spot]. */
    fun behind(stage: Stage, spot: Spot, x: Float, y: Float): Boolean =
        abs(x - spot.x) < stage.halfWide && abs(y - spot.y) < stage.halfTall

    /** Whether a touch at [x], [y] is meant for her at [spot], hiding: small fingers in a hurry may miss her by a bit. */
    fun caught(stage: Stage, spot: Spot, x: Float, y: Float): Boolean =
        abs(x - spot.x) < NEAR * stage.halfWide && abs(y - spot.y) < NEAR * stage.halfTall
    private const val NEAR = 1.4f

    /** How long flying from [a] to [b] takes: farther is longer, but never so long that she arrives after her answer. */
    fun flightMs(a: Spot, b: Spot): Long = (400 + 1100 * hypot(b.x - a.x, b.y - a.y)).toLong().coerceIn(400, 1_500)

    /** Which way she leans on the way: -1 to the left, 1 to the right, and in between when it's mostly up or down. */
    fun heading(a: Spot, b: Spot): Float = ((b.x - a.x) * 2).coerceIn(-1f, 1f)

    /** Whether it's a flight, rather than sitting down or a shift too small to look like one. */
    fun flies(a: Spot, b: Spot): Boolean = abs(b.x - a.x) > 0.05f || abs(b.y - a.y) > 0.12f

    /** [part] of the way (0 to 1) from [a] to [b]: slow at both ends, and in a bow instead of a straight line. */
    fun along(a: Spot, b: Spot, part: Float): Spot {
        val t = part.coerceIn(0f, 1f)
        val eased = t * t * (3 - 2 * t)
        val bow = 4 * t * (1 - t) * 0.08f * min(1f, 2 * abs(b.x - a.x))
        return Spot(a.x + (b.x - a.x) * eased, a.y + (b.y - a.y) * eased - bow)
    }

    /** How far her mouth opens for a moment of her voice ([sound], on the 16-bit scale): 0 to 1. */
    fun mouth(sound: FloatArray): Float {
        if (sound.isEmpty()) return 0f
        var sum = 0.0
        for (s in sound) sum += s * s
        val loud = sqrt(sum / sound.size).toFloat()
        return ((loud - QUIET) / (LOUD - QUIET)).coerceIn(0f, 1f)
    }

    /**
     * How her mouth is formed for that moment (at 16 kHz). An "ee" or "s" is bright and an "oo" or "oh" dark, so how the
     * sound is spread over low and high tones tells them apart well enough for a face this size; a hum is dark and quiet.
     */
    fun shape(sound: FloatArray): MouthShape {
        val open = mouth(sound)
        if (open <= 0f) return MouthShape()
        val low = LOW.sumOf { strength(sound, it) }
        val middle = MIDDLE.sumOf { strength(sound, it) }
        val high = HIGH.sumOf { strength(sound, it) }
        val all = low + middle + high
        if (all <= 0.0) return MouthShape()
        val bright = (high / all).toFloat()
        val dark = 1 - ((middle + high) / all).toFloat()
        return MouthShape(
            wide = ((bright - 0.06f) / 0.3f).coerceIn(0f, 1f) * 0.8f,
            round = if (open < 0.1f) 0f else ((dark - 0.75f) / 0.2f).coerceIn(0f, 1f) * 0.8f,
            press = if (open < 0.1f && dark > 0.9f) 0.6f else 0f,
        )
    }

    /** How much of the tone [hertz] is in [sound] (Goertzel's method). */
    private fun strength(sound: FloatArray, hertz: Int): Double {
        val turn = 2 * cos(2 * PI * hertz / 16_000)
        var one = 0.0
        var two = 0.0
        for (s in sound) {
            val next = s + turn * one - two
            two = one
            one = next
        }
        return one * one + two * two - turn * one * two
    }

    private const val QUIET = 250f // breath and hiss
    private const val LOUD = 5_000f // a stressed vowel
    private val LOW = listOf(200, 260, 320, 400, 480, 560)
    private val MIDDLE = listOf(700, 850, 1_000, 1_200, 1_400)
    private val HIGH = listOf(1_800, 2_100, 2_400, 2_800, 3_300, 4_200)
}

/** How big the screen is, corner to corner in inches: Android says it, but not every device knows ([FigureStage.TALL]). */
object ScreenInches {
    /** What a TV counts as when nobody has said how big it is, about the middle of what people have. */
    const val TV = 55f

    /** The sizes to choose from. */
    val ON_TV = listOf(24, 27, 32, 40, 43, 48, 50, 55, 58, 60, 65, 70, 75, 77, 83, 85, 98, 100)
    val ON_OTHERS = listOf(5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 18, 21, 24, 27, 32)

    /** Densities that are Android's own steps: a device that gives one of them for its pixels per inch made it up. */
    private val STEPS = setOf(120f, 160f, 213f, 240f, 320f, 480f, 640f)

    /**
     * What the device says, from its screen's own [width] and [height] in pixels and its pixels per inch in both
     * directions. Null when it can't be right: a TV box learns the TV's size over the cable, or fills something in.
     */
    fun said(tv: Boolean, width: Int, height: Int, across: Float, down: Float): Float? {
        if (across <= 0f || down <= 0f || (tv && across == down && across in STEPS)) return null
        return hypot(width / across, height / down).takeIf { it in if (tv) 19f..120f else 3f..45f }
    }

    /** The screen's size: what someone [chose], else what the device [said][said], else a guess. [steps]: its density. */
    fun of(chosen: Float?, said: Float?, tv: Boolean, width: Int, height: Int, steps: Int): Float =
        chosen ?: said ?: if (tv) TV else hypot(width.toFloat(), height.toFloat()) / max(steps, 1)
}

/**
 * Whether she's on this device now. There's one of her, so Home Assistant says which display has her (the integration's
 * whereabouts.py), and only for a few seconds at a time: a display that can't reach it any more stops showing her by
 * itself, before she can be anywhere else. Counted from when the display asked, which is before Home Assistant starts
 * counting, on a clock in milliseconds that doesn't jump.
 */
class FigureStay {
    companion object {
        /** She takes a moment to fade away, so she starts this long before the time is over. */
        const val SOONER_MS = 700L
    }

    private var until = Long.MIN_VALUE

    /** Whether this device has her; it stays so until [over] or [left], so she's told to go rather than forgotten. */
    var has = false
        private set

    /** She may be here for [ms], said Home Assistant to what was asked at [asked]. */
    fun granted(asked: Long, ms: Long) {
        has = true
        until = asked + ms - SOONER_MS
    }

    /** How long she still has at [now]. */
    fun left(now: Long): Long = if (has) (until - now).coerceAtLeast(0) else 0

    /** Whether her time was over at [now] without Home Assistant giving her more; she's gone then. */
    fun over(now: Long): Boolean = (has && now >= until).also { if (it) gone() }

    /** She isn't here any more. */
    fun gone() {
        has = false
        until = Long.MIN_VALUE
    }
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
