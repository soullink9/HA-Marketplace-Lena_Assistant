// Checks her 3D figure away from Android: where she is and flies, what she does and when, her mouth, and when a device
// gives up on a model. Run by run.sh next to this file.
import io.github.soullink9.lena.Act
import io.github.soullink9.lena.Build
import io.github.soullink9.lena.Card
import io.github.soullink9.lena.DisplayPhase
import io.github.soullink9.lena.FigureActs
import io.github.soullink9.lena.FigureStage
import io.github.soullink9.lena.FigureStage.Doing
import io.github.soullink9.lena.FigureTries
import io.github.soullink9.lena.Place
import io.github.soullink9.lena.Spot
import io.github.soullink9.lena.Stage
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.sin
import kotlin.system.exitProcess

private var failures = 0

private fun check(ok: Boolean, what: String) {
    println((if (ok) "ok    " else "FAIL  ") + what)
    if (!ok) failures++
}

/** Whether all of her is on the screen. */
private fun Stage.holds(s: Spot): Boolean =
    s.x >= halfWide - 0.001f && s.x <= 1.001f - halfWide && s.y >= halfTall - 0.001f && s.y <= 1.001f - halfTall

private fun voice(loud: Float, hertz: Int = 200) = FloatArray(800) { loud * sin(2 * PI * hertz * it / 16_000).toFloat() }

private val HER = Build(feet = 0.87f, wide = 0.58f, seat = 0.59f)

private fun places() {
    // A phone, a phone held sideways, a tablet, a TV, and a small kitchen display.
    for ((w, h) in listOf(1080 to 2400, 2400 to 1080, 2560 to 1600, 1920 to 1080, 1024 to 600)) {
        val stage = Stage(w, h, HER)
        val perches = FigureStage.perches(stage).map { it.stand }
        check(perches.all(stage::holds), "all of her is on a $w x $h screen wherever she is")
        val low = perches.map { FigureStage.talking(stage, it, low = true) }
        val high = perches.map { FigureStage.talking(stage, it, low = false) }
        if (w > h) {
            check(low == perches && high == perches, "someone talks to her on a $w x $h screen: she stays where she is")
            check(perches.all { FigureStage.room(stage, it).let { (left, right) -> left + right in 0.05f..0.5f } }, "and her words keep off her, at the side")
        } else {
            check(high.all { it.y < 0.5f } && low.all { it.y > 0.5f }, "on a $w x $h screen she goes above or below her words")
            check(perches.all { FigureStage.room(stage, it) == 0f to 0f }, "which have the whole width there")
        }
    }
    val tablet = Stage(2560, 1600, HER) // 10.1 inches: 5.35 inches high
    val larger = Stage(1920, 1200, HER) // 11 inches: 5.83 inches high
    check(tablet.halfTall * 2 * 5.35f in 1f..1.25f && larger.halfTall * 2 * 5.83f in 1f..1.25f, "she's 1 to 1.25 inches tall on a 10 or 11 inch tablet")
    check(Stage(0, 0, HER).fitted(Spot(1f, 1f)) == Spot(1f, 1f), "a screen that isn't laid out yet breaks nothing")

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
    check(FigureStage.seats(Stage(2560, 1600, HER.copy(seat = null)), listOf(lamp)).isEmpty(), "a model that can't sit doesn't")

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

private fun acts() {
    val said = mapOf(
        "Good morning, sunshine." to "Greeting", "Good night. Sleep well." to "Curtsy", "[laugh] You wish." to "Laugh",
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
    acts()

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
