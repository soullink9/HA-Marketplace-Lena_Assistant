// Checks which failed requests Lena tries again (Retry.kt), away from Android.
// The rule that matters most: nothing that may have reached the server is sent twice unless it's a GET.
// Run by run.sh next to this file.
import io.github.soullink9.lena.FeelingVoice
import io.github.soullink9.lena.HaAuthException
import io.github.soullink9.lena.HaForbiddenException
import io.github.soullink9.lena.HaHttpException
import io.github.soullink9.lena.Retry
import io.github.soullink9.lena.Sentences
import io.github.soullink9.lena.VoiceSounds
import io.github.soullink9.lena.SlideProblems
import io.github.soullink9.lena.Together
import io.github.soullink9.lena.explained
import java.io.EOFException
import java.io.IOException
import java.net.ConnectException
import java.net.SocketException
import java.net.SocketTimeoutException
import java.net.UnknownHostException
import javax.net.ssl.SSLHandshakeException

private var failures = 0

private fun check(ok: Boolean, what: String) {
    println((if (ok) "ok    " else "FAIL  ") + what)
    if (!ok) failures++
}

private fun retried(e: IOException, method: String) = Retry.retryable(e, method)

fun main() {
    // Never reached the server: tried again, whatever the method.
    for (e in listOf(ConnectException("refused"), UnknownHostException("ha.example.com"), SocketTimeoutException("connect timed out"),
            EOFException(), IOException("unexpected end of stream on https://ha.example.com/"))) {
        check(retried(e, "POST") && retried(e, "GET"), "${e.javaClass.simpleName} (${e.message}): never reached the server, tried again even for a POST")
    }
    // May have reached the server: only a GET is sent again.
    for (e in listOf(SocketTimeoutException("timeout"), SocketException("Connection reset"), SSLHandshakeException("bad record"))) {
        check(retried(e, "GET") && !retried(e, "POST"), "${e.javaClass.simpleName}: may have reached the server, so a GET is tried again and a POST never")
    }
    // Answers that won't change.
    for (e in listOf(HaAuthException(), HaForbiddenException())) {
        check(!retried(e, "GET") && !retried(e, "POST"), "${e.javaClass.simpleName}: an answer, not tried again")
    }
    check(!retried(IOException("HTTP 404"), "GET") && !retried(IOException("HTTP 500"), "GET") && !retried(HaHttpException(400, null), "GET"),
        "a 404, a 500 or a 400 is the server's answer, not tried again")
    // A proxy saying the server is restarting.
    for (code in listOf(502, 503, 504)) {
        check(retried(IOException("HTTP $code"), "GET") && retried(HaHttpException(code, null), "GET"), "HTTP $code (a proxy while the server restarts): a GET is tried again")
        check(!retried(IOException("HTTP $code"), "POST") && !retried(HaHttpException(code, "x"), "POST"), "HTTP $code: a POST is not, as the server may have handled it")
    }
    check(Retry.WAITS_MS.size == 2 && Retry.WAITS_MS.all { it in 100..5_000 }, "two more tries at most, each after a short wait (${Retry.WAITS_MS})")
    // What's said when Home Assistant refuses.
    check(HaAuthException().explained("token turned down") == "token turned down", "a turned-down token says so")
    check(HaForbiddenException().explained("token turned down").contains("ip_bans.yaml"), "a 403 says it's not the token, and how to lift a ban")

    // Her answer, cut into sentences to speak while it's still being written (Sentences.kt).
    fun cut(vararg written: String): List<String> {
        val pieces = mutableListOf<String>()
        val sentences = Sentences { pieces += it }
        written.forEach { sentences.add(it) }
        sentences.finish()
        return pieces
    }
    val streamed = cut("Turn", "ing on the kitchen li", "ght now. It's 2.5 degrees colder", " than yesterday, so dress warm! Anything else?")
    check(
        streamed == listOf("Turning on the kitchen light now.", "It's 2.5 degrees colder than yesterday, so dress warm!", "Anything else?"),
        "a sentence goes as soon as it ends, however the text comes in, and a number's full stop doesn't end one ($streamed)",
    )
    check(cut("Okay. ", "The front door is locked now.") == listOf("Okay. The front door is locked now."), "a tiny sentence waits for the next one")
    check(cut("First line\nSecond") == listOf("First line", "Second"), "a line break ends a piece")
    check(cut("See https://example.com/a.b for more") == listOf("See https://example.com/a.b for more"), "a web address isn't cut")
    check(cut("", "   ") == emptyList<String>(), "nothing written, nothing said")
    var first: String? = null
    val early = Sentences { if (first == null) first = it }
    early.add("The garage door is closed and locked. ")
    check(first == "The garage door is closed and locked." && early.started, "the first sentence goes before the reply is finished")

    // The sounds her voice with feeling makes (VoiceSounds.kt): never shown, nor said by another voice.
    check(VoiceSounds.without("Ha. [laugh] Three alarms. [Sigh]").trim() == "Ha. Three alarms.", "her sounds are taken out")
    check(VoiceSounds.without("Track [4] and [laughter]") == "Track [4] and [laughter]", "other brackets stay")
    check(VoiceSounds.withoutYet("Ha. [chu") == "Ha. " && VoiceSounds.withoutYet("Track [4") == "Track [4", "half a sound never shows")
    val hers = FeelingVoice("tts.lena_voice", "tts.piper")
    check(hers.instead("") == "tts.lena_voice" && hers.instead("tts.piper") == "tts.lena_voice", "her voice with feeling replaces the everyday one")
    check(hers.instead("tts.cloud") == null, "another voice someone chose stays")

    // The slideshow's photos that can't be shown: one entry for each reason, and no rushing through them.
    val slides = SlideProblems("Holidays")
    val gone = "Immich doesn't have them."
    check(slides.failed("a", gone), "the first photo with a reason is logged")
    check(!slides.failed("b", gone) && !slides.failed("a", gone), "another photo with that reason, or the same one again, isn't")
    check(slides.failed("c", "Immich failed."), "another reason is")
    slides.shown("a")
    check(!slides.failed("a", gone), "one photo showing again doesn't end a reason others still have")
    slides.listed(listOf("a", "c"))
    slides.shown("a")
    check(slides.failed("a", gone), "once no photo in the album has it, the reason is news again")
    slides.shown("a")
    val pauses = List(7) { slides.failed("p$it", gone); slides.pauseMs(20_000) }
    check(pauses == List(5) { 1_000L } + List(2) { 20_000L }, "a few missing photos are skipped quickly, more in a row at the slideshow's own pace ($pauses)")

    // Several people talking with her (Together.kt): she listens on, and leaves them to it after a while.
    val table = Together()
    check(table.listensOn("Six o'clock.") == null && !table.now, "with one person the setting decides whether she listens again")
    table.are(listOf("Alex", "Sam"))
    check(table.now && table.listensOn("Six o'clock.") == true, "with several she listens on after an answer")
    check(List(4) { table.listensOn("") } == listOf(true, true, true, false), "and after what wasn't for her, but not for ever")
    check(table.listensOn("") == true, "the next time she's asked, it starts again")
    table.listensOn("")
    table.listensOn("Tacos it is.")
    check(List(3) { table.listensOn("") }.all { it == true }, "an answer in between starts it again too")
    table.are(emptyList())
    check(table.listensOn("") == null, "it ends when only one person is left")

    println()
    if (failures > 0) {
        println("$failures check(s) failed.")
        kotlin.system.exitProcess(1)
    }
    println("Lena tries again exactly when she should, and speaks her answer sentence by sentence.")
}
