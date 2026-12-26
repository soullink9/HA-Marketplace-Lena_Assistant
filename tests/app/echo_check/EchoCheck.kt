// Checks that her own voice is taken out of the microphone (OwnVoice) and that someone talking over her is noticed
// (Interrupted), and the same for a ringing alarm (RingSound), on a made-up voice in a made-up room, away from Android.
// Run by run.sh next to this file.
import io.github.soullink9.lena.EchoFilter
import io.github.soullink9.lena.Fft
import io.github.soullink9.lena.Interrupted
import io.github.soullink9.lena.OwnVoice
import io.github.soullink9.lena.Played
import io.github.soullink9.lena.RingPauses
import io.github.soullink9.lena.RingSound
import io.github.soullink9.lena.SpeakerElsewhere
import io.github.soullink9.lena.SpeakerNow
import io.github.soullink9.lena.To16k
import java.util.Random
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.exp
import kotlin.math.log10
import kotlin.math.sin

private const val RATE = 16_000
private var failures = 0

private fun check(ok: Boolean, what: String) {
    println((if (ok) "ok    " else "FAIL  ") + what)
    if (!ok) failures++
}

/** Something like speech: a buzz whose pitch wanders, shaped into syllables, with hisses and pauses between them. */
private fun voice(seconds: Int, pitch: Double, seed: Long): FloatArray {
    val random = Random(seed)
    val out = FloatArray(seconds * RATE)
    var at = 0
    var phase = 0.0
    while (at < out.size) {
        val length = RATE / 10 + random.nextInt(RATE / 6)
        val f = pitch * (0.85 + 0.3 * random.nextDouble())
        val formant = 400 + 2_000 * random.nextDouble()
        val hiss = random.nextInt(4) == 0
        var a = 0.0
        var b = 0.0
        for (i in 0 until length) {
            if (at + i >= out.size) break
            phase = (phase + f / RATE) % 1
            val source = if (hiss) random.nextGaussian() * 0.3 else (1 - 2 * phase) + 0.03 * random.nextGaussian()
            val now = source + 1.8 * kotlin.math.cos(2 * PI * formant / RATE) * a - 0.81 * b
            b = a
            a = now
            out[at + i] = (now * sin(PI * i / length) * 1_500).toFloat()
        }
        at += length + if (random.nextInt(5) == 0) RATE / 5 else RATE / 50
    }
    return out
}

/** [sound] through a room: what comes straight, and a tail that dies away. */
private fun room(sound: FloatArray, straight: Float, tail: Float, seed: Long): FloatArray {
    val random = Random(seed)
    val h = FloatArray(1_600) { (random.nextGaussian() * tail * exp(-it / 350.0)).toFloat() }
    for (i in 0 until 20) h[i] = 0f
    h[10] = straight
    return FloatArray(sound.size) { n -> var s = 0f; for (k in 0..minOf(n, h.size - 1)) s += h[k] * sound[n - k]; s }
}

private fun loud(sound: FloatArray, from: Int, to: Int): Double {
    var sum = 1e-9
    for (i in from until to) sum += sound[i] * sound[i]
    return 10 * log10(sum / (to - from))
}

private class Heard(val sound: FloatArray, val someone: List<Boolean>, val lowered: List<Boolean>, val cutIn: Int)

