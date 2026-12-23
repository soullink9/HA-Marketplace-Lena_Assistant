// Checks her 3D figure away from Android: where she is and flies, her mouth, and when a device gives up on a model.
// Run by run.sh next to this file.
import io.github.soullink9.lena.DisplayPhase
import io.github.soullink9.lena.FigureStage
import io.github.soullink9.lena.FigureStage.Doing
import io.github.soullink9.lena.FigureTries
import io.github.soullink9.lena.Spot
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.min
import kotlin.math.sin
import kotlin.system.exitProcess

private var failures = 0

private fun check(ok: Boolean, what: String) {
    println((if (ok) "ok    " else "FAIL  ") + what)
    if (!ok) failures++
}

/** Whether all of her square is on a screen this big. */
private fun onScreen(s: Spot, w: Int, h: Int): Boolean {
    val half = s.size * min(w, h) / 2 - 0.5f
    return s.x * w - half >= 0 && s.x * w + half <= w && s.y * h - half >= 0 && s.y * h + half <= h
}

private fun voice(loud: Float) = FloatArray(800) { loud * sin(2 * PI * 200 * it / 16_000).toFloat() }

fun main() {
    check(DisplayPhase.Phase.entries.map { FigureStage.doing(it) } == listOf(Doing.IDLE, Doing.LISTENING, Doing.THINKING, Doing.TALKING),
        "what the display is doing is what she does")

    // A phone, a phone held sideways, a tablet, a TV, and a small kitchen display.
    val screens = listOf(1080 to 2400, 2400 to 1080, 2560 to 1600, 1920 to 1080, 1024 to 600)
    for ((w, h) in screens) {
        val places = (0..7).map { FigureStage.perch(it) } + FigureStage.beside(w, h, false) + FigureStage.beside(w, h, true)
        check(places.all { onScreen(FigureStage.fitted(it, w, h), w, h) }, "all of her is on a $w x $h screen wherever she is")
        check(places.all { it.size <= FigureStage.BIGGEST }, "she's never bigger than her picture on a $w x $h screen")
        check(FigureStage.beside(w, h, false).y < 0.5f && FigureStage.beside(w, h, true).y > 0.5f, "she keeps off her words on a $w x $h screen")
    }
    check((0..3).map { FigureStage.perch(it) }.toSet().size == 4 && FigureStage.perch(4) == FigureStage.perch(0), "she goes round her perches")
    check(FigureStage.fitted(FigureStage.perch(0), 0, 0) == FigureStage.perch(0), "a screen that isn't laid out yet breaks nothing")

    val right = Spot(0.9f, 0.8f, 0.24f)
    val left = Spot(0.1f, 0.3f, 0.5f)
    check(FigureStage.along(right, left, 0f) == right && FigureStage.along(right, left, 1f).let { abs(it.x - left.x) + abs(it.y - left.y) + abs(it.size - left.size) < 1e-4 },
        "a flight starts where she is and ends where she's going")
    val way = (0..100).map { FigureStage.along(right, left, it / 100f) }
    check(way.zipWithNext().all { (a, b) -> b.x <= a.x + 1e-6 && abs(b.x - a.x) < 0.02f && abs(b.y - a.y) < 0.03f }, "she flies there without a jump")
    check(way[50].y < (right.y + left.y) / 2, "in a bow, not a straight line")
    check(FigureStage.heading(right, left) < 0 && FigureStage.heading(left, right) > 0, "she leans the way she flies")
    check(!FigureStage.flies(right, right.copy(x = 0.92f)) && FigureStage.flies(right, left), "a small shift isn't a flight")
    check(FigureStage.flightMs(right, left) in 1_000..1_500 && FigureStage.flightMs(right, right) == 400L, "far takes longer, within bounds")

    check(FigureStage.mouth(FloatArray(800)) == 0f && FigureStage.mouth(FloatArray(0)) == 0f, "her mouth is shut in a pause")
    check(FigureStage.mouth(voice(150f)) == 0f, "and for hiss")
    check(FigureStage.mouth(voice(4_000f)) in 0.3f..0.8f && FigureStage.mouth(voice(30_000f)) == 1f, "it opens with how loud she is")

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
