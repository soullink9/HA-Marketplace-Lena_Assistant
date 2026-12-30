package io.github.soullink9.lena

import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min

/**
 * What's in front of her where she hides on the screen itself: everything below its [tops], which go from its [left] to its
 * [right] end in even steps. All of it as parts of the screen.
 */
data class Cover(val left: Float, val right: Float, val tops: List<Float>)

/** Where a [Nook] is: at an edge of the screen, or behind something on it. */
enum class Hole(val words: String) {
    LEFT("Hides at the left"), RIGHT("Hides at the right"), TOP("Hides at the top"), BOTTOM("Hides at the bottom"),
    CARD("Hides behind a card"), CLOCK("Hides behind the clock"),
}

/**
 * Somewhere she can hide, in a game of hide and seek. Mostly she keeps [low], with only a bit of her to be seen, now and
 * then she peeks out ([up]), and [out] is where nothing of her shows. Found, she jumps [open]ly onto the screen. [cover]:
 * what's in front of her, when that isn't the end of the screen, and the [card] it belongs to.
 */
data class Nook(
    val hole: Hole, val low: Spot, val up: Spot, val out: Spot, val open: Spot, val pose: Pose = Pose(),
    val cover: Cover? = null, val card: Card? = null,
)

/**
 * Hide and seek on the screen: how she looks for a spot while they count, where she can hide, and what she does there.
 * [FigureTravel] says what a beat is. Plain Kotlin, checked by tests/app/figure_check.
 */
object FigureNooks {
    /** How far her middle is outside, in her picture's sides, when she keeps low and when she peeks: standing, and leaning in. */
    private const val LOW = 0.23f
    private const val UP = 0.08f
    private const val LEANS_LOW = 0.24f
    private const val LEANS_UP = 0.1f
    /** How far she leans into the screen from its side. */
    private const val LEAN = 0.7f
    /** Half her head, which is what has to be over the edge of something. */
    private const val HEAD = 0.1f

    /** What's between two digits is no wider than twice this, as a part of their height. */
    private const val GAP = 0.45f
    /** Half of what's to be seen of her standing behind something, and how much what's in front of it may go up and down. */
    private const val SHOULDERS = 0.2f
    private const val LEVEL = 0.06f
    private const val PLACES = 120

    /** How long she waits between two peeks, and how long she stays in one nook. Seekers need a chance, and a surprise. */
    val PEEK_MS = 2_500L..7_000L
    val STAY_MS = 40_000L..70_000L

    /**
     * Every nook of the screen: along its edges, behind the [cards] and behind the time on the [clock]. None where she'd
     * peek out in front of the [texts] of a screen saver.
     */
    fun all(stage: Stage, cards: List<Card>, clock: Digits?, texts: List<Card>): List<Nook> {
        val across = FigureTravel.unit(stage) / max(stage.width, 1)
        val down = FigureTravel.unit(stage) / max(stage.height, 1)
        val heights = listOf(0.3f, 0.55f, 0.8f).map { it.coerceIn(stage.halfTall, 1 - stage.halfTall) }.distinct()
        val sides = heights.flatMap { y ->
            listOf(Hole.LEFT, Hole.RIGHT).map { hole ->
                val way = if (hole == Hole.LEFT) 1f else -1f
                fun at(outside: Float) = Spot(if (way > 0) -outside * across else 1 + outside * across, y)
                Nook(hole, at(LEANS_LOW), at(LEANS_UP), at(FigureTravel.OUT), stage.fitted(at(0f)), Pose(roll = -way * LEAN))
            }
        }
        val ends = listOf(0.2f, 0.4f, 0.6f, 0.8f).map { it.coerceIn(stage.halfWide, 1 - stage.halfWide) }.distinct().flatMap { x ->
            fun above(outside: Float) = Spot(x, -outside * down)
            fun below(outside: Float) = Spot(x, 1 + outside * down)
            listOf(
                Nook(Hole.TOP, above(LOW), above(UP), above(FigureTravel.OUT), stage.fitted(above(0f)), Pose(roll = PI.toFloat())),
                Nook(Hole.BOTTOM, below(LOW), below(UP), below(FigureTravel.OUT), stage.fitted(below(0f))),
            )
        }
        val behindCards = cards.mapNotNull { card ->
            behind(stage, Hole.CARD, Cover(card.left, card.right, listOf(card.top)), (card.left + card.right) / 2)?.copy(card = card)
        }
        val behindTime = clock?.let { time ->
            val cover = Cover(time.box.left, time.box.right, filled(stage, time))
            val nooks = (0..PLACES).mapNotNull { behind(stage, Hole.CLOCK, cover, time.box.left + (time.box.right - time.box.left) * it / PLACES) }
            nooks.filter { nook -> // on a TV a digit is bigger than she is: only where its top is about level
                val wide = SHOULDERS * across
                nook.up.y - UP * down < time.box.top + LEVEL * down && lowest(cover, nook.up.x - wide, nook.up.x + wide) < nook.up.y - (UP - LEVEL) * down
            }.distinctBy { it.up }
        }.orEmpty()
        return (sides + ends).filter { FigureStage.covers(stage, it.up, texts) == 0f } + behindCards + behindTime
    }

