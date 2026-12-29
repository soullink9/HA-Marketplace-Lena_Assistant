import io.github.soullink9.lena.Level
import io.github.soullink9.lena.QuestionSound
import io.github.soullink9.lena.VoiceFeatures
import java.io.ByteArrayOutputStream
import java.io.File
import kotlin.concurrent.thread
import kotlin.math.abs
import kotlin.math.sin
import kotlin.system.exitProcess

/**
 * VoiceFeatures.kt against Kaldi's own numbers (reference.txt, made by gen.py): the voice model was trained on
 * those, so anything else would make everyone's voiceprint a little wrong. And picking the speech out of a recording.
 * And QuestionSound.kt: a question stays whole for everything that tries to turn it into words, however late it starts.
 */
fun main(args: Array<String>) {
    var failed = false
    fun check(ok: Boolean, what: String) {
        println((if (ok) "ok    " else "FAIL  ") + what)
        if (!ok) failed = true
    }

    val lines = File(args[0]).readLines()
    val sound = lines[0].split(" ").map { it.toShort() }.toShortArray()
    val expected = lines.drop(1).map { row -> row.split(" ").map { it.toFloat() } }
    val got = VoiceFeatures.features(sound)
    check(got.size == expected.size && got.all { it.size == VoiceFeatures.MELS }, "${expected.size} rows of ${VoiceFeatures.MELS}")
    val off = got.zip(expected).maxOf { (a, b) -> a.toList().zip(b).maxOf { (x, y) -> abs(x - y) } }
    check(off < 0.01f, "the same numbers as Kaldi (at most $off off)")

    val rate = VoiceFeatures.RATE
    fun tone(seconds: Double, level: Int) = ShortArray((seconds * rate).toInt()) { (level * sin(it * 0.15)).toInt().toShort() }
    fun seconds(s: ShortArray) = s.size.toDouble() / rate
    check(VoiceFeatures.speech(ShortArray(0)).isEmpty() && VoiceFeatures.speech(ShortArray(rate)).isEmpty(), "silence has no speech")
    val quietRoom = seconds(VoiceFeatures.speech(tone(1.0, 100) + tone(2.0, 6000) + tone(1.5, 100)))
    check(quietRoom in 2.0..2.3, "the silence around two seconds of speech is left out ($quietRoom)")
    val loudRoom = seconds(VoiceFeatures.speech(tone(1.0, 900) + tone(2.0, 6000) + tone(1.5, 900)))
    check(loudRoom in 2.0..2.3, "and a louder room's noise ($loudRoom)")
    // A tablet in a frame, across the room: Android asks for no more than about this from a voice at a meter.
    val faint = seconds(VoiceFeatures.speech(tone(1.0, 6) + tone(2.0, 110) + tone(1.5, 6)))
    check(faint in 2.0..2.3, "a voice that comes in very quietly is still a voice ($faint)")
    check(VoiceFeatures.speech(tone(3.0, 110)).isEmpty(), "but the hum of a quiet room isn't one")
    check(VoiceFeatures.loudness(tone(1.0, 0) + tone(1.0, 1000)) in 690..715, "how loud a voice is")
    check(seconds(VoiceFeatures.speech(tone(2.0, 6000))) == 2.0, "a recording that's all speech is kept whole")
    check(seconds(VoiceFeatures.speech(tone(20.0, 6000))) == 8.0, "at most eight seconds")
    check(VoiceFeatures.features(ShortArray(100)).isEmpty(), "less than one window has no features")

    // A question: a first reader that fails halfway, and a second that starts later still gets it from its first word.
    val question = QuestionSound()
    val first = ByteArrayOutputStream()
    val reading = thread { question.copyTo(first) }
    question.add(tone(1.0, 100))
    question.add(tone(1.0, 6000))
    val second = ByteArrayOutputStream()
    val late = thread { question.copyTo(second) }
    question.add(tone(1.0, 6000) + tone(1.0, 1), count = rate)
    question.end()
    question.add(tone(1.0, 6000))
    reading.join(5_000)
    late.join(5_000)
    val whole = (tone(1.0, 100) + tone(1.0, 6000) + tone(1.0, 6000)).flatMap { listOf(it.toByte(), (it.toInt() shr 8).toByte()) }.toByteArray()
    check(first.toByteArray().contentEquals(whole), "a question's sound arrives as it's said, up to its end")
    check(second.toByteArray().contentEquals(whole), "whoever starts later gets it from the first word")
    check(question.ms == 3_000, "how long it is (${question.ms} ms)")
    fun levels(vararg s: ShortArray) = s.flatMap { it.toList().chunked(320) }.map { Level.of(it.toShortArray()) }
    check(Level.spokenMs(levels(tone(2.0, 100), tone(1.5, 3000), tone(2.0, 100))) == 1_500, "how long somebody spoke")
    check(Level.spokenMs(levels(tone(4.0, 900))) == 0 && Level.spokenMs(emptyList()) == 0, "a room's hum is nobody speaking")
    if (failed) exitProcess(1)
}
