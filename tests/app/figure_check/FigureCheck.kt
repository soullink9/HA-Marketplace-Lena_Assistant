// Checks her 3D figure away from Android: where she is and flies, what she does and when, her mouth, and when a device
// gives up on a model. Run by run.sh next to this file.
import io.github.soullink9.lena.Act
import io.github.soullink9.lena.Beat
import io.github.soullink9.lena.Build
import io.github.soullink9.lena.Card
import io.github.soullink9.lena.Digits
import io.github.soullink9.lena.Dots
import io.github.soullink9.lena.DisplayPhase
import io.github.soullink9.lena.End
import io.github.soullink9.lena.FigureActs
import io.github.soullink9.lena.FigureNooks
import io.github.soullink9.lena.FigureStage
import io.github.soullink9.lena.FigureStage.Doing
import io.github.soullink9.lena.FigureStay
import io.github.soullink9.lena.FigureTravel
import io.github.soullink9.lena.FigureWays
import io.github.soullink9.lena.Gait
import io.github.soullink9.lena.FigureTries
import io.github.soullink9.lena.Hole
import io.github.soullink9.lena.Nook
import io.github.soullink9.lena.Pace
import io.github.soullink9.lena.Place
import io.github.soullink9.lena.Saver
import io.github.soullink9.lena.ScreenInches
import io.github.soullink9.lena.Spot
import io.github.soullink9.lena.Stage
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.hypot
import kotlin.math.sin
import kotlin.random.Random
import kotlin.system.exitProcess

private var failures = 0

private fun check(ok: Boolean, what: String) {
    println((if (ok) "ok    " else "FAIL  ") + what)
    if (!ok) failures++
}

/** Whether all of her is on the screen. */
private fun Stage.holds(s: Spot): Boolean =
    s.x >= halfWide - 0.001f && s.x <= 1.001f - halfWide && s.y >= halfTall - 0.001f && s.y <= 1.001f - halfTall

/** She's here only for as long as Home Assistant said, counted from when it was asked. */
private fun oneOfHer() {
    val stay = FigureStay()
    check(!stay.has && stay.left(0) == 0L && !stay.over(0), "she isn't on a display that hasn't been told so")
    stay.granted(asked = 1_000, ms = 10_000)
    check(stay.has && !stay.over(9_000), "told so, she's there")
    check(stay.left(3_000) in 1..8_000 && 1_000 + stay.left(1_000) < 11_000, "and gone before she can be anywhere else")
    stay.granted(asked = 4_000, ms = 10_000)
    check(!stay.over(11_000) && stay.over(14_000) && !stay.has, "asking again keeps her, and not being answered lets go of her")
    check(!stay.over(20_000), "once")
    stay.granted(asked = 20_000, ms = 10_000)
    stay.gone()
    check(!stay.has && stay.left(20_000) == 0L && !stay.over(40_000), "sent on, she's gone")
    val stage = stage(2560, 1600, 10.1f)
    val (left, right) = FigureStage.outside(stage, Spot(0.2f, 0.5f)) to FigureStage.outside(stage, Spot(0.9f, 0.7f))
    check(left.x + stage.halfWide <= 0f && right.x - stage.halfWide >= 1f && right.y == 0.7f, "she leaves over the nearest side, all of her")
}

