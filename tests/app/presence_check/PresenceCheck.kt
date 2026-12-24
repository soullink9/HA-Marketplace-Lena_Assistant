// Checks what a display reports it's doing (DisplayPhase), someone walking in (WalkIn), how clearly it heard her name (WakeLevel), and cutting
// in on her (EndOfTurn, TalkedOver, Speech, Words), away from Android. Run by run.sh next to this file.
import io.github.soullink9.lena.DisplayPhase
import io.github.soullink9.lena.DisplayPhase.Phase
import io.github.soullink9.lena.EndOfTurn
import io.github.soullink9.lena.Speech
import io.github.soullink9.lena.TalkedOver
import io.github.soullink9.lena.WakeLevel
import io.github.soullink9.lena.WalkIn
import io.github.soullink9.lena.Words

private var failures = 0

private fun check(ok: Boolean, what: String) {
    println((if (ok) "ok    " else "FAIL  ") + what)
    if (!ok) failures++
}

fun main() {
    val sheet = Any()
    val next = Any()
    val heard = mutableListOf<Phase>()
    val stop = DisplayPhase.listen { heard += it }
    check(DisplayPhase.now == Phase.IDLE, "a display starts idle")
    DisplayPhase.set(sheet, Phase.LISTENING)
    check(DisplayPhase.now.ha == "listening", "listening is reported in Home Assistant's words")
    DisplayPhase.set(next, Phase.PROCESSING)
    DisplayPhase.set(sheet, Phase.IDLE)
    check(DisplayPhase.now == Phase.PROCESSING, "a sheet closing doesn't reset a newer one that's thinking")
    DisplayPhase.set(sheet, Phase.RESPONDING)
    check(DisplayPhase.now == Phase.RESPONDING, "speaking wins over thinking")
    DisplayPhase.set(sheet, Phase.IDLE)
    DisplayPhase.set(next, Phase.IDLE)
    check(DisplayPhase.now == Phase.IDLE, "idle once every screen is done")
    stop()
    DisplayPhase.set(sheet, Phase.LISTENING)
    DisplayPhase.set(sheet, Phase.IDLE)
    check(heard == listOf(Phase.LISTENING, Phase.PROCESSING, Phase.RESPONDING, Phase.PROCESSING, Phase.IDLE),
        "each change is heard once, and not after the listener stops ($heard)")

    val near = WakeLevel()
    val far = WakeLevel()
    repeat(10) { near.hear(-60.0, -60.0); far.hear(-62.0, -62.0) }
    repeat(8) { near.hear(-30.0, -55.0); far.hear(-50.0, -60.0) }
    check(near.aboveNoise() > far.aboveNoise(), "the display near the person heard her name more clearly")
    check(near.aboveNoise() in 29.0..31.0, "the level is measured over the noise from before she was called (${near.aboveNoise()})")
    val tv = WakeLevel()
    repeat(10) { tv.hear(-35.0, -35.0) }
    repeat(8) { tv.hear(-32.0, -34.0) }
    check(tv.aboveNoise() < far.aboveNoise(), "a display next to a TV doesn't win by being noisy")
    check(WakeLevel().aboveNoise() == 0.0, "nothing heard, nothing claimed")

    cuttingIn()

    if (failures > 0) {
        println("$failures check(s) failed")
        kotlin.system.exitProcess(1)
    }
    println("All presence checks passed.")
}

