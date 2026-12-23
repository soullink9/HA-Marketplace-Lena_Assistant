package io.github.soullink9.lena

import android.content.Context
import android.media.AudioDeviceInfo
import java.io.IOException
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.TimeoutCancellationException
import kotlinx.coroutines.channels.ReceiveChannel

/**
 * What a conversation in the car or on a watch ([OnTheGo]) is made of on a real device: Home Assistant's
 * speech-to-text and her voice from it, and her agent through Assist, as in the sheet. All of it goes over your Home
 * Assistant's address and nowhere else.
 *
 * In the [car] (its microphone, when it has one of its own) she always speaks, through the car, since there's
 * nothing to look at; elsewhere Settings says whether she does.
 */
class GoParts(private val c: Context, private val ha: HomeAssistant, private val car: Boolean, microphone: AudioDeviceInfo? = null) : OnTheGo.Parts {

    private val tag = if (car) "Car" else "Watch"
    private val ear = HaEar(c, ha, Room.sttEngine(c), microphone)
    private var own: PhoneMouth? = null // this device's voice, made only when it's needed
    private val mouth: Mouth? = when (Prefs.speaking(c)) {
        Speaking.PHONE -> ownVoice()
        Speaking.HOME_ASSISTANT -> fromHome()
        Speaking.OFF -> if (car) fromHome() else null
    }

    override val speaks = mouth != null
    override val tellsTrouble = car

    private fun fromHome() = if (car) HaMouth(c, ha, Room.voiceEngine(c), callAttributes) else HaMouth(c, ha, Room.voiceEngine(c))

    private fun ownVoice() = own ?: (if (car) PhoneMouth(c, callAttributes) else PhoneMouth(c)).also { own = it }

    /** Where she is goes first ([DisplaySync]), so her very first answer already knows it. */
    override suspend fun ready() {
        Connections.ensure(c)
        DisplaySync.now(c)
        AssistChat.prepare(c)
    }

    override suspend fun hear(onLevel: (Float) -> Unit): String = try {
        ear.listen({}, onLevel)
    } catch (e: CancellationException) {
        throw e
    } catch (e: Exception) {
        throw trouble(e, "Couldn't turn what was said into text")
    }

    /** Stops listening and uses what's been said so far. */
    fun heardEnough() = ear.finish()

    override fun goodbye(said: String) = AskActivity.isGoodbye(said)

    override fun own(question: String) =
        Commands.handle(c, question, timersHere = Room.info(c).value?.satellite == null, screens = false)

    override suspend fun ask(question: String, onText: (String) -> Unit): String = try {
        AssistChat.askStreaming(c, question, onText = onText).also {
            // Her tools may have just set a timer or a reminder for this device: it's collected now.
            DisplaySync.now(c)
        }
    } catch (e: TimeoutCancellationException) { // she took too long; not a conversation someone stopped
        throw trouble(IOException("No answer in time", e), "Couldn't get an answer")
    } catch (e: CancellationException) {
        throw e
    } catch (e: Exception) {
        throw trouble(e, "Couldn't get an answer")
    }

    /** Logs what went wrong, and puts it in words worth hearing. */
    private fun trouble(e: Exception, what: String): OnTheGo.Trouble {
        Logs.w(tag, what, e)
        return OnTheGo.Trouble(
            when (e) {
                is HaAuthException -> "Home Assistant didn't accept my token. Check it in Settings."
                is IOException -> "I can't reach Home Assistant right now."
                else -> e.message ?: "Something went wrong."
            }
        )
    }

    override fun plain(answer: String) = Markdown.plain(answer)

    override suspend fun say(pieces: ReceiveChannel<String>, onPiece: () -> Unit) {
        val voice = mouth ?: return
        voice.onPiece = { onPiece() }
        try {
            aloud { voice.sayAsWritten(pieces) }
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            Logs.w(tag, "Couldn't speak with Home Assistant's voice; using this device's own", e)
            throw e
        }
    }

    override suspend fun sayAnyway(text: String) = aloud { ownVoice().say(text) }

    /** In the car the whole conversation has the sound to itself already ([CarLink]). */
    private suspend fun aloud(block: suspend () -> Unit) = if (car) block() else withSpeechFocus(c, block)

    override fun listensAfter(answer: String) = when (Prefs.followUp(c)) {
        FollowUp.ALWAYS -> true
        FollowUp.QUESTIONS -> answer.trimEnd().endsWith("?")
        FollowUp.OFF -> false
    }

    /** Frees the voices. */
    fun release() {
        ear.release()
        mouth?.release()
        own?.release()
    }
}
