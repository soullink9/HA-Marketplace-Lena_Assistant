package io.github.soullink9.lena

import android.content.Context
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Deferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.async
import kotlinx.coroutines.cancelChildren
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.filterNotNull
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.selects.select
import kotlinx.coroutines.withTimeoutOrNull

/**
 * Who's talking: whoever speaks to this display, told apart by their voice (Home Assistant → Lena → Configure →
 * Privacy and memory; off until it's turned on there and someone has taught her their voice, [VoicesActivity]).
 *
 * A copy of each turn's sound is kept while she listens ([begin], [Turn.heard]), in memory only. When it ends,
 * [SpeakerModel] turns it into a voiceprint here on the device, while the words are still being turned into text,
 * so she isn't slower for it. Just before the question goes to her, [tell] sends the voiceprint to the Lena
 * integration, which knows the household's voices and works out whose it is (speaker.py). The sound itself is
 * dropped then, and never sent anywhere for this.
 *
 * While it's off nothing is kept, worked out or sent.
 */
object VoiceId {
    private const val TAG = "Who's talking"
    private const val PREFS = "lena_room"

    /** How long she waits for the whole voiceprint once your words are ready; after that a first part of it will do. */
    private const val WAIT_MS = 500L

    /** And how much longer when there's no part of it yet (a slow tablet); then she doesn't know who it is. */
    private const val WAIT_LONGER_MS = 1_000L

    private const val MOST = 15 * VoiceFeatures.RATE // the first 15 seconds of a turn are plenty

    private val work = CoroutineScope(SupervisorJob() + Dispatchers.Default)

    /** Whether to listen for who it is, as the integration last said (with each sync, [DisplaySync]). */
    @Volatile private var wanted: Boolean? = null

    @Volatile private var turn: Turn? = null

    /** Who asked last, as the integration said; null when it wasn't sure. */
    @Volatile private var asked: String? = null

    /** How it went with the last question here, for Settings → Who's talking; null before the first. */
    @Volatile var lastTime: String? = null
        private set

    /** One turn's sound, and its voiceprint once it has ended. */
    class Turn internal constructor(private val context: Context) {
        private var sound = ShortArray(4 * VoiceFeatures.RATE)
        private var size = 0
        private var print: Deferred<Voiceprint?>? = null
        private val soFar = MutableStateFlow<Voiceprint?>(null)

        /** The turn's voiceprint: all of it, or what there is of it when that takes too long; null without any. */
        internal suspend fun inTime(): Voiceprint? {
            val whole = ended()
            withTimeoutOrNull(WAIT_MS) { whole.await() }?.let { return it }
            // The first part of it, unless it's over without one: hardly anything was said, or it failed.
            return soFar.value ?: withTimeoutOrNull(WAIT_LONGER_MS) {
                select {
                    whole.onAwait { it }
                    async { soFar.filterNotNull().first() }.onAwait { it }
                }.also { coroutineContext.cancelChildren() }
            }
        }

        /** Adds [count] samples of sound (16 kHz) from [from]. */
        @Synchronized
        fun heard(from: ShortArray, count: Int = from.size) {
            val take = minOf(count, MOST - size)
            if (print != null || take <= 0) return
            if (size + take > sound.size) sound = sound.copyOf(minOf(MOST, maxOf(sound.size * 2, size + take)))
            from.copyInto(sound, size, 0, take)
            size += take
        }

        /** The turn's sound is over: works out its voiceprint in the background. Safe to call more than once. */
        @Synchronized
        fun ended(): Deferred<Voiceprint?> = print ?: run {
            val whole = sound.copyOf(size)
            sound = ShortArray(0)
            work.async {
                runCatching { SpeakerModel.of(context, whole) { soFar.value = it } }
                    .onFailure { Logs.w(TAG, "Couldn't work out whose voice it is", it) }
                    .getOrNull()
            }.also { print = it }
        }
    }

    /** What the integration said: whether displays should say whose voice they hear. */
    fun wanted(c: Context, now: Boolean) {
        if (wanted == now) return
        wanted = now
        c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putBoolean("voices", now).apply()
        if (!now) {
            turn = null
            SpeakerModel.close()
        }
    }

    fun isWanted(c: Context): Boolean =
        wanted ?: c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean("voices", false).also { wanted = it }

    /**
     * She starts listening to someone: a new turn, for whichever part of the app holds the microphone to add its
     * sound to; null while this is off. [before] is the sound just before it that's also theirs: her name.
     */
    fun begin(c: Context, before: Collection<ShortArray> = emptyList()): Turn? {
        if (!isWanted(c)) return null
        return Turn(c.applicationContext).also { new ->
            before.forEach { new.heard(it) }
            turn = new
            // Loaded while you're still talking, so the first voiceprint isn't late.
            work.launch { runCatching { SpeakerModel.ready(c.applicationContext) } } // of() says what's wrong
        }
    }

    /**
     * Tells the integration whose voice it was, just before the question goes to her. A typed question ([spoken]
     * false) is told as nobody's, so an earlier voice isn't taken for whoever's asking now; one that was spoken but
     * has no voiceprint (not ready in time, say) as a voice she couldn't tell. Returns whether it's someone else than last time. Never fails, and never holds a question
     * up for long.
     */
    suspend fun tell(c: Context, spoken: Boolean): Boolean {
        val last = turn
        turn = null
        if (!isWanted(c) || Room.info(c).value == null) return false
        val ha = HomeAssistant.from(c) ?: return false
        val print = if (spoken && last != null) last.inTime() else null
        val before = asked
        asked = try {
            ha.heardVoice(Room.id(c), print, spoken)
        } catch (e: CancellationException) {
            throw e // someone cut in: this question isn't sent
        } catch (e: Exception) {
            // An unreachable Home Assistant is about to be noticed by the question itself.
            Logs.i(TAG, "Couldn't tell Home Assistant whose voice it was: ${e.message}")
            null
        }
        if (spoken) lastTime = when {
            print == null -> "she couldn't make out a voice"
            asked == null -> "she wasn't sure whose voice it was, from %.1f seconds of speech".format(print.seconds)
            else -> "she knew it was $asked"
        }
        return asked != before
    }
}