/** The shows on her way in and out: on every screen, from every place, with a model that has the motions and with one that has none. */
private fun travel() {
    val has = mapOf(
        "greeting" to 3_200L, "nod" to 1_400L, "shakehead" to 1_600L, "curtsy" to 2_600L, "takeoff" to 1_800L, "cheer" to 2_270L,
        "shrug" to 1_800L, "startled" to 1_470L, "wink" to 2_000L, "cartwheel" to 2_400L,
    )
    val msOf = { name: String -> has[name.lowercase()] }
    val screens = listOf(stage(2560, 1600, 10.1f), stage(1600, 2560, 10.1f), stage(1920, 1080, 55f), stage(1080, 2400, 6.5f))
    val roomy = Build(feet = 0.8125f, wide = 0.53f, seat = 0.6f) // a model with more room around it
    val from = (screens + screens.map { it.copy(build = roomy) }).flatMap { stage -> (FigureStage.perches(stage).map { it.stand } + Spot(0.5f, 1 - stage.halfTall)).map { stage to it } }
    val ins = from.flatMap { (stage, at) -> FigureTravel.Entrance.entries.map { Triple(stage, at, FigureTravel.beats(it, stage, at)) } }
    val outs = from.flatMap { (stage, at) -> FigureTravel.Exit.entries.map { Triple(stage, at, FigureTravel.beats(it, stage, at)) } }
    check(ins.all { (stage, _, beats) -> beats.first().ms == 0L && FigureTravel.unseen(stage, beats.first().to) }, "she comes in from out of sight")
    check(ins.all { (_, _, beats) -> beats.last().run { heading == null && abs(pose.side) + abs(pose.up) < 0.01f } }, "and is done with looking around when she goes to her place")
    check(ins.all { (stage, _, beats) -> !FigureTravel.unseen(stage, beats.last().to) && stage.fitted(beats.last().to).let { abs(it.x - beats.last().to.x) * stage.width < 0.2f * stage.side } }, "in sight by then")
    check(outs.all { (stage, _, beats) -> FigureTravel.unseen(stage, beats.last().to) }, "nothing of her shows when she's out")
    // Between her place and the first beat, and from beat to beat: nowhere does she jump.
    fun jumps(at: Spot, beats: List<Beat>): Boolean {
        var now = at
        for (beat in beats) {
            if (beat.ms == 0L && beat.to != now) return true
            if (FigureTravel.along(now, beat, 0f) != now || FigureTravel.along(now, beat, 1f).let { abs(it.x - beat.to.x) + abs(it.y - beat.to.y) } > 0.001f) return true
            now = beat.to
        }
        return false
    }
    check(ins.none { (_, _, beats) -> jumps(beats.first().to, beats) } && outs.none { (_, at, beats) -> jumps(at, beats) }, "she goes all the way herself, without a jump")
    val wheels = from.filter { (stage, _) -> stage.build == roomy }.flatMap { (stage, at) ->
        listOf(FigureTravel.beats(FigureTravel.Entrance.CARTWHEEL, stage, at, msOf), FigureTravel.beats(FigureTravel.Exit.CARTWHEEL, stage, at, msOf))
    }
    check(wheels.all { beats -> beats.any { "Cartwheel" in it.motions } && beats.none { abs(it.pose.roll) > 1f } && FigureTravel.lasts(beats, msOf) < 6_500 }, "a model with a cartwheel of its own does that one")
    val lengths = (ins + outs).map { FigureTravel.lasts(it.third, msOf) }
    check(lengths.all { it in 2_000..6_500 }, "a show takes a few seconds (${lengths.min()} to ${lengths.max()} ms)")
    check((ins + outs).all { FigureTravel.lasts(it.third) { null } in 1_000..6_000 }, "also with a model that has none of the motions")
    check(Pace.entries.all { abs(it.at(0f)) < 0.01f && abs(it.at(1f) - 1) < 0.01f } && Pace.POP.at(0.7f) > 1f, "every pace gets there, and popping up goes a bit too far first")

    var last: FigureTravel.Entrance? = null
    val chance = Random(5)
    val seen = (0 until 60).map { FigureTravel.entrance(saver = false, calm = false, last, pick = chance::nextInt).also { last = it } }
    check(seen.zipWithNext().none { (a, b) -> a == b } && seen.toSet().size == FigureTravel.Entrance.entries.size, "she comes in another way each time, and all of them get their turn")
    check((0..9).all { FigureTravel.entrance(true, true, null) { n -> it % n }.run { small && calm } && FigureTravel.exit(true, true, null) { n -> it % n }.run { small && calm } },
        "over photos she keeps to the edge, and tired she doesn't do cartwheels")
    check(FigureTravel.Entrance.entries.all { one -> FigureTravel.entrance(true, true, one) { 0 } != one } && FigureTravel.Exit.entries.all { one -> FigureTravel.exit(true, true, one) { 0 } != one },
        "and has another way even then")
    check((0..9).none { FigureTravel.entrance(false, false, null, wings = false) { n -> it % n }.flies || FigureTravel.exit(false, false, null, wings = false) { n -> it % n }.flies }, "without wings she leaves out what takes some")
}

/** Somebody calls her: one quick move out of the one display, and one into the other. */
private fun called() {
    val roomy = Build(feet = 0.8125f, wide = 0.53f, seat = 0.6f)
    for (stage in listOf(stage(2560, 1600, 10.1f), stage(1600, 2560, 10.1f), stage(1920, 1080, 55f), stage(1080, 2400, 6.5f)).map { it.copy(build = roomy) }) {
        val spots = FigureStage.perches(stage).map { it.stand } + Spot(0.5f, 0.4f)
        val outs = spots.flatMap { at -> FigureTravel.Dash.entries.map { at to FigureTravel.leaves(it, stage, at) } }
        val ins = spots.flatMap { at -> FigureTravel.Dash.entries.map { at to FigureTravel.arrives(it, stage, at) } }
        val what = "on a ${stage.width} x ${stage.height} screen"
        fun far(a: Spot, b: Spot) = hypot((a.x - b.x) * stage.width, (a.y - b.y) * stage.height) / stage.side
        check(outs.all { (_, beat) -> beat.ms < 500 && beat.motions.isEmpty() }, "called away $what she's gone in under half a second")
        check(outs.all { (at, beat) -> far(at, beat.to) in 0.2f..3f && (FigureTravel.unseen(stage, beat.to) || far(at, beat.to) > 2f) }, "out of sight, or so far that she has faded by then")
        check(ins.all { (at, beats) -> beats.first().ms == 0L && beats.last().to == at && beats.sumOf { it.ms } < 700 && beats.last().pose.roll == 0f && cos(beats.last().pose.turn) > 0.999f },
            "and where she's called she's in her place just as soon, upright")
        check(ins.all { (at, beats) -> far(at, beats.first().to) in 0.2f..3f }, "having come from somewhere")
    }
    var last: FigureTravel.Dash? = null
    val seen = (0 until 30).map { FigureTravel.dash(last) { n -> Random(it).nextInt(n) }.also { last = it } }
    check(seen.zipWithNext().none { (a, b) -> a == b } && seen.toSet().size == 3, "another way each time")
    check((0 until 9).none { FigureTravel.dash(null, wings = false) { n -> it % n }.flies }, "and without wings only what takes none")
}

