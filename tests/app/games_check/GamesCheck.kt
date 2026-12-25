// Checks what a display shows of a game and how it listens in one (Game), away from Android. Run by run.sh next to
// this file, with the integration's games.py, whose word for "nobody was talking to me" has to be the same.
import io.github.soullink9.lena.Game
import java.io.File
import kotlin.system.exitProcess

private var failures = 0

private fun check(ok: Boolean, what: String) {
    println((if (ok) "ok    " else "FAIL  ") + what)
    if (!ok) failures++
}

private fun game(turn: String = "", over: Boolean = false, vararg points: Pair<String, Int>) = Game(
    id = "a", title = "Quiz", question = if (turn.isBlank()) "Which animal says moo?" else "$turn: Which animal says moo?",
    where = "Question 2 of 10", turn = turn, scores = points.map { Game.Score(it.first, it.second) }, log = emptyList(),
    patienceMs = 15_000, helps = listOf("Hint", "Skip"), over = over,
)

fun main(args: Array<String>) {
    check(game().remark("Exactly. Which animal says moo?") == "Exactly.", "what she says before the question goes below it")
    check(game(turn = "Mia").shown == "Which animal says moo?", "a name that's already on the screen isn't repeated")
    check(game(turn = "Mia").remark("Spot on. Mia: Which animal says moo?") == "Spot on.", "nor in what she says")
    check(game().remark("Ooh, close. One more try?") == "Ooh, close. One more try?", "what's said without the question stays whole")
    check(game().remark("Which animal says moo?") == "", "only the question leaves nothing to say below it")
    check(game(over = true).remark("That's 3 out of 5.") == "That's 3 out of 5.", "how it ended stays whole")

    check(game(points = arrayOf("Mia" to 2, "Sam" to 1)).best == 2, "who's ahead stands out")
    check(game(points = arrayOf("Mia" to 1, "Sam" to 1)).best == null, "a tie has nobody ahead")
    check(game(points = arrayOf("Together" to 3)).best == null, "nor has playing together")
    check(game().on && !game(over = true).on, "a game that's over isn't listened for")

    check(Game.patience(25, 7_000) == 25_000L, "she waits as long as the game says")
    check(Game.patience(0, 7_000) == 7_000L && Game.patience(9_999, 7_000) == 60_000L, "or as always, and never for good")

    check(Game.wasNothing(" … ") && !Game.wasNothing("Yes…"), "an ellipsis alone means nobody was talking to her")
    check(Game.maybeNothing("") && Game.maybeNothing("…") && !Game.maybeNothing("Ex"), "it isn't shown while that may be all of it")
    val hers = Regex("""^LISTENING_ON = "(.+)"""", RegexOption.MULTILINE).find(File(args[0]).readText())?.groupValues?.get(1)
    check(hers == Game.LISTENING_ON, "the integration has the same word for it ($hers)")
    if (failures > 0) exitProcess(1)
}
