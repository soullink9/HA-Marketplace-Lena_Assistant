@file:OptIn(ExperimentalMaterial3Api::class)

package io.github.soullink9.lena

import android.Manifest
import android.annotation.SuppressLint
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioRecord
import android.media.MediaRecorder
import android.media.audiofx.AcousticEchoCanceler
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.wrapContentWidth
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.VolumeUp
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material3.Button
import androidx.compose.material3.CenterAlignedTopAppBar
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.delay
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withContext
import java.io.IOException
import kotlin.math.roundToInt

/**
 * Tune her to this room: she finds out how to hear someone best over her own voice, where this device hangs or stands
 * ([RoomTuning]). Someone says her name a few times, she says a few sentences at a few volumes, and the device works
 * out the rest. The sound stays in memory and is dropped at the end; what's kept is [KnownRoom].
 *
 * It's for the speaker she speaks on here ([Room.voiceSpeaker]). On one of Home Assistant's, she says her sentences just
 * as she says any answer there ([HaSpeakerMouth]), and it also gives her a volume of her own there, quieter early and
 * late, so the music on it can be as loud as it likes.
 */
class RoomActivity : ComponentActivity() {
    companion object {
        private const val RATE = 16_000
        private const val NAMES = 3

        /** How long to wait for one name, and how often to ask for it again. */
        private const val NAME_WAIT_MS = 12_000L
        private const val MISSES = 3

        /** A name's sound: from this long before the wake word knew it, to this long after. */
        private const val NAME_CHUNKS = 20
        private const val AFTER_CHUNKS = 2
        private const val EDGE = RATE / 30

        /** Microphone sound before and after each of her sentences, in pieces. */
        private const val BEFORE = 4
        private const val AFTER = 6

        /**
         * What she says meanwhile, two for each volume: about six seconds each, with plenty of different sounds, and no
         * wake word, so no other display answers.
         */
        private val SENTENCES = listOf(
            "Alright, let me hear how I sound in here. Don't mind me, I'm just talking to myself for a little while.",
            "The quick answer is that every room sounds different, and some of them really like to talk back to me.",
            "If I had a cup of coffee for every wall I've listened to, I would never have to sleep again.",
            "Somewhere between the ceiling and the floor there's an echo, and I would very much like to get to know it.",
            "Now a little louder, because somebody always has the dishwasher running just when I have something to say.",
            "I could read you the weather, or the whole shopping list, but honestly this is far more interesting to me.",
            "This is about as loud as I'd ever want to be, and I promise I won't make a habit of it.",
            "Thank you for being so patient with me. One more sentence like this one, and then I'll do some thinking.",
        )

        /** And two more, with the device's own echo removal ([ownEchoRemoval]). */
        private val OTHER_EARS = listOf(
            "Two more now, and for these I'm borrowing another pair of ears, to find out whether they do any better.",
            "And this is the very last one, spoken the way I would on a call, so I know how that sounds from in here.",
        )

        fun open(c: Context) = c.startActivity(Intent(c, RoomActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))

        /** Why she can't be tuned here, or null when she can. */
        fun missing(c: Context): String? = when {
            !Prefs.wakeWord(c) -> "Needs her to listen for her name, which is off"
            Prefs.cuttingIn(c) == CuttingIn.OFF -> "Needs Cutting in, which is off in Home Assistant"
            HomeAssistant.from(c) == null -> "Needs Home Assistant"
            Prefs.speaking(c) == Speaking.OFF -> "Needs her to speak: Where she speaks is set to Nowhere"
            !c.packageManager.hasSystemFeature(PackageManager.FEATURE_MICROPHONE) -> "Needs a microphone"
            else -> null
        }

        /** For Settings: whether she's tuned, and how well she hears. */
        fun summary(c: Context): String {
            missing(c)?.let { return it }
            val speaker = Room.voiceSpeaker(c)
            val tuning = KnownRoom.tuning(c, speaker)
            return when {
                tuning == null -> "So she hears you while she speaks, where ${Tv.thisDevice(c)} is. Takes a few minutes."
                tuning.volume != null -> "Tuned. She speaks at ${tuning.volume}%, and at ${RoomTuning.quiet(tuning.volume)}% early and late"
                speaker.isNotEmpty() -> "Tuned, but she speaks at the volume ${nameOf(c, speaker)} has"
                else -> tuning.heard.keys.minBy { kotlin.math.abs(it - Loudness.level(c)) }.let {
                    "Tuned. At $it% she hears her name ${RoomTuning.inTen(tuning.heard.getValue(it))} while she speaks"
                }
            }
        }

        private fun nameOf(c: Context, speaker: String): String =
            Room.info(c).value?.speakers?.firstOrNull { it.entityId == speaker }?.name ?: "the speaker"
    }