/** Hide and seek: where she can hide on a screen, that a bit of her always shows there, and how she looks for a spot. */
private fun nooks() {
    val roomy = Build(feet = 0.8125f, wide = 0.53f, seat = 0.6f)
    val big = Card(0.3f, 0.4f, 0.7f, 0.8f, listOf("Camera"))
    val cards = listOf(big, Card(0.1f, 0.5f, 0.11f, 0.6f, listOf("Tiny")), Card(0.3f, 0.01f, 0.7f, 0.2f, listOf("Top")))
    val digits = Digits(Card(0.35f, 0.5f, 0.65f, 0.6f, emptyList()), List(240) { if (it in 100..140) Digits.NOTHING else 0.5f + 0.02f * abs(it % 80 - 40) / 40 })
    for (stage in listOf(stage(2560, 1600, 10.1f), stage(1600, 2560, 10.1f), stage(1920, 1080, 55f)).map { it.copy(build = roomy) }) {
        val what = "on a ${stage.width} x ${stage.height} screen"
        val all = FigureNooks.all(stage, cards, digits, emptyList())
        check(all.map { it.hole }.toSet() == Hole.entries.toSet(), "$what she can hide at every edge, behind a card and behind the clock")
        check(all.filter { it.hole == Hole.CARD }.all { it.card == big }, "not behind a card that's too small, or with no room over it")
        // Her head's end, half as tall as she is from her middle, toward the screen or over what she's behind.
        val half = (roomy.feet - 0.5f) * stage.side
        fun shows(nook: Nook, at: Spot): Float = when (nook.hole) {
            Hole.TOP -> at.y * stage.height + half
            Hole.BOTTOM -> stage.height - at.y * stage.height + half
            Hole.LEFT -> at.x * stage.width + half * sin(0.7f)
            Hole.RIGHT -> (1 - at.x) * stage.width + half * sin(0.7f)
            else -> nook.cover!!.tops.min() * stage.height - at.y * stage.height + half
        } / (2 * half)
        check(all.all { shows(it, it.low) in -0.02f..0.3f && shows(it, it.up) in 0.15f..0.55f && shows(it, it.up) > shows(it, it.low) + 0.1f }, "with a bit of her to be seen, and more when she peeks")
        check(all.filter { it.cover == null }.all { FigureTravel.unseen(stage, it.out) } && all.all { shows(it, it.out) < 0f }, "and nothing when she's out")
        check(all.all { stage.holds(it.open) }, "found, she's all there")
        check(all.all { nook -> listOf(nook.low, nook.up).all { FigureStage.caught(stage, it, it.x.coerceIn(0f, 1f), if (nook.cover != null) nook.cover!!.tops.min() else it.y.coerceIn(0f, 1f)) } }, "touching what's seen of her finds her")
        check(all.none { FigureStage.caught(stage, it.out, it.out.x.coerceIn(0f, 1f), it.out.y.coerceIn(0f, 1f)) && it.cover == null }, "but not while she's away")
        for (nook in all) {
            val beats = FigureNooks.slipsIn(nook) + FigureNooks.peeks(nook, 1) + FigureNooks.ducks(nook)
            if (beats.first().to != nook.out || beats.last().to != nook.out || beats.any { it.motions.isNotEmpty() }) check(false, "she keeps to her nook ($nook)")
        }
        val words = listOf(Card(0f, 0.7f, 1f, 1f, emptyList()))
        check(FigureNooks.all(stage, emptyList(), null, words).let { some -> some.isNotEmpty() && some.none { it.hole == Hole.BOTTOM } }, "she doesn't peek out in front of what's written")

        val behind = all.first { it.hole == Hole.CLOCK }
        val shoulders = 0.2f * FigureTravel.unit(stage) / stage.width
        check(all.filter { it.hole == Hole.CLOCK }.all { nook ->
            val cover = nook.cover!!
            val under = cover.tops.filterIndexed { i, _ -> abs(cover.left + (cover.right - cover.left) * (i + 0.5f) / cover.tops.size - nook.low.x) < shoulders }
            under.isNotEmpty() && under.max() * stage.height - under.min() * stage.height < 0.12f * FigureTravel.unit(stage)
        }, "nothing of her is cut off in the air, where the digits have no top")
        val drifted = digits.copy(box = digits.box.copy(left = 0.36f, right = 0.66f, top = 0.51f, bottom = 0.61f), tops = digits.tops.map { if (it == Digits.NOTHING) it else it + 0.01f })
        check(FigureNooks.follow(stage, behind, cards, drifted)!!.let { abs(it.low.y - behind.low.y - 0.01f) < 0.002f && it.hole == Hole.CLOCK }, "she goes along when the clock drifts")
        check(FigureNooks.follow(stage, behind, cards, null) == null && FigureNooks.follow(stage, all.first { it.hole == Hole.CARD }, listOf(big.copy(top = 0.6f, bottom = 1f)), null) == null,
            "and finds another nook when what she's behind is gone")

        for (turn in 0..1) for (on in listOf(stage, stage.copy(grounded = true))) {
            val beats = FigureNooks.looksAround(on, turn)
            check(FigureTravel.unseen(on, beats.first().to) && stage.holds(beats.last().to) && beats.sumOf { it.ms } in 2_500..3_900, "looking for a spot she's in, around and done before she's off to the next")
        }
    }
    val chance = Random(2)
    val all = FigureNooks.all(stage(2560, 1600, 10.1f).copy(build = roomy), List(9) { big.copy(top = 0.4f + it / 100f, words = listOf("$it")) }, digits, emptyList())
    var last: Nook? = null
    val been = (0 until 600).map { FigureNooks.pick(all, last, chance::nextInt)!!.also { nook -> last = nook } }
    check(been.zipWithNext().none { (a, b) -> a.hole == b.hole && a.card == b.card } && Hole.entries.all { hole -> been.count { it.hole == hole } > 60 }, "each time another kind of nook, and all of them get their turn")
    check(FigureNooks.pick(emptyList(), null) { 0 } == null, "none when there's none")
}

