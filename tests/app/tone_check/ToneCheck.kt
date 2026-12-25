import io.github.soullink9.lena.HowSaid
import java.io.File
import kotlin.math.abs
import kotlin.math.sin
import kotlin.system.exitProcess

/**
 * HowSaid.kt against tools/tone_model.py's own numbers (reference.txt): the weights in tone.json were learned from
 * those, so anything else would have her hear feelings that aren't there.
 */
fun main(args: Array<String>) {
    var failed = false
    fun check(ok: Boolean, what: String) {
        println((if (ok) "ok    " else "FAIL  ") + what)
        if (!ok) failed = true
    }

    val sounds = File(args[0]).readLines().chunked(2)
    for ((name, sound) in listOf("a voice", "a whisper").zip(sounds)) {
        val expected = sound[1].split(" ").map { it.toDoubleOrNull() }
        val got = HowSaid.of(sound[0].split(" ").map { it.toShort() }.toShortArray())!!.toList()
        val off = got.zip(expected).maxOf { (a, b) -> if (a == null || b == null) 0.0 else abs(a - b) }
        check(got.size == expected.size && got.map { it == null } == expected.map { it == null } && off < 0.001,
            "$name: the same nine numbers (at most $off off)")
    }

    val rate = 16_000
    fun tone(hz: Double, seconds: Double) = ShortArray((seconds * rate).toInt()) { (6000 * sin(2 * Math.PI * hz * it / rate)).toInt().toShort() }
    val octave = HowSaid.of(tone(220.0, 1.0))!![0]!! - HowSaid.of(tone(110.0, 1.0))!![0]!!
    check(abs(octave - 12) < 0.5, "an octave higher is twelve semitones ($octave)")
    check(HowSaid.of(ShortArray(rate))!![0] == null, "silence has no pitch")
    check(HowSaid.of(tone(150.0, 0.2)) == null && HowSaid.of(ShortArray(0)) == null, "too short says nothing")
    val long = tone(150.0, 8.0)
    val began = System.nanoTime()
    repeat(5) { HowSaid.of(long) }
    println("      eight seconds of speech take ${(System.nanoTime() - began) / 5_000_000} ms on this computer")
    if (failed) exitProcess(1)
}