private fun cuttingIn() {
    check(EndOfTurn.waitMs("Turn off the kitchen lights") == EndOfTurn.DONE_MS, "a finished sentence is answered soon")
    check(EndOfTurn.waitMs("Turn off the") == EndOfTurn.MID_SENTENCE_MS, "a sentence that can't end there gets longer")
    check(EndOfTurn.waitMs("I was thinking, um...") == EndOfTurn.MID_SENTENCE_MS, "so does looking for a word")
    check(EndOfTurn.waitMs("Milk, eggs,") == EndOfTurn.MID_SENTENCE_MS, "and a list going on")

    val quietRoom = TalkedOver()
    var cut = (1..100).any { quietRoom.hear(-40.0 + it % 5, true) }
    check(!cut, "her own echo doesn't interrupt her")
    cut = (1..6).map { quietRoom.hear(-22.0, true) }.last()
    check(cut, "someone clearly louder than her echo does, within half a second")
    val bang = TalkedOver()
    repeat(30) { bang.hear(-40.0, true) }
    check((1..20).none { bang.hear(-15.0, false) }, "a loud noise that isn't a voice doesn't")
    val word = TalkedOver()
    repeat(30) { word.hear(-40.0, true) }
    check((1..30).none { word.hear(if (it in 10..12) -20.0 else -40.0, true) }, "nor does a cough's worth of sound")
    val loudEcho = TalkedOver()
    check((1..100).none { loudEcho.hear(-12.0 + it % 3, true) }, "a device that hears her at full volume stays quiet")
    quietRoom.reset()
    check((1..TalkedOver.LEARN).none { quietRoom.hear(-22.0, true) }, "each time she starts, her echo is learned again")

    var now = 0L
    val room = listOf("binary_sensor.door", "binary_sensor.table")
    val walk = WalkIn()
    check(walk.by(room, emptyMap()) == null && walk.by(room, mapOf("binary_sensor.door" to "on")) == null,
        "someone who's there when it starts watching didn't walk in")
    check(walk.by(room, mapOf("binary_sensor.door" to "off")) == null, "an empty room is nobody walking in")
    check(walk.by(room, mapOf("binary_sensor.door" to "off", "binary_sensor.table" to "on")) == "binary_sensor.table",
        "a sensor turning on in an empty room is someone walking in, and says by which")
    check(walk.by(room, mapOf("binary_sensor.door" to "on", "binary_sensor.table" to "on")) == null &&
        walk.by(room, mapOf("binary_sensor.door" to "on", "binary_sensor.table" to "off")) == null, "moving about the room isn't walking in again")
    walk.by(room, mapOf("binary_sensor.door" to "off", "binary_sensor.table" to "unavailable"))
    check(walk.by(listOf("binary_sensor.hall"), mapOf("binary_sensor.hall" to "on")) == null, "other sensors start afresh")
    check(WalkIn().by(emptyList(), mapOf("binary_sensor.hall" to "on")) == null, "with no sensors to watch, nobody walks in")

    val speech = Speech { now }
    val whole = "It's raining.  Take your coat with you today. And your umbrella."
    check(speech.rest(whole) == "It's raining. Take your coat with you today. And your umbrella.", "stopped before she began, all of it is left")
    speech.starts("It's raining.")
    now += 1_000
    speech.starts("Take your coat with you today.")
    now += 1_200
    check(speech.heard() == "It's raining. Take your coat", "what was heard is what she'd said by then (${speech.heard()})")
    check(speech.rest(whole) == "Take your coat with you today. And your umbrella.", "she goes on from the sentence she was in")
    speech.resumes()
    check(speech.rest(whole) == "Take your coat with you today. And your umbrella.", "also once she's set to go on")
    speech.starts("Take your coat with you today.")
    check(speech.heard() == "It's raining.", "saying it again isn't counted twice")
    speech.finishes()
    check(speech.rest(whole) == "", "nothing is left once she's finished")
    speech.begins()
    check(speech.heard() == "" && speech.soFar() == "", "a new answer starts from nothing")
    speech.starts("One.")
    speech.starts("No. 2 *bold*.")
    check(speech.rest("One. No. 2 bold. Three.") == "No. 2 bold. Three.", "a sentence read differently loses nothing after it")

    val hers = "It's raining, so take your coat with you today."
    check(Words.isEcho("so take your coat with you", hers), "her own words coming back aren't yours")
    check(Words.isEcho("it's raining so take your goat with you", hers), "even with one misheard")
    check(!Words.isEcho("take my coat to the cleaners tomorrow", hers), "your sentence with some of the same words is yours")
    check(!Words.isEcho("your coat", hers), "two words say too little to call them hers")
    check(!Words.isEcho("with coat your take so", hers), "the same words in another order are yours")
    check(Words.says("I'm Lena, obviously.", "Lena") && !Words.says("Challenge accepted.", "Lena"), "she knows when she says her own name")
}