/** Getting around on her own feet, on every screen. */
private fun walks() {
    val roomy = Build(feet = 0.8125f, wide = 0.53f, seat = 0.6f)
    for (stage in listOf(stage(2560, 1600, 10.1f), stage(1600, 2560, 10.1f), stage(1920, 1080, 55f)).map { it.copy(build = roomy, grounded = true) }) {
        val ground = 1 - stage.halfTall
        val perches = FigureStage.perches(stage)
        check(perches.size == 4 && perches.all { stage.holds(it.stand) && it.stand.y == ground }, "without wings she stays at the bottom of a ${stage.width} x ${stage.height} screen")
        val card = Card(0.55f, 0.4f, 0.9f, 0.6f, listOf("Kitchen"))
        val seat = FigureStage.seats(stage, listOf(card)).single()
        val spots = perches.map { it.stand } + seat.stand + Spot(0.7f, 0.2f)
        val ways = spots.flatMap { a -> spots.filter { it != a }.map { b -> a to b } }.flatMap { (a, b) -> listOf(false, true).map { hurry -> Triple(a, FigureWays.legs(stage, a, b, hurry), b) } }
        check(ways.all { (_, legs, b) -> legs.last().to == b && legs.all { it.ms in 1..4_000 } }, "and gets everywhere on her own feet")
        check(ways.all { (a, legs, _) ->
            var now = a
            legs.all { leg -> (FigureWays.along(now, leg, 0f) == now && FigureWays.along(now, leg, 1f).let { abs(it.x - leg.to.x) + abs(it.y - leg.to.y) } < 0.001f).also { now = leg.to } }
        }, "without a jump in between")
        val up = FigureWays.legs(stage, perches.first { it.stand.x < 0.3f }.stand, seat.stand)
        val down = FigureWays.legs(stage, seat.stand, perches.first { it.stand.x < 0.3f }.stand)
        check(up.map { it.way }.let { it.last() == Gait.CLIMB && it.first() in setOf(Gait.WALK, Gait.RUN) } && up.last().to.x == up.first().to.x, "she walks to a card and climbs it")
        check(down.first().way == Gait.HOP && down.first().to.x < seat.stand.x && down.last().to.y == ground, "hops down from it on the side she goes to, and walks on")
        check(FigureWays.legs(stage, seat.stand, perches.first().stand, hurry = true).sumOf { it.ms } <= 1_500, "and nobody waits long for her")
        check(!FigureStage.aloft(stage, null, Spot(0.7f, 0.2f)), "she never hovers then")
    }
    val stage = stage(2560, 1600, 10.1f).copy(build = roomy)
    val (low, high) = FigureStage.perches(stage).partition { it.stand.y == 1 - stage.halfTall }
    check(low.none { FigureStage.aloft(stage, it, it.stand) } && high.all { FigureStage.aloft(stage, it, it.stand) }, "with wings she hovers where there's nothing to stand on")
    val card = FigureStage.seats(stage, listOf(Card(0.55f, 0.4f, 0.9f, 0.6f, listOf("Kitchen")))).single()
    check(!FigureStage.aloft(stage, card, card.stand), "and stands on a card")
    check(FigureWays.strolls(stage, Spot(0.2f, 0.9f), Spot(0.3f, 0.9f)) && !FigureWays.strolls(stage, Spot(0.2f, 0.9f), Spot(0.3f, 0.3f)), "a few steps she walks, wings or not")
}

private fun voice(loud: Float, hertz: Int = 200) = FloatArray(800) { loud * sin(2 * PI * hertz * it / 16_000).toFloat() }

private val HER = Build(feet = 0.87f, wide = 0.58f, seat = 0.59f, reach = 0.11f, bed = 0.6f, middle = 0.46f)

/** A screen of [w] x [h] pixels that's so many [inches] from corner to corner, with her on it. */
private fun stage(w: Int, h: Int, inches: Float, her: Build = HER) = Stage(w, h, hypot(w.toFloat(), h.toFloat()) / inches, her)