/** What's left when she says [her], heard as [echo] with [other] on top, off by [off] samples and Android unsure by [wrong]. */
private fun listen(filter: EchoFilter, her: FloatArray, echo: FloatArray, other: FloatArray, off: Int, wrong: Int, gap: Int = 0): Heard {
    val own = OwnVoice(filter)
    val played = Played()
    played.add(FloatArray(off))
    val interrupted = Interrupted()
    val out = FloatArray(echo.size)
    val someone = mutableListOf<Boolean>()
    val lowered = mutableListOf<Boolean>()
    var cutIn = -1
    var handed = 0
    for (c in 0 until echo.size / OwnVoice.CHUNK) {
        val start = c * OwnVoice.CHUNK
        // From half way on, the speaker is [gap] samples late: Android ran out of sound for a moment.
        val late = if (start > echo.size / 2) gap else 0
        val chunk = ShortArray(OwnVoice.CHUNK) { i ->
            ((echo.getOrElse(start + i - late) { 0f }) + other[start + i]).toInt().coerceIn(-32_768, 32_767).toShort()
        }
        val ahead = minOf(start + 2 * OwnVoice.CHUNK, her.size) // what's been handed to Android by now
        if (ahead > handed) played.add(her.copyOfRange(handed, ahead)).also { handed = ahead }
        own.remove(chunk, played, (off + start + OwnVoice.CHUNK - late + wrong).toLong())
        for (i in chunk.indices) out[start + i] = chunk[i].toFloat()
        someone += own.someoneElse
        if (interrupted.hear(own.someoneElse) && cutIn < 0) cutIn = c
        lowered += interrupted.lower
    }
    return Heard(out, someone, lowered, cutIn)
}

/** An alarm tune of long, even notes that comes round every second, the hardest kind to hear someone over. */
private fun tune(seconds: Int): ShortArray = ShortArray(seconds * RATE) { i ->
    val note = listOf(523.0, 659.0, 784.0, 659.0)[i / (RATE / 4) % 4]
    ((sin(2 * PI * note * i / RATE) + 0.4 * sin(4 * PI * note * i / RATE) + 0.2 * sin(6 * PI * note * i / RATE)) * 8_000).toInt().toShort()
}

/** A ringing alarm: it pauses, it's found and taken out of the microphone, and what's said in a pause is left alone. */
private fun ringing(noise: FloatArray, other: FloatArray) {
    val piece = 2 * RATE * RingSound.RING_MS / 1000
    val sound = tune(3)
    val padded = ShortArray(RATE) + sound + ShortArray(5 * RATE)
    val rings = RingSound(RATE, padded)
    val first = rings.next()!!
    val second = rings.next()!!
    check(first.size == piece && (piece / 2 until piece).all { first[it].toInt() == 0 }, "an alarm rings for two seconds and is quiet for two")
    val begins = sound.indexOfFirst { abs(it.toInt()) > 200 }
    val whole = sound.copyOfRange(begins, sound.indexOfLast { abs(it.toInt()) > 200 } + 1)
    check((RATE / 10 until piece / 2 - RATE / 10).all { first[it] == whole[it] && second[it] == whole[(piece / 2 + it) % whole.size] },
        "goes on with its tune after each pause, and leaves out the silence around it")
    check(first[0].toInt() == 0 && abs(first[1].toInt()) < 200, "and starts softly enough not to click")
    check(RingSound(RATE, ShortArray(RATE)).next() == null && RingSound(RATE, ShortArray(0)).next() == null, "a sound with nothing in it can't ring")

    val seconds = 24
    val again = RingSound(RATE, tune(3))
    var rung = FloatArray(0)
    while (rung.size < seconds * RATE) rung += again.next()!!.let { p -> FloatArray(p.size) { p[it].toFloat() } }
    val echo = room(rung, 0.8f, 0.05f, 8)
    val off = 4_000
    val played = Played(all = true).apply { add(FloatArray(off)); add(rung) }
    val own = OwnVoice(tune = true)
    val pauses = RingPauses()
    val left = FloatArray(echo.size)
    val heard = FloatArray(echo.size)
    var lost = 0
    for (c in 0 until seconds * RATE / OwnVoice.CHUNK) {
        val start = c * OwnVoice.CHUNK
        val voice = { i: Int -> other[7 * RATE + (start + i) % (4 * RATE)] * 0.05f } // someone talking all the while
        val chunk = ShortArray(OwnVoice.CHUNK) { (echo[start + it] + noise[(start + it) % noise.size] + voice(it)).toInt().coerceIn(-32_768, 32_767).toShort() }
        val without = chunk.copyOf()
        val sounding = off + start + OwnVoice.CHUNK + 500L // Android is a little wrong
        own.remove(without, played, sounding)
        val place = own.hearing
        if (c > 5 && (place == null || abs(place - (off + start + OwnVoice.CHUNK)) > 160)) lost++
        val quiet = pauses.only(chunk, played, place ?: sounding)
        for (i in chunk.indices) {
            left[start + i] = without[i].toFloat()
            heard[start + i] = quiet[i].toFloat()
            // A pause as someone in the room has it, a little after the sound has died away and until it starts again.
            val at = (start + i) % piece
            if (c > 5 && at in piece / 2 + RATE / 4 until piece - RATE / 20 && quiet[i] != chunk[i]) lost += 1_000
            if (at in RATE / 20 until piece / 2 && quiet[i].toInt() != 0) lost += 1_000
        }
    }
    check(lost == 0, "the place in a tune that repeats itself is never lost, and only what's heard in its pauses gets through whole ($lost)")
    val ring = 4 * piece
    val removed = loud(echo, ring + RATE / 2, ring + piece / 2) - loud(left, ring + RATE / 2, ring + piece / 2)
    check(removed > 15, "while it rings, it's taken out of the microphone (%.0f dB quieter, with someone talking)".format(removed))
    check(RingPauses().only(ShortArray(OwnVoice.CHUNK) { 900 }, null, null).all { it.toInt() == 0 }, "without knowing what sounds, nothing counts as a pause")
}