    /** What the screen shows. */
    private sealed interface Step {
        data object Start : Step
        data class Names(val heard: Int, val note: String) : Step
        data class Speaking(val sentence: Int, val of: Int) : Step
        data class Working(val done: Float) : Step
        data class Done(val found: RoomTuning.Tuned, val now: Int, val measured: List<RoomReport.Measured>, val others: String?) : Step
        data class Failed(val why: String) : Step
    }

    /** Something to tell the person as it is: what went wrong and what to do. */
    private class Problem(message: String) : Exception(message)

    private var step by mutableStateOf<Step>(Step.Start)
    private var job: Job? = null

    private val microphone = registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        if (granted) begin() else step = Step.Failed("Lena needs the microphone for this.")
    }

    // Dark on a TV (Tv.darkOnTv).
    override fun attachBaseContext(newBase: Context) {
        super.attachBaseContext(newBase)
        Tv.darkOnTv(this, newBase)
    }

    /** Every touch or key: someone's using the wall display, so its screensaver waits (see [WallDisplay]). */
    override fun onUserInteraction() {
        super.onUserInteraction()
        WallDisplay.touched()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        WallDisplay.watch(this)
        enableEdgeToEdge()
        setContent { LenaTheme { Screen() } }
    }

    /** Something else came in front (an emergency, a timer): it's over, and the volume goes back. */
    override fun onStop() {
        super.onStop()
        if (job?.isActive == true) {
            job?.cancel()
            step = Step.Start
        }
    }

    private fun begin() {
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            microphone.launch(Manifest.permission.RECORD_AUDIO)
            return
        }
        job?.cancel()
        job = lifecycleScope.launch {
            // Nobody touches it meanwhile, but someone's there: no screensaver, and she doesn't speak first over it.
            Busy.set(this@RoomActivity, true)
            WallDisplay.keepScreenOn(this@RoomActivity, true)
            try {
                tune()
            } catch (e: CancellationException) {
                throw e
            } catch (e: Problem) {
                step = Step.Failed(e.message!!)
            } catch (e: Exception) {
                Logs.w("Room", "Couldn't tune her to this room", e)
                step = Step.Failed(if (e is HaAuthException) e.explained("Home Assistant turned down the token. Check it in settings.")
                    else "Couldn't get her voice from Home Assistant. Try again in a moment.")
            } finally {
                Busy.set(this@RoomActivity, false)
                WallDisplay.touched() // time to read the result
                WallDisplay.keepScreenOn(this@RoomActivity, DashboardActivity.isHomeScreen(this@RoomActivity))
            }
        }
    }

    /** All of it, from the first name to the result. */
    private suspend fun tune() = coroutineScope {
        val c = this@RoomActivity
        val ha = HomeAssistant.from(c) ?: throw Problem("Needs Home Assistant.")
        val speaker = Room.voiceSpeaker(c)
        val now = if (speaker.isEmpty()) Loudness.level(c) else volumeOf(ha, speaker)
        val volumes = if (speaker.isEmpty()) volumes(now) else RoomTuning.volumes(now, RoomTuning.QUIETEST..100, elsewhere = true)
        step = Step.Names(0, "")
        // Her sentences are made while the names are said.
        val voice = if (speaker.isNotEmpty()) null else async {
            val hers = runCatching { ha.voice(Room.voice(c)) }.getOrElse { throw Problem(it.message ?: "Home Assistant's voice didn't answer.") }
            (SENTENCES.take(2 * volumes.size) + OTHER_EARS).map { withContext(Dispatchers.Default) { VoiceSound.of(ha.speech(hers, it)) } }
        }
        val mic = withContext(Dispatchers.IO) { Mic.open() }
            ?: throw Problem("Couldn't open the microphone. Something else may be using it.")
        val takes = mutableListOf<RoomTuning.Take>()
        val names: List<ShortArray>
        var sentences = emptyList<VoiceSound>()
        try {
            names = names(mic)
            sentences = voice?.await().orEmpty()
            if (voice == null) for (i in 0 until 2 * volumes.size) {
                step = Step.Speaking(i + 1, 2 * volumes.size)
                takes += takeElsewhere(mic, volumes[i / 2], SENTENCES[i], HaSpeakerMouth(ha, speaker, Room.voice(c)) { volumes[i / 2] })
            } else for ((i, sound) in sentences.dropLast(OTHER_EARS.size).withIndex()) {
                step = Step.Speaking(i + 1, sentences.size)
                takes += Loudness.atVolume(c, volumes[i / 2]) {
                    delay(150) // Android turns the volume over a moment
                    take(mic, volumes[i / 2], sound)
                }
            }
        } finally {
            withContext(NonCancellable + Dispatchers.IO) { mic.close() }
        }
        val others = if (voice == null) null else ownEchoRemoval(sentences, now, names)
        step = Step.Working(0f)
        val measured = withContext(Dispatchers.Default) { RoomReport.of(takes, names) }
        val found = withContext(Dispatchers.Default) {
            val here = currentCoroutineContext()
            RoomTuning.work(
                takes, names,
                ear = { easier ->
                    here.ensureActive() // leaving the screen ends it here
                    val usual = Prefs.wakeSensitivity(c)
                    (if (easier) usual.easier else usual)?.let { WakeEar(WakeWord.open(c, sensitivity = it)) }
                },
                voice = { SpeechCheck(c).let { check -> check::hear } },
                each = { jobs -> runBlocking(here) { jobs.map { async(Dispatchers.Default) { it() } }.awaitAll() } },
                progress = { runOnUiThread { if (step is Step.Working) step = Step.Working(it) } },
            )
        }
        withContext(Dispatchers.IO) { KnownRoom.tuned(c, speaker, found) }
        val here = volumes.minBy { kotlin.math.abs(it - now) }
        if (found.heard.getValue(here) < RoomTuning.GOOD) Logs.w("Room", "At $here% she hears her name ${RoomTuning.inTen(found.heard.getValue(here))} " +
            "while she speaks. " + (measured.map { it.toString() } + listOfNotNull(others)).joinToString("; "))
        step = Step.Done(found, here, measured, others)
    }

    /**
     * What this device's own echo removal makes of her, as she speaks now and the way a call does: how much louder than
     * whoever said the [names] she still is, in words for the report. Many tablets only have it in calls.
     */
    private suspend fun ownEchoRemoval(sentences: List<VoiceSound>, now: Int, names: List<ShortArray>): String {
        val you = names.map(RoomReport::loudness).average()
        suspend fun left(i: Int, attributes: AudioAttributes): String {
            step = Step.Speaking(sentences.size - OTHER_EARS.size + i + 1, sentences.size)
            val mic = withContext(Dispatchers.IO) { Mic.open(MediaRecorder.AudioSource.VOICE_COMMUNICATION) } ?: return "couldn't listen"
            return try {
                delay(300)
                val take = take(mic, now, sentences[sentences.size - OTHER_EARS.size + i], attributes)
                val db = RoomReport.loudness(take.mic) - you
                "${db.roundToInt()} dB louder than you"
            } finally {
                withContext(NonCancellable + Dispatchers.IO) { mic.close() }
            }
        }
        /** It's only for the report, so what goes wrong here doesn't end the tuning. */
        suspend fun tried(block: suspend () -> String) = try {
            block()
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            Logs.i("Room", "The device's own echo removal couldn't be tried: $e")
            "couldn't be tried"
        }
        val plain = tried { left(0, speechAttributes) }
        val call = tried { CallMode.asInCall(this) { left(1, callAttributes) } }
        return "With the device's own echo removal: $plain; as in a call: $call"
    }

    /** The volumes of this device to try, within her limits. */
    private fun volumes(now: Int): List<Int> =
        if (getSystemService(AudioManager::class.java).isVolumeFixed) listOf(now) else RoomTuning.volumes(now, Loudness.limits(this), elsewhere = false)

    /** How loud she speaks on that [speaker] by day, when she can be tuned to it right now. */
    private suspend fun volumeOf(ha: HomeAssistant, speaker: String): Int {
        val name = nameOf(this, speaker)
        val now = ha.speakerNow(speaker)
        if (now.busy || !now.stops) throw Problem("${name.replaceFirstChar { it.uppercase() }} is playing or paused, or joined to other speakers. Stop that first, then try again.")
        return KnownRoom.tuning(this, speaker)?.volume ?: now.volume
            ?: throw Problem("Home Assistant doesn't know how loud $name is, so she can't try it at a few volumes.")
    }

    /** The wake word, as [RoomTuning] needs it. */
    private class WakeEar(private val engine: WakeEngine) : RoomTuning.NameEar {
        override fun hear(chunk: ShortArray) = engine.listen(chunk).let { it.score / engine.threshold to it.heard }
        override fun again() = engine.again()
        override fun close() = engine.close()
    }

    /** The plain microphone, as she listens while she speaks ([CutInListener]), one piece at a time. */
    private class Mic private constructor(private val record: AudioRecord, private val echo: AcousticEchoCanceler?) {
        private val chunk = ShortArray(OwnVoice.CHUNK)

        fun next(): ShortArray {
            var read = 0
            while (read < chunk.size) {
                val n = record.read(chunk, read, chunk.size - read)
                if (n <= 0) throw IOException("The microphone stopped ($n)")
                read += n
            }
            return chunk.copyOf()
        }

        fun close() {
            runCatching { record.stop() }
            echo?.release()
            record.release()
            WakeListener.closed()
        }

        companion object {
            /** Waits for whatever listens now to let go of it first. For calls ([source]), Android takes out the echo, where it can. */
            @SuppressLint("MissingPermission") // begin() asks for it
            fun open(source: Int = MediaRecorder.AudioSource.VOICE_RECOGNITION): Mic? {
                val until = System.currentTimeMillis() + 3_000
                while (WakeListener.micsOpen > 0) if (System.currentTimeMillis() > until) return null else Thread.sleep(20)
                val min = AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
                val record = runCatching {
                    AudioRecord(source, RATE, AudioFormat.CHANNEL_IN_MONO,
                        AudioFormat.ENCODING_PCM_16BIT, maxOf(min, OwnVoice.CHUNK * 2 * 8))
                }.getOrNull()
                if (record?.state != AudioRecord.STATE_INITIALIZED) {
                    record?.release()
                    return null
                }
                val echo = if (source == MediaRecorder.AudioSource.VOICE_COMMUNICATION && AcousticEchoCanceler.isAvailable())
                    runCatching { AcousticEchoCanceler.create(record.audioSessionId)?.apply { enabled = true } }.getOrNull() else null
                record.startRecording()
                WakeListener.opened()
                return Mic(record, echo)
            }
        }
    }

    /** Listens for her name a few times, and cuts each one out of the sound. */
    private suspend fun names(mic: Mic): List<ShortArray> = withContext(Dispatchers.IO) {
        val found = mutableListOf<ShortArray>()
        val engine = WakeWord.open(this@RoomActivity)
        try {
            var missed = 0
            var since = System.currentTimeMillis()
            val recent = ArrayDeque<ShortArray>()
            while (found.size < NAMES) {
                ensureActive()
                val chunk = mic.next()
                recent.addLast(chunk)
                while (recent.size > NAME_CHUNKS) recent.removeFirst()
                if (engine.listen(chunk).heard) {
                    // It was meant for this screen: any other display that heard it stays quiet.
                    WakeClaim.start(this@RoomActivity, 60.0, 1f, handheld = false)
                    repeat(AFTER_CHUNKS) { recent.addLast(mic.next()) }
                    found += cut(recent)
                    recent.clear()
                    since = System.currentTimeMillis()
                    missed = 0
                    step = Step.Names(found.size, "")
                } else if (System.currentTimeMillis() - since > NAME_WAIT_MS) {
                    if (++missed >= MISSES) throw Problem("I can't hear my name here, even while it's quiet. Come a little closer, or see " +
                        "Settings → Listen for her name.")
                    step = Step.Names(found.size, "I didn't catch that. Say it once more, a little clearer.")
                    since = System.currentTimeMillis()
                }
            }
        } finally {
            engine.close()
        }
        found
    }

    /** The pieces as one sound that starts and ends softly, so laying it over another doesn't click. */
    private fun cut(pieces: Collection<ShortArray>): ShortArray {
        val sound = ShortArray(pieces.sumOf { it.size })
        var at = 0
        for (piece in pieces) {
            piece.copyInto(sound, at)
            at += piece.size
        }
        for (i in 0 until EDGE) {
            sound[i] = (sound[i] * i / EDGE).toShort()
            sound[sound.size - 1 - i] = (sound[sound.size - 1 - i] * i / EDGE).toShort()
        }
        return sound
    }

    /** She says [sound], and the microphone and what was playing are kept side by side. */
    private suspend fun take(
        mic: Mic, volume: Int, sound: VoiceSound, attributes: AudioAttributes = speechAttributes,
    ): RoomTuning.Take = coroutineScope {
        val player = VoicePlayer(attributes)
        val heard = mutableListOf<ShortArray>()
        val handed = mutableListOf<Long>()
        val sounding = mutableListOf<Long>()
        val came = mutableListOf<Long>()
        var her = FloatArray(0)
        var speaking: Job? = null
        var left = AFTER
        try {
            withContext(Dispatchers.IO) {
                while (left > 0) {
                    ensureActive()
                    if (heard.size == BEFORE) speaking = this@coroutineScope.launch { player.play(sound) {} }
                    val chunk = mic.next()
                    came += System.nanoTime()
                    val now = player.playing
                    if (now != null) {
                        val new = FloatArray((now.played.total - her.size).toInt().coerceAtLeast(0))
                        now.played.copy(her.size.toLong(), new)
                        her += new
                    }
                    heard += chunk
                    handed += her.size.toLong()
                    sounding += now?.sounding() ?: -1L
                    if (speaking?.isActive == false) left--
                }
            }
        } finally {
            player.stop()
        }
        RoomTuning.Take(volume, joined(heard), her, handed.toLongArray(), sounding.toLongArray(), came.toLongArray())
    }

    /** The same on a speaker of Home Assistant: she says [words] through [mouth], as she'd say them any other time. */
    private suspend fun takeElsewhere(mic: Mic, volume: Int, words: String, mouth: HaSpeakerMouth): RoomTuning.Take = coroutineScope {
        val own = OwnVoice() // finds her in the microphone, which is how the speaker is known to be done
        val heard = mutableListOf<ShortArray>()
        val handed = mutableListOf<Long>()
        val sounding = mutableListOf<Long>()
        val came = mutableListOf<Long>()
        var clip: SpeakerElsewhere.Clip? = null
        var begins = 0L
        var speaking: Job? = null
        var left = AFTER
        try {
            withContext(Dispatchers.IO) {
                while (left > 0) {
                    ensureActive()
                    if (heard.size == BEFORE) speaking = this@coroutineScope.launch { mouth.say(words) }
                    val chunk = mic.next()
                    came += System.nanoTime()
                    heard += chunk
                    val now = clip ?: mouth.elsewhere.playing.also { clip = it }
                    handed += now?.played?.total ?: 0L
                    sounding += now?.sounding() ?: -1L
                    if (now != null) own.remove(chunk.copyOf(), now.played, now.sounding(), SpeakerElsewhere.BEHIND)
                    own.hearing?.let {
                        now?.heard(it)
                        begins = (heard.size.toLong() * OwnVoice.CHUNK - it).coerceAtLeast(0)
                    }
                    if (speaking?.isActive == false) left--
                }
            }
        } finally {
            mouth.stop() // does nothing once she's done
        }
        val said = clip?.takeIf { it.whole } ?: throw Problem("Couldn't get what the speaker plays from Home Assistant. Try again in a moment.")
        val her = FloatArray(said.played.total.toInt()).also { said.played.copy(0, it) }
        RoomTuning.Take(volume, joined(heard), her, handed.toLongArray(), sounding.toLongArray(), came.toLongArray(), SpeakerElsewhere.BEHIND, begins.toInt())
    }

    private fun joined(pieces: List<ShortArray>) = ShortArray(pieces.size * OwnVoice.CHUNK).also { all ->
        pieces.forEachIndexed { i, piece -> piece.copyInto(all, i * OwnVoice.CHUNK) }
    }

    @Composable
    private fun Screen() {
        Scaffold(
            containerColor = MaterialTheme.colorScheme.surface,
            topBar = {
                CenterAlignedTopAppBar(
                    title = { Text("Tune her to this room", maxLines = 1, overflow = TextOverflow.Ellipsis) },
                    navigationIcon = {
                        IconButton(onClick = { finish() }) { Icon(Icons.AutoMirrored.Rounded.ArrowBack, "Back") }
                    },
                    colors = TopAppBarDefaults.topAppBarColors(containerColor = MaterialTheme.colorScheme.surface),
                )
            },
        ) { padding ->
            Column(
                Modifier.padding(padding).fillMaxSize().wrapContentWidth().widthIn(max = PAGE_MAX_WIDTH).fillMaxWidth()
                    .verticalScroll(rememberScrollState()).padding(horizontal = 24.dp).padding(top = 8.dp, bottom = 24.dp)
                    .navigationBarsPadding(),
                verticalArrangement = Arrangement.spacedBy(16.dp),
            ) {
                when (val now = step) {
                    Step.Start -> Start()
                    is Step.Names -> Progress(
                        "Say \u201C${Prefs.wakePhrase(this@RoomActivity).spoken}\u201D (${minOf(now.heard + 1, NAMES)} of $NAMES)",
                        now.note.ifEmpty { "In your normal voice, from where you usually talk to her. Wait a moment between each." },
                        null,
                    )
                    is Step.Speaking -> Progress(
                        "Now she talks (${now.sentence} of ${now.of})", "Stay quiet until she's done. She tries a few volumes.",
                        (now.sentence - 1f) / now.of,
                    )
                    is Step.Working -> Progress("Working out how to hear you best…", "This takes a minute or two. You can talk again.", now.done)
                    is Step.Done -> Result(now)
                    is Step.Failed -> {
                        Text(now.why, style = MaterialTheme.typography.titleLarge)
                        Button(onClick = ::begin) { Text("Try again") }
                    }
                }
            }
        }
    }

    /** What it's for and what will happen, or what it needs first. */
    @Composable
    private fun Start() {
        val device = Tv.thisDevice(this)
        val missing = missing(this)
        Text("Every room sounds different to her. A frame, a wall or a loud speaker can make her own voice drown out yours. " +
            "Here she finds out how to hear you best while she speaks, right where $device is.", style = MaterialTheme.typography.bodyLarge)
        if (missing != null) {
            Text("$missing.", color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodyLarge)
            Button(onClick = {
                startActivity(Intent(this, SettingsActivity::class.java))
                finish()
            }) { Text("Settings") }
            return
        }
        val speaker = Room.voiceSpeaker(this)
        Text("1. You say her name three times.\n2. She talks for about a minute" + (if (speaker.isEmpty()) "" else " on ${nameOf(this, speaker)}") +
            ", a little quieter and louder than usual.\n3. She works out what suits this room" +
            (if (speaker.isEmpty()) "." else ", and how loud to speak at which time of day."), style = MaterialTheme.typography.bodyLarge)
        Text("Best while it's quiet. The sound stays on $device and is dropped at the end.",
            style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Button(onClick = ::begin) { Text("Start") }
        if (KnownRoom.tuning(this, speaker) != null) TextButton(onClick = {
            KnownRoom.forget(this, speaker)
            finish()
        }) { Text("Forget this room") }
    }

    @Composable
    private fun Progress(title: String, detail: String, done: Float?) {
        Text(title, style = MaterialTheme.typography.headlineSmall)
        Text(detail, style = MaterialTheme.typography.bodyLarge)
        if (done == null) LinearProgressIndicator(Modifier.fillMaxWidth())
        else LinearProgressIndicator(progress = { done }, modifier = Modifier.fillMaxWidth())
        OutlinedButton(onClick = {
            job?.cancel()
            step = Step.Start
        }) { Text("Cancel") }
    }

    /** What she found, in plain words, and the volume she hears best at when that isn't the one she has. */
    @Composable
    private fun Result(done: Step.Done) {
        val (found, now) = done
        val speaker = Room.voiceSpeaker(this)
        val here = found.heard.getValue(now)
        val best = found.best
        val better = best != now && (best < now || here >= RoomTuning.GOOD) && found.heard.getValue(best) > here + 0.1f
        Text(
            when {
                here >= RoomTuning.GOOD -> "She hears you well in here"
                found.heard.getValue(best) >= RoomTuning.GOOD -> "She'd hear you better a little quieter"
                else -> "It's hard for her to hear you in here"
            },
            style = MaterialTheme.typography.headlineSmall,
        )
        Text("How often she catches her name while she's speaking:", style = MaterialTheme.typography.bodyLarge)
        Group {
            found.heard.forEach { (volume, share) ->
                Item(Icons.AutoMirrored.Outlined.VolumeUp, "Volume $volume%" + if (volume == now) " (now)" else "",
                    RoomTuning.inTen(share).replaceFirstChar { it.uppercase() }) {}
            }
        }
        if (speaker.isNotEmpty()) {
            Text("Let her speak at $best% there by day, and at ${RoomTuning.quiet(best)}% before 8 AM, after 10 PM and in a bedroom at night? That's only for " +
                "her voice: afterwards ${nameOf(this, speaker)} goes back to its own volume. \u201CSpeak louder\u201D changes it any time.",
                style = MaterialTheme.typography.bodyLarge)
            Button(onClick = {
                KnownRoom.speakAt(this, speaker, best)
                finish()
            }) { Text("Use $best% and ${RoomTuning.quiet(best)}%") }
            OutlinedButton(onClick = { finish() }) { Text("Leave it as it is") }
        } else if (better) {
            Text("Set the volume to $best%? It's the volume of everything on ${Tv.thisDevice(this)}, and you can change it any time. " +
                "Early in the morning and late at night she speaks at ${RoomTuning.quiet(best).coerceIn(Loudness.limits(this))}% by herself.",
                style = MaterialTheme.typography.bodyLarge)
            Button(onClick = {
                Loudness.set(this, best)
                finish()
            }) { Text("Use $best%") }
            OutlinedButton(onClick = { finish() }) { Text("Keep $now%") }
        } else Button(onClick = { finish() }) { Text("Done") }
        if (here < RoomTuning.GOOD && !better && speaker.isEmpty()) Text("Moving ${Tv.thisDevice(this)} away from a corner, or taking it out of a frame that covers its " +
            "speaker or microphone, can help more than any setting. Then tune her again.", style = MaterialTheme.typography.bodyMedium)
        if (here < RoomTuning.GOOD) Why(done)
        else if (speaker.isNotEmpty()) Text("The speaker began ${"%.1f".format(done.measured.first { it.volume == now }.off / 1_000f)} seconds after it was asked.",
            style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        if (found.hearsHerself && Prefs.cuttingIn(this) == CuttingIn.TALKING) Text("Cutting in by just talking doesn't work well in here: " +
            "she'd take her own voice for yours. By saying her name works better.", style = MaterialTheme.typography.bodyMedium)
    }

    /** What gets in the way here, and the numbers that say so: a photo of them is enough to look into it. */
    @Composable
    private fun Why(done: Step.Done) {
        val device = Tv.thisDevice(this)
        val at = done.measured.first { it.volume == done.now }
        Text("What gets in the way", style = MaterialTheme.typography.titleMedium)
        Text(
            when (RoomReport.reason(at)) {
                RoomReport.Reason.LOSES_SOUND -> "Bits of what the microphone hears get lost on $device, so she can't take her own voice out of it."
                RoomReport.Reason.OVERLOADED -> "She's so loud here that she overloads the microphone. Turning the volume down should help."
                RoomReport.Reason.NOT_FOUND -> "She can't find her own voice in what the microphone hears, so she can't take it out."
                RoomReport.Reason.DISTORTED -> "The speaker changes her voice too much at this volume to take it out of what the microphone hears."
                RoomReport.Reason.JUST_LOUD -> if (at.louder <= 5) "Her voice is taken out, and she isn't much louder than you here. The numbers below help to find what it is."
                    else "Her voice is taken out, but she's ${at.louder} dB louder than you here, and what's left still covers you."
            },
            style = MaterialTheme.typography.bodyLarge,
        )
        Text((done.measured.map { it.toString() } + listOfNotNull(done.others)).joinToString("\n"),
            style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}