private fun places() {
    // A phone, a phone held sideways, a tablet, a TV, and a small kitchen display.
    for ((size, inches) in listOf((1080 to 2400) to 6.5f, (2400 to 1080) to 6.5f, (2560 to 1600) to 10.1f, (1920 to 1080) to 55f, (1024 to 600) to 7f)) {
        val (w, h) = size
        val stage = stage(w, h, inches)
        val tall = stage.halfTall * 2 * h / hypot(w.toFloat(), h.toFloat()) * inches
        check(tall in 1f..1.25f, "she's 1 to 1.25 inches tall on a $inches inch screen")
        val perches = FigureStage.perches(stage).map { it.stand }
        check(perches.all(stage::holds), "all of her is on a $w x $h screen wherever she is")
        val low = perches.map { FigureStage.talking(stage, it, low = true) }
        val high = perches.map { FigureStage.talking(stage, it, low = false) }
        if (w > h) {
            check(low == perches && high == perches, "someone talks to her on a $w x $h screen: she stays where she is")
            check(perches.all { FigureStage.room(stage, it).let { (left, right) -> left + right in 0.01f..0.5f } }, "and her words keep off her, at the side")
        } else {
            check(high.all { it.y < 0.5f } && low.all { it.y > 0.5f }, "on a $w x $h screen she goes above or below her words")
            check(perches.all { FigureStage.room(stage, it) == 0f to 0f }, "which have the whole width there")
        }
    }
    val tablet = stage(2560, 1600, 10.1f)
    check(stage(300, 300, 1.2f).let { it.side < 200 && it.holds(it.fitted(Spot(0f, 0f))) }, "and she fits on a screen that's hardly bigger")
    check(Stage(0, 0, 160f, HER).fitted(Spot(1f, 1f)) == Spot(1f, 1f), "a screen that isn't laid out yet breaks nothing")

    val lamp = Card(0.01f, 0.7f, 0.25f, 0.9f, listOf("Lamp", "On"))
    val wide = Card(0f, 0.8f, 1f, 0.95f, listOf("Weather"))
    val high = Card(0.7f, 0.1f, 0.95f, 0.3f, listOf("Clock"))
    val middle = Card(0.4f, 0.7f, 0.6f, 0.9f, listOf("Door"))
    val seats = FigureStage.seats(tablet, listOf(lamp, wide, high, middle))
    check(seats.map { it.card } == listOf(lamp, wide), "she sits on a card with room above it, and not in the middle of the screen")
    check(seats.all { abs(it.stand.x + tablet.halfWide - it.card!!.right) < 0.001f }, "at its right end, off its name")
    check(seats.all { it.sit!!.y > it.stand.y && tablet.holds(it.stand) }, "standing on it she's higher than sitting on it")
    check(seats.all { abs(it.sit!!.y + tablet.seat!! - it.card!!.top) < 0.001f && abs(it.stand.y + tablet.halfTall - it.card!!.top) < 0.001f },
        "with its edge under her knees, and then under her feet")
    check(FigureStage.seats(tablet, listOf(lamp.copy(right = lamp.left + 1.5f * tablet.halfWide))).isEmpty(), "she doesn't sit on something narrower than she is")
    check(FigureStage.seats(stage(2560, 1600, 10.1f, HER.copy(seat = null)), listOf(lamp)).isEmpty(), "a model that can't sit doesn't")

    var now: Place? = null
    val been = (0..7).map { turn -> FigureStage.next(tablet, listOf(lamp, wide), turn, now?.let { it.sit ?: it.stand }).also { now = it } }
    check(been.zipWithNext().all { (a, b) -> a != b }, "each time she goes somewhere else")
    check(been.count { it.card != null } == 4, "a card and a perch by turns")
    val busy = listOf(Card(0.7f, 0f, 1f, 0.99f, listOf("Map")))
    check((0..4 step 2).all { FigureStage.next(tablet, busy, it, null).stand.x < 0.5f || it == 4 }, "she keeps off what's there as long as there's another place")
    fun after(vararg cards: Card) = FigureStage.follow(tablet, seats[0], cards.toList())
    check(after(lamp, wide) == seats[0] && after(lamp.copy(words = listOf("Lamp", "Off"))) == seats[0], "a card stays the same one when the lamp goes off")
    check(after(lamp.copy(words = listOf("Fan", "On up"))) == null && after(lamp.copy(top = lamp.top - 0.1f)) == null && after() == null,
        "a card that moves or goes is no longer under her")
    val lower = lamp.copy(top = lamp.top + 0.04f, bottom = lamp.bottom + 0.04f)
    check(after(lower).let { it?.card == lower && abs(it.sit!!.y - seats[0].sit!!.y - 0.04f) < 0.001f && !FigureStage.flies(seats[0].sit!!, it.sit!!) },
        "she goes along with a card that shifts a little, without a flight")
    check(FigureStage.follow(tablet, Place(Spot(0.9f, 0.5f)), emptyList()) == Place(Spot(0.9f, 0.5f)), "on no card, she stays")
    check(FigureStage.behind(tablet, Spot(0.2f, 0.7f), 0.22f, 0.65f) && !FigureStage.behind(tablet, Spot(0.2f, 0.7f), 0.6f, 0.6f), "she knows when a touch is behind her")
    val hid = Spot(0.2f, 0.7f)
    check(FigureStage.caught(tablet, hid, hid.x + 1.3f * tablet.halfWide, hid.y) && !FigureStage.caught(tablet, hid, hid.x + 1.5f * tablet.halfWide, hid.y),
        "hiding, she's found by a touch that just misses her, and not by one beside that")
    check(FigureActs.forWords("Oh no, there you are! You win!")?.motion == "Cheer", "and she's glad for whoever found her")

    val right = Spot(0.9f, 0.8f)
    val left = Spot(0.1f, 0.3f)
    check(FigureStage.along(right, left, 0f) == right && FigureStage.along(right, left, 1f).let { abs(it.x - left.x) < 0.001f && abs(it.y - left.y) < 0.001f },
        "a flight starts and ends where it should")
    check((1..9).all { FigureStage.along(right, left, it / 10f).y < right.y }, "and goes through the air")
    check(FigureStage.heading(right, left) == -1f && FigureStage.heading(left, right) == 1f, "she faces the way she flies")
    check(!FigureStage.flies(seats[0].stand, seats[0].sit!!) && FigureStage.flies(right, left), "sitting down isn't a flight")
    check(FigureStage.flies(right, right.copy(y = right.y - 2.5f * tablet.halfTall)), "going up by more than her own height is one")
    check(FigureStage.flightMs(right, left) in 1_000..1_500 && FigureStage.flightMs(right, right) == 400L, "far takes longer, within bounds")
}

