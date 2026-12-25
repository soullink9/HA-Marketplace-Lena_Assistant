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
 * What the integration made of a voice (speaker.py): the [person] when she's sure, [maybe] when she's nearly sure,
 * and how close that was, in percent: how [alike] the [closest] person's voice is, and how much is [needed] to be sure.
 * [again] are the people who have to teach her their voice again before she can tell. [several] are two or more people
 * right after each other, and [together] everyone in the conversation while several people are.
 */
class WhoItWas(
    val person: String?, val maybe: String?, val closest: String?, val alike: Int, val needed: Int, val again: List<String>,
    val several: List<String>, val together: List<String>,
)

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

    /** How long she waits, after that, for how it was said. */
    private const val MANNER_MS = 100L

    /** While several people are talking, how long she waits for the voiceprint of each second as well ([Together]). */
    private const val WAIT_STRETCHES_MS = 300L

    private const val MOST = 15 * VoiceFeatures.RATE // the first 15 seconds of a turn are plenty

    private val work = CoroutineScope(SupervisorJob() + Dispatchers.Default)

    /** Whether to listen for who it is, as the integration last said (with each sync, [DisplaySync]). */
    @Volatile private var wanted: Boolean? = null

    @Volatile private var turn: Turn? = null

    /** Who asked last, as the integration said; null when it wasn't sure. */
    @Volatile var asked: String? = null
        private set

    /** A voice whose loudest is under this is a quiet one: worth saying when she couldn't tell whose it was. */
    private const val QUIET = 150

    /** Why there's no sound of this turn ([notHeard]). */
    @Volatile private var withoutSound: String? = null

    /** How it went with the last question here, for Settings → Who's talking; null before the first. */
    @Volatile var lastTime: String? = null
        private set

    /** Whether several people are talking with her here, as the integration last said. */
    val together = Together()

    /** One turn's sound, and its voiceprint once it has ended. */
    class Turn internal constructor(private val context: Context) {
        private var sound = ShortArray(4 * VoiceFeatures.RATE)
        private var size = 0
        private var print: Deferred<Voiceprint?>? = null
        private var stretches: Deferred<List<FloatArray>>? = null
        private val soFar = MutableStateFlow<Voiceprint?>(null)

        /** How loud the voice was, once the turn has ended ([VoiceFeatures.loudness]). */
        @Volatile internal var loudness = 0
            private set

        /** How it was said, while that's asked for ([HowSaid]); ready long before the voiceprint. */
        private var manner: Deferred<Array<Double?>?>? = null

        internal suspend fun manner(): Array<Double?>? = withTimeoutOrNull(MANNER_MS) { manner?.await() }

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

        /** The voiceprints of each second of it, when they're ready within [ms]; else none. */
        internal suspend fun stretches(ms: Long): List<FloatArray> {
            val ready = synchronized(this) { stretches } ?: return emptyList()
            return withTimeoutOrNull(ms.coerceAtLeast(1)) { ready.await() }.orEmpty()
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
            if (HowSaid.wanted) manner = work.async {
                runCatching { HowSaid.of(VoiceFeatures.speech(whole)) }
                    .onFailure { Logs.w(TAG, "Couldn't work out how it was said", it) }
                    .getOrNull()
            }
            work.async {
                loudness = VoiceFeatures.loudness(whole)
                runCatching { SpeakerModel.of(context, whole) { soFar.value = it } }
                    .onFailure { Logs.w(TAG, "Couldn't work out whose voice it is", it) }
                    .getOrNull()
            }.also { first ->
                print = first
                // After the whole, which nobody should wait longer for.
                stretches = work.async {
                    first.join()
                    runCatching { SpeakerModel.stretches(context, whole) }
                        .onFailure { Logs.w(TAG, "Couldn't tell whether two people were talking", it) }
                        .getOrDefault(emptyList())
                }
            }
        }
    }

    /** What the integration said: whether displays should say whose voice they hear. */
    fun wanted(c: Context, now: Boolean) {
        if (wanted == now) return
        wanted = now
        c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putBoolean("voices", now).apply()
        if (!now) {
            turn = null
            together.are(emptyList())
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
        withoutSound = null
        if (!isWanted(c)) return null
        return Turn(c.applicationContext).also { new ->
            before.forEach { new.heard(it) }
            turn = new
            // Loaded while you're still talking, so the first voiceprint isn't late.
            work.launch { runCatching { SpeakerModel.ready(c.applicationContext) } } // of() says what's wrong
        }
    }

    /** This turn is heard without her microphone, and [why]: what she has of it, at most her name, says too little. */
    fun notHeard(why: String) {
        turn = null
        withoutSound = why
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
        val why = withoutSound
        withoutSound = null
        if (!isWanted(c)) {
            if (spoken) lastTime = "she wasn't listening for whose voice it was, because Home Assistant hadn't asked for it yet"
            return false
        }
        if (Room.info(c).value == null) {
            if (spoken) lastTime = "the display hadn't registered with Lena in Home Assistant yet"
            return false
        }
        val ha = HomeAssistant.from(c) ?: return false
        val print = if (spoken && last != null) last.inTime() else null
        val stretches = if (print != null) last?.stretches(if (together.now) WAIT_STRETCHES_MS else 0).orEmpty() else emptyList()
        val before = asked
        val who = try {
            val manner = if (print != null) last?.manner() else null
            ha.heardVoice(Room.id(c), print, spoken, stretches, manner).also { together.are(it.together) }
        } catch (e: CancellationException) {
            throw e // someone cut in: this question isn't sent
        } catch (e: Exception) {
            // An unreachable Home Assistant is about to be noticed by the question itself.
            Logs.i(TAG, "Couldn't tell Home Assistant whose voice it was: ${e.message}")
            together.are(emptyList())
            null
        }
        asked = who?.person
        if (spoken) lastTime = why ?: howItWent(print, who, last?.loudness ?: 0)
        return asked != before
    }

    /** How it went, in words for whoever wants to know why she didn't recognize them. */
    private fun howItWent(print: Voiceprint?, who: WhoItWas?, loudness: Int): String {
        val quiet = if (loudness in 1..QUIET) " Your voice reached the microphone very quietly ($loudness)." else ""
        if (print == null) return if (loudness == 0) "no sound reached her" else "she heard too little of a voice.$quiet"
        if (who == null) return "Home Assistant didn't answer in time"
        val alike = "${who.alike}% alike, and she's sure from ${who.needed}%"
        val from = "from %.1f seconds of speech".format(print.seconds)
        return when {
            who.several.isNotEmpty() -> "she heard ${who.several.joinToString(", then ")}, $from"
            who.person != null && who.person == who.closest -> "she knew it was ${who.person}, $from (${who.alike}% alike)"
            who.person != null -> "she took it to be ${who.person}, who was just talking"
            who.maybe != null -> "she thought it was ${who.maybe}, $from ($alike).$quiet"
            who.closest != null -> "she wasn't sure whose voice it was, $from. It was most like ${who.closest}'s ($alike).$quiet"
            who.again.isNotEmpty() -> "she couldn't compare the voice: ${who.again.joinToString()} should teach her again"
            else -> "she wasn't sure whose voice it was, $from.$quiet"
        }
    }
}