    /** Behind something on the screen, at [x]; null when it's narrower than she is, or too high up for her to come out. */
    private fun behind(stage: Stage, hole: Hole, cover: Cover, x: Float): Nook? {
        val at = x.coerceIn(cover.left + stage.halfWide, max(cover.left + stage.halfWide, cover.right - stage.halfWide))
        if (cover.right - cover.left < 2 * stage.halfWide || at !in stage.halfWide..1 - stage.halfWide) return null
        val unit = FigureTravel.unit(stage)
        val top = topAt(cover, at - HEAD * unit / max(stage.width, 1), at + HEAD * unit / max(stage.width, 1))
        if (top < stage.halfTall * 2 || top > 1) return null
        fun below(outside: Float) = Spot(at, top + outside * unit / max(stage.height, 1))
        return Nook(hole, below(LOW), below(UP), below(FigureTravel.OUT), Spot(at, top - stage.halfTall), cover = cover)
    }

    /** The highest and the lowest point of a [cover]'s tops between two places. */
    private fun topAt(cover: Cover, from: Float, to: Float): Float = between(cover, from, to).min()
    private fun lowest(cover: Cover, from: Float, to: Float): Float = between(cover, from, to).max()

    private fun between(cover: Cover, from: Float, to: Float): List<Float> {
        val step = (cover.right - cover.left) / cover.tops.size
        return cover.tops.filterIndexed { i, _ -> cover.left + (i + 1) * step > from && cover.left + i * step < to }
    }

    /**
     * The tops of the time's digits, with gaps that are narrower than she is filled about as high as the digits are: she'd be
     * seen in there from head to toe. What sticks out keeps its shape. On a TV a digit is bigger than she is, so one is enough
     * to hide behind, and the gaps stay as they are.
     */
    private fun filled(stage: Stage, time: Digits): List<Float> {
        val (box, tops) = time
        if ((box.bottom - box.top) * stage.height > FigureTravel.unit(stage)) return tops
        val gap = min(GAP * (box.bottom - box.top) * stage.height, FigureTravel.unit(stage) / 2) / max(stage.width, 1) / max(box.right - box.left, 0.0001f) * tops.size
        fun around(i: Int) = max(0, i - gap.toInt())..min(tops.lastIndex, i + gap.toInt())
        val highest = tops.indices.map { i -> around(i).minOf { tops[it] } }
        return tops.indices.map { i -> around(i).maxOf { highest[it] }.coerceAtMost(box.bottom) }
    }