/** The screen saver: she keeps off what's written there, and watches the photos from the bottom edge. */
private fun savers() {
    val time = listOf(Card(0.03f, 0.8f, 0.2f, 0.9f, emptyList()), Card(0.03f, 0.9f, 0.32f, 0.96f, emptyList()))
    val mood = Card(0.75f, 0.9f, 0.97f, 0.96f, emptyList())
    fun over(stage: Stage, place: Place, texts: List<Card>) = (place.sit ?: place.stand).let { at ->
        texts.any { it.left < at.x + stage.halfWide && it.right > at.x - stage.halfWide && it.top < at.y + stage.halfTall && it.bottom > at.y - stage.halfTall }
    }
    for ((size, inches) in listOf((1920 to 1200) to 11f, (1920 to 1080) to 55f, (1856 to 2160) to 7.6f)) {
        val (w, h) = size
        val stage = stage(w, h, inches)
        val texts = time + mood
        val watching = (0..5).map { FigureStage.beside(stage, Saver.PHOTOS, texts, it, null) }
        check(watching.all { it.sit != null && abs(it.sit!!.y + stage.seat!! - 1) < 0.001f && !over(stage, it, texts) },
            "on a $w x $h screen she watches the photos from the bottom edge, off the time")
        check(watching.all { at -> FigureStage.middle(stage, at.sit!!).let { (x, y) -> (x > 0) == (at.sit!!.x < 0.5f) && y in 0.3f..0.6f } },
            "and knows where their middle is from there: to the side and up")
        val clock = listOf(Card(0.03f, 0.03f, 0.97f, 0.1f, emptyList()), Card(0.3f, 0.35f, 0.7f, 0.65f, emptyList()))
        check((0..5).all { !over(stage, FigureStage.beside(stage, Saver.CLOCK, clock, it, null), clock) }, "and stands beside the clock")
        val full = listOf(Card(0f, 0.85f, 1f, 1f, emptyList()))
        check((0..5).all { FigureStage.beside(stage, Saver.PHOTOS, full, it, null).let { at -> at.sit == null && !over(stage, at, full) } },
            "with no room at the bottom she's at the side")
        val there = Place(Spot(0.1f, 0.8f))
        check(FigureStage.off(stage, Saver.PHOTOS, texts, 0, there) != there && watching.all { FigureStage.off(stage, Saver.PHOTOS, texts, 0, it) == it },
            "she moves when something's written behind her, and stays when nothing is")
    }
}

/** The clock: she sits on one of its ends by day and lies on it at night, on the digits and not in front of them. */
private fun clock() {
    for ((size, inches) in listOf((1920 to 1200) to 11f, (1920 to 1080) to 55f, (2340 to 1080) to 6.7f, (1080 to 2340) to 6.7f)) {
        val (w, h) = size
        val stage = stage(w, h, inches)
        val across = stage.side / w
        val time = Card(0.3f, 0.45f, 0.7f, 0.6f, emptyList())
        fun flat(box: Card) = Digits(box, List(200) { box.top }) // as if it were a card
        val (right, left) = (0..1).map { FigureStage.onClock(stage, flat(time), night = false, it)!! }
        check(listOf(right, left).all { abs(it.sit!!.y + stage.seat!! - time.top) < 0.001f }, "on a $w x $h screen she sits on top of the time")
        check(right.onClock == End.RIGHT && abs(right.sit!!.x + HER.reach * across - time.right) < 0.001f &&
            left.onClock == End.LEFT && abs(left.sit!!.x - HER.reach * across - time.left) < 0.001f, "on one end of it, then the other")
        val night = FigureStage.onClock(stage, flat(time), night = true, 0)!!
        check(night.onClock == End.ASLEEP && abs(night.sit!!.y + (HER.bed - 0.5f) * stage.side / h - time.top) < 0.001f &&
            abs(night.sit!!.x + (HER.middle - 0.5f) * across - 0.5f) < 0.001f, "at night she lies across the middle of it")
        val moved = time.copy(left = 0.31f, right = 0.71f, top = 0.46f)
        check(FigureStage.onClock(stage, flat(moved), night = false, 1, right.onClock)!!.sit!!.let { abs(it.x - right.sit!!.x - 0.01f) < 0.001f && abs(it.y - right.sit!!.y - 0.01f) < 0.001f },
            "she goes along when it moves, and keeps to her end")
        check(FigureStage.onClock(stage, flat(time.copy(top = 0.02f)), night = false, 0) == null, "with no room above it she's somewhere else")
    }
    check(FigureStage.onClock(Stage(1920, 1200, 200f), Digits(Card(0.3f, 0.45f, 0.7f, 0.6f, emptyList()), List(200) { 0.45f }), night = false, 0) == null, "and so is a model that can't sit")
}

/** Round digits: she sits on them and not beside them, also on a TV, where one is bigger than she is. */
private fun digits() {
    // The outline of two zeros, each [wide] x [high] dots, as Android gives it: how far along, across, down.
    fun zeros(left: Float, top: Float, wide: Float, high: Float): FloatArray = (0..1).flatMap { zero ->
        (0..100).flatMap { i ->
            val turn = 2 * PI.toFloat() * i / 100
            listOf((zero + i / 100f) / 2, left + wide * (1.2f * zero + 0.5f + 0.5f * cos(turn)), top + high * (0.5f + 0.5f * sin(turn)))
        }
    }.toFloatArray()
    for ((what, size, inches, high) in listOf(Screen("a TV", 1920 to 1080, 55f, 170f), Screen("a tablet", 1920 to 1200, 11f, 150f))) {
        val (w, h) = size
        val stage = stage(w, h, inches)
        val (left, top, wide) = Triple(700f, 400f, 0.65f * high)
        val right = left + 2.2f * wide
        val box = Card(left / w, top / h, right / w, (top + high) / h, emptyList())
        val clock = Digits(box, FigureStage.tops(zeros(left, top, wide, high), left, right, 240).map { if (it == Digits.NOTHING) it else it / h })
        check(clock.tops.first() > (top + high * 0.3f) / h && abs(clock.tops.min() - box.top) < 0.001f && clock.tops[120] == Digits.NOTHING,
            "the tops of round digits are known on $what")
        fun topAt(x: Float) = clock.tops[(((x - box.left) / (box.right - box.left)) * 240).toInt().coerceIn(0, 239)]
        for (turn in 0..1) {
            val on = FigureStage.onClock(stage, clock, night = false, turn)!!
            val knees = on.sit!!.x + on.onClock!!.aside * HER.reach * stage.side / w
            val lap = (0..20).map { topAt(knees - on.onClock!!.aside * 0.2f * stage.side / w * it / 20) }
            val seat = on.sit!!.y + stage.seat!!
            check(lap.min() >= seat - 0.001f && lap.count { it - seat < 0.055f * stage.side / h } >= 13, "she sits on them on $what (${on.onClock})")
            val inside = abs(knees - (if (turn == 0) box.right else box.left)) * w / stage.side
            check(if (inches > 40) inside > 0.1f else inside < 0.02f, "as far in as it takes, and at the end when there's enough")
        }
        val lies = FigureStage.onClock(stage, clock, night = true, 0)!!.sit!!
        val bed = lies.y + (HER.bed - 0.5f) * stage.side / h
        val middle = lies.x + (HER.middle - 0.5f) * stage.side / w
        check(clock.tops.minOf { it } <= bed + 0.001f && topAt(middle - 0.1f * stage.side / w) - bed < 0.1f * stage.side / h || inches < 40,
            "and lies on one of them on $what, not over the gap")
        // The dots between the hours and the minutes, low in the gap, would hold her on a TV.
        val gap = clock.tops.indices.filter { clock.tops[it] == Digits.NOTHING }
        val dots = clock.copy(tops = clock.tops.mapIndexed { i, y -> if (i in gap) box.top + 0.3f * (box.bottom - box.top) else y })
        check(gap.isNotEmpty() && FigureStage.onClock(stage, dots, night = true, 0)!!.sit == lies, "and not on the dots between them on $what")
    }
}