fun main() {
    val random = Random(1)
    // The transform, against the definition.
    val re = FloatArray(64) { random.nextFloat() - 0.5f }
    val im = FloatArray(64) { random.nextFloat() - 0.5f }
    val a = re.copyOf()
    val b = im.copyOf()
    Fft(64).forward(a, b)
    var worst = 0.0
    for (k in 0 until 64) {
        var x = 0.0
        for (n in 0 until 64) x += re[n] * kotlin.math.cos(2 * PI * k * n / 64) + im[n] * sin(2 * PI * k * n / 64)
        worst = maxOf(worst, abs(x - a[k]))
    }
    Fft(64).back(a, b)
    check(worst < 1e-4, "the transform is right")
    check(re.indices.all { abs(re[it] - a[it]) < 1e-5 && abs(im[it] - b[it]) < 1e-5 }, "and back again gives the same sound")

    // Her voice at other rates, as 16 kHz.
    for (rate in listOf(16_000, 22_050, 24_000, 44_100, 48_000)) {
        val to16k = To16k(rate)
        val tone = FloatArray(rate) { (sin(2 * PI * 1_000 * it / rate) * 10_000).toFloat() }
        val out = tone.toList().chunked(rate / 50).flatMap { to16k.next(it.toFloatArray()).toList() }
        val off = (200 until out.size).maxOf { abs(out[it] - sin(2 * PI * 1_000 * it / RATE) * 10_000) }
        check(out.size > RATE - 100 && off < 150, "$rate Hz becomes 16 kHz at the right moments (off by ${off.toInt()} of 10000)")
    }
    val high = To16k(48_000).next(FloatArray(48_000) { (sin(2 * PI * 11_000 * it / 48_000) * 10_000).toFloat() })
    check(high.drop(200).all { abs(it) < 100 }, "what 16 kHz can't hold doesn't turn into something else")

    val seconds = 12
    val her = voice(seconds, 200.0, 2).also { it.fill(0f, 0, RATE) } // silent at first, as before any answer
    val echo = room(her, 0.8f, 0.05f, 3)
    val noise = FloatArray(her.size) { (random.nextGaussian() * 8).toFloat() }
    val filter = EchoFilter()
    val alone = listen(filter, her, echo, noise, off = 9_000, wrong = 700)
    val removed = loud(echo, 6 * RATE, seconds * RATE) - loud(alone.sound, 6 * RATE, seconds * RATE)
    check(removed > 25, "her own voice is taken out of the microphone (%.0f dB quieter)".format(removed))
    check(alone.cutIn < 0, "she doesn't interrupt herself, not even while she's still learning the room")

    val again = listen(filter, her, echo, noise, off = 21_000, wrong = -500)
    val early = loud(echo, 2 * RATE, 3 * RATE) - loud(again.sound, 2 * RATE, 3 * RATE)
    check(early > 20, "in her next answer that works from the start (%.0f dB)".format(early))
    val softer = again.lowered.count { it }
    check(softer <= 30, "and she doesn't take herself for someone else (a softer voice for $softer of ${again.lowered.size} pieces)")

    // Someone across the room, 20 dB quieter than she is at the microphone, from the sixth second on.
    val other = room(voice(seconds, 120.0, 5), 0.8f, 0.05f, 6).also { it.fill(0f, 0, 6 * RATE) }
    val both = FloatArray(other.size) { noise[it] + other[it] * 0.1f }
    val over = listen(filter, her, echo, both, off = 5_000, wrong = 300)
    val person = FloatArray(other.size) { other[it] * 0.1f }
    val kept = loud(person, 7 * RATE, seconds * RATE) - loud(over.sound, 7 * RATE, seconds * RATE)
    check(abs(kept) < 6, "someone talking over her is still there (%.0f dB quieter)".format(kept))
    val noticed = over.lowered.withIndex().firstOrNull { it.value && it.index >= 75 }?.index
    check(noticed != null && noticed < 75 + 25, "she lowers her voice for them within two seconds (piece ${noticed?.minus(75)})")
    check(over.cutIn >= 75, "and if they go on, they've cut in (piece ${over.cutIn - 75})")

    val gap = listen(filter, her, echo, noise, off = 9_000, wrong = 0, gap = 1_500)
    val after = loud(echo, 10 * RATE, seconds * RATE) - loud(gap.sound, 10 * RATE, seconds * RATE)
    check(after > 20, "a gap in the sound is noticed and made up for (%.0f dB)".format(after))

    val silent = OwnVoice(EchoFilter())
    val before = ShortArray(20 * OwnVoice.CHUNK) { other[7 * RATE + it].toInt().coerceIn(-32_768, 32_767).toShort() }
    val passed = before.copyOf()
    for (c in 0 until 20) {
        val piece = passed.copyOfRange(c * OwnVoice.CHUNK, (c + 1) * OwnVoice.CHUNK)
        silent.remove(piece, null, null)
        piece.copyInto(passed, c * OwnVoice.CHUNK)
    }
    val same = (1_000 until before.size - EchoFilter.BLOCK).all { abs(passed[it + EchoFilter.BLOCK] - before[it]) <= 2 }
    check(same, "while she's silent, the microphone is left as it is")

    // On a speaker elsewhere: she starts when it gets round to it, and stops the same way.
    val across = SpeakerElsewhere.of("media_player.kitchen")
    check(across === SpeakerElsewhere.of("media_player.kitchen") && across !== SpeakerElsewhere.of("media_player.den"), "each speaker is known by its own way to the microphone")
    var clock = 0L
    val clip = SpeakerElsewhere.Clip({ clock })
    val starts = 2 * RATE + 700 // after being asked
    val until = 12 * RATE // it's told to stop, and does
    val there = FloatArray(starts + echo.size) { at -> (if (at in starts until until) echo[at - starts] else 0f) + noise[at % noise.size] }
    val speaking = FloatArray(there.size) { at -> if (at >= until + RATE / 2) other[at - until + 7 * RATE] * 0.3f else 0f }
    val away = OwnVoice(filter)
    val without = FloatArray(there.size)
    var place = -1L
    for (c in 0 until there.size / OwnVoice.CHUNK) {
        val start = c * OwnVoice.CHUNK
        clock = (start + OwnVoice.CHUNK) / 16L
        // She's still writing: the sound comes a bit at a time, a second or more ahead.
        if (!clip.whole) {
            val from = clip.played.total.toInt()
            clip.add(her.copyOfRange(from, minOf(from + 2 * OwnVoice.CHUNK, her.size)))
            if (clip.played.total == her.size.toLong()) clip.ends()
        }
        val chunk = ShortArray(OwnVoice.CHUNK) { (there[start + it] + speaking[start + it]).toInt().coerceIn(-32_768, 32_767).toShort() }
        away.remove(chunk, clip.played, clip.sounding(), SpeakerElsewhere.BEHIND)
        away.hearing?.let { clip.heard(it); if (place < 0) place = start + OwnVoice.CHUNK - it }
        for (i in chunk.indices) without[start + i] = chunk[i].toFloat()
        if (start < 11 * RATE && clip.over()) check(false, "and isn't taken for done while she's speaking")
    }
    check(abs(place - starts) < 160, "she's found on a speaker elsewhere, wherever in the sound it is (off by ${place - starts} samples)")
    val gone = loud(there, 9 * RATE, until) - loud(without, 9 * RATE, until)
    check(gone > 20, "and taken out of the microphone from there (%.0f dB)".format(gone))
    val yours = (until + RATE until without.size - 2 * OwnVoice.CHUNK).map { without[it + EchoFilter.BLOCK] - speaking[it] - noise[it % noise.size] }.toFloatArray()
    val spoiled = loud(speaking, until + RATE, without.size - 2 * OwnVoice.CHUNK) - loud(yours, 0, yours.size)
    check(spoiled > 20, "once it has stopped, what you say is left as it is (changed %.0f dB below it)".format(spoiled))
    clock = (starts + her.size) / 16L + 400
    check(clip.over(), "and it's known when she would have been done")

    check(abs(clip.tookMs()!! - starts / 16) < 10, "and how long the speaker took to begin")

    val timed = SpeakerElsewhere.Clip({ clock })
    timed.add(FloatArray(10 * RATE))
    check(timed.reached() == null, "a speaker that hasn't started hasn't said anything")
    timed.started()
    clock += 5_000
    check(timed.reached() == 5_000L && !timed.over(), "without a microphone, Home Assistant's word says how far she is")
    timed.heard(5_000 * 16)
    clock += 6_000
    check(!timed.over(), "she isn't done while there may be more to come")
    timed.ends()
    check(timed.over(), "but she is once that was all")

    check(SpeakerNow("idle", "", music = false, together = 0, muted = false).let { it.announce && it.stops }, "a speaker gets an announcement, and is told to stop")
    check(SpeakerNow("idle", "", music = true, together = 1, muted = false).let { !it.announce && it.stops && it.early }, "a silent one from Music Assistant plays her like any sound, so it can be stopped")
    check(listOf("playing", "paused", "buffering").all { SpeakerNow(it, "library://track/7", music = true, together = 0, muted = false).run { announce && !stops && !this.early } }, "music there comes back after an announcement, which can only be muted")
    val said = "builtin://sound_effect/http://homeassistant.local:8123/api/tts_proxy/abc.mp3"
    check(SpeakerNow("playing", said, music = true, together = 0, muted = false).stops, "but not what she said there a moment ago")
    check(SpeakerNow("idle", "", music = true, together = 3, muted = false).let { it.announce && !it.stops }, "and she doesn't speak in every room it's joined to")

    ringing(noise, other)

    val nothing = Interrupted()
    repeat(3) { nothing.hear(true) }
    check(nothing.lower, "when talking over her is enough, she lowers her voice at the first sign of someone")
    repeat(20) { nothing.hear(false) }
    check(nothing.lower, "keeps it down for a moment")
    repeat(6) { nothing.hear(false) }
    check(!nothing.lower, "and goes back when it was nothing")
    repeat(3) { nothing.hear(true) }
    check(!nothing.lower, "after that she leaves it for a while")
    // A TV that says something now and then, for a minute: never enough to cut in, and never what keeps her down.
    val tv = Interrupted()
    var soft = 0
    check((0 until 750).none { c -> tv.hear(c % 5 < 2).also { if (tv.lower) soft++ } }, "a TV in the room doesn't cut in")
    check(soft < 750 / 5, "or keep her voice down ($soft of 750 pieces)")

    if (failures > 0) {
        println("$failures check(s) failed")
        kotlin.system.exitProcess(1)
    }
    println("All echo checks passed.")
}