    /**
     * One of [among], another one than [last]: first which kind, so many cards don't leave nothing for the clock, and then
     * where. [pick] chooses among things by their number.
     */
    fun pick(among: List<Nook>, last: Nook?, pick: (Int) -> Int): Nook? {
        val others = among.filter { last == null || it.hole != last.hole || it.card != last.card }.ifEmpty { among }
        if (others.isEmpty()) return null
        val holes = others.map { it.hole }.distinct()
        val hole = holes[pick(holes.size)]
        return others.filter { it.hole == hole }.let { it[pick(it.size)] }
    }

    /** She slips in without a sound, from out of sight. */
    fun slipsIn(nook: Nook): List<Beat> = listOf(Beat(nook.out, 0, nook.pose), Beat(nook.low, 900, nook.pose))

    /** She peeks out, looks one way and the other, and is low again. */
    fun peeks(nook: Nook, turn: Int): List<Beat> {
        val way = if (turn % 2 == 0) 1f else -1f
        val (first, second) = if (turn % 3 == 2) "Playful" to "Playful" else "Curious" to "Uneasy"
        return listOf(
            Beat(nook.up, 450, nook.pose, Pace.POP, look = first),
            Beat(nook.up, 550, nook.pose.copy(side = 0.8f * way)),
            Beat(nook.up, 650, nook.pose.copy(side = -0.7f * way), look = second),
            Beat(nook.low, 260, nook.pose, Pace.RUSH),
        )
    }

    /** Off to another nook, or somebody touched the screen close by: she's out of sight at once. */
    fun ducks(nook: Nook): List<Beat> = listOf(Beat(nook.out, 260, nook.pose, Pace.RUSH, look = "Surprised"))

    /** Found, or the game is over: out she jumps. */
    fun comesOut(nook: Nook): List<Beat> = listOf(Beat(nook.open, 450, pace = Pace.POP, motions = listOf("Cheer"), look = "Delighted"))

    /**
     * Looking for a spot while they count: in she comes in a hurry, looks around, tries an edge of the screen, and doesn't
     * like it. It's the same whether she'll hide here or not. She's called away in the middle of the last beat.
     * [turn] picks one of the ways.
     */
    fun looksAround(stage: Stage, turn: Int): List<Beat> {
        val across = FigureTravel.unit(stage) / max(stage.width, 1)
        val down = FigureTravel.unit(stage) / max(stage.height, 1)
        val way = if (turn % 2 == 0) 1f else -1f
        fun x(inside: Float) = if (way > 0) inside * across else 1 - inside * across
        val ground = 1 - stage.halfTall
        val here = stage.fitted(Spot(0.5f - way * 0.12f, if (stage.grounded) ground else 0.45f))
        val there = stage.fitted(Spot(0.5f + way * 0.22f, if (stage.grounded) ground else 0.7f))
        val low = Spot(there.x, 1 + LOW * down)
        return listOf(
            Beat(Spot(x(-FigureTravel.OUT), here.y), 0),
            Beat(here, 650, pace = Pace.BRAKE, look = "Curious", heading = way),
            Beat(here, 300, Pose(side = 0.9f * way)),
            Beat(here, 350, Pose(side = -0.9f * way)),
            Beat(there, 450, look = "Determined", heading = way),
            Beat(low, 300, pace = Pace.RUSH), // does she fit down there?
            Beat(low, 350, Pose(side = -0.8f * way)),
            Beat(there, 350, pace = Pace.POP),
            Beat(there, 250, motions = listOf("ShakeHead", "Shrug"), look = "Uneasy"),
        )
    }

    /** The same [nook] after what she's behind has moved a little: the clock drifts. Null when it's somewhere else by now. */
    fun follow(stage: Stage, nook: Nook, cards: List<Card>, clock: Digits?): Nook? {
        if (nook.cover == null) return nook
        val now = all(stage, cards, clock, emptyList()).filter { it.hole == nook.hole && (nook.card == null || it.card?.words == nook.card.words) }
        return now.minByOrNull { abs(it.up.x - nook.up.x) + abs(it.up.y - nook.up.y) }?.takeIf { abs(it.up.x - nook.up.x) < 0.06f && abs(it.up.y - nook.up.y) < 0.06f }
    }
}