private data class Screen(val what: String, val size: Pair<Int, Int>, val inches: Float, val high: Float)

/** Something rings: she's beside it, off the words and the buttons, on any screen that has the room. */
private fun ringing() {
    // The screen in its own units: a stopwatch, two lines of text and a button under one another.
    fun screen(w: Int, h: Int, dp: Float): Pair<Card, List<Card>> {
        var y = h / 2f - 142 * dp
        fun row(wide: Float, tall: Float) = Card(0.5f - wide * dp / 2 / w, y / h, 0.5f + wide * dp / 2 / w, (y + tall * dp) / h, emptyList()).also { y += (tall + 20) * dp }
        return row(96f, 96f) to listOf(row(170f, 44f), row(180f, 28f), row(240f, 64f))
    }
    for ((size, inches, dp) in listOf(
        Triple(1920 to 1200, 11f, 1.5f), Triple(1200 to 1920, 11f, 1.5f), Triple(1920 to 1080, 55f, 2f), Triple(2340 to 1080, 6.7f, 2.6f), Triple(1080 to 2340, 6.7f, 2.6f),
    )) {
        val (w, h) = size
        val stage = stage(w, h, inches)
        val (alarm, texts) = screen(w, h, dp)
        val at = FigureStage.atAlarm(stage, alarm, texts)
        check(at != null && at.x > alarm.right && at.x + stage.halfWide <= 1 && at.y >= stage.halfTall - 0.001f &&
            texts.none { it.left < at.x + stage.halfWide && it.right > at.x - stage.halfWide && it.top < at.y + stage.halfTall - 0.001f },
            "on a $w x $h screen she's beside what rings, off the words and Stop")
        if (h != 1080) check(FigureStage.reaches(stage, alarm, at!!), "and reaches it")
    }
    check(FigureStage.atAlarm(stage(1920, 1200, 11f), Card(0.45f, 0.3f, 0.55f, 0.4f, emptyList()), listOf(Card(0f, 0f, 1f, 1f, emptyList()))) == null, "with no room she isn't there")
    check(FigureActs.fuss(0, near = true) == "ears" && FigureActs.fuss(1, near = true) == "push" && FigureActs.fuss(1, near = false) == "ears", "she holds her ears, and pushes what she can reach")
}

/** How big a screen is: what someone chose, what the device says when that can be right, or a guess. */
private fun inches() {
    check(Dots.finer(tv = true, 3840, 2160, 1920, 1080) == 2, "on a 4K TV whose box draws apps at 1080p, she gets all four dots of each")
    check(Dots.finer(tv = true, 1920, 1080, 1920, 1080) == 1 && Dots.finer(tv = true, 3840, 2160, 3840, 2160) == 1, "and one where there's only one")
    check(Dots.finer(tv = true, 1280, 720, 1920, 1080) == 1 && Dots.finer(tv = true, 7680, 4320, 1920, 1080) == 4, "never fewer, and more on an 8K one")
    check(Dots.finer(tv = false, 1440, 3120, 720, 1560) == 1 && Dots.finer(tv = true, 3840, 2160, 0, 0) == 1, "a phone that saves power stays as it is")
    check(Dots.fits(2, 1920, 1080, 2_000_000_000) == 2 && Dots.fits(4, 1920, 1080, 4_000_000_000) == 4, "the whole screen saver is as fine as the TV")
    check(Dots.fits(4, 1920, 1080, 2_000_000_000) == 3 && Dots.fits(2, 1920, 1080, 700_000_000) == 1 && Dots.fits(1, 1280, 800, 1) == 1, "or as fine as the memory allows")
    val tablet = ScreenInches.said(tv = false, 1200, 1920, 205.8f, 206.1f)
    check(tablet != null && tablet in 10.9f..11.1f, "a tablet that knows its screen is believed")
    check(ScreenInches.said(tv = true, 3840, 2160, 80.6f, 80.1f)!! in 54f..56f, "and so is a TV")
    check(ScreenInches.said(tv = true, 1920, 1080, 320f, 320f) == null && ScreenInches.said(tv = true, 3840, 2160, 160f, 160f) == null, "a TV box that made it up isn't")
    check(ScreenInches.said(tv = false, 1920, 1200, 0f, 0f) == null, "nor one that says nothing")
    check(ScreenInches.of(65f, 54f, tv = true, 1920, 1080, 320) == 65f && ScreenInches.of(null, 43f, tv = true, 1920, 1080, 320) == 43f, "what someone chose counts first, then what it says")
    check(ScreenInches.of(null, null, tv = true, 1920, 1080, 320) == 55f, "a TV that doesn't say counts as 55 inches")
    check(ScreenInches.of(null, null, tv = false, 1200, 1920, 240) in 9f..10f, "and anything else as what Android's own density comes to")
}

private fun acts() {
    val said = mapOf(
        "Good morning, sunshine." to "Wave", "Good night. Sleep well." to "BlowKiss", "[laugh] You wish." to "Laugh",
        "Done. The kitchen light is off." to "Nod", "Sorry, I couldn’t reach the lock." to "ShakeHead", "No. Absolutely not." to "ShakeHead",
        "I don't know, honestly." to "Shrug", "Congratulations!" to "Cheer", "Wow, you're up early." to "Startled",
    )
    for ((piece, motion) in said) check(FigureActs.forWords(piece)?.motion == motion, "\"$piece\" goes with $motion")
    check(listOf("There's no milk left.", "It's 70 degrees outside.", "The book is on the table.").all { FigureActs.forWords(it) == null }, "and most of what she says with nothing")
    check(FigureActs.forMoment("Amused") == Act("Laugh") && FigureActs.forMoment(null) == null, "something that happens makes her do something")
    check((0..9).map { FigureActs.idle("Content", "Drained", it).motion }.count { it == "Yawn" } >= 4, "tired, she yawns")
    check((0..9).map { FigureActs.idle("Cheerful", "Steady", it) }.toSet().size > 3, "nobody needing her, she does different things")

    val cards = listOf(
        Card(0.1f, 0.1f, 0.3f, 0.3f, listOf("Kitchen", "Kitchen lights", "On")),
        Card(0.6f, 0.1f, 0.8f, 0.3f, listOf("Front door", "Locked")),
        Card(0.6f, 0.6f, 0.8f, 0.8f, listOf("70 °F", "Off", "Open")),
    )
    check(FigureActs.about("I turned the kitchen light off.", cards) == cards[0], "she knows which card she's talking about")
    check(FigureActs.about("The front door is locked.", cards) == cards[1], "by its name")
    check(FigureActs.about("It's open and 70 degrees.", cards) == null && FigureActs.about("", cards) == null, "and not by how it is")
    val her = Spot(0.5f, 0.5f)
    check(listOf(0.1f to 0.5f, 0.9f to 0.4f, 0.5f to 0.1f, 0.55f to 0.9f).map { (x, y) -> FigureActs.pointing(her, x, y) } ==
        listOf("PointLeft", "PointRight", "PointUp", "PointDown"), "she points where it is")
    check(FigureActs.glance(her, 0f) == -1f && FigureActs.glance(her, 0.5f) == 0f, "and looks at a touch")

    val all = FigureActs.rehearsal(mapOf("Idle" to 6.4f, "Twirl" to 2.4f, "Greeting" to 3.2f, "Happy" to 5f, "Moonwalk" to 1f), listOf("Happy", "MouthOpen"))
    check(all.map { it.name } == listOf("Greeting", "Idle", "Twirl", "Happy", "Moonwalk", "Mouth open"), "a rehearsal has every motion, and the expressions that are left")
    check(all.first { it.motion == "Happy" }.look == "Happy" && all.all { it.ms in 1_500..4_000 }, "a feeling with its face, and each long enough to see")
}

fun main() {
    check(DisplayPhase.Phase.entries.map { FigureStage.doing(it) } == listOf(Doing.IDLE, Doing.LISTENING, Doing.THINKING, Doing.TALKING),
        "what the display is doing is what she does")
    places()
    savers()
    clock()
    digits()
    ringing()
    inches()
    acts()
    oneOfHer()
    travel()
    called()
    nooks()
    walks()

    check(FigureStage.mouth(FloatArray(800)) == 0f && FigureStage.mouth(FloatArray(0)) == 0f, "her mouth is shut in a pause")
    check(FigureStage.mouth(voice(150f)) == 0f, "and for hiss")
    check(FigureStage.mouth(voice(4_000f)) in 0.3f..0.8f && FigureStage.mouth(voice(30_000f)) == 1f, "it opens with how loud she is")

    val (ee, oo) = FigureStage.shape(FloatArray(800) { voice(4_000f, 300)[it] + voice(3_000f, 2_400)[it] }) to FigureStage.shape(voice(4_000f, 320))
    check(ee.wide > 0.4f && ee.round == 0f && oo.round > 0.4f && oo.wide == 0f, "it stretches for an ee and rounds for an oo")
    check(FigureStage.shape(voice(600f)).press > 0f && FigureStage.shape(FloatArray(800)).press == 0f, "her lips meet for a hum")

    var count = 0
    val tries = FigureTries({ count }, { count = it })
    repeat(FigureTries.LIMIT - 1) { tries.begins() }
    check(tries.allowed, "a crash or two is forgiven")
    tries.fine()
    check(count == 0, "and forgotten once she's been on screen")
    repeat(FigureTries.LIMIT) { tries.begins() }
    check(!tries.allowed, "crashing every time, she stays away")
    tries.fine()
    tries.hopeless()
    check(!tries.allowed, "a model that can't be shown isn't tried again")

    println(if (failures == 0) "\nAll figure checks passed." else "\n$failures failed.")
    if (failures > 0) exitProcess(1)
}
